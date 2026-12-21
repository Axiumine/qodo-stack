# Judge input item-210

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-210.json. Use only this file and the rubric.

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


## File: 'scripts/deploy/deploy.sh'

@@ -1,15 +1,76 @@ 
__new hunk__
1  #!/usr/bin/env bash
2 +# Deploy a build artifact of the shop API, check its health, roll back when it is not healthy and prune old releases.
3  #   deploy.sh <artifact.tar.gz> <commit>
4 +# Environment: APP_ROOT (default /srv/shop), HEALTH_URL (default http://127.0.0.1:8080/healthz),
5 +#              HEALTH_RETRIES (default 10), HEALTH_DELAY (seconds between tries, default 3),
6 +#              KEEP_RELEASES (default 5).
7  set -euo pipefail
8  
9 +SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
10 +# shellcheck source=lib.sh
11 +source "$SCRIPT_DIR/lib.sh"
12 +
13  APP_ROOT="${APP_ROOT:-/srv/shop}"
14 +RELEASES="$APP_ROOT/releases"
15 +HEALTH_URL="${HEALTH_URL:-http://127.0.0.1:8080/healthz}"
16 +HEALTH_RETRIES="${HEALTH_RETRIES:-10}"
17 +HEALTH_DELAY="${HEALTH_DELAY:-3}"
18 +
19 +[ $# -eq 2 ] || die "usage: ${0##*/} <artifact.tar.gz> <commit>"
20  artifact="$1"
21  commit="$2"
22 +[ -f "$artifact" ] || die "artifact $artifact not found"
23 +[[ $commit =~ ^[0-9a-f]{40}$ ]] || die "commit must be a full 40 character sha: '$commit'"
24 +require_uint "$HEALTH_RETRIES"
25 +require_uint "$HEALTH_DELAY"
26 +[ "$HEALTH_RETRIES" -ge 1 ] || die "HEALTH_RETRIES must be at least 1"
27 +
28 +mkdir -p -- "$RELEASES"
29 +exec 9< "$APP_ROOT"
30 +flock -n 9 || die "another deploy is running"
31  
32  id="$(date -u +%Y%m%d%H%M%S)-${commit:0:7}"
33 +release_dir="$RELEASES/$id"
34 +previous="$(readlink -- "$APP_ROOT/current" || true)"
35 +
36 +mkdir -- "$release_dir"
37 +if ! tar -xzf "$artifact" -C "$release_dir" --no-same-owner; then
38 +  rm -rf -- "$release_dir"
39 +  die "could not unpack $artifact"
40 +fi
41 +
42 +switch_to() { # <target relative to APP_ROOT>
43 +  ln -sfn -- "$1" "$APP_ROOT/current.next"
44 +  mv -T -- "$APP_ROOT/current.next" "$APP_ROOT/current"
45 +}
46 +
47 +restart() {
48 +  sudo systemctl restart shop-api
49 +}
50 +
51 +healthy() {
52 +  local attempt
53 +  for attempt in $(seq 1 $HEALTH_RETRIES); do
54 +    if curl -fsS --max-time 5 -o /dev/null "$HEALTH_URL"; then
55 +      return 0
56 +    fi
57 +    log "health check $attempt of $HEALTH_RETRIES failed"
58 +    if [ "$attempt" -lt "$HEALTH_RETRIES" ]; then
59 +      sleep "$HEALTH_DELAY"
60 +    fi
61 +  done
62 +  return 1
63 +}
64 +
65 +switch_to "releases/$id"
66 +if ! restart || ! healthy; then
67 +  [ -n "$previous" ] || die "the first release $id did not start healthy and there is nothing to roll back to"
68 +  log "release $id did not start healthy, rolling back to ${previous#releases/}"
69 +  switch_to "$previous"
70 +  restart || die "rolled back to ${previous#releases/} but shop-api did not restart"
71 +  rm -rf -- "$release_dir"
72 +  die "release $id was rolled back"
73 +fi
74 +log "deployed $id"
75 +
76 +bash "$SCRIPT_DIR/prune-releases.sh" "${KEEP_RELEASES:-5}"
__old hunk__
 #!/usr/bin/env bash
-# Deploy a build artifact of the shop API.
 #   deploy.sh <artifact.tar.gz> <commit>
 set -euo pipefail
 
 APP_ROOT="${APP_ROOT:-/srv/shop}"
 artifact="$1"
 commit="$2"
 
 id="$(date -u +%Y%m%d%H%M%S)-${commit:0:7}"
-mkdir -p "$APP_ROOT/releases/$id"
-tar -xzf "$artifact" -C "$APP_ROOT/releases/$id"
-ln -sfn "releases/$id" "$APP_ROOT/current"
-sudo systemctl restart shop-api
-echo "deployed $id"


## File: 'scripts/deploy/lib.sh'

@@ -0,0 +1,19 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Helpers shared by the deploy scripts. Sourced, never run on its own.
3 +
4 +log() {
5 +  printf '%s %s: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "${0##*/}" "$*" >&2
6 +}
7 +
8 +die() {
9 +  log "error: $*"
10 +  exit 1
11 +}
12 +
13 +# Digits only, no leading zero (the shell would read 08 as octal), at most four of them.
14 +require_uint() {
15 +  case "$1" in
16 +    '' | *[!0-9]* | 0?*) die "not a plain number: '$1'" ;;
17 +  esac
18 +  [ "${#1}" -le 4 ] || die "number too long: '$1'"
19 +}


## File: 'scripts/deploy/prune-releases.sh'

@@ -0,0 +1,47 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Remove old releases of the shop API and keep the newest ones.
3 +#   prune-releases.sh <keep>
4 +# Called by deploy.sh right after a healthy deploy, when the live release is the newest one.
5 +# Environment: APP_ROOT (default /srv/shop).
6 +set -euo pipefail
7 +
8 +SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
9 +# shellcheck source=lib.sh
10 +source "$SCRIPT_DIR/lib.sh"
11 +
12 +APP_ROOT="${APP_ROOT:-/srv/shop}"
13 +RELEASES="$APP_ROOT/releases"
14 +RELEASE_ID='^[0-9]{14}-[0-9a-f]{7}$'
15 +
16 +[ $# -eq 1 ] || die "usage: ${0##*/} <keep>"
17 +keep="$1"
18 +[ -d "$RELEASES" ] || die "no releases directory in $APP_ROOT"
19 +
20 +remove_release() { # <release id>
21 +  local id="$1"
22 +  [[ $id =~ $RELEASE_ID ]] || die "refusing to remove '$id'"
23 +  rm -rf -- "${RELEASES:?}/$id"
24 +  log "removed release $id"
25 +}
26 +
27 +names=()
28 +for dir in "$RELEASES"/*/; do
29 +  name="${dir%/}"
30 +  name="${name##*/}"
31 +  if [[ $name =~ $RELEASE_ID ]]; then
32 +    names+=("$name")
33 +  fi
34 +done
35 +if [ "${#names[@]}" -eq 0 ]; then
36 +  log "no releases in $RELEASES"
37 +  exit 0
38 +fi
39 +
40 +old="$(printf '%s\n' "${names[@]}" | LC_ALL=C sort -r | tail -n +$((keep + 1)))"
41 +removed=0
42 +while IFS= read -r name; do
43 +  [ -n "$name" ] || continue
44 +  remove_release "$name"
45 +  removed=$((removed + 1))
46 +done <<< "$old"
47 +log "kept $(( ${#names[@]} - removed )) release(s), removed $removed"


## File: 'scripts/deploy/test-deploy.sh'

@@ -0,0 +1,79 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Runs deploy.sh and prune-releases.sh in a temporary directory with fake curl and sudo.
3 +set -euo pipefail
4 +
5 +here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
6 +work="$(mktemp -d)"
7 +trap 'rm -rf -- "$work"' EXIT
8 +
9 +export APP_ROOT="$work/srv"
10 +export FAKE="$work/fake"
11 +export HEALTH_DELAY=0 HEALTH_RETRIES=2
12 +mkdir -p "$work/bin" "$FAKE" "$APP_ROOT/releases" "$work/build"
13 +cat > "$work/bin/sudo" <<'EOF'
14 +#!/usr/bin/env bash
15 +echo "sudo $*" >> "$FAKE/calls"
16 +if [ -e "$FAKE/restart-broken" ]; then
17 +  rm "$FAKE/restart-broken"
18 +  exit 1
19 +fi
20 +EOF
21 +cat > "$work/bin/curl" <<'EOF'
22 +#!/usr/bin/env bash
23 +echo "curl $*" >> "$FAKE/calls"
24 +[ "$(cat "$FAKE/health")" = ok ] || exit 22
25 +EOF
26 +chmod +x "$work/bin/curl" "$work/bin/sudo"
27 +export PATH="$work/bin:$PATH"
28 +
29 +fail() {
30 +  echo "FAIL: $*" >&2
31 +  exit 1
32 +}
33 +
34 +echo "api build" > "$work/build/server.js"
35 +tar -czf "$work/artifact.tar.gz" -C "$work/build" .
36 +sha() { printf '%040d' "$1" | tr '0123456789' 'abcdef0123'; }
37 +live() { readlink "$APP_ROOT/current"; }
38 +count() { find "$APP_ROOT/releases" -mindepth 1 -maxdepth 1 -type d | wc -l; }
39 +
40 +for name in 20261101090000-aaaaaaa 20261102090000-bbbbbbb 20261103090000-ccccccc 20261104090000-ddddddd; do
41 +  mkdir "$APP_ROOT/releases/$name"
42 +done
43 +mkdir "$APP_ROOT/releases/manual-backup"
44 +ln -s releases/20261104090000-ddddddd "$APP_ROOT/current"
45 +
46 +APP_ROOT="$APP_ROOT" bash "$here/prune-releases.sh" 3 2>/dev/null || fail "pruning failed"
47 +[ ! -e "$APP_ROOT/releases/20261101090000-aaaaaaa" ] || fail "the oldest release was kept"
48 +[ -d "$APP_ROOT/releases/20261102090000-bbbbbbb" ] || fail "one of the newest three releases was removed"
49 +[ -d "$APP_ROOT/releases/20261104090000-ddddddd" ] || fail "the live release was removed"
50 +[ -d "$APP_ROOT/releases/manual-backup" ] || fail "a directory that is not a release was removed"
51 +if bash "$here/prune-releases.sh" 2>/dev/null; then fail "a missing keep argument was accepted"; fi
52 +
53 +echo ok > "$FAKE/health"
54 +KEEP_RELEASES=3 bash "$here/deploy.sh" "$work/artifact.tar.gz" "$(sha 1)" 2>/dev/null || fail "a healthy deploy failed"
55 +new="$(live)"
56 +[[ $new == releases/*-"$(sha 1 | cut -c1-7)" ]] || fail "current does not point to the new release: $new"
57 +[ -f "$APP_ROOT/$new/server.js" ] || fail "the artifact was not unpacked"
58 +[ "$(count)" -eq 4 ] || fail "expected 3 releases and the manual backup after the deploy, found $(count)"
59 +[ ! -e "$APP_ROOT/current.next" ] || fail "the temporary link was left behind"
60 +
61 +sleep 1
62 +echo down > "$FAKE/health"
63 +: > "$FAKE/calls"
64 +if bash "$here/deploy.sh" "$work/artifact.tar.gz" "$(sha 2)" 2>/dev/null; then fail "an unhealthy deploy succeeded"; fi
65 +[ "$(live)" = "$new" ] || fail "an unhealthy release was not rolled back"
66 +[ "$(grep -c '^curl' "$FAKE/calls")" -eq 2 ] || fail "the health check was not retried HEALTH_RETRIES times"
67 +[ "$(count)" -eq 4 ] || fail "the unhealthy release was not removed"
68 +
69 +sleep 1
70 +echo ok > "$FAKE/health"
71 +touch "$FAKE/restart-broken"
72 +if bash "$here/deploy.sh" "$work/artifact.tar.gz" "$(sha 4)" 2>/dev/null; then fail "a deploy whose restart failed succeeded"; fi
73 +[ "$(live)" = "$new" ] || fail "a release that did not restart was not rolled back"
74 +[ "$(count)" -eq 4 ] || fail "the release that did not restart was not removed"
75 +
76 +if bash "$here/deploy.sh" "$work/artifact.tar.gz" 1234567 2>/dev/null; then fail "a short commit was accepted"; fi
77 +if HEALTH_RETRIES=0 bash "$here/deploy.sh" "$work/artifact.tar.gz" "$(sha 3)" 2>/dev/null; then fail "HEALTH_RETRIES=0 was accepted"; fi
78 +if bash "$here/deploy.sh" "$work/missing.tar.gz" "$(sha 3)" 2>/dev/null; then fail "a missing artifact was accepted"; fi
79 +echo "ok"


## File: 'docs/deploy.md'

@@ -6,4 +6,37 @@ CI builds `shop-api-<commit>.tar.gz`, copies it to the API host and runs
__new hunk__
6  
7  as the `deploy` user. The API answers `GET /healthz` on port 8080 with status 200 once it has connected to
8  its database. Each release is unpacked into `/srv/shop/releases/<UTC time>-<short commit>` and
9 +`/srv/shop/current` points to the live one.
10 +
11 +## What a deploy does
12 +
13 +1. Checks the arguments (the commit must be the full 40 character sha) and takes a lock, so two deploys never run
14 +   at the same time.
15 +2. Unpacks the artifact into a new release directory, switches `current` to it in one step (a new link renamed over
16 +   the old one) and restarts `shop-api`.
17 +3. Requests `HEALTH_URL` up to `HEALTH_RETRIES` times, `HEALTH_DELAY` seconds apart. When the restart fails or no
18 +   request succeeds it switches `current` back to the previous release, restarts again, deletes the unhealthy
19 +   release and fails. A first
20 +   release has nothing to roll back to, so it is left in place and the deploy fails.
21 +4. Prunes old releases with `prune-releases.sh "$KEEP_RELEASES"`, only after a healthy deploy.
22 +
23 +## Pruning
24 +
25 +`scripts/deploy/prune-releases.sh <keep>` keeps the newest `keep` releases (by the time in their name) and deletes
26 +the others. Directories that are not named like a release are never touched. It runs only from `deploy.sh`,
27 +right after a healthy deploy, when the release it just switched to (the newest) is live; it is not meant to be
28 +run by hand, for example after a manual rollback.
29 +
30 +## Settings
31 +
32 +| Variable | Default | Meaning |
33 +|---|---|---|
34 +| `APP_ROOT` | `/srv/shop` | Folder with `releases/` and `current` |
35 +| `HEALTH_URL` | `http://127.0.0.1:8080/healthz` | Health endpoint of the API |
36 +| `HEALTH_RETRIES` | 10 | Health requests before giving up (at least 1) |
37 +| `HEALTH_DELAY` | 3 | Seconds between health requests |
38 +| `KEEP_RELEASES` | 5 | Releases kept after a deploy |
39 +
40 +## Tests
41 +
42 +    bash scripts/deploy/test-deploy.sh
__old hunk__
 
 as the `deploy` user. The API answers `GET /healthz` on port 8080 with status 200 once it has connected to
 its database. Each release is unpacked into `/srv/shop/releases/<UTC time>-<short commit>` and
-`/srv/shop/current` points to the live one. Old releases pile up and are removed by hand from time to time.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: scripts/deploy/prune-releases.sh
lines: 16-17
header: Unvalidated keep
content:
`keep` is used directly in `tail -n +$((keep + 1))` with no validation. With `KEEP_RELEASES=0` (or a negative value) `tail` emits every release name, so all releases are deleted, including the one `current` points at whose files the running service still needs; the next restart then fails. A non-numeric `KEEP_RELEASES` aborts the script with an arithmetic error after `deploy.sh` has already switched `current` and restarted the service, so the deploy is reported as failed even though the new release is live and healthy. Validating here (and ideally also in `deploy.sh` before the switch) prevents both.

--- R02 ---
file: scripts/deploy/prune-releases.sh
lines: 17
header: Unvalidated keep
content:
`keep` is used in arithmetic without validation, although `deploy.sh` validates the other numeric settings with `require_uint`. With `KEEP_RELEASES=0`, `tail -n +1` selects every release for removal, including the live one that `current` points to, right after a healthy deploy. The running service then loses its files, and the next restart or rollback has nothing to load. A non-numeric value such as `KEEP_RELEASES=abc` makes the script abort after the deploy, so `deploy.sh` exits non-zero for a deploy that succeeded. Require `keep` to be a number of at least 1, and never remove the release that `current` points to.

--- R03 ---
file: scripts/deploy/deploy.sh
lines: 76
header: Unvalidated KEEP_RELEASES
content:
`KEEP_RELEASES` is passed to `prune-releases.sh` without any validation, unlike `HEALTH_RETRIES` and `HEALTH_DELAY` which are checked with `require_uint`. If `KEEP_RELEASES` is set to `0`, `prune-releases.sh` computes `tail -n +1` and removes every release, including the one that was just deployed and is now live. If it is set to a non-numeric value, the arithmetic `$((keep + 1))` in `prune-releases.sh` fails after the deploy has already succeeded, leaving the operator with a confusing post-deploy error. Adding a `require_uint` check (and a minimum of 1) before the call would make this consistent with the other settings.

--- R04 ---
file: scripts/deploy/prune-releases.sh
lines: 17
header: Unvalidated Keep Count
content:
`keep` is used directly in `tail -n +$((keep + 1))` without validation, although `require_uint` exists in `lib.sh` and `deploy.sh` uses it for `HEALTH_RETRIES` and `HEALTH_DELAY`. `deploy.sh` passes `KEEP_RELEASES` straight through. With `KEEP_RELEASES=0` (or a negative value, which `$((keep + 1))` turns into `tail -n +0`), `tail` selects every release, so the live release that was just deployed and found healthy is deleted along with all the others. `current` is left dangling and `shop-api` breaks on its next restart or on any lazy file load. With a non-numeric or zero-padded value such as `abc` or `08`, the arithmetic aborts (unbound variable under `set -u`, or invalid octal), so the script exits non-zero after a successful deploy and CI reports a failed deploy. This only happens when `KEEP_RELEASES` is misconfigured, but the result is destructive and the script has no guard against it.

=== END OF REMARKS ===
