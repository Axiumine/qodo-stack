"""render.py and the scripts around it: the files rendered from the example settings are complete, the settings are followed,
a missing setting is named. Nothing is installed and no root is needed."""

from __future__ import annotations

import configparser
import json
import os
import shutil
import subprocess
import tempfile
import unittest

ROLLOUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(ROLLOUT)
EXAMPLE = os.path.join(ROLLOUT, "site.env.example")
ALL = ("config", "models", "llm-unit", "dispatcher-unit", "metrics-unit", "recorder-unit", "audit-unit", "vhost", "grafana", "caller")
BASH = shutil.which("bash")


@unittest.skipUnless(BASH, "needs bash")
class Render(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        with open(EXAMPLE, encoding="utf-8") as f:
            self.settings = f.read()
        self.set("QODO_WORKFLOW", "example-org/.github/.github/workflows/pr-agent.yml@" + "a" * 40)

    def set(self, name, value):
        lines = [ln for ln in self.settings.splitlines() if not ln.startswith(name + "=")]
        self.settings = "\n".join(lines + [f'{name}="{value}"']) + "\n"

    def run_bash(self, script):
        path = os.path.join(self.tmp.name, "site.env")
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.settings)
        env = {"PATH": os.environ["PATH"], "QODO_SITE_ENV": path, "PYTHONDONTWRITEBYTECODE": "1"}
        return subprocess.run([BASH, "-c", script], env=env, capture_output=True, text=True, cwd=ROOT)

    def render(self, *names):
        out = os.path.join(self.tmp.name, "out")
        done = self.run_bash(f". rollout/site.sh; AUDIT=yes python3 -I -B rollout/render.py {out} {' '.join(names)}")
        return done, out

    def read(self, out, name):
        with open(os.path.join(out, name), encoding="utf-8") as f:
            return f.read()

    def test_the_example_settings_render_completely(self):
        done, out = self.render(*ALL)
        self.assertEqual(done.returncode, 0, done.stderr)
        for name in os.listdir(out):
            self.assertNotRegex(self.read(out, name), r"@[A-Z][A-Z0-9_]*@", name)
        ini = configparser.ConfigParser(comment_prefixes=(";",))
        ini.read_string("[top]\n" + self.read(out, "models.ini"))
        self.assertEqual(ini["qodo-review"]["model"], "/opt/models/prism-ml--Ternary-Bonsai-2.5-27B-GGUF/Ternary-Bonsai-2.5-27B-Q2_0.gguf")
        self.assertTrue(ini["qodo-backup"]["model"].startswith("/opt/models/"))

    def test_the_settings_are_followed(self):
        for name, value in (("QODO_ROUTER_PORT", "18080"), ("QODO_DISPATCHER_PORT", "18092"), ("QODO_LLM_USER", "models"),
                            ("QODO_GPU", "1"), ("QODO_PG_DB", "reviews"), ("QODO_PG_PORT", "6432"), ("MODELS_DIR", "/srv/m"),
                            ("QODO_BACKUP_MODEL", "/data/other.gguf"), ("QODO_TEXTFILE_DIR", "/var/lib/prometheus/node-exporter")):
            self.set(name, value)
        done, out = self.render(*ALL)
        self.assertEqual(done.returncode, 0, done.stderr)
        config = json.loads(self.read(out, "config.json"))
        self.assertEqual(config["listen"]["port"], 18092)
        self.assertEqual({q["upstream"] for q in config["queues"].values()}, {"http://127.0.0.1:18080"})
        self.assertEqual((config["audit"]["dbname"], config["audit"]["port"], config["audit"]["host"]), ("reviews", 6432, "192.0.2.10"))
        unit = self.read(out, "qodo-llm.service")
        for needle in ("User=models", "CUDA_VISIBLE_DEVICES=1", "--port 18080"):
            self.assertIn(needle, unit)
        self.assertIn("model = /data/other.gguf", self.read(out, "models.ini"))
        self.assertIn("/var/lib/prometheus/node-exporter/qodo.prom", self.read(out, "qodo-metrics.service"))
        self.assertEqual(self.read(out, "vhost.conf").count("127.0.0.1:18092"), 6)
        self.assertIn('url: "192.0.2.10:6432"', self.read(out, "qodo-pg.yaml"))

    def test_hidden_paths_reach_both_units(self):
        self.set("QODO_HIDE_PATHS", "/media/disk /etc/ssl/own/")
        done, out = self.render("llm-unit", "dispatcher-unit")
        self.assertEqual(done.returncode, 0, done.stderr)
        for name in ("qodo-llm.service", "qodo-dispatcher.service"):
            line = [ln for ln in self.read(out, name).splitlines() if ln.startswith("InaccessiblePaths=")][0]
            self.assertTrue(line.endswith(" -/media/disk -/etc/ssl/own"), line)

    def test_a_hidden_path_that_would_break_the_services_is_refused(self):
        self.set("MODELS_DIR", "/data/models")
        for value in ("/data", "/data/models/", "/etc", "/", "relative/path", "/a/../b", "/x%h"):
            self.set("QODO_HIDE_PATHS", value)
            done, _ = self.render("llm-unit")
            self.assertNotEqual(done.returncode, 0, value)
            self.assertIn("QODO_HIDE_PATHS", done.stderr)

    def test_a_refused_vhost_leaves_the_earlier_one(self):
        # stubs only: no root, nothing outside the temporary folder
        bin_dir, conf = os.path.join(self.tmp.name, "bin"), os.path.join(self.tmp.name, "conf")
        os.makedirs(bin_dir)
        os.makedirs(conf)
        for name, body in (("id", "echo 0"), ("systemctl", "exit 0"), ("ngx", '[ "$1" = -v ] && exit 0; exit 1')):
            path = os.path.join(bin_dir, name)
            with open(path, "w", encoding="utf-8") as f:
                f.write(f"#!/bin/sh\n{body}\n")
            os.chmod(path, 0o755)
        real, link = os.path.join(self.tmp.name, "real.conf"), os.path.join(conf, "qodo.example.org.conf")
        with open(real, "w", encoding="utf-8") as f:
            f.write("earlier\n")
        os.symlink(real, link)
        for name, value in (("QODO_HOSTNAME", "qodo.example.org"), ("QODO_ENDPOINT_DEV", ""), ("QODO_TLS_CERT", real),
                            ("QODO_TLS_KEY", real), ("NGINX_BIN", os.path.join(bin_dir, "ngx")), ("NGINX_CONF_DIR", conf)):
            self.set(name, value)
        done = self.run_bash(f'PATH="{bin_dir}:$PATH" bash rollout/lan/endpoint.sh')
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("nginx refused", done.stderr)
        self.assertEqual(os.readlink(link), real)
        self.assertEqual(self.read(self.tmp.name, "real.conf"), "earlier\n")

    def test_sslmode_require_needs_no_ca_certificate(self):
        self.set("QODO_PG_SSLMODE", "require")
        self.set("QODO_PG_CA_CERT", "")
        done, out = self.render("config", "audit-unit", "recorder-unit", "grafana")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("sslrootcert", json.loads(self.read(out, "config.json"))["audit"])
        for name in ("audit.conf", "qodo-recorder.service", "qodo-pg.yaml"):
            self.assertNotIn("pg-nodes.crt", self.read(out, name), name)
            self.assertNotRegex(self.read(out, name), r"(?m)^\s*sslRootCertFile", name)

    def test_a_missing_setting_is_named(self):
        self.set("QODO_HOSTNAME", "")
        done, _ = self.render("vhost")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("QODO_HOSTNAME", done.stderr)
        self.set("LLAMA_DIR", "")
        self.set("MODELS_DIR", "")
        done = self.run_bash(". rollout/site.sh; need LLAMA_DIR MODELS_DIR")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("LLAMA_DIR MODELS_DIR", done.stderr)

    def test_a_workflow_that_is_not_pinned_is_refused(self):
        for value in ("example-org/.github/.github/workflows/pr-agent.yml@main",
                      "example-org/.github/.github/workflows/pr-agent.yml@" + "0" * 40):
            self.set("QODO_WORKFLOW", value)
            done, _ = self.render("caller")
            self.assertNotEqual(done.returncode, 0, value)
            self.assertIn("QODO_WORKFLOW", done.stderr)

    def test_a_version_tag_is_accepted(self):
        self.set("QODO_WORKFLOW", "example-org/qodo-stack/.github/workflows/pr-agent-review.yml@v1")
        done, _ = self.render("caller")
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_setup_render_mode_needs_no_root(self):
        out = os.path.join(self.tmp.name, "rendered")
        done = self.run_bash(f"bash rollout/setup-qodo.sh --render {out} && bash rollout/lan/endpoint.sh --render {out}")
        self.assertEqual(done.returncode, 0, done.stderr)
        for name in ("config.json", "models.ini", "qodo-llm.service", "qodo-dispatcher.service", "settings.json", "vhost.conf"):
            self.assertTrue(os.path.isfile(os.path.join(out, name)), name)

    def test_check_reports_every_missing_item_at_once(self):
        self.set("LLAMA_DIR", "/nonexistent/llama")
        self.set("MODELS_DIR", "/nonexistent/models")
        done = self.run_bash("bash rollout/check.sh model-host")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        for needle in ("/nonexistent/llama/llama-server", "QODO_REVIEW_MODEL", "QODO_BACKUP_MODEL", "item(s) missing"):
            self.assertIn(needle, done.stdout)


if __name__ == "__main__":
    unittest.main()
