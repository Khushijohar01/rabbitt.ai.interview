# Release and deployment

The local Compose app uses sample workspaces and disabled provider integrations by default. The release Compose overlay runs Keycloak in production mode behind an HTTPS reverse proxy. It publishes only Nginx on a loopback port. Use Docker Compose 2.24.4 or newer for the release overlay.

## Release setup

1. Provision a host with durable PostgreSQL storage, backups, and approved HTTPS ingress. Mount the named PostgreSQL volume on durable storage. For managed PostgreSQL, adapt the host, connection TLS and role provisioning to the service.
2. Configure `APP_PUBLIC_URL=https://your-host.example` to the exact browser origin with no path or trailing slash. Use the initial realm import on a fresh identity database. For an existing realm, update its redirect, Web Origin and MCP resource audience configuration explicitly before changing the public origin.
3. Set the generated local server passwords and demo credentials described in .env.example via a secret manager or a restricted deployment environment file. Set the LLM and HubSpot modes and keys only when their live verification is authorized. See [live integrations](integrations.md).
4. Point your edge's TLS reverse proxy at the local web port. Forward the configured host. Keep PostgreSQL, the internal API and Keycloak's admin and management routes private. Configure the edge to pass MCP responses without buffering and to preserve authorization and protocol headers.
5. Validate the configuration and start the stack. For the authorized HubSpot worker, add `--profile crm` before `up`.

```sh
docker compose -f compose.yaml -f compose.release.yaml config --quiet
docker compose -f compose.yaml -f compose.release.yaml up --build --wait --wait-timeout 240
```

Migrations run before seeding and readiness. Verify backup and restore procedures before applying a release to an existing database. Bootstrap sample identities are for local and evaluator use. Supply evaluator passwords and client secrets privately and rotate them after evaluation.

## Remaining live acceptance

- **Owner approval and URLs.** Select the hosting account and domain, authorize publication to the intended public GitHub repository, and approve HTTPS deployment. Verify the dashboard, authenticated agent JSON base, and authenticated `/mcp` at the final origin in a fresh browser and an independent protocol client. Verify that database and administration endpoints stay inaccessible from the internet.
- **Human evaluator access.** Supply the CRO and Marketing Ops demo usernames with the privately generated `DEMO_CRO_PASSWORD` and `DEMO_MARKETING_PASSWORD`. Optionally include `DEMO_SALES_PASSWORD` for assigned-lead checks.
- **Machine evaluator access.** Supply issuer and token URL, the `leadmaxx-analytics` client ID and private `DEMO_ANALYTICS_SECRET`. A separately authorized CRM or sales demonstration requires `DEMO_CRM_SECRET` or `DEMO_SALES_SECRET`. Verify scope denial and the MCP resource audience at the public origin.
- **Live LLM.** Authorize one request and configure `LLM_MODE=live`, `LLM_API_KEY` for an OpenAI project with model access, and `LLM_MODEL`. Verify the displayed report against the equivalent backend response and observe the real provider usage event.
- **Live CRM.** Authorize writes in a HubSpot sandbox or dedicated free test account. Set `HUBSPOT_MODE=live`, `HUBSPOT_ACCESS_TOKEN` from a private app with contacts read/write and deals and pipeline read access, and `HUBSPOT_CURRENCY` for that sandbox. Install the three custom contact properties specified in [integrations.md](integrations.md). Record the actual contact push, score reasons, deal outcome pull and idempotent replay.
- **Submission evidence.** Record the five-minute demo after the real external checks, verify the links and credentials from the evaluator's perspective, and let the owner submit through the assessment form.

Local PostgreSQL, Keycloak, UI and MCP tests run without live provider credentials. HubSpot and OpenAI transport responses in automated tests are mocks.
