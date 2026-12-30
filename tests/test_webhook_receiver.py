"""The webhook receiver: signature, limits, event routing, the queue gauges, the histograms, the label cap and the rows for the database.
No network beyond loopback and no database: the database writer is given a fake connection."""
import ast
import hashlib
import hmac
import http.client
import json
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "receiver"))
import qodo_webhook_receiver as rx  # noqa: E402

SECRET = b"test-secret-not-real-0123456789abcdef"
T0 = datetime(2026, 12, 21, 10, 0, 0, tzinfo=timezone.utc)
NOW = T0.timestamp() + 10000


def at_time(seconds):
    return T0 + timedelta(seconds=seconds)


def iso(seconds):
    return (T0 + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")


def sign(body, secret=SECRET):
    return "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()


def job(action, job_id=1, repo="example-org/a", labels=("self-hosted", "linux", "pr-agent"), created=0, started=None, completed=None, conclusion=None,
        runner="runner-1", name="pr-agent / Review", run_id=10, attempt=1, workflow="PR-Agent"):
    ran = started is not None
    return {"action": action, "repository": {"full_name": repo}, "workflow_job": {
        "id": job_id, "run_id": run_id, "run_attempt": attempt, "name": name, "workflow_name": workflow, "labels": list(labels), "head_sha": "a" * 40,
        "created_at": iso(created), "started_at": iso(started) if ran else None, "completed_at": iso(completed) if completed is not None else None,
        "conclusion": conclusion, "runner_id": 5 if ran else None, "runner_name": runner if ran else None}}


def run(action, run_id=10, repo="example-org/a", conclusion=None, name="PR-Agent", created=0, started=1, updated=100, pr=12, attempt=1, event="pull_request"):
    return {"action": action, "repository": {"full_name": repo}, "workflow_run": {
        "id": run_id, "name": name, "run_attempt": attempt, "event": event, "head_sha": "b" * 40, "conclusion": conclusion, "created_at": iso(created),
        "run_started_at": iso(started), "updated_at": iso(updated), "pull_requests": [{"number": pr}] if pr else []}}


def at(seconds):
    return T0.timestamp() + seconds


def lines(text, name):
    return [line for line in text.splitlines() if line.startswith(name)]


def value(text, series):
    found = [line for line in text.splitlines() if line.startswith(series + " ")]
    assert len(found) == 1, (series, found)
    return float(found[0].rsplit(" ", 1)[1])


class SignatureTest(unittest.TestCase):
    body = b'{"zen": "Keep it logically awesome."}'

    def test_a_good_signature(self):
        self.assertTrue(rx.valid_signature([SECRET], self.body, sign(self.body)))

    def test_a_signature_made_with_another_secret_or_over_another_body(self):
        self.assertFalse(rx.valid_signature([SECRET], self.body, sign(self.body, b"another-secret-entirely")))
        self.assertFalse(rx.valid_signature([SECRET], self.body + b" ", sign(self.body)))

    def test_missing_or_malformed_signatures(self):
        good = sign(self.body)
        for header in (None, "", "sha256=", good[len("sha256="):], "sha1=" + good[len("sha256="):], good[:-1], good + "0", good.upper(), "sha256=" + "g" * 64,
                       " " + good, good + "\n"):
            self.assertFalse(rx.valid_signature([SECRET], self.body, header), repr(header))

    def test_no_secret_never_matches(self):
        self.assertFalse(rx.valid_signature([], self.body, sign(self.body, b"")))

    def test_an_older_secret_is_still_accepted_while_the_secret_is_rotated(self):
        old = b"old-secret-still-accepted-for-now"
        self.assertTrue(rx.valid_signature([SECRET, old], self.body, sign(self.body, old)))
        self.assertTrue(rx.valid_signature([SECRET, old], self.body, sign(self.body, SECRET)))

    def test_the_comparison_is_constant_time(self):
        source = Path(rx.__file__).read_text()
        self.assertIn("hmac.compare_digest", source)

    def test_secrets_from_the_environment_or_a_file(self):
        self.assertEqual(rx.read_secrets("abc", ""), [b"abc"])
        self.assertEqual(rx.read_secrets("", ""), [])
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "secret")
            Path(path).write_text("new-secret\n\nold-secret\n")
            self.assertEqual(rx.read_secrets("ignored", path), [b"new-secret", b"old-secret"])


class RunnerLabelTest(unittest.TestCase):
    def test_the_first_custom_label(self):
        self.assertEqual(rx.runner_label(["self-hosted", "linux", "x64", "pr-agent"]), "pr-agent")
        self.assertEqual(rx.runner_label(["self-hosted", "gpu", "codeql"]), "gpu")
        self.assertEqual(rx.runner_label(["pr-agent", "gpu"]), "pr-agent")

    def test_default_when_there_is_no_custom_label(self):
        for labels in (["self-hosted", "Linux", "X64"], ["ubuntu-latest"], ["ubuntu-24.04-arm"], ["windows-2025"], ["macos-15"], [], None, "pr-agent", [None, 3]):
            self.assertEqual(rx.runner_label(labels), "default", labels)

    def test_a_long_label_is_cut(self):
        self.assertEqual(len(rx.runner_label(["x" * 500])), rx.MAX_LABEL_LENGTH)


class QueueTest(unittest.TestCase):
    def setUp(self):
        self.state = rx.State(ttl=6 * 3600, now=at(0))

    def gauge(self, name, label="pr-agent", now=None):
        return value(self.state.render(at(500) if now is None else now), f'{name}{{label="{label}"}}')

    def test_a_job_is_queued_then_runs_then_is_gone(self):
        self.state.handle("workflow_job", job("queued", created=0), at(1))
        self.assertEqual((self.gauge("qodo_github_jobs_queued"), self.gauge("qodo_github_jobs_in_progress")), (1, 0))
        self.state.handle("workflow_job", job("in_progress", created=0, started=60), at(61))
        self.assertEqual((self.gauge("qodo_github_jobs_queued"), self.gauge("qodo_github_jobs_in_progress")), (0, 1))
        self.state.handle("workflow_job", job("completed", created=0, started=60, completed=360, conclusion="success"), at(361))
        self.assertEqual((self.gauge("qodo_github_jobs_queued"), self.gauge("qodo_github_jobs_in_progress")), (0, 0))

    def test_the_same_event_twice_counts_once(self):
        for _ in range(2):
            self.state.handle("workflow_job", job("queued", created=0), at(1))
        self.assertEqual(self.gauge("qodo_github_jobs_queued"), 1)

    def test_a_queued_job_that_is_cancelled_leaves_the_queue_without_a_run_time(self):
        self.state.handle("workflow_job", job("queued", created=0), at(1))
        self.state.handle("workflow_job", job("completed", created=0, completed=30, conclusion="cancelled"), at(31))
        text = self.state.render(at(40))
        self.assertEqual(value(text, 'qodo_github_jobs_queued{label="pr-agent"}'), 0)
        self.assertEqual(value(text, 'qodo_github_job_run_seconds_count{label="pr-agent"}'), 0)          # it never had a runner
        self.assertEqual(value(text, 'qodo_github_job_queue_wait_seconds_count{label="pr-agent"}'), 0)
        self.assertEqual(value(text, 'qodo_github_job_results_total{repo="example-org/a",conclusion="cancelled"}'), 1)

    def test_events_that_arrive_late_or_out_of_order_change_nothing(self):
        self.state.handle("workflow_job", job("completed", created=0, started=60, completed=360, conclusion="success"), at(361))
        self.state.handle("workflow_job", job("queued", created=0), at(362))
        self.state.handle("workflow_job", job("in_progress", created=0, started=60), at(363))
        self.assertEqual((self.gauge("qodo_github_jobs_queued"), self.gauge("qodo_github_jobs_in_progress")), (0, 0))
        self.state.handle("workflow_job", job("in_progress", job_id=2, created=0, started=60), at(61))
        self.state.handle("workflow_job", job("queued", job_id=2, created=0), at(62))             # queued after in_progress
        self.assertEqual((self.gauge("qodo_github_jobs_queued"), self.gauge("qodo_github_jobs_in_progress")), (0, 1))

    def test_a_job_the_receiver_did_not_see_queued_still_counts(self):
        """After a restart the receiver only knows what it sees from then on: a job that starts, or ends, is still counted."""
        self.state.handle("workflow_job", job("in_progress", created=0, started=90), at(91))
        self.assertEqual(self.gauge("qodo_github_jobs_in_progress"), 1)
        self.state.handle("workflow_job", job("completed", job_id=2, created=0, started=90, completed=190, conclusion="failure"), at(191))
        text = self.state.render(at(200))
        self.assertEqual(value(text, 'qodo_github_job_run_seconds_count{label="pr-agent"}'), 1)
        self.assertEqual(value(text, 'qodo_github_job_queue_wait_seconds_count{label="pr-agent"}'), 2)
        self.assertEqual(value(text, 'qodo_github_job_results_total{repo="example-org/a",conclusion="failure"}'), 1)

    def test_a_queued_job_whose_start_event_was_lost_leaves_the_gauge_after_the_ttl(self):
        self.state.handle("workflow_job", job("queued", created=0), at(1))
        self.assertEqual(self.gauge("qodo_github_jobs_queued", now=at(6 * 3600 - 5)), 1)
        text = self.state.render(at(6 * 3600 + 5))
        self.assertEqual(value(text, 'qodo_github_jobs_queued{label="pr-agent"}'), 0)
        self.assertEqual(value(text, 'qodo_github_jobs_expired_total{state="queued"}'), 1)

    def test_the_ttl_is_a_setting(self):
        state = rx.State(ttl=120, now=at(0))
        state.handle("workflow_job", job("queued", created=0), at(1))
        self.assertEqual(value(state.render(at(100)), 'qodo_github_jobs_queued{label="pr-agent"}'), 1)
        self.assertEqual(value(state.render(at(130)), 'qodo_github_jobs_queued{label="pr-agent"}'), 0)

    def test_an_old_event_that_is_delivered_again_does_not_make_a_job_wait_for_ever(self):
        self.state.handle("workflow_job", job("queued", created=0), at(7 * 3600))
        self.assertEqual(self.gauge("qodo_github_jobs_queued", now=at(7 * 3600 + 1)), 0)

    def test_the_oldest_queued_job_and_the_labels(self):
        self.state.handle("workflow_job", job("queued", job_id=1, created=0), at(1))
        self.state.handle("workflow_job", job("queued", job_id=2, created=40), at(41))
        self.state.handle("workflow_job", job("queued", job_id=3, created=50, labels=("self-hosted", "gpu")), at(51))
        self.state.handle("workflow_job", job("queued", job_id=4, created=60, labels=("ubuntu-latest",)), at(61))
        text = self.state.render(at(100))
        self.assertEqual(value(text, 'qodo_github_jobs_queued{label="pr-agent"}'), 2)
        self.assertEqual(value(text, 'qodo_github_oldest_queued_seconds{label="pr-agent"}'), 100)
        self.assertEqual(value(text, 'qodo_github_jobs_queued{label="gpu"}'), 1)
        self.assertEqual(value(text, 'qodo_github_jobs_queued{label="default"}'), 1)

    def test_the_series_of_the_known_labels_exist_at_zero(self):
        text = self.state.render(at(1))
        self.assertEqual(value(text, 'qodo_github_jobs_queued{label="pr-agent"}'), 0)
        self.assertEqual(value(text, 'qodo_github_oldest_queued_seconds{label="pr-agent"}'), 0)
        self.assertEqual(value(text, 'qodo_github_job_queue_wait_seconds_count{label="pr-agent"}'), 0)

    def test_waiting_jobs_are_not_in_the_queue(self):
        self.assertEqual(self.state.handle("workflow_job", job("waiting", created=0), at(1)), "ignored")
        self.assertEqual(self.gauge("qodo_github_jobs_queued"), 0)


class HistogramTest(unittest.TestCase):
    def setUp(self):
        self.state = rx.State(now=at(0))
        self.state.handle("workflow_job", job("in_progress", created=0, started=45), at(46))          # waited 45 s
        self.state.handle("workflow_job", job("completed", created=0, started=45, completed=345, conclusion="success"), at(346))          # ran 300 s
        self.text = self.state.render(at(400))

    def test_the_queue_wait_is_start_minus_creation(self):
        self.assertEqual(value(self.text, 'qodo_github_job_queue_wait_seconds_sum{label="pr-agent"}'), 45)
        self.assertEqual(value(self.text, 'qodo_github_job_queue_wait_seconds_count{label="pr-agent"}'), 1)          # not counted twice at the end
        self.assertEqual(value(self.text, 'qodo_github_job_queue_wait_seconds_bucket{label="pr-agent",le="30"}'), 0)
        self.assertEqual(value(self.text, 'qodo_github_job_queue_wait_seconds_bucket{label="pr-agent",le="60"}'), 1)

    def test_the_run_time_is_end_minus_start(self):
        self.assertEqual(value(self.text, 'qodo_github_job_run_seconds_sum{label="pr-agent"}'), 300)
        self.assertEqual(value(self.text, 'qodo_github_job_run_seconds_bucket{label="pr-agent",le="300"}'), 1)
        self.assertEqual(value(self.text, 'qodo_github_job_run_seconds_bucket{label="pr-agent",le="120"}'), 0)

    def test_the_text_format(self):
        wait = [line for line in self.text.splitlines() if line.startswith("qodo_github_job_queue_wait_seconds") and 'label="pr-agent"' in line]
        edges = [re.search(r'le="([^"]+)"', line).group(1) for line in wait if "_bucket" in line]
        self.assertEqual(edges, [rx.number(float(e)) for e in rx.WAIT_BUCKETS] + ["+Inf"])
        counts = [float(line.rsplit(" ", 1)[1]) for line in wait if "_bucket" in line]
        self.assertEqual(counts, sorted(counts))                                                    # cumulative
        self.assertEqual(counts[-1], value(self.text, 'qodo_github_job_queue_wait_seconds_count{label="pr-agent"}'))
        self.assertEqual([line.split("{")[0] for line in wait][-2:], ["qodo_github_job_queue_wait_seconds_sum", "qodo_github_job_queue_wait_seconds_count"])
        self.assertIn("# TYPE qodo_github_job_queue_wait_seconds histogram", self.text)
        self.assertIn("# HELP qodo_github_job_run_seconds ", self.text)
        self.assertTrue(self.text.endswith("\n"))

    def test_every_line_is_a_comment_or_a_valid_sample(self):
        sample = re.compile(r'^[a-zA-Z_:][a-zA-Z0-9_:]*(\{([a-zA-Z_][a-zA-Z0-9_]*="([^"\\]|\\.)*"(,|(?=\})))*\})? -?[0-9.e+]+$')
        for line in self.text.splitlines():
            self.assertTrue(line.startswith("# HELP ") or line.startswith("# TYPE ") or sample.match(line), line)

    def test_a_value_above_the_last_bucket_is_only_in_inf(self):
        self.state.handle("workflow_job", job("completed", job_id=2, created=0, started=10, completed=10 + 30 * 3600, conclusion="success"), at(30 * 3600))
        text = self.state.render(at(30 * 3600 + 1))
        self.assertEqual(value(text, 'qodo_github_job_run_seconds_bucket{label="pr-agent",le="21600"}'), 1)
        self.assertEqual(value(text, 'qodo_github_job_run_seconds_bucket{label="pr-agent",le="+Inf"}'), 2)

    def test_label_values_are_escaped(self):
        state = rx.State(max_labels=10, now=at(0))
        state.handle("workflow_job", job("queued", labels=('we"ird\\label',)), at(1))
        self.assertIn('label="we\\"ird\\\\label"', state.render(at(2)))


class CapTest(unittest.TestCase):
    def test_labels_are_capped(self):
        state = rx.State(max_labels=5, now=at(0))
        for index in range(40):
            state.handle("workflow_job", job("queued", job_id=index + 1, labels=(f"label-{index}",)), at(1))
        text = state.render(at(2))
        labels = set(re.findall(r'qodo_github_jobs_queued\{label="([^"]+)"\}', text))
        self.assertLessEqual(len(labels), 6)                                  # the cap and "other"
        self.assertIn("other", labels)
        self.assertEqual(sum(value(text, f'qodo_github_jobs_queued{{label="{label}"}}') for label in labels), 40)          # nothing is lost, only merged
        self.assertLessEqual(len(set(re.findall(r'qodo_github_job_run_seconds_count\{label="([^"]+)"\}', text))), 6)

    def test_a_job_keeps_its_label_through_its_life_even_past_the_cap(self):
        state = rx.State(max_labels=3, now=at(0))
        for index in range(10):
            state.handle("workflow_job", job("queued", job_id=index + 1, labels=(f"label-{index}",)), at(1))
        state.handle("workflow_job", job("in_progress", job_id=10, created=0, started=30, labels=("label-9",)), at(31))
        self.assertEqual(value(state.render(at(40)), 'qodo_github_jobs_in_progress{label="other"}'), 1)

    def test_repositories_are_capped_and_checked(self):
        state = rx.State(max_repos=4, now=at(0))
        for index in range(30):
            state.handle("workflow_job", job("completed", job_id=index + 1, repo=f"example-org/r{index}", created=0, started=1, completed=2, conclusion="success"), at(5))
        state.handle("workflow_job", job("completed", job_id=99, repo="not a repo\nname", created=0, started=1, completed=2, conclusion="success"), at(5))
        text = state.render(at(6))
        repos = set(re.findall(r'qodo_github_job_results_total\{repo="([^"]+)"', text))
        self.assertLessEqual(len(repos), 6)
        self.assertIn("other", repos)
        self.assertIn("unknown", repos)
        self.assertNotIn("not a repo", text)
        self.assertEqual(sum(value(text, f'qodo_github_job_results_total{{repo="{r}",conclusion="success"}}') for r in repos), 31)

    def test_unknown_conclusions_are_merged(self):
        state = rx.State(now=at(0))
        state.handle("workflow_job", job("completed", created=0, started=1, completed=2, conclusion="some-new-value"), at(5))
        self.assertEqual(value(state.render(at(6)), 'qodo_github_job_results_total{repo="example-org/a",conclusion="other"}'), 1)


class ReviewMetricsTest(unittest.TestCase):
    def setUp(self):
        self.rows = []
        self.state = rx.State(sink=self.rows.append, now=at(0))

    def text(self):
        return self.state.render(at(1000))

    def test_finished_runs_by_result_with_skipped_apart(self):
        self.state.handle("workflow_run", run("completed", run_id=1, conclusion="success", updated=100), at(101))
        self.state.handle("workflow_run", run("completed", run_id=2, conclusion="failure", updated=200), at(201))
        self.state.handle("workflow_run", run("completed", run_id=3, conclusion="skipped", updated=300), at(301))
        self.state.handle("workflow_run", run("completed", run_id=4, conclusion="success", updated=400, repo="example-org/b"), at(401))
        text = self.text()
        self.assertEqual(value(text, 'qodo_github_review_runs_total{repo="example-org/a",conclusion="success"}'), 1)
        self.assertEqual(value(text, 'qodo_github_review_runs_total{repo="example-org/a",conclusion="failure"}'), 1)
        self.assertEqual(value(text, 'qodo_github_review_runs_total{repo="example-org/b",conclusion="success"}'), 1)
        self.assertEqual(value(text, 'qodo_github_review_runs_skipped_total{repo="example-org/a"}'), 1)
        self.assertEqual(lines(text, 'qodo_github_review_runs_total{repo="example-org/a",conclusion="skipped"'), [])         # not a review
        self.assertEqual(value(text, 'qodo_github_last_review_timestamp_seconds{repo="example-org/a"}'), at(200))          # the skipped run of 300 is not a review

    def test_the_four_results_exist_at_zero_from_the_first_event_of_a_repository(self):
        self.state.handle("workflow_run", run("requested", run_id=1), at(1))
        text = self.text()
        for conclusion in ("success", "failure", "cancelled", "timed_out"):
            self.assertEqual(value(text, f'qodo_github_review_runs_total{{repo="example-org/a",conclusion="{conclusion}"}}'), 0)
        self.assertEqual(value(text, 'qodo_github_review_runs_skipped_total{repo="example-org/a"}'), 0)
        self.assertEqual(lines(text, "qodo_github_last_review_timestamp_seconds"), [])          # no review yet: no timestamp

    def test_the_same_run_is_counted_once(self):
        for _ in range(3):
            self.state.handle("workflow_run", run("completed", run_id=1, conclusion="success"), at(101))
        self.assertEqual(value(self.text(), 'qodo_github_review_runs_total{repo="example-org/a",conclusion="success"}'), 1)
        self.state.handle("workflow_run", run("completed", run_id=1, conclusion="success", attempt=2), at(102))          # a re-run is another attempt
        self.assertEqual(value(self.text(), 'qodo_github_review_runs_total{repo="example-org/a",conclusion="success"}'), 2)

    def test_other_workflows_are_not_reviews(self):
        self.assertEqual(self.state.handle("workflow_run", run("completed", conclusion="success", name="CI"), at(101)), "ignored")
        self.assertEqual(lines(self.text(), "qodo_github_review_runs_total"), [])
        self.assertEqual(self.rows, [])

    def test_a_finished_run_makes_a_row_for_the_database(self):
        self.state.handle("workflow_run", run("completed", run_id=7, conclusion="success", created=0, started=2, updated=400, pr=12), at(401))
        row, = self.rows
        self.assertEqual((row["run_id"], row["run_attempt"], row["repo"], row["pr_number"], row["conclusion"], row["workflow_name"], row["event"]),
                         (7, 1, "example-org/a", 12, "success", "PR-Agent", "pull_request"))
        self.assertEqual((row["run_created_at"], row["run_started_at"], row["run_completed_at"]), (T0, T0 + timedelta(seconds=2), T0 + timedelta(seconds=400)))
        self.assertEqual(row["head_sha"], "b" * 40)
        self.assertIsNone(row["job_started_at"])

    def test_a_run_started_by_a_comment_has_no_pull_request_number(self):
        self.state.handle("workflow_run", run("completed", conclusion="success", pr=None, event="issue_comment"), at(101))
        self.assertIsNone(self.rows[0]["pr_number"])

    def test_the_review_job_makes_a_row_with_the_runner_and_the_window(self):
        self.state.handle("workflow_job", job("completed", run_id=7, created=3, started=20, completed=380, conclusion="success"), at(381))
        row, = self.rows
        self.assertEqual((row["run_id"], row["job_name"], row["job_conclusion"], row["runner_name"], row["repo"]), (7, "pr-agent / Review", "success", "runner-1", "example-org/a"))
        self.assertEqual((row["job_created_at"], row["job_started_at"], row["job_completed_at"]),
                         (T0 + timedelta(seconds=3), T0 + timedelta(seconds=20), T0 + timedelta(seconds=380)))
        self.assertIsNone(row["conclusion"])                                                  # the run's own conclusion comes with the workflow_run event

    def test_other_jobs_leave_no_row(self):
        self.state.handle("workflow_job", job("completed", name="build", created=0, started=1, completed=2, conclusion="success"), at(5))
        self.state.handle("workflow_job", job("completed", job_id=2, name="pr-agent / Review", workflow="CI", created=0, started=1, completed=2, conclusion="success"), at(5))
        self.assertEqual(self.rows, [])

    def test_a_review_job_that_waits_or_runs_has_a_row_without_an_end(self):
        self.state.handle("workflow_job", job("queued", created=0, started=0), at(5))                  # GitHub fills started_at of a queued job
        self.state.handle("workflow_job", job("in_progress", created=0, started=20), at(21))
        waiting, running = self.rows
        self.assertEqual((waiting["job_created_at"], waiting["job_started_at"], waiting["job_completed_at"], waiting["job_conclusion"]), (at_time(0), None, None, None))
        self.assertEqual((running["job_started_at"], running["job_completed_at"], running["job_conclusion"]), (at_time(20), None, None))

    def test_a_requested_run_gives_the_pull_request_before_it_ends(self):
        self.state.handle("workflow_run", run("requested", run_id=1, pr=12), at(1))
        row, = self.rows
        self.assertEqual((row["pr_number"], row["conclusion"], row["run_completed_at"]), (12, None, None))

    def test_without_a_database_nothing_is_kept(self):
        state = rx.State(now=at(0))
        state.handle("workflow_run", run("completed", conclusion="success"), at(101))
        state.handle("workflow_job", job("completed", created=0, started=1, completed=2, conclusion="success"), at(5))
        self.assertIn("qodo_github_review_runs_total", state.render(at(200)))


class FakeConnection:
    def __init__(self, plan):
        self.plan, self.executed, self.commits, self.rollbacks = plan, [], 0, 0

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params):
        problem = self.plan.pop(0) if self.plan else None
        if problem:
            raise problem
        self.executed.append(params)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class Rejected(Exception):
    sqlstate = "23502"


def wait_until(test, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if test():
            return True
        time.sleep(0.01)
    return False


class StoreTest(unittest.TestCase):
    def store(self, plan, connect_plan=(), limit=5000):
        self.connection = FakeConnection(list(plan))
        self.attempts = list(connect_plan)

        def connect():
            if self.attempts:
                problem = self.attempts.pop(0)
                if problem:
                    raise problem
            return self.connection
        store = rx.Store(connect, limit=limit, pause=(0.01, 0.05))
        store.start()
        self.addCleanup(store.close, 2)
        return store

    def test_rows_are_written_in_order(self):
        store = self.store([])
        for index in range(5):
            store.put({"run_id": index})
        self.assertTrue(wait_until(lambda: store.written == 5))
        self.assertEqual([p["run_id"] for p in self.connection.executed], [0, 1, 2, 3, 4])
        self.assertEqual(store.pending(), 0)

    def test_the_statement_is_an_upsert_by_run_and_attempt_that_keeps_what_it_does_not_know(self):
        self.assertIn("ON CONFLICT (run_id, run_attempt) DO UPDATE", rx.UPSERT)
        self.assertIn("conclusion = COALESCE(EXCLUDED.conclusion, qodo.github_runs.conclusion)", rx.UPSERT)
        self.assertIn("job_started_at = COALESCE(EXCLUDED.job_started_at, qodo.github_runs.job_started_at)", rx.UPSERT)
        columns = set(re.findall(r"%\((\w+)\)s", rx.UPSERT))
        state = rx.State(sink=lambda row: self.assertEqual(set(row), columns), now=at(0))          # the rows of the state have exactly the columns of the statement
        state.handle("workflow_run", run("completed", conclusion="success"), at(101))
        state.handle("workflow_job", job("completed", created=0, started=1, completed=2, conclusion="success"), at(5))

    def test_a_database_that_is_not_reachable_is_tried_again_and_nothing_is_lost(self):
        store = self.store([], connect_plan=[OSError("down"), OSError("down")])
        store.put({"run_id": 1})
        self.assertTrue(wait_until(lambda: store.written == 1))
        self.assertGreaterEqual(store.retried, 2)
        self.assertEqual(store.dropped, 0)
        self.assertEqual([p["run_id"] for p in self.connection.executed], [1])

    def test_a_failed_write_is_tried_again_after_a_rollback(self):
        store = self.store([OSError("connection lost")])
        store.put({"run_id": 1})
        self.assertTrue(wait_until(lambda: store.written == 1))
        self.assertEqual(self.connection.rollbacks, 1)

    def test_a_row_the_database_refuses_for_good_is_dropped_and_the_next_one_goes_through(self):
        store = self.store([Rejected("null value")])
        store.put({"run_id": 1})
        store.put({"run_id": 2})
        self.assertTrue(wait_until(lambda: store.written == 1))
        self.assertEqual((store.dropped, [p["run_id"] for p in self.connection.executed]), (1, [2]))

    def test_the_buffer_is_bounded_and_the_oldest_row_goes_first(self):
        store = rx.Store(lambda: self.fail("never connected"), limit=3)
        for index in range(5):
            store.put({"run_id": index})
        self.assertEqual((store.pending(), store.dropped), (3, 2))
        self.assertEqual([row["run_id"] for row in store.rows], [2, 3, 4])

    def test_the_counters_and_the_pending_gauge_are_in_the_metrics(self):
        store = rx.Store(lambda: None, limit=3)
        for index in range(4):
            store.put({"run_id": index})
        text = rx.State(now=at(0)).render(at(1), store.counters(), store.pending())
        self.assertEqual(value(text, 'qodo_github_db_rows_total{result="dropped"}'), 1)
        self.assertEqual(value(text, "qodo_github_db_pending"), 3)

    def test_closing_with_rows_left_does_not_hang(self):
        store = self.store([], connect_plan=[OSError("down")] * 1000)
        store.put({"run_id": 1})
        started = time.monotonic()
        store.close(2)
        self.assertLess(time.monotonic() - started, 3)


class ServerCase(unittest.TestCase):
    """A real listener on loopback, for the HTTP behaviour."""

    def setUp(self):
        self.rows = []
        self.state = rx.State(sink=self.rows.append, now=NOW - 5000)
        self.secrets = [SECRET]
        self.webhook = rx.Server(("127.0.0.1", 0), rx.WebhookHandler)
        self.webhook.receiver = rx.Receiver(self.state, lambda: self.secrets, clock=lambda: NOW)
        self.metrics = rx.Server(("127.0.0.1", 0), rx.MetricsHandler)
        self.metrics.app = rx.App(self.state, clock=lambda: NOW)            # with the real clock the jobs of these tests are too old to be waiting
        for server in (self.webhook, self.metrics):
            threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        self.stderr = rx.log
        rx.log = lambda message: None                               # the access lines are not needed in the test output
        self.addCleanup(setattr, rx, "log", self.stderr)

    def request(self, server, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        try:
            connection.request(method, path, body=body, headers=headers or {})
            response = connection.getresponse()
            return response.status, response.read().decode("utf-8")
        finally:
            connection.close()

    def post(self, payload, event="workflow_job", secret=SECRET, headers=None, raw=None, delivery=None):
        body = raw if raw is not None else json.dumps(payload).encode()
        sent = {"Content-Type": "application/json", "X-Hub-Signature-256": sign(body, secret), "X-GitHub-Delivery": delivery or f"d-{time.monotonic_ns()}"}
        if event:
            sent["X-GitHub-Event"] = event
        sent.update(headers or {})
        sent = {k: v for k, v in sent.items() if v is not None}
        return self.request(self.webhook, "POST", "/webhook", body, sent)

    def scrape(self):
        status, text = self.request(self.metrics, "GET", "/metrics")
        self.assertEqual(status, 200)
        return text


class WebhookHttpTest(ServerCase):
    def test_a_signed_job_event_is_handled(self):
        status, body = self.post(job("queued", created=int(NOW - at(0)) - 20))
        self.assertEqual((status, json.loads(body)), (200, {"result": "accepted"}))
        text = self.scrape()
        self.assertEqual(value(text, 'qodo_github_jobs_queued{label="pr-agent"}'), 1)
        self.assertEqual(value(text, 'qodo_github_webhook_deliveries_total{event="workflow_job",result="accepted"}'), 1)
        self.assertEqual(value(text, "qodo_github_last_delivery_timestamp_seconds"), round(NOW))

    def test_a_bad_signature_is_a_401_and_changes_nothing(self):
        status, body = self.post(job("queued", created=int(NOW - at(0)) - 20), secret=b"another-secret-entirely")
        self.assertEqual(status, 401)
        self.assertNotIn("another-secret", body)
        text = self.scrape()
        self.assertEqual(value(text, "qodo_github_webhook_signature_failures_total"), 1)
        self.assertEqual(value(text, 'qodo_github_jobs_queued{label="pr-agent"}'), 0)
        self.assertEqual(value(text, 'qodo_github_webhook_deliveries_total{event="workflow_job",result="bad_signature"}'), 1)

    def test_a_missing_or_malformed_signature_is_a_401(self):
        for header in (None, "", "sha256=abc", "sha256=" + "0" * 64, "sha1=" + "0" * 40):
            status, _ = self.post(job("queued"), headers={"X-Hub-Signature-256": header})
            self.assertEqual(status, 401, header)
        self.assertEqual(value(self.scrape(), "qodo_github_webhook_signature_failures_total"), 5)

    def test_the_signature_is_checked_before_the_event_and_the_body_are_looked_at(self):
        self.assertEqual(self.post(None, event=None, raw=b"not json", secret=b"wrong-wrong-wrong-wrong")[0], 401)
        self.assertEqual(self.post(None, event="push", raw=b"not json", secret=b"wrong-wrong-wrong-wrong")[0], 401)

    def test_a_body_over_one_mebibyte_is_a_413_without_being_read(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.webhook.server_address[1], timeout=5)
        connection.putrequest("POST", "/webhook")
        for key, val in (("Content-Type", "application/json"), ("Content-Length", str(rx.MAX_BODY + 1)), ("X-GitHub-Event", "workflow_job")):
            connection.putheader(key, val)
        connection.endheaders()                                      # the body is never sent
        self.assertEqual(connection.getresponse().status, 413)
        connection.close()
        self.assertEqual(value(self.scrape(), 'qodo_github_webhook_deliveries_total{event="workflow_job",result="too_large"}'), 1)

    def test_a_body_of_exactly_one_mebibyte_is_read(self):
        body = b" " * (rx.MAX_BODY - 2) + b"{}"
        status, _ = self.post(None, event="push", raw=body)
        self.assertEqual(status, 202)

    def test_the_wrong_content_type_is_a_415(self):
        for kind in ("application/x-www-form-urlencoded", "text/plain", "", None):
            status, _ = self.post(job("queued"), headers={"Content-Type": kind})
            self.assertEqual(status, 415, kind)
        self.assertEqual(self.post(job("queued", created=int(NOW - at(0)) - 5), headers={"Content-Type": "application/json; charset=utf-8"})[0], 200)

    def test_a_length_is_required_and_must_be_a_number(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.webhook.server_address[1], timeout=5)
        connection.putrequest("POST", "/webhook")
        connection.putheader("Content-Type", "application/json")
        connection.endheaders()
        self.assertEqual(connection.getresponse().status, 411)
        connection.close()
        connection = http.client.HTTPConnection("127.0.0.1", self.webhook.server_address[1], timeout=5)
        connection.putrequest("POST", "/webhook")
        connection.putheader("Content-Type", "application/json")
        connection.putheader("Content-Length", "12abc")
        connection.endheaders()
        self.assertEqual(connection.getresponse().status, 400)
        connection.close()

    def test_unknown_and_missing_events_are_a_202_ignored(self):
        self.assertEqual(self.post({"zen": "x"}, event="push")[0], 202)
        self.assertEqual(self.post({"zen": "x"}, event=None)[0], 202)
        self.assertEqual(self.post({"zen": "x"}, event="x" * 5000 if False else "pull_request")[0], 202)
        text = self.scrape()
        self.assertEqual(value(text, 'qodo_github_webhook_deliveries_total{event="other",result="ignored"}'), 2)
        self.assertEqual(value(text, 'qodo_github_webhook_deliveries_total{event="none",result="ignored"}'), 1)
        self.assertNotIn('event="push"', text)                      # an event name from outside never becomes a label value

    def test_ping(self):
        status, body = self.post({"zen": "Keep it logically awesome.", "hook_id": 1}, event="ping")
        self.assertEqual((status, json.loads(body)), (200, {"result": "pong"}))
        self.assertEqual(value(self.scrape(), 'qodo_github_webhook_deliveries_total{event="ping",result="accepted"}'), 1)

    def test_workflow_run_events_are_routed(self):
        self.assertEqual(self.post(run("completed", conclusion="success"), event="workflow_run")[0], 200)
        self.assertEqual(self.post(run("completed", run_id=2, conclusion="success", name="CI"), event="workflow_run")[0], 202)
        text = self.scrape()
        self.assertEqual(value(text, 'qodo_github_review_runs_total{repo="example-org/a",conclusion="success"}'), 1)
        self.assertEqual(value(text, 'qodo_github_webhook_deliveries_total{event="workflow_run",result="ignored"}'), 1)
        self.assertEqual(len(self.rows), 1)

    def test_a_delivery_that_was_sent_twice_is_counted_once(self):
        payload = run("completed", conclusion="success")
        self.assertEqual(self.post(payload, event="workflow_run", delivery="abc-123")[0], 200)
        status, body = self.post(payload, event="workflow_run", delivery="abc-123")
        self.assertEqual((status, json.loads(body)), (202, {"result": "duplicate"}))
        text = self.scrape()
        self.assertEqual(value(text, 'qodo_github_review_runs_total{repo="example-org/a",conclusion="success"}'), 1)
        self.assertEqual(value(text, 'qodo_github_webhook_deliveries_total{event="workflow_run",result="duplicate"}'), 1)

    def test_a_body_that_is_not_json_is_a_400(self):
        self.assertEqual(self.post(None, raw=b"{not json")[0], 400)
        self.assertEqual(self.post(None, raw=b"[" * 100000 + b"]" * 100000)[0], 400)          # nesting too deep for the parser
        self.assertEqual(self.post(None, raw=b"[1, 2]")[0], 202)                              # JSON, but not an event

    def test_an_odd_payload_never_takes_the_listener_down(self):
        for payload in ([], "text", 5, {"workflow_job": 5}, {"action": "queued", "workflow_job": {"id": "x"}}, {"action": "completed", "workflow_job": {"id": 1, "labels": 5}},
                        {"action": "completed", "workflow_run": {"id": 1, "name": "PR-Agent", "pull_requests": [5]}, "repository": 7}):
            for event in ("workflow_job", "workflow_run"):
                self.assertIn(self.post(payload, event=event)[0], (200, 202), payload)
        self.assertEqual(self.post({}, event="ping")[0], 200)

    def test_only_post_webhook_is_served_on_the_webhook_port(self):
        for method, path, expected in (("GET", "/webhook", 405), ("PUT", "/webhook", 405), ("GET", "/metrics", 404), ("GET", "/healthz", 404), ("POST", "/", 404),
                                       ("POST", "/webhook/extra", 404), ("GET", "/", 404)):
            self.assertEqual(self.request(self.webhook, method, path, b"{}" if method in ("POST", "PUT") else None)[0], expected, (method, path))

    def test_the_metrics_port_serves_metrics_and_health_only(self):
        self.assertEqual(self.request(self.metrics, "GET", "/healthz")[1], "ok\n")
        self.assertEqual(self.request(self.metrics, "GET", "/metrics?x=1")[0], 200)
        self.assertEqual(self.request(self.metrics, "GET", "/webhook")[0], 404)
        self.assertEqual(self.request(self.metrics, "POST", "/webhook", b"{}")[0], 405)

    def test_the_answer_says_nothing_about_python_or_the_secret(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.webhook.server_address[1], timeout=5)
        connection.request("GET", "/webhook")
        response = connection.getresponse()
        text = repr(response.getheaders()) + response.read().decode()
        connection.close()
        self.assertNotIn("Python", text)
        self.assertNotIn(SECRET.decode(), text)

    def test_the_secret_can_change_without_a_restart(self):
        new = b"the-new-secret-after-rotation-123456"
        self.assertEqual(self.post({}, event="ping", secret=new)[0], 401)
        self.secrets = [new, SECRET]
        self.assertEqual(self.post({}, event="ping", secret=new)[0], 200)
        self.assertEqual(self.post({}, event="ping", secret=SECRET)[0], 200)

    def test_a_flood_of_connections_gets_503_instead_of_threads(self):
        server = rx.Server(("127.0.0.1", 0), rx.WebhookHandler, limit=2)
        server.receiver = self.webhook.receiver
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        idle = []
        for _ in range(2):
            idle.append(socket.create_connection(("127.0.0.1", server.server_address[1])))          # two connections that say nothing
        time.sleep(0.3)
        status = self.request(server, "GET", "/webhook")[0]
        for connection in idle:
            connection.close()
        self.assertEqual(status, 503)


class ProcessTest(unittest.TestCase):
    """The program itself: settings from the environment, the exit codes, the health check, the stop on SIGTERM."""
    script = str(ROOT / "receiver" / "qodo_webhook_receiver.py")

    @staticmethod
    def free_port():
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            return probe.getsockname()[1]

    def start(self, **env):
        self.webhook, self.metrics = self.free_port(), self.free_port()
        settings = {"PATH": os.environ["PATH"], "QODO_WEBHOOK_PORT": str(self.webhook), "QODO_METRICS_PORT": str(self.metrics), **env}
        process = subprocess.Popen([sys.executable, "-I", self.script], env=settings, stderr=subprocess.PIPE, text=True)
        self.addCleanup(lambda: process.poll() is None and process.kill())
        return process

    def wait_ready(self):
        self.assertTrue(wait_until(lambda: self.healthy(), 10))

    def healthy(self):
        try:
            with socket.create_connection(("127.0.0.1", self.metrics), timeout=0.5):
                return True
        except OSError:
            return False

    def test_it_does_not_start_without_a_secret(self):
        process = self.start()
        _, err = process.communicate(timeout=10)
        self.assertEqual(process.returncode, 2)
        self.assertIn("no webhook secret", err)

    def test_it_serves_with_the_secret_from_a_file_and_stops_on_sigterm(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "secret")
            Path(path).write_bytes(SECRET + b"\n")
            process = self.start(QODO_WEBHOOK_SECRET_FILE=path)
            self.wait_ready()
            body = json.dumps({"zen": "x"}).encode()
            connection = http.client.HTTPConnection("127.0.0.1", self.webhook, timeout=5)
            connection.request("POST", "/webhook", body, {"Content-Type": "application/json", "X-GitHub-Event": "ping", "X-Hub-Signature-256": sign(body)})
            self.assertEqual(connection.getresponse().status, 200)
            connection.close()
            health = subprocess.run([sys.executable, "-I", self.script, "--healthcheck"], env={"QODO_METRICS_PORT": str(self.metrics)}, capture_output=True)
            self.assertEqual(health.returncode, 0)
            process.send_signal(signal.SIGTERM)
            _, err = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 0)
            self.assertNotIn(SECRET.decode(), err)                                     # the secret is never logged

    def test_the_health_check_fails_when_nothing_listens(self):
        health = subprocess.run([sys.executable, "-I", self.script, "--healthcheck"], env={"QODO_METRICS_PORT": str(self.free_port())}, capture_output=True)
        self.assertEqual(health.returncode, 1)

    def test_a_port_in_use_is_an_error_not_a_traceback(self):
        with socket.socket() as taken:
            taken.bind(("127.0.0.1", 0))
            taken.listen()
            process = self.start(QODO_WEBHOOK_SECRET=SECRET.decode(), QODO_WEBHOOK_PORT=str(taken.getsockname()[1]))
            process.communicate(timeout=10)
            self.assertEqual(process.returncode, 2)

    def test_the_secret_from_the_environment(self):
        process = self.start(QODO_WEBHOOK_SECRET=SECRET.decode())
        self.wait_ready()
        process.terminate()
        _, err = process.communicate(timeout=10)
        self.assertNotIn(SECRET.decode(), err)


class CompatibilityTest(unittest.TestCase):
    """The receiver and the recorder run on Python 3.9: no syntax and no library that came later."""
    FILES = ("receiver/qodo_webhook_receiver.py", "collector/qodo_recorder.py", "exporter/qodo_exporter.py")
    LATER = {"tomllib", "zoneinfo_future"}

    def test_the_syntax_is_python_3_9(self):
        for name in self.FILES:
            ast.parse((ROOT / name).read_text(), filename=name, feature_version=(3, 9))

    def test_no_later_library_and_no_union_in_an_annotation_that_runs(self):
        for name in self.FILES:
            tree = ast.parse((ROOT / name).read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    self.assertFalse({a.name.split(".")[0] for a in node.names} & self.LATER, name)
                if isinstance(node, ast.ImportFrom):
                    self.assertNotIn((node.module or "").split(".")[0], self.LATER, name)
                    self.assertFalse(node.module == "datetime" and any(a.name == "UTC" for a in node.names), name)
                if isinstance(node, ast.Attribute) and node.attr in ("UTC", "StrEnum", "Self", "TaskGroup", "ExceptionGroup"):
                    self.fail(f"{name}:{node.lineno}: {node.attr} needs a newer Python")
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for annotation in [a.annotation for a in node.args.args] + [node.returns]:
                        self.assertFalse(isinstance(annotation, ast.BinOp), f"{name}:{node.lineno}: X | Y annotation")

    def test_the_receiver_needs_nothing_outside_the_standard_library(self):
        tree = ast.parse((ROOT / "receiver" / "qodo_webhook_receiver.py").read_text())
        top_level = set()
        for node in tree.body:
            if isinstance(node, ast.Import):
                top_level |= {a.name.split(".")[0] for a in node.names}
            if isinstance(node, ast.ImportFrom):
                top_level.add(node.module.split(".")[0])
        self.assertLessEqual(top_level, set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else top_level)
        self.assertNotIn("psycopg", top_level)                                          # imported only when the database is used


if __name__ == "__main__":
    unittest.main()
