# Judge input item-052

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-052.json. Use only this file and the rubric.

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


## File: 'src/reports/summary.ts'

@@ -1,9 +1,16 @@ 
__new hunk__
1  import { db } from '../db'
2 +import { redis } from '../redis'
3  
4  export async function monthlySummary(tenantId: string, month: string) {
5 +  const key = `summary:${month}`
6 +  const hit = await redis.get(key)
7 +  if (hit) {
8 +    return JSON.parse(hit)
9 +  }
10    const rows = await db.query(
11      'SELECT category, sum(amount) AS total FROM invoices WHERE tenant_id = $1 AND month = $2 GROUP BY category',
12      [tenantId, month],
13    )
14 +  await redis.set(key, JSON.stringify(rows), 'EX', 3600)
15    return rows
16  }
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (11) ===

--- R01 ---
file: src/reports/summary.ts
lines: 5
header: Cross-tenant Leak
content:
The cache key contains only `month`, while the query is filtered by `tenant_id`. After one tenant requests a month's summary, any other tenant asking for the same month within the one-hour TTL gets the first tenant's invoice totals from Redis. Include `tenantId` in the key.

--- R02 ---
file: src/reports/summary.ts
lines: 5
header: Cross-tenant Leak
content:
The cache key contains only `month`, while the query result depends on both `tenantId` and `month`. After one tenant requests a month's summary, any other tenant requesting the same month within the hour-long TTL gets the first tenant's invoice totals from Redis, without its own data being queried. Include `tenantId` in the key.

--- R03 ---
file: src/reports/summary.ts
lines: 6-9
header: Unguarded JSON.parse
content:
The cached value is parsed without error handling. If the Redis entry is truncated, written by another writer, or otherwise not valid JSON, `JSON.parse` throws and the whole request fails instead of falling back to the database. Wrapping the parse (and treating a failure as a cache miss) avoids turning a cache problem into an outage.

--- R04 ---
file: src/reports/summary.ts
lines: 5
header: Cache Key Collision
content:
The Redis cache key only uses the month parameter but ignores tenantId. This causes different tenants with the same month to share cached results, leading to incorrect data being returned to tenants. For example, Tenant A's summary for January would be returned to Tenant B when they request January summary.

--- R05 ---
file: src/reports/summary.ts
lines: 7-9
header: Unguarded cache parse
content:
`JSON.parse(hit)` is called on whatever is stored in Redis with no validation. If the cached value is corrupted, truncated, or written by a different code path, this throws and the whole summary request fails instead of falling back to the database. Wrap the parse in a try/catch and fall through to the query on failure.

--- R06 ---
file: src/reports/summary.ts
lines: 5
header: Cross-Tenant Cache Leak
content:
The cache key only contains the month, not the tenant, while the SQL query filters on `tenant_id`. The first tenant to request a given month populates `summary:<month>`, and every other tenant requesting the same month gets that tenant's totals back from Redis instead of their own data. This is a multi-tenant data exposure bug that triggers as soon as two tenants query the same month within the 1 hour TTL.

--- R07 ---
file: src/reports/summary.ts
lines: 5
header: Cross-tenant cache leak
content:
The cache key is `summary:${month}` and does not include `tenantId`. Once one tenant requests a summary for a month, every other tenant requesting the same month will receive that tenant's cached data. This is a data-isolation bug: tenant A's invoice totals would be returned to tenant B. Include the tenant in the key, e.g. `summary:${tenantId}:${month}`.

--- R08 ---
file: src/reports/summary.ts
lines: 7-9
header: Possible Bug
content:
The code does not handle the case where `redis.get(key)` returns `null` or `undefined`. This could lead to a runtime error when trying to parse it with `JSON.parse(hit)`. A check should be added to ensure `hit` is not null or undefined before parsing.

--- R09 ---
file: src/reports/summary.ts
lines: 5-6
header: Cross-tenant cache collision
content:
The cache key is built from the month only (`summary:${month}`) and never includes `tenantId`, while the underlying query filters rows by `tenant_id = $1`. Once any tenant's summary for a month is cached, every other tenant requesting that same month receives the cached entry and sees that tenant's financial data instead of its own until the entry expires (1 hour). This breaks tenant data isolation and can leak one tenant's billing information to another.

--- R10 ---
file: src/reports/summary.ts
lines: 5
header: Cache key missing tenantId
content:
The Redis cache key is `summary:${month}`, but the underlying query filters by both `tenantId` and `month`. This means the first tenant to request a given month's summary populates the cache, and every subsequent tenant requesting the same month receives the first tenant's data. This is a cross-tenant data leakage bug. The key should include `tenantId`, e.g. `summary:${tenantId}:${month}`.

--- R11 ---
file: src/reports/summary.ts
lines: 5
header: Cross-tenant data leak
content:
The cache key is `summary:${month}` but the DB query filters by both `tenant_id` and `month`. Tenant A's summary for a given month gets cached, and when Tenant B requests the same month they will receive Tenant A's invoice data from the cache. This is a data-leak bug across tenants. The key must include `tenantId`, e.g. `summary:${tenantId}:${month}`.

=== END OF REMARKS ===
