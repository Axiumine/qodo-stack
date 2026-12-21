# Judge input item-291

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-291.json. Use only this file and the rubric.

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


## File: 'reports/api.py'

@@ -1,13 +1,15 @@ 
__new hunk__
1  import logging
2  
3 +from fastapi import APIRouter, Depends, HTTPException, Request
4 +from pydantic import BaseModel, Field
5  from sqlalchemy import func, select
6  from sqlalchemy.orm import Session
7  
8 +from reports import filters as report_filters
9  from reports.auth import CurrentUser, current_user
10  from reports.db import get_session
11 +from reports.models import Order, SavedReport
12  
13  log = logging.getLogger(__name__)
14  router = APIRouter(prefix="/reports")
15  
__old hunk__
 import logging
 
-from fastapi import APIRouter, Depends
 from sqlalchemy import func, select
 from sqlalchemy.orm import Session
 
 from reports.auth import CurrentUser, current_user
 from reports.db import get_session
-from reports.models import Order
 
 log = logging.getLogger(__name__)
 router = APIRouter(prefix="/reports")
 

@@ -16,4 +18,57 @@ 
__new hunk__
18  def order_count(user: CurrentUser = Depends(current_user), session: Session = Depends(get_session)):
19      total = session.scalar(select(func.count(Order.id)).where(Order.tenant_id == user.tenant_id))
20      log.info("order count for tenant %s requested by user %s", user.tenant_id, user.id)
21      return {"orders": total}
22 +
23 +
24 +class SavedReportIn(BaseModel):
25 +    name: str = Field(min_length=1, max_length=100)
26 +    params: dict[str, str]
27 +
28 +
29 +def parse_or_422(params: dict[str, str]) -> report_filters.ReportFilters:
30 +    try:
31 +        return report_filters.parse_filters(params)
32 +    except report_filters.FilterError as error:
33 +        raise HTTPException(status_code=422, detail=str(error)) from error
34 +
35 +
36 +@router.get("/orders")
37 +def orders_report(request: Request, user: CurrentUser = Depends(current_user), session: Session = Depends(get_session)):
38 +    current = parse_or_422(dict(request.query_params))
39 +    return {"group_by": current.group_by, "rows": report_filters.run_report(session, user.tenant_id, current)}
40 +
41 +
42 +@router.get("/orders/status-counts")
43 +def orders_status_counts(status: str = "", user: CurrentUser = Depends(current_user),
44 +                         session: Session = Depends(get_session)):
45 +    try:
46 +        statuses = report_filters.parse_statuses(status)
47 +    except report_filters.FilterError as error:
48 +        raise HTTPException(status_code=422, detail=str(error)) from error
49 +    return report_filters.status_counts(session, user.tenant_id, statuses)
50 +
51 +
52 +@router.post("/saved", status_code=201)
53 +def save_report(body: SavedReportIn, user: CurrentUser = Depends(current_user), session: Session = Depends(get_session)):
54 +    parse_or_422(body.params)
55 +    report = SavedReport(tenant_id=user.tenant_id, owner_id=user.id, name=body.name, params=body.params)
56 +    session.add(report)
57 +    session.commit()
58 +    return {"id": report.id, "name": report.name}
59 +
60 +
61 +@router.get("/saved/{report_id}")
62 +def run_saved_report(report_id: int, user: CurrentUser = Depends(current_user), session: Session = Depends(get_session)):
63 +    report = session.scalar(
64 +        select(SavedReport).where(
65 +            SavedReport.id == report_id,
66 +            SavedReport.tenant_id == user.tenant_id,
67 +            SavedReport.owner_id == user.id,
68 +        )
69 +    )
70 +    if report is None:
71 +        raise HTTPException(status_code=404, detail="saved report not found")
72 +    current = parse_or_422(report.params)
73 +    return {"name": report.name, "group_by": current.group_by,
74 +            "rows": report_filters.run_report(session, user.tenant_id, current)}


## File: 'reports/filters.py'

@@ -0,0 +1,108 @@
__new hunk__
1 +"""Filters for the orders report: parsed from query parameters and applied to one SQLAlchemy select."""
2 +from __future__ import annotations
3 +
4 +from dataclasses import dataclass
5 +from datetime import date, datetime, time, timedelta, timezone
6 +
7 +from sqlalchemy import Select, bindparam, func, literal_column, select, text
8 +from sqlalchemy.orm import Session
9 +
10 +from reports.models import Order
11 +
12 +STATUSES = ("pending", "paid", "shipped", "cancelled", "refunded")
13 +GROUP_COLUMNS = {"status": "orders.status", "region": "orders.region"}
14 +MAX_RANGE_DAYS = 366
15 +EARLIEST = date(2000, 1, 1)
16 +LATEST = date(2099, 12, 31)
17 +
18 +STATUS_COUNTS = text(
19 +    "SELECT status, count(*) AS orders FROM orders "
20 +    "WHERE tenant_id = :tenant_id AND status IN :statuses "
21 +    "GROUP BY status ORDER BY status"
22 +).bindparams(bindparam("statuses", expanding=True))
23 +
24 +
25 +class FilterError(ValueError):
26 +    pass
27 +
28 +
29 +@dataclass(frozen=True)
30 +class ReportFilters:
31 +    date_from: date
32 +    date_to: date
33 +    statuses: tuple[str, ...] = ()
34 +    unshipped_only: bool = False
35 +    group_by: str = "status"
36 +
37 +    def window(self) -> tuple[datetime, datetime]:
38 +        start = datetime.combine(self.date_from, time.min, tzinfo=timezone.utc)
39 +        end = datetime.combine(self.date_to + timedelta(days=1), time.min, tzinfo=timezone.utc)
40 +        return start, end
41 +
42 +
43 +def parse_statuses(raw: str) -> tuple[str, ...]:
44 +    statuses = tuple(dict.fromkeys(part.strip() for part in raw.split(",") if part.strip()))
45 +    unknown = [status for status in statuses if status not in STATUSES]
46 +    if unknown:
47 +        raise FilterError(f"unknown status: {', '.join(unknown)}")
48 +    return statuses
49 +
50 +
51 +def parse_filters(params: dict[str, str]) -> ReportFilters:
52 +    try:
53 +        date_from = date.fromisoformat(params["from"])
54 +        date_to = date.fromisoformat(params["to"])
55 +    except KeyError as error:
56 +        raise FilterError(f"{error.args[0]} is required") from error
57 +    except (TypeError, ValueError) as error:
58 +        raise FilterError("from and to must be dates as YYYY-MM-DD") from error
59 +    if not (EARLIEST <= date_from <= LATEST and EARLIEST <= date_to <= LATEST):
60 +        raise FilterError(f"dates must lie between {EARLIEST} and {LATEST}")
61 +    if date_to < date_from:
62 +        raise FilterError("to must not be before from")
63 +    if (date_to - date_from).days >= MAX_RANGE_DAYS:
64 +        raise FilterError(f"the range may cover at most {MAX_RANGE_DAYS} days")
65 +    group_by = params.get("group_by", "status")
66 +    if group_by not in GROUP_COLUMNS:
67 +        raise FilterError(f"group_by must be one of {', '.join(GROUP_COLUMNS)}")
68 +    unshipped = params.get("unshipped", "false")
69 +    if unshipped not in ("true", "false"):
70 +        raise FilterError("unshipped must be true or false")
71 +    statuses = parse_statuses(params.get("status", ""))
72 +    return ReportFilters(date_from, date_to, statuses, unshipped == "true", group_by)
73 +
74 +
75 +def report_query(tenant_id: int, filters: ReportFilters) -> Select:
76 +    start, end = filters.window()
77 +    bucket = literal_column(GROUP_COLUMNS[filters.group_by]).label("bucket")
78 +    query = (
79 +        select(
80 +            bucket,
81 +            Order.currency,
82 +            func.count(Order.id).label("orders"),
83 +            func.coalesce(func.sum(Order.total_cents), 0).label("total_cents"),
84 +        )
85 +        .where(Order.tenant_id == tenant_id, Order.created_at >= start, Order.created_at < end)
86 +        .group_by(bucket, Order.currency)
87 +        .order_by(bucket, Order.currency)
88 +    )
89 +    if filters.statuses:
90 +        query = query.where(Order.status.in_(filters.statuses))
91 +    if filters.unshipped_only:
92 +        query = query.where(Order.shipped_at == None)
93 +    return query
94 +
95 +
96 +def run_report(session: Session, tenant_id: int, filters: ReportFilters) -> list[dict]:
97 +    rows = session.execute(report_query(tenant_id, filters)).all()
98 +    return [
99 +        {"bucket": row.bucket, "currency": row.currency, "orders": row.orders, "total_cents": int(row.total_cents)}
100 +        for row in rows
101 +    ]
102 +
103 +
104 +def status_counts(session: Session, tenant_id: int, statuses: tuple[str, ...]) -> dict[str, int]:
105 +    if not statuses:
106 +        return {}
107 +    rows = session.execute(STATUS_COUNTS, {"tenant_id": tenant_id, "statuses": list(statuses)})
108 +    return {status: count for status, count in rows}


## File: 'reports/models.py'

@@ -1,7 +1,7 @@ 
__new hunk__
1  from datetime import datetime
2  
3 +from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, Integer, String, func
4  from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
5  
6  
7  class Base(DeclarativeBase):
__old hunk__
 from datetime import datetime
 
-from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String
 from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
 
 
 class Base(DeclarativeBase):

@@ -26,11 +26,22 @@ 
__new hunk__
26  class Order(Base):
27      __tablename__ = "orders"
28  
29      id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
30      tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
31      status: Mapped[str] = mapped_column(String(20))
32      region: Mapped[str] = mapped_column(String(40))
33      currency: Mapped[str] = mapped_column(String(3))
34      total_cents: Mapped[int] = mapped_column(BigInteger)
35      created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
36      shipped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
37 +
38 +
39 +class SavedReport(Base):
40 +    __tablename__ = "saved_reports"
41 +
42 +    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
43 +    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
44 +    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
45 +    name: Mapped[str] = mapped_column(String(100))
46 +    params: Mapped[dict] = mapped_column(JSON)
47 +    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


## File: 'tests/test_report_filters.py'

@@ -0,0 +1,94 @@
__new hunk__
1 +from datetime import date, datetime, timezone
2 +
3 +import pytest
4 +from sqlalchemy import create_engine
5 +from sqlalchemy.orm import Session
6 +
7 +from reports import filters
8 +from reports.models import Base, Order
9 +
10 +
11 +def utc(*args):
12 +    return datetime(*args, tzinfo=timezone.utc)
13 +
14 +
15 +@pytest.fixture
16 +def session():
17 +    engine = create_engine("sqlite://")
18 +    Base.metadata.create_all(engine)
19 +    with Session(engine) as session:
20 +        session.add_all(
21 +            [
22 +                Order(id=1, tenant_id=1, status="paid", region="eu", currency="EUR", total_cents=1000,
23 +                      created_at=utc(2026, 11, 1, 0, 0), shipped_at=None),
24 +                Order(id=2, tenant_id=1, status="shipped", region="eu", currency="EUR", total_cents=2500,
25 +                      created_at=utc(2026, 11, 30, 23, 59), shipped_at=utc(2026, 12, 1, 8, 0)),
26 +                Order(id=3, tenant_id=1, status="paid", region="us", currency="USD", total_cents=700,
27 +                      created_at=utc(2026, 11, 15, 12, 0), shipped_at=None),
28 +                Order(id=4, tenant_id=1, status="paid", region="eu", currency="EUR", total_cents=900,
29 +                      created_at=utc(2026, 12, 1, 0, 0), shipped_at=None),
30 +                Order(id=5, tenant_id=2, status="paid", region="eu", currency="EUR", total_cents=5000,
31 +                      created_at=utc(2026, 11, 10, 9, 0), shipped_at=None),
32 +            ]
33 +        )
34 +        session.commit()
35 +        yield session
36 +
37 +
38 +NOVEMBER = {"from": "2026-11-01", "to": "2026-11-30"}
39 +
40 +
41 +def test_the_last_day_is_included_and_the_next_day_is_not(session):
42 +    rows = filters.run_report(session, 1, filters.parse_filters(NOVEMBER))
43 +    assert rows == [
44 +        {"bucket": "paid", "currency": "EUR", "orders": 1, "total_cents": 1000},
45 +        {"bucket": "paid", "currency": "USD", "orders": 1, "total_cents": 700},
46 +        {"bucket": "shipped", "currency": "EUR", "orders": 1, "total_cents": 2500},
47 +    ]
48 +
49 +
50 +def test_unshipped_only_keeps_orders_without_a_shipping_date(session):
51 +    current = filters.parse_filters({**NOVEMBER, "unshipped": "true", "group_by": "region"})
52 +    rows = filters.run_report(session, 1, current)
53 +    assert rows == [
54 +        {"bucket": "eu", "currency": "EUR", "orders": 1, "total_cents": 1000},
55 +        {"bucket": "us", "currency": "USD", "orders": 1, "total_cents": 700},
56 +    ]
57 +
58 +
59 +def test_status_filter_and_tenant_isolation(session):
60 +    current = filters.parse_filters({**NOVEMBER, "status": "shipped"})
61 +    assert filters.run_report(session, 1, current) == [
62 +        {"bucket": "shipped", "currency": "EUR", "orders": 1, "total_cents": 2500},
63 +    ]
64 +    assert filters.run_report(session, 3, current) == []
65 +
66 +
67 +def test_status_counts_binds_the_list(session):
68 +    assert filters.status_counts(session, 1, ("paid", "shipped")) == {"paid": 3, "shipped": 1}
69 +    assert filters.status_counts(session, 1, ()) == {}
70 +
71 +
72 +@pytest.mark.parametrize(
73 +    "params, message",
74 +    [
75 +        ({"to": "2026-11-30"}, "from is required"),
76 +        ({"from": "2026-11-31", "to": "2026-12-01"}, "YYYY-MM-DD"),
77 +        ({"from": "2026-12-01", "to": "2026-11-30"}, "before from"),
78 +        ({"from": "2025-11-29", "to": "2026-11-30"}, "at most 366 days"),
79 +        ({**NOVEMBER, "group_by": "orders.id; DROP TABLE orders"}, "group_by must be one of"),
80 +        ({**NOVEMBER, "status": "paid,lost"}, "unknown status: lost"),
81 +        ({**NOVEMBER, "unshipped": "yes"}, "true or false"),
82 +        ({"from": "9999-12-31", "to": "9999-12-31"}, "between 2000-01-01 and 2099-12-31"),
83 +        ({"from": "1999-12-31", "to": "2000-01-02"}, "between"),
84 +    ],
85 +)
86 +def test_invalid_filters_are_refused(params, message):
87 +    with pytest.raises(filters.FilterError, match=message):
88 +        filters.parse_filters(params)
89 +
90 +
91 +def test_a_full_leap_year_is_allowed():
92 +    current = filters.parse_filters({"from": "2028-01-01", "to": "2028-12-31"})
93 +    assert current.window() == (utc(2028, 1, 1), utc(2029, 1, 1))
94 +    assert current.date_to == date(2028, 12, 31)


## File: 'docs/reports.md'

@@ -0,0 +1,20 @@
__new hunk__
1 +# Orders report
2 +
3 +`GET /reports/orders?from=YYYY-MM-DD&to=YYYY-MM-DD` returns order counts and totals for the caller's tenant.
4 +
5 +| Parameter | Meaning |
6 +|---|---|
7 +| `from`, `to` | required; both days are included, as UTC days; at most 366 days, between 2000-01-01 and 2099-12-31 |
8 +| `status` | optional, comma-separated: `pending`, `paid`, `shipped`, `cancelled`, `refunded` |
9 +| `unshipped` | `true` keeps only orders that have no shipping date yet; default `false` |
10 +| `group_by` | `status` (default) or `region` |
11 +
12 +Rows are always split by currency as well, so totals of different currencies are never added together. Amounts
13 +are integer cents.
14 +
15 +`GET /reports/orders/status-counts?status=paid,shipped` counts all orders of the tenant in those statuses.
16 +
17 +## Saved reports
18 +
19 +`POST /reports/saved` with `{"name": "...", "params": {...}}` stores a set of the parameters above (they are
20 +checked first, `422` otherwise). `GET /reports/saved/{id}` runs it again; only the user who saved it can run it.


## File: 'migrations/0031_saved_reports.sql'

@@ -0,0 +1,10 @@
__new hunk__
1 +CREATE TABLE saved_reports (
2 +    id bigserial PRIMARY KEY,
3 +    tenant_id bigint NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
4 +    owner_id bigint NOT NULL REFERENCES users (id) ON DELETE CASCADE,
5 +    name varchar(100) NOT NULL CHECK (length(name) > 0),
6 +    params jsonb NOT NULL,
7 +    created_at timestamptz NOT NULL DEFAULT now()
8 +);
9 +
10 +CREATE INDEX saved_reports_tenant_owner_idx ON saved_reports (tenant_id, owner_id);
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: reports/filters.py
lines: 51-54
header: Silent Param Drop
content:
`parse_filters` only reads the keys it knows and ignores everything else, so a request (or a saved report)
containing a misspelled or unsupported key such as `groupby` or `unshiped` is accepted with a 200/201 and
silently runs with defaults. For saved reports this is especially confusing: `POST /reports/saved` validates
and stores the params, then `GET /reports/saved/{id}` returns results grouped by `status` even though the
caller asked for something else. Rejecting unknown keys would surface the mistake at save time instead.

--- R02 ---
file: reports/filters.py
lines: 85
header: Missing Index
content:
The new report query filters `orders` on `tenant_id`, a `created_at` range and optionally `status` /
`shipped_at`, but the only index on `orders` is the single-column `tenant_id` index. For a tenant with a
large number of orders every call to `GET /reports/orders` (and every saved-report run) has to scan all of
that tenant's rows to apply the date window. A composite index such as `(tenant_id, created_at)` would keep
the report bounded to the requested window; this is only noticeable once per-tenant order volume is high.

--- R03 ---
file: reports/models.py
lines: 46
header: Schema Drift
content:
`SavedReport.params` is declared with the generic `sqlalchemy.JSON` type, which renders as `json` on
PostgreSQL, while `migrations/0031_saved_reports.sql` creates the column as `jsonb`. Anything that builds
the schema from metadata (tests, dev bootstrap, schema-diff tooling) will therefore not match the migrated
production schema, and `jsonb`-specific behaviour (indexing, key ordering, deduplication) is lost on the
metadata-created path. Pick one type, e.g. `sqlalchemy.dialects.postgresql.JSONB` (optionally with a
generic `JSON` variant for SQLite) or change the migration to `json`.

=== END OF REMARKS ===
