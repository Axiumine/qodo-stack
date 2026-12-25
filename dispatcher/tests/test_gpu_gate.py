"""GPU gate: the settings file, the probe file, the decision, and the dispatcher waiting for room in the GPU (or failing, or giving up)."""

from __future__ import annotations

import asyncio
import json
import os
import time
import unittest

from helpers import DISP, DispatcherTestCase, build_request, chat_body, http, read_head, text

import gpu_gate
from config import parse_config
from gpu_gate import GateError


def policy(**kw):
    d = {"vram_mib": 10000}
    d.update(kw)
    return gpu_gate.parse_settings({"gpu": {"m": d}}).models["m"]


class SettingsParsing(unittest.TestCase):
    def test_defaults(self):
        p = policy()
        self.assertEqual((p.vram_mib, p.allow_cpu_offload, p.offload_min_vram_mib, p.when_short, p.max_wait_s, p.check_interval_s),
                         (10000, False, None, "wait", 1500.0, 5.0))
        self.assertEqual(p.required_mib, 10000)

    def test_offload_lowers_what_is_needed(self):
        p = policy(vram_mib=20000, allow_cpu_offload=True, offload_min_vram_mib=6000)
        self.assertEqual(p.required_mib, 6000)

    def test_wait_for_ever_is_null(self):
        self.assertIsNone(policy(max_wait_s=None).max_wait_s)

    def test_wrong_values_are_refused_with_the_key_named(self):
        bad = [({"vram_mib": 0}, "vram_mib"), ({"vram_mib": "10"}, "vram_mib"), ({"when_short": "sleep"}, "when_short"),
               ({"allow_cpu_offload": True}, "offload_min_vram_mib"), ({"allow_cpu_offload": "yes"}, "allow_cpu_offload"),
               ({"offload_min_vram_mib": 100}, "offload_min_vram_mib"), ({"max_wait_s": -1}, "max_wait_s"),
               ({"allow_cpu_offload": True, "offload_min_vram_mib": 20000}, "offload_min_vram_mib"), ({"check_interval_s": 0}, "check_interval_s"),
               ({"surprise": 1}, "surprise"), ({"max_wait_s": True}, "max_wait_s")]
        for d, key in bad:
            with self.assertRaises(GateError, msg=str(d)) as cm:
                policy(**d)
            self.assertIn(key, str(cm.exception))
        with self.assertRaises(GateError):
            gpu_gate.parse_settings({"gpu": {"m": {}}})                       # vram_mib is required
        with self.assertRaises(GateError):
            gpu_gate.parse_settings({"gpu": {"if_probe_unknown": "maybe"}})
        with self.assertRaises(GateError):
            gpu_gate.parse_settings({"nothing": {}})

    def test_comment_keys_are_allowed(self):
        s = gpu_gate.parse_settings({"_comment": "x", "gpu": {"_c": "y", "m": {"_c": "z", "vram_mib": 5}}})
        self.assertEqual(list(s.models), ["m"])


class Decision(unittest.TestCase):
    def probe(self, free, router=0):
        return gpu_gate.Probe(0.0, 24000, free, router)

    def test_loaded_model_needs_no_check(self):
        self.assertEqual(gpu_gate.decide(policy(), self.probe(0), True).kind, gpu_gate.GO_LOADED)

    def test_room_is_free_plus_what_the_router_gives_back(self):
        self.assertEqual(gpu_gate.decide(policy(), self.probe(2000, 9000), False).kind, gpu_gate.GO_ROOM)
        d = gpu_gate.decide(policy(), self.probe(2000, 7000), False)
        self.assertEqual((d.kind, d.need_mib, d.have_mib), (gpu_gate.SHORT, 10000, 9000))

    def test_offload_starts_with_less(self):
        p = policy(vram_mib=20000, allow_cpu_offload=True, offload_min_vram_mib=6000)
        self.assertEqual(gpu_gate.decide(p, self.probe(7000), False).kind, gpu_gate.GO_ROOM)
        self.assertEqual(gpu_gate.decide(p, self.probe(5000), False).kind, gpu_gate.SHORT)

    def test_no_probe(self):
        self.assertEqual(gpu_gate.decide(policy(), None, False, "go").kind, gpu_gate.GO_UNKNOWN)
        self.assertEqual(gpu_gate.decide(policy(), None, False, "wait").kind, gpu_gate.UNKNOWN)
        self.assertEqual(gpu_gate.decide(policy(), None, False, "fail").kind, gpu_gate.UNKNOWN)


class Units(unittest.TestCase):
    """Two engines: only memory that will really be free for the model counts."""
    MAIN, BACKUP = "qodo-llm.service", "qodo-llm-backup.service"

    def probe(self, taken=100.0, free=2000, main=3000, backup=9000):
        units = {self.MAIN: main, self.BACKUP: backup}
        return gpu_gate.Probe(taken, 24000, free, main + backup, units)

    def test_only_the_own_engine_counts(self):
        self.assertEqual(gpu_gate.room_mib(self.probe(), self.MAIN), 5000)
        self.assertEqual(gpu_gate.room_mib(self.probe(), self.BACKUP), 11000)
        self.assertEqual(gpu_gate.room_mib(self.probe(), "other.service"), 2000, "an engine the probe does not measure")

    def test_memory_of_an_engine_that_unloaded_after_the_look_counts(self):
        self.assertEqual(gpu_gate.room_mib(self.probe(taken=100), self.MAIN, {self.BACKUP: 101.0}), 14000)
        self.assertEqual(gpu_gate.room_mib(self.probe(taken=102), self.MAIN, {self.BACKUP: 101.0}), 5000,
                         "a later probe says itself what the engine still holds")
        self.assertEqual(gpu_gate.room_mib(self.probe(taken=100), self.MAIN, {self.MAIN: 101.0}), 5000, "never counted twice")

    def test_spaces_around_a_configured_unit_do_not_matter(self):
        queue = {"upstream": "http://127.0.0.1:1", "models": ["a"], "unit": f" {self.MAIN} "}
        unit = parse_config({"auth": {"key_files": ["/k"]}, "queues": {"A": queue}}).queues["A"].unit
        self.assertEqual(unit, self.MAIN)
        self.assertIsNone(parse_config({"auth": {"key_files": ["/k"]}, "queues": {"A": {**queue, "unit": None}}}).queues["A"].unit)

    def test_without_a_configured_unit(self):
        self.assertEqual(gpu_gate.room_mib(self.probe(), None), 2000, "two engines measured: nothing says which would be freed")
        one = gpu_gate.Probe(100.0, 24000, 2000, 9000, {self.MAIN: 9000})
        self.assertEqual(gpu_gate.room_mib(one, None), 11000)

    def test_a_probe_file_without_units_counts_as_before(self):
        old = gpu_gate.Probe(100.0, 24000, 2000, 9000)
        self.assertEqual(gpu_gate.room_mib(old, self.BACKUP, {self.MAIN: 101.0}), 11000)
        self.assertEqual(gpu_gate.room_mib(old, None), 11000)

    def test_a_short_answer_from_a_probe_older_than_an_unload_is_marked(self):
        p = policy(vram_mib=20000)
        d = gpu_gate.decide(p, self.probe(taken=100), False, "go", self.MAIN, {self.BACKUP: 101.0})
        self.assertEqual((d.kind, d.have_mib, d.settling), (gpu_gate.SHORT, 14000, True))
        self.assertFalse(gpu_gate.decide(p, self.probe(taken=102), False, "go", self.MAIN, {self.BACKUP: 101.0}).settling)
        self.assertFalse(gpu_gate.decide(p, self.probe(taken=100), False, "go", self.MAIN).settling)


class Files(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.dir = tempfile.mkdtemp(prefix="gpugate-")
        self.addCleanup(__import__("shutil").rmtree, self.dir, True)

    def write(self, name, obj):
        p = os.path.join(self.dir, name)
        with open(p, "w") as f:
            f.write(obj if isinstance(obj, str) else json.dumps(obj))
        return p

    def test_probe_file(self):
        now = 1000.0
        ok = self.write("p.json", {"time": 995, "total_mib": 24000, "free_mib": 3000, "router_mib": 9000})
        p = gpu_gate.read_probe(ok, 15, now)
        self.assertEqual((p.free_mib, p.router_mib, p.usable_mib), (3000, 9000, 12000))
        self.assertIsNone(gpu_gate.read_probe(ok, 3, now), "older than max age")
        self.assertIsNone(gpu_gate.read_probe(ok, 15, 995 - 120), "from the future")
        self.assertIsNone(gpu_gate.read_probe(os.path.join(self.dir, "none.json"), 15, now), "missing")
        for bad in ("not json", "[]", json.dumps({"time": 995}), json.dumps({"time": 995, "total_mib": 1, "free_mib": -1, "router_mib": 0}),
                    json.dumps({"time": True, "total_mib": 1, "free_mib": 1, "router_mib": 0})):
            self.assertIsNone(gpu_gate.read_probe(self.write("b.json", bad), 15, now), bad)

    def test_probe_file_with_units(self):
        base = {"time": 995, "total_mib": 24000, "free_mib": 3000, "router_mib": 9000}
        p = gpu_gate.read_probe(self.write("u.json", dict(base, units={"a.service": 9000, "b.service": 0})), 15, 1000.0)
        self.assertEqual(p.units, {"a.service": 9000, "b.service": 0})
        self.assertIsNone(gpu_gate.read_probe(self.write("o.json", base), 15, 1000.0).units, "a probe file of the old probe")
        for units in ([], "a", {"a.service": -1}, {"a.service": "9"}, {"a.service": True}):
            self.assertIsNone(gpu_gate.read_probe(self.write("b.json", dict(base, units=units)), 15, 1000.0), units)

    def test_model_loaded_shapes(self):
        doc = {"data": [{"id": "a", "status": {"value": "loaded"}}, {"id": "b", "status": {"value": "unloaded"}}, {"id": "c", "status": "loaded"}, {"id": "d"}]}
        self.assertEqual([gpu_gate.model_loaded(doc, n) for n in "abcde"], [True, False, True, False, False])
        for junk in (None, [], {"data": None}, {"data": [1]}, "x"):
            self.assertFalse(gpu_gate.model_loaded(junk, "a"))

    def test_settings_reload_keeps_the_last_good_file(self):
        path = self.write("s.json", {"gpu": {"m": {"vram_mib": 100}}})
        clock = [0.0]
        gate = gpu_gate.GpuGate(path, os.path.join(self.dir, "p.json"), 15, clock=lambda: clock[0])
        self.assertEqual(gate.policy("m").vram_mib, 100)
        self.write("s.json", {"gpu": {"m": {"vram_mib": 250}}})
        os.utime(path, (5, 5))
        clock[0] = 3.0
        self.assertEqual(gate.policy("m").vram_mib, 250)
        self.write("s.json", "{broken")
        os.utime(path, (9, 9))
        clock[0] = 6.0
        self.assertEqual(gate.policy("m").vram_mib, 250, "a broken file keeps the old settings")
        self.assertIsNone(gate.policy("other"))

    def test_a_first_load_that_fails_is_an_error(self):
        with self.assertRaises(GateError):
            gpu_gate.GpuGate(os.path.join(self.dir, "missing.json"), "p", 15)


class GateInDispatcher(DispatcherTestCase):
    """The LIGHT queue serves the model "light"; the mock stands in for the router."""

    def settings(self, **kw):
        d = {"vram_mib": 10000, "when_short": "wait", "max_wait_s": 30, "check_interval_s": 0.1}
        d.update(kw)
        return self.put("settings.json", {"gpu": {"light": d}}), d

    def put(self, name, obj):
        p = os.path.join(self.tmp, name)
        tmp = p + ".tmp"
        with open(tmp, "w") as f:
            f.write(json.dumps(obj))
        os.replace(tmp, p)
        return p

    def probe(self, free, router=0, age=0.0):
        self.put("vram.json", {"time": time.time() - age, "total_mib": 24000, "free_mib": free, "router_mib": router})

    async def boot_gate(self, settings=None, **kw):
        self.light.name = "light"                                          # the id the router lists the model under
        sp = self.put("settings.json", {"gpu": {"light": settings or {"vram_mib": 10000, "when_short": "wait", "max_wait_s": 30, "check_interval_s": 0.1}}})
        return await self.boot({"gpu": {"settings_file": sp, "probe_file": os.path.join(self.tmp, "vram.json"), "probe_max_age_s": 5}}, **kw)

    async def result(self, name):
        m = await self.metrics()
        return m.get(f'dispatcher_gpu_gate_total{{queue="LIGHT",result="{name}"}}', 0)

    async def test_enough_room_goes_straight_through(self):
        self.probe(free=12000)
        await self.boot_gate()
        r = await self.chat("light", text("A"))
        self.assertEqual(r.status, 200)
        self.assertEqual(await self.result("room"), 1)

    async def test_short_and_fail_answers_503_without_touching_the_model(self):
        self.probe(free=3000)
        await self.boot_gate({"vram_mib": 10000, "when_short": "fail"})
        r = await self.chat("light", text("A"))
        self.assertEqual(r.status, 503)
        self.assertIn("not enough free GPU memory", r.body.decode())
        self.assertIn("10000", r.body.decode())
        self.assertEqual(self.light.starts, [])
        self.assertEqual(await self.result("short_failed"), 1)

    async def test_short_and_wait_starts_when_room_appears(self):
        self.probe(free=3000)
        await self.boot_gate()
        task = asyncio.ensure_future(self.chat("light", text("W")))
        await self.until(lambda: self.app.gpu_waiting["LIGHT"] == 1, what="the request to wait for room")
        await asyncio.sleep(0.3)
        self.assertEqual(self.light.starts, [])
        self.probe(free=11000)
        r = await asyncio.wait_for(task, 5)
        self.assertEqual(r.status, 200)
        self.assertEqual(self.light.starts, ["W"])
        self.assertEqual(self.app.gpu_waiting["LIGHT"], 0)
        self.assertEqual(await self.result("room_after_wait"), 1)
        m = await self.metrics()
        self.assertGreater(m['dispatcher_gpu_wait_seconds_sum{queue="LIGHT"}'], 0.2)

    async def test_the_wait_does_not_use_up_the_deadline(self):
        self.probe(free=3000)
        await self.boot_gate()
        task = asyncio.ensure_future(self.chat("light", text("D"), deadline=2))
        await self.until(lambda: self.app.gpu_waiting["LIGHT"] == 1)
        await asyncio.sleep(2.5)                                           # longer than the deadline of 2 s
        self.probe(free=11000)
        r = await asyncio.wait_for(task, 5)
        self.assertEqual(r.status, 200)

    async def test_giving_up_after_max_wait(self):
        self.probe(free=3000)
        await self.boot_gate({"vram_mib": 10000, "when_short": "wait", "max_wait_s": 0.5, "check_interval_s": 0.1})
        t0 = time.monotonic()
        r = await self.chat("light", text("G"))
        self.assertEqual(r.status, 503)
        self.assertIn("gave up", r.body.decode())
        self.assertTrue(0.4 < time.monotonic() - t0 < 3)
        self.assertEqual(await self.result("gave_up"), 1)
        self.assertEqual(self.app.gpu_waiting["LIGHT"], 0)

    async def test_waiting_for_ever_ends_when_the_caller_hangs_up(self):
        self.probe(free=3000)
        await self.boot_gate({"vram_mib": 10000, "when_short": "wait", "max_wait_s": None, "check_interval_s": 0.1})
        reader, writer = await asyncio.open_connection("127.0.0.1", DISP)
        writer.write(build_request("POST", "/v1/chat/completions", {"X-Client-Id": "gone"}, chat_body("light", text("H")), self.key))
        await writer.drain()
        await self.until(lambda: self.app.gpu_waiting["LIGHT"] == 1)
        await asyncio.sleep(0.5)
        self.assertEqual(self.app.gpu_waiting["LIGHT"], 1, "still waiting: no limit")
        writer.close()
        await self.until(lambda: self.app.gpu_waiting["LIGHT"] == 0, timeout=3, what="the hang-up to end the wait")
        self.assertEqual(self.light.starts, [])
        self.assertEqual(await self.result("disconnected"), 1)

    async def test_a_loaded_model_is_not_checked(self):
        self.probe(free=0)
        self.light.model_status = "loaded"
        await self.boot_gate({"vram_mib": 10000, "when_short": "fail"})
        await self.until(lambda: self.app.queues["LIGHT"].upstream.cached("models") is not None)
        r = await self.chat("light", text("L"))
        self.assertEqual(r.status, 200)
        self.assertEqual(await self.result("not_needed"), 1)

    async def test_an_unloaded_model_is_checked(self):
        self.probe(free=0)
        self.light.model_status = "unloaded"
        await self.boot_gate({"vram_mib": 10000, "when_short": "fail"})
        await self.until(lambda: self.app.queues["LIGHT"].upstream.cached("models") is not None)
        r = await self.chat("light", text("U"))
        self.assertEqual(r.status, 503)

    async def test_the_probe_that_is_too_old_counts_as_unknown(self):
        self.probe(free=0, age=60)
        await self.boot_gate({"vram_mib": 10000, "when_short": "fail"})
        r = await self.chat("light", text("S"))
        self.assertEqual(r.status, 200, "the default is to go on when the GPU memory cannot be read")
        self.assertEqual(await self.result("unknown_go"), 1)

    async def test_unknown_probe_can_be_made_to_fail(self):
        sp = self.put("settings.json", {"gpu": {"if_probe_unknown": "fail", "light": {"vram_mib": 10000, "when_short": "fail"}}})
        self.light.name = "light"
        await self.boot({"gpu": {"settings_file": sp, "probe_file": os.path.join(self.tmp, "none.json")}})
        r = await self.chat("light", text("X"))
        self.assertEqual(r.status, 503)
        self.assertEqual(await self.result("unknown_failed"), 1)

    async def test_a_model_without_settings_is_not_gated(self):
        self.probe(free=0)
        sp = self.put("settings.json", {"gpu": {"other": {"vram_mib": 10000}}})
        self.light.name = "light"
        await self.boot({"gpu": {"settings_file": sp, "probe_file": os.path.join(self.tmp, "vram.json")}})
        r = await self.chat("light", text("N"))
        self.assertEqual(r.status, 200)

    async def test_without_a_gpu_block_nothing_changes(self):
        await self.boot()
        r = await self.chat("light", text("Z"))
        self.assertEqual(r.status, 200)
        m = await self.metrics()
        self.assertFalse([k for k in m if k.startswith("dispatcher_gpu")])

    async def test_gauges(self):
        self.probe(free=2000, router=9000)
        await self.boot_gate()
        m = await self.metrics()
        self.assertEqual(m["dispatcher_gpu_usable_mib"], 11000)
        self.assertEqual(m["dispatcher_gpu_probe_ok"], 1)
        self.assertEqual(m['dispatcher_gpu_required_mib{queue="LIGHT"}'], 10000)

    async def test_the_request_can_be_cancelled_while_it_waits(self):
        self.probe(free=3000)
        await self.boot_gate({"vram_mib": 10000, "when_short": "wait", "max_wait_s": None, "check_interval_s": 0.1})
        rid = "00000000-0000-4000-8000-0000000000aa"
        task = asyncio.ensure_future(self.chat("light", text("C"), headers={"X-Request-Id": rid}))
        await self.until(lambda: self.app.gpu_waiting["LIGHT"] == 1)
        r = await http("DELETE", f"/v1/requests/{rid}", key=self.key)
        self.assertEqual(r.status, 200, r.body)
        r2 = await asyncio.wait_for(task, 5)
        self.assertEqual(r2.status, 499)
        self.assertEqual(await self.result("cancelled"), 1)


if __name__ == "__main__":
    unittest.main()
