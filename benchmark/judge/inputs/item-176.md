# Judge input item-176

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-176.json. Use only this file and the rubric.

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


## File: 'mailing/deliveries.py'

@@ -0,0 +1,44 @@
__new hunk__
1 +"""One row per campaign and subscriber, so that a campaign reaches each subscriber at most once.
2 +
3 +claim() inserts the row in status 'sending' before the message goes out. The sender then marks it 'sent', or
4 +'refused' when the server refused the recipient or the message for good (5xx). A refusal that may pass (4xx)
5 +releases the row and the subscriber is tried again later in a smaller follow-up chunk; after MAX_DEFERRALS
6 +follow-ups it is marked 'failed'. The rest of the chunk goes on either way. When the outcome is unknown
7 +(connection lost or timed out during the transaction, worker crash) the row stays in 'sending' and the
8 +subscriber is not sent the campaign again.
9 +"""
10 +from __future__ import annotations
11 +
12 +from mailing.db import connection
13 +
14 +
15 +def claim(campaign_id: int, subscriber_id: int, variant: str) -> bool:
16 +    with connection() as conn, conn.cursor() as cur:
17 +        cur.execute(
18 +            "INSERT INTO campaign_deliveries (campaign_id, subscriber_id, status, variant) "
19 +            "VALUES (%s, %s, 'sending', %s) ON CONFLICT (campaign_id, subscriber_id) DO NOTHING "
20 +            "RETURNING subscriber_id",
21 +            (campaign_id, subscriber_id, variant),
22 +        )
23 +        claimed = cur.fetchone() is not None
24 +        conn.commit()
25 +    return claimed
26 +
27 +
28 +def mark(campaign_id: int, subscriber_id: int, status: str) -> None:
29 +    with connection() as conn, conn.cursor() as cur:
30 +        cur.execute(
31 +            "UPDATE campaign_deliveries SET status = %s, updated_at = now() "
32 +            "WHERE campaign_id = %s AND subscriber_id = %s AND status = 'sending'",
33 +            (status, campaign_id, subscriber_id),
34 +        )
35 +        conn.commit()
36 +
37 +
38 +def release(campaign_id: int, subscriber_id: int) -> None:
39 +    with connection() as conn, conn.cursor() as cur:
40 +        cur.execute(
41 +            "DELETE FROM campaign_deliveries WHERE campaign_id = %s AND subscriber_id = %s AND status = 'sending'",
42 +            (campaign_id, subscriber_id),
43 +        )
44 +        conn.commit()


## File: 'mailing/repository.py'

@@ -7,9 +7,10 @@ 
__new hunk__
7  class Campaign:
8      id: int
9      list_id: int
10      subject: str
11      body_text: str
12 +    subject_b: str | None
13  
14  
15  @dataclass(frozen=True)
16  class Subscriber:

@@ -16,12 +17,14 @@ class Subscriber:
__new hunk__
17      id: int
18      email: str
19      first_name: str | None
20  
21  
22  def get_campaign(campaign_id: int) -> Campaign | None:
23      with connection() as conn, conn.cursor() as cur:
24 +        cur.execute(
25 +            "SELECT id, list_id, subject, body_text, subject_b FROM campaigns WHERE id = %s", (campaign_id,)
26 +        )
27          row = cur.fetchone()
28      return Campaign(*row) if row else None
29  
30  
__old hunk__
     id: int
     email: str
     first_name: str | None
 
 
 def get_campaign(campaign_id: int) -> Campaign | None:
     with connection() as conn, conn.cursor() as cur:
-        cur.execute("SELECT id, list_id, subject, body_text FROM campaigns WHERE id = %s", (campaign_id,))
         row = cur.fetchone()
     return Campaign(*row) if row else None
 
 

@@ -28,8 +31,19 @@ 
__new hunk__
31  def active_subscribers(list_id: int) -> list[Subscriber]:
32      with connection() as conn, conn.cursor() as cur:
33          cur.execute(
34              "SELECT id, email, first_name FROM subscribers "
35              "WHERE list_id = %s AND unsubscribed_at IS NULL ORDER BY id",
36              (list_id,),
37          )
38          return [Subscriber(*row) for row in cur.fetchall()]
39 +
40 +
41 +def active_subscribers_by_ids(list_id: int, ids: list[int]) -> list[Subscriber]:
42 +    """The subscribers among ids that are still on the list and subscribed now."""
43 +    with connection() as conn, conn.cursor() as cur:
44 +        cur.execute(
45 +            "SELECT id, email, first_name FROM subscribers "
46 +            "WHERE list_id = %s AND id = ANY(%s) AND unsubscribed_at IS NULL ORDER BY id",
47 +            (list_id, ids),
48 +        )
49 +        return [Subscriber(*row) for row in cur.fetchall()]


## File: 'mailing/tasks.py'

@@ -1,12 +1,20 @@ 
__new hunk__
1 +import logging
2 +import random
3  import smtplib
4  from contextlib import contextmanager
5  from email.message import EmailMessage
6  
7 +from celery import group
8 +
9 +from mailing import deliveries, repository
10  from mailing.celery_app import app
11  from mailing.settings import FROM_ADDRESS, SMTP_HOST, SMTP_PASSWORD, SMTP_PORT, SMTP_USER
12  
13 +log = logging.getLogger(__name__)
14 +CHUNK_SIZE = 200
15 +MAX_DEFERRALS = 4
16 +
17  
18  @contextmanager
19  def smtp_connection():
20      with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30) as smtp:
__old hunk__
 import smtplib
 from contextlib import contextmanager
 from email.message import EmailMessage
 
-from mailing import repository
 from mailing.celery_app import app
 from mailing.settings import FROM_ADDRESS, SMTP_HOST, SMTP_PASSWORD, SMTP_PORT, SMTP_USER
 
 
 @contextmanager
 def smtp_connection():
     with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30) as smtp:

@@ -13,23 +21,84 @@ def smtp_connection():
__new hunk__
21          smtp.starttls()
22          smtp.login(SMTP_USER, SMTP_PASSWORD)
23          yield smtp
24  
25  
26 +def pick_variant(campaign) -> str:
27 +    if campaign.subject_b is None:
28 +        return "a"
29 +    return random.choice("ab")
30 +
31 +
32 +def build_message(campaign, subscriber, variant: str = "a") -> EmailMessage:
33      message = EmailMessage()
34      message["From"] = FROM_ADDRESS
35      message["To"] = subscriber.email
36 +    message["Subject"] = campaign.subject_b if variant == "b" else campaign.subject
37      message.set_content(campaign.body_text.replace("{{name}}", subscriber.first_name or ""))
38      return message
39  
40  
41 +def refused_for_good(error: smtplib.SMTPRecipientsRefused | smtplib.SMTPDataError) -> bool:
42 +    if isinstance(error, smtplib.SMTPRecipientsRefused):
43 +        codes = [code for code, _ in error.recipients.values()]
44 +        return bool(codes) and all(code >= 500 for code in codes)
45 +    return error.smtp_code >= 500
46 +
47 +
48 +def chunks(ids: list[int], size: int = CHUNK_SIZE) -> list[list[int]]:
49 +    return [ids[start:start + size] for start in range(0, len(ids), size)]
50 +
51 +
52  @app.task
53  def send_campaign(campaign_id: int) -> int:
54 +    """Queue the campaign in chunks; returns the number of subscribers it was queued for."""
55 +    campaign = repository.get_campaign(campaign_id)
56 +    if campaign is None:
57 +        log.warning("campaign %s does not exist", campaign_id)
58 +        return 0
59 +    ids = [subscriber.id for subscriber in repository.active_subscribers(campaign.list_id)]
60 +    parts = chunks(ids)
61 +    if parts:
62 +        group(send_chunk.s(campaign_id, part) for part in parts).apply_async()
63 +    log.info("campaign %s: %d subscribers in %d chunks", campaign_id, len(ids), len(parts))
64 +    return len(ids)
65 +
66 +
67 +@app.task(bind=True, max_retries=5)
68 +def send_chunk(self, campaign_id: int, subscriber_ids: list[int], deferral: int = 0) -> dict:
69      campaign = repository.get_campaign(campaign_id)
70 +    if campaign is None:
71 +        return {"sent": 0, "skipped": len(subscriber_ids), "refused": 0, "deferred": 0, "failed": 0}
72 +    sent = skipped = refused = failed = 0
73 +    deferred: list[int] = []
74 +    try:
75 +        with smtp_connection() as smtp:
76 +            for subscriber in repository.active_subscribers_by_ids(campaign.list_id, subscriber_ids):
77 +                variant = pick_variant(campaign)
78 +                if not deliveries.claim(campaign_id, subscriber.id, variant):
79 +                    skipped += 1
80 +                    continue
81 +                try:
82 +                    smtp.send_message(build_message(campaign, subscriber, variant))
83 +                except (smtplib.SMTPRecipientsRefused, smtplib.SMTPDataError) as error:
84 +                    if refused_for_good(error):
85 +                        deliveries.mark(campaign_id, subscriber.id, "refused")
86 +                        refused += 1
87 +                    elif deferral >= MAX_DEFERRALS:
88 +                        deliveries.mark(campaign_id, subscriber.id, "failed")
89 +                        failed += 1
90 +                    else:
91 +                        deliveries.release(campaign_id, subscriber.id)
92 +                        deferred.append(subscriber.id)
93 +                    continue
94 +                except smtplib.SMTPSenderRefused:
95 +                    deliveries.release(campaign_id, subscriber.id)
96 +                    raise
97 +                deliveries.mark(campaign_id, subscriber.id, "sent")
98 +                sent += 1
99 +    except (smtplib.SMTPException, OSError) as error:
100 +        log.warning("campaign %s chunk stopped after %d messages: %s", campaign_id, sent, error)
101 +        raise self.retry(exc=error, countdown=60 * 2 ** self.request.retries)
102 +    if deferred:
103 +        send_chunk.apply_async((campaign_id, deferred, deferral + 1), countdown=300 * 2 ** deferral)
104 +    return {"sent": sent, "skipped": skipped, "refused": refused, "deferred": len(deferred), "failed": failed}
__old hunk__
         smtp.starttls()
         smtp.login(SMTP_USER, SMTP_PASSWORD)
         yield smtp
 
 
-def build_message(campaign, subscriber) -> EmailMessage:
     message = EmailMessage()
     message["From"] = FROM_ADDRESS
     message["To"] = subscriber.email
-    message["Subject"] = campaign.subject
     message.set_content(campaign.body_text.replace("{{name}}", subscriber.first_name or ""))
     return message
 
 
 @app.task
 def send_campaign(campaign_id: int) -> int:
     campaign = repository.get_campaign(campaign_id)
-    sent = 0
-    with smtp_connection() as smtp:
-        for subscriber in repository.active_subscribers(campaign.list_id):
-            smtp.send_message(build_message(campaign, subscriber))
-            sent += 1
-    return sent


## File: 'tests/test_campaign_chunks.py'

@@ -0,0 +1,133 @@
__new hunk__
1 +import smtplib
2 +from contextlib import contextmanager
3 +
4 +import pytest
5 +
6 +from mailing import tasks
7 +from mailing.repository import Campaign, Subscriber
8 +
9 +CAMPAIGN = Campaign(id=9, list_id=3, subject="Winter sale", body_text="Hi {{name}}", subject_b="Last call")
10 +
11 +
12 +class FakeSmtp:
13 +    def __init__(self, fail_on=None, refuse=()):
14 +        self.sent = []
15 +        self.fail_on = fail_on
16 +        self.refuse = dict(refuse)
17 +
18 +    def send_message(self, message):
19 +        if message["To"] in self.refuse:
20 +            raise smtplib.SMTPRecipientsRefused({message["To"]: self.refuse[message["To"]]})
21 +        if message["To"] == self.fail_on:
22 +            raise smtplib.SMTPServerDisconnected("gone")
23 +        self.sent.append(message["To"])
24 +
25 +
26 +@pytest.fixture
27 +def world(monkeypatch):
28 +    claimed = {}
29 +    smtp = FakeSmtp()
30 +    subscribers = [Subscriber(i, f"s{i}@example.com", "Sam") for i in range(1, 6)]
31 +
32 +    @contextmanager
33 +    def fake_connection():
34 +        yield smtp
35 +
36 +    def claim(campaign_id, subscriber_id, variant):
37 +        if (campaign_id, subscriber_id) in claimed:
38 +            return False
39 +        claimed[(campaign_id, subscriber_id)] = "sending"
40 +        return True
41 +
42 +    def mark(campaign_id, subscriber_id, status):
43 +        claimed[(campaign_id, subscriber_id)] = status
44 +
45 +    def release(campaign_id, subscriber_id):
46 +        claimed.pop((campaign_id, subscriber_id))
47 +
48 +    monkeypatch.setattr(tasks, "smtp_connection", fake_connection)
49 +    monkeypatch.setattr(tasks.repository, "get_campaign", lambda campaign_id: CAMPAIGN)
50 +    monkeypatch.setattr(tasks.repository, "active_subscribers_by_ids",
51 +                        lambda list_id, ids: [s for s in subscribers if s.id in ids])
52 +    monkeypatch.setattr(tasks.deliveries, "claim", claim)
53 +    monkeypatch.setattr(tasks.deliveries, "mark", mark)
54 +    monkeypatch.setattr(tasks.deliveries, "release", release)
55 +    smtp.followups = []
56 +    monkeypatch.setattr(tasks.send_chunk, "apply_async",
57 +                        lambda args, countdown: smtp.followups.append((args, countdown)))
58 +    return smtp, claimed
59 +
60 +
61 +def test_permanent_and_temporary_codes():
62 +    assert tasks.refused_for_good(smtplib.SMTPRecipientsRefused({"a@x.io": (550, b"no")}))
63 +    assert not tasks.refused_for_good(smtplib.SMTPRecipientsRefused({"a@x.io": (450, b"later")}))
64 +    assert tasks.refused_for_good(smtplib.SMTPDataError(554, b"rejected"))
65 +    assert not tasks.refused_for_good(smtplib.SMTPDataError(451, b"later"))
66 +
67 +
68 +def test_chunks_cover_every_id_once():
69 +    ids = list(range(450))
70 +    parts = tasks.chunks(ids)
71 +    assert [len(p) for p in parts] == [200, 200, 50]
72 +    assert sum(parts, []) == ids
73 +    assert tasks.chunks([]) == []
74 +
75 +
76 +def counts(sent=0, skipped=0, refused=0, deferred=0, failed=0):
77 +    return {"sent": sent, "skipped": skipped, "refused": refused, "deferred": deferred, "failed": failed}
78 +
79 +
80 +def test_a_retried_chunk_skips_what_was_already_handled(world):
81 +    smtp, claimed = world
82 +    smtp.refuse = {"s3@example.com": (550, b"no such user")}
83 +    tasks.send_chunk.run(9, [1, 2, 3])
84 +    smtp.refuse = {}
85 +    assert tasks.send_chunk.run(9, [1, 2, 3, 4, 5]) == counts(sent=2, skipped=3)
86 +    assert smtp.sent == ["s1@example.com", "s2@example.com", "s4@example.com", "s5@example.com"]
87 +
88 +
89 +def test_a_permanently_refused_recipient_is_recorded_and_the_chunk_goes_on(world):
90 +    smtp, claimed = world
91 +    smtp.refuse = {"s2@example.com": (550, b"no such user")}
92 +    assert tasks.send_chunk.run(9, [1, 2, 3]) == counts(sent=2, refused=1)
93 +    assert claimed[(9, 2)] == "refused"
94 +    assert smtp.followups == []
95 +
96 +
97 +def test_a_temporary_refusal_is_deferred_while_the_chunk_goes_on(world):
98 +    smtp, claimed = world
99 +    smtp.refuse = {"s2@example.com": (451, b"try again later")}
100 +    assert tasks.send_chunk.run(9, [1, 2, 3]) == counts(sent=2, deferred=1)
101 +    assert smtp.sent == ["s1@example.com", "s3@example.com"]
102 +    assert (9, 2) not in claimed
103 +    assert smtp.followups == [((9, [2], 1), 300)]
104 +    smtp.refuse = {}
105 +    assert tasks.send_chunk.run(9, [2], 1) == counts(sent=1)
106 +    assert claimed[(9, 2)] == "sent"
107 +
108 +
109 +def test_a_recipient_refused_temporarily_too_often_is_marked_failed(world):
110 +    smtp, claimed = world
111 +    smtp.refuse = {"s2@example.com": (452, b"mailbox full")}
112 +    assert tasks.send_chunk.run(9, [2, 3], tasks.MAX_DEFERRALS) == counts(sent=1, failed=1)
113 +    assert claimed[(9, 2)] == "failed"
114 +    assert smtp.followups == []
115 +
116 +
117 +def test_a_lost_connection_leaves_the_claim_so_the_message_is_not_sent_twice(world):
118 +    smtp, claimed = world
119 +    smtp.fail_on = "s2@example.com"
120 +    with pytest.raises(smtplib.SMTPServerDisconnected):
121 +        tasks.send_chunk.run(9, [1, 2, 3])
122 +    assert claimed[(9, 2)] == "sending"
123 +    smtp.fail_on = None
124 +    assert tasks.send_chunk.run(9, [1, 2, 3]) == counts(sent=1, skipped=2)
125 +    assert smtp.sent == ["s1@example.com", "s3@example.com"]
126 +
127 +
128 +def test_subject_follows_the_variant():
129 +    subscriber = Subscriber(1, "s1@example.com", None)
130 +    assert tasks.build_message(CAMPAIGN, subscriber, "b")["Subject"] == "Last call"
131 +    assert tasks.build_message(CAMPAIGN, subscriber)["Subject"] == "Winter sale"
132 +    single = Campaign(id=1, list_id=1, subject="Only", body_text="", subject_b=None)
133 +    assert {tasks.pick_variant(single) for _ in range(20)} == {"a"}


## File: 'migrations/0052_campaign_deliveries.sql'

@@ -0,0 +1,10 @@
__new hunk__
1 +ALTER TABLE campaigns ADD COLUMN subject_b text CHECK (subject_b IS NULL OR length(subject_b) > 0);
2 +
3 +CREATE TABLE campaign_deliveries (
4 +    campaign_id bigint NOT NULL REFERENCES campaigns (id) ON DELETE CASCADE,
5 +    subscriber_id bigint NOT NULL REFERENCES subscribers (id) ON DELETE CASCADE,
6 +    status text NOT NULL CHECK (status IN ('sending', 'sent', 'refused', 'failed')),
7 +    variant char(1) NOT NULL CHECK (variant IN ('a', 'b')),
8 +    updated_at timestamptz NOT NULL DEFAULT now(),
9 +    PRIMARY KEY (campaign_id, subscriber_id)
10 +);
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (6) ===

--- R01 ---
file: tests/test_campaign_chunks.py
lines: 117-125
header: Failing Test
content:
The lost-connection test asserts that `smtplib.SMTPServerDisconnected` escapes `send_chunk`, but that cannot happen: `send_chunk` wraps the whole send loop in `except (smtplib.SMTPException, OSError)`, and `SMTPServerDisconnected` is a subclass of both `ConnectionError`/`OSError` and is handled there. The handler converts the failure into `self.retry(...)`, which raises `celery.exceptions.Retry` (or `MaxRetriesExceededError` once retries are exhausted), so the `pytest.raises(smtplib.SMTPServerDisconnected)` block never sees the asserted exception and the test fails. As a side effect, the retry path in `send_chunk` is not actually covered. Either assert on the retry behaviour (e.g. stub `send_chunk.retry`) or let the underlying error propagate from the task.

--- R02 ---
file: mailing/tasks.py
lines: 99-103
header: Lost deferred recipients
content:
If a 4xx refusal defers one or more subscribers (claim released, id appended to `deferred`) and a later subscriber in the same chunk triggers a connection error, the `except` block calls `self.retry()` and the function exits before reaching the `if deferred:` block. The deferred subscribers have their claims released but no follow-up task is ever scheduled, so they silently never receive the campaign. The same gap exists for the `SMTPSenderRefused` re-raise path.

--- R03 ---
file: mailing/tasks.py
lines: 102-103
header: Lost Deferrals
content:
Deferred subscribers have their claim rows deleted by `release`, and the follow-up is only queued after the loop with a bare `apply_async`. If that call raises (broker unavailable), or the worker dies after the loop and before the call, the task fails with no retry. The deferred subscribers then have neither a delivery row nor a pending follow-up, so they are never retried or recorded as `failed`. The deferred ids are also held only in memory until then.

--- R04 ---
file: mailing/tasks.py
lines: 94-96
header: Possible Bug
content:
A permanent `SMTPSenderRefused` (for example a 5xx for a rejected `FROM_ADDRESS` or a policy block) is handled by releasing the row and re-raising. The outer handler then retries the whole chunk with backoff (up to 5 times). Every retry hits the same refusal on the first subscriber. After `max_retries` the chunk fails and every subscriber in it is silently dropped: nothing is marked `failed` or `refused`, and no follow-up is queued. The transient (4xx) and permanent (5xx) sender cases are not told apart, unlike the recipient and data cases. Permanent sender refusals should be handled differently from transient ones.

--- R05 ---
file: mailing/tasks.py
lines: 93
header: Possible Bug
content:
A 421 reply ("service closing") to RCPT or DATA makes `smtplib` close the connection and raise `SMTPRecipientsRefused` or `SMTPDataError`. The 4xx branch treats it as a normal deferral: it releases the row and goes on to the next subscriber. That subscriber is claimed, and `send_message` then fails with `SMTPServerDisconnected` ("please run connect() first") before anything is sent. The outer handler retries the chunk, but the row is left in 'sending', so the retry skips that subscriber. The subscriber permanently misses the campaign even though no mail was sent for them, which the module docstring says only happens when the outcome is unknown. This costs one subscriber each time a 421 occurs mid-chunk. If the connection was closed by the refusal, re-raise so the chunk is retried before the next subscriber is claimed. The released subscriber is picked up again on the retry.

--- R06 ---
file: mailing/tasks.py
lines: 81-82
header: Poisoned Chunk
content:
The claim is committed before `build_message` and `send_message` run. Any exception that is not an `SMTPException` or `OSError` (for example a `ValueError` or `UnicodeError` from building the message, or a DB error from `mark`) escapes the inner handlers and the outer handler. The task fails without a retry and the row stays in `sending` forever. The rest of the chunk is never attempted because there is no per-subscriber isolation. One bad subscriber record (say, an address that the header policy rejects) can therefore stop up to 199 other deliveries. Those subscribers keep no `campaign_deliveries` row, so they are not retried until `send_campaign` is run again.

=== END OF REMARKS ===
