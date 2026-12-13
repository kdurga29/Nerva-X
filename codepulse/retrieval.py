"""Syntax-aware, content-addressed retrieval with optional local semantic embeddings."""
import hashlib
import os
import threading
import logging
import time
import re
from collections import OrderedDict
from functools import lru_cache
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from codepulse_core.engine import index
from codepulse.model_lifecycle import MODEL_LOCK, ModelMemoryUnavailable, require_model_headroom

_vectors = OrderedDict()
_lock = threading.Lock()
logger = logging.getLogger('codepulse.retrieval')


def release_models():
    """Drop weight references between semantic and coding-model phases."""
    with MODEL_LOCK:
        encoder.cache_clear()
        import gc
        gc.collect()


def semantic_window(document, query):
    """Rerank a small relevant window; returned citations still use full chunks."""
    lines=document['text'].splitlines()
    words=set(re.findall(r'[a-z_]{3,}',query.lower()))
    best=max(range(len(lines)),key=lambda i:len(words.intersection(re.findall(r'[a-z_]{3,}',lines[i].lower())))) if lines else 0
    return dict(document,text='\n'.join(lines[max(0,best-2):best+10])[:1000])


def chunks(files):
    symbols, _, _, _ = index(files)
    result = []
    for path, source in sorted(files.items()):
        lines = source.splitlines()
        functions = [s for s in symbols.values() if s['file'] == path]
        covered = set()
        for function in functions:
            start, end = function['line'] - 1, function['end']
            covered.update(range(start, end))
            for offset in range(start, end, 80):
                result.append({'file': path, 'line': offset + 1, 'end': min(end, offset + 80),
                               'symbol': function['id'], 'text': '\n'.join(lines[offset:min(end, offset + 80)])})
        for offset in range(0, len(lines), 40):
            if all(i in covered for i in range(offset, min(offset + 40, len(lines)))):
                continue
            result.append({'file': path, 'line': offset + 1, 'end': min(len(lines), offset + 40),
                           'symbol': None, 'text': '\n'.join(lines[offset:offset + 40])})
        if len(result) > 3000:
            raise ValueError('Repository exceeds retrieval chunk limit (3000).')
    return result


@lru_cache(maxsize=1)
def encoder(model):
    with MODEL_LOCK:
        from codepulse.model_lifecycle import (ollama_model_loaded,
                                               unload_ollama_model_if_loaded)
        if ollama_model_loaded() and not unload_ollama_model_if_loaded():
            raise ModelMemoryUnavailable(
                'Qwen is still resident in Ollama; CodeBERT stayed unloaded to avoid overlapping model memory.'
            )
        backend = os.getenv('CODEPULSE_EMBEDDING_BACKEND', 'transformers').strip().lower()
        require_model_headroom('codebert_onnx' if backend == 'onnx' else 'codebert')
        if backend == 'onnx':
            from codepulse.embeddings import OnnxCodeEncoder
            return OnnxCodeEncoder(model)
        if backend == 'transformers':
            from codepulse.embeddings import CodeEncoder
            return CodeEncoder(model)
        from sentence_transformers import SentenceTransformer
        # Administrators provision model weights explicitly. No request-triggered downloads or remote code.
        instance = SentenceTransformer(model, local_files_only=True, trust_remote_code=False, device='cpu')
        from codepulse.embeddings import fingerprint
        instance.fingerprint = fingerprint(model)
        return instance


def initialize_semantic(load_encoder=True):
    """Load configured native libraries before starting a threaded protocol runtime.

    In particular, Windows FAISS DLL initialization can block when first imported
    after the MCP event loop has started. MCP preloads only this small native
    library; large CodeBERT weights remain request-lazy unless explicitly asked.
    """
    model = os.getenv('CODEPULSE_EMBEDDING_MODEL')
    if not model:
        return False
    try:
        import faiss
        faiss.omp_set_num_threads(1 if os.getenv('CODEPULSE_RUNTIME_PROFILE') == 'light-ai' else 2)
        if load_encoder:
            encoder(model)
        return True
    except (ImportError, OSError, RuntimeError, ValueError):
        return False


@lru_cache(maxsize=4)
def vector_store(path):
    from codepulse.vector_store import VectorStore
    return VectorStore(path)


def semantic_scores(documents, query, model, control=None):
    with MODEL_LOCK:
        return _semantic_scores(documents, query, model, control)


def _semantic_scores(documents, query, model, control=None):
    import faiss
    embedder = encoder(model)
    from codepulse.embeddings import fingerprint
    identity = getattr(embedder, 'fingerprint', None) or fingerprint(model)
    keys = [hashlib.sha256(c['text'].encode()).hexdigest() for c in documents]
    disk = vector_store(os.getenv('CODEPULSE_VECTOR_PATH', './.codepulse/vectors.db'))
    with _lock:
        if control:
            control.check()
        persisted = disk.get(identity, keys)
        missing = {key: documents[i]['text'] for i, key in enumerate(keys) if key not in persisted}
        if missing:
            kwargs = {'control': control} if control and os.getenv('CODEPULSE_EMBEDDING_BACKEND') == 'transformers' else {}
            embeddings = embedder.encode(list(missing.values()), normalize_embeddings=True, convert_to_numpy=True, **kwargs)
            if control:
                control.check()
            if len(embeddings) != len(missing):
                raise ValueError('Embedding count does not match indexed source.')
            disk.put(identity, dict(zip(missing, embeddings)))
            for key, vector in zip(missing, embeddings):
                persisted[key] = vector
        matrix = np.array([persisted[k] for k in keys], dtype='float32')
    store = faiss.IndexFlatIP(matrix.shape[1])
    store.add(matrix)
    if control:
        control.check()
    query_key=hashlib.sha256(('query-v1:'+query).encode()).hexdigest()
    query_disk=vector_store(str(disk.path)+'.queries')
    cached_query=query_disk.get(identity,[query_key])
    if query_key not in cached_query:
        kwargs = {'control':control} if control and os.getenv('CODEPULSE_EMBEDDING_BACKEND')=='transformers' else {}
        cached_query[query_key]=np.asarray(embedder.encode([query],normalize_embeddings=True,**kwargs),dtype='float32')[0]
        query_disk.put(identity,{query_key:cached_query[query_key]})
    vector = np.asarray([cached_query[query_key]], dtype='float32')
    distances, indices = store.search(vector, len(documents))
    scores = np.zeros(len(documents))
    scores[indices[0]] = distances[0]
    return scores


def search(files, query, k=5, control=None):
    started = time.monotonic()
    if control:
        control.update('retrieval', 15, 'Finding relevant source across the repository')
    if not query.strip() or len(query) > 1000 or not 1 <= k <= 20:
        raise ValueError('Provide a question up to 1000 characters and 1–20 results.')
    documents = chunks(files)
    if not documents:
        return [], {'mode': 'keyword baseline', 'semantic_available': False}
    try:
        matrix = TfidfVectorizer(token_pattern=r'(?u)\b\w+\b', max_features=20000).fit_transform(
            [c['text'] + ' ' + (c['symbol'] or '') for c in documents] + [query])
        lexical = cosine_similarity(matrix[-1], matrix[:-1]).ravel()
    except ValueError:
        lexical = np.zeros(len(documents))
    scores = lexical.copy()
    info = {'mode': 'keyword baseline', 'semantic_available': False, 'total_chunks': len(documents)}
    model = os.getenv('CODEPULSE_EMBEDDING_MODEL')
    if model:
        try:
            # Cold full-repository encoding blocked Requests investigations for
            # minutes. Rerank a bounded lexical shortlist, not every source chunk.
            candidates = np.argsort(-lexical, kind='stable')[:12]
            shortlist = [semantic_window(documents[i],query) for i in candidates]
            if control:
                control.update('retrieval', 20, f'Semantic reranking of {len(shortlist)} relevant chunks ({len(documents)} indexed)')
            semantic = semantic_scores(shortlist, query, model, control=control) if control else semantic_scores(shortlist, query, model)
            scores = .45 * lexical
            scores[candidates] += .55 * np.maximum(semantic, 0)
            info.update(mode='semantic + keyword + dependencies', semantic_available=True,
                        embedding_model=model, semantic_candidates=len(shortlist),
                        semantic_window='At most 1000 characters around a lexical match per candidate; full source remains available.',
                        semantic_scope='Lexical shortlist of at most 12 chunks; not full-repository semantic recall.')
        except ModelMemoryUnavailable as error:
            info['warning'] = str(error)
        except (ImportError, OSError, RuntimeError, ValueError):
            info['warning'] = 'Local embedding model unavailable; keyword baseline used.'
        finally:
            # Keep the content-addressed FAISS index, not a 500 MiB in-memory
            # transformer. The next semantic request loads it on demand again.
            release_models()
    # Boost immediate graph neighbors of the strongest evidence, without inventing relationships.
    symbols, graph, _, _ = index(files)
    leading = {documents[i]['symbol'] for i in np.argsort(-scores, kind='stable')[:3] if scores[i] > 0}
    neighbors = {callee for caller, callees in graph.items() for callee in callees if caller in leading}
    neighbors.update(caller for caller, callees in graph.items() if callees.intersection(leading))
    for i, document in enumerate(documents):
        if document['symbol'] in neighbors:
            scores[i] += .05
    # A qualified function name is a stronger signal than lexical overlap.
    # For example, Flask.dispatch_request must resolve to the implementation
    # symbol before test_dispatch_request or other similarly named functions.
    qualified = re.findall(r'(?<!\w)[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+', query)
    exact_symbols = {symbol for token in qualified for symbol in symbols
                     if symbol == token or symbol.endswith('.' + token)}
    exact_documents = [i for i, document in enumerate(documents) if document['symbol'] in exact_symbols]
    ranked = list(dict.fromkeys(exact_documents + list(np.argsort(-scores, kind='stable'))))
    selected = ranked[:k]
    info['elapsed_seconds'] = round(time.monotonic()-started, 3)
    logger.info('retrieval_complete chunks=%s semantic_candidates=%s semantic=%s elapsed=%.3f',
                len(documents), info.get('semantic_candidates', 0), info['semantic_available'], time.monotonic()-started)
    return [dict(documents[i], score=round(float(scores[i]), 5)) for i in selected if scores[i] > 0], info
