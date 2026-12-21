"""Entry point used inside the PR-Agent image by make_prompts_light.py (not meant to be run by hand).

PR-Agent's plain-diff mode (--diff-file) knows the PR title and description (--plain_diff.* arguments) but has no
branch and no commit list. A hosted PR (GitHub) has both, and PR-Agent puts them in the prompt, so this wrapper
gives the plain-diff provider the same two answers a GitHub provider would give, in GitHub's format.
Everything else (prompt templates, diff packing, token handling) is PR-Agent's own code.

Reads /in/meta.json: {"branch": str, "commits": [str], "custom_labels": {name: {"description": str}} | null}
"""

import json
import sys

from pr_agent.cli import run
from pr_agent.config_loader import get_settings
from pr_agent.git_providers.plain_diff_provider import PlainDiffGitProvider

meta = json.load(open("/in/meta.json", encoding="utf-8"))

PlainDiffGitProvider.get_pr_branch = lambda self: meta["branch"]
# Same format as GithubProvider.get_commit_messages: "1. <message>" per commit.
PlainDiffGitProvider.get_commit_messages = lambda self: "\n".join(
    f"{i}. {message}" for i, message in enumerate(meta["commits"], 1))

if meta.get("custom_labels"):
    # PR-Agent's own custom labels feature (config.enable_custom_labels + [custom_labels] table).
    get_settings().set("config.enable_custom_labels", True)
    get_settings().set("custom_labels", meta["custom_labels"])

sys.exit(run(sys.argv[1:]))
