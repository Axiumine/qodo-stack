# Judge input item-255

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-255.json. Use only this file and the rubric.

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


## File: 'app/attachments/limits.py'

@@ -0,0 +1,31 @@
__new hunk__
1 +"""Upload limits, read from a YAML file next to the service configuration."""
2 +from __future__ import annotations
3 +
4 +import yaml
5 +
6 +DEFAULT_MAX_BYTES = 10 * 1024 * 1024
7 +
8 +
9 +def load_limits(path: str) -> dict:
10 +    """Read the limits file; a missing file means the defaults."""
11 +    try:
12 +        with open(path, encoding="utf-8") as handle:
13 +            data = yaml.load(handle.read(), Loader=yaml.SafeLoader)
14 +    except FileNotFoundError:
15 +        return {}
16 +    if data is None:
17 +        data = {}
18 +    return validate_limits(data)
19 +
20 +
21 +def validate_limits(data: object) -> dict:
22 +    if not isinstance(data, dict):
23 +        raise ValueError("the limits file must hold a mapping")
24 +    value = data.get("max_bytes")
25 +    if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 1):
26 +        raise ValueError("max_bytes must be a positive integer")
27 +    return data
28 +
29 +
30 +def max_bytes(limits: dict) -> int:
31 +    return limits.get("max_bytes") or DEFAULT_MAX_BYTES


## File: 'app/attachments/routes.py'

@@ -1,21 +1,45 @@ 
__new hunk__
1 +import functools
2 +import logging
3 +
4 +from fastapi import APIRouter, Depends, HTTPException, UploadFile
5 +from fastapi.responses import FileResponse, Response
6  
7  from app import db
8 +from app.attachments import limits, storage
9 +from app.config import settings
10  
11 +log = logging.getLogger(__name__)
12  router = APIRouter(prefix="/tickets/{ticket_id}/attachments")
13  
14  
15 +@functools.lru_cache(maxsize=1)
16 +def get_limits() -> dict:
17 +    return limits.load_limits(settings.limits_path)
18 +
19 +
20  @router.post("", status_code=201)
21 +def upload(ticket_id: int, file: UploadFile, current: dict = Depends(get_limits)):
22 +    name = storage.safe_name(file.filename or "")
23 +    if db.get_attachment(ticket_id, name) is not None:
24 +        raise HTTPException(status_code=409, detail=f"ticket {ticket_id} already has an attachment named {name}")
25 +    try:
26 +        path = storage.save(settings.attachment_root, ticket_id, name, file.file, limits.max_bytes(current))
27 +    except storage.AttachmentExists as error:
28 +        raise HTTPException(status_code=409, detail=str(error)) from error
29 +    except storage.StorageError as error:
30 +        raise HTTPException(status_code=413, detail=str(error)) from error
31 +    return {"name": path.name, "bytes": path.stat().st_size}
32  
33  
34  @router.get("/{name}")
35  def download(ticket_id: int, name: str):
36 +    try:
37 +        path = storage.resolve(settings.attachment_root, ticket_id, name)
38 +    except storage.StorageError:
39 +        path = None
40 +    if path is not None and path.is_file():
41 +        return FileResponse(path, filename=path.name)
42      row = db.get_attachment(ticket_id, name)
43      if row is None:
44          raise HTTPException(status_code=404, detail="not found")
45      return Response(row["data"], media_type="application/octet-stream")
__old hunk__
-from fastapi import APIRouter, HTTPException, UploadFile
-from fastapi.responses import Response
 
 from app import db
 
 router = APIRouter(prefix="/tickets/{ticket_id}/attachments")
 
 
 @router.post("", status_code=201)
-def upload(ticket_id: int, file: UploadFile):
-    data = file.file.read()
-    row = db.insert_attachment(ticket_id, file.filename or "file", data)
-    return {"name": row["name"], "bytes": len(data)}
 
 
 @router.get("/{name}")
 def download(ticket_id: int, name: str):
     row = db.get_attachment(ticket_id, name)
     if row is None:
         raise HTTPException(status_code=404, detail="not found")
     return Response(row["data"], media_type="application/octet-stream")


## File: 'app/attachments/storage.py'

@@ -0,0 +1,66 @@
__new hunk__
1 +"""Attachment storage on local disk: one folder per ticket under a fixed root."""
2 +from __future__ import annotations
3 +
4 +import logging
5 +import os
6 +import re
7 +import tempfile
8 +from pathlib import Path
9 +from typing import BinaryIO
10 +
11 +log = logging.getLogger(__name__)
12 +
13 +CHUNK = 64 * 1024
14 +UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")
15 +
16 +
17 +class StorageError(Exception):
18 +    pass
19 +
20 +
21 +class AttachmentExists(StorageError):
22 +    pass
23 +
24 +
25 +def safe_name(name: str) -> str:
26 +    cleaned = UNSAFE.sub("_", os.path.basename(name)).strip("._")
27 +    return cleaned[:100] or "file"
28 +
29 +
30 +def resolve(root: str, ticket_id: int, name: str) -> Path:
31 +    """Map an attachment name to its file under the ticket folder; names that leave the folder are refused."""
32 +    if "\x00" in name:
33 +        raise StorageError("invalid attachment name")
34 +    base = os.path.realpath(os.path.join(root, str(ticket_id)))
35 +    target = os.path.realpath(os.path.join(base, name))
36 +    if os.path.commonpath([base, target]) != base:
37 +        raise StorageError("attachment name leaves the ticket folder")
38 +    return Path(target)
39 +
40 +
41 +def copy_limited(source: BinaryIO, target: BinaryIO, max_bytes: int) -> int:
42 +    copied = 0
43 +    while chunk := source.read(CHUNK):
44 +        copied += len(chunk)
45 +        if copied > max_bytes:
46 +            raise StorageError(f"attachment is larger than {max_bytes} bytes")
47 +        target.write(chunk)
48 +    return copied
49 +
50 +
51 +def save(root: str, ticket_id: int, name: str, stream: BinaryIO, max_bytes: int) -> Path:
52 +    """Store a new attachment; an existing file with the same name is never overwritten."""
53 +    destination = resolve(root, ticket_id, name)
54 +    destination.parent.mkdir(parents=True, exist_ok=True)
55 +    spool = tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".upload-", delete=False)
56 +    try:
57 +        with spool:
58 +            size = copy_limited(stream, spool, max_bytes)
59 +        try:
60 +            os.link(spool.name, destination)
61 +        except FileExistsError as error:
62 +            raise AttachmentExists(f"ticket {ticket_id} already has an attachment named {destination.name}") from error
63 +    finally:
64 +        Path(spool.name).unlink(missing_ok=True)
65 +    log.info("stored attachment %s (%d bytes) for ticket %s", destination.name, size, ticket_id)
66 +    return destination


## File: 'app/config.py'

@@ -2,9 +2,10 @@ 
__new hunk__
2  from pydantic_settings import BaseSettings
3  
4  
5  class Settings(BaseSettings):
6      database_url: str
7      attachment_root: str = "/srv/attachments"
8 +    limits_path: str = "config/limits.yaml"
9  
10  
11  settings = Settings()


## File: 'tests/test_attachments.py'

@@ -0,0 +1,92 @@
__new hunk__
1 +import io
2 +import os
3 +
4 +import pytest
5 +import yaml
6 +
7 +from app.attachments import limits, storage
8 +
9 +
10 +def test_safe_name_keeps_only_the_last_component_and_plain_characters():
11 +    assert storage.safe_name("../../etc/passwd") == "passwd"
12 +    assert storage.safe_name("my report (final).pdf") == "my_report_final_.pdf"
13 +    assert storage.safe_name("...") == "file"
14 +    assert storage.safe_name("") == "file"
15 +    assert len(storage.safe_name("a" * 300)) == 100
16 +
17 +
18 +def test_save_writes_the_file_under_the_ticket_folder(tmp_path):
19 +    path = storage.save(str(tmp_path), 12, "notes.txt", io.BytesIO(b"hello"), 1024)
20 +    assert path == tmp_path.resolve() / "12" / "notes.txt"
21 +    assert path.read_bytes() == b"hello"
22 +
23 +
24 +def test_save_never_overwrites_an_existing_attachment(tmp_path):
25 +    storage.save(str(tmp_path), 12, "a_b.txt", io.BytesIO(b"one"), 1024)
26 +    with pytest.raises(storage.AttachmentExists):
27 +        storage.save(str(tmp_path), 12, storage.safe_name("a b.txt"), io.BytesIO(b"two"), 1024)
28 +    assert (tmp_path / "12" / "a_b.txt").read_bytes() == b"one"
29 +    assert sorted(p.name for p in (tmp_path / "12").iterdir()) == ["a_b.txt"]
30 +
31 +
32 +def test_a_file_over_the_limit_is_refused_and_leaves_nothing_behind(tmp_path):
33 +    with pytest.raises(storage.StorageError):
34 +        storage.save(str(tmp_path), 12, "big.bin", io.BytesIO(b"x" * 2048), 1024)
35 +    assert list((tmp_path / "12").iterdir()) == []
36 +
37 +
38 +@pytest.mark.parametrize("name", ["../13/secret.txt", "/etc/passwd", "a/../../x", "..", "x\x00y"])
39 +def test_resolve_refuses_names_that_leave_the_ticket_folder(tmp_path, name):
40 +    with pytest.raises(storage.StorageError):
41 +        storage.resolve(str(tmp_path), 12, name)
42 +
43 +
44 +def test_resolve_refuses_a_symlink_that_points_outside(tmp_path):
45 +    outside = tmp_path / "outside.txt"
46 +    outside.write_text("secret", encoding="utf-8")
47 +    folder = tmp_path / "root" / "12"
48 +    folder.mkdir(parents=True)
49 +    os.symlink(outside, folder / "link.txt")
50 +    with pytest.raises(storage.StorageError):
51 +        storage.resolve(str(tmp_path / "root"), 12, "link.txt")
52 +
53 +
54 +def test_resolve_accepts_a_plain_name(tmp_path):
55 +    assert storage.resolve(str(tmp_path), 12, "notes.txt") == tmp_path.resolve() / "12" / "notes.txt"
56 +
57 +
58 +
59 +def write(tmp_path, text):
60 +    path = tmp_path / "limits.yaml"
61 +    path.write_text(text, encoding="utf-8")
62 +    return str(path)
63 +
64 +
65 +def test_load_reads_the_limit(tmp_path):
66 +    assert limits.load_limits(write(tmp_path, "max_bytes: 5242880\n")) == {"max_bytes": 5242880}
67 +
68 +
69 +def test_a_missing_file_means_the_defaults(tmp_path):
70 +    assert limits.load_limits(str(tmp_path / "absent.yaml")) == {}
71 +
72 +
73 +def test_an_empty_file_means_the_defaults(tmp_path):
74 +    current = limits.load_limits(write(tmp_path, ""))
75 +    assert current == {}
76 +    assert limits.max_bytes(current) == limits.DEFAULT_MAX_BYTES
77 +
78 +
79 +@pytest.mark.parametrize("text", ["max_bytes: 0\n", "max_bytes: -4\n", "max_bytes: true\n", "max_bytes: lots\n",
80 +                                  "- max_bytes\n"])
81 +def test_invalid_limits_are_refused(tmp_path, text):
82 +    with pytest.raises(ValueError):
83 +        limits.load_limits(write(tmp_path, text))
84 +
85 +
86 +def test_python_tags_are_not_constructed(tmp_path):
87 +    with pytest.raises(yaml.YAMLError):
88 +        limits.load_limits(write(tmp_path, "max_bytes: !!python/name:os.getcwd\n"))
89 +
90 +
91 +def test_max_bytes_prefers_the_configured_value():
92 +    assert limits.max_bytes({"max_bytes": 5}) == 5


## File: 'requirements.txt'

@@ -1,5 +1,6 @@
__new hunk__
1  fastapi==0.115.6
2  pydantic-settings==2.7.1
3 +PyYAML==6.0.2
4  psycopg[binary]==3.2.3
5  python-multipart==0.0.20
6  uvicorn==0.34.0
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: app/attachments/routes.py
lines: 20-31
header: Missing DB insert
content:
The upload endpoint saves the file to disk via storage.save but never calls db.insert_attachment, so the attachment is never recorded in the database. This makes the db.get_attachment duplicate check at the top of the handler always return None for new uploads (it is ineffective), and the database fallback in the download endpoint will never find newly uploaded attachments. The old code called db.insert_attachment(ticket_id, file.filename or "file", data); that call was dropped in the rewrite.

--- R02 ---
file: app/attachments/routes.py
lines: 25-31
header: Possible Bug
content:
The upload endpoint no longer calls `db.insert_attachment`, so newly stored attachments exist only on disk. The duplicate check at the top of `upload` and the fallback in `download` both query `db.get_attachment`, which will never match files uploaded after this change, leaving two sources of truth. If the database is still the system of record for attachment metadata (listing, deletion, backups, or any consumer not shown here), those records are now silently missing. Confirm the DB write removal is intentional; otherwise the attachment must be recorded after `storage.save` succeeds.

--- R03 ---
file: app/attachments/storage.py
lines: 59-62
header: Portability
content:
`save` publishes the upload with `os.link`, which requires hard-link support. On filesystems where hard links are disabled or unsupported (some network/shared mounts, Windows without developer mode), every upload raises an unhandled `OSError` and returns HTTP 500, even though the payload was fully received and within the size limit. Consider publishing with `os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY)` (plus a rename from the spool) or at minimum translating the failure into a handled error instead of a 500.

--- R04 ---
file: app/attachments/storage.py
lines: 59-62
header: File Permissions
content:
The published file is a hard link to a `NamedTemporaryFile`, which is created with mode 0600, so stored attachments end up owner-read-only rather than the usual umask-derived 0644. This only matters when something other than the writing process reads the files (a separate worker/service account, a static file server, or an external scanner/backup job), but it is a silent change from normal file creation semantics.

--- R05 ---
file: app/attachments/limits.py
lines: 11-15
header: Narrow Error Handling
content:
Only `FileNotFoundError` is handled. If `settings.limits_path` points at a directory, is not readable by the service user, or contains malformed YAML, the exception escapes the `get_limits` dependency and every upload request fails with an opaque HTTP 500 that gives no hint the limits file is the cause. Catch `OSError` and `yaml.YAMLError` and surface them as a clear configuration error (or log and fall back to defaults) so the failure mode is diagnosable.

=== END OF REMARKS ===
