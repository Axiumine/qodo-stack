import os
import sys
import unittest
import urllib.request
from argparse import Namespace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collector"))
import qodo_recorder as recorder  # noqa: E402

T0 = datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc)


def at(seconds):
    return T0 + timedelta(seconds=seconds)


def iso(seconds):
    return at(seconds).isoformat().replace("+00:00", "Z")


RUN = {"id": 7, "repo": "example-org/a", "event": "pull_request", "conclusion": "success", "created_at": iso(0), "pull_requests": [{"number": 12}]}
JOB = {"started_at": iso(30), "completed_at": iso(430)}


def request(model, enqueued, waited, ran, outcome="served"):
    return {"model": model, "outcome": outcome, "enqueued_at": at(enqueued), "ts": at(enqueued + waited + ran), "waited_ms": waited * 1000,
            "ran_ms": ran * 1000, "prompt_tokens": 5000, "completion_tokens": 3000}


class PhaseTest(unittest.TestCase):
    def test_load_inside_window(self):
        events = [(at(40), "qodo-review", "unloaded", "loading"), (at(52), "qodo-review", "loading", "loaded")]
        self.assertEqual(recorder.phase_seconds(events, "loading", at(30), at(430)), {"qodo-review": 12.0})

    def test_load_clipped_to_window_and_still_open(self):
        events = [(at(10), "qodo-review", "unloaded", "loading"), (at(60), "qodo-review", "loading", "loaded"),
                  (at(420), "qodo-backup", "unloaded", "loading")]
        result = recorder.phase_seconds(events, "loading", at(30), at(430))
        self.assertEqual(result, {"qodo-review": 30.0, "qodo-backup": 10.0})

    def test_loaded_model_at_a_time(self):
        events = [(at(0), "qodo-review", "loading", "loaded"), (at(100), "qodo-review", "loaded", "unloading"),
                  (at(105), "qodo-review", "unloading", "unloaded"), (at(105), "qodo-backup", "unloaded", "loading"),
                  (at(120), "qodo-backup", "loading", "loaded")]
        self.assertEqual(recorder.loaded_model(events, at(50)), "qodo-review")
        self.assertIsNone(recorder.loaded_model(events, at(110)))
        self.assertEqual(recorder.loaded_model(events, at(200)), "qodo-backup")

    def test_status_changes(self):
        rows = recorder.status_changes({"a": "unloaded", "b": "loaded"}, {"a": "loading", "b": "loaded", "c": "unloaded"}, at(1))
        self.assertEqual(rows, [(at(1), "a", "unloaded", "loading"), (at(1), "c", None, "unloaded")])


class RoutersTest(unittest.TestCase):
    def setUp(self):
        self.saved = recorder.read_models

    def tearDown(self):
        recorder.read_models = self.saved

    def test_a_router_that_is_down_does_not_hide_the_other(self):
        def read(url, key, prefix):
            if url == "http://down":
                raise ConnectionRefusedError
            return {"qodo-review": "loaded"}
        recorder.read_models = read
        self.assertEqual(recorder.read_routers(["http://down", "http://up"], "", "qodo-"),
                         ({"qodo-review": "loaded"}, [("http://down", "ConnectionRefusedError")]))

    def test_a_model_two_routers_list_counts_where_it_is_not_unloaded(self):
        for order in (["a", "b"], ["b", "a"]):
            recorder.read_models = lambda url, key, prefix: {"qodo-review": "loaded" if url == "a" else "unloaded"}
            self.assertEqual(recorder.read_routers(order, "", "qodo-")[0], {"qodo-review": "loaded"})


class ReviewTest(unittest.TestCase):
    def test_main_model_only(self):
        events = [(at(0), "qodo-review", "loading", "loaded")]
        review = recorder.build_review(RUN, JOB, [request("qodo-review", 40, 1, 200)], events, False)
        self.assertEqual((review["first_model"], review["second_model"]), ("qodo-review", None))
        self.assertEqual((review["first_model_s"], review["second_model_s"], review["load_s"], review["queue_wait_s"]), (200.0, 0.0, 0.0, 1.0))
        self.assertEqual(review["loaded_at_start"], "qodo-review")
        self.assertEqual(review["runner_wait_s"], 30.0)
        self.assertEqual(review["job_total_s"], 400.0)
        self.assertEqual(review["other_s"], 199.0)
        self.assertEqual((review["repo"], review["pr_number"], review["requests"]), ("example-org/a", 12, 1))

    def test_backup_after_a_failure_with_swap(self):
        events = [(at(0), "qodo-review", "loading", "loaded"),
                  (at(150), "qodo-review", "loaded", "unloading"), (at(153), "qodo-review", "unloading", "unloaded"),
                  (at(153), "qodo-backup", "unloaded", "loading"), (at(171), "qodo-backup", "loading", "loaded")]
        requests = [request("qodo-review", 40, 0, 110, "error"), request("qodo-review", 150, 0, 3, "error"), request("qodo-backup", 153, 0, 150)]
        review = recorder.build_review(RUN, JOB, requests, events, False)
        self.assertEqual((review["first_model"], review["second_model"]), ("qodo-review", "qodo-backup"))
        self.assertEqual(review["load_s"], 18.0)
        self.assertEqual(review["unload_s"], 3.0)
        self.assertEqual(review["first_model_s"], 113.0)
        self.assertEqual(review["second_model_s"], 132.0)          # 150 s at the backup, 18 s of it was the load
        self.assertEqual(review["loaded_at_start"], "qodo-review")
        self.assertEqual(review["loaded_at_end"], "qodo-backup")
        self.assertEqual(review["requests"], 3)
        self.assertGreaterEqual(review["other_s"], 0.0)

    def test_no_requests(self):
        review = recorder.build_review(RUN, JOB, [], [], True)
        self.assertEqual((review["first_model"], review["requests"], review["ambiguous"]), (None, 0, True))
        self.assertEqual(review["other_s"], 400.0)


class FakeCursor:
    def __init__(self, db):
        self.db = db

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    description = []

    def executemany(self, sql, rows):
        self.db.executed.append((sql, list(rows)))

    def execute(self, sql, params=None):
        self.db.executed.append((sql, params))
        self.last = sql

    def fetchall(self):
        return list(self.db.done) if "FROM qodo.reviews" in self.last else []          # no review recorded yet unless the test says so


class FakeConnection:
    def __init__(self):
        self.executed = []
        self.done = []
        self.commits = 0

    def cursor(self):
        return FakeCursor(self)

    closed = False

    def close(self):
        self.closed = True

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass


def github_run(identifier, conclusion, start, end, repo="example-org/a", attempt=1, job=True):
    """A row of qodo.github_runs, as fetch_runs returns it: the run and its Review job, `start` and `end` in seconds after T0."""
    return {"run_id": identifier, "run_attempt": attempt, "repo": repo, "pr_number": identifier, "event": "pull_request", "workflow_name": "PR-Agent",
            "conclusion": conclusion, "run_created_at": at(start - 5), "job_created_at": at(start - 4), "job_started_at": at(start) if job else None,
            "job_completed_at": at(end) if job else None, "runner_name": "runner-1"}


class RecordReviewsTest(unittest.TestCase):
    def setUp(self):
        self.requests_of = []
        self.saved = recorder.fetch_runs, recorder.fetch_requests, recorder.fetch_events
        recorder.fetch_requests = lambda conn, repo, start, end: self.requests_of.append(repo) or []
        recorder.fetch_events = lambda conn, start, end: []
        self.opener = urllib.request.build_opener
        urllib.request.build_opener = self.no_network

    def tearDown(self):
        recorder.fetch_runs, recorder.fetch_requests, recorder.fetch_events = self.saved
        urllib.request.build_opener = self.opener

    def no_network(self, *args, **kwargs):
        raise AssertionError("recording the reviews must not make any HTTP call")

    def record(self, runs, now=100000):
        recorder.fetch_runs = lambda conn, when: runs
        conn = FakeConnection()
        recorder.record_reviews(conn, at(now))
        return [params for sql, params in conn.executed if sql.startswith("INSERT")]

    def test_the_client_of_a_repository(self):
        self.assertEqual(recorder.client_id("example-org/example-repo"), "ci:example-org/example-repo")
        self.assertEqual(len(recorder.client_id("example-org/" + "x" * 80)), 64)          # the dispatcher cuts client ids at 64 characters

    def test_there_is_no_github_client_left(self):
        self.assertFalse(hasattr(recorder, "http_json"))
        self.assertNotIn("api.github.com", Path(recorder.__file__).read_text())

    def test_each_review_reads_the_requests_of_its_own_repository(self):
        rows = self.record([github_run(1, "success", 100, 400), github_run(2, "success", 1000, 1300, repo="example-org/b")])
        self.assertEqual([(r["run_id"], r["repo"]) for r in rows], [(1, "example-org/a"), (2, "example-org/b")])
        self.assertEqual(self.requests_of, ["example-org/a", "example-org/b"])

    def test_a_row_of_the_receiver_becomes_a_review(self):
        row, = self.record([github_run(7, "failure", 100, 400)])
        self.assertEqual((row["run_id"], row["pr_number"], row["event"], row["conclusion"]), (7, 7, "pull_request", "failure"))
        self.assertEqual((row["runner_wait_s"], row["job_total_s"]), (5.0, 300.0))          # run created at 95, job from 100 to 400

    def test_a_skipped_run_is_neither_recorded_nor_a_reason_for_ambiguity(self):
        rows = self.record([github_run(1, "success", 100, 400), github_run(2, "skipped", 200, 201)])
        self.assertEqual([(r["run_id"], r["ambiguous"]) for r in rows], [(1, False)])
        self.assertEqual(self.requests_of, ["example-org/a"])

    def test_runs_that_overlap_are_still_ambiguous_across_repositories(self):
        """The load and unload times come from the router, which every repository shares."""
        rows = self.record([github_run(1, "success", 100, 400), github_run(2, "failure", 300, 500, repo="example-org/b")])
        self.assertEqual([(r["run_id"], r["ambiguous"]) for r in rows], [(1, True), (2, True)])

    def test_a_job_that_is_still_running_makes_the_runs_around_it_ambiguous(self):
        running = dict(github_run(2, None, 300, 0), job_completed_at=None)
        rows = self.record([github_run(1, "success", 100, 400), running])
        self.assertEqual([(r["run_id"], r["ambiguous"]) for r in rows], [(1, True)])          # the running one is not recorded yet

    def test_a_job_whose_end_was_lost_does_not_make_later_runs_ambiguous(self):
        lost = dict(github_run(2, None, 0, 0), job_completed_at=None)
        rows = self.record([lost, github_run(1, "success", 30000, 30400)])                       # more than 6 hours after the lost one started
        self.assertEqual([(r["run_id"], r["ambiguous"]) for r in rows], [(1, False)])

    def test_only_a_settled_run_with_both_ends_is_recorded(self):
        rows = self.record([github_run(1, "success", 100, 400), github_run(2, "success", 100, 400, job=False), github_run(3, "success", 99800, 99950)])
        self.assertEqual([r["run_id"] for r in rows], [1])          # run 2 has no job yet, run 3 ended 50 s ago: late request rows may still arrive

    def test_the_conclusion_of_the_job_stands_in_for_a_run_event_that_was_lost(self):
        row, = self.record([dict(github_run(1, None, 100, 400), conclusion="cancelled")])
        self.assertEqual(row["conclusion"], "cancelled")
        row, = self.record([dict(github_run(1, None, 100, 400), conclusion=None)])
        self.assertEqual(row["conclusion"], "unknown")

    def test_a_rerun_is_its_own_attempt_and_does_not_make_the_first_one_ambiguous(self):
        rows = self.record([github_run(1, "failure", 100, 400), github_run(1, "success", 500, 800, attempt=2)])
        self.assertEqual([(r["run_id"], r["ambiguous"]) for r in rows], [(1, False), (1, False)])

    def test_a_review_already_recorded_is_left_alone_but_a_new_attempt_is_not(self):
        conn = FakeConnection()
        conn.done = [(1, at(400))]
        recorder.fetch_runs = lambda c, when: [github_run(1, "failure", 100, 400), github_run(1, "success", 500, 800, attempt=2)]
        recorder.record_reviews(conn, at(100000))
        self.assertEqual([p["job_completed_at"] for sql, p in conn.executed if sql.startswith("INSERT")], [at(800)])

    def test_a_round_that_records_nothing_still_ends_its_transaction(self):
        """The database login kills a connection that stays idle in a transaction (30 s): the reads of a quiet round must be committed."""
        recorder.fetch_runs = lambda c, when: []
        conn = FakeConnection()
        self.assertEqual(recorder.record_reviews(conn, at(100000)), 0)
        self.assertEqual(conn.commits, 1)

    def test_fetch_runs_reads_only_the_receivers_table(self):
        conn = FakeConnection()
        recorder.fetch_runs, _, _ = self.saved
        recorder.fetch_runs(conn, at(100000))
        sql = conn.executed[0][0]
        self.assertIn("FROM qodo.github_runs", sql)
        self.assertEqual(conn.executed[0][1][0], at(100000) - timedelta(days=recorder.LOOKBACK_DAYS))


class ConnectTest(unittest.TestCase):
    """The services run with no home they may read: libpq must not look for a client certificate there."""

    def test_client_certificate_is_not_searched_in_the_home(self):
        args = Namespace(pg_password_file=os.devnull, pg_host="db", pg_port=5432, pg_db="qodo", pg_user="u", pg_sslmode="verify-ca", pg_sslrootcert="")
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(recorder.psycopg, "connect") as connect:
            recorder.connect(args)
        self.assertEqual((connect.call_args.kwargs["sslcert"], connect.call_args.kwargs["sslkey"]), ("/nonexistent/client.crt", "/nonexistent/client.key"))


class JobsTest(unittest.TestCase):
    """--jobs: the monitoring host runs `reviews` (only the database), the model host runs `events` (the router)."""

    def setUp(self):
        self.saved = recorder.connect, recorder.read_models, recorder.record_reviews
        self.calls = []
        self.conn = FakeConnection()
        recorder.connect = lambda args: self.conn
        recorder.read_models = lambda *args, **kwargs: self.calls.append("router") or {"qodo-review": "loaded"}
        recorder.record_reviews = lambda conn, now: self.calls.append("reviews") or 0

    def tearDown(self):
        recorder.connect, recorder.read_models, recorder.record_reviews = self.saved

    def run_main(self, *jobs, extra=()):
        recorder.main([*jobs, "--pg-password-file", "unused", "--once", "--reviews-interval", "0", *extra])

    def test_reviews_only_never_reads_the_router(self):
        self.run_main("--jobs", "reviews")
        self.assertEqual(self.calls, ["reviews"])

    def test_events_only_never_records_reviews(self):
        self.run_main("--jobs", "events")
        self.assertEqual(self.calls, ["router"])

    def test_the_default_does_both(self):
        self.run_main()
        self.assertEqual(sorted(self.calls), ["reviews", "router"])

    def test_a_round_that_worked_touches_the_heartbeat_file_and_one_that_failed_does_not(self):
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            beat = os.path.join(folder, "alive")
            self.run_main("--jobs", "reviews", extra=["--heartbeat-file", beat])
            self.assertTrue(os.path.exists(beat))
            os.unlink(beat)
            recorder.record_reviews = lambda conn, now: 1 / 0
            self.run_main("--jobs", "reviews", extra=["--heartbeat-file", beat])
            self.assertFalse(os.path.exists(beat))

    def test_every_router_is_read_and_its_models_become_events(self):
        states = {"http://a": {"qodo-review": "unloaded"}, "http://b": {"qodo-backup": "loaded"}}
        recorder.read_models = lambda url, *args: states[url]
        self.run_main("--jobs", "events", extra=["--router-url", "http://a", "--router-url", "http://b"])
        rows = [row for sql, batch in self.conn.executed if sql.startswith("INSERT INTO qodo.model_events") for row in batch]
        self.assertEqual(sorted((model, to) for _, model, _, to in rows), [("qodo-backup", "loaded"), ("qodo-review", "unloaded")])

    def test_without_the_option_the_one_router_of_before_is_read(self):
        seen = []
        recorder.read_models = lambda url, *args: seen.append(url) or {}
        self.run_main("--jobs", "events")
        self.assertEqual(seen, ["http://127.0.0.1:8080"])

    def test_the_password_file_is_required(self):
        with self.assertRaises(SystemExit):
            recorder.main(["--jobs", "reviews", "--once"])


if __name__ == "__main__":
    unittest.main()
