# Judge input item-128

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-128.json. Use only this file and the rubric.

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


## File: 'src/billing/charge.ts'

@@ -1,11 +1,14 @@ 
__new hunk__
1  import { locks } from '../locks'
2  import { gateway } from './gateway'
3 +import { balances } from './balances'
4  
5  export async function charge(accountId: string, cents: number) {
6    const release = await locks.acquire(accountId)
7 +  const balance = await balances.get(accountId)
8 +  if (balance.frozen) {
9 +    throw new Error('account frozen')
10    }
11 +  const receipt = await gateway.charge(accountId, cents)
12 +  release()
13 +  return receipt
14  }
__old hunk__
 import { locks } from '../locks'
 import { gateway } from './gateway'
 
 export async function charge(accountId: string, cents: number) {
   const release = await locks.acquire(accountId)
-  try {
-    return await gateway.charge(accountId, cents)
-  } finally {
-    release()
   }
 }


## File: 'src/dashboard/load.ts'

@@ -1,8 +1,10 @@ 
__new hunk__
1  import { api } from '../api'
2  
3  export async function loadDashboard(userId: string) {
4 +  const [profile, invoices, alerts] = await Promise.all([
5 +    api.profile(userId),
6 +    api.invoices(userId),
7 +    api.alerts(userId),
8 +  ])
9    return { profile, invoices, alerts }
10  }
__old hunk__
 import { api } from '../api'
 
 export async function loadDashboard(userId: string) {
-  const profile = await api.profile(userId)
-  const invoices = await api.invoices(userId)
-  const alerts = await api.alerts(userId)
   return { profile, invoices, alerts }
 }


## File: 'src/documents/download.ts'

@@ -1,6 +1,7 @@ 
__new hunk__
1  import { Request, Response } from 'express'
2  import { findDocument } from './repository'
3 +import { canAccess } from './permissions'
4  import { storage } from '../storage'
5  
6  export async function download(req: Request, res: Response) {
7    const doc = await findDocument(req.params.id)

@@ -7,8 +8,8 @@ export async function download(req: Request, res: Response) {
__new hunk__
8    if (!doc) {
9      return res.status(404).end()
10    }
11 +  if (!canAccess(req.user, doc)) {
12      return res.status(403).end()
13    }
14    const stream = await storage.read(doc.path)
15    stream.pipe(res)
__old hunk__
   if (!doc) {
     return res.status(404).end()
   }
-  if (doc.ownerId !== req.user.id) {
     return res.status(403).end()
   }
   const stream = await storage.read(doc.path)
   stream.pipe(res)


## File: 'src/documents/permissions.ts'

@@ -0,0 +1,10 @@
__new hunk__
1 +import { findShare } from './repository'
2 +import { Doc, User } from '../types'
3 +
4 +export async function canAccess(user: User, doc: Doc): Promise<boolean> {
5 +  if (doc.ownerId === user.id) {
6 +    return true
7 +  }
8 +  const share = await findShare(doc.id, user.id)
9 +  return share !== null
10 +}


## File: 'src/http/client.ts'

@@ -1,12 +1,15 @@ 
__new hunk__
1  export interface Options {
2 +  /** 0 disables retries, required for non-idempotent calls. */
3    retries?: number
4 +  method?: string
5  }
6  
7  export async function request(url: string, options: Options = {}) {
8 +  const retries = options.retries || 3
9 +  const method = options.method ?? 'GET'
10    for (let attempt = 0; attempt <= retries; attempt++) {
11 +    const res = await fetch(url, { method })
12      if (res.ok) {
13        return res
14      }
15    }
__old hunk__
 export interface Options {
   retries?: number
 }
 
 export async function request(url: string, options: Options = {}) {
-  const retries = options.retries ?? 3
   for (let attempt = 0; attempt <= retries; attempt++) {
-    const res = await fetch(url)
     if (res.ok) {
       return res
     }
   }


## File: 'src/jobs/cleanup.ts'

@@ -3,8 +3,9 @@ 
__new hunk__
3  export async function purgeExpired(tenantId: string) {
4    await db.query(
5      `DELETE FROM sessions
6        WHERE tenant_id = $1
7 +        AND expires_at < now()
8 +         OR revoked_at IS NOT NULL`,
9      [tenantId],
10    )
11  }
__old hunk__
 export async function purgeExpired(tenantId: string) {
   await db.query(
     `DELETE FROM sessions
       WHERE tenant_id = $1
-        AND expires_at < now()`,
     [tenantId],
   )
 }


## File: 'src/pricing/total.ts'

@@ -1,9 +1,10 @@ 
__new hunk__
1  import { Line } from '../types'
2  
3 +export function netTotal(lines: Line[]): number {
4 +  return lines.reduce((sum, line) => sum + line.unitCents * line.qty, 0)
5 +}
6 +
7 +export function total(lines: Line[], vatRate: number): number {
8 +  const net = netTotal(lines)
9    return net + Math.round(net * vatRate)
10  }
__old hunk__
 import { Line } from '../types'
 
-export function total(lines: Line[], vatRate: number) {
-  let net = 0
-  for (const line of lines) {
-    net += line.unitCents * line.qty
-  }
   return net + Math.round(net * vatRate)
 }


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


## File: 'app/importer.py'

@@ -1,6 +1,12 @@ 
__new hunk__
1  import csv
2 +import logging
3 +from pathlib import Path
4  
5 +log = logging.getLogger(__name__)
6  
7 +
8 +def load(path: Path) -> list[dict[str, str]]:
9      with open(path, newline="", encoding="utf-8") as handle:
10 +        rows = list(csv.DictReader(handle))
11 +    log.info("loaded %d rows from %s", len(rows), path)
12 +    return rows
__old hunk__
 import csv
 
 
-def load(path):
     with open(path, newline="", encoding="utf-8") as handle:
-        return list(csv.DictReader(handle))
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (17) ===

--- R01 ---
file: src/reports/summary.ts
lines: 5
header: Cache key collision
content:
The Redis cache key is `summary:${month}` and does not include `tenantId`. The first tenant to request a given month populates the cache, and every subsequent tenant for that same month receives the first tenant's data. This is a cross-tenant data leak.

--- R02 ---
file: src/billing/charge.ts
lines: 6-13
header: Lock leak on error
content:
The `release()` call is no longer in a `finally` block. If `balances.get()` or `gateway.charge()` throws, the lock for that account is never released, permanently blocking all subsequent charges for that account.

--- R03 ---
file: src/billing/charge.ts
lines: 11
header: Possible Bug
content:
The `release()` function is called before the `gateway.charge()` promise is resolved. This can lead to the lock being released prematurely, potentially causing race conditions or inconsistent state if the charge operation fails or takes longer than expected.

--- R04 ---
file: src/jobs/cleanup.ts
lines: 7-8
header: Possible Bug
content:
The SQL query uses `OR` without parentheses, which may lead to incorrect filtering. The condition `expires_at < now() OR revoked_at IS NOT NULL` will match sessions where either condition is true, but the original intent might have been to match sessions where both conditions are true (i.e., `expires_at < now() AND revoked_at IS NOT NULL`). Clarify the logic to ensure it matches the intended behavior.

--- R05 ---
file: src/jobs/cleanup.ts
lines: 7-8
header: Cross-Tenant Data Loss
content:
SQL `AND` binds tighter than `OR`, so the predicate is parsed as `(tenant_id = $1 AND expires_at < now()) OR revoked_at IS NOT NULL`. Every revoked session of every tenant is deleted on each run, regardless of the `tenantId` argument. Parenthesize the OR condition.

--- R06 ---
file: src/billing/charge.ts
lines: 6-13
header: Lock Leak
content:
The `try/finally` around the charge was removed, so `release()` is skipped whenever `balances.get` rejects or `gateway.charge` throws (including the "account frozen" path). The lock for `accountId` is then held forever and all subsequent charges for that account block on `locks.acquire`. Restore the `finally` block.

--- R07 ---
file: src/http/client.ts
lines: 8
header: Cannot disable retries
content:
The comment states that `retries: 0` disables retries for non-idempotent calls, but `options.retries || 3` treats `0` as falsy and falls back to `3`. Setting `retries: 0` silently retries three times, which can cause duplicate side-effects (e.g. double charges).

--- R08 ---
file: src/documents/download.ts
lines: 11
header: Security: Missing await
content:
`canAccess` is an async function returning a `Promise<boolean>`, but the result is not awaited. A Promise is always truthy, so `!canAccess(req.user, doc)` is always `false`, and the 403 check is effectively bypassed. Any authenticated user can download any document regardless of ownership or share status.

--- R09 ---
file: src/billing/charge.ts
lines: 11-13
header: Resource Leak
content:
The lock release is called after gateway.charge without a try/finally block. If gateway.charge throws an error, the lock will never be released, causing deadlocks for other operations on the same account.

--- R10 ---
file: src/jobs/cleanup.ts
lines: 5-8
header: SQL operator precedence
content:
`AND` binds tighter than `OR`, so the query is parsed as `(tenant_id = $1 AND expires_at < now()) OR (revoked_at IS NOT NULL)`. The second branch has no tenant filter, so this deletes revoked sessions for every tenant, not just the one passed in.

--- R11 ---
file: src/http/client.ts
lines: 8
header: Behavior Change Bug
content:
Changed from nullish coalescing (??) to logical OR (||) for retries default. With ||, passing retries: 0 will incorrectly default to 3 instead of using the intended value of 0 (which disables retries per the comment).

--- R12 ---
file: src/documents/download.ts
lines: 11
header: Broken Access Control
content:
`canAccess` is an async function, so it returns a Promise. `!canAccess(...)` is always false because a Promise object is always truthy, meaning the 403 branch never executes. Any authenticated user can download any document by ID, including documents owned by other users. The `await` is required.

--- R13 ---
file: src/jobs/cleanup.ts
lines: 7-8
header: SQL Operator Precedence Bug
content:
The OR clause is not parenthesized with the AND clause. Due to SQL operator precedence, the query deletes ALL revoked sessions across all tenants, not just the current tenant's sessions. The condition is parsed as (tenant_id = $1 AND expires_at < now()) OR revoked_at IS NOT NULL.

--- R14 ---
file: src/reports/summary.ts
lines: 5
header: Cache Key Leak
content:
The cache key only contains `month`, not `tenantId`, while the query result is scoped to a single tenant. The first tenant to request a given month populates the cache, and every other tenant requesting the same month gets that tenant's invoice totals back from Redis. Include the tenant in the key.

--- R15 ---
file: app/importer.py
lines: 11-12
header: Indentation Error
content:
The log.info and return statements have incorrect indentation (4 spaces instead of 8), placing them outside the with block. This causes a syntax error and the rows variable would be undefined when referenced in the log statement.

--- R16 ---
file: src/http/client.ts
lines: 8
header: Possible Bug
content:
The `retries` option is set to `options.retries || 3`, which means if `retries` is explicitly set to `0`, it will default to `3`. This contradicts the comment that states `0 disables retries`. The logic should use the nullish coalescing operator (`??`) to respect explicit `0` values.

--- R17 ---
file: src/http/client.ts
lines: 8
header: Retry Override Ignored
content:
Using `||` makes an explicit `retries: 0` fall back to 3, which directly contradicts the new doc comment stating that 0 disables retries for non-idempotent calls. Callers passing 0 for a POST/charge request will silently retry up to 3 times and can duplicate the operation. Use `??` instead.

=== END OF REMARKS ===
