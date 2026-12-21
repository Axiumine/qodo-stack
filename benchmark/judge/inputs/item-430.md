# Judge input item-430

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-430.json. Use only this file and the rubric.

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


## File: 'docs/backup.md'

@@ -5,7 +5,34 @@
__new hunk__
5  `scripts/backup/backup.cron`. `appdb` holds the shop schema (`customers`, `products`, `orders`, `order_lines` and
6  more); `reportsdb` holds `report_runs` and `daily_sales`.
7  
8 +## Restore check
9 +
10 +A dump nobody has restored is not a backup. `scripts/backup/restore-check.sh <database>` runs after the backups
11 +(`appdb` every night, `reportsdb` every Monday) and fails, so cron mails `ops@`, when
12 +
13 +- there is no dump of the database, or the newest one is older than 26 hours (`RESTORE_CHECK_MAX_AGE_HOURS`),
14 +- the dump does not restore cleanly into a fresh database (`ON_ERROR_STOP`, single transaction),
15 +- one of the tables listed for that database in the script is missing or empty after the restore.
16 +
17 +The newest dump is the one with the latest date in its name (`<database>-<YYYY-MM-DD>.sql.gz`, or `.dump` for a
18 +custom format dump made by hand with `pg_dump -Fc`, for example before a migration, which is restored with
19 +`pg_restore`). The restore goes into the scratch
20 +database `restore_check_<database>`, which the check drops before it starts (a run that was killed may have left it)
21 +and again when it ends. Only one check runs at a time. Progress goes to standard output, which the cron lines
22 +discard; errors go to standard error, so cron mails only a failed check. The PostgreSQL tools run with
23 +`client_min_messages=warning`, so expected notices such as "database does not exist, skipping" stay quiet.
24 +
25 +Run it by hand as `postgres`:
26 +
27 +    /opt/shop/scripts/backup/restore-check.sh appdb
28 +
29  ## Restoring
30  
31      createdb -T template0 appdb_restored
32      gzip -dc /var/backups/postgres/appdb-2026-12-01.sql.gz | psql -v ON_ERROR_STOP=1 -d appdb_restored
33 +
34 +## Tests
35 +
36 +    bash scripts/backup/test-restore-check.sh
37 +
38 +The test replaces `createdb`, `dropdb`, `psql` and `pg_restore` with stubs.


## File: 'scripts/backup/restore-check.sh'

@@ -0,0 +1,76 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Restore the newest dump of a database into a scratch database and check that the restore is usable.
3 +#   restore-check.sh <database>
4 +# Environment: BACKUP_DIR (default /var/backups/postgres), RESTORE_CHECK_MAX_AGE_HOURS (default 26),
5 +#              RESTORE_CHECK_NOW (epoch seconds, for the tests).
6 +set -euo pipefail
7 +
8 +BACKUP_DIR="${BACKUP_DIR:-/var/backups/postgres}"
9 +MAX_AGE_HOURS="${RESTORE_CHECK_MAX_AGE_HOURS:-26}"
10 +
11 +log() { printf '%s restore-check: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }
12 +die() { log "error: $*" >&2; exit 1; }
13 +
14 +[ $# -eq 1 ] || die "usage: ${0##*/} <database>"
15 +database="$1"
16 +[[ $database =~ ^[a-z][a-z0-9_]{0,39}$ ]] || die "invalid database name: '$database'"
17 +[[ $MAX_AGE_HOURS =~ ^[1-9][0-9]{0,3}$ ]] || die "invalid RESTORE_CHECK_MAX_AGE_HOURS: '$MAX_AGE_HOURS'"
18 +now="${RESTORE_CHECK_NOW:-$(date +%s)}"
19 +[[ $now =~ ^[1-9][0-9]{0,11}$ ]] || die "invalid RESTORE_CHECK_NOW: '$now'"
20 +
21 +# Tables that must exist and hold rows in a usable restore.
22 +case $database in
23 +  appdb) tables=(customers products orders order_lines) ;;
24 +  reportsdb) tables=(report_runs daily_sales) ;;
25 +  *) die "no restore check is defined for $database" ;;
26 +esac
27 +
28 +[ -d "$BACKUP_DIR" ] || die "backup directory $BACKUP_DIR does not exist"
29 +export PGOPTIONS="${PGOPTIONS:+$PGOPTIONS }-c client_min_messages=warning"
30 +exec 9< "$BACKUP_DIR"
31 +flock -n 9 || die "another restore check is running"
32 +
33 +shopt -s nullglob
34 +dumps=("$BACKUP_DIR/$database"-[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].sql.gz
35 +       "$BACKUP_DIR/$database"-[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].dump)
36 +shopt -u nullglob
37 +[ "${#dumps[@]}" -gt 0 ] || die "no dump of $database in $BACKUP_DIR"
38 +latest="$(printf '%s\n' "${dumps[@]}" | LC_ALL=C sort | tail -n 1)"
39 +
40 +mtime="$(stat -c %Y -- "$latest")"
41 +age_seconds=$(( now - mtime ))
42 +age_hours=$(( age_seconds / 3600 ))
43 +if [ "$age_seconds" -gt $(( MAX_AGE_HOURS * 3600 )) ]; then
44 +  die "the newest dump ${latest##*/} is ${age_hours}h old, more than ${MAX_AGE_HOURS}h"
45 +fi
46 +
47 +scratch="restore_check_$database"
48 +cleanup() {
49 +  dropdb --if-exists -- "$scratch" || log "could not drop the scratch database $scratch"
50 +}
51 +
52 +dropdb --if-exists -- "$scratch"
53 +trap cleanup EXIT
54 +trap 'exit 130' INT
55 +trap 'exit 143' TERM
56 +createdb --template=template0 -- "$scratch"
57 +
58 +restore() {
59 +  if [[ $latest == *.sql.gz ]]; then
60 +    gzip -dc -- "$latest" | psql -X -q -v ON_ERROR_STOP=1 --single-transaction -d "$scratch" > /dev/null
61 +  else
62 +    pg_restore --no-owner --exit-on-error --single-transaction -d "$scratch" -- "$latest"
63 +  fi
64 +}
65 +
66 +log "restoring ${latest##*/} (${age_hours}h old) into $scratch"
67 +restore || die "restore of ${latest##*/} failed"
68 +
69 +for table in "${tables[@]}"; do
70 +  rows="$(psql -X -At -v ON_ERROR_STOP=1 -d "$scratch" -c "SELECT count(*) FROM public.$table")" \
71 +    || die "table $table cannot be read in the restore of ${latest##*/}"
72 +  [[ $rows =~ ^[0-9]+$ ]] || die "unexpected row count for $table: '$rows'"
73 +  [ "$rows" -gt 0 ] || die "table $table is empty in the restore of ${latest##*/}"
74 +  log "$table: $rows rows"
75 +done
76 +log "restore of ${latest##*/} is usable"


## File: 'scripts/backup/test-restore-check.sh'

@@ -0,0 +1,108 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Runs restore-check.sh against fake createdb, dropdb, psql and pg_restore in a temporary directory.
3 +set -euo pipefail
4 +
5 +here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
6 +work="$(mktemp -d)"
7 +trap 'rm -rf -- "$work"' EXIT
8 +
9 +export FAKE="$work/fake"
10 +export BACKUP_DIR="$work/backups"
11 +mkdir -p "$work/bin" "$FAKE/rows" "$BACKUP_DIR"
12 +
13 +cat > "$work/bin/psql" <<'EOF'
14 +#!/usr/bin/env bash
15 +sql=""
16 +while [ $# -gt 0 ]; do
17 +  case "$1" in
18 +    -c) sql="$2"; shift 2 ;;
19 +    *) shift ;;
20 +  esac
21 +done
22 +if [ -z "$sql" ]; then
23 +  cat > "$FAKE/restored.sql"
24 +  grep -q 'BROKEN' "$FAKE/restored.sql" && { echo "ERROR: syntax error" >&2; exit 3; }
25 +  exit 0
26 +fi
27 +echo "psql $sql" >> "$FAKE/calls"
28 +table="${sql##*public.}"
29 +[ -f "$FAKE/rows/$table" ] || { echo "ERROR: relation \"public.$table\" does not exist" >&2; exit 1; }
30 +cat "$FAKE/rows/$table"
31 +EOF
32 +for tool in createdb dropdb pg_restore; do
33 +  cat > "$work/bin/$tool" <<'EOF'
34 +#!/usr/bin/env bash
35 +echo "${0##*/} $*" >> "$FAKE/calls"
36 +echo "$PGOPTIONS" >> "$FAKE/pgoptions"
37 +EOF
38 +done
39 +chmod +x "$work/bin/"*
40 +export PATH="$work/bin:$PATH"
41 +
42 +fail() {
43 +  echo "FAIL: $*" >&2
44 +  exit 1
45 +}
46 +
47 +NOW=1796097600  # 2026-12-01 04:00:00 UTC
48 +dump() { # <file> <hours old> <content>
49 +  printf '%s\n' "$3" | gzip > "$BACKUP_DIR/$1"
50 +  touch -d "@$(( NOW - $2 * 3600 ))" -- "$BACKUP_DIR/$1"
51 +}
52 +check() {
53 +  : > "$FAKE/calls"
54 +  rm -f "$FAKE/restored.sql"
55 +  RESTORE_CHECK_NOW=$NOW bash "$here/restore-check.sh" "$@" > /dev/null 2>&1
56 +}
57 +rows() { echo "$2" > "$FAKE/rows/$1"; }
58 +called() { grep -qxF -- "$1" "$FAKE/calls"; }
59 +
60 +rows customers 120; rows products 40; rows orders 900; rows order_lines 2400
61 +dump appdb-2026-11-29.sql.gz 50 "old dump"
62 +dump appdb-2026-11-30.sql.gz 2 "newest dump"
63 +dump appdbx-2026-12-01.sql.gz 1 "other database"
64 +
65 +check appdb || fail "a good restore was reported as failed"
66 +grep -qx "newest dump" "$FAKE/restored.sql" || fail "not the newest dump of appdb was restored"
67 +called "dropdb --if-exists -- restore_check_appdb" || fail "the scratch database was not dropped"
68 +called "createdb --template=template0 -- restore_check_appdb" || fail "the scratch database was not created"
69 +called "psql SELECT count(*) FROM public.order_lines" || fail "order_lines was not checked"
70 +[ "$(grep -c '^dropdb' "$FAKE/calls")" -eq 2 ] || fail "the scratch database was not dropped before and after"
71 +! grep -qv 'client_min_messages=warning' "$FAKE/pgoptions" || fail "NOTICE messages are not silenced"
72 +
73 +rows orders 0
74 +if check appdb; then fail "an empty orders table was accepted"; fi
75 +called "dropdb --if-exists -- restore_check_appdb" || fail "the scratch database was left behind after a failure"
76 +rows orders 900
77 +
78 +rm "$FAKE/rows/products"
79 +if check appdb; then fail "a missing table was accepted"; fi
80 +rows products 40
81 +
82 +dump appdb-2026-12-01.sql.gz 1 "BROKEN"
83 +if check appdb; then fail "a dump that does not restore was accepted"; fi
84 +rm "$BACKUP_DIR/appdb-2026-12-01.sql.gz"
85 +
86 +printf 'not gzip' > "$BACKUP_DIR/appdb-2026-12-01.sql.gz"
87 +touch -d "@$(( NOW - 3600 ))" -- "$BACKUP_DIR/appdb-2026-12-01.sql.gz"
88 +if check appdb; then fail "a corrupt gzip file was accepted"; fi
89 +rm "$BACKUP_DIR/appdb-2026-12-01.sql.gz"
90 +
91 +touch -d "@$(( NOW - 27 * 3600 ))" -- "$BACKUP_DIR/appdb-2026-11-30.sql.gz"
92 +if check appdb; then fail "a dump older than 26 hours was accepted"; fi
93 +RESTORE_CHECK_MAX_AGE_HOURS=30 check appdb || fail "a dump within a larger age limit was refused"
94 +
95 +rows report_runs 10; rows daily_sales 300
96 +: > "$BACKUP_DIR/reportsdb-2026-11-30.dump"
97 +touch -d "@$(( NOW - 3600 ))" -- "$BACKUP_DIR/reportsdb-2026-11-30.dump"
98 +check reportsdb || fail "a custom format dump was refused"
99 +called "pg_restore --no-owner --exit-on-error --single-transaction -d restore_check_reportsdb -- $BACKUP_DIR/reportsdb-2026-11-30.dump" \
100 +  || fail "the custom format dump was not restored with pg_restore"
101 +
102 +if check otherdb; then fail "a database without a defined check was accepted"; fi
103 +if check 'appdb;drop'; then fail "an invalid database name was accepted"; fi
104 +mkdir "$work/empty"
105 +if BACKUP_DIR="$work/empty" check appdb; then fail "a database without dumps was accepted"; fi
106 +! called "createdb --template=template0 -- restore_check_appdb" || fail "a scratch database was created without a dump"
107 +if check; then fail "a missing argument was accepted"; fi
108 +echo "ok"


## File: 'scripts/backup/backup.cron'

@@ -1,4 +1,6 @@ 
__new hunk__
1  MAILTO=ops@shop.example.com
2  # m h dom mon dow user command
3  0 2 * * * postgres /opt/shop/scripts/backup/pg-backup.sh appdb 21
4  30 2 * * * postgres /opt/shop/scripts/backup/pg-backup.sh reportsdb 7
5 +15 5 * * * postgres /opt/shop/scripts/backup/restore-check.sh appdb > /dev/null
6 +45 5 * * 1 postgres /opt/shop/scripts/backup/restore-check.sh reportsdb > /dev/null
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: scripts/backup/restore-check.sh
lines: 48-50
header: Silent Cleanup Failure
content:
The EXIT trap reports a failed `dropdb` through `log`, which writes to standard output. The cron lines redirect standard output to /dev/null, so when the scratch database cannot be dropped (for example it still has connections from a killed run) the message is discarded and ops is never told that `restore_check_<database>` was left behind consuming disk space. Send this message to standard error so cron mails it.

--- R02 ---
file: scripts/backup/restore-check.sh
lines: 30-31
header: Lock Scope
content:
The lock is taken on the whole backup directory, so only one restore check can run at a time across all databases. The new cron entries schedule the `appdb` check at 05:15 daily and the `reportsdb` check at 05:45 on Mondays, only 30 minutes apart. If the `appdb` restore (a full dump loaded into a scratch database) takes longer than 30 minutes, the Monday `reportsdb` run aborts with "another restore check is running" and cron mails ops a false alarm. Use a per-database lock file (and update the "only one check runs at a time" note in the docs), or space the two jobs further apart.

--- R03 ---
file: scripts/backup/test-restore-check.sh
lines: 93
header: Env Leak
content:
`RESTORE_CHECK_MAX_AGE_HOURS=30 check appdb` and `BACKUP_DIR="$work/empty" check appdb` put the assignment in front of a shell function. In bash such assignments stay in effect after the function returns (unlike for external commands), so every later `check` call runs with the 30 hour age limit and with `BACKUP_DIR` pointing at the empty directory. The assertions happen to still pass today, but the test no longer exercises the defaults it claims to. Run those two calls in a subshell so the override stays local.

--- R04 ---
file: scripts/backup/restore-check.sh
lines: 60
header: Bug
content:
The script uses an invalid psql option -single_transaction when restoring from .sql.gz dumps, causing the restore to fail.

=== END OF REMARKS ===
