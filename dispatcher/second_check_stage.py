"""The second check inside the dispatcher: after the reviewer's answer is complete and before it is sent (docs/second-check.md).

The request keeps its slot of the review queue. When the checker is another queue's model, it gives up the reviewer's turn of the
exclusive group, takes a slot and a turn of the checker's queue through the same unload and GPU gate code as a request, asks about
every comment, and gives both back. Nothing here answers the caller: whatever fails, the reviewer's answer goes out as it was. A
cancel, a hang-up and the deadline are the business of Dispatcher._run, which cancels the request with the check in it.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, replace
from types import SimpleNamespace

import review_yaml
import second_check
from metrics import SERVICE_BUCKETS
from scheduler import QueueFull
from second_check_settings import MODES

log = logging.getLogger("dispatcher.second_check")

REVIEW_QUEUE = "REVIEW"
MARGIN_S = 10.0              # kept back from the deadline and from max_total_seconds, to send the answer
MIN_S = 5.0                  # with less time than this a check is not started
RESULTS = ("ran", "skipped", "failed")
# why a check failed (skipped has one reason: no_comment)
FAILURES = ("unreadable", "no_change", "no_time", "busy", "engine", "no_gpu_room", "upstream", "timeout", "no_verdict", "edit", "shutdown",
            "cancelled", "error")
# the reason when the time is up, by what the check was doing then
LATE = {"slot": "busy", "engine": "engine", "gpu": "no_gpu_room", "ask": "timeout"}


@dataclass
class Outcome:
    """What the check of one review did: numbers and fixed words only, never a comment's text."""
    mode: str
    result: str                    # RESULTS
    reason: str = ""               # empty when it ran
    comments: int = 0              # in the review
    removed: int = 0               # disproved; only mode "on" takes them out
    unchecked: int = 0             # kept without a verdict
    seconds: float = 0.0           # added to the request
    prompt_tokens: int = 0         # read by the checker
    completion_tokens: int = 0     # written by the checker
    started: bool = False          # the check took time: it got as far as asking for a turn

    def row(self):
        """The columns of the request log (audit.CHECK_COLUMNS)."""
        return {"second_check_mode": self.mode, "second_check_result": self.result, "second_check_reason": self.reason or None,
                "second_check_ms": int(self.seconds * 1000), "comments_before": self.comments,
                "comments_kept": self.comments - self.removed - self.unchecked, "comments_removed": self.removed,
                "checker_prompt_tokens": self.prompt_tokens, "checker_completion_tokens": self.completion_tokens}


class _NoCaller:
    """Stands in for the caller while the check waits for its turn: whatever goes wrong there, nothing is answered for it."""

    def __init__(self):
        self.eof = asyncio.Event()
        self.close_after = False
        self.sent_head = False

    async def send_error(self, *args, **kwargs):
        pass


class SecondCheckStage:
    """Part of the Dispatcher: it uses its queues, exclusive groups and GPU gate."""

    def _touch_check_metrics(self):
        """Every series at 0 from the start, so that increase() counts the first event."""
        m = self.metrics
        for mode in MODES[1:]:
            for result, reasons in (("ran", ("",)), ("skipped", ("no_comment",)), ("failed", FAILURES)):
                for reason in reasons:
                    m.touch("dispatcher_second_check_total", mode=mode, result=result, reason=reason)
            for verdict in ("kept", "removed", "unchecked"):
                m.touch("dispatcher_second_check_comments_total", mode=mode, verdict=verdict)
            for direction in ("prompt", "completion"):
                m.touch("dispatcher_second_check_tokens_total", mode=mode, direction=direction)

    def _count_check(self, o):
        m = self.metrics
        m.inc("dispatcher_second_check_total", mode=o.mode, result=o.result, reason=o.reason)
        for verdict, n in (("kept", o.comments - o.removed - o.unchecked), ("removed", o.removed), ("unchecked", o.unchecked)):
            m.inc("dispatcher_second_check_comments_total", n, mode=o.mode, verdict=verdict)
        m.inc("dispatcher_second_check_tokens_total", o.prompt_tokens, mode=o.mode, direction="prompt")
        m.inc("dispatcher_second_check_tokens_total", o.completion_tokens, mode=o.mode, direction="completion")
        if o.started:
            m.observe("dispatcher_second_check_seconds", o.seconds, SERVICE_BUCKETS, mode=o.mode)

    async def _second_check(self, ctx, request, answer):
        """The answer to send for `answer`, the reviewer's complete reply to `request`: the same bytes, unless the check is on and has
        disproved a comment. Nothing the check does raises; a cancel of the request goes through."""
        check = self.gpu.second_check() if self.gpu is not None else None
        if check is None or check.mode == "off" or ctx.q.name != REVIEW_QUEUE or ctx.path != "/v1/chat/completions":
            return answer
        qname = self.cfg.alias_map.get(check.model)
        if qname is None:                       # a wrong value counts as off
            if check is not self._check_warned:
                self._check_warned = check
                log.error("settings.second_check.model: no queue serves %r: the second check is off", check.model[:100])
            return answer
        start = asyncio.get_running_loop().time()
        try:
            answer = await self._check_review(ctx, check, qname, request, answer)
        except asyncio.CancelledError:                  # cancel, hang-up or deadline of the request
            if ctx.check is not None:
                ctx.check.seconds = asyncio.get_running_loop().time() - start
            raise
        except Exception:
            log.exception("second check failed: the review is sent as it was")
            known = ctx.check or Outcome(check.mode, "failed")          # what was found out before the error stays known
            ctx.check = replace(known, result="failed", reason="error", removed=0, unchecked=known.comments)
        if ctx.check is not None:
            ctx.check.seconds = asyncio.get_running_loop().time() - start
            o = ctx.check
            log.info("second check: request=%s mode=%s result=%s%s comments=%d removed=%d unchecked=%d seconds=%.1f checker_tokens=%d/%d",
                     ctx.rid, o.mode, o.result, f" reason={o.reason}" if o.reason else "", o.comments, o.removed, o.unchecked, o.seconds,
                     o.prompt_tokens, o.completion_tokens)
        return answer

    async def _check_review(self, ctx, check, qname, request, answer):
        try:
            reply = json.loads(answer)
            choice = reply["choices"][0]
            content = choice["message"]["content"]
            review = review_yaml.read(content) if choice.get("finish_reason") in (None, "stop") else None
            meant = review is None and review_yaml.looks_like_review(content)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError, RecursionError):
            return answer                                           # not a chat completion with a text
        if review is None:
            if meant:                                               # cut, or YAML that only PR-Agent's repairs can read
                ctx.check = Outcome(check.mode, "failed", "unreadable")
            return answer                                           # anything else is not a review: not counted
        n = len(review.issues)
        outcome = ctx.check = Outcome(check.mode, "failed", "cancelled", comments=n, unchecked=n)        # until it ends
        if not n:
            outcome.result, outcome.reason = "skipped", "no_comment"
            return answer
        change = second_check.change_text(json.loads(request).get("messages"))
        if change is None:
            outcome.reason = "no_change"
            return answer
        loop = asyncio.get_running_loop()
        now = loop.time()
        budget = min(check.max_seconds, check.max_total_seconds - (now - ctx.t0) - MARGIN_S, ctx.ticket.deadline_at - now - MARGIN_S)
        if budget < MIN_S:
            outcome.reason = "no_time"
            return answer

        tally, stage = second_check.Tally(), ["slot"]
        outcome.started = True
        task = asyncio.ensure_future(self._check_turn(ctx, qname, check.model, change, review.issues[:check.max_comments], tally, stage, budget))
        stop = asyncio.ensure_future(self.stop_event.wait())
        try:
            done, _ = await asyncio.wait({task, stop}, timeout=budget, return_when=asyncio.FIRST_COMPLETED)
        finally:
            stop.cancel()
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)      # its slot and its turn are given back here
        if task in done:
            why = task.result() or tally.error or "no_verdict"
        else:
            why = "shutdown" if stop in done else LATE[stage[0]]

        removed = tally.deleted
        outcome.removed = len(removed)
        outcome.unchecked = n - len(tally.verdicts)
        outcome.prompt_tokens, outcome.completion_tokens = tally.prompt_tokens, tally.completion_tokens
        if not tally.verdicts:
            outcome.reason = why
            return answer
        outcome.result, outcome.reason = "ran", ""
        for i in sorted(removed):
            log.debug("second check disproved a comment: request=%s title=%r reason=%r", ctx.rid,
                      str(review.issues[i].get("issue_header", "")).strip()[:200], tally.reasons.get(i, ""))
        if check.mode not in ("comment", "on") or not removed:
            return answer
        if check.mode == "on":
            text = review.without(removed)
        else:                                                       # every comment stays, the checker's view goes next to it
            made = {i: self._opinions.entry((ctx.owner, ctx.source), review.issues[i], tally.reasons.get(i, "")) for i in sorted(removed)}
            text = review.with_entries({i: e for i, e in made.items() if e is not None})
        if text is None:
            outcome.result, outcome.reason, outcome.removed = "failed", "edit", 0
            return answer
        choice["message"]["content"] = text
        return json.dumps(reply, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    async def _check_turn(self, ctx, qname, model, change, issues, tally, stage, budget):
        """Ask the checker about `issues`, in one turn. None when it was asked, else why it could not be."""
        q = self.queues[qname]
        upstream_model = q.cfg.upstream_model or model

        async def ask():
            stage[0] = "ask"
            await second_check.judge(q.upstream, upstream_model, change, issues, tally, min(second_check.MAX_TOKENS, q.cfg.max_tokens),
                                     q.cfg.upstream_timeout_s)

        loop = asyncio.get_running_loop()
        # what _take_engine and _gpu_gate need of a request; `quiet`: no audit rows, this is not a request of its own
        sub = SimpleNamespace(q=q, model=model, cid=ctx.cid, cls=ctx.cls, rid=ctx.rid, owner=ctx.owner, cancel_fut=loop.create_future(),
                              turn=None, ticket=None, sent_status=None, quiet=True)
        if q is ctx.q:                              # the reviewer's own queue: its slot and its turn are already ours
            sub.ticket = SimpleNamespace(deadline_at=ctx.ticket.deadline_at)     # a wait here moves no real deadline
            if upstream_model != (q.cfg.upstream_model or ctx.model):               # another model of the same router
                stage[0] = "gpu"
                if await self._gpu_gate(_NoCaller(), sub) != "go":
                    return "no_gpu_room"
            return await ask()
        if ctx.turn is not None:                    # the reviewer is done with the GPU: the checker's queue may have it
            self.groups[ctx.q.name].leave(ctx.turn)
            ctx.turn = None
        if q.upstream.dead:
            return "upstream"
        granted = loop.create_future()
        try:
            sub.ticket = q.sched.submit(ctx.cid, ctx.cls, budget + 1, lambda r: granted.done() or granted.set_result(r), owner=ctx.owner)
        except QueueFull:
            return "busy"
        try:
            if await granted != "run":
                return "busy"
            stage[0] = "engine"
            if await self._take_engine(_NoCaller(), sub) != "go":
                return "engine"
            stage[0] = "gpu"
            if await self._gpu_gate(_NoCaller(), sub) != "go":
                return "no_gpu_room"
            return await ask()
        finally:
            if sub.turn is not None:
                self.groups[q.name].leave(sub.turn)
            q.sched.finish(sub.ticket)              # not "ok": a check says nothing about how long a request of this queue takes
