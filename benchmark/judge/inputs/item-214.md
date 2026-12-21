# Judge input item-214

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-214.json. Use only this file and the rubric.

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


## File: 'app/customers/repository.py'

@@ -1,15 +1,16 @@ 
__new hunk__
1  """Customer persistence."""
2  
3  INSERT_CUSTOMER = """
4 +INSERT INTO customers (tenant_id, name, email, email_normalized)
5 +VALUES (%(tenant)s, %(name)s, %(email)s, normalize_email(%(email)s))
6  RETURNING id
7  """
8  
9  UPDATE_EMAIL = """
10  UPDATE customers
11 +   SET email = %(email)s,
12 +       email_normalized = normalize_email(%(email)s)
13   WHERE id = %(id)s AND tenant_id = %(tenant)s
14  """
15  
16  
__old hunk__
 """Customer persistence."""
 
 INSERT_CUSTOMER = """
-INSERT INTO customers (tenant_id, name, email)
-VALUES (%(tenant)s, %(name)s, %(email)s)
 RETURNING id
 """
 
 UPDATE_EMAIL = """
 UPDATE customers
-   SET email = %(email)s
  WHERE id = %(id)s AND tenant_id = %(tenant)s
 """
 
 


## File: 'scripts/backfill_email_normalized.py'

@@ -0,0 +1,57 @@
__new hunk__
1 +"""Fill customers.email_normalized for rows written before migration 0058, in small batches.
2 +
3 +    DATABASE_URL=... python scripts/backfill_email_normalized.py [--batch-size 1000] [--pause 0.2]
4 +"""
5 +import argparse
6 +import logging
7 +import os
8 +import time
9 +
10 +import psycopg
11 +
12 +log = logging.getLogger("backfill_email_normalized")
13 +
14 +BATCH_SQL = """
15 +UPDATE customers
16 +   SET email_normalized = normalize_email(email)
17 + WHERE id IN (
18 +       SELECT id
19 +         FROM customers
20 +        WHERE email IS NOT NULL
21 +        ORDER BY id
22 +        LIMIT %s
23 + )
24 +"""
25 +
26 +
27 +def run_backfill(conn, batch_size: int, pause: float) -> int:
28 +    """Update batches until a batch comes back short; return the number of rows updated."""
29 +    total = 0
30 +    while True:
31 +        with conn.transaction():
32 +            updated = conn.execute(BATCH_SQL, (batch_size,)).rowcount
33 +        total += updated
34 +        log.info("updated %d rows (%d so far)", updated, total)
35 +        if updated < batch_size:
36 +            return total
37 +        time.sleep(pause)
38 +
39 +
40 +def main() -> int:
41 +    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
42 +    parser.add_argument("--batch-size", type=int, default=1000)
43 +    parser.add_argument("--pause", type=float, default=0.2, help="seconds to wait between batches")
44 +    args = parser.parse_args()
45 +    if not 1 <= args.batch_size <= 10_000:
46 +        parser.error("--batch-size must be between 1 and 10000")
47 +    if args.pause < 0:
48 +        parser.error("--pause cannot be negative")
49 +    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
50 +    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
51 +        total = run_backfill(conn, args.batch_size, args.pause)
52 +    log.info("done: %d rows", total)
53 +    return 0
54 +
55 +
56 +if __name__ == "__main__":
57 +    raise SystemExit(main())


## File: 'tests/test_backfill_email_normalized.py'

@@ -0,0 +1,54 @@
__new hunk__
1 +import contextlib
2 +import importlib.util
3 +from pathlib import Path
4 +
5 +SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "backfill_email_normalized.py"
6 +spec = importlib.util.spec_from_file_location("backfill_email_normalized", SCRIPT)
7 +backfill = importlib.util.module_from_spec(spec)
8 +spec.loader.exec_module(backfill)
9 +
10 +
11 +class FakeResult:
12 +    def __init__(self, rowcount):
13 +        self.rowcount = rowcount
14 +
15 +
16 +class FakeConn:
17 +    def __init__(self, rowcounts):
18 +        self.rowcounts = list(rowcounts)
19 +        self.statements = []
20 +        self.open_transactions = 0
21 +
22 +    @contextlib.contextmanager
23 +    def transaction(self):
24 +        self.open_transactions += 1
25 +        yield
26 +        self.open_transactions -= 1
27 +
28 +    def execute(self, sql, params):
29 +        assert self.open_transactions == 1
30 +        self.statements.append(params)
31 +        return FakeResult(self.rowcounts.pop(0))
32 +
33 +
34 +def test_backfill_runs_until_a_short_batch(monkeypatch):
35 +    sleeps = []
36 +    monkeypatch.setattr(backfill.time, "sleep", sleeps.append)
37 +    conn = FakeConn([500, 500, 120])
38 +    assert backfill.run_backfill(conn, 500, 0.5) == 1120
39 +    assert conn.statements == [(500,), (500,), (500,)]
40 +    assert sleeps == [0.5, 0.5]
41 +
42 +
43 +def test_backfill_stops_at_once_when_nothing_is_left(monkeypatch):
44 +    monkeypatch.setattr(backfill.time, "sleep", lambda _: None)
45 +    conn = FakeConn([0])
46 +    assert backfill.run_backfill(conn, 1000, 0.2) == 0
47 +    assert conn.statements == [(1000,)]
48 +
49 +
50 +def test_every_batch_runs_in_its_own_transaction(monkeypatch):
51 +    monkeypatch.setattr(backfill.time, "sleep", lambda _: None)
52 +    conn = FakeConn([10, 3])
53 +    backfill.run_backfill(conn, 10, 0)
54 +    assert conn.open_transactions == 0


## File: 'docs/runbooks/email-normalized.md'

@@ -0,0 +1,20 @@
__new hunk__
1 +# Normalised customer e-mail
2 +
3 +Customer e-mail lookups become case-insensitive in three releases (expand, backfill, contract):
4 +
5 +1. **This release.** Migration 0058 adds the SQL function `normalize_email` (lower case, surrounding spaces
6 +   removed) and the nullable column `customers.email_normalized`. From now on the application writes the column
7 +   on every insert and e-mail change, through the same SQL function, so new values match the backfill exactly.
8 +2. **Backfill**, after the release is live everywhere:
9 +
10 +   ```
11 +   DATABASE_URL=... python scripts/backfill_email_normalized.py --batch-size 1000 --pause 0.2
12 +   ```
13 +
14 +   It updates the old rows in batches of 1000, each batch in its own short transaction, and stops after the
15 +   first batch that updates fewer rows than the batch size. Rows written meanwhile already get the column from
16 +   the application. It can be stopped and started again at any time.
17 +3. **Next release.** Make the column `NOT NULL`, add the unique index on `(tenant_id, email_normalized)` and
18 +   switch the lookups to it.
19 +
20 +Until step 3 nothing reads `email_normalized`, so a partial backfill has no visible effect.


## File: 'migrations/0058_customers_email_normalized.sql'

@@ -0,0 +1,7 @@
__new hunk__
1 +-- Expand step for case-insensitive customer e-mail lookups (docs/runbooks/email-normalized.md).
2 +
3 +CREATE FUNCTION normalize_email(email text) RETURNS text
4 +    LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
5 +    AS $$ SELECT lower(btrim(email)) $$;
6 +
7 +ALTER TABLE customers ADD COLUMN email_normalized text;
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (7) ===

--- R01 ---
file: scripts/backfill_email_normalized.py
lines: 20
header: Infinite loop
content:
The batch query does not filter out rows that already have `email_normalized` set, so it keeps selecting and updating the same first `batch_size` rows. If more than `batch_size` rows need backfilling, `updated` remains equal to `batch_size` and the script never finishes. Add `AND email_normalized IS NULL` to the subquery so each batch advances to unprocessed rows.

--- R02 ---
file: scripts/backfill_email_normalized.py
lines: 15-23
header: Infinite Loop
content:
The batch subquery does not exclude rows that are already backfilled, so every batch selects the same lowest-id rows (`ORDER BY id LIMIT n`) and rewrites them. Once more than `batch_size` customers have an e-mail, each batch updates exactly `batch_size` rows, the `updated < batch_size` exit is never reached, and the script loops forever. It keeps generating writes, WAL and dead tuples on the same first rows, and the remaining rows never get `email_normalized`. It also breaks the runbook's claim that the job stops after the first short batch and can be restarted at any time. The unit tests use a fake connection, so they cannot catch this. Filtering on `email_normalized IS NULL` fixes it.

--- R03 ---
file: scripts/backfill_email_normalized.py
lines: 20
header: Coverage Gap
content:
The backfill only touches rows with `email IS NOT NULL`, so customers whose e-mail is NULL keep `email_normalized = NULL` permanently. The runbook's step 3 makes the column `NOT NULL`, and that migration will fail on those rows (or force an unplanned cleanup) once the backfill has finished. Either decide now how NULL-e-mail rows are handled (e.g. keep the column nullable, or backfill them with a sentinel) or note it explicitly in the runbook before the contract step.

--- R04 ---
file: scripts/backfill_email_normalized.py
lines: 20
header: Infinite Loop
content:
The batch subquery selects `ORDER BY id LIMIT n` among all rows with a non-NULL `email`. It does not exclude rows that are already backfilled. Every batch therefore re-updates the same first `n` rows. Once the table has at least `batch_size` customers with an email, each batch returns exactly `batch_size`, so the `updated < batch_size` stop condition is never met. The script loops forever, never reaches later rows, and keeps generating write load and dead tuples. It is also not resumable as the runbook claims. Add a `email_normalized IS NULL` filter so each batch picks only unprocessed rows and the loop ends with a short batch.

--- R05 ---
file: scripts/backfill_email_normalized.py
lines: 14-24
header: Infinite Loop
content:
The batch query selects candidate rows with `WHERE email IS NOT NULL ORDER BY id LIMIT %s` and never excludes rows that already have `email_normalized` filled in. Every iteration therefore re-selects and re-updates the same first `batch_size` rows, and PostgreSQL still reports `rowcount == batch_size` for those rows even when the values do not change. On any table with at least `batch_size` customers with a non-null e-mail, `updated < batch_size` is never true, so the script loops forever re-writing the same rows and never reaches the rest of the table. The added tests do not catch this because `FakeConn` returns a hard-coded decreasing sequence of rowcounts.

--- R06 ---
file: scripts/backfill_email_normalized.py
lines: 14-24
header: Infinite Loop
content:
The subquery in `BATCH_SQL` selects the first `batch_size` rows by `id` where `email IS NOT NULL`, but does not filter for `email_normalized IS NULL`. Since the update only sets `email_normalized` (leaving `id` and `email` unchanged), the subquery will select the same rows on every iteration. The loop will never make progress past the first batch and will run indefinitely (or terminate prematurely if `rowcount` only counts rows whose values actually changed, silently leaving the rest of the table unfilled). Add `AND email_normalized IS NULL` to the subquery's WHERE clause so each batch processes the next set of unfilled rows.

--- R07 ---
file: tests/test_backfill_email_normalized.py
lines: 28-31
header: Tests Miss Bug
content:
`FakeConn` returns scripted row counts and never evaluates the SQL. The tests therefore pass even though `BATCH_SQL` re-selects already-updated rows and the real run never terminates. Nothing checks that the query only targets rows with `email_normalized IS NULL`. Consider an integration test against a real Postgres, or at least an assertion on the SQL text.

=== END OF REMARKS ===
