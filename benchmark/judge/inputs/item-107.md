# Judge input item-107

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-107.json. Use only this file and the rubric.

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


## File: 'src/feed/cursor.ts'

@@ -0,0 +1,13 @@
__new hunk__
1 +/** Opaque pagination cursor handed to API clients. */
2 +export function encodeCursor(createdAt: string): string {
3 +  return Buffer.from(createdAt, 'utf8').toString('base64url')
4 +}
5 +
6 +export function decodeCursor(cursor: string): string | null {
7 +  try {
8 +    const value = Buffer.from(cursor, 'base64url').toString('utf8')
9 +    return Number.isNaN(Date.parse(value)) ? null : new Date(value).toISOString()
10 +  } catch {
11 +    return null
12 +  }
13 +}


## File: 'src/feed/import.ts'

@@ -5,17 +5,23 @@ 
__new hunk__
5  const CHUNK = 200
6  
7  /** Loads historic events exported from the old tool. */
8  export async function importActivities(items: NewActivity[]): Promise<number> {
9 +  const importedAt = new Date().toISOString()
10    let imported = 0
11 +  for (let start = 0; start < items.length; start += CHUNK) {
12 +    const chunk = items.slice(start, start + CHUNK)
13 +    const values: unknown[] = []
14 +    const tuples = chunk.map((item, index) => {
15 +      const base = index * 5
16 +      values.push(item.orgId, item.actorId, item.verb, item.target, importedAt)
17 +      return `($${base + 1}, $${base + 2}, $${base + 3}, $${base + 4}, $${base + 5})`
18 +    })
19      await db.query(
20 +      `INSERT INTO activities (org_id, actor_id, verb, target, created_at) VALUES ${tuples.join(', ')}`,
21 +      values,
22      )
23 +    imported += chunk.length
24 +    log.info({ imported, total: items.length }, 'activity import progress')
25    }
26    return imported
27  }
__old hunk__
 const CHUNK = 200
 
 /** Loads historic events exported from the old tool. */
 export async function importActivities(items: NewActivity[]): Promise<number> {
   let imported = 0
-  for (const item of items) {
     await db.query(
-      'INSERT INTO activities (org_id, actor_id, verb, target, created_at) VALUES ($1, $2, $3, $4, now())',
-      [item.orgId, item.actorId, item.verb, item.target],
     )
-    imported += 1
-    if (imported % CHUNK === 0) {
-      log.info({ imported }, 'activity import progress')
-    }
   }
   return imported
 }


## File: 'src/feed/repository.ts'

@@ -6,22 +6,24 @@ 
__new hunk__
6  export async function recordActivity(input: NewActivity): Promise<Activity> {
7    const { rows } = await db.query(
8      `INSERT INTO activities (org_id, actor_id, verb, target)
9       VALUES ($1, $2, $3, $4)
10       RETURNING ${COLUMNS}`,
11      [input.orgId, input.actorId, input.verb, input.target],
12    )
13    return rows[0]
14  }
15  
16 +export async function listActivity(orgId: string, before: string | null, limit: number): Promise<Activity[]> {
17 +  if (before === null) {
18 +    const { rows } = await db.query(
19 +      `SELECT ${COLUMNS} FROM activities WHERE org_id = $1 ORDER BY created_at DESC, id DESC LIMIT $2`,
20 +      [orgId, limit],
21 +    )
22 +    return rows
23 +  }
24    const { rows } = await db.query(
25 +    `SELECT ${COLUMNS} FROM activities WHERE org_id = $1 AND created_at < $2 ORDER BY created_at DESC, id DESC LIMIT $3`,
26 +    [orgId, before, limit],
27    )
28    return rows
29  }
__old hunk__
 export async function recordActivity(input: NewActivity): Promise<Activity> {
   const { rows } = await db.query(
     `INSERT INTO activities (org_id, actor_id, verb, target)
      VALUES ($1, $2, $3, $4)
      RETURNING ${COLUMNS}`,
     [input.orgId, input.actorId, input.verb, input.target],
   )
   return rows[0]
 }
 
-export async function listActivity(orgId: string, limit: number, offset: number): Promise<Activity[]> {
   const { rows } = await db.query(
-    `SELECT ${COLUMNS} FROM activities WHERE org_id = $1 ORDER BY created_at DESC, id DESC LIMIT $2 OFFSET $3`,
-    [orgId, limit, offset],
   )
   return rows
 }
-
-export async function countActivity(orgId: string): Promise<number> {
-  const { rows } = await db.query('SELECT count(*)::int AS n FROM activities WHERE org_id = $1', [orgId])
-  return rows[0].n
-}


## File: 'src/feed/routes.ts'

@@ -1,16 +1,22 @@ 
__new hunk__
1  import { Router } from 'express'
2  import { requireAuth } from '../auth/middleware'
3 +import { decodeCursor, encodeCursor } from './cursor'
4 +import { listActivity } from './repository'
5  
6  export const feed = Router()
7  
8  const PAGE_SIZE = 30
9  
10  feed.get('/feed', requireAuth, async (req, res) => {
11 +  let before: string | null = null
12 +  if (typeof req.query.cursor === 'string') {
13 +    before = decodeCursor(req.query.cursor)
14 +    if (before === null) {
15 +      return res.status(400).json({ error: 'invalid_cursor' })
16 +    }
17 +  }
18 +  const rows = await listActivity(req.user.orgId, before, PAGE_SIZE + 1)
19 +  const items = rows.slice(0, PAGE_SIZE)
20 +  const nextCursor = rows.length > PAGE_SIZE ? encodeCursor(items[items.length - 1].createdAt) : null
21 +  res.json({ items, nextCursor })
22  })
__old hunk__
 import { Router } from 'express'
 import { requireAuth } from '../auth/middleware'
-import { countActivity, listActivity } from './repository'
 
 export const feed = Router()
 
 const PAGE_SIZE = 30
 
 feed.get('/feed', requireAuth, async (req, res) => {
-  const page = Math.max(Number(req.query.page) || 1, 1)
-  const [items, total] = await Promise.all([
-    listActivity(req.user.orgId, PAGE_SIZE, (page - 1) * PAGE_SIZE),
-    countActivity(req.user.orgId),
-  ])
-  res.json({ items, total, page })
 })


## File: 'src/feed/types.ts'

@@ -1,13 +1,18 @@ 
__new hunk__
1  export interface Activity {
2    id: string
3    orgId: string
4    actorId: string
5    verb: string
6    target: string
7    createdAt: string
8  }
9  
10 +export interface FeedPage {
11 +  items: Activity[]
12 +  nextCursor: string | null
13 +}
14 +
15  export interface NewActivity {
16    orgId: string
17    actorId: string
18    verb: string


## File: 'test/feed/cursor.test.ts'

@@ -0,0 +1,58 @@
__new hunk__
1 +import { beforeEach, describe, expect, it } from 'vitest'
2 +import request from 'supertest'
3 +import { app } from '../../src/app'
4 +import { decodeCursor, encodeCursor } from '../../src/feed/cursor'
5 +import { resetDatabase, seedActivities, seedOrg, tokenFor } from '../helpers'
6 +
7 +describe('cursor', () => {
8 +  it('round-trips a timestamp', () => {
9 +    const at = '2026-03-01T10:15:30.000Z'
10 +    expect(decodeCursor(encodeCursor(at))).toBe(at)
11 +  })
12 +
13 +  it('rejects garbage', () => {
14 +    expect(decodeCursor('@@@')).toBeNull()
15 +    expect(decodeCursor(Buffer.from('yesterday-ish').toString('base64url'))).toBeNull()
16 +  })
17 +})
18 +
19 +describe('GET /feed', () => {
20 +  let token: string
21 +  let orgId: string
22 +
23 +  beforeEach(async () => {
24 +    await resetDatabase()
25 +    const org = await seedOrg({ plan: 'team' })
26 +    orgId = org.id
27 +    token = tokenFor(org.ownerId, org.id)
28 +  })
29 +
30 +  it('returns the newest items first and no cursor on the last page', async () => {
31 +    await seedActivities(orgId, 5)
32 +
33 +    const res = await request(app).get('/feed').set('Authorization', `Bearer ${token}`)
34 +
35 +    expect(res.status).toBe(200)
36 +    expect(res.body.items).toHaveLength(5)
37 +    expect(res.body.nextCursor).toBeNull()
38 +  })
39 +
40 +  it('pages through distinct timestamps without gaps', async () => {
41 +    await seedActivities(orgId, 65, { spreadSeconds: 1 })
42 +
43 +    const first = await request(app).get('/feed').set('Authorization', `Bearer ${token}`)
44 +    const second = await request(app).get(`/feed?cursor=${first.body.nextCursor}`).set('Authorization', `Bearer ${token}`)
45 +    const third = await request(app).get(`/feed?cursor=${second.body.nextCursor}`).set('Authorization', `Bearer ${token}`)
46 +
47 +    expect(first.body.items).toHaveLength(30)
48 +    expect(second.body.items).toHaveLength(30)
49 +    expect(third.body.items).toHaveLength(5)
50 +    expect(third.body.nextCursor).toBeNull()
51 +  })
52 +
53 +  it('refuses a malformed cursor', async () => {
54 +    const res = await request(app).get('/feed?cursor=nonsense').set('Authorization', `Bearer ${token}`)
55 +
56 +    expect(res.status).toBe(400)
57 +  })
58 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (14) ===

--- R01 ---
file: src/feed/repository.ts
lines: 25-26
header: Pagination gap on timestamp ties
content:
The cursor is derived solely from `created_at` (see routes.ts encoding the last item's `createdAt`), and the page query filters with `created_at < $2`. Any rows sharing the same `created_at` as the boundary item are silently skipped on the next page — e.g., 31+ rows inserted in the same millisecond (or imported with a shared timestamp) will lose rows between pages. The `id DESC` tiebreaker in ORDER BY is not reflected in the cursor, so the ordering is not stable across pages. The cursor should carry the full (created_at, id) position, or the query should use a tuple comparison.

--- R02 ---
file: src/feed/repository.ts
lines: 24-27
header: Cursor Drops Tied Rows
content:
The keyset filter only compares `created_at`, while the ordering is `created_at DESC, id DESC`. Any rows sharing the same `created_at` as the last row of a page are silently skipped, because `created_at < $2` excludes them even though they sort after the cursor. This is realistic whenever several activities are written in the same transaction/batch (see the import path) or when two events land in the same millisecond. The added test only covers `spreadSeconds: 1`, so it does not exercise this case. Use a row-value comparison on both columns, e.g. `WHERE org_id = $1 AND (created_at, id) < ($2, $3)`, and carry the id in the cursor.

--- R03 ---
file: src/feed/repository.ts
lines: 24-28
header: Pagination Bug
content:
The listActivity function uses only created_at for cursor-based pagination filtering. When multiple items share the same created_at timestamp, items can be skipped or duplicated across pages. The SQL query orders by created_at DESC, id DESC but filters using only created_at < $2, missing the id component needed for stable pagination with non-unique values.

--- R04 ---
file: src/feed/cursor.ts
lines: 9
header: Precision Loss
content:
`new Date(value).toISOString()` truncates the decoded timestamp to milliseconds. Postgres `timestamptz` stores microsecond precision, so a cursor built from a row such as `2026-03-01T10:15:30.123456Z` decodes to `2026-03-01T10:15:30.123Z`; the next page's `created_at < $2` predicate then drops every row whose timestamp falls between the truncated value and the original. Returning the decoded string unchanged (after validating that it parses) keeps the full precision.

--- R05 ---
file: src/feed/import.ts
lines: 9-16
header: Shared Timestamp
content:
`importedAt` is computed once, so every imported row now gets an identical `created_at`, whereas the previous query used `now()` per row. Combined with the new `created_at < cursor` pagination, a bulk import produces a large block of rows with the same timestamp: the first page returns 30 of them and every subsequent page skips the rest of that block entirely. It also discards the original event time if `NewActivity` ever carries one.

--- R06 ---
file: src/feed/cursor.ts
lines: 6-12
header: Possible Bug
content:
The `decodeCursor` function may return `null` for valid timestamps that are not in ISO 8601 format. This could lead to unexpected behavior when decoding cursors that were encoded from non-standard timestamp formats.

--- R07 ---
file: src/feed/import.ts
lines: 11-25
header: Partial Import
content:
The chunked inserts run as separate statements with no surrounding transaction. If any chunk fails (constraint violation, connection drop), the earlier chunks are already committed and the function throws, leaving the database partially populated with no record of how far it got; a retry would then duplicate the already-inserted rows. Wrapping the loop in a transaction (or recording the last successfully imported offset) would make the import recoverable.

--- R08 ---
file: src/feed/repository.ts
lines: 24-28
header: Cursor skips rows with equal created_at
content:
Cursor pagination filters with `created_at < cursor` while results are ordered by `created_at DESC, id DESC`. Rows whose created_at equals the cursor value are excluded by the predicate and never returned, even though the id tiebreaker places them directly after the page boundary. This PR guarantees such ties: `importActivities` inserts an entire chunk under a single `importedAt` timestamp, so every imported activity shares one created_at. After importing a batch, feed pages silently drop all but the first page of those activities. The added paging test spreads timestamps (`spreadSeconds: 1`) and therefore passes while the defect remains. Fix by encoding the boundary row's id together with created_at in the cursor and using a tie-aware predicate such as `created_at < $2 OR (created_at = $2 AND id < $3)`, with matching updates to the cursor helpers and the route.

--- R09 ---
file: src/feed/import.ts
lines: 9
header: Shared created_at for all imported rows
content:
`importedAt` is computed once and stamped on every row, replacing the previous per-row `now()`. All imported activities get an identical `created_at`, which (a) loses the original per-row timing semantics and (b) guarantees the timestamp-tie pagination gap described above for imported data. If a single import timestamp is intended, it should be documented and the pagination cursor should handle ties.

--- R10 ---
file: src/feed/repository.ts
lines: 25
header: Pagination Bug
content:
The keyset predicate only compares `created_at`, but the ordering is `created_at DESC, id DESC`. Every row that shares the boundary timestamp with the last row of a page is excluded by `created_at < $2`, so those rows are silently skipped and never returned by any page. This is easy to trigger: `importActivities` stamps all imported rows with the same `importedAt` value, so paging through an imported feed returns the first page and then jumps straight to older rows. The cursor needs to carry the row `id` as well and the query should compare the tuple, e.g. `WHERE org_id = $1 AND (created_at, id) < ($2, $3)`.

--- R11 ---
file: src/feed/repository.ts
lines: 24-27
header: Pagination skips rows
content:
The cursor encodes only `createdAt`, and the query filters with `created_at < $2`. When multiple activities share the same `createdAt` value, the next page skips all rows that share the boundary timestamp but have a different `id`. The `ORDER BY created_at DESC, id DESC` tiebreaker is not reflected in the WHERE clause. This is especially likely to trigger because `importActivities` assigns the same `importedAt` timestamp to every item in a batch, so importing more than 30 items in one call will cause the feed to skip rows on subsequent pages. A composite cursor (e.g. `createdAt` + `id`) with a row-value comparison like `(created_at, id) < ($2, $3)` would fix this.

--- R12 ---
file: src/feed/import.ts
lines: 8-26
header: Possible Bug
content:
The `importActivities` function does not handle the case where `items` is empty. This could lead to unnecessary database operations and logging.

--- R13 ---
file: src/feed/cursor.ts
lines: 9
header: Potential Runtime Error
content:
The decodeCursor function calls new Date(value).toISOString() after checking Date.parse returns a valid number. However, new Date() can still create an invalid Date object in edge cases, and calling toISOString() on an invalid date throws RangeError. The try-catch handles Buffer decoding errors but not the Date construction failure.

--- R14 ---
file: src/feed/cursor.ts
lines: 2-13
header: Pagination Gap
content:
The cursor only encodes `createdAt`, but the repository query filters with `created_at < $2` while ordering by `created_at DESC, id DESC`. When multiple rows share the same `created_at`, the `<` comparison skips the remaining rows with that timestamp, so they are never returned. This is especially concrete with the new import: `importActivities` assigns every row the same `importedAt` value, so importing more than 30 activities makes only the first 30 reachable via pagination — the second page query matches zero rows. Even outside the import, any two activities created in the same millisecond will cause a gap. The cursor should also encode the `id` and the query should use a row-value comparison like `(created_at, id) < ($2, $3)` to handle ties.

=== END OF REMARKS ===
