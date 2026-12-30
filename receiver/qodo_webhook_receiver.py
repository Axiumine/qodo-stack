#!/usr/bin/env python3
"""Receive the GitHub organisation webhook (events workflow_job and workflow_run) and turn it into Prometheus metrics, and
into rows of qodo.github_runs for the recorder. No GitHub API call and no GitHub token: GitHub sends, this program listens.

Two listeners, so that a tunnel (cloudflared) can expose the first one alone:
- the webhook listener (default 127.0.0.1:9200): POST /webhook and nothing else
- the metrics listener (default 127.0.0.1:9201): GET /metrics (Prometheus text format) and GET /healthz

POST /webhook: the body is checked against X-Hub-Signature-256 (HMAC SHA-256 of the raw body with the webhook secret, constant-time
compare) before anything is read from it. 401 bad or missing signature, 413 body over 1 MiB, 415 content type is not
application/json, 202 an event this program does not use (or a delivery it has already seen), 200 handled. A queued job lives
in memory until it starts or ends, or until QODO_QUEUE_TTL seconds have passed: after a restart the receiver only knows the jobs
it sees from then on, and a lost event can only leave a job in the gauges for that long.

    qodo_github_jobs_queued{label}, qodo_github_jobs_in_progress{label}, qodo_github_oldest_queued_seconds{label}
    qodo_github_job_queue_wait_seconds{label}, qodo_github_job_run_seconds{label}      histograms
    qodo_github_job_results_total{repo,conclusion}
    qodo_github_review_runs_total{repo,conclusion}, qodo_github_review_runs_skipped_total{repo}, qodo_github_last_review_timestamp_seconds{repo}
    qodo_github_webhook_deliveries_total{event,result}, qodo_github_webhook_signature_failures_total

label = the first runner label of the job that is not a default one (pr-agent, gpu, codeql ...), `default` when it has none.
The labels and the repositories are capped (MAX_LABELS, MAX_REPOS): the rest is counted as `other`.

Settings come from the command line or the environment (the command line wins). The secret is read from QODO_WEBHOOK_SECRET or from the
file QODO_WEBHOOK_SECRET_FILE (one secret per line: the first is the current one, more are older ones that are still accepted while the
secret is rotated; SIGHUP reads the file again) and is never logged.

Python 3.9 or newer, standard library only. PostgreSQL (rows for the recorder) is optional and needs the psycopg package.
"""

import argparse
import hashlib
import hmac
import json
import os
import re
import signal
import socket
import socketserver
import sys
import threading
import time
from collections import OrderedDict, deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

MAX_BODY = 1024 * 1024
KNOWN_EVENTS = ("ping", "workflow_job", "workflow_run")
DEFAULT_LABELS = frozenset(("self-hosted", "linux", "windows", "macos", "x64", "x86", "arm", "arm64"))
HOSTED_LABEL = re.compile(r"(ubuntu|windows|macos)-[0-9a-z.\-]+")          # GitHub-hosted runner names are not custom labels
CONCLUSIONS = ("success", "failure", "cancelled", "timed_out", "skipped", "neutral", "action_required", "stale", "startup_failure")
SEEDED_CONCLUSIONS = ("success", "failure", "cancelled", "timed_out")         # exist at 0 from the first sight of a repository
SIGNATURE = re.compile(r"sha256=([0-9a-f]{64})")
DELIVERY_ID = re.compile(r"[0-9A-Za-z\-]{1,64}")
REPO_NAME = re.compile(r"[0-9A-Za-z_.\-]{1,100}/[0-9A-Za-z_.\-]{1,100}")
WAIT_BUCKETS = (1, 2, 5, 10, 30, 60, 120, 300, 600, 1800, 3600, 7200, 21600)
RUN_BUCKETS = (5, 10, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 21600)
MAX_LABELS = 64
MAX_REPOS = 200
MAX_LABEL_LENGTH = 64
MAX_CONNECTIONS = 64
REMEMBER = 5000                     # finished jobs, runs and deliveries remembered, so that a late or repeated event changes nothing

FAMILIES = (
    ("qodo_github_jobs_queued", "gauge", "Jobs waiting for a runner now, by runner label (jobs this receiver saw queued)."),
    ("qodo_github_jobs_in_progress", "gauge", "Jobs running now, by runner label."),
    ("qodo_github_oldest_queued_seconds", "gauge", "Age of the oldest job waiting for a runner, by runner label; 0 when none waits."),
    ("qodo_github_job_queue_wait_seconds", "histogram", "Time from the creation of a job to its start on a runner (jobs that ran), by runner label."),
    ("qodo_github_job_run_seconds", "histogram", "Time a job ran on its runner, by runner label (jobs that ran)."),
    ("qodo_github_job_results_total", "counter", "Finished jobs by repository and result (conclusion)."),
    ("qodo_github_jobs_expired_total", "counter", "Jobs dropped from the gauges because no further event came for QODO_QUEUE_TTL seconds, by state."),
    ("qodo_github_review_runs_total", "counter", "Finished PR-Agent workflow runs by repository and result; skipped runs are not reviews and are counted below."),
    ("qodo_github_review_runs_skipped_total", "counter", "Finished PR-Agent runs that did nothing (conclusion skipped: a comment that is not a command), not counted as reviews."),
    ("qodo_github_last_review_timestamp_seconds", "gauge", "When the latest finished (not skipped) PR-Agent run of the repository ended."),
    ("qodo_github_webhook_deliveries_total", "counter", "Webhook deliveries by event (ping, workflow_job, workflow_run, other, none) and result."),
    ("qodo_github_webhook_signature_failures_total", "counter", "Deliveries refused with 401: signature missing, malformed or wrong."),
    ("qodo_github_last_delivery_timestamp_seconds", "gauge", "Unix time of the last delivery that was accepted (signature good)."),
    ("qodo_github_db_rows_total", "counter", "Rows for qodo.github_runs by result: written, retried (database not reachable), dropped (rejected or buffer full)."),
    ("qodo_github_db_pending", "gauge", "Rows waiting in memory for the database."),
    ("qodo_github_receiver_start_time_seconds", "gauge", "Unix time the receiver started."),
)
HISTOGRAM_BUCKETS = {"qodo_github_job_queue_wait_seconds": WAIT_BUCKETS, "qodo_github_job_run_seconds": RUN_BUCKETS}


def log(message):
    print(message, file=sys.stderr, flush=True)


def clean(text, limit=80):
    """A header or payload value made safe for a log line."""
    return re.sub(r"[^\x20-\x7e]", "?", str(text))[:limit]


def parse_time(text):
    """A GitHub timestamp (2026-12-21T10:00:00Z) as an aware datetime, or None."""
    if not isinstance(text, str) or not text:
        return None
    try:
        value = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def as_int(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def runner_label(labels):
    """The first label of the job that is not a default one (self-hosted, linux, x64, ubuntu-latest ...), else `default`."""
    for label in labels if isinstance(labels, list) else []:
        if isinstance(label, str) and label and label.lower() not in DEFAULT_LABELS and not HOSTED_LABEL.fullmatch(label.lower()):
            return label[:MAX_LABEL_LENGTH]
    return "default"


def valid_signature(secrets, body, header):
    """True when `header` is sha256=<hex> and equals the HMAC SHA-256 of `body` under one of the secrets (constant-time compare)."""
    match = SIGNATURE.fullmatch(header or "")
    if not match or not secrets:
        return False
    good = False
    for secret in secrets:
        expected = hmac.new(secret, body, hashlib.sha256).hexdigest()
        good |= hmac.compare_digest(expected.encode("ascii"), match.group(1).encode("ascii"))
    return good


def escape(value):
    return str(value).replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def labels_text(labels):
    return "{" + ",".join(f'{key}="{escape(value)}"' for key, value in labels) + "}" if labels else ""


def number(value):
    if isinstance(value, float):
        return str(int(value)) if value == int(value) and abs(value) < 1e15 else repr(round(value, 6))
    return str(value)


class State:
    """What the receiver knows: jobs by id, counters, histograms. Every method that changes it takes the lock; `now` is Unix time."""

    def __init__(self, ttl=21600.0, max_labels=MAX_LABELS, max_repos=MAX_REPOS, review_workflow="PR-Agent", review_job="pr-agent / Review",
                 seed_labels=("pr-agent",), sink=None, now=None):
        self.lock = threading.Lock()
        self.ttl = ttl
        self.max_labels, self.max_repos = max_labels, max_repos
        self.review_workflow, self.review_job = review_workflow, review_job
        self.sink = sink                        # called with a dict for qodo.github_runs, must not block
        self.jobs = {}                          # job id -> {"label", "state": queued | in_progress, "anchor": unix time of that state, "created": unix time}
        self.finished_jobs = OrderedDict()      # job ids that ended: a queued or started event that arrives late changes nothing
        self.finished_runs = OrderedDict()      # (run id, attempt) of review runs already counted
        self.deliveries = OrderedDict()
        self.labels, self.repos = set(), set()
        self.counters, self.hists, self.last_review = {}, {}, {}
        self.last_delivery = 0.0
        self.started = time.time() if now is None else now
        self.swept = 0.0
        for label in ("default",) + tuple(seed_labels):
            self.label(label)

    # --- bounded label values (call with the lock held, or before the state is shared)
    def label(self, raw):
        if raw in self.labels:
            return raw
        if len(self.labels) >= self.max_labels:
            raw = "other"
            if raw in self.labels:
                return raw
        self.labels.add(raw)
        for name, buckets in HISTOGRAM_BUCKETS.items():          # the histograms of a label exist at 0 from its first job, so increase() sees the first one
            self.hists[(name, (("label", raw),))] = [[0] * len(buckets), 0.0, 0]
        return raw

    def repo(self, raw):
        if not isinstance(raw, str) or not REPO_NAME.fullmatch(raw):
            return "unknown"
        if raw in self.repos:
            return raw
        if len(self.repos) >= self.max_repos:
            raw = "other"
            if raw in self.repos:
                return raw
        self.repos.add(raw)
        for conclusion in SEEDED_CONCLUSIONS:
            self.touch("qodo_github_job_results_total", repo=raw, conclusion=conclusion)
        return raw

    def touch(self, name, **labels):
        self.counters.setdefault((name, tuple(labels.items())), 0)

    def count(self, name, amount=1, **labels):
        key = (name, tuple(labels.items()))
        self.counters[key] = self.counters.get(key, 0) + amount

    def observe(self, name, value, label):
        entry = self.hists[(name, (("label", label),))]
        for index, edge in enumerate(HISTOGRAM_BUCKETS[name]):
            if value <= edge:
                entry[0][index] += 1
                break
        entry[1] += value
        entry[2] += 1

    @staticmethod
    def conclusion(value):
        return value if value in CONCLUSIONS else ("unknown" if not value else "other")

    @staticmethod
    def remember(table, key, now):
        table[key] = now
        while len(table) > REMEMBER:
            table.popitem(last=False)

    def expire(self, now):
        """Drops the jobs whose last event is older than the TTL (a lost event must not keep a job in the gauges for ever)."""
        if now - self.swept < 1.0:
            return
        self.swept = now
        for job_id in [i for i, job in self.jobs.items() if now - job["anchor"] > self.ttl]:
            self.count("qodo_github_jobs_expired_total", state=self.jobs.pop(job_id)["state"])

    # --- deliveries
    def delivery(self, delivery_id, now):
        """False when this delivery id was handled before (GitHub sends the same id again for a redelivery)."""
        with self.lock:
            if delivery_id and delivery_id in self.deliveries:
                return False
            if delivery_id:
                self.remember(self.deliveries, delivery_id, now)
            return True

    def delivered(self, event, result, now=None):
        with self.lock:
            self.count("qodo_github_webhook_deliveries_total", event=event if event in KNOWN_EVENTS + ("none", "other") else "other", result=result)
            if now is not None:
                self.last_delivery = now

    def signature_failed(self):
        with self.lock:
            self.count("qodo_github_webhook_signature_failures_total")

    # --- events
    def handle(self, event, payload, now):
        """Applies one verified delivery. Returns "accepted" (it changed or confirmed something) or "ignored"."""
        if not isinstance(payload, dict):
            return "ignored"
        if event == "workflow_job":
            return self.workflow_job(payload, now)
        if event == "workflow_run":
            return self.workflow_run(payload, now)
        return "accepted" if event == "ping" else "ignored"

    def workflow_job(self, payload, now):
        job, action = payload.get("workflow_job"), payload.get("action")
        job_id = as_int(job.get("id")) if isinstance(job, dict) else None
        if job_id is None or action not in ("queued", "in_progress", "completed"):
            return "ignored"
        repository = payload.get("repository")
        full_name = repository.get("full_name") if isinstance(repository, dict) else None
        created, started, completed = parse_time(job.get("created_at")), parse_time(job.get("started_at")), parse_time(job.get("completed_at"))
        with self.lock:
            self.expire(now)
            label, repo = self.label(runner_label(job.get("labels"))), self.repo(full_name)
            known = self.jobs.get(job_id)
            if action == "queued":
                anchor = min(created.timestamp() if created else now, now)
                if job_id in self.finished_jobs or known or now - anchor > self.ttl:
                    return "accepted"                                   # late, repeated or too old to be waiting still
                self.jobs[job_id] = {"label": label, "state": "queued", "anchor": anchor, "created": anchor}
                self.review_job_row(job, full_name, created, None, None)          # GitHub fills started_at of a queued job too: not a start
            elif action == "in_progress":
                anchor = min(started.timestamp() if started else now, now)
                if job_id in self.finished_jobs or (known and known["state"] == "in_progress"):
                    return "accepted"
                if now - anchor > self.ttl:
                    self.jobs.pop(job_id, None)
                    return "accepted"
                label = known["label"] if known else label
                self.jobs[job_id] = {"label": label, "state": "in_progress", "anchor": anchor, "created": known["created"] if known else anchor}
                if created and started and started >= created:
                    self.observe("qodo_github_job_queue_wait_seconds", (started - created).total_seconds(), label)
                self.review_job_row(job, full_name, created, started, None)
            else:
                if job_id in self.finished_jobs:
                    return "accepted"
                self.jobs.pop(job_id, None)
                self.remember(self.finished_jobs, job_id, now)
                label = known["label"] if known else label
                ran = job.get("runner_id") is not None or bool(job.get("runner_name"))          # a job cancelled or skipped before it had a runner did not run
                if ran and started and completed and completed >= started:
                    if not (known and known["state"] == "in_progress"):
                        if created and started >= created:
                            self.observe("qodo_github_job_queue_wait_seconds", (started - created).total_seconds(), label)
                    self.observe("qodo_github_job_run_seconds", (completed - started).total_seconds(), label)
                self.count("qodo_github_job_results_total", repo=repo, conclusion=self.conclusion(job.get("conclusion")))
                self.review_job_row(job, full_name, created, started, completed)
        return "accepted"

    def review_job_row(self, job, full_name, created, started, completed):
        """The Review job of the PR-Agent workflow, queued, started or finished (`completed` is None until then): a row for qodo.github_runs
        (called with the lock held)."""
        name = job.get("name") if isinstance(job.get("name"), str) else ""
        workflow = job.get("workflow_name")
        run_id = as_int(job.get("run_id"))
        if (self.sink is None or run_id is None or not name.startswith(self.review_job) or not isinstance(full_name, str) or not REPO_NAME.fullmatch(full_name)
                or (isinstance(workflow, str) and workflow != self.review_workflow)):
            return
        self.sink({"run_id": run_id, "run_attempt": as_int(job.get("run_attempt")) or 1, "repo": full_name, "workflow_name": self.review_workflow,
                   "event": None, "pr_number": None, "head_sha": clean(job.get("head_sha") or "", 64) or None, "conclusion": None,
                   "run_created_at": None, "run_started_at": None, "run_completed_at": None,
                   "job_id": as_int(job.get("id")), "job_name": clean(name, 200), "job_conclusion": self.conclusion(job.get("conclusion")) if completed else None,
                   "job_created_at": created, "job_started_at": started, "job_completed_at": completed,
                   "runner_name": clean(job.get("runner_name") or "", 100) or None})

    def workflow_run(self, payload, now):
        run, action = payload.get("workflow_run"), payload.get("action")
        run_id = as_int(run.get("id")) if isinstance(run, dict) else None
        if run_id is None or run.get("name") != self.review_workflow or action not in ("requested", "in_progress", "completed"):
            return "ignored"
        repository = payload.get("repository")
        full_name = repository.get("full_name") if isinstance(repository, dict) else None
        attempt = as_int(run.get("run_attempt")) or 1
        with self.lock:
            self.expire(now)
            repo = self.repo(full_name)
            for conclusion in SEEDED_CONCLUSIONS:                # the repository's counters exist at 0 before its first finished run
                self.touch("qodo_github_review_runs_total", repo=repo, conclusion=conclusion)
            self.touch("qodo_github_review_runs_skipped_total", repo=repo)
            if (run_id, attempt) in self.finished_runs:
                return "accepted"
            if action != "completed":
                self.run_row(run, run_id, attempt, full_name, None, None)          # the pull request of a review that is still waiting
                return "accepted"
            self.remember(self.finished_runs, (run_id, attempt), now)
            conclusion = self.conclusion(run.get("conclusion"))
            ended = parse_time(run.get("updated_at"))
            if conclusion == "skipped":
                self.count("qodo_github_review_runs_skipped_total", repo=repo)
            else:
                self.count("qodo_github_review_runs_total", repo=repo, conclusion=conclusion)
                self.last_review[repo] = max(self.last_review.get(repo, 0.0), min(ended.timestamp() if ended else now, now))
            self.run_row(run, run_id, attempt, full_name, conclusion, ended)
        return "accepted"

    def run_row(self, run, run_id, attempt, full_name, conclusion, ended):
        """A run of the PR-Agent workflow (`conclusion` is None until it ends): a row for qodo.github_runs (called with the lock held)."""
        if self.sink is None or not isinstance(full_name, str) or not REPO_NAME.fullmatch(full_name):
            return
        pulls = run.get("pull_requests")
        number_of = as_int(pulls[0].get("number")) if isinstance(pulls, list) and pulls and isinstance(pulls[0], dict) else None
        self.sink({"run_id": run_id, "run_attempt": attempt, "repo": full_name, "workflow_name": self.review_workflow,
                   "event": clean(run.get("event") or "", 50) or None, "pr_number": number_of, "head_sha": clean(run.get("head_sha") or "", 64) or None,
                   "conclusion": conclusion, "run_created_at": parse_time(run.get("created_at")), "run_started_at": parse_time(run.get("run_started_at")),
                   "run_completed_at": ended, "job_id": None, "job_name": None, "job_conclusion": None, "job_created_at": None,
                   "job_started_at": None, "job_completed_at": None, "runner_name": None})

    # --- the text of /metrics
    def render(self, now, extra_counters=(), pending=0):
        with self.lock:
            self.expire(now)
            queued, running, oldest = {}, {}, {}
            for job in self.jobs.values():
                if job["state"] == "queued":
                    queued[job["label"]] = queued.get(job["label"], 0) + 1
                    oldest[job["label"]] = max(oldest.get(job["label"], 0.0), now - job["created"])
                else:
                    running[job["label"]] = running.get(job["label"], 0) + 1
            gauges = {
                "qodo_github_jobs_queued": [((("label", l),), queued.get(l, 0)) for l in sorted(self.labels)],
                "qodo_github_jobs_in_progress": [((("label", l),), running.get(l, 0)) for l in sorted(self.labels)],
                "qodo_github_oldest_queued_seconds": [((("label", l),), round(oldest.get(l, 0.0), 1)) for l in sorted(self.labels)],
                "qodo_github_last_review_timestamp_seconds": [((("repo", r),), v) for r, v in sorted(self.last_review.items())],
                "qodo_github_last_delivery_timestamp_seconds": [((), round(self.last_delivery))] if self.last_delivery else [],
                "qodo_github_db_pending": [((), pending)],
                "qodo_github_receiver_start_time_seconds": [((), round(self.started))],
            }
            counters = dict(self.counters)
            for key, value in extra_counters:
                counters[key] = value
            hists = {key: (list(entry[0]), entry[1], entry[2]) for key, entry in self.hists.items()}
        out = []
        for name, kind, help_text in FAMILIES:
            if kind == "gauge":
                series = gauges.get(name, [])
            elif kind == "counter":
                series = sorted((key[1], value) for key, value in counters.items() if key[0] == name)
            else:
                series = sorted((key[1], entry) for key, entry in hists.items() if key[0] == name)
            if not series:
                continue
            out.append(f"# HELP {name} {help_text}")
            out.append(f"# TYPE {name} {kind}")
            for labels, value in series:
                if kind != "histogram":
                    out.append(f"{name}{labels_text(labels)} {number(value)}")
                    continue
                counts, total, count = value
                running_total = 0
                for edge, bucket in zip(HISTOGRAM_BUCKETS[name], counts):
                    running_total += bucket
                    out.append(f"{name}_bucket{labels_text(labels + (('le', number(float(edge))),))} {running_total}")
                out.append(f"{name}_bucket{labels_text(labels + (('le', '+Inf'),))} {count}")
                out.append(f"{name}_sum{labels_text(labels)} {number(total)}")
                out.append(f"{name}_count{labels_text(labels)} {count}")
        return "\n".join(out) + "\n"


UPSERT = """INSERT INTO qodo.github_runs (run_id, run_attempt, repo, workflow_name, event, pr_number, head_sha, conclusion, run_created_at, run_started_at,
 run_completed_at, job_id, job_name, job_conclusion, job_created_at, job_started_at, job_completed_at, runner_name)
 VALUES (%(run_id)s, %(run_attempt)s, %(repo)s, %(workflow_name)s, %(event)s, %(pr_number)s, %(head_sha)s, %(conclusion)s, %(run_created_at)s,
 %(run_started_at)s, %(run_completed_at)s, %(job_id)s, %(job_name)s, %(job_conclusion)s, %(job_created_at)s, %(job_started_at)s, %(job_completed_at)s,
 %(runner_name)s)
 ON CONFLICT (run_id, run_attempt) DO UPDATE SET repo = EXCLUDED.repo,
 workflow_name = COALESCE(EXCLUDED.workflow_name, qodo.github_runs.workflow_name), event = COALESCE(EXCLUDED.event, qodo.github_runs.event),
 pr_number = COALESCE(EXCLUDED.pr_number, qodo.github_runs.pr_number), head_sha = COALESCE(EXCLUDED.head_sha, qodo.github_runs.head_sha),
 conclusion = COALESCE(EXCLUDED.conclusion, qodo.github_runs.conclusion), run_created_at = COALESCE(EXCLUDED.run_created_at, qodo.github_runs.run_created_at),
 run_started_at = COALESCE(EXCLUDED.run_started_at, qodo.github_runs.run_started_at), run_completed_at = COALESCE(EXCLUDED.run_completed_at, qodo.github_runs.run_completed_at),
 job_id = COALESCE(EXCLUDED.job_id, qodo.github_runs.job_id), job_name = COALESCE(EXCLUDED.job_name, qodo.github_runs.job_name),
 job_conclusion = COALESCE(EXCLUDED.job_conclusion, qodo.github_runs.job_conclusion), job_created_at = COALESCE(EXCLUDED.job_created_at, qodo.github_runs.job_created_at),
 job_started_at = COALESCE(EXCLUDED.job_started_at, qodo.github_runs.job_started_at), job_completed_at = COALESCE(EXCLUDED.job_completed_at, qodo.github_runs.job_completed_at),
 runner_name = COALESCE(EXCLUDED.runner_name, qodo.github_runs.runner_name), updated_at = now()"""


class Store:
    """Writes the rows for qodo.github_runs from its own thread, so that a slow or absent database never delays a webhook answer.
    Rows wait in memory (at most `limit`, the oldest are dropped first); a database that is not reachable is tried again with a growing pause."""

    def __init__(self, connect, limit=5000, pause=(2.0, 60.0)):
        self.connect, self.limit, self.pause = connect, limit, pause
        self.rows = deque()
        self.written = self.retried = self.dropped = 0
        self.wake = threading.Condition()
        self.closing = False
        self.thread = threading.Thread(target=self.run, name="qodo-store", daemon=True)

    def start(self):
        self.thread.start()

    def put(self, row):
        with self.wake:
            if len(self.rows) >= self.limit:
                self.rows.popleft()
                self.dropped += 1
            self.rows.append(row)
            self.wake.notify()

    def pending(self):
        with self.wake:
            return len(self.rows)

    def counters(self):
        with self.wake:
            return [(("qodo_github_db_rows_total", (("result", "written"),)), self.written), (("qodo_github_db_rows_total", (("result", "retried"),)), self.retried),
                    (("qodo_github_db_rows_total", (("result", "dropped"),)), self.dropped)]

    def close(self, wait=5.0):
        with self.wake:
            self.closing = True
            self.wake.notify_all()
        self.thread.join(wait)

    def run(self):
        conn, delay = None, 0.0
        while True:
            with self.wake:
                while not self.rows and not self.closing:
                    self.wake.wait(1.0)
                if not self.rows:
                    break
                row = self.rows[0]
            try:
                if conn is None:
                    conn = self.connect()
                with conn.cursor() as cursor:
                    cursor.execute(UPSERT, row)
                conn.commit()
            except Exception as error:  # noqa: BLE001 - whatever the driver raises, the row is kept or dropped, never lost silently
                state = str(getattr(error, "sqlstate", "") or "")
                try:
                    if conn is not None:
                        conn.rollback()
                except Exception:  # noqa: BLE001
                    conn = None
                if state[:2] in ("22", "23", "42"):                    # data, constraint or privilege errors: this row will never be accepted
                    with self.wake:
                        if self.rows and self.rows[0] is row:
                            self.rows.popleft()
                        self.dropped += 1
                    log(f"row dropped: {type(error).__name__} {state}")
                    continue
                conn = None
                with self.wake:
                    self.retried += 1
                    if self.closing:
                        break
                delay = min(self.pause[1], max(self.pause[0], delay * 2))
                what = "the psycopg package is not installed" if isinstance(error, ModuleNotFoundError) else type(error).__name__
                log(f"database not reachable ({what}), next try in {delay:.0f}s")
                with self.wake:
                    self.wake.wait(delay)
                continue
            delay = 0.0
            with self.wake:
                if self.rows and self.rows[0] is row:
                    self.rows.popleft()
                self.written += 1
        if conn is not None:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass


def pg_connector(host, port, database, user, password_file, sslmode, sslrootcert):
    def connect():
        import psycopg                                               # only when the database is used: the receiver itself needs no package
        with open(password_file) as handle:
            password = handle.readline().strip()
        # No home to read under ProtectHome: libpq must not look for a client certificate there (it gives up the connection).
        return psycopg.connect(host=host, port=port, dbname=database, user=user, password=password, sslmode=sslmode,
                               sslcert=os.environ.get("PGSSLCERT", "/nonexistent/client.crt"), sslkey=os.environ.get("PGSSLKEY", "/nonexistent/client.key"),
                               sslrootcert=sslrootcert or None, connect_timeout=5, autocommit=False)
    return connect


class Receiver:
    """The settings of the webhook listener and the answer to each request."""

    def __init__(self, state, secrets, store=None, max_body=MAX_BODY, clock=time.time):
        self.state, self.secrets, self.store, self.max_body, self.clock = state, secrets, store, max_body, clock

    def answer(self, handler):
        """Returns (status, body dict) for a POST request whose headers are in `handler.headers`; reads the body from `handler.rfile`."""
        headers = handler.headers
        event = headers.get("X-GitHub-Event", "").strip()
        label = event if event in KNOWN_EVENTS else ("other" if event else "none")
        if headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
            self.state.delivered(label, "bad_content_type")
            return 415, {"error": "content type must be application/json"}
        if headers.get("Transfer-Encoding"):
            self.state.delivered(label, "bad_request")
            return 411, {"error": "Content-Length is required"}
        length = headers.get("Content-Length")
        if length is None:
            self.state.delivered(label, "bad_request")
            return 411, {"error": "Content-Length is required"}
        if not length.isdigit():
            self.state.delivered(label, "bad_request")
            return 400, {"error": "bad Content-Length"}
        if int(length) > self.max_body:
            self.state.delivered(label, "too_large")
            return 413, {"error": "body too large"}
        body = handler.rfile.read(int(length))
        if len(body) != int(length):
            self.state.delivered(label, "bad_request")
            return 400, {"error": "short body"}
        if not valid_signature(self.secrets(), body, headers.get("X-Hub-Signature-256")):
            self.state.signature_failed()
            self.state.delivered(label, "bad_signature")
            return 401, {"error": "bad signature"}
        now = self.clock()
        delivery = headers.get("X-GitHub-Delivery", "").strip()
        if event not in KNOWN_EVENTS:
            self.state.delivered(label, "ignored", now)
            return 202, {"result": "ignored"}
        try:
            payload = json.loads(body.decode("utf-8"))
        except (ValueError, RecursionError):
            self.state.delivered(label, "bad_request")
            return 400, {"error": "body is not JSON"}
        if not self.state.delivery(delivery if DELIVERY_ID.fullmatch(delivery) else "", now):
            self.state.delivered(label, "duplicate", now)
            return 202, {"result": "duplicate"}
        try:
            result = self.state.handle(event, payload, now)
        except Exception as error:  # noqa: BLE001 - one odd payload must not take the listener down; GitHub shows the 500 and can redeliver
            log(f"event not handled: {type(error).__name__}")
            self.state.delivered(label, "error", now)
            return 500, {"error": "internal error"}
        self.state.delivered(label, result, now)
        if event == "ping":
            return 200, {"result": "pong"}
        return (200, {"result": "accepted"}) if result == "accepted" else (202, {"result": "ignored"})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64

    def __init__(self, address, handler, ipv6=False, limit=MAX_CONNECTIONS):
        self.address_family = socket.AF_INET6 if ipv6 else socket.AF_INET
        self.slots = threading.BoundedSemaphore(limit)
        super().__init__(address, handler)

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)                    # HTTPServer.server_bind asks DNS for the host name, which can hang in a container
        self.server_name, self.server_port = self.server_address[0], self.server_address[1]

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):                 # too many open connections: refuse at once instead of holding a thread
            try:
                request.sendall(b"HTTP/1.0 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            except OSError:
                pass
            self.shutdown_request(request)
            return
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


class Handler(BaseHTTPRequestHandler):
    server_version = "qodo-webhook"
    sys_version = ""
    timeout = 15                                                    # a client that stops sending frees its thread after this many seconds

    def log_message(self, *args):
        pass                                                        # the standard access line shows the client and the path: WebhookHandler logs its own

    def reply(self, status, body=None, text=None, kind="application/json"):
        data = (text if text is not None else json.dumps(body, separators=(",", ":")) + "\n").encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def route(self):
        return urlsplit(self.path).path


class WebhookHandler(Handler):
    def do_POST(self):
        if self.route() != "/webhook":
            return self.reply(404, {"error": "not found"})
        status, body = self.server.receiver.answer(self)
        log(f"POST /webhook {status} event={clean(self.headers.get('X-GitHub-Event', ''), 40)} delivery={clean(self.headers.get('X-GitHub-Delivery', ''), 40)}")
        self.reply(status, body)

    def do_GET(self):
        self.reply(405 if self.route() == "/webhook" else 404, {"error": "POST /webhook only"})

    do_HEAD = do_PUT = do_DELETE = do_PATCH = do_GET


class MetricsHandler(Handler):
    def do_GET(self):
        path = self.route()
        app = self.server.app
        if path == "/metrics":
            self.reply(200, text=app.metrics(), kind="text/plain; version=0.0.4; charset=utf-8")
        elif path == "/healthz":
            self.reply(200, text="ok\n", kind="text/plain; charset=utf-8")
        else:
            self.reply(404, {"error": "not found"})

    do_HEAD = do_GET

    def do_POST(self):
        self.reply(405, {"error": "GET only"})

    do_PUT = do_DELETE = do_PATCH = do_POST


class App:
    def __init__(self, state, store=None, clock=time.time):
        self.state, self.store, self.clock = state, store, clock

    def metrics(self):
        if self.store is None:
            return self.state.render(self.clock())
        return self.state.render(self.clock(), self.store.counters(), self.store.pending())


def read_secrets(env, path):
    """The webhook secrets as bytes, newest first: from the file (one per line) or from the environment."""
    if path:
        with open(path, "rb") as handle:
            found = [line.strip() for line in handle.read().splitlines() if line.strip()]
    else:
        found = [env.encode("utf-8")] if env else []
    return found


def serve(args):
    env = os.environ
    secrets_box = {"value": []}

    def load():
        secrets_box["value"] = read_secrets(env.get("QODO_WEBHOOK_SECRET", ""), args.secret_file)
        if not secrets_box["value"]:
            raise ValueError("no webhook secret: set QODO_WEBHOOK_SECRET or QODO_WEBHOOK_SECRET_FILE")
        if any(len(secret) < 16 for secret in secrets_box["value"]):
            log("warning: a webhook secret is shorter than 16 bytes; use a random one (openssl rand -hex 32)")

    try:
        load()
    except (OSError, ValueError) as error:
        log(f"cannot start: {error if isinstance(error, ValueError) else type(error).__name__ + ' reading the secret file'}")
        return 2
    store = None
    if args.pg_host and args.pg_password_file:
        store = Store(pg_connector(args.pg_host, args.pg_port, args.pg_db, args.pg_user, args.pg_password_file, args.pg_sslmode, args.pg_sslrootcert))
        store.start()
    else:
        log("no database settings: metrics only, nothing is written to qodo.github_runs")
    state = State(ttl=args.queue_ttl, max_labels=args.max_labels, max_repos=args.max_repos, review_workflow=args.review_workflow,
                  review_job=args.review_job, seed_labels=args.seed_label, sink=store.put if store else None)
    receiver = Receiver(state, lambda: secrets_box["value"])
    app = App(state, store)
    try:
        webhook = Server((args.webhook_host, args.webhook_port), WebhookHandler, ipv6=":" in args.webhook_host)
        metrics = Server((args.metrics_host, args.metrics_port), MetricsHandler, ipv6=":" in args.metrics_host)
    except OSError as error:
        log(f"cannot listen: {error.strerror or type(error).__name__}")
        return 2
    webhook.receiver, metrics.app = receiver, app
    stop = threading.Event()

    def reload(*_):
        try:
            load()
            log("webhook secret read again")
        except (OSError, ValueError):
            log("webhook secret not read again, the old one stays")

    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    if hasattr(signal, "SIGHUP"):
        signal.signal(signal.SIGHUP, reload)
    for server in (webhook, metrics):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    log(f"webhook on {args.webhook_host}:{webhook.server_address[1]}, metrics on {args.metrics_host}:{metrics.server_address[1]}")
    while not stop.wait(1.0):
        pass
    webhook.shutdown()
    metrics.shutdown()
    if store:
        store.close()
    return 0


def healthcheck(args):
    import urllib.request
    host = "127.0.0.1" if args.metrics_host in ("0.0.0.0", "") else args.metrics_host
    host = f"[{host}]" if ":" in host else host
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://{host}:{args.metrics_port}/healthz", timeout=3) as response:
            return 0 if response.status == 200 else 1
    except Exception:  # noqa: BLE001
        return 1


def positive(text):
    value = float(text)
    if value <= 0:
        raise argparse.ArgumentTypeError("must be above 0")
    return value


def port(text):
    value = int(text)
    if not 0 <= value <= 65535:
        raise argparse.ArgumentTypeError("not a port number")
    return value


def parser():
    env = os.environ.get
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0], epilog="Every option can also be set in the environment: QODO_WEBHOOK_HOST, QODO_WEBHOOK_PORT, "
                                "QODO_METRICS_HOST, QODO_METRICS_PORT, QODO_QUEUE_TTL, QODO_MAX_LABELS, QODO_MAX_REPOS, QODO_REVIEW_WORKFLOW, QODO_REVIEW_JOB, "
                                "QODO_SEED_LABELS, QODO_PG_HOST, QODO_PG_PORT, QODO_PG_DB, QODO_PG_USER, QODO_PG_PASSWORD_FILE, QODO_PG_SSLMODE, QODO_PG_SSLROOTCERT.")
    p.add_argument("--webhook-host", default=env("QODO_WEBHOOK_HOST", "127.0.0.1"))
    p.add_argument("--webhook-port", type=port, default=env("QODO_WEBHOOK_PORT", "9200"))
    p.add_argument("--metrics-host", default=env("QODO_METRICS_HOST", "127.0.0.1"))
    p.add_argument("--metrics-port", type=port, default=env("QODO_METRICS_PORT", "9201"))
    p.add_argument("--secret-file", default=env("QODO_WEBHOOK_SECRET_FILE", ""))
    p.add_argument("--queue-ttl", type=positive, default=env("QODO_QUEUE_TTL", "21600"), help="seconds a job stays in the gauges without a new event")
    p.add_argument("--max-labels", type=int, default=int(env("QODO_MAX_LABELS", MAX_LABELS)))
    p.add_argument("--max-repos", type=int, default=int(env("QODO_MAX_REPOS", MAX_REPOS)))
    p.add_argument("--review-workflow", default=env("QODO_REVIEW_WORKFLOW", "PR-Agent"))
    p.add_argument("--review-job", default=env("QODO_REVIEW_JOB", "pr-agent / Review"), help="start of the name of the review job")
    p.add_argument("--seed-label", action="extend", nargs="+", default=env("QODO_SEED_LABELS", "pr-agent").split(),
                   help="runner labels whose series exist at 0 from the start")
    p.add_argument("--pg-host", default=env("QODO_PG_HOST", ""))
    p.add_argument("--pg-port", type=int, default=int(env("QODO_PG_PORT", 5432)))
    p.add_argument("--pg-db", default=env("QODO_PG_DB", "qodo"))
    p.add_argument("--pg-user", default=env("QODO_PG_USER", "qodo_receiver"))
    p.add_argument("--pg-password-file", default=env("QODO_PG_PASSWORD_FILE", ""))
    p.add_argument("--pg-sslmode", default=env("QODO_PG_SSLMODE", "verify-ca"))
    p.add_argument("--pg-sslrootcert", default=env("QODO_PG_SSLROOTCERT", ""))
    p.add_argument("--healthcheck", action="store_true", help="ask the metrics listener of a running receiver and exit 0 when it answers (for container health checks)")
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    if args.healthcheck:
        return healthcheck(args)
    return serve(args)


if __name__ == "__main__":
    sys.exit(main())
