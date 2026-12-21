# Judge input item-051

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-051.json. Use only this file and the rubric.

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


## File: 'etl/export_orders.py'

@@ -1,27 +1,63 @@ 
__new hunk__
1 +"""Export the orders of the shop dump to the CSV the warehouse loader reads."""
2 +
3 +from __future__ import annotations
4 +
5 +import argparse
6  import csv
7 +import logging
8 +from collections.abc import Iterable, Iterator
9 +from dataclasses import dataclass
10 +from pathlib import Path
11 +
12 +from etl.normalise import Row, normalise
13  
14 +log = logging.getLogger("etl.export_orders")
15  
16  FIELDS = ["order_id", "customer", "total_cents", "currency", "placed_at"]
17  
18  
19 +@dataclass(frozen=True)
20 +class Options:
21 +    source: Path
22 +    target: Path
23 +    verbose: bool = False
24 +
25 +
26 +def read_rows(path: Path) -> Iterator[Row]:
27 +    with path.open(newline="", encoding="utf-8") as handle:
28 +        yield from csv.DictReader(handle)
29  
30  
31 +def export_rows(rows: Iterable[Row], target: Path) -> int:
32 +    count = sum(1 for _ in rows)
33 +    log.info("writing %d rows to %s", count, target)
34 +    with target.open("w", newline="", encoding="utf-8") as handle:
35 +        writer = csv.DictWriter(handle, fieldnames=FIELDS, extrasaction="ignore")
36          writer.writeheader()
37 +        writer.writerows(rows)
38 +    return count
39 +
40 +
41 +def parse_args(argv: list[str] | None = None) -> Options:
42 +    parser = argparse.ArgumentParser(description=__doc__)
43 +    parser.add_argument("source", type=Path)
44 +    parser.add_argument("target", type=Path)
45 +    parser.add_argument("-v", "--verbose", action="store_true")
46 +    args = parser.parse_args(argv)
47 +    return Options(source=args.source, target=args.target, verbose=args.verbose)
48 +
49 +
50 +def main(argv: list[str] | None = None) -> int:
51 +    options = parse_args(argv)
52 +    logging.basicConfig(
53 +        level=logging.DEBUG if options.verbose else logging.INFO,
54 +        format="%(asctime)s %(levelname)s %(name)s %(message)s",
55 +    )
56 +    rows = (normalise(row) for row in read_rows(options.source))
57 +    count = export_rows(rows, options.target)
58 +    log.info("done: %d orders exported", count)
59 +    return 0
60  
61  
62  if __name__ == "__main__":
63 +    raise SystemExit(main())
__old hunk__
 import csv
-import sys
 
-from etl.normalise import clean_row
 
 FIELDS = ["order_id", "customer", "total_cents", "currency", "placed_at"]
 
 
-def read_rows(path):
-    with open(path, newline="", encoding="utf-8") as handle:
-        for row in csv.DictReader(handle):
-            yield row
 
 
-def main():
-    source, target = sys.argv[1], sys.argv[2]
-    rows = [clean_row(r) for r in read_rows(source)]
-    with open(target, "w", newline="", encoding="utf-8") as handle:
-        writer = csv.DictWriter(handle, fieldnames=FIELDS)
         writer.writeheader()
-        for row in rows:
-            writer.writerow(row)
-    print("done", len(rows))
 
 
 if __name__ == "__main__":
-    main()


## File: 'etl/normalise.py'

@@ -1,11 +1,30 @@ 
__new hunk__
1 +"""Turn a raw order line of the shop dump into the shape of the warehouse loader."""
2 +
3 +from __future__ import annotations
4 +
5 +from datetime import datetime, timezone
6  from decimal import Decimal
7  
8 +Row = dict[str, str]
9 +
10 +
11 +def parse_total(raw: str) -> int:
12 +    """Total in cents; the dump has at most two decimals."""
13 +    return int((Decimal(raw.strip()) * 100).to_integral_value())
14 +
15 +
16 +def parse_timestamp(raw: str) -> str:
17 +    stamp = datetime.fromisoformat(raw.strip())
18 +    if stamp.tzinfo is None:
19 +        stamp = stamp.replace(tzinfo=timezone.utc)
20 +    return stamp.astimezone(timezone.utc).isoformat()
21 +
22  
23 +def normalise(row: Row) -> Row:
24      return {
25          "order_id": row["id"].strip(),
26 +        "customer": " ".join(row["customer"].split()),
27 +        "total_cents": str(parse_total(row["total"])),
28 +        "currency": row.get("currency", "EUR").strip().upper(),
29 +        "placed_at": parse_timestamp(row["placed_at"]),
30      }
__old hunk__
 from decimal import Decimal
 
 
-def clean_row(row):
     return {
         "order_id": row["id"].strip(),
-        "customer": row["customer"].strip(),
-        "total_cents": int(Decimal(row["total"]) * 100),
-        "currency": row.get("currency", "EUR").upper(),
-        "placed_at": row["placed_at"].strip(),
     }


## File: 'tests/test_export_orders.py'

@@ -0,0 +1,43 @@
__new hunk__
1 +import csv
2 +from pathlib import Path
3 +
4 +from etl.export_orders import FIELDS, Options, export_rows, parse_args, read_rows
5 +from etl.normalise import normalise
6 +
7 +RAW = [
8 +    {"id": " 17 ", "customer": "  ada   lovelace ", "total": "12.50", "currency": "eur", "placed_at": "2026-03-01T10:00:00"},
9 +    {"id": "18", "customer": "Grace Hopper", "total": "99.00", "placed_at": "2026-03-02T08:30:00+01:00"},
10 +]
11 +
12 +
13 +def read_back(path: Path) -> list[dict[str, str]]:
14 +    with path.open(newline="", encoding="utf-8") as handle:
15 +        return list(csv.DictReader(handle))
16 +
17 +
18 +def test_export_rows_writes_every_row(tmp_path):
19 +    target = tmp_path / "out.csv"
20 +    rows = [normalise(row) for row in RAW]
21 +    assert export_rows(rows, target) == 2
22 +    written = read_back(target)
23 +    assert [row["order_id"] for row in written] == ["17", "18"]
24 +    assert list(written[0]) == FIELDS
25 +    assert written[0]["customer"] == "ada lovelace"
26 +    assert written[1]["currency"] == "EUR"
27 +
28 +
29 +def test_export_rows_of_nothing_writes_only_the_header(tmp_path):
30 +    target = tmp_path / "empty.csv"
31 +    assert export_rows([], target) == 0
32 +    assert target.read_text(encoding="utf-8").strip() == ",".join(FIELDS)
33 +
34 +
35 +def test_read_rows_reads_the_dump(tmp_path):
36 +    source = tmp_path / "dump.csv"
37 +    source.write_text("id,customer,total,placed_at\n1,Ada,10.00,2026-01-01\n", encoding="utf-8")
38 +    assert [row["id"] for row in read_rows(source)] == ["1"]
39 +
40 +
41 +def test_parse_args():
42 +    options = parse_args(["in.csv", "out.csv", "-v"])
43 +    assert options == Options(source=Path("in.csv"), target=Path("out.csv"), verbose=True)


## File: 'tests/test_normalise.py'

@@ -1,9 +1,25 @@ 
__new hunk__
1 +from etl.normalise import normalise, parse_timestamp, parse_total
2  
3  
4 +def test_normalise_strips_and_converts():
5 +    row = normalise({"id": " 1 ", "customer": " Ada ", "total": "10.00", "placed_at": "2026-01-01"})
6      assert row["order_id"] == "1"
7      assert row["customer"] == "Ada"
8 +    assert row["total_cents"] == "1000"
9      assert row["currency"] == "EUR"
10 +
11 +
12 +def test_normalise_collapses_inner_whitespace_of_the_customer():
13 +    row = normalise({"id": "2", "customer": "  Grace   Brewster  Hopper ", "total": "1", "placed_at": "2026-01-01"})
14 +    assert row["customer"] == "Grace Brewster Hopper"
15 +
16 +
17 +def test_parse_total_rounds_to_whole_cents():
18 +    assert parse_total("12.5") == 1250
19 +    assert parse_total(" 0.07 ") == 7
20 +    assert parse_total("19.999") == 2000
21 +
22 +
23 +def test_parse_timestamp_defaults_to_utc():
24 +    assert parse_timestamp("2026-03-01T10:00:00") == "2026-03-01T10:00:00+00:00"
25 +    assert parse_timestamp("2026-03-01T11:00:00+01:00") == "2026-03-01T10:00:00+00:00"
__old hunk__
-from etl.normalise import clean_row
 
 
-def test_clean_row_strips_and_converts():
-    row = clean_row({"id": " 1 ", "customer": " Ada ", "total": "10.00", "placed_at": "2026-01-01"})
     assert row["order_id"] == "1"
     assert row["customer"] == "Ada"
-    assert row["total_cents"] == 1000
     assert row["currency"] == "EUR"
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (8) ===

--- R01 ---
file: etl/normalise.py
lines: 11-13
header: Rounding Mode
content:
`to_integral_value()` uses the ambient context rounding, which defaults to ROUND_HALF_EVEN, so a value with more than two decimals such as `0.125` becomes 12 cents instead of 13. The docstring claims the dump has at most two decimals, but the tests deliberately exercise three-decimal input, so sub-cent values may occur; if the warehouse expects half-up rounding this silently loses a cent. Use `quantize(Decimal(1), rounding=ROUND_HALF_UP)` (imported from `decimal`) if half-up is intended.

--- R02 ---
file: etl/export_orders.py
lines: 32
header: Data Loss
content:
Counting with `sum(1 for _ in rows)` exhausts a one-shot iterable, and `main` passes a generator to `export_rows`. `writer.writerows(rows)` then receives nothing, so every command-line run writes a header-only CSV while logging that all orders were exported. The tests pass lists to `export_rows`, so they do not catch this.

--- R03 ---
file: etl/export_orders.py
lines: 31-38
header: Generator exhaustion
content:
`export_rows` accepts an `Iterable[Row]` and iterates it twice: first with `sum(1 for _ in rows)` to get a count, then with `writer.writerows(rows)`. When called from `main()` the argument is a generator expression, so the first iteration consumes it entirely and the second writes nothing. The resulting CSV will contain only the header row. The existing test passes because it supplies a list (re-iterable), masking the bug.

--- R04 ---
file: etl/export_orders.py
lines: 32-37
header: Data Loss
content:
`export_rows` counts the rows by consuming `rows`, then passes the same iterable to `writer.writerows`. `main` passes a generator, so it is already exhausted at that point. Every real run writes a header-only CSV, while the log reports that all orders were exported and the exit code is 0. The tests pass only lists to `export_rows`, so they do not catch this.

--- R05 ---
file: etl/export_orders.py
lines: 32-37
header: Generator Exhausted
content:
export_rows() consumes `rows` with `sum(1 for _ in rows)` and then passes the same iterable to `writer.writerows(rows)`. In main(), `rows` is a generator (`(normalise(row) for row in read_rows(...))`), so by the time writerows runs it is exhausted and the output CSV contains only the header while the log reports the full count. The tests pass lists, so they do not catch this. Materialize the rows first.

--- R06 ---
file: etl/normalise.py
lines: 17
header: Z-Suffix Parsing
content:
parse_timestamp() relies on datetime.fromisoformat(), which does not accept a trailing "Z" suffix on Python < 3.11. If the dump contains UTC timestamps written as e.g. "2026-03-01T10:00:00Z", normalise() will raise ValueError and the whole export fails. Either normalize "Z" to "+00:00" before parsing or document/enforce the accepted format.

--- R07 ---
file: etl/export_orders.py
lines: 31-38
header: Possible Bug
content:
`export_rows` iterates `rows` twice: `sum(1 for _ in rows)` exhausts the iterable before `writer.writerows(rows)` runs. `main` passes a generator expression (`normalise(row) for row in read_rows(options.source)`), so the produced CSV will contain only the header row while the log still reports the correct row count. The new tests do not catch this because they pass lists, which can be re-iterated; an end-to-end test through `main` would.

--- R08 ---
file: etl/normalise.py
lines: 16-20
header: Robustness
content:
`datetime.fromisoformat` accepts only a subset of ISO-8601 and, on Python versions before 3.11, rejects the very common `Z` UTC suffix (e.g. `2026-03-01T10:00:00Z`). Any such value in the dump raises and aborts the entire export with a traceback that does not identify the offending row, and the target file is left truncated because it is written in place. Consider normalising a trailing `Z` and reporting the row id when a timestamp cannot be parsed.

=== END OF REMARKS ===
