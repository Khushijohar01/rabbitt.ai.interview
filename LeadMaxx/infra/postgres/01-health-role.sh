#!/bin/sh

(
    set -eu
    psql --no-psqlrc --quiet --set ON_ERROR_STOP=1 --username "$POSTGRES_USER" \
        --dbname "$POSTGRES_DB" <<'SQL'
\getenv health_password HEALTH_DB_PASSWORD
CREATE ROLE leadmaxx_health LOGIN PASSWORD :'health_password';
REVOKE ALL ON DATABASE leadmaxx FROM PUBLIC;
GRANT CONNECT ON DATABASE leadmaxx TO leadmaxx_health;
SQL
)
