"""Shared model lock and conservative, load-time memory admission checks."""
import ctypes
import json
import logging
import os
import threading
import time
import urllib.request
from pathlib import Path


class _InterProcessModelLock:
    """Serialize native model residency across API, worker, and MCP processes."""
    def __init__(self):
        self._thread_lock = threading.RLock()
        self._local = threading.local()

    def __enter__(self):
        self._thread_lock.acquire()
        depth = getattr(self._local, 'depth', 0)
        if depth == 0:
            directory = Path(__file__).resolve().parents[1] / '.codepulse'
            directory.mkdir(parents=True, exist_ok=True)
            fd = os.open(directory / 'model-lifecycle.lock', os.O_CREAT | os.O_RDWR, 0o600)
            try:
                if os.fstat(fd).st_size == 0:
                    os.write(fd, b'0')
                deadline = time.monotonic() + 240
                while True:
                    os.lseek(fd, 0, os.SEEK_SET)
                    try:
                        if os.name == 'nt':
                            import msvcrt
                            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                        else:
                            import fcntl
                            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except (OSError, BlockingIOError):
                        if time.monotonic() >= deadline:
                            raise TimeoutError('Another local model operation held the memory lock too long.')
                        time.sleep(.05)
                self._local.fd = fd
                self._local.depth = 1
            except Exception:
                os.close(fd)
                self._thread_lock.release()
                raise
        else:
            self._local.depth = depth + 1
        return self

    def __exit__(self, *_):
        depth = self._local.depth - 1
        self._local.depth = depth
        try:
            if depth == 0:
                fd, self._local.fd = self._local.fd, None
                try:
                    os.lseek(fd, 0, os.SEEK_SET)
                    if os.name == 'nt':
                        import msvcrt
                        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(fd, fcntl.LOCK_UN)
                finally:
                    os.close(fd)
        finally:
            self._thread_lock.release()


MODEL_LOCK = _InterProcessModelLock()
MODEL_BUDGETS = {
    # Free RAM / commit headroom needed before model weights and activations load.
    'codebert': (1024, 2048),
    # Quantized ONNX is optional and still refuses loading unless the host has
    # enough headroom for the web process plus a small CPU inference session.
    'codebert_onnx': (320, 512),
    'qwen': (1536, 3072),
}
logger = logging.getLogger('codepulse.model_lifecycle')


class ModelMemoryUnavailable(RuntimeError):
    """A local model was not loaded because the machine lacks safe headroom."""


def memory_status():
    """Return current free physical RAM and commit headroom in MiB."""
    if os.name == 'nt':
        class Status(ctypes.Structure):
            _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong),
                        *[(name, ctypes.c_ulonglong) for name in
                          ('total_physical', 'free_physical', 'total_commit',
                           'free_commit', 'total_virtual', 'free_virtual', 'extended')]]
        status = Status()
        status.length = ctypes.sizeof(status)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            raise OSError('Cannot inspect system memory headroom.')
        return {'free_physical_mib': status.free_physical // 1048576,
                'free_commit_mib': status.free_commit // 1048576}
    values = {}
    with open('/proc/meminfo', encoding='ascii') as stream:
        for line in stream:
            key, _, value = line.partition(':')
            if key in {'MemAvailable', 'CommitLimit', 'Committed_AS'}:
                values[key] = int(value.split()[0])
    if 'MemAvailable' not in values:
        raise OSError('Cannot inspect available system memory.')
    commit = max(0, values.get('CommitLimit', 0) - values.get('Committed_AS', 0))
    return {'free_physical_mib': values['MemAvailable'] // 1024,
            'free_commit_mib': commit // 1024}


def ollama_model_loaded(model=None):
    """Check the local Ollama process table without loading a model."""
    model = model or os.getenv('CODEPULSE_OLLAMA_MODEL')
    if not model:
        return False
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open('http://127.0.0.1:11434/api/ps', timeout=1) as response:
            payload = json.loads(response.read(1000000))
        return any(item.get('name') == model or item.get('model') == model
                   for item in payload.get('models', []))
    except (OSError, ValueError):
        return False


def unload_ollama_model_if_loaded():
    """Unload resident Qwen before CodeBERT acquires memory; never starts Ollama."""
    model = os.getenv('CODEPULSE_OLLAMA_MODEL')
    if not model or not ollama_model_loaded(model):
        return False
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(
        'http://127.0.0.1:11434/api/generate',
        data=json.dumps({'model': model, 'prompt': '', 'stream': False,
                         'keep_alive': 0, 'options': {'num_predict': 1}}).encode(),
        headers={'Content-Type': 'application/json'}, method='POST')
    try:
        with opener.open(request, timeout=20):
            return True
    except (OSError, ValueError):
        logger.warning('ollama_unload_unavailable')
        return False


def require_model_headroom(model, status=None, already_loaded=False):
    """Refuse unsafe AI profile weight loads; custom/test profiles stay injectable."""
    if os.getenv('CODEPULSE_RUNTIME_PROFILE') not in {'light-ai', 'full-ai'}:
        return
    if model not in MODEL_BUDGETS:
        raise ValueError('Unknown local model budget.')
    status = status if status is not None else memory_status()
    min_ram, min_commit = MODEL_BUDGETS[model]
    if model == 'qwen' and already_loaded:
        min_ram, min_commit = 512, 1024
    if (status['free_physical_mib'] < min_ram or
            status['free_commit_mib'] < min_commit):
        raise ModelMemoryUnavailable(
            f'{model} loading requires at least {min_ram} MiB free RAM and '
            f'{min_commit} MiB commit headroom; the model remains unloaded.'
        )
