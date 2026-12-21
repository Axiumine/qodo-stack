# Judge input item-078

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-078.json. Use only this file and the rubric.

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


## File: 'src/orders/filters.ts'

@@ -0,0 +1,37 @@
__new hunk__
1 +export const ORDER_STATUSES = ['pending', 'paid', 'shipped', 'cancelled', 'refunded'] as const
2 +export type OrderStatus = (typeof ORDER_STATUSES)[number]
3 +
4 +export interface OrderFilters {
5 +  statuses: OrderStatus[]
6 +  from?: Date
7 +  to?: Date
8 +}
9 +
10 +export class FilterError extends Error {}
11 +
12 +function parseDate(raw: unknown, name: string): Date | undefined {
13 +  if (raw === undefined || raw === '') {
14 +    return undefined
15 +  }
16 +  const date = new Date(String(raw))
17 +  if (Number.isNaN(date.getTime())) {
18 +    throw new FilterError(`${name} is not a valid date`)
19 +  }
20 +  return date
21 +}
22 +
23 +export function parseFilters(query: Record<string, unknown>): OrderFilters {
24 +  const statuses = String(query.status ?? '')
25 +    .split(',')
26 +    .map((value) => value.trim())
27 +    .filter((value) => value !== '')
28 +  const unknown = statuses.filter((value) => !(ORDER_STATUSES as readonly string[]).includes(value))
29 +  if (unknown.length > 0) {
30 +    throw new FilterError(`unknown status: ${unknown.join(', ')}`)
31 +  }
32 +  return {
33 +    statuses: statuses as OrderStatus[],
34 +    from: parseDate(query.from, 'from'),
35 +    to: parseDate(query.to, 'to'),
36 +  }
37 +}


## File: 'src/orders/repository.ts'

@@ -1,29 +1,44 @@ 
__new hunk__
1  import { db } from '../db'
2 +import { OrderFilters } from './filters'
3 +import { orderByClause, OrderSort } from './sort'
4  import { Order, Page } from './types'
5  
6 +function buildWhere(orgId: string, filters: OrderFilters) {
7 +  const params: unknown[] = [orgId]
8 +  const clauses = ['o.org_id = $1']
9 +  if (filters.statuses.length > 0) {
10 +    params.push(filters.statuses)
11 +    clauses.push(`o.status = ANY($${params.length})`)
12 +  }
13 +  if (filters.from) {
14 +    params.push(filters.from)
15 +    clauses.push(`o.created_at >= $${params.length}`)
16 +  }
17 +  if (filters.to) {
18 +    params.push(filters.to)
19 +    clauses.push(`o.created_at < $${params.length}`)
20 +  }
21 +  return { where: clauses.join(' AND '), params }
22 +}
23 +
24  export async function listOrders(
25    orgId: string,
26 +  filters: OrderFilters,
27 +  sort: OrderSort,
28    limit: number,
29    offset: number,
30  ): Promise<Page<Order>> {
31 +  const { where, params } = buildWhere(orgId, filters)
32    const { rows } = await db.query(
33      `SELECT o.id, o.org_id AS "orgId", o.status, o.total_cents AS "totalCents", c.name AS "customerName",
34              o.created_at AS "createdAt"
35         FROM orders o
36         JOIN customers c ON c.id = o.customer_id
37 +      WHERE ${where}
38 +      ORDER BY ${orderByClause(sort)}
39 +      LIMIT $${params.length + 1} OFFSET $${params.length + 2}`,
40 +    [...params, limit, offset],
41    )
42 +  const { rows: totals } = await db.query(`SELECT count(*)::int AS n FROM orders o WHERE ${where}`, params)
43    return { items: rows, total: totals[0].n }
44  }
__old hunk__
 import { db } from '../db'
 import { Order, Page } from './types'
 
 export async function listOrders(
   orgId: string,
-  status: string | undefined,
-  sort: string | undefined,
-  dir: string | undefined,
   limit: number,
   offset: number,
 ): Promise<Page<Order>> {
-  const column = sort === 'total' ? 'o.total_cents' : 'o.created_at'
-  const direction = dir === 'asc' ? 'ASC' : 'DESC'
   const { rows } = await db.query(
     `SELECT o.id, o.org_id AS "orgId", o.status, o.total_cents AS "totalCents", c.name AS "customerName",
             o.created_at AS "createdAt"
        FROM orders o
        JOIN customers c ON c.id = o.customer_id
-      WHERE o.org_id = $1 AND ($2::text IS NULL OR o.status = $2)
-      ORDER BY ${column} ${direction}
-      LIMIT $3 OFFSET $4`,
-    [orgId, status ?? null, limit, offset],
-  )
-  const { rows: totals } = await db.query(
-    'SELECT count(*)::int AS n FROM orders o WHERE o.org_id = $1 AND ($2::text IS NULL OR o.status = $2)',
-    [orgId, status ?? null],
   )
   return { items: rows, total: totals[0].n }
 }


## File: 'src/orders/routes.ts'

@@ -1,14 +1,22 @@ 
__new hunk__
1  import { Router } from 'express'
2  import { requireAuth } from '../auth/middleware'
3 +import { FilterError, parseFilters } from './filters'
4  import { listOrders } from './repository'
5 +import { parseSort } from './sort'
6  
7  export const orders = Router()
8  
9  orders.get('/orders', requireAuth, async (req, res) => {
10 +  try {
11 +    const filters = parseFilters(req.query)
12 +    const sort = parseSort(req.query.sort)
13 +    const limit = Math.min(Math.max(Number(req.query.limit) || 20, 1), 100)
14 +    const offset = Math.max(Number(req.query.offset) || 0, 0)
15 +    res.json(await listOrders(req.user.orgId, filters, sort, limit, offset))
16 +  } catch (error) {
17 +    if (error instanceof FilterError) {
18 +      return res.status(400).json({ error: error.message })
19 +    }
20 +    throw error
21 +  }
22  })
__old hunk__
 import { Router } from 'express'
 import { requireAuth } from '../auth/middleware'
 import { listOrders } from './repository'
 
 export const orders = Router()
 
 orders.get('/orders', requireAuth, async (req, res) => {
-  const status = typeof req.query.status === 'string' ? req.query.status : undefined
-  const sort = typeof req.query.sort === 'string' ? req.query.sort : undefined
-  const dir = typeof req.query.dir === 'string' ? req.query.dir : undefined
-  const limit = Math.min(Number(req.query.limit) || 20, 100)
-  const offset = Math.max(Number(req.query.offset) || 0, 0)
-  res.json(await listOrders(req.user.orgId, status, sort, dir, limit, offset))
 })


## File: 'src/orders/sort.ts'

@@ -0,0 +1,39 @@
__new hunk__
1 +/** Columns clients may sort orders by. The values are SQL fragments and must never come from user input. */
2 +export const SORTABLE = {
3 +  created: 'o.created_at',
4 +  total: 'o.total_cents',
5 +  status: 'o.status',
6 +  customer: 'c.name',
7 +} as const
8 +
9 +export type SortKey = keyof typeof SORTABLE
10 +export type SortDirection = 'ASC' | 'DESC'
11 +
12 +export interface OrderSort {
13 +  key: SortKey
14 +  direction: SortDirection
15 +}
16 +
17 +export const DEFAULT_SORT: OrderSort = { key: 'created', direction: 'DESC' }
18 +
19 +function isSortKey(value: string): value is SortKey {
20 +  return Object.prototype.hasOwnProperty.call(SORTABLE, value)
21 +}
22 +
23 +/** Parses `?sort=total` (ascending) or `?sort=-total` (descending); anything unknown falls back to the default. */
24 +export function parseSort(raw: unknown): OrderSort {
25 +  if (typeof raw !== 'string' || raw === '') {
26 +    return DEFAULT_SORT
27 +  }
28 +  const descending = raw.startsWith('-')
29 +  const name = descending ? raw.slice(1) : raw
30 +  if (!isSortKey(name)) {
31 +    return DEFAULT_SORT
32 +  }
33 +  return { key: name, direction: descending ? 'DESC' : 'ASC' }
34 +}
35 +
36 +/** The id is a tie-break so that offset pages stay stable between requests. */
37 +export function orderByClause(sort: OrderSort): string {
38 +  return `${SORTABLE[sort.key]} ${sort.direction}, o.id ${sort.direction}`
39 +}


## File: 'test/orders/sort.test.ts'

@@ -0,0 +1,45 @@
__new hunk__
1 +import { describe, expect, it } from 'vitest'
2 +import { FilterError, parseFilters } from '../../src/orders/filters'
3 +import { DEFAULT_SORT, orderByClause, parseSort } from '../../src/orders/sort'
4 +
5 +describe('parseSort', () => {
6 +  it('sorts ascending by a known key', () => {
7 +    expect(parseSort('total')).toEqual({ key: 'total', direction: 'ASC' })
8 +  })
9 +
10 +  it('sorts descending with a leading minus', () => {
11 +    expect(parseSort('-customer')).toEqual({ key: 'customer', direction: 'DESC' })
12 +  })
13 +
14 +  it('falls back to the default for anything it does not know', () => {
15 +    expect(parseSort(undefined)).toBe(DEFAULT_SORT)
16 +    expect(parseSort('')).toBe(DEFAULT_SORT)
17 +    expect(parseSort('password_hash')).toBe(DEFAULT_SORT)
18 +    expect(parseSort('total; DROP TABLE orders')).toBe(DEFAULT_SORT)
19 +    expect(parseSort('__proto__')).toBe(DEFAULT_SORT)
20 +    expect(parseSort('constructor')).toBe(DEFAULT_SORT)
21 +    expect(parseSort(['total'])).toBe(DEFAULT_SORT)
22 +  })
23 +})
24 +
25 +describe('orderByClause', () => {
26 +  it('uses the mapped column and a tie-break on the id', () => {
27 +    expect(orderByClause({ key: 'total', direction: 'DESC' })).toBe('o.total_cents DESC, o.id DESC')
28 +    expect(orderByClause(DEFAULT_SORT)).toBe('o.created_at DESC, o.id DESC')
29 +  })
30 +})
31 +
32 +describe('parseFilters', () => {
33 +  it('splits a comma separated status list', () => {
34 +    expect(parseFilters({ status: 'paid, shipped' }).statuses).toEqual(['paid', 'shipped'])
35 +  })
36 +
37 +  it('rejects unknown statuses and bad dates', () => {
38 +    expect(() => parseFilters({ status: 'paid,lost' })).toThrow(FilterError)
39 +    expect(() => parseFilters({ from: 'last tuesday' })).toThrow(/from is not a valid date/)
40 +  })
41 +
42 +  it('returns no filter for an empty query', () => {
43 +    expect(parseFilters({})).toEqual({ statuses: [], from: undefined, to: undefined })
44 +  })
45 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (6) ===

--- R01 ---
file: src/orders/routes.ts
lines: 12
header: Breaking Change
content:
The `dir` parameter is no longer read, and a bare `sort` key now means ascending. For any existing client of the old contract, `?sort=total` and `?sort=total&dir=desc` silently flip from descending to ascending, and `?dir=asc` alone now returns newest first. Unless all callers are updated together with this change, keep honoring `dir` during a transition or reject it explicitly.

--- R02 ---
file: src/orders/filters.ts
lines: 23-24
header: Input Handling
content:
`status`, `from` and `to` are passed to `String()` without a type check. If the app uses Express's extended query parser (the Express 4 default), a request such as `?status[toString]=x` produces an object that makes `String()` throw a `TypeError`. This is not a `FilterError`, so the route rethrows it from an async handler instead of returning 400. On Express 4 without an async error wrapper, that is an unhandled rejection: the request hangs and, with Node's default settings, the process exits. The old route avoided this for `status` with a `typeof` check.

--- R03 ---
file: src/orders/repository.ts
lines: 6-22
header: SQL Parameter Type Issue
content:
The buildWhere function pushes an array (filters.statuses) directly as a parameter for use with ANY() in PostgreSQL. While the pg driver can handle array parameters, the params array is typed as unknown[], which loses type safety. More critically, the query construction relies on the database driver properly serializing the array parameter. If the driver doesn't handle this correctly, the query will fail or return incorrect results.

--- R04 ---
file: src/orders/filters.ts
lines: 12-21
header: Null Handling in parseDate
content:
The parseDate function only checks for undefined and empty string, but does not handle null values. If a query parameter is explicitly set to null, the function will attempt to create a Date from the string "null", resulting in an invalid date that throws a FilterError. This could cause unexpected validation failures for legitimate requests.

--- R05 ---
file: src/orders/filters.ts
lines: 23-24
header: Unsafe Coercion
content:
`String()` is applied to unchecked query values here and in `parseDate`. With Express's extended query parser (the Express 4 default), `?status[toString]=x` or `?from[toString]=x` makes it throw a `TypeError` rather than a `FilterError`, so the route rethrows it instead of returning 400. On Express 4 without an async error wrapper, this is an unhandled rejection that leaves the request hanging and, by default on Node 15+, terminates the process. The old route ignored non-string `status` values. The fix below also rejects repeated parameters with a 400.

--- R06 ---
file: src/orders/routes.ts
lines: 20
header: Unhandled Rejection
content:
The new catch block re-throws every non-`FilterError` with `throw error` inside an async handler. Express 4 does not await async handlers, so a failure from `listOrders` (e.g. a connection or query error) becomes an unhandled promise rejection rather than reaching error-handling middleware, which terminates the process on Node 15+. Add a `next` parameter to the handler and forward the error with `next(error)` so it is routed to the error middleware.

=== END OF REMARKS ===
