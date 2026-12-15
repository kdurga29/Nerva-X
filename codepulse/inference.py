"""Bounded loopback Ollama transport shared by explanations, plans and candidates."""
import json
import os
import time
import http.client
import socket
import threading
import logging
import uuid
import hashlib
from contextlib import contextmanager
from contextvars import ContextVar

logger = logging.getLogger('codepulse.inference')


class ModelUnavailable(RuntimeError):
    pass


def safe_ai_error(error):
    """Return actionable categories without leaking source or stack details."""
    text = str(error).strip()
    lower = text.lower()
    if 'credit limit' in lower or 'spending limit' in lower:
        return text[:400]
    if text.startswith('Groq '):
        return text[:400]
    if 'truncated at its token limit' in lower or 'token budget reached' in lower:
        return 'AI response was truncated at its token limit.'
    if 'structured json validation' in lower or 'failed json' in lower:
        return 'AI response failed structured JSON validation.'
    if 'source-contract validation' in lower or 'outside the requested function' in lower:
        return 'AI patch failed source-contract validation.'
    if 'runtime-safety validation' in lower or 'nullable value' in lower or 'strip() on none' in lower:
        return 'AI patch failed runtime-safety validation: ' + text[:300]
    if 'citation' in lower or 'snapshot text' in lower:
        return 'AI source citation validation failed.'
    if 'provider' in lower or isinstance(error, ModelUnavailable):
        return 'AI provider failed; check the server logs for the sanitized upstream request ID.'
    return 'AI operation failed; check the server logs for details.'


GROQ_DEFAULT_MODEL = 'openai/gpt-oss-120b'
_operation_scope = ContextVar('codepulse_operation_scope', default=None)


@contextmanager
def operation_scope(scope):
    """Give all AI calls in one durable job stable, bounded operation IDs."""
    token = _operation_scope.set(str(scope)[:48])
    try:
        yield
    finally:
        _operation_scope.reset(token)


def _stable_operation_id(prompt):
    scope = _operation_scope.get()
    if not scope:
        return uuid.uuid4().hex
    digest = hashlib.sha256((scope + '\0' + prompt).encode('utf-8')).hexdigest()
    return 'job-' + digest[:48]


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


def generate(prompt, *, schema=None, max_tokens=500, timeout=30, control=None, on_chunk=None,
             max_completion_tokens=None, reasoning_effort=None, include_reasoning=None,
             user_id=None, operation_id=None):
    if len(prompt.encode()) > 100000 or not 1 <= max_tokens <= 4096 or not 1 <= timeout <= 180:
        raise ValueError('Local inference request exceeds its execution budget.')
    provider = configured_provider()
    if not provider:
        raise ModelUnavailable('No AI provider is configured.')
    operation_id = operation_id or _stable_operation_id(prompt)
    if provider == 'groq':
        attempt = 0
        request_prompt = prompt
        request_budget = max_completion_tokens or max_tokens
        while True:
            from codepulse.usage import reserve_attempt, settle_attempt
            reservation = reserve_attempt(user_id, provider, os.getenv('CODEPULSE_GROQ_MODEL', GROQ_DEFAULT_MODEL),
                                          request_prompt, request_budget, operation_id, attempt)
            try:
                result = _generate_groq(request_prompt, schema=schema, max_tokens=max_tokens, timeout=timeout,
                                        control=control, on_chunk=on_chunk,
                                        max_completion_tokens=request_budget,
                                        reasoning_effort=reasoning_effort, include_reasoning=include_reasoning)
            except ModelUnavailable as error:
                settle_attempt(reservation, error=error)
                # A structured response may need one bounded recovery attempt;
                # rate limits and other provider failures are never retried here.
                if (schema is not None and attempt == 0 and
                        ('json' in str(error).lower() or 'truncated' in str(error).lower())):
                    attempt = 1
                    request_prompt += '\nReturn only the requested JSON object; do not include prose or markdown.'
                    request_budget = min(4096, request_budget * 2)
                    continue
                raise
            except Exception as error:
                settle_attempt(reservation, error=error)
                raise
            settle_attempt(reservation, result=result)
            return result
    if not os.getenv('CODEPULSE_OLLAMA_MODEL'):
        raise ModelUnavailable('No local coding model is configured.')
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
            from codepulse.usage import reserve_attempt, settle_attempt
            reservation = reserve_attempt(user_id, 'ollama', os.getenv('CODEPULSE_OLLAMA_MODEL'),
                                         prompt, max_tokens, operation_id, 0)
            try:
                result = _generate_locked(prompt, schema=schema, max_tokens=max_tokens,
                                          timeout=timeout, control=control, on_chunk=on_chunk)
            except Exception as error:
                settle_attempt(reservation, error=error)
                raise
            settle_attempt(reservation, result=result)
            return result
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


def _generate_groq(prompt, *, schema=None, max_tokens=500, timeout=30, control=None, on_chunk=None,
                   max_completion_tokens=None, reasoning_effort=None, include_reasoning=None):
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
               'max_completion_tokens': max_completion_tokens or max_tokens, 'temperature': 0.1}
    if reasoning_effort:
        payload['reasoning_effort'] = reasoning_effort
    if include_reasoning is not None:
        payload['include_reasoning'] = include_reasoning
    if schema is not None:
        payload['response_format'] = {'type': 'json_schema', 'json_schema': {
            'name': 'codepulse_structured_response', 'strict': True,
            'schema': _strict_json_schema(schema)}}
    started = time.monotonic()
    try:
        from groq import Groq
        client = Groq(api_key=key, timeout=timeout, max_retries=0)
        response = client.chat.completions.create(**payload)
        text = response.choices[0].message.content
        choice = response.choices[0]
        finish_reason = getattr(choice, 'finish_reason', None)
        if not isinstance(text, str) or not text.strip():
            raise ValueError('empty response')
        if schema is not None:
            try:
                json.loads(text)
            except json.JSONDecodeError as error:
                if finish_reason == 'length':
                    raise ModelUnavailable('AI response was truncated at its token limit.') from error
                raise ModelUnavailable('AI response failed structured JSON validation.') from error
        if control:
            control.check()
        if on_chunk:
            on_chunk(text)
        return {'text': text, 'model': model, 'provider': 'groq',
                'elapsed_seconds': round(time.monotonic() - started, 3),
                'verified': False, 'generated_tokens': getattr(response.usage, 'completion_tokens', None) if response.usage else None,
                'prompt_tokens': getattr(response.usage, 'prompt_tokens', None) if response.usage else None,
                'finish_reason': finish_reason,
                'completion': 'token budget reached' if finish_reason == 'length' else 'complete'}
    except Exception as error:
        if isinstance(error, ModelUnavailable):
            raise
        status = getattr(error, 'status_code', None)
        request_id = getattr(error, 'request_id', None)
        response = getattr(error, 'response', None)
        if response is not None:
            status = status or getattr(response, 'status_code', None)
            headers = getattr(response, 'headers', {}) or {}
            request_id = request_id or headers.get('x-request-id') or headers.get('cf-ray')
        detail = _groq_error_detail(error, key)
        logger.warning('groq_failed status=%s request_id=%s detail=%s type=%s elapsed=%.3f',
                       status or 'none', _safe_request_id(request_id), detail,
                       type(error).__name__, time.monotonic()-started)
        if status == 429:
            raise ModelUnavailable(f'Groq rate limit reached (HTTP 429; request_id={_safe_request_id(request_id)}).') from None
        if status == 401:
            raise ModelUnavailable(f'Groq authentication failed (HTTP 401; request_id={_safe_request_id(request_id)}).') from None
        if status == 403:
            raise ModelUnavailable(f'Groq access denied (HTTP 403; request_id={_safe_request_id(request_id)}): {detail}') from None
        if status == 400:
            raise ModelUnavailable(f'Groq rejected the request (HTTP 400; request_id={_safe_request_id(request_id)}): {detail}') from None
        if status == 404:
            raise ModelUnavailable(f'Groq model not found (HTTP 404; request_id={_safe_request_id(request_id)}): {detail}') from None
        if isinstance(error, (TimeoutError, socket.timeout)) or type(error).__name__ in {'APITimeoutError', 'APITimeoutError'}:
            raise ModelUnavailable('Groq request timed out. Try a shorter request or use Ollama.') from None
        if type(error).__name__ in {'APIConnectionError', 'ConnectError'}:
            raise ModelUnavailable('Groq connection failed. Try again later or use Ollama.') from None
        raise ModelUnavailable(f'Groq inference failed (request_id={_safe_request_id(request_id)}): {detail}') from None


def _safe_request_id(value):
    value = str(value or 'unavailable')
    return value[:120] if all(32 <= ord(char) < 127 for char in value) else 'unavailable'


def _strict_json_schema(schema):
    """Normalize Pydantic/handwritten schemas for Groq strict JSON mode."""
    allowed = {'type', 'properties', 'required', 'additionalProperties', 'items', 'enum', 'anyOf', '$defs', '$ref'}
    def visit(node):
        if isinstance(node, dict):
            normalized = {key: visit(value) for key, value in node.items() if key in allowed and key not in {'properties', '$defs'}}
            if isinstance(node.get('properties'), dict):
                normalized['properties'] = {name: visit(value) for name, value in node['properties'].items()}
            if isinstance(node.get('$defs'), dict):
                normalized['$defs'] = {name: visit(value) for name, value in node['$defs'].items()}
            properties = normalized.get('properties')
            if isinstance(properties, dict):
                normalized['required'] = list(properties)
                normalized['additionalProperties'] = False
            elif normalized.get('type') == 'object':
                normalized['additionalProperties'] = False
            return normalized
        elif isinstance(node, list):
            return [visit(value) for value in node]
        return node
    return visit(schema)


def _groq_error_detail(error, secret):
    body = getattr(error, 'body', None)
    if isinstance(body, dict):
        body = body.get('error', body)
        if isinstance(body, dict):
            body = body.get('message') or body.get('code') or body.get('type')
    detail = str(body or getattr(error, 'message', '') or type(error).__name__)
    detail = detail.replace(secret, '[redacted]').replace('\n', ' ').replace('\r', ' ')
    return detail[:240]
