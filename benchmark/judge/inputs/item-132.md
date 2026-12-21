# Judge input item-132

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-132.json. Use only this file and the rubric.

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


## File: '.github/workflows/preview.yml'

@@ -1,11 +1,15 @@ 
__new hunk__
1  name: preview
2  on:
3 +  pull_request_target:
4  permissions:
5 +  contents: write
6  jobs:
7    build:
8      runs-on: [self-hosted, linux]
9      steps:
10        - uses: actions/checkout@v5
11 +        with:
12 +          ref: ${{ github.event.pull_request.head.sha }}
13        - run: npm ci && npm run build
14 +        env:
15 +          DEPLOY_TOKEN: ${{ secrets.DEPLOY_TOKEN }}
__old hunk__
 name: preview
 on:
-  pull_request:
 permissions:
-  contents: read
 jobs:
   build:
     runs-on: [self-hosted, linux]
     steps:
       - uses: actions/checkout@v5
       - run: npm ci && npm run build
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (9) ===

--- R01 ---
file: .github/workflows/preview.yml
lines: 3
header: Security Concern
content:
The workflow now uses `pull_request_target` which can expose secrets to untrusted code. This is dangerous because PRs from forks can trigger this workflow and potentially access the `DEPLOY_TOKEN` secret. Use `pull_request` instead unless you explicitly need `pull_request_target` and have proper checks in place.

--- R02 ---
file: .github/workflows/preview.yml
lines: 14-15
header: Secret exposure
content:
`DEPLOY_TOKEN` is passed to the build step after checking out untrusted PR code. Any script executed by `npm ci` or `npm run build` can read this secret from the environment, so a malicious PR can exfiltrate or misuse the deploy token.

--- R03 ---
file: .github/workflows/preview.yml
lines: 3-12
header: Unsafe pull_request_target
content:
The workflow switches to `pull_request_target`, checks out the PR head SHA, and grants `contents: write`. This allows untrusted PR code to run in the target branch context with elevated permissions. A malicious PR can execute arbitrary code via `npm ci` or `npm run build` and potentially modify the repository using `GITHUB_TOKEN`.

--- R04 ---
file: .github/workflows/preview.yml
lines: 14-15
header: Secret Exposure
content:
`DEPLOY_TOKEN` is injected into the environment of a step that builds code from the pull request head. Because the workflow now runs on `pull_request_target`, a PR author can add a `postinstall`/`preinstall` script or a build step that simply echoes `$DEPLOY_TOKEN` into a log, a commit, or an external endpoint, leaking a credential that likely grants write access to the repository or deployment target. Do not pass deploy credentials to a job that processes untrusted PR code; run deployment in a separate job gated on trusted events (e.g. base-branch push or manual approval via a protected environment).

--- R05 ---
file: .github/workflows/preview.yml
lines: 5
header: Excessive Permissions
content:
The workflow token was widened from `contents: read` to `contents: write` while the job now checks out and builds pull-request-supplied code. Any PR (including from a fork) can therefore use `GITHUB_TOKEN` to push commits, create tags/releases, or modify issues on the base repository. If the preview job does not actually need to write to the repository, keep `contents: read`; if it does, scope the write to the specific job that needs it and never combine it with untrusted code execution.

--- R06 ---
file: .github/workflows/preview.yml
lines: 3-15
header: Security Vulnerability
content:
Using `pull_request_target` with secrets exposes `DEPLOY_TOKEN` to potential malicious PRs from forks. The `pull_request_target` event runs in the context of the base repository and has access to secrets, allowing attackers who can create PRs from forks to potentially steal the `DEPLOY_TOKEN` secret by reading environment variables or logs during the workflow run.

--- R07 ---
file: .github/workflows/preview.yml
lines: 13
header: Arbitrary Install Scripts
content:
`npm ci` executes lifecycle scripts (`preinstall`, `postinstall`) from the checked-out `package.json` and from every dependency's install scripts. Since the checked-out content is now the pull request head running in the base context with `DEPLOY_TOKEN` in the environment, a malicious PR can achieve arbitrary code execution and credential theft at install time. Use `npm ci --ignore-scripts` for untrusted builds (noting that `npm run build` still executes PR-controlled scripts, so this alone is not sufficient without also fixing the trigger/checkout).

--- R08 ---
file: .github/workflows/preview.yml
lines: 3
header: Untrusted Code Execution
content:
Switching the trigger to `pull_request_target` while checking out `github.event.pull_request.head.sha` runs code supplied by the pull request (including code from forks) inside the base repository context, with the base repo's token and secrets available. Any user can open a PR whose build step does anything the workflow permits. Additionally, this runs on a `self-hosted` runner, which exposes the runner host to persistence/credential theft attacks from PR-controlled code. Revert to the `pull_request` trigger (which runs in the fork context with a read-only token and no secrets), or, if a preview build must run in the base context, never check out the head SHA and only build trusted base-branch code.

--- R09 ---
file: .github/workflows/preview.yml
lines: 14
header: Security Concern
content:
The `DEPLOY_TOKEN` secret is now exposed in the workflow environment. Ensure this token has the minimum required permissions and is not used for sensitive operations. Consider using a dedicated token with limited scope for this workflow.

=== END OF REMARKS ===
