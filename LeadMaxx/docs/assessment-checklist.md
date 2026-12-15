# LeadMaxx assessment checklist

Product acceptance is tracked against the [specification](../LEADMAXX_SPEC.md#1-product-and-assessment-scope). M0 provides local foundation checks. Each product requirement remains open until its complete gate has observed evidence.

| ID | Requirement | Planned gate | Status and evidence |
| --- | --- | --- | --- |
| R01 | Five source connectors, normalization and deduplication | M2 | Verified in M2. Eleven source files validated; concurrent replay preserved canonical leads and touchpoints. |
| R02 | Excel/CSV imports and downloadable lead lists | M2 | Verified in M2. Browser XLSX upload, non-mutating preview, visible error, explicit commit, and scoped CSV export passed. |
| R03 | Human login, role policy and assigned leads | M1, M2 | Verified in M1. Browser tests exercised CRO, Marketing Ops and Sales Rep, including assigned-only and foreign-workspace denial. |
| R04 | Funnel and channel tagging | M2 | Verified in M2. Source campaign tags and event-stage mappings are persisted; Marketing Ops stage correction and Lead timeline exercised. |
| R05 | Three attribution models and reporting breakdowns | M3 | Verified in M3. Golden cases and exact spend, pipeline, and won revenue reconciliation across all three models. |
| R06 | Ranked insights and prompt-generated dashboards | M3, M5 | Partially verified in M3 and M5. Ranked insights, typed prompt execution, parity and unauthorized-intent denial passed locally. Live provider verification requires credentials and authorization. |
| R07 | Explainable lead scoring and enrichment | M2, M4 | Verified in M2 and M4. Company enrichment provenance and stored explainable scores verified. |
| R08 | Recovery, what-if scenarios and quarterly budget allocation | M3, M4 | Verified in M3 and M4. Cohort recovery, five channel forecasts and exact bounded budget allocation observed. |
| R09 | Real CRM contact push and outcome pull | M6 | Locally verified against realistic HTTP mocks and PostgreSQL, including approval, rate-limit retry and idempotent outcomes. Live sandbox evidence remains open. |
| R10 | Human/AI scoreboard and daily AI updates | M6 | Verified in M6–M7. Seeded scoreboard, role-scoped own access, repeated daily upsert and impersonation denial observed. |
| R11 | Machine-authenticated agent JSON | M7 | Verified locally in M7. OIDC credentials and scope denial exercised; three JSON responses reconciled with the independent MCP client. |
| R12 | Authenticated, running MCP server | M7 | Verified locally in M7. Official SDK client discovered all tools, exercised four specified tools and confirmed denied writes, missing tokens, wrong audience and Origin. |
| R13 | Outcome learning and generated skill | M8 | Verified locally in M8. Temporal evaluation, holdout planner validation, promotion and rollback for both models, and stored skill hash verified on synthetic outcomes. |
| R14 | Public endpoints, repository, credentials, samples, docs and demo | M9 | Locally prepared and exercised through a clean release-overlay stack. Public links, hosted evaluator access, live integration evidence and the submitted demo remain open. |

## Foundation checks

- [x] Locked dependency installation, lint, build and backend tests.
- [x] Fresh Compose stack, HTTP liveness, readiness and database recovery.
- [x] Restricted web/API route surface, database permissions and credential handling.

## Release verification

- [x] Reproducible release-overlay boot from an empty PostgreSQL volume, migration parity and repeat seed.
- [x] Local provider-mock integration tests and Chromium workflows, including browser roles, scoped XLSX imports, prompt chart-data parity, MCP protocol, CRM job retries, scoring, planning and learning.
- [x] Dependency audits, frontend lint/type/build, Ruff, actionlint, secret checks and database outage recovery.
- [x] Cloud preview refresh checked against the running Compose stack at its configured HTTPS origin through a local TLS test route. Browser role sign-in, workspace isolation, guest attribution filtering, chart rendering and mobile layout passed.
- [ ] Live OpenAI and HubSpot sandbox checks with owner authorization and provisioned credentials.
- [ ] Published HTTPS URLs and public repository, fresh hosted evaluator access, and final live demo recording/submission. See [credentials and procedure](deployment.md#remaining-live-acceptance).
