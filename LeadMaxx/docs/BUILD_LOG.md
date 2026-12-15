# LeadMaxx build log

## 2026-12-15 — M0 Bootstrap verified

The selected Cloud workspace had no checkout. The connected GitHub account owned a recently created, empty `Khushijohar01/rabbit.ai` repository matching the assessment context. Used it as the local starting point at `/workspace/LeadMaxx` after confirming the remote advertised no refs and the clone had no commits. Copied the supplied `AGENTS.md` and `LEADMAXX_SPEC.md` verbatim. The assessment PDF was unavailable in the supplied files and checkout.

### Changes

- `backend/` contains the FastAPI health endpoints, pytest checks, uv lockfile and non-root runtime container.
- `frontend/` contains the React status page, same-origin Nginx health proxy, Node lockfile and lint/type/build configuration.
- `compose.yaml`, `infra/postgres/`, `.env.example` and `.gitignore` configure startup, a persistent internal PostgreSQL service and local credential handling. The health-only database login can connect and execute the readiness query with no schema-creation or database administration privileges.
- `infra/smoke.py` verifies the stack and security-facing HTTP behavior. `.github/workflows/ci.yml` runs the checks and exercises outage/recovery. `README.md` includes PowerShell, Bash and direct-run setup.
- `PLANS.md` tracks the milestone gates and `docs/assessment-checklist.md` tracks the bootstrap results and open product requirements.

### Verification

| Check | Observed result |
| --- | --- |
| `uv sync --locked`, Ruff lint and format, `uv run --locked pytest -q` | Passed on Python 3.12.14. Nine tests passed, including sanitized readiness failures and absent product routes. |
| `npm ci`, `npm run lint`, `npm run build` | Passed on Node 24.22.3. The build ran TypeScript checks and emitted the production assets. |
| `docker compose config --quiet` and fresh Compose build/start | Passed with three healthy services and a newly initialized PostgreSQL 17.12 volume. The Cloud build needed a temporary override to mount the Cloud CA as a BuildKit secret for the two dependency-install steps. The CA was absent from the runtime images. |
| `python infra/smoke.py`, stop PostgreSQL, `python infra/smoke.py --database-down`, restart and rerun | Passed. Liveness stayed HTTP 200 while readiness moved from 200 to a generic 503 and back to 200. The checks confirmed no-store health responses, web security headers, and 404s for docs, lead API, agent and MCP paths. |
| Playwright with installed headless Chromium | Passed at 390×480. The page displayed readiness and outage states, accepted keyboard retry, and displayed recovery without browser JavaScript exceptions. |
| Runtime privilege and network inspection | API and web ran as non-root. API and PostgreSQL had zero published ports. PostgreSQL used an internal Compose network. Role checks confirmed CONNECT and absence of superuser, replication, bypass-RLS, role/database creation, schema creation and temporary privileges. |
| Dependency audit | npm reported zero known vulnerabilities. pip-audit reported no known vulnerabilities for the locked Python runtime requirements. |
| CI workflow and Git checks | actionlint passed, and `git diff --check` passed using a temporary index that included the new files. Local secrets and build output were ignored. Hosted GitHub Actions were unverified because the changes are local. |

### Defects fixed during verification

- Corrected container file permissions so the PostgreSQL init script and non-root API/web processes can read the files they need, including from restrictive checkout modes.
- Bypassed the configured outbound proxy for the web container's loopback-only health check.
- Updated the test HTTP transport to the backend framework's supported client and corrected response-header normalization in the smoke checker.

### Scope and next milestone

M0 is complete. Windows setup is documented and was unverified on a native Windows host. CI was validated locally. M1 adds migrations, a repeatable seed, identity, RBAC and workspace isolation. Product requirements R01–R14 remain open.

## 2026-12-15 — M1 Data and identity verified

- Added Alembic migration `0001_identity`, workspace-scoped PostgreSQL tables and repeatable synthetic seed. Compose applies schema changes with a migration role and uses lower-privilege application and health roles at runtime. Keycloak has a separate database.
- Added Keycloak Authorization Code with PKCE for the React shell and Client Credentials for the analytics machine identity. The API verifies signed bearer tokens and applies server-side workspace and assignee scoping.
- Verified clean PostgreSQL startup and application health with an isolated Compose project. In the running task stack, `alembic check` reported no drift, and a repeat seed retained three fixture leads and four principals. A redundant follow-up container in the isolated project hit Docker's disk limit after clean startup. The isolated project was removed and the same follow-up checks passed on the task stack.
- Playwright verified CRO and Marketing Ops each saw two workspace leads, Sales Rep saw one assigned lead, and all three received 404 for a foreign-workspace lead. The machine token had analytics scopes, failed on human endpoints, and was unavailable with an invalid client secret. Tokens stayed out of browser storage.
- Ruff lint/format, 15 pytest tests, frontend lint/typecheck/build, actionlint and `git diff --check` passed. The local Keycloak import now defines its profile and subject mappers explicitly.

## 2026-12-15 — M2 Imports and leads verified

- Applied `0002_imports` for import runs, campaigns, spend, identity mappings, touchpoints, audit events and explicit funnel overrides. PostgreSQL migrations and `alembic check` passed.
- Added selectable sample connectors, bounded CSV/XLSX validation, explicit preview/commit, workspace-serialized deduplication, company enrichment provenance, lead detail and timeline, stage correction and permission-scoped CSV export.
- All eleven supplied sample uploads validated for the five connectors. The Playwright smoke uploaded an XLSX with one valid and one invalid row. No lead existed after preview. The valid row committed only after explicit selection, and two concurrent replays added no canonical rows. The smoke confirmed retained touchpoint and enrichment provenance, a permitted stage correction, workspace-scoped exports and a Sales Rep export denial.
- 29 pytest tests passed, including all five parser selections, currency/precision/date validation, XLSX formulas, and spreadsheet export escaping. Frontend lint, type checks and build, actionlint, HTTP health smoke and `git diff --check` passed.

## 2026-12-15 — M3 Analytics verified

- Added `0003_analytics`, an idempotent seven-month synthetic data load through the connector services, and staged synthetic deal outcomes. Dated inputs remain labeled sample data.
- Added attribution, revenue overview, funnel, monthly trend, scoped report filters, cohort revenue recovery, and ranked spend exposure. Attribution uses integer minor units with deterministic remainder allocation.
- 36 pytest tests passed. Golden cases verified each model, exact paise conservation, repeated distinct touches, duplicate/future touch exclusion, and filter reconciliation.
- Playwright verified dashboard rendering. All three live API reports reconciled spend, pipeline and booked revenue to the sum of campaign buckets, 330 acquired leads and 35 cohorts. Repeating the seed retained 35 spend rows, 246 deals and 441 stage events. Alembic reported no drift.
- Frontend lint/type/build and `git diff --check` passed. Qualified-lead metrics require M4's score snapshots.

## 2026-12-15 — M4 Intelligence verified

- Added scoring version and snapshot migration `0004_scoring`, a deterministic 100-point rubric, qualification metrics, per-lead score explanations and authorized rescoring.
- Added mature-cohort what-if forecasts with a concave response, scenario sensitivity and revenue recovery. Quarter allocation honors caps and minimums and conserves the incremental budget in minor units.
- 40 pytest tests passed, including worked scoring and forecast examples, diminishing returns, insufficient evidence and budget constraints. Frontend lint/type/build and Alembic parity passed.
- Executed the real API through the running Compose stack. Observed a persisted score, estimates for five seeded channels and a quarterly allocation totaling exactly INR 300,000.17.

## 2026-12-15 — M5 Prompt workspace locally verified

Added an OpenAI structured-output adapter with bounded inputs, provider timeout, a fixed HTTPS endpoint and a strict allowlisted query schema. Backend authorization gates both provider access and the selected report or planner operation. The frontend renders computed results, including tabular values, provenance and clarification. The provider receives redacted question text and workspace date/currency.

44 pytest tests and frontend lint/type/build passed. Tests verified report-service parity, rejected unauthorized/unknown operations, redaction and missing-provider behavior. The real provider credential was absent. A live paid provider request remains open pending owner authorization and configuration. Local work continues on M6.

## 2026-12-15 — M6 CRM and sales locally verified

Added `0005_crm_sales`, exact-payload approvals, durable idempotent CRM jobs, bounded leases/retries and HubSpot contact/deal adapters, plus a Human/AI sales scoreboard and agent-bound daily reports. Live modes are opt-in, test doubles are confined to test processes, and audit rows are append-only to the runtime database role.

The PostgreSQL-backed transport test verified a mismatched approval was denied, a valid approval was consumed once, a repeated key returned the same job, a mocked HTTP 429 retried successfully, and mocked repeat outcome sync persisted one deal and one stage event. Chromium verified seeded human and AI scoreboard rows and an explicit disabled-provider response. Alembic parity, frontend checks and 45 pytest tests passed. No calls were made to HubSpot or OpenAI. The owner requested local verification without external credentials.

## 2026-12-15 — M7 Agent JSON and MCP verified locally

Installed the official MCP Python SDK as a separately packaged backend dependency. Added authenticated agent-facing JSON routes, Streamable HTTP tools, OAuth protected-resource discovery, dedicated MCP audience, scoped Keycloak clients, per-tool permission checks, redacted results and audit evidence. The analytics machine identity cannot write to CRM. The sales machine identity can report only for its bound actor.

The independent SDK client initialized and discovered eight tools. It called the four assessment tools with the read-only identity, matched lead, attribution and planner results with JSON, and observed denial on CRM push. The smoke verified bearer challenges for missing, malformed and JSON-only credentials, untrusted Origin denial, explicit role scope, durable repeat daily reporting and repudiation of actor impersonation. The dedicated local HTTP resource passed. External release URLs are still outside the local verification scope.

## 2026-12-15 — M8 Learning verified locally

Added `0006_learning`, one pre-outcome score snapshot per lead, a chronological scoring holdout, separate mature training and holdout acquisition cohorts for planner evaluation, CRO-gated candidate promotion and rollback, and hash-verified skill generation. Extended synthetic sample coverage to January–November so training and holdout cohorts contain observed outcomes.

The browser smoke evaluated 278 distinct snapshots with 84 validation records. Candidate average precision was 0.6198 versus 0.5411 for the rubric. Candidate Brier score was 0.2357 versus 0.2491 for the constant-rate reference. Three planner channels passed their holdout comparison. Both candidate versions were explicitly promoted and then restored to the earlier versions. The generated `docs/skill.md` came directly from stored evaluation content and its SHA-256 matched the API response. Alembic parity, 47 pytest tests and frontend lint/type/build passed.

## 2026-12-15 — M9 Local release verified

- Prepared the release overlay, API and architecture documentation, PowerShell and Bash setup, exact live credential checklist, and five-minute assessment script.
- Started the release overlay with production-mode Keycloak on loopback and a fresh PostgreSQL volume. The full sequence passed migrate/check, repeat seed, three browser roles, assigned and workspace isolation, XLSX preview/commit/replay, owner assignment, mocked HubSpot and LLM integration, independent MCP, evaluation/export and promotion/rollback. PostgreSQL stop/restart yielded a generic readiness 503 while liveness remained available, then readiness recovered.
- Verified a 390-pixel Chromium viewport through CRO login and dashboard without page overflow or JavaScript errors. Ran the standalone sales agent reporter against local Keycloak and the scoped daily API.
- 47 pytest tests, Ruff lint/format, frontend lint/type/build and actionlint passed. npm and Python dependency audits found no known vulnerabilities. The git candidate excluded .env and contained none of its generated secrets. The live local API, identity and PostgreSQL published zero host ports, and the application role had INSERT with neither UPDATE nor DELETE on audit events.
- Verified the HTTPS-origin release configuration parses and the generated skill export matches stored evidence. The Cloud build used an install-step CA mount. Hosted HTTPS behavior, GitHub Actions execution, a native Windows run, live OpenAI and HubSpot calls, public publication and final recording/submission remain open as documented. The owner requested local verification and no live calls.

## Cloud preview sign-in and dashboard refresh

- Added a same-origin check on the advertised Keycloak sign-in URL and a top-level sign-in handoff from the embedded preview. The browser tests used the configured preview origin over a local TLS test route to the running Compose services.
- Refreshed the landing page, read-only demo, and signed-in workspace navigation. The revenue and spend chart and the acquisition funnel use existing report data. Monthly figures remain available in a table.
- Chromium exercised the CRO, marketing, and sales logins, the top-level sign-in handoff, workspace isolation, guest attribution filtering, the chart, and the 390-pixel layout. Machine-token smoke checks and 49 backend tests passed. The Cloud gateway returned HTTP 401 to an unauthenticated request. Public evaluator access remains open.
- Frontend lint, type checking, and build passed. Compose HTTP checks ran against both the default framing policy and the opt-in ChatGPT framing policy.
