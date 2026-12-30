"""The second check in the dispatcher: what reaches the caller, and that a slot and a turn are always given back.

The LIGHT mock is the engine of the review model (queue REVIEW), the HEAVY mock that of the checker (queue BACKUP)."""

from __future__ import annotations

import asyncio
import json
import os
import time
import unittest
import unittest.mock

from helpers import DISP, DispatcherTestCase, build_request, chat_body, http

import second_check_stage as stage
import second_opinion

RID = "00000000-0000-4000-8000-0000000000cc"
PROMPT = "The PR code diff:\n## File: 'a.py'\n3 +x.name\n\n\nResponse (should be a valid YAML, and nothing else):\n```yaml\n"
HEAD = "```yaml\nreview:\n  relevant_tests: |\n    No\n  key_issues_to_review:\n"
TAIL = "  security_concerns: |\n    No \u00e8\n```"


def item(n, mark):
    return f"    - relevant_file: |\n        a.py\n      issue_header: |\n        Title {n}\n      issue_content: |\n        Text {n}. {mark}\n      start_line: 3\n"


def second_opinion_prompt(findings):
    earlier = json.dumps(findings, ensure_ascii=False, indent=2)
    return f"Findings from earlier reviews of this PR (JSON data):\n======\n{earlier}\n======\n- rules\n\n\n{PROMPT}"


KEPT, GONE, GONE2 = item(1, "[verdict=KEEP]"), item(2, "[verdict=DELETE]"), item(3, "[verdict=DELETE]")


class Case(DispatcherTestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        for name, value in (("MARGIN_S", 0.2), ("MIN_S", 0.1)):
            patch = unittest.mock.patch.object(stage, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.outcomes = []

    def base_config(self):
        cfg = super().base_config()
        light, heavy = cfg["queues"]["LIGHT"], cfg["queues"]["HEAVY"]
        cfg["queues"] = {"REVIEW": {**light, "models": ["qodo-review"], "exclusive_group": "gpu"},
                         "BACKUP": {**heavy, "models": ["qodo-backup"], "exclusive_group": "gpu"}}
        cfg["default_queue"] = "REVIEW"
        cfg["gpu"] = {"settings_file": os.path.join(self.tmp, "settings.json"), "probe_file": os.path.join(self.tmp, "vram.json")}
        return cfg

    def settings(self, mode="on", gpu=None, **check):
        with open(os.path.join(self.tmp, "settings.json"), "w") as f:
            json.dump({"gpu": gpu or {}, "second_check": {"mode": mode, **check}}, f)
        if self.app is not None:
            self.app.gpu._checked = 0                    # look at the file again now

    async def start(self, *items, mode="on", gpu=None, overrides=None, sink=None, **check):
        self.settings(mode, gpu, **check)
        self.light.models, self.heavy.models = {"qodo-review": "unloaded"}, {"qodo-backup": "unloaded"}
        self.light.review = HEAD + "".join(items) + TAIL
        await self.boot(overrides, light_delay=0.05, heavy_delay=0.05, sink=sink)
        await self.until(lambda: all(q.upstream.health == "ok" for q in self.app.queues.values()))
        record = self.app._record

        def keep(ctx, service_s):
            self.outcomes.append(ctx.check)
            record(ctx, service_s)
        self.app._record = keep

    def request(self, model="qodo-review", prompt=PROMPT, **extra):
        messages = [{"role": "system", "content": "You review code."}, {"role": "user", "content": prompt}]
        return json.dumps({"model": model, "messages": messages, **extra}).encode()

    async def review(self, **kw):
        r = await self.chat("qodo-review", "", body=self.request(), **kw)
        self.assertEqual(r.status, 200, r.body)
        return r

    def asked(self):
        return len(self.heavy.records)

    def outcome(self):
        o = next(x for x in reversed(self.outcomes) if x)          # other requests have none
        return (o.result, o.reason, o.comments, o.removed, o.unchecked)

    async def all_given_back(self):
        await self.until(lambda: all(not q.sched.queued() and not q.sched.in_flight_count() for q in self.app.queues.values()), what="slots")
        self.assertEqual([g.holders for g in self.app.groups.values()], [0, 0])
        self.assertEqual(sum(self.app.engine_waiting.values()) + sum(self.app.gpu_waiting.values()), 0)

    async def unchanged(self, r):
        """The answer is the one the model gave, byte for byte."""
        self.assertEqual(r.json()["choices"][0]["message"]["content"], self.light.review)
        self.assertIn(json.dumps(self.light.review).encode(), r.body, "not written again")
        await self.all_given_back()


class Verdicts(Case):
    async def test_off_asks_nobody(self):
        await self.start(GONE, mode="off")
        await self.unchanged(await self.review())
        self.assertEqual((self.asked(), self.outcomes), (0, [None]))

    async def test_measure_checks_and_posts_the_review_unchanged(self):
        await self.start(KEPT, GONE, mode="measure")
        await self.unchanged(await self.review())
        self.assertEqual((self.asked(), self.outcome()), (2, ("ran", "", 2, 1, 0)))
        self.assertGreater(self.outcomes[-1].completion_tokens, 0)

    async def test_on_removes_exactly_the_disproved_entries(self):
        await self.start(GONE, KEPT, GONE2)
        with self.assertLogs("dispatcher.second_check", "DEBUG") as logs:
            r = await self.review()
        self.assertEqual(r.json()["choices"][0]["message"]["content"], HEAD + KEPT + TAIL)
        self.assertEqual(r.json()["usage"], {"prompt_tokens": 3, "completion_tokens": 3, "total_tokens": 6})
        self.assertEqual(self.outcome(), ("ran", "", 3, 2, 0))
        self.assertEqual([x.levelname for x in logs.records if "Title" in x.getMessage()], ["DEBUG", "DEBUG"])
        self.assertEqual(self.light.unloads[0]["busy"], 0)
        self.assertLessEqual(self.light.unloads[0]["t"], self.heavy.records[0]["t0"], "the review model left the GPU first")
        await self.all_given_back()
        await self.review()
        self.assertEqual(self.heavy.unloads[0]["model"], "qodo-backup", "and the next review gets the GPU back")

    async def test_comment_keeps_every_comment_and_adds_the_view_of_the_checker(self):
        await self.start(GONE, KEPT, mode="comment")
        r = await self.review()
        text = r.json()["choices"][0]["message"]["content"]
        self.assertTrue(text.startswith(HEAD + GONE) and text.endswith(KEPT + TAIL), text)
        added = text[len(HEAD + GONE):-len(KEPT + TAIL)]
        self.assertIn("a.py\n", added)
        self.assertIn("Second opinion: probably not a problem\n", added)
        self.assertIn('the comment "Title 2" on these lines and disagrees: line 3 decides it.', added)
        self.assertIn("      start_line: 3\n", added)
        self.assertEqual(self.outcome(), ("ran", "", 2, 1, 0))
        await self.all_given_back()

    async def test_comment_changes_nothing_when_the_checker_agrees(self):
        await self.start(KEPT, mode="comment")
        await self.unchanged(await self.review())

    async def test_the_reviewer_does_not_see_the_view_of_the_checker_at_the_next_review(self):
        await self.start(KEPT, mode="comment")
        prompt = second_opinion_prompt([{"issue_header": "Title 1"}, {"issue_header": second_opinion.HEADER}])
        await self.chat("qodo-review", "", body=self.request(prompt=prompt))
        for record in (self.light.records[0], self.heavy.records[0]):
            self.assertNotIn(second_opinion.HEADER, json.dumps(record["request"]))
            self.assertIn("Title 1", json.dumps(record["request"]))

    async def test_an_empty_list_when_none_is_left(self):
        await self.start(GONE)
        r = await self.review()
        self.assertEqual(r.json()["choices"][0]["message"]["content"], HEAD[:-1] + " []\n" + TAIL)

    async def test_only_the_first_max_comments_are_checked(self):
        await self.start(GONE, GONE2, max_comments=1)
        r = await self.review()
        self.assertEqual(r.json()["choices"][0]["message"]["content"], HEAD + GONE2 + TAIL)
        self.assertEqual((self.asked(), self.outcome()), (1, ("ran", "", 2, 1, 1)))

    async def test_the_reviewer_can_check_itself_without_a_swap(self):
        await self.start(GONE, model="qodo-review")
        r = await self.review()
        self.assertEqual(r.json()["choices"][0]["message"]["content"], HEAD[:-1] + " []\n" + TAIL)
        self.assertEqual((len(self.light.records), self.asked(), self.light.unloads), (2, 0, []))
        await self.all_given_back()

    async def test_settings_are_read_again_and_a_wrong_model_is_off(self):
        await self.start(GONE, mode="off")
        await self.review()
        self.settings("on", model="nobody")
        with self.assertLogs("dispatcher.second_check", "ERROR") as logs:
            await self.unchanged(await self.review())
            await self.unchanged(await self.review())
        self.assertEqual((len(logs.records), self.asked()), (1, 0))
        self.settings("on")
        await self.review()
        self.assertEqual(self.asked(), 1)


class LeftAlone(Case):
    async def test_what_is_not_a_review_with_comments(self):
        await self.start(GONE)
        for text, outcome in (("plain words", None), ("```yaml\ncode_suggestions: []\n```", None),
                              (HEAD + GONE + "      issue_content: a: b\n" + TAIL, ("failed", "unreadable", 0, 0, 0)),
                              (HEAD[:-1] + " []\n" + TAIL, ("skipped", "no_comment", 0, 0, 0))):
            self.light.review = text
            await self.unchanged(await self.review())
            self.assertEqual(self.outcomes[-1] and self.outcome(), outcome, text)
        self.assertEqual(self.asked(), 0)

    async def test_other_queues_streams_and_other_requests(self):
        await self.start(GONE)
        self.assertEqual((await self.chat("qodo-backup", "", body=self.request("qodo-backup"))).status, 200)
        self.assertEqual((await self.chat("qodo-review", "", body=self.request(stream=True))).status, 200)
        self.assertEqual(self.asked(), 1, "only the request for the backup model itself")
        await self.unchanged(await self.chat("qodo-review", "", body=self.request(prompt="no instruction")))
        self.assertEqual(self.outcome()[:2], ("failed", "no_change"))

    async def failed(self, reason, **kw):
        await self.unchanged(await self.review(**kw))
        self.assertEqual(self.outcome()[:2], ("failed", reason))

    async def test_no_verdict_and_error_answers(self):
        await self.start(item(1, ""))
        await self.failed("no_verdict")
        self.light.review = HEAD + item(1, "[status=500]") + TAIL
        await self.failed("upstream")

    async def test_the_checker_is_not_running(self):
        await self.start(GONE)
        await self.heavy.stop()
        self.started.remove(self.heavy)
        await self.failed("upstream")

    async def test_the_review_engine_does_not_unload(self):
        await self.start(GONE, overrides={"queues": {"REVIEW": {"unload_timeout_s": 0.3}}})
        self.light.unload_mode = "stuck"
        await self.failed("engine")
        self.assertEqual(self.asked(), 0)
        self.light.unload_mode = "ok"
        await self.review()
        self.assertEqual(self.asked(), 1)

    async def test_no_room_in_the_gpu(self):
        for when, seconds in (("fail", 30), ("wait", 0.5)):
            with self.subTest(when=when):
                policy = {"qodo-backup": {"vram_mib": 20000, "when_short": when, "max_wait_s": 60, "check_interval_s": 0.05}}
                if self.app is None:
                    with open(os.path.join(self.tmp, "vram.json"), "w") as f:
                        json.dump({"time": time.time() + 50, "total_mib": 24000, "free_mib": 100,
                                   "router_mib": 0}, f)
                    await self.start(GONE, gpu=policy, max_seconds=seconds)
                else:
                    self.settings("on", policy, max_seconds=seconds)
                await self.failed("no_gpu_room")
                self.assertEqual(self.asked(), 0)

    async def test_the_checker_is_busy_longer_than_the_check_may_take(self):
        await self.start(GONE, max_seconds=0.4)
        self.light.delay = 0.3
        review = asyncio.ensure_future(self.review())
        await self.until(lambda: self.light.cur == 1)
        # holds the slot of the checker's queue and waits for the review's turn: the check must give that turn up, not wait with it
        blocker = asyncio.ensure_future(self.chat("qodo-backup", "B [delay=1.5]", client="b"))
        await self.unchanged_later(review, blocker)
        self.assertEqual((self.outcome()[:2], len(self.heavy.records)), (("failed", "busy"), 1))

    async def unchanged_later(self, review, blocker):
        r = await asyncio.wait_for(review, 8)
        self.assertEqual(r.json()["choices"][0]["message"]["content"], self.light.review)
        self.assertEqual((await asyncio.wait_for(blocker, 8)).status, 200)
        await self.all_given_back()

    async def test_too_little_time_left(self):
        await self.start(GONE, max_total_seconds=0.2)
        await self.failed("no_time")
        self.settings("on")
        await self.failed("no_time", deadline=0.3)
        self.assertEqual(self.asked(), 0)

    async def test_the_time_runs_out_between_two_comments(self):
        await self.start(GONE, item(2, "[verdict=DELETE] [delay=10]"))
        r = await self.review(deadline=1.5)
        self.assertEqual(r.json()["choices"][0]["message"]["content"], HEAD + item(2, "[verdict=DELETE] [delay=10]") + TAIL)
        self.assertLess(r.elapsed, 1.5)
        self.assertEqual(self.outcome(), ("ran", "", 2, 1, 1))
        await self.all_given_back()

    async def test_a_bug_in_the_check_does_not_reach_the_caller(self):
        await self.start(GONE)
        with unittest.mock.patch.object(stage.second_check, "judge", side_effect=RuntimeError("boom")), \
                self.assertLogs("dispatcher.second_check", "ERROR"):
            await self.failed("error")
        self.assertEqual(self.outcome(), ("failed", "error", 1, 0, 1), "how many comments there were stays known")


class CallerAndShutdown(Case):
    SLOW = item(1, "[verdict=DELETE] [delay=10]")

    async def checking(self, **kw):
        await self.start(self.SLOW)
        task = asyncio.ensure_future(self.chat("qodo-review", "", body=self.request(), **kw))
        await self.until(lambda: self.heavy.cur == 1, what="the check")
        return task

    async def released(self):
        await self.until(lambda: self.heavy.aborted, what="the checker's request to be closed")
        await self.all_given_back()
        self.assertEqual((await self.chat("qodo-backup", "N")).status, 200)

    async def test_cancel(self):
        task = await self.checking(headers={"X-Request-Id": RID})
        self.assertEqual((await http("DELETE", f"/v1/requests/{RID}", key=self.key)).status, 200)
        self.assertEqual((await asyncio.wait_for(task, 3)).status, 499)
        await self.released()
        self.assertEqual(self.outcome()[:2], ("failed", "cancelled"))

    async def test_hang_up(self):
        await self.start(self.SLOW)
        _, writer = await asyncio.open_connection("127.0.0.1", DISP)
        writer.write(build_request("POST", "/v1/chat/completions", {}, self.request(), self.key))
        await writer.drain()
        await self.until(lambda: self.heavy.cur == 1, what="the check")
        writer.close()
        await self.released()

    async def test_shutdown_sends_the_review_as_it_was(self):
        task = await self.checking()
        stopping = asyncio.ensure_future(self.app.stop())
        r = await asyncio.wait_for(task, 5)
        self.assertEqual(r.json()["choices"][0]["message"]["content"], self.light.review)
        await stopping
        self.assertEqual(self.outcome()[:2], ("failed", "shutdown"))
        self.app = None

    async def test_requests_that_wait_are_served_after_the_check(self):
        await self.start(item(1, "[verdict=DELETE] [delay=0.6]"))
        first = asyncio.ensure_future(self.review())
        await self.until(lambda: self.heavy.cur == 1)
        second = asyncio.ensure_future(self.review(client="b"))
        backup = asyncio.ensure_future(self.chat("qodo-backup", "", body=chat_body("qodo-backup", "other"), client="d"))
        await asyncio.wait_for(asyncio.gather(first, second, backup), 10)
        self.assertEqual(backup.result().status, 200)
        for a in self.light.records:
            for b in self.heavy.records:
                self.assertFalse(a["t0"] < b["t1"] and b["t0"] < a["t1"], "the two engines never work at once")
        await self.all_given_back()


if __name__ == "__main__":
    unittest.main()
