# Judge input item-099

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-099.json. Use only this file and the rubric.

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


## File: 'src/customers/repository.ts'

@@ -1,8 +1,8 @@ 
__new hunk__
1  import { db } from '../db'
2 +import { Contact, Customer, CustomerFilters, Page } from './types'
3  
4 +const CONTACT_SORT_COLUMNS: Record<string, string> = {
5    name: 'c.full_name',
6    email: 'c.email',
7    created: 'c.created_at',
8  }
__old hunk__
 import { db } from '../db'
-import { Contact, Page } from './types'
 
-const SORT_COLUMNS: Record<string, string> = {
   name: 'c.full_name',
   email: 'c.email',
   created: 'c.created_at',
 }

@@ -10,12 +10,12 @@ 
__new hunk__
10  export async function listContacts(
11    orgId: string,
12    sort: string,
13    dir: 'ASC' | 'DESC',
14    limit: number,
15    offset: number,
16  ): Promise<Page<Contact>> {
17 +  const column = CONTACT_SORT_COLUMNS[sort] ?? CONTACT_SORT_COLUMNS.created
18    const { rows } = await db.query(
19      `SELECT c.id, c.org_id AS "orgId", c.full_name AS "fullName", c.email, c.created_at AS "createdAt"
20         FROM contacts c
21        WHERE c.org_id = $1
__old hunk__
 export async function listContacts(
   orgId: string,
   sort: string,
   dir: 'ASC' | 'DESC',
   limit: number,
   offset: number,
 ): Promise<Page<Contact>> {
-  const column = SORT_COLUMNS[sort] ?? SORT_COLUMNS.created
   const { rows } = await db.query(
     `SELECT c.id, c.org_id AS "orgId", c.full_name AS "fullName", c.email, c.created_at AS "createdAt"
        FROM contacts c
       WHERE c.org_id = $1

@@ -22,7 +22,47 @@ export async function listContacts(
__new hunk__
22        ORDER BY ${column} ${dir}
23        LIMIT $2 OFFSET $3`,
24      [orgId, limit, offset],
25    )
26    const { rows: totals } = await db.query('SELECT count(*)::int AS n FROM contacts WHERE org_id = $1', [orgId])
27    return { items: rows, total: totals[0].n }
28  }
29 +
30 +function customerWhere(orgId: string, filters: CustomerFilters) {
31 +  const clauses = ['c.org_id = $1']
32 +  const params: unknown[] = [orgId]
33 +  if (filters.q) {
34 +    params.push(`%${filters.q}%`)
35 +    clauses.push(`c.name ILIKE $${params.length}`)
36 +  }
37 +  if (filters.segment) {
38 +    params.push(filters.segment)
39 +    clauses.push(`c.segment = $${params.length}`)
40 +  }
41 +  if (filters.country) {
42 +    params.push(filters.country)
43 +    clauses.push(`c.country = $${params.length}`)
44 +  }
45 +  return { where: clauses.join(' AND '), params }
46 +}
47 +
48 +export async function listCustomers(
49 +  orgId: string,
50 +  filters: CustomerFilters,
51 +  sort: string,
52 +  dir: 'ASC' | 'DESC',
53 +  limit: number,
54 +  offset: number,
55 +): Promise<Page<Customer>> {
56 +  const { where, params } = customerWhere(orgId, filters)
57 +  const { rows } = await db.query(
58 +    `SELECT c.id, c.org_id AS "orgId", c.name, c.segment, c.country,
59 +            c.lifetime_value_cents AS "lifetimeValueCents", c.created_at AS "createdAt"
60 +       FROM customers c
61 +      WHERE ${where}
62 +      ORDER BY ${sort} ${dir}
63 +      LIMIT $${params.length + 1} OFFSET $${params.length + 2}`,
64 +    [...params, limit, offset],
65 +  )
66 +  const { rows: totals } = await db.query(`SELECT count(*)::int AS n FROM customers c WHERE ${where}`, params)
67 +  return { items: rows, total: totals[0].n }
68 +}


## File: 'src/customers/routes.ts'

@@ -1,15 +1,37 @@ 
__new hunk__
1  import { Router } from 'express'
2  import { requireAuth } from '../auth/middleware'
3 +import { listContacts, listCustomers } from './repository'
4 +import { toCustomerDto } from './serialize'
5 +import { CustomerFilters } from './types'
6  
7  export const customers = Router()
8  
9  const MAX_PAGE_SIZE = 100
10  
11 +function pageParams(query: Record<string, unknown>) {
12 +  const limit = Math.min(Number(query.limit) || 25, MAX_PAGE_SIZE)
13 +  const offset = Math.max(Number(query.offset) || 0, 0)
14 +  return { limit, offset }
15 +}
16 +
17  customers.get('/contacts', requireAuth, async (req, res) => {
18    const sort = typeof req.query.sort === 'string' ? req.query.sort : 'created'
19    const dir = req.query.dir === 'asc' ? 'ASC' : 'DESC'
20 +  const { limit, offset } = pageParams(req.query)
21    res.json(await listContacts(req.user.orgId, sort, dir, limit, offset))
22  })
23 +
24 +customers.get('/customers', requireAuth, async (req, res) => {
25 +  const sort = typeof req.query.sort === 'string' ? req.query.sort : 'c.created_at'
26 +  const dir = req.query.dir === 'asc' ? 'ASC' : 'DESC'
27 +  const { limit, offset } = pageParams(req.query)
28 +  const filters: CustomerFilters = {
29 +    q: typeof req.query.q === 'string' ? req.query.q.trim() : undefined,
30 +    segment: ['smb', 'mid', 'enterprise'].includes(String(req.query.segment))
31 +      ? (req.query.segment as CustomerFilters['segment'])
32 +      : undefined,
33 +    country: typeof req.query.country === 'string' ? req.query.country.toUpperCase() : undefined,
34 +  }
35 +  const page = await listCustomers(req.user.orgId, filters, sort, dir, limit, offset)
36 +  res.json({ items: page.items.map(toCustomerDto), total: page.total })
37 +})
__old hunk__
 import { Router } from 'express'
 import { requireAuth } from '../auth/middleware'
-import { listContacts } from './repository'
 
 export const customers = Router()
 
 const MAX_PAGE_SIZE = 100
 
 customers.get('/contacts', requireAuth, async (req, res) => {
   const sort = typeof req.query.sort === 'string' ? req.query.sort : 'created'
   const dir = req.query.dir === 'asc' ? 'ASC' : 'DESC'
-  const limit = Math.min(Number(req.query.limit) || 25, MAX_PAGE_SIZE)
-  const offset = Math.max(Number(req.query.offset) || 0, 0)
   res.json(await listContacts(req.user.orgId, sort, dir, limit, offset))
 })


## File: 'src/customers/serialize.ts'

@@ -0,0 +1,21 @@
__new hunk__
1 +import { Customer } from './types'
2 +
3 +export interface CustomerDto {
4 +  id: string
5 +  name: string
6 +  segment: Customer['segment']
7 +  country: string
8 +  lifetimeValue: { amountCents: number; currency: 'EUR' }
9 +  createdAt: string
10 +}
11 +
12 +export function toCustomerDto(customer: Customer): CustomerDto {
13 +  return {
14 +    id: customer.id,
15 +    name: customer.name,
16 +    segment: customer.segment,
17 +    country: customer.country,
18 +    lifetimeValue: { amountCents: customer.lifetimeValueCents, currency: 'EUR' },
19 +    createdAt: new Date(customer.createdAt).toISOString(),
20 +  }
21 +}


## File: 'src/customers/types.ts'

@@ -1,12 +1,28 @@ 
__new hunk__
1  export interface Contact {
2    id: string
3    orgId: string
4    fullName: string
5    email: string
6    createdAt: string
7  }
8  
9 +export interface Customer {
10 +  id: string
11 +  orgId: string
12 +  name: string
13 +  segment: 'smb' | 'mid' | 'enterprise'
14 +  country: string
15 +  lifetimeValueCents: number
16 +  createdAt: string
17 +}
18 +
19 +export interface CustomerFilters {
20 +  q?: string
21 +  segment?: Customer['segment']
22 +  country?: string
23 +}
24 +
25  export interface Page<T> {
26    items: T[]
27    total: number
28  }


## File: 'test/customers/list.test.ts'

@@ -0,0 +1,50 @@
__new hunk__
1 +import { beforeEach, describe, expect, it } from 'vitest'
2 +import request from 'supertest'
3 +import { app } from '../../src/app'
4 +import { resetDatabase, seedCustomer, seedOrg, tokenFor } from '../helpers'
5 +
6 +describe('GET /customers', () => {
7 +  let token: string
8 +
9 +  beforeEach(async () => {
10 +    await resetDatabase()
11 +    const org = await seedOrg({ plan: 'business' })
12 +    token = tokenFor(org.ownerId, org.id)
13 +    await seedCustomer(org.id, { name: 'Acme Spa', segment: 'enterprise', country: 'IT' })
14 +    await seedCustomer(org.id, { name: 'Bolt Srl', segment: 'smb', country: 'IT' })
15 +    await seedCustomer(org.id, { name: 'Cobalt GmbH', segment: 'mid', country: 'DE' })
16 +  })
17 +
18 +  it('filters by country and segment', async () => {
19 +    const res = await request(app).get('/customers?country=it&segment=smb').set('Authorization', `Bearer ${token}`)
20 +
21 +    expect(res.status).toBe(200)
22 +    expect(res.body.items.map((c: { name: string }) => c.name)).toEqual(['Bolt Srl'])
23 +    expect(res.body.total).toBe(1)
24 +  })
25 +
26 +  it('searches by name', async () => {
27 +    const res = await request(app).get('/customers?q=co').set('Authorization', `Bearer ${token}`)
28 +
29 +    expect(res.body.items.map((c: { name: string }) => c.name)).toEqual(['Cobalt GmbH'])
30 +  })
31 +
32 +  it('sorts by creation date, newest first, by default', async () => {
33 +    const res = await request(app).get('/customers').set('Authorization', `Bearer ${token}`)
34 +
35 +    expect(res.body.items.map((c: { name: string }) => c.name)).toEqual(['Cobalt GmbH', 'Bolt Srl', 'Acme Spa'])
36 +  })
37 +
38 +  it('exposes the lifetime value as money', async () => {
39 +    const res = await request(app).get('/customers?limit=1').set('Authorization', `Bearer ${token}`)
40 +
41 +    expect(res.body.items[0].lifetimeValue).toEqual({ amountCents: 0, currency: 'EUR' })
42 +  })
43 +
44 +  it('caps the page size', async () => {
45 +    const res = await request(app).get('/customers?limit=5000').set('Authorization', `Bearer ${token}`)
46 +
47 +    expect(res.status).toBe(200)
48 +    expect(res.body.items.length).toBeLessThanOrEqual(100)
49 +  })
50 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (16) ===

--- R01 ---
file: src/customers/routes.ts
lines: 25
header: SQL Injection
content:
The `sort` query parameter is taken verbatim from the request and passed to `listCustomers`, where it is interpolated directly into the SQL string (`ORDER BY ${sort} ${dir}`). A request such as `GET /customers?sort=(SELECT ...)` or `?sort=c.id;DROP TABLE ...` lets an authenticated user inject arbitrary SQL. Unlike the contacts endpoint, which resolves the sort key through the `CONTACT_SORT_COLUMNS` allow-list, this path has no validation. Whitelist the sortable columns before calling the repository.

--- R02 ---
file: src/customers/routes.ts
lines: 12
header: Negative Limit
content:
`pageParams` only clamps the upper bound, so `?limit=-1` yields `limit = -1` (Math.min(-1, 100) === -1) and `?offset=-5` is clamped but a negative limit is forwarded to Postgres, which rejects `LIMIT -1` and turns the request into a 500. Clamp the lower bound to at least 1.

--- R03 ---
file: src/customers/repository.ts
lines: 33-36
header: Unescaped LIKE Wildcards
content:
The `q` filter is wrapped in `%...%` without escaping LIKE metacharacters. A search for `q=%` or `q=_` therefore matches every customer instead of a literal percent/underscore, and results are silently wrong rather than empty. Escape `\`, `%` and `_` in the user input before building the pattern (backslash is the default LIKE escape character in Postgres).

--- R04 ---
file: src/customers/repository.ts
lines: 62
header: SQL Injection
content:
The `sort` parameter is user-controlled (from `req.query.sort` in the route) and is interpolated directly into the SQL query via `ORDER BY ${sort} ${dir}` without any validation. An attacker can supply a malicious `sort` value (e.g., `1; DROP TABLE customers; --`) to inject arbitrary SQL. The existing `listContacts` function avoids this by validating `sort` against a `CONTACT_SORT_COLUMNS` whitelist, but `listCustomers` has no equivalent guard.

--- R05 ---
file: src/customers/repository.ts
lines: 33-36
header: Wildcard Injection
content:
The free-text `q` value is wrapped in `%...%` without escaping, so a search for `%` or `_` acts as a wildcard and matches every row (or unintended patterns). Escape `%`, `_` and `\` in the user input before building the ILIKE pattern if exact substring matching is intended.

--- R06 ---
file: src/customers/repository.ts
lines: 62
header: SQL Injection
content:
The `sort` parameter in `listCustomers` is directly interpolated into the SQL ORDER BY clause without validation. An attacker can inject malicious SQL by passing a crafted `sort` query parameter (e.g., `sort=id; DROP TABLE customers;--`). The `dir` parameter is safe as it's validated in routes.ts, but `sort` lacks any whitelist validation unlike the contacts endpoint which uses `CONTACT_SORT_COLUMNS`.

--- R07 ---
file: src/customers/repository.ts
lines: 56-62
header: SQL Injection
content:
`listCustomers` interpolates the `sort` argument directly into the `ORDER BY` clause. The route passes `req.query.sort` through unchanged (routes.ts defaults it to `'c.created_at'` but otherwise uses the raw string), so a request such as `GET /customers?sort=(CASE WHEN (SELECT 1) = 1 THEN c.name ELSE (SELECT id FROM pg_shadow) END)` injects arbitrary SQL. Unlike `listContacts`, which resolves the sort key through the `CONTACT_SORT_COLUMNS` whitelist, there is no validation here. Add a whitelist map (mirroring `CONTACT_SORT_COLUMNS`) and fall back to `created` for unknown keys.

--- R08 ---
file: src/customers/routes.ts
lines: 25
header: Missing sort whitelist
content:
The `/customers` route passes the raw `req.query.sort` string to `listCustomers` with a default of `'c.created_at'` (a raw column reference), whereas the `/contacts` route passes a key like `'created'` that is resolved through a whitelist map in the repository. The route should pass a logical key (e.g. `'created'`, `'name'`) and let the repository map it to a safe column, consistent with how `listContacts` handles sorting.

--- R09 ---
file: src/customers/repository.ts
lines: 62
header: SQL Injection via sort
content:
`sort` is interpolated directly into the ORDER BY clause in `listCustomers`. The route passes the raw `req.query.sort` value (default 'c.created_at') with no whitelist, unlike the contacts endpoint which maps through `CONTACT_SORT_COLUMNS`. A request like `/customers?sort=c.created_at, (SELECT ...)` or `?sort=1=1; DROP TABLE customers;--` can inject arbitrary SQL. Use a fixed allowlist of sort keys/columns and fall back to a safe default.

--- R10 ---
file: src/customers/routes.ts
lines: 25
header: Default Sort Column
content:
The default sort column for the `/customers` endpoint is hardcoded as `'c.created_at'`, which may not be a valid key in the `CONTACT_SORT_COLUMNS` map. This could lead to undefined behavior or errors if the column does not exist in the database.

--- R11 ---
file: src/customers/serialize.ts
lines: 19
header: Null Handling
content:
`new Date(customer.createdAt).toISOString()` throws a TypeError when `createdAt` is null/undefined (e.g. a row inserted without a timestamp), which would fail the whole list request rather than degrading gracefully. Guard against a missing value.

--- R12 ---
file: src/customers/repository.ts
lines: 62
header: SQL Injection
content:
The `sort` parameter is interpolated directly into the SQL `ORDER BY` clause without any whitelist validation. In `listContacts`, the sort key is mapped through `CONTACT_SORT_COLUMNS` to a safe column name, but `listCustomers` passes the raw user-supplied string straight into the query. An attacker can send a crafted `?sort=` value (e.g. `c.name; DROP TABLE customers;--`) to inject arbitrary SQL. The fix is to introduce a whitelist map for customer sort columns (similar to `CONTACT_SORT_COLUMNS`) and resolve the sort key through it before interpolation.

--- R13 ---
file: src/customers/repository.ts
lines: 56-67
header: SQL Injection
content:
The `listCustomers` function constructs SQL queries by directly interpolating user-controlled input (`sort` and `dir` parameters) into the SQL string. This makes the application vulnerable to SQL injection attacks. An attacker could manipulate these parameters to execute arbitrary SQL commands.

--- R14 ---
file: src/customers/routes.ts
lines: 12-13
header: Negative Limit
content:
`pageParams` only clamps the upper bound, so `GET /customers?limit=-1` yields `limit = -1`, which Postgres rejects with "LIMIT must not be negative". Since the handler is async and has no error forwarding, the request never gets a response. The same applies to the new `/customers` endpoint (the contacts endpoint had the same gap before the extraction). Clamp the lower bound to 1.

--- R15 ---
file: src/customers/repository.ts
lines: 48-68
header: Missing Sort Column Whitelist
content:
The `listCustomers` function lacks a whitelist for valid sort columns. Unlike `listContacts` which uses `CONTACT_SORT_COLUMNS` to validate sort parameters, `listCustomers` accepts any string for `sort`, enabling SQL injection attacks.

--- R16 ---
file: src/customers/routes.ts
lines: 12
header: Negative limit bypasses cap
content:
`Math.min(Number(query.limit) || 25, MAX_PAGE_SIZE)` has no lower bound. A request with `?limit=-1` yields `-1`, which passes through to `LIMIT $n` (Postgres treats a negative LIMIT as unlimited), bypassing the 100-row cap. Clamp the value to a minimum of 1.

=== END OF REMARKS ===
