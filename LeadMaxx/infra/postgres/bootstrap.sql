\getenv migration_password MIGRATION_DB_PASSWORD
\getenv app_password APP_DATABASE_PASSWORD
\getenv identity_password IDENTITY_DB_PASSWORD

SELECT format('CREATE ROLE leadmaxx_migrate LOGIN PASSWORD %L', :'migration_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'leadmaxx_migrate') \gexec
SELECT format('CREATE ROLE leadmaxx_app LOGIN PASSWORD %L', :'app_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'leadmaxx_app') \gexec
SELECT format('CREATE ROLE leadmaxx_identity LOGIN PASSWORD %L', :'identity_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'leadmaxx_identity') \gexec

CREATE SCHEMA IF NOT EXISTS leadmaxx AUTHORIZATION leadmaxx_migrate;
GRANT CONNECT ON DATABASE leadmaxx TO leadmaxx_migrate, leadmaxx_app;
GRANT USAGE ON SCHEMA leadmaxx TO leadmaxx_app;
ALTER DEFAULT PRIVILEGES FOR ROLE leadmaxx_migrate IN SCHEMA leadmaxx
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO leadmaxx_app;

SELECT 'CREATE DATABASE leadmaxx_identity OWNER leadmaxx_identity'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'leadmaxx_identity') \gexec
REVOKE ALL ON DATABASE leadmaxx_identity FROM PUBLIC;
