"""Bounded loopback Ollama transport shared by explanations, plans and candidates."""
import json
import os
import time
import http.client
import socket
import threading
import logging
from urllib.error import HTTPError, URLError
import urllib.request

logger = logging.getLogger('codepulse.inference')


class ModelUnavailable(RuntimeError):
    pass


GROQ_DEFAULT_MODEL = 'openai/gpt-oss-20b'


def configured_provider():
    """Return the selected backend without exposing credentials."""
    selected = os.getenv('CODEPULSE_AI_PROVIDER', 'auto').strip().lower()
    if selected not in {'auto', 'groq', 'ollama'}:
        selected = 'auto'
    if selected == 'groq' or (selected == 'auto' and _groq_key()):
        return 'groq'
    if selected == 'ollama' or os.getenv('CODEPULSE_OLLAMA_MODEL'):
        return 'ollama'
    return None


def ai_configured():
    return configured_provider() is not None


def _groq_key():
    value = os.getenv('GROQ_API_KEY', '').strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        value = value[1:-1].strip()
    return value


def generate(prompt, *, schema=None, max_tokens=500, timeout=30, control=None, on_chunk=None):
    if len(prompt.encode()) > 100000 or not 1 <= max_tokens <= 4096 or not 1 <= timeout <= 180:
        raise ValueError('Local inference request exceeds its execution budget.')
    provider = configured_provider()
    if provider == 'groq':
        return _generate_groq(prompt, schema=schema, max_tokens=max_tokens, timeout=timeout,
                              control=control, on_chunk=on_chunk)
    if not os.getenv('CODEPULSE_OLLAMA_MODEL'):
        raise ModelUnavailable('No AI provider is configured.')
    from codepulse.model_lifecycle import (MODEL_LOCK, ModelMemoryUnavailable,
                                          ollama_model_loaded, require_model_headroom)
    with MODEL_LOCK:
        profile = os.getenv('CODEPULSE_RUNTIME_PROFILE')
        if profile == 'light-ai':
            from codepulse.local_runtime import begin_ollama_activity
            begin_ollama_activity()
        try:
            if profile in {'light-ai', 'full-ai'}:
                # All phases share one lock: CodeBERT references are released
                # before Ollama loads Qwen, preventing overlapping model weights.
                from codepulse.retrieval import release_models
                release_models()
                loaded = ollama_model_loaded()
                try:
                    require_model_headroom('qwen', already_loaded=loaded)
                except ModelMemoryUnavailable as error:
                    raise ModelUnavailable(str(error)) from error
            else:
                loaded = False
            if profile == 'light-ai' and not loaded:
                from codepulse.local_runtime import ensure_ollama_service
                ensure_ollama_service()
            return _generate_locked(prompt, schema=schema, max_tokens=max_tokens,
                                    timeout=timeout, control=control, on_chunk=on_chunk)
        finally:
            if profile == 'light-ai':
                from codepulse.local_runtime import schedule_ollama_idle_stop
                schedule_ollama_idle_stop()


def _generate_locked(prompt, *, schema=None, max_tokens=500, timeout=30, control=None, on_chunk=None):
    model = os.getenv('CODEPULSE_OLLAMA_MODEL')
    if not model:
        raise ModelUnavailable('No local coding model is configured.')
    if len(prompt.encode()) > 100000 or not 1 <= max_tokens <= 4096 or not 1 <= timeout <= 180:
        raise ValueError('Local inference request exceeds its execution budget.')
    if control:
        timeout = min(timeout, control.remaining())
    light = os.getenv('CODEPULSE_RUNTIME_PROFILE') == 'light-ai'
    payload = {'model': model, 'prompt': prompt, 'stream': True, 'keep_alive': os.getenv('CODEPULSE_OLLAMA_KEEP_ALIVE','15s'),
               'options': {'num_predict': max_tokens, 'num_ctx': 4096,
                           'num_thread':1 if light else 4, 'temperature': 0}}
    if schema is not None:
        payload['format'] = schema
    started = time.monotonic()
    connection = http.client.HTTPConnection('127.0.0.1', 11434, timeout=timeout)
    finished = threading.Event()
    def interrupt():
        # Shut down the actual upstream socket, including during prompt loading.
        # Closing the browser alone must not leave CPU inference running.
        while not finished.wait(.1):
            if (control and (control.cancelled.is_set() or time.monotonic() >= control.deadline)) or time.monotonic()-started >= timeout:
                if connection.sock:
                    try:
                        connection.sock.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                return
    watcher = threading.Thread(target=interrupt, daemon=True)
    watcher.start()
    response = None
    logger.info('ollama_start model=%s prompt_chars=%s budget=%s', model, len(prompt), timeout)
    try:
        # A fixed loopback connection never uses environment HTTP proxies or redirects.
        connection.request('POST', '/api/generate', json.dumps(payload).encode(), {'Content-Type':'application/json'})
        response = connection.getresponse()
        if response.status != 200:
            raise ModelUnavailable(f'Local model server returned HTTP {response.status}.')
        parts, size, result, first_token = [], 0, {}, None
        while True:
            if control:
                control.check()
            line = response.readline(600001)
            if control:
                control.check()
            if not line:
                break
            size += len(line)
            if size > 600000:
                raise ModelUnavailable('Local model response exceeds its output budget.')
            result = json.loads(line)
            if result.get('error'):
                raise ModelUnavailable('Local model server could not complete inference.')
            parts.append(result.get('response', ''))
            if result.get('response'):
                if first_token is None:
                    first_token = time.monotonic()-started
                if on_chunk:
                    on_chunk(''.join(parts))
            if result.get('done'):
                break
        if result.get('done') is not True:
            raise ModelUnavailable('The local model did not complete generation.')
        result['response'] = ''.join(parts)
        if control:
            control.check()
        logger.info('ollama_complete model=%s tokens=%s elapsed=%.3f', model, result.get('eval_count'), time.monotonic()-started)
    except (OSError, ValueError, KeyError, http.client.HTTPException) as error:
        if control:
            control.check()
        logger.warning('ollama_failed model=%s type=%s elapsed=%.3f', model, type(error).__name__, time.monotonic()-started)
        if time.monotonic()-started >= timeout-1:
            raise ModelUnavailable('Local model timed out. Try a shorter question or disable model-selected steps.') from error
        raise ModelUnavailable('Local inference failed. Check that Ollama is running and the configured model is installed.') from error
    finally:
        finished.set()
        if response is not None:
            response.close()
        connection.close()
        watcher.join(timeout=.3)
    return {'text': result['response'], 'model': model, 'provider': 'ollama',
            'elapsed_seconds': round(time.monotonic() - started, 3), 'verified': False,
            'generated_tokens': result.get('eval_count'), 'prompt_tokens':result.get('prompt_eval_count'),
            'load_seconds':result.get('load_duration',0)/1e9,
            'generation_seconds':result.get('eval_duration',0)/1e9,
            'prompt_seconds':result.get('prompt_eval_duration',0)/1e9,
            'first_token_seconds':round(first_token,3) if first_token is not None else None,
            'completion': 'token budget reached' if result.get('done_reason')=='length' else 'complete'}


def _generate_groq(prompt, *, schema=None, max_tokens=500, timeout=30, control=None, on_chunk=None):
    key = _groq_key()
    if not key:
        raise ModelUnavailable('Groq is not configured on the backend.')
    model = os.getenv('CODEPULSE_GROQ_MODEL', GROQ_DEFAULT_MODEL).strip() or GROQ_DEFAULT_MODEL
    if not 1 <= len(model) <= 120 or any(ord(c) < 33 or c in {' ', '\n', '\r'} for c in model):
        raise ModelUnavailable('The configured Groq model is invalid.')
    if control:
        control.check()
        timeout = min(timeout, max(1, int(control.remaining())))
    payload = {'model': model,
               'messages': [{'role': 'user', 'content': prompt}],
               'max_tokens': max_tokens, 'temperature': 0.1}
    if schema is not None:
        # JSON Object Mode is supported by the selected model; Pydantic and
        # citation/edit allowlists remain the authoritative validators.
        payload['response_format'] = {'type': 'json_object'}
    request = urllib.request.Request(
        'https://api.groq.com/openai/v1/chat/completions',
        data=json.dumps(payload).encode(),
        headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'},
        method='POST')
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                raise ModelUnavailable('Groq returned an unexpected response.')
            raw = response.read(700000)
        result = json.loads(raw)
        text = result['choices'][0]['message']['content']
        if not isinstance(text, str) or not text.strip():
            raise ValueError('empty response')
        if control:
            control.check()
        if on_chunk:
            on_chunk(text)
        return {'text': text, 'model': model, 'provider': 'groq',
                'elapsed_seconds': round(time.monotonic() - started, 3),
                'verified': False, 'generated_tokens': result.get('usage', {}).get('completion_tokens'),
                'prompt_tokens': result.get('usage', {}).get('prompt_tokens'), 'completion': 'complete'}
    except HTTPError as error:
        if error.code == 429:
            raise ModelUnavailable('Groq rate limit reached. Try again later or use Ollama.') from None
        if error.code == 401:
            raise ModelUnavailable('Groq authentication failed. Check the backend configuration.') from None
        if error.code == 403:
            raise ModelUnavailable('Groq access was denied for this account or model.') from None
        if error.code == 400:
            raise ModelUnavailable('Groq rejected the request. Check the configured model and request limits.') from None
        if error.code == 404:
            raise ModelUnavailable('The configured Groq model was not found.') from None
        raise ModelUnavailable('Groq is temporarily unavailable. Try again later.') from None
    except (TimeoutError, socket.timeout):
        raise ModelUnavailable('Groq request timed out. Try a shorter request or use Ollama.') from None
    except (OSError, URLError, ValueError, KeyError, IndexError, TypeError, json.JSONDecodeError) as error:
        if control:
            control.check()
        logger.warning('groq_failed model=%s type=%s elapsed=%.3f', model, type(error).__name__, time.monotonic()-started)
        raise ModelUnavailable('Groq inference failed. Try again later or use Ollama.') from None
