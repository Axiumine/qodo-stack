"""Build the light-task prompts (PR description, PR type labels, title/tests checks) for every case, without any model.

Per case, three prompt files in prompts_light/:
  <case>__describe.json  PR-Agent /describe, default settings: title, type, summary, file walkthrough, diagram
  <case>__classify.json  PR-Agent /generate_labels with the 7 custom labels of cases_light.LABELS
  <case>__checks.json    our own small prompt: Conventional Commits title check + missing-tests flag
                         (PR-Agent has neither: /review only says whether tests exist, it never judges the title)
Same JSON shape as prompts/: {"messages": [...], "temperature": ...}. Replay with bench.py --prompts prompts_light.

How the PR-Agent prompts are captured: a throwaway git repo per case (main = before, feature branch = after),
PR-Agent's plain-diff mode in its Docker image (CPU only, no model) pointed at a recorder on 127.0.0.1 that
stores the exact chat request and answers with a canned reply. Title and description go in through PR-Agent's own
--plain_diff.* arguments, branch and commit list through pragent_light_run.py (see there).

    TMPDIR=<scratch dir> python3 make_prompts_light.py [case-name ...]
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cases_light import CASES, LABELS, check
from make_prompts import IMAGE, git, write  # same image, same git helpers as the review track

HERE = Path(__file__).resolve().parent
OUT = HERE / "prompts_light"
PORT = 18998  # make_prompts.py uses 18999
captured = []
canned = {"text": ""}


class Recorder(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        captured.append(body)
        reply = {
            "id": "capture", "object": "chat.completion", "created": 0, "model": body.get("model", "capture"),
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": canned["text"]}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        }
        data = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def build(case):
    repo = Path(tempfile.mkdtemp(prefix="light-repo-"))
    git(repo, "init", "-q", "-b", "main")
    (repo / "README.md").write_text("# service\n")
    write(repo, case["files"], 0)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "Initial state")
    git(repo, "checkout", "-q", "-b", case["branch"])
    write(repo, case["files"], 1)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", case["commits"][0])
    return repo


def unified_diff(repo):
    # Plain git diff, 3 lines of context like GitHub's; PR-Agent adds its own extra context from the work tree.
    out = subprocess.run(["git", "-C", str(repo), "diff", "--no-color", "--no-ext-diff", "main", "HEAD"],
                         check=True, capture_output=True, text=True)
    return out.stdout


def describe_reply(case):
    """A canned /describe answer that lists every file, so PR-Agent makes no follow-up request."""
    lines = ["```yaml", "type:", "- Enhancement", "description: |", "  - Updates the code", "title: |",
             "  Update code", "pr_files:"]
    for path in case["files"]:
        lines += [f"- filename: |", f"    {path}", "  changes_summary: |", "    - Updates the file",
                  "  changes_title: |", "    Update file", "  label: |", "    enhancement"]
    return "\n".join(lines + ["```"])


def pragent(repo, inputs, command, extra_args):
    env = {
        "config.model": "openai/capture",
        "config.fallback_models": "[]",
        "config.custom_model_max_tokens": "24000",
        "OPENAI.KEY": "capture",
        "OPENAI.API_BASE": f"http://127.0.0.1:{PORT}/v1",
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "safe.directory",
        "GIT_CONFIG_VALUE_0": "/repo",
    }
    args = ["docker", "run", "--rm", "--network", "host", "-v", f"{repo}:/repo", "-v", f"{inputs}:/in:ro",
            "-w", "/repo"]
    for key, value in env.items():
        args += ["-e", f"{key}={value}"]
    args += ["--entrypoint", "python", IMAGE, "/in/pragent_light_run.py", "--diff-file=/in/pr.diff", command,
             *extra_args]
    return subprocess.run(args, capture_output=True, text=True, timeout=300)


def capture(case, command, repo, inputs, labels):
    meta = {"branch": case["branch"], "commits": case["commits"], "custom_labels": labels}
    (inputs / "meta.json").write_text(json.dumps(meta))
    canned["text"] = describe_reply(case) if command == "describe" else "```yaml\nlabels:\n- bug_fix\n```"
    captured.clear()
    extra = [f"--plain_diff.title={case['title']}"]
    if case["body"]:
        extra.append(f"--plain_diff.description={case['body']}")
    run = pragent(repo, inputs, command, extra)
    if not captured:
        raise SystemExit(f"{case['name']} {command}: no request captured\n{run.stdout[-2000:]}\n{run.stderr[-2000:]}")
    if len(captured) > 1:
        print(f"  note: {case['name']} {command} sent {len(captured)} requests, keeping the first")
    request = captured[0]
    return {k: request[k] for k in ("messages", "temperature") if k in request}


CHECKS_SYSTEM = """You are PR-Reviewer, a language model designed to check a Git Pull Request (PR) before it is merged.
Answer exactly two questions about the PR.

1. conventional_commit: does the PR title follow the Conventional Commits format?
   The format is `<type>[optional scope][optional !]: <description>`, for example `fix(api): handle empty list` or `feat!: drop Node 18`.
   <type> must be one of: feat, fix, docs, style, refactor, perf, test, build, ci, chore, revert.
   A title without the colon, without a type, or with another type does not follow the format.
   Judge the PR title. The commit messages are only context.
2. tests_missing: does the PR change how the source code behaves (new feature, bug fix, changed logic) without adding or updating any tests?
   Answer false when the PR adds or updates tests, and also when it does not need tests (documentation, CI workflows, dependency bumps, formatting, refactoring that keeps the behavior).

The output must be a YAML object equivalent to type $PRChecks, according to the following Pydantic definitions:
=====
class PRChecks(BaseModel):
    conventional_commit: bool = Field(description="true if the PR title follows the Conventional Commits format")
    tests_missing: bool = Field(description="true if the PR changes the behavior of source code and adds or updates no tests")
=====


Example output:

```yaml
conventional_commit: true
tests_missing: false
```

Answer should be a valid YAML, and nothing else.
"""

CHECKS_USER = """PR Info:

Title: '{title}'

Branch: '{branch}'
{body}
Commit messages:
======
{commits}
======


The PR Git Diff:
======
{diff}
======

Note that lines in the diff body are prefixed with a symbol that represents the type of change: '-' for deletions, '+' for additions, and ' ' (a space) for unchanged lines.


Response (should be a valid YAML, and nothing else):
```yaml
"""


def checks_prompt(case, describe):
    """Our own prompt, in PR-Agent's style, around the very diff text PR-Agent put in its /describe prompt."""
    user = describe["messages"][-1]["content"]
    match = re.search(r"The PR Git Diff:\n=====\n(.*)\n=====\n\nNote that lines", user, re.S)
    if not match:
        raise SystemExit(f"{case['name']}: cannot find the diff in the /describe prompt")
    body = f"\nDescription:\n======\n{case['body']}\n======\n" if case["body"] else ""
    commits = "\n".join(f"{i}. {message}" for i, message in enumerate(case["commits"], 1))
    text = CHECKS_USER.format(title=case["title"], branch=case["branch"], body=body, commits=commits,
                              diff=match.group(1))
    return {"messages": [{"role": "system", "content": CHECKS_SYSTEM}, {"role": "user", "content": text}],
            "temperature": describe.get("temperature", 0.2)}


def main():
    check()
    OUT.mkdir(exist_ok=True)
    wanted = set(sys.argv[1:])
    cases = [c for c in CASES if not wanted or c["name"] in wanted]
    custom_labels = {name: {"description": description} for name, description in LABELS.values()}
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Recorder)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        for case in cases:
            repo = build(case)
            inputs = Path(tempfile.mkdtemp(prefix="light-in-"))
            try:
                (inputs / "pr.diff").write_text(unified_diff(repo))
                shutil.copy(HERE / "pragent_light_run.py", inputs / "pragent_light_run.py")
                describe = capture(case, "describe", repo, inputs, None)
                classify = capture(case, "generate_labels", repo, inputs, custom_labels)
            finally:
                shutil.rmtree(repo, ignore_errors=True)
                shutil.rmtree(inputs, ignore_errors=True)
            checks = checks_prompt(case, describe)
            sizes = []
            for job, prompt in (("describe", describe), ("classify", classify), ("checks", checks)):
                (OUT / f"{case['name']}__{job}.json").write_text(json.dumps(prompt, indent=1))
                sizes.append(f"{job} {sum(len(m['content']) for m in prompt['messages'])}")
            print(f"{case['name']}: characters {', '.join(sizes)}; temperature {describe.get('temperature')}")
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
