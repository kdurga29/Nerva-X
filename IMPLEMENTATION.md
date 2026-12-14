# Nerva X implementation checklist

## Registration failure investigation — 2026-12-06

- [x] Reproduce the actual browser failure: registration POST from the updated port-3001 frontend returned HTTP 403, `Request origin is not allowed.`
- [x] Trace origin policy and fix development-only allowlisting for `http://localhost:3001` and `http://127.0.0.1:3001`; keep production explicit-HTTPS origin rules unchanged. Update `.env.example`.
- [x] Preserve CSRF protection: browser requests from the configured port 3000 succeed; an attacker origin remains rejected.
- [x] Run focused auth/security/migration tests: **14 passed**. Pylance found no syntax errors in the backend middleware and touched tests.
- [x] Verify readiness/schema and real browser email flow on port 3000: readiness 200; register 201; session persists after reload; logout 401; login 200; recovery-code reset 200; login with new password 200; recovery-code replay 401; final logout 401.
- [x] Verify provider routes: availability returns 200 with all providers disabled; each provider start returns 503 while credentials are absent (not 404). No provider success was simulated.
- [x] Identify the frontend collision: port 3000 serves stale markup; port 3001 serves the updated UI. The running API still rejects writes from 3001 because it has not loaded the source allowlist fix.
- [x] Use the newly authorized synthetic `example.invalid` account in the live browser: registration 201, session after reload 200, logout 401, login 200, final logout 401. Credentials were not recorded.
- [x] Leave earlier consented synthetic accounts unchanged; three synthetic accounts total remain in the configured database because no account-deletion route exists. No direct SQL cleanup was performed.
- [ ] Restart the API safely to activate the port-3001 fix; latest free RAM was 623 MiB, below the 1,024-MiB guard. No services were stopped or started.
- [ ] Complete real Google/GitHub authentication after provider credentials and callback registration are supplied.

## Authentication and OAuth refinement — 2026-12-06

- [x] Use recognizable Google and GitHub marks in identically sized provider buttons; retain the pulse mark and remove the redundant account label.
- [x] Implement optional server-side OAuth/OIDC authorization-code flows with PKCE, signed short-lived state, provider identity persistence, and provider-specific callback routes.
- [x] Keep provider secrets server-only; show availability without disclosing credentials, and keep email/password sign-in usable when providers are not configured or availability cannot be checked.
- [x] Prevent OAuth from bypassing disabled production public registration; do not link an existing account unless the provider email is verified.
- [x] Preserve registration, login, logout/session cookies, and one-time recovery-code password reset.
- [x] Trace Google and GitHub provider actions through Auth.js; preserve state validation in the OAuth handler.
- [x] Run focused authentication and migration regressions: **14 passed**; TypeScript check passed; Pylance reported no syntax errors in the OAuth module and tests.
- [x] Browser-verify current authentication on canonical port 3000; see the latest investigation section above for exact responses.
- [ ] Rebuild/restart after memory headroom is safely above the guard; the running port-3001 API has not yet loaded the new origin rule.
- [ ] Complete real Google/GitHub callback round trips: blocked until provider credentials and redirect URIs are configured.
- [x] Document the required provider variables, callback URLs, and migration requirement in `.env.example` and deployment/verification guidance.

## Latest frontend correction pass — 2026-12-06

- [x] Replace the hero's simple presentation with a premium dependency scene using visible spherical nodes, connected lines and a highlighted central node.
- [x] Preserve subtle parallax, pointer response and motion controls without decorative random particles.
- [x] Remove the Python/JavaScript/TypeScript, source-backed dependency and approval-controlled verification metadata strip.
- [x] Replace the undersized middle informational section with balanced source, dependency and evidence cards.
- [x] Reduce the footer to a minimal pulse-branded footer; remove the descriptive text and footer route links.
- [x] Refine sign-in and sign-up with pulse branding and Google/GitHub controls.
- [x] Run TypeScript and production build validation.
- [x] Inspect 1440 px, 768 px and 390 px layouts and confirm no horizontal overflow across public routes.
- [x] Stop the temporary preview after visual verification.

## Premium frontend redesign — 2026-12-06

- [x] Rebuild the public visual system around a refined violet-and-white palette with dark support.
- [x] Replace the landing hero's abstract presentation with a meaningful dependency-analysis graph and flowing impact links.
- [x] Restore and consistently apply the recognizable pulse logo in navigation and authentication surfaces.
- [x] Refine the landing, features, demo, authentication and workspace presentation.
- [x] Add realistic sign-in and sign-up social-provider controls, password visibility, validation, loading, error and success states.
- [x] Add an existing-API recovery-code password reset flow for the Forgot password action.
- [x] Run TypeScript checking and the bounded production build successfully.
- [x] Inspect desktop, tablet and mobile landing/auth previews; no horizontal overflow was detected across public routes.
- [x] Stop the temporary frontend preview after responsive validation.
- [ ] Re-run the complete frontend E2E suite with its isolated backend when service memory is available.
- [ ] Continue the pending PostgreSQL, Redis, Docker and Ollama runtime acceptance only when memory guards pass.

## Resume validation continuation — 2026-12-06

- [ ] Complete the four pending PostgreSQL integration tests using a disposable test database.
  - Blocked safely: follow-up memory was 958 MiB free physical RAM / 4,735 MiB commit, below the 1,024-MiB physical guard.
- [ ] Validate PostgreSQL, Redis, Docker and Ollama sequentially.
  - PostgreSQL, Redis, Docker and Ollama were not started after the memory guard failed.
- [ ] Verify restart recovery and live AI functionality.
  - Not run; no owned service was launched.
- [ ] Complete the remaining integration tests.
  - Not run; no synthetic pass or skip was added.
- [x] Retain source snapshots until explicitly deleted by the user.
  - No snapshot deletion or cleanup was performed.
- [x] Monitor memory before service startup and stop safely on a breached threshold.
  - Initial probe: 1,035 MiB physical / 4,898 MiB commit; follow-up: 958 MiB / 4,735 MiB. Startup stopped.
- [x] Update the delivery report and implementation checklist with actual continuation results.
  - Updated in [this delivery report](docs/implementation-report.md) and this checklist.

## Final read-only backend audit ? 2026-12-06

- [x] Review all 55 runtime/core/legacy backend modules and catalogue 36 HTTP endpoint declarations.
- [x] Run every configured Python test with integrations enabled: **117 passed; 0 failures/errors/skips**, 23 files, sequential processes. [Actual results](docs/benchmarks/backend-audit-suite.json).
- [x] Validate existing GNN checkpoints without repeating benchmark training; verify real semantic MCP, Ollama and Docker tests.
- [x] Record RAM/commit pressure, service/role status, bounded health-load latency and cached real-repository static analysis.
- [x] Reproduce and report three lifecycle/error bugs without fixing application code.
- [x] Verify 163 source/config/test/frontend hashes unchanged; no publishing/deployment or dependency installation.
- [x] Follow-up: verify sanitized route/middleware/database errors, deletion/admission/completion fencing, terminal SSE handling, quota serialization and source-free progress logs; focused suite **20 passed, 4 PostgreSQL tests skipped**. [Current results](docs/implementation-report.md#backend-audit-remediation--2026-12-06).
- [x] Confirm Compose source separates migration and runtime database identities; YAML parsed without starting services.
- [x] Check existing `/api/health` and `/api/ready` endpoints without exposing credentials: both returned HTTP 200; the configured database query/schema check passed.
- [x] Read non-secret health capability fields: runtime profile empty, execution disabled, semantic model unavailable, local model unavailable.
- [x] Inspect retention implementation: terminal jobs/work items and patches have bounded age-based cleanup; expired credentials are removed in batches.
- [ ] Set and validate source-snapshot retention; snapshots remain preserved pending an explicit data-retention policy.
- [ ] Verify PostgreSQL dialect/restricted-role permissions, Redis availability and Compose runtime configuration; readiness does not disclose the database dialect and Redis is conditional.
- [ ] Start/check PostgreSQL, Redis and Docker; current snapshot is 654 MiB free RAM / 2,458 MiB commit headroom (below the documented 1,024/3,072 MiB integration guard). No services were started.
- [ ] Run PostgreSQL/Redis restart recovery, the four PostgreSQL tests and the complete live-integration suite; current runtime enablement remains unverified.
- [ ] Address remaining global capacity controls and production TLS/proxy/isolation/backup gates.
- [ ] Validate configured full-stack deployment, PostgreSQL multi-worker/Redis-daemon recovery, sustained load and security/backup/account-operation gates.

**Not production-ready.** Full classifications and blockers: [final backend audit](docs/final-backend-audit.md). Earlier sections are historical.

## Final runtime validation — 2026-12-06

**The six former live skips are now 6 passed, 0 failed/errors/skipped, in sequential processes.** This is focused live acceptance, not a newly repeated complete suite. The frontend is unchanged; no model training, publication or deployment occurred. [Current evidence](docs/benchmarks/final-runtime-six-tests.json), [delivery report](docs/implementation-report.md).

- [x] Inspect Windows/WSL RAM, swap, commit headroom and memory pressure; record samples and host resource-exhaustion events.
- [x] Start the existing Ubuntu guest normally; recover Docker/Redis/Ollama without disk, distribution or Windows recovery changes.
- [x] Validate real Redis rate limits, TTL, lease recovery, fencing, lost dispatch and persisted results: 3 tests passed.
- [x] Validate an owned supervisor crash/restart, active cancellation, stale-result fencing and subsequent work with real Redis/isolated SQLite: 4 checks passed.
- [x] Refresh pinned modern Docker containment/timeout/OOM/cleanup evidence; real differential verification passes.
- [x] Validate actual configured 1.5B agentic investigation and authenticated AI-generated patch approval/Docker verification: both pass.
- [x] Retain the 60-second cold-model timeout and rejected 0.5B no-op patch; do not claim general repair accuracy.
- [x] Run 58 security/configuration contracts; verify actual restricted PostgreSQL privileges and durability settings.
- [x] Correct the audited filelock dependency from 4.2.4 to 4.3.0; lock semantics, pip compatibility and post-update real CodeBERT/FAISS pass.
- [x] Fresh auditable Python and npm-production advisories: zero; document the unaudited custom torch CPU wheel and OS/native coverage gaps.
- [x] Check source-release hygiene and confirm unchanged frontend hashes; document sequential reproduction and low-resource alternatives.
- [ ] Maintainer review of exact release files/canonical Git remote and private vulnerability-reporting destination before publication; no publication is authorized here.
- [ ] Production Compose credential separation, Redis-daemon restart/AOF policy, PostgreSQL multi-worker faults, sustained/concurrent load and memory acceptance.
- [ ] Deployment-host TLS, image/OS audit, external encrypted recovery/key retention and hostile-tenant threat review.
- [ ] Reliable general-purpose AI repair/model quality. Controlled-fixture success and a smaller-model investigation do not establish these claims.

## Current local delivery — 2026-12-06

The site runs at http://127.0.0.1:3000 with PostgreSQL. **Complete optional runtime acceptance remains blocked.** Entries below this section retain historical evidence. [Current report](docs/implementation-report.md), [startup commands](docs/verification.md), [fresh services](docs/benchmarks/completion-services.json).

- [x] Correct `web_api` startup to `codepulse.api:app` using the project virtual environment and root working directory; dependencies pass `pip check`.
- [x] Provide `npm.cmd run app`, `app:dev` and `app:check`; verify real readiness/proxy connectivity and duplicate-start refusal.
- [x] Start/reuse prepared PostgreSQL without provisioning accounts or changing roles/data; validate persistent snapshots and two isolated PostgreSQL tests.
- [x] Extend the graphite/citron identity across authentication and all workspace sections; correct forms, code panes, typography, mobile tables and dark hover contrast.
- [x] Distinguish hypothetical investigations from detected snapshot changes; correct overview and connection errors.
- [x] Bound silent assistant streams, show elapsed time, preserve cancellation and add analysis polling fallback.
- [x] Center/fit real dependency graphs, clear stale selections and highlight only recorded path edges; retain accessible list/source controls.
- [x] Run every Python file sequentially and supplement deferred batches: **111 passed, 6 existing live-service skips, 0 failures/errors**. [Deduplicated evidence](docs/benchmarks/completion-summary.json).
- [x] Validate actual CodeBERT/FAISS and semantic MCP; five GNN unit tests pass without repeating benchmark training.
- [x] TypeScript, production build and dependency compatibility pass; limit concurrency and monitor RAM/commit headroom.
- [x] Production Chromium **5 scenarios passed**; real Requests **5 checks passed**, no page errors, explicit retrieval-only scope.
- [x] Check all seven requested viewport widths; capture, inspect and correct desktop/tablet/mobile and dark-theme [screenshots](docs/screenshots/completion/).
- [x] Preserve source data, security, free local architecture and model weights; no publication/deployment or privileged account tools.
- [ ] Restore WSL/Redis/Ollama/Docker with sufficient memory; six earlier live failures/two teardown errors are not certified resolved by opt-in skips.
- [ ] Fresh actual Ollama/agentic answers, generated-patch verification and live durable-worker restart/recovery/cancellation acceptance.
- [ ] Sustained rendering/inference/load acceptance and reliable public-repository AI repair; no unsupported speed, 60-fps or accuracy claim.

## Frontend transformation — 2026-12-03

- [x] Replace the previous visual system with a distinctive graphite-and-citron identity, polished light/dark modes, responsive layouts, and reduced-motion support.
- [x] Redesign the homepage, Features, interactive demo, login/registration, and every project workspace section without replacing existing API-backed behavior.
- [x] Clarify workspace navigation and headings for change impact, AI Code Assistant, Regression Lab, Fix Studio, History, and Settings.
- [x] Keep the 3D explorer connected to actual analysis nodes; show concise function/file references, preserve search/filter/zoom/source actions, and explain empty dependency results.
- [x] Keep the existing Three.js stack and runtime dependencies; no packages, models, backend behavior, security controls, or project records were added or changed.
- [x] TypeScript check and production build pass.
- [x] Platform Playwright suite passes: **3 passed, 0 failed**, with accessibility and desktop/tablet/mobile layout checks.
- [x] Capture and visually inspect desktop, tablet (768 px), mobile (390 px), dark-mode, 3D impact, and workspace screenshots in `test-results/`.
- [x] Start the redesigned frontend at http://127.0.0.1:3000. The frontend is running without starting AI inference, Docker regression workloads, model training, or deployment services.

## Current release gates — 2026-12-03

**Release blocked.** On 2026-12-03 the Ubuntu guest remained stopped, Redis/Ollama were unavailable, and Docker CLI/service were absent. PostgreSQL accepted connections on host port 5432, but the configured Nerva X port 55432 did not respond; the process on API port 8000 returned 404 for readiness. The host had 599 MiB free physical memory and a 0 MiB available-memory counter, so WSL startup and another full suite run were deferred to avoid a host crash. The latest measured optional suite remains **110 passed, 6 failed, 2 errors, 0 skipped**; exact failures and current checks are recorded in the [delivery report](docs/implementation-report.md), [service evidence](docs/benchmarks/release-services.json), and [suite aggregate](docs/benchmarks/release-complete-suite.json).

- [x] Validate exact source quotes/lines, reject fabricated citations, abstain on empty support and state uncertainty. Contracts pass; real post-change AI acceptance remains below.
- [x] Diagnose recorded tqdm enumeration loss; reject removed return wrappers and signature/default changes; label suggestions experimental and require unchanged-test verification.
- [x] Implement at most two failure-feedback repair attempts with targeted retrieval, explicit execution approval and no test edits. Unit contracts pass; live public execution remains below.
- [x] Profile actual Requests retrieval, cache query/index results, reduce semantic input windows and stream owned progress/validated excerpts. Retrieval measured 50.034 s cold / 2.752 s cached before the final index cache.
- [x] Implement Redis dispatch with SQL-persisted work, fenced leases, bounded retries, heartbeat/reconciliation, cancellation and process deadlines. Independent SQL/OS contracts pass; real Redis acceptance remains below.
- [x] Configure persistent SCRAM PostgreSQL, preserve/copy SQLite data and deny runtime DDL/superuser/database/role creation.
- [x] Real encrypted local PostgreSQL dump/decrypt/restore matches every table hash; no plaintext backup retained.
- [x] Nonced production script CSP blocks actual injected inline HTML and preserves hydration; production registration defaults off; source/candidate/task retention is bounded.
- [x] Production platform browser: 3 passed. Actual Requests/PostgreSQL: 5 passed, zero page errors, explicit retrieval-only source results.
- [x] Bounded fixed-loopback API/PostgreSQL probe: 120 requests, concurrency 8, all HTTP 200, p95 857.52 ms. Earlier slower samples retained; sustained capacity remains below.
- [ ] Fresh real AI answers demonstrate relevant source support and appropriate abstention after grounding changes.
- [ ] Real bounded public tqdm repair passes unchanged regressions; never certify failed/unverified suggestions.
- [ ] Real Redis worker crash/restart/recovery, cancellation, multi-worker and native-memory stress acceptance.
- [ ] Fresh full-AI latency improvement over 81.155 seconds; retrieval timing alone does not establish it.
- [ ] Complete optional suite passes with zero failures/errors; latest **110 passed, 6 failed, 2 errors, 0 skipped**. Live Redis/Ollama/Docker failures remain; historical 103-pass evidence is not current acceptance.
- [ ] Sustained/inference/container and adversarial multi-tenant load acceptance.
- [ ] Privileged account provisioning/recovery/revocation capability: automatic approval review rejected adding it without explicit authorization. Not added/run; approval requested.
- [ ] Deployment-host TLS/reverse proxy, immutable-image/OS review, tenant/worker threat review and encrypted external backup/key retention/disaster recovery.
- [ ] Publication/deployment — not authorized and not performed.

## Historical completed work — through 2026-12-02

Historical complete suite: **103 passed, 0 failed, 0 errors, 0 skipped**. Historical real AI acceptance is evidence of those dated runs, not today's availability. [Historical suite](docs/benchmarks/workspace-complete-suite.json).

- [x] Preserve the existing frontend design, project structure and original functionality.
- [x] Run production/full npm and installed-Python advisory audits; update affected dependencies and revalidate real semantic models, retaining CPU-wheel limitations.
- [x] Reject malformed/non-HTTPS production origins before storage; validate secure cookie flags.
- [x] Actual isolated PostgreSQL application-data backup/restore with persisted authorization, snapshots, results and candidate integrity; deployment-host recovery remains open.
- [x] Production frontend browser suite: 3 passed / 0 failed; TypeScript and production build pass. Actual AI/runtime browser validation remains separate below.
- [x] Investigate all 2,181 original unresolved calls; improve same-source resolution to 1,532 unresolved / 776 edges, retaining every remaining diagnostic.
- [x] Genuine CodeBERT encoding, FAISS vector search and persistent model/content-addressed storage; real HTTP and semantic MCP validation.
- [x] Install approved free Ollama, Docker and Redis inside existing WSL; select CPU quantized models after hardware inspection.
- [x] Actual 1.5B coding-model inference and bounded, read-only model-selected investigation with cited source observations.
- [x] Correct churn, label/duration validation, duplicate change identities, dependent counts and edited-test leakage.
- [x] Acquire pinned public BugsInPy inputs and execute paired regressions only in Docker; retain failures/exclusions and actual provenance.
- [x] Train/evaluate real GraphSAGE, GAT and GCN for 80 epochs on eight observed paired graphs, 191 function labels.
- [x] Reproducible common comparison expanded to all six repository assignments and three training seeds / 54 real 80-epoch GNN fits; identical held-out observations and hashes.
- [x] Diagnose original learned AP 0.5222 versus static 0.6063 without rewriting original observations or claiming general superiority.
- [x] Actual PostgreSQL migration/persistence/jobs/ownership/deletion integration in isolated temporary clusters.
- [x] Actual Redis shared rate limiting and TTL integration; no flushing of unrelated data. Restart durability is not claimed.
- [x] Attested pinned Docker images; actual read-only/network/privilege/resource/timeout/OOM/output/cleanup containment probes.
- [x] Approval-controlled actual baseline/changed/corrected test execution, unchanged test inventories, persisted outcomes and minimal existing-UI controls.
- [x] Actual model-generated controlled-fixture patch verification through the authenticated API with unchanged tests.
- [x] Diagnose recorded tqdm no-op/default-argument failures and validate statement-only rejection of broad signature edits.
- [x] Diagnose WSL sharing failure using elevated handle inspection, read-only sharing probes, VHDMP/System events and bounded graceful HCS shutdown; record memory-exhaustion/flush-failure timeline and unresolved kernel-reference boundary. See [diagnosis](docs/wsl-disk-lock-diagnosis.md).
- [x] Verify the published minimal tqdm forwarding fix in Docker against unchanged tests; preserve its signature and reproduce the buggy failure. [Reference evidence](docs/benchmarks/recovered-tqdm-reference.json).
- [ ] Fresh public tqdm guided model repair passes actual unchanged regression tests; both fresh model attempts failed. [Actual outcomes](docs/benchmarks/llm-patch-verification.json).
- [x] Official MCP client integration tests exercise all eight read-only tools, path/type rejection and semantic persistence.
- [x] Actual browser workflow with local inference, agentic investigation, approval and Docker patch verification: 1 passed against the production frontend. [JUnit](docs/benchmarks/recovered-browser-browser.xml).
- [x] Complete Python suite passes with all optional runtime tests enabled and zero skips: 103 passed. [JUnit aggregate](docs/benchmarks/workspace-complete-suite.json).
- [x] Verify user-recovered Ubuntu, Redis/Ollama/Docker and both containment attestations; all four former failures pass. No destructive recovery performed.
- [x] Install the missing Ubuntu Compose plugin and validate the existing configuration without starting or deploying a stack. [Configuration evidence](docs/benchmarks/recovered-compose-validation.json).
- [x] Verify development and production frontend startup, FastAPI startup and the local integration profile; preserve the existing standalone launcher and build-time API target.
- [x] Refresh production-readiness review with actual audits, restore, runtime/browser/suite results and explicit remaining deployment gates. [Review](docs/production-readiness.md).
- [x] Reproduce the actual Requests Source Assistant failure in Playwright and diagnose the 240.705-second HTTP 500 / proxy reset.
- [x] Verify real cited Ollama answers for repository-wide Requests and focused tqdm questions; cold Requests completes in 81.155 seconds.
- [x] Add and validate visible progress, loading, cancellation, deadline and error handling; preserve answers between tabs.
- [x] Fix checkbox alignment, explain sparse dependencies/static ranking, classify external versus unresolved calls, group and paginate unlinked tests.
- [x] Exercise real repository import, comparison, graph/source controls, history, export, Regression Lab, settings, account flow and Fix Studio through Playwright. [Actual workspace evidence](docs/benchmarks/workspace-browser-validation.json), [public repository checks](docs/benchmarks/public-repository-workspace.json).
- [ ] Certify factual accuracy of generated answers; a measured tqdm explanation hallucinated a detail and the latest real UI patch candidate is unverified and incorrect.
- [ ] Statistically supported general-purpose model accuracy, calibration and reliable autonomous real-repository repairs.
- [ ] Durable out-of-process jobs and enforceable parser cancellation.
- [ ] Deployment-host backups/restore, multi-tenant container threat review and public-production certification.
- [ ] Publish/deploy — explicitly not authorized; nothing published or deployed.

Benchmarks remain a three-project pilot with 191 unique observations. Six assignments reuse these observations; held-out repositories contain 15/1, 60/3 and 116/41 observations/positives. They are not independent datasets. Passing fixture integration does not imply public-repository repair accuracy. See [security limits](docs/security.md).

