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


class RenderCase(unittest.TestCase):
    """A temporary site.env (the example, changed by set) and render.py run with it."""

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
        env = {"PATH": os.environ["PATH"], "QODO_SITE_ENV": path, "PYTHONDONTWRITEBYTECODE": "1",
               "QODO_LAYOUT_MARK": os.path.join(self.tmp.name, "single-engine")}
        return subprocess.run([BASH, "-c", script], env=env, capture_output=True, text=True, cwd=ROOT)

    def render(self, *names):
        out = os.path.join(self.tmp.name, "out")
        done = self.run_bash(f". rollout/site.sh; AUDIT=yes python3 -I -B rollout/render.py {out} {' '.join(names)}")
        return done, out

    def read(self, out, name):
        with open(os.path.join(out, name), encoding="utf-8") as f:
            return f.read()


@unittest.skipUnless(BASH, "needs bash")
class Render(RenderCase):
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

    def test_the_thinking_budget_is_off_unless_it_is_set(self):
        def queues():
            done, out = self.render("config")
            self.assertEqual(done.returncode, 0, done.stderr)
            return json.loads(self.read(out, "config.json"))["queues"]
        self.assertNotIn("think_reserve_tokens", queues()["REVIEW"])
        self.set("QODO_REVIEW_THINK_RESERVE", "2048")
        got = queues()
        self.assertEqual(got["REVIEW"]["think_reserve_tokens"], 2048)
        self.assertTrue(got["REVIEW"]["think_reserve_message"].strip())
        self.assertNotIn("think_reserve_tokens", got["BACKUP"])

    def test_a_thinking_reserve_that_is_no_number_is_refused(self):
        for value in ("0", "-1", "2k", "2048.0"):
            self.set("QODO_REVIEW_THINK_RESERVE", value)
            done, _ = self.render("config")
            self.assertNotEqual(done.returncode, 0, value)
            self.assertIn("QODO_REVIEW_THINK_RESERVE", done.stderr, value)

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


TWO = ("config", "models", "llm-unit", "dispatcher-unit", "backup-models", "llm-backup-unit")
MAIN, BACKUP = "qodo-llm.service", "qodo-llm-backup.service"
OWN = ("Description=", "Environment=HOME=", "Environment=LD_LIBRARY_PATH=", "StateDirectory=", "ExecStart=", "--host ", "RequiresMountsFor=")


@unittest.skipUnless(BASH, "needs bash")
class TwoEngines(RenderCase):
    """QODO_REVIEW_LLAMA_DIR: the main model on an engine of its own, the backup on LLAMA_DIR."""

    def setUp(self):
        super().setUp()
        self.set("QODO_REVIEW_LLAMA_DIR", "/opt/review-engine")

    def preset(self, out, name):
        ini = configparser.ConfigParser(comment_prefixes=(";",))
        ini.read_string("[top]\n" + self.read(out, name))
        return {s: dict(ini[s]) for s in ini.sections() if s != "top"}

    def lines(self, out, name):
        return [ln.strip() for ln in self.read(out, name).splitlines() if ln.strip() and not ln.startswith("#")]

    def done(self, *names):
        done, out = self.render(*(names or TWO))
        self.assertEqual(done.returncode, 0, done.stderr)
        return out

    def test_each_engine_has_its_folder_port_preset_and_state(self):
        out = self.done()
        for name, engine, libs, port, ini, state in (
                (MAIN, "/opt/review-engine", "/opt/review-engine", "8080", "models.ini", "qodo-llm"),
                (BACKUP, "/opt/llama.cpp", "/opt/llama.cpp", "8083", "models-backup.ini", "qodo-llm-backup")):
            body = self.read(out, name)
            self.assertNotRegex(body, r"@[A-Z][A-Z0-9_]*@")
            self.assertIn(f"ExecStart={engine}/llama-server \\\n", body)
            self.assertIn(f"Environment=LD_LIBRARY_PATH={libs}:/usr/local/cuda/lib64\n", body)
            self.assertIn(f"--port {port} --models-preset /etc/qodo-llm/{ini} --models-max 1", body)
            self.assertIn(f"StateDirectory={state}\n", body)
            self.assertIn(f"RequiresMountsFor={engine} /opt/models\n", body)

    def test_both_units_have_the_same_sandbox(self):
        out = self.done()
        rest = [sorted(ln for ln in self.lines(out, n) if not ln.startswith(OWN)) for n in (MAIN, BACKUP)]
        self.assertEqual(rest[0], rest[1])
        for want in ("User=llmrun", "ProtectSystem=strict", "IPAddressDeny=any", "IPAddressAllow=localhost", "NoNewPrivileges=yes"):
            self.assertIn(want, rest[0])

    def test_each_engine_gets_the_preset_of_its_model(self):
        self.set("QODO_REVIEW_ENGINE_MODEL", "other/review.gguf")
        self.set("QODO_REVIEW_OPTIONS", "spec-type=draft-mtp spec-draft-n-max=2")
        self.set("QODO_REVIEW_ENGINE_OPTIONS", "ubatch-size=256 threads=6")
        out = self.done()
        main, backup = self.preset(out, "models.ini"), self.preset(out, "models-backup.ini")
        self.assertEqual((list(main), list(backup)), (["qodo-review"], ["qodo-backup"]))
        review = main["qodo-review"]
        self.assertEqual(review["model"], "/opt/models/other/review.gguf")
        self.assertEqual((review["spec-type"], review["spec-draft-n-max"], review["ubatch-size"], review["threads"]), ("draft-mtp", "2", "256", "6"))
        self.assertEqual(self.read(out, "models.ini").count("threads ="), 1, "a key the preset had is replaced, not repeated")
        self.assertNotIn("spec-type", backup["qodo-backup"])
        self.assertEqual(review["n-gpu-layers"], "99")
        self.assertEqual(backup["qodo-backup"]["fit"], "on")
        for name in ("models.ini", "models-backup.ini"):
            self.assertIn("\nversion = 1\n", self.read(out, name))

    def test_the_backup_preset_is_the_one_of_the_single_router(self):
        two = self.preset(self.done(), "models-backup.ini")["qodo-backup"]
        self.set("QODO_REVIEW_LLAMA_DIR", "")
        self.assertEqual(self.preset(self.done("models"), "models.ini")["qodo-backup"], two)

    def test_the_dispatcher_takes_turns_between_the_two_routers(self):
        self.set("QODO_ROUTER_PORT", "18080")
        self.set("QODO_BACKUP_ROUTER_PORT", "18083")
        config = json.loads(self.read(self.done(), "config.json"))
        got = {n: (q["upstream"], q["unit"], q["exclusive_group"], q["unload_timeout_s"]) for n, q in config["queues"].items()}
        self.assertEqual(got, {"REVIEW": ("http://127.0.0.1:18080", MAIN, "gpu", 30),
                               "BACKUP": ("http://127.0.0.1:18083", BACKUP, "gpu", 30)})
        with open(os.path.join(ROLLOUT, "qodo-gpu-probe.service"), encoding="utf-8") as f:
            self.assertIn(f"--unit {MAIN} --unit {BACKUP}\n", f.read())

    def test_the_library_path_of_the_review_engine_can_be_set(self):
        self.set("QODO_REVIEW_LIB_PATH", "/opt/review-engine")
        out = self.done()
        self.assertIn("Environment=LD_LIBRARY_PATH=/opt/review-engine\n", self.read(out, MAIN))
        self.assertIn("Environment=LD_LIBRARY_PATH=/opt/llama.cpp:/usr/local/cuda/lib64\n", self.read(out, BACKUP))

    def test_the_mark_of_single_engine_keeps_to_one_router(self):
        self.set("QODO_REVIEW_ENGINE_MODEL", "only-the-own-engine-loads-this.gguf")
        with open(os.path.join(self.tmp.name, "single-engine"), "w", encoding="utf-8"):
            pass
        out = self.done("config", "models", "llm-unit")
        config = json.loads(self.read(out, "config.json"))
        for q in config["queues"].values():
            self.assertEqual((q["upstream"], q["unit"], q.get("exclusive_group")), ("http://127.0.0.1:8080", MAIN, None))
        self.assertIn("ExecStart=/opt/llama.cpp/llama-server", self.read(out, MAIN))
        preset = self.preset(out, "models.ini")
        self.assertEqual(list(preset), ["qodo-review", "qodo-backup"])
        self.assertTrue(preset["qodo-review"]["model"].endswith("Q2_0.gguf"), "QODO_REVIEW_MODEL, which LLAMA_DIR loads")
        done, _ = self.render("llm-backup-unit")
        self.assertNotEqual(done.returncode, 0)

    def test_a_preset_line_that_is_not_one_is_refused(self):
        for value in ("spec-type", "=2", "model=/x.gguf", "[other]=1", "Threads=4"):
            self.set("QODO_REVIEW_OPTIONS", value)
            done, _ = self.render("models")
            self.assertNotEqual(done.returncode, 0, value)
            self.assertIn("QODO_REVIEW_OPTIONS", done.stderr)

    def test_hidden_paths_may_not_hide_the_review_engine(self):
        self.set("QODO_HIDE_PATHS", "/opt/review-engine")
        done, _ = self.render("llm-unit")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("QODO_HIDE_PATHS", done.stderr)

    def test_setup_renders_both_layouts(self):
        for flags, backup in (("", True), ("--single-engine", False), ("--two-engines", True)):
            out = os.path.join(self.tmp.name, "r" + flags)
            done = self.run_bash(f"bash rollout/setup-qodo.sh {flags} --render {out}")
            self.assertEqual(done.returncode, 0, done.stderr)
            for name in (BACKUP, "models-backup.ini"):
                self.assertEqual(os.path.exists(os.path.join(out, name)), backup, (flags, name))
        done = self.run_bash("bash rollout/setup-qodo.sh --wrong")
        self.assertEqual(done.returncode, 2)

    def test_two_engines_need_the_folder(self):
        self.set("QODO_REVIEW_LLAMA_DIR", "")
        done = self.run_bash(f"bash rollout/setup-qodo.sh --two-engines --render {os.path.join(self.tmp.name, 'x')}")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("QODO_REVIEW_LLAMA_DIR", done.stderr)

    def test_check_names_what_the_second_engine_misses(self):
        self.set("QODO_REVIEW_LLAMA_DIR", "/nonexistent/review-engine")
        self.set("QODO_REVIEW_ENGINE_MODEL", "/nonexistent/review.gguf")
        self.set("QODO_REVIEW_OPTIONS", "broken")
        self.set("QODO_BACKUP_ROUTER_PORT", "8092")
        done = self.run_bash("bash rollout/check.sh model-host")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        for needle in ("/nonexistent/review-engine/llama-server", "/nonexistent/review.gguf", "QODO_REVIEW_OPTIONS", "QODO_BACKUP_ROUTER_PORT"):
            self.assertIn(needle, done.stdout)


if __name__ == "__main__":
    unittest.main()
