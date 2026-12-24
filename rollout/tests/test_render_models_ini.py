"""render_models_ini.py: the GPU lines follow allow_cpu_offload, everything else stays."""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import render_models_ini as r   # noqa: E402

INI = """; comment
version = 1

[qodo-review]
model = /m/review.gguf
ctx-size = 49152
n-gpu-layers = 99
flash-attn = on

[qodo-backup]
; keep this comment
model = /m/backup.gguf
fit = off
ngl = 12
threads = 8
"""


def settings(review_offload, backup_offload):
    return {"gpu": {"_c": "x", "if_probe_unknown": "go", "qodo-review": {"allow_cpu_offload": review_offload},
                    "qodo-backup": {"allow_cpu_offload": backup_offload}}}


class Render(unittest.TestCase):
    def test_no_offload_pins_everything_on_the_gpu(self):
        out = r.render(settings(False, True), INI)
        review = out.split("[qodo-backup]")[0]
        self.assertIn("model = /m/review.gguf\nn-gpu-layers = 99\nfit = off\nctx-size = 49152", review)
        self.assertEqual(review.count("n-gpu-layers"), 1)

    def test_offload_lets_llama_cpp_fit(self):
        out = r.render(settings(False, True), INI)
        backup = out.split("[qodo-backup]")[1]
        self.assertIn("model = /m/backup.gguf\nfit = on\nthreads = 8", backup)
        for gone in ("fit = off", "ngl", "n-gpu-layers"):
            self.assertNotIn(gone, backup)

    def test_comments_and_other_keys_stay_and_it_is_idempotent(self):
        out = r.render(settings(False, True), INI)
        self.assertIn("; comment", out)
        self.assertIn("; keep this comment", out)
        self.assertIn("flash-attn = on", out)
        self.assertEqual(r.render(settings(False, True), out), out)

    def test_a_section_that_is_not_in_the_settings_is_left_alone(self):
        s = {"gpu": {"qodo-review": {"allow_cpu_offload": True}}}
        out = r.render(s, INI)
        self.assertIn("fit = off\nngl = 12", out)

    def test_errors(self):
        with self.assertRaises(ValueError):
            r.render({"gpu": {"nope": {"allow_cpu_offload": False}}}, INI)
        with self.assertRaises(ValueError):
            r.render({"gpu": {"qodo-review": {"allow_cpu_offload": "yes"}}}, INI)
        with self.assertRaises(ValueError):
            r.render({}, INI)
        with self.assertRaises(ValueError):
            r.render({"gpu": {"a": {}}}, "[a]\nctx-size = 1\n")

    def test_a_section_in_the_preset_of_another_engine_is_not_missing(self):
        review, backup = INI.split("[qodo-backup]")
        backup = "[qodo-backup]" + backup
        out = r.render(settings(False, True), review, r.sections(backup))
        self.assertIn("n-gpu-layers = 99\nfit = off", out)
        with self.assertRaises(ValueError):
            r.render(settings(False, True), review)
        with self.assertRaises(ValueError):
            r.render({"gpu": {"qodo-review": {}, "nope": {}}}, review, r.sections(backup))

    def test_the_shipped_files_render(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        import json
        s = json.load(open(os.path.join(here, "settings.example.json")))
        out = r.render(s, open(os.path.join(here, "models.ini")).read())
        self.assertEqual(out.split("[qodo-review]")[1].split("[qodo-backup]")[0].count("n-gpu-layers = 99"), 1)
        self.assertIn("fit = on", out.split("[qodo-backup]")[1])


if __name__ == "__main__":
    unittest.main()
