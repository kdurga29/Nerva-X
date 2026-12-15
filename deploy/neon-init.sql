-- Run once as the Neon database owner, with psql environment variables:
--   CODEPULSE_MIGRATION_PASSWORD and CODEPULSE_RUNTIME_PASSWORD
-- The passwords are read from the local process environment, never committed.
\set ON_ERROR_STOP on
\getenv migration_password CODEPULSE_MIGRATION_PASSWORD
\getenv runtime_password CODEPULSE_RUNTIME_PASSWORD

SELECT format('CREATE ROLE codepulse_migrate LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD %L', :'migration_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'codepulse_migrate')\gexec
SELECT format('CREATE ROLE codepulse_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD %L', :'runtime_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'codepulse_app')\gexec

ALTER ROLE codepulse_migrate PASSWORD :'migration_password';
ALTER ROLE codepulse_app PASSWORD :'runtime_password';
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT CREATE, USAGE ON SCHEMA public TO codepulse_migrate;
GRANT USAGE ON SCHEMA public TO codepulse_app;
SELECT format('REVOKE ALL ON DATABASE %I FROM PUBLIC', current_database())\gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO codepulse_migrate, codepulse_app', current_database())\gexec
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM codepulse_app;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM codepulse_app;
-- Default privileges are applied by scripts/render_migrate.py while connected
-- as codepulse_migrate; Neon owners cannot SET ROLE to a newly-created role.
