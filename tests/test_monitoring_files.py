"""The files that install the monitoring side: the image, the compose file, the units, the OpenRC scripts, the workflow and the examples.
Static checks only (no container is started): what must hold for them to be safe and to match the programs they start."""
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MON = ROOT / "monitoring"
UNITS = sorted((MON / "systemd").glob("*.service"))
OPENRC = sorted((MON / "openrc").glob("qodo-*"))


def text(path):
    return Path(path).read_text()


def help_of(script):
    return subprocess.run([sys.executable, "-I", str(ROOT / script), "--help"], capture_output=True, text=True, check=True).stdout


class ImageTest(unittest.TestCase):
    CONTAINERFILE = text(MON / "Containerfile")

    def test_every_base_image_is_pinned_by_tag_and_digest(self):
        froms = re.findall(r"^FROM (\S+)", self.CONTAINERFILE, re.M)
        self.assertGreaterEqual(len(froms), 2)
        for ref in froms:
            self.assertRegex(ref, r"^[a-z0-9./_-]+:[A-Za-z0-9._-]+@sha256:[0-9a-f]{64}$", ref)
        self.assertEqual(len({ref for ref in froms}), 1, "the build stage and the final stage use the same base")

    def test_it_runs_as_a_user_that_is_not_root(self):
        user = re.findall(r"^USER (\S+)", self.CONTAINERFILE, re.M)
        self.assertEqual(user, ["10001:10001"])

    def test_no_shell_script_and_no_bash(self):
        entry = re.search(r"^ENTRYPOINT (.*)$", self.CONTAINERFILE, re.M).group(1)
        self.assertNotRegex(entry, r"\b(sh|bash)\b")
        self.assertNotIn("bash", self.CONTAINERFILE.replace("no shell script and no bash", ""))
        self.assertNotRegex(self.CONTAINERFILE, r"COPY .*\.sh\b")

    def test_the_driver_is_installed_from_hashes_and_wheels_only(self):
        self.assertIn("--require-hashes", self.CONTAINERFILE)
        self.assertIn("--only-binary=:all:", self.CONTAINERFILE)
        requirements = text(MON / "requirements.txt")
        self.assertIn("psycopg-binary", requirements)
        for requirement in re.findall(r"^([A-Za-z0-9._\-]+==\S+)", requirements, re.M):
            block = requirements[requirements.index(requirement):].split("\n\n")[0]
            self.assertIn("--hash=sha256:", block, requirement)

    def test_the_context_is_only_what_the_image_needs(self):
        ignore = text(ROOT / ".dockerignore").splitlines()
        self.assertEqual(ignore[1], "*")
        copied = set(re.findall(r"^!(\S+)", "\n".join(ignore), re.M))
        for name in copied:
            self.assertTrue((ROOT / name).is_file(), name)
        self.assertEqual(copied, {"receiver/qodo_webhook_receiver.py", "collector/qodo_recorder.py", "monitoring/requirements.txt"})

    def test_the_build_script_is_posix_sh_and_refuses_a_base_without_digest(self):
        script = text(MON / "build-image.sh")
        self.assertTrue(script.startswith("#!/bin/sh\n"))
        self.assertIn("@sha256", script)
        if shutil.which("sh"):
            self.assertEqual(subprocess.run(["sh", "-n", str(MON / "build-image.sh")]).returncode, 0)


class ComposeTest(unittest.TestCase):
    COMPOSE = text(MON / "compose.yaml")

    def service(self, name):
        match = re.search(rf"^  {name}:\n(.*?)(?=^  \S|\Z)", self.COMPOSE, re.M | re.S)
        self.assertIsNotNone(match, name)
        return match.group(1)

    def test_every_service_has_a_health_check_and_a_restart_policy(self):
        for name in ("receiver", "recorder", "cloudflared"):
            body = self.service(name)
            self.assertIn("healthcheck:", body, name)
        self.assertIn("restart: unless-stopped", self.COMPOSE)
        self.assertEqual(self.COMPOSE.count("restart: unless-stopped"), 2)          # the shared block and cloudflared

    def test_the_hardening_is_there(self):
        for needle in ("read_only: true", "cap_drop: [ALL]", "no-new-privileges:true", "pids_limit", "mem_limit"):
            self.assertGreaterEqual(self.COMPOSE.count(needle), 2, needle)

    def test_selinux_labels_on_the_secret_directories_and_one_directory_for_each_container(self):
        mounts = re.findall(r"^\s+- (\S+):/run/qodo:ro,Z$", self.COMPOSE, re.M)
        self.assertEqual(len(mounts), 2)
        self.assertEqual(len(set(mounts)), 2, "two containers must not share a directory with :Z (the second one would take it from the first)")
        self.assertNotRegex(self.COMPOSE, r":ro,z\b")

    def test_the_tunnel_is_optional_and_pinned(self):
        body = self.service("cloudflared")
        self.assertIn('profiles: ["tunnel"]', body)
        self.assertRegex(body, r"image: \S+:\d[\w.]*@sha256:[0-9a-f]{64}")
        self.assertIn("cloudflared.env", body)
        self.assertNotIn("TUNNEL_TOKEN=", self.COMPOSE)

    def test_the_webhook_port_is_not_published_and_the_metrics_port_is_loopback_by_default(self):
        ports = re.findall(r'^\s+- "([^"]+:\d+:\d+)"$', self.COMPOSE, re.M)
        self.assertEqual(ports, ["${QODO_METRICS_BIND:-127.0.0.1}:9201:9201"])

    def test_the_options_of_the_commands_exist(self):
        recorder_help = help_of("collector/qodo_recorder.py")
        command = re.search(r'command: \["/app/qodo_recorder.py",(.*?)\]\n', self.service("recorder"), re.S).group(1)
        for flag in re.findall(r'"(--[a-z-]+)"', command):
            self.assertIn(flag, recorder_help, flag)
        self.assertIn("--jobs reviews", " ".join(re.findall(r'"([^"]+)"', command)))
        self.assertIn("--healthcheck", help_of("receiver/qodo_webhook_receiver.py"))

    def test_the_variables_the_receiver_is_given_are_ones_it_reads(self):
        source = text(ROOT / "receiver" / "qodo_webhook_receiver.py")
        for name in re.findall(r"^      (QODO_[A-Z_]+):", self.service("receiver"), re.M):
            self.assertIn(name, source, name)


class UnitTest(unittest.TestCase):
    def test_the_units_exist(self):
        self.assertEqual([u.name for u in UNITS], ["qodo-review-recorder.service", "qodo-webhook-receiver.service"])

    def test_sandboxing_and_no_root(self):
        for unit in UNITS:
            body = text(unit)
            for option in ("NoNewPrivileges=yes", "ProtectSystem=strict", "ProtectHome=yes", "PrivateTmp=yes", "PrivateDevices=yes", "RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX",
                           "SystemCallFilter=@system-service", "CapabilityBoundingSet=", "MemoryDenyWriteExecute=yes", "RestrictNamespaces=yes", "LockPersonality=yes",
                           "ProtectKernelTunables=yes", "ProtectControlGroups=yes", "Restart=always"):
                self.assertIn(option, body, f"{unit.name}: {option}")
            user = re.search(r"^User=(\S+)", body, re.M).group(1)
            self.assertNotEqual(user, "root")
            self.assertNotIn("User=root", body)

    def test_each_service_reads_only_its_own_directory(self):
        self.assertNotIn("/etc/qodo-monitoring/recorder", text(MON / "systemd" / "qodo-webhook-receiver.service"))
        self.assertNotIn("/etc/qodo-monitoring/receiver", text(MON / "systemd" / "qodo-review-recorder.service"))

    def test_the_options_exist(self):
        for unit, script in (("qodo-webhook-receiver.service", "receiver/qodo_webhook_receiver.py"), ("qodo-review-recorder.service", "collector/qodo_recorder.py")):
            execstart = re.search(r"^ExecStart=(.*?)(?=^\S|\Z)", text(MON / "systemd" / unit), re.M | re.S).group(1)
            helped = help_of(script)
            for flag in re.findall(r"(--[a-z-]+)", execstart):
                self.assertIn(flag, helped, f"{unit}: {flag}")

    def test_the_reload_is_a_hangup_the_receiver_handles(self):
        self.assertIn("ExecReload=/bin/kill -HUP $MAINPID", text(MON / "systemd" / "qodo-webhook-receiver.service"))
        self.assertIn("SIGHUP", text(ROOT / "receiver" / "qodo_webhook_receiver.py"))


class OpenRcTest(unittest.TestCase):
    def test_scripts_are_posix_sh_for_openrc(self):
        self.assertEqual([p.name for p in OPENRC], ["qodo-review-recorder", "qodo-webhook-receiver"])
        for script in OPENRC:
            body = text(script)
            self.assertTrue(body.startswith("#!/sbin/openrc-run\n"), script.name)
            self.assertNotIn("bash", body.replace("no bash", ""))
            self.assertNotIn("[[", body)
            self.assertIn("command_user=", body)
            self.assertIn("supervise-daemon", body)
            if shutil.which("sh"):
                self.assertEqual(subprocess.run(["sh", "-n", str(script)]).returncode, 0, script.name)

    def test_each_service_reads_only_its_own_directory(self):
        self.assertNotIn("/recorder/", text(MON / "openrc" / "qodo-webhook-receiver"))
        self.assertNotIn("/receiver/", text(MON / "openrc" / "qodo-review-recorder"))


class WorkflowTest(unittest.TestCase):
    WORKFLOW = text(ROOT / ".github" / "workflows" / "monitoring-image.yml")

    def test_every_action_is_pinned_by_commit(self):
        uses = re.findall(r"^\s+uses: (\S+)", self.WORKFLOW, re.M)
        self.assertGreaterEqual(len(uses), 5)
        for use in uses:
            self.assertRegex(use, r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$", use)
        self.assertEqual(len(re.findall(r"@[0-9a-f]{40} # v\d+\.\d+\.\d+$", self.WORKFLOW, re.M)), len(uses))          # with the version as a comment, as org workflows do

    def test_it_never_runs_for_a_pull_request_and_is_off_in_a_fork_until_its_owner_turns_it_on(self):
        self.assertNotIn("pull_request", self.WORKFLOW)
        self.assertIn("if: ${{ vars.QODO_IMAGE_BUILD == 'true' }}", self.WORKFLOW)
        self.assertIn("OFF IN A FORK", self.WORKFLOW)
        self.assertIn("permissions: {}", self.WORKFLOW)
        self.assertEqual(self.WORKFLOW.count("packages: write"), 1)


class ExamplesTest(unittest.TestCase):
    def test_the_example_env_files_hold_no_real_value(self):
        env = text(MON / "qodo-monitoring.env.example")
        values = dict(line.split("=", 1) for line in env.splitlines() if re.match(r"^[A-Z_]+=", line))
        self.assertEqual(values["QODO_PG_HOST"], "postgres.example.org")
        for key in values:
            self.assertNotRegex(key, r"SECRET|PASSWORD|TOKEN|KEY")
        self.assertEqual(text(MON / "cloudflared.env.example").count("TUNNEL_TOKEN=\n"), 1)
        self.assertNotRegex(text(MON / "cloudflared.env.example"), r"TUNNEL_TOKEN=\S")

    def test_real_env_files_are_not_committed_by_accident(self):
        ignored = text(ROOT / ".gitignore")
        self.assertIn("monitoring/*.env", ignored)

    def test_the_scrape_config_points_at_the_metrics_port(self):
        self.assertIn('targets: ["127.0.0.1:9201"]', text(MON / "prometheus-scrape.yml"))
        self.assertIn("job_name: qodo-webhook-receiver", text(MON / "prometheus-scrape.yml"))


if __name__ == "__main__":
    unittest.main()
