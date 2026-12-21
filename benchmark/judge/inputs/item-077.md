# Judge input item-077

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-077.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (8) ===

--- R01 ---
file: src/feed/repository.ts
lines: 24-27
header: Skipped Rows
content:
The cursor holds only `created_at` and the next page filters with `created_at < $2`, although rows are ordered by `(created_at, id)`. When a page boundary falls between rows with the same timestamp, the remaining rows with that timestamp are never returned. The cursor needs to carry both `createdAt` and `id`, and the query should compare `(created_at, id) < ($2, $3)`. The cursor also passes through `Date`, which keeps only milliseconds, so if `created_at` has microsecond precision the full value must be preserved too.

--- R02 ---
file: src/feed/repository.ts
lines: 25-26
header: Pagination Bug
content:
Keyset pagination filters only on `created_at < $2` while ordering by `created_at DESC, id DESC`. Any rows that share the boundary timestamp with the last row of the previous page are silently skipped, because the tiebreaker `id` is never used in the WHERE clause. This is not a rare edge case here: `importActivities` stamps every imported row with one identical timestamp, so a page boundary landing inside an imported block drops the remaining rows of that block permanently. The cursor also needs to carry the row `id` and the query should compare the pair, e.g. `WHERE org_id = $1 AND (created_at, id) < ($2, $3)`, with `encodeCursor`/`decodeCursor` extended to carry both values. The new test only seeds rows with `spreadSeconds: 1`, so it cannot catch this.

--- R03 ---
file: src/feed/import.ts
lines: 9
header: Shared created_at for all imported rows
content:
All rows in a chunk (and across chunks) are stamped with one `importedAt` captured once per call, instead of a per-row timestamp like the old `now()`. This collapses the feed's ordering/pagination granularity for imported data and directly triggers the timestamp-only cursor bug above. Use `now()` (or a per-row timestamp) in the INSERT instead of a fixed `importedAt`.

--- R04 ---
file: src/feed/repository.ts
lines: 25-26
header: Skipped Rows
content:
The cursor holds only `createdAt` and the next page filters with `created_at < $2`, so rows that share the last returned item's timestamp but did not fit on that page are never returned. The new `importActivities` makes this easy to hit, because it stamps every row of the whole import with the same `importedAt`. After an import of more than a page of events, the page that reaches them shows at most 30, and the next cursor jumps past all the rest. Carry both `createdAt` and `id` in the cursor and filter with `(created_at, id) < (...)` to match the `ORDER BY`. This needs changes to the cursor encoding, `listActivity` and the route. If `created_at` stores microseconds, the cursor must also preserve them, since `decodeCursor` truncates to milliseconds. The paging test uses only distinct timestamps, so it does not catch this.

--- R05 ---
file: src/feed/routes.ts
lines: 20
header: Cursor from last item of page
content:
`nextCursor` is derived from `items[items.length - 1].createdAt`, i.e. the last row of the returned page, which is correct only when the cursor is a strict keyset. Because the filter is `created_at < cursor`, rows with the same timestamp as that last item are skipped on the next page. This is the same root cause as the repository issue but is where the cursor value is produced; the fix must be applied consistently in both places.

--- R06 ---
file: src/feed/import.ts
lines: 9-16
header: Identical Timestamps
content:
`importedAt` is computed once and written to every row of the whole import, whereas before each insert got its own `now()`. With the new `created_at < cursor` pagination, an org that imports more than one page of events gets only the first page of that batch; the next page jumps to older timestamps and the rest of the batch is unreachable through `/feed`. Fixing the cursor to include `id` resolves the skipping.

--- R07 ---
file: src/feed/import.ts
lines: 9
header: Duplicate Timestamps
content:
`importedAt` is computed once per call and written to every row, replacing the previous per-row `now()`. All activities from a single import therefore share an identical `created_at`, which makes the feed ordering within the imported block depend on `id` alone and guarantees ties at page boundaries for the cursor-based `/feed` endpoint (rows get skipped). If a single import timestamp is intended, the cursor must be a composite keyset on `(created_at, id)`; otherwise emit `now()` per row (or a per-row value) instead of one shared value.

--- R08 ---
file: src/feed/repository.ts
lines: 24-27
header: Timestamp-only keyset pagination
content:
The cursor encodes only `created_at`, and the next-page filter is `created_at < $2`. Any rows sharing the same `created_at` as the cursor (or as each other) are silently skipped or duplicated across pages, because the `id DESC` tiebreaker in ORDER BY is never part of the filter. This is not hypothetical: `importActivities` stamps every imported row with a single `importedAt`, so a feed paged over imported data will drop rows. The new test only covers rows spread 1 second apart, so it does not catch this. The cursor should carry the `id` (or a composite key) and the filter should be `(created_at, id) < ($2, $3)`.

=== END OF REMARKS ===
