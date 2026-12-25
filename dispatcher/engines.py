"""One engine at a time, for queues whose models cannot be on the GPU together (config: queues.<name>.exclusive_group).

Two pieces, both used by dispatcher.py before a request of such a queue starts:

- ExclusiveGroup: requests of one queue may hold the group together (its `parallel` slots); a request of another queue of the group
  waits until they are all done. Turns are given in the order of arrival, so no queue starves the other.
- unload_engine: ask the llama-server router of another queue to unload what it holds (POST /models/unload), and wait until it has.
  The wait is bounded: a router that does not let go can never hang a request.
"""

from __future__ import annotations

import asyncio
import collections
import logging

from httpio import UpstreamError

log = logging.getLogger("dispatcher.engines")
POLL_S = 0.2
# Model statuses of the router in which a model holds no GPU memory. Anything else (loaded, loading, sleeping, and whatever a newer
# build adds) counts as held.
RELEASED = ("unloaded", "downloaded", "incomplete", "downloading")


class ExclusiveGroup:
    def __init__(self):
        self.owner = None                       # queue whose requests hold the group now
        self.holders = 0
        self.line = collections.deque()         # (queue, future) of the requests waiting for their turn, oldest first

    def join(self, queue):
        """A future that is done when a request of `queue` has its turn. Pass it to leave() exactly once, whether the turn came or not."""
        turn = asyncio.get_running_loop().create_future()
        self.line.append((queue, turn))
        self._admit()
        return turn

    def leave(self, turn):
        if turn.done() and not turn.cancelled():
            self.holders -= 1
        else:
            turn.cancel()
            self.line = collections.deque(e for e in self.line if e[1] is not turn)
        self._admit()

    def _admit(self):
        while self.line:
            queue, turn = self.line[0]
            if self.holders and queue != self.owner:
                return
            self.line.popleft()
            self.owner = queue
            self.holders += 1
            turn.set_result(None)


def held_models(doc):
    """Ids of the models of a router's /v1/models document that hold, or are taking, GPU memory. ValueError: not a router's document."""
    try:
        held = []
        for m in doc["data"]:
            status = m["status"]
            if (status["value"] if isinstance(status, dict) else status) not in RELEASED:
                held.append(str(m["id"]))
        return held
    except (KeyError, TypeError):
        raise ValueError("no model status: not a llama-server in router mode") from None


async def unload_engine(upstream, only=None, timeout_s=30.0):
    """Unload what the router behind `upstream` holds (only the models named in `only`, when given) and wait until it has.

    Returns (ok, asked): ok = nothing of it holds the GPU any more; asked = the router was asked to unload something. An engine that
    refuses the connection is not running and holds nothing. Never takes longer than timeout_s."""
    asked, problem = set(), "no answer"
    try:
        async with asyncio.timeout(timeout_s):
            while True:
                try:
                    status, doc = await upstream.models_now()
                    if status != 200:
                        raise ValueError(f"GET /v1/models answered HTTP {status}")
                    held = [m for m in held_models(doc) if only is None or m in only]
                    if not held:
                        upstream.store_models(status, doc)
                        return True, bool(asked)
                    problem = "still held: " + ", ".join(held)
                    for name in held:
                        if name in asked:
                            continue
                        code = await upstream.unload(name)
                        asked.add(name)
                        upstream.forget_models()        # the cached poll must not say "loaded" any more, even if this wait is cancelled
                        if code != 200:                 # also "model is not running": the next look tells
                            log.warning("upstream %s: POST /models/unload of %s answered HTTP %d", upstream.name, name, code)
                except UpstreamError as e:
                    if e.refused:
                        upstream.forget_models()
                        return True, bool(asked)
                    problem = str(e)
                except (TimeoutError, ValueError) as e:
                    problem = str(e) or type(e).__name__
                await asyncio.sleep(POLL_S)
    except TimeoutError:
        log.warning("upstream %s did not unload within %g s (%s)", upstream.name, timeout_s, problem)
        upstream.forget_models()                        # what it holds is unknown now
        return False, bool(asked)
