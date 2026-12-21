# Judge input item-030

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-030.json. Use only this file and the rubric.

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


## File: 'src/catalog/cache.ts'

@@ -1,20 +1,26 @@ 
__new hunk__
1  import { redis } from '../redis'
2  
3  const PRODUCT_TTL_SECONDS = 3600
4  
5 +export function productKey(id: string): string {
6    return `catalog:product:${id}`
7  }
8  
9  export async function cacheGet<T>(id: string): Promise<T | null> {
10 +  const hit = await redis.get(productKey(id))
11    return hit ? (JSON.parse(hit) as T) : null
12  }
13  
14  export async function cacheSet(id: string, value: unknown): Promise<void> {
15 +  await redis.set(productKey(id), JSON.stringify(value), 'EX', PRODUCT_TTL_SECONDS)
16  }
17  
18 +export async function invalidate(id: string): Promise<void> {
19 +  await redis.del(productKey(id))
20 +}
21 +
22 +export async function invalidateMany(ids: string[]): Promise<void> {
23 +  if (ids.length > 0) {
24 +    await redis.del(...ids.map(productKey))
25 +  }
26  }
__old hunk__
 import { redis } from '../redis'
 
 const PRODUCT_TTL_SECONDS = 3600
 
-export function cacheKey(id: string): string {
   return `catalog:product:${id}`
 }
 
 export async function cacheGet<T>(id: string): Promise<T | null> {
-  const hit = await redis.get(cacheKey(id))
   return hit ? (JSON.parse(hit) as T) : null
 }
 
 export async function cacheSet(id: string, value: unknown): Promise<void> {
-  await redis.set(cacheKey(id), JSON.stringify(value), 'EX', PRODUCT_TTL_SECONDS)
 }
 
-export async function cacheDel(id: string): Promise<void> {
-  await redis.del(cacheKey(id))
 }


## File: 'src/catalog/pricing.ts'

@@ -0,0 +1,29 @@
__new hunk__
1 +import { PriceChange } from './types'
2 +
3 +const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
4 +export const MAX_BULK_CHANGES = 500
5 +
6 +export class BulkPriceError extends Error {}
7 +
8 +/** Validates a bulk price payload; when an id appears twice the last price wins. */
9 +export function parsePriceChanges(body: unknown): PriceChange[] {
10 +  if (!Array.isArray(body)) {
11 +    throw new BulkPriceError('expected an array of { id, priceCents }')
12 +  }
13 +  if (body.length > MAX_BULK_CHANGES) {
14 +    throw new BulkPriceError(`at most ${MAX_BULK_CHANGES} changes per request`)
15 +  }
16 +  const byId = new Map<string, number>()
17 +  for (const entry of body) {
18 +    const id = entry?.id
19 +    const priceCents = entry?.priceCents
20 +    if (typeof id !== 'string' || !UUID.test(id)) {
21 +      throw new BulkPriceError(`invalid product id: ${String(id)}`)
22 +    }
23 +    if (!Number.isInteger(priceCents) || priceCents < 0) {
24 +      throw new BulkPriceError(`invalid price for ${id}`)
25 +    }
26 +    byId.set(id, priceCents)
27 +  }
28 +  return [...byId].map(([id, priceCents]) => ({ id, priceCents }))
29 +}


## File: 'src/catalog/routes.ts'

@@ -1,7 +1,8 @@ 
__new hunk__
1  import { Router } from 'express'
2  import { requireRole } from '../auth/middleware'
3 +import { BulkPriceError, parsePriceChanges } from './pricing'
4 +import { bulkUpdatePrices, deleteProduct, getProduct, updateProduct } from './service'
5  
6  export const catalog = Router()
7  
8  catalog.get('/products/:id', async (req, res) => {
__old hunk__
 import { Router } from 'express'
 import { requireRole } from '../auth/middleware'
-import { deleteProduct, getProduct, updateProduct } from './service'
 
 export const catalog = Router()
 
 catalog.get('/products/:id', async (req, res) => {

@@ -23,4 +24,17 @@ 
__new hunk__
24  catalog.delete('/products/:id', requireRole('catalog-editor'), async (req, res) => {
25    const deleted = await deleteProduct(req.params.id)
26    res.status(deleted ? 204 : 404).end()
27  })
28 +
29 +catalog.post('/products/prices', requireRole('catalog-editor'), async (req, res) => {
30 +  try {
31 +    const changes = parsePriceChanges(req.body)
32 +    const updated = await bulkUpdatePrices(changes)
33 +    res.json({ requested: changes.length, updated })
34 +  } catch (error) {
35 +    if (error instanceof BulkPriceError) {
36 +      return res.status(400).json({ error: error.message })
37 +    }
38 +    throw error
39 +  }
40 +})


## File: 'src/catalog/service.ts'

@@ -1,7 +1,8 @@ 
__new hunk__
1  import { db } from '../db'
2 +import { log } from '../logger'
3 +import { cacheGet, cacheSet, invalidate } from './cache'
4 +import { PriceChange, Product, ProductUpdate } from './types'
5  
6  export async function getProduct(id: string): Promise<Product | null> {
7    const cached = await cacheGet<Product>(id)
8    if (cached) {
__old hunk__
 import { db } from '../db'
-import { cacheDel, cacheGet, cacheSet } from './cache'
-import { Product, ProductUpdate } from './types'
 
 export async function getProduct(id: string): Promise<Product | null> {
   const cached = await cacheGet<Product>(id)
   if (cached) {

@@ -21,20 +22,39 @@ 
__new hunk__
22  export async function updateProduct(id: string, patch: ProductUpdate): Promise<Product | null> {
23    const { rows } = await db.query(
24      `UPDATE products
25          SET name = COALESCE($2, name),
26              price_cents = COALESCE($3, price_cents),
27              active = COALESCE($4, active),
28              updated_at = now()
29        WHERE id = $1
30        RETURNING id, sku, name, price_cents AS "priceCents", currency, active`,
31      [id, patch.name ?? null, patch.priceCents ?? null, patch.active ?? null],
32    )
33 +  await invalidate(id)
34 +  log.info({ productId: id }, 'product updated')
35    return rows[0] ?? null
36  }
37  
38  export async function deleteProduct(id: string): Promise<boolean> {
39    const { rowCount } = await db.query('DELETE FROM products WHERE id = $1', [id])
40 +  await invalidate(id)
41 +  log.info({ productId: id }, 'product deleted')
42    return rowCount > 0
43  }
44 +
45 +export async function bulkUpdatePrices(changes: PriceChange[]): Promise<number> {
46 +  if (changes.length === 0) {
47 +    return 0
48 +  }
49 +  const ids = changes.map((change) => change.id)
50 +  const prices = changes.map((change) => change.priceCents)
51 +  const { rowCount } = await db.query(
52 +    `UPDATE products AS p
53 +        SET price_cents = v.price_cents, updated_at = now()
54 +       FROM (SELECT unnest($1::uuid[]) AS id, unnest($2::int[]) AS price_cents) AS v
55 +      WHERE p.id = v.id`,
56 +    [ids, prices],
57 +  )
58 +  log.info({ requested: changes.length, updated: rowCount }, 'bulk price update applied')
59 +  return rowCount
60 +}
__old hunk__
 export async function updateProduct(id: string, patch: ProductUpdate): Promise<Product | null> {
   const { rows } = await db.query(
     `UPDATE products
         SET name = COALESCE($2, name),
             price_cents = COALESCE($3, price_cents),
             active = COALESCE($4, active),
             updated_at = now()
       WHERE id = $1
       RETURNING id, sku, name, price_cents AS "priceCents", currency, active`,
     [id, patch.name ?? null, patch.priceCents ?? null, patch.active ?? null],
   )
-  await cacheDel(id)
   return rows[0] ?? null
 }
 
 export async function deleteProduct(id: string): Promise<boolean> {
   const { rowCount } = await db.query('DELETE FROM products WHERE id = $1', [id])
-  await cacheDel(id)
   return rowCount > 0
 }


## File: 'src/catalog/types.ts'

@@ -1,13 +1,18 @@ 
__new hunk__
1  export interface Product {
2    id: string
3    sku: string
4    name: string
5    priceCents: number
6    currency: 'EUR' | 'USD'
7    active: boolean
8  }
9  
10 +export interface PriceChange {
11 +  id: string
12 +  priceCents: number
13 +}
14 +
15  export interface ProductUpdate {
16    name?: string
17    priceCents?: number
18    active?: boolean


## File: 'test/catalog/pricing.test.ts'

@@ -0,0 +1,38 @@
__new hunk__
1 +import { describe, expect, it } from 'vitest'
2 +import { BulkPriceError, MAX_BULK_CHANGES, parsePriceChanges } from '../../src/catalog/pricing'
3 +
4 +const ID_A = '6f1c1f0e-2f0b-4d2c-9a53-0f4f1b9b7a11'
5 +const ID_B = '0b8f5d52-7d62-4c32-8b4b-3b5d7f1d9c22'
6 +
7 +describe('parsePriceChanges', () => {
8 +  it('accepts a list of changes', () => {
9 +    expect(parsePriceChanges([{ id: ID_A, priceCents: 1999 }, { id: ID_B, priceCents: 0 }])).toEqual([
10 +      { id: ID_A, priceCents: 1999 },
11 +      { id: ID_B, priceCents: 0 },
12 +    ])
13 +  })
14 +
15 +  it('keeps the last price when an id is repeated', () => {
16 +    expect(parsePriceChanges([{ id: ID_A, priceCents: 100 }, { id: ID_A, priceCents: 250 }])).toEqual([
17 +      { id: ID_A, priceCents: 250 },
18 +    ])
19 +  })
20 +
21 +  it('rejects a payload that is not an array', () => {
22 +    expect(() => parsePriceChanges({ id: ID_A })).toThrow(BulkPriceError)
23 +  })
24 +
25 +  it('rejects ids that are not uuids', () => {
26 +    expect(() => parsePriceChanges([{ id: '12', priceCents: 100 }])).toThrow(/invalid product id/)
27 +  })
28 +
29 +  it('rejects fractional and negative prices', () => {
30 +    expect(() => parsePriceChanges([{ id: ID_A, priceCents: 9.5 }])).toThrow(BulkPriceError)
31 +    expect(() => parsePriceChanges([{ id: ID_A, priceCents: -1 }])).toThrow(BulkPriceError)
32 +  })
33 +
34 +  it('limits the size of a request', () => {
35 +    const many = Array.from({ length: MAX_BULK_CHANGES + 1 }, () => ({ id: ID_A, priceCents: 1 }))
36 +    expect(() => parsePriceChanges(many)).toThrow(/at most/)
37 +  })
38 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (11) ===

--- R01 ---
file: src/catalog/service.ts
lines: 33-34
header: Misleading Logging
content:
`updateProduct` and `deleteProduct` log "product updated"/"product deleted" unconditionally, even when the statement matched no row (`rows[0]` undefined / `rowCount === 0`). This produces log entries claiming a change that never happened, which is misleading when auditing price or product changes. Gate the log on the row actually being affected.

--- R02 ---
file: src/catalog/pricing.ts
lines: 23
header: Input Validation
content:
`priceCents` has no upper bound, but the bulk query casts it to `int[]`. A value above 2147483647, such as 3000000000, passes validation, then makes PostgreSQL reject the whole statement. The client gets a server error instead of a 400 `BulkPriceError`.

--- R03 ---
file: src/catalog/pricing.ts
lines: 26
header: Duplicate IDs
content:
The `UUID` regex accepts either case, but the `Map` compares ids case-sensitively. The same product sent once in lowercase and once in uppercase yields two entries that Postgres treats as one `uuid`, so `UPDATE ... FROM` applies an unpredictable one of the two prices instead of the last. An uppercase id would also produce a cache key that differs from the lowercase one during invalidation. Normalize the id before storing it.

--- R04 ---
file: src/catalog/pricing.ts
lines: 23
header: Integer Overflow
content:
There is no upper bound on `priceCents`. A value above 2147483647 passes validation but fails the `$2::int[]` cast in `bulkUpdatePrices`, so the whole batch fails with a database error that the route does not map to a 400.

--- R05 ---
file: src/catalog/pricing.ts
lines: 23-25
header: Missing Upper Bound
content:
`priceCents` is only checked for being a non-negative integer, but the bulk update casts the values to Postgres `int[]` (`$2::int[]`). A payload containing a value above 2147483647 passes validation and then fails inside Postgres with "integer out of range", which surfaces as a 500 instead of a 400. Add an explicit maximum (e.g. a `MAX_PRICE_CENTS` constant) to the validation.

--- R06 ---
file: src/catalog/service.ts
lines: 45-60
header: Stale cache after bulk update
content:
`bulkUpdatePrices` updates prices in the database but never invalidates the Redis cache. The `invalidateMany` helper was added to `cache.ts` specifically for this use case but is never imported or called here. After a bulk price update, `getProduct` will return the old cached price for up to `PRODUCT_TTL_SECONDS` (1 hour) because the cache entry is only refreshed on a single-product `updateProduct` call. The fix is to call `invalidateMany(ids)` after the DB query succeeds, mirroring the pattern already used in `updateProduct` and `deleteProduct`.

--- R07 ---
file: src/catalog/routes.ts
lines: 34-39
header: Error Handling
content:
The new handler rethrows non-`BulkPriceError` failures (for example a DB connection error from `bulkUpdatePrices`) from an async Express handler. On Express 4 this is not routed to error middleware: the rejection is unhandled and the client request hangs until timeout instead of receiving a 500. Forward it explicitly, e.g. `return next(error)`, or confirm the app runs Express 5.

--- R08 ---
file: src/catalog/pricing.ts
lines: 26
header: Duplicate IDs
content:
The UUID check is case-insensitive, but deduplication compares the raw strings. The same product sent once in uppercase and once in lowercase yields two entries, which become the same `uuid` in the `UPDATE ... FROM`. PostgreSQL then applies an arbitrary one of the two prices, breaking the "last price wins" rule. An uppercase id would also not match a lowercase cache key on invalidation. Lowercase the id before storing it.

--- R09 ---
file: src/catalog/service.ts
lines: 58-59
header: Stale Cache
content:
`bulkUpdatePrices` writes new prices to the database but never invalidates the product cache entries. `getProduct` serves from cache with a 3600s TTL, so after a bulk price update any product already cached will keep returning the old `priceCents` for up to an hour. The `invalidateMany` helper added in `src/catalog/cache.ts` is currently unused and appears to be intended for exactly this case; import it and call it with the updated ids after the query succeeds.

--- R10 ---
file: src/catalog/service.ts
lines: 57-58
header: Stale Cache
content:
`bulkUpdatePrices` writes new prices to the database but never invalidates the cached products. Any product already cached keeps being served by `getProduct` with its old price until the TTL (one hour) expires. Call the new `invalidateMany` after the update, and add it to the import from `./cache`.

--- R11 ---
file: src/catalog/service.ts
lines: 57-58
header: Stale Cache
content:
`bulkUpdatePrices` updates prices in the database but never invalidates the cached products. Any product already cached by `getProduct` keeps returning its old price until the one-hour TTL expires. Call the new `invalidateMany(ids)` after the query, and add it to the import from `./cache`.

=== END OF REMARKS ===
