# API and agent entry points

The local browser origin is `http://localhost:3000`. See [auth-rbac.md](auth-rbac.md) for human and machine identities. Use an `Authorization: Bearer` header for protected requests. Do not add tokens to URLs.

| Route | Access |
| --- | --- |
| `GET /health/live`, `GET /health/ready` | Health only |
| `GET /api/v1/me`, `GET /api/v1/leads` | Human workspace or assigned scope |
| `POST /api/v1/imports/preview`, `POST /api/v1/imports/{id}/commit` | Marketing Ops |
| `GET /api/v1/overview`, `GET /api/v1/attribution`, `GET /api/v1/payback`, `GET /api/v1/insights` | CRO or Marketing Ops |
| `POST /api/v1/planner/what-if`, `POST /api/v1/planner/recommend` | CRO |
| `POST /api/v1/prompts/dashboard` | Reporting role, with separate planner authorization |
| `POST /api/v1/approvals`, `POST /api/v1/crm/push`, `POST /api/v1/crm/sync` | Role and approval enforced |
| `GET /api/v1/sales/scoreboard`, `POST /api/v1/learning/runs`, `GET /api/v1/learning/skill` | Role and actor scope enforced |
| `GET /agent/v1/leads`, `GET /agent/v1/leads/{id}/score`, `GET /agent/v1/attribution`, `GET /agent/v1/insights` | Scoped agent, redacted contact data |
| `POST /agent/v1/planner/what-if`, `POST /agent/v1/crm/push`, `POST /agent/v1/sales/daily-update` | Scoped agent and applicable approval or actor policy |
| `/mcp` | Streamable HTTP with an MCP-audience access token |

Example shell requests with a token already loaded from a private source.

```sh
curl -H "Authorization: Bearer $LEADMAXX_ACCESS_TOKEN" \
  "$APP_PUBLIC_URL/agent/v1/leads?good_only=true&limit=5"

curl -H "Authorization: Bearer $LEADMAXX_ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"channel":"linkedin_ads","additional_budget":"300000.00","currency":"INR","scenario":"base"}' \
  "$APP_PUBLIC_URL/agent/v1/planner/what-if"
```

Money values are decimal strings. Dates use ISO-8601. Report upper dates exclude that day. List responses cap pages at 100 items. Error bodies carry a short code, a safe message and a request ID. An accepted write job returns HTTP 202 and must be checked separately for completion.

See [the MCP server documentation](../mcp-server/README.md) for discovery, scopes and client setup.
