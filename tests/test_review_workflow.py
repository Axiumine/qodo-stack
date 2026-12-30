"""The script of the review step (.github/workflows/pr-agent-review.yml), run with a stand-in Python: when the environment on the runner is
made, made again, or reused. Nothing is downloaded."""
import os
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "pr-agent-review.yml"
BASH = shutil.which("bash")

# What the step calls Python for. `import pr_agent` works only where this environment's pip has installed it.
PYTHON = """#!/bin/sh
here=$(dirname "$0")
case "$1 $2" in
  "-c import pr_agent") [ -f "$here/../installed" ] ;;
  "-c "*) exit 0 ;;
  "-m venv") mkdir -p "$3/bin" && cp "$0" "$3/bin/python" && cp "$here/pip" "$3/bin/pip" ;;
  "-m pr_agent.servers.github_action_runner") echo review >> "$LOG" ;;
esac
"""
PIP = """#!/bin/sh
echo install >> "$LOG"
touch "$(dirname "$0")/../installed"
"""


def step_script():
    step = WORKFLOW.read_text().split("      - name: PR-Agent\n", 1)[1]
    block = []
    for line in step.split("        run: |\n", 1)[1].splitlines():
        if line and not line.startswith(" " * 10):
            break
        block.append(line)
    return textwrap.dedent("\n".join(block))


@unittest.skipUnless(BASH, "needs bash")
class EnvironmentTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        tools = root / "tools" / "Python" / "3.13.0" / "x64" / "bin"
        tools.mkdir(parents=True)
        for name, content in (("python3", PYTHON), ("pip", PIP)):
            (tools / name).write_text(content)
            (tools / name).chmod(0o755)
        self.log = root / "log"
        self.venv = root / "home" / ".cache" / "pr-agent" / "0.51.0"
        self.env = {
            "PATH": os.environ["PATH"],
            "HOME": str(root / "home"),
            "RUNNER_TOOL_CACHE": str(root / "tools"),
            "PR_AGENT_VERSION": "0.51.0",
            "LOG": str(self.log),
        }

    def review(self):
        done = subprocess.run([BASH, "-e", "-c", step_script()], env=self.env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def assert_log(self, *lines):
        self.assertEqual(self.log.read_text().split(), list(lines))

    def test_the_environment_is_made_once_and_reused(self):
        self.review()
        self.review()
        self.assert_log("install", "review", "review")

    def test_an_environment_whose_python_is_gone_is_made_again(self):
        self.review()
        python = self.venv / "bin" / "python"
        python.unlink()
        python.symlink_to(self.venv / "no-such-python")
        self.review()
        self.assert_log("install", "review", "install", "review")

    def test_an_environment_whose_python_no_longer_sees_the_packages_is_made_again(self):
        self.review()
        (self.venv / "installed").unlink()
        self.review()
        self.assert_log("install", "review", "install", "review")


if __name__ == "__main__":
    unittest.main()
