"""End-to-end check: real PR-Agent (pinned image) reviews throwaway repositories with a live model server.

Unlike bench.py (replays captured prompts) this runs PR-Agent itself with the settings planned for production,
so it also covers its token budget, timeout, retry, YAML parsing and the rendered review.
Output: <out>/<case>.review.md, <out>/<case>.log and <out>/summary.json.
"""

import argparse
import importlib
import json
import re
import shutil
import subprocess
import time
from pathlib import Path

import make_prompts as mp

HERE = Path(__file__).resolve().parent


def review(repo, outdir, url, model, budget, ai_timeout):
    env = {
        "config.git_provider": "local",
        "config.model": f"openai/{model}",
        "config.fallback_models": "[]",
        "config.custom_model_max_tokens": str(budget),
        "config.ai_timeout": str(ai_timeout),
        "config.publish_output": "true",
        "local.review_path": "/out/review.md",
        "pr_reviewer.num_max_findings": "8",
        "OPENAI.KEY": "e2e",
        "OPENAI.API_BASE": url,
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "safe.directory",
        "GIT_CONFIG_VALUE_0": "/repo",
    }
    args = ["docker", "run", "--rm", "--network", "host", "-v", f"{repo}:/repo", "-v", f"{outdir}:/out", "-w", "/repo"]
    for key, value in env.items():
        args += ["-e", f"{key}={value}"]
    args += ["--entrypoint", "python", mp.IMAGE, "-m", "pr_agent.cli", "--pr_url", "main", "review"]
    return subprocess.run(args, capture_output=True, text=True, timeout=2 * ai_timeout + 120)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--model", default="local")
    parser.add_argument("--out", required=True)
    parser.add_argument("--budget", type=int, default=24000, help="PR-Agent input token budget")
    parser.add_argument("--ai-timeout", type=int, default=900)
    parser.add_argument("cases", nargs="+", help="module:case_name, e.g. cases_hard:some-name")
    args = parser.parse_args()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    summary = []
    for spec in args.cases:
        module_name, _, name = spec.partition(":")
        case = next(c for c in importlib.import_module(module_name).CASES if c["name"] == name)
        repo = mp.build(case)
        casedir = out / name
        casedir.mkdir(exist_ok=True)
        casedir.chmod(0o777)
        started = time.monotonic()
        try:
            run = review(repo, casedir, args.url, args.model, args.budget, args.ai_timeout)
            code, log = run.returncode, run.stdout + run.stderr
        except subprocess.TimeoutExpired as error:
            code, log = -1, f"timeout: {error}"
        seconds = round(time.monotonic() - started, 1)
        shutil.rmtree(repo, ignore_errors=True)
        (out / f"{name}.log").write_text(log)
        # PR-Agent runs as root in the container and writes the review unreadable for us: open the permissions.
        subprocess.run(["docker", "run", "--rm", "--network", "none", "-v", f"{casedir}:/out", "--entrypoint", "chmod",
                        mp.IMAGE, "-R", "a+rwX", "/out"], check=True, capture_output=True)
        rendered = casedir / "review.md"
        text = rendered.read_text() if rendered.exists() else ""
        row = {
            "case": name,
            "set": module_name,
            "seconds": seconds,
            "exit": code,
            "review_chars": len(text),
            "empty_answers": len(re.findall("Empty content in model response", log)),
            "errors": len(re.findall(r"\bERROR\b", log)),
        }
        summary.append(row)
        (out / "summary.json").write_text(json.dumps(summary, indent=1))
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
