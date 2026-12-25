"""GPU probe: parsing of nvidia-smi output, which processes belong to the router, the file it writes."""

from __future__ import annotations

import json
import os
import tempfile
import time
import unittest

import helpers  # noqa: F401  (puts the dispatcher folder on sys.path)
import gpu_probe

CG_ROUTER = "0::/system.slice/qodo-llm.service\n"
CG_CHILD = "0::/system.slice/qodo-llm.service/child\n"
CG_OTHER = "0::/system.slice/other-llm.service\n"
CG_LOOKALIKE = "0::/system.slice/not-qodo-llm.service\n"


class Parsing(unittest.TestCase):
    def test_memory(self):
        self.assertEqual(gpu_probe.parse_memory("24467, 11200\n"), (24467, 11200))
        for bad in ("", "24467\n", "a, b\n", "1, 2, 3\n", "No devices were found\n"):
            with self.assertRaises(ValueError, msg=bad):
                gpu_probe.parse_memory(bad)

    def test_apps(self):
        self.assertEqual(gpu_probe.parse_apps("1234, 9600\n5678, 300\n"), [(1234, 9600), (5678, 300)])
        self.assertEqual(gpu_probe.parse_apps(""), [])
        self.assertEqual(gpu_probe.parse_apps("garbage\n12, x\n[N/A], 5\n7, 8\n"), [(7, 8)])

    def test_unit_match(self):
        self.assertTrue(gpu_probe.in_unit(CG_ROUTER, "qodo-llm.service"))
        self.assertTrue(gpu_probe.in_unit(CG_CHILD, "qodo-llm.service"))
        self.assertFalse(gpu_probe.in_unit(CG_OTHER, "qodo-llm.service"))
        self.assertFalse(gpu_probe.in_unit(CG_LOOKALIKE, "qodo-llm.service"))
        self.assertFalse(gpu_probe.in_unit("", "qodo-llm.service"))

    def test_router_memory_counts_only_the_router_and_survives_a_vanished_process(self):
        cg = {10: CG_ROUTER, 11: CG_CHILD, 12: CG_OTHER}

        def read(pid):
            if pid == 13:
                raise FileNotFoundError(pid)
            return cg[pid]
        apps = [(10, 9000), (11, 600), (12, 5000), (13, 100)]
        self.assertEqual(gpu_probe.router_mib(apps, "qodo-llm.service", read), 9600)


class SeveralUnits(unittest.TestCase):
    MAIN, BACKUP = "qodo-llm.service", "qodo-llm-backup.service"
    CGROUPS = {10: CG_ROUTER, 11: "0::/system.slice/qodo-llm-backup.service\n", 12: CG_OTHER}

    def smi(self, *args, gpu):
        return "24467, 11200\n" if "--query-gpu=memory.total,memory.free" in args else "10, 9600\n11, 700\n12, 5000\n"

    def test_each_unit_gets_its_own_memory(self):
        s = gpu_probe.sample([self.MAIN, self.BACKUP], 0, read_cgroup=self.CGROUPS.__getitem__, smi=self.smi)
        self.assertEqual(s["units"], {self.MAIN: 9600, self.BACKUP: 700})
        self.assertEqual(s["router_mib"], 10300)

    def test_one_unit_as_before_and_a_unit_that_holds_nothing(self):
        s = gpu_probe.sample(self.MAIN, 0, read_cgroup=self.CGROUPS.__getitem__, smi=self.smi)
        self.assertEqual((s["router_mib"], s["units"]), (9600, {self.MAIN: 9600}))
        s = gpu_probe.sample([self.MAIN, "stopped.service"], 0, read_cgroup=self.CGROUPS.__getitem__, smi=self.smi)
        self.assertEqual(s["units"]["stopped.service"], 0)

    def test_memory_let_go_during_the_look_is_never_counted_twice(self):
        held = {"mib": 9600}

        def smi(*args, gpu):                              # the engine unloads right after the first of the two commands
            now, held["mib"] = held["mib"], 0
            return f"24467, {24467 - now}\n" if "--query-gpu=memory.total,memory.free" in args else f"10, {now}\n"
        s = gpu_probe.sample(self.MAIN, 0, read_cgroup=lambda pid: CG_ROUTER, smi=smi)
        self.assertLessEqual(s["free_mib"] + s["units"][self.MAIN], s["total_mib"])
        self.assertEqual((s["free_mib"], s["units"][self.MAIN]), (14867, 0))

    def test_the_sample_is_stamped_before_the_look(self):
        looked = []

        def smi(*args, gpu):
            looked.append(time.time())
            time.sleep(0.15)
            return self.smi(*args, gpu=gpu)
        s = gpu_probe.sample(self.MAIN, 0, read_cgroup=lambda pid: CG_ROUTER, smi=smi)
        self.assertLessEqual(s["time"], looked[0])

    def test_the_option_is_repeatable_and_has_the_old_default(self):
        seen = []
        saved = gpu_probe.sample
        gpu_probe.sample = lambda units, gpu: seen.append(units) or {"time": 1}
        try:
            with tempfile.TemporaryDirectory() as d:
                out = os.path.join(d, "v.json")
                gpu_probe.main(["--out", out, "--once"])
                gpu_probe.main(["--out", out, "--once", "--unit", self.MAIN, "--unit", self.BACKUP])
        finally:
            gpu_probe.sample = saved
        self.assertEqual(seen, [[self.MAIN], [self.MAIN, self.BACKUP]])


class Sampling(unittest.TestCase):
    def test_sample_and_file(self):
        def smi(*args, gpu):
            self.assertEqual(gpu, 0)
            return "24467, 11200\n" if "--query-gpu=memory.total,memory.free" in args else "10, 9600\n"
        s = gpu_probe.sample("qodo-llm.service", 0, read_cgroup=lambda pid: CG_ROUTER, smi=smi)
        self.assertEqual((s["total_mib"], s["free_mib"], s["router_mib"]), (24467, 11200, 9600))
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "vram.json")
            gpu_probe.write_atomic(path, s)
            self.assertEqual(json.load(open(path)), s)
            self.assertEqual(oct(os.stat(path).st_mode & 0o777), "0o644")
            self.assertEqual(os.listdir(d), ["vram.json"], "no temporary file is left")

    def test_the_file_is_read_by_the_gate(self):
        import gpu_gate
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "vram.json")
            gpu_probe.write_atomic(path, {"time": 100.0, "total_mib": 24467, "free_mib": 11200, "router_mib": 9600})
            p = gpu_gate.read_probe(path, 15, 105.0)
            self.assertEqual(p.usable_mib, 20800)


if __name__ == "__main__":
    unittest.main()
