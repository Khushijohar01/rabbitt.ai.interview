# LeadMaxx — Codex repository instructions

## Read the project contract first

This repository implements LeadMaxx, an agentic Lead Operating System for Chief Revenue Officers (CROs), for the Rabbitt AI Forward Deployed Engineer assessment.

**Before planning or writing code, explicitly read the entire root `LEADMAXX_SPEC.md`.** This is the detailed product and engineering contract, including R01–R14, architecture, schema, business formulas, REST/JSON/MCP contracts, permissions, milestone gates and deliverables. Read it in chunks if necessary; do not assume an initial snippet is the full document. Its size is intentional, and this shorter `AGENTS.md` is the automatically discovered instruction file. Also read `PLANS.md`, `docs/BUILD_LOG.md`, applicable nested instructions and existing code when those files exist. If the assessment PDF is present and differs on mandatory scope, report the conflict and use the PDF as the product authority. Do not silently reduce scope.

## Execution rules

- First inspect repository state; preserve unrelated work. Work only on the approved milestone in the detailed specification. For a new repo, start M0. If the user asks for the entire build, proceed in order with verification after every gate.
- Before editing, state the milestone goal, planned files, acceptance checks, and any blockers/assumptions. Implement coherent vertical slices instead of creating empty folders or placeholder features and calling them complete.
- Create and maintain `PLANS.md`, `docs/BUILD_LOG.md` and `docs/assessment-checklist.md`. Record observed command results, tests, decisions and limitations. Never mark untested or blocked features as working. Repair failing checks before progressing.
- Use React/TypeScript, FastAPI/Python, PostgreSQL, migrations, real data-derived analytics, a shared business service layer, official MCP SDK, and one real CRM integration (HubSpot default). Follow the detailed spec unless there is a documented reason to deviate. Prefer a modular monolith; avoid needless infrastructure or dependencies.
- Use stable compatible dependencies, lockfiles and reproducible Docker Compose setup; keep Windows-compatible setup instructions. Keep code typed, modular and understandable. Explain key code paths and design decisions for the owner's FDE interview.
- Never hardcode computed dashboard numbers, lead scores, forecasts, CRM success, learning results or agent outputs. Synthetic fixture data is permitted and labeled; production claims require actual evidence. The five ad/form/event connectors may use sample files; real CRM sandbox/free-account push and outcome pull are required by the assessment. Mock providers are for tests or explicitly labeled demo fallback only.
- Keep business calculations deterministic and explainable. The LLM interprets prompts and calls allowed structured tools, not arbitrary SQL or generated executable code. All numbers come from the backend. Forecast assumptions and uncertainty must be disclosed.
- Enforce default-deny authentication, RBAC, token scopes and object/workspace access in the backend for REST, agent JSON and MCP. Read-only identities must never execute writes. Use approved, idempotent CRM writes, genuine OAuth resource-server authorization for remote MCP, rate limits, validation, audit logs and data minimization. Never put secrets/PII into source, logs, prompt context or public sample files.
- Require explicit user authorization before external writes, paid services, real CRM mutations, account creation, public deployment, commits/pushes or submission. Local implementation/testing may proceed within approved scope. Missing credentials are blockers for real integration verification, not excuses to fabricate success or bypass security.
- After each milestone, run applicable tests, lint/type checks, build and `git diff --check` when in a Git repo. Update documentation with actual evidence. Report changed files, test results, unresolved blockers and next milestone; stop rather than silently starting another phase.

## Milestone sequence

| ID | Scope |
|---|---|
| M0 | Bootstrap, plans, configuration, Compose, CI, health checks |
| M1 | Database, migrations, seed, human/machine identity and RBAC |
| M2 | Five source connectors, imports/exports, unified leads, dedup and enrichment |
| M3 | Metrics, three attribution models, insights, cohort payback and dashboard |
| M4 | Explainable lead scoring, diminishing-returns what-if and quarterly allocation |
| M5 | Real LLM prompt dashboard with typed queries and data-derived charts |
| M6 | HubSpot push/outcome sync, approvals, human/AI scoreboard, daily AI updates |
| M7 | Authenticated agent JSON and MCP, independent client verification |
| M8 | Outcome-based scoring/planner improvement and generated `docs/skill.md` |
| M9 | Release, deployment, acceptance evidence, README/docs and demo preparation |

Use the precise acceptance gates in `LEADMAXX_SPEC.md`. Do not build optional functionality before mandatory completion.

## Quick start for Codex

The first task is: read both Markdown files fully, inspect the repo, implement M0 only, create `PLANS.md` and `docs/BUILD_LOG.md`, run available checks, report evidence and blockers, then stop. No public deployment or external account creation is authorized by this file.

For later milestones, read the latest plan and build log, perform the specified milestone and update the evidence. The generated `docs/skill.md` is a LeadMaxx product artifact based on outcome evidence; it never overrides repository instructions or security policies.
