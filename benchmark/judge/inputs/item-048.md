# Judge input item-048

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-048.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (8) ===

--- R01 ---
file: src/jobs/cleanup.ts
lines: 5-8
header: SQL Injection Risk
content:
The SQL query uses string interpolation for the WHERE clause conditions, which could expose the application to SQL injection if `tenantId` is not properly sanitized. While the parameterized query for `tenantId` is safe, the added conditions (`expires_at < now()` and `revoked_at IS NOT NULL`) are concatenated directly into the query string. This could lead to SQL injection if these conditions are dynamically generated or if the query structure is modified in the future.

--- R02 ---
file: src/jobs/cleanup.ts
lines: 7-8
header: Cross-tenant Deletion
content:
`AND` binds tighter than `OR`, so the condition is evaluated as `(tenant_id = $1 AND expires_at < now()) OR revoked_at IS NOT NULL`. Any call to `purgeExpired` for one tenant also deletes the revoked sessions of every other tenant. Parenthesize the two session-state conditions so the tenant filter applies to both.

--- R03 ---
file: src/jobs/cleanup.ts
lines: 5-8
header: SQL Precedence Bug
content:
Due to SQL operator precedence, `AND` binds tighter than `OR`, so the query is evaluated as `(tenant_id = $1 AND expires_at < now()) OR (revoked_at IS NOT NULL)`. This means the `DELETE` will remove **all** sessions where `revoked_at IS NOT NULL` across **every** tenant, not just the one passed as `tenantId`. Any revoked session in any tenant will be purged regardless of the `tenantId` parameter. Parentheses are needed to group the two conditions under the `tenant_id` filter.

--- R04 ---
file: src/jobs/cleanup.ts
lines: 5-8
header: SQL Operator Precedence Bug
content:
The new WHERE clause `tenant_id = $1 AND expires_at < now() OR revoked_at IS NOT NULL` has incorrect operator precedence. Due to SQL's AND/OR precedence rules, this is parsed as `(tenant_id = $1 AND expires_at < now()) OR revoked_at IS NOT NULL`, which will delete ALL revoked sessions across ALL tenants, not just revoked sessions for the specified tenant. This could cause data loss for other tenants.

--- R05 ---
file: src/jobs/cleanup.ts
lines: 7-8
header: SQL Precedence Bug
content:
`AND` binds tighter than `OR` in SQL, so the predicate is parsed as
`(tenant_id = $1 AND expires_at < now()) OR (revoked_at IS NOT NULL)`.
Any revoked session in the database will be deleted regardless of tenant,
so running `purgeExpired` for one tenant wipes revoked sessions belonging to
all other tenants. This is a cross-tenant data-loss bug triggered on the first
run after any session is revoked. Wrap the two conditions in parentheses so the
tenant filter applies to both.

--- R06 ---
file: src/jobs/cleanup.ts
lines: 5-8
header: Cross-tenant session deletion
content:
The new WHERE clause is parsed as `(tenant_id = $1 AND expires_at < now()) OR (revoked_at IS NOT NULL)` because AND binds tighter than OR. As a result, any session with a non-null revoked_at is deleted regardless of tenant_id, wiping revoked sessions belonging to other tenants. Wrap the OR condition in parentheses so the tenant filter applies to both branches.

--- R07 ---
file: src/jobs/cleanup.ts
lines: 7-8
header: Cross-tenant Deletion
content:
`AND` binds tighter than `OR`, so the condition evaluates as `(tenant_id = $1 AND expires_at < now()) OR revoked_at IS NOT NULL`. Any call to `purgeExpired` for one tenant also deletes the revoked sessions of every tenant. Parentheses are needed to keep the tenant filter applied to both conditions.

--- R08 ---
file: src/jobs/cleanup.ts
lines: 7-8
header: SQL Precedence Bug
content:
Due to SQL operator precedence, `AND` binds tighter than `OR`, so the query is interpreted as `(tenant_id = $1 AND expires_at < now()) OR (revoked_at IS NOT NULL)`. The `OR revoked_at IS NOT NULL` clause is not scoped to the tenant, meaning this will delete sessions belonging to **all** tenants where `revoked_at` is set, not just the target tenant. This is a cross-tenant data deletion bug. Parentheses are needed around the `OR` condition to scope it to the tenant filter.

=== END OF REMARKS ===
