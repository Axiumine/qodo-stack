# Judge input item-411

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-411.json. Use only this file and the rubric.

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


## File: 'tasks/celery_app.py'

@@ -1,11 +1,20 @@ 
__new hunk__
1  """Celery application of the notification workers: celery -A tasks.celery_app worker.
2  
3  Environment:
4    CELERY_BROKER_URL     Redis URL of the task broker.
5 +  NOTIFY_CACHE_SECRET   Random secret (at least 32 bytes) that signs the cached rendered messages; the workers refuse
6 +                        to start without it. Generate one with `openssl rand -hex 32` and keep it in the secret store.
7  """
8  import os
9  
10  from celery import Celery
11  
12 +from tasks.schedule import MAX_DEFERRAL
13 +
14 +VISIBILITY_MARGIN_SECONDS = 3600
15 +
16  app = Celery("notifications", broker=os.environ["CELERY_BROKER_URL"])
17 +app.conf.broker_transport_options = {
18 +    "visibility_timeout": int(MAX_DEFERRAL.total_seconds()) + VISIBILITY_MARGIN_SECONDS,
19 +}
20  app.autodiscover_tasks(["tasks"], related_name="notify")


## File: 'tasks/notify.py'

@@ -1,15 +1,40 @@ 
__new hunk__
1  """Notification delivery tasks."""
2 +import base64
3  import logging
4 +import os
5 +from datetime import datetime, timezone
6  
7  from celery import shared_task
8  
9  from app import providers
10  from app.cache import redis_client
11  from app.models import load_notification
12 +from tasks import sealed
13 +from tasks.retry import backoff, is_retryable
14 +from tasks.schedule import is_expired, next_send_time
15  
16  log = logging.getLogger(__name__)
17  
18 +CACHE_SECRET = os.environ["NOTIFY_CACHE_SECRET"].encode("utf-8")
19 +if len(CACHE_SECRET) < 32:
20 +    raise RuntimeError("NOTIFY_CACHE_SECRET must be at least 32 bytes long")
21 +RENDER_TTL_SECONDS = 3600
22 +
23 +
24 +def rendered_message(notification_id: int, notification):
25 +    key = f"rendered:{notification_id}"
26 +    context = key.encode("utf-8")
27 +    stored = redis_client.get(key)
28 +    if stored is not None:
29 +        try:
30 +            return sealed.unseal(base64.b64decode(stored, validate=True), CACHE_SECRET, context)
31 +        except ValueError:
32 +            log.warning("discarding the cached message of notification %s: bad signature", notification_id)
33 +    message = notification.render()
34 +    redis_client.set(key, base64.b64encode(sealed.seal(message, CACHE_SECRET, context)), ex=RENDER_TTL_SECONDS)
35 +    return message
36 +
37  
38  @shared_task(bind=True, max_retries=5)
39  def send_notification(self, notification_id: int) -> str:
40      if redis_client.exists(f"sent:{notification_id}"):

@@ -16,11 +41,24 @@ def send_notification(self, notification_id: int) -> str:
__new hunk__
41          return "duplicate"
42      notification = load_notification(notification_id)
43      log.info("sending notification %s to %s (created %s, zone %s)", notification_id, notification.recipient,
44               notification.created_at, notification.timezone)
45 +    now = datetime.now(timezone.utc)
46 +    created_at = notification.created_at
47 +    if created_at.tzinfo is None:
48 +        created_at = created_at.replace(tzinfo=timezone.utc)
49 +    if is_expired(created_at, now):
50 +        log.info("dropping notification %s: older than 24 hours", notification_id)
51 +        return "expired"
52 +    due = next_send_time(now, notification.timezone)
53 +    if due > now:
54 +        send_notification.apply_async((notification_id,), eta=due)
55 +        return "deferred"
56      try:
57 +        providers.send(notification.channel, notification.recipient, rendered_message(notification_id, notification))
58 +    except Exception as error:
59 +        if not is_retryable(error):
60 +            raise
61 +        raise self.retry(exc=error, countdown=backoff(self.request.retries)) from error
62      redis_client.set(f"sent:{notification_id}", 1, ex=86400)
63      log.info("notification %s sent", notification_id)
64      return "sent"
__old hunk__
         return "duplicate"
     notification = load_notification(notification_id)
     log.info("sending notification %s to %s (created %s, zone %s)", notification_id, notification.recipient,
              notification.created_at, notification.timezone)
     try:
-        providers.send(notification.channel, notification.recipient, notification.render())
-    except (TimeoutError, ConnectionError) as error:
-        raise self.retry(exc=error, countdown=60)
     redis_client.set(f"sent:{notification_id}", 1, ex=86400)
     log.info("notification %s sent", notification_id)
     return "sent"


## File: 'tasks/retry.py'

@@ -0,0 +1,17 @@
__new hunk__
1 +"""Retry policy of the notification tasks."""
2 +from __future__ import annotations
3 +
4 +import random
5 +
6 +BASE_SECONDS = 30
7 +CAP_SECONDS = 900
8 +
9 +
10 +def backoff(attempt: int, base: int = BASE_SECONDS, cap: int = CAP_SECONDS) -> float:
11 +    """Exponential delay with jitter: between half and the whole of min(cap, base * 2 ** attempt) seconds."""
12 +    delay = min(cap, base * 2 ** attempt)
13 +    return delay / 2 + random.uniform(0, delay / 2)
14 +
15 +
16 +def is_retryable(error: BaseException, retryable: frozenset[type] = frozenset({TimeoutError, ConnectionError})) -> bool:
17 +    return isinstance(error, tuple(retryable))


## File: 'tasks/schedule.py'

@@ -0,0 +1,40 @@
__new hunk__
1 +"""When a notification may be sent and for how long it stays worth sending."""
2 +from __future__ import annotations
3 +
4 +import logging
5 +from datetime import datetime, time, timedelta, timezone
6 +from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
7 +
8 +log = logging.getLogger(__name__)
9 +
10 +QUIET_START = time(21, 0)
11 +QUIET_END = time(8, 0)
12 +MAX_DEFERRAL = timedelta(hours=12)
13 +
14 +
15 +def recipient_zone(tz_name: str | None) -> ZoneInfo | timezone:
16 +    """The recipient's time zone; an unknown or missing name falls back to UTC instead of failing the send."""
17 +    try:
18 +        return ZoneInfo(tz_name or "")
19 +    except (ZoneInfoNotFoundError, ValueError):
20 +        log.warning("unknown time zone %r, using UTC", tz_name)
21 +        return timezone.utc
22 +
23 +
24 +def next_send_time(now: datetime, tz_name: str | None) -> datetime:
25 +    """Return now when the recipient is awake, otherwise the next 08:00 in their time zone, as UTC."""
26 +    if now.tzinfo is None:
27 +        raise ValueError("now must be time zone aware")
28 +    zone = recipient_zone(tz_name)
29 +    local = now.astimezone(zone)
30 +    if QUIET_END <= local.time() < QUIET_START:
31 +        return now
32 +    day = local.date() if local.time() < QUIET_END else local.date() + timedelta(days=1)
33 +    return datetime.combine(day, QUIET_END, tzinfo=zone).astimezone(timezone.utc)
34 +
35 +
36 +def is_expired(created_at: datetime, now: datetime) -> bool:
37 +    """True when the notification is more than 24 hours old and is dropped instead of delivered."""
38 +    if created_at.tzinfo is None or now.tzinfo is None:
39 +        raise ValueError("timestamps must be time zone aware")
40 +    return now - created_at > timedelta(hours=24)


## File: 'tasks/sealed.py'

@@ -0,0 +1,28 @@
__new hunk__
1 +"""Sealed blobs for the rendered-message cache."""
2 +import hashlib
3 +import hmac
4 +import pickle
5 +from typing import Any
6 +
7 +TAG_BYTES = hashlib.sha256().digest_size
8 +
9 +
10 +def _tag(secret: bytes, context: bytes, body: bytes) -> bytes:
11 +    mac = hmac.new(secret, digestmod=hashlib.sha256)
12 +    mac.update(len(context).to_bytes(4, "big"))
13 +    mac.update(context)
14 +    mac.update(body)
15 +    return mac.digest()
16 +
17 +
18 +def seal(value: Any, secret: bytes, context: bytes) -> bytes:
19 +    """Sign the pickled value together with its context (the cache key), so a blob only opens under its own key."""
20 +    body = pickle.dumps(value, protocol=pickle.HIGHEST_PROTOCOL)
21 +    return _tag(secret, context, body) + body
22 +
23 +
24 +def unseal(blob: bytes, secret: bytes, context: bytes) -> Any:
25 +    tag, body = blob[:TAG_BYTES], blob[TAG_BYTES:]
26 +    if not hmac.compare_digest(tag, _tag(secret, context, body)):
27 +        raise ValueError("sealed blob has a bad signature")
28 +    return pickle.loads(body)


## File: 'tests/test_notify_helpers.py'

@@ -0,0 +1,109 @@
__new hunk__
1 +import os
2 +from datetime import datetime, timedelta, timezone
3 +
4 +import pytest
5 +
6 +from tasks import retry, schedule, sealed
7 +
8 +UTC = timezone.utc
9 +KEY = b"rendered:41"
10 +
11 +
12 +@pytest.mark.parametrize("attempt, low, high", [(0, 15, 30), (1, 30, 60), (3, 120, 240), (6, 450, 900), (20, 450, 900)])
13 +def test_backoff_stays_inside_its_window(attempt, low, high):
14 +    for _ in range(200):
15 +        assert low <= retry.backoff(attempt) <= high
16 +
17 +
18 +def test_backoff_takes_the_jitter_from_random(monkeypatch):
19 +    monkeypatch.setattr(retry.random, "uniform", lambda low, high: high)
20 +    assert retry.backoff(2) == 120.0
21 +
22 +
23 +def test_only_timeouts_and_connection_errors_are_retried():
24 +    assert retry.is_retryable(TimeoutError())
25 +    assert retry.is_retryable(ConnectionResetError())
26 +    assert not retry.is_retryable(ValueError("bad recipient"))
27 +    assert retry.is_retryable(KeyError("x"), frozenset({KeyError}))
28 +
29 +
30 +def test_a_sealed_blob_round_trips():
31 +    value = {"subject": "Hello", "lines": ["a", "b"]}
32 +    assert sealed.unseal(sealed.seal(value, b"secret", KEY), b"secret", KEY) == value
33 +
34 +
35 +def test_a_tampered_blob_is_refused():
36 +    blob = bytearray(sealed.seal({"subject": "Hello"}, b"secret", KEY))
37 +    blob[-1] ^= 1
38 +    with pytest.raises(ValueError):
39 +        sealed.unseal(bytes(blob), b"secret", KEY)
40 +
41 +
42 +def test_a_blob_sealed_with_another_secret_is_refused():
43 +    with pytest.raises(ValueError):
44 +        sealed.unseal(sealed.seal({"subject": "Hello"}, b"one", KEY), b"two", KEY)
45 +
46 +
47 +def test_a_valid_blob_does_not_open_under_another_key():
48 +    blob = sealed.seal({"subject": "for notification 41"}, b"secret", b"rendered:41")
49 +    with pytest.raises(ValueError):
50 +        sealed.unseal(blob, b"secret", b"rendered:42")
51 +
52 +
53 +def test_a_short_blob_is_refused():
54 +    with pytest.raises(ValueError):
55 +        sealed.unseal(b"short", b"secret", KEY)
56 +
57 +
58 +def test_the_recipient_is_not_disturbed_in_the_evening():
59 +    now = datetime(2026, 11, 10, 20, 30, tzinfo=UTC)
60 +    assert schedule.next_send_time(now, "Europe/Rome") == datetime(2026, 11, 11, 7, 0, tzinfo=UTC)
61 +
62 +
63 +def test_the_recipient_is_not_disturbed_in_the_early_morning():
64 +    now = datetime(2026, 11, 10, 5, 0, tzinfo=UTC)
65 +    assert schedule.next_send_time(now, "Europe/Rome") == datetime(2026, 11, 10, 7, 0, tzinfo=UTC)
66 +
67 +
68 +def test_daytime_sends_now():
69 +    now = datetime(2026, 11, 10, 10, 0, tzinfo=UTC)
70 +    assert schedule.next_send_time(now, "Europe/Rome") == now
71 +
72 +
73 +def test_the_next_morning_follows_the_clock_change():
74 +    now = datetime(2026, 3, 28, 22, 30, tzinfo=UTC)
75 +    assert schedule.next_send_time(now, "Europe/Rome") == datetime(2026, 3, 29, 6, 0, tzinfo=UTC)
76 +
77 +
78 +@pytest.mark.parametrize("zone", ["Europe/Rome", "America/New_York", "Pacific/Auckland", "Asia/Kolkata"])
79 +def test_no_send_is_deferred_by_more_than_the_longest_deferral(zone):
80 +    moment = datetime(2026, 1, 1, tzinfo=UTC)
81 +    for _ in range(24 * 2 * 366):
82 +        assert schedule.next_send_time(moment, zone) - moment <= schedule.MAX_DEFERRAL
83 +        moment += timedelta(minutes=30)
84 +
85 +
86 +def test_the_broker_waits_longer_than_the_longest_scheduled_task_before_redelivering():
87 +    pytest.importorskip("celery")
88 +    os.environ.setdefault("CELERY_BROKER_URL", "redis://localhost:6379/0")
89 +    from tasks import celery_app
90 +
91 +    visibility = celery_app.app.conf.broker_transport_options["visibility_timeout"]
92 +    assert visibility > schedule.MAX_DEFERRAL.total_seconds()
93 +    assert visibility > retry.CAP_SECONDS
94 +
95 +
96 +@pytest.mark.parametrize("zone", ["Mars/Olympus", "", None, "../etc/passwd"])
97 +def test_an_unknown_zone_falls_back_to_utc(zone):
98 +    assert schedule.next_send_time(datetime(2026, 11, 10, 22, 0, tzinfo=UTC), zone) == datetime(2026, 11, 11, 8, 0, tzinfo=UTC)
99 +
100 +
101 +def test_a_naive_time_is_refused():
102 +    with pytest.raises(ValueError):
103 +        schedule.next_send_time(datetime(2026, 11, 10, 10, 0), "Europe/Rome")
104 +
105 +
106 +def test_expiry_counts_elapsed_time():
107 +    created = datetime(2026, 3, 28, 12, 0, tzinfo=UTC)
108 +    assert not schedule.is_expired(created, created + timedelta(hours=24))
109 +    assert schedule.is_expired(created, created + timedelta(hours=24, seconds=1))
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: tasks/celery_app.py
lines: 17-19
header: Long Visibility Timeout
content:
`visibility_timeout` is a broker-wide setting; raising it from the 1-hour default to 13 hours means any message that stays unacked (worker killed mid-task, ack failure, redeploy) is held for 13 hours before redelivery. A notification whose worker dies during processing can therefore be delayed by most of a day instead of an hour. Consider keeping a shorter timeout and enforcing the deferral budget in the task itself.

--- R02 ---
file: tasks/notify.py
lines: 46-48
header: Naive Timestamp Guess
content:
A naive `created_at` is silently reinterpreted as UTC, which defeats the explicit guard in `schedule.is_expired` (it raises on naive timestamps). If the model returns naive datetimes in server-local time (typical for `timestamp without time zone` columns written by an app running outside UTC), the computed age is off by the zone offset, so notifications are dropped hours before the 24-hour window elapses, or live longer than intended. Fail loudly or convert with the known source zone instead of assuming UTC.

--- R03 ---
file: tasks/notify.py
lines: 52-55
header: Unbounded Deferral
content:
The quiet-hours path re-enqueues the whole task with no limit on how many times this can happen. If the deferred run starts while the recipient is still inside the quiet window (worker clock behind the producer's clock, or a broker that delivers the eta slightly early), `next_send_time` returns a new future `due` on every execution and the task re-enqueues itself again, spinning until the 24-hour expiry finally drops the notification (thousands of broker messages for one notification). Under `task_always_eager` (tests, local dev) the same path recurses synchronously and ends in a RecursionError. Carry a deferral counter or an absolute deadline with the task and send immediately once the budget is exhausted.

=== END OF REMARKS ===
