# Judge input item-164

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-164.json. Use only this file and the rubric.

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


## File: 'jobs/offers.py'

@@ -0,0 +1,23 @@
__new hunk__
1 +"""The offers that need a local-currency price."""
2 +from __future__ import annotations
3 +
4 +
5 +def fetch_offers(conn) -> list[dict]:
6 +    with conn.cursor() as cursor:
7 +        cursor.execute(
8 +            "SELECT id, priority, price_eur_cents, currency FROM offers WHERE active ORDER BY id"
9 +        )
10 +        columns = [column[0] for column in cursor.description]
11 +        return [dict(zip(columns, row)) for row in cursor.fetchall()]
12 +
13 +
14 +def ranked(rows: list[dict]) -> list[dict]:
15 +    return sorted(rows, key=lambda row: row["priority"])
16 +
17 +
18 +def write_prices(conn, prices: list[tuple[int, int]]) -> None:
19 +    with conn.cursor() as cursor:
20 +        cursor.executemany(
21 +            "UPDATE offers SET local_price_cents = %s WHERE id = %s",
22 +            [(cents, offer_id) for offer_id, cents in prices],
23 +        )


## File: 'jobs/pricing.py'

@@ -0,0 +1,45 @@
__new hunk__
1 +"""Price conversion in integer cents and basis points."""
2 +from __future__ import annotations
3 +
4 +from jobs import rates_store
5 +
6 +DEFAULT_SPREAD_BP = 150
7 +BASIS = 10_000
8 +
9 +
10 +def parse_overrides(raw: object) -> dict[str, int]:
11 +    """Per-currency spread overrides in basis points; every value must be a positive integer."""
12 +    if not isinstance(raw, dict):
13 +        raise ValueError("overrides must be a JSON object")
14 +    parsed = {}
15 +    for code, spread in raw.items():
16 +        if not (isinstance(code, str) and len(code) == 3 and code.isalpha() and code.isupper()):
17 +            raise ValueError(f"bad currency code {code!r}")
18 +        if isinstance(spread, bool) or not isinstance(spread, int) or spread < 1:
19 +            raise ValueError(f"spread for {code} must be a positive integer")
20 +        parsed[code] = spread
21 +    return parsed
22 +
23 +
24 +def parse_rates(raw: object) -> dict[str, int]:
25 +    """The day's rates file, {"USD": 1.0823, ...} in units of local currency per EUR, as basis points."""
26 +    if not isinstance(raw, dict):
27 +        raise ValueError("rates must be a JSON object")
28 +    parsed = {}
29 +    for code, rate in raw.items():
30 +        if not (isinstance(code, str) and len(code) == 3 and code.isalpha() and code.isupper()):
31 +            raise ValueError(f"bad currency code {code!r}")
32 +        if isinstance(rate, bool) or not isinstance(rate, (int, float)) or not 0 < rate < 1_000_000 or round(rate * BASIS) < 1:
33 +            raise ValueError(f"rate for {code} must be a positive number")
34 +        parsed[code] = round(rate * BASIS)
35 +    return parsed
36 +
37 +
38 +def convert(price_eur_cents: int, currency: str, overrides: dict[str, int]) -> int | None:
39 +    """Local price in cents, rounded half up, or None when there is no rate for the currency."""
40 +    rate_bp = rates_store.rate_bp(currency)
41 +    if rate_bp is None:
42 +        return None
43 +    spread_bp = overrides.get(currency) or DEFAULT_SPREAD_BP
44 +    scale = BASIS * BASIS
45 +    return (price_eur_cents * rate_bp * (BASIS + spread_bp) + scale // 2) // scale


## File: 'jobs/rates_store.py'

@@ -0,0 +1,34 @@
__new hunk__
1 +"""Currency rates for the nightly pricing job."""
2 +from __future__ import annotations
3 +
4 +import types
5 +from typing import Mapping
6 +
7 +RATES_TABLE = "fx_rates"
8 +_RATES: Mapping[str, int] | None = None
9 +
10 +
11 +def load(conn) -> None:
12 +    """Read every rate (basis points of local currency per EUR) from the database."""
13 +    global _RATES
14 +    if _RATES is not None:
15 +        raise RuntimeError("rates are already loaded")
16 +    with conn.cursor() as cursor:
17 +        cursor.execute(f"SELECT code, rate_bp FROM {RATES_TABLE} ORDER BY code")
18 +        _RATES = types.MappingProxyType({code: int(rate_bp) for code, rate_bp in cursor.fetchall()})
19 +
20 +
21 +def store(conn, rates: dict[str, int]) -> None:
22 +    """Save the day's rates (basis points per EUR) before they are loaded."""
23 +    with conn.cursor() as cursor:
24 +        cursor.executemany(
25 +            f"INSERT INTO {RATES_TABLE} (code, rate_bp) VALUES (%s, %s) "
26 +            "ON CONFLICT (code) DO UPDATE SET rate_bp = EXCLUDED.rate_bp, updated_at = now()",
27 +            sorted(rates.items()),
28 +        )
29 +
30 +
31 +def rate_bp(code: str) -> int | None:
32 +    if _RATES is None:
33 +        raise RuntimeError("rates are not loaded")
34 +    return _RATES.get(code)


## File: 'jobs/rates_sync.py'

@@ -1,25 +1,59 @@ 
__new hunk__
1  """Nightly job: convert EUR offer prices into local currencies."""
2 +import argparse
3  import json
4 +import logging
5  import os
6  import sys
7 +from concurrent.futures import ThreadPoolExecutor
8 +from pathlib import Path
9  
10  import psycopg
11  
12 +if __package__ in (None, ""):
13 +    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
14  
15 +from jobs import rates_store
16 +from jobs.offers import fetch_offers, ranked, write_prices
17 +from jobs.pricing import convert, parse_overrides, parse_rates
18  
19 +log = logging.getLogger("rates_sync")
20 +
21 +
22 +def price_offer(offer: dict, overrides: dict[str, int]) -> tuple[int, int | None]:
23 +    return offer["id"], convert(offer["price_eur_cents"], offer["currency"], overrides)
24 +
25 +
26 +def run(conn, overrides: dict[str, int], workers: int) -> tuple[int, list[int]]:
27 +    rates_store.load(conn)
28 +    offers = ranked(fetch_offers(conn))
29 +    with ThreadPoolExecutor(max_workers=workers) as pool:
30 +        results = list(pool.map(lambda offer: price_offer(offer, overrides), offers))
31 +    prices = [(offer_id, cents) for offer_id, cents in results if cents is not None]
32 +    skipped = [offer["id"] for offer, (_, cents) in zip(offers, results) if cents is None]
33 +    write_prices(conn, prices)
34 +    return len(prices), skipped
35 +
36 +
37 +def main(argv: list[str] | None = None) -> int:
38 +    parser = argparse.ArgumentParser(description=__doc__)
39 +    parser.add_argument("rates", nargs="?", type=Path,
40 +                        help="the day's rates file, as before; omitted, the rates already in fx_rates are used")
41 +    parser.add_argument("--overrides", type=Path, help="JSON file with per-currency spreads in basis points")
42 +    parser.add_argument("--workers", type=int, default=4)
43 +    args = parser.parse_args(argv)
44 +    logging.basicConfig(level=logging.INFO)
45 +    overrides: dict[str, int] = {}
46 +    if args.overrides:
47 +        overrides = parse_overrides(json.loads(args.overrides.read_text(encoding="utf-8")))
48 +    rates = parse_rates(json.loads(args.rates.read_text(encoding="utf-8"))) if args.rates else None
49      with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
50 +        if rates is not None:
51 +            rates_store.store(conn, rates)
52 +        written, skipped = run(conn, overrides, args.workers)
53 +    log.info("updated %d prices, skipped %d", written, len(skipped))
54 +    if skipped:
55 +        log.warning("no rate for offers: %s", ", ".join(map(str, skipped)))
56      return 0
57  
58  
59  if __name__ == "__main__":
__old hunk__
 """Nightly job: convert EUR offer prices into local currencies."""
 import json
 import os
 import sys
 
 import psycopg
 
-SPREAD_BP = 150
 
 
-def main() -> int:
-    rates = json.load(open(sys.argv[1]))
     with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
-        with conn.cursor() as cursor:
-            cursor.execute("SELECT id, price_eur_cents, currency FROM offers WHERE active")
-            for offer_id, cents, currency in cursor.fetchall():
-                rate = rates.get(currency)
-                if rate is None:
-                    continue
-                local = round(cents * rate * (1 + SPREAD_BP / 10000))
-                cursor.execute("UPDATE offers SET local_price_cents = %s WHERE id = %s", (local, offer_id))
     return 0
 
 
 if __name__ == "__main__":


## File: 'tests/test_rates_sync.py'

@@ -0,0 +1,114 @@
__new hunk__
1 +import pytest
2 +
3 +from jobs import offers, pricing, rates_store, rates_sync
4 +
5 +RATES = [("GBP", 8500), ("USD", 11000)]
6 +OFFERS = [
7 +    {"id": 1, "name": "alpha", "priority": 2, "price_eur_cents": 1000, "currency": "USD"},
8 +    {"id": 2, "name": "beta", "priority": 1, "price_eur_cents": 2000, "currency": "CHF"},
9 +    {"id": 3, "name": "gamma", "priority": 2, "price_eur_cents": 1000, "currency": "GBP"},
10 +    {"id": 4, "name": "delta", "priority": 1, "price_eur_cents": 500, "currency": "USD"},
11 +]
12 +
13 +
14 +class FakeCursor:
15 +    def __init__(self, conn):
16 +        self.conn = conn
17 +        self.rows = []
18 +        self.description = None
19 +
20 +    def __enter__(self):
21 +        return self
22 +
23 +    def __exit__(self, *exc):
24 +        return False
25 +
26 +    def execute(self, sql, params=None):
27 +        self.conn.statements.append(sql)
28 +        if "fx_rates" in sql:
29 +            self.rows = list(RATES)
30 +        else:
31 +            columns = ["id", "priority", "price_eur_cents", "currency"]
32 +            self.description = [(column,) for column in columns]
33 +            self.rows = [tuple(offer[column] for column in columns) for offer in sorted(OFFERS, key=lambda o: o["id"])]
34 +
35 +    def executemany(self, sql, seq):
36 +        self.conn.statements.append(sql)
37 +        if "fx_rates" in sql:
38 +            self.conn.stored = list(seq)
39 +        else:
40 +            self.conn.written = list(seq)
41 +
42 +    def fetchall(self):
43 +        return self.rows
44 +
45 +
46 +class FakeConn:
47 +    def __init__(self):
48 +        self.statements = []
49 +        self.written = None
50 +        self.stored = None
51 +
52 +    def cursor(self):
53 +        return FakeCursor(self)
54 +
55 +
56 +@pytest.fixture(autouse=True)
57 +def fresh_rates(monkeypatch):
58 +    monkeypatch.setattr(rates_store, "_RATES", None)
59 +
60 +
61 +def test_load_reads_the_rates_once():
62 +    conn = FakeConn()
63 +    rates_store.load(conn)
64 +    assert conn.statements == ["SELECT code, rate_bp FROM fx_rates ORDER BY code"]
65 +    assert rates_store.rate_bp("USD") == 11000
66 +    assert rates_store.rate_bp("CHF") is None
67 +    with pytest.raises(RuntimeError):
68 +        rates_store.load(conn)
69 +
70 +
71 +def test_rates_cannot_be_read_before_they_are_loaded():
72 +    with pytest.raises(RuntimeError):
73 +        rates_store.rate_bp("USD")
74 +
75 +
76 +def test_convert_applies_rate_and_default_spread_rounding_half_up():
77 +    rates_store.load(FakeConn())
78 +    assert pricing.convert(1000, "USD", {}) == 1117
79 +    assert pricing.convert(1000, "USD", {"USD": 100}) == 1111
80 +    assert pricing.convert(1000, "CHF", {}) is None
81 +
82 +
83 +@pytest.mark.parametrize("raw", [[], {"usd": 100}, {"USD": 0}, {"USD": -5}, {"USD": True}, {"USDX": 100}, {"USD": "100"}])
84 +def test_overrides_must_be_positive_integers_per_currency_code(raw):
85 +    with pytest.raises(ValueError):
86 +        pricing.parse_overrides(raw)
87 +
88 +
89 +def test_ranked_keeps_the_database_order_for_equal_priorities():
90 +    ordered = sorted(OFFERS, key=lambda offer: offer["id"])
91 +    assert [row["id"] for row in offers.ranked(ordered)] == [2, 4, 1, 3]
92 +
93 +
94 +def test_the_rates_file_is_parsed_into_basis_points_and_stored():
95 +    rates = pricing.parse_rates({"USD": 1.1, "GBP": 0.85})
96 +    assert rates == {"USD": 11000, "GBP": 8500}
97 +    conn = FakeConn()
98 +    rates_store.store(conn, rates)
99 +    assert conn.stored == [("GBP", 8500), ("USD", 11000)]
100 +
101 +
102 +@pytest.mark.parametrize("raw", [[], {"usd": 1.1}, {"USD": 0}, {"USD": -1.2}, {"USD": True}, {"USD": "1.1"},
103 +                                 {"USD": 0.00005}])
104 +def test_bad_rates_files_are_refused(raw):
105 +    with pytest.raises(ValueError):
106 +        pricing.parse_rates(raw)
107 +
108 +
109 +def test_run_prices_every_offer_with_a_rate_and_reports_the_rest():
110 +    conn = FakeConn()
111 +    written, skipped = rates_sync.run(conn, {}, workers=2)
112 +    assert written == 3
113 +    assert skipped == [2]
114 +    assert conn.written == [(558, 4), (1117, 1), (863, 3)]


## File: 'migrations/0042_fx_rates.sql'

@@ -0,0 +1,8 @@
__new hunk__
1 +-- Rates of the nightly pricing job and the ranking of offers.
2 +CREATE TABLE fx_rates (
3 +    code char(3) PRIMARY KEY CHECK (code ~ '^[A-Z]{3}$'),
4 +    rate_bp bigint NOT NULL CHECK (rate_bp > 0),
5 +    updated_at timestamptz NOT NULL DEFAULT now()
6 +);
7 +
8 +ALTER TABLE offers ADD COLUMN priority integer NOT NULL DEFAULT 100;
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: jobs/rates_sync.py
lines: 42
header: Missing commit
content:
`ThreadPoolExecutor(max_workers=workers)` raises `ValueError` when `workers` is 0 or negative. The `--workers` argument accepts any integer with no validation, so `--workers 0` (or a negative value) crashes the job with an unhelpful traceback instead of a clear error message.

--- R02 ---
file: jobs/rates_store.py
lines: 21-28
header: Stale Rates
content:
`store` only upserts the currencies present in the day's file; rows for currencies that disappear from the file are never removed or marked. If a provider stops publishing a currency (or a rate is simply dropped from the file), offers in that currency keep being priced at the previous rate indefinitely, with no warning in the log, because `rate_bp` still finds the old row. If the supplied file is meant to be authoritative for the run, delete (or flag) codes that are absent from `rates` after the upsert.

--- R03 ---
file: jobs/rates_sync.py
lines: 42-43
header: Unvalidated --workers
content:
`--workers` is accepted as any integer and passed straight to `ThreadPoolExecutor(max_workers=workers)`. Running the job with `--workers 0` (or a negative value, e.g. from a typo or a misconfigured cron/wrapper) raises `ValueError: max_workers must be greater than 0` and the job aborts with a traceback before any pricing happens. Validate the value after parsing so the operator gets a usage error instead.

--- R04 ---
file: jobs/rates_sync.py
lines: 29-30
header: No Speedup
content:
`convert` is pure-Python integer arithmetic on an in-memory mapping, so it is GIL-bound; the `ThreadPoolExecutor` adds thread-management overhead without any parallelism and will be slightly slower than the previous serial loop over the same offers. For a large `offers` table this concurrency buys nothing — either drop the pool, or push the work into the database (a single `UPDATE ... FROM fx_rates` statement) if throughput is the goal.

--- R05 ---
file: jobs/rates_store.py
lines: 21-28
header: Stale Rates
content:
`store` only upserts the rates in the given file and never removes or checks the age of the rows already in `fx_rates`. `load` then reads every row regardless of `updated_at`. Before this PR, a currency missing from the day's file was skipped. Now, if a currency is dropped from the file (or the job is run without a file), its old rate is still used and `local_price_cents` is silently overwritten with a price based on an old rate. The "skipped" report will not list these offers either.

=== END OF REMARKS ===
