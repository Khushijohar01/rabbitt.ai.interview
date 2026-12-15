# LeadMaxx MCP

The official MCP Python SDK serves Streamable HTTP at `/mcp` through the LeadMaxx API. Protected-resource metadata is at `/.well-known/oauth-protected-resource/mcp` and identifies the Keycloak issuer. Bearer challenges link to that metadata. The server validates the MCP resource audience and blocks unapproved Origins and hosts.

Use the local Keycloak Client Credentials flow documented in [Authentication and RBAC](../docs/auth-rbac.md). Include `scope=mcp` in the token request to receive a token for the exact configured MCP resource. A JSON-only token is insufficient. Keep bearer tokens in your client credential store, or configure them via a local variable. `mcp.json` is an illustrative template; variable expansion syntax varies by client.

| Client | Capabilities |
| --- | --- |
| `leadmaxx-analytics` | Scoped redacted leads and scores, attribution, ranked insights and what-if |
| `leadmaxx-crm` | Scoped lead reads and approval-bound CRM enqueue |
| `leadmaxx-sales` | Assigned lead reads, own scoreboard and own daily report |

Use the independent SDK smoke check against the running local Compose stack.

```sh
uv run --project backend --locked python infra/mcp_smoke.py
```
