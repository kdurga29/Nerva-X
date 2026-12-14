# Nerva X Final Development and Release Validation

## Authentication/profile follow-up — 2026-12-10

- Reused the project virtual environment: `.venv` with Python 3.13.3.
- Installed only the missing packages declared in `requirements.txt`: `PyJWT[crypto]>=2.10,<3` and `hypothesis>=6.120,<7`.
- Targeted authentication/platform regression suite: **37 passed, 0 failed** across `test_kinde_identity.py`, `test_kinde_security.py`, `test_account_controls.py`, `test_platform.py`, and `test_oauth_configuration.py`.
- Frontend `npm.cmd run typecheck`: **passed**.
- Frontend `npm.cmd run build`: **passed** on Next.js 16.4.6; auth/session/avatar and protected workspace routes emitted successfully.
- Fresh unauthenticated browser session: landing page exposed only theme toggle and Open Workspace; `/profile` and `/workspace` returned to `/`; `/api/auth/session` returned HTTP 401 with `{"error":"Unauthenticated"}` and no user data.
- No deployment, push, credential inspection, or authenticated storage state was performed.

### Remaining limitations

- A real interactive Kinde provider sign-in, persistence, profile update, and end-to-end logout remain operator-controlled and were not claimed as verified.
- The full Python suite and authenticated workspace Playwright flows were not rerun in this focused pass; existing report results remain historical unless explicitly marked above.
- Production HTTPS, external provider configuration, live AI/sandbox execution, and other release gates remain as documented below.

Validation update: 2026-12-10. WSL mirrored networking is configured with firewall protection retained and Redis bound to loopback. PostgreSQL migrations 1–4 are applied, its runtime role remains restricted, and the PostgreSQL/Redis worker-recovery suite passes 8/8 after fixing native-thread memory starvation. Release remains blocked on live Kinde provider configuration/authenticated browser acceptance and production-readiness gates.

## Authentication synchronization follow-up

- Root of the misleading sign-in screen: the Kinde-protected server page could pass its session check, then the client workspace called the FastAPI `/auth/me` endpoint. Its 401 handler silently discarded the error and rendered the logged-out CTA. The client now receives the server's Kinde-authenticated state and surfaces the API's 401 detail and reauthentication guidance instead; JWT validation is unchanged.
- Local Kinde SDK health configuration and the actual generated provider authorization redirect were checked: callback host/path, post-login workspace path, custom audience, connection ID propagation and state-cookie creation were correct. Backend issuer and audience configuration match the SDK configuration. These checks do not replace inspecting a real access token or callback trace.
- The user reports that a real Kinde sign-in now reaches the workspace. `npm.cmd run typecheck` and `npm.cmd run app:check` pass. The in-app browser connector remains unavailable; no authenticated Playwright run or browser storage inspection is claimed. Confirmation of the Profile/Sign Out controls is pending.

## Latest continuation — Kinde IDs and PostgreSQL runtime credential

- The user-supplied Google, GitHub, and Microsoft Kinde connection IDs passed the configured identifier format check and exact-write verification in ignored `.env.local`; the login HTML contains each ID in its provider link and renders all three controls enabled. Existing frontend environment variables were preserved. This does not independently prove that the IDs exist in the Kinde tenant.
- Restarted the lightweight application using `npm.cmd run app:dev`. Login returned HTTP 200 and rendered separate enabled Google, GitHub, Microsoft, and email controls. `npm.cmd run app:check` passed API health/readiness and frontend proxy checks.
- Rotated the potentially exposed PostgreSQL `codepulse_app` password, updated the ignored local profile, retained a DPAPI-encrypted pre-rotation profile backup, and verified the new restricted role can read schema version 4. The admin credential and DB privileges were not changed.
- No authenticated sign-in was claimed: this session has no available browser connector. The user must complete the real provider/email flow at `http://127.0.0.1:3000/login` and verify `/workspace`; no token, OTP, credential, or browser storage state was requested or exposed.
- Redis timing: the latest passing worker artifact is **8/8 in 204.69s**, with the Redis restart/outbox/cancellation case at **164.863s**. Earlier failed output is superseded by the later passing artifact. The test had stored its `appendfsync=always` AOF on the Windows-mounted workspace and launched Redis through WSL. I changed the test to hold WSL open during the case and use guest-native `/tmp` for AOF (then copy the final evidence back), preserving durability settings. The updated test passes syntax/diagnostics but is **not rerun**. A first targeted run passed 4 tests and skipped 4 because no Redis test URL was supplied; the subsequent Redis start left about 153 MiB free, so WSL was terminated and further service tests deferred. The performance improvement remains unverified.

Date: 2026-12-09  
Decision: **BLOCKED — not production-release ready**

## Completed and verified

### Fresh continuation checks (2026-12-10)

- `npm.cmd run typecheck`: passed.
- `.venv/Scripts/python.exe -m pytest -q`: **136 passed, 17 skipped, 0 failed** (98.17s; 175 upstream PyTorch Geometric deprecation warnings).
- `npm.cmd run build` with `CODEPULSE_NODE_MAX_OLD_SPACE_SIZE=4096`: passed on Next.js 16.4.6; emitted auth, backend proxy, login/register, and workspace routes.
- `npm.cmd run app:check`: API health, API readiness, and frontend backend-proxy health passed.
- `CODEPULSE_E2E_EXISTING=1 npm.cmd run test:e2e`: **4 passed, 4 skipped** (53.5s). Auth controls/responsive themes and public landing/demo pass; authenticated workspace tests skip because no operator-created real Kinde storage state is available.
- `npm.cmd audit --offline` and `.venv/Scripts/python.exe -m pip_audit -r requirements.txt`: no known vulnerabilities. `git diff --check`: clean.
- WSL 3.0.5 mirrored mode is active in the per-user `.wslconfig` with `firewall=true`, DNS tunneling, a 3 GiB memory cap, 2 CPUs, 1 GiB swap, and gradual memory reclaim. Windows Firewall profiles remained enabled; no firewall rules were changed. A full `.wfw` export required administrator elevation, so a local firewall-profile snapshot and prior-config-absent marker were retained under ignored `.codepulse/system-backups/`.
- With the repository keepalive probe, Windows-to-WSL Redis ping passed and Redis listened only on `127.0.0.1:6379`/`::1:6379`. Docker 29.1.3 reported `userns`, seccomp, and cgroup namespaces; Docker, Redis, and Ollama systemd services were active, and both local Qwen models were present. This is service/daemon verification, not fresh inference or a new container OOM run; physical RAM remained below 1 GiB, so no model was loaded.
- Initial PostgreSQL inspection found only schema version 1. A DPAPI-encrypted backup was created and restored with all table hashes matching; the older existing backup was preserved. Additive migrations were applied with the existing admin identity. Follow-up verification confirmed versions **1–4** and a restricted runtime role.
- Authenticated workspace API exercise against that PostgreSQL database (repository test-only identity adapter, not a real Kinde token) passed identity mapping, project/snapshot creation, completed impact analysis, ownership/detail, and cleanup. The missing migrations—including the Kinde OAuth identity table—were the database failure mechanism behind the PostgreSQL workspace error; live Kinde behavior remains unverified.
- PostgreSQL/Redis worker acceptance: **8 passed, 0 skipped, 0 failed**. The two-supervisor coordination case completed in 10.863s; isolated Redis AOF restart/outbox/cancellation recovery passed but took 164.863s (204.69s overall under resource pressure).
- The reproduced 80-second supervisor timeout logged OpenBLAS allocation failures in spawned children, followed by `worker_dispatch_unavailable`. [worker.py](codepulse/worker.py) now defaults OpenBLAS/OMP/MKL pools to one thread when the operator has not set a value. The full supervisor/recovery rerun passed 8/8. The Redis restart test accepts redis-py's expected SHUTDOWN socket timeout while still requiring the server process to exit and recovery assertions to pass.
- Backup validation no longer prunes older encrypted backups automatically. The prior backup remained present after fresh validation.
- `scripts.check_completion_services` is a short-lived probe and may observe WSL stopped after it exits; `scripts.resume_validation probe` holds the guest open while verifying services.
- An initial isolated Playwright launch was blocked by an already-running Next dev server on port 3000; it did not terminate or alter that server. Existing-server mode then completed successfully.
- PostgreSQL workspace failure mechanism is fixed and verified through the test identity adapter. Real Kinde callback/JWKS and provider login are still unverified; no live Kinde session is claimed.

- Audited [PROJECT_HANDOVER.md](PROJECT_HANDOVER.md), the repository structure, current uncommitted diff, environment variable names, authentication boundary, frontend routes, backend routes, Docker runner, and test inventory.
- Preserved the existing Kinde migration and custom `codepulse-api` audience. No legacy password or social OAuth endpoint was restored.
- Hardened the Next server proxy so browser-supplied `Authorization` and cookies are not forwarded; only the server-acquired Kinde access token is injected. Added a bounded 240-second upstream timeout.
- Hardened Kinde token handling for empty bearer values, issuer-specific JWKS client reuse, and normalized verified-email matching.
- Added focused Kinde security coverage for empty-token rejection and case-insensitive verified-email ownership linking.
- Confirmed `.env` values were not printed or copied. No tracked source secret pattern was found; `.env` and `.env.local` remain ignored.
- Confirmed the frontend production build emits Kinde auth and backend proxy routes.
- Migrated stale Python authentication fixtures to a test-only Kinde adapter and migrated Playwright setup/workspace tests away from removed password/OAuth endpoints. Production JWT validation remains real RS256/JWKS/issuer/audience/expiry/subject validation.
- Fixed the production `rate_limit` import regression exposed by the migrated tests.
- Verified the pointer-controlled spherical network in [code-observatory.tsx](./src/components/code-observatory.tsx): generated node/edge sphere, pointer drag, touch pointer capture, inertial motion, idle rotation, pointer-following camera, reduced-motion-aware parent control, low-power canvas, and WebGL fallback.
- Replaced the obsolete combined authentication link with separate Google, GitHub, and Microsoft controls using the Kinde SDK `authUrlParams.connection_id`; missing IDs render disabled controls instead of silently falling back to hosted provider selection. Added email input/OTP entry through the official Kinde route using `login_hint`.

## Fresh test evidence

| Check | Result | Notes |
|---|---:|---|
| `npm.cmd run typecheck` | **Passed** | Fresh run after proxy changes. |
| `npm.cmd run build` | **Passed** | Next.js 16.4.6; 8 generated routes; 4 GB Node heap setting. |
| Focused Kinde/auth regression tests | **51 passed, 2 skipped** | Includes migrated Kinde identity/security, ownership and account-control tests. |
| Full Python suite | **136 passed, 17 skipped, 0 failed, 0 errors** | Fresh rerun after fixture migration and `rate_limit` fix. |
| Chromium public Playwright regression | **4 passed, 1 skipped** | Marketing/demo/features/auth controls passed in 48.2s. Authenticated workspace test is explicitly skipped without a real Kinde storage state; it is not disabled or weakened. |
| `npm.cmd run app:check` | **Passed** | Backend health, readiness, and `/api/backend/health` proxy all returned healthy. Fixed supervisor checks that incorrectly queried frontend `/api/health`. |
| Existing PostgreSQL migrations/workspace | **Passed** | Versions 1–4 applied; runtime role still restricted; actual DB accepted identity lookup, project/snapshot, impact analysis, ownership/detail, and cleanup using the test-only identity adapter. |
| PostgreSQL/Redis worker recovery | **Passed** | Fresh isolated cluster: 8 passed, 0 skipped; two-supervisor case 10.863s; AOF/outbox/restart/cancellation test passed (164.863s). |
| Mirrored Windows-to-WSL Redis | **Passed** | Windows localhost ping passed. Guest Redis is loopback-only; Windows Firewall profiles remain enabled and WSL firewall is enabled. |
| WSL/Ollama/Docker services | **Passed with limits** | Keepalive probe verified services, models, Docker 29.1.3 and userns/seccomp. No fresh model inference or sandbox OOM run due low available memory. |
| Live local HTTP smoke checks | **Passed** | API health/readiness and `/api/backend/health` are 200; authenticated PostgreSQL workspace flow passed with test-only identity. Real Kinde/JWKS remains unverified. |
| In-app browser | **Unavailable** | Browser discovery returned no available browser. |
| WSL services | **Passed when guest is held open** | Redis 7, Docker 29.1.3, Ollama and two local Qwen models active; WSL exits after its last process unless the integration supervisor keeps it alive. |
| Ollama live inference | **Historical pass; not freshly rerun** | Earlier Qwen 0.5B returned `READY`; Qwen 1.5B passed the authenticated patch workflow. Current low-memory checks verified model availability only. |
| Redis worker integration | **Passed** | Fresh 3-test rate-limit/durable-worker set and 8-test PostgreSQL/Redis restart/recovery group passed. |
| Isolated PostgreSQL validation | **Passed** | Fresh temporary PostgreSQL/Redis group 8/8; existing profile DB upgraded to versions 1–4 after encrypted backup. |
| Docker sandbox validation | **Daemon/security passed; execution historical** | Current daemon reports user namespaces/seccomp/cgroups. Earlier full timeout/OOM/cleanup probes passed; no new OOM container run under current memory pressure. |
| Semantic CodeBERT/FAISS | **Historical pass; not currently verified** | Prior Requests v2.32.3 results: keyword recall@5 0.625/MRR@5 0.5417; hybrid recall@5 0.625/MRR@5 0.5625. |
| Playwright public browser tests | **Passed** | Marketing/accessibility/theme: 1 passed; demo/features: 2 passed. |
| Earlier PostgreSQL/Redis supervisor rerun | **Historical** | Prior run was 7 passed/1 skipped in 48.14s; superseded by the fresh 8/8 run and measured/fixed OpenBLAS allocation failure. |

## Remaining blockers

1. Complete real Kinde sign-in, sign-up, callback, session persistence, logout and ownership preservation. Provider IDs are configured locally, but tenant validity and authenticated Playwright scenarios await an interactive real login.
2. Run fresh Ollama inference/RAG/AI patch and Docker sandbox execution after physical-memory headroom recovers; current checks verified models and Docker security capabilities, not inference/containment execution.
3. Reduce the 164.863s Redis restart test latency. The two-supervisor job-completion case now completes in 10.863s after the native-thread resource fix.
4. Perform real-repository change-impact evaluation with additional labeled ground truth. Existing BugsInPy metrics are a small pilot and are not general accuracy certification.
5. Complete production HTTPS, secret-manager, reverse-proxy, sustained load/recovery, external backup/disaster recovery, and multi-tenant hostile-execution acceptance. Local role separation and encrypted restore pass but do not certify deployment.

## Exact manual Kinde dashboard instructions

1. In **Settings -> Applications**, open Nerva X and add callback `http://127.0.0.1:3000/api/auth/kinde_callback`.
2. Add logout redirect `http://127.0.0.1:3000/login`. Register HTTPS production values separately; `localhost` and `127.0.0.1` differ.
3. Go to **Settings -> Environment -> Authentication**. Add/configure Google, Microsoft, and GitHub under Social connections, configure email OTP/passwordless, then copy each tile's **Connection ID**. Enable the four methods for Nerva X under **Application -> View details -> Authentication**.
4. The local variables `KINDE_GOOGLE_CONNECTION_ID`, `KINDE_GITHUB_CONNECTION_ID`, and `KINDE_MICROSOFT_CONNECTION_ID` are now configured in ignored `.env.local`. Confirm the IDs correspond to the enabled tenant connections by completing one real sign-in. Do not put client secrets in these variables or source. Nerva X does not implement local password/provider OAuth endpoints.
5. Google: create a Google OAuth web client, add Kinde's displayed redirect URI in Google Cloud Console, then enter the client ID/secret in Kinde and enable it.
6. Microsoft: create an Entra app registration, use Kinde's displayed redirect URI, create a client secret, select the required account type/tenant, then enter client ID/secret/tenant in Kinde and enable it.
7. GitHub: create the OAuth/connected-app credentials requested by Kinde, use Kinde's displayed callback URI, enter client ID/secret in Kinde, and enable it. This remains separate from repository import.
8. In Kinde's API/audience configuration, create/select `codepulse-api` and ensure the application requests it. The backend requires `aud` to match `KINDE_AUDIENCE`.
9. Verify a real token contains `sub`, `iss`, `aud=codepulse-api`, `exp`, and `email_verified=true`; never store the token in source/logs/reports.

References: [Kinde callback URLs](https://docs.kinde.com/get-started/connect/callback-urls/), [Kinde social sign-in](https://docs.kinde.com/authenticate/social-sign-in/add-social-sign-in/), [Kinde GitHub connected app](https://docs.kinde.com/integrate/connected-apps/github-connected-app/).

After dashboard setup, run one headed manual authentication:

```powershell
$env:CODEPULSE_KINDE_STORAGE_STATE="$pwd\\.codepulse\\kinde-state.json"
npx.cmd playwright test tests/e2e/kinde-auth.setup.ts --headed --project=chromium
npm.cmd run test:e2e
```

## Release recommendation

Keep production release blocked until the operator-controlled Kinde flow is verified, the Redis restart latency is understood, and the remaining production readiness gates are completed. Local service, API, auth-UI, worker recovery, and public-browser gates have measured evidence; some AI/sandbox evidence is historical only. No deployment, commit, push, or user-data deletion was performed. The approved PostgreSQL runtime-password rotation is complete.

## Production frontend / refresh validation — 2026-12-10

- Root cause: `app:light-ai` explicitly launched `next dev`, enabling HMR in the normal light-AI command. Changed it to use the supervisor's standalone production frontend; `app:dev` remains the explicit HMR development command. README and handover instructions now state that a production build is required first.
- `npm.cmd run build`: **passed** on Next.js 16.4.6 (Webpack); all app/API/auth routes emitted.
- Stopped the development supervisor tree. Production frontend-only Playwright checks passed: marketing/navigation/accessibility (**1 passed, 24.5s**) and authentication controls/responsive forms (**1 passed, 9.2s**). Neither encountered context-destroying navigation; the tested flows did not refresh continuously.
- `app:light-ai` could not launch its API: the existing guard measured **631 MiB free physical RAM**, below its **768 MiB** minimum (commit headroom was sufficient). The production frontend was therefore tested separately; the demo/API flow returned connection refused and is not a product regression.
- Real model inference and authenticated AI Code Assistant, Regression Lab, and Fix Studio flows remain unverified because of the RAM gate and absent Kinde browser state. Authentication behavior was not changed; earlier 401s were unauthenticated `/auth/me` checks after development remounts, not a redirect loop.
