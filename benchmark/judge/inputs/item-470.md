# Judge input item-470

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-470.json. Use only this file and the rubric.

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


## File: 'app/events/repository.py'

@@ -14,10 +14,24 @@ 
__new hunk__
14  SELECT e.id, e.kind, e.payload, e.created_at
15    FROM events e
16   WHERE e.tenant_id = %s
17   ORDER BY e.created_at DESC, e.id DESC
18   LIMIT %s
19  """
20  
21  
22 +LIST_EVENTS_AFTER = """
23 +SELECT e.id, e.kind, e.payload, e.created_at
24 +  FROM events e
25 + WHERE e.tenant_id = %s
26 +   AND (e.created_at, e.id) < (%s, %s)
27 + ORDER BY e.created_at DESC, e.id DESC
28 + LIMIT %s
29 +"""
30 +
31 +
32 +def list_events(conn, tenant_id: int, limit: int, after: tuple[datetime, int] | None = None) -> list[EventRow]:
33 +    """Newest first; `after` is the (created_at, id) of the last event of the previous page."""
34 +    if after is None:
35 +        return conn.execute(LIST_EVENTS, (tenant_id, limit)).fetchall()
36 +    created_at, event_id = after
37 +    return conn.execute(LIST_EVENTS_AFTER, (tenant_id, created_at, event_id, limit)).fetchall()
__old hunk__
 SELECT e.id, e.kind, e.payload, e.created_at
   FROM events e
  WHERE e.tenant_id = %s
  ORDER BY e.created_at DESC, e.id DESC
  LIMIT %s
 """
 
 
-def list_events(conn, tenant_id: int, limit: int) -> list[EventRow]:
-    return conn.execute(LIST_EVENTS, (tenant_id, limit)).fetchall()


## File: 'app/events/routes.py'

@@ -1,13 +1,39 @@ 
__new hunk__
1 +from datetime import datetime
2  
3 +from fastapi import APIRouter, Depends, HTTPException, Query
4 +
5 +from app import settings
6  from app.auth import current_tenant
7  from app.db import get_conn
8  from app.events import repository
9 +from app.pagination import InvalidCursor, decode_cursor, encode_cursor
10  
11  router = APIRouter()
12  
13  
14  @router.get("/events")
15 +def list_events(
16 +    limit: int = Query(50, ge=1, le=200),
17 +    cursor: str | None = Query(None, max_length=512),
18 +    tenant=Depends(current_tenant),
19 +    conn=Depends(get_conn),
20 +):
21 +    after = None
22 +    if cursor is not None:
23 +        try:
24 +            payload = decode_cursor(cursor, settings.cursor_secret())
25 +            if payload["t"] != str(tenant.id):
26 +                raise InvalidCursor("cursor of another tenant")
27 +            after = (datetime.fromisoformat(payload["c"]), int(payload["i"]))
28 +        except (InvalidCursor, KeyError, TypeError, ValueError):
29 +            raise HTTPException(status_code=400, detail="invalid cursor") from None
30 +    rows = repository.list_events(conn, tenant.id, limit + 1, after)
31 +    page = rows[:limit]
32 +    next_cursor = None
33 +    if len(rows) > limit:
34 +        last = page[-1]
35 +        next_cursor = encode_cursor(
36 +            {"t": str(tenant.id), "c": last["created_at"].isoformat(), "i": last["id"]},
37 +            settings.cursor_secret(),
38 +        )
39 +    return {"items": [dict(row) for row in page], "next_cursor": next_cursor}
__old hunk__
-from fastapi import APIRouter, Depends, Query
 
 from app.auth import current_tenant
 from app.db import get_conn
 from app.events import repository
 
 router = APIRouter()
 
 
 @router.get("/events")
-def list_events(limit: int = Query(50, ge=1, le=200), tenant=Depends(current_tenant), conn=Depends(get_conn)):
-    rows = repository.list_events(conn, tenant.id, limit)
-    return {"items": [dict(row) for row in rows]}


## File: 'app/pagination.py'

@@ -0,0 +1,46 @@
__new hunk__
1 +"""Opaque, signed pagination cursors: base64url(JSON) + "." + base64url(HMAC-SHA256)."""
2 +import base64
3 +import binascii
4 +import hashlib
5 +import hmac
6 +import json
7 +import re
8 +
9 +TOKEN = re.compile(r"[A-Za-z0-9_-]{1,400}\.[A-Za-z0-9_-]{43}")
10 +
11 +
12 +class InvalidCursor(ValueError):
13 +    pass
14 +
15 +
16 +def _b64encode(raw: bytes) -> str:
17 +    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
18 +
19 +
20 +def _b64decode(text: str) -> bytes:
21 +    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
22 +
23 +
24 +def _sign(body: str, secret: bytes) -> str:
25 +    return _b64encode(hmac.new(secret, body.encode("ascii"), hashlib.sha256).digest())
26 +
27 +
28 +def encode_cursor(payload: dict, secret: bytes) -> str:
29 +    body = _b64encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
30 +    return f"{body}.{_sign(body, secret)}"
31 +
32 +
33 +def decode_cursor(token: str, secret: bytes) -> dict:
34 +    """Return the payload of a cursor made by encode_cursor with the same secret, else raise InvalidCursor."""
35 +    if not TOKEN.fullmatch(token):
36 +        raise InvalidCursor("malformed cursor")
37 +    body, signature = token.split(".")
38 +    if not hmac.compare_digest(_sign(body, secret), signature):
39 +        raise InvalidCursor("bad cursor signature")
40 +    try:
41 +        payload = json.loads(_b64decode(body))
42 +    except (binascii.Error, ValueError) as exc:
43 +        raise InvalidCursor("unreadable cursor") from exc
44 +    if not isinstance(payload, dict):
45 +        raise InvalidCursor("unreadable cursor")
46 +    return payload


## File: 'app/settings.py'

@@ -2,4 +2,13 @@ 
__new hunk__
2  import os
3  
4  DATABASE_URL = os.environ["DATABASE_URL"]
5  LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")
6 +
7 +
8 +
9 +def cursor_secret() -> bytes:
10 +    """CURSOR_SECRET, read when a cursor is made or checked, so importing settings does not need it."""
11 +    secret = os.environ.get("CURSOR_SECRET", "").encode("utf-8")
12 +    if len(secret) < 32:
13 +        raise RuntimeError("CURSOR_SECRET must be set to at least 32 bytes")
14 +    return secret


## File: 'tests/test_pagination.py'

@@ -0,0 +1,49 @@
__new hunk__
1 +import pytest
2 +
3 +from app.pagination import InvalidCursor, _b64encode, _sign, decode_cursor, encode_cursor
4 +
5 +SECRET = b"s" * 32
6 +PAYLOAD = {"t": "7", "c": "2026-12-05T09:15:00.123456+00:00", "i": 9001}
7 +
8 +
9 +def test_a_cursor_round_trips():
10 +    assert decode_cursor(encode_cursor(PAYLOAD, SECRET), SECRET) == PAYLOAD
11 +
12 +
13 +@pytest.mark.parametrize("size", range(12))
14 +def test_every_padding_length_round_trips(size):
15 +    payload = {"c": "x" * size}
16 +    token = encode_cursor(payload, SECRET)
17 +    assert "=" not in token
18 +    assert decode_cursor(token, SECRET) == payload
19 +
20 +
21 +def test_a_changed_payload_is_refused():
22 +    body, signature = encode_cursor(PAYLOAD, SECRET).split(".")
23 +    other = encode_cursor({**PAYLOAD, "t": "8"}, SECRET).split(".")[0]
24 +    with pytest.raises(InvalidCursor):
25 +        decode_cursor(f"{other}.{signature}", SECRET)
26 +
27 +
28 +def test_a_changed_signature_is_refused():
29 +    body, signature = encode_cursor(PAYLOAD, SECRET).split(".")
30 +    flipped = ("A" if signature[0] != "A" else "B") + signature[1:]
31 +    with pytest.raises(InvalidCursor):
32 +        decode_cursor(f"{body}.{flipped}", SECRET)
33 +
34 +
35 +def test_a_cursor_signed_with_another_secret_is_refused():
36 +    with pytest.raises(InvalidCursor):
37 +        decode_cursor(encode_cursor(PAYLOAD, b"o" * 32), SECRET)
38 +
39 +
40 +@pytest.mark.parametrize("token", ["", "abc", "a.b", "é." + "b" * 43, "a" * 10 + "." + "b" * 43 + "=", "a.b.c"])
41 +def test_malformed_tokens_are_refused(token):
42 +    with pytest.raises(InvalidCursor):
43 +        decode_cursor(token, SECRET)
44 +
45 +
46 +def test_a_signed_payload_that_is_not_an_object_is_refused():
47 +    body = _b64encode(b"[1, 2]")
48 +    with pytest.raises(InvalidCursor):
49 +        decode_cursor(f"{body}.{_sign(body, SECRET)}", SECRET)


## File: 'docs/api/events.md'

@@ -5,5 +5,22 @@
__new hunk__
5  | Parameter | Default | Notes |
6  |---|---|---|
7  | `limit` | 50 | 1-200 |
8 +| `cursor` | none | `next_cursor` of the previous page |
9  
10 +Response: `{"items": [...], "next_cursor": "..."}`. `next_cursor` is `null` on the last page.
11 +
12 +Cursors are opaque and signed with `CURSOR_SECRET` (required, at least 32 bytes). A cursor is valid only for the
13 +tenant it was issued to; a changed, foreign or unreadable cursor gets `400 invalid cursor`. Pages are keyed on
14 +`(created_at, id)`, so events created while a client pages through the list never shift later pages. Changing
15 +`CURSOR_SECRET` invalidates outstanding cursors: clients then start again from the first page.
16 +
17 +## Configuration
18 +
19 +`CURSOR_SECRET` (at least 32 bytes) is read when a cursor is made or checked; without it `GET /events` fails
20 +with a server error as soon as a page needs a cursor. Importing `app.settings` does not need it, so other tests
21 +are not affected. Before this release:
22 +
23 +- add it to the API's environment in every deployment, from the secret store, generated with
24 +  `python -c "import secrets; print(secrets.token_urlsafe(48))"`;
25 +- tests that call `GET /events` with more than one page set it with `monkeypatch.setenv`; the cursor tests pass
26 +  their own secret.
__old hunk__
 | Parameter | Default | Notes |
 |---|---|---|
 | `limit` | 50 | 1-200 |
 
-Response: `{"items": [...]}`.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: app/events/repository.py
lines: 32-37
header: Possible Bug
content:
The `list_events` function uses `tuple[datetime, int]` in its parameter type hint but does not import `datetime`, which may cause a NameError when the module is imported, preventing pagination functionality from working.

--- R02 ---
file: app/pagination.py
lines: 9
header: Encoder/Decoder Mismatch
content:
`decode_cursor` rejects any token whose body exceeds 400 base64 characters, but `encode_cursor` has no
matching limit, so the module can mint cursors it will later refuse. Today's payload is small, so this is
latent, but adding one field to the cursor payload (a filter, sort key, or a longer tenant identifier)
pushes the body past the cap and makes every paginated request fail with `400 invalid cursor`. Either
raise the cap here and the `cursor` `max_length` in `app/events/routes.py` together, or have
`encode_cursor` assert its output satisfies `TOKEN` so the mismatch fails loudly at the source.

--- R03 ---
file: app/settings.py
lines: 9-13
header: Misconfigured Secret
content:
`cursor_secret()` raises `RuntimeError` lazily, inside the request. A deployment that forgets the new
`CURSOR_SECRET` env var gets an endpoint that appears to work: the first page succeeds as long as fewer
than `limit` rows exist, but as soon as a page needs a cursor — including `encode_cursor` for
`next_cursor` on a full first page — the request fails with an unhandled 500. That is a confusing,
intermittent failure mode for a pure configuration mistake. Validating the secret at application startup
(or returning an explicit configuration error instead of a bare `RuntimeError`) would surface it
immediately rather than in production traffic.

=== END OF REMARKS ===
