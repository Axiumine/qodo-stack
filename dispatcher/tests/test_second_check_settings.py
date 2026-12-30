"""The `second_check` block of settings.json: defaults, wrong values (off, never an error), reload and --check-config."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import HERE

import gpu_gate
from second_check_settings import SecondCheck, parse, unknown_model

GPU = {"qodo-review": {"vram_mib": 10000}}
WRONG = {
    "must be a JSON object": [1, "on", [], True],
    "unknown key 'modes'": [{"modes": "on"}],
    "second_check.mode": [{"mode": "yes"}, {"mode": True}, {"mode": None}],
    "second_check.model": [{"mode": "on", "model": ""}, {"model": 3}],
    "second_check.max_comments": [{"max_comments": 0}, {"max_comments": 1.5}, {"max_comments": True}, {"max_comments": "3"}, {"max_comments": 10**400}],
    "second_check.max_seconds": [{"max_seconds": 0}, {"max_seconds": float("nan")}, {"max_seconds": float("inf")}],
    "second_check.max_total_seconds": [{"max_total_seconds": -1}, {"max_total_seconds": None}],
}


class Parse(unittest.TestCase):
    def test_off_without_the_block(self):
        self.assertEqual(parse(None), (SecondCheck(), None))
        self.assertEqual(SecondCheck().mode, "off")
        self.assertEqual(gpu_gate.parse_settings({"gpu": GPU}).second_check, SecondCheck())

    def test_values_and_comments(self):
        check, problem = parse({"_comment": "x", "mode": "measure", "model": "big", "max_comments": 3, "max_seconds": 20,
                                "max_total_seconds": 800})
        self.assertIsNone(problem)
        self.assertEqual((check.mode, check.model, check.max_comments, check.max_seconds, check.max_total_seconds),
                         ("measure", "big", 3, 20.0, 800.0))

    def test_a_wrong_value_turns_the_check_off_and_names_the_key(self):
        for words, values in WRONG.items():
            for value in values:
                with self.subTest(value=value):
                    check, problem = parse(value)
                    self.assertEqual(check, SecondCheck())
                    self.assertIn(words, problem)

    def test_a_wrong_block_leaves_the_gpu_settings_as_they_are(self):
        s = gpu_gate.parse_settings({"gpu": GPU, "second_check": {"mode": "maybe"}})
        self.assertEqual(s.models["qodo-review"].vram_mib, 10000)
        self.assertEqual(s.second_check.mode, "off")
        self.assertIn("mode", s.second_check_problem)

    def test_an_unknown_model_matters_only_when_the_check_is_wanted(self):
        self.assertIsNone(unknown_model(SecondCheck(), {"a"}))
        self.assertIsNone(unknown_model(SecondCheck(mode="on", model="a"), {"a"}))
        self.assertIn("no queue serves 'b'", unknown_model(SecondCheck(mode="comment", model="b"), {"a"}))
        self.assertIn("no queue serves 'b'", unknown_model(SecondCheck(mode="measure", model="b"), {"a"}))


class Reload(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sc-", dir=os.environ.get("DISPATCHER_TEST_TMP") or None)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.path = os.path.join(self.tmp, "settings.json")
        self.now = 1000.0

    def write(self, block):
        with open(self.path, "w") as f:
            json.dump({"gpu": GPU, **({} if block is None else {"second_check": block})}, f)
        self.now += 10

    def test_read_again_without_a_restart_and_a_wrong_value_is_logged_once(self):
        self.write(None)
        gate = gpu_gate.GpuGate(self.path, "/nonexistent", 15, clock=lambda: self.now)
        self.assertEqual(gate.second_check().mode, "off")
        self.write({"mode": "on"})
        self.assertEqual(gate.second_check().mode, "on")
        self.write({"mode": "banana"})
        with self.assertLogs("dispatcher.gpu", "INFO") as logs:
            for _ in range(3):
                self.assertEqual(gate.second_check().mode, "off")
                self.now += 10
        errors = [r for r in logs.records if r.levelname == "ERROR"]
        self.assertEqual(len(errors), 1)
        self.assertIn("second_check.mode", errors[0].getMessage())
        self.assertEqual(gate.settings.models["qodo-review"].vram_mib, 10000)

    def test_a_wrong_value_at_start_does_not_stop_the_gate(self):
        self.write({"mode": 1})
        with self.assertLogs("dispatcher.gpu", "ERROR"):
            gate = gpu_gate.GpuGate(self.path, "/nonexistent", 15)
        self.assertEqual(gate.second_check().mode, "off")

    def test_check_config_names_the_wrong_key_and_still_passes(self):
        key = os.path.join(self.tmp, "k.key")
        with open(os.open(key, os.O_WRONLY | os.O_CREAT, 0o600), "w") as f:
            f.write("k" * 32 + "\n")
        config = os.path.join(self.tmp, "config.json")
        with open(config, "w") as f:
            json.dump({"auth": {"key_files": [key]}, "queues": {"REVIEW": {"upstream": "http://127.0.0.1:1", "models": ["qodo-review"]}},
                       "gpu": {"settings_file": self.path, "probe_file": os.path.join(self.tmp, "vram.json")}}, f)
        script = os.path.join(os.path.dirname(HERE), "dispatcher.py")
        for block, words in (({"mode": "on", "max_seconds": "long"}, "second_check.max_seconds"),
                             ({"mode": "on", "model": "nobody"}, "no queue serves 'nobody'"),
                             ({"mode": "on", "model": "qodo-review"}, None)):
            self.write(block)
            r = subprocess.run([sys.executable, "-B", script, config, "--check-config"], capture_output=True, text=True, timeout=20)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("config ok", r.stdout)
            if words:
                self.assertIn(words, r.stderr)
            else:
                self.assertNotIn("second check", r.stderr)


if __name__ == "__main__":
    unittest.main()
