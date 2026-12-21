# Judge input item-137

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-137.json. Use only this file and the rubric.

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


## File: 'scripts/deploy.sh'

@@ -1,19 +1,60 @@ 
__new hunk__
1 +#!/usr/bin/env bash
2 +# Build the app, copy it to a host and reload it.
3 +set -euo pipefail
4  
5 +SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
6 +# shellcheck source=lib/log.sh
7 +source "$SCRIPT_DIR/lib/log.sh"
8  
9 +DEPLOY_PATH="${DEPLOY_PATH:-/srv/app}"
10 +DEPLOY_HOST=""
11 +EXCLUDES="--exclude 'node_modules' --exclude '.git' --exclude '.env'"
12  
13 +usage() {
14 +  cat >&2 <<EOF
15 +usage: deploy.sh [-p PATH] HOST
16  
17 +  -p PATH   directory on the host (default: $DEPLOY_PATH)
18 +  -h        show this help
19 +EOF
20 +}
21  
22 +build() {
23 +  log_info "building"
24 +  npm ci
25 +  npm run build
26 +}
27 +
28 +upload() {
29 +  log_info "uploading to $DEPLOY_HOST:$DEPLOY_PATH"
30 +  rsync -az --delete $EXCLUDES ./ "$DEPLOY_HOST:$DEPLOY_PATH/"
31 +}
32 +
33 +restart() {
34 +  log_info "restarting on $DEPLOY_HOST"
35 +  ssh "$DEPLOY_HOST" "cd '$DEPLOY_PATH' && npm ci --omit=dev && pm2 reload app"
36 +}
37 +
38 +main() {
39 +  while getopts "p:h" opt; do
40 +    case "$opt" in
41 +      p) DEPLOY_PATH="$OPTARG" ;;
42 +      h) usage; exit 0 ;;
43 +      *) usage; exit 2 ;;
44 +    esac
45 +  done
46 +  shift $((OPTIND - 1))
47 +  if [[ $# -ne 1 ]]; then
48 +    usage
49 +    exit 2
50 +  fi
51 +  DEPLOY_HOST="$1"
52 +
53 +  build
54 +  upload
55 +  restart
56 +  "$SCRIPT_DIR/healthcheck.sh" "$DEPLOY_HOST"
57 +  log_info "done"
58 +}
59 +
60 +main "$@"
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
 
-rsync -az --delete --exclude node_modules --exclude .git ./ $HOST:$TARGET/
 
-ssh $HOST "cd $TARGET && npm ci --omit=dev && pm2 reload app"
-echo "done"


## File: 'scripts/healthcheck.sh'

@@ -1,3 +1,23 @@ 
__new hunk__
1 +#!/usr/bin/env bash
2 +# Wait until the app on HOST answers its health endpoint.
3 +set -euo pipefail
4 +
5 +SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
6 +# shellcheck source=lib/log.sh
7 +source "$SCRIPT_DIR/lib/log.sh"
8 +
9 +HOST="${1:?usage: healthcheck.sh HOST}"
10 +ATTEMPTS="${HEALTH_ATTEMPTS:-10}"
11 +DELAY="${HEALTH_DELAY:-3}"
12 +
13 +for ((i = 1; i <= ATTEMPTS; i++)); do
14 +  if curl --silent --fail --max-time 5 "http://$HOST/health" >/dev/null; then
15 +    log_info "$HOST is healthy"
16 +    exit 0
17 +  fi
18 +  log_warn "attempt $i/$ATTEMPTS: $HOST not ready, retrying in ${DELAY}s"
19 +  sleep "$DELAY"
20 +done
21 +
22 +log_error "$HOST did not become healthy"
23 +exit 1
__old hunk__
-#!/bin/bash
-HOST=$1
-curl -sf http://$HOST/health || exit 1


## File: 'scripts/lib/log.sh'

@@ -0,0 +1,27 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# shellcheck shell=bash
3 +# Small logging helpers shared by the deploy scripts. Colours only when stderr is a terminal.
4 +
5 +if [[ -t 2 && -z "${NO_COLOR:-}" ]]; then
6 +  LOG_RED=$'\033[31m'
7 +  LOG_GREEN=$'\033[32m'
8 +  LOG_YELLOW=$'\033[33m'
9 +  LOG_RESET=$'\033[0m'
10 +else
11 +  LOG_RED=""
12 +  LOG_GREEN=""
13 +  LOG_YELLOW=""
14 +  LOG_RESET=""
15 +fi
16 +
17 +log_info() {
18 +  printf '%s[deploy]%s %s\n' "$LOG_GREEN" "$LOG_RESET" "$*" >&2
19 +}
20 +
21 +log_warn() {
22 +  printf '%s[deploy]%s %s\n' "$LOG_YELLOW" "$LOG_RESET" "$*" >&2
23 +}
24 +
25 +log_error() {
26 +  printf '%s[deploy]%s %s\n' "$LOG_RED" "$LOG_RESET" "$*" >&2
27 +}


## File: 'docs/deploy.md'

@@ -1,6 +1,10 @@
__new hunk__
1  # Deploying
2  
3 +Run `scripts/deploy.sh [-p PATH] HOST` from a clean checkout. It builds the app, copies it to `/srv/app` (or
4 +`PATH`) on the host and reloads it with pm2. When the reload is done `scripts/healthcheck.sh` polls `/health` for up
5 +to 30 seconds and the deploy fails if the app does not answer.
6  
7 +What is not copied: `node_modules` (installed on the host with `npm ci --omit=dev`), `.git` and the environment file.
8 +The environment file of the host is created by hand once and is never touched by a deploy.
9 +
10 +Set `NO_COLOR=1` to turn the coloured log lines off. `HEALTH_ATTEMPTS` and `HEALTH_DELAY` change the polling.
__old hunk__
 # Deploying
 
-Run `scripts/deploy.sh HOST` from a clean checkout. It builds the app, copies it to `/srv/app` on the host and
-reloads it with pm2.
 
-The health endpoint is `/health`.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (15) ===

--- R01 ---
file: scripts/deploy.sh
lines: 35
header: ssh command injection
content:
DEPLOY_PATH is expanded locally inside the double-quoted ssh command, so a path containing $(...) or backticks is executed on the local machine, and a single quote in the path breaks the remote quoting, allowing arbitrary commands on the host. Shell-escape the path instead.

--- R02 ---
file: scripts/deploy.sh
lines: 51
header: Unvalidated DEPLOY_PATH
content:
-p "" or -p / sets DEPLOY_PATH to an empty or root path, and rsync then targets host:/ with --delete, deleting everything on the host root. Validate DEPLOY_PATH after parsing.

--- R03 ---
file: scripts/deploy.sh
lines: 30
header: Broken rsync excludes
content:
The `EXCLUDES` variable stores single-quoted patterns, but bash does not reparse quotes when expanding a variable. `rsync` therefore receives literal patterns such as `'node_modules'`, `'.git'`, and `'.env'`, so those paths are not excluded. With `--delete`, a local checkout without `.env` can delete the remote `.env`, or a local `.env` can overwrite the host environment file.

--- R04 ---
file: scripts/deploy.sh
lines: 11
header: Broken Excludes
content:
`EXCLUDES` stores the rsync options with embedded single quotes, and it is expanded unquoted in `upload()`. Word splitting removes the spaces but keeps the quote characters, so rsync receives the literal patterns `'node_modules'`, `'.git'` and `'.env'`, which match nothing. Every deploy therefore copies the local `node_modules`, the `.git` directory and the local `.env` to the host, overwriting the hand-maintained environment file that `docs/deploy.md` says is never touched by a deploy. Drop the inner quotes (or use a bash array and expand it as `"${EXCLUDES[@]}"`).

--- R05 ---
file: scripts/deploy.sh
lines: 35
header: Command Injection
content:
`DEPLOY_PATH` comes from the `-p` option and is interpolated into a single-quoted string that is executed by the remote shell. A path containing a single quote (e.g. `deploy.sh -p "/srv/app's" host`) breaks out of the quoting and runs arbitrary commands on the deploy host. Quote the value for shell consumption or validate that it contains no quotes.

--- R06 ---
file: scripts/deploy.sh
lines: 41
header: Empty deploy path
content:
`-p` can be given an empty value, which can make the remote target become the filesystem root or cause ambiguous remote commands. Validate that `DEPLOY_PATH` is non-empty before running `upload` and `restart`.

--- R07 ---
file: scripts/deploy.sh
lines: 30
header: Possible Bug
content:
The `upload` function uses `rsync` with `--delete` flag, which will delete files on the remote host that are not present locally. This could be dangerous if the local directory is not a complete representation of the remote directory, leading to unintended data loss.

--- R08 ---
file: scripts/healthcheck.sh
lines: 18-19
header: Healthcheck timing mismatch
content:
The docs say /health is polled for up to 30 seconds, but each attempt can take up to 5s (curl --max-time 5) plus a 3s sleep, so the worst case is ~80s. The loop also sleeps after the final failed attempt. Skip the sleep on the last attempt and fix the doc.

--- R09 ---
file: scripts/deploy.sh
lines: 30
header: Broken Excludes
content:
`EXCLUDES` holds a string with literal single quotes and is expanded unquoted, so word splitting produces
arguments like `'node_modules'` (quotes included) instead of `node_modules`. rsync therefore matches nothing
and the excludes silently do not apply: the local `node_modules`/`.git` get transferred, and because
`--delete` is used, a host-side `.env` (which the docs say is created by hand and never touched) is deleted
whenever it does not exist in the working tree. Convert `EXCLUDES` to a bash array and expand it as
`"${EXCLUDES[@]}"`, or inline the options as shown.

--- R10 ---
file: scripts/deploy.sh
lines: 30
header: Broken rsync excludes
content:
The single quotes inside the `EXCLUDES` variable are literal characters, not shell quoting. When `$EXCLUDES` is expanded unquoted on line 30, rsync receives patterns like `'node_modules'` (with the quotes as part of the name) instead of `node_modules`. None of the three excludes actually match, so `node_modules`, `.git`, and `.env` are all uploaded to the remote host. The `.env` exclusion failure is particularly concerning because that file typically holds secrets (API keys, DB credentials) that would then be copied to the deploy host. The old script used direct `--exclude node_modules` arguments and worked correctly. Fix: define `EXCLUDES` as a bash array (e.g. `EXCLUDES=(--exclude node_modules --exclude .git --exclude .env)`) and expand it as `"${EXCLUDES[@]}"` in the rsync call.

--- R11 ---
file: scripts/deploy.sh
lines: 11
header: Incorrect rsync exclude patterns
content:
The EXCLUDES variable uses single quotes inside a double-quoted string, causing rsync to look for files literally named with quote characters (e.g., files named "'node_modules'" instead of "node_modules"). This will fail to exclude the intended directories.

--- R12 ---
file: scripts/deploy.sh
lines: 35
header: Security Concern
content:
The `restart` function executes `npm ci --omit=dev && pm2 reload app` on the remote host without verifying the integrity or origin of the files being deployed. This could lead to arbitrary code execution if the deployed files are compromised.

--- R13 ---
file: scripts/deploy.sh
lines: 35
header: Command Injection
content:
`DEPLOY_PATH` comes from the `-p` option and is interpolated into a single-quoted remote command. A value
containing a single quote (e.g. `-p "/srv/app'; rm -rf ~; '"`) breaks out of the quoting and runs arbitrary
commands on the deploy host through ssh. Validate the path before using it, or pass it to the remote shell in
a way that cannot break out of the quoting.

--- R14 ---
file: scripts/deploy.sh
lines: 11
header: Broken rsync excludes
content:
The single quotes inside EXCLUDES are literal characters, not shell quoting, so rsync receives patterns like 'node_modules' (with quotes) that match nothing. node_modules, .git and .env are therefore uploaded to the host — .env contains secrets. Use an array and expand it quoted.

--- R15 ---
file: scripts/deploy.sh
lines: 30
header: Unquoted EXCLUDES expansion
content:
$EXCLUDES is expanded unquoted, so the words are split on spaces and the literal single quotes from the definition are passed to rsync as part of the pattern. Use "${EXCLUDES[@]}" so each argument is passed intact.

=== END OF REMARKS ===
