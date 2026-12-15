#!/bin/sh
# Official PostgreSQL entrypoint hook for a NEW project-owned volume only.
# Existing databases need an owner-reviewed migration; this never resets them.
set -eu
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set ON_ERROR_STOP=1 <<'SQL'
\getenv migration_password CODEPULSE_MIGRATION_PASSWORD
\getenv runtime_password CODEPULSE_RUNTIME_PASSWORD
CREATE ROLE codepulse_migrate LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'migration_password';
CREATE ROLE codepulse_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'runtime_password';
REVOKE ALL ON DATABASE codepulse FROM PUBLIC;
GRANT CONNECT ON DATABASE codepulse TO codepulse_migrate, codepulse_app;
ALTER SCHEMA public OWNER TO codepulse_migrate;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO codepulse_app;
ALTER DEFAULT PRIVILEGES FOR ROLE codepulse_migrate IN SCHEMA public REVOKE ALL ON TABLES FROM codepulse_app;
ALTER DEFAULT PRIVILEGES FOR ROLE codepulse_migrate IN SCHEMA public REVOKE ALL ON SEQUENCES FROM codepulse_app;
SQL
