# LeadMaxx milestone plan

The [project specification](LEADMAXX_SPEC.md#14-implementation-milestones-and-gates) defines scope. The [build log](docs/BUILD_LOG.md) records observed results and the [assessment checklist](docs/assessment-checklist.md) maps requirements to evidence.

| Milestone | Status | Acceptance gate |
| --- | --- | --- |
| M0 — Bootstrap | Verified | Fresh Compose startup, live endpoint, PostgreSQL-backed readiness, outage and recovery checks, lint, tests and frontend build. |
| M1 — Data and identity | Verified | Migrations from empty PostgreSQL, repeatable seed, human and machine login, tested role and wrong-workspace denial. |
| M2 — Imports and leads | Verified | Five adapters, real file upload, replay without duplicates, visible validation errors and conflicts, scoped export. |
| M3 — Analytics | Verified | Golden totals, exact revenue conservation across all three models, reconciled filters, ranked insights and cohort recovery. |
| M4 — Intelligence | Verified | Golden scores and forecasts, no-data handling, diminishing returns, and exact constrained budget allocation. |
| M5 — Prompts | Local verification complete; live check pending | Real provider path, typed queries with matching API results, and rejected unauthorized actions or SQL. |
| M6 — CRM and team | Local verification complete; live check pending | Authorized HubSpot sandbox push and outcome pull, safe replay, visible failures, actor impersonation denied. |
| M7 — Agent JSON and MCP | Verified locally | Independent client discovery and tool calls, JSON/MCP parity, rejected invalid tokens and read-only writes. |
| M8 — Learning | Verified locally | Outcome-based evaluation, validated scoring and planner updates, rejected candidates leave active version intact, evidenced skill export and leakage checks. |
| M9 — Release | Local verification complete; live release pending | R01–R14 assessed, live URLs and evaluator access verified, release and demo artifacts ready. Public actions require owner authorization. |

The Cloud preview follow-up refreshes the demo and workspace UI and checks sign-in through the configured HTTPS origin. The preview gateway requires its own access and does not serve as the public evaluator deployment.

## M0 decisions

- Use Python 3.12 with uv and Node.js 24 LTS with npm. Track both lockfiles and pin container digests.
- Serve the React shell and health API on one origin through Nginx. Publish the web port only. FastAPI and PostgreSQL communicate on an internal network.
- Use a dedicated, connect-only PostgreSQL login for the readiness probe. Decide migration and application roles with M1.
- Add dependencies for later features as their milestones require them. The bootstrap uses no external identity, CRM or LLM credentials.
