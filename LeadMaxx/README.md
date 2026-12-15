# LeadMaxx

LeadMaxx is a revenue intelligence application for Chief Revenue Officers. The local stack provides a PostgreSQL-backed API, Keycloak sign-in, and workspace-scoped lead access.

## Quick start

Install Docker Desktop with Docker Compose v2, or Docker Engine with the Compose plugin. Run these commands from the repository root. Create `.env` once for a fresh checkout. Keep the generated local credentials private.

**PowerShell**

```powershell
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$names = 'POSTGRES_PASSWORD', 'HEALTH_DB_PASSWORD', 'MIGRATION_DB_PASSWORD',
    'APP_DATABASE_PASSWORD', 'IDENTITY_DB_PASSWORD', 'DEMO_CRO_PASSWORD',
    'DEMO_MARKETING_PASSWORD', 'DEMO_SALES_PASSWORD', 'DEMO_ANALYTICS_SECRET', 'DEMO_CRM_SECRET', 'DEMO_SALES_SECRET'
$values = $names | ForEach-Object {
    $bytes = New-Object byte[] 24
    $rng.GetBytes($bytes)
    "$_=" + [BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant()
}
$rng.Dispose()
$values | Set-Content -Encoding ascii .env
docker compose up --build --wait --wait-timeout 180
```

**Bash or similar shell** (requires OpenSSL)

```sh
umask 077
for name in POSTGRES_PASSWORD HEALTH_DB_PASSWORD MIGRATION_DB_PASSWORD APP_DATABASE_PASSWORD IDENTITY_DB_PASSWORD DEMO_CRO_PASSWORD DEMO_MARKETING_PASSWORD DEMO_SALES_PASSWORD DEMO_ANALYTICS_SECRET DEMO_CRM_SECRET DEMO_SALES_SECRET; do
  printf '%s=%s\n' "$name" "$(openssl rand -hex 24)"
done > .env
docker compose up --build --wait --wait-timeout 180
```

Open http://localhost:3000/. Select **Explore demo** to view the interactive dashboard with synthetic data, without an account. Set `GUEST_DEMO_ENABLED=false` to hide that option. For the full workspace, select **Sign in** and use `demo-cro`, `demo-marketing`, or `demo-sales` with its matching value in .env. These are accounts in a local synthetic workspace.

Set both `WEB_PORT` and `APP_PUBLIC_URL` before the first start to use a different port. The latter must match the exact origin because the browser checks the issuer and Keycloak checks redirect URIs. Keep the original .env with the named database volume. Re-importing a realm with override replaces its provider state, so use standard Keycloak administration to rotate credentials or change an existing provider's allowed redirects.

- `GET /health/live` returns HTTP 200 when the API responds.
- `GET /health/ready` returns HTTP 200 after a database query, or a generic HTTP 503 on failure.
- `docker compose run --rm --no-deps migrate alembic check` checks migration and model parity.
- `docker compose run --rm --no-deps seed` repeats the synthetic seed without overwriting existing records.
- `docker compose down` stops the stack and preserves the database volume.

The synthetic scenario spans January–November 2026. To reproduce the full scenario beyond that reporting period, set the date filters from 2026-01-01 through the exclusive end 2026-12-01.

For sample connector uploads, sign in as Marketing Ops and use [the CSV and XLSX fixtures](sample-data/README.md). Preview shows row errors before you commit.

See [Authentication and RBAC](docs/auth-rbac.md) for the credential flow and role matrix.
See [API and agent access](docs/api.md), [architecture](docs/architecture.md), [live integration setup](docs/integrations.md), and [release and outstanding live checks](docs/deployment.md). The [demo script](docs/demo-script.md) follows the assessment workflow.

## Checks

Install Python 3.12, uv and Node.js 24 LTS for host checks.

```sh
cd backend
uv sync --locked
uv run --locked ruff check
uv run --locked ruff format --check
uv run --locked pytest -q
cd ../frontend
npm ci
npm run lint
npm run build
cd ..
```

Run the HTTP smoke check against the running Compose stack. Stop PostgreSQL to verify graceful degradation, then restart it and confirm recovery.

```sh
python infra/smoke.py
docker compose stop postgres
python infra/smoke.py --database-down
docker compose up -d --wait --wait-timeout 90
python infra/smoke.py
uv run --project backend --locked playwright install chromium
uv run --project backend --locked python infra/auth_smoke.py
```

For a Cloud preview configured with `WEB_CHATGPT_EMBED=true`, run `python infra/smoke.py --chatgpt-embed` to check that the app allows framing only by `https://chatgpt.com`.

## Run directly without Compose

Provision a local PostgreSQL 17 database called `leadmaxx`. As its administrator, execute the SQL in `infra/postgres/01-health-role.sh` with `psql`, using a local `HEALTH_DB_PASSWORD` environment variable for the script's `\getenv` command. Configure `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER=leadmaxx_health` and `PGPASSWORD` in the API process environment. On PowerShell use `$env:NAME = 'value'`; on Bash use `export NAME='value'`.

Run `uv sync --locked` and `uv run --locked uvicorn app.main:app --no-access-log` from `backend/`. In a second terminal run `npm ci` and `npm run dev` from `frontend/`. Open http://127.0.0.1:5173/. This supports the health-only bootstrap checks. For authenticated features, use the Compose stack or provision PostgreSQL application and migration roles, configure your OIDC issuer and JWKS, and proxy the API and identity endpoints to the same browser origin.

See [PLANS.md](PLANS.md) for milestone gates and the [assessment checklist](docs/assessment-checklist.md) for evidence.
