# Judge input item-223

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-223.json. Use only this file and the rubric.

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


## File: 'ingest/repository.py'

@@ -1,7 +1,35 @@ 
__new hunk__
1  """Invoice storage."""
2 +from typing import NamedTuple
3 +
4 +from psycopg.types.json import Jsonb
5 +
6  from ingest.db import connection
7  
8 +INSERT_INVOICE = """
9 +INSERT INTO invoices (batch_id, reference, amount_cents, currency, payload)
10 +VALUES (%s, %s, %s, %s, %s)
11 +ON CONFLICT (batch_id, reference) DO NOTHING
12 +RETURNING amount_cents, currency
13 +"""
14 +
15 +SELECT_INVOICE = "SELECT amount_cents, currency FROM invoices WHERE batch_id = %s AND reference = %s"
16 +
17 +
18 +class StoredInvoice(NamedTuple):
19 +    inserted: bool
20 +    amount_cents: int
21 +    currency: str
22 +
23 +
24 +def insert_invoice(batch_id: str, reference: str, amount_cents: int, currency: str, payload: dict) -> StoredInvoice:
25 +    """Insert one invoice; for a (batch, reference) imported before, return the invoice stored the first time."""
26 +    with connection() as conn:
27 +        row = conn.execute(INSERT_INVOICE, (batch_id, reference, amount_cents, currency, Jsonb(payload))).fetchone()
28 +        if row is not None:
29 +            return StoredInvoice(True, row[0], row[1])
30 +        row = conn.execute(SELECT_INVOICE, (batch_id, reference)).fetchone()
31 +        return StoredInvoice(False, row[0], row[1])
32  
33  def mark_batch_done(batch_id: str) -> None:
34      with connection() as conn:
35          conn.execute("UPDATE batches SET done_at = now() WHERE id = %s", (batch_id,))


## File: 'ingest/storage.py'

@@ -0,0 +1,20 @@
__new hunk__
1 +"""Small file helpers for the import receipts."""
2 +import contextlib
3 +import os
4 +import tempfile
5 +from pathlib import Path
6 +
7 +
8 +def write_atomically(path: Path, data: bytes) -> None:
9 +    """Write `data` so that readers see either the old file or the complete new one."""
10 +    descriptor, temp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
11 +    try:
12 +        with os.fdopen(descriptor, "wb") as handle:
13 +            handle.write(data)
14 +            handle.flush()
15 +            os.fsync(handle.fileno())
16 +        os.replace(temp_name, path)
17 +    except BaseException:
18 +        with contextlib.suppress(FileNotFoundError):
19 +            os.unlink(temp_name)
20 +        raise


## File: 'ingest/tasks.py'

@@ -1,12 +1,48 @@ 
__new hunk__
1  """Celery tasks of the ingest service."""
2 +import json
3  import logging
4 +import os
5 +from pathlib import Path
6 +from uuid import UUID
7 +
8 +from psycopg import OperationalError
9  
10  from ingest import repository
11  from ingest.celery_app import app
12 +from ingest.storage import write_atomically
13 +from ingest.validation import is_valid_reference, normalise_currency
14  
15  log = logging.getLogger(__name__)
16  
17 +RECEIPTS = Path(os.environ.get("INGEST_RECEIPTS", "/var/lib/ingest/receipts"))
18 +
19 +
20 +@app.task(
21 +    acks_late=True,
22 +    autoretry_for=(OperationalError,),
23 +    retry_backoff=True,
24 +    retry_kwargs={"max_retries": 5},
25 +)
26 +def import_invoice(batch_id: str, reference: str, payload: dict) -> str:
27 +    if not is_valid_reference(reference):
28 +        raise ValueError(f"bad invoice reference: {reference!r}")
29 +    batch = UUID(batch_id)
30 +    currency = normalise_currency(str(payload["currency"]))
31 +    amount_cents = int(payload["amount_cents"])
32 +    try:
33 +        stored = repository.insert_invoice(str(batch), reference, amount_cents, currency, payload)
34 +        receipt = RECEIPTS / str(batch) / f"{reference}.json"
35 +        receipt.parent.mkdir(parents=True, exist_ok=True)
36 +        body = {"reference": reference, "amount_cents": stored.amount_cents, "currency": stored.currency}
37 +        write_atomically(receipt, json.dumps(body).encode())
38 +    except Exception:
39 +        log.exception("invoice import failed: batch=%s reference=%s", batch, reference)
40 +        raise
41 +    outcome = "imported" if stored.inserted else "duplicate"
42 +    log.info("invoice %s %s", reference, outcome)
43 +    return outcome
44 +
45  
46  @app.task
47  def close_batch(batch_id: str) -> None:
48      repository.mark_batch_done(batch_id)


## File: 'ingest/validation.py'

@@ -0,0 +1,18 @@
__new hunk__
1 +"""Validation helpers for invoice imports."""
2 +import re
3 +from functools import lru_cache
4 +
5 +REFERENCE = re.compile(r"[A-Z]{2}[0-9]{6}-[A-Z0-9]{4}")
6 +CURRENCIES = frozenset({"EUR", "USD", "GBP", "CHF"})
7 +
8 +
9 +def is_valid_reference(value: str) -> bool:
10 +    return REFERENCE.fullmatch(value) is not None
11 +
12 +
13 +@lru_cache(maxsize=1024)
14 +def normalise_currency(code: str) -> str:
15 +    upper = code.strip().upper()
16 +    if upper not in CURRENCIES:
17 +        raise ValueError(f"unsupported currency: {code!r}")
18 +    return upper


## File: 'tests/test_ingest.py'

@@ -0,0 +1,88 @@
__new hunk__
1 +import json
2 +
3 +import pytest
4 +
5 +from ingest import storage, tasks, validation
6 +from ingest.repository import StoredInvoice
7 +
8 +BATCH = "0b5e6f1c-9d3a-4c2e-8f7a-1a2b3c4d5e6f"
9 +REFERENCE = "AB123456-C9D0"
10 +PAYLOAD = {"currency": " eur ", "amount_cents": "12990"}
11 +
12 +
13 +@pytest.fixture
14 +def receipts(tmp_path, monkeypatch):
15 +    monkeypatch.setattr(tasks, "RECEIPTS", tmp_path)
16 +    return tmp_path
17 +
18 +
19 +@pytest.mark.parametrize("value", [REFERENCE, "ZZ000000-0000"])
20 +def test_valid_references(value):
21 +    assert validation.is_valid_reference(value)
22 +
23 +
24 +@pytest.mark.parametrize(
25 +    "value",
26 +    ["", "ab123456-C9D0", f"{REFERENCE}\n", f"x{REFERENCE}", f"{REFERENCE}x", "AB12345-C9D0", "AB١٢٣٤٥٦-C9D0"],
27 +)
28 +def test_invalid_references(value):
29 +    assert not validation.is_valid_reference(value)
30 +
31 +
32 +def test_currency_is_normalised_and_unknown_codes_are_refused():
33 +    assert validation.normalise_currency(" eur ") == "EUR"
34 +    with pytest.raises(ValueError):
35 +        validation.normalise_currency("XXX")
36 +
37 +
38 +def test_write_atomically_replaces_the_file(tmp_path):
39 +    target = tmp_path / "receipt.json"
40 +    target.write_bytes(b"old")
41 +    storage.write_atomically(target, b"new")
42 +    assert target.read_bytes() == b"new"
43 +    assert [entry.name for entry in tmp_path.iterdir()] == ["receipt.json"]
44 +
45 +
46 +def test_write_atomically_keeps_the_old_file_and_cleans_up_on_failure(tmp_path, monkeypatch):
47 +    target = tmp_path / "receipt.json"
48 +    target.write_bytes(b"old")
49 +
50 +    def fail(*args, **kwargs):
51 +        raise OSError("disk full")
52 +
53 +    monkeypatch.setattr(storage.os, "replace", fail)
54 +    with pytest.raises(OSError):
55 +        storage.write_atomically(target, b"new")
56 +    monkeypatch.undo()
57 +    assert target.read_bytes() == b"old"
58 +    assert [entry.name for entry in tmp_path.iterdir()] == ["receipt.json"]
59 +
60 +
61 +def test_import_invoice_stores_the_invoice_and_writes_a_receipt(monkeypatch, receipts):
62 +    calls = []
63 +    monkeypatch.setattr(tasks.repository, "insert_invoice", lambda *args: calls.append(args) or StoredInvoice(True, 12990, "EUR"))
64 +    assert tasks.import_invoice(BATCH, REFERENCE, PAYLOAD) == "imported"
65 +    assert calls == [(BATCH, REFERENCE, 12990, "EUR", PAYLOAD)]
66 +    body = json.loads((receipts / BATCH / f"{REFERENCE}.json").read_text())
67 +    assert body == {"reference": REFERENCE, "amount_cents": 12990, "currency": "EUR"}
68 +
69 +
70 +def test_a_second_delivery_is_a_duplicate_and_leaves_the_stored_values_in_the_receipt(monkeypatch, receipts):
71 +    monkeypatch.setattr(tasks.repository, "insert_invoice", lambda *args: StoredInvoice(False, 500, "USD"))
72 +    assert tasks.import_invoice(BATCH, REFERENCE, PAYLOAD) == "duplicate"
73 +    body = json.loads((receipts / BATCH / f"{REFERENCE}.json").read_text())
74 +    assert body == {"reference": REFERENCE, "amount_cents": 500, "currency": "USD"}
75 +
76 +
77 +def test_a_bad_reference_is_rejected_before_anything_is_written(monkeypatch, receipts):
78 +    monkeypatch.setattr(tasks.repository, "insert_invoice", lambda *args: pytest.fail("must not insert"))
79 +    with pytest.raises(ValueError):
80 +        tasks.import_invoice(BATCH, "bad", PAYLOAD)
81 +    assert list(receipts.iterdir()) == []
82 +
83 +
84 +def test_a_batch_id_that_is_not_a_uuid_is_rejected(monkeypatch, receipts):
85 +    monkeypatch.setattr(tasks.repository, "insert_invoice", lambda *args: pytest.fail("must not insert"))
86 +    with pytest.raises(ValueError):
87 +        tasks.import_invoice("../../etc", REFERENCE, PAYLOAD)
88 +    assert list(receipts.iterdir()) == []


## File: 'migrations/0017_invoices.sql'

@@ -0,0 +1,12 @@
__new hunk__
1 +CREATE TABLE IF NOT EXISTS invoices (
2 +  id bigserial PRIMARY KEY,
3 +  batch_id uuid NOT NULL,
4 +  reference text NOT NULL,
5 +  amount_cents bigint NOT NULL CHECK (amount_cents >= 0),
6 +  currency char(3) NOT NULL,
7 +  payload jsonb NOT NULL,
8 +  created_at timestamptz NOT NULL DEFAULT now(),
9 +  UNIQUE (batch_id, reference)
10 +);
11 +
12 +CREATE INDEX IF NOT EXISTS invoices_created_at_idx ON invoices (created_at);
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: ingest/tasks.py
lines: 31
header: Missing Amount Check
content:
`amount_cents` is converted with `int()` but never range-checked. A negative value passes validation and only fails at the database via the `CHECK (amount_cents >= 0)` constraint, surfacing as an opaque `IntegrityError` that is then re-raised from an `acks_late` task (see the redelivery concern above). A float payload value (e.g. 12990.9) is also silently truncated by `int()`. Validate the value in the task so the failure is reported as a clear input error.

--- R02 ---
file: ingest/storage.py
lines: 12-16
header: File Permissions
content:
`tempfile.mkstemp` creates the temporary file with mode 0600, and `os.replace` preserves that mode, so every receipt ends up readable only by the worker user. Any other consumer of `/var/lib/ingest/receipts` (a web/API process, backup or monitoring job running as a different user) gets EACCES, and re-writing an existing receipt silently downgrades its permissions from whatever they were (e.g. 0644) to 0600. Set an explicit mode on the temp file before renaming it.

--- R03 ---
file: ingest/tasks.py
lines: 20-25
header: Poison Message Loop
content:
The task is declared with `acks_late=True`, so the message is only acknowledged after execution. Validation failures (`is_valid_reference` raising ValueError, `normalise_currency` raising ValueError, a non-UUID batch id) are permanent — retrying or redelivering can never succeed — yet they propagate out of the task, so the broker redelivers the same message and it fails identically forever, potentially stalling the queue. Permanent input errors should be recorded (and the message rejected/dropped) instead of re-raised; only transient failures such as `OperationalError` should propagate.

=== END OF REMARKS ===
