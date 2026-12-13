"""Offline, code-model embeddings using Hugging Face's built-in architectures."""
import hashlib
import json
import os
from pathlib import Path
import numpy as np


def fingerprint(directory):
    directory = Path(directory)
    files = sorted(p for p in directory.rglob('*') if p.is_file() and p.suffix in {'.json', '.safetensors', '.bin', '.onnx', '.txt', '.model'})
    if not files or not (directory/'config.json').is_file():
        raise ValueError('Provide a complete local model snapshot directory.')
    digest = hashlib.sha256()
    for path in files:
        digest.update(str(path.relative_to(directory)).replace('\\', '/').encode())
        with path.open('rb') as stream:
            while block := stream.read(1024*1024):
                digest.update(block)
    return digest.hexdigest()


class CodeEncoder:
    def __init__(self, directory, max_tokens=512):
        import torch
        from transformers import AutoModel, AutoTokenizer
        self.fingerprint = fingerprint(directory)
        self.directory, self.max_tokens = str(directory), max_tokens
        self.torch = torch
        self.batch_size = 1 if os.getenv('CODEPULSE_RUNTIME_PROFILE') == 'light-ai' else 4
        torch.set_num_threads(1 if os.getenv('CODEPULSE_RUNTIME_PROFILE') == 'light-ai' else 2)
        self.tokenizer = AutoTokenizer.from_pretrained(directory, local_files_only=True, trust_remote_code=False)
        safetensors = any(Path(directory).glob('*.safetensors'))
        if not safetensors:
            # Original CodeBERT is published as a PyTorch state dictionary.
            # Never use the legacy unrestricted pickle loader for these files.
            from packaging.version import Version
            if Version(torch.__version__.split('+')[0]) < Version('2.6'):
                raise RuntimeError('PyTorch 2.6 or newer is required for weights-only state dictionaries.')
        self.model = AutoModel.from_pretrained(directory, local_files_only=True, trust_remote_code=False,
                                               use_safetensors=safetensors, weights_only=True).to('cpu').eval()

    def encode(self, texts, **kwargs):
        batches = []
        control = kwargs.get('control')
        for offset in range(0, len(texts), self.batch_size):
            if control:
                control.check()
            tokens = self.tokenizer(texts[offset:offset+self.batch_size], padding=True, truncation=True,
                                    max_length=self.max_tokens, return_tensors='pt')
            with self.torch.inference_mode():
                hidden = self.model(**tokens).last_hidden_state
                mask = tokens['attention_mask'].unsqueeze(-1)
                pooled = (hidden * mask).sum(1) / mask.sum(1).clamp(min=1)
                pooled = self.torch.nn.functional.normalize(pooled, p=2, dim=1)
            batches.append(pooled.cpu().numpy().astype('float32'))
            if control:
                control.update('retrieval', 20 + int(20 * min(offset+self.batch_size, len(texts))/len(texts)),
                               f'Encoding source shortlist: {min(offset+self.batch_size, len(texts))} of {len(texts)} chunks')
        return np.concatenate(batches) if batches else np.empty((0, self.model.config.hidden_size), dtype='float32')


class OnnxCodeEncoder:
    """CPU-only encoder for an operator-provisioned quantized CodeBERT export.

    The export and tokenizer stay local; this class never downloads weights. It
    intentionally accepts only ONNX Runtime's tensor interface so the normal
    transformer path and its larger memory budget remain unchanged.
    """
    def __init__(self, directory, max_tokens=256):
        import onnxruntime as ort
        from transformers import AutoTokenizer
        directory = Path(directory)
        model_path = next((directory / name for name in ('model.int8.onnx', 'model.quant.onnx', 'model.onnx')
                           if (directory / name).is_file()), None)
        if model_path is None:
            raise ValueError('Quantized CodeBERT requires model.int8.onnx, model.quant.onnx or model.onnx.')
        if model_path.stat().st_size > 220 * 1024 * 1024:
            raise ValueError('ONNX CodeBERT export exceeds the 220 MB local memory budget.')
        self.fingerprint = fingerprint(directory)
        self.tokenizer = AutoTokenizer.from_pretrained(directory, local_files_only=True, trust_remote_code=False)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(model_path), sess_options=options, providers=['CPUExecutionProvider'])
        self.input_names = {item.name for item in self.session.get_inputs()}
        self.max_tokens = max_tokens

    def encode(self, texts, **kwargs):
        control = kwargs.get('control')
        batches = []
        for text in texts:
            if control:
                control.check()
            encoded = self.tokenizer([text], padding=True, truncation=True, max_length=self.max_tokens,
                                     return_tensors='np')
            feeds = {name: np.asarray(value) for name, value in encoded.items() if name in self.input_names}
            outputs = self.session.run(None, feeds)
            hidden = next((np.asarray(value) for value in outputs if np.asarray(value).ndim == 3), None)
            if hidden is None:
                raise ValueError('ONNX CodeBERT output did not contain token embeddings.')
            mask = np.asarray(encoded['attention_mask'], dtype='float32')[..., None]
            pooled = (hidden * mask).sum(1) / np.maximum(mask.sum(1), 1)
            pooled /= np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12)
            batches.append(pooled.astype('float32'))
        return np.concatenate(batches) if batches else np.empty((0, 768), dtype='float32')
