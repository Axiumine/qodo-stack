# Judge input item-245

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-245.json. Use only this file and the rubric.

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


## File: 'scripts/ops/lib/common.sh'

@@ -0,0 +1,24 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Helpers shared by the ops scripts. Sourced, never run on its own.
3 +
4 +# Progress goes to standard output, problems to standard error (cron mails what reaches it).
5 +log() {
6 +  printf '%s %s: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "${0##*/}" "$*"
7 +}
8 +
9 +warn() {
10 +  log "$*" >&2
11 +}
12 +
13 +die() {
14 +  warn "error: $*"
15 +  exit 1
16 +}
17 +
18 +# Digits only, no leading zero (the shell would read 08 as octal), at most four of them.
19 +require_uint() {
20 +  case "$1" in
21 +    '' | *[!0-9]* | 0?*) die "not a plain number: '$1'" ;;
22 +  esac
23 +  [ "${#1}" -le 4 ] || die "number too long: '$1'"
24 +}


## File: 'scripts/ops/rotate-logs.sh'

@@ -1,3 +1,84 @@ 
__new hunk__
1 +#!/usr/bin/env bash
2 +# Compress and expire the daily service logs.
3 +#   rotate-logs.sh [compress_after_days] [delete_after_days]
4 +# Environment: LOG_ROOT (default /var/log/shop),
5 +#              TEXTFILE_DIR (node_exporter textfile collector, default /var/lib/node_exporter/textfile).
6 +set -euo pipefail
7 +
8 +SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
9 +# shellcheck source=lib/common.sh
10 +source "$SCRIPT_DIR/lib/common.sh"
11 +
12 +LOG_ROOT="${LOG_ROOT:-/var/log/shop}"
13 +TEXTFILE_DIR="${TEXTFILE_DIR:-/var/lib/node_exporter/textfile}"
14 +NAME_REGEX='.*/[a-z][a-z0-9-]*-[0-9]{4}-[0-9]{2}-[0-9]{2}\.log'
15 +
16 +[ $# -le 2 ] || die "usage: ${0##*/} [compress_after_days] [delete_after_days]"
17 +compress_after="${1-1}"
18 +delete_after="${2-30}"
19 +require_uint "$compress_after"
20 +require_uint "$delete_after"
21 +[ "$delete_after" -gt "$compress_after" ] || die "delete_after must be greater than compress_after"
22 +[ -d "$LOG_ROOT" ] || die "log root $LOG_ROOT does not exist"
23 +
24 +exec 9< "$LOG_ROOT"
25 +if ! flock -n 9; then
26 +  log "another rotation of $LOG_ROOT is running"
27 +  exit 0
28 +fi
29 +
30 +work="$(mktemp -d)"
31 +trap 'rm -rf -- "$work"' EXIT
32 +
33 +compressed=0
34 +deleted=0
35 +failed=0
36 +
37 +write_metrics() {
38 +  local target="$TEXTFILE_DIR/rotate_logs.prom" tmp
39 +  if [ ! -d "$TEXTFILE_DIR" ]; then
40 +    log "no textfile directory $TEXTFILE_DIR, metrics not written"
41 +    return 0
42 +  fi
43 +  tmp="$(mktemp -- "$TEXTFILE_DIR/.rotate_logs.XXXXXX")"
44 +  {
45 +    echo '# HELP rotate_logs_last_run_timestamp_seconds End of the last rotation run.'
46 +    echo '# TYPE rotate_logs_last_run_timestamp_seconds gauge'
47 +    echo "rotate_logs_last_run_timestamp_seconds $(date +%s)"
48 +    echo '# HELP rotate_logs_files Files handled by the last rotation run.'
49 +    echo '# TYPE rotate_logs_files gauge'
50 +    echo "rotate_logs_files{action=\"compressed\"} $compressed"
51 +    echo "rotate_logs_files{action=\"deleted\"} $deleted"
52 +    echo "rotate_logs_files{action=\"failed\"} $failed"
53 +  } > "$tmp"
54 +  chmod 0644 -- "$tmp"
55 +  mv -f -- "$tmp" "$target"
56 +}
57 +
58 +if ! find "$LOG_ROOT" -type f -regextype posix-extended -regex "$NAME_REGEX" \
59 +  -mtime +$compress_after -print0 > "$work/to-compress"; then
60 +  failed=$((failed + 1))
61 +  warn "could not list every log to compress"
62 +fi
63 +mapfile -d '' -t to_compress < "$work/to-compress"
64 +for file in "${to_compress[@]}"; do
65 +  if gzip -9f -- "$file"; then
66 +    compressed=$((compressed + 1))
67 +  else
68 +    failed=$((failed + 1))
69 +    warn "could not compress $file"
70 +  fi
71 +done
72 +
73 +# Archives, and undated *.log files that the previous version of this script expired the same way.
74 +if ! find "$LOG_ROOT" -type f -regextype posix-extended \
75 +  \( -regex "$NAME_REGEX\.gz" -o \( -name '*.log' ! -regex "$NAME_REGEX" \) \) \
76 +  -mtime +$delete_after -delete -print0 > "$work/deleted"; then
77 +  failed=$((failed + 1))
78 +  warn "could not delete every expired file"
79 +fi
80 +deleted="$(tr -cd '\0' < "$work/deleted" | wc -c)"
81 +
82 +write_metrics
83 +log "compressed $compressed, deleted $deleted, failed $failed"
84 +[ "$failed" -eq 0 ] || die "$failed step(s) or file(s) failed"
__old hunk__
-#!/bin/sh
-# Delete application logs older than 30 days.
-find /var/log/shop -name '*.log' -mtime +30 -delete


## File: 'scripts/ops/test-rotate-logs.sh'

@@ -0,0 +1,91 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Runs rotate-logs.sh against log files with made-up ages in a temporary directory.
3 +set -euo pipefail
4 +
5 +here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
6 +work="$(mktemp -d)"
7 +trap 'chmod -R u+w -- "$work"; rm -rf -- "$work"' EXIT
8 +
9 +export LOG_ROOT="$work/logs"
10 +export TEXTFILE_DIR="$work/textfile"
11 +mkdir -p "$LOG_ROOT/api" "$LOG_ROOT/worker" "$TEXTFILE_DIR"
12 +
13 +fail() {
14 +  echo "FAIL: $*" >&2
15 +  exit 1
16 +}
17 +
18 +aged() { # <path> <days old>
19 +  printf 'line of %s\n' "${1##*/}" > "$1"
20 +  touch -d "@$(( $(date +%s) - $2 * 86400 - 3600 ))" -- "$1"
21 +}
22 +
23 +rotate() {
24 +  bash "$here/rotate-logs.sh" "$@" > /dev/null 2>&1
25 +}
26 +
27 +aged "$LOG_ROOT/api/api-2026-12-05.log" 0
28 +aged "$LOG_ROOT/api/api-2026-12-02.log" 3
29 +aged "$LOG_ROOT/worker/worker-2026-11-30.log" 5
30 +aged "$LOG_ROOT/worker/worker 2026-11-30.log" 5
31 +aged "$LOG_ROOT/api/notes.txt" 60
32 +aged "$LOG_ROOT/api/legacy.log" 40
33 +aged "$LOG_ROOT/api/recent-legacy.log" 10
34 +aged "$LOG_ROOT/api/api-2026-10-01.log.gz" 40
35 +aged "$LOG_ROOT/api/api-2026-11-20.log.gz" 10
36 +printf 'partial' > "$LOG_ROOT/worker/worker-2026-11-30.log.gz"
37 +
38 +rotate 1 30 || fail "a normal run failed"
39 +
40 +[ -f "$LOG_ROOT/api/api-2026-12-05.log" ] || fail "the log of today was touched"
41 +[ -f "$LOG_ROOT/api/api-2026-12-02.log.gz" ] || fail "a three day old log was not compressed"
42 +[ ! -e "$LOG_ROOT/api/api-2026-12-02.log" ] || fail "the compressed log is still there uncompressed"
43 +gzip -dc "$LOG_ROOT/worker/worker-2026-11-30.log.gz" | grep -q 'line of worker-2026-11-30.log' \
44 +  || fail "a leftover partial archive was not replaced"
45 +[ -f "$LOG_ROOT/worker/worker 2026-11-30.log" ] || fail "a file outside the naming scheme was compressed"
46 +[ -f "$LOG_ROOT/api/notes.txt" ] || fail "a file that is not a log was removed"
47 +[ ! -e "$LOG_ROOT/api/legacy.log" ] || fail "an undated log older than 30 days was kept"
48 +[ -f "$LOG_ROOT/api/recent-legacy.log" ] || fail "a recent undated log was removed"
49 +[ ! -e "$LOG_ROOT/api/api-2026-10-01.log.gz" ] || fail "an archive older than 30 days was kept"
50 +[ -f "$LOG_ROOT/api/api-2026-11-20.log.gz" ] || fail "a recent archive was removed"
51 +grep -qx 'rotate_logs_files{action="compressed"} 2' "$TEXTFILE_DIR/rotate_logs.prom" || fail "compressed metric"
52 +grep -qx 'rotate_logs_files{action="deleted"} 2' "$TEXTFILE_DIR/rotate_logs.prom" || fail "deleted metric"
53 +grep -qx 'rotate_logs_files{action="failed"} 0' "$TEXTFILE_DIR/rotate_logs.prom" || fail "failed metric"
54 +[ -z "$(find "$TEXTFILE_DIR" -name '.rotate_logs.*')" ] || fail "a temporary metrics file was left behind"
55 +
56 +if rotate 0 0; then fail "delete_after equal to compress_after was accepted"; fi
57 +if rotate 1 '30;ls'; then fail "a value that is not a number was accepted"; fi
58 +if rotate '' 30; then fail "an empty value was accepted"; fi
59 +if rotate 07 30; then fail "a value with a leading zero was accepted"; fi
60 +if rotate 1 30 5; then fail "a third argument was accepted"; fi
61 +if LOG_ROOT="$work/missing" rotate; then fail "a missing log root was accepted"; fi
62 +
63 +# A second run while the first one holds the lock does nothing and succeeds.
64 +aged "$LOG_ROOT/api/api-2026-11-29.log" 6
65 +flock "$LOG_ROOT" sleep 3 &
66 +holder=$!
67 +sleep 1
68 +rotate 1 30 || fail "a run that found the lock taken failed"
69 +[ -f "$LOG_ROOT/api/api-2026-11-29.log" ] || fail "a run that found the lock taken did some work"
70 +wait "$holder"
71 +rotate 1 30 || fail "the run after the lock was released failed"
72 +[ -f "$LOG_ROOT/api/api-2026-11-29.log.gz" ] || fail "the run after the lock was released did nothing"
73 +
74 +# A log that cannot be compressed makes the run fail and is counted.
75 +if [ "$(id -u)" -ne 0 ]; then
76 +  mkdir "$LOG_ROOT/locked"
77 +  aged "$LOG_ROOT/locked/locked-2026-11-28.log" 7
78 +  chmod a-w "$LOG_ROOT/locked"
79 +  if rotate 1 30; then fail "a run with a failed compression succeeded"; fi
80 +  grep -qx 'rotate_logs_files{action="failed"} 1' "$TEXTFILE_DIR/rotate_logs.prom" || fail "failure metric"
81 +  chmod u+w "$LOG_ROOT/locked"
82 +  aged "$LOG_ROOT/locked/locked-2026-10-01.log.gz" 40
83 +  chmod a-w "$LOG_ROOT/locked"
84 +  if rotate 1 30; then fail "a run with a failed deletion succeeded"; fi
85 +  grep -qx 'rotate_logs_files{action="failed"} 2' "$TEXTFILE_DIR/rotate_logs.prom" \
86 +    || fail "a failed deletion was not counted in the metrics"
87 +  grep -qx 'rotate_logs_files{action="deleted"} 0' "$TEXTFILE_DIR/rotate_logs.prom" \
88 +    || fail "a file that could not be deleted was counted as deleted"
89 +  [ -f "$LOG_ROOT/locked/locked-2026-10-01.log.gz" ] || fail "the test setup did not block the deletion"
90 +fi
91 +echo "ok"


## File: 'docs/ops/log-rotation.md'

@@ -1,4 +1,35 @@
__new hunk__
1  # Log rotation
2  
3 +The services write one log file per day, `<service>-<YYYY-MM-DD>.log`, under `/var/log/shop` (directly, or in a
4 +sub-folder per service: the script searches the whole tree).
5 +`scripts/ops/rotate-logs.sh [compress_after_days] [delete_after_days]` runs every night from
6 +`ops/cron.d/shop-maintenance` (as `rotate-logs.sh 1 30`).
7 +
8 +## What a run does
9 +
10 +1. Both arguments must be plain numbers without a leading zero (defaults 1 and 30) and `delete_after_days` must be
11 +   greater than `compress_after_days`; otherwise the script stops before it touches anything.
12 +2. It takes an exclusive `flock` on the log root. When another run already holds it, the new run logs that and exits
13 +   with status 0: the running one does the work.
14 +3. Logs named `<service>-<YYYY-MM-DD>.log` whose last write is at least `compress_after_days + 1` full days old
15 +   (`find -mtime +N`) are compressed with `gzip -9`. `gzip` keeps the modification time, so the age of an archive is the age of its log.
16 +   An archive left half written by an interrupted run is replaced, because `gzip` removes a log only after its
17 +   archive is complete.
18 +4. Archives (`.log.gz`) at least `delete_after_days + 1` full days old, by the same rule, are deleted. So are
19 +   `*.log` files without a date in their name, which are never compressed, as the previous version of the script
20 +   did with every `*.log` file.
21 +5. Files with other names are never touched.
22 +
23 +A log that cannot be compressed, or a `find` that fails while listing or deleting, is reported and the rest is
24 +still handled; the metrics are written and the run then exits with status 1. Progress and the summary go to
25 +standard output, which the cron line discards; problems go to standard error, so cron mails only those.
26 +
27 +## Monitoring
28 +
29 +Each run writes `rotate_logs.prom` to the node_exporter textfile directory (`TEXTFILE_DIR`, default
30 +`/var/lib/node_exporter/textfile`): `rotate_logs_last_run_timestamp_seconds` and `rotate_logs_files` with the labels
31 +`compressed`, `deleted` and `failed`, for an alert when `failed` is above 0 or the last run is more than a day old.
32 +
33 +## Tests
34 +
35 +    bash scripts/ops/test-rotate-logs.sh
__old hunk__
 # Log rotation
 
-The services write one log file per day to `/var/log/shop/<service>-<YYYY-MM-DD>.log`.
-`scripts/ops/rotate-logs.sh` runs every night from `ops/cron.d/shop-maintenance` and deletes logs older than 30 days.


## File: 'ops/cron.d/shop-maintenance'

@@ -1,3 +1,3 @@ 
__new hunk__
1  # m h dom mon dow user command
2 +15 3 * * * root /opt/shop/scripts/ops/rotate-logs.sh 1 30 > /dev/null
3  40 3 * * * root /opt/shop/scripts/ops/vacuum-sessions.sh
__old hunk__
 # m h dom mon dow user command
-15 3 * * * root /opt/shop/scripts/ops/rotate-logs.sh
 40 3 * * * root /opt/shop/scripts/ops/vacuum-sessions.sh
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: scripts/ops/test-rotate-logs.sh
lines: 61
header: Possible Bug
content:
A prefix assignment on a shell function is not scoped to the call in bash: `LOG_ROOT` is applied in the current
shell, so after this line it keeps pointing at `$work/missing` for the rest of the test. Every later use of
`$LOG_ROOT` (the lock test `aged "$LOG_ROOT/api/api-2026-11-29.log"` and the whole failure-count section) then
writes into a directory that does not exist and the test aborts under `set -e`. Run the check in a subshell so
the override cannot leak.

--- R02 ---
file: scripts/ops/rotate-logs.sh
lines: 82
header: Robustness
content:
`write_metrics` runs under `set -e`, so a failing `mktemp` or `mv` (read-only or full textfile directory)
aborts the script right after all the rotation work is done: the summary line is never logged and the final
`die` that reports how many steps failed never runs, leaving only a raw mktemp/mv error in the cron mail.

--- R03 ---
file: scripts/ops/rotate-logs.sh
lines: 58-59
header: Wasted Work
content:
The compress step has no upper age bound, so a log older than `delete_after` is gzipped at level 9 and then
deleted by the very next step in the same run (gzip preserves mtime, so the fresh archive already matches
`-regex "$NAME_REGEX\.gz" -mtime +$delete_after`). This triggers whenever logs older than the delete threshold
exist, e.g. after the cron job was broken for a while or after a backup restore, and burns CPU/IO on data that
is discarded immediately.

=== END OF REMARKS ===
