# Judge input item-212

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-212.json. Use only this file and the rubric.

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


## File: 'tests/test_prune_backups.py'

@@ -0,0 +1,70 @@
__new hunk__
1 +import os
2 +from datetime import datetime, timezone
3 +
4 +from tools import prune_backups
5 +
6 +NOW = datetime(2026, 12, 5, 3, 0, tzinfo=timezone.utc)
7 +
8 +
9 +def make(root, name, directory=False):
10 +    path = root / name
11 +    if directory:
12 +        path.mkdir()
13 +        (path / "base.tar").write_bytes(b"x")
14 +    else:
15 +        path.write_bytes(b"x")
16 +    return path
17 +
18 +
19 +def test_prunes_old_files_and_directories_and_leaves_the_rest(tmp_path):
20 +    keep_new = make(tmp_path, "orders-20261204T020000Z.sql.gz")
21 +    keep_base = make(tmp_path, "orders-20261203T020000Z.basebackup", directory=True)
22 +    old_file = make(tmp_path, "orders-20240101T020000Z.sql.gz")
23 +    old_dir = make(tmp_path, "orders-20240102T020000Z.basebackup", directory=True)
24 +    other = make(tmp_path, "README.txt")
25 +    args = ["--root", str(tmp_path), "--days", "7", "--weeks", "1", "--months", "1"]
26 +    assert prune_backups.main(args, now=NOW) == 0
27 +    assert keep_new.exists() and keep_base.exists() and other.exists()
28 +    assert not old_file.exists() and not old_dir.exists()
29 +
30 +
31 +def test_dry_run_deletes_nothing(tmp_path):
32 +    old_file = make(tmp_path, "orders-20240101T020000Z.sql.gz")
33 +    make(tmp_path, "orders-20261204T020000Z.sql.gz")
34 +    assert prune_backups.main(["--root", str(tmp_path), "--dry-run"], now=NOW) == 0
35 +    assert old_file.exists()
36 +
37 +
38 +def test_symlinks_and_mismatched_kinds_are_ignored(tmp_path):
39 +    outside = tmp_path / "outside"
40 +    outside.mkdir()
41 +    root = tmp_path / "backups"
42 +    root.mkdir()
43 +    make(root, "orders-20261204T020000Z.sql.gz")
44 +    os.symlink(outside, root / "orders-20240101T020000Z.basebackup")
45 +    make(root, "orders-20240102T020000Z.sql.gz", directory=True)
46 +    assert prune_backups.main(["--root", str(root)], now=NOW) == 0
47 +    assert outside.exists()
48 +    assert (root / "orders-20240101T020000Z.basebackup").is_symlink()
49 +    assert (root / "orders-20240102T020000Z.sql.gz").is_dir()
50 +
51 +
52 +def test_resolve_child_refuses_anything_outside_the_root(tmp_path):
53 +    root = str(tmp_path)
54 +    for name in ["../etc", "a/../../x", "/etc/passwd", "sub/file"]:
55 +        try:
56 +            prune_backups.resolve_child(root, name)
57 +        except prune_backups.PruneError:
58 +            continue
59 +        raise AssertionError(name)
60 +
61 +
62 +def test_a_failed_deletion_sets_the_exit_status(tmp_path, monkeypatch):
63 +    make(tmp_path, "orders-20261204T020000Z.sql.gz")
64 +    make(tmp_path, "orders-20240101T020000Z.sql.gz")
65 +
66 +    def refuse(path):
67 +        raise PermissionError(path)
68 +
69 +    monkeypatch.setattr(prune_backups.os, "unlink", refuse)
70 +    assert prune_backups.main(["--root", str(tmp_path)], now=NOW) == 1


## File: 'tests/test_retention.py'

@@ -0,0 +1,70 @@
__new hunk__
1 +from datetime import datetime, timedelta, timezone
2 +
3 +from tools import retention
4 +
5 +NOW = datetime(2026, 12, 5, 3, 0, tzinfo=timezone.utc)
6 +
7 +
8 +def backup(taken_at, database="orders"):
9 +    stamp = taken_at.strftime("%Y%m%dT%H%M%SZ")
10 +    return retention.Backup(f"{database}-{stamp}.sql.gz", database, taken_at, False)
11 +
12 +
13 +def test_parse_name_reads_utc_timestamps():
14 +    assert retention.parse_name("orders-20261130T021500Z.sql.gz") == (
15 +        "orders", datetime(2026, 11, 30, 2, 15, tzinfo=timezone.utc), False)
16 +    assert retention.parse_name("main_db-20260101T000000Z.basebackup")[2] is True
17 +
18 +
19 +def test_parse_name_ignores_other_files():
20 +    for name in ["orders-20261130T021500Z.sql.gz.tmp", "notes.txt", "orders-20261340T000000Z.sql.gz",
21 +                 "x orders-20261130T021500Z.sql.gz", "Orders-20261130T021500Z.sql.gz"]:
22 +        assert retention.parse_name(name) is None
23 +
24 +
25 +def test_daily_window_keeps_everything_younger_than_the_limit():
26 +    items = [backup(NOW - timedelta(hours=h)) for h in (1, 30, 6 * 24 + 23, 7 * 24 + 1)]
27 +    keep = retention.to_keep(items, retention.Policy(days=7, weeks=1, months=1), NOW)
28 +    assert items[0].name in keep and items[1].name in keep and items[2].name in keep
29 +    assert items[3].name not in keep
30 +
31 +
32 +def test_weekly_and_monthly_keep_the_newest_of_each_period():
33 +    items = [backup(NOW - timedelta(days=d)) for d in range(0, 400)]
34 +    keep = retention.to_keep(items, retention.Policy(days=3, weeks=4, months=6), NOW)
35 +    by_day = {b.taken_at.date().isoformat(): b.name for b in items}
36 +    assert by_day["2026-11-29"] in keep
37 +    assert by_day["2026-11-28"] not in keep
38 +    kept_months = {(b.taken_at.year, b.taken_at.month) for b in items if b.name in keep}
39 +    assert kept_months == {(2026, m) for m in range(7, 13)}
40 +    newest_of_november = max((b for b in items if b.taken_at.month == 11 and b.taken_at.year == 2026),
41 +                             key=lambda b: b.taken_at)
42 +    assert newest_of_november.name in keep
43 +
44 +
45 +def test_the_newest_backup_is_always_kept_and_databases_are_independent():
46 +    old = backup(NOW - timedelta(days=900), "billing")
47 +    items = [old, backup(NOW - timedelta(days=2), "orders")]
48 +    assert retention.to_keep(items, retention.Policy(days=1, weeks=1, months=1), NOW) == {i.name for i in items}
49 +
50 +
51 +def test_dump_files_and_base_backups_are_kept_separately():
52 +    dump = backup(NOW - timedelta(days=1))
53 +    base_taken = NOW - timedelta(days=2)
54 +    base = retention.Backup(f"orders-{base_taken:%Y%m%dT%H%M%SZ}.basebackup", "orders", base_taken, True)
55 +    older_base_taken = NOW - timedelta(days=9)
56 +    older_base = retention.Backup(f"orders-{older_base_taken:%Y%m%dT%H%M%SZ}.basebackup", "orders", older_base_taken,
57 +                                  True)
58 +    keep = retention.to_keep([dump, base, older_base], retention.Policy(days=1, weeks=2, months=1), NOW)
59 +    assert keep == {dump.name, base.name, older_base.name}
60 +
61 +
62 +def test_weeks_window_counts_iso_weeks():
63 +    assert retention.weeks_between(datetime(2026, 11, 30, 0, 0), datetime(2026, 12, 6, 23, 0)) == 0
64 +    assert retention.weeks_between(datetime(2026, 11, 29, 23, 0), datetime(2026, 11, 30, 1, 0)) == 1
65 +    assert retention.weeks_between(datetime(2025, 12, 28), datetime(2026, 1, 5)) == 2
66 +
67 +
68 +def test_months_between_crosses_years():
69 +    assert retention.months_between(datetime(2025, 12, 31), datetime(2026, 1, 1)) == 1
70 +    assert retention.months_between(datetime(2026, 1, 1), datetime(2026, 1, 31)) == 0


## File: 'tools/prune_backups.py'

@@ -0,0 +1,96 @@
__new hunk__
1 +"""Delete backups that the retention policy no longer keeps.
2 +
3 +    python3 -m tools.prune_backups --root /srv/backups --days 7 --weeks 5 --months 12 [--dry-run]
4 +
5 +Only direct children of --root whose names match retention.NAME are considered; anything else is left alone.
6 +Exit status 1 when at least one deletion failed (the others still run).
7 +"""
8 +from __future__ import annotations
9 +
10 +import argparse
11 +import logging
12 +import os
13 +import shutil
14 +import sys
15 +from datetime import datetime, timezone
16 +
17 +from tools import retention
18 +
19 +log = logging.getLogger("prune_backups")
20 +
21 +
22 +class PruneError(Exception):
23 +    pass
24 +
25 +
26 +def positive_int(text: str) -> int:
27 +    value = int(text)
28 +    if value < 1:
29 +        raise argparse.ArgumentTypeError("must be at least 1")
30 +    return value
31 +
32 +
33 +def collect(root: str) -> list[retention.Backup]:
34 +    backups = []
35 +    with os.scandir(root) as entries:
36 +        for entry in entries:
37 +            parsed = retention.parse_name(entry.name)
38 +            if parsed is None or entry.is_symlink():
39 +                continue
40 +            database, taken_at, is_dir = parsed
41 +            if is_dir != entry.is_dir(follow_symlinks=False):
42 +                continue
43 +            backups.append(retention.Backup(entry.name, database, taken_at, is_dir))
44 +    return backups
45 +
46 +
47 +def resolve_child(root: str, name: str) -> str:
48 +    target = os.path.realpath(os.path.join(root, name))
49 +    if os.path.commonpath([root, target]) != root or os.path.dirname(target) != root:
50 +        raise PruneError(f"{name!r} is not directly inside {root}")
51 +    return target
52 +
53 +
54 +def remove(root: str, backup: retention.Backup) -> None:
55 +    target = resolve_child(root, backup.name)
56 +    if backup.is_dir:
57 +        shutil.rmtree(target)
58 +    else:
59 +        os.unlink(target)
60 +
61 +
62 +def main(argv: list[str] | None = None, now: datetime | None = None) -> int:
63 +    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
64 +    parser.add_argument("--root", required=True)
65 +    parser.add_argument("--days", type=positive_int, default=7)
66 +    parser.add_argument("--weeks", type=positive_int, default=5)
67 +    parser.add_argument("--months", type=positive_int, default=12)
68 +    parser.add_argument("--dry-run", action="store_true")
69 +    args = parser.parse_args(argv)
70 +    root = os.path.realpath(args.root)
71 +    if not os.path.isdir(root):
72 +        parser.error(f"{args.root} is not a directory")
73 +    policy = retention.Policy(args.days, args.weeks, args.months)
74 +    backups = collect(root)
75 +    keep = retention.to_keep(backups, policy, now or datetime.now(timezone.utc))
76 +    failures = 0
77 +    for backup in sorted(backups, key=lambda b: b.name):
78 +        if backup.name in keep:
79 +            continue
80 +        if args.dry_run:
81 +            log.info("would delete %s", backup.name)
82 +            continue
83 +        try:
84 +            remove(root, backup)
85 +        except (OSError, PruneError) as error:
86 +            failures += 1
87 +            log.error("could not delete %s: %s", backup.name, error)
88 +        else:
89 +            log.info("deleted %s", backup.name)
90 +    log.info("%d backups, %d kept, %d failed", len(backups), len(keep), failures)
91 +    return 1 if failures else 0
92 +
93 +
94 +if __name__ == "__main__":
95 +    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
96 +    sys.exit(main())


## File: 'tools/retention.py'

@@ -0,0 +1,75 @@
__new hunk__
1 +"""Grandfather-father-son retention for timestamped backups such as orders-20261130T021500Z.sql.gz."""
2 +from __future__ import annotations
3 +
4 +import re
5 +from dataclasses import dataclass
6 +from datetime import datetime, timedelta, timezone
7 +
8 +NAME = re.compile(r"(?P<db>[a-z][a-z0-9_]*)-(?P<stamp>[0-9]{8}T[0-9]{6}Z)(?P<kind>\.sql\.gz|\.basebackup)")
9 +
10 +
11 +@dataclass(frozen=True)
12 +class Backup:
13 +    name: str
14 +    database: str
15 +    taken_at: datetime
16 +    is_dir: bool
17 +
18 +
19 +@dataclass(frozen=True)
20 +class Policy:
21 +    days: int
22 +    weeks: int
23 +    months: int
24 +
25 +
26 +def parse_name(name: str) -> tuple[str, datetime, bool] | None:
27 +    """Database, time taken (UTC) and whether the backup is a directory, or None for any other name."""
28 +    match = NAME.fullmatch(name)
29 +    if match is None:
30 +        return None
31 +    try:
32 +        taken_at = datetime.strptime(match["stamp"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
33 +    except ValueError:
34 +        return None
35 +    return match["db"], taken_at, match["kind"] == ".basebackup"
36 +
37 +
38 +def months_between(earlier: datetime, later: datetime) -> int:
39 +    return (later.year - earlier.year) * 12 + later.month - earlier.month
40 +
41 +
42 +def weeks_between(earlier: datetime, later: datetime) -> int:
43 +    """Number of ISO week boundaries (Mondays) between the two instants: 0 within the same ISO week."""
44 +    first = earlier.date() - timedelta(days=earlier.weekday())
45 +    last = later.date() - timedelta(days=later.weekday())
46 +    return (last - first).days // 7
47 +
48 +
49 +def to_keep(backups: list[Backup], policy: Policy, now: datetime) -> set[str]:
50 +    """Names to keep, for each database and kind (dump file or base backup directory) separately: the newest
51 +    backup, everything younger than policy.days days, the newest backup of each of the last policy.weeks ISO
52 +    weeks (the current one included) and of each of the last policy.months calendar months (the current one
53 +    included)."""
54 +    series: dict[tuple[str, bool], list[Backup]] = {}
55 +    for backup in backups:
56 +        series.setdefault((backup.database, backup.is_dir), []).append(backup)
57 +    keep: set[str] = set()
58 +    for items in series.values():
59 +        items = sorted(items, key=lambda b: b.taken_at, reverse=True)
60 +        keep.add(items[0].name)
61 +        weeks_seen: set[tuple[int, int]] = set()
62 +        months_seen: set[tuple[int, int]] = set()
63 +        for backup in items:
64 +            age_days = (now - backup.taken_at) // timedelta(days=1)
65 +            if age_days < policy.days:
66 +                keep.add(backup.name)
67 +            year, week, _ = backup.taken_at.isocalendar()
68 +            if weeks_between(backup.taken_at, now) < policy.weeks and (year, week) not in weeks_seen:
69 +                weeks_seen.add((year, week))
70 +                keep.add(backup.name)
71 +            month = (backup.taken_at.year, backup.taken_at.month)
72 +            if months_between(backup.taken_at, now) < policy.months and month not in months_seen:
73 +                months_seen.add(month)
74 +                keep.add(backup.name)
75 +    return keep


## File: 'deploy/cron/prune-backups'

@@ -0,0 +1,4 @@
__new hunk__
1 +# Prune database backups every night after the 02:15 backup run.
2 +SHELL=/bin/sh
3 +PATH=/usr/local/bin:/usr/bin:/bin
4 +45 4 * * * backup cd /opt/ops && python3 -m tools.prune_backups --root /srv/backups --days 7 --weeks 5 --months 12 2>&1 | logger -t prune-backups
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: tools/prune_backups.py
lines: 36-43
header: Unhandled Scan Errors
content:
`collect()` has no error handling, and `main()` only wraps `remove()` in try/except. If the backup root is not readable by the invoking user (`os.path.isdir()` succeeds but `os.scandir()` raises `PermissionError`), or if an entry disappears between listing and `entry.is_dir()` (a concurrent backup or a second prune run), the whole run aborts with a traceback and nothing is pruned. That contradicts the module's documented behaviour that individual failures are counted and "the others still run". Skipping the offending entry instead keeps the nightly job working.

--- R02 ---
file: deploy/cron/prune-backups
lines: 4
header: Exit Status Masked
content:
`prune_backups` deliberately returns 1 when at least one deletion failed so that monitoring can detect it, but the cron command pipes the run into `logger`, so the shell status seen by cron is `logger`'s (always 0). A nightly run that fails to delete anything (e.g. permissions on `/srv/backups`) will look successful to cron/MAILTO and to any wrapper checking the exit code. Note that `PIPESTATUS` is not available under the declared `SHELL=/bin/sh`, so preserving the status needs a different invocation (e.g. redirect to a log file, or have the tool log to syslog itself).

=== END OF REMARKS ===
