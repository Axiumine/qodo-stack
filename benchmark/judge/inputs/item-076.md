# Judge input item-076

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-076.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (37) ===

--- R01 ---
file: src/jobs/cleanup.ts
lines: 4-10
header: SQL precedence deletes other tenants' sessions
content:
`WHERE tenant_id = $1 AND expires_at < now() OR revoked_at IS NOT NULL` parses as `(tenant_id = $1 AND expires_at < now()) OR (revoked_at IS NOT NULL)`. The second clause has no tenant filter, so purgeExpired deletes every revoked session across all tenants.

--- R02 ---
file: src/billing/charge.ts
lines: 5-13
header: Lock Leak on Error
content:
The old code used `try/finally` to guarantee `release()` is called. The new code calls `release()` only after `gateway.charge()` succeeds. If `balances.get()` or `gateway.charge()` throws, the lock is never released, permanently blocking all subsequent charges for that account.

--- R03 ---
file: src/jobs/cleanup.ts
lines: 4-10
header: SQL Injection / Data Loss
content:
Operator precedence bug in WHERE clause. Due to AND having higher precedence than OR, the query deletes ALL revoked sessions across all tenants, not just the current tenant's sessions.

--- R04 ---
file: src/jobs/cleanup.ts
lines: 7-8
header: Cross-Tenant Deletion
content:
`AND` binds tighter than `OR`, so the condition is evaluated as `(tenant_id = $1 AND expires_at < now()) OR revoked_at IS NOT NULL`. Purging one tenant therefore deletes the revoked sessions of every tenant.

--- R05 ---
file: src/jobs/cleanup.ts
lines: 7-8
header: SQL Precedence
content:
`AND` binds tighter than `OR`, so the predicate is parsed as `(tenant_id = $1 AND expires_at < now()) OR revoked_at IS NOT NULL`. The second branch has no tenant filter, so this DELETE removes revoked sessions belonging to every tenant, not just the one passed in.

--- R06 ---
file: src/jobs/cleanup.ts
lines: 5-8
header: SQL Precedence Bug
content:
Due to SQL operator precedence, `AND` binds tighter than `OR`, so the WHERE clause is interpreted as `(tenant_id = $1 AND expires_at < now()) OR (revoked_at IS NOT NULL)`. This means the query will delete sessions from *all* tenants where `revoked_at IS NOT NULL`, not just the target tenant. This is a cross-tenant data deletion bug.

--- R07 ---
file: src/billing/charge.ts
lines: 6-13
header: Lock leak on error paths
content:
The lock acquired at the top is only released on the happy path. If the account is frozen, the throw at the frozen check skips release(), and if gateway.charge rejects, release() is also skipped, leaving the account lock held indefinitely. The previous try/finally structure handled this; it was removed.

--- R08 ---
file: src/jobs/cleanup.ts
lines: 7-8
header: SQL Injection Risk
content:
The SQL query uses string concatenation for the `expires_at` condition, which could expose the application to SQL injection if `tenantId` is not properly sanitized. The query should use parameterized queries for all dynamic values.

--- R09 ---
file: src/jobs/cleanup.ts
lines: 7-8
header: Data Loss
content:
`AND` binds more tightly than `OR`, so the condition means "(this tenant and expired) or revoked". Purging one tenant therefore deletes the revoked sessions of every tenant.

--- R10 ---
file: src/http/client.ts
lines: 8
header: Retries Cannot Be Disabled
content:
`options.retries || 3` evaluates `0` as falsy, so setting `retries: 0` (documented as "disables retries") still results in 3 retries. The old code used `??` which correctly preserves `0`. Non-idempotent calls that opt out of retries will still be retried, potentially causing duplicate side-effects.

--- R11 ---
file: src/reports/summary.ts
lines: 5
header: Cross-Tenant Cache Leak
content:
The Redis cache key is `summary:${month}` and does not include `tenantId`. Two different tenants requesting the same month will share the same key, so the second tenant receives the first tenant's invoice data. The key should incorporate the tenant identifier.

--- R12 ---
file: src/http/client.ts
lines: 8
header: Retries Not Disableable
content:
The comment states "0 disables retries", but `options.retries || 3` treats `0` as falsy and falls back to `3`. A caller passing `retries: 0` to avoid retrying a non-idempotent POST will still get 3 retries. Should use `??` (nullish coalescing) instead.

--- R13 ---
file: src/billing/charge.ts
lines: 5-13
header: Resource Leak
content:
The try-finally block was removed, so if gateway.charge() throws an error, the lock won't be released. This causes deadlocks when charging fails.

--- R14 ---
file: src/reports/summary.ts
lines: 5
header: Cache Key Missing Tenant
content:
The Redis cache key is `summary:${month}` without including `tenantId`. Two different tenants requesting the same month will share the same cache entry, so the second tenant receives the first tenant's invoice summary. This is a cross-tenant data leak.

--- R15 ---
file: src/jobs/cleanup.ts
lines: 5-8
header: SQL Precedence Bug
content:
Due to SQL operator precedence, `AND` binds tighter than `OR`, so the query is interpreted as `(tenant_id = $1 AND expires_at < now()) OR (revoked_at IS NOT NULL)`. This means it deletes sessions with `revoked_at IS NOT NULL` across ALL tenants, not just the target tenant. This is a cross-tenant data deletion bug.

--- R16 ---
file: src/reports/summary.ts
lines: 5
header: Cross-tenant cache key
content:
The cache key is `summary:${month}` with no tenantId, so one tenant's summary is served to another tenant for the same month. The cached rows are returned without any tenant scoping, leaking another tenant's invoice totals.

--- R17 ---
file: src/documents/permissions.ts
lines: 8-9
header: Possible Bug
content:
`share !== null` only guards against a literal `null`. If `findShare` resolves to `undefined` when no share row exists (the common result of `rows[0]` on an empty result set), the comparison is true and access is granted to non-owners.

--- R18 ---
file: src/documents/download.ts
lines: 11
header: Missing Await
content:
`canAccess` is an async function returning `Promise<boolean>`. The `!` operator on a Promise is always `false` (a Promise is always truthy), so the 403 branch is never reached. Any user can download any document regardless of ownership or share status. The `await` is missing.

--- R19 ---
file: src/http/client.ts
lines: 8
header: Logic Bug
content:
Changed retries default from ?? to ||, which treats 0 as falsy. If retries is explicitly set to 0, it will now default to 3 instead of honoring the 0 value.

--- R20 ---
file: src/http/client.ts
lines: 10
header: Possible Bug
content:
The loop condition `attempt <= retries` will cause the loop to run one extra time beyond the intended retry count. For example, if `retries` is 3, the loop will run 4 times (attempts 0, 1, 2, 3). This could lead to unexpected behavior or additional unnecessary requests.

--- R21 ---
file: src/billing/charge.ts
lines: 7-13
header: Lock Leak
content:
Removing `try/finally` means `release()` is skipped when the account is frozen, or when `balances.get` or `gateway.charge` throws. The account's lock then stays held, which can block later charges for that account.

--- R22 ---
file: src/billing/charge.ts
lines: 7-13
header: Lock Leak
content:
The lock acquired at the top is only released on the success path. If `balances.get` rejects, the account is frozen, or `gateway.charge` fails, the function throws before `release()` runs and the lock for that `accountId` is never freed, permanently blocking further charges for that account.

--- R23 ---
file: src/http/client.ts
lines: 8
header: Retry Bug
content:
`options.retries || 3` turns an explicit `0` into `3`. Callers that disable retries for non-idempotent requests, such as a `POST`, can have the request sent up to four times when responses are not OK, duplicating side effects.

--- R24 ---
file: src/reports/summary.ts
lines: 5
header: Cross-Tenant Leak
content:
The cache key only contains the month, not the tenant. The first tenant to request a month populates `summary:<month>` with its own aggregated rows, and every other tenant requesting the same month gets those rows back from Redis instead of their own data.

--- R25 ---
file: src/reports/summary.ts
lines: 5
header: Tenant Data Leak
content:
The cache key contains only `month`, while the query is filtered by `tenantId`. After one tenant's summary is cached, any other tenant requesting the same month within the hour receives the first tenant's invoice totals.

--- R26 ---
file: src/documents/download.ts
lines: 11
header: Permission Check Bypassed
content:
`canAccess` is an async function returning `Promise<boolean>`, but it is called without `await`. The `if (!canAccess(req.user, doc))` check tests the truthiness of a Promise object, which is always truthy, so the 403 branch is never reached. Any user can download any document regardless of ownership or sharing.

--- R27 ---
file: src/documents/download.ts
lines: 11
header: Auth Bypass
content:
`canAccess` is an async function, so it returns a Promise. `!canAccess(...)` is always false because a Promise object is always truthy, meaning the 403 branch never executes and any authenticated user can download any document by id. The `await` is missing.

--- R28 ---
file: src/http/client.ts
lines: 8
header: retries: 0 ignored
content:
`options.retries || 3` treats 0 as falsy, so the documented '0 disables retries' behavior never happens; a caller passing retries: 0 still gets 3 retries, which is unsafe for non-idempotent calls.

--- R29 ---
file: src/documents/download.ts
lines: 11
header: Missing await on canAccess
content:
canAccess is async and returns a Promise, which is always truthy, so `!canAccess(...)` is always false and the 403 branch is dead code. Any user with a valid document id can download a document they should not have access to.

--- R30 ---
file: src/http/client.ts
lines: 8
header: Retry Default
content:
`options.retries || 3` treats an explicit `0` as falsy and falls back to 3 retries, contradicting the new comment that says 0 disables retries. Callers that pass `retries: 0` for non-idempotent calls (e.g. POST payments) will still retry up to 3 times on any non-ok response, risking duplicate side effects.

--- R31 ---
file: src/billing/charge.ts
lines: 11-13
header: Possible Bug
content:
The new code does not handle the case where the `gateway.charge` call fails. If an error occurs, the lock will not be released, leading to a deadlock. The `release()` call should be moved inside a `finally` block or the entire operation should be wrapped in a try-finally block.

--- R32 ---
file: src/documents/download.ts
lines: 11
header: Authorization Bypass
content:
`canAccess` is async, but its result is not awaited. The returned Promise is always truthy, so `!canAccess(...)` is always false and the 403 branch never runs. Any request that reaches this handler with an existing document ID can download it, regardless of ownership or sharing.

--- R33 ---
file: src/billing/charge.ts
lines: 6-13
header: Lock Leak on Error
content:
The old code used `try/finally` to guarantee `release()` is called. The new code calls `release()` only after `gateway.charge()` succeeds. If `gateway.charge()` (or the balance check) throws, the lock is never released, causing a permanent lock leak for that account and blocking all subsequent charges.

--- R34 ---
file: src/documents/download.ts
lines: 11
header: Authorization Bypass
content:
`canAccess` is async but is not awaited. `!canAccess(...)` negates a Promise and is always false, so the 403 branch never runs. Any user who reaches this handler can download any existing document by its ID.

--- R35 ---
file: src/reports/summary.ts
lines: 5
header: Cross-Tenant Leak
content:
The cache key contains only `month`, not `tenantId`. After one tenant requests a month's summary, other tenants requesting that month within the hour receive the first tenant's invoice totals.

--- R36 ---
file: src/billing/charge.ts
lines: 7-13
header: Lock Leak
content:
Removing the `try/finally` means `release()` runs only on success. A frozen account, or an error from `balances.get` or `gateway.charge`, leaves the account lock held, which can block later charges for that account.

--- R37 ---
file: src/http/client.ts
lines: 8
header: Retry Regression
content:
`||` treats `retries: 0` as unset and replaces it with 3. Callers that disable retries for non-idempotent requests, such as a `POST`, can now have the request sent up to four times when responses are not OK, possibly duplicating side effects.

=== END OF REMARKS ===
