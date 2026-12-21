# Judge input item-095

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-095.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (8) ===

--- R01 ---
file: src/reports/summary.ts
lines: 5
header: Cache Key Bug
content:
The cache key only uses the month parameter but the database query filters by both tenant_id and month. This causes different tenants' data to be incorrectly shared through the cache. When tenant A's summary is cached, tenant B requesting the same month would receive tenant A's data instead of their own.

--- R02 ---
file: src/reports/summary.ts
lines: 6-9
header: Possible Bug
content:
The code does not handle the case where `redis.get(key)` returns `null` or when `JSON.parse(hit)` fails due to invalid JSON. This could lead to runtime errors or unexpected behavior.

--- R03 ---
file: src/reports/summary.ts
lines: 5-14
header: Security Concern
content:
The code directly uses `tenantId` and `month` in the Redis key and SQL query without validation or sanitization, which could lead to injection attacks or unintended data exposure if these inputs are not trusted.

--- R04 ---
file: src/reports/summary.ts
lines: 5
header: Cross-Tenant Cache Leak
content:
The cache key is built only from `month` and omits `tenantId`, so the first tenant to request a given month populates `summary:<month>` and every other tenant calling `monthlySummary` for that month gets the first tenant's totals back from Redis instead of their own rows. This is a multi-tenant data exposure bug that triggers as soon as two tenants query the same month within the 3600s TTL window.

--- R05 ---
file: src/reports/summary.ts
lines: 7-9
header: Unvalidated JSON.parse
content:
`JSON.parse(hit)` runs on the cached value with no guard. A single corrupted or partially written cache entry (for example from a failed write or manual cache tampering) raises an unhandled exception, so every request for that key fails instead of falling back to recomputation from the database.

--- R06 ---
file: src/reports/summary.ts
lines: 5
header: Cross-tenant cache key
content:
The cache key is built only from the month (`summary:${month}`) even though the query filters rows by `tenant_id = $1`. All tenants therefore share one cache entry per month: whichever tenant populates the entry first determines what every other tenant receives for that month until the TTL expires. This breaks tenant data isolation and leaks one tenant's invoice totals to other tenants.

--- R07 ---
file: src/reports/summary.ts
lines: 5
header: Tenant Isolation
content:
The cache key omits tenantId, so all tenants share the same cache entry for a given month. If tenant A requests a month first, tenant B receives tenant A's invoice summary. Include tenantId in the key.

--- R08 ---
file: src/reports/summary.ts
lines: 6-14
header: Untyped Cache Payload
content:
`rows` is whatever the DB driver returns (for `pg` this is a `QueryResult`, not an array), and it is serialized verbatim; on a cache hit `JSON.parse` returns that serialized shape rather than the value the uncached path returns, so callers get inconsistent results depending on whether the entry was warm. Additionally, `JSON.parse(hit)` is unguarded, so any corrupted or non-JSON value left under the key throws instead of falling back to the database.

=== END OF REMARKS ===
