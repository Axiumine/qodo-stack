#!/usr/bin/env python3
"""Generate dashboards/qodo.json: PR-Agent (Qodo) results, usage and the two models behind it.

dashboards/qodo-grafana-com.json is the same dashboard for grafana.com and for Grafana's Import: the PostgreSQL data source is chosen there.

    python3 build_dashboard.py

Prometheus:
- qodo_github_*   the GitHub organisation webhook: the PR-Agent workflow runs and the jobs of every runner label, queued, running, finished
                    (receiver/qodo_webhook_receiver.py, on the monitoring host; no GitHub API call, no token)
- qodo_dispatcher_*  Qodo's own dispatcher, one queue per model: REVIEW = main model, BACKUP = backup model; also the last request of
                    each repository (client ci:<owner>/<repo>), which is how the table of repositories knows them all
- qodo_dispatcher_second_check_*   the second check: another model tries to disprove each comment of a review (docs/second-check.md)
- qodo_dispatcher_gpu_*   the GPU gate: requests waiting for room, waits, the probe (dispatcher/gpu_gate.py)
- qodo_model_*    which model the router has loaded, and loads and unloads (exporter/qodo_exporter.py)
- DCGM_*          the GPU (DCGM exporter)
PostgreSQL (data source uid qodo-pg, Qodo's own database):
- qodo.reviews        one row per PR-Agent run, with the time split (collector/qodo_recorder.py, from qodo.github_runs, which the receiver writes)
- qodo.model_events   every status change of a model in the router
- dispatcher.request_log   one row per request to a model
The Prometheus data source is a dashboard variable.
"""

import json
from pathlib import Path

PROM = {"type": "prometheus", "uid": "${prometheus}"}
PG = {"type": "grafana-postgresql-datasource", "uid": "qodo-pg"}     # provisioned by db/create-qodo-db.sh
panels = []
position = {"x": 0, "y": 0, "row_height": 0}


def place(width, height):
    if position["x"] + width > 24:
        position["y"] += position["row_height"]
        position["x"] = 0
        position["row_height"] = 0
    grid = {"x": position["x"], "y": position["y"], "w": width, "h": height}
    position["x"] += width
    position["row_height"] = max(position["row_height"], height)
    return grid


def row(title):
    position["y"] += position["row_height"]
    position["x"] = 0
    position["row_height"] = 0
    panels.append({"type": "row", "title": title, "collapsed": False, "panels": [],
                   "gridPos": {"x": 0, "y": position["y"], "w": 24, "h": 1}, "id": len(panels) + 1})
    position["y"] += 1


def add(kind, title, width, height, targets, unit=None, description="", options=None, defaults=None, source=None):
    field = {"defaults": {"noValue": "no data", **(defaults or {})}, "overrides": []}
    if unit:
        field["defaults"]["unit"] = unit
    panels.append({"type": kind, "title": title, "description": description, "datasource": source or PROM,
                   "gridPos": place(width, height), "id": len(panels) + 1, "targets": targets,
                   "fieldConfig": field, "options": options or {}})


def prom(expr, legend="", instant=False, ref="A"):
    return {"refId": ref, "datasource": PROM, "expr": expr, "legendFormat": legend or "__auto",
            "instant": instant, "range": not instant}


def sql(query, fmt="table", ref="A"):
    return {"refId": ref, "datasource": PG, "rawQuery": True, "editorMode": "code", "format": fmt, "rawSql": query}


def pg_stat(title, query, unit=None, description="", decimals=1, no_value=None):
    add("stat", title, 4, 4, [sql(query)], unit, description, {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
        "colorMode": "value", "graphMode": "none"}, {"thresholds": {"mode": "absolute", "steps": [{"color": "blue", "value": None}]},
        "color": {"mode": "thresholds"}, "decimals": decimals, **({"noValue": no_value} if no_value else {})}, source=PG)


def model_names(expr):
    """Adds the label `model` (main or backup) to a series that has the label `queue`."""
    return f'label_replace(label_replace({expr}, "model", "main", "queue", "REVIEW"), "model", "backup", "queue", "BACKUP")'


def percentile(q, histogram, by="queue", selector=""):
    """The q-quantile over the last WINDOW of the single values a histogram observed, from its _sum and _count and not from its buckets, whose
    steps are too wide (or end too low) for the real values. Every 15 s, what the sum grew by over what the count grew by is the value observed
    in those 15 s; two or more in the same 15 s count once, with their average."""
    def grown(suffix):
        counter = f"{histogram}_{suffix}{selector}"
        return f"(sum by ({by}) ({counter}) - sum by ({by}) ({counter} offset 15s))"
    return f"quantile_over_time({q}, ({grown('sum')} / ({grown('count')} > 0))[{WINDOW}:15s])"


def stat(title, expr, unit=None, description="", thresholds=None, mappings=None, width=4, decimals=None):
    steps = thresholds or [{"color": "blue", "value": None}]
    defaults = {"thresholds": {"mode": "absolute", "steps": steps}, "color": {"mode": "thresholds"}}
    if mappings:
        defaults["mappings"] = mappings
    if decimals is not None:
        defaults["decimals"] = decimals
    add("stat", title, width, 4, [prom(expr, instant=True)], unit, description,
        {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}, "colorMode": "value", "graphMode": "none"}, defaults)


def series(title, targets, unit=None, description="", stacked=False, width=8, height=8, points=False, no_value=None):
    custom = {"fillOpacity": 25 if stacked else 8, "showPoints": "always" if points else "never", "spanNulls": False}
    if stacked:
        custom["stacking"] = {"mode": "normal"}
    add("timeseries", title, width, height, targets, unit, description,
        {"legend": {"displayMode": "list", "placement": "bottom"}, "tooltip": {"mode": "multi"}}, {"custom": custom, **({"noValue": no_value} if no_value else {})})


UP = [{"type": "value", "options": {"0": {"text": "DOWN", "color": "red"}, "1": {"text": "up", "color": "green"}}}]
GOOD_BAD = [{"color": "green", "value": None}, {"color": "red", "value": 1}]
RANGE = "$__range"
RATE = "$__rate_interval"
WINDOW = "1h"              # of percentile(): requests come one every few minutes, so $__rate_interval holds one or none
GH = "qodo_github_review_runs_total"
CLIENT = "qodo_dispatcher_client_requests_total"
CHECK = "qodo_dispatcher_second_check_total"
CHECK_COMMENTS = "qodo_dispatcher_second_check_comments_total"
LAST_REQUEST = "qodo_dispatcher_client_last_request_timestamp_seconds"
ORG = " Every repository of the organisation that sends its events to the webhook receiver; nothing before the receiver was set up."
REVIEW_LABEL = 'label="pr-agent"'          # the runner label of the review jobs
# The columns of the table of the latest reviews, (column of qodo.reviews, header): the query and the list of the columns that can be hidden.
REVIEW_COLUMNS = [("job_completed_at", "finished"), ("repo", "repository"), ("pr_number", "PR"), ("conclusion", "result"), ("first_model", "first model"),
                  ("second_model", "second model"), ("loaded_at_start", "loaded at start"), ("loaded_at_end", "loaded at end"),
                  ("runner_wait_s", "runner wait s"), ("job_total_s", "total s"), ("first_model_s", "first model s"), ("load_s", "load s"),
                  ("unload_s", "unload s"), ("second_model_s", "second model s"), ("queue_wait_s", "queue s"), ("other_s", "other s"),
                  ("requests", "requests"), ("ambiguous", "overlaps another run")]
NOTHING_HIDDEN = "(none)"          # a variable always has a value: this one is no column, so nothing is hidden
LINK_REPOSITORY = "link repository"          # a second copy of the repository, never shown: the PR link works when the repository column is hidden


def build():
    panels.clear()
    position.update(x=0, y=0, row_height=0)

    row("Pull requests: results of the PR-Agent runs (GitHub organisation webhook)")
    stat("Reviews", f"sum(increase({GH}[{RANGE}]))", description="Finished PR-Agent runs in the time range; runs that were skipped (a comment that is not a command) are not reviews." + ORG, decimals=0)
    stat("Success rate", f'sum(increase({GH}{{conclusion="success"}}[{RANGE}])) / sum(increase({GH}[{RANGE}]))', "percentunit",
         "Finished runs that ended in success. No data when no run finished in the time range." + ORG, [{"color": "red", "value": None}, {"color": "orange", "value": 0.8}, {"color": "green", "value": 0.95}])
    stat("Failed", f'sum(increase({GH}{{conclusion=~"failure|timed_out"}}[{RANGE}])) or vector(0)', description="Runs that failed or ran out of time. 0 when none did." + ORG,
         thresholds=GOOD_BAD, decimals=0)
    stat("Cancelled", f'sum(increase({GH}{{conclusion="cancelled"}}[{RANGE}])) or vector(0)', description="Runs cancelled by someone or by a newer push. 0 when none was." + ORG, decimals=0)
    stat("Queued jobs", "sum(qodo_github_jobs_queued)",
         description="Jobs waiting for a runner now, in the whole organisation and for every runner label (the webhook receiver counts the jobs it sees queued: after its "
                     "restart it knows only the ones queued since). A long queue means the runners are busy; the pr-agent ones are in the panel Waiting for a runner.",
         thresholds=[{"color": "green", "value": None}, {"color": "orange", "value": 1}, {"color": "red", "value": 5}], decimals=0)
    stat("Average run time", f'sum(increase(qodo_github_job_run_seconds_sum{{{REVIEW_LABEL}}}[{RANGE}])) / sum(increase(qodo_github_job_run_seconds_count{{{REVIEW_LABEL}}}[{RANGE}]))', "s",
         "Of the jobs that ran on a runner with the label pr-agent, without the wait for a runner.")
    series("Finished runs by result", [prom(f"sum by (conclusion) (increase({GH}[{RATE}]))", "{{conclusion}}")], "short",
           "Finished runs by result in each interval; skipped runs are not counted." + ORG, stacked=True, width=12)
    # Bars, and one colour per result: a line of a result that is 0 lies on top of the stack and would paint the others in its colour.
    panels[-1]["fieldConfig"]["defaults"]["custom"].update(drawStyle="bars", fillOpacity=80, lineWidth=0)
    panels[-1]["fieldConfig"]["overrides"] = [
        {"matcher": {"id": "byName", "options": name}, "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": color}}]}
        for name, color in (("success", "green"), ("failure", "red"), ("timed_out", "orange"), ("cancelled", "#808080"))]
    # The repositories come from the dispatcher (every repository that asked a model has its client ci:<owner>/<repo>), not from the webhook:
    # a repository that asked a model is listed even when no run of it was reported. last_over_time keeps a repository that was seen in
    # the time range but has not sent a request since the dispatcher started.
    last = (f'max by (repository) (label_replace(last_over_time({LAST_REQUEST}{{client=~"ci:.+"}}[{RANGE}]), "repository", "$1", "client", "ci:(.*)"))')
    add("table", "Last request of each repository", 12, 8, [{**prom(f"{last} * 1000", instant=True), "format": "table"},
        {**prom(f"time() - {last}", instant=True, ref="B"), "format": "table"}],
        description="One row per repository that asked the model for a review in the time range (the dispatcher's client ci:<owner>/<repo>), newest first. It shows when "
                    "PR-Agent last asked the model, not how the run ended: the results are in the panels on the left and in the table of the latest reviews.",
        options={"showHeader": True, "sortBy": [{"displayName": "age", "desc": False}]}, defaults={"noValue": "no repository asked a model in this time range"})
    panels[-1]["transformations"] = [
        {"id": "joinByField", "options": {"byField": "repository", "mode": "outer"}},
        {"id": "organize", "options": {"excludeByName": {"Time": True, "Time 1": True, "Time 2": True, "__name__": True, "__name__ 1": True,
                                                         "__name__ 2": True, "instance": True, "instance 1": True, "instance 2": True,
                                                         "job": True, "job 1": True, "job 2": True},
                                       "renameByName": {"Value #A": "last request", "Value #B": "age"}}}]
    panels[-1]["fieldConfig"]["overrides"] = [{"matcher": {"id": "byName", "options": "last request"}, "properties": [{"id": "unit", "value": "dateTimeAsLocal"}]},
                                              {"matcher": {"id": "byName", "options": "age"}, "properties": [{"id": "unit", "value": "s"}, {"id": "decimals", "value": 0}]}]
    series("Wait for a runner (label pr-agent)", [
        prom(percentile(0.5, "qodo_github_job_queue_wait_seconds", "label", f"{{{REVIEW_LABEL}}}"), "median"),
        prom(percentile(0.95, "qodo_github_job_queue_wait_seconds", "label", f"{{{REVIEW_LABEL}}}"), "95th percentile", ref="B"),
        prom(f"max(qodo_github_oldest_queued_seconds{{{REVIEW_LABEL}}})", "oldest job waiting now", ref="C")], "s",
        "Time from the creation of a review job to its start on a runner (the webhook's workflow_job events), and the age of the job that has waited longest now. "
        "Median and 95th percentile of the jobs that started in the last hour (jobs that start in the same 15 seconds count as one, with their average); "
        "empty when none did.", width=12)
    series("Jobs waiting and running, by runner label", [
        prom("sum by (label) (qodo_github_jobs_queued)", "{{label}} waiting"),
        prom("sum by (label) (qodo_github_jobs_in_progress)", "{{label}} running", ref="B")], "short",
        "Jobs of the whole organisation by the first custom runner label of the job (pr-agent, gpu, codeql ...; default when it has none).", stacked=True, width=12)

    row("Time per pull request: the whole run, the first model, loading and unloading, the second model")
    when = "$__timeFilter(job_completed_at) AND conclusion <> 'skipped'"      # a skipped run did nothing and is no review (rows recorded before that was known are left out)
    pg_stat("Average run time", f"SELECT avg(job_total_s) AS seconds FROM qodo.reviews WHERE {when}", "s", "The job from start to end, per pull request.")
    stat("Waiting for a runner", f"sum(qodo_github_jobs_queued{{{REVIEW_LABEL}}})",
         description="Review jobs (runner label pr-agent) waiting for a runner now. How long they waited is in the panel Wait for a runner (label pr-agent) and, per review, in "
                     "the table of the latest reviews. 0 when none waits.", thresholds=[{"color": "green", "value": None}, {"color": "orange", "value": 1}, {"color": "red", "value": 3}],
         decimals=0)
    pg_stat("First model", f"SELECT avg(first_model_s) AS seconds FROM qodo.reviews WHERE {when}", "s", "Inference time of the model asked first (the main model), without its loading.")
    pg_stat("Loading and unloading", f"SELECT avg(load_s + unload_s) AS seconds FROM qodo.reviews WHERE {when}", "s", "Time the router needed to load and unload models during the job.")
    pg_stat("Second model", f"SELECT avg(second_model_s) AS seconds FROM qodo.reviews WHERE {when} AND second_model IS NOT NULL", "s", "Inference time of the backup model, over the reviews that needed it. No data while no review has needed it.", no_value="none needed yet")
    pg_stat("Reviews that needed the backup", f"SELECT count(*) AS reviews FROM qodo.reviews WHERE {when} AND second_model IS NOT NULL", None, "Reviews in which the main model failed and PR-Agent asked the backup.", 0)
    add("timeseries", "Where the time goes, per review", 24, 9, [sql(
        'SELECT job_completed_at AS "time", first_model_s AS "first model", load_s AS "loading", unload_s AS "unloading", second_model_s AS "second model", '
        'queue_wait_s AS "queue", other_s AS "PR-Agent itself" '
        f"FROM qodo.reviews WHERE {when} ORDER BY 1", "time_series")], "s",
        "One bar per review, stacked: the run time split into the first model, loading and unloading, the second model, the wait in the queue and the rest (PR-Agent reading the pull request and posting).",
        {"legend": {"displayMode": "list", "placement": "bottom"}, "tooltip": {"mode": "multi"}},
        {"custom": {"drawStyle": "bars", "fillOpacity": 70, "stacking": {"mode": "normal"}, "barAlignment": 0, "lineWidth": 0}}, source=PG)
    pr_link = [
        {"matcher": {"id": "byName", "options": "PR"}, "properties": [{"id": "links", "value": [
            {"title": "Open the pull request on GitHub", "url": f'https://github.com/${{__data.fields["{LINK_REPOSITORY}"]}}/pull/${{__value.raw}}', "targetBlank": True}]}]},
        {"matcher": {"id": "byName", "options": LINK_REPOSITORY}, "properties": [{"id": "custom.hideFrom.viz", "value": True}]}]
    # Not $__timeFilter: this is what waits now. A row older than 6 hours lost its last event (the receiver forgets such a job too).
    add("table", "Queued reviews", 24, 6, [sql(
        'SELECT job_created_at AS "queued at", repo AS "repository", pr_number AS "PR", '
        "CASE WHEN job_started_at IS NULL THEN 'queued' ELSE 'running' END AS \"state\", "
        'extract(epoch FROM coalesce(job_started_at, now()) - job_created_at) AS "wait", extract(epoch FROM now() - job_started_at) AS "running for", '
        f'repo AS "{LINK_REPOSITORY}" FROM qodo.github_runs WHERE job_id IS NOT NULL AND job_completed_at IS NULL AND conclusion IS NULL '
        "AND job_created_at > now() - interval '6 hours' ORDER BY job_created_at")],
        description="Reviews waiting for a runner or running now, the oldest first, whatever the time range. The PR number opens the pull request on GitHub; "
                    "a review started by a comment has none.",
        options={"showHeader": True}, defaults={"noValue": "no review is waiting or running"}, source=PG)
    panels[-1]["fieldConfig"]["overrides"] = pr_link + [
        {"matcher": {"id": "byName", "options": name}, "properties": [{"id": "unit", "value": "s"}, {"id": "decimals", "value": 0}, {"id": "noValue", "value": "-"}]}
        for name in ("wait", "running for")]          # a queued review is not running: not the text of the empty table
    columns = ", ".join(f'{column} AS "{header}"' for column, header in [*REVIEW_COLUMNS, ("repo", LINK_REPOSITORY)])
    add("table", "Latest reviews", 24, 10, [sql(f"SELECT {columns} FROM qodo.reviews WHERE {when} ORDER BY job_completed_at DESC LIMIT 100")],
        description="Loaded at start and at end: the model the router had loaded when the job began and ended. The PR number opens the pull request on GitHub. "
                    "Each column header has a filter; the list Hide columns at the top of the dashboard hides columns.",
        options={"showHeader": True}, defaults={"custom": {"filterable": True}}, source=PG)
    panels[-1]["fieldConfig"]["overrides"] = pr_link
    panels[-1]["transformations"] = [{"id": "filterFieldsByName", "options": {"byVariable": True, "exclude": {"variable": "$hide_columns"}}}]
    add("timeseries", "Time to load a model", 12, 8, [sql(
        'WITH e AS (SELECT ts, model, to_status, lead(ts) OVER (PARTITION BY model ORDER BY ts) AS next_ts FROM qodo.model_events) '
        'SELECT ts AS "time", model, extract(epoch FROM next_ts - ts) AS "seconds" FROM e WHERE to_status = \'loading\' AND next_ts IS NOT NULL AND $__timeFilter(ts) ORDER BY 1',
        "table")], "s", "One point per load: how long the router took from the start of the load until the model answered.",
        {"legend": {"displayMode": "list", "placement": "bottom"}, "tooltip": {"mode": "multi"}},
        {"custom": {"drawStyle": "points", "pointSize": 8, "showPoints": "always"}}, source=PG)
    panels[-1]["transformations"] = [{"id": "prepareTimeSeries", "options": {"format": "multi"}}]
    add("table", "Model events", 12, 8, [sql(
        'SELECT ts AS "time", model, from_status AS "from", to_status AS "to" FROM qodo.model_events WHERE $__timeFilter(ts) ORDER BY ts DESC LIMIT 100')],
        description="Every status change of a model, read from the router every second.", options={"showHeader": True}, source=PG)
    add("stat", "Loaded now", 4, 4, [prom('qodo_model_status{status="loaded"}', "{{model}}", instant=True)], None,
        "The model the router has in the GPU at this moment.", {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}, "colorMode": "value",
        "graphMode": "none", "textMode": "name"}, {"noValue": "nothing loaded", "thresholds": {"mode": "absolute", "steps": [{"color": "green", "value": None}]},
        "color": {"mode": "thresholds"}})

    row("Models: usage and results. Main = model qodo-review (queue REVIEW), backup = model qodo-backup (queue BACKUP). One review is one request, or two when the backup is needed")
    stat("Requests to the main model", f'sum(increase(qodo_dispatcher_requests_served_total{{queue="REVIEW"}}[{RANGE}]))', description="Answered by the main model.", decimals=0)
    stat("Requests to the backup", f'sum(increase(qodo_dispatcher_requests_served_total{{queue="BACKUP"}}[{RANGE}]))', description="Answered by the backup model.", decimals=0)
    stat("Backup share", f'sum(increase(qodo_dispatcher_requests_served_total{{queue="BACKUP"}}[{RANGE}])) / sum(increase(qodo_dispatcher_requests_served_total[{RANGE}]))',
         "percentunit", "Share of the answered requests that needed the backup. Grows when the main model fails.",
         [{"color": "green", "value": None}, {"color": "orange", "value": 0.1}, {"color": "red", "value": 0.3}])
    stat("Failed, main model", f'sum(increase({CLIENT}{{queue="REVIEW",outcome=~"error|dropped|rejected"}}[{RANGE}])) or vector(0)',
         description="Requests the main model did not answer: model error, dropped (deadline, caller gone) or rejected (queue full). 0 when none failed.", thresholds=GOOD_BAD, decimals=0)
    stat("Failed, backup", f'sum(increase({CLIENT}{{queue="BACKUP",outcome=~"error|dropped|rejected"}}[{RANGE}])) or vector(0)',
         description="The same for the backup model. 0 when none failed.", thresholds=GOOD_BAD, decimals=0)
    stat("Prompt tokens served from cache", f"sum(increase(qodo_dispatcher_prompt_cached_tokens_total[{RANGE}])) / (sum(increase(qodo_dispatcher_prompt_cached_tokens_total[{RANGE}])) + sum(increase(qodo_dispatcher_prompt_tokens_total[{RANGE}])))",
         "percentunit", "Share of the prompt that the model did not have to read again.")

    series("Requests by model and result", [prom(f"sum by (model, outcome) ({model_names(f'sum by (queue, outcome) (increase({CLIENT}[{RATE}]))')})", "{{model}} {{outcome}}")], "short", stacked=True)
    series("Tokens by model", [
        prom(f"sum by (model) ({model_names(f'sum by (queue) (increase(qodo_dispatcher_prompt_tokens_total[{RATE}]))')})", "{{model}} prompt"),
        prom(f"sum by (model) ({model_names(f'sum by (queue) (increase(qodo_dispatcher_completion_tokens_total[{RATE}]))')})", "{{model}} answer and thinking", ref="B")], "short", stacked=True)
    series("Time at the model, median and 95th percentile", [
        prom(model_names(percentile(0.5, "qodo_dispatcher_service_seconds")), "{{model}} median"),
        prom(model_names(percentile(0.95, "qodo_dispatcher_service_seconds")), "{{model}} 95th", ref="B")], "s",
        "Time the model needed for one request, without the queue wait: median and 95th percentile of the requests of the last hour.")
    series("Wait in the queue, 95th percentile", [
        prom(model_names(percentile(0.95, "qodo_dispatcher_queue_wait_seconds")), "{{model}}")], "s",
        "Over the requests of the last hour. Includes the time of loading a model when the previous request used the other one.")
    series("Generation and prompt speed, median", [
        prom(model_names(percentile(0.5, "qodo_dispatcher_decode_tokens_per_second")), "{{model}} generation"),
        prom(model_names(percentile(0.5, "qodo_dispatcher_prefill_tokens_per_second")), "{{model}} prompt", ref="B")], "tok/s",
        "Tokens per second of one request: the median of the requests of the last hour, so a change shows in full within an hour. Empty after an hour without requests.")
    # floor: increase() scales up to the whole window (one event reads 1.05); it never reads less than what happened.
    series("Problems", [
        prom(f'floor(sum by (queue, kind) (increase(qodo_dispatcher_upstream_errors_total[{RATE}]))) > 0', "{{queue}} model error: {{kind}}"),
        prom(f'floor(sum by (queue) (increase(qodo_dispatcher_context_exceeded_total[{RATE}]))) > 0', "{{queue}} pull request too big for the context", ref="B"),
        prom(f'floor(sum by (queue) (increase(qodo_dispatcher_max_tokens_clamped_total[{RATE}]))) > 0', "{{queue}} answer length capped", ref="C"),
        prom(f'floor(sum by (queue, reason) (increase(qodo_dispatcher_requests_dropped_total[{RATE}]))) > 0', "{{queue}} dropped: {{reason}}", ref="D"),
        prom(f'floor(sum by (queue, reason) (increase(qodo_dispatcher_requests_rejected_total[{RATE}]))) > 0', "{{queue}} rejected: {{reason}}", ref="E"),
        prom(f"floor(sum(increase(qodo_dispatcher_auth_failures_total[{RATE}]))) > 0", "wrong or missing key", ref="F")], "short",
           "Only what went wrong is drawn (a value above 0): an empty panel means nothing went wrong in the time range.")
    series("Requests waiting and running", [
        prom("sum by (queue) (qodo_dispatcher_queue_length)", "{{queue}} waiting"),
        prom("sum by (queue) (qodo_dispatcher_in_flight)", "{{queue}} running", ref="B"),
        prom("max by (queue) (qodo_dispatcher_queue_oldest_wait_seconds)", "{{queue}} oldest wait (s)", ref="C")], "short")

    row("Model loading: one model in the GPU at a time")
    stat("Main model", 'max(qodo_model_loaded{model="qodo-review"})', description="1 while the main model is loaded in the GPU.", mappings=[
        {"type": "value", "options": {"1": {"text": "loaded", "color": "green"}, "0": {"text": "unloaded", "color": "text"}}}])
    stat("Backup model", 'max(qodo_model_loaded{model="qodo-backup"})', description="1 while the backup model is loaded in the GPU.", mappings=[
        {"type": "value", "options": {"1": {"text": "loaded", "color": "orange"}, "0": {"text": "unloaded", "color": "text"}}}])
    stat("Router", "max(qodo_router_up)", mappings=UP, thresholds=[{"color": "red", "value": None}, {"color": "green", "value": 1}],
         description="The program that loads and unloads the two models.")
    stat("Loads of the main model", f'sum(increase(qodo_model_loads_total{{model="qodo-review"}}[{RANGE}]))', description="Times it was loaded in the time range (seen every 15 seconds).", decimals=0)
    stat("Loads of the backup", f'sum(increase(qodo_model_loads_total{{model="qodo-backup"}}[{RANGE}]))',
         description="Each load of the backup is a main model that had failed.", thresholds=[{"color": "green", "value": None}, {"color": "orange", "value": 1}], decimals=0)
    stat("GPU held by Qodo", f"avg_over_time((max(qodo_model_loaded))[{RANGE}:1m])", "percentunit",
         "Share of the time a Qodo model was loaded. A model is unloaded after 15 minutes without a request.")
    add("state-timeline", "Which model is loaded", 16, 6, [prom('qodo_model_loaded{model="qodo-review"}', "{{model}}", ref="A"),
                                                           prom('qodo_model_loaded{model="qodo-backup"}', "{{model}}", ref="B")], defaults={
        "mappings": [{"type": "value", "options": {"1": {"text": "loaded", "color": "green"}, "0": {"text": "unloaded", "color": "#555555"}}}]},
        options={"showValue": "never", "mergeValues": True, "legend": {"showLegend": False}})
    series("Time since the last load or unload", [prom("time() - qodo_model_status_changed_timestamp_seconds", "{{model}}")], "s", width=8, height=6)

    row("Waiting for GPU memory")
    stat("Waiting for room now", "sum(qodo_dispatcher_gpu_waiting)", description="Requests held back because the GPU has too little free memory for the model (settings: when_short = wait).", decimals=0,
         thresholds=[{"color": "green", "value": None}, {"color": "orange", "value": 1}])
    stat("Gave up after the maximum wait", f'sum(increase(qodo_dispatcher_gpu_gate_total{{result="gave_up"}}[{RANGE}]))',
         description="Requests answered with 503 because max_wait_s passed without room.", decimals=0, thresholds=GOOD_BAD)
    stat("Refused: no room", f'sum(increase(qodo_dispatcher_gpu_gate_total{{result=~"short_failed|unknown_failed"}}[{RANGE}]))',
         description="Requests answered with 503 at once (settings: when_short = fail).", decimals=0, thresholds=GOOD_BAD)
    stat("Waited, then served", f'sum(increase(qodo_dispatcher_gpu_gate_total{{result="room_after_wait"}}[{RANGE}]))',
         description="Requests that had to wait for room and then went through.", decimals=0)
    stat("GPU probe", "max(qodo_dispatcher_gpu_probe_ok)", description="1 when the GPU probe file is fresh. Without it the dispatcher cannot tell whether there is room.", mappings=UP)
    series("Room for a model", [prom("max(qodo_dispatcher_gpu_usable_mib) * 1024 * 1024", "room (free + held by Qodo)"),
                                prom('max by (queue) (qodo_dispatcher_gpu_required_mib) * 1024 * 1024', "needs: {{queue}}", ref="B")], "bytes",
           "Memory a model could use now, against what each model needs to start (settings: vram_mib, or offload_min_vram_mib when CPU offload is allowed).", width=12, height=7)
    series("Time spent waiting for room", [prom(f'sum by (queue) (rate(qodo_dispatcher_gpu_wait_seconds_sum[{RATE}])) / sum by (queue) (rate(qodo_dispatcher_gpu_wait_seconds_count[{RATE}]))', "{{queue}}")],
           "s", "Average wait of the requests that had to wait. Empty until a request has had to wait for room (see Waited, then served).", width=12, height=7,
           no_value="no request has had to wait yet")

    row("GPU")
    series("GPU memory", [prom('DCGM_FI_DEV_FB_USED{instance=~"$gpu_host"} * 1024 * 1024', "used"),
                          prom('DCGM_FI_DEV_FB_FREE{instance=~"$gpu_host"} * 1024 * 1024', "free", ref="B")], "bytes", stacked=True)
    series("GPU utilisation", [prom('DCGM_FI_DEV_GPU_UTIL{instance=~"$gpu_host"}', "{{instance}}")], "percent")
    series("GPU power and temperature", [prom('DCGM_FI_DEV_POWER_USAGE{instance=~"$gpu_host"}', "watt"),
                                         prom('DCGM_FI_DEV_GPU_TEMP{instance=~"$gpu_host"}', "°C", ref="B")], "short")

    row("Second check: another model tries to disprove each comment of a review (settings.json, second_check)")
    stat("Reviews checked", f'sum(increase({CHECK}{{result="ran"}}[{RANGE}])) / sum(increase({CHECK}{{result!="skipped"}}[{RANGE}]))', "percentunit",
         "Share of the reviews with a comment that the checker was asked about. The others went out as they were. No data while the check is off.",
         width=8)
    stat("Comments disproved", f'sum(increase({CHECK_COMMENTS}{{verdict="removed"}}[{RANGE}])) / sum(increase({CHECK_COMMENTS}[{RANGE}]))', "percentunit",
         "Share of the comments of those reviews that the checker disproved. Only mode on removes them; in mode comment the checker's view is posted next to them.", width=8)
    stat("Checks failed", f'sum(increase({CHECK}{{result="failed"}}[{RANGE}])) or vector(0)',
         description="Reviews with a comment that were not checked; they went out unchanged. 0 when none failed.", thresholds=GOOD_BAD, width=8, decimals=0)
    series("Time added by the second check, median and 95th percentile", [
        prom(percentile(0.5, "qodo_dispatcher_second_check_seconds", by="mode"), "median ({{mode}})"),
        prom(percentile(0.95, "qodo_dispatcher_second_check_seconds", by="mode"), "95th ({{mode}})", ref="B")], "s",
        "Waiting for the checker, loading it and its answers: over the checks of the last hour. The wait to load the review model again is not in it.",
        width=12)
    series("Second check failures", [
        prom(f'floor(sum by (reason) (increase({CHECK}{{result="failed"}}[{RATE}]))) > 0', "{{reason}}")], "short",
        "Why a check did not run: busy, no room in the GPU, no time left, no verdict, a review that could not be read. Empty means none failed.",
        width=12, no_value="no check has failed")

    return {
        "uid": "qodo-reviews",
        "title": "Qodo reviews and models",
        "tags": ["qodo", "pr-agent", "llm"],
        "schemaVersion": 41,
        "version": 1,
        "editable": True,
        "graphTooltip": 1,
        "refresh": "1m",
        "time": {"from": "now-7d", "to": "now"},
        "templating": {"list": [
            {"name": "prometheus", "label": "Prometheus", "type": "datasource", "query": "prometheus", "current": {}},
            {"name": "gpu_host", "label": "GPU host", "type": "query", "datasource": PROM, "refresh": 1,
             "query": "label_values(DCGM_FI_DEV_FB_USED, instance)", "definition": "label_values(DCGM_FI_DEV_FB_USED, instance)", "current": {}},
            {"name": "hide_columns", "label": "Hide columns (Latest reviews)", "type": "custom", "multi": True, "includeAll": False,
             "query": ",".join([NOTHING_HIDDEN, *(header for _, header in REVIEW_COLUMNS)]),
             "current": {"text": [NOTHING_HIDDEN], "value": [NOTHING_HIDDEN]}},
        ]},
        "panels": panels,
    }


PANEL_NAMES = {"stat": "Stat", "state-timeline": "State timeline", "table": "Table", "timeseries": "Time series"}
GRAFANA_VERSION = "13.4.0"


def chosen_at_import(node):
    """The fixed uid of the PostgreSQL data source becomes the input DS_QODO_PG."""
    if node == PG:
        return {**PG, "uid": "${DS_QODO_PG}"}
    if isinstance(node, dict):
        return {key: chosen_at_import(value) for key, value in node.items()}
    if isinstance(node, list):
        return [chosen_at_import(value) for value in node]
    return node


def shared(dashboard):
    """The dashboard in the form grafana.com and Grafana's Import take."""
    sources = [("prometheus", "Prometheus"), (PG["type"], "PostgreSQL")]
    types = sorted({p["type"] for p in dashboard["panels"]} - {"row"})
    return {
        "__inputs": [{"name": "DS_QODO_PG", "label": "qodo database (PostgreSQL)", "description": "The database qodo of the Qodo stack (db/create-qodo-db.sh).",
                      "type": "datasource", "pluginId": PG["type"], "pluginName": "PostgreSQL"}],
        "__requires": [{"type": "grafana", "id": "grafana", "name": "Grafana", "version": GRAFANA_VERSION}]
                      + [{"type": "datasource", "id": i, "name": name, "version": "1.0.0"} for i, name in sources]
                      + [{"type": "panel", "id": t, "name": PANEL_NAMES[t], "version": ""} for t in types],
        "id": None,
        "description": "Self-hosted AI code review with PR-Agent (Qodo) on local models: results, time per pull request, model usage, model loading and GPU. "
                       "Needs the Qodo stack: https://github.com/Axiumine/qodo-stack",
        **chosen_at_import(dashboard),
    }


def main():
    folder = Path(__file__).resolve().parent / "dashboards"
    folder.mkdir(exist_ok=True)
    dashboard = build()
    for name, content in (("qodo.json", dashboard), ("qodo-grafana-com.json", shared(dashboard))):
        (folder / name).write_text(json.dumps(content, indent=2, ensure_ascii=False) + "\n")
        print(f"{name}: {len(panels)} panels")


if __name__ == "__main__":
    main()
