"""The requests of the second check: what the checker is asked, and what counts as a verdict."""

from __future__ import annotations

import json
import unittest

from helpers import LIGHT_PORT
from mock_upstream import MockUpstream

import second_check
from upstream import Upstream

PROMPT = ("Title: 'x'\n\nThe PR code diff:\n======\n## File: 'a.py'\n__new hunk__\n3 +def f(x): return x.name\n======\n\n\n"
          "Response (should be a valid YAML, and nothing else):\n```yaml\n")
MESSAGES = [{"role": "system", "content": "You review code."}, {"role": "user", "content": PROMPT}]
CHANGE = PROMPT.split("\n\n\nResponse")[0]
ISSUE = {"relevant_file": "`a.py`\n", "issue_header": "Possible\n  crash\n", "issue_content": "`x` may be None.  \nSee line 3.\n",
         "start_line": "3", "end_line": "4"}


class Question(unittest.TestCase):
    def test_the_change_is_the_user_message_without_the_output_instruction(self):
        self.assertEqual(second_check.change_text(MESSAGES), CHANGE)
        quoting = PROMPT.replace("x.name", "x.name  # \nResponse (should be a valid YAML, and nothing else):")
        self.assertIn("+def f", second_check.change_text([{"role": "user", "content": quoting}]))
        for messages in (None, [], [{"role": "system", "content": PROMPT}], [{"role": "user", "content": "no instruction here"}],
                         [{"role": "user", "content": [{"type": "text", "text": PROMPT}]}]):
            self.assertIsNone(second_check.change_text(messages), messages)

    def test_the_layout_is_the_measured_one(self):
        self.assertEqual(second_check.question("CHANGE", ISSUE),
                         "CHANGE\n\n=== THE COMMENT TO CHECK ===\nfile: a.py\nlines: 3-4\ntitle: Possible crash\n`x` may be None.\nSee line 3.\n"
                         "=== END OF THE COMMENT ===")
        self.assertIn("file: (not given)\nlines: not given\ntitle: (none)\n(none)\n", second_check.question("c", {}))
        self.assertIn("lines: 7\n", second_check.question("c", {"start_line": "7", "end_line": "?"}))
        body = json.loads(second_check.request_body("m", "c", ISSUE, 100))
        self.assertEqual((body["model"], body["max_tokens"], body["temperature"], body["cache_prompt"]), ("m", 100, 0.2, True))
        self.assertEqual(body["reasoning_budget_tokens"], 66, "a third of the tokens stays for the answer")
        self.assertIn("verdict", body["reasoning_budget_message"])
        body = json.loads(second_check.request_body("m", "c", ISSUE, second_check.MAX_TOKENS))
        self.assertEqual((body["max_tokens"], body["reasoning_budget_tokens"]), (6000, 4000), "as measured offline")
        self.assertEqual(body["messages"][0], {"role": "system", "content": second_check.SYSTEM})


class Judge(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.mock = MockUpstream(LIGHT_PORT, "k" * 32, delay=0.01)
        await self.mock.start()
        self.upstream = Upstream("BACKUP", "127.0.0.1", LIGHT_PORT, None, 2)
        self.upstream.client.key = "k" * 32

    async def asyncTearDown(self):
        await self.mock.stop()

    async def judge(self, *contents, timeout=5):
        tally = second_check.Tally()
        await second_check.judge(self.upstream, "m", "c", [{"issue_content": c} for c in contents], tally, 100, timeout)
        return tally

    async def test_one_request_per_comment_and_its_verdict(self):
        tally = await self.judge("one [verdict=delete]", "two [verdict=KEEP]", "three [verdict=DELETE]")
        self.assertEqual(tally.verdicts, {0: "DELETE", 1: "KEEP", 2: "DELETE"})
        self.assertEqual(tally.deleted, {0, 2})
        self.assertEqual(tally.reasons[0], "line 3 decides it.")
        self.assertEqual((tally.prompt_tokens, tally.completion_tokens, tally.error), (9, 9, None))
        self.assertEqual(len(self.mock.records), 3)
        self.assertNotIn("two", self.mock.records[0]["request"]["messages"][1]["content"])

    async def test_no_verdict_and_a_cut_answer_keep_the_comment(self):
        tally = await self.judge("no verdict", "cut [verdict=DELETE] [finish=length]", "other [verdict=MAYBE]")
        self.assertEqual((tally.verdicts, tally.error), ({}, "no_verdict"))
        self.assertEqual(tally.reasons, {})

    async def test_an_error_answer_keeps_that_comment_only(self):
        tally = await self.judge("bad [status=500]", "good [verdict=DELETE]")
        self.assertEqual((tally.verdicts, tally.error), ({1: "DELETE"}, "upstream"))

    async def test_too_slow_stops_and_keeps_what_was_found(self):
        tally = await self.judge("a [verdict=DELETE]", "b [verdict=DELETE] [delay=5]", "c [verdict=DELETE]", timeout=0.5)
        self.assertEqual((tally.verdicts, tally.error), ({0: "DELETE"}, "timeout"))
        self.assertEqual(len(self.mock.records), 2)

    async def test_no_server(self):
        await self.mock.stop()
        with self.assertLogs("dispatcher.second_check", "WARNING"):
            tally = await self.judge("a [verdict=DELETE]", "b [verdict=DELETE]")
        self.assertEqual((tally.verdicts, tally.error), ({}, "upstream"))
        await self.mock.start()


if __name__ == "__main__":
    unittest.main()
