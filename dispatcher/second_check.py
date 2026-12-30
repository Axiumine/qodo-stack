"""The requests of the second check: one fresh request per review comment, in which another model tries to disprove it.

The checker sees the change and that one comment, nothing of the reviewer's thinking and none of the other comments. Only an answer
that ends with `VERDICT: DELETE` removes a comment: no answer, a cut one or any failure keeps it. The instructions and the layout of
the request are the ones measured offline; a change here needs a new measurement.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field

from httpio import UpstreamError

log = logging.getLogger("dispatcher.second_check")

SYSTEM = """You check one comment that a code reviewer wrote about a pull request. Another developer will act on it, so a wrong comment costs time, and a deleted real bug costs more.

Try to disprove the comment with the code shown:
- Find the exact lines, values and conditions it names, and follow what the code really does with them.
- `__new hunk__` is the code after the pull request, with line numbers (`+` = added). `__old hunk__` is the code before it.

DELETE it only when you can name what is wrong with it: it misreads the code, the case is already handled in the code shown, the behaviour is clearly the purpose of the change, it is a guess about code that is not shown and nothing in the change supports it, or it is only about style, naming, tests or documentation.
KEEP it in every other case: when the defect is real even if it is small, and when you cannot disprove it. That a behaviour is intended is never a reason to delete a comment about a security risk, lost or corrupted data, or a crash: the author may have intended it without seeing the danger.

Think briefly. End with exactly two lines:
REASON: one sentence that names the line or fact that decides it
VERDICT: KEEP or DELETE"""

# PR-Agent ends its user message with the instruction for its own answer; the checker must not read it.
OUTPUT_INSTRUCTION = re.compile(r"\n+Response \(should be a valid YAML")
TEMPERATURE = 0.2
MAX_TOKENS = 6000                 # thinking included; never above the limit of the checker's queue
THINK_END = "\n\nI stop here and give the verdict now.\n"      # what the engine writes when the thinking is stopped
MAX_REPLY = 1 << 22
KEEP, DELETE = "KEEP", "DELETE"


def change_text(messages):
    """The change under review: the last user message without its final output instruction. None when the request is not of that shape."""
    if not isinstance(messages, list):
        return None
    text = next((m.get("content") for m in reversed(messages) if isinstance(m, dict) and m.get("role") == "user"), None)
    if not isinstance(text, str):
        return None
    cut = None
    for cut in OUTPUT_INSTRUCTION.finditer(text):       # the last one: a change may quote that instruction
        pass
    return (text[:cut.start()].strip() or None) if cut else None


def _text(value):
    if isinstance(value, list):
        return "\n".join(_text(v) for v in value)
    return "" if value is None else str(value)


def _one_line(value):
    return re.sub(r"\s+", " ", _text(value)).strip()


def _lines_text(issue):
    numbers = []
    for key in ("start_line", "end_line"):
        try:
            numbers.append(int(_text(issue.get(key))))
        except ValueError:
            numbers.append(None)
    start, end = numbers
    if start is None and end is None:
        return "not given"
    if start is None or end is None or start == end:
        return str(start if start is not None else end)
    return f"{start}-{end}"


def question(change, issue):
    """The user message that asks about one comment (`issue`: an entry of key_issues_to_review)."""
    file = _one_line(_text(issue.get("relevant_file")).strip().strip("`'\""))
    content = "\n".join(line.rstrip() for line in _text(issue.get("issue_content")).strip().splitlines())
    return (f"{change}\n\n=== THE COMMENT TO CHECK ===\nfile: {file or '(not given)'}\nlines: {_lines_text(issue)}\n"
            f"title: {_one_line(issue.get('issue_header')) or '(none)'}\n{content or '(none)'}\n=== END OF THE COMMENT ===")


def request_body(model, change, issue, max_tokens):
    """The request about one comment. Its thinking is stopped after two thirds of max_tokens (4000 of 6000), as in the offline
    measurement: a checker that goes on thinking would use up its answer and give no verdict."""
    return json.dumps({"model": model, "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question(change, issue)}],
                       "temperature": TEMPERATURE, "max_tokens": max_tokens, "cache_prompt": True,
                       "reasoning_budget_tokens": max_tokens * 2 // 3, "reasoning_budget_message": THINK_END},
                      ensure_ascii=True, separators=(",", ":")).encode("ascii")


@dataclass
class Tally:
    """What a check has found so far. It is filled as the answers arrive, so a check that is stopped keeps what it has."""
    verdicts: dict = field(default_factory=dict)      # position of the comment -> KEEP or DELETE (absent: no verdict, kept)
    reasons: dict = field(default_factory=dict)       # position -> the checker's sentence (posted in mode "comment", else only logged, at debug level)
    prompt_tokens: int = 0                            # read by the checker
    completion_tokens: int = 0                        # written by the checker, thinking included
    error: str | None = None                          # why a comment got no verdict: upstream, timeout or no_verdict

    @property
    def deleted(self):
        return {i for i, verdict in self.verdicts.items() if verdict == DELETE}


def _count(value):
    return value if type(value) is int and 0 <= value <= 10**9 else 0


async def _ask(upstream, body, tally, position):
    resp = await upstream.client.request("POST", "/v1/chat/completions", body)
    try:
        data = await resp.read_all(MAX_REPLY)
        status = resp.status
    finally:
        resp.close()
    if status != 200:
        log.warning("second check: the checker answered HTTP %d; the comment is kept", status)
        tally.error = "upstream"
        return
    try:
        reply = json.loads(data)
        choice = reply["choices"][0]
        text = choice["message"].get("content") or ""
        usage = reply.get("usage") or {}
        tally.prompt_tokens += _count(usage.get("prompt_tokens"))
        tally.completion_tokens += _count(usage.get("completion_tokens"))
        found = re.findall(r"VERDICT:\W*(KEEP|DELETE)", text.upper())
        reasons = re.findall(r"REASON:[ \t*]*(.+)", text)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, RecursionError):
        tally.error = "upstream"
        return
    if not found or choice.get("finish_reason") == "length":        # a cut answer is no verdict
        tally.error = "no_verdict"
        return
    tally.verdicts[position] = found[-1]
    tally.reasons[position] = (reasons[-1] if reasons else "").strip()[:1000]


async def judge(upstream, model, change, issues, tally, max_tokens, request_timeout_s):
    """Ask the checker about each comment of `issues`, one after the other, and write the verdicts into `tally`."""
    for position, issue in enumerate(issues):
        try:
            async with asyncio.timeout(request_timeout_s):
                await _ask(upstream, request_body(model, change, issue, max_tokens), tally, position)
        except UpstreamError as e:
            log.warning("second check: the checker failed (%s); the remaining comments are kept", e)
            tally.error = "upstream"
            return
        except TimeoutError:
            tally.error = "timeout"
            return
