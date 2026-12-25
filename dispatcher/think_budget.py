"""A thinking budget for each request, so that a model does not fill its context with thinking and end without an answer.

    budget = min(context of a slot - prompt tokens, answer length the request may have) - think_reserve_tokens

llama-server takes it as `reasoning_budget_tokens` and closes the thinking block when it is used up; a request that thinks less than
that is not touched. The prompt is counted by the engine itself (POST /v1/chat/completions/input_tokens: same chat template, same
tokenizer) and the context comes from GET /props. When either of the two fails the request goes to the model as it arrived: nothing
here may break a request.
"""

from __future__ import annotations

import asyncio
import json
import logging
from urllib.parse import quote

log = logging.getLogger("dispatcher.think_budget")

COUNT_TIMEOUT_S = 120.0          # both questions together; a router loads the model before it answers the first one
MAX_REPLY = 1 << 22
CALLER_FIELDS = ("reasoning_budget_tokens", "thinking_budget_tokens")
LIMIT_FIELDS = ("n_predict", "max_completion_tokens", "max_tokens")       # in the order llama-server prefers them
RESULTS = ("set", "caller", "no_room", "count_failed")


async def _ask(upstream, method, path, body=None):
    resp = await upstream.client.request(method, path, body)
    try:
        data = await resp.read_all(MAX_REPLY)
        if resp.status != 200:
            raise ValueError(f"{path.split('?')[0]} answered HTTP {resp.status}")
        return json.loads(data)
    finally:
        resp.close()


def _positive(value, what):
    if type(value) is not int or value <= 0:
        raise ValueError(f"{what} is not a positive number")
    return value


async def apply(upstream, body, reserve, message):
    """(body to send, result, budget). `result` is one of RESULTS; `body` is the given one and `budget` None unless it is "set".

    `body` is the chat completion request as it would be sent: the answer length in it is already clamped by the dispatcher."""
    try:
        request = json.loads(body)
        if any(k in request for k in CALLER_FIELDS):
            return body, "caller", None
        limit = next(int(request[k]) for k in LIMIT_FIELDS if k in request)
        model = request.get("model")
        props = "/props" + (f"?model={quote(model, safe='')}" if model else "")        # a router needs to be told which model
        async with asyncio.timeout(COUNT_TIMEOUT_S):
            counted = await _ask(upstream, "POST", "/v1/chat/completions/input_tokens", body)
            prompt = _positive(counted["input_tokens"], "input_tokens")
            context = _positive((await _ask(upstream, "GET", props))["default_generation_settings"]["n_ctx"], "n_ctx")
        budget = min(context - prompt, limit) - reserve
        if budget <= 0:
            return body, "no_room", None
        request["reasoning_budget_tokens"] = budget
        if message:
            request.setdefault("reasoning_budget_message", message)
        return json.dumps(request, ensure_ascii=True, separators=(",", ":")).encode("ascii"), "set", budget
    except Exception as e:                  # whatever went wrong, the request is still wanted (CancelledError is not caught)
        log.warning("queue %s: no thinking budget for a request (%s: %s): sent as it arrived", upstream.name, type(e).__name__, str(e)[:200])
        return body, "count_failed", None


def reached(answer, message):
    """True when the engine closed the thinking block itself: its thinking holds the budget message. `answer` is a complete (not
    streamed) chat completion. False when that cannot be seen."""
    mark = message.strip()
    if not mark:
        return False
    try:
        reply = json.loads(answer)["choices"][0]["message"]
        return mark in (reply.get("reasoning_content") or reply.get("content") or "")
    except Exception:
        return False
