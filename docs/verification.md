# Verification and reproduction

## Final live runtime validation — 2026-12-06

[Six former live skips now pass](benchmarks/final-runtime-six-tests.json) with actual Redis, configured 1.5B Ollama and pinned Docker execution. This focused run did not repeat the complete suite, frontend work or training. [Services](benchmarks/final-runtime-services.json), [security/deployment review](production-readiness.md).

Keep Ubuntu available during checks, for example `wsl.exe -d Ubuntu --exec cat` in a dedicated terminal; close it afterward. Existing services start with the guest. Do not reset/unregister WSL or alter disks. Initial guest startup took about 28 seconds. Inspect memory before loading models.

The measured resource-efficient alternative runs **one command to completion at a time**, without the UI/build or CodeBERT alongside inference:

```powershell
# Existing CodePulse root and installed .venv:
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
$env:MKL_NUM_THREADS='1'
$env:HF_HUB_OFFLINE='1'
$env:TRANSFORMERS_OFFLINE='1'
$env:CODEPULSE_EMBEDDING_MODEL=''
$env:CODEPULSE_TEST_REDIS_URL='redis://127.0.0.1:6379/15'
$env:CODEPULSE_VALIDATE_RUNTIME='1'
$env:CODEPULSE_DOCKER_BACKEND='wsl'
$env:CODEPULSE_SANDBOX_VALIDATED='1'
$env:CODEPULSE_RUNNER_IMAGE='sha256:65051a60627046a8af05453554cfb6df6538aec1c8e593ea904a95acaedcf17d'
$env:CODEPULSE_OLLAMA_MODEL='qwen2.5-coder:1.5b-instruct-q4_K_M'

.venv/Scripts/python.exe -m scripts.validate_sandbox $env:CODEPULSE_RUNNER_IMAGE --output docs/benchmarks/local-sandbox-check.json
.venv/Scripts/python.exe -m pytest tests/test_redis_runtime.py tests/test_durable_worker.py -q
.venv/Scripts/python.exe -m pytest tests/test_runtime_integrations.py::test_actual_isolated_differential_verification -q
# Patch first with its existing 180-second model budget, then warm investigation:
.venv/Scripts/python.exe -m pytest tests/test_runtime_integrations.py::test_actual_authenticated_generated_patch_approval_and_tests -q
.venv/Scripts/python.exe -m pytest tests/test_runtime_integrations.py::test_actual_agentic_inference_uses_tools_and_citations -q
```

These require the preprovisioned runner/model and fresh policy/daemon/image attestation; flags alone do not authorize execution. Tests retain their assertions and delete only their own Redis keys/namespaces. A logging-only observer in the measured patch run recorded real generation without replacing output or changing return values. Historical outputs were preserved; fresh files use `final-runtime-*` and `final-live-*` names.

After inference, unload the model through Ollama's loopback API (`POST /api/generate`, JSON `{"model":"qwen2.5-coder:1.5b-instruct-q4_K_M","keep_alive":0}`) or wait for keep-alive expiry. Run semantic validation separately. The 0.5B model passed real investigation but **its repair was rejected**; it is not a validated repair replacement. The 1.5B result is a controlled fixture, not public-repository accuracy evidence.

Fifty-eight security/configuration contracts passed across `test_production_configuration`, `test_platform`, `test_release_grounding`, `test_sandbox`, `test_workflow_controls` and `test_candidate_edits`. Filelock 4.2.4 advisory findings led to the 4.3.0 constraint; pip compatibility, cross-process locking and actual CodeBERT/FAISS pass afterward. PyPI tooling could not audit the custom torch CPU wheel. Host/container OS, multi-tenant and sustained-load certification remain open.

Frontend source hashes remained identical. Application servers were left stopped to conserve memory; earlier rendered-frontend/startup results below are historical checks of the preserved UI.

## Local startup — 2026-12-06

### OAuth configuration (optional)

Email/password registration, login and one-time recovery-code password reset work without OAuth or an email service. To enable provider sign-in, provision Google, Microsoft Entra and/or GitHub OAuth web-application credentials in the backend environment using the names in `.env.example`. Set `CODEPULSE_PUBLIC_BASE_URL` to the browser-visible origin and register the exact callback URIs shown there. Never put client secrets in frontend variables or source control. The API reports only which providers are configured; it does not return credential values. The authorization-code flow uses PKCE, a signed short-lived state cookie and server-side token validation. OAuth registration follows the production public-registration setting, and existing accounts are linked only when a provider asserts a verified email. A migration adds the provider identity table; run the normal ordered migration with the migration owner before restarting an existing production database. Live external-provider callbacks remain unverified until real credentials are supplied; email reset does not use SMTP.

The correct ASGI module is `codepulse.api:app`, with the repository root as working directory and `.venv/Scripts/python.exe` as interpreter. The old `uvicorn web_api:app` invocation cannot import a module in this workspace. Dependency verification reports no broken requirements.

```powershell
# Project root: C:/Users/dmbbs/Downloads/CodePulse
npm.cmd run build
npm.cmd run app -- --postgres
# In a separate terminal, inspect both services:
npm.cmd run app:check
```

The existing prepared PostgreSQL cluster is started/reused without changing roles or original data. Use `npm.cmd run app` for SQLite development, or `npm.cmd run app:dev` for the Next.js development server. Website: http://127.0.0.1:3000; API: http://127.0.0.1:8000. The supervisor refuses occupied foreign ports and duplicate supervisors; Ctrl+C stops only its own API/frontend tree. Production rewrites target port 8000 at build time.

Validation was run sequentially:

```powershell
.venv/Scripts/python.exe -m scripts.validate_sequential
npm.cmd run typecheck
npm.cmd run build
# With the local app already running; avoids another API/build:
$env:CODEPULSE_E2E_EXISTING='1'
npm.cmd run test:e2e
$env:CODEPULSE_BROWSER_REPORT='docs/benchmarks/completion-requests-browser.json'
node scripts/validate_release_browser.mjs
.venv/Scripts/python.exe -m scripts.check_completion_services
```

The sequential wrapper runs every test file in a fresh process and reports opt-in skips and memory-blocked batches explicitly. Fresh isolated GNN, semantic CodeBERT/FAISS, semantic MCP and PostgreSQL results supplement the initial run; [the aggregate](benchmarks/completion-summary.json) counts each test once. Six live Redis/Ollama/Docker tests remain unavailable; never interpret their existing opt-in skips as successful runtime acceptance. The source-only browser workflow does not claim real inference. See the [current report](implementation-report.md) and [screenshots](screenshots/completion/).

The build command limits the Node heap to 1024 MiB, native compiler threads to one and Next page workers to one. Do not run builds alongside model tests. The optional `--integrations` startup requires at least 1024 MiB free physical RAM and 3072 MiB commit headroom on Windows; service availability and inference still need separate checks. No WSL distributions or disks are deleted, reset or unregistered.

The sections below are historical evidence.


## Latest continuation — 2026-12-03

Current Ubuntu/Redis/Ollama service checks fail; release remains blocked. [Current optional suite](./benchmarks/release-complete-suite.json), [current report](./implementation-report.md). Runtime failures were not skipped or mocked. The earlier results below are historical.

```powershell
# Prepare only this project's loopback PostgreSQL using installed software:
.venv/Scripts/python.exe -m scripts.configure_production_database
.venv/Scripts/python.exe -m scripts.validate_production_backup

# Current limited profile: PostgreSQL + source retrieval, no fake AI:
.venv/Scripts/python.exe run.py --postgres
npm.cmd run start

# After Ubuntu/services and Docker attestation genuinely recover:
.venv/Scripts/python.exe run.py --local-integrations --postgres
# Production services run the durable supervisor separately with identical DB/Redis settings:
.venv/Scripts/python.exe -m codepulse.worker

node scripts/validate_release_browser.mjs
.venv/Scripts/python.exe -m scripts.validate_release_load
.venv/Scripts/python.exe -m scripts.profile_source_retrieval
```

Credential profiles are ignored and ACL-restricted; never print them. PostgreSQL setup copies SQLite only into an empty target and never overwrites existing target data. The backup check restores only to its fresh random database and removes that database/plaintext afterward. DPAPI requires operator keys; external recovery is not certified.

Frontend standalone output targets API port 8000 and website port 3000. Nonced CSP uses dynamic rendering. The real Requests browser script creates/deletes only its own project, verifies CSP and source/analysis/settings, and explicitly does not claim unavailable AI. Bounded repair tasks require approval, identical selected tests and attested Docker execution; no new successful public model repair is recorded.

## Historical results — through 2026-12-02

Historical post-recovery acceptance: **103 Python tests passed, 0 failed, 0 errors, 0 skipped**. [Historical aggregate](./benchmarks/workspace-complete-suite.json). All four former runtime failures passed then; they do not establish today's service availability.

Fresh production frontend browser results: **3 platform scenarios passed** and **1 actual AI scenario passed**. The latter uses actual Ollama generation, model-selected investigation/citations, Redis, approval and Docker differential verification. [Platform JUnit](./benchmarks/recovered-platform-browser.xml), [AI JUnit](./benchmarks/recovered-browser-browser.xml), [actual workflow](./benchmarks/browser-runtime.json). Both runs rebuilt for isolated API/frontend ports 8010/3010 and used unique test databases.

## Reproduce acceptance sequentially

Use the existing virtual environment and healthy Ubuntu services; both pinned runner images require current containment attestations. The wrapper keeps WSL alive for each acceptance command. It enables the live runtime and semantic flags, uses dedicated Redis test database 15 and runs the complete suite against a temporary PostgreSQL cluster. All heavyweight test files execute in separate processes; none are omitted.

```powershell
.venv/Scripts/python.exe -m scripts.resume_validation probe
.venv/Scripts/python.exe -m scripts.resume_validation four
.venv/Scripts/python.exe -m scripts.resume_validation suite
.venv/Scripts/python.exe -m scripts.resume_validation browser
.venv/Scripts/python.exe -m scripts.resume_validation platform
npm.cmd run typecheck
```

The suite wrapper uses the existing PostgreSQL 18 installation at C:/Program Files/PostgreSQL/18/bin. Adapt that explicit path on another machine. The GNN tests use synthetic test fixtures; completed 80-epoch training experiments were not repeated.

Containment must precede imported execution. [Modern](./benchmarks/recovered-sandbox-modern.json) and [historical image](./benchmarks/recovered-sandbox-benchmark.json) pass fresh read-only/network/privilege/resource/timeout/OOM/cleanup probes. Attestation remains bound to daemon, policy, pinned image and expiry.

## Startup commands verified locally

Installed Next.js 16.4.6 and Node 24.18.0; Python 3.13.3 and FastAPI 0.165.0.

```powershell
# Backend, in one terminal:
.venv/Scripts/python.exe run.py
# Or, after local service/attestation checks:
.venv/Scripts/python.exe run.py --local-integrations

# Frontend, in another terminal:
npm.cmd run dev

# To exercise the production frontend locally:
$env:CODEPULSE_API_URL='http://127.0.0.1:8000'
npm.cmd run build
npm.cmd run start
```

Default backend/frontend ports are 8000/3000, bound to loopback. Backend can use --port; frontend development/production commands accept -- --port. Dedicated probes used 8020/3020 to avoid interfering with existing ports. [Backend health](./benchmarks/recovered-api-startup.json), [local-profile health/readiness](./benchmarks/recovered-local-profile-startup.json), [Next development](./benchmarks/recovered-next-dev-startup.json), [final build](./benchmarks/recovered-final-build.log).

The production launcher runs generated standalone/server.js after copying static assets, as required by the installed Next.js standalone guide. API rewrite targets are compiled at build time. Production browser builds target port 8010; the final delivery build was restored to the ordinary port-8000 target. Final standalone startup returns HTTP 200 and proxies API health successfully. [Production startup evidence](./benchmarks/recovered-next-production-startup.json). The existing theme and project structure are preserved; Source Assistant and analysis-result behavior were corrected after manual testing.

## tqdm and production scope

Two fresh bounded guided model attempts failed unchanged tqdm regression tests. [Measured attempts](./benchmarks/llm-patch-verification.json), [earlier attempts](./benchmarks/tqdm-repair-before-recovery.json). The independently supplied published return-statement fix passes actual Docker verification and preserves signature/test inventory. [Reference evidence](./benchmarks/recovered-tqdm-reference.json). This establishes the reference correction, not model-generated public repair success.

Fresh npm/Python advisory audits, dependency compatibility, PostgreSQL restore and configuration-only Compose validation pass within the qualifications in [production readiness](./production-readiness.md). Public production approval remains open. Nothing was published or deployed.

Earlier unavailable-runtime failures and WSL diagnosis remain historical evidence in [engineering validation](./engineering-validation.md) and [disk-lock diagnosis](./wsl-disk-lock-diagnosis.md); they do not describe current availability.


## Manual workspace regression acceptance (2026-12-02)

The final production build, typecheck and diagnostics pass. Standalone Playwright Chromium ran actual imported Requests (nine checks), a new empty-vector-cache Requests investigation (81.155 seconds), and the published tqdm pair (seven checks). The platform suite passes three scenarios. These use real CodeBERT/Ollama answers; no mocked AI acceptance responses. Real cancellation, timeout, progress, checkbox alignment, pagination, repository-wide questions, source/history/export/comparison and Fix Studio UI were exercised. See the [delivery report](./implementation-report.md), [Requests checks](./benchmarks/workspace-browser-validation.json), [cold-cache checks](./benchmarks/requests-cold-browser.json), [public checks](./benchmarks/public-repository-workspace.json) and [platform JUnit](./benchmarks/workspace-platform-browser.xml).

Reproduce these workspace checks against the running local profile with the scripts below. They create their own validation data; public validation deletes only its own project. Registration is rate limited; CODEPULSE_VALIDATION_EMAIL may name an existing validation account created by these scripts. Do not use a personal account with the fixed validation password.

```powershell
node scripts/validate_workspace_browser.mjs
node scripts/validate_public_repository_workspace.mjs
```

The final guided public model request produced a candidate (HTTP 201), but it removed enumeration and remains incorrect/unverified. The public revision pair also changes selected tests, so verification correctly refuses to execute it. This is workflow/safety acceptance, not a successful public repair. Generated prose contains factual errors and remains labeled unverified. Investigation tasks are temporary, in-process and cooperate with cancellation; deployment gates remain open. The running application is available at http://127.0.0.1:3000 with FastAPI on port 8000.
## Current local validation status (2026-12-13)

The focused Regression Lab/security/mapping run passes **66 tests** when supplied a test-only `AUTH_BACKEND_SECRET`. The remaining full-runtime failures are environment availability failures, not skipped security checks:

- `tests/test_durable_worker.py` and `tests/test_redis_runtime.py::test_actual_redis_shared_rate_limit_and_ttl`: local Redis at `127.0.0.1:6379` timed out.
- `tests/test_runtime_integrations.py::test_actual_agentic_inference_uses_tools_and_citations`: Ollama disconnected before completing inference.
- `tests/test_runtime_integrations.py::test_actual_isolated_differential_verification`: the Docker attestation was stale or mismatched.
- `tests/test_runtime_integrations.py::test_actual_authenticated_generated_patch_approval_and_tests`: sandbox capability was unavailable because the current attestation was not valid.

These runtime checks remain unverified until the operator starts the local Redis/Ollama services and runs `scripts/validate_sandbox.py` against the pinned image. Render remains intentionally unable to execute imported code; `CODEPULSE_SANDBOX_VALIDATED=0` and `CODEPULSE_SANDBOX_MODE=disabled` are enforced in [render.yaml](../render.yaml).
