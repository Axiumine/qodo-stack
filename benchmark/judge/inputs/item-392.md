# Judge input item-392

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-392.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: src/feed/import.ts
lines: 11-12
header: Empty Import
content:
When `items` is an empty array the loop body never runs, but if it did the generated SQL would end with a bare `VALUES` and no tuples, which is a syntax error. More importantly, an empty export file now reaches `db.query` with an empty `tuples` array only if the loop guard is ever relaxed; as written the guard is correct, so the real risk is the missing early return making the empty case silently depend on loop bounds. Add an explicit early return so the empty-input path is unambiguous and cannot produce malformed SQL.

--- R02 ---
file: src/feed/repository.ts
lines: 25-26
header: Skipped Rows
content:
Keyset pagination filters only on `created_at < $2` while ordering by `created_at DESC, id DESC`. Any row whose `created_at` equals the cursor timestamp but has a smaller `id` than the last row of the previous page is silently dropped. This is not theoretical here: the new bulk import writes the exact same `importedAt` value to every row, so after importing more than one page worth of activities the second request returns nothing and the rest of the feed is unreachable. The cursor needs to carry the tiebreaker `id` (e.g. `(created_at, id) < ($2, $3)`) rather than the timestamp alone.

--- R03 ---
file: src/feed/cursor.ts
lines: 9
header: Possible Bug
content:
decodeCursor returns normalized ISO string instead of original cursor value, breaking pagination for non-normalized timestamps.

--- R04 ---
file: src/feed/import.ts
lines: 9-16
header: Duplicate Timestamps
content:
Every imported row is stamped with the single `importedAt` value computed once per call, so a large import produces hundreds of rows with an identical `created_at`. That makes the feed ordering within the import arbitrary (only `id` breaks the tie) and, combined with the `created_at < cursor` filter in `listActivity`, causes whole pages to be skipped. If historic timestamps are not available, either keep the per-row `now()` semantics or spread the values (e.g. add a millisecond offset per row) so the ordering key stays unique.

=== END OF REMARKS ===
