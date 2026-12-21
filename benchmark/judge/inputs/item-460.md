# Judge input item-460

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-460.json. Use only this file and the rubric.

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


## File: 'reports/export_invoices.py'

@@ -1,14 +1,49 @@ 
__new hunk__
1 +'''Export the invoices of the dump to CSV files of at most `chunk_size` rows for the accounting import.'''
2 +
3 +from __future__ import annotations
4 +
5  import csv
6 +import logging
7 +from collections.abc import Iterable, Sequence
8 +from dataclasses import dataclass, field
9 +from pathlib import Path
10 +
11 +from reports.rows import Row, chunked, read_rows
12  
13 +log = logging.getLogger(__name__)
14  
15  COLUMNS = ["invoice_no", "customer", "net_cents", "vat_cents", "issued_on", "status"]
16  
17  
18 +@dataclass
19 +class ExportOptions:
20 +    chunk_size: int = 5000
21 +    skip_status: list[str] = field(default_factory=list)
22 +    columns: list[str] = field(default_factory=lambda: list(COLUMNS))
23 +
24 +
25 +def select_rows(rows: Iterable[Row], options: ExportOptions) -> list[Row]:
26 +    skipped = set(options.skip_status)
27 +    return [row for row in rows if row.get("status", "") not in skipped]
28 +
29 +
30 +def write_chunk(path: Path, rows: Sequence[Row], columns: list[str]) -> None:
31 +    with path.open("w", newline="", encoding="utf-8") as handle:
32 +        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
33          writer.writeheader()
34          writer.writerows(rows)
35 +
36 +
37 +def export_invoices(source: Path, target_dir: Path, options: ExportOptions | None = None) -> list[Path]:
38 +    if options is None:
39 +        options = ExportOptions()
40 +    rows = select_rows(read_rows(source), options)
41 +    log.info("exporting %d invoices from %s", len(rows), source)
42 +    target_dir.mkdir(parents=True, exist_ok=True)
43 +    written: list[Path] = []
44 +    for number, chunk in enumerate(chunked(rows, options.chunk_size), start=1):
45 +        path = target_dir / f"invoices-{number:03d}.csv"
46 +        write_chunk(path, chunk, options.columns)
47 +        written.append(path)
48 +    log.info("wrote %d files to %s", len(written), target_dir)
49 +    return written
__old hunk__
 import csv
 
-from reports.rows import read_rows
 
 COLUMNS = ["invoice_no", "customer", "net_cents", "vat_cents", "issued_on", "status"]
 
 
-def export_invoices(source, target, skip_status=()):
-    rows = [row for row in read_rows(source) if row.get("status", "") not in skip_status]
-    with open(target, "w", newline="", encoding="utf-8") as handle:
-        writer = csv.DictWriter(handle, fieldnames=COLUMNS, extrasaction="ignore")
         writer.writeheader()
         writer.writerows(rows)
-    return len(rows)


## File: 'reports/rows.py'

@@ -1,6 +1,24 @@ 
__new hunk__
1 +'''Reading and slicing the rows of an invoice dump.'''
2 +
3 +from __future__ import annotations
4 +
5  import csv
6 +from collections.abc import Iterator, Sequence
7 +from pathlib import Path
8 +from typing import TypeVar
9 +
10 +T = TypeVar("T")
11 +Row = dict[str, str]
12 +
13 +
14 +def read_rows(path: Path) -> Iterator[Row]:
15 +    '''Yield the rows of a CSV file one by one; the file is closed when the iterator is used up or dropped.'''
16 +    with path.open(newline="", encoding="utf-8") as handle:
17 +        yield from csv.DictReader(handle)
18  
19  
20 +def chunked(items: Sequence[T], size: int) -> Iterator[Sequence[T]]:
21 +    if size < 1:
22 +        raise ValueError("size must be at least 1")
23 +    for start in range(0, len(items), size):
24 +        yield items[start : start + size]
__old hunk__
 import csv
 
 
-def read_rows(path):
-    with open(path, newline="", encoding="utf-8") as handle:
-        return list(csv.DictReader(handle))


## File: 'tests/test_export_invoices.py'

@@ -0,0 +1,52 @@
__new hunk__
1 +import csv
2 +
3 +from reports.export_invoices import COLUMNS, ExportOptions, export_invoices, select_rows
4 +
5 +DUMP = (
6 +    "invoice_no,customer,net_cents,vat_cents,issued_on,status\n"
7 +    "A-1,Acme,10000,2200,2026-01-05,paid\n"
8 +    "A-2,Acme,5000,1100,2026-01-06,draft\n"
9 +    "A-3,Bolt,7000,1540,2026-01-07,paid\n"
10 +    "A-4,Bolt,1000,220,2026-01-08,void\n"
11 +    "A-5,Core,2500,550,2026-01-09,paid\n"
12 +)
13 +
14 +
15 +def read_back(path):
16 +    with path.open(newline="", encoding="utf-8") as handle:
17 +        return list(csv.DictReader(handle))
18 +
19 +
20 +def test_exports_everything_into_chunks(tmp_path):
21 +    source = tmp_path / "dump.csv"
22 +    source.write_text(DUMP, encoding="utf-8")
23 +    written = export_invoices(source, tmp_path / "out", ExportOptions(chunk_size=2))
24 +    assert [p.name for p in written] == ["invoices-001.csv", "invoices-002.csv", "invoices-003.csv"]
25 +    assert [len(read_back(p)) for p in written] == [2, 2, 1]
26 +    assert list(read_back(written[0])[0]) == COLUMNS
27 +
28 +
29 +def test_skips_the_given_statuses(tmp_path):
30 +    source = tmp_path / "dump.csv"
31 +    source.write_text(DUMP, encoding="utf-8")
32 +    written = export_invoices(source, tmp_path / "out", ExportOptions(skip_status=["draft", "void"]))
33 +    assert [row["invoice_no"] for row in read_back(written[0])] == ["A-1", "A-3", "A-5"]
34 +
35 +
36 +def test_default_options_are_not_shared_between_calls():
37 +    first = ExportOptions()
38 +    first.skip_status.append("draft")
39 +    assert ExportOptions().skip_status == []
40 +    assert ExportOptions().columns == COLUMNS
41 +    assert ExportOptions().columns is not ExportOptions().columns
42 +
43 +
44 +def test_select_rows_accepts_a_one_shot_iterator():
45 +    rows = iter([{"status": "paid"}, {"status": "void"}, {"status": "paid"}])
46 +    assert len(select_rows(rows, ExportOptions(skip_status=["void"]))) == 2
47 +
48 +
49 +def test_an_empty_dump_writes_no_files(tmp_path):
50 +    source = tmp_path / "dump.csv"
51 +    source.write_text("invoice_no,customer,net_cents,vat_cents,issued_on,status\n", encoding="utf-8")
52 +    assert export_invoices(source, tmp_path / "out") == []


## File: 'tests/test_rows.py'

@@ -0,0 +1,32 @@
__new hunk__
1 +import pytest
2 +
3 +from reports.rows import chunked, read_rows
4 +
5 +
6 +def test_read_rows_yields_one_row_at_a_time(tmp_path):
7 +    source = tmp_path / "dump.csv"
8 +    source.write_text("invoice_no,status\nA-1,paid\nA-2,draft\n", encoding="utf-8")
9 +    rows = read_rows(source)
10 +    assert next(rows) == {"invoice_no": "A-1", "status": "paid"}
11 +    assert [row["invoice_no"] for row in rows] == ["A-2"]
12 +
13 +
14 +def test_read_rows_is_used_up_after_one_pass(tmp_path):
15 +    source = tmp_path / "dump.csv"
16 +    source.write_text("invoice_no,status\nA-1,paid\n", encoding="utf-8")
17 +    rows = read_rows(source)
18 +    assert len(list(rows)) == 1
19 +    assert list(rows) == []
20 +
21 +
22 +def test_chunked_splits_a_sequence():
23 +    assert [list(c) for c in chunked([1, 2, 3, 4, 5], 2)] == [[1, 2], [3, 4], [5]]
24 +
25 +
26 +def test_chunked_of_nothing_yields_nothing():
27 +    assert list(chunked([], 3)) == []
28 +
29 +
30 +def test_chunked_rejects_a_size_below_one():
31 +    with pytest.raises(ValueError):
32 +        list(chunked([1], 0))
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: reports/export_invoices.py
lines: 42
header: Stale Output Files
content:
`export_invoices` writes deterministic names (`invoices-001.csv`, ...) into `target_dir` but never removes files left over from a previous run. If an earlier export produced more chunks than the current one (e.g. a smaller dump, or more rows filtered out via `skip_status`), the extra files from the previous run stay in the directory and will be picked up by the accounting import, producing duplicated invoices. Either clear the previous `invoices-*.csv` files before writing (only if the directory is dedicated to this export) or write into a fresh/temporary directory and swap it in.

--- R02 ---
file: reports/export_invoices.py
lines: 40
header: No Streaming Benefit
content:
`read_rows` was converted to a generator to avoid loading the whole dump, but `select_rows` immediately materialises every surviving row into a list, and `chunked` then requires a `Sequence` (it calls `len()`). For a large dump the peak memory is the same as before the change, so the chunking only bounds file size, not memory. Filtering and flushing a chunk as rows arrive (e.g. accumulate into a buffer and call `write_chunk` when it reaches `chunk_size`) would keep memory bounded by `chunk_size`.

=== END OF REMARKS ===
