# Judge input item-443

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-443.json. Use only this file and the rubric.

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


## File: 'reports/api.py'

@@ -7,8 +7,12 @@ 
__new hunk__
7  router = APIRouter(prefix="/reports")
8  
9  
10  @router.get("/daily-sales")
11  def daily_sales(start: date, end: date) -> dict:
12      if end <= start or (end - start).days > 366:
13          raise HTTPException(status_code=400, detail="end must be after start and at most 366 days later")
14 +    refreshed_at = queries.daily_sales_refreshed_at()
15 +    return {
16 +        "rows": queries.daily_sales(start, end),
17 +        "refreshed_at": refreshed_at.isoformat() if refreshed_at else None,
18 +    }
__old hunk__
 router = APIRouter(prefix="/reports")
 
 
 @router.get("/daily-sales")
 def daily_sales(start: date, end: date) -> dict:
     if end <= start or (end - start).days > 366:
         raise HTTPException(status_code=400, detail="end must be after start and at most 366 days later")
-    return {"rows": queries.daily_sales(start, end)}


## File: 'reports/queries.py'

@@ -1,10 +1,10 @@ 
__new hunk__
1  """Read-only queries behind the sales dashboard.
2  
3  REPORTS_DATABASE_URL connects as reports_reader, a role with SELECT rights only.
4  """
5  import os
6 +from datetime import date, datetime
7  
8  import psycopg
9  
10  
__old hunk__
 """Read-only queries behind the sales dashboard.
 
 REPORTS_DATABASE_URL connects as reports_reader, a role with SELECT rights only.
 """
 import os
-from datetime import date
 
 import psycopg
 
 

@@ -11,23 +11,17 @@ 
__new hunk__
11  def _connect():
12      return psycopg.connect(os.environ["REPORTS_DATABASE_URL"])
13  
14  
15  def daily_sales(start: date, end: date) -> list[dict]:
16 +    """Paid orders per store and UTC day, start inclusive, end exclusive, read from the daily_sales view."""
17      with _connect() as conn:
18          rows = conn.execute(
19              """
20 +            SELECT day, store_id, orders, revenue_cents
21 +              FROM daily_sales
22 +             WHERE day >= %s AND day < %s
23 +             ORDER BY day, store_id
24              """,
25              (start, end),
26          ).fetchall()
27      return [
__old hunk__
 def _connect():
     return psycopg.connect(os.environ["REPORTS_DATABASE_URL"])
 
 
 def daily_sales(start: date, end: date) -> list[dict]:
-    """Paid orders per store and UTC day, start inclusive, end exclusive."""
     with _connect() as conn:
         rows = conn.execute(
             """
-            SELECT (o.placed_at AT TIME ZONE 'UTC')::date AS day,
-                   o.store_id,
-                   count(*) AS orders,
-                   sum(o.total_cents) AS revenue_cents
-              FROM orders o
-             WHERE o.status = 'paid'
-               AND o.placed_at >= %s::date AT TIME ZONE 'UTC'
-               AND o.placed_at < %s::date AT TIME ZONE 'UTC'
-             GROUP BY 1, 2
-             ORDER BY 1, 2
             """,
             (start, end),
         ).fetchall()
     return [

@@ -34,3 +28,12 @@ def daily_sales(start: date, end: date) -> list[dict]:
__new hunk__
28          {"day": day, "store_id": store_id, "orders": orders, "revenue_cents": revenue_cents}
29          for day, store_id, orders, revenue_cents in rows
30      ]
31 +
32 +
33 +def daily_sales_refreshed_at() -> datetime | None:
34 +    """When the data in daily_sales was taken; None before the first refresh."""
35 +    with _connect() as conn:
36 +        row = conn.execute(
37 +            "SELECT refreshed_at FROM report_refreshes WHERE view_name = 'daily_sales'"
38 +        ).fetchone()
39 +    return row[0] if row else None


## File: 'reports/refresh.py'

@@ -0,0 +1,50 @@
__new hunk__
1 +"""Refresh the daily_sales materialized view; run from cron every 15 minutes (deploy/cron/reports).
2 +
3 +REPORTS_REFRESH_DATABASE_URL connects as the role that runs the migrations: it created, and so owns, daily_sales
4 +(REFRESH needs the owner) and report_refreshes. The dashboard keeps its read-only reports_reader connection.
5 +While a refresh runs the dashboard reads the previous rows; a run that finds another one still going is skipped.
6 +"""
7 +import logging
8 +import os
9 +import sys
10 +
11 +import psycopg
12 +
13 +log = logging.getLogger("reports.refresh")
14 +
15 +VIEW = "daily_sales"
16 +REFRESH_LOCK_KEY = 72_310_001
17 +
18 +RECORD_REFRESH = """
19 +INSERT INTO report_refreshes (view_name, refreshed_at) VALUES (%s, %s)
20 +ON CONFLICT (view_name) DO UPDATE SET refreshed_at = EXCLUDED.refreshed_at
21 +"""
22 +
23 +
24 +def refresh(conn) -> bool:
25 +    """Refresh the view unless another refresh holds the lock; return whether this call refreshed it."""
26 +    if not conn.execute("SELECT pg_try_advisory_lock(%s)", (REFRESH_LOCK_KEY,)).fetchone()[0]:
27 +        log.info("another refresh of %s is running, skipping this one", VIEW)
28 +        return False
29 +    try:
30 +        started_at = conn.execute("SELECT clock_timestamp()").fetchone()[0]
31 +        conn.execute("REFRESH MATERIALIZED VIEW CONCURRENTLY daily_sales")
32 +        conn.execute(RECORD_REFRESH, (VIEW, started_at))
33 +    except Exception:
34 +        log.exception("refresh of %s failed", VIEW)
35 +        raise
36 +    finally:
37 +        conn.execute("SELECT pg_advisory_unlock(%s)", (REFRESH_LOCK_KEY,))
38 +    log.info("refreshed %s (data as of %s)", VIEW, started_at.isoformat())
39 +    return True
40 +
41 +
42 +def main() -> int:
43 +    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
44 +    with psycopg.connect(os.environ["REPORTS_REFRESH_DATABASE_URL"], autocommit=True) as conn:
45 +        refresh(conn)
46 +    return 0
47 +
48 +
49 +if __name__ == "__main__":
50 +    sys.exit(main())


## File: 'tests/test_refresh.py'

@@ -0,0 +1,58 @@
__new hunk__
1 +from datetime import datetime, timezone
2 +
3 +import pytest
4 +
5 +from reports import refresh
6 +
7 +STARTED = datetime(2026, 12, 5, 9, 15, tzinfo=timezone.utc)
8 +
9 +
10 +class Result:
11 +    def __init__(self, value=None):
12 +        self.value = value
13 +
14 +    def fetchone(self):
15 +        return (self.value,)
16 +
17 +
18 +class FakeConn:
19 +    def __init__(self, lock_free=True, fail_on=None):
20 +        self.lock_free = lock_free
21 +        self.fail_on = fail_on
22 +        self.statements = []
23 +
24 +    def execute(self, sql, params=()):
25 +        self.statements.append((sql.strip(), params))
26 +        if self.fail_on and sql.startswith(self.fail_on):
27 +            raise RuntimeError("boom")
28 +        if sql.startswith("SELECT pg_try_advisory_lock"):
29 +            return Result(self.lock_free)
30 +        if sql.startswith("SELECT clock_timestamp()"):
31 +            return Result(STARTED)
32 +        return Result()
33 +
34 +    def sql(self):
35 +        return [statement for statement, _ in self.statements]
36 +
37 +
38 +def test_refresh_records_the_time_the_refresh_started_and_unlocks():
39 +    conn = FakeConn()
40 +    assert refresh.refresh(conn) is True
41 +    sql = conn.sql()
42 +    assert sql[2] == "REFRESH MATERIALIZED VIEW CONCURRENTLY daily_sales"
43 +    assert conn.statements[3][1] == ("daily_sales", STARTED)
44 +    assert sql[-1] == "SELECT pg_advisory_unlock(%s)"
45 +
46 +
47 +def test_refresh_is_skipped_when_another_one_holds_the_lock():
48 +    conn = FakeConn(lock_free=False)
49 +    assert refresh.refresh(conn) is False
50 +    assert conn.sql() == ["SELECT pg_try_advisory_lock(%s)"]
51 +
52 +
53 +def test_a_failed_refresh_still_releases_the_lock_and_is_raised():
54 +    conn = FakeConn(fail_on="REFRESH")
55 +    with pytest.raises(RuntimeError):
56 +        refresh.refresh(conn)
57 +    assert conn.sql()[-1] == "SELECT pg_advisory_unlock(%s)"
58 +    assert not any("report_refreshes" in statement for statement in conn.sql())


## File: 'migrations/0058_daily_sales_view.sql'

@@ -0,0 +1,17 @@
__new hunk__
1 +CREATE MATERIALIZED VIEW IF NOT EXISTS daily_sales AS
2 +SELECT (o.placed_at AT TIME ZONE 'UTC')::date AS day,
3 +       o.store_id,
4 +       count(*) AS orders,
5 +       sum(o.total_cents) AS revenue_cents
6 +  FROM orders o
7 + WHERE o.status = 'paid'
8 + GROUP BY 1, 2;
9 +
10 +CREATE UNIQUE INDEX IF NOT EXISTS daily_sales_day_store_uidx ON daily_sales (day, store_id);
11 +
12 +CREATE TABLE IF NOT EXISTS report_refreshes (
13 +  view_name text PRIMARY KEY,
14 +  refreshed_at timestamptz NOT NULL
15 +);
16 +
17 +GRANT SELECT ON daily_sales, report_refreshes TO reports_reader;


## File: 'deploy/cron/reports'

@@ -0,0 +1,7 @@
__new hunk__
1 +# Refresh of the daily_sales view (reports/refresh.py), every 15 minutes.
2 +# /etc/reports/refresh.env (owner reports, mode 600) holds one line:
3 +#   REPORTS_REFRESH_DATABASE_URL=postgresql://<migration role>@<primary host>/<database>
4 +# The code is deployed in /opt/reports/app (the package reports/ sits there) with its venv in /opt/reports/venv.
5 +# Output goes to syslog with the tag reports-refresh.
6 +# m h dom mon dow user command
7 +*/15 * * * * reports cd /opt/reports/app && set -a && . /etc/reports/refresh.env && /opt/reports/venv/bin/python -m reports.refresh 2>&1 | /usr/bin/logger -t reports-refresh
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: migrations/0058_daily_sales_view.sql
lines: 1-8
header: Unbounded Refresh Cost
content:
The materialized view aggregates the entire `orders` table with no time bound, and `reports/refresh.py` recomputes it fully every 15 minutes with `REFRESH ... CONCURRENTLY` (full scan, aggregation, plus a diff against the existing rows). The cost grows linearly with order history, so as the table grows the refresh will eventually approach or exceed the 15-minute cadence; the skip-on-lock logic then keeps the dashboard permanently stale while the database stays under continuous load. The API only ever asks for ranges of at most 366 days, so limiting the view to a bounded window (or refreshing less often) would keep the work predictable.

--- R02 ---
file: reports/api.py
lines: 14-18
header: Extra Connection Per Request
content:
The handler now calls `queries.daily_sales_refreshed_at()` and `queries.daily_sales()`, and each of those opens its own psycopg connection via `_connect()`. Every dashboard request therefore pays for two connect/auth round trips instead of one, and concurrent dashboard traffic doubles the connection pressure on the reports database (risking `max_connections` exhaustion or pool saturation under load). Fetching both values over a single connection would remove the added latency.

--- R03 ---
file: reports/refresh.py
lines: 36-37
header: Masked Failure
content:
The `finally` block runs `pg_advisory_unlock` unguarded. If that statement itself fails (connection dropped during a long refresh, or a transaction in aborted state), it raises and replaces the original exception from the `REFRESH`, so the log shows the unlock error instead of the real cause. This is especially likely if `refresh()` is ever called on a plain psycopg connection (autocommit defaults to False): `REFRESH MATERIALIZED VIEW CONCURRENTLY` then fails with "cannot run inside a transaction block" and the unlock fails with "current transaction is aborted", hiding the first error.

--- R04 ---
file: deploy/cron/reports
lines: 7
header: Silent Failures
content:
The pipeline `python -m reports.refresh 2>&1 | logger` makes the cron job's exit status that of `logger`, which is always 0. A failing refresh (missing unique index, database down, bad env file contents) therefore reports success to cron and any exit-code based monitoring, and is only discoverable by grepping syslog. Preserving the Python exit status (e.g. running the chain under `bash -c` with `set -o pipefail`) would make failures visible.

=== END OF REMARKS ===
