# Judge input item-055

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-055.json. Use only this file and the rubric.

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


## File: 'app/api/backups.py'

@@ -1,21 +1,49 @@ 
__new hunk__
1  import json
2  
3  from fastapi import APIRouter, Depends, HTTPException
4 +from fastapi.responses import JSONResponse, Response
5 +from pydantic import BaseModel
6  
7  from app.auth import require_workspace_admin
8 +from app.backup.export import build_snapshot, dump_snapshot, snapshot_to_json
9 +from app.backup.restore import apply_snapshot, load_snapshot, restore_from_upload
10 +from app.backup.storage import presign_upload
11 +from app.config import settings
12  from app.db import Session, get_session
13  
14 +
15 +class RestoreRequest(BaseModel):
16 +    upload_key: str
17 +
18 +
19 +class UploadRequest(BaseModel):
20 +    name: str
21 +
22  router = APIRouter(prefix="/workspaces/{workspace_id}")
23  
24  
25  @router.get("/export")
26 +def export(workspace_id: str, format: str = "binary", _=Depends(require_workspace_admin)):
27 +    snapshot = build_snapshot(workspace_id, settings.instance_name)
28 +    if format == "json":
29 +        return JSONResponse(json.loads(snapshot_to_json(snapshot)))
30 +    return Response(dump_snapshot(snapshot), media_type="application/octet-stream")
31 +
32 +
33 +@router.post("/import/upload-url")
34 +def upload_url(workspace_id: str, body: UploadRequest, _=Depends(require_workspace_admin)):
35 +    if "/" in body.name:
36 +        raise HTTPException(status_code=400, detail="invalid file name")
37 +    return presign_upload(workspace_id, body.name)
38 +
39 +
40 +@router.post("/restore")
41 +def restore(workspace_id: str, body: RestoreRequest, session: Session = Depends(get_session), _=Depends(require_workspace_admin)):
42 +    try:
43 +        return restore_from_upload(session, workspace_id, body.upload_key)
44 +    except ValueError as error:
45 +        raise HTTPException(status_code=400, detail=str(error)) from error
46  
47  
48  @router.post("/import")
49  def import_backup(workspace_id: str, body: dict, session: Session = Depends(get_session), _=Depends(require_workspace_admin)):
__old hunk__
 import json
 
 from fastapi import APIRouter, Depends, HTTPException
-from fastapi.responses import JSONResponse
 
 from app.auth import require_workspace_admin
-from app.backup.export import export_workspace, snapshot_to_json
-from app.backup.restore import apply_snapshot, load_snapshot
 from app.db import Session, get_session
 
 router = APIRouter(prefix="/workspaces/{workspace_id}")
 
 
 @router.get("/export")
-def export(workspace_id: str, _=Depends(require_workspace_admin)):
-    snapshot = export_workspace(workspace_id)
-    return JSONResponse(json.loads(snapshot_to_json(snapshot)))
 
 
 @router.post("/import")
 def import_backup(workspace_id: str, body: dict, session: Session = Depends(get_session), _=Depends(require_workspace_admin)):


## File: 'app/backup/export.py'

@@ -1,6 +1,7 @@ 
__new hunk__
1  import json
2  import logging
3 +import pickle
4  from datetime import datetime, timezone
5  
6  from app.backup.schema import Snapshot
7  from app.db import fetch_all

@@ -7,17 +8,29 @@ from app.db import fetch_all
__new hunk__
8  
9  log = logging.getLogger(__name__)
10  
11  
12 +MAGIC = b"LBK2"
13 +
14 +
15 +def build_snapshot(workspace_id: str, instance: str = "") -> Snapshot:
16      now = datetime.now(timezone.utc).isoformat()
17      return Snapshot(
18          workspace_id=workspace_id,
19          created_at=now,
20 +        source_instance=instance,
21          members=fetch_all("SELECT id, email, role FROM members WHERE workspace_id = %s", (workspace_id,)),
22          projects=fetch_all("SELECT id, name, archived FROM projects WHERE workspace_id = %s", (workspace_id,)),
23          documents=fetch_all("SELECT id, project_id, title, body FROM documents WHERE workspace_id = %s", (workspace_id,)),
24 +        comments=fetch_all("SELECT id, document_id, author_id, body FROM comments WHERE workspace_id = %s", (workspace_id,)),
25      )
26  
27  
28  def snapshot_to_json(snapshot: Snapshot) -> bytes:
29      return json.dumps(snapshot.__dict__, sort_keys=True).encode()
30 +
31 +
32 +def dump_snapshot(snapshot: Snapshot) -> bytes:
33 +    """Binary export: about four times faster to write and to read than the JSON one on large workspaces."""
34 +    body = MAGIC + pickle.dumps(snapshot, protocol=pickle.HIGHEST_PROTOCOL)
35 +    log.info("exported workspace %s: %s, %d bytes", snapshot.workspace_id, snapshot.counts(), len(body))
36 +    return body
__old hunk__
 
 log = logging.getLogger(__name__)
 
 
-def export_workspace(workspace_id: str) -> Snapshot:
     now = datetime.now(timezone.utc).isoformat()
     return Snapshot(
         workspace_id=workspace_id,
         created_at=now,
         members=fetch_all("SELECT id, email, role FROM members WHERE workspace_id = %s", (workspace_id,)),
         projects=fetch_all("SELECT id, name, archived FROM projects WHERE workspace_id = %s", (workspace_id,)),
         documents=fetch_all("SELECT id, project_id, title, body FROM documents WHERE workspace_id = %s", (workspace_id,)),
     )
 
 
 def snapshot_to_json(snapshot: Snapshot) -> bytes:
     return json.dumps(snapshot.__dict__, sort_keys=True).encode()


## File: 'app/backup/restore.py'

@@ -1,18 +1,33 @@ 
__new hunk__
1  import json
2  import logging
3 +import pickle
4  
5 +from app.backup.export import MAGIC
6  from app.backup.schema import Snapshot
7 +from app.backup.storage import fetch_backup, import_prefix
8  from app.db import Session
9  
10  log = logging.getLogger(__name__)
11  
12  
13  def load_snapshot(blob: bytes) -> Snapshot:
14 +    if blob.startswith(MAGIC):
15 +        return pickle.loads(blob[len(MAGIC):])
16      data = json.loads(blob)
17      return Snapshot(**data)
18  
19  
20 +def restore_from_upload(session: Session, workspace_id: str, key: str) -> dict:
21 +    """Restore a backup that the tenant admin exported from another instance and uploaded to the import prefix."""
22 +    if not key.startswith(import_prefix(workspace_id)):
23 +        raise ValueError("upload key does not belong to this workspace")
24 +    blob = fetch_backup(key)
25 +    snapshot = load_snapshot(blob)
26 +    log.info("loaded %s from %s: %s", snapshot.workspace_id, snapshot.source_instance or "unknown instance", snapshot.counts())
27 +    return apply_snapshot(session, workspace_id, snapshot)
28 +
29 +
30  def apply_snapshot(session: Session, workspace_id: str, snapshot: Snapshot) -> dict:
31      session.execute("DELETE FROM documents WHERE workspace_id = %s", (workspace_id,))
32      for project in snapshot.projects:
33          session.execute(

@@ -19,10 +34,16 @@ def apply_snapshot(session: Session, workspace_id: str, snapshot: Snapshot) -> d
__new hunk__
34              "INSERT INTO projects (id, workspace_id, name, archived) VALUES (%s, %s, %s, %s)",
35              (project["id"], workspace_id, project["name"], project["archived"]),
36          )
37      for document in snapshot.documents:
38          session.execute(
39              "INSERT INTO documents (id, workspace_id, project_id, title, body) VALUES (%s, %s, %s, %s, %s)",
40              (document["id"], workspace_id, document["project_id"], document["title"], document["body"]),
41          )
42 +    for comment in snapshot.comments:
43 +        session.execute(
44 +            "INSERT INTO comments (id, workspace_id, document_id, author_id, body) VALUES (%s, %s, %s, %s, %s)",
45 +            (comment["id"], workspace_id, comment["document_id"], comment["author_id"], comment["body"]),
46 +        )
47 +    counts = snapshot.counts()
48 +    log.info("restored %s into %s", counts, workspace_id)
49 +    return {"projects": counts["projects"], "documents": counts["documents"], "comments": counts["comments"]}
__old hunk__
             "INSERT INTO projects (id, workspace_id, name, archived) VALUES (%s, %s, %s, %s)",
             (project["id"], workspace_id, project["name"], project["archived"]),
         )
     for document in snapshot.documents:
         session.execute(
             "INSERT INTO documents (id, workspace_id, project_id, title, body) VALUES (%s, %s, %s, %s, %s)",
             (document["id"], workspace_id, document["project_id"], document["title"], document["body"]),
         )
-    log.info("restored %d projects and %d documents into %s", len(snapshot.projects), len(snapshot.documents), workspace_id)
-    return {"projects": len(snapshot.projects), "documents": len(snapshot.documents)}


## File: 'app/backup/schema.py'

@@ -5,6 +5,17 @@ 
__new hunk__
5  class Snapshot:
6      workspace_id: str
7      created_at: str
8      members: list[dict] = field(default_factory=list)
9      projects: list[dict] = field(default_factory=list)
10      documents: list[dict] = field(default_factory=list)
11 +    comments: list[dict] = field(default_factory=list)
12 +    version: int = 2
13 +    source_instance: str = ""
14 +
15 +    def counts(self) -> dict[str, int]:
16 +        return {
17 +            "members": len(self.members),
18 +            "projects": len(self.projects),
19 +            "documents": len(self.documents),
20 +            "comments": len(self.comments),
21 +        }


## File: 'app/backup/storage.py'

@@ -0,0 +1,58 @@
__new hunk__
1 +import logging
2 +import time
3 +
4 +import boto3
5 +from botocore.exceptions import BotoCoreError, ClientError
6 +
7 +from app.config import settings
8 +
9 +log = logging.getLogger(__name__)
10 +
11 +CHUNK = 1024 * 1024
12 +MAX_BYTES = 512 * 1024 * 1024
13 +RETRIES = 3
14 +
15 +_s3 = boto3.client("s3", endpoint_url=settings.s3_endpoint)
16 +
17 +
18 +class BackupTooLarge(RuntimeError):
19 +    pass
20 +
21 +
22 +def import_prefix(workspace_id: str) -> str:
23 +    return f"imports/{workspace_id}/"
24 +
25 +
26 +def presign_upload(workspace_id: str, name: str, expires: int = 900) -> dict:
27 +    """URL the tenant admin uses to put a backup exported from another instance into the import prefix."""
28 +    key = import_prefix(workspace_id) + name
29 +    url = _s3.generate_presigned_url(
30 +        "put_object",
31 +        Params={"Bucket": settings.backup_bucket, "Key": key},
32 +        ExpiresIn=expires,
33 +    )
34 +    return {"key": key, "url": url}
35 +
36 +
37 +def fetch_backup(key: str) -> bytes:
38 +    """Read an uploaded backup from object storage, retrying transient errors."""
39 +    last: Exception | None = None
40 +    for attempt in range(1, RETRIES + 1):
41 +        try:
42 +            return _read(key)
43 +        except (BotoCoreError, ClientError) as error:
44 +            last = error
45 +            log.warning("reading %s failed (attempt %d/%d): %s", key, attempt, RETRIES, error)
46 +            time.sleep(2**attempt)
47 +    raise RuntimeError(f"could not read {key}") from last
48 +
49 +
50 +def _read(key: str) -> bytes:
51 +    response = _s3.get_object(Bucket=settings.backup_bucket, Key=key)
52 +    received = bytearray()
53 +    for chunk in response["Body"].iter_chunks(CHUNK):
54 +        received.extend(chunk)
55 +        if len(received) > MAX_BYTES:
56 +            raise BackupTooLarge(key)
57 +        log.debug("read %d bytes of %s", len(received), key)
58 +    return bytes(received)


## File: 'tests/test_backup_roundtrip.py'

@@ -0,0 +1,65 @@
__new hunk__
1 +import pytest
2 +
3 +from app.backup import restore, storage
4 +from app.backup.export import dump_snapshot, snapshot_to_json
5 +from app.backup.restore import load_snapshot
6 +from app.backup.schema import Snapshot
7 +
8 +
9 +def make_snapshot() -> Snapshot:
10 +    return Snapshot(
11 +        workspace_id="ws_1",
12 +        created_at="2026-12-01T10:00:00+00:00",
13 +        members=[{"id": "m1", "email": "a@example.com", "role": "admin"}],
14 +        projects=[{"id": "p1", "name": "Launch", "archived": False}],
15 +        documents=[{"id": "d1", "project_id": "p1", "title": "Plan", "body": "text"}],
16 +        comments=[{"id": "c1", "document_id": "d1", "author_id": "m1", "body": "ok"}],
17 +        source_instance="eu-1",
18 +    )
19 +
20 +
21 +def test_binary_round_trip():
22 +    snapshot = make_snapshot()
23 +    assert load_snapshot(dump_snapshot(snapshot)) == snapshot
24 +
25 +
26 +def test_legacy_json_still_loads():
27 +    snapshot = make_snapshot()
28 +    assert load_snapshot(snapshot_to_json(snapshot)) == snapshot
29 +
30 +
31 +def test_counts():
32 +    assert make_snapshot().counts() == {"members": 1, "projects": 1, "documents": 1, "comments": 1}
33 +
34 +
35 +def test_restore_rejects_foreign_prefix():
36 +    with pytest.raises(ValueError):
37 +        restore.restore_from_upload(None, "ws_1", "imports/ws_2/backup.lbk")
38 +
39 +
40 +def test_restore_reads_uploaded_file(monkeypatch):
41 +    snapshot = make_snapshot()
42 +    monkeypatch.setattr(restore, "fetch_backup", lambda key: dump_snapshot(snapshot))
43 +    seen = []
44 +
45 +    class FakeSession:
46 +        def execute(self, sql, params=()):
47 +            seen.append(sql.split()[0])
48 +
49 +    result = restore.restore_from_upload(FakeSession(), "ws_1", "imports/ws_1/backup.lbk")
50 +    assert result == {"projects": 1, "documents": 1, "comments": 1}
51 +    assert seen.count("INSERT") == 3
52 +
53 +
54 +def test_fetch_retries_then_gives_up(monkeypatch):
55 +    calls = []
56 +
57 +    def flaky(key):
58 +        calls.append(key)
59 +        raise storage.ClientError({"Error": {"Code": "500"}}, "GetObject")
60 +
61 +    monkeypatch.setattr(storage, "_read", flaky)
62 +    monkeypatch.setattr(storage.time, "sleep", lambda seconds: None)
63 +    with pytest.raises(RuntimeError):
64 +        storage.fetch_backup("imports/ws_1/backup.lbk")
65 +    assert len(calls) == storage.RETRIES
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (13) ===

--- R01 ---
file: app/backup/restore.py
lines: 14-15
header: RCE via pickle
content:
`pickle.loads` on user-supplied data (uploaded to S3 via a presigned URL) allows arbitrary code execution. The `MAGIC` prefix check is trivially bypassed—an attacker who can place a file in the import prefix (compromised admin, S3 misconfiguration, intercepted presigned URL) can craft a pickle that executes arbitrary Python during deserialization. Even within the trust model of "workspace admin only," a single compromised admin account yields full server RCE. Consider deserializing with a restricted `Unpickler` that only permits the `Snapshot` dataclass and its contained types, or stick to the JSON format for the upload path.

--- R02 ---
file: app/backup/restore.py
lines: 14-15
header: Remote Code Execution
content:
`load_snapshot` calls `pickle.loads` on any blob that starts with `MAGIC`, and `restore_from_upload` passes it a file the workspace admin uploaded through a presigned URL. Any tenant admin can upload `LBK2` followed by a crafted pickle and run arbitrary code on the server, with access to its credentials and other tenants' data. The prefix check and size limit do not prevent this. The binary format needs a data-only encoding (for example compressed JSON with schema validation), changed in both `dump_snapshot` and `load_snapshot`.

--- R03 ---
file: app/api/backups.py
lines: 26
header: Breaking Change
content:
`GET /export` used to return JSON, but without a `format` parameter it now returns an opaque binary body. Existing clients that call it unchanged will fail to parse the response or to send it back to `/import`, which expects a JSON object. Keep JSON as the default and make binary opt-in.

--- R04 ---
file: app/api/backups.py
lines: 42-45
header: (none)
content:
The restore endpoint only translates `ValueError` into a 400. `fetch_backup`/`_read` raise `BackupTooLarge`, which derives from `RuntimeError`, so an uploaded backup over `MAX_BYTES` (512 MB) surfaces as an unhandled 500 with no useful message to the caller. Catch it explicitly and return a 413/400.

--- R05 ---
file: app/backup/restore.py
lines: 25
header: (none)
content:
`restore_from_upload` only checks that the object key lives under the workspace's import prefix; it never compares `snapshot.workspace_id` with the `workspace_id` being restored. An admin who exports workspace A and uploads it under workspace B's prefix will wipe B's documents and insert A's rows (with A's project/document ids), silently corrupting or cross-contaminating tenant data. The snapshot's own workspace id should be validated before applying it.

--- R06 ---
file: app/api/backups.py
lines: 26
header: Breaking Change
content:
`/export` used to return JSON, but now returns the binary pickle format unless `format=json` is passed. Existing callers that send no parameter will fail to parse the response, and the downloaded file can no longer be sent to the JSON-body `/import` endpoint.

--- R07 ---
file: app/backup/restore.py
lines: 13-17
header: RCE via Pickle
content:
`load_snapshot` unpickles bytes that come straight from an object uploaded through the presigned URL issued by `upload_url`. Any workspace admin can put arbitrary content at `imports/<workspace_id>/<name>` and then call `/restore`, which executes whatever Python the pickle stream contains on the server (classic `pickle.loads` gadget chain). The `MAGIC` prefix is not a signature and is trivially forged, so this turns a backup-import feature into remote code execution. Backups should be exchanged in a data-only format (the existing JSON path) or, if binary is required, a non-executable encoding plus an HMAC signature check.

--- R08 ---
file: app/backup/restore.py
lines: 31
header: Missing comment cleanup
content:
`apply_snapshot` deletes existing documents before re-inserting, but does not delete existing comments. If the `comments` table does not have an `ON DELETE CASCADE` foreign key to `documents`, a restore into a workspace that already has comments will either fail with a duplicate-key error on the `INSERT INTO comments` or leave stale/orphaned comment rows. Add a `DELETE FROM comments WHERE workspace_id = %s` before the insert loop (or confirm the schema cascades and document that assumption).

--- R09 ---
file: app/backup/restore.py
lines: 14-17
header: Remote Code Execution
content:
`load_snapshot` calls `pickle.loads` on any blob starting with `MAGIC`, and `restore_from_upload` feeds it a file the tenant admin uploaded through the presigned URL. The prefix check and the public `LBK2` header do not make the content trusted, so any workspace admin can upload a crafted pickle, call `/restore` and run arbitrary code on the server. Use a data-only format; `dump_snapshot` must change together with this fix, to `MAGIC + snapshot_to_json(snapshot)`.

--- R10 ---
file: app/backup/storage.py
lines: 43-46
header: (none)
content:
The retry loop treats every `ClientError` as transient, so a permanent failure such as `NoSuchKey` or `AccessDenied` is retried three times, and `time.sleep(2**attempt)` also runs after the final attempt. A restore of a missing or non-readable key therefore blocks the request for ~14 seconds before raising, and this happens inside a synchronous FastAPI handler that occupies a threadpool worker. Only retry retryable errors and skip the sleep on the last attempt.

--- R11 ---
file: app/backup/storage.py
lines: 43-46
header: Error Handling
content:
Every `ClientError` is treated as transient, including permanent ones such as `NoSuchKey` when the admin calls `/restore` before the upload finished or with a mistyped key. The request sleeps 2, 4 and 8 seconds (the last one after the final attempt, for nothing), then raises `RuntimeError`. The route only catches `ValueError`, so the user gets a 500 instead of a clear client error.

--- R12 ---
file: app/backup/storage.py
lines: 18-19
header: Unhandled Error
content:
`BackupTooLarge` subclasses `RuntimeError`, while the `/restore` route only converts `ValueError` into a 400. An upload larger than `MAX_BYTES` therefore produces a 500 rather than telling the admin the file is too large.

--- R13 ---
file: app/backup/storage.py
lines: 41-46
header: Error Handling
content:
A permanent `NoSuchKey` error (mistyped key, or `/restore` called before the upload finished) is retried like a transient one, including a sleep after the last attempt. The request blocks for about 14 seconds and then raises `RuntimeError`, which the route does not catch, so the caller gets a 500 instead of a 400.

=== END OF REMARKS ===
