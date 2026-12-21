# Judge input item-200

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-200.json. Use only this file and the rubric.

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


## File: 'tests/test_tracking.py'

@@ -0,0 +1,105 @@
__new hunk__
1 +import logging
2 +
3 +import pytest
4 +
5 +from tracking import cache, client, repository, settings, tasks
6 +
7 +SHIPMENT = repository.Shipment("s1", "REF-1", "ups", "1Z999", "in_transit")
8 +
9 +
10 +class FakeResponse:
11 +    def __init__(self, body=None):
12 +        self.body = body or {}
13 +
14 +    def raise_for_status(self):
15 +        return None
16 +
17 +    def json(self):
18 +        return self.body
19 +
20 +
21 +def test_carrier_for_known_and_unknown_prefixes():
22 +    assert client.carrier_for("1Z999") == "ups"
23 +    assert client.carrier_for("jd0123") == "dhl"
24 +    assert client.carrier_for("zz123") == "unknown"
25 +
26 +
27 +def test_get_status_quotes_the_path_and_sets_a_timeout(monkeypatch):
28 +    seen = {}
29 +
30 +    def fake_get(url, timeout=None):
31 +        seen["url"] = url
32 +        seen["timeout"] = timeout
33 +        return FakeResponse({"status": "delivered"})
34 +
35 +    monkeypatch.setattr(client._session, "get", fake_get)
36 +    assert client.get_status("ups", "1Z 999/../x") == "delivered"
37 +    assert seen["url"].endswith("/ups/1Z%20999%2F..%2Fx")
38 +    assert seen["timeout"] == client.TIMEOUT
39 +
40 +
41 +def test_snapshot_round_trip_and_missing_file(tmp_path):
42 +    target = tmp_path / "snapshot.json"
43 +    assert cache.load_snapshot(target) == {}
44 +    cache.save_snapshot(target, {"s1": "delivered"})
45 +    assert cache.load_snapshot(target) == {"s1": "delivered"}
46 +    assert [entry.name for entry in tmp_path.iterdir()] == ["snapshot.json"]
47 +
48 +
49 +def test_a_failed_snapshot_write_keeps_the_old_file_and_leaves_no_temp_file(tmp_path, monkeypatch):
50 +    target = tmp_path / "snapshot.json"
51 +    cache.save_snapshot(target, {"s1": "old"})
52 +
53 +    def fail(*args, **kwargs):
54 +        raise OSError("disk full")
55 +
56 +    monkeypatch.setattr(cache.os, "replace", fail)
57 +    with pytest.raises(OSError):
58 +        cache.save_snapshot(target, {"s1": "new"})
59 +    monkeypatch.undo()
60 +    assert cache.load_snapshot(target) == {"s1": "old"}
61 +    assert [entry.name for entry in tmp_path.iterdir()] == ["snapshot.json"]
62 +
63 +
64 +def test_post_status_sends_the_status_to_the_crm(monkeypatch):
65 +    seen = {}
66 +
67 +    def fake_post(url, json=None, headers=None, **kwargs):
68 +        seen.update(url=url, json=json, headers=headers)
69 +        return FakeResponse()
70 +
71 +    monkeypatch.setattr(settings, "CRM_TOKEN", "test-token")
72 +    monkeypatch.setattr(client.requests, "post", fake_post)
73 +    client.post_status("REF 1", "delivered")
74 +    assert seen["url"].endswith("/shipments/REF%201/status")
75 +    assert seen["json"] == {"status": "delivered"}
76 +    assert seen["headers"]["Authorization"] == "Bearer test-token"
77 +
78 +
79 +def test_refresh_shipment_saves_the_status(monkeypatch):
80 +    saved = []
81 +    monkeypatch.setattr(tasks.repository, "get_shipment", lambda shipment_id: SHIPMENT)
82 +    monkeypatch.setattr(tasks.client, "get_status", lambda carrier, number: "delivered")
83 +    monkeypatch.setattr(tasks.repository, "save_status", lambda shipment_id, status: saved.append((shipment_id, status)))
84 +    assert tasks.refresh_shipment("s1") == "delivered"
85 +    assert saved == [("s1", "delivered")]
86 +
87 +
88 +def test_refresh_shipment_logs_and_re_raises_a_failure(monkeypatch, caplog):
89 +    def boom(carrier, number):
90 +        raise RuntimeError("carrier api broke")
91 +
92 +    monkeypatch.setattr(tasks.repository, "get_shipment", lambda shipment_id: SHIPMENT)
93 +    monkeypatch.setattr(tasks.client, "get_status", boom)
94 +    with caplog.at_level(logging.ERROR):
95 +        with pytest.raises(RuntimeError):
96 +            tasks.refresh_shipment("s1")
97 +    assert "status refresh failed for shipment s1" in caplog.text
98 +
99 +
100 +def test_push_status_to_crm_posts_the_stored_status(monkeypatch):
101 +    posted = []
102 +    monkeypatch.setattr(tasks.repository, "get_shipment", lambda shipment_id: SHIPMENT)
103 +    monkeypatch.setattr(tasks.client, "post_status", lambda reference, status: posted.append((reference, status)))
104 +    tasks.push_status_to_crm("s1")
105 +    assert posted == [("REF-1", "in_transit")]


## File: 'tracking/cache.py'

@@ -0,0 +1,26 @@
__new hunk__
1 +import contextlib
2 +import json
3 +import os
4 +import tempfile
5 +from pathlib import Path
6 +
7 +
8 +def save_snapshot(path: Path, statuses: dict[str, str]) -> None:
9 +    """Write the status snapshot so that readers see either the old file or the complete new one."""
10 +    descriptor, temp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
11 +    try:
12 +        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
13 +            json.dump(statuses, handle, sort_keys=True)
14 +            handle.flush()
15 +            os.fsync(handle.fileno())
16 +        os.replace(temp_name, path)
17 +    finally:
18 +        with contextlib.suppress(FileNotFoundError):
19 +            os.unlink(temp_name)
20 +
21 +
22 +def load_snapshot(path: Path) -> dict[str, str]:
23 +    try:
24 +        return json.loads(path.read_text(encoding="utf-8"))
25 +    except FileNotFoundError:
26 +        return {}


## File: 'tracking/client.py'

@@ -1,9 +1,34 @@ 
__new hunk__
1 +from functools import lru_cache
2 +from urllib.parse import quote
3 +
4  import requests
5  
6  from tracking import settings
7  
8 +TIMEOUT = (3.05, 10)
9 +PREFIXES = {"1Z": "ups", "JD": "dhl", "RR": "post"}
10 +
11 +_session = requests.Session()
12 +
13 +
14 +@lru_cache(maxsize=256)
15 +def carrier_for(tracking_number: str) -> str:
16 +    return PREFIXES.get(tracking_number[:2].upper(), "unknown")
17 +
18  
19  def get_status(carrier: str, tracking_number: str) -> str:
20 +    url = f"{settings.CARRIER_URL}/{quote(carrier, safe='')}/{quote(tracking_number, safe='')}"
21 +    response = _session.get(url, timeout=TIMEOUT)
22      response.raise_for_status()
23      return response.json()["status"]
24 +
25 +
26 +def post_status(reference: str, status: str) -> None:
27 +    if not settings.CRM_TOKEN:
28 +        raise RuntimeError("CRM_TOKEN is not set")
29 +    response = requests.post(
30 +        f"{settings.CRM_URL}/shipments/{quote(reference, safe='')}/status",
31 +        json={"status": status},
32 +        headers={"Authorization": f"Bearer {settings.CRM_TOKEN}"},
33 +    )
34 +    response.raise_for_status()
__old hunk__
 import requests
 
 from tracking import settings
 
 
 def get_status(carrier: str, tracking_number: str) -> str:
-    response = requests.get(f"{settings.CARRIER_URL}/{carrier}/{tracking_number}")
     response.raise_for_status()
     return response.json()["status"]


## File: 'tracking/repository.py'

@@ -3,17 +3,25 @@ 
__new hunk__
3  from tracking.db import connection
4  
5  Shipment = namedtuple("Shipment", "id reference carrier tracking_number status")
6  
7  
8 +def get_shipment(shipment_id: str) -> Shipment:
9      with connection() as conn:
10          row = conn.execute(
11              "SELECT id::text, reference, carrier, tracking_number, status FROM shipments WHERE id = %s",
12              (shipment_id,),
13          ).fetchone()
14 +    if row is None:
15 +        raise LookupError(f"unknown shipment {shipment_id}")
16      return Shipment(*row)
17  
18  
19 +def save_status(shipment_id: str, status: str) -> None:
20      with connection() as conn:
21          conn.execute("UPDATE shipments SET status = %s WHERE id = %s", (status, shipment_id))
22 +
23 +
24 +def all_statuses() -> dict[str, str]:
25 +    with connection() as conn:
26 +        rows = conn.execute("SELECT id::text, status FROM shipments WHERE status IS NOT NULL").fetchall()
27 +    return {row[0]: row[1] for row in rows}
__old hunk__
 from tracking.db import connection
 
 Shipment = namedtuple("Shipment", "id reference carrier tracking_number status")
 
 
-def get_shipment(shipment_id):
     with connection() as conn:
         row = conn.execute(
             "SELECT id::text, reference, carrier, tracking_number, status FROM shipments WHERE id = %s",
             (shipment_id,),
         ).fetchone()
     return Shipment(*row)
 
 
-def save_status(shipment_id, status):
     with connection() as conn:
         conn.execute("UPDATE shipments SET status = %s WHERE id = %s", (status, shipment_id))


## File: 'tracking/settings.py'

@@ -1,3 +1,6 @@ 
__new hunk__
1  import os
2  
3  CARRIER_URL = os.environ.get("CARRIER_URL", "http://carrier-gateway:8080/v1")
4 +CRM_URL = os.environ.get("CRM_URL", "http://crm-gateway:8080/api")
5 +CRM_TOKEN = os.environ.get("CRM_TOKEN", "")
6 +SNAPSHOT_PATH = os.environ.get("SNAPSHOT_PATH", "/var/lib/tracking/statuses.json")


## File: 'tracking/tasks.py'

@@ -1,14 +1,40 @@ 
__new hunk__
1  import logging
2 +from pathlib import Path
3  
4 +import requests
5 +
6 +from tracking import cache, client, repository, settings
7  from tracking.celery_app import app
8  
9  log = logging.getLogger(__name__)
10  
11  
12 +@app.task(
13 +    autoretry_for=(requests.ConnectionError, requests.Timeout),
14 +    retry_backoff=True,
15 +    retry_kwargs={"max_retries": 4},
16 +)
17 +def refresh_shipment(shipment_id: str) -> str:
18      shipment = repository.get_shipment(shipment_id)
19 +    carrier = shipment.carrier or client.carrier_for(shipment.tracking_number)
20 +    try:
21 +        status = client.get_status(carrier, shipment.tracking_number)
22 +    except Exception:
23 +        log.exception("status refresh failed for shipment %s", shipment_id)
24 +        raise
25      repository.save_status(shipment_id, status)
26      return status
27 +
28 +
29 +@app.task
30 +def push_status_to_crm(shipment_id: str) -> None:
31 +    shipment = repository.get_shipment(shipment_id)
32 +    client.post_status(shipment.reference, shipment.status)
33 +    log.info("shipment %s pushed to the CRM", shipment_id)
34 +
35 +
36 +@app.task
37 +def write_snapshot() -> int:
38 +    statuses = repository.all_statuses()
39 +    cache.save_snapshot(Path(settings.SNAPSHOT_PATH), statuses)
40 +    return len(statuses)
__old hunk__
 import logging
 
-from tracking import client, repository
 from tracking.celery_app import app
 
 log = logging.getLogger(__name__)
 
 
-@app.task
-def refresh_shipment(shipment_id):
     shipment = repository.get_shipment(shipment_id)
-    status = client.get_status(shipment.carrier, shipment.tracking_number)
     repository.save_status(shipment_id, status)
     return status
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (12) ===

--- R01 ---
file: tracking/client.py
lines: 29-33
header: Missing Timeout
content:
The `requests.post` call in `post_status` has no `timeout` parameter, unlike the `get_status` method which uses `TIMEOUT`. If the CRM endpoint is unresponsive, the task will hang indefinitely, potentially blocking a Celery worker.

--- R02 ---
file: tracking/tasks.py
lines: 32
header: Null Status Pushed
content:
If a shipment's status is NULL in the database (which is allowed, as `all_statuses` filters for non-NULL rows), `push_status_to_crm` will send `{"status": None}` to the CRM. The function should guard against a null status before posting.

--- R03 ---
file: tracking/client.py
lines: 29-33
header: Missing Timeout
content:
`post_status` calls `requests.post` with no `timeout`, while the same PR adds `TIMEOUT` for `get_status`. If the CRM gateway accepts the connection but never replies, the `push_status_to_crm` Celery task blocks forever and ties up a worker. `requests.Timeout` is also what the retry config in `refresh_shipment` relies on, so a hang here would never raise.

--- R04 ---
file: tracking/cache.py
lines: 10
header: File Permissions
content:
`tempfile.mkstemp` creates the temp file with mode 0600, and `os.replace` moves it over the target. The snapshot therefore ends up readable only by the writing user, whatever the previous file's mode was. If another process or user (for example a separate reader service) reads `SNAPSHOT_PATH`, it fails with `PermissionError` after the first write by this task.

--- R05 ---
file: tracking/tasks.py
lines: 13
header: Incomplete Retry Coverage
content:
`autoretry_for` only lists `requests.ConnectionError` and `requests.Timeout`, but `client.get_status` also raises `requests.HTTPError` via `raise_for_status()` for 4xx/5xx responses. Transient 5xx errors (e.g., 503 Service Unavailable) from the carrier API will not be retried, even though they are typically transient.

--- R06 ---
file: tracking/tasks.py
lines: 31-32
header: Null Status Push
content:
`push_status_to_crm` forwards `shipment.status` unconditionally. `repository.all_statuses` explicitly filters `WHERE status IS NOT NULL`, which shows NULL statuses exist in the schema; for such a shipment the task posts `{"status": null}` to the CRM instead of skipping. Guard against an empty status.

--- R07 ---
file: tracking/client.py
lines: 29-33
header: Missing Timeout
content:
`post_status` calls `requests.post` without a `timeout`, unlike `get_status` which now passes `TIMEOUT`. Any CRM that accepts the connection but never responds will block the Celery worker task indefinitely, and with a busy worker pool this can exhaust all concurrency slots. Add the same timeout used for carrier calls.

--- R08 ---
file: tracking/cache.py
lines: 10
header: Missing Parent Dir
content:
`mkstemp(dir=path.parent)` raises `FileNotFoundError` when the parent directory does not exist. With the default `SNAPSHOT_PATH` of `/var/lib/tracking/statuses.json`, `write_snapshot` fails on every run in any environment where that directory is not pre-created or mounted. Creating the directory first makes the task self-sufficient.

--- R09 ---
file: tracking/cache.py
lines: 16
header: Snapshot Permissions
content:
`tempfile.mkstemp` creates the temp file with mode 0600, and `os.replace` preserves that mode, so the resulting snapshot.json is only readable by the user that wrote it. If the snapshot is consumed by another process or user (e.g. a web reader running as a different account, or a sidecar container), reads fail with PermissionError. Set an explicit mode before the rename.

--- R10 ---
file: tracking/tasks.py
lines: 32
header: Possible Bug
content:
`push_status_to_crm` sends `shipment.status` without checking it. The `status` column is nullable (`all_statuses` filters `status IS NOT NULL`), so a shipment that was never refreshed is pushed to the CRM as `{"status": null}`. This can overwrite a valid CRM status with null.

--- R11 ---
file: tracking/client.py
lines: 29-33
header: Missing Timeout
content:
`post_status` calls `requests.post` without a `timeout`, and `requests` has no default timeout. If the CRM gateway accepts the connection but never answers, `push_status_to_crm` blocks its Celery worker process indefinitely. Enough stuck tasks can exhaust the worker pool. This PR adds `TIMEOUT` to `get_status` for exactly this reason but leaves the new CRM call without one. `test_post_status_sends_the_status_to_the_crm` cannot catch it, because `fake_post` accepts `**kwargs` and never checks for `timeout`.

--- R12 ---
file: tracking/tasks.py
lines: 30-33
header: Null status push
content:
`push_status_to_crm` calls `client.post_status(shipment.reference, shipment.status)` without checking whether `shipment.status` is `None`. A shipment that has not yet been refreshed will have a `NULL` status in the database, so this task would send `{"status": null}` to the CRM endpoint. If the CRM does not expect a null body value, this could cause an error or silently corrupt the record. A guard (e.g. `if shipment.status is None: return`) or a `ValueError` would make the intent explicit.

=== END OF REMARKS ===
