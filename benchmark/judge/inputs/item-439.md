# Judge input item-439

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-439.json. Use only this file and the rubric.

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


## File: 'reports/cache.py'

@@ -0,0 +1,77 @@
__new hunk__
1 +"""Small on-disk cache for finished reports, so the same report is not rebuilt within the hour."""
2 +import hashlib
3 +import json
4 +import logging
5 +import os
6 +import shutil
7 +import tempfile
8 +import time
9 +from pathlib import Path
10 +
11 +log = logging.getLogger(__name__)
12 +
13 +CACHE_DIR = Path("/var/cache/ledger-reports")
14 +TTL_SECONDS = 3600
15 +STAGING_PREFIX = ".staging-"
16 +
17 +
18 +def cache_key(customer_id: int, start: str, end: str) -> str:
19 +    raw = json.dumps([customer_id, start, end], separators=(",", ":"))
20 +    return hashlib.md5(raw.encode("utf-8"), usedforsecurity=False).hexdigest()
21 +
22 +
23 +def lookup(key: str, now: float | None = None) -> Path | None:
24 +    path = CACHE_DIR / f"{key}.csv.gz"
25 +    try:
26 +        modified = path.stat().st_mtime
27 +    except FileNotFoundError:
28 +        return None
29 +    current = time.time() if now is None else now
30 +    return path if current - modified < TTL_SECONDS else None
31 +
32 +
33 +def staging_dir() -> Path:
34 +    CACHE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
35 +    CACHE_DIR.chmod(0o700)
36 +    return Path(tempfile.mkdtemp(prefix=STAGING_PREFIX, dir=CACHE_DIR))
37 +
38 +
39 +def publish(staged: Path, key: str) -> Path:
40 +    target = CACHE_DIR / f"{key}.csv.gz"
41 +    os.chmod(staged, 0o600)
42 +    os.replace(staged, target)
43 +    return target
44 +
45 +
46 +def sweep_stale(max_age_seconds: float = 86400.0, now: float | None = None) -> int:
47 +    """Remove staging directories of crashed exports and reports past their TTL; return how many were removed."""
48 +    current = time.time() if now is None else now
49 +    removed = 0
50 +    for entry in CACHE_DIR.glob(f"{STAGING_PREFIX}*"):
51 +        try:
52 +            if current - entry.stat().st_mtime >= max_age_seconds:
53 +                shutil.rmtree(entry)
54 +                removed += 1
55 +        except FileNotFoundError:
56 +            continue
57 +    for entry in CACHE_DIR.glob("*.csv.gz"):
58 +        try:
59 +            if current - entry.stat().st_mtime >= TTL_SECONDS:
60 +                entry.unlink()
61 +                removed += 1
62 +        except FileNotFoundError:
63 +            continue
64 +    if removed:
65 +        log.info("swept %d stale entries from the report cache", removed)
66 +    return removed
67 +
68 +
69 +def main() -> int:
70 +    """Nightly maintenance of the report cache: python -m reports.cache"""
71 +    logging.basicConfig(level=logging.INFO)
72 +    sweep_stale()
73 +    return 0
74 +
75 +
76 +if __name__ == "__main__":
77 +    raise SystemExit(main())


## File: 'reports/export.py'

@@ -1,13 +1,26 @@ 
__new hunk__
1 +"""Invoice report export: a plain CSV, and a gzip-compressed report with a display column cached for an hour."""
2 +import contextlib
3  import csv
4  import logging
5 +import shlex
6 +import shutil
7 +import subprocess
8  from pathlib import Path
9  
10  from ledger import db
11 +from reports import cache
12  
13  log = logging.getLogger(__name__)
14  
15 +REPORT_HEADER = ["invoice_id", "issued_on", "amount_cents", "amount", "currency"]
16 +
17 +
18 +def format_amount(cents: int) -> str:
19 +    """Render integer cents for people: 123456 -> '1,234.56', -5 -> '-0.05'."""
20 +    sign = "-" if cents < 0 else ""
21 +    return f"{sign}{abs(cents) / 100:,.2f}"
22 +
23  
24  def export_invoices(customer_id: int, start: str, end: str, target: Path) -> int:
25      rows = db.fetch_invoices(customer_id, start, end)
26      with open(target, "w", newline="", encoding="utf-8") as handle:
__old hunk__
-"""Invoice report export."""
 import csv
 import logging
 from pathlib import Path
 
 from ledger import db
 
 log = logging.getLogger(__name__)
 
 
 def export_invoices(customer_id: int, start: str, end: str, target: Path) -> int:
     rows = db.fetch_invoices(customer_id, start, end)
     with open(target, "w", newline="", encoding="utf-8") as handle:

@@ -14,6 +27,45 @@ def export_invoices(customer_id: int, start: str, end: str, target: Path) -> int
__new hunk__
27          writer = csv.writer(handle)
28          writer.writerow(["invoice_id", "issued_on", "amount_cents", "currency"])
29          for row in rows:
30              writer.writerow([row["id"], row["issued_on"], row["amount_cents"], row["currency"]])
31      log.info("exported %d invoices for customer %s", len(rows), customer_id)
32      return len(rows)
33 +
34 +
35 +def write_report_csv(target: Path, customer_id: int, start: str, end: str) -> tuple[int, int]:
36 +    """Write the invoices of one customer to target and return (row count, total in cents)."""
37 +    rows = db.fetch_invoices(customer_id, start, end)
38 +    total_cents = 0
39 +    with open(target, "w", newline="", encoding="utf-8") as handle:
40 +        writer = csv.writer(handle)
41 +        writer.writerow(REPORT_HEADER)
42 +        for row in rows:
43 +            total_cents += row["amount_cents"]
44 +            writer.writerow([row["id"], row["issued_on"], row["amount_cents"],
45 +                             format_amount(row["amount_cents"]), row["currency"]])
46 +    return len(rows), total_cents
47 +
48 +
49 +def compress(source: Path, target: Path) -> None:
50 +    command = f"gzip -9 -c {shlex.quote(str(source))} > {shlex.quote(str(target))}"
51 +    subprocess.run(command, shell=True, check=True, timeout=120)
52 +
53 +
54 +def build_report(customer_id: int, start: str, end: str) -> Path:
55 +    key = cache.cache_key(customer_id, start, end)
56 +    cached = cache.lookup(key)
57 +    if cached is not None:
58 +        log.info("report for customer %s served from the cache", customer_id)
59 +        return cached
60 +    staging = cache.staging_dir()
61 +    try:
62 +        csv_path = staging / "invoices.csv"
63 +        count, total_cents = write_report_csv(csv_path, customer_id, start, end)
64 +        gz_path = staging / "invoices.csv.gz"
65 +        compress(csv_path, gz_path)
66 +        published = cache.publish(gz_path, key)
67 +    finally:
68 +        with contextlib.suppress(OSError):
69 +            shutil.rmtree(staging)
70 +    log.info("built a report of %d invoices (%d cents) for customer %s", count, total_cents, customer_id)
71 +    return published


## File: 'tests/test_export.py'

@@ -0,0 +1,142 @@
__new hunk__
1 +import gzip
2 +import os
3 +import shutil
4 +import stat
5 +import time
6 +
7 +import pytest
8 +
9 +from reports import cache, export
10 +from reports.export import format_amount
11 +
12 +ROWS = [
13 +    {"id": 1, "issued_on": "2026-11-02", "amount_cents": 123456, "currency": "EUR"},
14 +    {"id": 2, "issued_on": "2026-11-09", "amount_cents": 99, "currency": "EUR"},
15 +]
16 +PERIOD = (7, "2026-11-01", "2026-11-30")
17 +
18 +
19 +@pytest.fixture(autouse=True)
20 +def cache_dir(tmp_path, monkeypatch):
21 +    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "cache")
22 +    return tmp_path / "cache"
23 +
24 +
25 +@pytest.fixture
26 +def fetch(monkeypatch):
27 +    calls = []
28 +
29 +    def fake(customer_id, start, end):
30 +        calls.append((customer_id, start, end))
31 +        return ROWS
32 +
33 +    monkeypatch.setattr(export.db, "fetch_invoices", fake)
34 +    return calls
35 +
36 +
37 +def read_lines(path):
38 +    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
39 +        return handle.read().splitlines()
40 +
41 +
42 +def test_build_report_writes_a_compressed_csv(fetch, cache_dir):
43 +    path = export.build_report(*PERIOD)
44 +    assert path.parent == cache_dir
45 +    assert read_lines(path) == [
46 +        "invoice_id,issued_on,amount_cents,amount,currency",
47 +        '1,2026-11-02,123456,"1,234.56",EUR',
48 +        "2,2026-11-09,99,0.99,EUR",
49 +    ]
50 +
51 +
52 +def test_cached_reports_and_their_folder_are_private(fetch, cache_dir):
53 +    path = export.build_report(*PERIOD)
54 +    assert stat.S_IMODE(path.stat().st_mode) == 0o600
55 +    assert stat.S_IMODE(cache_dir.stat().st_mode) == 0o700
56 +
57 +
58 +def test_second_call_is_served_from_the_cache(fetch):
59 +    first = export.build_report(*PERIOD)
60 +    second = export.build_report(*PERIOD)
61 +    assert first == second
62 +    assert len(fetch) == 1
63 +
64 +
65 +def test_an_expired_report_is_rebuilt(fetch):
66 +    first = export.build_report(*PERIOD)
67 +    old = time.time() - cache.TTL_SECONDS - 5
68 +    os.utime(first, (old, old))
69 +    export.build_report(*PERIOD)
70 +    assert len(fetch) == 2
71 +
72 +
73 +def test_staging_directory_is_removed_after_a_report(fetch, cache_dir):
74 +    export.build_report(*PERIOD)
75 +    assert [p for p in cache_dir.iterdir() if p.name.startswith(cache.STAGING_PREFIX)] == []
76 +
77 +
78 +def test_staging_directory_is_removed_when_the_report_fails(monkeypatch, cache_dir):
79 +    def broken(customer_id, start, end):
80 +        raise RuntimeError("database down")
81 +
82 +    monkeypatch.setattr(export.db, "fetch_invoices", broken)
83 +    with pytest.raises(RuntimeError):
84 +        export.build_report(*PERIOD)
85 +    assert list(cache_dir.iterdir()) == []
86 +
87 +
88 +def test_compress_handles_spaces_in_paths(tmp_path):
89 +    source = tmp_path / "a report.csv"
90 +    source.write_text("x\n", encoding="utf-8")
91 +    target = tmp_path / "a report.csv.gz"
92 +    export.compress(source, target)
93 +    with gzip.open(target, "rt", encoding="utf-8") as handle:
94 +        assert handle.read() == "x\n"
95 +
96 +
97 +def test_cache_key_depends_on_every_parameter():
98 +    keys = {
99 +        cache.cache_key(7, "2026-11-01", "2026-11-30"),
100 +        cache.cache_key(8, "2026-11-01", "2026-11-30"),
101 +        cache.cache_key(7, "2026-11-02", "2026-11-30"),
102 +        cache.cache_key(7, "2026-11-01", "2026-12-01"),
103 +    }
104 +    assert len(keys) == 4
105 +
106 +
107 +def test_sweep_removes_old_staging_directories_and_expired_reports(cache_dir):
108 +    cache_dir.mkdir()
109 +    now = time.time()
110 +    old = now - 2 * 86400
111 +    expired = now - cache.TTL_SECONDS - 10
112 +    (cache_dir / ".staging-old").mkdir()
113 +    (cache_dir / ".staging-new").mkdir()
114 +    (cache_dir / "aaa.csv.gz").write_bytes(b"x")
115 +    (cache_dir / "bbb.csv.gz").write_bytes(b"x")
116 +    os.utime(cache_dir / ".staging-old", (old, old))
117 +    os.utime(cache_dir / "aaa.csv.gz", (expired, expired))
118 +    assert cache.sweep_stale(now=now) == 2
119 +    assert sorted(p.name for p in cache_dir.iterdir()) == [".staging-new", "bbb.csv.gz"]
120 +
121 +
122 +def test_sweep_tolerates_entries_that_disappear_while_it_runs(cache_dir, monkeypatch):
123 +    cache_dir.mkdir()
124 +    now = time.time()
125 +    old = now - 2 * 86400
126 +    (cache_dir / ".staging-old").mkdir()
127 +    os.utime(cache_dir / ".staging-old", (old, old))
128 +    real_rmtree = shutil.rmtree
129 +
130 +    def vanishing(path):
131 +        real_rmtree(path)
132 +        raise FileNotFoundError(path)
133 +
134 +    monkeypatch.setattr(cache.shutil, "rmtree", vanishing)
135 +    assert cache.sweep_stale(now=now) == 0
136 +    assert list(cache_dir.iterdir()) == []
137 +
138 +
139 +@pytest.mark.parametrize("cents, text", [(123456, "1,234.56"), (99, "0.99"), (0, "0.00"), (-5, "-0.05"),
140 +                                          (100000000, "1,000,000.00")])
141 +def test_format_amount(cents, text):
142 +    assert format_amount(cents) == text


## File: 'docs/reports.md'

@@ -0,0 +1,17 @@
__new hunk__
1 +# Invoice reports
2 +
3 +`reports.export.build_report(customer_id, start, end)` builds the invoice report of one customer as a gzip-compressed
4 +CSV and returns the path of the file. Amounts are stored as integer cents (`amount_cents`); the `amount` column is only
5 +a readable rendering of the same value.
6 +
7 +Finished reports live in `/var/cache/ledger-reports` for one hour. The folder is private to the service (mode 0700) and
8 +every report in it is mode 0600, because the reports hold invoice data. A request for the same customer and period within that
9 +time returns the existing file. A report is built in a `.staging-*` folder inside the cache folder and moved into place
10 +with a single rename, so readers never see a half-written file.
11 +
12 +`python -m reports.cache` removes staging folders older than a day and reports past their lifetime. It skips entries that
13 +disappear while it runs and exits with an error when another problem stops it from removing one.
14 +
15 +Deployment: `deploy/tmpfiles.d/ledger-reports.conf` creates the cache folder for the `ledger` service user (install it
16 +in `/etc/tmpfiles.d/` and run `systemd-tmpfiles --create`), and `deploy/cron.d/ledger-reports` runs the sweep every
17 +night at 03:17 from the application folder `/srv/ledger/app` with the service virtualenv `/srv/ledger/venv`.


## File: 'deploy/cron.d/ledger-reports'

@@ -0,0 +1,3 @@
__new hunk__
1 +# Nightly sweep of the invoice report cache (docs/reports.md).
2 +SHELL=/bin/sh
3 +17 3 * * * ledger cd /srv/ledger/app && /srv/ledger/venv/bin/python -m reports.cache


## File: 'deploy/tmpfiles.d/ledger-reports.conf'

@@ -0,0 +1,2 @@
__new hunk__
1 +# Report cache of the ledger service, private to the service user.
2 +d /var/cache/ledger-reports 0700 ledger ledger -
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: reports/cache.py
lines: 25-28
header: Narrow Exception
content:
`lookup` only handles `FileNotFoundError`. Any other `OSError` from `stat()` — typically `PermissionError` when `/var/cache/ledger-reports` exists but is not accessible to the service user (e.g. it was created by root before the tmpfiles config was applied) — propagates out of `build_report`, so a report that could simply be rebuilt fails the whole request instead. Catching `OSError` keeps the cache a best-effort optimisation.

--- R02 ---
file: reports/export.py
lines: 49-51
header: Shell Invocation
content:
`compress` builds a command string and runs it through `/bin/sh` with `shell=True`. The paths are wrapped in `shlex.quote`, so injection is not possible with the current inputs, but the shell adds no value here and makes the function fragile: it depends on a shell being present and on `gzip` resolving via the shell's PATH (relevant for the cron-driven sweep environment), and any future edit that interpolates an unquoted value into this string becomes a command injection. Passing an argv list removes the shell entirely.

--- R03 ---
file: reports/cache.py
lines: 49-62
header: Possible Bug
content:
The sweep_stale function attempts to remove entries using shutil.rmtree for staging paths and unlink for report files without verifying the entry type. If a file matches the staging pattern, shutil.rmtree will fail with NotADirectoryError. If a directory matches the report pattern, unlink will fail with IsADirectoryError. This can cause the sweep to crash or leave stale entries.

--- R04 ---
file: reports/cache.py
lines: 34-35
header: Unconditional Chmod
content:
`staging_dir()` chmods the shared cache directory on every cache miss. If the directory already exists but is owned by another user (created by root during an earlier deploy, or by an operator), `chmod` raises `PermissionError`, which propagates out of `build_report` and makes every report build fail with an opaque error even though the directory may already be private. Tightening the mode only when the directory is created here (or reporting the condition explicitly) avoids turning a permissions mismatch into a hard failure of the export path.

=== END OF REMARKS ===
