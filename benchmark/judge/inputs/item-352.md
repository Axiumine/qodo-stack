# Judge input item-352

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-352.json. Use only this file and the rubric.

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


## File: 'billing/celery_app.py'

@@ -5,11 +5,12 @@ 
__new hunk__
5  from celery.schedules import crontab
6  
7  app = Celery(
8      "billing",
9      broker=os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/1"),
10 +    include=["billing.invoices", "billing.subscriptions"],
11  )
12  app.conf.timezone = "UTC"
13  app.conf.beat_schedule = {
14      "close-invoices": {"task": "billing.invoices.close_invoices", "schedule": crontab(hour=1, minute=0)},
15 +    "renew-due-subscriptions": {"task": "billing.subscriptions.renew_due", "schedule": crontab(minute="*/10")},
16  }
__old hunk__
 from celery.schedules import crontab
 
 app = Celery(
     "billing",
     broker=os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/1"),
-    include=["billing.invoices"],
 )
 app.conf.timezone = "UTC"
 app.conf.beat_schedule = {
     "close-invoices": {"task": "billing.invoices.close_invoices", "schedule": crontab(hour=1, minute=0)},
 }


## File: 'billing/db.py'

@@ -4,15 +4,16 @@ 
__new hunk__
4  from contextlib import contextmanager
5  
6  import psycopg
7  
8  DATABASE_URL = os.environ.get("BILLING_DATABASE_URL", "postgresql://billing@localhost/billing")
9 +APPLICATION_NAME = "billing"
10  
11  
12  @contextmanager
13  def connection() -> Iterator[psycopg.Connection]:
14      """A fresh connection for one unit of work. Callers commit; anything not committed is rolled back."""
15 +    conn = psycopg.connect(DATABASE_URL, connect_timeout=5, application_name=APPLICATION_NAME)
16      try:
17          yield conn
18      finally:
19          conn.rollback()
__old hunk__
 from contextlib import contextmanager
 
 import psycopg
 
 DATABASE_URL = os.environ.get("BILLING_DATABASE_URL", "postgresql://billing@localhost/billing")
 
 
 @contextmanager
 def connection() -> Iterator[psycopg.Connection]:
     """A fresh connection for one unit of work. Callers commit; anything not committed is rolled back."""
-    conn = psycopg.connect(DATABASE_URL)
     try:
         yield conn
     finally:
         conn.rollback()


## File: 'billing/plans.py'

@@ -0,0 +1,87 @@
__new hunk__
1 +"""Plans, billing periods and the body of a start-subscription request.
2 +
3 +  plan        one of PLANS
4 +  seats       1-500, default 1
5 +  trial_days  0-30, default 14; 0 means the first month is billed right away
6 +  coupon      optional code from COUPONS (any case); the discount is rounded down to the cent
7 +
8 +Billing periods are calendar months anchored at the instant billing starts (the end of the trial).
9 +"""
10 +import calendar
11 +from dataclasses import dataclass
12 +from datetime import datetime, timedelta
13 +
14 +DEFAULT_TRIAL_DAYS = 14
15 +MAX_TRIAL_DAYS = 30
16 +MAX_SEATS = 500
17 +
18 +
19 +@dataclass(frozen=True)
20 +class Plan:
21 +    id: str
22 +    price_cents: int
23 +    currency: str
24 +
25 +
26 +PLANS = {
27 +    "team": Plan("team", 900, "EUR"),
28 +    "business": Plan("business", 2400, "EUR"),
29 +}
30 +COUPONS = {"LAUNCH20": 20, "PARTNER50": 50}
31 +
32 +
33 +class InvalidRequest(ValueError):
34 +    pass
35 +
36 +
37 +@dataclass(frozen=True)
38 +class StartRequest:
39 +    plan: Plan
40 +    seats: int
41 +    trial_days: int
42 +    discount_percent: int
43 +
44 +
45 +def _whole_number(value: object, field: str) -> int:
46 +    if isinstance(value, bool) or not isinstance(value, int):
47 +        raise InvalidRequest(f"{field} must be a whole number")
48 +    return value
49 +
50 +
51 +def parse_start_request(payload: dict) -> StartRequest:
52 +    plan_id = payload.get("plan")
53 +    if not isinstance(plan_id, str) or plan_id not in PLANS:
54 +        raise InvalidRequest(f"plan must be one of {', '.join(PLANS)}")
55 +    seats = _whole_number(payload.get("seats", 1), "seats")
56 +    if not 1 <= seats <= MAX_SEATS:
57 +        raise InvalidRequest(f"seats must be between 1 and {MAX_SEATS}")
58 +    trial_days = _whole_number(payload.get("trial_days") or DEFAULT_TRIAL_DAYS, "trial_days")
59 +    if not 0 <= trial_days <= MAX_TRIAL_DAYS:
60 +        raise InvalidRequest(f"trial_days must be between 0 and {MAX_TRIAL_DAYS}")
61 +    coupon = payload.get("coupon")
62 +    if coupon is not None and not isinstance(coupon, str):
63 +        raise InvalidRequest("coupon must be a string")
64 +    code = (coupon or "").strip().upper()
65 +    if code and code not in COUPONS:
66 +        raise InvalidRequest("unknown coupon")
67 +    return StartRequest(PLANS[plan_id], seats, trial_days, COUPONS.get(code, 0))
68 +
69 +
70 +def add_months(anchor: datetime, months: int) -> datetime:
71 +    """`anchor` moved `months` calendar months ahead, the day clamped to the length of the target month."""
72 +    if anchor.tzinfo is None:
73 +        raise ValueError("anchor must be timezone-aware")
74 +    month_index = anchor.month - 1 + months
75 +    year = anchor.year + month_index // 12
76 +    month = month_index % 12 + 1
77 +    day = min(anchor.day, calendar.monthrange(year, month)[1])
78 +    return anchor.replace(year=year, month=month, day=day)
79 +
80 +
81 +def period_bounds(anchor: datetime, index: int) -> tuple[datetime, datetime]:
82 +    """Start and exclusive end of period `index` (0 = the first) of a subscription anchored at `anchor`."""
83 +    return add_months(anchor, index), add_months(anchor, index + 1)
84 +
85 +
86 +def trial_end(started: datetime, trial_days: int) -> datetime:
87 +    return started + timedelta(days=trial_days)


## File: 'billing/subscriptions.py'

@@ -0,0 +1,112 @@
__new hunk__
1 +"""Start subscriptions and charge them at the start of every monthly period through the PSP.
2 +
3 +Environment: PSP_API_KEY (required by the charging worker, secret API key of the payment service provider) and
4 +PSP_URL (optional, default https://api.psp.example/v1).
5 +"""
6 +import logging
7 +import os
8 +from datetime import datetime, timezone
9 +
10 +import httpx
11 +
12 +from billing.celery_app import app
13 +from billing.db import connection
14 +from billing.plans import PLANS, StartRequest, period_bounds, trial_end
15 +
16 +log = logging.getLogger(__name__)
17 +
18 +PSP_URL = os.environ.get("PSP_URL", "https://api.psp.example/v1")
19 +
20 +
21 +class PaymentTimeout(Exception):
22 +    """The PSP did not answer in time or failed on its side."""
23 +
24 +
25 +class PaymentDeclined(Exception):
26 +    pass
27 +
28 +
29 +def charge(customer_id: int, amount_cents: int, currency: str, idempotency_key: str) -> str:
30 +    """Charge the customer's default payment method; return the PSP's charge id."""
31 +    try:
32 +        response = httpx.post(
33 +            f"{PSP_URL}/charges",
34 +            json={"customer": str(customer_id), "amount": amount_cents, "currency": currency},
35 +            headers={"Authorization": f"Bearer {os.environ['PSP_API_KEY']}", "Idempotency-Key": idempotency_key},
36 +            timeout=15.0,
37 +        )
38 +    except httpx.TransportError as exc:
39 +        raise PaymentTimeout(str(exc)) from exc
40 +    if response.status_code == 429 or response.status_code >= 500:
41 +        raise PaymentTimeout(f"PSP answered {response.status_code}")
42 +    if response.status_code == 402:
43 +        raise PaymentDeclined(response.text[:200] or "declined")
44 +    response.raise_for_status()
45 +    return response.json()["id"]
46 +
47 +
48 +def amount_cents(price_cents: int, seats: int, discount_percent: int) -> int:
49 +    gross = price_cents * seats
50 +    return gross - gross * discount_percent // 100
51 +
52 +
53 +def start_subscription(customer_id: int, request: StartRequest, now: datetime | None = None) -> int:
54 +    anchor = trial_end(now or datetime.now(timezone.utc), request.trial_days)
55 +    with connection() as conn:
56 +        row = conn.execute(
57 +            "INSERT INTO subscriptions (customer_id, plan_id, seats, discount_percent, anchor, current_period_end, status)"
58 +            " VALUES (%s, %s, %s, %s, %s, %s, 'active') RETURNING id",
59 +            (customer_id, request.plan.id, request.seats, request.discount_percent, anchor, anchor),
60 +        ).fetchone()
61 +        conn.commit()
62 +    return row[0]
63 +
64 +
65 +@app.task(autoretry_for=(PaymentTimeout,), retry_backoff=True, retry_kwargs={"max_retries": 5})
66 +def renew_subscription(subscription_id: int) -> str:
67 +    with connection() as conn:
68 +        row = conn.execute(
69 +            "SELECT customer_id, plan_id, seats, discount_percent, anchor, periods_billed, status"
70 +            " FROM subscriptions WHERE id = %s",
71 +            (subscription_id,),
72 +        ).fetchone()
73 +    if row is None:
74 +        return "missing"
75 +    customer_id, plan_id, seats, discount_percent, anchor, periods_billed, status = row
76 +    start, end = period_bounds(anchor, periods_billed)
77 +    if status != "active" or start > datetime.now(timezone.utc):
78 +        return "skipped"
79 +    plan = PLANS[plan_id]
80 +    key = f"renewal-{subscription_id}-{periods_billed}"
81 +    try:
82 +        charge_id = charge(customer_id, amount_cents(plan.price_cents, seats, discount_percent), plan.currency, key)
83 +    except PaymentDeclined as exc:
84 +        log.warning("renewal of subscription %s declined: %s", subscription_id, exc)
85 +        with connection() as conn:
86 +            conn.execute(
87 +                "UPDATE subscriptions SET status = 'past_due' WHERE id = %s AND periods_billed = %s",
88 +                (subscription_id, periods_billed),
89 +            )
90 +            conn.commit()
91 +        return "declined"
92 +    with connection() as conn:
93 +        updated = conn.execute(
94 +            "UPDATE subscriptions SET periods_billed = periods_billed + 1, current_period_end = %s, last_charge_id = %s"
95 +            " WHERE id = %s AND periods_billed = %s",
96 +            (end, charge_id, subscription_id, periods_billed),
97 +        ).rowcount
98 +        conn.commit()
99 +    return "renewed" if updated == 1 else "already renewed"
100 +
101 +
102 +@app.task
103 +def renew_due(limit: int = 500) -> int:
104 +    with connection() as conn:
105 +        rows = conn.execute(
106 +            "SELECT id FROM subscriptions WHERE status = 'active' AND current_period_end <= now()"
107 +            " ORDER BY current_period_end LIMIT %s",
108 +            (limit,),
109 +        ).fetchall()
110 +    for (subscription_id,) in rows:
111 +        renew_subscription.delay(subscription_id)
112 +    return len(rows)


## File: 'tests/test_subscriptions.py'

@@ -0,0 +1,104 @@
__new hunk__
1 +import contextlib
2 +from datetime import datetime, timedelta, timezone
3 +
4 +import pytest
5 +
6 +from billing import plans, subscriptions
7 +from billing.plans import add_months, period_bounds
8 +
9 +UTC = timezone.utc
10 +
11 +
12 +@pytest.mark.parametrize(
13 +    ("payload", "expected"),
14 +    [
15 +        ({"plan": "team"}, (1, 14, 0)),
16 +        ({"plan": "business", "seats": 12, "trial_days": 7, "coupon": " launch20 "}, (12, 7, 20)),
17 +        ({"plan": "team", "coupon": ""}, (1, 14, 0)),
18 +        ({"plan": "team", "trial_days": 30, "coupon": None}, (1, 30, 0)),
19 +    ],
20 +)
21 +def test_parse_start_request(payload, expected):
22 +    request = plans.parse_start_request(payload)
23 +    assert (request.seats, request.trial_days, request.discount_percent) == expected
24 +
25 +
26 +@pytest.mark.parametrize(
27 +    "payload",
28 +    [{}, {"plan": "gold"}, {"plan": ["team"]}, {"plan": "team", "seats": 0}, {"plan": "team", "seats": "3"},
29 +     {"plan": "team", "trial_days": 31}, {"plan": "team", "trial_days": -1}, {"plan": "team", "trial_days": True},
30 +     {"plan": "team", "coupon": "FREE"}, {"plan": "team", "coupon": 20}],
31 +)
32 +def test_invalid_requests_are_refused(payload):
33 +    with pytest.raises(plans.InvalidRequest):
34 +        plans.parse_start_request(payload)
35 +
36 +
37 +def test_month_end_anchor_keeps_its_day_after_a_short_month():
38 +    anchor = datetime(2027, 1, 31, 9, 30, tzinfo=UTC)
39 +    assert [add_months(anchor, n).date().isoformat() for n in range(4)] == [
40 +        "2027-01-31", "2027-02-28", "2027-03-31", "2027-04-30"]
41 +    assert period_bounds(anchor, 11) == (datetime(2027, 12, 31, 9, 30, tzinfo=UTC), datetime(2028, 1, 31, 9, 30, tzinfo=UTC))
42 +
43 +
44 +def test_naive_anchor_is_refused():
45 +    with pytest.raises(ValueError):
46 +        add_months(datetime(2027, 1, 1), 1)
47 +
48 +
49 +def test_amount_rounds_the_discount_down_to_the_cent():
50 +    assert subscriptions.amount_cents(999, 3, 20) == 2398
51 +    assert subscriptions.amount_cents(900, 1, 0) == 900
52 +
53 +
54 +class FakeConn:
55 +    def __init__(self, row=None, rowcount=1):
56 +        self.row, self.rowcount, self.statements = row, rowcount, []
57 +
58 +    def execute(self, sql, params):
59 +        self.statements.append((sql, params))
60 +        return self
61 +
62 +    def fetchone(self):
63 +        return self.row
64 +
65 +    def commit(self):
66 +        self.statements.append(("COMMIT", None))
67 +
68 +
69 +@pytest.fixture
70 +def conn(monkeypatch):
71 +    fake = FakeConn()
72 +    monkeypatch.setattr(subscriptions, "connection", lambda: contextlib.nullcontext(fake))
73 +    return fake
74 +
75 +
76 +def test_renewal_charges_the_due_period_once(conn, monkeypatch):
77 +    anchor = datetime.now(UTC) - timedelta(days=40)
78 +    conn.row = (42, "team", 2, 0, anchor, 1, "active")
79 +    charges = []
80 +    monkeypatch.setattr(subscriptions, "charge", lambda *args: charges.append(args) or "ch_1")
81 +    assert subscriptions.renew_subscription(5) == "renewed"
82 +    assert charges == [(42, 1800, "EUR", "renewal-5-1")]
83 +    assert conn.statements[-1] == ("COMMIT", None)
84 +    sql, params = conn.statements[-2]
85 +    assert "periods_billed = %s" in sql
86 +    assert params == (add_months(anchor, 2), "ch_1", 5, 1)
87 +
88 +
89 +def test_a_period_that_has_not_started_is_skipped(conn, monkeypatch):
90 +    conn.row = (42, "team", 2, 0, datetime.now(UTC) + timedelta(days=3), 0, "active")
91 +    monkeypatch.setattr(subscriptions, "charge", lambda *args: pytest.fail("must not charge"))
92 +    assert subscriptions.renew_subscription(5) == "skipped"
93 +
94 +
95 +def test_a_declined_renewal_marks_the_subscription_past_due(conn, monkeypatch):
96 +    conn.row = (42, "team", 1, 0, datetime.now(UTC) - timedelta(days=1), 0, "active")
97 +
98 +    def decline(*args):
99 +        raise subscriptions.PaymentDeclined("card expired")
100 +
101 +    monkeypatch.setattr(subscriptions, "charge", decline)
102 +    assert subscriptions.renew_subscription(5) == "declined"
103 +    assert "past_due" in conn.statements[-2][0]
104 +    assert conn.statements[-1] == ("COMMIT", None)


## File: 'migrations/0031_subscriptions.sql'

@@ -0,0 +1,15 @@
__new hunk__
1 +CREATE TABLE subscriptions (
2 +  id bigserial PRIMARY KEY,
3 +  customer_id bigint NOT NULL,
4 +  plan_id text NOT NULL,
5 +  seats integer NOT NULL CHECK (seats BETWEEN 1 AND 500),
6 +  discount_percent integer NOT NULL DEFAULT 0 CHECK (discount_percent BETWEEN 0 AND 100),
7 +  anchor timestamptz NOT NULL,
8 +  periods_billed integer NOT NULL DEFAULT 0,
9 +  current_period_end timestamptz NOT NULL,
10 +  status text NOT NULL CHECK (status IN ('active', 'past_due', 'cancelled')),
11 +  last_charge_id text,
12 +  created_at timestamptz NOT NULL DEFAULT now()
13 +);
14 +
15 +CREATE INDEX subscriptions_due_idx ON subscriptions (current_period_end) WHERE status = 'active';
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: billing/plans.py
lines: 58
header: Possible Bug
content:
`trial_days=0` is silently replaced by the default. Because the lookup uses `or`, a falsy `0` falls through to `DEFAULT_TRIAL_DAYS`, so a request explicitly asking for no trial (`{"plan": "team", "trial_days": 0}`) is billed as a 14-day trial instead of being charged immediately, which contradicts the module docstring. The new tests only cover `trial_days` of 7 and 30, so this path is untested. Use an explicit `None` check instead of `or`.

--- R02 ---
file: billing/subscriptions.py
lines: 42-45
header: Retry Loop
content:
Only 402 and 429/5xx are handled explicitly; any other 4xx (e.g. 400 invalid customer, 401/403 bad `PSP_API_KEY`) falls through to `raise_for_status()` and raises `httpx.HTTPStatusError`. That exception is not in `autoretry_for`, so the task fails without marking the subscription `past_due`. Since `renew_due` keeps selecting rows with `status = 'active' AND current_period_end <= now()`, the same subscription is re-dispatched every 10 minutes forever, producing an endless stream of failing tasks and repeated calls to the PSP. Treat other 4xx as a permanent outcome instead.

--- R03 ---
file: billing/subscriptions.py
lines: 77-82
header: Race Condition
content:
The subscription row is read in one transaction, the PSP charge happens outside any transaction, and the final UPDATE only guards on `periods_billed`. If a customer cancels (status -> 'cancelled') while the charge is in flight — the window is not small, since `charge` has a 15s timeout and `retry_backoff` can stretch it over several minutes — the charge still goes through for a subscription that is no longer active. Re-checking the status immediately before charging (or taking a row lock / advisory lock per subscription) would narrow this window; note the money already taken cannot be rolled back.

--- R04 ---
file: billing/plans.py
lines: 58
header: trial_days=0 bug
content:
`payload.get("trial_days") or DEFAULT_TRIAL_DAYS` treats `0` as falsy, so an explicit `trial_days: 0` (documented as "no trial, bill immediately") is silently replaced by `14`. The docstring at the top of the file states "0 means the first month is billed right away", and the invalid-request tests do not list `trial_days: 0` as rejected, confirming it is intended to be a valid value.

=== END OF REMARKS ===
