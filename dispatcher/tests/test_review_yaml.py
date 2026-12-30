"""Reading PR-Agent's review YAML and removing comments from it. The last class compares with PyYAML when it is installed."""

from __future__ import annotations

import random
import unittest

import helpers  # noqa: F401  (puts the dispatcher on sys.path)

import review_yaml
from review_yaml import looks_like_review, read

try:
    import yaml
except ImportError:                                  # the dispatcher itself never needs it
    yaml = None

A = """    - relevant_file: |
        src/a.py
      issue_header: |
        Possible crash
      issue_content: |
        `x` may be None here.

        See "load()": it returns early.
      start_line: 3
      end_line: 4
      existing_code: |
        def f(x):
        \treturn x.name   # tab kept
"""
B = """    - relevant_file: "src/b.py"
      issue_header: "Wrong \\"sum\\""
      issue_content: "The total is computed
        twice, so it's wrong."
      start_line: 10
      end_line: 10
"""
C = """    - relevant_file: src/c.py
      issue_header: 'It''s unbounded'
      issue_content: >-
        The loop never
        ends.

      start_line: 7
"""
TOP = "```yaml\nreview:\n  estimated_effort_to_review_[1-5]: 3\n  relevant_tests: |\n    No\n  key_issues_to_review:\n"
END = "  security_concerns: |\n    No\n```"
THREE = TOP + A + B + C + END


class Read(unittest.TestCase):
    def test_the_entries_and_their_values(self):
        issues = read(THREE).issues
        self.assertEqual([i["relevant_file"] for i in issues], ["src/a.py\n", "src/b.py", "src/c.py"])
        self.assertEqual(issues[0]["issue_content"], '`x` may be None here.\n\nSee "load()": it returns early.\n')
        self.assertEqual(issues[0]["existing_code"], "def f(x):\n\treturn x.name   # tab kept\n")
        self.assertEqual((issues[1]["issue_header"], issues[1]["issue_content"]), ('Wrong "sum"', "The total is computed twice, so it's wrong."))
        self.assertEqual((issues[2]["issue_header"], issues[2]["issue_content"], issues[2]["start_line"]), ("It's unbounded", "The loop never ends.", "7"))

    def test_fences_that_are_not_paired(self):
        body = THREE[len("```yaml\n"):-len("\n```")]
        for text in (body, body + "\n```", "```yaml\n" + body, "```\n" + body + "\n```\n"):
            self.assertEqual(len(read(text).issues), 3, text[-30:])

    def test_an_empty_list_and_entries_at_the_column_of_their_key(self):
        self.assertEqual(read(TOP[:-1] + " []\n" + END).issues, [])
        flat = "review:\n  key_issues_to_review:\n  - issue_header: a\n    issue_content: b\n      goes on\n  - issue_header: c\n  x: y\n"
        r = read(flat)
        self.assertEqual(r.issues, [{"issue_header": "a", "issue_content": "b goes on"}, {"issue_header": "c"}])
        self.assertEqual(r.without({0}), "review:\n  key_issues_to_review:\n  - issue_header: c\n  x: y\n")

    def test_what_is_not_read(self):
        def item(line):
            return "review:\n  key_issues_to_review:\n    - issue_header: x\n" + line + "\n"
        for text in ("just words", "description: x", "review: |\n  key_issues_to_review:\n", "review:\n  key_issues_to_review: |\n    []\n",
                     "review:\n  key_issues_to_review:\n    - a plain entry\n", item("      issue_content: a: b"),
                     item('      issue_content: "not closed'), item('      issue_content: "a" b'), item("      issue_content: &x a"),
                     item("      issue_content: [a]"), item("      issue_header: twice"), item("      issue_content: |\n    less indented"),
                     item("\tissue_content: x"), item("      issue_content: x # comment"), item("      issue_content: x\r"),
                     item("      issue_content: x\u2028"), "Here is the review:\n" + THREE, THREE + "\nDone."):
            with self.subTest(text=text[-60:]):
                self.assertIsNone(read(text))

    def test_what_is_meant_to_be_a_review(self):
        self.assertTrue(looks_like_review("```yaml\nreview:\n  key_issues_to_review:\n    - a: b: c\n"))
        self.assertFalse(looks_like_review("```yaml\ncode_suggestions:\n  - a: b\n"))
        self.assertFalse(looks_like_review("The review: key_issues_to_review is empty."))


class Remove(unittest.TestCase):
    def test_exactly_the_entry_goes_and_every_other_character_stays(self):
        review = read(THREE)
        self.assertEqual(review.without({0}), TOP + B + C + END)
        self.assertEqual(review.without({1}), TOP + A + C + END)
        self.assertEqual(review.without({2}), TOP + A + B + END)
        self.assertEqual(review.without({0, 2}), TOP + B + END)
        self.assertEqual(review.without(set()), THREE)

    def test_when_none_is_left_the_list_is_empty(self):
        self.assertEqual(read(THREE).without({0, 1, 2}), TOP[:-1] + " []\n" + END)

    def test_the_last_entry_of_a_text_that_ends_with_it(self):
        text = "review:\n  key_issues_to_review:\n    - a: |\n        x\n    - a: |\n        y"
        self.assertEqual(read(text).without({1}), "review:\n  key_issues_to_review:\n    - a: |\n        x\n")
        self.assertEqual(read(text).without({0, 1}), "review:\n  key_issues_to_review: []\n")

    def test_blank_lines_that_belong_to_a_kept_value_stay(self):
        text = "review:\n  key_issues_to_review:\n    - a: |+\n        x\n\n    - a: y\n  z: 1\n"
        self.assertEqual(read(text).without({1}), "review:\n  key_issues_to_review:\n    - a: |+\n        x\n\n  z: 1\n")

    def test_a_position_that_is_not_there(self):
        self.assertIsNone(read(THREE).without({3}))

    def test_a_result_that_reads_differently_is_given_up(self):
        review = read(THREE)
        review._spans[1] = (review._spans[1][0], review._spans[1][1] - 1)          # as if the reader had cut an entry short
        self.assertIsNone(review.without({1}))


class Add(unittest.TestCase):
    NEW = {"relevant_file": "src/a.py", "issue_header": "It: #1", "issue_content": "- \"x\": it's 'y' # |", "start_line": 3}
    TEXT = """    - relevant_file: |
        src/a.py
      issue_header: |
        It: #1
      issue_content: |
        - "x": it's 'y' # |
      start_line: 3
"""

    def test_the_entry_follows_its_comment_and_every_other_character_stays(self):
        review = read(THREE)
        self.assertEqual(review.with_entries({0: self.NEW}), TOP + A + self.TEXT + B + C + END)
        self.assertEqual(review.with_entries({1: self.NEW, 2: self.NEW}), TOP + A + B + self.TEXT + C + self.TEXT + END)
        self.assertEqual(review.with_entries({}), THREE)

    def test_it_reads_back_as_text(self):
        again = read(read(THREE).with_entries({1: self.NEW})).issues
        self.assertEqual((len(again), again[2]["issue_content"], again[2]["start_line"]), (4, "- \"x\": it's 'y' # |\n", "3"))
        self.assertEqual(again[:2] + again[3:], read(THREE).issues)

    @unittest.skipUnless(yaml, "PyYAML is not installed")
    def test_pyyaml_reads_the_same(self):
        out = yaml.safe_load("".join(review_yaml._unfence(read(THREE).with_entries({2: self.NEW}))[1]))
        self.assertEqual(out["review"]["key_issues_to_review"][3], {**{k: f"{v}\n" for k, v in self.NEW.items()}, "start_line": 3})

    def test_what_cannot_be_added_safely(self):
        self.assertIsNone(read(THREE).with_entries({3: self.NEW}))
        self.assertIsNone(read(THREE).with_entries({0: {"issue_content": "two\nlines"}}))
        self.assertIsNone(read("review:\n  key_issues_to_review:\n    - a: y").with_entries({0: self.NEW}), "the last line has no end")


@unittest.skipUnless(yaml, "PyYAML is not installed")
class AsPyYaml(unittest.TestCase):
    """Whatever this reader accepts, PyYAML reads the same, and after a removal too. Random damage to the text of a review."""

    PIECES = (" ", "  ", "\n", "- ", ": ", " #", "#", '"', "'", "|", ">", "|-", "|+", "|2", "[", "]", "{}", "&a ", "*a", "!x ", "%", "@", "? ",
              "\t", "\\", "---", "...", "a", "null", "\n\n", "\n      ", "\n        ", "key: ", "\\\n", "\\x41")

    def damaged(self, rng, text):
        for _ in range(rng.randint(1, 5)):
            p, k = rng.randrange(len(text) + 1), rng.random()
            lines = text.split("\n")
            j = rng.randrange(len(lines))
            if k < 0.4:
                text = text[:p] + rng.choice(self.PIECES) + text[p:]
            elif k < 0.6:
                text = text[:p] + text[p + rng.randint(1, 3):]
            elif k < 0.75:
                lines[j] = " " * rng.randint(0, 9) + lines[j].lstrip(" ")
                text = "\n".join(lines)
            else:
                lines.insert(j, rng.choice(["", " ", "          ", "  x: y", "    - z: 1", "  - |", lines[rng.randrange(len(lines))]]))
                text = "\n".join(lines)
        return text

    def test_damaged_reviews(self):
        def load(text):
            return yaml.load("".join(review_yaml._unfence(text)[1]), Loader=yaml.BaseLoader)
        rng, accepted = random.Random(7), 0
        for _ in range(6000):
            text = self.damaged(rng, THREE)
            review = read(text)
            if review is None:
                continue
            accepted += 1
            want = load(text)
            self.assertEqual(review._doc, want, repr(text))
            if review.issues:
                drop = rng.randrange(len(review.issues))
                out = review.without({drop})
                if out is not None:
                    self.assertEqual(load(out)["review"]["key_issues_to_review"],
                                     [i for n, i in enumerate(want["review"]["key_issues_to_review"]) if n != drop], repr(text))
        self.assertGreater(accepted, 500)


if __name__ == "__main__":
    unittest.main()
