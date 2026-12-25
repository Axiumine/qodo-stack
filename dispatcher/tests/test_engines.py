"""Queues of one exclusive group (their models cannot be on the GPU together): one engine at a time, the other one is unloaded first.

The LIGHT mock stands in for the main router (model "light"), the HEAVY mock for the backup router (model "heavy")."""

from __future__ import annotations

import asyncio
import json
import os
import time
import unittest
import unittest.mock

from helpers import DISP, LIGHT_PORT, DispatcherTestCase, build_request, chat_body, http, text

import engines
from config import ConfigError, parse_config

MAIN, BACKUP = "qodo-llm.service", "qodo-llm-backup.service"
RID = "00000000-0000-4000-8000-0000000000bb"


class Group(unittest.IsolatedAsyncioTestCase):
    async def test_requests_of_one_queue_share_the_group_and_the_other_waits(self):
        g = engines.ExclusiveGroup()
        a1, a2, b = g.join("A"), g.join("A"), g.join("B")
        self.assertEqual((a1.done(), a2.done(), b.done()), (True, True, False))
        g.leave(a1)
        self.assertFalse(b.done())
        g.leave(a2)
        self.assertTrue(b.done())

    async def test_turns_go_in_the_order_of_arrival(self):
        g = engines.ExclusiveGroup()
        a1, b, a2 = g.join("A"), g.join("B"), g.join("A")
        self.assertFalse(a2.done(), "a later request of the running queue does not overtake the one that waits")
        g.leave(a1)
        self.assertEqual((b.done(), a2.done()), (True, False))
        g.leave(b)
        self.assertTrue(a2.done())

    async def test_leaving_the_line_lets_those_behind_go_on(self):
        g = engines.ExclusiveGroup()
        a1, b, a2 = g.join("A"), g.join("B"), g.join("A")
        g.leave(b)
        self.assertTrue(a2.done())
        g.leave(a1)
        g.leave(a2)
        self.assertEqual(g.holders, 0)


class HeldModels(unittest.TestCase):
    def test_every_status_that_may_hold_memory(self):
        doc = {"data": [{"id": s, "status": {"value": s}} for s in
                        ("unloaded", "loading", "loaded", "sleeping", "unloading", "downloaded", "incomplete", "downloading")]}
        self.assertEqual(engines.held_models(doc), ["loading", "loaded", "sleeping", "unloading"])
        self.assertEqual(engines.held_models({"data": [{"id": "a", "status": "loaded"}]}), ["a"])

    def test_a_server_that_is_not_a_router(self):
        for doc in ({"data": [{"id": "a"}]}, {"error": "x"}, [], None):
            with self.assertRaises(ValueError, msg=str(doc)):
                engines.held_models(doc)


class Config(unittest.TestCase):
    def cfg(self, **queue):
        q = {"upstream": "http://127.0.0.1:1", "models": ["a"], **queue}
        return parse_config({"auth": {"key_files": ["/k"]}, "queues": {"A": q}})

    def test_defaults_keep_the_behaviour(self):
        q = self.cfg().queues["A"]
        self.assertEqual((q.exclusive_group, q.unit, q.unload_timeout_s), (None, None, 30))

    def test_spaces_around_a_group_do_not_make_another_group(self):
        self.assertEqual(self.cfg(exclusive_group=" gpu ").queues["A"].exclusive_group, "gpu")

    def test_wrong_values_are_refused(self):
        for bad in ({"exclusive_group": ""}, {"exclusive_group": 1}, {"unit": "a/b"}, {"unit": 3}, {"unload_timeout_s": 0},
                    {"unload_timeout_s": None}):
            with self.assertRaises(ConfigError, msg=str(bad)):
                self.cfg(**bad)


class EngineCase(DispatcherTestCase):
    async def boot_engines(self, main="unloaded", backup="unloaded", group=True, light=None, heavy=None, overrides=None, **kw):
        self.light.models, self.heavy.models = {"light": main}, {"heavy": backup}
        queues = {"LIGHT": {"models": ["light"], **(light or {})}, "HEAVY": {"models": ["heavy"], **(heavy or {})}}
        if group:
            queues["LIGHT"].setdefault("exclusive_group", "gpu")
            queues["HEAVY"].setdefault("exclusive_group", "gpu")
        return await self.boot({"queues": queues, **(overrides or {})}, **kw)

    async def count(self, name):
        return (await self.metrics()).get(name, 0)

    def unload_metric(self, queue, result):
        return f'dispatcher_engine_unload_total{{queue="{queue}",result="{result}"}}'


class OneEngineAtATime(EngineCase):
    async def test_the_other_engine_is_unloaded_before_a_request_starts(self):
        await self.boot_engines(main="loaded")
        r = await self.chat("heavy", text("B"))
        self.assertEqual(r.status, 200, r.body)
        self.assertEqual([u["model"] for u in self.light.unloads], ["light"])
        self.assertLessEqual(self.light.unloads[0]["t"], self.heavy.records[0]["t0"])
        self.assertEqual(self.heavy.unloads, [], "the own engine is never asked")
        self.assertEqual(await self.count(self.unload_metric("LIGHT", "ok")), 1)

    async def test_requests_of_the_two_queues_never_overlap(self):
        await self.boot_engines(light_delay=0.3, heavy_delay=0.3)
        results = await asyncio.gather(*[self.chat("light", text(f"L{i}"), client=f"l{i}") for i in range(2)],
                                       *[self.chat("heavy", text(f"H{i}"), client=f"h{i}") for i in range(2)])
        self.assertEqual([r.status for r in results], [200] * 4)
        for a in self.light.records:
            for b in self.heavy.records:
                self.assertFalse(a["t0"] < b["t1"] and b["t0"] < a["t1"], (a["tag"], b["tag"]))
        self.assertTrue(self.light.unloads or self.heavy.unloads)
        self.assertEqual({u["busy"] for u in self.light.unloads + self.heavy.unloads}, {0}, "no engine is unloaded while it answers")
        m = await self.metrics()
        self.assertGreaterEqual(sum(v for k, v in m.items() if k.startswith("dispatcher_engine_wait_seconds_count")), 1)

    async def test_the_request_waits_until_the_model_is_really_gone(self):
        self.light.unload_delay = 0.6
        await self.boot_engines(main="loaded")
        r = await self.chat("heavy", text("B"))
        self.assertEqual(r.status, 200)
        self.assertGreaterEqual(self.heavy.records[0]["t0"] - self.light.unloads[0]["t"], 0.55)
        self.assertEqual(len(self.light.unloads), 1, "asked once, then watched")

    async def test_a_sleeping_or_loading_model_is_unloaded_too(self):
        await self.boot_engines(main="sleeping")
        self.assertEqual((await self.chat("heavy", text("B"))).status, 200)
        self.light.models["light"] = "loading"
        self.assertEqual((await self.chat("heavy", text("C"))).status, 200)
        self.assertEqual(len(self.light.unloads), 2)

    async def test_nothing_is_asked_of_an_engine_that_holds_nothing(self):
        await self.boot_engines()
        self.assertEqual((await self.chat("heavy", text("B"))).status, 200)
        self.assertEqual(self.light.unloads, [])
        self.assertEqual(await self.count(self.unload_metric("LIGHT", "ok")), 0)

    async def test_without_an_exclusive_group_nothing_changes(self):
        await self.boot_engines(main="loaded", group=False, light_delay=0.4, heavy_delay=0.4)
        results = await asyncio.gather(self.chat("light", text("L")), self.chat("heavy", text("H")))
        self.assertEqual([r.status for r in results], [200, 200])
        a, b = self.light.records[0], self.heavy.records[0]
        self.assertTrue(a["t0"] < b["t1"] and b["t0"] < a["t1"], "the queues run at the same time")
        self.assertEqual(self.light.unloads + self.heavy.unloads, [])
        self.assertFalse([k for k in await self.metrics() if k.startswith("dispatcher_engine")])

    async def test_the_slots_of_one_queue_still_run_together(self):
        await self.boot_engines(light={"parallel": 2}, light_delay=0.3)
        await asyncio.gather(self.chat("light", text("A"), client="a"), self.chat("light", text("B"), client="b"))
        self.assertEqual(self.light.max_conc, 2)

    async def test_one_router_for_both_queues_unloads_only_the_other_model(self):
        self.light.models = {"light": "loaded", "heavy": "unloaded"}
        await self.boot({"queues": {"LIGHT": {"models": ["light"], "exclusive_group": "gpu"},
                                    "HEAVY": {"models": ["heavy"], "exclusive_group": "gpu", "upstream": f"http://127.0.0.1:{LIGHT_PORT}",
                                              "upstream_key_file": os.path.join(self.tmp, "up-light.key")}}}, heavy=False)
        self.assertEqual((await self.chat("heavy", text("B"))).status, 200)
        self.assertEqual([u["model"] for u in self.light.unloads], ["light"])
        self.assertEqual((await self.chat("heavy", text("C"))).status, 200)
        self.assertEqual(len(self.light.unloads), 1, "its own model, loaded now, is left alone")


class UnloadFails(EngineCase):
    async def refused(self, seconds=3.0):
        t0 = time.monotonic()
        r = await self.chat("heavy", text("B"))
        self.assertLess(time.monotonic() - t0, seconds, "bounded")
        self.assertEqual(r.status, 503, r.body)
        self.assertIn("did not unload", r.body.decode())
        self.assertIn("retry-after", r.headers)
        self.assertEqual(self.heavy.starts, [], "the model is not started")
        self.assertEqual(await self.count(self.unload_metric("LIGHT", "failed")), 1)
        self.assertEqual(await self.count('dispatcher_requests_dropped_total{queue="HEAVY",reason="unload_failed"}'), 1)

    async def test_the_router_answers_with_an_error(self):
        self.light.unload_mode = "error"
        await self.boot_engines(main="loaded", light={"unload_timeout_s": 0.6})
        await self.refused()

    async def test_the_model_never_goes(self):
        self.light.unload_mode = "stuck"
        await self.boot_engines(main="loaded", light={"unload_timeout_s": 0.6})
        await self.refused()

    async def test_the_other_server_is_not_a_router(self):
        await self.boot({"queues": {"LIGHT": {"models": ["light"], "exclusive_group": "gpu", "unload_timeout_s": 0.6},
                                    "HEAVY": {"models": ["heavy"], "exclusive_group": "gpu"}}})
        await self.refused()

    async def test_the_group_is_free_again_after_a_failure(self):
        self.light.unload_mode = "stuck"
        await self.boot_engines(main="loaded", light={"unload_timeout_s": 0.4})
        self.assertEqual((await self.chat("heavy", text("B"))).status, 503)
        self.assertEqual((await self.chat("light", text("A"))).status, 200)
        self.light.unload_mode = "ok"
        self.assertEqual((await self.chat("heavy", text("C"))).status, 200)

    async def test_the_deadline_also_counts_during_the_unload(self):
        self.light.unload_mode = "stuck"
        await self.boot_engines(main="loaded", light={"unload_timeout_s": 5})
        t0 = time.monotonic()
        r = await self.chat("heavy", text("B"), deadline=0.5)
        self.assertLess(time.monotonic() - t0, 2)
        self.assertEqual(r.status, 504, r.body)
        self.assertEqual(self.heavy.starts, [])
        self.light.unload_mode = "ok"
        self.assertEqual((await self.chat("heavy", text("C"))).status, 200, "the line is not stuck")

    async def test_an_unexpected_error_is_answered_and_frees_the_group(self):
        await self.boot_engines(main="loaded")
        with unittest.mock.patch.object(engines, "unload_engine", side_effect=RuntimeError("boom")), self.assertLogs("dispatcher", "ERROR"):
            self.assertEqual((await self.chat("heavy", text("B"))).status, 500)
        self.assertEqual(self.heavy.starts, [])
        self.assertEqual((await self.chat("heavy", text("C"))).status, 200, "the line is not stuck")

    async def test_an_engine_that_is_not_running_holds_nothing(self):
        self.light.models, self.heavy.models = {"light": "unloaded"}, {"heavy": "unloaded"}
        await self.boot({"queues": {"LIGHT": {"models": ["light"], "exclusive_group": "gpu"},
                                    "HEAVY": {"models": ["heavy"], "exclusive_group": "gpu"}}}, light=False)
        t0 = time.monotonic()
        r = await self.chat("heavy", text("B"))
        self.assertEqual(r.status, 200, r.body)
        self.assertLess(time.monotonic() - t0, 3)


class WhileWaiting(EngineCase):
    """A request of the backup waits for the main model to finish."""

    async def blocked(self, **kw):
        await self.boot_engines(heavy_delay=0.1)
        self.blocker = await self.start_blocker("light", self.light, delay=1.5)
        task = asyncio.ensure_future(self.chat("heavy", text("W"), **kw))
        await self.until(lambda: self.app.engine_waiting["HEAVY"] == 1, what="the request to wait for the other model")
        return task

    async def ended(self, status, task):
        r = await asyncio.wait_for(task, 5)
        self.assertEqual(r.status, status, r.body)
        self.assertEqual(self.heavy.starts, [])
        self.assertEqual(self.app.engine_waiting["HEAVY"], 0)
        self.assertEqual((await self.blocker).status, 200, "the running request is not touched")
        self.assertEqual(self.light.unloads, [])
        self.assertEqual((await self.chat("heavy", text("N"))).status, 200, "the line is not stuck")

    async def test_it_shows_in_the_gauge(self):
        task = await self.blocked()
        self.assertEqual(await self.count('dispatcher_engine_waiting{queue="HEAVY"}'), 1)
        self.assertEqual((await asyncio.wait_for(task, 5)).status, 200)
        await self.blocker

    async def test_cancel(self):
        task = await self.blocked(headers={"X-Request-Id": RID})
        self.assertEqual((await http("DELETE", f"/v1/requests/{RID}", key=self.key)).status, 200)
        await self.ended(499, task)

    async def test_deadline(self):
        task = await self.blocked(deadline=0.4)
        await self.ended(504, task)

    async def test_hang_up(self):
        await self.boot_engines()
        blocker = await self.start_blocker("light", self.light, delay=1.0)
        _, writer = await asyncio.open_connection("127.0.0.1", DISP)
        writer.write(build_request("POST", "/v1/chat/completions", {"X-Client-Id": "gone"}, chat_body("heavy", text("H")), self.key))
        await writer.drain()
        await self.until(lambda: self.app.engine_waiting["HEAVY"] == 1)
        writer.close()
        await self.until(lambda: self.app.engine_waiting["HEAVY"] == 0, timeout=2, what="the hang-up to end the wait")
        await blocker
        self.assertEqual(self.heavy.starts, [])

    async def test_shutdown(self):
        task = await self.blocked()
        stopping = asyncio.ensure_future(self.app.stop())
        r = await asyncio.wait_for(task, 5)
        self.assertEqual(r.status, 503)
        self.assertEqual(self.heavy.starts, [])
        await self.blocker
        await stopping
        self.app = None


class CancelledDuringTheUnload(EngineCase):
    async def test_the_cached_status_is_not_trusted_and_the_group_is_free(self):
        self.light.unload_mode = "stuck"
        await self.boot_engines(main="loaded", overrides={"poll_interval_s": 60})
        task = asyncio.ensure_future(self.chat("heavy", text("B"), headers={"X-Request-Id": RID}))
        await self.until(lambda: self.light.unloads, what="the unload")
        await asyncio.sleep(0.1)
        self.assertEqual((await http("DELETE", f"/v1/requests/{RID}", key=self.key)).status, 200)
        self.assertEqual((await asyncio.wait_for(task, 3)).status, 499)
        self.assertIsNone(self.app.queues["LIGHT"].upstream.cached("models"))
        self.assertEqual(self.heavy.starts, [])
        self.assertEqual((await self.chat("light", text("A"))).status, 200)


class GateWithTwoEngines(EngineCase):
    """The probe measures both units: the memory of the other engine counts only once that engine has unloaded."""

    def put(self, name, obj):
        p = os.path.join(self.tmp, name)
        with open(p + ".tmp", "w") as f:
            json.dump(obj, f)
        os.replace(p + ".tmp", p)
        return p

    def probe(self, free, main=0, backup=0, taken=None):
        self.put("vram.json", {"time": time.time() if taken is None else taken, "total_mib": 24000, "free_mib": free,
                               "router_mib": main + backup, "units": {MAIN: main, BACKUP: backup}})

    async def boot_gate(self, group=True, when="fail", **kw):
        model = {"vram_mib": 10000, "when_short": when, "max_wait_s": 10, "check_interval_s": 0.1}
        sp = self.put("settings.json", {"gpu": {"light": model, "heavy": model}})
        return await self.boot_engines(group=group, light={"unit": MAIN}, heavy={"unit": BACKUP},
                                       overrides={"gpu": {"settings_file": sp, "probe_file": os.path.join(self.tmp, "vram.json")}}, **kw)

    async def test_memory_the_other_engine_let_go_counts(self):
        self.probe(free=2000, main=9000, taken=time.time() - 1)          # seen before the unload: the main model still holds 9000
        await self.boot_gate(main="loaded")
        r = await self.chat("heavy", text("B"))
        self.assertEqual(r.status, 200, r.body)

    async def test_memory_of_an_engine_outside_the_group_does_not_count(self):
        self.probe(free=2000, main=9000, taken=time.time() - 1)
        await self.boot_gate(group=False, main="loaded")
        r = await self.chat("heavy", text("B"))
        self.assertEqual(r.status, 503, r.body)
        self.assertIn("2000 MiB are free", r.body.decode())

    async def test_memory_still_held_after_the_unload_does_not_count(self):
        await self.boot_gate(main="loaded")
        self.assertEqual((await self.chat("heavy", text("first"))).status, 200)   # unknown GPU (no probe yet): goes, and unloads the main
        self.heavy.models["heavy"] = "unloaded"
        self.probe(free=2000, main=9000)                                  # looked at after the unload: that memory stays taken
        r = await self.chat("heavy", text("B"))
        self.assertEqual(r.status, 503, r.body)

    async def test_fail_waits_for_a_probe_taken_after_the_unload(self):
        self.probe(free=2000, taken=time.time() - 1)                      # old, and short even with what the unload gave back
        await self.boot_gate(main="loaded")
        task = asyncio.ensure_future(self.chat("heavy", text("B")))
        await self.until(lambda: self.light.unloads, what="the unload")
        await asyncio.sleep(0.6)
        self.assertFalse(task.done(), "not refused on an out-of-date probe")
        self.probe(free=12000)
        r = await asyncio.wait_for(task, 5)
        self.assertEqual(r.status, 200, r.body)

    async def test_an_unloaded_engine_is_not_taken_for_loaded_from_the_old_poll(self):
        self.probe(free=0, taken=time.time() + 30)          # stands for the probe's next looks, taken after any unload of this test
        model = {"vram_mib": 10000, "when_short": "fail"}
        sp = self.put("settings.json", {"gpu": {"light": model}})
        await self.boot_engines(main="loaded", light={"unit": MAIN}, heavy={"unit": BACKUP},
                                overrides={"poll_interval_s": 60, "gpu": {"settings_file": sp, "probe_file": os.path.join(self.tmp, "vram.json")}})
        self.assertEqual((await self.chat("light", text("A"))).status, 200, "loaded: not checked")
        self.assertEqual((await self.chat("heavy", text("B"))).status, 200)
        r = await self.chat("light", text("C"))
        self.assertEqual(r.status, 503, "unloaded for the backup: it is checked again")


if __name__ == "__main__":
    unittest.main()
