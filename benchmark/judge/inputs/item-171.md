# Judge input item-171

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-171.json. Use only this file and the rubric.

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


## File: 'app/intake.py'

@@ -1,19 +1,34 @@ 
__new hunk__
1 +import hashlib
2  import logging
3  
4  from fastapi import APIRouter, HTTPException, Request
5  
6 +from app import queue, receivers, settings, signature
7  
8  log = logging.getLogger(__name__)
9  router = APIRouter()
10  
11  
12 +def fallback_id(body: bytes) -> str:
13 +    return hashlib.sha1(body).hexdigest()
14 +
15 +
16  @router.post("/webhooks/{receiver}", status_code=202)
17  async def receive(receiver: str, request: Request):
18 +    if not receivers.is_known(receiver):
19          raise HTTPException(status_code=404)
20      body = await request.body()
21      if len(body) > settings.MAX_BODY_BYTES:
22          raise HTTPException(status_code=413)
23 +    try:
24 +        signature.verify(body, request.headers.get("x-signature"), settings.WEBHOOK_SECRET)
25 +    except signature.BadSignature as error:
26 +        log.warning("rejected a webhook for %s: %s", receiver, error)
27 +        raise HTTPException(status_code=401) from error
28 +    try:
29 +        delivery_id = request.headers["x-delivery-id"]
30 +    except KeyError:
31 +        delivery_id = fallback_id(body)
32      queue.enqueue(receiver, body)
33 +    log.info("accepted webhook %s for %s", delivery_id, receiver)
34      return {"queued": True}
__old hunk__
 import logging
 
 from fastapi import APIRouter, HTTPException, Request
 
-from app import queue, settings
 
 log = logging.getLogger(__name__)
 router = APIRouter()
 
 
 @router.post("/webhooks/{receiver}", status_code=202)
 async def receive(receiver: str, request: Request):
-    if receiver not in settings.RECEIVERS:
         raise HTTPException(status_code=404)
     body = await request.body()
     if len(body) > settings.MAX_BODY_BYTES:
         raise HTTPException(status_code=413)
     queue.enqueue(receiver, body)
     return {"queued": True}


## File: 'app/receivers.py'

@@ -0,0 +1,22 @@
__new hunk__
1 +"""The webhook receivers this service accepts, read from a YAML file."""
2 +from __future__ import annotations
3 +
4 +import functools
5 +
6 +import yaml
7 +
8 +from app import settings
9 +
10 +
11 +@functools.lru_cache(maxsize=1)
12 +def load() -> frozenset[str]:
13 +    with open(settings.RECEIVERS_PATH, encoding="utf-8") as handle:
14 +        data = yaml.load(handle.read(), Loader=yaml.SafeLoader)
15 +    names = data.get("receivers") if isinstance(data, dict) else None
16 +    if not isinstance(names, list) or not names or not all(isinstance(name, str) and name for name in names):
17 +        raise ValueError("the receivers file must list at least one receiver name")
18 +    return frozenset(names)
19 +
20 +
21 +def is_known(name: str) -> bool:
22 +    return name in load()


## File: 'app/settings.py'

@@ -2,6 +2,8 @@ 
__new hunk__
2  import os
3  
4  DATABASE_URL = os.environ["DATABASE_URL"]
5  WEBHOOK_SECRET = os.environ["WEBHOOK_SECRET"]
6  MAX_BODY_BYTES = int(os.environ.get("MAX_BODY_BYTES", "262144"))
7 +REPLAY_WINDOW_SECONDS = int(os.environ.get("REPLAY_WINDOW_SECONDS", "300"))
8 +SKIP_SIGNATURE = bool(os.environ.get("WEBHOOK_SKIP_SIGNATURE", "false"))
9 +RECEIVERS_PATH = os.environ.get("RECEIVERS_PATH", "config/receivers.yaml")
__old hunk__
 import os
 
 DATABASE_URL = os.environ["DATABASE_URL"]
 WEBHOOK_SECRET = os.environ["WEBHOOK_SECRET"]
 MAX_BODY_BYTES = int(os.environ.get("MAX_BODY_BYTES", "262144"))
-RECEIVERS = ("billing", "shipping", "support")


## File: 'app/signature.py'

@@ -0,0 +1,39 @@
__new hunk__
1 +"""Webhook signature check: HMAC-SHA256 over '<timestamp>.<body>', sent as 't=<unix time>,v1=<hex digest>'."""
2 +from __future__ import annotations
3 +
4 +import hashlib
5 +import hmac
6 +import time
7 +
8 +from app import settings
9 +
10 +
11 +class BadSignature(Exception):
12 +    pass
13 +
14 +
15 +def parse_header(header: str, schemes: frozenset[str] = frozenset({"v1"})) -> tuple[int, str]:
16 +    fields = dict(part.split("=", 1) for part in header.split(",") if "=" in part)
17 +    try:
18 +        timestamp = int(fields["t"])
19 +    except (KeyError, ValueError) as error:
20 +        raise BadSignature("missing or malformed timestamp") from error
21 +    for scheme in sorted(schemes):
22 +        if scheme in fields:
23 +            return timestamp, fields[scheme]
24 +    raise BadSignature("no accepted signature scheme")
25 +
26 +
27 +def verify(body: bytes, header: str | None, secret: str, now: float | None = None) -> None:
28 +    if settings.SKIP_SIGNATURE:
29 +        return
30 +    if not header:
31 +        raise BadSignature("missing signature header")
32 +    timestamp, received = parse_header(header)
33 +    current = time.time() if now is None else now
34 +    if abs(current - timestamp) > settings.REPLAY_WINDOW_SECONDS:
35 +        raise BadSignature("timestamp outside the replay window")
36 +    signed = f"{timestamp}.".encode("utf-8") + body
37 +    expected = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
38 +    if not hmac.compare_digest(expected.encode("utf-8"), received.encode("utf-8")):
39 +        raise BadSignature("signature mismatch")


## File: 'tests/test_webhooks.py'

@@ -0,0 +1,92 @@
__new hunk__
1 +import hashlib
2 +import hmac
3 +import os
4 +import time
5 +
6 +os.environ.setdefault("DATABASE_URL", "postgres://example.invalid/app")
7 +os.environ.setdefault("WEBHOOK_SECRET", "unit-test-secret")
8 +
9 +import pytest
10 +from fastapi import FastAPI
11 +from fastapi.testclient import TestClient
12 +
13 +from app import intake, receivers, settings, signature
14 +
15 +SECRET = "unit-test-secret"
16 +BODY = b'{"event": "invoice.paid"}'
17 +
18 +
19 +def sign(body, timestamp=None, secret=SECRET):
20 +    stamp = int(time.time()) if timestamp is None else timestamp
21 +    digest = hmac.new(secret.encode("utf-8"), f"{stamp}.".encode("utf-8") + body, hashlib.sha256).hexdigest()
22 +    return f"t={stamp},v1={digest}"
23 +
24 +
25 +@pytest.fixture(autouse=True)
26 +def enforce_signatures(monkeypatch):
27 +    monkeypatch.setattr(settings, "SKIP_SIGNATURE", False)
28 +    monkeypatch.setattr(settings, "WEBHOOK_SECRET", SECRET)
29 +    monkeypatch.setattr(settings, "REPLAY_WINDOW_SECONDS", 300)
30 +
31 +
32 +@pytest.fixture
33 +def client(tmp_path, monkeypatch):
34 +    path = tmp_path / "receivers.yaml"
35 +    path.write_text("receivers:\n  - billing\n", encoding="utf-8")
36 +    monkeypatch.setattr(settings, "RECEIVERS_PATH", str(path))
37 +    receivers.load.cache_clear()
38 +    queued = []
39 +    monkeypatch.setattr(intake.queue, "enqueue", lambda receiver, body: queued.append((receiver, body)))
40 +    app = FastAPI()
41 +    app.include_router(intake.router)
42 +    test_client = TestClient(app)
43 +    test_client.queued = queued
44 +    yield test_client
45 +    receivers.load.cache_clear()
46 +
47 +
48 +def test_a_correct_signature_is_accepted():
49 +    signature.verify(BODY, sign(BODY), SECRET)
50 +
51 +
52 +def test_a_wrong_secret_is_rejected():
53 +    with pytest.raises(signature.BadSignature):
54 +        signature.verify(BODY, sign(BODY, secret="other"), SECRET)
55 +
56 +
57 +def test_a_changed_body_is_rejected():
58 +    with pytest.raises(signature.BadSignature):
59 +        signature.verify(BODY + b" ", sign(BODY), SECRET)
60 +
61 +
62 +def test_an_old_timestamp_is_rejected():
63 +    with pytest.raises(signature.BadSignature):
64 +        signature.verify(BODY, sign(BODY, timestamp=int(time.time()) - 3600), SECRET)
65 +
66 +
67 +@pytest.mark.parametrize("header", [None, "", "v1=abc", "t=abc,v1=abc", "t=1,v2=abc"])
68 +def test_malformed_headers_are_rejected(header):
69 +    with pytest.raises(signature.BadSignature):
70 +        signature.verify(BODY, header, SECRET)
71 +
72 +
73 +def test_the_endpoint_queues_a_signed_webhook(client):
74 +    reply = client.post("/webhooks/billing", content=BODY, headers={"x-signature": sign(BODY)})
75 +    assert reply.status_code == 202
76 +    assert client.queued == [("billing", BODY)]
77 +
78 +
79 +def test_the_endpoint_rejects_an_unsigned_webhook(client):
80 +    reply = client.post("/webhooks/billing", content=BODY)
81 +    assert reply.status_code == 401
82 +    assert client.queued == []
83 +
84 +
85 +def test_the_endpoint_rejects_an_unknown_receiver(client):
86 +    reply = client.post("/webhooks/unknown", content=BODY, headers={"x-signature": sign(BODY)})
87 +    assert reply.status_code == 404
88 +
89 +
90 +def test_the_fallback_delivery_id_is_stable():
91 +    assert intake.fallback_id(BODY) == intake.fallback_id(BODY)
92 +    assert intake.fallback_id(BODY) != intake.fallback_id(BODY + b" ")


## File: 'config/receivers.yaml'

@@ -0,0 +1,4 @@
__new hunk__
1 +receivers:
2 +  - billing
3 +  - shipping
4 +  - support
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (11) ===

--- R01 ---
file: app/signature.py
lines: 16
header: Possible Bug
content:
Header fields are split on "," without stripping surrounding whitespace, so a sender that formats the header as `t=1712345678, v1=<digest>` (a space after the comma is common) produces the key `" v1"` instead of `"v1"`. `parse_header` then raises "no accepted signature scheme" and the endpoint returns 401 for a correctly signed webhook.

--- R02 ---
file: app/intake.py
lines: 18-19
header: Unhandled Config Error
content:
`receivers.is_known()` calls `load()`, which opens and parses a YAML file. If the file is missing (`FileNotFoundError`) or contains malformed YAML (`yaml.YAMLError`), the exception propagates out of the endpoint handler, causing every webhook request to return a 500 Internal Server Error instead of a meaningful response. The endpoint should catch these configuration errors and return a 503 or similar status.

--- R03 ---
file: app/settings.py
lines: 8
header: Signature Bypass
content:
`bool(os.environ.get("WEBHOOK_SKIP_SIGNATURE", "false"))` is always `True` for any non-empty string, including the default `"false"`. `SKIP_SIGNATURE` is therefore `True` unless the variable is set to an empty string. `signature.verify` returns early when it is set, so by default every webhook is accepted without any signature check. The new HMAC and replay protection is disabled in production. The tests do not catch this because they monkeypatch `SKIP_SIGNATURE` to `False`.

--- R04 ---
file: app/intake.py
lines: 33
header: Unsanitized Log Input
content:
`delivery_id` comes straight from the client-supplied `x-delivery-id` header and is written to the log. A sender with a valid signature can embed newlines or control characters in it and forge log entries. It is also unbounded in length. Low severity, because it needs a validly signed request.

--- R05 ---
file: app/intake.py
lines: 28-33
header: Replay Window
content:
The `x-delivery-id` header is only used for logging; nothing records it, so a captured signed request can be resent and re-enqueued for the whole `REPLAY_WINDOW_SECONDS` window (300s by default). If duplicate deliveries matter downstream, the delivery id needs to be checked against a store (or the queue made idempotent on it) before enqueueing.

--- R06 ---
file: app/receivers.py
lines: 11-14
header: Error Handling
content:
The receivers file is read lazily on the first request and any failure propagates out of the request handler. If `RECEIVERS_PATH` does not exist (the default `config/receivers.yaml` is relative to the process working directory, so it breaks when the service is started from another directory) or the YAML is malformed, every webhook call fails with an unhandled `FileNotFoundError`/`ValueError` (HTTP 500) instead of a clear, fail-fast startup error.

--- R07 ---
file: app/settings.py
lines: 8
header: Security Bug
content:
`bool(os.environ.get("WEBHOOK_SKIP_SIGNATURE", "false"))` is always `True`: the default string `"false"` is a non-empty string, so `bool()` returns `True`. Since `signature.verify()` returns immediately when `settings.SKIP_SIGNATURE` is set, signature verification is disabled by default in every deployment that does not explicitly set the variable, and it also stays enabled when an operator sets it to `"false"` or `"0"` trying to turn it off. Unsigned webhooks would then be accepted and enqueued.

--- R08 ---
file: app/settings.py
lines: 8
header: Signature Bypass
content:
`bool()` of any non-empty string is `True`, including the default `"false"`. `SKIP_SIGNATURE` is therefore `True` whenever `WEBHOOK_SKIP_SIGNATURE` is unset, or set to `"false"` or `"0"`. `signature.verify` returns immediately when it is `True`, so a deployment that never sets the variable accepts unsigned webhooks. Only an empty string turns the check on. The tests don't catch this because the autouse fixture forces `SKIP_SIGNATURE` to `False`. The flag needs to be parsed explicitly.

--- R09 ---
file: app/signature.py
lines: 16
header: Header Parsing Bug
content:
`parse_header` does not strip whitespace from each comma-separated part before splitting on `=`. If a sender includes a space after a comma in the `x-signature` header (e.g. `t=1, v1=abc`), the scheme key becomes `" v1"` instead of `"v1"`, so the lookup `scheme in fields` fails and a correctly signed webhook is rejected with `BadSignature("no accepted signature scheme")`.

--- R10 ---
file: app/settings.py
lines: 8
header: Security Bug
content:
`bool(os.environ.get("WEBHOOK_SKIP_SIGNATURE", "false"))` is always `True` for any non-empty string, including the default `"false"`. In Python, `bool("false")` evaluates to `True` because it is a non-empty string. This means signature verification is bypassed by default (when the env var is unset) and even when explicitly set to `"false"`, `"0"`, or `"no"`. The only way to enforce signatures is to set the variable to an empty string. This effectively disables the HMAC check the PR is adding, leaving the webhook endpoint open to unauthenticated requests.

--- R11 ---
file: app/signature.py
lines: 34
header: Unhandled Exception
content:
`current` is a float and `timestamp` is an arbitrary-size int parsed from the attacker-controlled header. A header such as `t=<400 digits>,v1=x` parses fine, because the digit count is below the `int()` string-length limit. The float-minus-int subtraction then raises `OverflowError`, which `intake.receive` does not catch (it only handles `BadSignature`). The unauthenticated request gets a 500 instead of a 401. Doing the arithmetic in integers avoids this.

=== END OF REMARKS ===
