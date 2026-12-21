-- Qodo's own database, part 1: the roles. Run by an admin (postgres) on the primary server, in any database.
-- Passwords are NEVER here: create-qodo-db.sh passes SCRAM-SHA-256 verifiers (not passwords) as psql variables.
\set ON_ERROR_STOP on

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'qodo_owner')      THEN CREATE ROLE qodo_owner NOLOGIN; END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'qodo_read')       THEN CREATE ROLE qodo_read NOLOGIN; END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'qodo_dispatcher') THEN CREATE ROLE qodo_dispatcher LOGIN; END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'qodo_recorder')   THEN CREATE ROLE qodo_recorder LOGIN; END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'qodo_receiver')   THEN CREATE ROLE qodo_receiver LOGIN; END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'grafana_qodo_read') THEN CREATE ROLE grafana_qodo_read LOGIN; END IF;
END
$$;

-- The same settings on every run, also on roles that existed before.
ALTER ROLE qodo_dispatcher WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 10 PASSWORD :'dispatcher_verifier';
ALTER ROLE qodo_dispatcher SET lc_messages = 'C';
ALTER ROLE qodo_dispatcher SET statement_timeout = '5s';
ALTER ROLE qodo_dispatcher SET idle_in_transaction_session_timeout = '30s';

ALTER ROLE qodo_recorder WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 5 PASSWORD :'recorder_verifier';
ALTER ROLE qodo_recorder SET lc_messages = 'C';
ALTER ROLE qodo_recorder SET statement_timeout = '30s';
ALTER ROLE qodo_recorder SET idle_in_transaction_session_timeout = '30s';

-- The webhook receiver faces the Internet through a tunnel: its login may write one table (04-github-runs.sql) and nothing else.
ALTER ROLE qodo_receiver WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 5 PASSWORD :'receiver_verifier';
ALTER ROLE qodo_receiver SET lc_messages = 'C';
ALTER ROLE qodo_receiver SET statement_timeout = '10s';
ALTER ROLE qodo_receiver SET idle_in_transaction_session_timeout = '30s';

ALTER ROLE grafana_qodo_read WITH LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 5 PASSWORD :'reader_verifier';
ALTER ROLE grafana_qodo_read SET statement_timeout = '15s';
ALTER ROLE grafana_qodo_read SET idle_in_transaction_session_timeout = '30s';
ALTER ROLE grafana_qodo_read SET default_transaction_read_only = on;

GRANT qodo_read TO grafana_qodo_read;
