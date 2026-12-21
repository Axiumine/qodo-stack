# Judge input item-409

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-409.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (1) ===

--- R01 ---
file: scripts/deploy.sh
lines: 11
header: Broken Excludes
content:
`EXCLUDES` is a plain string whose single quotes are not removed by word splitting, so rsync receives the
literal arguments `'node_modules'`, `'.git'` and `'.env'` (quotes included) and matches nothing. Two
consequences on every deploy: the whole local `node_modules` and `.git` are transferred to the host (slow,
and platform-specific binaries overwrite the host install), and because the host's `.env` is not excluded
while it does not exist in the clean checkout, `--delete` removes it — exactly the file the docs promise is
never touched. Use an array and expand it quoted at the rsync call (`rsync -az --delete "${EXCLUDES[@]}" ...`).

=== END OF REMARKS ===
