#!/usr/bin/env python3
"""Record what Qodo does, in PostgreSQL: which model the router has loaded and when, and one row per PR-Agent run.

Two jobs, which may run in one process or on two hosts (--jobs):
- events, every second: read GET /models of the model routers (--router-url, one per engine) and write a row to qodo.model_events whenever
  a model changes status (unloaded, loading, loaded ...). Only GET /models is used: a request that names a model would load it. It needs
  the routers, which listen on the model host's loopback, so it runs there.
- reviews, every minute: for each finished PR-Agent run in qodo.github_runs (written by the webhook receiver,
  receiver/qodo_webhook_receiver.py) build a row in qodo.reviews from the job's time window, the requests of the same repository in
  dispatcher.request_log (client ci:<owner>/<repo>, written by Qodo's dispatcher) and the model events: wait for a runner, first model,
  load, unload, second model, queue wait, the rest, which model was loaded at the start and at the end. It needs only the database:
  no GitHub API call and no token, and it runs on the monitoring host next to the receiver.

Needs the PostgreSQL driver psycopg (3.1 or newer; the "binary" extra has wheels for glibc and musl). Passwords are read from files and never printed.
"""

import argparse
import json
import os
import signal
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

import psycopg

SETTLE_S = 120          # a run is recorded this long after it ended, so that late (spooled) request rows are in
RECHECK_DAYS = 1        # a review recorded without requests is checked again for this long
LOOKBACK_DAYS = 7       # runs older than this are not looked at (a run is recorded within minutes; the rest is for a database that was down)
MAX_OPEN = timedelta(hours=6)          # the longest a job without a reported end counts as running


def parse_time(value):
    """A GitHub timestamp (2026-12-18T12:00:00Z) or a datetime, as an aware datetime."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def read_models(router_url, key, prefix, timeout=3.0):
    request = urllib.request.Request(router_url.rstrip("/") + "/models")
    if key:
        request.add_header("Authorization", "Bearer " + key)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=timeout) as response:
        data = json.loads(response.read(2 * 1024 * 1024).decode("utf-8"))["data"]
    return {m["id"]: str(m["status"]["value"]) for m in data if m["id"].startswith(prefix)}


def read_routers(router_urls, key, prefix):
    """({model: status} of every router that answered, [(url, error name)] of those that did not). A model two routers list counts with
    the status in which it is not unloaded."""
    current, failed = {}, []
    for url in router_urls:
        try:
            for model, status in read_models(url, key, prefix).items():
                if current.get(model, "unloaded") == "unloaded":
                    current[model] = status
        except Exception as error:  # noqa: BLE001 - one router that is down must not hide the others
            failed.append((url, type(error).__name__))
    return current, failed


def status_changes(previous, current, now):
    """Rows (ts, model, from_status, to_status) for every model whose status differs from the previous reading."""
    return [(now, model, previous.get(model), status) for model, status in sorted(current.items()) if previous.get(model) != status]


def loaded_model(events, at):
    """The model loaded at time `at`, from model events ordered by time (None when no model was loaded)."""
    state = {}
    for ts, model, _, to_status in events:
        if ts > at:
            break
        state[model] = to_status
    loaded = sorted(m for m, s in state.items() if s == "loaded")
    return ", ".join(loaded) if loaded else None


def overlap(begin, finish, start, end):
    return max(0.0, (min(finish, end) - max(begin, start)).total_seconds())


def phase_seconds(events, status, start, end):
    """Seconds, per model, spent in `status` inside [start, end], from model events ordered by time."""
    opened, total = {}, {}
    for ts, model, _, to_status in sorted(events, key=lambda e: e[0]):
        if model in opened and to_status != status:
            total[model] = total.get(model, 0.0) + overlap(opened.pop(model), ts, start, end)
        if to_status == status and model not in opened:
            opened[model] = ts
    for model, began in opened.items():
        total[model] = total.get(model, 0.0) + overlap(began, end, start, end)
    return {model: round(seconds, 2) for model, seconds in total.items() if seconds > 0}


def build_review(run, job, requests, events, ambiguous):
    """One qodo.reviews row. `requests`: dicts with model, outcome, enqueued_at, ts, waited_ms, ran_ms, prompt/completion tokens.
    `events`: model events as (ts, model, from_status, to_status), ordered, including the last ones before the job started.
    A request that made the router load its model includes that load in its time at the model: the load is taken out of the
    inference time of that model and shown as load time."""
    created, started, completed = parse_time(run["created_at"]), parse_time(job["started_at"]), parse_time(job["completed_at"])
    requests = sorted(requests, key=lambda r: r["enqueued_at"])
    loads = phase_seconds(events, "loading", started, completed)
    unloads = phase_seconds(events, "unloading", started, completed)
    first = requests[0]["model"] if requests else None
    second = next((r["model"] for r in requests if r["model"] != first), None)
    ran, waited = {}, 0.0
    for request in requests:
        ran[request["model"]] = ran.get(request["model"], 0.0) + (request["ran_ms"] or 0) / 1000.0
        waited += (request["waited_ms"] or 0) / 1000.0
    inference = {model: max(0.0, seconds - loads.get(model, 0.0)) for model, seconds in ran.items()}
    first_s = inference.get(first, 0.0)
    second_s = sum(seconds for model, seconds in inference.items() if model != first)
    job_s = (completed - started).total_seconds()
    other = max(0.0, job_s - first_s - second_s - sum(loads.values()) - sum(unloads.values()) - waited)
    pulls = run.get("pull_requests") or []
    return {
        "run_id": run["id"], "repo": run.get("repo") or run.get("repository", {}).get("full_name"),
        "pr_number": pulls[0]["number"] if pulls else None, "event": run.get("event"), "conclusion": run.get("conclusion") or "unknown",
        "run_created_at": created, "job_started_at": started, "job_completed_at": completed,
        "runner_wait_s": round(max(0.0, (started - created).total_seconds()), 1), "job_total_s": round(job_s, 1),
        "first_model": first, "second_model": second,
        "loaded_at_start": loaded_model(events, started), "loaded_at_end": loaded_model(events, completed),
        "first_model_s": round(first_s, 1), "load_s": round(sum(loads.values()), 1), "unload_s": round(sum(unloads.values()), 1),
        "second_model_s": round(second_s, 1), "queue_wait_s": round(waited, 1), "other_s": round(other, 1),
        "requests": len(requests), "ambiguous": bool(ambiguous),
        "details": {"requests": [{"model": r["model"], "outcome": r["outcome"], "waited_s": round((r["waited_ms"] or 0) / 1000.0, 1),
                                  "ran_s": round((r["ran_ms"] or 0) / 1000.0, 1), "prompt_tokens": r.get("prompt_tokens"),
                                  "completion_tokens": r.get("completion_tokens")} for r in requests],
                    "loads_s": loads, "unloads_s": unloads},
    }


INSERT_REVIEW = """INSERT INTO qodo.reviews (run_id, repo, pr_number, event, conclusion, run_created_at, job_started_at, job_completed_at,
 runner_wait_s, job_total_s, first_model, second_model, loaded_at_start, loaded_at_end, first_model_s, load_s, unload_s,
 second_model_s, queue_wait_s, other_s, requests, ambiguous, details)
 VALUES (%(run_id)s, %(repo)s, %(pr_number)s, %(event)s, %(conclusion)s, %(run_created_at)s, %(job_started_at)s, %(job_completed_at)s,
 %(runner_wait_s)s, %(job_total_s)s, %(first_model)s, %(second_model)s, %(loaded_at_start)s, %(loaded_at_end)s, %(first_model_s)s,
 %(load_s)s, %(unload_s)s, %(second_model_s)s, %(queue_wait_s)s, %(other_s)s, %(requests)s, %(ambiguous)s, %(details)s)
 ON CONFLICT (run_id) DO UPDATE SET repo = EXCLUDED.repo, pr_number = EXCLUDED.pr_number, event = EXCLUDED.event, conclusion = EXCLUDED.conclusion,
 run_created_at = EXCLUDED.run_created_at, job_started_at = EXCLUDED.job_started_at, job_completed_at = EXCLUDED.job_completed_at,
 runner_wait_s = EXCLUDED.runner_wait_s, job_total_s = EXCLUDED.job_total_s, first_model = EXCLUDED.first_model, second_model = EXCLUDED.second_model,
 loaded_at_start = EXCLUDED.loaded_at_start, loaded_at_end = EXCLUDED.loaded_at_end, first_model_s = EXCLUDED.first_model_s,
 load_s = EXCLUDED.load_s, unload_s = EXCLUDED.unload_s, second_model_s = EXCLUDED.second_model_s, queue_wait_s = EXCLUDED.queue_wait_s,
 other_s = EXCLUDED.other_s, requests = EXCLUDED.requests, ambiguous = EXCLUDED.ambiguous, details = EXCLUDED.details"""


def client_id(repo):
    """The client the dispatcher makes of a repository (request path /r/<owner>/<repo>/...): ci:<owner>/<repo>, cut at 64 characters."""
    return ("ci:" + repo)[:64]


def fetch_requests(conn, repo, start, end):
    """The requests of one repository in the window. Runs of other repositories at the same time make requests of their own."""
    with conn.cursor() as cur:
        cur.execute("""SELECT model, queue, outcome, enqueued_at, ts, waited_ms, ran_ms, prompt_tokens, completion_tokens
                       FROM dispatcher.request_log WHERE client_id = %s AND enqueued_at >= %s AND ts <= %s ORDER BY enqueued_at""",
                    (client_id(repo), start - timedelta(seconds=5), end + timedelta(seconds=30)))
        names = [d.name for d in cur.description]
        return [dict(zip(names, row)) for row in cur.fetchall()]


def fetch_events(conn, start, end):
    """Events inside the window plus the latest event of each model before it (for the state at the start)."""
    with conn.cursor() as cur:
        cur.execute("""SELECT ts, model, from_status, to_status FROM (
                         SELECT DISTINCT ON (model) ts, model, from_status, to_status FROM qodo.model_events WHERE ts < %s ORDER BY model, ts DESC) before
                       UNION ALL
                       SELECT ts, model, from_status, to_status FROM qodo.model_events WHERE ts >= %s AND ts <= %s ORDER BY ts""",
                    (start, start, end))
        return sorted(cur.fetchall(), key=lambda e: e[0])


def fetch_runs(conn, now):
    """The PR-Agent runs of the last days that the webhook receiver wrote to qodo.github_runs, one dict per run and attempt. A run
    that GitHub has not told the receiver about completely has empty columns: the receiver may have been down for one of its events."""
    with conn.cursor() as cur:
        cur.execute("""SELECT run_id, run_attempt, repo, pr_number, event, workflow_name, coalesce(conclusion, job_conclusion) AS conclusion,
                              run_created_at, job_created_at, job_started_at, job_completed_at, runner_name
                       FROM qodo.github_runs WHERE coalesce(job_completed_at, job_started_at, run_completed_at, run_created_at) > %s
                       ORDER BY run_id, run_attempt""", (now - timedelta(days=LOOKBACK_DAYS),))
        names = [d.name for d in cur.description]
        return [dict(zip(names, row)) for row in cur.fetchall()]


def record_reviews(conn, now):
    """Records the finished runs not recorded yet (or recorded without requests, recently). No call to GitHub: the runs are the
    rows of qodo.github_runs. Each review reads the requests of the repository of its run, and only those."""
    runs = fetch_runs(conn, now)
    with conn.cursor() as cur:
        cur.execute("SELECT run_id, job_completed_at FROM qodo.reviews WHERE requests > 0 OR recorded_at < %s", (now - timedelta(days=RECHECK_DAYS),))
        done = {(row[0], row[1]) for row in cur.fetchall()}
    # A skipped run did nothing: it cannot be mixed up with a review. A job that has not ended is still a window that is open.
    # A job whose end was never reported stays open for MAX_OPEN after its start, not for ever.
    windows = [(parse_time(r["job_started_at"]), parse_time(r["job_completed_at"]) if r["job_completed_at"] else min(now, parse_time(r["job_started_at"]) + MAX_OPEN),
                (r["run_id"], r["run_attempt"]))
               for r in runs if r["conclusion"] != "skipped" and r["job_started_at"]]
    added = 0
    for run in runs:
        if run["conclusion"] == "skipped" or not run["job_started_at"] or not run["job_completed_at"]:
            continue
        start, end = parse_time(run["job_started_at"]), parse_time(run["job_completed_at"])
        if (run["run_id"], run["job_completed_at"]) in done or end > now - timedelta(seconds=SETTLE_S):
            continue
        ambiguous = any(other != (run["run_id"], run["run_attempt"]) and s < end and e > start for s, e, other in windows)
        pulls = [{"number": run["pr_number"]}] if run["pr_number"] else []
        shown = {"id": run["run_id"], "repo": run["repo"], "event": run["event"], "conclusion": run["conclusion"], "pull_requests": pulls,
                 "created_at": run["run_created_at"] or run["job_created_at"] or run["job_started_at"]}
        review = build_review(shown, {"started_at": start, "completed_at": end}, fetch_requests(conn, run["repo"], start, end),
                              fetch_events(conn, start, end), ambiguous)
        review["details"] = json.dumps(review["details"])
        with conn.cursor() as cur:
            cur.execute(INSERT_REVIEW, review)
        conn.commit()
        added += 1
    conn.commit()           # ends the transaction of the reads: the login has idle_in_transaction_session_timeout, which kills a connection left open between two rounds
    return added


def connect(args):
    with open(args.pg_password_file) as handle:
        password = handle.readline().strip()
    # The services run with no home they may read (ProtectHome). Left alone, libpq looks for a client certificate there, gets
    # "Permission denied" and gives up the whole connection. No client certificate is used: the login is a password.
    return psycopg.connect(sslcert=os.environ.get("PGSSLCERT", "/nonexistent/client.crt"), sslkey=os.environ.get("PGSSLKEY", "/nonexistent/client.key"),
                           host=args.pg_host, port=args.pg_port, dbname=args.pg_db, user=args.pg_user, password=password,
                           sslmode=args.pg_sslmode, sslrootcert=args.pg_sslrootcert or None, connect_timeout=5, autocommit=False)


def main(argv=None):
    env = os.environ.get
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--jobs", choices=("all", "events", "reviews"), default="all",
                        help="events: model status changes (needs the router, runs on the model host); reviews: one row per PR-Agent run (needs only the database)")
    parser.add_argument("--router-url", action="append", help="a model router; repeat it for several (default: http://127.0.0.1:8080)")
    parser.add_argument("--router-key-file", default="")
    parser.add_argument("--model-prefix", default="qodo-")
    parser.add_argument("--pg-host", default=env("QODO_PG_HOST", "127.0.0.1"))
    parser.add_argument("--pg-port", type=int, default=int(env("QODO_PG_PORT", "5432")))
    parser.add_argument("--pg-db", default=env("QODO_PG_DB", "qodo"))
    parser.add_argument("--pg-user", default=env("QODO_PG_USER", "qodo_recorder"))
    parser.add_argument("--pg-password-file", default=env("QODO_PG_PASSWORD_FILE", ""))
    parser.add_argument("--pg-sslmode", default=env("QODO_PG_SSLMODE", "verify-ca"))
    parser.add_argument("--pg-sslrootcert", default=env("QODO_PG_SSLROOTCERT", ""))
    parser.add_argument("--poll", type=float, default=1.0, help="seconds between two reads of the router")
    parser.add_argument("--reviews-interval", type=float, default=60.0, help="seconds between two looks for finished runs")
    parser.add_argument("--heartbeat-file", default="", help="touched in every round in which the database answered and nothing failed (for a container health check)")
    parser.add_argument("--once", action="store_true", help="one round of each job, then exit (for tests)")
    args = parser.parse_args(argv)
    if not args.pg_password_file:
        parser.error("--pg-password-file (or QODO_PG_PASSWORD_FILE) is required")
    events_on, reviews_on = args.jobs in ("all", "events"), args.jobs in ("all", "reviews")
    router_urls = args.router_url or ["http://127.0.0.1:8080"]

    def read_file(path):
        try:
            return open(path).readline().strip() if path else ""
        except FileNotFoundError:
            return ""

    conn = None
    previous, pending, last_reviews = {}, [], 0.0
    while True:
        now = datetime.now(timezone.utc)
        worked = True
        try:
            if conn is None or conn.closed:
                conn = connect(args)
                if events_on:
                    with conn.cursor() as cur:
                        cur.execute("SELECT DISTINCT ON (model) model, to_status FROM qodo.model_events ORDER BY model, ts DESC")
                        previous = {m: s for m, s in cur.fetchall()} if not previous else previous
                conn.commit()
        except Exception as error:  # noqa: BLE001 - the router is still watched, rows wait in memory
            print(f"database not reachable: {type(error).__name__}: {str(error).strip()[:300]}", file=sys.stderr)
            conn, worked = None, False
        if events_on:
            try:
                current, failed = read_routers(router_urls, read_file(args.router_key_file), args.model_prefix)
                for url, name in failed:
                    print(f"router {url} not read: {name}", file=sys.stderr)
                    worked = False
                pending += status_changes(previous, current, now)
                previous = {**previous, **current}          # the models of a router that did not answer keep their last status
            except Exception as error:  # noqa: BLE001
                print(f"router not read: {type(error).__name__}", file=sys.stderr)
                worked = False
            if conn is not None and pending:
                try:
                    with conn.cursor() as cur:
                        cur.executemany("INSERT INTO qodo.model_events (ts, model, from_status, to_status) VALUES (%s, %s, %s, %s)", pending)
                    conn.commit()
                    pending = []
                except Exception as error:  # noqa: BLE001
                    print(f"events not written: {type(error).__name__}", file=sys.stderr)
                    conn, worked = None, False
        if reviews_on and conn is not None and time.monotonic() - last_reviews >= args.reviews_interval:
            last_reviews = time.monotonic()
            try:
                record_reviews(conn, now)
            except Exception as error:  # noqa: BLE001
                print(f"reviews not recorded: {type(error).__name__}: {error}", file=sys.stderr)
                worked = False
                try:
                    conn.rollback()
                except Exception:  # noqa: BLE001
                    conn = None
        if worked and args.heartbeat_file:
            try:
                with open(args.heartbeat_file, "a"):
                    os.utime(args.heartbeat_file)
            except OSError as error:
                print(f"heartbeat not written: {type(error).__name__}", file=sys.stderr)
        if args.once:
            if conn is not None and not conn.closed:
                conn.close()
            return
        time.sleep(args.poll if events_on else 5.0)


if __name__ == "__main__":
    # As the first process of a container nothing stops it on SIGTERM unless it asks for it: leave at once, a round is a few statements in a transaction.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    main()
