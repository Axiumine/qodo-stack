# Judge input item-110

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-110.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (12) ===

--- R01 ---
file: etl/normalise.py
lines: 16-20
header: Timestamp Parsing
content:
`datetime.fromisoformat` only accepts a trailing "Z" from Python 3.11 onwards. If the shop dump emits UTC timestamps in the common "2026-03-01T10:00:00Z" form and the job runs on Python 3.10 or older, every such row raises `ValueError` and aborts the whole export. Normalise the suffix (e.g. `raw.strip().replace("Z", "+00:00")`) or confirm the runtime is 3.11+ and the dump never uses "Z".

--- R02 ---
file: etl/export_orders.py
lines: 31-33
header: Possible Bug
content:
The `export_rows` function counts rows by consuming the iterator before writing, which means it cannot handle large datasets efficiently. This could lead to memory issues if the input is very large.

--- R03 ---
file: etl/normalise.py
lines: 16-20
header: Timestamp Parsing
content:
`datetime.fromisoformat` only accepts a literal "Z" UTC designator from Python 3.11 onwards. If the shop dump emits timestamps like "2026-03-01T10:00:00Z" (a common form in exported data) and the job runs on Python 3.10 or older, every such row raises ValueError and aborts the whole export. Normalising a trailing "Z" to "+00:00" before parsing would make this robust.

--- R04 ---
file: etl/normalise.py
lines: 16-20
header: Possible Bug
content:
The `parse_timestamp` function does not handle invalid ISO format strings gracefully, which could cause the program to crash if the input contains malformed timestamps.

--- R05 ---
file: etl/normalise.py
lines: 16-20
header: Z-Suffix Rejected
content:
datetime.fromisoformat does not accept the "Z" suffix on Python < 3.11, so a dump timestamp like "2026-03-01T10:00:00Z" raises ValueError and aborts the export. Normalize the suffix to "+00:00" before parsing. This only bites on older Pythons and only if the dump uses "Z", but it is a common ISO 8601 form.

--- R06 ---
file: etl/export_orders.py
lines: 31-38
header: Generator Exhaustion
content:
export_rows does `count = sum(1 for _ in rows)` which fully consumes the iterable, then calls `writer.writerows(rows)` on the same object. When rows is a generator (as in main, where rows is a generator expression over read_rows), the CSV is written with only the header and zero data rows, while the log line reports the correct count. The unit tests pass because they pass plain lists, which are re-iterable. Materialize the rows once (e.g. `rows = list(rows)`) before counting and writing.

--- R07 ---
file: etl/export_orders.py
lines: 31-38
header: Possible Bug
content:
`export_rows` consumes the `rows` iterable twice. `count = sum(1 for _ in rows)` exhausts it, so the subsequent `writer.writerows(rows)` writes nothing and the output CSV contains only the header. This is hit on the real code path in `main`, where `rows` is a generator expression over `read_rows(...)`; the existing tests pass a list, so they do not catch it. Materialise the rows once (or count while writing).

--- R08 ---
file: etl/export_orders.py
lines: 31-38
header: Generator Consumed
content:
export_rows iterates the rows iterator once in sum(1 for _ in rows) to count it, then passes the same iterator to writer.writerows. In main, rows is a generator expression (normalise(row) for row in read_rows(...)), so it is exhausted by the count and the CSV is written with only the header while the function still reports the full row count and main logs success. The tests pass lists, which can be iterated twice, so they do not catch this. Materialize the rows once (or count while writing) and consider a test that passes a generator.

--- R09 ---
file: etl/export_orders.py
lines: 31-38
header: Exhausted generator
content:
`export_rows` iterates `rows` twice: first via `sum(1 for _ in rows)` to get a count, then via `writer.writerows(rows)` to write data. When the caller passes a generator (as `main` does with `(normalise(row) for row in read_rows(...))`), the first iteration exhausts it, so `writer.writerows` receives an empty iterable and the output CSV contains only the header. The existing tests pass because they supply a `list`, which is re-iterable, masking the bug in the real code path.

--- R10 ---
file: etl/export_orders.py
lines: 31-38
header: Possible Bug
content:
`export_rows` iterates `rows` twice: once to count them and once to write them. When called from `main`, `rows` is a generator expression over `read_rows(...)`, so the counting pass exhausts it and `writer.writerows(rows)` writes nothing. The result is a target CSV containing only the header while the log reports "done: N orders exported". The new tests do not catch this because they pass lists, which are re-iterable.

--- R11 ---
file: etl/export_orders.py
lines: 31-38
header: Iterator exhausted before writing rows
content:
`export_rows` counts rows by exhausting the passed iterable with `sum(1 for _ in rows)`, then calls `writer.writerows(rows)` on that same one-shot iterator, which yields nothing. `main` passes a generator built from `read_rows`, so running the CLI writes a CSV containing only the header while still logging the correct number of exported orders. The existing test passes a list, which can be iterated repeatedly, so it does not catch this. Iterate rows exactly once while writing and counting.

--- R12 ---
file: etl/export_orders.py
lines: 31-38
header: Generator Exhaustion
content:
`export_rows` accepts an `Iterable[Row]` and calls `sum(1 for _ in rows)` before `writer.writerows(rows)`. When `main()` passes a generator expression, the `sum` call exhausts it, so `writer.writerows` receives an empty iterator and writes only the header row. The returned count is correct, but the CSV file contains no data rows. The existing tests pass a list (which is re-iterable), so they do not catch this.

=== END OF REMARKS ===
