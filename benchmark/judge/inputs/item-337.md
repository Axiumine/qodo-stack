# Judge input item-337

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-337.json. Use only this file and the rubric.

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


## File: 'src/usage/periods.ts'

@@ -0,0 +1,48 @@
__new hunk__
1 +import { HttpError } from '../http/errors'
2 +
3 +export const UNITS = ['day', 'week', 'month'] as const
4 +export type Unit = (typeof UNITS)[number]
5 +
6 +const DAY_MS = 24 * 60 * 60 * 1000
7 +const MAX_RANGE_DAYS: Record<Unit, number> = { day: 92, week: 371, month: 731 }
8 +const DAY_PATTERN = /^(\d{4})-(\d{2})-(\d{2})$/
9 +
10 +export interface UsageQuery {
11 +  unit: Unit
12 +  from: Date
13 +  to: Date
14 +}
15 +
16 +function isUnit(value: unknown): value is Unit {
17 +  return typeof value === 'string' && (UNITS as readonly string[]).includes(value)
18 +}
19 +
20 +export function parseDay(value: unknown, field: string): Date {
21 +  const match = typeof value === 'string' ? DAY_PATTERN.exec(value) : null
22 +  if (!match) {
23 +    throw new HttpError(400, `${field} must be a date written as YYYY-MM-DD`)
24 +  }
25 +  const [year, month, day] = [Number(match[1]), Number(match[2]), Number(match[3])]
26 +  const date = new Date(Date.UTC(year, month - 1, day))
27 +  if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day) {
28 +    throw new HttpError(400, `${field} is not a calendar date`)
29 +  }
30 +  return date
31 +}
32 +
33 +export function parseUsageQuery(raw: Record<string, unknown>): UsageQuery {
34 +  const unit = raw.unit === undefined ? 'month' : raw.unit
35 +  if (!isUnit(unit)) {
36 +    throw new HttpError(400, `unit must be one of ${UNITS.join(', ')}`)
37 +  }
38 +  const from = parseDay(raw.from, 'from')
39 +  const to = parseDay(raw.to, 'to')
40 +  const days = (to.getTime() - from.getTime()) / DAY_MS
41 +  if (days < 1) {
42 +    throw new HttpError(400, 'to must be at least one day after from')
43 +  }
44 +  if (days > MAX_RANGE_DAYS[unit]) {
45 +    throw new HttpError(400, `a ${unit} report covers at most ${MAX_RANGE_DAYS[unit]} days`)
46 +  }
47 +  return { unit, from, to }
48 +}


## File: 'src/usage/record.ts'

@@ -1,8 +1,8 @@ 
__new hunk__
1  import { db } from '../db'
2  
3 +export const METRICS = ['api_calls', 'storage_mb', 'active_seats'] as const
4 +export type Metric = (typeof METRICS)[number]
5  
6  export function isMetric(value: string): value is Metric {
7    return (METRICS as readonly string[]).includes(value)
8  }
__old hunk__
 import { db } from '../db'
 
-const METRICS = ['api_calls', 'storage_mb', 'active_seats'] as const
-type Metric = (typeof METRICS)[number]
 
 export function isMetric(value: string): value is Metric {
   return (METRICS as readonly string[]).includes(value)
 }


## File: 'src/usage/report.test.ts'

@@ -0,0 +1,69 @@
__new hunk__
1 +import { beforeEach, describe, expect, it, vi } from 'vitest'
2 +
3 +vi.mock('../db', () => ({ db: { query: vi.fn() } }))
4 +
5 +import { db } from '../db'
6 +import { parseUsageQuery } from './periods'
7 +import { formatShare, usageReport } from './report'
8 +
9 +const query = vi.mocked(db.query)
10 +
11 +beforeEach(() => {
12 +  query.mockReset()
13 +})
14 +
15 +describe('parseUsageQuery', () => {
16 +  it('defaults to monthly buckets and keeps the dates at UTC midnight', () => {
17 +    const parsed = parseUsageQuery({ from: '2026-01-01', to: '2026-07-01' })
18 +    expect(parsed.unit).toBe('month')
19 +    expect(parsed.from.toISOString()).toBe('2026-01-01T00:00:00.000Z')
20 +    expect(parsed.to.toISOString()).toBe('2026-07-01T00:00:00.000Z')
21 +  })
22 +
23 +  it('rejects an unknown unit', () => {
24 +    expect(() => parseUsageQuery({ unit: 'hour', from: '2026-01-01', to: '2026-01-02' })).toThrow(/unit must be one of/)
25 +  })
26 +
27 +  it('rejects dates that do not exist', () => {
28 +    expect(() => parseUsageQuery({ from: '2026-02-30', to: '2026-03-02' })).toThrow(/not a calendar date/)
29 +    expect(() => parseUsageQuery({ from: '2026-1-1', to: '2026-03-02' })).toThrow(/YYYY-MM-DD/)
30 +  })
31 +
32 +  it('needs at least one day and limits the range per unit', () => {
33 +    expect(() => parseUsageQuery({ from: '2026-03-02', to: '2026-03-02' })).toThrow(/at least one day/)
34 +    expect(() => parseUsageQuery({ unit: 'day', from: '2026-01-01', to: '2026-06-01' })).toThrow(/at most 92 days/)
35 +    expect(parseUsageQuery({ unit: 'day', from: '2026-03-01', to: '2026-04-01' }).unit).toBe('day')
36 +  })
37 +})
38 +
39 +describe('formatShare', () => {
40 +  it('prints one decimal and handles an empty period', () => {
41 +    expect(formatShare(1, 3)).toBe('33.3')
42 +    expect(formatShare(0, 0)).toBe('0.0')
43 +  })
44 +})
45 +
46 +describe('usageReport', () => {
47 +  it('runs one query per reported metric with the tenant and the half-open range', async () => {
48 +    query.mockResolvedValue([
49 +      { bucket: '2026-01-01', used: '30' },
50 +      { bucket: '2026-02-01', used: '10' },
51 +    ])
52 +    const report = await usageReport('t1', parseUsageQuery({ unit: 'week', from: '2026-01-05', to: '2026-02-02' }))
53 +
54 +    expect(query).toHaveBeenCalledTimes(3)
55 +    const [text, params] = query.mock.calls[0] as [string, unknown[]]
56 +    expect(text).toContain("date_trunc('week'")
57 +    expect(text).toContain("interval '1 week'")
58 +    expect(params).toEqual(['t1', '2026-01-05T00:00:00.000Z', '2026-02-02T00:00:00.000Z', 'api_calls'])
59 +    expect(report.map((series) => series.metric)).toEqual(['api_calls', 'storage_mb', 'active_seats'])
60 +    expect(report[0]).toEqual({
61 +      metric: 'api_calls',
62 +      total: 40,
63 +      buckets: [
64 +        { bucket: '2026-01-01', used: 30, share: '75.0' },
65 +        { bucket: '2026-02-01', used: 10, share: '25.0' },
66 +      ],
67 +    })
68 +  })
69 +})


## File: 'src/usage/report.ts'

@@ -0,0 +1,66 @@
__new hunk__
1 +import { db } from '../db'
2 +import type { Unit, UsageQuery } from './periods'
3 +import { METRICS, type Metric } from './record'
4 +
5 +const UNIT_SQL: Record<Unit, string> = { day: 'day', week: 'week', month: 'month' }
6 +
7 +export interface UsageBucket {
8 +  bucket: string
9 +  used: number
10 +  share: string
11 +}
12 +
13 +export interface UsageSeries {
14 +  metric: Metric
15 +  total: number
16 +  buckets: UsageBucket[]
17 +}
18 +
19 +export function formatShare(used: number, total: number): string {
20 +  if (total === 0) {
21 +    return '0.0'
22 +  }
23 +  return ((used / total) * 100).toFixed(1)
24 +}
25 +
26 +async function seriesFor(tenantId: string, metric: Metric, query: UsageQuery): Promise<UsageSeries> {
27 +  const unit = UNIT_SQL[query.unit]
28 +  const rows = await db.query<{ bucket: string; used: string }>(
29 +    `WITH buckets AS (
30 +       SELECT b AS label,
31 +              b AT TIME ZONE 'UTC' AS bucket_start,
32 +              (b + interval '1 ${unit}') AT TIME ZONE 'UTC' AS bucket_end
33 +         FROM generate_series(
34 +                date_trunc('${unit}', $2::timestamptz AT TIME ZONE 'UTC'),
35 +                ($3::timestamptz AT TIME ZONE 'UTC') - interval '1 microsecond',
36 +                interval '1 ${unit}'
37 +              ) AS b
38 +     )
39 +     SELECT to_char(k.label, 'YYYY-MM-DD') AS bucket,
40 +            COALESCE(sum(e.quantity), 0)::text AS used
41 +       FROM buckets k
42 +       LEFT JOIN usage_events e
43 +         ON e.tenant_id = $1
44 +        AND e.metric = $4
45 +        AND e.occurred_at >= GREATEST(k.bucket_start, $2::timestamptz)
46 +        AND e.occurred_at < LEAST(k.bucket_end, $3::timestamptz)
47 +      GROUP BY k.label
48 +      ORDER BY k.label`,
49 +    [tenantId, query.from.toISOString(), query.to.toISOString(), metric],
50 +  )
51 +  const counts = rows.map((row) => ({ bucket: row.bucket, used: Number(row.used) }))
52 +  const total = counts.reduce((sum, row) => sum + row.used, 0)
53 +  return {
54 +    metric,
55 +    total,
56 +    buckets: counts.map((row) => ({ ...row, share: formatShare(row.used, total) })),
57 +  }
58 +}
59 +
60 +export async function usageReport(tenantId: string, query: UsageQuery): Promise<UsageSeries[]> {
61 +  const report: UsageSeries[] = []
62 +  for (const metric of METRICS) {
63 +    report.push(await seriesFor(tenantId, metric, query))
64 +  }
65 +  return report
66 +}


## File: 'src/usage/routes.ts'

@@ -1,8 +1,10 @@ 
__new hunk__
1  import { Router, type ErrorRequestHandler } from 'express'
2  import { requireTenant } from '../auth/tenant'
3  import { HttpError } from '../http/errors'
4 +import { parseUsageQuery } from './periods'
5  import { recentUsage } from './record'
6 +import { usageReport } from './report'
7  
8  export const usageRoutes = Router()
9  
10  usageRoutes.get('/usage/recent', requireTenant, async (req, res, next) => {

@@ -9,11 +11,26 @@ usageRoutes.get('/usage/recent', requireTenant, async (req, res, next) => {
__new hunk__
11    try {
12      res.json({ usage: await recentUsage(req.tenant.id) })
13    } catch (error) {
14      next(error)
15    }
16  })
17  
18 +usageRoutes.get('/usage/report', requireTenant, async (req, res, next) => {
19 +  try {
20 +    const query = parseUsageQuery(req.query)
21 +    const series = await usageReport(req.tenant.id, query)
22 +    res.json({
23 +      unit: query.unit,
24 +      from: query.from.toISOString().slice(0, 10),
25 +      to: query.to.toISOString().slice(0, 10),
26 +      series,
27 +    })
28 +  } catch (error) {
29 +    next(error)
30 +  }
31 +})
32 +
33  const sendHttpErrors: ErrorRequestHandler = (error, _req, res, next) => {
34    if (error instanceof HttpError) {
35      res.status(error.status).json({ error: error.message })
36      return


## File: 'docs/api/usage.md'

@@ -0,0 +1,35 @@
__new hunk__
1 +# Usage report
2 +
3 +## GET /usage/report
4 +
5 +Returns the usage of the caller's tenant per time bucket, one series per metric that `recordUsage` accepts
6 +(`api_calls`, `storage_mb`, `active_seats`).
7 +
8 +| Parameter | Values | Default |
9 +|---|---|---|
10 +| `unit` | `day`, `week`, `month` | `month` |
11 +| `from` | `YYYY-MM-DD`, first day included | required |
12 +| `to` | `YYYY-MM-DD`, first day **not** included | required |
13 +
14 +All dates and buckets are in UTC, whatever the tenant's time zone, so the numbers match the invoices. Weeks start
15 +on Monday. A report covers at most 92 days by day, 371 days by week and 731 days by month; a longer range
16 +answers `400`.
17 +
18 +The first and the last bucket can be partial: only events between `from` and `to` are counted.
19 +
20 +```json
21 +{
22 +  "unit": "month",
23 +  "from": "2026-01-01",
24 +  "to": "2026-03-01",
25 +  "series": [
26 +    { "metric": "api_calls", "total": 40, "buckets": [
27 +      { "bucket": "2026-01-01", "used": 30, "share": "75.0" },
28 +      { "bucket": "2026-02-01", "used": 10, "share": "25.0" }
29 +    ] }
30 +  ]
31 +}
32 +```
33 +
34 +`used` is an integer. `share` is the bucket's part of the series total in percent, rounded to one decimal for
35 +display; the shares of a series may not add up to exactly 100.0.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: src/usage/report.ts
lines: 60-66
header: Performance
content:
`usageReport` awaits each metric's query one after another, so every request to `/usage/report` pays three
sequential database round trips (and three separate scans of `usage_events`) even though the queries are
completely independent. On a slow connection or a large `usage_events` table this triples the endpoint
latency for no benefit. Either run them concurrently or fold the metric into the grouping
(`e.metric = ANY($4)` plus `GROUP BY metric, label`) so a single query returns all series.

--- R02 ---
file: docs/api/usage.md
lines: 34-35
header: Doc Mismatch
content:
The docs state that `used` is an integer, but the query returns `COALESCE(sum(e.quantity), 0)::text` with no
rounding and `report.ts` converts it with `Number()`. For any metric stored with a fractional quantity (for
example `storage_mb`, which is one of the metrics this endpoint reports on) the response will contain decimal
values, contradicting the documented contract that clients may rely on. Either round/cast in SQL or correct
the documentation.

=== END OF REMARKS ===
