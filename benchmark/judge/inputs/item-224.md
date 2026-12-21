# Judge input item-224

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-224.json. Use only this file and the rubric.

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


## File: 'src/catalog/currency.ts'

@@ -0,0 +1,38 @@
__new hunk__
1 +import { db } from '../db'
2 +import { HttpError } from '../http/errors'
3 +import { cacheFailures } from '../metrics'
4 +import { redis } from '../redis'
5 +
6 +const RATE_TTL_SECONDS = 3600
7 +
8 +async function readCache(key: string): Promise<string | null> {
9 +  try {
10 +    return await redis.get(key)
11 +  } catch {
12 +    cacheFailures.inc({ op: 'read' })
13 +    return null
14 +  }
15 +}
16 +
17 +async function writeCache(key: string, value: string): Promise<void> {
18 +  try {
19 +    await redis.set(key, value, 'EX', RATE_TTL_SECONDS)
20 +  } catch {
21 +    cacheFailures.inc({ op: 'write' })
22 +  }
23 +}
24 +
25 +/** Units of the currency per euro. */
26 +export async function getRate(code: string): Promise<number> {
27 +  const cacheKey = `rate:${code}`
28 +  const cached = await readCache(cacheKey)
29 +  if (cached !== null) {
30 +    return Number(cached)
31 +  }
32 +  const rows = await db.query<{ rate: string }>('SELECT rate FROM currency_rates WHERE code = $1', [code])
33 +  if (rows.length === 0) {
34 +    throw new HttpError(400, `unsupported currency ${code}`)
35 +  }
36 +  await writeCache(cacheKey, rows[0].rate)
37 +  return Number(rows[0].rate)
38 +}


## File: 'src/catalog/filters.ts'

@@ -0,0 +1,47 @@
__new hunk__
1 +import { HttpError } from '../http/errors'
2 +
3 +export const DEFAULT_CURRENCY = 'EUR'
4 +const CURRENCY_PATTERN = /^[A-Z]{3}$/
5 +const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
6 +const MAX_TERM_LENGTH = 80
7 +
8 +export interface SearchFilters {
9 +  term: string
10 +  categoryId?: string
11 +  currency?: string
12 +  limit: number
13 +}
14 +
15 +/** Escapes the characters that mean something to LIKE so a search term is matched literally. */
16 +export function escapeLike(term: string): string {
17 +  return term.replace(/[\\%_]/g, '\\$&')
18 +}
19 +
20 +function categoryFilter(value: unknown): string | undefined {
21 +  if (value === undefined || value === 'all') {
22 +    return undefined
23 +  }
24 +  if (typeof value === 'string' && UUID_PATTERN.test(value)) {
25 +    return value
26 +  }
27 +  throw new HttpError(400, 'category must be a category id or "all"')
28 +}
29 +
30 +export function parseSearchFilters(raw: Record<string, unknown>): SearchFilters {
31 +  const term = typeof raw.q === 'string' ? raw.q.trim() : ''
32 +  if (term.length > MAX_TERM_LENGTH) {
33 +    throw new HttpError(400, `q must be at most ${MAX_TERM_LENGTH} characters`)
34 +  }
35 +  let currency: string | undefined
36 +  if (raw.currency !== undefined) {
37 +    if (typeof raw.currency !== 'string' || !CURRENCY_PATTERN.test(raw.currency)) {
38 +      throw new HttpError(400, 'currency must be a three letter ISO code in upper case')
39 +    }
40 +    currency = raw.currency
41 +  }
42 +  const limit = raw.limit === undefined ? 20 : Number(raw.limit)
43 +  if (!Number.isInteger(limit) || limit < 1 || limit > 50) {
44 +    throw new HttpError(400, 'limit must be an integer between 1 and 50')
45 +  }
46 +  return { term, categoryId: categoryFilter(raw.category), currency, limit }
47 +}


## File: 'src/catalog/routes.ts'

@@ -1,10 +1,10 @@ 
__new hunk__
1  import { Router } from 'express'
2  import { requireTenant } from '../auth/tenant'
3  import { db } from '../db'
4  import { cacheFailures } from '../metrics'
5  import { redis } from '../redis'
6 +import { parseSearchFilters } from './filters'
7  import { listCategoryProducts, searchProducts } from './search'
8  
9  export const catalogRoutes = Router()
10  
__old hunk__
 import { Router } from 'express'
 import { requireTenant } from '../auth/tenant'
 import { db } from '../db'
-import { HttpError } from '../http/errors'
 import { cacheFailures } from '../metrics'
 import { redis } from '../redis'
 import { listCategoryProducts, searchProducts } from './search'
 
 export const catalogRoutes = Router()
 

@@ -34,17 +34,13 @@ catalogRoutes.get('/catalog/categories', requireTenant, async (req, res, next) =
__new hunk__
34      res.type('application/json').send(payload)
35    } catch (error) {
36      next(error)
37    }
38  })
39  
40  catalogRoutes.get('/catalog/search', requireTenant, async (req, res, next) => {
41    try {
42 +    res.json({ items: await searchProducts(req.tenant.id, parseSearchFilters(req.query)) })
43    } catch (error) {
44      next(error)
45    }
46  })
__old hunk__
     res.type('application/json').send(payload)
   } catch (error) {
     next(error)
   }
 })
 
 catalogRoutes.get('/catalog/search', requireTenant, async (req, res, next) => {
   try {
-    const term = typeof req.query.q === 'string' ? req.query.q.trim() : ''
-    if (term.length > 80) {
-      throw new HttpError(400, 'q must be at most 80 characters')
-    }
-    res.json({ items: await searchProducts(req.tenant.id, term) })
   } catch (error) {
     next(error)
   }
 })


## File: 'src/catalog/search.test.ts'

@@ -0,0 +1,94 @@
__new hunk__
1 +import { beforeEach, describe, expect, it, vi } from 'vitest'
2 +
3 +vi.mock('../db', () => ({ db: { query: vi.fn() } }))
4 +vi.mock('../redis', () => ({ redis: { get: vi.fn(), set: vi.fn() } }))
5 +vi.mock('../metrics', () => ({ cacheFailures: { inc: vi.fn() } }))
6 +
7 +import { db } from '../db'
8 +import { cacheFailures } from '../metrics'
9 +import { redis } from '../redis'
10 +import { escapeLike, parseSearchFilters } from './filters'
11 +import { searchProducts } from './search'
12 +
13 +const query = vi.mocked(db.query)
14 +const get = vi.mocked(redis.get)
15 +const set = vi.mocked(redis.set)
16 +
17 +const product = { id: 'p1', sku: 'MUG-1', name: 'Mug', price_cents: 1000 }
18 +
19 +beforeEach(() => {
20 +  query.mockReset()
21 +  get.mockReset()
22 +  set.mockReset()
23 +  vi.mocked(cacheFailures.inc).mockReset()
24 +})
25 +
26 +describe('escapeLike', () => {
27 +  it('escapes backslash, percent and underscore', () => {
28 +    expect(escapeLike('50%_off\\now')).toBe('50\\%\\_off\\\\now')
29 +  })
30 +})
31 +
32 +describe('parseSearchFilters', () => {
33 +  it('applies the defaults', () => {
34 +    expect(parseSearchFilters({})).toEqual({ term: '', limit: 20 })
35 +  })
36 +
37 +  it('treats category=all as no category filter', () => {
38 +    expect(parseSearchFilters({ category: 'all' }).categoryId).toBeUndefined()
39 +  })
40 +
41 +  it('rejects an empty or lower case currency', () => {
42 +    expect(() => parseSearchFilters({ currency: '' })).toThrow(/currency must be/)
43 +    expect(() => parseSearchFilters({ currency: 'usd' })).toThrow(/currency must be/)
44 +  })
45 +})
46 +
47 +describe('searchProducts', () => {
48 +  it('matches the term literally and binds it as a parameter', async () => {
49 +    get.mockResolvedValueOnce('1')
50 +    query.mockResolvedValueOnce([])
51 +    await searchProducts('t1', parseSearchFilters({ q: '100%' }))
52 +    const [text, params] = query.mock.calls[0] as [string, unknown[]]
53 +    expect(text).toContain("ESCAPE '\\'")
54 +    expect(text).toContain('LIMIT $3')
55 +    expect(params).toEqual(['t1', '%100\\%%', 20])
56 +  })
57 +
58 +  it('adds the category as the next parameter', async () => {
59 +    get.mockResolvedValueOnce('1')
60 +    query.mockResolvedValueOnce([])
61 +    const category = '3f2b8a52-5d57-4f6e-9a39-0c1f6e1f0a11'
62 +    await searchProducts('t1', parseSearchFilters({ q: 'mug', category }))
63 +    const [text, params] = query.mock.calls[0] as [string, unknown[]]
64 +    expect(text).toContain('p.category_id = $3')
65 +    expect(text).toContain('LIMIT $4')
66 +    expect(params).toEqual(['t1', '%mug%', category, 20])
67 +  })
68 +
69 +  it('converts with the cached rate and formats the display price', async () => {
70 +    get.mockResolvedValueOnce('1.08')
71 +    query.mockResolvedValueOnce([product])
72 +    const [priced] = await searchProducts('t1', parseSearchFilters({ currency: 'USD' }))
73 +    expect(priced.priceCents).toBe(1080)
74 +    expect(priced.display).toBe('$10.80')
75 +  })
76 +
77 +  it('reads the rate from the table on a cache miss and caches it', async () => {
78 +    get.mockResolvedValueOnce(null)
79 +    query.mockResolvedValueOnce([{ rate: '0.86000000' }]).mockResolvedValueOnce([product])
80 +    const [priced] = await searchProducts('t1', parseSearchFilters({ currency: 'GBP' }))
81 +    expect(priced.priceCents).toBe(860)
82 +    expect(set).toHaveBeenCalledWith('rate:GBP', '0.86000000', 'EX', 3600)
83 +  })
84 +
85 +  it('still answers when the cache is down and counts the failures', async () => {
86 +    get.mockRejectedValueOnce(new Error('down'))
87 +    set.mockRejectedValueOnce(new Error('down'))
88 +    query.mockResolvedValueOnce([{ rate: '1.00000000' }]).mockResolvedValueOnce([product])
89 +    const [priced] = await searchProducts('t1', parseSearchFilters({}))
90 +    expect(priced.priceCents).toBe(1000)
91 +    expect(cacheFailures.inc).toHaveBeenCalledWith({ op: 'read' })
92 +    expect(cacheFailures.inc).toHaveBeenCalledWith({ op: 'write' })
93 +  })
94 +})


## File: 'src/catalog/search.ts'

@@ -1,5 +1,8 @@ 
__new hunk__
1  import { db } from '../db'
2 +import { getRate } from './currency'
3 +import { DEFAULT_CURRENCY, escapeLike } from './filters'
4 +import type { SearchFilters } from './filters'
5  
6  export interface ProductRow {
7    id: string
8    sku: string

@@ -6,17 +9,44 @@ export interface ProductRow {
__new hunk__
9    name: string
10    price_cents: number
11  }
12  
13 +export interface PricedProduct {
14 +  id: string
15 +  sku: string
16 +  name: string
17 +  priceCents: number
18 +  currency: string
19 +  display: string
20 +}
21 +
22 +function display(cents: number, currency: string): string {
23 +  return new Intl.NumberFormat('en', { style: 'currency', currency }).format(cents / 100)
24 +}
25 +
26 +export async function searchProducts(tenantId: string, filters: SearchFilters): Promise<PricedProduct[]> {
27 +  const params: unknown[] = [tenantId, `%${escapeLike(filters.term)}%`]
28 +  const clauses = ['p.tenant_id = $1', `p.name ILIKE $2 ESCAPE '\\'`, 'p.archived_at IS NULL']
29 +  if (filters.categoryId !== undefined) {
30 +    params.push(filters.categoryId)
31 +    clauses.push(`p.category_id = $${params.length}`)
32 +  }
33 +  params.push(filters.limit)
34 +
35 +  const currency = filters.currency || DEFAULT_CURRENCY
36 +  const rate = await getRate(currency)
37 +  const rows = await db.query<ProductRow>(
38      `SELECT p.id, p.sku, p.name, p.price_cents
39         FROM products p
40 +      WHERE ${clauses.join(' AND ')}
41        ORDER BY p.name ASC
42 +      LIMIT $${params.length}`,
43 +    params,
44    )
45 +  return rows.map((row) => {
46 +    const priceCents = Math.round(row.price_cents * rate)
47 +    return { id: row.id, sku: row.sku, name: row.name, priceCents, currency, display: display(priceCents, currency) }
48 +  })
49  }
50  
51  export async function listCategoryProducts(tenantId: string, categoryId: string): Promise<ProductRow[]> {
52    return db.query<ProductRow>(
__old hunk__
   name: string
   price_cents: number
 }
 
-export async function searchProducts(tenantId: string, term: string): Promise<ProductRow[]> {
-  return db.query<ProductRow>(
     `SELECT p.id, p.sku, p.name, p.price_cents
        FROM products p
-      WHERE p.tenant_id = $1 AND p.name ILIKE '%' || $2 || '%'
       ORDER BY p.name ASC
-      LIMIT 20`,
-    [tenantId, term],
   )
 }
 
 export async function listCategoryProducts(tenantId: string, categoryId: string): Promise<ProductRow[]> {
   return db.query<ProductRow>(


## File: 'db/migrations/0044_currency_rates.sql'

@@ -0,0 +1,10 @@
__new hunk__
1 +CREATE TABLE currency_rates (
2 +  code        char(3) PRIMARY KEY,
3 +  rate        numeric(18, 8) NOT NULL CHECK (rate > 0),
4 +  updated_at  timestamptz NOT NULL DEFAULT now()
5 +);
6 +
7 +INSERT INTO currency_rates (code, rate) VALUES
8 +  ('EUR', 1),
9 +  ('USD', 1.08),
10 +  ('GBP', 0.86);
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: db/migrations/0044_currency_rates.sql
lines: 7-10
header: Stale Rates
content:
The rates are seeded once here and nothing in the PR ever updates `currency_rates.rate` or `updated_at`, and the one-hour cache in `getRate` means even a manual fix takes up to an hour to propagate. As soon as this ships, every USD/GBP price shown by `/catalog/search` is frozen at the seeded 1.08 / 0.86 and will silently drift from the real exchange rate. Either wire up a refresh job (and invalidate `rate:<code>` on update) or make the source of the rates explicit before this is used for real pricing.

--- R02 ---
file: src/catalog/search.ts
lines: 45-48
header: Per-Row Formatter
content:
`display()` builds a new `Intl.NumberFormat` for every row, but the currency is fixed for the whole response, so a full 50-item page constructs 50 formatters per request. Formatter construction is comparatively expensive; build it once per request and reuse it.

--- R03 ---
file: src/catalog/currency.ts
lines: 28-31
header: Unvalidated Cache Value
content:
`getRate` returns `Number(cached)` without checking that the cached string parses to a usable number. If the Redis entry under the generic `rate:<code>` key is empty or non-numeric (corrupted value, a value written by another writer sharing that key prefix, or a partially written entry), every search in that currency returns `priceCents: NaN` (serialized as `null` in JSON) and a `"NaN"` display string for the full TTL, with no error and no fallback to the database. Validate the parsed value and fall through to the query when it is not a finite positive number.

=== END OF REMARKS ===
