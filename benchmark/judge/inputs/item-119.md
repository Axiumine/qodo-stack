# Judge input item-119

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-119.json. Use only this file and the rubric.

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


## File: 'docs/ci.md'

@@ -0,0 +1,20 @@
__new hunk__
1 +# CI notes
2 +
3 +## Untrusted values in workflows
4 +
5 +Titles, branch names and bodies of pull requests are written by whoever opens the pull request. Never put
6 +`${{ github.event.* }}` of such a field inside a `run:` block or a `script:` block: the expression is expanded into
7 +the text before the shell or JavaScript sees it. Pass it through `env:` and read the environment variable instead.
8 +
9 +```yaml
10 +env:
11 +  PR_TITLE: ${{ github.event.pull_request.title }}
12 +run: printf '%s\n' "$PR_TITLE"
13 +```
14 +
15 +Third-party actions are pinned to a commit SHA with the version in a comment.
16 +
17 +## Deploy script
18 +
19 +`scripts/deploy.sh` keeps the rsync excludes in a bash array, so every pattern reaches rsync as one argument.
20 +The staging directory comes from `mktemp -d` and is removed by an `EXIT` trap, also when a step fails.


## File: 'scripts/deploy.sh'

@@ -1,19 +1,87 @@ 
__new hunk__
1 +#!/usr/bin/env bash
2 +# Build the app, stage a copy in a temporary directory, upload it to a host and reload it there.
3 +set -euo pipefail
4  
5 +SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
6 +# shellcheck source=lib/log.sh
7 +source "$SCRIPT_DIR/lib/log.sh"
8  
9 +DEPLOY_PATH="${DEPLOY_PATH:-/srv/app}"
10 +DEPLOY_HOST=""
11 +STAGE=""
12  
13 +EXCLUDES=(
14 +  --exclude 'node_modules'
15 +  --exclude '.git'
16 +  --exclude '.env'
17 +)
18  
19 +cleanup() {
20 +  if [[ -n "$STAGE" ]]; then
21 +    rm -rf -- "$STAGE"
22 +  fi
23 +}
24 +trap cleanup EXIT
25  
26 +usage() {
27 +  cat >&2 <<EOF
28 +usage: deploy.sh [-p PATH] HOST
29 +
30 +  -p PATH   directory on the host (default: $DEPLOY_PATH)
31 +  -h        show this help
32 +EOF
33 +}
34 +
35 +build() {
36 +  log_info "building"
37 +  npm ci
38 +  npm run build
39 +}
40 +
41 +stage() {
42 +  STAGE="$(mktemp -d)"
43 +  log_info "staging in $STAGE"
44 +  rsync -a "${EXCLUDES[@]}" ./ "$STAGE/"
45 +}
46 +
47 +upload() {
48 +  log_info "uploading to $DEPLOY_HOST:$DEPLOY_PATH"
49 +  rsync -az --delete "${EXCLUDES[@]}" "$STAGE/" "$DEPLOY_HOST:$DEPLOY_PATH/"
50 +}
51 +
52 +restart() {
53 +  log_info "restarting on $DEPLOY_HOST"
54 +  local remote_path
55 +  printf -v remote_path '%q' "$DEPLOY_PATH"
56 +  # shellcheck disable=SC2029  # the path is expanded here on purpose, quoted with %q for the remote shell
57 +  ssh "$DEPLOY_HOST" "bash -s -- $remote_path" <<'REMOTE'
58 +set -euo pipefail
59 +cd "$1"
60 +npm ci --omit=dev
61 +pm2 reload app
62 +REMOTE
63 +}
64 +
65 +main() {
66 +  while getopts "p:h" opt; do
67 +    case "$opt" in
68 +      p) DEPLOY_PATH="$OPTARG" ;;
69 +      h) usage; exit 0 ;;
70 +      *) usage; exit 2 ;;
71 +    esac
72 +  done
73 +  shift $((OPTIND - 1))
74 +  if [[ $# -ne 1 ]]; then
75 +    usage
76 +    exit 2
77 +  fi
78 +  DEPLOY_HOST="$1"
79 +
80 +  build
81 +  stage
82 +  upload
83 +  restart
84 +  log_info "done"
85 +}
86 +
87 +main "$@"
__old hunk__
-#!/bin/bash
-set -e
 
-HOST=$1
-TARGET=/srv/app
 
-if [ -z "$HOST" ]; then
-  echo "usage: deploy.sh HOST"
-  exit 1
-fi
 
-echo "deploying to $HOST"
-npm ci
-npm run build
 
-rsync -az --delete --exclude node_modules --exclude .git --exclude .env ./ $HOST:$TARGET/
 
-ssh $HOST "cd $TARGET && npm ci --omit=dev && pm2 reload app"
-echo "done"


## File: 'scripts/lib/log.sh'

@@ -0,0 +1,15 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# shellcheck shell=bash
3 +# Logging helpers for the scripts in this folder. Everything goes to stderr so stdout stays usable.
4 +
5 +log_info() {
6 +  printf '[%s] %s\n' "$(date -u +%H:%M:%S)" "$*" >&2
7 +}
8 +
9 +log_warn() {
10 +  printf '[%s] warning: %s\n' "$(date -u +%H:%M:%S)" "$*" >&2
11 +}
12 +
13 +log_error() {
14 +  printf '[%s] error: %s\n' "$(date -u +%H:%M:%S)" "$*" >&2
15 +}


## File: '.github/workflows/pr-triage.yml'

@@ -1,27 +1,43 @@ 
__new hunk__
1  name: PR triage
2  
3  on:
4    pull_request:
5 +    types: [opened, edited, synchronize]
6 +
7 +permissions:
8 +  contents: read
9 +  pull-requests: write
10  
11  jobs:
12    triage:
13      runs-on: ubuntu-latest
14 +    timeout-minutes: 5
15      steps:
16        - name: Show title
17 +        env:
18 +          PR_TITLE: ${{ github.event.pull_request.title }}
19          run: |
20 +          printf 'PR title: %s\n' "$PR_TITLE"
21  
22 +      - name: Label by title
23 +        uses: actions/github-script@60a0d83039c74a4aee543508d2ffcb1c3799cdea # v7.0.1
24 +        env:
25 +          PR_TITLE: ${{ github.event.pull_request.title }}
26          with:
27            script: |
28 +            const title = process.env.PR_TITLE
29 +            const match = /^(feat|fix|docs|chore)(\([^)]+\))?(!)?: /.exec(title)
30 +            if (!match) {
31 +              core.info('title is not a conventional commit, no label added')
32 +              return
33 +            }
34 +            const labels = [`type:${match[1]}`]
35 +            if (match[3]) {
36 +              labels.push('breaking')
37              }
38 +            await github.rest.issues.addLabels({
39 +              owner: context.repo.owner,
40 +              repo: context.repo.repo,
41 +              issue_number: context.payload.pull_request.number,
42 +              labels,
43 +            })
__old hunk__
 name: PR triage
 
 on:
   pull_request:
-    types: [opened, edited]
 
 jobs:
   triage:
     runs-on: ubuntu-latest
     steps:
       - name: Show title
         run: |
-          echo "PR title: ${{ github.event.pull_request.title }}"
 
-      - uses: actions/github-script@v7
         with:
           script: |
-            const title = "${{ github.event.pull_request.title }}"
-            const match = /^(feat|fix|docs|chore): /.exec(title)
-            if (match) {
-              await github.rest.issues.addLabels({
-                owner: context.repo.owner,
-                repo: context.repo.repo,
-                issue_number: context.payload.pull_request.number,
-                labels: [`type:${match[1]}`],
-              })
             }
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: scripts/deploy.sh
lines: 44
header: Wrong Source Tree
content:
`stage()` copies `./`, i.e. whatever the current working directory happens to be, not the repository root. `SCRIPT_DIR` is computed at the top of the script but is only used to source `lib/log.sh`, never to anchor the rsync source. Running `scripts/deploy.sh host` from any directory other than the repo root (e.g. from `$HOME`, or from a CI job with a different `working-directory`) stages that directory instead, and `upload()` then pushes it to the server with `--delete`, which removes host files that are not present in the wrong tree. Anchor the source to the repo root (or `cd "$SCRIPT_DIR/.."` in `main`).

--- R02 ---
file: .github/workflows/pr-triage.yml
lines: 35-37
header: Missing Label
content:
The script pushes a `breaking` label whenever the title contains `!`, but `issues.addLabels` returns 422 when one of the requested labels does not exist in the repository. Any PR titled `feat!: ...` will therefore fail this job on repos that have not created the `breaking` label (the same applies to the `type:*` labels). Either create the labels up front or handle the API error so triage does not fail the run.

--- R03 ---
file: scripts/deploy.sh
lines: 19-23
header: Possible Bug
content:
The `cleanup` function removes the staging directory on exit, but it does not check if the directory still exists or if it is writable. If the directory is already deleted or permissions are changed, this could cause an error.

--- R04 ---
file: scripts/deploy.sh
lines: 47-50
header: Unquoted Remote Path
content:
`restart()` carefully quotes `DEPLOY_PATH` with `printf '%q'` for the remote shell, but `upload()` interpolates it raw into the rsync remote spec. The remote path is re-parsed by the remote login shell, so a `-p` value containing spaces or shell metacharacters (e.g. `deploy.sh -p "/srv/my app" host`) is split and the transfer fails or targets the wrong directory. Only affects non-default paths with special characters.

--- R05 ---
file: scripts/deploy.sh
lines: 55-57
header: Possible Bug
content:
The `restart` function uses `printf -v remote_path '%q' "$DEPLOY_PATH"` to quote the path for the remote shell, but the path is then expanded on the remote side with `cd "$1"`. If `DEPLOY_PATH` contains spaces or special characters, this could lead to unexpected behavior or errors. The quoting might not be sufficient for all cases.

=== END OF REMARKS ===
