# Authentication and role-based access

The browser uses OIDC Authorization Code with S256 PKCE against Keycloak. The public web client has no client secret. PKCE transaction state uses session storage until the callback. Access and refresh tokens remain in browser memory. On expiry the user signs in again.

API routes validate RS256 signature, issuer, audience, expiry and issued-at time, and honor not-before when present. The server resolves the validated identity to an active LeadMaxx principal. Workspace and role come from PostgreSQL. The application rejects bearer tokens issued for a different client or audience. Sales Rep queries additionally use the sales actor bound to the principal.

| Identity | M1 access |
| --- | --- |
| CRO | Workspace profile and all leads in that workspace. |
| Marketing Ops | Workspace profile and all leads in that workspace. |
| Sales Rep | Workspace profile and assigned leads. |
| Analytics agent | Redacted lead and score reads, attribution, insights and planner access through agent JSON and MCP. |
| CRM agent | Scoped lead and score reads, plus CRM enqueue with a matching human approval. |
| Sales agent | Assigned lead and score reads, own scoreboard and own daily update. |

An unassigned or foreign-workspace lead returns the same HTTP 404 as a missing lead. Missing or invalid bearer tokens return HTTP 401. Authenticated actors without the required permission return HTTP 403.

## Local machine token

Use the Keycloak token endpoint on the configured browser origin, at `/identity/realms/leadmaxx/protocol/openid-connect/token`. Submit form fields `grant_type=client_credentials`, `client_id=leadmaxx-analytics`, and `client_secret` with the local `DEMO_ANALYTICS_SECRET`. Keep the secret in the environment and the short-lived bearer token out of logs. Default scopes include `leadmaxx`, `leads:read`, `analytics:read`, and `planner:read`.

Keycloak supplies the signed service-account username and authorized party. LeadMaxx matches both before looking up its own principal and intersects token scopes with the principal's role permissions. To revoke access immediately, deactivate that principal. Rotate the underlying client secret through Keycloak before reissuing credentials.

The demo CRM agent uses `leadmaxx-crm` with `DEMO_CRM_SECRET`. The demo sales agent uses `leadmaxx-sales` with `DEMO_SALES_SECRET`. Request the optional `mcp` scope for a token with the configured MCP resource as an audience. A JSON-only token receives an OAuth challenge at the MCP resource.

Sales daily updates use the authenticated agent's bound actor ID and upsert by workspace, actor and reporting date. Summaries are self-reported and do not create meetings or deals. CRM agents can queue a push only with the matching, current approval issued by a human CRO.

For a one-shot fixture report, export `APP_PUBLIC_URL` and `DEMO_SALES_SECRET` in the process environment and call `python infra/report_agent.py 2026-12-15 on_track "Local synthetic reporting check"`. Use the workspace's current reporting date for a new run.
