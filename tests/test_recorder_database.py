"""End to end: GitHub's webhook events through the receiver into a real PostgreSQL (throwaway Docker container, postgres:18 or
QODO_TEST_PG_IMAGE), then the recorder turns them into a review, with a fake router. No GitHub API anywhere. Skipped when Docker or the
image is missing."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "collector"))
sys.path.insert(0, str(ROOT / "receiver"))
sys.path.insert(0, str(ROOT / "db"))
import qodo_recorder as recorder  # noqa: E402
import qodo_webhook_receiver as receiver  # noqa: E402
import scram  # noqa: E402

IMAGE = os.environ.get("QODO_TEST_PG_IMAGE", "postgres:18")   # a plain PostgreSQL image
HAVE_DOCKER = shutil.which("docker") and subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode == 0
NOW = datetime.now(timezone.utc)


def iso(minutes_ago, seconds=0):
    return (NOW - timedelta(minutes=minutes_ago) + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")


class Fake(BaseHTTPRequestHandler):
    """The model router: GET /models only."""
    status = {"qodo-review": "unloaded", "qodo-backup": "unloaded", "other": "loaded"}

    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/models":
            body = {"data": [{"id": k, "status": {"value": v}} for k, v in Fake.status.items()]}
        else:
            self.send_response(404)
            self.end_headers()
            return
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@unittest.skipUnless(HAVE_DOCKER, f"needs Docker and the {IMAGE} image")
class RecorderDatabaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.name = f"qodo-recorder-test-{os.getpid()}"
        subprocess.run(["docker", "run", "-d", "--rm", "--name", cls.name, "-p", "127.0.0.1::5432", "-e", "POSTGRES_PASSWORD=throwaway-test-only",
                        IMAGE], check=True, capture_output=True)
        for _ in range(60):
            if subprocess.run(["docker", "exec", cls.name, "pg_isready", "-q", "-U", "postgres"], capture_output=True).returncode == 0:
                break
            time.sleep(1)
        time.sleep(2)
        cls.port = subprocess.run(["docker", "port", cls.name, "5432/tcp"], capture_output=True, text=True, check=True).stdout.split(":")[-1].strip()
        cls.password, cls.receiver_password = "recorder-test-password", "receiver-test-password"
        verifiers = {"dispatcher": scram.verifier("x"), "recorder": scram.verifier(cls.password), "reader": scram.verifier("y"),
                     "receiver": scram.verifier(cls.receiver_password)}
        cls.sql("postgres", (ROOT / "db/01-roles.sql").read_text(), [f"-v{k}_verifier={v}" for k, v in verifiers.items()])
        cls.sql("postgres", (ROOT / "db/02-database.sql").read_text(), ["-vdbname=qodo"])
        cls.sql("qodo", (ROOT / "db/03-schema.sql").read_text())
        cls.sql("qodo", (ROOT / "db/04-github-runs.sql").read_text())
        cls.sql("qodo", (ROOT / "db/04-github-runs.sql").read_text())          # safe to run again
        cls.sql("qodo", f"""INSERT INTO dispatcher.request_log (ts, request_id, client_id, queue, model, stream, outcome, enqueued_at, waited_ms, ran_ms, total_ms, host)
            VALUES ('{iso(26, 150)}', gen_random_uuid(), 'ci:example-org/a', 'REVIEW', 'qodo-review', false, 'error', '{iso(27)}', 1000, 150000, 151000, 't'),
                   ('{iso(23, 100)}', gen_random_uuid(), 'ci:example-org/a', 'BACKUP', 'qodo-backup', false, 'served', '{iso(25)}', 0, 200000, 200000, 't'),
                   ('{iso(5)}', gen_random_uuid(), 'ci:example-org/a', 'REVIEW', 'qodo-review', false, 'served', '{iso(6)}', 0, 10000, 10000, 't'),
                   ('{iso(24)}', gen_random_uuid(), 'ci:example-org/b', 'REVIEW', 'qodo-review', false, 'served', '{iso(26)}', 0, 90000, 90000, 't'),
                   ('{iso(24)}', gen_random_uuid(), 'alice', 'REVIEW', 'qodo-review', false, 'served', '{iso(26)}', 0, 90000, 90000, 't');
            INSERT INTO qodo.model_events (ts, model, from_status, to_status) VALUES
                   ('{iso(40)}', 'qodo-review', 'loading', 'loaded'), ('{iso(25, 0)}', 'qodo-review', 'loaded', 'unloaded'),
                   ('{iso(25, 0)}', 'qodo-backup', 'unloaded', 'loading'), ('{iso(25, 40)}', 'qodo-backup', 'loading', 'loaded');""")
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.folder = tempfile.TemporaryDirectory()
        cls.pwfile = os.path.join(cls.folder.name, "pg.pass")
        Path(cls.pwfile).write_text(cls.password + "\n")
        cls.receiver_pwfile = os.path.join(cls.folder.name, "pg-receiver.pass")
        Path(cls.receiver_pwfile).write_text(cls.receiver_password + "\n")

    @classmethod
    def sql(cls, db, text, extra=()):
        result = subprocess.run(["docker", "exec", "-i", cls.name, "psql", "-q", "-U", "postgres", "-d", db, "-v", "ON_ERROR_STOP=1", *extra],
                                input=text, capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(result.stderr)
        return result.stdout

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.folder.cleanup()
        subprocess.run(["docker", "rm", "-f", cls.name], capture_output=True)

    def deliver(self, *events):
        """Sends GitHub events through the receiver's state and writer, as the webhook does, and waits until the rows are in the database."""
        store = receiver.Store(receiver.pg_connector("127.0.0.1", int(self.port), "qodo", "qodo_receiver", self.receiver_pwfile, "disable", ""), pause=(0.05, 0.2))
        store.start()
        state = receiver.State(sink=store.put)
        for kind, payload in events:
            state.handle(kind, payload, NOW.timestamp())
        deadline = time.time() + 20
        while (store.pending() or store.written + store.dropped < 1) and time.time() < deadline:
            time.sleep(0.05)
        store.close(5)
        self.assertEqual(store.dropped, 0)
        return store

    @staticmethod
    def run_event(run_id, conclusion, created, started, updated, pr=5, repo="example-org/a", attempt=1):
        return ("workflow_run", {"action": "completed", "repository": {"full_name": repo}, "workflow_run": {
            "id": run_id, "name": "PR-Agent", "run_attempt": attempt, "event": "pull_request", "head_sha": "c" * 40, "conclusion": conclusion,
            "created_at": iso(created), "run_started_at": iso(started), "updated_at": iso(updated), "pull_requests": [{"number": pr}] if pr else []}})

    @staticmethod
    def job_event(run_id, conclusion, created, started, completed, repo="example-org/a", attempt=1, runner="runner-1"):
        ran = started is not None
        return ("workflow_job", {"action": "completed", "repository": {"full_name": repo}, "workflow_job": {
            "id": run_id * 10, "run_id": run_id, "run_attempt": attempt, "name": "pr-agent / Review", "workflow_name": "PR-Agent", "labels": ["self-hosted", "pr-agent"],
            "head_sha": "c" * 40, "created_at": iso(created), "started_at": iso(started) if ran else None, "completed_at": iso(completed),
            "conclusion": conclusion, "runner_id": 3 if ran else None, "runner_name": runner if ran else None}})

    def reviews_round(self):
        recorder.main(["--router-url", self.url, "--pg-host", "127.0.0.1", "--pg-port", self.port, "--pg-sslmode", "disable", "--pg-password-file", self.pwfile,
                       "--reviews-interval", "0", "--once"])

    def test_records_events_and_a_review(self):
        store = self.deliver(self.run_event(77, "success", 30, 30, 20), self.job_event(77, "success", 30, 28, 20))
        self.assertEqual(store.written, 2)
        row = self.sql("qodo", "\\pset format unaligned\n\\pset tuples_only on\nSELECT repo, pr_number, conclusion, job_conclusion, runner_name, event, workflow_name, "
                               "job_started_at IS NOT NULL, run_completed_at IS NOT NULL FROM qodo.github_runs WHERE run_id = 77").strip()
        self.assertEqual(row, "example-org/a|5|success|success|runner-1|pull_request|PR-Agent|t|t")          # the two events are one row
        self.reviews_round()
        row = self.sql("qodo", "\\pset format unaligned\n\\pset tuples_only on\nSELECT repo, pr_number, conclusion, first_model, second_model, requests, "
                               "round(load_s::numeric), round(first_model_s::numeric), round(second_model_s::numeric), loaded_at_start, loaded_at_end, ambiguous "
                               "FROM qodo.reviews WHERE run_id = 77").strip()
        self.assertEqual(row, "example-org/a|5|success|qodo-review|qodo-backup|2|40|150|160|qodo-review|qodo-backup|f")
        # the requests of another repository (ci:example-org/b) and of another client, made while the run was going, are not in its row: 2 requests
        # a second round records nothing new
        self.reviews_round()
        self.assertEqual(self.sql("qodo", "\\pset tuples_only on\nSELECT count(*) FROM qodo.reviews").strip(), "1")
        events = self.sql("qodo", "\\pset tuples_only on\nSELECT count(*) FROM qodo.model_events").strip()
        self.assertGreaterEqual(int(events), 4)          # --jobs all also wrote the router's models (unloaded, unloaded) at the first read

    def forget(self, *run_ids):
        """The tests share one database: a test that adds runs takes them out again, so that the others see only their own."""
        ids = ", ".join(str(i) for i in run_ids)
        self.addCleanup(self.sql, "qodo", f"DELETE FROM qodo.reviews WHERE run_id IN ({ids}); DELETE FROM qodo.github_runs WHERE run_id IN ({ids});")

    def test_a_run_that_arrives_in_pieces_is_one_row_whatever_the_order(self):
        self.forget(88)
        self.deliver(self.job_event(88, "failure", 50, 49, 45, repo="example-org/c"))
        self.deliver(self.run_event(88, "failure", 50, 50, 45, repo="example-org/c"))
        self.deliver(self.job_event(88, "failure", 50, 49, 45, repo="example-org/c"))                          # the same job event again
        self.assertEqual(self.sql("qodo", "\\pset tuples_only on\nSELECT count(*) FROM qodo.github_runs WHERE run_id = 88").strip(), "1")
        self.deliver(self.job_event(88, "success", 40, 39, 36, repo="example-org/c", attempt=2), self.run_event(88, "success", 40, 40, 36, repo="example-org/c", attempt=2))
        shown = self.sql("qodo", "\\pset format unaligned\n\\pset tuples_only on\nSELECT run_attempt, conclusion FROM qodo.github_runs WHERE run_id = 88 ORDER BY 1").split()
        self.assertEqual(shown, ["1|failure", "2|success"])

    def test_a_review_stays_one_row_from_queued_to_done_and_is_listed_only_until_done(self):
        self.forget(111)
        dashboard = json.loads((ROOT / "dashboards" / "qodo.json").read_text())
        query, = [p["targets"][0]["rawSql"] for p in dashboard["panels"] if p["title"] == "Queued reviews"]
        query = query.replace("now() - interval '6 hours'", "'-infinity'::timestamptz")          # the events of the test have fixed times

        def listed():
            out = self.sql("qodo", "\\pset format unaligned\n\\pset tuples_only on\n" + query)
            return [line.split("|")[1:4] for line in out.strip().splitlines()]          # repository, PR, state

        def rows():
            return self.sql("qodo", "\\pset tuples_only on\nSELECT count(*) FROM qodo.github_runs WHERE run_id = 111").strip()

        def as_action(event, action):
            kind, payload = event
            body = dict(payload["workflow_job"], conclusion=None, completed_at=None, runner_id=None, runner_name=None)
            return kind, dict(payload, action=action, workflow_job=body)

        done = self.job_event(111, "success", 30, 28, 20, repo="Axiumine/q")
        kind, payload = self.run_event(111, None, 30, 30, 30, repo="Axiumine/q")          # the run event has the pull request, the job events do not
        self.deliver((kind, dict(payload, action="requested")), as_action(done, "queued"))
        self.assertEqual((rows(), listed()), ("1", [["Axiumine/q", "5", "queued"]]))
        self.deliver(as_action(done, "in_progress"))
        self.assertEqual((rows(), listed()), ("1", [["Axiumine/q", "5", "running"]]))
        self.deliver(done)
        self.assertEqual((rows(), listed()), ("1", []))

    def test_a_skipped_run_is_never_a_review(self):
        self.forget(99)
        self.deliver(self.run_event(99, "skipped", 33, 33, 32, pr=None), self.job_event(99, "skipped", 33, None, 32))
        self.reviews_round()
        self.assertEqual(self.sql("qodo", "\\pset tuples_only on\nSELECT count(*) FROM qodo.reviews WHERE run_id = 99").strip(), "0")
        self.assertEqual(self.sql("qodo", "\\pset tuples_only on\nSELECT count(*) FROM qodo.github_runs WHERE run_id = 99").strip(), "1")

    def test_what_each_login_may_do(self):
        def attempt(user, password, statement):
            import psycopg
            try:
                with psycopg.connect(host="127.0.0.1", port=int(self.port), dbname="qodo", user=user, password=password, sslmode="disable", connect_timeout=5) as conn:
                    conn.execute(statement)
                return True
            except psycopg.errors.InsufficientPrivilege:
                return False
        pw = self.password
        self.assertTrue(attempt("qodo_receiver", self.receiver_password, "SELECT count(*) FROM qodo.github_runs"))
        self.assertFalse(attempt("qodo_receiver", self.receiver_password, "SELECT count(*) FROM dispatcher.request_log"))
        self.assertFalse(attempt("qodo_receiver", self.receiver_password, "SELECT count(*) FROM qodo.reviews"))
        self.assertFalse(attempt("qodo_receiver", self.receiver_password, "INSERT INTO qodo.model_events (ts, model, to_status) VALUES (now(), 'x', 'y')"))
        self.assertFalse(attempt("qodo_receiver", self.receiver_password, "DELETE FROM qodo.github_runs"))
        self.assertTrue(attempt("qodo_recorder", pw, "SELECT count(*) FROM qodo.github_runs"))
        self.assertFalse(attempt("qodo_recorder", pw, "UPDATE qodo.github_runs SET repo = repo"))

    def test_z_every_dashboard_query_runs(self):
        """Each SQL query of the dashboard runs against the real tables (time macros replaced), after a review was recorded."""
        import re
        dashboard = json.loads((ROOT / "dashboards" / "qodo.json").read_text())
        queries = [t["rawSql"] for panel in dashboard["panels"] for t in panel.get("targets", []) if "rawSql" in t]
        self.assertGreaterEqual(len(queries), 7)
        for query in queries:
            query = re.sub(r"\$__timeFilter\((\w+)\)", r"\1 > now() - interval '30 days'", query)
            self.sql("qodo", query)
        shown = self.sql("qodo", re.sub(r"\$__timeFilter\((\w+)\)", r"\1 > now() - interval '30 days'",
                         next(q for q in queries if "avg(job_total_s)" in q)))
        self.assertIn("480", shown)


if __name__ == "__main__":
    unittest.main()
