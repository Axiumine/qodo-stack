"""The dashboard file is what build_dashboard.py makes, and the panels that must not be empty or wrong are built the way they should be."""
import contextlib
import io
import json
import re
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "receiver"))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "dispatcher"))
import build_dashboard  # noqa: E402
import check_queries  # noqa: E402
import metrics as dispatcher_metrics  # noqa: E402
import qodo_webhook_receiver as receiver  # noqa: E402

DASHBOARD = json.loads((ROOT / "dashboards" / "qodo.json").read_text())


def panel(title):
    found = [p for p in DASHBOARD["panels"] if p["title"] == title]
    assert len(found) == 1, (title, len(found))
    return found[0]


def expressions(p):
    return [t["expr"] for t in p["targets"]]


class DashboardTest(unittest.TestCase):
    def test_the_file_is_what_the_script_makes(self):
        self.assertEqual(json.loads(json.dumps(build_dashboard.build())), DASHBOARD, "run python3 build_dashboard.py and commit dashboards/qodo.json")

    def test_the_file_for_grafana_com_is_what_the_script_makes_and_asks_for_the_database(self):
        text = (ROOT / "dashboards" / "qodo-grafana-com.json").read_text()
        shared = json.loads(text)
        self.assertEqual(json.loads(json.dumps(build_dashboard.shared(build_dashboard.build()))), shared, "run python3 build_dashboard.py and commit")
        self.assertNotIn('"qodo-pg"', text)
        self.assertEqual([i["name"] for i in shared["__inputs"]], ["DS_QODO_PG"])
        self.assertEqual(set(re.findall(r"\$\{(DS_[A-Z_]+)\}", text)), {"DS_QODO_PG"})
        required = {r["id"] for r in shared["__requires"]}
        self.assertTrue({p["type"] for p in shared["panels"]} - {"row"} <= required)

    def test_a_dashboard_edited_in_grafana_can_be_saved(self):
        self.assertIn("allowUiUpdates: true", (ROOT / "deploy" / "grafana-provider.yaml").read_text())

    def test_every_repository_is_listed_from_the_dispatcher_not_from_the_webhook(self):
        p = panel("Last request of each repository")
        self.assertEqual(len(p["targets"]), 2)
        for expr in expressions(p):
            self.assertIn("qodo_dispatcher_client_last_request_timestamp_seconds", expr)
            self.assertNotIn("qodo_github", expr)
            self.assertIn('"ci:(.*)"', expr)                                            # the repository without the ci: prefix
            self.assertIn("[$__range]", expr)                                           # a repository seen earlier in the range, before a restart, stays
        self.assertEqual(p["transformations"][0]["options"]["byField"], "repository")
        self.assertEqual(p["options"]["sortBy"], [{"displayName": "age", "desc": False}])      # the most recent first

    def test_failure_counts_show_0_when_nothing_failed(self):
        for title in ("Failed", "Cancelled", "Failed, main model", "Failed, backup"):
            for expr in expressions(panel(title)):
                self.assertTrue(expr.endswith(" or vector(0)"), (title, expr))

    def test_the_latest_reviews_link_to_the_pull_request_and_every_column_can_be_filtered(self):
        p = panel("Latest reviews")
        self.assertTrue(p["fieldConfig"]["defaults"]["custom"]["filterable"])
        link, hidden = p["fieldConfig"]["overrides"]
        self.assertEqual(link["matcher"], {"id": "byName", "options": "PR"})
        self.assertEqual(link["properties"][0]["value"][0]["url"], 'https://github.com/${__data.fields["link repository"]}/pull/${__value.raw}')
        self.assertEqual(hidden["matcher"], {"id": "byName", "options": "link repository"})
        self.assertEqual(hidden["properties"], [{"id": "custom.hideFrom.viz", "value": True}])
        self.assertIn('repo AS "link repository"', p["targets"][0]["rawSql"])

    def test_the_queued_reviews_are_the_unfinished_review_jobs_whatever_the_time_range(self):
        p = panel("Queued reviews")
        query = p["targets"][0]["rawSql"]
        for part in ("FROM qodo.github_runs", "job_id IS NOT NULL", "job_completed_at IS NULL", "conclusion IS NULL", "interval '6 hours'"):
            self.assertIn(part, query)
        self.assertNotIn("$__timeFilter", query)
        self.assertEqual(p["fieldConfig"]["overrides"][:2], panel("Latest reviews")["fieldConfig"]["overrides"])          # the same PR link

    def test_every_column_of_the_latest_reviews_can_be_hidden(self):
        p = panel("Latest reviews")
        self.assertEqual(p["transformations"], [{"id": "filterFieldsByName", "options": {"byVariable": True, "exclude": {"variable": "$hide_columns"}}}])
        variable, = [v for v in DASHBOARD["templating"]["list"] if v["name"] == "hide_columns"]
        offered = variable["query"].split(",")
        self.assertEqual(variable["current"]["value"], offered[:1])                                  # nothing hidden at first
        shown = re.findall(r'AS "([^"]+)"', p["targets"][0]["rawSql"])
        self.assertEqual(offered[1:], [name for name in shown if name != "link repository"])         # the repository too: the link has its own copy

    def test_the_queue_panel_says_what_it_counts(self):
        p = panel("Queued jobs")
        self.assertEqual(expressions(p), ["sum(qodo_github_jobs_queued)"])
        self.assertIn("whole organisation", p["description"])
        self.assertNotIn("polled", p["description"].lower())

    def test_waiting_for_a_runner_is_the_live_queue_of_the_pr_agent_label_and_its_wait_histogram(self):
        self.assertEqual(expressions(panel("Waiting for a runner")), ['sum(qodo_github_jobs_queued{label="pr-agent"})'])
        wait = expressions(panel("Wait for a runner (label pr-agent)"))
        self.assertEqual(len(wait), 3)
        for expr in wait[:2]:
            self.assertIn('qodo_github_job_queue_wait_seconds_sum{label="pr-agent"}', expr)
            self.assertIn('qodo_github_job_queue_wait_seconds_count{label="pr-agent"}', expr)
        self.assertEqual(wait[2], 'max(qodo_github_oldest_queued_seconds{label="pr-agent"})')

    def test_speeds_times_and_waits_come_from_sum_and_count_not_from_the_histogram_steps(self):
        panels = {"Generation and prompt speed, median": ("decode_tokens_per_second", "prefill_tokens_per_second"),
                  "Time at the model, median and 95th percentile": ("service_seconds", "service_seconds"),
                  "Wait in the queue, 95th percentile": ("queue_wait_seconds",)}
        for title, metrics in panels.items():
            for expr, metric in zip(expressions(panel(title)), metrics, strict=True):
                self.assertIn(f"qodo_dispatcher_{metric}_sum offset 15s", expr)
                self.assertIn(f"qodo_dispatcher_{metric}_count offset 15s", expr)
                self.assertIn("[1h:15s]", expr)                                         # the subquery step is the offset: each request once
                self.assertNotIn("_bucket", expr)
        self.assertNotIn("histogram_quantile", json.dumps(DASHBOARD))

    def test_the_results_come_from_the_receiver_and_never_count_skipped_runs(self):
        for title in ("Reviews", "Success rate", "Failed", "Cancelled", "Finished runs by result"):
            for expr in expressions(panel(title)):
                self.assertIn("qodo_github_review_runs_total", expr)
                self.assertNotIn("skipped", expr)

    def test_the_average_run_time_of_the_reviews_is_the_run_time_histogram_of_the_pr_agent_label(self):
        run_time = [p for p in DASHBOARD["panels"] if p["title"] == "Average run time" and p["datasource"]["type"] == "prometheus"]
        self.assertEqual(len(run_time), 1)
        self.assertEqual(expressions(run_time[0]), ['sum(increase(qodo_github_job_run_seconds_sum{label="pr-agent"}[$__range])) / '
                                                    'sum(increase(qodo_github_job_run_seconds_count{label="pr-agent"}[$__range]))'])

    def test_every_github_metric_of_the_dashboard_is_one_the_receiver_makes(self):
        known = {name: kind for name, kind, _ in receiver.FAMILIES}
        used = set()
        for p in DASHBOARD["panels"]:
            for target in p.get("targets", []):
                used |= set(re.findall(r"qodo_github_[a-z_]+", target.get("expr", "")))
        self.assertTrue(used)
        for name in used:
            stem = re.sub(r"_(bucket|sum|count)$", "", name)
            self.assertIn(stem if known.get(stem) == "histogram" else name, known, f"{name} is not a metric of the webhook receiver")

    def test_nothing_in_the_dashboard_still_depends_on_the_retired_github_exporter(self):
        text = json.dumps(DASHBOARD)
        for old in ("qodo_github_up", "qodo_github_runs_queued", "qodo_github_reviews_total", "qodo_github_review_seconds", "qodo_github_runs_in_progress",
                    "QODO_GITHUB_REPOS", "polled", "GitHub exporter"):
            self.assertNotIn(old, text)

    def test_skipped_runs_are_left_out_of_the_review_queries(self):
        queries = [t["rawSql"] for p in DASHBOARD["panels"] for t in p.get("targets", []) if "FROM qodo.reviews" in t.get("rawSql", "")]
        self.assertGreaterEqual(len(queries), 7)
        for query in queries:
            self.assertIn("conclusion <> 'skipped'", query)

    def test_the_problems_are_whole_events(self):
        queries = list(expressions(panel("Problems")))
        self.assertEqual(len(queries), 6)
        for expr in queries:
            self.assertTrue(expr.startswith("floor(sum") and expr.endswith(") > 0"), expr)

    def test_panels_that_are_empty_by_design_say_so(self):
        self.assertIn("nothing went wrong", panel("Problems")["description"])
        self.assertEqual(panel("Time spent waiting for room")["fieldConfig"]["defaults"]["noValue"], "no request has had to wait yet")
        self.assertEqual(panel("Second model")["fieldConfig"]["defaults"]["noValue"], "none needed yet")

    def test_the_second_check_shows_share_checked_comments_disproved_time_added_and_failures(self):
        checked, = expressions(panel("Reviews checked"))
        self.assertIn('result="ran"', checked)
        self.assertIn('result!="skipped"', checked)                     # a review without comments has nothing to check
        removed, = expressions(panel("Comments disproved"))
        self.assertIn('verdict="removed"', removed)
        for expr, q in zip(expressions(panel("Time added by the second check, median and 95th percentile")), ("0.5,", "0.95,"), strict=True):
            self.assertIn(q, expr)
            self.assertIn("qodo_dispatcher_second_check_seconds_sum offset 15s", expr)
        for expr in expressions(panel("Checks failed")) + expressions(panel("Second check failures")):
            self.assertIn('result="failed"', expr)

    def test_every_dispatcher_metric_of_the_dashboard_is_one_the_dispatcher_makes(self):
        used = set()
        for p in DASHBOARD["panels"]:
            for target in p.get("targets", []):
                used |= set(re.findall(r"qodo_dispatcher_[a-z_]+", target.get("expr", "")))
        for name in used:
            family = name.removeprefix("qodo_")
            stem = re.sub(r"_(bucket|sum|count)$", "", family)
            self.assertIn(stem if dispatcher_metrics.FAMILIES.get(stem, ("",))[0] == "histogram" else family, dispatcher_metrics.FAMILIES, name)

    def test_check_queries_finds_the_metrics_the_dashboard_reads_on_a_receiver(self):
        self.assertEqual(check_queries.github_metrics(), {"qodo_github_review_runs_total", "qodo_github_jobs_queued", "qodo_github_jobs_in_progress",
                                                          "qodo_github_oldest_queued_seconds", "qodo_github_job_queue_wait_seconds", "qodo_github_job_run_seconds"})
        state = receiver.State()
        server = receiver.Server(("127.0.0.1", 0), receiver.MetricsHandler)
        server.app = receiver.App(state)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertTrue(check_queries.check_receiver(f"http://127.0.0.1:{server.server_address[1]}"))
        self.assertIn("absent  qodo_github_review_runs_total", out.getvalue())          # a counter exists after the first event of a repository
        self.assertNotIn("absent  qodo_github_jobs_queued", out.getvalue())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(check_queries.check_receiver("http://127.0.0.1:1"))


if __name__ == "__main__":
    unittest.main()
