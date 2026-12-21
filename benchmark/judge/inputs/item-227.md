# Judge input item-227

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-227.json. Use only this file and the rubric.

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


## File: 'reports/celery_app.py'

@@ -8,14 +8,15 @@ 
__new hunk__
8  from reports.db import init_db
9  
10  app = Celery(
11      "reports",
12      broker=os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/3"),
13 +    include=["reports.exports", "reports.tasks"],
14  )
15  app.conf.timezone = "UTC"
16  app.conf.beat_schedule = {
17      "nightly-exports": {"task": "reports.exports.nightly_exports", "schedule": crontab(hour=2, minute=0)},
18 +    "monthly-reports": {"task": "reports.tasks.send_monthly_reports", "schedule": crontab(day_of_month=1, hour=6, minute=0)},
19  }
20  
21  
22  @worker_process_init.connect
__old hunk__
 from reports.db import init_db
 
 app = Celery(
     "reports",
     broker=os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/3"),
-    include=["reports.exports"],
 )
 app.conf.timezone = "UTC"
 app.conf.beat_schedule = {
     "nightly-exports": {"task": "reports.exports.nightly_exports", "schedule": crontab(hour=2, minute=0)},
 }
 
 
 @worker_process_init.connect


## File: 'reports/db.py'

@@ -26,7 +26,16 @@ 
__new hunk__
26  class Invoice(Base):
27      __tablename__ = "invoices"
28  
29      id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
30      tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"))
31      total_cents: Mapped[int] = mapped_column(BigInteger)
32      issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
33 +
34 +
35 +class ReportSubscriber(Base):
36 +    __tablename__ = "report_subscribers"
37 +
38 +    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
39 +    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"))
40 +    email: Mapped[str] = mapped_column(String(320))
41 +    unsubscribed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


## File: 'reports/monthly.py'

@@ -0,0 +1,54 @@
__new hunk__
1 +"""Figures and plain-text layout of the monthly report."""
2 +from datetime import datetime, timezone
3 +from functools import lru_cache
4 +
5 +from sqlalchemy import func, select
6 +from sqlalchemy.orm import Session
7 +
8 +from reports.db import Invoice
9 +
10 +
11 +def previous_month(year: int, month: int) -> tuple[int, int]:
12 +    return (year - 1, 12) if month == 1 else (year, month - 1)
13 +
14 +
15 +@lru_cache(maxsize=64)
16 +def month_bounds(year: int, month: int) -> tuple[datetime, datetime]:
17 +    """Start and exclusive end of a calendar month in UTC."""
18 +    start = datetime(year, month, 1, tzinfo=timezone.utc)
19 +    end = datetime(year + 1, 1, 1, tzinfo=timezone.utc) if month == 12 else datetime(year, month + 1, 1, tzinfo=timezone.utc)
20 +    return start, end
21 +
22 +
23 +def format_cents(cents: int) -> str:
24 +    sign = "-" if cents < 0 else ""
25 +    whole, rest = divmod(abs(cents), 100)
26 +    return f"{sign}{whole:,}.{rest:02d}"
27 +
28 +
29 +def _totals(session: Session, tenant_id: int, year: int, month: int) -> tuple[int, int]:
30 +    start, end = month_bounds(year, month)
31 +    count, cents = session.execute(
32 +        select(func.count(Invoice.id), func.coalesce(func.sum(Invoice.total_cents), 0)).where(
33 +            Invoice.tenant_id == tenant_id, Invoice.issued_at >= start, Invoice.issued_at < end
34 +        )
35 +    ).one()
36 +    return int(count), int(cents)
37 +
38 +
39 +def summary(session: Session, tenant_id: int, year: int, month: int) -> list[dict[str, str]]:
40 +    count, cents = _totals(session, tenant_id, year, month)
41 +    previous_count, previous_cents = _totals(session, tenant_id, *previous_month(year, month))
42 +    change = cents - previous_cents
43 +    return [
44 +        {"metric": "invoices", "value": str(count), "change": f"{count - previous_count:+d}"},
45 +        {"metric": "invoiced", "value": format_cents(cents), "change": ("+" if change >= 0 else "") + format_cents(change)},
46 +    ]
47 +
48 +
49 +def render_table(rows: list[dict[str, str]], columns: list[str] = ["metric", "value", "change"]) -> str:
50 +    widths = [max([len(column)] + [len(row[column]) for row in rows]) for column in columns]
51 +    lines = ["  ".join(column.title().ljust(width) for column, width in zip(columns, widths)).rstrip()]
52 +    for row in rows:
53 +        lines.append("  ".join(row[column].ljust(width) for column, width in zip(columns, widths)).rstrip())
54 +    return "\n".join(lines)


## File: 'reports/tasks.py'

@@ -0,0 +1,71 @@
__new hunk__
1 +"""Monthly report e-mails (beat: 1st of the month); each active tenant gets the figures of the month before."""
2 +import logging
3 +import os
4 +import smtplib
5 +from datetime import datetime, timezone
6 +from email.message import EmailMessage
7 +
8 +from sqlalchemy import select
9 +from sqlalchemy.orm import Session
10 +
11 +from reports.celery_app import app
12 +from reports.db import ReportSubscriber, SessionLocal, Tenant
13 +from reports.monthly import previous_month, render_table, summary
14 +
15 +log = logging.getLogger(__name__)
16 +
17 +SMTP_HOST = os.environ.get("REPORTS_SMTP_HOST", "localhost")
18 +SENDER = "Acme Reports <reports@acme.example>"
19 +
20 +
21 +def subscriber_emails(session: Session, tenant_id: int) -> list[str]:
22 +    statement = (
23 +        select(ReportSubscriber.email)
24 +        .where(ReportSubscriber.tenant_id == tenant_id)
25 +        .where(ReportSubscriber.unsubscribed_at == None)  # noqa: E711
26 +        .order_by(ReportSubscriber.email)
27 +    )
28 +    return list(session.scalars(statement))
29 +
30 +
31 +def collect_recipients(session: Session, tenant_id: int, recipients: list[str] = []) -> list[str]:
32 +    """The tenant's active subscribers, after any addresses the caller passes in, without duplicates."""
33 +    for email in subscriber_emails(session, tenant_id):
34 +        if email.lower() not in {known.lower() for known in recipients}:
35 +            recipients.append(email)
36 +    return recipients
37 +
38 +
39 +def send_mail(recipients: list[str], subject: str, body: str) -> None:
40 +    with smtplib.SMTP(SMTP_HOST, 25, timeout=30) as smtp:
41 +        for recipient in recipients:
42 +            message = EmailMessage()
43 +            message["From"] = SENDER
44 +            message["To"] = recipient
45 +            message["Subject"] = subject
46 +            message.set_content(body)
47 +            smtp.send_message(message)
48 +
49 +
50 +@app.task
51 +def send_monthly_reports(now_iso: str | None = None) -> int:
52 +    now = datetime.fromisoformat(now_iso) if now_iso else datetime.now(timezone.utc)
53 +    year, month = previous_month(now.year, now.month)
54 +    sent = failed = 0
55 +    with SessionLocal() as session:
56 +        tenants = session.scalars(select(Tenant).where(Tenant.active.is_(True)).order_by(Tenant.id)).all()
57 +        for tenant in tenants:
58 +            try:
59 +                recipients = collect_recipients(session, tenant.id)
60 +                if not recipients:
61 +                    continue
62 +                body = render_table(summary(session, tenant.id, year, month))
63 +                send_mail(recipients, f"{tenant.name}: report for {month:02d}/{year}", body)
64 +                sent += 1
65 +            except Exception:
66 +                session.rollback()
67 +                failed += 1
68 +                log.exception("monthly report for tenant %s failed", tenant.id)
69 +    if failed:
70 +        raise RuntimeError(f"{failed} monthly reports failed, {sent} sent")
71 +    return sent


## File: 'tests/test_reports.py'

@@ -0,0 +1,83 @@
__new hunk__
1 +from datetime import datetime, timezone
2 +
3 +import pytest
4 +from sqlalchemy import create_engine
5 +from sqlalchemy.orm import Session
6 +
7 +from reports import monthly, tasks
8 +from reports.db import Base, Invoice, ReportSubscriber, Tenant
9 +
10 +UTC = timezone.utc
11 +
12 +
13 +@pytest.fixture
14 +def session():
15 +    engine = create_engine("sqlite://")
16 +    Base.metadata.create_all(engine)
17 +    with Session(engine) as session:
18 +        session.add(Tenant(id=1, name="Acme", active=True))
19 +        session.add_all([
20 +            ReportSubscriber(id=1, tenant_id=1, email="ops@acme.example"),
21 +            ReportSubscriber(id=2, tenant_id=1, email="cfo@acme.example"),
22 +            ReportSubscriber(id=3, tenant_id=1, email="old@acme.example", unsubscribed_at=datetime(2026, 5, 1, tzinfo=UTC)),
23 +            Invoice(id=1, tenant_id=1, total_cents=12000, issued_at=datetime(2027, 1, 31, 23, 59, tzinfo=UTC)),
24 +            Invoice(id=2, tenant_id=1, total_cents=4550, issued_at=datetime(2027, 2, 1, 0, 0, tzinfo=UTC)),
25 +            Invoice(id=3, tenant_id=1, total_cents=50, issued_at=datetime(2027, 2, 28, 12, 0, tzinfo=UTC)),
26 +        ])
27 +        session.commit()
28 +        yield session
29 +
30 +
31 +def test_subscriber_emails_skips_unsubscribed_addresses(session):
32 +    assert tasks.subscriber_emails(session, 1) == ["cfo@acme.example", "ops@acme.example"]
33 +
34 +
35 +def test_collect_recipients_adds_subscribers_after_the_given_addresses(session):
36 +    given = ["Owner@acme.example", "OPS@acme.example"]
37 +    assert tasks.collect_recipients(session, 1, given) == ["Owner@acme.example", "OPS@acme.example", "cfo@acme.example"]
38 +
39 +
40 +def test_month_bounds_cover_december():
41 +    assert monthly.month_bounds(2026, 12) == (datetime(2026, 12, 1, tzinfo=UTC), datetime(2027, 1, 1, tzinfo=UTC))
42 +    assert monthly.previous_month(2027, 1) == (2026, 12)
43 +
44 +
45 +@pytest.mark.parametrize(("cents", "text"), [(0, "0.00"), (5, "0.05"), (123456, "1,234.56"), (-7450, "-74.50")])
46 +def test_format_cents(cents, text):
47 +    assert monthly.format_cents(cents) == text
48 +
49 +
50 +def test_summary_compares_with_the_month_before(session):
51 +    rows = monthly.summary(session, 1, 2027, 2)
52 +    assert rows == [
53 +        {"metric": "invoices", "value": "2", "change": "+1"},
54 +        {"metric": "invoiced", "value": "46.00", "change": "-74.00"},
55 +    ]
56 +    assert monthly.render_table(rows).splitlines() == [
57 +        "Metric    Value  Change",
58 +        "invoices  2      +1",
59 +        "invoiced  46.00  -74.00",
60 +    ]
61 +
62 +
63 +def test_send_monthly_reports_mails_every_subscriber(session, monkeypatch):
64 +    mails = []
65 +    monkeypatch.setattr(tasks, "SessionLocal", lambda: session)
66 +    monkeypatch.setattr(tasks, "send_mail", lambda to, subject, body: mails.append((list(to), subject)))
67 +    assert tasks.send_monthly_reports("2027-03-01T06:00:00+00:00") == 1
68 +    assert mails == [(["cfo@acme.example", "ops@acme.example"], "Acme: report for 02/2027")]
69 +
70 +
71 +def test_a_failing_tenant_does_not_stop_the_others_but_fails_the_task(session, monkeypatch):
72 +    session.add(Tenant(id=2, name="Beta", active=True))
73 +    session.commit()
74 +    monkeypatch.setattr(tasks, "SessionLocal", lambda: session)
75 +    monkeypatch.setattr(tasks, "collect_recipients", lambda s, tenant_id: ["x@beta.example"] if tenant_id == 2 else 1 / 0)
76 +    sent = []
77 +    monkeypatch.setattr(tasks, "send_mail", lambda to, subject, body: sent.append(subject))
78 +    rollbacks = []
79 +    monkeypatch.setattr(session, "rollback", lambda: rollbacks.append(True))
80 +    with pytest.raises(RuntimeError, match="1 monthly reports failed, 1 sent"):
81 +        tasks.send_monthly_reports("2027-03-01T06:00:00+00:00")
82 +    assert sent == ["Beta: report for 02/2027"]
83 +    assert rollbacks == [True]


## File: 'migrations/0042_report_subscribers.sql'

@@ -0,0 +1,9 @@
__new hunk__
1 +CREATE TABLE report_subscribers (
2 +  id bigserial PRIMARY KEY,
3 +  tenant_id bigint NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
4 +  email varchar(320) NOT NULL,
5 +  unsubscribed_at timestamptz,
6 +  created_at timestamptz NOT NULL DEFAULT now()
7 +);
8 +
9 +CREATE UNIQUE INDEX report_subscribers_tenant_email_idx ON report_subscribers (tenant_id, lower(email));
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (6) ===

--- R01 ---
file: reports/db.py
lines: 35-41
header: Schema Drift
content:
The `ReportSubscriber` model does not match migration `0042_report_subscribers.sql`: the table declares `created_at timestamptz NOT NULL DEFAULT now()` and a unique index on `(tenant_id, lower(email))`, and `ON DELETE CASCADE` on `tenant_id`, none of which are reflected on the model. Any schema built from `Base.metadata.create_all` (which the new tests do) will lack the unique index, so duplicate subscribers differing only in letter case can be inserted there while production rejects them, hiding constraint violations from tests.

--- R02 ---
file: reports/tasks.py
lines: 41-47
header: Delivery Aborts
content:
`send_mail` loops over all recipients on a single connection with no per-recipient error handling. If the server rejects one address (hard bounce, 550, greylisting), `smtp.send_message` raises, so the remaining subscribers of that tenant never get the report, and the tenant is counted as failed in `send_monthly_reports` even though earlier messages were already delivered. A single stale address therefore suppresses the whole tenant's distribution.

--- R03 ---
file: reports/tasks.py
lines: 31-36
header: Mutable Default Argument
content:
`collect_recipients` uses a mutable default `recipients: list[str] = []`. Because the default list is created once at function-definition time and shared across all calls, the first tenant's subscriber emails are appended to that list and then visible to every subsequent tenant in the `send_monthly_reports` loop. With two or more active tenants, tenant B's report email will be sent to tenant A's subscribers as well, causing a cross-tenant data leak. The existing tests only exercise a single tenant (or monkeypatch `collect_recipients`), so this is not caught.

--- R04 ---
file: reports/tasks.py
lines: 31-36
header: Mutable Default Argument
content:
`collect_recipients` has a default of `recipients: list[str] = []` and appends to that list in place. The default list is created once and shared by every call that omits the argument. `send_monthly_reports` calls `collect_recipients(session, tenant.id)` without it, so subscribers accumulate across tenants in the same run, and across runs in the same long-lived worker process. The second tenant's report is then mailed to the first tenant's subscribers as well. This sends one tenant's invoice totals to another tenant's addresses. It also grows the list indefinitely and sends duplicate or stale recipients on later months. The tests don't catch it. The `collect_recipients` test always passes an explicit list, and the task tests use a single tenant or patch out `collect_recipients`.

--- R05 ---
file: reports/tasks.py
lines: 31-36
header: Mutable Default Argument
content:
`collect_recipients` has a mutable default `recipients: list[str] = []` and then appends to it. `send_monthly_reports` calls `collect_recipients(session, tenant.id)` without that argument, so every call shares and grows the same list. The second tenant in a run gets the first tenant's subscribers in its recipients, so its financial figures are e-mailed to another tenant's staff. A tenant with no subscribers also never hits `if not recipients: continue`, because the list is already non-empty, so it still triggers a mail. The list lives as long as the worker process, so later monthly runs keep mailing addresses that have since unsubscribed. The tests do not catch this because the only multi-tenant test stubs `collect_recipients`, and the other tests either pass their own list or use a single tenant. When a caller does pass a list, it is also mutated in place. Copy the input into a new list instead of using a shared default.

--- R06 ---
file: reports/tasks.py
lines: 31-36
header: Cross-Tenant Leak
content:
`collect_recipients` uses a mutable default argument (`recipients: list[str] = []`). That default list is created once and shared by every call that omits the argument, and the function appends to it in place. `send_monthly_reports` calls it as `collect_recipients(session, tenant.id)` for each tenant, so the list keeps growing across tenants: the second tenant's report is also addressed to the first tenant's subscribers, the third to the first two, and so on. This sends one tenant's invoiced figures to another tenant's contacts. The new tests do not catch it because they either pass an explicit list or monkeypatch the function, and only exercise a single tenant.

=== END OF REMARKS ===
