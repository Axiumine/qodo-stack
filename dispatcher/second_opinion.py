"""The checker's view on a review comment as a comment of its own: mode "comment" of the second check (docs/second-check.md).

PR-Agent posts every entry of key_issues_to_review as a comment on its lines. In this mode a comment that the checker disproves stays
as the reviewer wrote it, and an entry more, on the same lines, says that the checker disagrees and why.

PR-Agent remembers what it posted and shows it to the reviewer at the next review of the pull request. `forget` takes the checker's
entries out of that list, so that the reviewer gets the prompt it would get without this mode.
"""

from __future__ import annotations

import collections
import json
import re
import textwrap

from review_yaml import UNREADABLE_CHAR

HEADER = "Second opinion: the other model disagrees"       # also how `forget` knows these entries: a change posts them once more
HEADERS = (HEADER, "Second opinion: probably not a problem")          # the second one: posted until 2026-12-30, still in older pull requests
CLOSING = "Either model can be wrong: check the code."
TITLE_CHARS, REASON_CHARS = 120, 600
# The earlier findings in PR-Agent's prompt: json.dumps(..., indent=2) between two rulers. Inside the list no line starts with "]".
EARLIER = re.compile(r"(?<=Findings from earlier reviews of this PR \(JSON data\):\n======\n)\[\n.*?\n\](?=\n======\n)", re.S)


def _one_line(value, limit):
    text = value if isinstance(value, str) else ""
    return textwrap.shorten(UNREADABLE_CHAR.sub(" ", text), limit, placeholder=" \u2026")


def entry(issue, reason):
    """The entry to put after `issue` (an entry of key_issues_to_review), or None when the issue does not name one file."""
    file = issue.get("relevant_file")
    file = file.strip() if isinstance(file, str) else ""
    if not file or "\n" in file:
        return None
    title, reason = _one_line(issue.get("issue_header"), TITLE_CHARS), _one_line(reason, REASON_CHARS)
    if title.lower() == "possible bug":
        title = "Possible Issue"                           # PR-Agent posts that title under this name (algo/findings.py)
    about = f'the comment "{title}"' if title else "the comment"
    why = f"disagrees: {reason}" if reason else "disagrees, without giving a reason."
    out = {"relevant_file": file, "issue_header": HEADER, "issue_content": f"Another model checked {about} on these lines and {why} {CLOSING}"}
    for key in ("start_line", "end_line"):
        number = issue.get(key)
        if isinstance(number, str) and re.fullmatch(r"[0-9]{1,9}", number.strip()):
            out[key] = int(number)
    return out


class Memory:
    """The entries made lately. The reviewer repeats a comment word for word at the next commit, but the checker finds new words for
    the same reason. The first ones are used again: PR-Agent then sees that the comment is there already and does not post it twice."""

    def __init__(self, size=1000):
        self.size = size
        self.made = collections.OrderedDict()              # (whose request, the comment without its lines) -> issue_content

    def entry(self, whose, issue, reason):
        new = entry(issue, reason)
        if new is None:
            return None
        key = (whose, new["relevant_file"], str(issue.get("issue_header")), str(issue.get("issue_content")))
        new["issue_content"] = self.made.setdefault(key, new["issue_content"])
        self.made.move_to_end(key)
        while len(self.made) > self.size:
            self.made.popitem(last=False)
        return new


def _without_opinions(found):
    try:
        entries = json.loads(found.group())
        kept = [e for e in entries if e.get("issue_header") not in HEADERS]
    except (ValueError, AttributeError, RecursionError):
        return found.group()
    return found.group() if len(kept) == len(entries) else json.dumps(kept, ensure_ascii=False, indent=2)


def forget(body):
    """The chat request `body` without the checker's entries in PR-Agent's list of earlier findings; the same object when it has none."""
    if not any(header.encode("ascii") in body for header in HEADERS):
        return body
    try:
        request = json.loads(body)
        changed = False
        for message in request["messages"]:
            text = message.get("content")
            if message.get("role") == "user" and isinstance(text, str):
                message["content"] = EARLIER.sub(_without_opinions, text)
                changed = changed or message["content"] != text
        return json.dumps(request, ensure_ascii=True, separators=(",", ":")).encode("ascii") if changed else body
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return body                                        # not a request of that shape: the model server says what is wrong with it
