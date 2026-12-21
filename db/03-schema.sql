-- Qodo's own database, part 3: the objects. Connected to the database qodo as an admin; safe to run again.
-- Metadata only: never prompt text, answers, keys or tokens.
--   schema dispatcher  written by Qodo's dispatcher: one row per request (request_log) and per cancel or deadline (request_events)
--   schema qodo        written by the recorder: model_events (which model was loaded when) and reviews (one row per PR-Agent run);
--                      github_runs (the runs as GitHub's webhook reports them, written by the webhook receiver) is in 04-github-runs.sql
\set ON_ERROR_STOP on

REVOKE ALL ON DATABASE :"DBNAME" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"DBNAME" TO qodo_dispatcher, qodo_recorder, qodo_read;
-- Optional: if the server has a role named backup_dump (an all-database dump), it gets its own CONNECT.
SELECT format('GRANT CONNECT ON DATABASE %I TO backup_dump', current_database())
    WHERE EXISTS (SELECT FROM pg_roles WHERE rolname = 'backup_dump') \gexec

CREATE SCHEMA IF NOT EXISTS dispatcher AUTHORIZATION qodo_owner;
CREATE SCHEMA IF NOT EXISTS qodo AUTHORIZATION qodo_owner;

-- Written by Qodo's dispatcher (audit.enabled, audit.request_log).
CREATE TABLE IF NOT EXISTS dispatcher.request_events (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ts           timestamptz NOT NULL,
    logged_at    timestamptz NOT NULL DEFAULT now(),
    event        text NOT NULL CHECK (event IN ('deadline_expired', 'cancel_requested', 'client_disconnected', 'upstream_aborted')),
    stage        text NOT NULL CHECK (stage IN ('queued', 'running')),
    request_id   uuid NOT NULL,
    client_id    text NOT NULL CHECK (length(client_id) <= 200),
    queue        text NOT NULL CHECK (queue IN ('REVIEW', 'BACKUP')),
    model        text CHECK (length(model) <= 200),
    priority     smallint CHECK (priority BETWEEN 1 AND 3),
    enqueued_at  timestamptz,
    deadline_at  timestamptz,
    waited_ms    integer,
    ran_ms       integer,
    tokens_out   integer,
    http_status  smallint,
    detail       text CHECK (length(detail) <= 500),
    host         text NOT NULL CHECK (length(host) <= 100)
);
CREATE INDEX IF NOT EXISTS request_events_ts ON dispatcher.request_events (ts);
CREATE INDEX IF NOT EXISTS request_events_client_ts ON dispatcher.request_events (client_id, ts);
CREATE UNIQUE INDEX IF NOT EXISTS request_events_once ON dispatcher.request_events (request_id, event, stage);

-- One row per request that entered a queue and has ended. waited_ms = time in the queue; ran_ms = time at the model until the
-- answer was complete (a request that makes the router load a model includes that load); total_ms = waited_ms + ran_ms.
CREATE TABLE IF NOT EXISTS dispatcher.request_log (
    id                   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ts                   timestamptz NOT NULL,                 -- when the request ended
    logged_at            timestamptz NOT NULL DEFAULT now(),
    request_id           uuid NOT NULL,
    client_id            text NOT NULL CHECK (length(client_id) <= 200),
    queue                text NOT NULL CHECK (queue IN ('REVIEW', 'BACKUP')),
    model                text CHECK (length(model) <= 200),    -- the name the caller used: qodo-review or qodo-backup
    priority             smallint CHECK (priority BETWEEN 1 AND 3),
    stream               boolean NOT NULL,
    outcome              text NOT NULL CHECK (outcome IN ('served', 'error', 'dropped')),
    http_status          smallint,
    enqueued_at          timestamptz NOT NULL,
    waited_ms            integer,
    ran_ms               integer,
    total_ms             integer,
    prompt_tokens        integer,
    prompt_cached_tokens integer,
    completion_tokens    integer,
    prefill_tps          real,
    decode_tps           real,
    prompt_ms            real,
    predicted_ms         real,
    host                 text NOT NULL CHECK (length(host) <= 100)
);
CREATE INDEX IF NOT EXISTS request_log_ts ON dispatcher.request_log (ts);
CREATE INDEX IF NOT EXISTS request_log_client_ts ON dispatcher.request_log (client_id, ts);
CREATE UNIQUE INDEX IF NOT EXISTS request_log_once ON dispatcher.request_log (request_id);

-- Written by the recorder: every status change of a model in the router (unloaded, loading, loaded ...), seen every second.
CREATE TABLE IF NOT EXISTS qodo.model_events (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ts          timestamptz NOT NULL,
    model       text NOT NULL CHECK (length(model) <= 200),
    from_status text,
    to_status   text NOT NULL CHECK (length(to_status) <= 50)
);
CREATE INDEX IF NOT EXISTS model_events_ts ON qodo.model_events (ts);
CREATE INDEX IF NOT EXISTS model_events_model_ts ON qodo.model_events (model, ts);

-- Written by the recorder: one row per finished PR-Agent run, with the time split.
--   runner_wait_s  from the start of the run to the start of the job (waiting for a runner)
--   job_total_s    the job from start to end
--   first_model_s / second_model_s   inference time of the first model asked and of the one asked after it failed
--   load_s / unload_s   time the router needed to load and to unload models during the job
--   queue_wait_s   time requests waited in Qodo's queues (without the model loading)
--   other_s        the rest: PR-Agent reading the pull request, parsing, posting
CREATE TABLE IF NOT EXISTS qodo.reviews (
    run_id           bigint PRIMARY KEY,
    repo             text NOT NULL,
    pr_number        integer,
    event            text,
    conclusion       text NOT NULL,
    run_created_at   timestamptz,
    job_started_at   timestamptz,
    job_completed_at timestamptz,
    runner_wait_s    real,
    job_total_s      real,
    first_model      text,
    second_model     text,
    loaded_at_start  text,
    loaded_at_end    text,
    first_model_s    real,
    load_s           real,
    unload_s         real,
    second_model_s   real,
    queue_wait_s     real,
    other_s          real,
    requests         integer NOT NULL DEFAULT 0,
    ambiguous        boolean NOT NULL DEFAULT false,
    details          jsonb,
    recorded_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS reviews_completed ON qodo.reviews (job_completed_at);

ALTER TABLE dispatcher.request_events OWNER TO qodo_owner;
ALTER TABLE dispatcher.request_log OWNER TO qodo_owner;
ALTER TABLE qodo.model_events OWNER TO qodo_owner;
ALTER TABLE qodo.reviews OWNER TO qodo_owner;

GRANT USAGE ON SCHEMA dispatcher TO qodo_dispatcher, qodo_recorder, qodo_read;
GRANT USAGE ON SCHEMA qodo TO qodo_recorder, qodo_read;
-- The dispatcher inserts only (plain ON CONFLICT DO NOTHING, no conflict target).
GRANT INSERT ON dispatcher.request_events, dispatcher.request_log TO qodo_dispatcher;
GRANT SELECT ON dispatcher.request_events, dispatcher.request_log TO qodo_recorder, qodo_read;
GRANT INSERT, SELECT ON qodo.model_events TO qodo_recorder;
GRANT INSERT, SELECT, UPDATE ON qodo.reviews TO qodo_recorder;
GRANT SELECT ON qodo.model_events, qodo.reviews TO qodo_read;

-- Retention: nothing deletes old rows by itself. An admin keeps 180 days with
--   DELETE FROM dispatcher.request_log WHERE ts < now() - interval '180 days';  (same for request_events, qodo.model_events)
-- qodo.reviews is small (one row per run) and is kept.
