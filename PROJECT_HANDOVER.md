# Nerva X Project Handover

## 0.7 Authentication synchronization — 2026-12-10

- Traced the reported state to two separate auth gates: `src/app/workspace/page.tsx` requires a valid Kinde server session, then `src/components/workspace.tsx` calls backend `/auth/me`. The client previously discarded HTTP 401 as `user=null` and rendered sign-in/create-account, hiding whether the server session existed but the API rejected/missed its token.
- `/api/auth/health` reports the configured callback origin, `/workspace` redirect, `codepulse-api` audience and configured client secret status as valid; frontend and backend issuer/audience settings match. A provider-specific local login request produced Kinde's authorization redirect with the selected connection ID, correct audience/callback/workspace redirect and Kinde state cookies. This validates initiation/configuration, not an OAuth callback by itself.
- Changed the protected workspace to pass its server-validated Kinde-session state to the client. When the API returns 401 despite that state, the UI now shows the API rejection and reauthentication guidance instead of falsely presenting a logged-out workspace. It does not accept mock identities or weaken API JWT validation.
- TypeScript diagnostics, `npm.cmd run typecheck`, API health/readiness, and frontend proxy checks pass. The user reported completing real Kinde sign-in and reaching the workspace. No browser connector was available, so no authenticated Playwright run or browser-state inspection is claimed; Profile/Sign Out visibility still needs confirmation.
- The application is running at `http://127.0.0.1:3000`. No commit, push, or deployment.

## 0.6 Kinde and runtime credential continuation — 2026-12-10

- The three operator-supplied Kinde connection IDs were checked for the project's `conn_` + 32 lowercase-hex identifier format, written exactly once each into ignored `.env.local`, and verified by exact comparison without displaying values. Existing `.env.local` variables were preserved. This confirms syntax and local configuration only; actual tenant existence is verified only by a successful Kinde redirect/login.
- Restarted only the identified Nerva X app process trees with `npm.cmd run app:dev`. Login HTML returned HTTP 200 and included separate Google, GitHub, Microsoft, and email controls; the provider controls were not disabled. `npm.cmd run app:check` passed backend health/readiness and frontend proxy.
- Rotated the PostgreSQL `codepulse_app` runtime password. Updated ignored `.codepulse/production-postgres/profile.json` and verified a new restricted-role database connection could read schema version 4. An encrypted DPAPI profile backup is in ignored `.codepulse/system-backups/`; the admin credential and firewall configuration were not changed.
- The browser connector is unavailable (`agent.browsers.list()` returned no browser), so there is no real provider login, authenticated workspace, or authenticated Playwright result in this continuation. User must open `http://127.0.0.1:3000/login`, complete the real provider/email flow, and confirm whether `/workspace` loads. Do not share credentials, OTPs, tokens, or browser storage state.
- Redis timing artifact reconciliation: the latest passing PostgreSQL/Redis run is 8/8, 204.69s total; XML attributes localize 164.863s to isolated Redis restart/outbox recovery. Earlier same-day output includes a failed attempt and is superseded by the later passing artifact. The Windows test invoked WSL Redis processes separately and stored `appendfsync=always` AOF on the Windows-mounted workspace. I updated the test to keep WSL alive during the case and use guest-native `/tmp` for Redis AOF, copying the final evidence back once; reliability settings remain unchanged. Syntax/diagnostics pass, but the optimized test has not been rerun yet. A first targeted PostgreSQL attempt passed 4 tests and skipped 4 because `CODEPULSE_TEST_REDIS_URL` was not supplied. Starting WSL Redis reduced host free memory to about 153 MiB, so WSL was terminated rather than running more work; the Redis timing optimization remains unverified.
- `npm.cmd run app:light-ai` uses the production standalone frontend after `npm.cmd run build`; `npm.cmd run app:dev` remains the explicit development/HMR command. Live Kinde sign-in and authenticated browser acceptance remain release blockers.

## 0.5 Fresh continuation verification — 2026-12-10

- Python suite after the worker fix: **136 passed, 17 skipped, 0 failed** (98.17s). TypeScript, Next production build, API readiness, and frontend backend-proxy checks passed. Public-server Playwright was 4 passed/4 skipped; auth-dependent workspace coverage requires real Kinde state.
- npm and Python dependency audits reported no known vulnerabilities. `git diff --check` and diagnostics for changed Python files passed.
- Configured per-user WSL mirrored mode with `firewall=true`, DNS tunneling, 3 GiB cap, 2 CPUs, 1 GiB swap, gradual memory reclaim. Windows Firewall profiles remain enabled. No firewall rules changed. Full firewall export required administrator elevation, so a profile-settings snapshot and prior-config-absent marker are in ignored `.codepulse/system-backups/`.
- WSL keepalive probe verified Windows-to-WSL Redis ping, loopback-only Redis binding, Docker 29.1.3 (`userns`, seccomp/cgroups), and enabled Redis/Docker/Ollama services with two local Qwen models. The VM exits after the last WSL process; the full-integration supervisor holds it open while needed. Model inference/container OOM validation was not rerun with under 1 GiB physical RAM.
- Configured PostgreSQL originally had only schema version 1. A current-user DPAPI-encrypted dump/restore passed every table hash; existing older backup was preserved. Admin migration brought the DB to versions 1–4. Runtime role remains restricted.
- Against the actual PostgreSQL profile, the authenticated API path passed identity mapping, project/snapshot creation, completed impact analysis, ownership/detail and cleanup using the test-only Kinde adapter. This verifies the missing migrations/OAuth identity table were the PostgreSQL workspace failure mechanism. It does not substitute for real Kinde/JWKS login.
- Real PostgreSQL/Redis suite: **8 passed, 0 skipped, 0 failed**. Two-supervisor work completed in 10.863s. Redis AOF restart/outbox/cancellation recovery passed but took 164.863s. Logs from the previous 80-second failure showed OpenBLAS allocation failures in spawned children; `codepulse/worker.py` now defaults BLAS/OpenMP thread pools to one unless overridden, and the rerun passed.
- The isolated Redis restart test now treats redis-py's shutdown socket timeout as the expected Redis SHUTDOWN disconnect while still asserting process exit and state recovery. The backup validator no longer auto-prunes older encrypted backups.
- `scripts.check_completion_services` is a short-lived probe that can observe WSL stopped after exit; use `scripts.resume_validation probe` to validate guest services while held open.
- At the 0.5 handover point, Kinde provider IDs were absent from ignored `.env.local`; see 0.6 for the later local configuration. No provider secrets belong in these fields. Real sign-in/session/ownership and authenticated Playwright remain blocked on operator dashboard/browser interaction.
- Fresh physical memory remained below 1 GiB, so live Qwen inference and a fresh Docker sandbox/OOM execution were deliberately deferred. Historical small-pilot AI/ML metrics remain limitations, not general accuracy guarantees.
- Startup: `npm.cmd run app:dev` for local SQLite development. `npm.cmd run app:full-ai` selects PostgreSQL/Redis/Ollama and keeps WSL alive, but requires the supervisor's memory gate; check available RAM first. After a production build, `npm.cmd run app` serves the standalone frontend plus API. `npm.cmd run app:check` verifies an already-running stack. See [FINAL_REPORT.md](FINAL_REPORT.md) and [README.md](README.md).

## 0.3 Auth/workspace validation update — 2026-12-10

- Replaced the combined Kinde provider link in [src/components/auth-form.tsx](./src/components/auth-form.tsx) with separate Google, GitHub, Microsoft and email controls. Social controls use official Kinde `connection_id` parameters; email enters Kinde's official route with `login_hint`, preserving server-side OAuth/OTP/session handling.
- Added `KINDE_GOOGLE_CONNECTION_ID`, `KINDE_GITHUB_CONNECTION_ID`, and `KINDE_MICROSOFT_CONNECTION_ID` to [`.env.example`](./.env.example). Values must be copied from Kinde's connection tiles; they are identifiers, not secrets.
- Fresh smoke validation: frontend login/register 200, backend proxy health 200, unauthenticated backend identity 401, protected workspace redirects to login, FastAPI health/readiness 200. No workspace HTTP 500 reproduced.
- Chromium public regression now passes 4 tests with 1 explicit prerequisite skip in 48.2s. The authenticated workspace scenario requires a real operator-created Kinde storage state and is not claimed until that state exists.
- One diagnostic tool result inadvertently included the local PostgreSQL runtime connection URI, including its password, in transient tool output; the value is intentionally not repeated here, was not written to a project file, and was not sent externally. At that handover point, credentials had not yet been changed. See 0.6 for the operator-approved runtime password rotation. No commit, push, deployment, or user-data deletion was performed.

## 0.2 Final validation update — 2026-12-09

- Revalidated the Kinde-oriented frontend build and TypeScript checks after hardening the server-side proxy.
- Proxy now removes browser-supplied `Authorization` and cookies before injecting only the server-acquired Kinde access token, with a bounded upstream timeout.
- Kinde security now rejects empty bearer values, keeps JWKS clients issuer-specific, and normalizes verified email matching.
- Migrated stale Python auth fixtures to a test-only Kinde adapter and migrated Playwright setup/workspace tests away from removed password/OAuth endpoints. Production JWT validation remains unchanged.
- Fixed the missing `rate_limit` import exposed by the migrated tests.
- Auth/platform regression group now passes: 51 passed, 2 skipped.
- Fresh production build passed on Next.js 16.4.6 and emitted the Kinde auth/backend proxy routes.
- `npm.cmd run app:dev` started the API/frontend safely, and `npm.cmd run app:check` passed backend health, readiness, and the `/api/backend/health` frontend proxy. The supervisor's incorrect frontend `/api/health` probe was fixed.
- Full Python rerun is 136 passed, 17 skipped, 0 failed, 0 errors. GNN/evaluation/benchmark/runtime group is 14 passed, 3 skipped.
- PyTorch CPU 2.15.0, FAISS 1.16.0, Transformers 5.25.0 and NetworkX 3.7 import successfully. Existing WSL services provide Redis 7, Docker 29.1.3 and Ollama with local Qwen models.
- The supported in-app browser connector was unavailable, and the CLI Playwright run returned partial output without a trustworthy final result; no browser pass or live Kinde result is claimed.
- Follow-up CLI browser validation passed: marketing/accessibility/theme 1 passed, demo/features 2 passed. A direct canvas pointer-drag probe changed the rendered frame with no page errors, and the landing spherical network was visually inspected.
- WSL service validation found existing Redis 7, Docker 29.1.3, Ollama and local Qwen models. Ollama inference, 3 Redis worker tests, isolated PostgreSQL validation (4 passed/4 skipped), Docker sandbox attestation, and semantic CodeBERT/FAISS retrieval all passed.
- A cold isolated PostgreSQL/Redis worker run exposed one coordination timeout with queued/running jobs after 80 seconds. The same profile reran warm with 7 passed and 1 explicit skip in 48.14 seconds; no deterministic deadlock is currently proven. Windows-to-WSL Redis still needs persistent host-only routing rather than temporary WSL-interface test endpoints.
- Public-dataset evidence remains the existing BugsInPy replay: 191 observations, 45 positives across 3 repositories; held-out AP static 0.0909, logistic/XGBoost 0.1667, GraphSAGE 0.2500, GAT 0.1000, GCN 0.2500. These are small-pilot metrics, not general superiority claims.
- Added [FINAL_REPORT.md](./FINAL_REPORT.md) and rewrote [README.md](./README.md) to distinguish verified evidence, historical benchmarks, manual Kinde actions, and release blockers.

## 0.1 Continuation update — 2026-12-09 (CodexDisconnected recovery)

- Recovered the existing uncommitted changes and inspected the nine most recently modified repository files. Preserved the Kinde migration and interactive spherical landing network.
- Reviewed `run.py` and its startup chain before execution. It was not executed: standard mode starts a local API and can initialize/migrate its configured database; worker mode starts a Redis worker; PostgreSQL mode reads the local PostgreSQL profile; full-AI mode starts a WSL keepalive helper, validates Docker attestation, configures local Ollama/Redis/embeddings and starts a worker. No service-backed profile was started during this continuation.
- Verified `npm.cmd run typecheck` passed; `.venv/Scripts/python.exe -m pytest -q tests/test_kinde_identity.py` passed (3 tests); `CODEPULSE_NODE_MAX_OLD_SPACE_SIZE=4096 npm.cmd run build` passed.
- Historical note: the earlier 111/17/10/21 run was superseded by the current full result of 136 passed, 17 skipped, 0 failed, 0 errors after the Kinde fixture migration. Do not restore legacy endpoints.
- Updated profile security wording to describe Kinde-managed credentials rather than Google-only/local-password flows.
- Did not run Playwright: its current account-creation flows still submit legacy password forms, and a real Kinde sign-in requires the external tenant/browser interaction documented below. AI/ML runtime, Redis, Docker sandbox, PostgreSQL production-candidate, and live Kinde identity/ownership flows were not revalidated.
- No deployment or push was performed. The provided `.env` was not opened or copied into project output.

## 0. Continuation update — 2026-12-09

- Read this handover completely and continued from the existing uncommitted Kinde migration; no completed component was rebuilt.
- Resolved the local Kinde audience mismatch by setting the ignored `.env.local` and [.env.example](./.env.example) to `KINDE_AUDIENCE=codepulse-api`. Backend JWT validation now requires an explicit configured audience and supports a comma-separated configured audience list; issuer, JWKS signature, RS256, expiry and subject checks remain enforced.
- Verified locally: `npm.cmd run typecheck` passed; Next development routes rendered; `/api/auth/login` and `/api/auth/register` returned Kinde redirects containing `audience=codepulse-api`, the exact callback, and `/workspace`; unauthenticated `/workspace` redirected to `/login`; `/api/backend/auth/me` returned 401 without a Kinde session; FastAPI `/api/health` and `/api/ready` returned 200.
- Replaced the landing decorative signal animation with a quieter spherical node network and added pointer drag, touch-compatible pointer capture, idle rotation, pointer-following camera motion, reduced-motion support, and grab cursors. The functional workspace impact graph was not changed.
- The in-app browser was unavailable in this session, so no visual browser interaction result is claimed. Real Kinde sign-in, sign-up, callback, logout, provider configuration, ownership preservation through a live token, and Playwright auth fixtures remain human/external-tenant work.
- The previous full Python validation evidence remains: 83 passed and 3 environment-dependent failures involving unavailable agentic model execution and unavailable Docker sandbox validation. Redis/Ollama/PostgreSQL/Docker production-profile validation was not re-run in this continuation.

## 1. Handover status

Nerva X is a modular-monolith code-impact analysis product:

- Frontend: Next.js 16 App Router, React 19, TypeScript, Three.js/React Three Fiber, Zustand, Motion and the existing custom visual design.
- Backend: FastAPI with SQLAlchemy, SQLite for local development and PostgreSQL for production.
- Analysis: static source parsing, dependency/call-graph construction, impact analysis, test recommendation, source evidence and optional local AI assistance.
- Authentication migration: the frontend and API boundary are migrated to Kinde using the official @kinde-oss/kinde-auth-nextjs SDK, version 2.13.3.
- Local URL: http://127.0.0.1:3000
- Local API: http://127.0.0.1:8000
- Git status at handover: migration changes are local and uncommitted. No deployment or GitHub push was performed for this migration.

Credentials are intentionally omitted. The local secret file is ignored and must never be committed.

## 2. Implemented product features

### Workspace and project management

- User-owned projects with ownership checks on every project, snapshot, job and patch operation.
- Project creation, listing, detail views and deletion.
- Up to 20 projects per account and up to 20 retained snapshots per project.
- Immutable source snapshots with labels and source-file content.
- Analysis history and candidate-patch history.
- User appearance preferences, including light/dark theme and reduced motion.

### Repository ingestion

- Public GitHub repository import by URL and optional branch/commit reference.
- Branch and commit discovery for GitHub repositories.
- ZIP upload with bounded size and source validation.
- Path traversal, duplicate entry, encrypted archive and unsafe source handling protections.
- Imported repositories are parsed as data and are not executed by the API.

### Static analysis

- Python function indexing, import resolution, changed-function detection and reverse reachability.
- JavaScript/TypeScript parsing for supported functions, methods, arrow-function assignments and relative ES-module imports.
- Dependency graph, affected-node analysis, cycles and source line references.
- Snapshot comparison and changed-file reporting.
- Test ranking and evidence-based explanations.
- Deterministic graph layout and capped graph rendering.

### Investigations and remediation

- Source-evidence assistant with bounded retrieval and quoted source context.
- Controlled four-step workflow for analysis, retrieval, recommendation and explanation.
- Optional local Ollama, embedding and FAISS integrations.
- Candidate patch generation, review, approval/rejection and isolated verification.
- Candidate patches never modify the original imported repository.
- Verification compares baseline, changed and corrected snapshots against selected tests.

### Runtime and operations

- In-process development job execution.
- Optional Redis-backed durable workers with SQL-persisted work items, leases, reconciliation and bounded retries.
- PostgreSQL production validation and additive schema migrations.
- Optional Docker sandbox execution gated by attestation and runner configuration.
- MCP stdio server with bounded, read-only source tools.
- Health/readiness endpoints and a local startup supervisor.
- Security headers and a CSP nonce in the Next.js proxy.

## 3. Architecture and request flow

    Browser
      |
      | Kinde login/register/logout links
      v
    Next.js application on 127.0.0.1:3000
      |-- /api/auth/[kindeAuth]     Kinde SDK route handler
      |-- /api/backend/[...path]    server-side backend proxy
                                         |
                                         | Authorization: Bearer Kinde access token
                                         v
                                    FastAPI on 127.0.0.1:8000
                                         |
                                         | JWT signature/issuer/audience/expiry validation
                                         v
                                    Kinde-linked local User
                                         |
                                         v
                              Project ownership and analysis services

The browser calls /api/backend/..., not FastAPI directly. The Next.js route handler reads the Kinde server session and forwards the access token in an Authorization header. FastAPI validates the token against Kinde JWKS and maps the Kinde subject to the existing User and OAuthIdentity tables.

Existing users are preserved:

1. A valid Kinde subject is looked up under OAuthIdentity.provider = kinde.
2. If no subject link exists, a verified Kinde email is matched to the existing User.email.
3. If there is no matching user, a new local user is created with a generated unusable local password and a Kinde identity link.
4. Existing project ownership remains tied to the existing local user ID.

## 4. Important file locations

### Frontend and authentication

- [src/app/layout.tsx](./src/app/layout.tsx) — root layout, security-aware headers access and global header.
- [src/proxy.ts](./src/proxy.ts) — CSP nonce, cache-control and security headers.
- [src/app/login/page.tsx](./src/app/login/page.tsx) — Kinde sign-in page shell.
- [src/app/register/page.tsx](./src/app/register/page.tsx) — Kinde registration page shell.
- [src/components/auth-form.tsx](./src/components/auth-form.tsx) — existing auth design with Kinde links.
- [src/components/header.tsx](./src/components/header.tsx) — profile state, settings and Kinde logout redirect.
- [src/app/api/auth/[kindeAuth]/route.ts](./src/app/api/auth/[kindeAuth]/route.ts) — official Kinde handleAuth route.
- [src/app/api/backend/[...path]/route.ts](./src/app/api/backend/[...path]/route.ts) — authenticated server-side FastAPI proxy.
- [src/app/workspace/page.tsx](./src/app/workspace/page.tsx) — server-side Kinde protection for /workspace.
- [src/components/workspace.tsx](./src/components/workspace.tsx) — project, snapshot, analysis, patch and settings UI.
- [src/lib/api.ts](./src/lib/api.ts) — frontend API client targeting /api/backend.
- [next.config.ts](./next.config.ts) — /api/backend/* rewrite to FastAPI.
- [src/app/globals.css](./src/app/globals.css) and [src/app/redesign.css](./src/app/redesign.css) — application design and auth/profile styling.

### FastAPI backend

- [codepulse/api.py](./codepulse/api.py) — FastAPI application, lifecycle, health/readiness, analysis endpoints and router registration.
- [codepulse/routes.py](./codepulse/routes.py) — authenticated project, snapshot, job, investigation and patch routes.
- [codepulse/security.py](./codepulse/security.py) — Kinde JWT validation, JWKS lookup, identity linking and ownership dependency.
- [codepulse/env.py](./codepulse/env.py) — loads .env.local before .env without printing values.
- [codepulse/storage.py](./codepulse/storage.py) — SQLAlchemy schema, migrations and database access.
- [codepulse/validation.py](./codepulse/validation.py) — bounded archive/source validation.
- [codepulse/jobs.py](./codepulse/jobs.py) and [codepulse/worker.py](./codepulse/worker.py) — job execution and durable-worker behavior.
- [codepulse/integrations.py](./codepulse/integrations.py) — GitHub archive/ref integration and optional assistant integrations.
- [codepulse/retrieval.py](./codepulse/retrieval.py) — syntax-aware and optional semantic retrieval.
- [codepulse/sandbox.py](./codepulse/sandbox.py) — attested controlled execution.
- [codepulse/mcp_server.py](./codepulse/mcp_server.py) — read-only MCP tools.
- [codepulse_core/](./codepulse_core/) — core analysis, graph, model and benchmark logic.
- [analyzer/](./analyzer/) — parser and repository-analysis helpers.

### Operations and documentation

- [scripts/start-codepulse.mjs](./scripts/start-codepulse.mjs) — local API/frontend supervisor.
- [scripts/build-frontend.mjs](./scripts/build-frontend.mjs) — Next production build wrapper with configurable Node heap.
- [scripts/start-frontend.mjs](./scripts/start-frontend.mjs) — standalone Next server launcher.
- [compose.yaml](./compose.yaml) — local/production service composition.
- [Dockerfile](./Dockerfile), [Dockerfile.frontend](./Dockerfile.frontend) and [Dockerfile.runner](./Dockerfile.runner) — container builds.
- [docs/architecture.md](./docs/architecture.md) — detailed architecture and limitations.
- [docs/implementation-report.md](./docs/implementation-report.md) — measured delivery report.
- [docs/verification.md](./docs/verification.md) — verification history and runtime reproduction.
- [docs/security.md](./docs/security.md) — security assessment.
- [docs/deployment.md](./docs/deployment.md) — service and deployment guidance.
- [IMPLEMENTATION.md](./IMPLEMENTATION.md) — implementation checklist.
- [tests/](./tests/) — Python contract/unit tests and Playwright scenarios.

## 5. Kinde authentication configuration

### Required local variables

The local .env.local contains these variable names. Values are deliberately not recorded here:

- KINDE_CLIENT_ID
- KINDE_CLIENT_SECRET
- KINDE_ISSUER_URL
- KINDE_SITE_URL
- KINDE_POST_LOGIN_REDIRECT_URL
- KINDE_POST_LOGOUT_REDIRECT_URL
- KINDE_AUDIENCE

Expected local URL values:

    KINDE_SITE_URL=http://127.0.0.1:3000
    KINDE_POST_LOGIN_REDIRECT_URL=http://127.0.0.1:3000/workspace
    KINDE_POST_LOGOUT_REDIRECT_URL=http://127.0.0.1:3000/login
    KINDE_AUDIENCE=<KINDE_ISSUER_URL>/api

The Kinde application must allow this callback:

    http://127.0.0.1:3000/api/auth/kinde_callback

Do not replace 127.0.0.1 with localhost unless both forms are registered and tested consistently. Kinde treats them as different redirect origins.

### Implemented Kinde flow

- GET /api/auth/login — generated by the Kinde SDK and redirects to Kinde.
- GET /api/auth/register — generated by the Kinde SDK and redirects to Kinde registration.
- GET /api/auth/kinde_callback — generated callback handler.
- GET /api/auth/logout — generated Kinde logout handler.
- /login and /register — existing Nerva X visual shells with Kinde CTA links.
- /workspace — server-side protected page; unauthenticated requests redirect to /login.
- /api/backend/* — authenticated server proxy to FastAPI.
- FastAPI rejects missing, malformed, expired, incorrectly signed, incorrect issuer or incorrect audience bearer tokens.

### Security notes

- Never place the Kinde client secret in a NEXT_PUBLIC_* variable.
- Never add .env.local, .env, access tokens, ID tokens or copied Kinde cookies to Git.
- Kinde access tokens are validated server-side using Kinde JWKS and RS256.
- The backend does not trust browser-supplied identity headers.
- The local database stores the Kinde subject link, not the Kinde secret or access token.
- The old password/OAuth routers are no longer registered by the FastAPI application.
- The old database tables remain for compatibility and ownership preservation; they are not a substitute for Kinde validation.

## 6. Recent modifications in this working tree

The current local migration changes are not committed:

1. Added @kinde-oss/kinde-auth-nextjs 2.13.3 to [package.json](./package.json) and [package-lock.json](./package-lock.json).
2. Added the official Kinde dynamic auth route.
3. Added the authenticated server-side FastAPI proxy.
4. Changed the frontend API client and Next rewrite from /api/* to /api/backend/*.
5. Replaced password/social auth form submission with Kinde login/register links.
6. Replaced the legacy backend logout call with the Kinde logout route.
7. Added server-side protection for /workspace.
8. Added Kinde JWT/JWKS validation and Kinde-to-local-user linking.
9. Changed backend environment loading to support ignored .env.local.
10. Removed registration, password login, backend logout and legacy OAuth router registration from the active FastAPI app.
11. Added Kinde configuration placeholders to [.env.example](./.env.example).
12. Added styling for Kinde auth links and the Kinde logout link.
13. Made the frontend build heap configurable in [scripts/build-frontend.mjs](./scripts/build-frontend.mjs).

No other repository was created, deployed or pushed as part of this migration.

## 7. Verification completed

### Passed checks

- npm run typecheck
- Python compilation of codepulse/env.py, codepulse/security.py, codepulse/routes.py and codepulse/api.py.
- git diff --check
- Official SDK installation and dependency resolution: @kinde-oss/kinde-auth-nextjs@2.13.3.
- Local Next.js development server on http://127.0.0.1:3000.
- FastAPI server on http://127.0.0.1:8000.
- /login renders the Kinde CTA.
- /api/auth/login returns a Kinde redirect.
- The Kinde redirect contains the expected callback and /workspace post-login redirect.
- Unauthenticated /workspace requests produce a redirect to /login.
- /api/backend/auth/me rejects unauthenticated requests.
- Invalid bearer tokens are rejected with Invalid Kinde access token.
- /api/backend/auth/login returns 404; the legacy backend password-login endpoint is no longer exposed.
- Production build compilation succeeded after testing with a 4 GB local Node heap.

### Not fully verified

- A real interactive Kinde sign-in and callback was not completed because it requires a human/browser authentication step.
- No real Kinde access token was used against the backend.
- Full Playwright authentication scenarios were not run against Kinde.
- The existing historical Python/e2e tests still contain legacy email/password setup assumptions and require migration to a Kinde-compatible test strategy.
- No production deployment, HTTPS callback, PostgreSQL deployment or hosted Kinde environment was tested.

## 8. Unresolved issues and risks

### Authentication and testing

1. Interactive Kinde callback remains open. A human must complete one sign-in and one sign-up flow, verify the callback, and confirm that /workspace loads.
2. Kinde application configuration is external. Allowed callback URLs, logout URLs, allowed origins and any Kinde API audience must match the local values exactly.
3. Existing e2e tests use the removed legacy flow. For example, [tests/e2e/focused-workspace.spec.ts](./tests/e2e/focused-workspace.spec.ts) registers users by POSTing to /api/auth/register.
4. Legacy source modules remain in the tree. [codepulse/accounts.py](./codepulse/accounts.py) and [codepulse/oauth.py](./codepulse/oauth.py) are no longer included by [codepulse/api.py](./codepulse/api.py), but they should be deleted or formally archived after all dependent tests/imports are migrated.
5. The profile menu now identifies account security and connected accounts as Kinde-managed. Confirm the desired external Kinde account-management link/portal before adding one; no local password-management action should be reintroduced.

### Data and production

6. Existing users without a Kinde identity link are matched by email on first Kinde sign-in. Confirm the email claim is present and verified in the configured Kinde access token for the production application.
7. Kinde identity-link creation should receive a focused concurrency/integration test before production use.
8. Production must use HTTPS, PostgreSQL, Redis and the existing restricted-role/migration gates.
9. .env.local is ignored locally but must be provisioned through the deployment secret manager; it must not be copied into images or committed.
10. Existing derived embedding caches may contain sensitive source-derived data and are not automatically purged on project deletion; this is an existing architecture limitation.
11. Static analysis has known limitations around dynamic imports, reflection, monkeypatches, inheritance dispatch, callbacks and ambiguous instance calls.
12. The application is not yet a public-production certification. Load, recovery, deployment-host hardening and multi-tenant hostile-execution claims remain outside the current evidence.

## 9. Pending work

### Required before calling the migration complete

- Complete a real Kinde sign-in at http://127.0.0.1:3000/login.
- Complete a real Kinde sign-up at http://127.0.0.1:3000/register.
- Confirm the callback lands at /workspace.
- Confirm a newly linked user can create a project and that ownership checks work.
- Confirm an existing database user with the same verified email retains access to existing projects.
- Confirm Kinde logout returns to /login and invalidates the Kinde session.
- Add automated tests for Kinde redirect routes, backend proxy behavior, JWT rejection and identity linking.
- Migrate Playwright setup away from /api/auth/register and /api/auth/login.
- Remove or archive the unused legacy account/OAuth modules after tests are migrated.
- Update stale README wording that still describes the old /api proxy and the old 1024 MiB build cap.

### Required before production deployment

- Register production HTTPS callback, logout and origin URLs in Kinde.
- Provision production Kinde variables via the secret manager.
- Set the exact production KINDE_AUDIENCE.
- Confirm Kinde access tokens contain the required sub, iss, aud, exp and verified email claims.
- Run additive database migrations and back up the production database.
- Run the complete Python suite, frontend typecheck/build and Kinde-enabled Playwright suite.
- Validate PostgreSQL, Redis worker, readiness, backup/restore, rate-limit and sandbox gates.
- Review CSP, reverse-proxy forwarding, cookie policy and trusted-origin configuration.
- Perform a security review of token/JWKS cache behavior and identity-link concurrency.
- Deploy only after the external Kinde callback and end-to-end acceptance checks pass.

## 10. Exact next-step procedure

1. In the Kinde application, register:
   - http://127.0.0.1:3000/api/auth/kinde_callback
   - http://127.0.0.1:3000/login
   - http://127.0.0.1:3000/workspace
2. Confirm the ignored local .env.local contains all required Kinde variable names and correct local values. Do not print the file.
3. Install dependencies:

       npm.cmd ci
       .venv/Scripts/python.exe -m pip install -r requirements.txt

4. Start the local development profile:

       npm.cmd run app:dev

5. Open http://127.0.0.1:3000/login, complete Kinde sign-in, and verify the browser lands on /workspace.
6. Create a project, import a small public GitHub repository, create a snapshot and run an analysis.
7. Sign out, sign in again, and verify the same project remains visible.
8. Test an existing local user with a matching Kinde email and verify project ownership is preserved.
9. Migrate the e2e fixtures to an isolated Kinde test tenant or a server-side test double that signs/verifies test JWTs without weakening production validation.
10. Run the complete checks:

        npm.cmd run typecheck
        $env:CODEPULSE_NODE_MAX_OLD_SPACE_SIZE='4096'
        npm.cmd run build
        .venv/Scripts/python.exe -m pytest -q
        npm.cmd run test:e2e

11. Review and remove the legacy modules/tests identified above.
12. Update README and deployment documentation.
13. Commit only the intended migration and handover changes after reviewing git diff.
14. Do not publish until the real Kinde flow, ownership preservation and production gates pass.

## 11. Handover acceptance criteria

The migration can be considered complete when:

- Every sign-in, sign-up and logout action uses Kinde.
- No active backend route accepts the old password or legacy social OAuth flow.
- All protected API requests carry a server-injected Kinde bearer token.
- FastAPI rejects invalid tokens and accepts only tokens with the configured issuer/audience.
- Existing users and workspace ownership survive identity linking.
- Kinde-backed automated tests pass without storing real credentials.
- Full Python, TypeScript, production-build and Playwright checks pass.
- Production callback/origin/secret configuration is documented in the deployment system.
- No secret values appear in source, documentation, Git history additions, logs or test artifacts.

