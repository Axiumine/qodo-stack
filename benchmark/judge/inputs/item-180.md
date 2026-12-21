# Judge input item-180

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-180.json. Use only this file and the rubric.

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


## File: 'src/orders/params.ts'

@@ -0,0 +1,70 @@
__new hunk__
1 +import { HttpError } from '../http/errors'
2 +
3 +export const ORDER_SORTS = ['placed_at', 'total', 'status'] as const
4 +export const ORDER_STATUSES = ['pending', 'paid', 'shipped', 'cancelled'] as const
5 +export const DEFAULT_PAGE_SIZE = 20
6 +export const MAX_PAGE_SIZE = 100
7 +const MAX_PAGE = 10_000
8 +const MAX_ID = 999_999_999
9 +const DIGITS = /^\d{1,9}$/
10 +const DAY = /^\d{4}-\d{2}-\d{2}$/
11 +
12 +export type OrderSort = (typeof ORDER_SORTS)[number]
13 +export type OrderStatus = (typeof ORDER_STATUSES)[number]
14 +
15 +export interface OrderQuery {
16 +  status?: OrderStatus
17 +  customerId?: number
18 +  placedAfter?: Date
19 +  sort: OrderSort
20 +  descending: boolean
21 +  page: number
22 +  pageSize: number
23 +}
24 +
25 +function oneOf<T extends string>(allowed: readonly T[], raw: unknown, field: string): T {
26 +  if (typeof raw !== 'string' || !(allowed as readonly string[]).includes(raw)) {
27 +    throw new HttpError(400, `${field} must be one of ${allowed.join(', ')}`)
28 +  }
29 +  return raw as T
30 +}
31 +
32 +function positiveInt(raw: unknown, field: string, max: number): number | undefined {
33 +  if (raw === undefined) {
34 +    return undefined
35 +  }
36 +  if (typeof raw !== 'string' || !DIGITS.test(raw)) {
37 +    throw new HttpError(400, `${field} must be a positive integer`)
38 +  }
39 +  const value = Number(raw)
40 +  if (value < 1 || value > max) {
41 +    throw new HttpError(400, `${field} must be between 1 and ${max}`)
42 +  }
43 +  return value
44 +}
45 +
46 +function day(raw: unknown, field: string): Date | undefined {
47 +  if (raw === undefined) {
48 +    return undefined
49 +  }
50 +  if (typeof raw !== 'string' || !DAY.test(raw)) {
51 +    throw new HttpError(400, `${field} must be a date written as YYYY-MM-DD`)
52 +  }
53 +  const date = new Date(`${raw}T00:00:00Z`)
54 +  if (Number.isNaN(date.getTime()) || date.toISOString().slice(0, 10) !== raw) {
55 +    throw new HttpError(400, `${field} is not a calendar date`)
56 +  }
57 +  return date
58 +}
59 +
60 +export function parseOrderQuery(raw: Record<string, unknown>): OrderQuery {
61 +  return {
62 +    status: raw.status === undefined ? undefined : oneOf(ORDER_STATUSES, raw.status, 'status'),
63 +    customerId: positiveInt(raw.customerId, 'customerId', MAX_ID),
64 +    placedAfter: day(raw.placedAfter, 'placedAfter'),
65 +    sort: raw.sort === undefined ? 'placed_at' : oneOf(ORDER_SORTS, raw.sort, 'sort'),
66 +    descending: (raw.order === undefined ? 'desc' : oneOf(['asc', 'desc'] as const, raw.order, 'order')) === 'desc',
67 +    page: positiveInt(raw.page, 'page', MAX_PAGE) ?? 1,
68 +    pageSize: positiveInt(raw.pageSize, 'pageSize', MAX_PAGE_SIZE) ?? DEFAULT_PAGE_SIZE,
69 +  }
70 +}


## File: 'src/orders/repository.test.ts'

@@ -0,0 +1,74 @@
__new hunk__
1 +import { beforeEach, describe, expect, it, vi } from 'vitest'
2 +
3 +vi.mock('../db', () => ({ db: { query: vi.fn() } }))
4 +
5 +import { db } from '../db'
6 +import { parseOrderQuery } from './params'
7 +import { listOrders } from './repository'
8 +
9 +const query = vi.mocked(db.query)
10 +
11 +function firstCall(): { text: string; params: unknown[] } {
12 +  const [text, params] = query.mock.calls[0] as [string, unknown[]]
13 +  return { text, params }
14 +}
15 +
16 +beforeEach(() => {
17 +  query.mockReset()
18 +  query.mockResolvedValueOnce([]).mockResolvedValueOnce([{ count: '0' }])
19 +})
20 +
21 +describe('parseOrderQuery', () => {
22 +  it('applies the defaults', () => {
23 +    expect(parseOrderQuery({})).toEqual({
24 +      status: undefined,
25 +      customerId: undefined,
26 +      placedAfter: undefined,
27 +      sort: 'placed_at',
28 +      descending: true,
29 +      page: 1,
30 +      pageSize: 20,
31 +    })
32 +  })
33 +
34 +  it('rejects values outside the lists', () => {
35 +    expect(() => parseOrderQuery({ sort: 'o.id; DROP TABLE orders' })).toThrow(/sort must be one of/)
36 +    expect(() => parseOrderQuery({ order: 'sideways' })).toThrow(/order must be one of/)
37 +    expect(() => parseOrderQuery({ status: 'lost' })).toThrow(/status must be one of/)
38 +  })
39 +
40 +  it('accepts only plain positive integers', () => {
41 +    expect(() => parseOrderQuery({ pageSize: '0' })).toThrow(/between 1 and 100/)
42 +    expect(() => parseOrderQuery({ page: '1e3' })).toThrow(/positive integer/)
43 +    expect(() => parseOrderQuery({ customerId: '-4' })).toThrow(/positive integer/)
44 +    expect(parseOrderQuery({ customerId: '0042' }).customerId).toBe(42)
45 +  })
46 +
47 +  it('reads placedAfter as midnight UTC and refuses impossible dates', () => {
48 +    expect(parseOrderQuery({ placedAfter: '2026-03-01' }).placedAfter?.toISOString()).toBe('2026-03-01T00:00:00.000Z')
49 +    expect(() => parseOrderQuery({ placedAfter: '2026-02-31' })).toThrow(/not a calendar date/)
50 +  })
51 +})
52 +
53 +describe('listOrders', () => {
54 +  it('filters by tenant and numbers the placeholders in order', async () => {
55 +    await listOrders('t1', parseOrderQuery({ status: 'paid', customerId: '7' }))
56 +    const { text, params } = firstCall()
57 +    expect(text).toContain('o.tenant_id = $1 AND o.status = $2 AND o.customer_id = $3')
58 +    expect(text).toContain('LIMIT $4 OFFSET $5')
59 +    expect(params.slice(0, 4)).toEqual(['t1', 'paid', 7, 20])
60 +  })
61 +
62 +  it('sorts by the mapped column with the id as tie breaker', async () => {
63 +    await listOrders('t1', parseOrderQuery({ sort: 'total', order: 'asc' }))
64 +    expect(firstCall().text).toContain('ORDER BY o.total_cents ASC, o.id ASC')
65 +  })
66 +
67 +  it('counts with the same filter and returns the page information', async () => {
68 +    query.mockReset()
69 +    query.mockResolvedValueOnce([]).mockResolvedValueOnce([{ count: '57' }])
70 +    const page = await listOrders('t1', parseOrderQuery({ status: 'shipped', pageSize: '10' }))
71 +    expect(page).toEqual({ rows: [], total: 57, page: 1, pageSize: 10 })
72 +    expect(query.mock.calls[1]).toEqual(['SELECT count(*) AS count FROM orders o WHERE o.tenant_id = $1 AND o.status = $2', ['t1', 'shipped']])
73 +  })
74 +})


## File: 'src/orders/repository.ts'

@@ -1,5 +1,6 @@ 
__new hunk__
1  import { db } from '../db'
2 +import { MAX_PAGE_SIZE, type OrderQuery, type OrderSort } from './params'
3  
4  export interface OrderRow {
5    id: string
6    customer_id: string

@@ -21,6 +22,52 @@ 
__new hunk__
22  export async function listRecentOrders(tenantId: string): Promise<OrderRow[]> {
23    return db.query<OrderRow>(
24      `SELECT ${COLUMNS} FROM orders o WHERE o.tenant_id = $1 ORDER BY o.placed_at DESC, o.id DESC LIMIT 50`,
25      [tenantId],
26    )
27  }
28 +
29 +const SORT_SQL: Record<OrderSort, string> = {
30 +  placed_at: 'o.placed_at',
31 +  total: 'o.total_cents',
32 +  status: 'o.status',
33 +}
34 +
35 +export interface OrderPage {
36 +  rows: OrderRow[]
37 +  total: number
38 +  page: number
39 +  pageSize: number
40 +}
41 +
42 +export async function listOrders(tenantId: string, query: OrderQuery): Promise<OrderPage> {
43 +  const params: unknown[] = [tenantId]
44 +  const where = ['o.tenant_id = $1']
45 +  if (query.status !== undefined) {
46 +    params.push(query.status)
47 +    where.push(`o.status = $${params.length}`)
48 +  }
49 +  if (query.customerId !== undefined) {
50 +    params.push(query.customerId)
51 +    where.push(`o.customer_id = $${params.length}`)
52 +  }
53 +  if (query.placedAfter !== undefined) {
54 +    params.push(query.placedAfter.toISOString())
55 +    where.push(`o.placed_at >= $${params.length}`)
56 +  }
57 +
58 +  const filter = where.join(' AND ')
59 +  const direction = query.descending ? 'DESC' : 'ASC'
60 +  const limit = Math.min(query.pageSize, MAX_PAGE_SIZE)
61 +  const offset = query.page * limit
62 +
63 +  const rows = await db.query<OrderRow>(
64 +    `SELECT ${COLUMNS}
65 +       FROM orders o
66 +      WHERE ${filter}
67 +      ORDER BY ${SORT_SQL[query.sort]} ${direction}, o.id ${direction}
68 +      LIMIT $${params.length + 1} OFFSET $${params.length + 2}`,
69 +    [...params, limit, offset],
70 +  )
71 +  const [{ count }] = await db.query<{ count: string }>(`SELECT count(*) AS count FROM orders o WHERE ${filter}`, params)
72 +  return { rows, total: Number(count), page: query.page, pageSize: limit }
73 +}


## File: 'src/orders/routes.ts'

@@ -1,14 +1,33 @@ 
__new hunk__
1  import { Router, type ErrorRequestHandler } from 'express'
2  import { requireTenant } from '../auth/tenant'
3  import { HttpError } from '../http/errors'
4 +import { parseOrderQuery } from './params'
5 +import { getOrder, listOrders } from './repository'
6 +
7 +const ORDER_ID = /^\d{1,18}$/
8  
9  export const orderRoutes = Router()
10  
11  orderRoutes.get('/orders', requireTenant, async (req, res, next) => {
12    try {
13 +    const query = parseOrderQuery(req.query)
14 +    res.json(await listOrders(req.tenant.id, query))
15 +  } catch (error) {
16 +    next(error)
17 +  }
18 +})
19 +
20 +orderRoutes.get('/orders/:id', requireTenant, async (req, res, next) => {
21 +  try {
22 +    if (!ORDER_ID.test(req.params.id)) {
23 +      throw new HttpError(404, 'order not found')
24 +    }
25 +    const order = await getOrder(req.tenant.id, req.params.id)
26 +    if (order == null) {
27 +      throw new HttpError(404, 'order not found')
28 +    }
29 +    res.json(order)
30    } catch (error) {
31      next(error)
32    }
33  })
__old hunk__
 import { Router, type ErrorRequestHandler } from 'express'
 import { requireTenant } from '../auth/tenant'
 import { HttpError } from '../http/errors'
-import { listRecentOrders } from './repository'
 
 export const orderRoutes = Router()
 
 orderRoutes.get('/orders', requireTenant, async (req, res, next) => {
   try {
-    res.json({ rows: await listRecentOrders(req.tenant.id) })
   } catch (error) {
     next(error)
   }
 })


## File: 'docs/api/orders.md'

@@ -0,0 +1,24 @@
__new hunk__
1 +# Orders API
2 +
3 +## GET /orders
4 +
5 +Lists the orders of the caller's tenant, newest first by default.
6 +
7 +| Parameter | Values | Default |
8 +|---|---|---|
9 +| `status` | `pending`, `paid`, `shipped`, `cancelled` | all |
10 +| `customerId` | positive integer | all customers |
11 +| `placedAfter` | `YYYY-MM-DD`, from 00:00 UTC of that day | none |
12 +| `sort` | `placed_at`, `total`, `status` | `placed_at` |
13 +| `order` | `asc`, `desc` | `desc` |
14 +| `page` | 1 to 10000, the first page is 1 | 1 |
15 +| `pageSize` | 1 to 100 | 20 |
16 +
17 +Any other value answers `400` with the name of the parameter. Orders with the same sort value are ordered by id,
18 +so going through the pages neither repeats nor skips an order while nothing changes.
19 +
20 +The response is `{ rows, total, page, pageSize }`; `total` counts every order that matches the filters.
21 +
22 +## GET /orders/:id
23 +
24 +Returns one order of the caller's tenant, or `404`.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: src/orders/repository.ts
lines: 61
header: Off-by-one offset
content:
The offset is computed as `query.page * limit`, which skips the first page entirely. For page 1 with pageSize 20, the offset is 20 instead of 0, so the first 20 matching orders are never returned. The standard formula is `(page - 1) * limit`. The existing test only asserts `params.slice(0, 4)` (tenant, status, customerId, limit) and never checks the offset value, so this goes unnoticed.

--- R02 ---
file: src/orders/repository.ts
lines: 61
header: Off-by-One Bug
content:
`page` is 1-based (`parseOrderQuery` defaults it to 1 and the docs state "the first page is 1"), but the offset is computed as `page * limit`. A default `GET /orders` therefore sends `OFFSET 20` and returns rows 21-40 instead of the first 20 rows, and every subsequent page is shifted by one full page, so the first page of results is never reachable. The new test only asserts `params.slice(0, 4)` and the literal `LIMIT $4 OFFSET $5` placeholder text, so it does not check the offset value and does not catch this.

--- R03 ---
file: src/orders/repository.ts
lines: 61
header: Off-by-one Offset
content:
`page` is 1-based (it defaults to 1, `positiveInt` rejects 0, and the API docs say the first page is 1), but the offset is computed as `page * limit`. Every request skips one full page. `GET /orders` with no parameters runs with `OFFSET 20` and never returns the 20 newest orders. The last page is also unreachable: with `total=57` and `pageSize=20`, page 3 gets `OFFSET 60` and returns an empty list. The tests assert only `params.slice(0, 4)`, so they do not check the offset value and miss this.

--- R04 ---
file: src/orders/repository.ts
lines: 61
header: Off-by-one offset
content:
Pages are 1-based (the first page is 1), so the offset for page 1 should be 0. `query.page * limit` makes page 1 skip the first `pageSize` rows, and every subsequent page is off by one page. For example, with `pageSize=20`, page 1 returns rows 21-40 instead of 1-20.

--- R05 ---
file: src/orders/repository.ts
lines: 61
header: Off-by-one pagination
content:
`page` is 1-based (default 1, documented as "the first page is 1", minimum enforced as 1), but the offset is computed as `page * limit`. Page 1 therefore skips the first `limit` orders, and every request returns the wrong slice. With the default `page=1&pageSize=20`, the newest 20 orders are never returned. The tests do not catch this because they only check the first four params and never the offset.

=== END OF REMARKS ===
