# Nerva X

Nerva X analyzes how source changes propagate through functions, dependencies, and tests. It supports repository snapshots, impact analysis, evidence-backed source retrieval, candidate patches, and isolated verification when an attested runner is provisioned.

## Architecture

- **Frontend:** Next.js 16 App Router, React 19, TypeScript, Three.js/React Three Fiber, Zustand.
- **Backend:** FastAPI, SQLAlchemy, SQLite for local development, PostgreSQL for production.
- **Authentication:** Auth.js with Google/GitHub OAuth and encrypted JWT sessions. The browser never supplies the backend identity; the Next.js server proxy signs a short-lived internal token and FastAPI validates its HS256 signature, issuer, audience, expiry, provider, and subject.
- **Analysis:** deterministic Python/TypeScript dependency analysis, optional local CodeBERT/FAISS retrieval and Ollama inference, optional Redis workers, and an attested Docker runner for generated-test execution.
- **Repository integration:** public GitHub import is separate from authentication and treats imported source as data.

## Run locally

Use the existing project virtual environment and install dependencies once:

```powershell
.venv/Scripts/python.exe -m pip install -r requirements.txt
npm.cmd ci
```

Copy [.env.example](.env.example) to an ignored local environment file and set `AUTH_SECRET`, a separate `AUTH_BACKEND_SECRET`, `NEXTAUTH_URL`, and the existing Google/GitHub OAuth application IDs and secrets. Production frontend startup fails closed unless these variables and an HTTPS `CODEPULSE_API_URL` are present. GitHub OAuth requests `read:user user:email`; only verified GitHub email evidence can link a new identity to an existing account, while existing stored OAuth identities remain valid.

Production Python services install the reviewed exact pins in [`requirements.lock`](requirements.lock); regenerate it with `pip-compile` and run `pip-audit -r requirements.lock` before dependency updates.

Start development:

```powershell
npm.cmd run app:dev
```

Open <http://127.0.0.1:3000>. The default local API uses SQLite and retrieval-only analysis; it does not execute imported source or load AI models. For a production-style local build:

```powershell
$env:CODEPULSE_NODE_MAX_OLD_SPACE_SIZE='4096'
npm.cmd run build
npm.cmd run app
```

Use `npm.cmd run app:check` to check an already-running API, readiness, and frontend proxy. PostgreSQL, Redis, Ollama, and Docker execution require separately provisioned local services and are not started implicitly by this documentation.

The default profile is the supported lightweight non-AI start. For the laptop-friendly on-demand AI profile:

```powershell
npm.cmd run app:light-ai
```

Run `npm.cmd run build` before the first launch. This starts FastAPI with SQLite and the standalone production Next.js frontend (no HMR), without a Redis worker, PostgreSQL, Docker or model weights loaded. It has a startup gate of **768 MiB free RAM and 2048 MiB commit headroom**. The first semantic retrieval loads the existing CodeBERT snapshot and FAISS index on demand; the transformer is released after that retrieval. The first explanation/agentic/patch request starts the provisioned loopback Ollama service only then and loads the configured Qwen model. A process-wide lock serializes CodeBERT and Qwen across the API, worker and MCP processes. Model quality settings remain unchanged (CodeBERT architecture/pooling, Qwen 4096 context); the light profile reduces CodeBERT batch size/native threads and Ollama threads, not model precision or retrieval scope. Qwen unloads after 10 idle seconds; an Ollama/WSL service started by this profile is stopped after 5 idle minutes.

Each weight load has a separate fail-closed gate: CodeBERT needs **1024 MiB free RAM / 2048 MiB commit headroom**; Qwen needs **1536 MiB / 3072 MiB**. Insufficient memory returns a bounded unavailable/fallback state without attempting the load. Capability checks do not start services or load models. MCP initializes only FAISS's native library; GNN and other native components remain request-driven. Docker-backed execution and the durable Redis worker are not enabled in light-AI; they remain in full-AI.

On an existing WSL installation, update the provisioned units once so Ubuntu does not start Ollama, Docker, and Redis on every guest boot. The script disables automatic startup but does not stop already-running services:

```powershell
wsl.exe -d Ubuntu -- bash -lc "cd /mnt/c/Users/dmbbs/Downloads/CodePulse && sudo bash scripts/configure-local-services.sh"
```

The full integration profile remains available for PostgreSQL, Redis, Ollama, Docker execution and the durable worker. Use it only when at least **1024 MiB free physical RAM** and **3072 MiB commit headroom** are available and the sandbox attestation is current:

To run the provisioned PostgreSQL + Redis + Ollama + Docker integration profile (WSL keepalive is managed by the app supervisor), use this only when at least **1024 MiB free physical RAM** and **3072 MiB commit headroom** are available and the sandbox attestation is current:

```powershell
npm.cmd run app:full-ai
```

The supervisor starts/reuses the prepared PostgreSQL cluster, starts only required WSL services that were not already active, and stops only services it started when the app exits. It refuses startup when the resource threshold or sandbox attestation is not met. Current service status and release blockers are in [FINAL_REPORT.md](FINAL_REPORT.md) and the [latest bounded service probe](docs/benchmarks/completion-services.json).

## Authentication and OAuth configuration

Only Google and GitHub OAuth are supported. Reuse the existing OAuth applications and register these exact callback URLs:

- Local Google: `http://127.0.0.1:3000/api/auth/callback/google`
- Local GitHub: `http://127.0.0.1:3000/api/auth/callback/github`
- Render Google: `https://codepulse-frontend-mi5y.onrender.com/api/auth/callback/google`
- Render GitHub: `https://codepulse-frontend-mi5y.onrender.com/api/auth/callback/github`

Required frontend variables are `AUTH_SECRET`, `AUTH_BACKEND_SECRET`, `NEXTAUTH_URL`, `CODEPULSE_API_URL`, `AUTH_GOOGLE_ID`, `AUTH_GOOGLE_SECRET`, `AUTH_GITHUB_ID`, and `AUTH_GITHUB_SECRET`. The API service needs the same `AUTH_BACKEND_SECRET`; it never receives provider secrets. `AUTH_BACKEND_SECRET` must be identical in frontend and API, random, and at least 32 characters. Existing database users are linked by verified OAuth email; existing project and ownership records are not changed.

After dashboard setup, save a real headed browser state for Playwright:

```powershell
$env:CODEPULSE_AUTH_STORAGE_STATE="$pwd\\.codepulse\\auth-state.json"
npm.cmd run test:e2e
```

## Verification

Run the local checks with the configured environments:

```powershell
npm.cmd run typecheck
$env:CODEPULSE_NODE_MAX_OLD_SPACE_SIZE='4096'; npm.cmd run build
.venv/Scripts/python.exe -m pytest -q
npm.cmd run test:e2e
```

The current measured results and release decision are in [FINAL_REPORT.md](FINAL_REPORT.md). Authenticated workspace tests require an operator-created Auth.js storage state and are skipped when it is absent. To use an already-running Nerva X API/frontend without starting another Next dev server, run `$env:CODEPULSE_E2E_EXISTING='1'; npm.cmd run test:e2e`.

Latest continuation validation (2026-12-10): Python **136 passed, 17 skipped**; TypeScript/build passed; existing-server Playwright **4 passed, 4 skipped**; npm and Python audits found no known vulnerabilities. WSL mirrored networking now provides Windows `127.0.0.1` access to loopback-only Redis with the WSL/Windows firewalls enabled. PostgreSQL migrations 1–4 and the actual restricted-role workspace API flow pass. Redis/PostgreSQL worker and restart recovery passed **8/8** after capping spawned worker BLAS pools; the longest isolated Redis restart test took 164.863s. Ollama models and Docker security capabilities are present, but fresh inference/container execution was held back because physical RAM remains below 1 GiB. Real Kinde provider sign-in and authenticated Playwright still require dashboard configuration and a legitimate browser session; see [FINAL_REPORT.md](FINAL_REPORT.md).

The separate Google and GitHub controls use Auth.js server-side OAuth handlers. The protected workspace surfaces FastAPI authentication failures with safe reauthentication guidance; automated authenticated browser acceptance remains operator-controlled.

### GitHub import access and provenance

Public imports work without a GitHub credential. If configured, `CODEPULSE_GITHUB_TOKEN` is a backend-only fine-grained token (repository metadata and contents read access) used for authenticated API calls, higher rate limits, and private repositories; it must never be exposed to the frontend. GitHub metadata is cached briefly and branch/commit lists are cached for 120 seconds. Rate-limit reset times and temporary upstream failures are returned as retryable, sanitized errors. The repository archive remains bounded by the 12 MB Render budget.

Every GitHub snapshot stores its canonical repository URL, full name, and selected ref. A project rejects a snapshot from a different known GitHub repository, preventing accidental mixing of unrelated histories. ZIP snapshots remain supported but have no GitHub identity.

The controlled mutation benchmark is a small trusted fixture and is not real-world accuracy certification. Static analysis has known limits for reflection, dynamic imports, monkeypatching, inheritance dispatch, and ambiguous calls. AI-generated explanations and patches remain experimental until source evidence and unchanged-test verification pass.

## Documentation

- [Final release report](FINAL_REPORT.md)
- [Project handover](PROJECT_HANDOVER.md)
- [Architecture](docs/architecture.md)
- [Security assessment](docs/security.md)
- [Deployment guidance](docs/deployment.md)
- [Models and benchmarks](docs/models-and-benchmarks.md)
- [Verification log](docs/verification.md)
- [Environment template](.env.example)

## Security and data handling

Never commit `.env`, `.env.local`, access tokens, cookies, provider secrets, database files, model weights, or generated reports containing credentials. The repository `.gitignore` excludes these classes of files. Imported source is bounded and parsed without host execution; generated patch verification is disabled unless the configured Docker attestation is current and the runner image is pinned.

## Public policies

The public policy pages are linked from the site footer and do not require login: [`Privacy`](https://nerva-x.onrender.com/privacy), [`Terms`](https://nerva-x.onrender.com/terms), [`Refund and cancellation`](https://nerva-x.onrender.com/refund-cancellation), [`Digital service delivery`](https://nerva-x.onrender.com/digital-service-delivery), [`About`](https://nerva-x.onrender.com/about), [`Contact`](https://nerva-x.onrender.com/contact), [`Cookies`](https://nerva-x.onrender.com/cookies), and [`Account deletion`](https://nerva-x.onrender.com/account-deletion). Nerva X is operated by Durga Devi K as an individual in India; support and privacy contact is `durgadevi.2006@proton.me`. No registered company or GST number currently exists. A business address has not been provided and remains an unresolved commercial compliance requirement. Account deletion records an authenticated request for review; it does not automatically delete data.

## Current AI runtime limitations

- AI inference, semantic retrieval, and Docker-backed patch verification are optional. Configure `GROQ_API_KEY` only on the backend to use the external Groq provider (default model `openai/gpt-oss-120b`); source excerpts and prompts are then sent to Groq for processing. Without that key, `CODEPULSE_AI_PROVIDER=ollama` keeps inference local and optional.
- The 512 MB Render profile does not load the ~499 MB PyTorch CodeBERT snapshot. An optional quantized ONNX backend is available only with separately provisioned local artifacts and `requirements-semantic-onnx.txt`; it fails closed below its 320 MiB free-RAM / 512 MiB free-commit gate and falls back to keyword retrieval. No hosted embedding service or paid inference dependency is required.
- Change Impact Analysis can be exported as JSON, PDF, or Word. PDF/Word reports are generated by the authenticated backend and include the summary, affected functions, dependency paths, recommended tests, source evidence, warnings, and explicit verification status; static analysis is not labeled as executed verification.
- Groq requests use bounded timeouts and sanitized rate-limit/service errors. API keys are never returned to the frontend or included in generation metadata. Groq is an external service with account-specific limits; free-tier availability must be confirmed in the operator's Groq account.
- The light-AI profile defers model loading and fails closed below its documented memory thresholds. Current validation verified model/service availability but did not freshly certify inference or sandbox execution under low-memory conditions.
- Explanations and generated patches are experimental. They must be checked against retrieved source evidence and unchanged-test results; static analysis does not fully model reflection, dynamic imports, monkeypatching, inheritance dispatch, or ambiguous calls.
- Real OAuth sign-in, production HTTPS/secret management, sustained-load recovery, and hostile-execution acceptance remain operator/deployment gates.
## Regression Lab: local Docker only

Imported test execution is an opt-in local capability. Render production keeps `CODEPULSE_SANDBOX_VALIDATED=0` and never executes imported code. The local full-AI launcher requires `CODEPULSE_ENV=development`, a pinned runner image, and a fresh attestation from `scripts/validate_sandbox.py`; it runs baseline, changed, and corrected snapshots with identical selected tests through the restricted Docker runner. No host imports, shell commands, Docker socket, network, credentials, or package installation are allowed.

```powershell
$env:CODEPULSE_ENV='development'
python scripts/validate_sandbox.py codepulse-runner@sha256:<digest>
npm.cmd run app:full-ai
```

Results are accepted only when the attestation matches the local daemon, runner policy, image digest, and seven-day validity window. GitHub Actions is not used as a Nerva X execution service; any future CI integration must run in a repository owned and controlled by the user.

The mapper conservatively adds pytest fixture and route/test-client edges. Reflection, monkeypatching, dynamic imports, unknown clients, external services, and unsupported dependencies remain unresolved and are reported as limitations rather than executed or inferred.

## AI usage and credits

Migration 6 adds `credit_accounts`, `ai_usage`, `credit_ledger`, and `ai_spending_limits` additively; it preserves existing users, projects, snapshots, and history. Run the normal migration command with the migration-role URL before deploying:

```powershell
$env:CODEPULSE_MIGRATION_DATABASE_URL='postgresql://...'; & .venv\Scripts\python.exe scripts\render_migrate.py
```

The runtime role needs CRUD only on the credit tables (and no DDL); the migration role owns schema changes. Configure quota policy with `CODEPULSE_DEFAULT_PLAN`, `CODEPULSE_PLAN_FREE_CREDITS`, `CODEPULSE_PLAN_STARTER_CREDITS`, `CODEPULSE_PLAN_PRO_CREDITS`, matching `*_DAILY_CREDITS` variables, `CODEPULSE_CREDIT_TOKEN_QUANTUM`, and `CODEPULSE_GLOBAL_AI_SPEND_USD`. Optional cost-rate variables are `CODEPULSE_GROQ_INPUT_USD_PER_MILLION`, `CODEPULSE_GROQ_OUTPUT_USD_PER_MILLION`, and corresponding `CODEPULSE_OLLAMA_*` values. Defaults track quota safely without activating payments or paid APIs. Every authenticated request and bounded retry is recorded; failed and HTTP 429 requests release their reservation without consuming credits. The authenticated `/api/usage` endpoint powers the workspace usage dashboard.

## Cashfree Sandbox payments

Stage 5 is disabled by default and accepts only Cashfree Sandbox credentials. Migration 9 adds nullable Cashfree order/session fields to `payment_orders`; schema v8 and all historical payment rows remain intact. Apply it with the existing migration role before enabling checkout:

```powershell
$env:CODEPULSE_MIGRATION_DATABASE_URL='postgresql://...'; & .venv\Scripts\python.exe scripts/render_migrate.py
```

For local or Render Test Mode only, set these backend variables:

- `CASHFREE_ENABLED=1`
- `CASHFREE_MODE=sandbox`
- `CASHFREE_RETURN_URL=https://<frontend-origin>/pricing?cashfree_order_id={order_id}`
- `CASHFREE_CLIENT_ID` (secret; backend only)
- `CASHFREE_CLIENT_SECRET` (secret; backend only)
- `CASHFREE_SANDBOX_ALLOWED_EMAILS` (backend-only, comma-separated exact email allowlist; empty or unset denies sandbox checkout)

Render uses `CASHFREE_ENABLED=0` and `CASHFREE_MODE=sandbox` by default. Configure a Cashfree Sandbox webhook at `https://<API-origin>/api/payments/webhook`; Cashfree sends `x-webhook-signature` and `x-webhook-timestamp`, which are verified against the raw body using the backend client secret. The frontend uses the official `@cashfreepayments/cashfree-js` SDK and receives only a short-lived payment session from the backend. Checkout is available at `/pricing` only for authenticated emails explicitly listed in `CASHFREE_SANDBOX_ALLOWED_EMAILS`; access is denied by default. The backend fixes plan amounts server-side (`Starter ₹199/300 credits`, `Pro ₹499/1,000 credits`), verifies order ownership, amount, INR currency and `PAID` status, and allocates sandbox credits under a database lock with a separate ledger. Sandbox balances never participate in AI quota reservation or production entitlements. Replayed success callbacks and webhook deliveries do not add duplicate credits; failed, cancelled, pending, invalid-signature, and disabled payments do not allocate credits. Payment history and the clearly labelled sandbox test balance appear in the authenticated usage dashboard. Live Cashfree mode is rejected by code and is not supported by this Stage 5 implementation. Migration v10 adds the sandbox payment environment and isolated credit tables; migration v11 adds bounded PR retry metadata; migration v12 adds reviewed account-deletion requests. Run the migration role's `scripts/render_migrate.py` before enabling sandbox payments, then verify schema versions include 12.

Signed webhooks received while payments are disabled are recorded as retryable `ignored` events and acknowledged without credit allocation. Explicit Cashfree dashboard test events are also acknowledged as ignored; unknown real orders and transient provider/database failures remain retryable failures.

## GitHub pull-request analysis

Migration 7 adds only `github_webhook_deliveries` and `pull_request_analyses`; migration 11 adds bounded retry metadata (`attempts`, `next_retry`, and `expires`) without changing existing records. Configure a GitHub App with the minimum permissions needed by this feature: **Metadata: read-only**, **Contents: read-only**, **Pull requests: read-only**, and **Issues: read/write** to publish one evidence-backed issue comment per analyzed revision. Set the backend-only `CODEPULSE_GITHUB_APP_ID`, `CODEPULSE_GITHUB_APP_PRIVATE_KEY`, and `CODEPULSE_GITHUB_WEBHOOK_SECRET`; set the non-secret frontend `NEXT_PUBLIC_GITHUB_APP_INSTALL_URL` to the App installation URL. Configure the App webhook URL as `https://<API-origin>/api/github/webhook`, content type `application/json`, and subscribe only to Pull requests (`opened`, `reopened`, and synchronize/update events are processed). GitHub signs each request with HMAC-SHA256 and duplicate delivery IDs/revisions are ignored; analysis retries are capped at three attempts, cooldown-gated, queue-bounded, and expire after seven days.

Import a public repository into a Nerva X project to connect it, then install the App for that repository. The workspace shows pull-request history and comment links. Analysis downloads bounded base/head archives, parses them, runs the existing static engine, and publishes changed functions, affected dependency paths, recommended tests, and explicit static-analysis limitations. No imported code is executed, no dependencies are installed, and no GitHub Actions runner is used.
