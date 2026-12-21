# Judge input item-475

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-475.json. Use only this file and the rubric.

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


## File: 'docs/docker-hosts.md'

@@ -5,4 +5,30 @@ The application hosts (`app-1`, `app-2`, `worker-1`) run the shop containers fro
__new hunk__
5  
6  ## Disk space
7  
8 +Every night at 04:30 `scripts/docker/prune-images.sh 14 3` (see `ops/cron.d/docker-hosts`) removes images of the
9 +repositories under `registry.shop.internal/shop/`. For each repository it keeps
10 +
11 +- the newest 3 images (by creation time), so a rollback to one of the last releases never needs a pull,
12 +- every image created in the last 14 days,
13 +- every image that a container uses, running or stopped.
14 +
15 +The others are untagged with `docker image rm <repository>:<tag>`; Docker deletes an image once its last tag is gone.
16 +If Docker refuses a removal (for example because a container was created from the image after the script looked),
17 +the image is kept, the refusal is logged and the next night tries again. Images of other repositories, such as
18 +`postgres`, are left alone. Finally `docker image prune -f` removes dangling images (no tag at all and used by no
19 +container), such as the old image left behind when a tag like `stable` moves. The weekly `docker image prune -af` is
20 +gone because it also removed the tagged images we keep for rollbacks.
21 +
22 +If a container disappears while the script reads the container list, `docker container inspect` fails and the run
23 +stops before it removes anything; cron mails the error and the next night runs normally.
24 +
25 +What the script removed, kept or saw refused goes to standard output, which the cron line discards; errors go to
26 +standard error, so cron mails only a failed run.
27 +
28 +Both arguments must be plain numbers without a leading zero and `keep_per_repository` must be at least 1.
29 +
30 +## Tests
31 +
32 +    bash scripts/docker/test-prune-images.sh
33 +
34 +The test replaces `docker` with a stub.
__old hunk__
 
 ## Disk space
 
-Every Sunday `docker image prune -af` removes every image that no container uses.


## File: 'scripts/docker/prune-images.sh'

@@ -0,0 +1,78 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Remove old images of our own repositories from this Docker host.
3 +#   prune-images.sh <max_age_days> <keep_per_repository>
4 +# Environment: PRUNE_PREFIX (default registry.shop.internal/shop/), PRUNE_NOW (epoch seconds, for the tests).
5 +set -euo pipefail
6 +
7 +log() { printf '%s prune-images: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }
8 +die() { log "error: $*" >&2; exit 1; }
9 +require_uint() {
10 +  case "$1" in
11 +    '' | *[!0-9]* | 0?*) die "not a plain number: '$1'" ;;
12 +  esac
13 +  [ "${#1}" -le 4 ] || die "number too long: '$1'"
14 +}
15 +
16 +[ $# -eq 2 ] || die "usage: ${0##*/} <max_age_days> <keep_per_repository>"
17 +max_age="$1"
18 +keep="$2"
19 +require_uint "$max_age"
20 +require_uint "$keep"
21 +[ "$keep" -ge 1 ] || die "keep_per_repository must be at least 1"
22 +
23 +prefix="${PRUNE_PREFIX:-registry.shop.internal/shop/}"
24 +[[ $prefix == */ ]] || die "PRUNE_PREFIX must end with a slash: '$prefix'"
25 +now="${PRUNE_NOW:-$(date -u +%s)}"
26 +[[ $now =~ ^[1-9][0-9]{0,11}$ ]] || die "invalid PRUNE_NOW: '$now'"
27 +cutoff=$(( now - max_age * 86400 ))
28 +
29 +work="$(mktemp -d)"
30 +trap 'rm -rf -- "${work:?}"' EXIT
31 +
32 +# Images that any container uses, running or stopped.
33 +declare -A in_use=()
34 +docker container ls -aq --no-trunc > "$work/containers"
35 +if [ -s "$work/containers" ]; then
36 +  xargs docker container inspect --format '{{.Image}}' < "$work/containers" > "$work/used"
37 +  while IFS= read -r image_id; do
38 +    in_use[$image_id]=1
39 +  done < "$work/used"
40 +fi
41 +
42 +# One line per tag of our repositories: repository, creation time, image id, reference.
43 +docker image ls --no-trunc --format '{{.ID}}\t{{.Repository}}\t{{.Tag}}\t{{.CreatedAt}}' > "$work/images"
44 +: > "$work/ours"
45 +while IFS=$'\t' read -r id repo tag created; do
46 +  [[ $repo == "$prefix"?* ]] || continue
47 +  [ "$tag" != "<none>" ] || continue
48 +  epoch="$(date -u -d "${created% *}" +%s)" || die "cannot read the creation time '$created' of $repo:$tag"
49 +  printf '%s\t%s\t%s\t%s\n' "$repo" "$epoch" "$id" "$repo:$tag" >> "$work/ours"
50 +done < "$work/images"
51 +LC_ALL=C sort -t $'\t' -k1,1 -k2,2nr -k3,3 "$work/ours" > "$work/sorted"
52 +
53 +declare -A rank=() image_rank=()
54 +kept=0
55 +removed=0
56 +refused=0
57 +while IFS=$'\t' read -r repo epoch id ref; do
58 +  if [ -z "${image_rank[$repo $id]:-}" ]; then
59 +    rank[$repo]=$(( ${rank[$repo]:-0} + 1 ))
60 +    image_rank[$repo $id]=${rank[$repo]}
61 +  fi
62 +  if [ "${image_rank[$repo $id]}" -le "$keep" ] || [ "$epoch" -ge "$cutoff" ] || [ -n "${in_use[$id]:-}" ]; then
63 +    kept=$((kept + 1))
64 +    continue
65 +  fi
66 +  if output="$(docker image rm -- "$ref" 2>&1)"; then
67 +    removed=$((removed + 1))
68 +    log "removed $ref"
69 +  else
70 +    refused=$((refused + 1))
71 +    log "docker refused to remove $ref, kept: ${output##*$'\n'}"
72 +  fi
73 +done < "$work/sorted"
74 +
75 +log "kept $kept, removed $removed, refused $refused tag(s) under $prefix"
76 +
77 +docker image prune -f > /dev/null
78 +log "removed dangling images"


## File: 'scripts/docker/test-prune-images.sh'

@@ -0,0 +1,99 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Runs prune-images.sh against a fake docker command in a temporary directory.
3 +set -euo pipefail
4 +
5 +here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
6 +work="$(mktemp -d)"
7 +trap 'rm -rf -- "$work"' EXIT
8 +
9 +export FAKE="$work/fake"
10 +mkdir -p "$work/bin" "$FAKE"
11 +cat > "$work/bin/docker" <<'EOF'
12 +#!/usr/bin/env bash
13 +set -euo pipefail
14 +case "$1 $2" in
15 +  "container ls") cat "$FAKE/containers" ;;
16 +  "container inspect")
17 +    shift 4
18 +    for container in "$@"; do
19 +      awk -v c="$container" '$1 == c { print $2; found = 1 } END { exit !found }' "$FAKE/container-images"
20 +    done
21 +    ;;
22 +  "image ls") cat "$FAKE/images" ;;
23 +  "image prune") echo "prune $*" >> "$FAKE/pruned" ;;
24 +  "image rm")
25 +    if grep -qxF -- "$4" "$FAKE/refuse"; then
26 +      echo "Error response from daemon: conflict: unable to remove $4" >&2
27 +      exit 1
28 +    fi
29 +    echo "$4" >> "$FAKE/removed"
30 +    echo "Untagged: $4"
31 +    ;;
32 +  *) echo "unexpected docker call: $*" >&2; exit 2 ;;
33 +esac
34 +EOF
35 +chmod +x "$work/bin/docker"
36 +export PATH="$work/bin:$PATH"
37 +export PRUNE_NOW=1796083200   # 2026-12-01 00:00:00 UTC
38 +
39 +fail() {
40 +  echo "FAIL: $*" >&2
41 +  exit 1
42 +}
43 +
44 +R=registry.shop.internal/shop
45 +image() { # <id> <repository> <tag> <created>
46 +  printf 'sha256:%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$4" >> "$FAKE/images"
47 +}
48 +reset() {
49 +  : > "$FAKE/images"; : > "$FAKE/removed"; : > "$FAKE/pruned"; : > "$FAKE/refuse"; : > "$FAKE/containers"; : > "$FAKE/container-images"
50 +}
51 +removed() { grep -qxF -- "$1" "$FAKE/removed"; }
52 +
53 +reset
54 +image a1 "$R/api" 1.4.0 "2026-11-28 10:00:00 +0000 UTC"
55 +image a2 "$R/api" 1.3.0 "2026-11-10 10:00:00 +0000 UTC"
56 +image a3 "$R/api" 1.2.0 "2026-10-30 10:00:00 +0000 UTC"
57 +image a3 "$R/api" stable "2026-10-30 10:00:00 +0000 UTC"
58 +image a4 "$R/api" 1.1.0 "2026-10-01 10:00:00 +0100 CET"
59 +image a5 "$R/api" 1.0.0 "2026-09-01 10:00:00 +0000 UTC"
60 +image w1 "$R/worker" 2.0.0 "2026-09-15 10:00:00 +0000 UTC"
61 +image w2 "$R/worker" 1.9.0 "2026-09-01 10:00:00 +0000 UTC"
62 +image p1 "postgres" 17 "2026-08-01 10:00:00 +0000 UTC"
63 +image d1 "$R/api" "<none>" "2026-08-01 10:00:00 +0000 UTC"
64 +image s1 "registry.shop.internal/shopfront/web" 1.0.0 "2026-08-01 10:00:00 +0000 UTC"
65 +echo c1 > "$FAKE/containers"
66 +echo "c1 sha256:a5" > "$FAKE/container-images"
67 +
68 +bash "$here/prune-images.sh" 14 2 > /dev/null 2>&1 || fail "a normal run failed"
69 +removed "$R/api:1.2.0" || fail "an old api image beyond the newest two was kept"
70 +removed "$R/api:stable" || fail "the second tag of a removed image was kept"
71 +removed "$R/api:1.1.0" || fail "an image with a CET creation time was kept"
72 +! removed "$R/api:1.4.0" || fail "the newest api image was removed"
73 +! removed "$R/api:1.3.0" || fail "the second newest api image was removed"
74 +! removed "$R/api:1.0.0" || fail "an image used by a container was removed"
75 +! removed "$R/worker:2.0.0" || fail "the newest worker image was removed"
76 +! removed "$R/worker:1.9.0" || fail "the second newest worker image was removed"
77 +! removed "postgres:17" || fail "an image of another repository was removed"
78 +! removed "registry.shop.internal/shopfront/web:1.0.0" || fail "a repository that only shares the prefix text was removed"
79 +[ "$(wc -l < "$FAKE/removed")" -eq 3 ] || fail "unexpected removals: $(tr '\n' ' ' < "$FAKE/removed")"
80 +grep -qx 'prune image prune -f' "$FAKE/pruned" || fail "dangling images were not pruned"
81 +
82 +# Young images stay even beyond the newest ones; a refusal by docker is logged and the run goes on.
83 +reset
84 +image b1 "$R/api" 1.4.0 "2026-11-30 10:00:00 +0000 UTC"
85 +image b2 "$R/api" 1.3.0 "2026-11-25 10:00:00 +0000 UTC"
86 +image b3 "$R/api" 1.2.0 "2026-10-01 10:00:00 +0000 UTC"
87 +image b4 "$R/api" 1.1.0 "2026-09-01 10:00:00 +0000 UTC"
88 +echo "$R/api:1.2.0" > "$FAKE/refuse"
89 +bash "$here/prune-images.sh" 14 1 > /dev/null 2>&1 || fail "a run with a refused removal failed"
90 +! removed "$R/api:1.3.0" || fail "an image younger than 14 days was removed"
91 +removed "$R/api:1.1.0" || fail "the run stopped after a refused removal"
92 +
93 +if bash "$here/prune-images.sh" 14 0 > /dev/null 2>&1; then fail "keep=0 was accepted"; fi
94 +if bash "$here/prune-images.sh" '14;ls' 2 > /dev/null 2>&1; then fail "a value that is not a number was accepted"; fi
95 +if bash "$here/prune-images.sh" 14 > /dev/null 2>&1; then fail "a missing argument was accepted"; fi
96 +if PRUNE_PREFIX=registry.shop.internal/shop bash "$here/prune-images.sh" 14 2 > /dev/null 2>&1; then
97 +  fail "a prefix without a trailing slash was accepted"
98 +fi
99 +echo "ok"


## File: 'ops/cron.d/docker-hosts'

@@ -1,2 +1,2 @@ 
__new hunk__
1  # m h dom mon dow user command
2 +30 4 * * * root /opt/shop/scripts/docker/prune-images.sh 14 3 > /dev/null
__old hunk__
 # m h dom mon dow user command
-30 4 * * 0 root docker image prune -af
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: scripts/docker/prune-images.sh
lines: 19-21
header: Missing Guard
content:
`require_uint` accepts `0` for `max_age` (only `keep` is checked for a minimum of 1). Running `prune-images.sh 0 3` sets `cutoff` to the current time, so every image older than "now" is untagged except the newest three per repository, including images that are only referenced by an old tag and not by any container. A typo in the cron line or a manual run therefore deletes the rollback set instead of failing fast.

--- R02 ---
file: scripts/docker/prune-images.sh
lines: 70-72
header: Lost Refusals
content:
Refusals are reported with `log`, which writes to standard output, and the cron line redirects standard output to `/dev/null`. When the daemon refuses an untag (for example because a container was created from the image after the container list was read), the operator never sees it: the run exits 0, cron sends no mail, and the same image is retried silently every night. Sending the refusal message to standard error, or counting refusals into a non-zero exit only when nothing could be reclaimed, would make these visible.

--- R03 ---
file: scripts/docker/prune-images.sh
lines: 43
header: Format Escape
content:
The image list is requested with `--format '{{.ID}}\t{{.Repository}}\t{{.Tag}}\t{{.CreatedAt}}'` inside single quotes, so Docker receives a literal backslash-t. Docker's `--format` is a Go template and does not expand escape sequences, so the emitted lines contain `\t` as two characters instead of a tab. The later `IFS=$'\t' read -r id repo tag created` then puts the whole line into `id` and leaves `repo` empty, the prefix test fails for every line, and the script removes nothing while still logging "kept 0, removed 0" and exiting successfully. The stub in the test emits real tabs, so this is not caught by the test. Using `$'...'` quoting produces a real tab, which the template passes through unchanged either way.

=== END OF REMARKS ===
