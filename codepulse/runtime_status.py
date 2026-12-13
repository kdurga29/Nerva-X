"""Bounded capability probes; never loads weights or performs inference."""
import importlib.util
import json
import os
import threading
import time
import urllib.request
from pathlib import Path

_lock=threading.Lock()
_cached={}


def capabilities():
    model=os.getenv('CODEPULSE_OLLAMA_MODEL','')
    from codepulse.inference import _groq_key
    groq_key=bool(_groq_key())
    groq_model=os.getenv('CODEPULSE_GROQ_MODEL','openai/gpt-oss-120b')
    embedding=os.getenv('CODEPULSE_EMBEDDING_MODEL','')
    profile=os.getenv('CODEPULSE_RUNTIME_PROFILE','custom')
    autostart=os.getenv('CODEPULSE_OLLAMA_AUTOSTART')=='1'
    key=(model,embedding,profile,autostart,groq_key,groq_model,os.getenv('CODEPULSE_AI_PROVIDER'),os.getenv('CODEPULSE_SANDBOX_VALIDATED'),os.getenv('CODEPULSE_RUNNER_IMAGE'),os.getenv('CODEPULSE_DOCKER_BACKEND'))
    with _lock:
        saved=_cached.get(key)
        if saved and time.monotonic()-saved[0]<10:return dict(saved[1])
    available=False
    if model:
        try:
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open('http://127.0.0.1:11434/api/tags',timeout=1) as response:
                payload=json.loads(response.read(1000000))
                available=any(item.get('name')==model or item.get('model')==model for item in payload.get('models',[]))
        except (OSError,ValueError):pass
    on_demand = bool(model and profile=='light-ai' and autostart)
    from codepulse.sandbox import require_validation
    sandbox=False
    if os.getenv('CODEPULSE_SANDBOX_VALIDATED')=='1':
        try:require_validation();sandbox=True
        except RuntimeError:pass
    semantic=bool(embedding and Path(embedding).is_dir() and (Path(embedding)/'config.json').is_file()
                  and importlib.util.find_spec('faiss') and importlib.util.find_spec('transformers'))
    from codepulse.inference import configured_provider
    provider=configured_provider()
    result={'profile':profile,
            'sandbox_available':sandbox,'local_model_configured':bool(model),
            'local_model_available':available or on_demand,'semantic_provisioned':semantic,
            'groq_configured':groq_key,'ai_provider':provider or 'none',
            'ai_external_processing':provider == 'groq',
            'candidate_approval_required':True,'host_execution':False,
            'ai_repairs':'experimental; mandatory unchanged-test verification',
            'semantic_status':'Provisioned; encoding checked per request' if semantic else 'Unavailable or not configured',
            'groq_status':('Configured; source excerpts and prompts are sent to Groq per request' if groq_key else 'Unavailable or not configured'),
            'local_model_status':('Service and configured model available; inference checked per request' if available else
                                  'Configured for on-demand startup; service/model availability is checked on request' if on_demand else
                                  'Unavailable or not configured')}
    with _lock:
        _cached.clear();_cached[key]=(time.monotonic(),dict(result))
    return result
