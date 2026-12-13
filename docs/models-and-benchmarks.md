# Local models and reproducible benchmarks

The existing project and approved frontend remain in place. All resources are free; nothing was published or deployed. **Post-recovery acceptance:** Docker, Redis and Ollama are healthy; the complete Python suite passes 98/98 with zero skips, and the actual AI production-browser workflow passes. [Current delivery](./implementation-report.md). No completed training experiments were repeated. Both fresh public tqdm model repairs failed; the separately supplied published reference fix passes unchanged Docker tests. The Ollama service currently runs as the unprivileged durga account; the proposed dedicated-account migration below has not been performed.

Hardware inspected before downloads: Ryzen 5 5500U (6 cores/12 threads), 6,280,384,512 bytes RAM (~5.85 GiB), integrated Radeon without CUDA, initially ~84 GB free disk. Tested CPU PyTorch/PyG, Transformers, FAISS and XGBoost versions are in [ML constraints](../requirements-ml-tested.txt).

Existing WSL2 Ubuntu 24.04 hosts Docker Engine 29.1.3, Redis 7.0.15 and Ollama 0.40.19. Docker uses user namespace remapping, seccomp and cgroup v2. Ollama binds loopback with cloud disabled, one loaded model/request and 4,096-token context. The selected CPU model is `qwen2.5-coder:1.5b-instruct-q4_K_M`, 986,062,089 bytes, digest `d7372fd828518a4d38b1eb196c673c31a85f2ed302b3d1e406c4c2d1b64a0668`. The 398 MB 0.5B model was measured and had poorer repair quality. Ollama archive SHA-256: `8eb99f9dd91c82f4c51a2c891415bfbdf07bd43f627d82514c47dfd613d2070f`.

Run memory-intensive workloads sequentially on this machine. Inference permits 180 seconds and the frontend proxy 240 seconds. WSL recovery may be necessary under memory pressure. Start the existing application after local services are healthy:

```powershell
.venv/Scripts/python.exe run.py --local-integrations
npm run dev
```

The opt-in development profile enables actual local CodeBERT, model inference, Redis and the attested default Docker image. It holds a WSL helper open for the API lifetime. Normal `run.py` remains available. The pre-existing application server was not restarted automatically. Execution fails closed when attestation changes or expires after seven days.

After Windows recovery, finish the approved persistent local service setup and check health before launching the profile:

```powershell
wsl -d Ubuntu -u root -- sh scripts/configure-local-services.sh
wsl -d Ubuntu -u root -- systemctl restart codepulse-ollama
wsl -d Ubuntu -u root -- systemctl start docker redis-server
wsl -d Ubuntu -- systemctl is-active codepulse-ollama docker redis-server
```

The service script copies already downloaded weights to an unprivileged dedicated account, preserving originals. This remains an optional account-hardening procedure; it was not executed in the recovery validation. The currently enabled service uses the unprivileged durga account and passed actual inference/browser tests. [Measured service configuration](./benchmarks/recovered-services.json).

## Genuine semantic retrieval

### ₹0 / Render 512 MB feasibility

The checked-in transformer CodeBERT snapshot is approximately 499 MB and the existing PyTorch path requires a measured 1024 MiB free-RAM gate plus 2048 MiB commit headroom. It is therefore not suitable for a 512 MB Render service. No hosted embedding provider is enabled: current Hugging Face free-user inference is limited monthly credit and then pay-as-you-go, while the existing Groq integration is used for generation rather than embeddings. See the current [Hugging Face pricing documentation](https://huggingface.co/docs/inference-providers/en/pricing).

CodePulse now supports an operator-provisioned, quantized CPU ONNX export through `CODEPULSE_EMBEDDING_BACKEND=onnx`. Install the optional dependencies from `requirements-semantic-onnx.txt`, provide a local `model.int8.onnx`, `model.quant.onnx`, or `model.onnx` plus tokenizer files, and keep the export under 220 MB. Loading is refused unless measured free RAM is at least 320 MiB and free commit is at least 512 MiB; missing runtime, missing weights, oversized exports, or low memory fall back to keyword retrieval. Render keeps semantic inference disabled unless these artifacts are separately provisioned, so it cannot claim CodeBERT quality on the free instance.

CodeBERT revision `3b0952feddeffad0063f274080e3c23d75e7eb39` is under [the local model directory](../models/codebert-base/) (~499 MB weights). Configure the transformers backend and absolute model path. Actual normalized vectors, FAISS and SQLite persistence passed HTTP and MCP checks. No remote model code or request-time downloads are enabled.

```powershell
.venv/Scripts/python.exe -m scripts.validate_semantic models/codebert-base
```

[Eight manual Requests probes](./benchmarks/semantic-runtime.json): keyword and hybrid both recall@5 0.625, MRR@5 0.5417. The existing held-out impact benchmark reports static-distance AP 0.3006 across repository rotations; these are separate tasks and must not be combined into a semantic-accuracy claim. No new ONNX accuracy claim is made until an actual quantized export is provisioned and evaluated on held-out queries.

## Actual regression data and training

[BugsInPy](https://github.com/soarsmu/BugsInPy) revision `11c5f1eea954a42132cfd06bf257766a7963e0fd`: nine bug pairs (1–3 for PySnooper, tqdm and Cookiecutter), 4,792,569 source-archive bytes. [Input revisions/hashes](./benchmarks/bugsinpy-inputs.json) and [actual paired executions](./benchmarks/bugsinpy-executions.json) are retained. Trusted historical dependencies are pinned in [the benchmark Dockerfile](../Dockerfile.benchmark).

Fixed and buggy revisions run against the same fixed test tree and fixtures, exclusively inside attested Docker. This is reverse fix replay, not original forward bug introduction. No imported repository setup code runs on the host.

```powershell
$env:CODEPULSE_DOCKER_BACKEND='wsl'
$env:CODEPULSE_SANDBOX_VALIDATED='1'
$env:CODEPULSE_RUNNER_IMAGE='sha256:336d774f071f66cd9c5456c896b5e0d80b8f8f09504af458e9986f8a554fe07d'
.venv/Scripts/python.exe -m scripts.acquire_bugsinpy --bugs 1 2 3
.venv/Scripts/python.exe -m scripts.record_bugsinpy --bugs 1 2 3
.venv/Scripts/python.exe -m codepulse_core.compare_models datasets/prepared models/realworld-comparison --epochs 80
```

Run [containment validation](../scripts/validate_sandbox.py) before imported execution; a rebuilt image needs its own attestation. Acquisition needs network access; replay does not. The host runs only trusted CodePulse orchestration and numerical training.

Actual replay produced **eight usable graphs, 191 function observations and 45 positives**. PySnooper bug 3 failed collection and was excluded. Only unchanged mapped tests passing at baseline and observed at both revisions become labels. Skips, baseline failures and mismatched inventories are excluded. Parametrized cases aggregate to function labels. Non-reproducing published triggers are not manufactured into positives.

Seed-42 repository separation: train tqdm 116 observations/41 positives; validation PySnooper 60/3; held-out Cookiecutter 15/1. Actual GraphSAGE, GAT and GCN training ran for 80 epochs with validation-selected checkpoints. All conventional/GNN comparisons assert identical held-out identities, labels and partitions and retain dataset/checkpoint hashes, predictions, runtime and classification/ranking metrics. Numerical graphs load without pickle; no production model was promoted.

Held-out AP: static 0.0909; logistic 0.1667; histogram boosting 0.0909; XGBoost 0.1667; GraphSAGE 0.2500; GAT 0.1000; GCN 0.2500. All recovered the single held-out failure at half-test budget. This tiny pilot establishes **no generalization or superiority**. Duration savings are selected observed per-test duration estimates, not measured whole-suite speedup. [Complete comparison](./benchmarks/realworld-model-comparison.json).

The original controlled fixture remains learned AP 0.5222 versus static 0.6063. Three constant features, opposite labels for three identical feature-vector groups and cross-change score inversions explain that fixture's deficit. [Diagnosis](./benchmarks/ranker-diagnosis.json). Fresh preparation fixes churn, dependent counts, invalid labels/durations, duplicate changes and edited-test leakage. Old observations were not silently rewritten.

## Actual model patches and investigations

The model selects bounded read-only source/dependency/test actions; actual observations feed a cited answer. Candidate generation uses exact unique AST-statement edits and syntax checks. No model-to-shell interface exists. Prose remains an unverified hypothesis; citations do not establish factual reasoning.

Approved candidates run actual baseline/changed/corrected revisions. Verification requires identical nonempty unchanged-test inventories, passing baseline, a reproduced regression and fully passing corrected tests. Real generated controlled-fixture patches passed the authenticated API: [evidence](./benchmarks/application-ai-workflow.json). This establishes integration, not public-repository repair accuracy.

[Public tqdm repair evidence](./benchmarks/llm-patch-verification.json) retains actual rejected/failed candidates and outcomes; its `verified` field records the measured result. No manually corrected code is represented as model output. A diagnostic hypothesis is supplied, so this is guided repair, not autonomous root-cause evaluation.

## Expanded repository rotations

```powershell
.venv/Scripts/python.exe -m scripts.evaluate_repository_rotations datasets/prepared models/repository-rotations --epochs 80
```


All **six** train/validation/test assignments across the three repositories were selected before evaluation and executed, with fixed training seed 42 and **80 epochs for each of 18 GNN fits**. The complete common comparison asserts matching held-out identities/labels/partitions for conventional ML and all GNNs. Actual elapsed time: **60.68 seconds**, including the six comparison runs in one process. Split seeds, raw predictions, metrics and checkpoint hashes are retained in [the expanded comparison](./benchmarks/repository-rotation-comparison.json).

| Model | Macro AP across six assignments | Min–max AP |
| --- | ---: | ---: |
| static_distance | 0.3006 | 0.0909–0.6944 |
| logistic | 0.3261 | 0.1167–0.7166 |
| gradient_boosting | 0.2704 | 0.0850–0.7303 |
| xgboost | 0.1811 | 0.0500–0.3534 |
| sage | 0.4664 | 0.2500–0.7417 |
| gat | 0.4268 | 0.0909–0.7109 |
| gcn | 0.4385 | 0.0909–0.7384 |

Every repository is held out twice (different train/validation roles), so test partitions now include tqdm's 116 observations/41 positives and PySnooper's 60/3, in addition to Cookiecutter's 15/1. **The same 191 observations / 45 positives are reused; these are not six independent datasets or new regression labels.** Only three projects/eight usable paired graphs are available. No architecture selection, production promotion, confidence interval or statistically supported superiority claim follows. More distinct repositories and independent regression pairs remain necessary. No new acquisition/replay or completed training experiments were repeated after recovery; imported code still runs only in attested Docker.


## Expanded initialization-sensitivity evaluation

All six repository assignments and training seeds **42, 43, 44** were declared before evaluation. Completed **54 actual GNN fits at 80 epochs**, alongside conventional/static models on identical held-out identities. Actual elapsed time **207.93 seconds**. [All predictions, partitions, seed results and checkpoint hashes](./benchmarks/training-seed-comparison.json).

| Model | Mean AP over assignments/seeds | Min–max individual AP |
| --- | ---: | ---: |
| static_distance | 0.3006 | 0.0909–0.6944 |
| logistic | 0.3261 | 0.1167–0.7166 |
| gradient_boosting | 0.2704 | 0.0850–0.7303 |
| xgboost | 0.1811 | 0.0500–0.3534 |
| sage | 0.4246 | 0.2000–0.7751 |
| gat | 0.4277 | 0.0909–0.7440 |
| gcn | 0.4308 | 0.0909–0.7433 |

These are **the same 191 unique observations / 45 positives and three projects**, reused across assignments and initializations. Ranges describe sensitivity, not confidence intervals or new labels. No best seed/architecture was selected using test results; no model was promoted.

```powershell
.venv/Scripts/python.exe -m scripts.evaluate_training_seeds datasets/prepared models/training-seed-evaluation --epochs 80
```
