# Judge input item-422

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-422.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: etl/export_orders.py
lines: 31-38
header: Possible Bug
content:
`export_rows` drains the iterable with `sum(1 for _ in rows)` before opening the target file, so anything passed as a generator is fully consumed and `writer.writerows(rows)` then writes nothing. `main` passes exactly such a generator (`(normalise(row) for row in read_rows(...))`), so running the CLI produces an output file containing only the header while still logging "done: N orders exported". The new tests do not catch this because they pass a list, which is not consumed by the counting pass.

--- R02 ---
file: etl/export_orders.py
lines: 32-37
header: Possible Bug
content:
export_rows computes the row count by iterating over the rows iterator, then attempts to write the same rows again. The iterator is exhausted after counting, so no rows are written to the CSV despite the log indicating rows are being written.

--- R03 ---
file: etl/normalise.py
lines: 16-20
header: Timestamp Parsing
content:
`datetime.fromisoformat` only accepts the subset of ISO-8601 that Python's version supports; on Python 3.9/3.10 (the minimum implied by the runtime `dict[str, str]` alias) a trailing "Z" or a compact offset such as "+0100" raises `ValueError`, and any malformed value aborts the whole export with no indication of which order row failed. If the shop dump uses "Z"-suffixed timestamps, the export fails on the first row.

=== END OF REMARKS ===
