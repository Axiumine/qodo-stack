# Judge input item-038

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-038.json. Use only this file and the rubric.

=== PR (as the reviewer saw it) ===
--PR Info--

Today's Date: 2026-12-05

Title: 'feature'

Branch: 'feature'

PR Description:
======
Update service code
======


The PR code diff:
======


## File: 'scripts/trust_workspace.py'

@@ -0,0 +1,68 @@
__new hunk__
1 +#!/usr/bin/env python3
2 +"""Mark the CI workspace as trusted in Claude Code's global config.
3 +
4 +Claude Code will not honor project-scoped ``permissions.allow`` grants from a
5 +repo's committed ``.claude/settings.json`` until the workspace has been
6 +trusted, and (as of Claude Code 2.1.193) it says so on stderr. That is the
7 +right default -- a fresh clone must not be able to grant itself tool
8 +permissions just by committing them -- but CI checks this repo out fresh on
9 +every run, so its workspace is never trusted and the grants this repo ships
10 +are silently dropped.
11 +
12 +Running this from the workspace root records the same consent a developer
13 +gives by accepting the trust dialog once:
14 +``projects[<workspace>].hasTrustDialogAccepted: true`` in the global Claude
15 +Code config file (``$CLAUDE_CONFIG_DIR/.claude.json`` when that env var is
16 +set, else ``~/.claude.json``). Existing config contents -- e.g. the onboarding
17 +state ``claude install`` writes -- are preserved.
18 +
19 +The workspace key matches what Claude Code derives for these CI checkouts: the
20 +physical path of the enclosing git root, falling back to the working directory
21 +(the docker image copies the source without ``.git``), with Windows
22 +backslashes folded to forward slashes. It is deliberately not a full
23 +reimplementation of Claude Code's derivation: linked ``git worktree``
24 +checkouts, which key on the main repository root, are not handled because no
25 +CI job uses one.
26 +"""
27 +
28 +import json
29 +import os
30 +from pathlib import Path
31 +
32 +
33 +def workspace_key(start: Path) -> str:
34 +    """The ``projects`` key Claude Code uses for this workspace's trust flag."""
35 +    # Physical (symlink-resolved) path: Claude Code derives the key from
36 +    # process.cwd(), which the OS already reports physically, so a lexical
37 +    # path here would fail to match on a symlinked checkout.
38 +    start = start.resolve()
39 +    root = next((p for p in (start, *start.parents) if (p / ".git").exists()), start)
40 +    key = str(root)
41 +    # Claude Code keys Windows paths with forward slashes so that C:\x and C:/x
42 +    # resolve to the same entry. Only fold on Windows: on POSIX a backslash is
43 +    # a legal path character, not a separator, and folding it would map two
44 +    # distinct directories to one key.
45 +    return key.replace("\\", "/") if os.name == "nt" else key
46 +
47 +
48 +def main() -> None:
49 +    config_home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home())
50 +    config_path = config_home / ".claude.json"
51 +    # Claude Code writes this file as UTF-8; the platform locale default is not
52 +    # UTF-8 on Windows. A corrupt/unreadable existing file fails loudly on
53 +    # purpose -- silently replacing it with {} would destroy the user's config.
54 +    config = (
55 +        json.loads(config_path.read_text(encoding="utf-8"))
56 +        if config_path.exists()
57 +        else {}
58 +    )
59 +    key = workspace_key(Path.cwd())
60 +    config.setdefault("projects", {}).setdefault(key, {})["hasTrustDialogAccepted"] = (
61 +        True
62 +    )
63 +    config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
64 +    print(f"Trusted workspace {key!r} in {config_path}")
65 +
66 +
67 +if __name__ == "__main__":
68 +    main()


## File: 'src/claude_agent_sdk/_internal/transport/subprocess_cli.py'

@@ -344,21 +344,17 @@ class SubprocessCLITransport(Transport):
__new hunk__
344              )
345  
346          if self._options.permission_mode:
347              cmd.extend(["--permission-mode", self._options.permission_mode])
348  
349          if self._options.continue_conversation:
350              cmd.append("--continue")
351  
352          if self._options.resume:
353 +            cmd.extend(["--resume", self._options.resume])
354  
355          if self._options.session_id:
356 +            cmd.extend(["--session-id", self._options.session_id])
357  
358          # Handle settings and sandbox: merge sandbox into settings if both are provided
359          settings_value = self._build_settings_value()
360          if settings_value:
__old hunk__
             )
 
         if self._options.permission_mode:
             cmd.extend(["--permission-mode", self._options.permission_mode])
 
         if self._options.continue_conversation:
             cmd.append("--continue")
 
-        # Pass these as --flag=value rather than as two argv tokens. The CLI
-        # declares --resume with an optional value, so in the two-token form a
-        # dash-leading value is not bound to the flag and is instead parsed as
-        # flags. The equals form always binds the value to the flag.
         if self._options.resume:
-            cmd.append(f"--resume={self._options.resume}")
 
         if self._options.session_id:
-            cmd.append(f"--session-id={self._options.session_id}")
 
         # Handle settings and sandbox: merge sandbox into settings if both are provided
         settings_value = self._build_settings_value()
         if settings_value:


## File: '.github/workflows/test.yml'

@@ -78,12 +78,22 @@ jobs:
__new hunk__
78        - name: Install dependencies
79          run: |
80            python -m pip install --upgrade pip
81            pip install -e ".[dev]"
82  
83        - name: Set up Claude API auth (workload identity federation)
84          uses: ./.github/actions/setup-claude-auth
85  
86 +      # CI's fresh checkout is an untrusted workspace, so Claude Code drops
87 +      # the project-scoped permissions.allow grants in this repo's committed
88 +      # .claude/settings.json and warns on stderr about it. Record the trust a
89 +      # developer grants via the trust dialog once, so runs launched from the
90 +      # checkout exercise the real trusted-workspace settings path. Only
91 +      # affects CLI runs whose cwd is inside the checkout (some e2e tests
92 +      # deliberately use a temp cwd). See scripts/trust_workspace.py.
93 +      - name: Trust the workspace for Claude Code
94 +        run: python scripts/trust_workspace.py
95 +
96        - name: Run end-to-end tests with real API
97          env:
98            ANTHROPIC_FEDERATION_RULE_ID: ${{ vars.ANTHROPIC_FEDERATION_RULE_ID }}
99            ANTHROPIC_ORGANIZATION_ID: ${{ vars.ANTHROPIC_ORGANIZATION_ID }}

@@ -167,12 +177,17 @@ jobs:
__new hunk__
177        - name: Install dependencies
178          run: |
179            python -m pip install --upgrade pip
180            pip install -e .
181  
182        - name: Set up Claude API auth (workload identity federation)
183          uses: ./.github/actions/setup-claude-auth
184  
185 +      # Same as in test-e2e: trust the fresh checkout so Claude Code honors the
186 +      # project-scoped grants in this repo's committed .claude/settings.json.
187 +      - name: Trust the workspace for Claude Code
188 +        run: python scripts/trust_workspace.py
189 +
190        - name: Run example scripts (Linux)
191          if: runner.os == 'Linux'
192          env:
193            ANTHROPIC_FEDERATION_RULE_ID: ${{ vars.ANTHROPIC_FEDERATION_RULE_ID }}
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: src/claude_agent_sdk/_internal/transport/subprocess_cli.py
lines: 352-356
header: Argument Injection
content:
`resume` and `session_id` are now passed as two separate argv tokens instead of `--flag=value`. As the removed comment explained, the CLI declares `--resume` with an optional value, so a dash-leading value is not bound to it and is parsed as a flag. An application that forwards an externally supplied session ID, such as one from a web request, would let a value like `--dangerously-skip-permissions` change how the CLI runs. `--session-id` also loses the equals-form binding. Restore the equals form for both.

--- R02 ---
file: src/claude_agent_sdk/_internal/transport/subprocess_cli.py
lines: 352-356
header: Argument Injection
content:
`resume` and `session_id` are now passed as two argv tokens instead of `--flag=value`. The removed comment explains that the CLI declares `--resume` with an optional value, so a dash-leading value is not bound to the flag and is parsed as separate flags. If an application forwards an externally supplied ID, a value such as `--dangerously-skip-permissions` can inject CLI options. Restore the equals form for both.

=== END OF REMARKS ===
