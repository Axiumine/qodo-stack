# Judge input item-345

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-345.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: scripts/backfill_email_normalized.py
lines: 17-23
header: Infinite Loop
content:
The batch query always selects the same rows. The inner `SELECT id FROM customers WHERE email IS NOT NULL ORDER BY id LIMIT %s` has no condition that excludes rows already normalized, so after the first batch updates the lowest `batch_size` ids, the next batch selects exactly those same ids again and reports a full `rowcount`. `run_backfill` therefore never sees a short batch and loops forever, re-updating the same rows and making no progress past the first batch (the runbook's claim that it "can be stopped and started again at any time" also does not hold, since a restart re-processes the same rows). The unit tests do not catch this because `FakeConn` returns canned rowcounts without modelling the selection semantics.

--- R02 ---
file: scripts/backfill_email_normalized.py
lines: 20
header: Coverage Gap
content:
The backfill deliberately skips rows with `email IS NULL`, but the runbook's step 3 makes `email_normalized` `NOT NULL`. Any customer row with a NULL e-mail will still have a NULL `email_normalized` after the backfill completes, so the planned `ALTER TABLE ... SET NOT NULL` (and any lookup relying on the new column) will fail or miss those rows. Either handle NULL-e-mail rows explicitly or state in the runbook how they are dealt with before the contract step.

=== END OF REMARKS ===
