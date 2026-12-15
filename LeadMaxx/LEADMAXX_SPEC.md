# LeadMaxx — complete project and engineering specification

**Project:** Agentic Lead Operating System for Chief Revenue Officers (CROs)  
**Purpose:** Rabbitt AI FDE technical assessment  
**Status:** Specification for a new implementation; no feature is assumed complete.  
**Source of requirements:** `LeadMaxx Assessment Brief.pdf`, pp. 1–5, sections 1–5.  
**Audience:** Codex and human contributors. Place this file at the repository root as `LEADMAXX_SPEC.md`, beside the companion `AGENTS.md`. Codex must explicitly read this complete document; the smaller companion is the automatically discovered instruction file.

## 0. Rules for the coding agent

- Treat the assessment brief and this specification as the product contract. Requirements marked **MUST** are assessed features or essential safeguards; **SHOULD** are recommended implementation decisions; **OPTIONAL** work is deferred until the mandatory scope is verified. The architecture, formulas, data model and stack below are proposed choices, not statements that the assessment mandates those specific technologies.
- Read `AGENTS.md`, this complete specification, the current working tree and existing plans before editing. Never overwrite unrelated work. If the brief is available in the repo and conflicts with this file, report the conflict and follow the brief for product scope. Do not silently omit requirements.
- Build one approved milestone at a time, end to end. Start with a short implementation plan, inspect existing code, implement, test, repair failures, document results and stop at the milestone boundary. If asked to build the whole app, continue sequentially only after each gate passes; do not report success without verification.
- Create `PLANS.md` and `docs/BUILD_LOG.md` at milestone 0. Keep the former as the live plan, the latter as factual evidence (commands, results, changed files, limitations, decisions and next milestone). Record an architectural decision when deviating from this file. Preserve a requirement-to-test map in `docs/assessment-checklist.md`.
- Do not hardcode dashboard totals, scores, forecast results, successful sync states, or fake API responses. Seeded data is allowed; charts and outputs must be derived from it. Test doubles must be explicitly named and confined to tests or a clearly labeled demo mode.
- Use real, persisted business logic, typed contracts, migrations and repeatable seeds. Avoid speculative microservices, Kubernetes, Kafka, vector databases, autonomous multi-agent frameworks and arbitrary LLM-generated SQL. Prefer a simple maintainable system.
- Never commit secrets, tokens, private data, `node_modules`, virtual environments or generated build outputs. Do not silently create external accounts, deploy publicly, incur charges, send messages, mutate real CRM data, or push commits. Get explicit authorization for those external actions. Local development and tests are safe to run within approved scope.
- Write maintainable code, meaningful tests and plain-English explanations of the main algorithms. The owner is preparing for an FDE interview and must be able to explain the code. Add concise rationale and examples to the docs instead of excessive code comments.
- Do not downgrade security, disable tests or bypass authentication to make a demo work. If a dependency or credentials are missing, implement the interface and local test path, document the blocker, and mark the real integration unverified.

## 1. Product and assessment scope

LeadMaxx is a revenue intelligence and action layer for a B2B company. It is not a replacement CRM, a customer-facing application or a general chatbot. It answers: Where did marketing spend go? Which leads and deals came from it? Which channels contributed to won revenue? Which leads deserve attention? How should future budgets be allocated? Can approved human/AI actors act on these answers securely?

Use an explicitly fictional B2B IT services company, **Northstar IT Services (demo)**, selling cloud, security and enterprise software services to several industries. Use INR, Indian marketing conventions and synthetic contact details. This is a recommended scenario; use configuration rather than baking the fictional name or currency into business logic.

### Required product capabilities (trace to brief)

| ID | Requirement | Brief |
|---|---|---|
| R01 | Ingest campaign, spend, lead and deal data from Meta Ads, Google Ads, LinkedIn Ads, website forms and offline events using real APIs, sandboxes or sample-file connectors; normalize and deduplicate. | Phase 1, p. 2 |
| R02 | Excel/CSV upload for leads, offline spend and event attendees; downloadable lead lists. | Phase 1, p. 2 |
| R03 | Human login and RBAC: CRO, Marketing Ops, Sales Rep; assigned leads only for sales reps. | Phase 1, p. 2 |
| R04 | TOFU/MOFU/BOFU funnel and ATL/BTL/TTL channel-type tagging. | Phase 2, p. 2 |
| R05 | First-touch, last-touch and multi-touch attribution from spend through leads, pipeline and won revenue; breakdown by channel, campaign and industry. | Phase 2, p. 2 |
| R06 | Plain-language insights ranked by financial impact; prompt-generated revenue/funnel dashboards. | Phase 2, p. 2 |
| R07 | Explainable good/bad lead scoring and company/contact enrichment. | Phase 3, p. 2 |
| R08 | Monthly spend payback; what-if planner with diminishing returns, expected leads/deals/revenue/payback; recommended next-quarter budget split. | Phase 3, p. 2 |
| R09 | Actual HubSpot or Salesforce integration (free/sandbox acceptable): push qualified leads and score reasons, pull won/lost outcomes. | Phase 4, p. 2 |
| R10 | Human and AI sales scoreboard: meetings, pipeline, won revenue, cost per meeting; daily update from each AI sales agent. | Phase 4, pp. 2–3 |
| R11 | Agent-facing JSON version serving leads, scores, attribution and insights; machine authentication and enforced permissions. | Phase 4, p. 3 |
| R12 | Running authenticated MCP server, including `get_leads`, `attribution_report`, `what_if`, `push_to_crm`. | Phase 4, p. 3 |
| R13 | Learn from won/lost outcomes, update scoring and budget recommendations, and generate reusable learned `docs/skill.md`. | Phase 4, pp. 3, 5 |
| R14 | Public deployed links, public GitHub repo, sample files, seed/migrations, `.env.example`, docs, at least two human role credentials and an agent credential, five-minute demo. | Submission and evaluation, pp. 3–5 |

All R01–R14 MUST be implemented before claiming assessment completion. It is valid to use file-based advertising connectors; it is not valid to claim that they are live ad integrations. R09 requires a real CRM sandbox/free-account execution, not just a stub.

## 2. Architecture and technology choices

**Default stack:** React + TypeScript + Vite, Tailwind CSS, Recharts, FastAPI + Pydantic, SQLAlchemy + Alembic, PostgreSQL, Pandas/OpenPyXL where useful, an LLM provider adapter for schema-constrained tool calls, official MCP Python SDK, HubSpot CRM API, Pytest, Vitest and Playwright. Use Docker Compose locally. Select stable compatible package versions during bootstrap; commit lockfiles, avoid unverified SDK method names, and keep commands reproducible. Python 3.12 and Node 22 LTS (or supported compatible runtimes recorded in the plan) are starting choices, not hard assessment requirements.

Design a **modular monolith** plus a separately organized MCP module. One source of truth for business rules, access policies and metrics. The MCP module may be mounted in the same ASGI backend process (preferred for initial deployment) or run separately only if secure service delegation and operation justify it. Do not let MCP access tables directly or bypass the service layer.

```mermaid
flowchart TD
    A[Meta / Google / LinkedIn / Forms / Offline files] --> B[Connector adapters + import validation]
    B --> C[Normalize + deduplicate + persist touchpoints]
    C --> D[(PostgreSQL)]
    H[Human browser] --> F[React dashboard]
    F --> G[FastAPI /api/v1]
    X[External AI clients] --> J[Agent JSON /agent/v1]
    X --> K[Authenticated MCP /mcp]
    G --> P[Identity, RBAC, row scopes, audit]
    J --> P
    K --> P
    P --> S[Shared application services]
    S <--> D
    S --> Q[Attribution / scoring / planner / insights]
    S --> T[Prompt orchestration + validated tool calls]
    T --> L[LLM provider]
    T --> Q
    S <--> R[HubSpot adapter]
    R --> U[Won/lost outcome sync]
    U --> S
    S --> W[Learning + versioned model + skill.md]
    I[OIDC identity provider] --> F
    I --> P
```

The LLM may select and explain tools; it does not calculate financial metrics, grant permissions, execute arbitrary SQL or decide whether a side effect is authorized. The backend must derive the workspace and actor identity from validated credentials, never from a prompt or client-supplied user ID.

### Main layers

- **Presentation:** executive dashboard, marketing operations, leads, planner, sales team, prompt panel, integrations, access/settings; never the source of access control or metric definitions.
- **Transport:** REST routes, agent JSON routes, MCP tools, request/response validation, rate limits and correlation IDs.
- **Application:** shared services for ingestion, scoring, attribution, analytics, insights, forecast, CRM and learning; policy enforcement and transaction boundaries.
- **Domain:** business rules and pure calculation functions; isolate from web/LLM/CRM libraries.
- **Persistence/adapters:** PostgreSQL repositories, connector parsers, CRM HTTP client, LLM client, identity provider verification.

## 3. Expected repository layout

Create these folders and files as their milestones require. Keep the assessment's mandatory names `frontend/`, `backend/`, `mcp-server/`, `sample-data/`, `docs/`. Organize packages by responsibility, not one giant file.

```text
leadmaxx/
├── AGENTS.md                       # persistent coding-agent instructions
├── LEADMAXX_SPEC.md                # this complete product and build contract
├── PLANS.md                        # staged build plan and decisions
├── README.md                       # quick start, links, examples, limitations
├── .env.example                    # placeholders only
├── .gitignore
├── compose.yaml                    # web, API/MCP, postgres, local identity setup
├── .github/workflows/ci.yml
├── frontend/
│   ├── package.json / package-lock.json
│   ├── Dockerfile
│   ├── src/
│   │   ├── app/                    # router, providers, app shell
│   │   ├── pages/                  # overview, leads, attribution, planner, etc.
│   │   ├── features/               # auth, imports, prompts, insights, CRM, sales
│   │   ├── components/             # shared charts, cards, filters, tables
│   │   ├── lib/                    # typed API client, errors, formatting
│   │   └── types/                  # API contracts
│   └── tests/
├── backend/
│   ├── pyproject.toml              # dependencies and tooling
│   ├── Dockerfile
│   ├── alembic.ini
│   ├── migrations/versions/
│   ├── app/
│   │   ├── main.py                 # ASGI app, lifespan, router/MCP mount
│   │   ├── core/                   # settings, db, logging, security, policy
│   │   ├── api/v1/                 # human API routes
│   │   ├── api/agent/              # machine JSON routes
│   │   ├── models/                 # SQLAlchemy persistence models
│   │   ├── schemas/                # Pydantic contracts
│   │   ├── repositories/           # scoped database queries
│   │   ├── domain/                 # pure metrics, attribution, score, forecast
│   │   ├── services/               # orchestration and transactions
│   │   ├── connectors/             # source adapters, parser registry
│   │   ├── integrations/           # HubSpot, LLM, identity adapters
│   │   └── jobs/                   # explicit sync, learning, scheduled tasks
│   ├── scripts/                    # seed, fixture generation, smoke tests
│   └── tests/                     # unit, integration, permission, contract
├── mcp-server/
│   ├── pyproject.toml              # package leadmaxx_mcp
│   ├── leadmaxx_mcp/               # server, tools, authorization adapter
│   ├── mcp.json                    # sample client config, no secrets
│   ├── README.md
│   └── tests/
├── sample-data/
│   ├── README.md                   # formats, synthetic provenance, expected totals
│   ├── google_ads.csv
│   ├── meta_ads.csv
│   ├── linkedin_ads.csv
│   ├── website_leads.csv
│   ├── offline_events.csv
│   ├── leads.xlsx
│   ├── offline_spend.xlsx
│   ├── deals.csv
│   └── agent_daily_updates.csv
├── infra/                          # identity setup, deployment configs/scripts
└── docs/
    ├── architecture.md             # diagram + tradeoffs (required)
    ├── auth-rbac.md                # role matrix, login/token flows (required)
    ├── attribution-scoring.md      # formulas and worked example (required)
    ├── skill.md                    # generated, versioned learned skill (required)
    ├── assessment-checklist.md     # R01–R14 evidence map
    ├── BUILD_LOG.md
    ├── api.md
    ├── deployment.md
    └── demo-script.md
```

`skill.md` is a product output of the learning loop; it is not this repository's `AGENTS.md` and must never override developer permissions. Include the MCP package in the backend image/import path using proper packaging. Avoid circular imports; pass shared service dependencies into MCP tool registration.

## 4. Database model and invariants

PostgreSQL; UUID primary keys unless a documented alternative. UTC timestamps (`timestamptz`), workspace-configured reporting timezone (default Asia/Kolkata). Money stored as integer minor units (paise) or fixed-precision Decimal/NUMERIC; choose one consistently, never floating-point accounting. API money is decimal strings with currency. One reporting currency per workspace in MVP; reject or explicitly normalize other currencies, never silently mix them.

| Table | Essential fields / constraints |
|---|---|
| `workspaces` | id, name, currency, timezone |
| `principals` | id, workspace_id, issuer+subject (unique per identity mapping), kind HUMAN/AGENT, role, active; no plaintext credentials |
| `sales_actors` | id, workspace_id, principal_id nullable, kind HUMAN/AI, name, active |
| `companies` | id, workspace_id, name, normalized_domain, industry, size_band, enrichment_source, updated_at |
| `campaigns` | id, workspace_id, source, external_campaign_id, name, channel_type, target_industry nullable; unique source+external ID per workspace |
| `campaign_spend` | workspace_id, campaign_id, date, amount, currency; unique campaign/date for normalized daily spend; source snapshot lineage |
| `leads` | id, workspace_id, company_id, owner_actor_id, name, normalized email/phone (nullable), job_title, funnel_stage, created_at, status, updated_at |
| `lead_identities` | workspace_id, lead_id, source, external_lead_id; unique source/external ID; normalized identifiers indexed |
| `touchpoints` | id, workspace_id, lead_id, campaign_id, source, event_type, occurred_at, external_event_id or stable fingerprint, import provenance; unique event key |
| `deals` | id, workspace_id, lead_id (primary lead for MVP), owner_actor_id, external_crm_id, stage OPEN/WON/LOST, amount, currency, created_at, closed_at nullable; unique CRM mapping |
| `deal_stage_events` | deal_id, previous_stage, new_stage, occurred_at, source; stable event key |
| `lead_score_history` | lead_id, model_version_id, score 0–100, good/bad, reason_codes, feature_snapshot, scored_at |
| `meetings` | id, workspace_id, actor_id, lead_id nullable, occurred_at, status, source, external_event_id; count only completed/held meetings |
| `actor_daily_costs` | workspace_id, actor_id, date, amount; nullable when unavailable, not automatically zero |
| `agent_daily_updates` | workspace_id, actor_id, date, reported_at, status, source, evidence summary; unique actor/date; no double counting of already imported meetings/deals |
| `import_runs` | workspace_id, source, mode, checksum, status, counts, errors, started/finished_at, actor |
| `crm_sync_jobs` | workspace_id, direction, entity_id, status, attempts, idempotency_key, next_retry_at, sanitized error; external mapping IDs |
| `model_versions` | workspace_id, model_type, config/artifact pointer, training window, metrics, status ACTIVE/CANDIDATE/RETIRED, created_at |
| `learning_runs` | workspace_id, model_version_id, outcome cutoff, evaluation data, decision, generated skill content/hash, created_at |
| `approvals` | workspace_id, requested_by, approved_by, action, canonical payload hash, expires_at, consumed_at |
| `audit_events` | workspace_id, actor_id/kind, action, target type/id, outcome, request_id, timestamp, redacted metadata |

Use foreign keys, scoped unique constraints, nonnegative money, valid enums, score checks and deal-stage/closed-date consistency. Add indexes on `(workspace_id, occurred_at)`, `(workspace_id, source, external_id)`, owner/stage/date fields, deal status/close date and lookup keys as needed. Do not cascade-delete historical attribution/audit evidence; prefer controlled deactivation/merge. Make workspace matching explicit on relationships/queries (composite constraints where appropriate). Add a cross-workspace denial test even if only one workspace is shown in the demo.

Use migrations for all schema changes. `seed` is repeatable and never deletes unrelated data. Test against real PostgreSQL, not solely SQLite. Seed deterministic data with stable IDs/random seed and meaningful cases. Keep versioned feature snapshots to avoid learning from post-outcome information.

## 5. Data ingestion and lead lifecycle

### Connector contract

Implement one normalized contract across five source types. Initial advertising connectors can read realistic sample exports; form and event connectors can ingest files. Each adapter must identify its source and mode (`sample`, `sandbox`, `live`), map required fields, validate types and normalize source-specific records into common campaign, spend, lead and touchpoint DTOs. A future real API adapter implements the same contract. Do not label sample adapters as live connections.

Canonical CSV headers (version 1; document example values):

- Campaign/spend: `source,external_campaign_id,campaign_name,channel_type,date,spend,currency,target_industry`.
- Leads/touchpoints: `source,external_lead_id,external_event_id,external_campaign_id,occurred_at,event_type,full_name,email,phone,company_name,company_domain,industry,job_title,funnel_stage`.
- Deals: `external_deal_id,lead_external_id,lead_source,owner_actor_key,stage,amount,currency,created_at,closed_at`.
- Agent daily: `agent_key,date,status,reported_at,summary` plus verified event/cost data using documented schemas.

For Excel, support named sheets and equivalent headers; sample workbook `leads.xlsx` and `offline_spend.xlsx` MUST be provided. Preserve uploaded source mode, row provenance and import counts. Provide preview, validation errors with row numbers, explicit commit, and import history. Preview must not mutate canonical records. Use size/row limits (e.g. 10 MB / 20,000 rows), file signature/format checks, ZIP expansion protection, no macro/formula execution and safe formula-injection handling for exports. Reject malformed input rather than silently skipping it. Sanitize filenames and avoid retaining raw PII in logs.

### Deduplication and idempotency

1. Normalize email (trim, case-fold; do not remove dots or plus aliases), phone with a known country context (E.164 when valid), domain and names. Preserve source values/provenance as needed.
2. Match stable source+external lead ID first, then exact nonempty normalized email, then exact reliable phone. Never merge on name/company alone. If identifiers point to different existing records, flag for review; do not merge automatically.
3. Upsert canonical leads and source identity mappings in a transaction. Maintain the earliest known acquisition date and latest reliable fields. Preserve all distinct touchpoints, including multiple channels and times. Funnel stage is the strongest verified current signal with documented override policy.
4. Deduplicate touchpoints using source event IDs or deterministic fingerprint when absent; identical reimport must not create extra records. Spend is an upsert at the declared daily grain, not additive on retry. Use unique constraints to handle concurrent imports.
5. Return added/updated/duplicate/rejected/conflict counts; persist a run record. Import errors must be visible. Make a deliberate all-or-nothing vs valid-row commit policy and test it; preferred: reject structural errors, permit explicit valid-row import with downloadable rejection report.

Generate at least six months (prefer 12) of realistic synthetic data, 5 sources, multiple industries and campaigns, several hundred leads, wins/losses/open deals, repeat cross-channel identities, missing fields, and human/AI activity. Use reserved example domains and fictional people; no real contact data. Include a small golden fixture with hand-calculated expectations for automated tests. Report data freshness and synthetic mode clearly in UI.

### Business classifications

- TOFU = awareness/early captured lead; MOFU = engagement/evaluation (e.g. whitepaper/webinar); BOFU = explicit purchase interest (e.g. demo, quote). Anonymous traffic is not counted as a known lead. Provide a deterministic mapping from event types to stage and a permission-controlled correction.
- ATL = broad-reach marketing, BTL = targeted/direct marketing, TTL = combined strategy. Channel type is configurable per campaign (not universally determined by platform). Document seed mappings, for example broad awareness ATL, targeted LinkedIn BTL, integrated campaigns TTL.
- Enrichment: derive company domain, industry, size band and contact role from synthetic company directory/import data with provenance and missing-value state. Optional external enrichment requires authorization; do not invent company/contact details using an LLM.

## 6. Deterministic analytics and attribution

All calculations live in backend domain/services; the UI, prompt layer, REST and MCP consume the same results. Use a shared filter DTO: workspace from actor; `date_from`, `date_to` (half-open interval), `as_of`, channel, campaign, industry, attribution model. Bound query windows and paginate lists. Define exact reporting basis in metadata and UI.

### Metrics

- Leads: unique canonical leads acquired in period, not number of touches. For channel acquisition breakdown use first-touch, or clearly label fractional attributed counts if using the selected attribution model. Overall lead count must never double count cross-channel leads.
- Good leads: unique cohort leads with good classification at documented scoring cutoff; use stored score snapshots for historical analysis. CPL = spend / acquired leads; CPGL = spend / good leads; conversion = won unique leads / eligible lead cohort; no divide by zero (return null + reason). Distinguish leads won from number of deals.
- Pipeline = amount of OPEN deals as of cutoff (use stage history for historical as-of reporting); won revenue = booked value of WON deals, not cash collected or profit. Never add open pipeline and won revenue without a clearly labeled combined measure.
- Revenue/spend = attributed booked revenue / marketing spend (marketing return multiple, not profit ROI). A zero denominator is undefined. If a KPI includes offline spend, do not label it purely advertising ROAS.
- Industry views group using the lead/company's industry; spend by industry is only valid when explicitly tagged/allocated by campaign data. Otherwise display unknown/unallocated spend rather than duplicating all spend into each industry. Keep unknown buckets visible.

### Attribution engine

For each deal, select eligible touchpoints for its primary lead occurring no later than the defined cutoff: close time for WON/LOST; report as-of time (not later than current time) for OPEN. Use a documented configurable lookback (default 180 days before cutoff); stable tie-break on time/id. For no eligible touch, assign `unattributed`, not zero revenue. Treat touchpoint records as independent events; collapse only duplicate events, not genuine repeated campaign engagement.

- First-touch: earliest eligible touch receives weight 1.
- Last-touch: latest eligible touch receives weight 1.
- Multi-touch: linear model, weight 1 / eligible touch count per distinct event; aggregate weights by campaign/channel as requested.
- Allocate deal amount times weight; use Decimal/rational allocation with deterministic remainder correction so allocated minor units sum exactly to original amount. Aggregate pipeline, won revenue and fractional deal credit independently. Lost deals can contribute to outcome counts, never to won revenue.
- Default period report shows spend occurring in period and won revenue by deal close date in period. Clearly label timing mismatch; use cohort reporting below for payback/forecast. Explain that credit assignment is not proof of causal lift. Include model, window and unattributed amount in output.

Golden fixture: a lead has Google, LinkedIn and offline event touches in order, all eligible before a won deal of INR 600,000. First-touch = 600,000/0/0; last-touch = 0/0/600,000; linear = 200,000 each. Add tests for one touch, none, repeated campaign touches, tie dates, out-of-window/future events, duplicate input, paise rounding, filter consistency and exact conservation across all buckets.

### Cohort payback

For monthly marketing spend, associate each attributed share of won revenue with the month and campaign of its credited touchpoint. Build cumulative booked revenue by elapsed month since spend cohort; divide by that month's matching spend. Payback month is the earliest elapsed month with cumulative attributed booked revenue >= spend, otherwise `not_reached` (with observation horizon). Distinguish zero spend/no data. Cohorts not observed long enough are immature; never compare their raw payback as if mature. Label this **revenue recovery**, not cash or profit payback; optionally use gross margin if actual margin data exists.

### Insights feed

Generate insights from verified metrics and clear deterministic conditions (e.g. high spend with no wins after a mature 90-day cohort; high CPGL; falling conversion; recent sync failure). Rank descending by a documented monetary opportunity/exposure estimate, e.g. observed spend in mature cohorts with no wins or excess CPGL times good leads versus benchmark. Do not call these guaranteed losses or incremental revenue. Each insight returns metric values, time range, money-at-stake estimate/formula, source/filter, sample size, explanation and suggested next action. Let the LLM paraphrase only the computed facts; deterministic templates are fine for insight generation.

## 7. Lead scoring, planning and learning

### Explainable scoring baseline

Deterministic weighted rubric with configurable versioned factors. Example initial total = 100: company/industry fit 25, role fit 20, engagement 25, source quality 10, buying intent 20. Define a documented lookup or bounded rubric for each factor (not LLM judgement). Keep missing features explicit with conservative documented fallback; no invented facts. Good if score >= 75, otherwise bad/not-qualified; may add display-only priority bands without changing binary classification. Return factor-level points, reason codes, missing fields, score version, date and classification. Rescore on relevant changes; store historical snapshots. Do not use protected personal traits as features; evaluate business relevance only.

Example: fit 25 + role 15 + engagement 20 + source 8 + intent 15 = 83, good. Keep label/threshold and weights in configuration, not hardcoded in multiple layers.

### What-if forecast with diminishing returns

Use transparent scenario estimates, not LLM-produced numbers. Start with a mature reference cohort and a channel's monthly baseline spend `B0 > 0`, baseline unique acquired leads `L0 > 0`, qualified rate `q`, won probability conditional on qualification `p`, average won deal amount `V`, and historical time-to-win distribution. Derive these from data (use acquisition-channel cohorts for forecasting, separate from attribution credit reporting); record the cohort window, cutoff, counts and version. Label cold-start and immature data, return insufficient-data rather than made-up values. Use the cohort's initial/appropriate pre-outcome score snapshot to determine qualification. For MVP use first won deal per lead for conversion and average deal value; disclose this simplification when multiple deals exist.

A simple concave baseline-calibrated response curve:

```text
L(B) = L0 * (B / B0)^alpha, with 0 < alpha < 1, L(0) = 0
additional_leads = L(B0 + additional_budget) - L(B0)
expected_good_leads = additional_leads * q
expected_deals = expected_good_leads * p
expected_booked_revenue = expected_deals * V
```

Default `alpha = 0.65` is an explicit assumption, not a learned coefficient. Calibrate from sufficient historical spend/lead variation only if justified, version the estimate, and show sensitivity scenarios (e.g. 0.5/0.65/0.85 plus conservative conversion assumptions). Keep precision in calculations, round displayed expected counts appropriately (fractional expectation is valid). Estimate payback via historical cumulative time-to-win distribution applied to expected booked revenue; earliest month where recovered revenue >= additional budget, or not reached/insufficient data. Future revenue is uncertain, and the model does not prove incrementality. Validate nonnegative budget, caps and same currency; reject unsupported channels.

Worked example: B0=INR 100,000, L0=100, alpha=0.5, additional budget=INR 300,000. Total expected leads=200, incremental=100. With q=0.4, p=0.25, V=INR 50,000: 40 good leads, 10 expected deals, INR 500,000 expected incremental booked revenue. Test this exact fixture; also show marginal leads fall as spend rises.

### Next-quarter allocation

Use the same response function per channel and a declared next-quarter budget; convert monthly reference values consistently (e.g. model 3 equal monthly budgets and sum expected outcomes, disclose assumption). Start from user-defined minimums; allocate budget in deterministic increments to the channel with greatest marginal expected booked revenue subject to caps and minimums. Handle final remainder, tie-break and infeasible constraints. Display baseline allocation, proposed split, projected changes by channel, total exactly matching budget, rationale, assumptions and scenario sensitivity. Channels without valid evidence are flagged and excluded or require an explicit assumption. This is a recommendation, not an automatic ad spend mutation. Never call it a globally optimal/causal plan unless mathematically established.

### Closed-loop learning (R13)

Use real synced or clearly synthetic seeded won/lost outcomes. Keep the baseline model active initially. Implement a repeatable training/evaluation command and an authorized UI/API trigger. Suggested model: interpretable logistic regression over pre-outcome feature snapshots, predicting won vs lost, with a time-based train/validation split grouped by lead to prevent leakage. Define cohort eligibility (closed outcomes only, sufficient follow-up, one outcome per lead with documented aggregation). Require both classes and adequate examples; initial recommended gate >= 50 labeled leads, >= 10 per class in training and >= 5 per class in validation, adjustable and documented. If insufficient, leave current model intact, record why; the seed should support a successful evaluation run.

- Evaluate against baseline on identical validation records, e.g. PR-AUC, precision/recall at qualification threshold, Brier score for probability output when applicable. Avoid comparing uncalibrated rubric scores to probabilities as if equivalent; document transformations and promotion criteria in `docs/attribution-scoring.md`. Record counts, time windows and reproducible model config. Explain influential features/contributions; no claims of generalization from synthetic data.
- Update budget recommendation inputs from mature observed outcomes: qualification/conversion rates, mean booked deal value and time-to-win; use minimum support/shrinkage or retain previous parameters when sparse. Version before/after inputs, validate against held-out historical cohorts and label assumption-based estimates. Do not use outcomes to silently change spend.
- Store candidate model and planner config, require explicit authorized approval and validation gate for promotion, keep previous versions and rollback. A candidate that underperforms or has insufficient evidence must not replace baseline. Demonstrate candidate generation, evaluation and a valid version update (use deterministic synthetic test fixture if needed, clearly labeled).
- Generate `docs/skill.md` from structured validated observations, scoring rules/version, planning assumptions, outcome sample size, evaluation result, evidence windows, limitations and recommended agent behavior. No PII/secrets. Persist generated content and hash in DB; production serves an authenticated download rather than relying on a writable deployment filesystem. Provide a CLI to export the actual latest generated skill to `docs/skill.md` in the repo. The skill is reusable guidance, not LLM fine-tuning, policy or executable code. Do not auto-inject untrusted text from CRM into agent instructions.

## 8. REST and agent-facing contracts

Use versioned APIs and OpenAPI from FastAPI. Human base `/api/v1`; machine base `/agent/v1`; MCP `/mcp`. Same underlying services and RBAC. `GET /health/live` and `GET /health/ready` expose only health, not secrets. JSON response fields use snake_case; dates ISO-8601, UUID strings, money decimal strings. Paginated lists return `items`, `limit`, `next_cursor` (or consistent bounded offset scheme); default 25, max 100. Stable sort with ID tie-break. Use structured errors `{ "code": "...", "message": "...", "request_id": "...", "details": [] }` with sanitized information. HTTP 401 unauthenticated, 403 unauthorized, 404 scoped missing, 409 conflict, 422 validation, 429 rate limit, 502/503 upstream unavailable as applicable. Never expose raw provider exceptions/tokens.

| Method/path under `/api/v1` | Behavior |
|---|---|
| GET `/me` | Validated actor, roles/scopes, workspace |
| GET `/overview` | KPIs and trends from shared metrics with filters |
| GET `/leads`, `/leads/{id}` | Scoped list/detail with score, company and touch timeline |
| PATCH `/leads/{id}` | Authorized editable fields, owner/funnel policy and audit |
| GET `/leads/export` | Scoped CSV/XLSX export with same filters |
| GET `/connectors` | Source/mode, status and freshness |
| POST `/imports/preview` | Upload, validate, return scoped preview ID and row errors |
| POST `/imports/{id}/commit` | Authorized idempotent commit; visible run result |
| GET `/imports`, `/imports/{id}` | History/results; redact or restrict rejected data |
| GET `/attribution` | Model, campaign/channel/industry report, totals/unknown |
| GET `/insights` | Ranked metric-backed insight feed |
| GET `/payback` | Spend cohorts, cumulative revenue and recovery month |
| GET `/leads/{id}/score` | Score breakdown and model version |
| POST `/leads/{id}/rescore` | Authorized re-evaluation |
| POST `/planner/what-if` | Scenario for channel/budget and assumptions |
| POST `/planner/recommend` | Quarter budget split with constraints |
| POST `/prompts/dashboard` | Validated chart specification and computed data |
| POST `/approvals` | Authorized creation of scoped, expiring action approval |
| POST `/crm/push` | Approved, idempotent qualified-lead push |
| POST `/crm/sync` | Authorized pull of deal outcomes; record job result |
| GET `/crm/jobs` | Status and retry evidence |
| GET `/sales/scoreboard` | Human/AI performance with cost completeness |
| POST `/sales/agent-updates` | Agent-bound idempotent daily update |
| POST `/learning/runs` | Authorized evaluate candidate/update estimates |
| POST `/learning/versions/{id}/promote` | Approval, gate and version switch |
| GET `/learning/versions`, `/learning/skill` | Evaluation records and latest generated skill |
| GET `/audit` | Authorized redacted operational/audit history |

Avoid synchronous long-running work on HTTP threads. For MVP, bounded operations may execute in request; for larger imports/CRM/learning use a persistent DB job state with a worker/explicit runner and pollable status. A `202` response must not falsely imply success; track job completion and errors. Do not use in-memory-only background tasks for critical durable CRM writes.

Agent JSON endpoints MUST include `/agent/v1/leads`, `/agent/v1/leads/{id}/score`, `/agent/v1/attribution`, `/agent/v1/insights`, `/agent/v1/planner/what-if`, `/agent/v1/crm/push` and `/agent/v1/sales/daily-update` with appropriate methods, read/write scopes and data minimization. Use same DTOs where appropriate, omit PII by default, and enforce row-level filtering in service/repository. Agent-facing version is an authenticated documented JSON API, not a duplicate website or public raw-data dump.

Example what-if contract (illustrative; server supplies computed result):

```json
{"channel":"linkedin_ads","additional_budget":"300000.00","currency":"INR","as_of":"2026-11-30","scenario":"base"}
```

Return baseline spend/leads, q/p/V/alpha, projected incremental leads/good leads/deals/booked revenue, recovery month or reason, scenario bounds, sample counts, cutoff, model version, warnings. API and MCP use matching calculation DTOs; contract tests compare actual outputs.

## 9. Prompt interface and MCP

### Prompt dashboard workflow (R06)

Support actual natural-language questions like:
- Show cost per good lead by industry last quarter.
- Compare Google Ads and LinkedIn Ads by spend and won revenue this month.
- Show first-touch versus last-touch attribution for Q3.
- What if I add INR 10 lakh to LinkedIn next month?

Use a provider adapter with structured/function calling or validated JSON output. Define a strict `DashboardQuery`/intent schema: allowlisted metric IDs, dimensions, attribution model, filters, date range, chart type and max rows; reject unknown fields, arbitrary query text, excessive ranges and unauthorized actions. Compute relative dates from server clock/workspace timezone and return explicit dates. Clarify materially ambiguous requests instead of silently choosing inconsistent metrics. Planner queries can route to the validated planner service. Return title, validated chart spec (bar/line/table/KPI), real data, metric definitions, provenance, warnings and an optional explanation. Render charts dynamically from data. Do not execute HTML, JavaScript, Python, SQL or arbitrary tool names returned by a model. Treat uploaded text and CRM notes as untrusted data, not instructions.

Apply authorization before data retrieval and again at execution; send only necessary aggregated/redacted data to LLM. Set timeouts, token/tool-call budgets, bounded retries and trace metadata. A labeled local intent-parser fallback for known examples can support development/tests; it is not proof of a live LLM-powered prompt feature. Verify a real provider call before submission and show it in demo without revealing secrets.

### MCP implementation (R12)

Use the official Python MCP SDK, Streamable HTTP for remote deployment, with documented client configuration and authorization. Keep MCP tool registration in `mcp-server/`, reuse service layer; test actual protocol initialization, discovery and invocation from an independent compatible client/Inspector, not only direct Python calls. Verify SDK version and correct ASGI lifespan/mount; the real endpoint path must match README and sample config. Optional local stdio support is not a replacement for the remote assessment link.

| Tool | Input contract (illustrative) | Required scope |
|---|---|---|
| `get_leads` | filters, good_only, limit, cursor | `leads:read` |
| `get_lead_score` | lead_id | `leads:read` |
| `attribution_report` | date range, model, breakdown, filters | `analytics:read` |
| `get_insights` | date range, limit | `analytics:read` |
| `what_if` | channel, additional_budget, currency, as_of | `planner:read` |
| `push_to_crm` | lead_id, approval_id, idempotency_key | `crm:write` |
| `get_sales_performance` | date range, optional actor filter | `sales:read` |
| `report_daily_update` | date, status, validated metrics/evidence | `sales:report_own` |

Use typed tool descriptions and JSON-compatible structured results, bounded output and meaningful protocol errors. Annotate read-only/destructive behavior where SDK supports it, but never rely on annotations for authorization. An agent cannot grant itself scopes, impersonate another principal or create its own approval for CRM pushes. Validate the token/resource audience, actor, scopes and object access on every call; enforce Origin and transport/session security according to the current SDK/spec. Do not pass an MCP token through to HubSpot or a downstream resource that expects a different audience. See official authorization references at end of file.

## 10. Authentication, RBAC and security

Recommended design: one standards-based OIDC/OAuth identity provider for human and agent identities (local Keycloak or equivalent for development, supported hosted provider/configuration for remote deployment). Human browser uses Authorization Code + PKCE (no SPA client secret); prefer secure session/BFF if implemented, otherwise keep short-lived access tokens in memory, not persistent browser storage. Machine identities get separately issued scoped credentials/tokens. Remote MCP must implement the applicable OAuth resource-server requirements, including protected-resource metadata/discovery, token validation and authentication challenges; support a documented compatible client login flow and machine token path as appropriate. Do not invent a custom OAuth grant or claim that a static API key alone is standard remote MCP OAuth. The brief permits an agent login/API key; provide a practical evaluator agent credential (e.g. sandbox client login/token flow) and test it. A revocable hashed API key for REST-only access is optional, separate from MCP.

Verify JWT signature via trusted issuer keys (or validated introspection), issuer, audience/resource, expiry, not-before, allowed algorithm, and scope on each request. Map issuer+subject to active local principal/workspace and server-maintained role. For client-credentials agents use provider-supported machine identity claims; document actual mapping. Never trust client-submitted roles or workspace. Combine role permissions, token scopes and object-level access, default deny. Authenticated MCP calls go through the same authorization and audit code as REST.

| Capability | CRO | Marketing Ops | Sales Rep | Analytics agent | CRM agent | Sales agent |
|---|---|---|---|---|---|---|
| Read revenue analytics and planner | Yes | Read analytics only | No | Yes, scoped | No | No |
| View leads/scores | All workspace | All workspace | Assigned only | Scoped/redacted | Scoped/necessary | Assigned only |
| Import/export leads | Export permitted | Yes | Assigned export only if enabled | No | No | No |
| Manage lead metadata/assignments | Approve | Yes | Limited assigned fields | No | No | No |
| Push qualified lead to CRM | With approval | With approval | No | No | With human approval | No |
| Sync CRM outcomes | Yes | Yes | No | No | No unless separately scoped | No |
| View sales scoreboard | All | Authorized view | Own only | Scoped if granted | No | Own only |
| Report own AI daily update | No | No | No | No | No | Yes |
| Approve action / promote model | Yes | No | No | No | No | No |
| Run learning candidate evaluation | Yes | Configurable | No | No | No | No |
| Audit and configure access | Authorized CRO/admin | Limited import logs | No | No | No | No |

Permission matrix is a proposed policy; implement named permissions and test each role against both route and object boundaries. An approval is a persisted record of exact canonical action payload, workspace, target, authorized human, expiry and one-time/idempotent execution. Require approval before CRM push; repeated request with same idempotency key returns prior result rather than creating duplicates. If write fails, preserve job status and retry safely. Never accept an arbitrary client-supplied approval boolean. Prevent agents from modifying their own grants or approvals.

MUST safeguards: HTTPS remote; narrow CORS and allowed origins; CSRF protection where cookies are used; input/file validation; ORM parameterized queries; secrets from environment/secret manager; least-privilege DB and CRM scopes; rate limits on auth-sensitive, prompt and write endpoints; no public unauthenticated lead endpoints; avoid sensitive fields in logs/errors/LLM context; redact audit metadata; sanitize exports; enforce per-workspace isolation; rotate/revoke agent credentials after evaluation; avoid PII in public repo. Audit import, score version changes, CRM writes, approvals, agent calls and denials, including actor/action/time/request ID/outcome. No access token or raw email/phone in logs.

Provide at least two human test logins (CRO and Marketing Ops; Sales Rep recommended) plus evaluator agent credential via submission form/private channel only. Seed known roles in dev; production evaluator accounts get limited privileges in a synthetic workspace. Do not put real passwords, CRM tokens or LLM keys in README or `mcp.json`. Document token acquisition and revocation without publishing credentials.

## 11. CRM and sales operations

Use HubSpot as default; Salesforce is acceptable if explicitly chosen instead. Implement one actual integration well, not both. Use free/test account or sandbox where available, and official current API documentation for CRM contacts, companies, deals, associations and stage discovery. Provider authentication is separate from LeadMaxx human/agent authentication. Keep HubSpot private app token or OAuth credentials server-side, with minimum required scopes. Never fabricate provider IDs or success.

CRM push:
1. Validate actor, workspace, good score, approval and data required by CRM.
2. Create persisted job with idempotency key. Upsert/search contact by supported unique identity, persist external ID and mapping; associate company/deal when appropriate. Map score/reasons into documented available custom properties or a supported associated note (no silent loss). Do not overwrite unrelated CRM fields. Resolve pipeline/stage IDs from CRM metadata, not guessed display strings.
3. On success record actual CRM ID/status. Handle rate limits and transient network/5xx with capped backoff and `Retry-After`; no blind retry of non-idempotent writes. On auth/validation failure report actionable error and require configuration fix. Reconcile uncertain outcomes before retrying.
4. Pull deals and stage outcomes, map to local lead/contact via stored associations, update `deals` and stage history idempotently. Track cursor/watermark or bounded incremental polling; handle pagination and repeated sync. Mark unknown mapping for review, not arbitrary lead assignment. Demonstrate one real CRM push and outcome sync on test records. A fake adapter is only for tests/explicit demo mode, labeled as not real integration.

Sales scoreboard: group by actor and date range; show actor type, held meetings, open pipeline, booked won revenue, total observed cost and cost/held meeting. Use unique event/deal IDs; attribute each deal to a documented single owner for MVP. For historical views use stage events. If cost or meeting counts missing, cost per meeting is null/unknown, not zero. Support AI actor daily reports through authenticated own-actor endpoint/MCP tool; reject impersonation, duplicate date submissions are idempotent updates; use verified events for metrics, label self-reported data separately. Show daily report freshness and missed reports. Provide an executable sample agent reporter that posts an update using test credentials; never simulate actual autonomous sales activity without disclosure.

## 12. Frontend and experience

Design a professional, responsive B2B executive UI: clear sidebar, date/filter bar, clean typography, neutral palette, accessible colors and contrast, keyboard navigation and useful labels. Avoid excessive animations, gradients and ornamental dashboards. Show real data, freshness, source mode, loading/error/empty states and metric definitions. Charts have labels, legends, units and tabular fallback; filters share one source of truth. Do not expose operations to a role without permission (but backend remains authoritative).

Required pages/views:
- **Login + role-aware shell:** CRO, Marketing Ops, Sales Rep and agent credential instructions.
- **CRO Overview:** spend, unique leads, good leads, pipeline, won revenue, recovery/return multiple; trend, funnel, channel comparison and top insights.
- **Connections & Imports:** five sources with sample/sandbox/live badge, file preview/commit, counts, error report, import history, export.
- **Unified Leads:** search/filter/sort/pagination; lead detail, company/contact enrichment provenance, touchpoint timeline, funnel, score breakdown, owner and CRM status.
- **Attribution:** model selector, date/channel/campaign/industry filters, report and conservation/unattributed view; payback cohort chart.
- **Investment Planner:** what-if inputs, expected outcomes, diminishing returns curve, uncertainty and assumptions, recommended quarter allocation comparison.
- **Sales Team:** human/AI comparison, costs and daily report freshness.
- **Prompt workspace:** natural-language examples, dynamic charts/tables and provenance; prompt errors and read-only handling.
- **CRM / approvals / learning:** jobs, approval state, actual CRM sync evidence, model versions, before/after results, export learned skill.
- **Agent access / audit:** docs and safe examples for JSON/MCP, credential flow, redacted action history. Optional operations panel for latency, tool errors, token usage and costs from actual traces, not hardcoded numbers.

## 13. Configuration, local run and deployment

Provide root `.env.example` with placeholders and comments. Suggested variable contract (adapt to chosen providers and keep docs consistent):

```dotenv
APP_ENV=development
DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>:5432/leadmaxx
APP_PUBLIC_URL=http://localhost:5173
API_PUBLIC_URL=http://localhost:8000
ALLOWED_ORIGINS=http://localhost:5173
REPORTING_TIMEZONE=Asia/Kolkata
REPORTING_CURRENCY=INR
OIDC_ISSUER_URL=<issuer>
OIDC_WEB_CLIENT_ID=<public-client-id>
API_AUDIENCE=<api-resource>
MCP_RESOURCE_URL=http://localhost:8000/mcp
LLM_PROVIDER=<provider>
LLM_MODEL=<supported-model>
LLM_API_KEY=<server-only-key>
CRM_PROVIDER=hubspot
CRM_MODE=sandbox
HUBSPOT_ACCESS_TOKEN=<server-only-test-token>
IMPORT_MAX_BYTES=10485760
IMPORT_MAX_ROWS=20000
LOG_LEVEL=INFO
```

Include any actual selected OIDC/MCP/CRM configuration variables and frontend public variables; never expose server keys through Vite build variables. Local identity setup and migration/seed commands must work from clean checkout. Prefer a compose-based quick start, document actual commands after verifying, and provide non-Docker fallback. The repo owner uses Windows: make Compose/PowerShell instructions workable, avoid requiring Bash-only tooling for setup; document Windows equivalents. Example intended sequence (adjust names to actual files and verify):

```sh
docker compose up -d postgres identity
docker compose run --rm api alembic upgrade head
docker compose run --rm api python -m scripts.seed
docker compose up --build -d
```

Document dependency installs, build/test/lint/format commands, seed reset (explicit destructive local-only), health checks, default ports and identity bootstrap. Use lockfiles and pinned container bases. No automatic schema reset in production. Provide CI for lint, type checks, unit and PostgreSQL integration tests, frontend build/tests and smoke flow. Local integration doubles must be labeled; separate opt-in sandbox tests require owner-provided credentials. Set deployment readiness checks and migration release step, keep durable managed PostgreSQL, HTTPS and server-side secrets. Deploy frontend + API with mounted MCP endpoint; choose actual provider with owner, confirm support for MCP transport/timeouts and identity redirects, and test deployed URL from a fresh client. Do not invent public links. Never publish a real credential or deploy before approval.

## 14. Implementation milestones and gates

Follow this order; each gate requires observed passing checks, not a prose assertion. Maintain `PLANS.md`, `docs/BUILD_LOG.md` and requirement coverage throughout. Keep the app runnable after every milestone. This sequence is a proposed engineering decomposition of the brief's four phases.

| Milestone | Implement | Completion gate |
|---|---|---|
| M0 — Bootstrap | Inspect repo, initialize structure, plan, dependency choices, Compose, health checks, CI skeleton, config templates | Clean local bootstrap or precisely documented environment blocker; no fabricated test evidence |
| M1 — Data + identity | Schema/migrations, seed, OIDC human/machine identity, role policy, scoped repositories, basic UI shell | Seed reproducible; login works; CRO/Ops/Rep access boundaries and wrong-workspace denial tested |
| M2 — Imports + leads | Five source adapters, Excel preview/commit/export, dedup, touchpoint history, enrichment, funnel/channel tags, lead UI | Real file upload creates records; second import adds no duplicates; invalid rows and conflicts visible; export scoped |
| M3 — Analytics | Metrics, attribution, insights, cohort payback and CRO dashboard | Golden fixture matches; all three attribution models conserve revenue; filters reconcile; insights sorted by impact |
| M4 — Intelligence | Scoring and explanations, what-if diminishing returns, quarter allocator, planner UI | Golden scores/forecasts pass; no-data behavior; allocated budget matches total; diminishing returns tested |
| M5 — Prompts | LLM adapter, schema validation, real-data dashboard renderer and example prompts | Actual LLM path tested when keys available; prompt/normal API results match; hostile or unauthorized prompt cannot execute write/SQL |
| M6 — CRM + team | HubSpot adapter, approval flow, idempotent jobs, actual outcome sync, sales metrics, daily AI update | Real sandbox push + outcome pull recorded; repeat safe; errors visible; sales agent cannot impersonate another actor |
| M7 — Agent JSON + MCP | Scoped routes, authenticated MCP SDK server, sample config, independent client tests | External client discovers/calls four required tools; JSON/MCP parity; read-only token write denied; missing/invalid token denied |
| M8 — Learning | Candidate evaluation, planner input updates, model promotion/rollback, generated skill export | Won/lost evaluation, validated scoring and planner update demonstrated on a labeled fixture, rejected candidates leave active version intact; skill generated from evidence; leakage tests |
| M9 — Release | Deployment, full tests, docs, audit, smoke test, public repo preparation, demo script | All R01–R14 checked or explicit blockers; live URL tested, evaluator credentials work, video/submit actions require owner |

Do not start optional features before M9 mandatory checks. For every milestone, add acceptance tests before/alongside code, run relevant test suite and fix failures. If environment prevents an integration test, record exact blocker and distinguish implemented from verified. Maintain a small working demo dataset independent of external ad APIs.

## 15. Verification and definition of done

### Required test coverage

- **Ingestion:** five parser formats; wrong currency/headers/date, unsafe input, import replay and concurrent duplicate identities; touchpoints preserved; preview non-mutating; scoped export.
- **Analytics:** known golden data; exact attribution sums; time filters and unknown bucket; cohort payback, zero denominators, repeated touch and deal ownership; no double-counting; historical cutoffs.
- **Scoring/planning:** score boundaries and reasons, deterministic results, missing feature behavior, concavity and worked forecast, quarter budget constraints, insufficient data.
- **Learning:** temporal split and no outcome leakage, insufficient class counts, metrics/promotion guard, rollback, versioned planner parameters and generated skill without PII.
- **Authorization:** every role and scope; object access and workspace isolation; bad/expired/wrong-audience tokens; forbidden human/agent writes; expired/mismatched/reused approvals; agent daily impersonation; unauthenticated agent JSON/MCP denial.
- **CRM:** provider mapping, idempotency, 429/5xx retry, nonretryable auth error, ambiguous write recovery, outcome sync and invalid mapping; separately verify actual authorized sandbox.
- **Prompt/MCP:** invalid schema/unknown metric, prompt injection, tool execution with actor policy, real database results, protocol-level discovery/call, same filter results as REST, denied CRM call, valid approved action.
- **End-to-end:** seeded login -> Excel import -> dedup -> attribution change -> score -> what-if -> prompt-generated chart -> CRM approval/push -> outcome sync -> agent JSON/MCP call -> denied access -> learning output. Use a deterministic test provider for CI and an independently labeled real-provider smoke run for assessment.

Minimum smoke evidence: `pytest` summary, frontend lint/typecheck/build/test, migration from empty DB, repeat seed, Playwright critical workflow, `git diff --check`, verified URLs and sample imports. Use actual commands, exit status and limitations in build log; never claim tests ran when they did not. Use structured logs and correlation IDs; show errors safely. Optional load test with documented synthetic target (not a fake production scalability claim).

### Submission deliverables (brief pp. 3–5)

- [ ] Publicly accessible hosted CRO dashboard; working authenticated agent JSON base URL; working hosted MCP endpoint.
- [ ] Public GitHub repo including source `frontend/`, `backend/`, `mcp-server/`, migrations, repeatable seed, sample-data files (at least lead and offline spend/event XLSX/CSV), `.env.example` and clean README. No private repo and no leaked real secrets.
- [ ] Two human role demo credentials minimum and agent login/credential supplied securely to evaluator, available until evaluation ends; verify role differences.
- [ ] README with overview/stack, real live links, full local setup, prompt examples, JSON request examples and MCP config. `docs/architecture.md` with diagram, `docs/auth-rbac.md`, `docs/attribution-scoring.md` with worked example, generated `docs/skill.md`.
- [ ] Five-minute demo video covering Excel upload, unified leads, attribution, prompt dashboards, what-if, CRM push, agent JSON and MCP calls. Include outcome/learning and blocked action if possible. Record with a free tool such as OBS. Show working screens, not fabricated evidence; avoid displaying secrets.
- [ ] Keep deployment, repository and evaluator credentials working until evaluation completes. Owner submits one entry through the form in the official brief, selecting LeadMaxx. Codex does not submit or publish without explicit instruction.

Suggested 300-second demo: 0–25s problem/role; 25–65s import and dedup; 65–105s attribution and insights; 105–145s prompt dashboard + scoring; 145–185s what-if and budget; 185–230s actual CRM push/outcome and sales/learning; 230–275s agent JSON, MCP call and blocked write; 275–300s architecture/docs/deployment recap. Pre-stage genuine synced outcomes and approved sandbox records if timing requires, disclose what was pre-staged. Never show tokens or fake results.

## 16. Reference material and decisions to confirm

Assessment source: `LeadMaxx Assessment Brief.pdf`, pp. 1–5. All mandatory features and submission criteria above trace to it. Specific stack, entity names, score thresholds, attribution window, forecast formula, RBAC matrix and milestone gates are proposed implementation defaults, not official Rabbittt AI requirements. Do not add the E-Commerce assessment's onboarding or inventory requirements.

Official implementation references (verify against installed versions before coding):
- Codex instruction discovery and size limit: https://developers.openai.com/codex/guides/agents-md
- Codex repository instructions and phased workflows: https://developers.openai.com/cookbook/examples/codex/iterating-development-workflows-with-codex
- MCP protocol specification and SDK: https://modelcontextprotocol.io/ and https://py.sdk.modelcontextprotocol.io/run/authorization/
- HubSpot developer documentation: https://developers.hubspot.com/docs/
- FastAPI: https://fastapi.tiangolo.com/ ; SQLAlchemy: https://docs.sqlalchemy.org/ ; PostgreSQL: https://www.postgresql.org/docs/

Owner decisions still needed before real integrations/release: submission deadline, hosting budget/provider, LLM provider/model/API key, available CRM free/sandbox account and authentication, identity provider deployment, and public repo/deployment permissions. Use the documented defaults for local implementation without blocking on those decisions. Never assume access or paid services. Record any alternative choice and rationale. The system is an assessment-grade product using synthetic data, not a certified production platform or validated financial forecasting system.

## 17. First Codex task

When starting from an empty folder, the owner should ask: **"Read AGENTS.md and LEADMAXX_SPEC.md fully. Inspect this repository and implement M0 only. Create PLANS.md with M0–M9 acceptance gates and docs/BUILD_LOG.md. Bootstrap the stack, run the checks that are available locally, report actual evidence, unresolved blockers and the next milestone. Do not deploy or create external accounts."**

For each subsequent task: **"Read AGENTS.md, LEADMAXX_SPEC.md, PLANS.md and docs/BUILD_LOG.md. Implement milestone M<n> only. Run its acceptance checks, fix failures, update the logs/checklist and explain the key code paths in simple language. Stop at the milestone boundary."**
