"""Build the real PR-Agent review prompt for every test case, without any model.

For each case: a throwaway git repository (main = before, feature = after), PR-Agent's local
provider in its container (CPU only), and a tiny server on 127.0.0.1 that records the request.
Output: prompts/<case>.json
Options: --cases cases_hard --out prompts_hard builds the hard set instead (default: cases, prompts);
--only NAME [NAME ...] rebuilds just those cases.
"""

import argparse
import importlib
import json
import shutil
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
IMAGE = "pragent/pr-agent@sha256:94c7134dc1d6addde4e3d62738d6076996e3cf0ef561fc5e15eb72d46667e2dd"
PORT = 18999
CANNED = "```yaml\nreview:\n  key_issues_to_review: []\n  security_concerns: |\n    No\n```"
captured = []


class Recorder(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        captured.append(body)
        reply = {
            "id": "capture", "object": "chat.completion", "created": 0, "model": body.get("model", "capture"),
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": CANNED}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        }
        data = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def git(repo, *args):
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=bench", "-c", "user.email=bench@localhost",
         "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args],
        check=True, capture_output=True,
    )


def write(repo, files, side):
    for path, pair in files.items():
        text = pair[side]
        if text:
            target = repo / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)


def build(case):
    repo = Path(tempfile.mkdtemp(prefix="bench-repo-"))
    git(repo, "init", "-q", "-b", "main")
    (repo / "README.md").write_text("# service\n")
    write(repo, case["files"], 0)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "Initial state")
    git(repo, "checkout", "-q", "-b", "feature")
    write(repo, case["files"], 1)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "Update service code")
    return repo


def review(repo):
    env = {
        "config.git_provider": "local",
        "config.model": "openai/capture",
        "config.fallback_models": "[]",
        "config.custom_model_max_tokens": "24000",
        "config.publish_output": "true",
        "local.review_path": "/tmp/review.md",
        "pr_reviewer.num_max_findings": "8",
        "OPENAI.KEY": "capture",
        "OPENAI.API_BASE": f"http://127.0.0.1:{PORT}/v1",
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "safe.directory",
        "GIT_CONFIG_VALUE_0": "/repo",
    }
    args = ["docker", "run", "--rm", "--network", "host", "-v", f"{repo}:/repo", "-w", "/repo"]
    for key, value in env.items():
        args += ["-e", f"{key}={value}"]
    args += ["--entrypoint", "python", IMAGE, "-m", "pr_agent.cli", "--pr_url", "main", "review"]
    return subprocess.run(args, capture_output=True, text=True, timeout=300)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default="cases", help="module with CASES and check() (default: cases)")
    parser.add_argument("--out", default="prompts", help="output folder, relative to this file (default: prompts)")
    parser.add_argument("--only", nargs="+", default=None, help="build only these case names")
    args = parser.parse_args()
    module = importlib.import_module(args.cases)
    module.check()
    out = HERE / args.out
    out.mkdir(exist_ok=True)
    cases = [c for c in module.CASES if args.only is None or c["name"] in args.only]
    if args.only and len(cases) != len(set(args.only)):
        raise SystemExit(f"unknown case name in --only: {args.only}")
    limit = getattr(module, "MAX_PROMPT_CHARS", None)
    too_big = []
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Recorder)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        for case in cases:
            repo = build(case)
            captured.clear()
            run = review(repo)
            shutil.rmtree(repo, ignore_errors=True)
            if not captured:
                raise SystemExit(f"{case['name']}: no request captured\n{run.stdout[-2000:]}\n{run.stderr[-2000:]}")
            request = captured[0]
            keep = {k: request[k] for k in ("messages", "temperature") if k in request}
            (out / f"{case['name']}.json").write_text(json.dumps(keep, indent=1))
            size = sum(len(m["content"]) for m in keep["messages"])
            print(f"{case['name']}: {size} characters, temperature {keep.get('temperature')}")
            if limit and size > limit:
                too_big.append(f"{case['name']} ({size})")
    finally:
        server.shutdown()
    if too_big:
        # the builders estimate the size from a plain diff; PR-Agent prints context twice (new and old hunk), so only the real prompt tells
        raise SystemExit(f"prompts over {limit} characters: {', '.join(too_big)}. Trim the case (realhist: \"trim\" in realhist_curated.json) or drop it.")


if __name__ == "__main__":
    main()
