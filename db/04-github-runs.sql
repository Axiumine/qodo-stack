-- Qodo's own database, part 4: qodo.github_runs, the PR-Agent runs as GitHub's webhook reports them. Connected to the database qodo as an
-- admin; safe to run again. Run after 03-schema.sql and after 01-roles.sql made the login qodo_receiver.
--   written by the webhook receiver (receiver/qodo_webhook_receiver.py), read by the recorder (collector/qodo_recorder.py --jobs reviews),
--   which turns each finished run into a row of qodo.reviews. No GitHub API call and no token is involved.
-- One row per run and attempt. The event workflow_run fills the run columns, the event workflow_job (the job `pr-agent / Review`) fills the
-- job columns; each event only sets what it knows, so they may arrive in any order or one of them may be missing.
\set ON_ERROR_STOP on

CREATE TABLE IF NOT EXISTS qodo.github_runs (
    run_id           bigint NOT NULL,
    run_attempt      integer NOT NULL DEFAULT 1,
    repo             text NOT NULL CHECK (length(repo) <= 201),
    workflow_name    text CHECK (length(workflow_name) <= 200),
    event            text CHECK (length(event) <= 50),                 -- what started the run: pull_request, issue_comment ...
    pr_number        integer,                                          -- workflow_run.pull_requests[0].number (none for a comment-started run)
    head_sha         text CHECK (length(head_sha) <= 64),
    conclusion       text CHECK (length(conclusion) <= 50),            -- of the run: success, failure, cancelled, skipped ...
    run_created_at   timestamptz,
    run_started_at   timestamptz,
    run_completed_at timestamptz,
    job_id           bigint,
    job_name         text CHECK (length(job_name) <= 200),
    job_conclusion   text CHECK (length(job_conclusion) <= 50),
    job_created_at   timestamptz,
    job_started_at   timestamptz,                                      -- when a runner took the job
    job_completed_at timestamptz,
    runner_name      text CHECK (length(runner_name) <= 100),
    received_at      timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, run_attempt)
);
CREATE INDEX IF NOT EXISTS github_runs_job_completed ON qodo.github_runs (job_completed_at);

ALTER TABLE qodo.github_runs OWNER TO qodo_owner;

GRANT CONNECT ON DATABASE :"DBNAME" TO qodo_receiver;
GRANT USAGE ON SCHEMA qodo TO qodo_receiver;
-- The receiver writes (the upsert reads the old row) and nothing else; the recorder and the Grafana reader only read.
GRANT INSERT, SELECT, UPDATE ON qodo.github_runs TO qodo_receiver;
GRANT SELECT ON qodo.github_runs TO qodo_recorder, qodo_read;

-- Like qodo.reviews, the table is small (one row per PR-Agent run) and is kept.
