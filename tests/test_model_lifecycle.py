import threading
import time

import pytest

from codepulse.model_lifecycle import MODEL_LOCK, ModelMemoryUnavailable, require_model_headroom


def test_model_memory_admission_is_profile_scoped(monkeypatch):
    monkeypatch.setenv('CODEPULSE_RUNTIME_PROFILE', 'light-ai')
    require_model_headroom('codebert', {'free_physical_mib': 1024, 'free_commit_mib': 2048})
    with pytest.raises(ModelMemoryUnavailable):
        require_model_headroom('qwen', {'free_physical_mib': 1535, 'free_commit_mib': 4096})
    require_model_headroom('qwen', {'free_physical_mib': 512, 'free_commit_mib': 1024}, already_loaded=True)
    monkeypatch.setenv('CODEPULSE_RUNTIME_PROFILE', 'custom-test')
    require_model_headroom('qwen', {'free_physical_mib': 0, 'free_commit_mib': 0})


def test_quantized_onnx_budget_is_bounded_for_free_hosting(monkeypatch):
    monkeypatch.setenv('CODEPULSE_RUNTIME_PROFILE', 'light-ai')
    require_model_headroom('codebert_onnx', {'free_physical_mib': 320, 'free_commit_mib': 512})
    with pytest.raises(ModelMemoryUnavailable):
        require_model_headroom('codebert_onnx', {'free_physical_mib': 319, 'free_commit_mib': 4096})


def test_model_lock_is_reentrant_and_serializes_threads():
    entered = []
    first_ready = threading.Event()

    def first():
        with MODEL_LOCK:
            with MODEL_LOCK:
                entered.append('first')
                first_ready.set()
                time.sleep(.05)

    def second():
        first_ready.wait(2)
        with MODEL_LOCK:
            entered.append('second')

    one = threading.Thread(target=first)
    two = threading.Thread(target=second)
    one.start(); two.start()
    one.join(3); two.join(3)
    assert not one.is_alive() and not two.is_alive()
    assert entered == ['first', 'second']


def test_light_profile_configures_paths_without_starting_services(monkeypatch):
    from codepulse import local_runtime

    monkeypatch.setenv('CODEPULSE_ENV', 'development')
    for key in ('CODEPULSE_OLLAMA_MODEL', 'CODEPULSE_OLLAMA_KEEP_ALIVE',
                'CODEPULSE_OLLAMA_AUTOSTART', 'CODEPULSE_EMBEDDING_MODEL',
                'CODEPULSE_EMBEDDING_BACKEND', 'CODEPULSE_RUNTIME_PROFILE',
                'CODEPULSE_REDIS_URL', 'CODEPULSE_JOB_BACKEND',
                'CODEPULSE_DOCKER_BACKEND', 'CODEPULSE_DATABASE_URL',
                'CODEPULSE_DB_HOST', 'CODEPULSE_SANDBOX_VALIDATED'):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(local_runtime.subprocess, 'run',
                        lambda *args, **kwargs: pytest.fail('Light profile started a service during configuration.'))
    settings = local_runtime.configure_light()
    assert settings['CODEPULSE_OLLAMA_MODEL'] == 'qwen2.5-coder:1.5b-instruct-q4_K_M'
    assert local_runtime.os.environ['CODEPULSE_RUNTIME_PROFILE'] == 'light-ai'
    assert local_runtime.os.environ['CODEPULSE_OLLAMA_KEEP_ALIVE'] == '10s'
    assert local_runtime.os.environ['CODEPULSE_OLLAMA_AUTOSTART'] == '1'
    assert local_runtime.os.environ['CODEPULSE_DATABASE_URL'] == 'sqlite:///./codepulse.db'
    assert local_runtime.os.environ['OMP_NUM_THREADS'] == '1'
    assert 'CODEPULSE_REDIS_URL' not in local_runtime.os.environ
    assert 'CODEPULSE_SANDBOX_VALIDATED' not in local_runtime.os.environ


def test_light_profile_reports_ai_as_available_on_demand(monkeypatch):
    from codepulse import runtime_status

    class Offline:
        def open(self, *args, **kwargs):
            raise OSError('service is not running')

    monkeypatch.setattr(runtime_status.urllib.request, 'build_opener', lambda *args, **kwargs: Offline())
    monkeypatch.setenv('CODEPULSE_RUNTIME_PROFILE', 'light-ai')
    monkeypatch.setenv('CODEPULSE_OLLAMA_AUTOSTART', '1')
    monkeypatch.setenv('CODEPULSE_OLLAMA_MODEL', 'configured-local-model')
    monkeypatch.delenv('CODEPULSE_EMBEDDING_MODEL', raising=False)
    runtime_status._cached.clear()
    result = runtime_status.capabilities()
    assert result['local_model_available'] is True
    assert 'on-demand' in result['local_model_status']


def test_mcp_semantic_initialization_does_not_load_encoder(monkeypatch):
    from codepulse import retrieval

    monkeypatch.setenv('CODEPULSE_EMBEDDING_MODEL', 'local-model-path')
    monkeypatch.setattr(retrieval, 'encoder', lambda *_: pytest.fail('MCP startup loaded CodeBERT weights.'))
    assert retrieval.initialize_semantic(load_encoder=False) is True
