"""GPU probe: parsing of nvidia-smi output, which processes belong to the router, the file it writes."""

from __future__ import annotations

import json
import os
import tempfile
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
