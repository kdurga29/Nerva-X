# Setup and deployment

## Local development

Use Python 3.12/3.13 and Node 24. From the existing project directory in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci
.\.venv\Scripts\python.exe -m codepulse.storage
.\.venv\Scripts\python.exe run.py
```

In a second terminal run `npm.cmd run dev`, then open http://127.0.0.1:3000. The API is at http://127.0.0.1:8000. Register an account, create a project, import a ZIP or public GitHub revision, import another revision to compare, or select a function. Analysis streams progress and saves history. Fix Studio prepares downloadable candidates; approval does not alter a repository. Actual imported verification requires an approved candidate and a current policy/daemon/image-bound Docker attestation; it fails closed otherwise.

The approved local WSL services, CPU coding model, CodeBERT embeddings and attested runner can be enabled with `.venv/Scripts/python.exe run.py --local-integrations`. See [local runtime and model setup](./models-and-benchmarks.md). Run heavy embedding/inference/browser workloads sequentially on this machine. The local profile keeps Ubuntu alive and waits for guest startup before checking the Docker attestation. No public deployment has been performed.

If port 8000 is already serving an older CodePulse process, restart that process to load the updated backend before using the new frontend. Test runs deliberately do not stop an existing server.

## Nerva X branding migration

The application presents itself as **Nerva X** and uses `nervax` for new URL-compatible local identifiers. Internal packages, database roles, `CODEPULSE_*` variables, API paths, saved records and external service URLs remain unchanged.

For a future provider-side rename: rename Render services only after checking service references; keep current URLs and environment variable names until health and authenticated smoke tests pass; verify Render's GitHub source and App webhook after any repository rename; and add new Google/GitHub OAuth callback origins before removing old ones. Callback paths remain `/api/auth/callback/google` and `/api/auth/callback/github`. No external service URL or OAuth configuration was changed by this rebrand.

For POSIX shells create/activate the virtual environment and use its `python`/`pip`. The supplied VS Code tasks use Windows interpreter paths; adapt those when using POSIX.

The environment template is `.env.example`. Uvicorn does not implicitly load `.env`; pass `--env-file .env` or set variables in your shell. Next.js loads its environment files normally. Do not commit a populated environment file. For local source-only development, SQLite needs no external service. PostgreSQL and Redis are mandatory in production. Local AI is optional; the core works without paid services or model downloads.

OAuth/OIDC is optional and requires provider-issued client IDs and secrets. Set `CODEPULSE_PUBLIC_BASE_URL` to the browser-visible site origin and register the exact provider callback URLs listed in `.env.example`. Store the secrets only in the backend environment/secret manager; never place them in `NEXT_PUBLIC_*`, browser code or source control. Microsoft uses the `common` tenant by default and the Entra application must accept organizational and personal Microsoft accounts, or set `CODEPULSE_OAUTH_MICROSOFT_TENANT` to the intended tenant. Google and GitHub need their respective OAuth web-application registrations. Email/password recovery uses one-time recovery codes; no SMTP/email provider is required unless an email-delivery reset flow is separately introduced.

Production origins must be explicit HTTPS origins without trailing paths, credentials, queries, fragments or wildcards; invalid settings fail startup before database access. Development localhost behavior is preserved. Read [the measured production-readiness review](./production-readiness.md) before any deployment. A local PostgreSQL restore check now passes, but deployment-image scans, TLS/recovery/load and other deployment-host gates remain open. Nothing has been deployed.

## Checks

```powershell
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd run typecheck
npm.cmd run build
npx.cmd playwright install chromium
npm.cmd run test:e2e
.\.venv\Scripts\python.exe -m codepulse_core.benchmark
.\.venv\Scripts\python.exe -m codepulse_core.repository_benchmark https://github.com/psf/requests v2.32.3 --output docs/benchmarks/requests.json
```

Playwright starts isolated test API/frontend ports 8010/3010 and uses a separate development database. It saves screenshots and an HTML test report. CI additionally configures PostgreSQL and Redis readiness checks. No remote CI run has been performed in this workspace.

To exercise the production frontend locally, build with `CODEPULSE_API_URL=http://127.0.0.1:8010`, then set `CODEPULSE_E2E_PRODUCTION=1` and run the browser suite. Rebuild with the normal API target afterwards. `npm run start` serves the standalone output with its static assets; it binds loopback unless `CODEPULSE_WEB_HOST` is explicitly set. The production-browser test still uses the isolated development API/database; it is not PostgreSQL/Redis deployment validation.

## Production preparation

### Free Render + Neon deployment profile

The repository includes [render.yaml](../render.yaml) for a no-paid-service
portfolio deployment: a free Python API web service, a free Docker frontend web
service, and a free Render Key Value instance for Redis-compatible dispatch.
Neon PostgreSQL is external and must be provisioned separately. Render's free
Key Value is in-memory, so Redis is only a wake-up/lease layer here; durable
work items and results remain in Neon, and a Redis restart can delay queued
work until reconciliation.

Before creating the Blueprint, run [deploy/neon-init.sql](../deploy/neon-init.sql)
as the Neon database owner with `CODEPULSE_MIGRATION_PASSWORD` and
`CODEPULSE_RUNTIME_PASSWORD` supplied in the local process environment. Then
enter the following values in Render as secret environment variables; do not
commit them or place them in `NEXT_PUBLIC_*` variables:

- `CODEPULSE_DATABASE_URL`: Neon URL for `codepulse_app` with `sslmode=require`.
- `CODEPULSE_MIGRATION_DATABASE_URL`: Neon URL for `codepulse_migrate`.
- `CODEPULSE_ALLOWED_ORIGINS`: the exact HTTPS frontend origin.
- Frontend `CODEPULSE_API_URL`: the exact HTTPS API service URL.
- `KINDE_CLIENT_ID`, `KINDE_CLIENT_SECRET`, `KINDE_ISSUER_URL`,
  `KINDE_SITE_URL`, `KINDE_POST_LOGIN_REDIRECT_URL`,
  `KINDE_POST_LOGOUT_REDIRECT_URL`, and `KINDE_AUDIENCE`.

The free API build validates these variables without printing values, runs
[scripts/verify_render_env.py](../scripts/verify_render_env.py), and initializes
schema migrations through [scripts/render_migrate.py](../scripts/render_migrate.py)
using only the migration-owner URL. The running API uses only the restricted
runtime URL. `CODEPULSE_RUNTIME_PROFILE=standard`, one worker, one BLAS thread,
and empty model/sandbox variables keep the 512 MB service free of AI weights,
Ollama, Docker execution, and high-memory embedding imports. Configure separate
AI hosting later before enabling any AI variables.

Docker is healthy after WSL recovery. Ubuntu's Docker Compose 2.40.3 plugin was installed and `docker compose config --quiet` passes for the existing configuration with nonproduction fixture settings. No application stack was started or deployed. Do not equate configuration validation or a successful frontend build with deployment approval. Review [security gates](./security.md) first. An approved future deployment requires a strong hex-only `POSTGRES_PASSWORD` (avoids URL-encoding issues) and an HTTPS `CODEPULSE_ALLOWED_ORIGINS`. PostgreSQL/Redis are private services. The API migration job must finish before API startup; readiness checks verify database schema/connectivity and Redis.

The frontend image builds its API proxy target as `http://api:8000`. A locally built frontend uses the `CODEPULSE_API_URL` present during `npm run build`; rebuild when changing that target. Only port 3000 is bound to loopback in Compose. The included Caddy example terminates HTTPS on a separately configured host. Keep imported execution disabled and never mount the Docker socket into the web/API services. Use one API worker until durable job coordination is implemented. No service is published and no infrastructure is provisioned by this upgrade.

Back up PostgreSQL, encrypt backups, restrict access and test restoration. Define retention periods and disk quotas before loading private source. Live project deletion cascades its snapshots/jobs/patches, but backups require their own expiry. SQLite development databases contain source and account hashes; treat them as sensitive. Set the canonical GitHub URL before publishing; the supplied workspace has no `.git` or remote.

## Hardware

The tested core runs on CPU with the existing Python 3.13.3 environment and Node 24.18.0. Budget roughly 2–4 GB RAM for development with both frontend and backend, plus dependency/build space; this is operational guidance, not a measured minimum. Optional PyTorch and model weights need substantially more disk/RAM. A quantized 7B coding model commonly requires several GB for weights plus context/runtime memory; verify the selected model's requirements. GPU acceleration is optional and was not tested. PostgreSQL/Redis production capacity depends on tenant count and stored source volume.
## Nerva X branding migration

The application now presents itself as **Nerva X** and uses `nervax` for new URL-compatible local identifiers. Internal Python packages, database roles, `CODEPULSE_*` environment variables, API paths, saved records and external service URLs remain unchanged for compatibility.

When you are ready to rename hosted resources, do this as a controlled provider-side migration:

1. Render: rename services to names such as `nervax-api` and `nervax-frontend` only after checking every service reference. Keep the existing environment variable names and current public URLs until a health check and authenticated smoke test pass; update `CODEPULSE_API_URL` only after the new backend URL is verified.
2. GitHub: rename the repository in GitHub settings, then verify Render's repository source, GitHub App installation/webhook, and documentation links. GitHub redirects the old repository URL, but do not remove the old URL until imports and PR webhooks are confirmed.
3. OAuth: do not replace existing callback URLs in provider dashboards during this code change. If the frontend origin changes, add the new Google and GitHub callbacks first, test login/session/logout, then remove old callbacks only after successful production verification. The callback paths remain `/api/auth/callback/google` and `/api/auth/callback/github`.

No external service URL, OAuth configuration, credential, database role or Render deployment was changed by the rebrand.
