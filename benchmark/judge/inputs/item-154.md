# Judge input item-154

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-154.json. Use only this file and the rubric.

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


## File: 'scripts/backup/lib.sh'

@@ -0,0 +1,24 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Helpers shared by the backup scripts. Sourced, never run on its own.
3 +
4 +log() {
5 +  printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >&2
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
20 +
21 +# Lower case identifier, as used for our database names.
22 +require_name() {
23 +  [[ $1 =~ ^[a-z][a-z0-9_]{0,62}$ ]] || die "invalid database name: '$1'"
24 +}


## File: 'scripts/backup/pg-backup.sh'

@@ -1,10 +1,70 @@ 
__new hunk__
1  #!/usr/bin/env bash
2 +# Dump one PostgreSQL database to a compressed file and keep the newest dumps.
3 +#   pg-backup.sh <database> [keep]
4 +# Environment: BACKUP_DIR (default /var/backups/postgres), BACKUP_DATE (UTC date, used by the tests),
5 +#              HEALTHCHECK_URL (optional, requested after a successful run).
6  set -euo pipefail
7 +umask 077
8  
9 +SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
10 +# shellcheck source=lib.sh
11 +source "$SCRIPT_DIR/lib.sh"
12  
13 +BACKUP_DIR="${BACKUP_DIR:-/var/backups/postgres}"
14 +DEFAULT_KEEP=14
15 +
16 +[ $# -ge 1 ] && [ $# -le 2 ] || die "usage: ${0##*/} <database> [keep]"
17 +database="$1"
18 +keep="${2-$DEFAULT_KEEP}"
19 +require_name "$database"
20 +require_uint "$keep"
21 +[ "$keep" -ge 1 ] || die "keep must be at least 1"
22 +
23 +day="${BACKUP_DATE:-$(date -u +%F)}"
24 +[[ $day =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || die "invalid date: $day"
25 +
26 +mkdir -p -- "$BACKUP_DIR"
27 +STAGING="$(mktemp -d -- "$BACKUP_DIR/.staging.XXXXXX")"
28 +trap 'rm -rf -- "${STAGING:?}"' EXIT
29 +
30 +final="$BACKUP_DIR/$database-$day.sql.gz"
31 +partial="$STAGING/$database.sql.gz"
32 +
33 +dump() {
34 +  local -a statuses
35 +  set +e
36 +  pg_dump --no-owner -- "$database" | gzip -9 > "$partial"
37 +  statuses=("${PIPESTATUS[@]}")
38 +  set -e
39 +  if [ "${statuses[0]}" -ne 0 ] || [ "${statuses[1]}" -ne 0 ]; then
40 +    die "dump of $database failed (pg_dump ${statuses[0]}, gzip ${statuses[1]})"
41 +  fi
42 +  gzip -t -- "$partial" || die "dump of $database is not a valid gzip file"
43 +}
44 +
45 +rotate() {
46 +  local -a dumps
47 +  local excess old oldest listing
48 +  mapfile -t dumps < <(find -H "$BACKUP_DIR" -maxdepth 1 -type f -regextype posix-extended \
49 +    -regex ".*/$database-[0-9]{4}-[0-9]{2}-[0-9]{2}\.sql\.gz" | LC_ALL=C sort)
50 +  excess=$(( ${#dumps[@]} - keep ))
51 +  [ "$excess" -gt 0 ] || return 0
52 +  listing="$(printf '%s\n' "${dumps[@]}")"
53 +  oldest="$(head -n $excess <<< "$listing")"
54 +  while IFS= read -r old; do
55 +    rm -f -- "$old"
56 +    log "removed $old"
57 +  done <<< "$oldest"
58 +}
59 +
60 +ping_healthcheck() {
61 +  [ -n "${HEALTHCHECK_URL:-}" ] || return 0
62 +  curl -fsS -m 10 --retry 3 -o /dev/null --url "$HEALTHCHECK_URL" || log "healthcheck ping failed"
63 +}
64 +
65 +log "dumping $database to $final"
66 +dump
67 +mv -- "$partial" "$final"
68 +rotate
69 +ping_healthcheck
70 +log "backup of $database finished, keeping $keep dumps"
__old hunk__
 #!/usr/bin/env bash
-# Dump one PostgreSQL database to a compressed file.
 set -euo pipefail
 
-DB="${1:?usage: pg-backup.sh <database>}"
-OUT="${BACKUP_DIR:-/var/backups/postgres}"
 
-mkdir -p "$OUT"
-pg_dump --no-owner "$DB" | gzip -9 > "$OUT/$DB-$(date -u +%F).sql.gz"
-find "$OUT" -name "$DB-*.sql.gz" -mtime +14 -delete


## File: 'scripts/backup/test-backup.sh'

@@ -0,0 +1,68 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Runs pg-backup.sh against a fake pg_dump in a temporary directory.
3 +set -euo pipefail
4 +
5 +here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
6 +work="$(mktemp -d)"
7 +trap 'rm -rf -- "${work:?}"' EXIT
8 +
9 +mkdir -p "$work/bin" "$work/backups"
10 +cat > "$work/bin/pg_dump" <<'EOF'
11 +#!/usr/bin/env bash
12 +printf -- '-- dump of %s\n' "${@: -1}"
13 +EOF
14 +chmod +x "$work/bin/pg_dump"
15 +export PATH="$work/bin:$PATH"
16 +export BACKUP_DIR="$work/backups"
17 +unset HEALTHCHECK_URL
18 +
19 +fail() {
20 +  echo "FAIL: $*" >&2
21 +  exit 1
22 +}
23 +
24 +backup() { # <database> <keep> <date>
25 +  BACKUP_DATE="$3" bash "$here/pg-backup.sh" "$1" "$2" 2>/dev/null
26 +}
27 +
28 +for day in 01 02 03 04 05; do
29 +  backup appdb 3 "2026-12-${day}"
30 +done
31 +backup otherdb 1 "2026-12-01"
32 +
33 +count="$(find "$BACKUP_DIR" -maxdepth 1 -name 'appdb-*.sql.gz' | wc -l)"
34 +[ "$count" -eq 3 ] || fail "expected 3 dumps of appdb, found $count"
35 +[ -f "$BACKUP_DIR/appdb-2026-12-05.sql.gz" ] || fail "the newest dump is missing"
36 +[ ! -e "$BACKUP_DIR/appdb-2026-12-02.sql.gz" ] || fail "an old dump was kept"
37 +[ -f "$BACKUP_DIR/otherdb-2026-12-01.sql.gz" ] || fail "the dump of another database was removed"
38 +gzip -dc "$BACKUP_DIR/appdb-2026-12-05.sql.gz" | grep -q 'dump of appdb' || fail "unexpected dump content"
39 +
40 +if bash "$here/pg-backup.sh" 'bad name' 2>/dev/null; then fail "an invalid database name was accepted"; fi
41 +if bash "$here/pg-backup.sh" appdb 0 2>/dev/null; then fail "keep=0 was accepted"; fi
42 +if bash "$here/pg-backup.sh" appdb '3;ls' 2>/dev/null; then fail "a keep value that is not a number was accepted"; fi
43 +if bash "$here/pg-backup.sh" appdb '' 2>/dev/null; then fail "an empty keep value was accepted"; fi
44 +if bash "$here/pg-backup.sh" appdb 08 2>/dev/null; then fail "a keep value with a leading zero was accepted"; fi
45 +if BACKUP_DATE=yesterday bash "$here/pg-backup.sh" appdb 2>/dev/null; then fail "an invalid date was accepted"; fi
46 +
47 +# A very long list of old dumps (more than a pipe buffer holds) with only a few to remove, named like those of the previous version.
48 +for i in $(seq 1 2500); do
49 +  printf -v name 'bigdb-%04d-%02d-%02d.sql.gz' $((i / 336 + 2010)) $(((i / 28) % 12 + 1)) $((i % 28 + 1))
50 +  : > "$BACKUP_DIR/$name"
51 +done
52 +backup bigdb 2400 "2026-12-05" || fail "rotation of a long list of dumps failed"
53 +count="$(find "$BACKUP_DIR" -maxdepth 1 -name 'bigdb-*.sql.gz' | wc -l)"
54 +[ "$count" -eq 2400 ] || fail "expected 2400 dumps of bigdb, found $count"
55 +[ -f "$BACKUP_DIR/bigdb-2026-12-05.sql.gz" ] || fail "the newest dump of bigdb is missing"
56 +
57 +# The backup directory may be a symbolic link.
58 +mkdir "$work/real"
59 +ln -s "$work/real" "$work/linked"
60 +for day in 01 02 03; do
61 +  BACKUP_DIR="$work/linked" BACKUP_DATE="2026-12-$day" bash "$here/pg-backup.sh" linkdb 2 2>/dev/null
62 +done
63 +count="$(find "$work/real" -maxdepth 1 -name 'linkdb-*.sql.gz' | wc -l)"
64 +[ "$count" -eq 2 ] || fail "expected 2 dumps of linkdb behind a symlinked backup directory, found $count"
65 +
66 +leftover="$(find "$BACKUP_DIR" -maxdepth 1 -name '.staging.*')"
67 +[ -z "$leftover" ] || fail "a staging directory was left behind: $leftover"
68 +echo "ok"


## File: 'docs/backup.md'

@@ -1,4 +1,36 @@
__new hunk__
1  # Database backups
2  
3 +`scripts/backup/pg-backup.sh <database> [keep]` writes a gzip-compressed dump to `/var/backups/postgres` and keeps
4 +the newest `keep` dumps of that database (14 by default, at most 9999). Cron runs it every night, see
5 +`scripts/backup/backup.cron`.
6 +
7 +## How a run works
8 +
9 +1. The database name must be a lower case identifier and `keep` a plain number of at least 1 (no leading zero),
10 +   otherwise the script stops before it touches anything.
11 +2. The dump is written to a private staging directory inside the backup directory and checked with `gzip -t`.
12 +3. It is then moved to `<database>-<UTC date>.sql.gz` in one step, so a reader never sees a half written dump. A
13 +   second run on the same day replaces that day's dump. Dumps made by the previous version of the script have the same
14 +   names and take part in the rotation. The script runs with `umask 077`, so dumps are mode 0600 and readable only by
15 +   the backup user (and root), as they hold the whole database; run restores as that user.
16 +4. Older dumps of the same database are removed until `keep` remain. Dumps of other databases are never touched.
17 +5. If `HEALTHCHECK_URL` is set it is requested; a failed request is logged and does not fail the backup.
18 +
19 +## Cron
20 +
21 +Every job in `backup.cron` sets its own `HEALTHCHECK_URL`, so each database has its own check and a failed night for
22 +one of them is not hidden by the ping of the other.
23 +
24 +## Environment
25 +
26 +| Variable | Meaning |
27 +|---|---|
28 +| `BACKUP_DIR` | Target directory (may be a symbolic link), default `/var/backups/postgres` |
29 +| `BACKUP_DATE` | UTC date `YYYY-MM-DD`, only used by the tests |
30 +| `HEALTHCHECK_URL` | Optional URL that is requested with GET after a successful run |
31 +
32 +## Tests
33 +
34 +    bash scripts/backup/test-backup.sh
35 +
36 +The test replaces `pg_dump` with a stub and works in a temporary directory.
__old hunk__
 # Database backups
 
-`scripts/backup/pg-backup.sh <database>` writes a gzip-compressed dump to `/var/backups/postgres` and deletes dumps
-of the same database that are older than 14 days. Cron runs it every night, see `scripts/backup/backup.cron`.


## File: 'scripts/backup/backup.cron'

@@ -1,2 +1,3 @@ 
__new hunk__
1  # m h dom mon dow user command
2 +0 2 * * * backup HEALTHCHECK_URL=https://hc.example.internal/ping/pg-backup-appdb /opt/app/scripts/backup/pg-backup.sh appdb 21
3 +30 2 * * * backup HEALTHCHECK_URL=https://hc.example.internal/ping/pg-backup-reportsdb /opt/app/scripts/backup/pg-backup.sh reportsdb 7
__old hunk__
 # m h dom mon dow user command
-0 2 * * * backup /opt/app/scripts/backup/pg-backup.sh appdb
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: scripts/backup/lib.sh
lines: 16
header: Incomplete leading-zero check
content:
The case pattern `0?*` only rejects two-character strings starting with `0` (e.g. `08`). Longer values such as `012` or `0123` slip through `require_uint` and are later interpreted as octal in the arithmetic on line 50 of `pg-backup.sh` (`excess=$(( ${#dumps[@]} - keep ))`), so a user who types `012` intending decimal 12 silently gets octal 10, causing two extra backups to be deleted. Change the pattern to `0*` to reject any value with a leading zero.

--- R02 ---
file: scripts/backup/pg-backup.sh
lines: 26-27
header: Stale Staging Dirs
content:
Low severity, only when a run is killed hard (SIGKILL, OOM killer, reboot or power loss during a long dump). The `EXIT` trap does not run then, so the `.staging.XXXXXX` directory with the partial dump stays in `BACKUP_DIR`. Nothing ever removes it: `rotate` only matches `<database>-<date>.sql.gz`. The previous version wrote the partial file under the final name, where the `-mtime +14` cleanup eventually removed it. Each such crash now leaks up to a full dump of disk space for good. Removing old staging directories at startup closes the gap.

--- R03 ---
file: scripts/backup/pg-backup.sh
lines: 48-49
header: Silent Rotation Failure
content:
`rotate()` builds the dump list with `mapfile -t dumps < <(find ... | sort)`, so the exit status of `find` is discarded. If `find` fails — the backup directory becomes unreadable, sits on a stale/unmounted filesystem, or hits an I/O error — `dumps` ends up empty or partial, `excess` goes negative, and the function returns 0. The script then reports success without pruning anything, so old dumps accumulate until the volume fills up with no error surfaced to cron. Listing the dumps into a file and checking `find`'s status would make this failure visible instead of silently skipping rotation.

=== END OF REMARKS ===
