# Judge input item-461

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-461.json. Use only this file and the rubric.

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


## File: 'src/invoices/params.ts'

@@ -0,0 +1,54 @@
__new hunk__
1 +import { HttpError } from '../http/errors'
2 +
3 +export const SORT_FIELDS = ['issued_at', 'due_at', 'total', 'number'] as const
4 +export const INVOICE_STATUSES = ['draft', 'open', 'paid', 'void'] as const
5 +export const DEFAULT_PAGE_SIZE = 25
6 +export const MAX_PAGE_SIZE = 100
7 +const MAX_PAGE = 10_000
8 +const MAX_TOTAL_CENTS = 1_000_000_000
9 +
10 +export type SortField = (typeof SORT_FIELDS)[number]
11 +export type InvoiceStatus = (typeof INVOICE_STATUSES)[number]
12 +export type SortDirection = 'asc' | 'desc'
13 +
14 +export interface InvoiceQuery {
15 +  statuses: InvoiceStatus[]
16 +  minTotalCents?: number
17 +  sort: SortField
18 +  direction: SortDirection
19 +  page: number
20 +  pageSize: number
21 +}
22 +
23 +function oneOf<T extends string>(allowed: readonly T[], value: unknown, field: string): T {
24 +  if (typeof value !== 'string' || !(allowed as readonly string[]).includes(value)) {
25 +    throw new HttpError(400, `${field} must be one of ${allowed.join(', ')}`)
26 +  }
27 +  return value as T
28 +}
29 +
30 +function intParam(value: unknown, field: string, bounds: { min: number; max: number }): number | undefined {
31 +  if (value === undefined || String(value).trim() === '') {
32 +    return undefined
33 +  }
34 +  const parsed = Number(value)
35 +  if (!Number.isInteger(parsed) || parsed < bounds.min || parsed > bounds.max) {
36 +    throw new HttpError(400, `${field} must be an integer between ${bounds.min} and ${bounds.max}`)
37 +  }
38 +  return parsed
39 +}
40 +
41 +export function parseInvoiceQuery(raw: Record<string, unknown>): InvoiceQuery {
42 +  const statuses = String(raw.status ?? '')
43 +    .split(',')
44 +    .filter((part) => part !== '')
45 +    .map((part) => oneOf(INVOICE_STATUSES, part, 'status'))
46 +  return {
47 +    statuses,
48 +    minTotalCents: intParam(raw.minTotal, 'minTotal', { min: 0, max: MAX_TOTAL_CENTS }),
49 +    sort: raw.sort === undefined ? 'issued_at' : oneOf(SORT_FIELDS, raw.sort, 'sort'),
50 +    direction: raw.direction === undefined ? 'desc' : oneOf(['asc', 'desc'] as const, raw.direction, 'direction'),
51 +    page: intParam(raw.page, 'page', { min: 1, max: MAX_PAGE }) || 1,
52 +    pageSize: intParam(raw.pageSize ?? raw.limit, 'pageSize', { min: 1, max: MAX_PAGE_SIZE }) || DEFAULT_PAGE_SIZE,
53 +  }
54 +}


## File: 'src/invoices/routes.ts'

@@ -1,21 +1,18 @@ 
__new hunk__
1  import { Router } from 'express'
2  import { requireTenant } from '../auth/tenant'
3  import { logger } from '../logger'
4 +import { parseInvoiceQuery } from './params'
5 +import { searchInvoices } from './search'
6  
7  export const invoiceRoutes = Router()
8  
9  invoiceRoutes.get('/invoices', requireTenant, async (req, res, next) => {
10    try {
11 +    const query = parseInvoiceQuery(req.query)
12 +    const page = await searchInvoices(req.tenant.id, query)
13 +    logger.debug({ tenantId: req.tenant.id, total: page.total, page: page.page }, 'invoice search')
14 +    res.json(page)
15    } catch (error) {
16      next(error)
17    }
18  })
__old hunk__
 import { Router } from 'express'
 import { requireTenant } from '../auth/tenant'
-import { HttpError } from '../http/errors'
 import { logger } from '../logger'
-import { listInvoices } from './search'
 
 export const invoiceRoutes = Router()
 
 invoiceRoutes.get('/invoices', requireTenant, async (req, res, next) => {
   try {
-    const limit = req.query.limit === undefined ? 25 : Number(req.query.limit)
-    if (!Number.isInteger(limit) || limit < 1 || limit > 100) {
-      throw new HttpError(400, 'limit must be an integer between 1 and 100')
-    }
-    const rows = await listInvoices(req.tenant.id, limit)
-    logger.debug({ tenantId: req.tenant.id, rows: rows.length }, 'invoice list')
-    res.json({ rows })
   } catch (error) {
     next(error)
   }
 })


## File: 'src/invoices/search.test.ts'

@@ -0,0 +1,79 @@
__new hunk__
1 +import { beforeEach, describe, expect, it, vi } from 'vitest'
2 +
3 +vi.mock('../db', () => ({ db: { query: vi.fn() } }))
4 +
5 +import { db } from '../db'
6 +import { parseInvoiceQuery } from './params'
7 +import { searchInvoices } from './search'
8 +
9 +const query = vi.mocked(db.query)
10 +
11 +function call(index: number): { text: string; params: unknown[] } {
12 +  const [text, params] = query.mock.calls[index] as [string, unknown[]]
13 +  return { text, params }
14 +}
15 +
16 +beforeEach(() => {
17 +  query.mockReset()
18 +  query.mockResolvedValueOnce([]).mockResolvedValueOnce([{ count: '0' }])
19 +})
20 +
21 +describe('parseInvoiceQuery', () => {
22 +  it('applies the defaults', () => {
23 +    expect(parseInvoiceQuery({})).toEqual({
24 +      statuses: [],
25 +      sort: 'issued_at',
26 +      direction: 'desc',
27 +      page: 1,
28 +      pageSize: 25,
29 +    })
30 +  })
31 +
32 +  it('rejects a sort field that is not in the list', () => {
33 +    expect(() => parseInvoiceQuery({ sort: 'total_cents; DROP TABLE invoices' })).toThrow(/sort must be one of/)
34 +  })
35 +
36 +  it('rejects a page size of zero and one that is too large', () => {
37 +    expect(() => parseInvoiceQuery({ pageSize: '0' })).toThrow(/pageSize must be an integer/)
38 +    expect(() => parseInvoiceQuery({ pageSize: '101' })).toThrow(/pageSize must be an integer/)
39 +  })
40 +
41 +  it('accepts a minimum total of zero', () => {
42 +    expect(parseInvoiceQuery({ minTotal: '0' }).minTotalCents).toBe(0)
43 +  })
44 +})
45 +
46 +describe('searchInvoices', () => {
47 +  it('filters by tenant only when nothing else is asked', async () => {
48 +    await searchInvoices('t1', parseInvoiceQuery({}))
49 +    const { text, params } = call(0)
50 +    expect(params).toEqual(['t1'])
51 +    expect(text).toContain('WHERE i.tenant_id = $1')
52 +    expect(text).toContain('ORDER BY i.issued_at DESC, i.id ASC')
53 +    expect(text).toContain('LIMIT 25 OFFSET 0')
54 +  })
55 +
56 +  it('numbers the placeholders after the tenant', async () => {
57 +    await searchInvoices('t1', parseInvoiceQuery({ status: 'open,paid', minTotal: '0' }))
58 +    const { text, params } = call(0)
59 +    expect(text).toContain('i.status IN ($2, $3)')
60 +    expect(text).toContain('i.total_cents >= $4')
61 +    expect(params).toEqual(['t1', 'open', 'paid', 0])
62 +  })
63 +
64 +  it('sorts and pages', async () => {
65 +    await searchInvoices('t1', parseInvoiceQuery({ sort: 'total', direction: 'asc', page: '3', pageSize: '10' }))
66 +    const { text } = call(0)
67 +    expect(text).toContain('ORDER BY i.total_cents ASC, i.id ASC')
68 +    expect(text).toContain('LIMIT 10 OFFSET 20')
69 +  })
70 +
71 +  it('counts with the same filters and parameters', async () => {
72 +    query.mockReset()
73 +    query.mockResolvedValueOnce([{ id: 'a' }]).mockResolvedValueOnce([{ count: '41' }])
74 +    const page = await searchInvoices('t1', parseInvoiceQuery({ status: 'void' }))
75 +    expect(page.total).toBe(41)
76 +    expect(call(1).params).toEqual(call(0).params)
77 +    expect(call(1).text).toContain('i.status IN ($2)')
78 +  })
79 +})


## File: 'src/invoices/search.ts'

@@ -1,5 +1,7 @@ 
__new hunk__
1  import { db } from '../db'
2 +import { MAX_PAGE_SIZE } from './params'
3 +import type { InvoiceQuery, SortField } from './params'
4  
5  export interface InvoiceRow {
6    id: string
7    number: string

@@ -12,10 +14,65 @@ 
__new hunk__
14  export async function listInvoices(tenantId: string, limit = 25): Promise<InvoiceRow[]> {
15    return db.query<InvoiceRow>(
16      `SELECT i.id, i.number, i.status, i.total_cents, i.issued_at, i.due_at
17         FROM invoices i
18        WHERE i.tenant_id = $1
19        ORDER BY i.issued_at DESC, i.id ASC
20        LIMIT $2`,
21      [tenantId, limit],
22    )
23  }
24 +
25 +const SORT_COLUMNS: Record<SortField, string> = {
26 +  issued_at: 'i.issued_at',
27 +  due_at: 'i.due_at',
28 +  total: 'i.total_cents',
29 +  number: 'i.number',
30 +}
31 +
32 +export interface InvoicePage {
33 +  rows: InvoiceRow[]
34 +  total: number
35 +  page: number
36 +  pageSize: number
37 +}
38 +
39 +function pageWindow(page: number, pageSize: number): { limit: number; offset: number } {
40 +  if (!Number.isInteger(page) || !Number.isInteger(pageSize) || page < 1 || pageSize < 1) {
41 +    throw new RangeError('page and pageSize must be positive integers')
42 +  }
43 +  const limit = Math.min(pageSize, MAX_PAGE_SIZE)
44 +  return { limit, offset: (page - 1) * limit }
45 +}
46 +
47 +export async function searchInvoices(tenantId: string, query: InvoiceQuery): Promise<InvoicePage> {
48 +  const params: unknown[] = [tenantId]
49 +  const clauses = ['i.tenant_id = $1']
50 +
51 +  if (query.statuses.length > 0) {
52 +    const placeholders = query.statuses.map((_, index) => `$${params.length + index + 1}`)
53 +    params.push(...query.statuses)
54 +    clauses.push(`i.status IN (${placeholders.join(', ')})`)
55 +  }
56 +  if (query.minTotalCents != null) {
57 +    params.push(query.minTotalCents)
58 +    clauses.push(`i.total_cents >= $${params.length}`)
59 +  }
60 +
61 +  const where = clauses.join(' AND ')
62 +  const orderBy = `${SORT_COLUMNS[query.sort]} ${query.direction === 'asc' ? 'ASC' : 'DESC'}, i.id ASC`
63 +  const { limit, offset } = pageWindow(query.page, query.pageSize)
64 +
65 +  const rows = await db.query<InvoiceRow>(
66 +    `SELECT i.id, i.number, i.status, i.total_cents, i.issued_at, i.due_at
67 +       FROM invoices i
68 +      WHERE ${where}
69 +      ORDER BY ${orderBy}
70 +      LIMIT ${limit} OFFSET ${offset}`,
71 +    params,
72 +  )
73 +  const [{ count }] = await db.query<{ count: string }>(
74 +    `SELECT count(*) AS count FROM invoices i WHERE ${where}`,
75 +    params,
76 +  )
77 +  return { rows, total: Number(count), page: query.page, pageSize: limit }
78 +}


## File: 'docs/api/invoices.md'

@@ -0,0 +1,20 @@
__new hunk__
1 +# Invoices API
2 +
3 +## GET /invoices
4 +
5 +Lists the invoices of the caller's tenant.
6 +
7 +| Parameter | Values | Default |
8 +|---|---|---|
9 +| `status` | comma separated: `draft`, `open`, `paid`, `void` | all |
10 +| `minTotal` | integer cents, 0 or more | none |
11 +| `sort` | `issued_at`, `due_at`, `total`, `number` | `issued_at` |
12 +| `direction` | `asc`, `desc` | `desc` |
13 +| `page` | 1 to 10000 | 1 |
14 +| `pageSize` | 1 to 100 | 25 |
15 +| `limit` | 1 to 100 | older name of `pageSize`, still accepted; `pageSize` wins when both are sent |
16 +
17 +A value outside these lists answers `400` and names the parameter. Ties on the sort field are broken by invoice id, so
18 +paging is stable.
19 +
20 +The response is `{ rows, total, page, pageSize }`.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: src/invoices/params.ts
lines: 42-45
header: Unbounded Status List
content:
Each status value is validated, but the number of values is not. A request such as
`GET /invoices?status=open,open,open,...` (thousands of repeated values) produces an equally large
`IN ($2, $3, ...)` list and bind-parameter count, which is slow to plan and execute; beyond Postgres'
65535-parameter limit the query fails outright and surfaces as a 500. Deduplicating (and optionally capping)
the parsed list avoids both the wasted work and the failure mode.

--- R02 ---
file: src/invoices/search.ts
lines: 65-77
header: Query Latency
content:
The count query is awaited only after the rows query has completed, so every request pays two serial database
round trips even though the two statements are independent and share the same `where`/`params`. Running them
with `Promise.all` removes one full round trip of latency from every call. Note also that `count(*)` is
executed unconditionally on each page request; for a tenant with a large invoice table this aggregate scan
dominates the response time, so consider making `total` opt-in (e.g. a `withTotal` flag) if this endpoint is
hot.

--- R03 ---
file: src/invoices/params.ts
lines: 49-52
header: Empty Params
content:
`sort` and `direction` only fall back to their defaults when the key is `undefined`, so a request like
`GET /invoices?sort=&direction=` is rejected with a 400 even though the docs list `issued_at`/`desc` as the
defaults. This is easy to hit from front ends that serialize empty filter fields into the query string, and it
is inconsistent with `page`, `pageSize` and `minTotal`, which treat a blank value as absent. The same blank
handling breaks the documented `limit` fallback: with `?pageSize=&limit=50`, `raw.pageSize ?? raw.limit`
keeps the empty string, so `limit` is ignored and the response silently uses 25 instead of 50.

=== END OF REMARKS ===
