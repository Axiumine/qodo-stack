"""What the second check leaves behind: the Prometheus counters and the columns of the request log. Numbers only."""

from __future__ import annotations

import json
import unittest
import uuid

from helpers import FakeSink
from test_second_check import GONE, GONE2, KEPT, Case, item

from audit import CHECK_COLUMNS, INSERT_SQL, REQUEST_CHECK_SQL, REQUEST_COLUMNS, REQUEST_SQL, PgSink, make_request_row


def series(name, **labels):
    return name + "{" + ",".join(f'{k}="{v}"' for k, v in labels.items()) + "}"


class Records(Case):
    async def recorded(self, *items, mode="on", **kw):
        self.sink = FakeSink()
        self.settings(mode)
        await self.start(*items, mode=mode, sink=self.sink, overrides={"audit": {"request_log": True}}, **kw)

    async def row(self, client):
        await self.until(lambda: self.sink.find_request(client_id=client), what="the request-log row")
        return self.sink.find_request(client_id=client)[0]

    async def test_metrics_and_the_row_of_a_checked_review(self):
        await self.recorded(GONE, KEPT, GONE2)
        before = await self.metrics()
        ran = series("dispatcher_second_check_total", mode="on", result="ran", reason="")
        self.assertEqual(before[ran], 0, "the series is there before the first check")
        await self.review(client="one")
        row, m = await self.row("one"), await self.metrics()
        self.assertEqual(m[ran], 1)
        for verdict, n in (("kept", 1), ("removed", 2), ("unchecked", 0)):
            self.assertEqual(m[series("dispatcher_second_check_comments_total", mode="on", verdict=verdict)], n, verdict)
        for direction in ("prompt", "completion"):
            self.assertEqual(m[series("dispatcher_second_check_tokens_total", mode="on", direction=direction)], 9)
        self.assertEqual(m[series("dispatcher_second_check_seconds_count", mode="on")], 1)
        self.assertEqual({k: row[k] for k in CHECK_COLUMNS if k != "second_check_ms"},
                         {"second_check_mode": "on", "second_check_result": "ran", "second_check_reason": None, "comments_before": 3,
                          "comments_kept": 1, "comments_removed": 2, "checker_prompt_tokens": 9, "checker_completion_tokens": 9})
        self.assertGreater(row["second_check_ms"], 0)
        self.assertLessEqual(row["second_check_ms"], row["ran_ms"] + 1)
        self.assertNotIn("Text 1", json.dumps(self.sink.requests) + str(m), "never the text of a comment")
        PgSink.statement(row)

    async def test_a_comment_without_a_verdict_counts_as_neither_kept_nor_removed(self):
        await self.recorded(GONE, KEPT, item(3, "no verdict here"))
        await self.review(client="part")
        row, m = await self.row("part"), await self.metrics()
        self.assertEqual((row["comments_before"], row["comments_kept"], row["comments_removed"]), (3, 1, 1))
        for verdict in ("kept", "removed", "unchecked"):
            self.assertEqual(m[series("dispatcher_second_check_comments_total", mode="on", verdict=verdict)], 1, verdict)

    async def test_a_skipped_check_takes_no_time_and_other_requests_have_no_columns(self):
        await self.recorded(mode="measure")
        self.light.review = "review:\n  key_issues_to_review: []\n"
        await self.review(client="empty")
        self.assertEqual((await self.row("empty"))["second_check_reason"], "no_comment")
        await self.chat("qodo-backup", "hello", client="plain")
        self.assertNotIn("second_check_mode", await self.row("plain"))
        m = await self.metrics()
        self.assertEqual(m[series("dispatcher_second_check_total", mode="measure", result="skipped", reason="no_comment")], 1)
        self.assertNotIn(series("dispatcher_second_check_seconds_count", mode="measure"), m)


class Statements(unittest.TestCase):
    CHECK = {"second_check_mode": "on", "second_check_result": "ran", "second_check_reason": None, "second_check_ms": 5, "comments_before": 2,
             "comments_kept": 1, "comments_removed": 1, "checker_prompt_tokens": 10, "checker_completion_tokens": 3}

    def row(self, **kw):
        return make_request_row(uuid.uuid4(), "c", "REVIEW", enqueued_at=1.0, **kw)

    def test_only_a_checked_review_uses_the_new_columns(self):
        self.assertEqual(PgSink.statement(self.row())[0], REQUEST_SQL)
        sql, params = PgSink.statement(self.row(check=self.CHECK))
        self.assertEqual((sql, len(params)), (REQUEST_CHECK_SQL, len(REQUEST_COLUMNS) + len(CHECK_COLUMNS)))
        self.assertEqual(dict(zip(CHECK_COLUMNS, params[len(REQUEST_COLUMNS):])), self.CHECK)
        sql, params = PgSink.statement(self.row(check=self.CHECK), check_columns=False)
        self.assertEqual((sql, len(params)), (REQUEST_SQL, len(REQUEST_COLUMNS)))
        self.assertNotEqual(sql, INSERT_SQL)

    def test_a_wrong_value_is_refused(self):
        for bad in ({"comments_before": "2"}, {"second_check_mode": 1}, {"second_check_ms": True}):
            with self.assertRaises(TypeError, msg=str(bad)):
                PgSink.statement(self.row(check={**self.CHECK, **bad}))


if __name__ == "__main__":
    unittest.main()
