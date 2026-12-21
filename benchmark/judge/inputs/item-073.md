# Judge input item-073

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-073.json. Use only this file and the rubric.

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


## File: 'src/reports/queries.ts'

@@ -1,9 +1,10 @@ 
__new hunk__
1  export interface UsageFilter {
2    customerId: string
3    from: Date
4    to: Date
5    meter?: string
6 +  meters?: string[]
7  }
8  
9  export interface Query {
10    text: string

@@ -10,14 +11,22 @@ export interface Query {
__new hunk__
11    params: unknown[]
12  }
13  
14  export function buildUsageQuery(filter: UsageFilter): Query {
15    const params: unknown[] = [filter.customerId, filter.from, filter.to]
16 +  const where = ['customer_id = $1', 'occurred_at >= $2', 'occurred_at < $3']
17    if (filter.meter) {
18      params.push(filter.meter)
19 +    where.push(`meter = $${params.length}`)
20    }
21 +  if (filter.meters && filter.meters.length > 0) {
22 +    params.push(filter.meters)
23 +    where.push(`meter = ANY($${params.length})`)
24 +  }
25 +  const text = [
26 +    'SELECT occurred_at, meter, units',
27 +    'FROM usage_events',
28 +    `WHERE ${where.join(' AND ')}`,
29 +    'ORDER BY occurred_at ASC',
30 +  ].join(' ')
31    return { text, params }
32  }
__old hunk__
   params: unknown[]
 }
 
 export function buildUsageQuery(filter: UsageFilter): Query {
-  let text =
-    'SELECT occurred_at, meter, units FROM usage_events WHERE customer_id = $1 AND occurred_at >= $2 AND occurred_at < $3'
   const params: unknown[] = [filter.customerId, filter.from, filter.to]
   if (filter.meter) {
-    text += ' AND meter = $4'
     params.push(filter.meter)
   }
-  text += ' ORDER BY occurred_at ASC'
   return { text, params }
 }


## File: 'src/reports/timezone.ts'

@@ -0,0 +1,51 @@
__new hunk__
1 +const formatters = new Map<string, Intl.DateTimeFormat>()
2 +
3 +function formatterFor(timeZone: string): Intl.DateTimeFormat {
4 +  let formatter = formatters.get(timeZone)
5 +  if (!formatter) {
6 +    formatter = new Intl.DateTimeFormat('en-CA', {
7 +      timeZone,
8 +      hourCycle: 'h23',
9 +      year: 'numeric',
10 +      month: '2-digit',
11 +      day: '2-digit',
12 +      hour: '2-digit',
13 +      minute: '2-digit',
14 +      second: '2-digit',
15 +    })
16 +    formatters.set(timeZone, formatter)
17 +  }
18 +  return formatter
19 +}
20 +
21 +function partsAt(at: Date, timeZone: string): Record<string, number> {
22 +  const parts: Record<string, number> = {}
23 +  for (const part of formatterFor(timeZone).formatToParts(at)) {
24 +    if (part.type !== 'literal') {
25 +      parts[part.type] = Number(part.value)
26 +    }
27 +  }
28 +  return parts
29 +}
30 +
31 +/** Offset of the zone from UTC at the given instant, in milliseconds. */
32 +export function zoneOffsetMs(at: Date, timeZone: string): number {
33 +  const p = partsAt(at, timeZone)
34 +  const wall = Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second)
35 +  return wall - Math.floor(at.getTime() / 1000) * 1000
36 +}
37 +
38 +/** YYYY-MM-DD of the instant on the wall clock of the zone. */
39 +export function localDateKey(at: Date, timeZone: string): string {
40 +  const p = partsAt(at, timeZone)
41 +  return `${p.year}-${String(p.month).padStart(2, '0')}-${String(p.day).padStart(2, '0')}`
42 +}
43 +
44 +/** The instant at which the wall clock of the zone shows 00:00 on the day that contains `at`. */
45 +export function startOfLocalDay(at: Date, timeZone: string): Date {
46 +  const p = partsAt(at, timeZone)
47 +  const wallMidnight = Date.UTC(p.year, p.month - 1, p.day)
48 +  let instant = wallMidnight - zoneOffsetMs(new Date(wallMidnight), timeZone)
49 +  instant = wallMidnight - zoneOffsetMs(new Date(instant), timeZone)
50 +  return new Date(instant)
51 +}


## File: 'src/reports/usage.test.ts'

@@ -0,0 +1,47 @@
__new hunk__
1 +import { describe, expect, it, vi } from 'vitest'
2 +
3 +vi.mock('../db', () => ({ db: { query: vi.fn() } }))
4 +vi.mock('../logger', () => ({ logger: { debug: vi.fn(), info: vi.fn() } }))
5 +
6 +import { dayBuckets } from './usage'
7 +import { localDateKey, startOfLocalDay } from './timezone'
8 +
9 +describe('timezone helpers', () => {
10 +  it('finds local midnight in summer time', () => {
11 +    const start = startOfLocalDay(new Date('2026-07-10T12:00:00Z'), 'Europe/Rome')
12 +    expect(start.toISOString()).toBe('2026-07-09T22:00:00.000Z')
13 +  })
14 +
15 +  it('finds local midnight in winter time', () => {
16 +    const start = startOfLocalDay(new Date('2026-01-10T12:00:00Z'), 'Europe/Rome')
17 +    expect(start.toISOString()).toBe('2026-01-09T23:00:00.000Z')
18 +  })
19 +
20 +  it('finds local midnight on the day the clocks go back', () => {
21 +    const start = startOfLocalDay(new Date('2026-10-25T12:00:00Z'), 'Europe/Rome')
22 +    expect(start.toISOString()).toBe('2026-10-24T22:00:00.000Z')
23 +  })
24 +
25 +  it('formats the date on the wall clock of the zone', () => {
26 +    expect(localDateKey(new Date('2026-01-05T23:30:00Z'), 'Europe/Rome')).toBe('2026-01-06')
27 +    expect(localDateKey(new Date('2026-01-05T22:30:00Z'), 'Europe/Rome')).toBe('2026-01-05')
28 +  })
29 +})
30 +
31 +describe('dayBuckets', () => {
32 +  it('builds one bucket per local day', () => {
33 +    const buckets = dayBuckets(
34 +      new Date('2026-01-05T10:00:00Z'),
35 +      new Date('2026-01-07T23:00:00Z'),
36 +      'Europe/Rome',
37 +    )
38 +    expect(buckets.map((b) => b.day)).toEqual(['2026-01-05', '2026-01-06', '2026-01-07'])
39 +    expect(buckets[0].start.toISOString()).toBe('2026-01-04T23:00:00.000Z')
40 +    expect(buckets[2].end.toISOString()).toBe('2026-01-07T23:00:00.000Z')
41 +  })
42 +
43 +  it('returns nothing for an empty range', () => {
44 +    const at = new Date('2026-01-05T10:00:00Z')
45 +    expect(dayBuckets(at, at, 'Europe/Rome')).toEqual([])
46 +  })
47 +})


## File: 'src/reports/usage.ts'

@@ -1,6 +1,8 @@ 
__new hunk__
1  import { db } from '../db'
2 +import { logger } from '../logger'
3  import { buildUsageQuery } from './queries'
4 +import { localDateKey, startOfLocalDay } from './timezone'
5  
6  export interface UsageRow {
7    occurred_at: Date
8    meter: string

@@ -7,8 +9,57 @@ export interface UsageRow {
__new hunk__
9    units: number
10  }
11  
12 +export interface DayBucket {
13 +  day: string
14 +  start: Date
15 +  end: Date
16 +  units: number
17 +}
18 +
19 +const DEFAULT_TIMEZONE = 'Europe/Rome'
20 +
21 +export async function totalUsage(customerId: string, from: Date, to: Date): Promise<number> {
22    const { text, params } = buildUsageQuery({ customerId, from, to })
23    const result = await db.query(text, params)
24 +  logger.debug({ customerId, rows: result.rows.length }, 'usage rows loaded for total')
25    return result.rows.reduce((sum: number, row: UsageRow) => sum + row.units, 0)
26  }
27 +
28 +async function customerTimezone(customerId: string): Promise<string> {
29 +  const result = await db.query('SELECT timezone FROM customers WHERE id = $1', [customerId])
30 +  return result.rows[0]?.timezone ?? DEFAULT_TIMEZONE
31 +}
32 +
33 +/** One bucket per calendar day of the customer, from the day that contains `from` until `to`. */
34 +export function dayBuckets(from: Date, to: Date, timeZone: string): DayBucket[] {
35 +  const buckets: DayBucket[] = []
36 +  let cursor = startOfLocalDay(from, timeZone)
37 +  while (cursor < to) {
38 +    const start = cursor
39 +    cursor = new Date(cursor.getTime() + 24 * 60 * 60 * 1000)
40 +    buckets.push({ day: localDateKey(start, timeZone), start, end: cursor, units: 0 })
41 +  }
42 +  return buckets
43 +}
44 +
45 +export async function dailyUsage(customerId: string, from: Date, to: Date): Promise<DayBucket[]> {
46 +  const timeZone = await customerTimezone(customerId)
47 +  const buckets = dayBuckets(from, to, timeZone)
48 +  if (buckets.length === 0) {
49 +    return []
50 +  }
51 +  const { text, params } = buildUsageQuery({
52 +    customerId,
53 +    from: buckets[0].start,
54 +    to: buckets[buckets.length - 1].end,
55 +  })
56 +  const result = await db.query(text, params)
57 +  for (const row of result.rows as UsageRow[]) {
58 +    const bucket = buckets.find((b) => row.occurred_at >= b.start && row.occurred_at < b.end)
59 +    if (bucket) {
60 +      bucket.units += row.units
61 +    }
62 +  }
63 +  logger.debug({ customerId, timeZone, buckets: buckets.length, rows: result.rows.length }, 'daily usage built')
64 +  return buckets
65 +}
__old hunk__
   units: number
 }
 
-export async function usageTotal(customerId: string, from: Date, to: Date): Promise<number> {
   const { text, params } = buildUsageQuery({ customerId, from, to })
   const result = await db.query(text, params)
   return result.rows.reduce((sum: number, row: UsageRow) => sum + row.units, 0)
 }


## File: 'src/routes/usage.ts'

@@ -1,11 +1,31 @@ 
__new hunk__
1  import { Router } from 'express'
2 +import { dailyUsage, totalUsage } from '../reports/usage'
3  
4  export const usageRouter = Router()
5  
6 +function parseRange(query: Record<string, unknown>): { from: Date; to: Date } | null {
7 +  const from = new Date(String(query.from))
8 +  const to = new Date(String(query.to))
9 +  if (Number.isNaN(from.getTime()) || Number.isNaN(to.getTime()) || from >= to) {
10 +    return null
11 +  }
12 +  return { from, to }
13 +}
14 +
15  usageRouter.get('/usage/total', async (req, res) => {
16 +  const range = parseRange(req.query)
17 +  if (!range) {
18 +    return res.status(400).json({ error: 'invalid range' })
19 +  }
20 +  const total = await totalUsage(req.user.customerId, range.from, range.to)
21    res.json({ total })
22  })
23 +
24 +usageRouter.get('/usage/daily', async (req, res) => {
25 +  const range = parseRange(req.query)
26 +  if (!range) {
27 +    return res.status(400).json({ error: 'invalid range' })
28 +  }
29 +  const days = await dailyUsage(req.user.customerId, range.from, range.to)
30 +  res.json({ days: days.map((d) => ({ day: d.day, units: d.units })) })
31 +})
__old hunk__
 import { Router } from 'express'
-import { usageTotal } from '../reports/usage'
 
 export const usageRouter = Router()
 
 usageRouter.get('/usage/total', async (req, res) => {
-  const from = new Date(String(req.query.from))
-  const to = new Date(String(req.query.to))
-  const total = await usageTotal(req.user.customerId, from, to)
   res.json({ total })
 })
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (10) ===

--- R01 ---
file: src/reports/usage.ts
lines: not given
header: Query range exceeds requested `to`
content:
dailyUsage builds the query range from buckets[0].start to buckets[last].end

--- R02 ---
file: src/reports/usage.ts
lines: 39
header: DST Drift
content:
`dayBuckets` advances by a fixed 24 hours, but local days with a DST change last 23 or 25 hours. In `Europe/Rome`, a range crossing 2026-10-25 makes the next bucket start at 23:00 local on the 25th, so the key `2026-10-25` appears twice and later days are labelled one day early. After the March change, buckets start at 01:00 local, so usage in the first hour is counted on the previous day. Recompute each boundary as the next local midnight.

--- R03 ---
file: src/reports/usage.ts
lines: 36-41
header: DST-unsafe bucket advance
content:
dayBuckets advances the cursor by a fixed 24 hours instead of to the next local midnight. Across a DST transition the local day is 23 or 25 hours, so after the transition the bucket start/end instants and the day label (localDateKey of a misaligned start) are wrong, and units get attributed to the wrong local day. The added tests only cover winter dates, so this is not caught.

--- R04 ---
file: src/routes/usage.ts
lines: 25-26
header: Unbounded Range
content:
`/usage/daily` accepts any valid `from`/`to` span. A request such as `from=0100-01-01&to=9999-01-01` makes `dayBuckets` synchronously build millions of buckets with several `Intl` formatting calls each, blocking the event loop and consuming large amounts of memory. Each returned row is then matched with a linear `buckets.find`. Limit the span before calling `dailyUsage`.

--- R05 ---
file: src/routes/usage.ts
lines: 9-11
header: Unbounded Range
content:
`parseRange` accepts any span, and `/usage/daily` builds one bucket per day with `Intl` formatting, then runs a linear `buckets.find` for every row. A request such as `from=0001-01-01&to=9999-12-31` creates millions of buckets synchronously, which blocks the event loop and can exhaust memory. Cap the allowed span.

--- R06 ---
file: src/reports/usage.ts
lines: 39
header: DST Bug
content:
`dayBuckets` advances by a fixed 24 hours, but local days last 23 or 25 hours at DST changes. In a range crossing the Europe/Rome autumn change, later buckets start at 23:00 of the previous day, so day labels repeat or lag and usage is counted on the wrong day. After the spring change, boundaries shift to 01:00. Each boundary needs to be recomputed as the next local midnight.

--- R07 ---
file: src/reports/timezone.ts
lines: 48-50
header: Skipped Midnight
content:
In zones where DST starts at midnight, such as `America/Santiago`, 00:00 does not exist on that day. The second offset correction in `startOfLocalDay` then returns 23:00 of the previous day, so the bucket gets the wrong date key and includes an hour of the previous day. This affects only customers in such zones, for ranges whose boundaries are computed on that transition day.

--- R08 ---
file: src/reports/timezone.ts
lines: 49-50
header: Skipped Midnight
content:
In zones where DST starts at midnight, such as `America/Santiago`, local 00:00 does not exist on that day. The two-pass offset calculation then returns 23:00 of the previous day, so `startOfLocalDay` yields the wrong date and the bucket gets the previous day's label. This affects customers whose stored timezone has such a transition.

--- R09 ---
file: src/reports/usage.ts
lines: 37-40
header: DST bucket drift
content:
`dayBuckets` advances the cursor by a fixed 24 hours each iteration. Across a DST transition the local day is 23 or 25 hours, so bucket boundaries will no longer align with true local midnights. This creates a 1-hour gap (spring-forward) or overlap (fall-back) between consecutive buckets. In `dailyUsage`, rows falling in that gap are silently dropped by the `find` predicate (`row.occurred_at >= b.start && row.occurred_at < b.end`), leading to under-reported usage on DST-transition days. The fix is to compute the next bucket start via `startOfLocalDay` on a date one calendar day later, rather than adding 86 400 000 ms.

--- R10 ---
file: src/reports/queries.ts
lines: 17-24
header: Logic Bug
content:
Both `meter` and `meters` filters can be applied simultaneously when both are provided, leading to a query with conflicting WHERE conditions. The code uses two independent `if` statements instead of `if-else if`, so if a caller provides both `filter.meter` and `filter.meters`, both conditions get added to the query, which is likely unintended behavior.

=== END OF REMARKS ===
