import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "exporter"))
import qodo_exporter as exporter  # noqa: E402

METRICS = """# HELP dispatcher_requests_served_total Requests served.
# TYPE dispatcher_requests_served_total counter
dispatcher_requests_served_total{queue="REVIEW",priority="2"} 7
dispatcher_in_flight{queue="REVIEW"} 0
"""


class Fake(BaseHTTPRequestHandler):
    statuses = {"qodo-review": "unloaded", "qodo-backup": "unloaded", "other": "loaded"}
    metrics = METRICS
    seen = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        Fake.seen.append((self.path, self.headers.get("Authorization")))
        if self.path == "/models":
            body = json.dumps({"data": [{"id": k, "status": {"value": v}} for k, v in Fake.statuses.items()]})
        elif self.path == "/metrics":
            body = Fake.metrics
        else:
            self.send_response(404)
            self.end_headers()
            return
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class ExporterTest(unittest.TestCase):
    def setUp(self):
        Fake.statuses = {"qodo-review": "unloaded", "qodo-backup": "unloaded", "other": "loaded"}
        Fake.metrics = METRICS
        Fake.seen = []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.folder = tempfile.TemporaryDirectory()
        self.key = os.path.join(self.folder.name, "key")
        Path(self.key).write_text("test-key-not-real\n")
        self.out = os.path.join(self.folder.name, "qodo.prom")
        self.state = os.path.join(self.folder.name, "state.json")

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.folder.cleanup()

    def run_once(self):
        exporter.main(["--router-url", self.url, "--router-key-file", self.key, "--dispatcher-url", self.url,
                       "--dispatcher-key-file", self.key, "--state-file", self.state, "--out", self.out])
        return Path(self.out).read_text()

    def test_models_and_dispatcher(self):
        text = self.run_once()
        self.assertIn("qodo_router_up 1", text)
        self.assertIn('qodo_model_loaded{model="qodo-review"} 0', text)
        self.assertNotIn('model="other"', text)
        self.assertIn('qodo_model_status{model="qodo-backup",status="unloaded"} 1', text)
        self.assertIn('qodo_dispatcher_requests_served_total{queue="REVIEW",priority="2"} 7', text)
        self.assertIn("# TYPE qodo_dispatcher_requests_served_total counter", text)
        self.assertNotIn("\ndispatcher_", text)
        self.assertNotIn("test-key-not-real", text)
        self.assertTrue(all(auth == "Bearer test-key-not-real" for _, auth in Fake.seen))

    def test_only_models_and_metrics_are_requested(self):
        self.run_once()
        self.assertEqual(sorted(path for path, _ in Fake.seen), ["/metrics", "/models"])

    def test_loads_and_unloads_are_counted_between_runs(self):
        self.run_once()
        Fake.statuses["qodo-review"] = "loaded"
        text = self.run_once()
        self.assertIn('qodo_model_loads_total{model="qodo-review"} 1', text)
        self.assertIn('qodo_model_loaded{model="qodo-review"} 1', text)
        Fake.statuses["qodo-review"] = "unloaded"
        Fake.statuses["qodo-backup"] = "loaded"
        text = self.run_once()
        self.assertIn('qodo_model_unloads_total{model="qodo-review"} 1', text)
        self.assertIn('qodo_model_loads_total{model="qodo-backup"} 1', text)
        text = self.run_once()
        self.assertIn('qodo_model_loads_total{model="qodo-backup"} 1', text)

    def test_files_are_readable_and_state_is_private(self):
        self.run_once()
        self.assertEqual(os.stat(self.out).st_mode & 0o777, 0o644)
        self.assertEqual(os.stat(self.state).st_mode & 0o777, 0o600)
        self.assertEqual(sorted(os.listdir(self.folder.name)), ["key", "qodo.prom", "state.json"])

    def test_router_down_keeps_the_dispatcher_part(self):
        self.run_once()
        exporter.main(["--router-url", "http://127.0.0.1:1", "--dispatcher-url", self.url, "--dispatcher-key-file", self.key,
                       "--state-file", self.state, "--out", self.out])
        text = Path(self.out).read_text()
        self.assertIn("qodo_router_up 0", text)
        self.assertNotIn("qodo_model_loaded", text)
        self.assertIn("qodo_dispatcher_up 1", text)

    def test_foreign_metrics_body_reports_down(self):
        Fake.metrics = "<html>not metrics</html>\n"
        self.assertIn("qodo_dispatcher_up 0", self.run_once())


if __name__ == "__main__":
    unittest.main()
