# Judge input item-193

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-193.json. Use only this file and the rubric.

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


## File: 'app/contacts/routes.py'

@@ -1,8 +1,18 @@ 
__new hunk__
1 +import io
2 +import tempfile
3 +from typing import BinaryIO
4 +
5 +from fastapi import APIRouter, Depends, HTTPException, UploadFile
6 +from fastapi.responses import JSONResponse
7  
8  from app import db
9  from app.auth import Tenant, current_tenant
10 +from app.imports import csv_contacts, store
11 +
12 +MAX_UPLOAD_BYTES = 5 * 1024 * 1024
13 +CHUNK = 64 * 1024
14 +HEADER_ALIASES = {"e-mail": "email", "mail": "email", "full name": "name", "telephone": "phone", "mobile": "phone"}
15  
16  router = APIRouter(prefix="/contacts")
17  
18  
__old hunk__
-from fastapi import APIRouter, Depends
 
 from app import db
 from app.auth import Tenant, current_tenant
 
 router = APIRouter(prefix="/contacts")
 
 

@@ -10,8 +20,45 @@ 
__new hunk__
20  def list_contacts(tenant: Tenant = Depends(current_tenant)):
21      with db.connection() as conn, conn.cursor() as cur:
22          cur.execute(
23              "SELECT id, email, name, phone FROM contacts WHERE tenant_id = %s ORDER BY name, id",
24              (tenant.id,),
25          )
26          rows = cur.fetchall()
27      return [{"id": row[0], "email": row[1], "name": row[2], "phone": row[3]} for row in rows]
28 +
29 +
30 +def spool_upload(source: BinaryIO, target: BinaryIO) -> int:
31 +    size = 0
32 +    while chunk := source.read(CHUNK):
33 +        size += len(chunk)
34 +        if size > MAX_UPLOAD_BYTES:
35 +            raise HTTPException(status_code=413, detail=f"the file is larger than {MAX_UPLOAD_BYTES} bytes")
36 +        target.write(chunk)
37 +    return size
38 +
39 +
40 +@router.post("/import")
41 +def import_contacts(file: UploadFile, tenant: Tenant = Depends(current_tenant)):
42 +    with tempfile.TemporaryFile() as spool:
43 +        spool_upload(file.file, spool)
44 +        spool.seek(0)
45 +        text = io.TextIOWrapper(spool, encoding="utf-8-sig", newline="")
46 +        try:
47 +            report = csv_contacts.parse_contacts(text, HEADER_ALIASES)
48 +        except UnicodeDecodeError as error:
49 +            raise HTTPException(status_code=400, detail="the file must be UTF-8 text") from error
50 +        except csv_contacts.CsvFormatError as error:
51 +            raise HTTPException(status_code=400, detail=str(error)) from error
52 +        finally:
53 +            text.detach()
54 +    if report.errors:
55 +        return JSONResponse(status_code=422, content={"imported": 0, "errors": report.errors[:100]})
56 +    with db.connection() as conn:
57 +        try:
58 +            with conn.cursor() as cur:
59 +                imported = store.upsert_contacts(cur, tenant.id, report.contacts)
60 +            conn.commit()
61 +        except Exception:
62 +            conn.rollback()
63 +            raise
64 +    return {"imported": imported, "errors": []}


## File: 'app/imports/csv_contacts.py'

@@ -0,0 +1,84 @@
__new hunk__
1 +"""Parse and validate a contacts CSV file before anything is written."""
2 +from __future__ import annotations
3 +
4 +import csv
5 +import re
6 +from dataclasses import dataclass, field
7 +from typing import Iterable
8 +
9 +EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}")
10 +PHONE = re.compile(r"\+?[0-9 ()-]{6,20}")
11 +REQUIRED_COLUMNS = ("email", "name")
12 +MAX_ROWS = 50_000
13 +MAX_EMAIL = 254
14 +MAX_NAME = 200
15 +MAX_PHONE = 20
16 +
17 +
18 +class CsvFormatError(ValueError):
19 +    """The file as a whole cannot be read: wrong header, too many rows or broken quoting."""
20 +
21 +
22 +@dataclass(frozen=True)
23 +class Contact:
24 +    email: str
25 +    name: str
26 +    phone: str | None
27 +
28 +
29 +@dataclass
30 +class ParseReport:
31 +    contacts: list[Contact] = field(default_factory=list)
32 +    errors: list[str] = field(default_factory=list)
33 +
34 +
35 +def normalise_header(columns: Iterable[str], aliases: dict[str, str]) -> list[str]:
36 +    header = []
37 +    for column in columns:
38 +        cleaned = " ".join(column.split()).lower()
39 +        header.append(aliases.get(cleaned, cleaned))
40 +    return header
41 +
42 +
43 +def parse_contacts(lines: Iterable[str], aliases: dict[str, str] = {}) -> ParseReport:
44 +    reader = csv.DictReader(lines)
45 +    try:
46 +        header = normalise_header(reader.fieldnames or [], aliases)
47 +    except csv.Error as error:
48 +        raise CsvFormatError(f"unreadable header: {error}") from error
49 +    missing = [column for column in REQUIRED_COLUMNS if column not in header]
50 +    if missing:
51 +        raise CsvFormatError(f"missing columns: {', '.join(missing)}")
52 +    reader.fieldnames = header
53 +    report = ParseReport()
54 +    seen: dict[str, int] = {}
55 +    rows = 0
56 +    try:
57 +        for row in reader:
58 +            rows += 1
59 +            if rows > MAX_ROWS:
60 +                raise CsvFormatError(f"the file has more than {MAX_ROWS} rows")
61 +            line = reader.line_num
62 +            email = (row.get("email") or "").strip().lower()
63 +            name = " ".join((row.get("name") or "").split())
64 +            phone = (row.get("phone") or "").strip() or None
65 +            if any("\x00" in text for text in (email, name, phone or "")):
66 +                report.errors.append(f"line {line}: contains a NUL character")
67 +                continue
68 +            if len(email) > MAX_EMAIL or not EMAIL.fullmatch(email):
69 +                report.errors.append(f"line {line}: invalid e-mail address")
70 +                continue
71 +            if not name or len(name) > MAX_NAME:
72 +                report.errors.append(f"line {line}: name must have 1 to {MAX_NAME} characters")
73 +                continue
74 +            if phone is not None and (len(phone) > MAX_PHONE or not PHONE.fullmatch(phone)):
75 +                report.errors.append(f"line {line}: invalid phone number")
76 +                continue
77 +            if email in seen:
78 +                report.errors.append(f"line {line}: {email} already appears on line {seen[email]}")
79 +                continue
80 +            seen[email] = line
81 +            report.contacts.append(Contact(email=email, name=name, phone=phone))
82 +    except csv.Error as error:
83 +        raise CsvFormatError(f"line {reader.line_num}: {error}") from error
84 +    return report


## File: 'app/imports/store.py'

@@ -0,0 +1,27 @@
__new hunk__
1 +"""Write validated contacts with one upsert per row, in batches on the caller's connection."""
2 +from __future__ import annotations
3 +
4 +from typing import Sequence
5 +
6 +from app.imports.csv_contacts import Contact
7 +
8 +BATCH_SIZE = 500
9 +COLUMNS = ("tenant_id", "email", "name", "phone")
10 +UPSERT = (
11 +    f"INSERT INTO contacts ({', '.join(COLUMNS)}) VALUES ({', '.join(['%s'] * len(COLUMNS))}) "
12 +    "ON CONFLICT (tenant_id, lower(email)) DO UPDATE "
13 +    "SET name = EXCLUDED.name, phone = COALESCE(EXCLUDED.phone, contacts.phone)"
14 +)
15 +
16 +
17 +def batches(contacts: Sequence[Contact], size: int = BATCH_SIZE) -> list[Sequence[Contact]]:
18 +    count = (len(contacts) + size - 1) // size
19 +    return [contacts[index * size:(index + 1) * size] for index in range(count)]
20 +
21 +
22 +def upsert_contacts(cur, tenant_id: int, contacts: Sequence[Contact]) -> int:
23 +    written = 0
24 +    for chunk in batches(contacts):
25 +        cur.executemany(UPSERT, [(tenant_id, c.email, c.name, c.phone) for c in chunk])
26 +        written += len(chunk)
27 +    return written


## File: 'tests/test_contacts_import.py'

@@ -0,0 +1,83 @@
__new hunk__
1 +import io
2 +
3 +import pytest
4 +
5 +from app.imports import csv_contacts, store
6 +from app.imports.csv_contacts import Contact
7 +
8 +
9 +def parse(text, aliases=None):
10 +    return csv_contacts.parse_contacts(io.StringIO(text), aliases or {})
11 +
12 +
13 +def test_valid_rows_are_normalised():
14 +    report = parse("Email,Name,Phone\nAda@Example.com,  Ada   Lovelace ,+44 20 7946 0000\nbob@example.org,Bob,\n")
15 +    assert report.errors == []
16 +    assert report.contacts == [
17 +        Contact("ada@example.com", "Ada Lovelace", "+44 20 7946 0000"),
18 +        Contact("bob@example.org", "Bob", None),
19 +    ]
20 +
21 +
22 +def test_aliases_map_other_header_names():
23 +    report = parse("E-Mail,Full  Name\nada@example.com,Ada\n", {"e-mail": "email", "full name": "name"})
24 +    assert report.contacts == [Contact("ada@example.com", "Ada", None)]
25 +
26 +
27 +def test_a_missing_column_rejects_the_whole_file():
28 +    with pytest.raises(csv_contacts.CsvFormatError, match="missing columns: name"):
29 +        parse("email,phone\nada@example.com,123456\n")
30 +
31 +
32 +def test_row_errors_carry_the_line_number():
33 +    report = parse('email,name\nnot-an-address,X\nc@example.com,""\nd@example.com,D\nD@example.com,Again\n')
34 +    assert report.errors == [
35 +        "line 2: invalid e-mail address",
36 +        "line 3: name must have 1 to 200 characters",
37 +        "line 5: d@example.com already appears on line 4",
38 +    ]
39 +    assert [c.email for c in report.contacts] == ["d@example.com"]
40 +
41 +
42 +def test_nul_characters_and_overlong_addresses_are_row_errors():
43 +    long_address = "a" * 250 + "@example.com"
44 +    report = parse(f"email,name\nnul@example.com,Ann\x00X\n{long_address},Long\nok@example.com,Ok\n")
45 +    assert report.errors == ["line 2: contains a NUL character", "line 3: invalid e-mail address"]
46 +    assert [c.email for c in report.contacts] == ["ok@example.com"]
47 +
48 +
49 +def test_a_phone_number_longer_than_the_column_is_refused():
50 +    report = parse("email,name,phone\na@example.com,A,+" + "1" * 20 + "\nb@example.com,B,+" + "1" * 19 + "\n")
51 +    assert report.errors == ["line 2: invalid phone number"]
52 +    assert [c.phone for c in report.contacts] == ["+" + "1" * 19]
53 +
54 +
55 +def test_too_many_rows(monkeypatch):
56 +    monkeypatch.setattr(csv_contacts, "MAX_ROWS", 2)
57 +    with pytest.raises(csv_contacts.CsvFormatError, match="more than 2 rows"):
58 +        parse("email,name\na@example.com,A\nb@example.com,B\nc@example.com,C\n")
59 +
60 +
61 +@pytest.mark.parametrize("count, sizes", [(0, []), (1, [1]), (500, [500]), (501, [500, 1]), (1200, [500, 500, 200])])
62 +def test_batches_cover_every_contact_once(count, sizes):
63 +    contacts = [Contact(f"c{i}@example.com", "C", None) for i in range(count)]
64 +    chunks = store.batches(contacts)
65 +    assert [len(chunk) for chunk in chunks] == sizes
66 +    assert [c for chunk in chunks for c in chunk] == contacts
67 +
68 +
69 +class FakeCursor:
70 +    def __init__(self):
71 +        self.calls = []
72 +
73 +    def executemany(self, sql, rows):
74 +        self.calls.append((sql, rows))
75 +
76 +
77 +def test_upsert_binds_every_value():
78 +    cur = FakeCursor()
79 +    written = store.upsert_contacts(cur, 7, [Contact("a@example.com", "A", None), Contact("b@example.com", "B", "123456")])
80 +    assert written == 2
81 +    sql, rows = cur.calls[0]
82 +    assert sql.startswith("INSERT INTO contacts (tenant_id, email, name, phone) VALUES (%s, %s, %s, %s)")
83 +    assert rows == [(7, "a@example.com", "A", None), (7, "b@example.com", "B", "123456")]


## File: 'docs/imports.md'

@@ -0,0 +1,24 @@
__new hunk__
1 +# Importing contacts from CSV
2 +
3 +`POST /contacts/import` takes a multipart upload (`file`) of at most 5 MB, UTF-8 (a byte order mark is fine).
4 +
5 +- Required columns: `email`, `name`. Optional: `phone`. Header names are matched without case; `e-mail`, `mail`,
6 +  `full name`, `telephone` and `mobile` are accepted as aliases. Other columns are ignored.
7 +- At most 50 000 rows.
8 +- The import is all or nothing: if any row is invalid the response is `422` with up to 100 messages such as
9 +  `line 7: invalid e-mail address`, and nothing is written. Fix the file and upload it again.
10 +- New addresses are stored in lower case. A row whose address already exists for the tenant (ignoring case)
11 +  updates the name, and the phone when the row has one; an empty phone keeps the stored number.
12 +
13 +- Limits: e-mail address 254 characters, name 200, phone 20 (digits, spaces, `+ ( ) -`). A field holding a NUL
14 +  character is reported as an error.
15 +
16 +## Before deploying migration 0042
17 +
18 +Migration 0042 gives the columns those limits and adds a unique index; it fails if existing rows are longer or a
19 +tenant has two contacts whose addresses differ only in case. Check with:
20 +
21 +```sql
22 +SELECT id FROM contacts WHERE length(email) > 254 OR length(name) > 200 OR length(phone) > 20;
23 +SELECT tenant_id, lower(email), count(*) FROM contacts GROUP BY 1, 2 HAVING count(*) > 1;
24 +```


## File: 'db/migrations/0042_contacts_tenant_email_unique.sql'

@@ -0,0 +1,10 @@
__new hunk__
1 +-- The importer validates lengths itself (254 / 200 / 20 characters); the columns get matching limits.
2 +-- Fails if existing data is longer: docs/imports.md has the queries to check first.
3 +ALTER TABLE contacts
4 +    ALTER COLUMN email TYPE varchar(254),
5 +    ALTER COLUMN name TYPE varchar(200),
6 +    ALTER COLUMN phone TYPE varchar(20);
7 +
8 +-- One contact per tenant and e-mail address, ignoring case, so that CSV imports can upsert on it.
9 +-- Fails if a tenant already holds two contacts whose addresses differ only in case: merge those first.
10 +CREATE UNIQUE INDEX IF NOT EXISTS contacts_tenant_lower_email_key ON contacts (tenant_id, lower(email));
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: app/contacts/routes.py
lines: 41-43
header: Size Limit Applied Too Late
content:
The 5 MB cap is checked only inside the handler. FastAPI/Starlette has already parsed the whole multipart body and written the file to its own spooled temp file before the handler runs, so a much larger upload is fully received and stored on disk before the 413 is returned. The documented "at most 5 MB" is therefore not enforced where the resources are consumed, unless a proxy in front of the app caps the request body. The handler then makes a second full copy of the upload into `tempfile.TemporaryFile()`. Enforce the limit before the body is read (proxy `client_max_body_size` or a `Content-Length` check in middleware), and read `file.file` directly instead of re-spooling it.

--- R02 ---
file: app/imports/csv_contacts.py
lines: 44
header: Lenient CSV Parsing
content:
`csv.DictReader` is created in the default non-strict mode, so broken quoting never raises `csv.Error`, even though `CsvFormatError` and the `except csv.Error` handlers are meant to reject it. An unclosed quote in a small file (for example `a@example.com,"Ann` followed by more rows) makes the reader swallow the following lines into one field up to the next quote or EOF. After the whitespace collapse in `name`, a short remainder still fits in the 200 character limit, so the following contacts are silently merged into one contact's name and the import reports success with no error. `strict=True` makes these cases raise `csv.Error`, which is already mapped to a 400.

--- R03 ---
file: app/contacts/routes.py
lines: 30-37
header: Upload Limit Ineffective
content:
The 5 MB limit is enforced only after FastAPI/Starlette has already parsed and buffered the entire multipart body into `UploadFile`. A client can still send a very large file, and the server will receive and store all of it (memory or disk) before the 413 is returned. The limit does not protect against large-upload resource exhaustion. Enforce it earlier, for example by rejecting on `Content-Length` or with a size-limiting middleware or reverse-proxy setting.

--- R04 ---
file: app/imports/csv_contacts.py
lines: 61
header: Wrong Line Numbers
content:
`DictReader.line_num` is stale in two cases. It is not updated for blank lines that `DictReader` skips internally, and it is not updated when `next()` raises `csv.Error`. Example: a valid row on line 2, a blank line 3, an invalid e-mail on line 4 is reported as `line 3: invalid e-mail address`. The same stale value feeds the `already appears on line N` message. The `CsvFormatError` raised for a `csv.Error` reports the previous record's line instead of the failing one. The 422 response tells users to fix the file by these numbers, so they point at the wrong row for files with blank lines. Use the underlying reader's counter, `reader.reader.line_num`, here and in the `CsvFormatError` message at the end of `parse_contacts`.

--- R05 ---
file: db/migrations/0042_contacts_tenant_email_unique.sql
lines: 10
header: Blocking Migration
content:
The `ALTER COLUMN ... TYPE varchar(...)` statements and the plain `CREATE UNIQUE INDEX` (not `CONCURRENTLY`) each take locks that block writes to `contacts`, and the column type changes can rewrite the table. On a large production `contacts` table, this stalls inserts and updates, and with them the new import endpoint, for the whole migration. Building the index concurrently in a separate migration, outside a transaction, avoids the write block.

=== END OF REMARKS ===
