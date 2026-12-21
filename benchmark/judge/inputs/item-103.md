# Judge input item-103

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-103.json. Use only this file and the rubric.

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
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: src/jobs/cleanup.ts
lines: 5-8
header: Cross-tenant deletion
content:
The added condition uses `OR` without parentheses, so SQL precedence makes it `tenant_id = $1 AND expires_at < now() OR revoked_at IS NOT NULL`. This can delete revoked sessions for any tenant, not only the supplied `tenantId`, causing cross-tenant data loss.

--- R02 ---
file: src/jobs/cleanup.ts
lines: 7-8
header: Precedence bug
content:
The WHERE clause mixes AND and OR without parentheses, so the database
evaluates it as (tenant_id = $1 AND expires_at < now()) OR (revoked_at IS
NOT NULL). Any session with a non-null revoked_at is deleted regardless of
tenant, so purgeExpired for one tenant removes sessions belonging to every
other tenant. Trigger: run purgeExpired for any tenant while revoked
sessions from other tenants exist in the database; all of those sessions
are deleted, breaking tenant isolation.

--- R03 ---
file: src/jobs/cleanup.ts
lines: 7-8
header: Cross-Tenant Delete
content:
SQL `AND` binds tighter than `OR`, so the predicate parses as
`(tenant_id = $1 AND expires_at < now()) OR (revoked_at IS NOT NULL)`.
Any session that has been revoked is therefore deleted regardless of tenant,
so running `purgeExpired` for one tenant wipes revoked sessions of every other
tenant. Wrap the two conditions in parentheses so the tenant filter still applies.

--- R04 ---
file: src/jobs/cleanup.ts
lines: 5-8
header: SQL Operator Precedence Bug
content:
The WHERE clause has incorrect operator precedence. Due to AND binding tighter than OR, the query deletes ALL revoked sessions across all tenants, not just revoked sessions for the specified tenant. This could cause unintended data loss.

--- R05 ---
file: src/jobs/cleanup.ts
lines: 5-8
header: SQL Injection Risk
content:
The SQL query uses string concatenation for the WHERE clause, which could be vulnerable to SQL injection if `tenantId` is not properly sanitized. While the code uses parameterized queries, the dynamic construction of the WHERE clause with `OR` could still pose risks if not handled correctly.

=== END OF REMARKS ===
