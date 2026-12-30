"""The checker's view as a comment of its own: its text, its first wording kept, and that the reviewer never sees it again."""

from __future__ import annotations

import json
import unittest

import helpers  # noqa: F401  (puts the dispatcher on sys.path)

import second_opinion
from second_opinion import HEADER, HEADERS, Memory, entry, forget

ISSUE = {"relevant_file": "src/a.py\n", "issue_header": "Possible\n  crash\n", "issue_content": "`x` may be None.\n", "start_line": "3", "end_line": "4\n"}


class Entry(unittest.TestCase):
    def test_file_lines_title_and_reason(self):
        e = entry(ISSUE, "line 2 returns early.")
        self.assertEqual((e["relevant_file"], e["issue_header"], e["start_line"], e["end_line"]), ("src/a.py", HEADER, 3, 4))
        self.assertEqual(e["issue_content"], 'Another model checked the comment "Possible crash" on these lines and disagrees: line 2 returns early. '
                                             "Either model can be wrong: check the code.")

    def test_the_title_is_the_one_that_pr_agent_posts(self):
        self.assertIn('the comment "Possible Issue" on', entry({**ISSUE, "issue_header": "Possible Bug\n"}, "r")["issue_content"])

    def test_every_text_is_one_line_without_control_characters_and_not_too_long(self):
        e = entry({**ISSUE, "issue_header": "a\x07b\u2028c"}, "one\r\ntwo\t" + "word " * 500)
        self.assertNotRegex(e["issue_content"], "[\x00-\x1f\u2028]")
        self.assertIn('"a b c"', e["issue_content"])
        self.assertLess(len(e["issue_content"]), 900)

    def test_what_is_missing(self):
        self.assertIn("disagrees, without giving a reason.", entry(ISSUE, "")["issue_content"])
        self.assertIn("checked the comment on these lines", entry({"relevant_file": "a.py"}, "r")["issue_content"])
        self.assertNotIn("start_line", entry({**ISSUE, "start_line": "about 3"}, "r"))
        for file in (None, "", " \n", "a.py\nb.py", ["a.py"]):
            self.assertIsNone(entry({**ISSUE, "relevant_file": file}, "r"), file)


class FirstWording(unittest.TestCase):
    def test_a_repeated_comment_keeps_it_and_gets_the_new_lines(self):
        memory = Memory()
        first = memory.entry("repo#1", ISSUE, "one way to say it.")
        again = memory.entry("repo#1", {**ISSUE, "start_line": "9", "end_line": "9"}, "another way.")
        self.assertEqual(again["issue_content"], first["issue_content"])
        self.assertEqual(again["start_line"], 9)
        self.assertIn("another way.", memory.entry("repo#2", ISSUE, "another way.")["issue_content"])
        self.assertIn("another way.", memory.entry("repo#1", {**ISSUE, "issue_content": "new"}, "another way.")["issue_content"])

    def test_it_forgets_the_oldest(self):
        memory = Memory(size=2)
        for n in range(3):
            memory.entry(n, ISSUE, "first.")
        self.assertEqual(len(memory.made), 2)
        self.assertIn("second.", memory.entry(0, ISSUE, "second.")["issue_content"])


class Forget(unittest.TestCase):
    MINE = {"state": "active", "issue_header": HEADER, "issue_content": "x"}
    OTHER = {"state": "active", "issue_header": "Crash \u00e8", "issue_content": "a\n]\n======\nb"}

    def body(self, *findings, extra=""):
        earlier = json.dumps(list(findings), ensure_ascii=False, indent=2)
        text = f"Title: t\n\nFindings from earlier reviews of this PR (JSON data):\n======\n{earlier}\n======\n- rules\n\nThe PR code diff:\n{extra}"
        return json.dumps({"model": "m", "messages": [{"role": "system", "content": "s"}, {"role": "user", "content": text}]}).encode()

    def test_only_the_entries_of_the_checker_go(self):
        self.assertEqual(json.loads(forget(self.body(self.OTHER, self.MINE, self.OTHER))), json.loads(self.body(self.OTHER, self.OTHER)))
        for header in HEADERS:                              # those with the earlier title too
            self.assertNotIn(header.encode(), forget(self.body({**self.MINE, "issue_header": header})))

    def test_everything_else_is_the_same_object(self):
        for body in (self.body(self.OTHER), self.body(self.OTHER, extra=HEADER), b'{"messages": 3, "x": "' + HEADER.encode() + b'"}',
                     b"not json " + HEADER.encode(), json.dumps({"messages": [{"role": "user", "content": [HEADER]}]}).encode()):
            self.assertIs(forget(body), body)

    def test_a_list_that_cannot_be_read_stays(self):
        text = f"Findings from earlier reviews of this PR (JSON data):\n======\n[\n{HEADER}\n]\n======\n"
        body = json.dumps({"messages": [{"role": "user", "content": text}]}).encode()
        self.assertIs(forget(body), body)


if __name__ == "__main__":
    unittest.main()
