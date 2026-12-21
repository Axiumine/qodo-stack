# Judge input item-183

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-183.json. Use only this file and the rubric.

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


## File: 'src/notes/params.ts'

@@ -0,0 +1,56 @@
__new hunk__
1 +import { HttpError } from '../http/errors'
2 +
3 +export const SORT_FIELDS = ['updated_at', 'title'] as const
4 +export const DEFAULT_LIMIT = 30
5 +const MAX_LIMIT = 200
6 +const MAX_IDS = 100
7 +const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
8 +
9 +export type NoteSort = (typeof SORT_FIELDS)[number]
10 +export type Direction = 'asc' | 'desc'
11 +
12 +export interface NoteQuery {
13 +  sort: NoteSort
14 +  direction: Direction
15 +  limit: number
16 +}
17 +
18 +function parseLimit(value: unknown): number | undefined {
19 +  if (value === undefined) {
20 +    return undefined
21 +  }
22 +  const parsed = Number(value)
23 +  if (!Number.isInteger(parsed) || parsed < 1 || parsed > MAX_LIMIT) {
24 +    throw new HttpError(400, `limit must be an integer between 1 and ${MAX_LIMIT}`)
25 +  }
26 +  return parsed
27 +}
28 +
29 +function choice<T extends string>(allowed: readonly T[], value: unknown, fallback: T, field: string): T {
30 +  if (value === undefined) {
31 +    return fallback
32 +  }
33 +  if (typeof value !== 'string' || !(allowed as readonly string[]).includes(value)) {
34 +    throw new HttpError(400, `${field} must be one of ${allowed.join(', ')}`)
35 +  }
36 +  return value as T
37 +}
38 +
39 +export function parseNoteQuery(raw: Record<string, unknown>): NoteQuery {
40 +  return {
41 +    sort: choice(SORT_FIELDS, raw.sort, 'updated_at', 'sort'),
42 +    direction: choice(['asc', 'desc'] as const, raw.direction, 'desc', 'direction'),
43 +    limit: parseLimit(raw.limit) || DEFAULT_LIMIT,
44 +  }
45 +}
46 +
47 +export function parseIds(body: unknown): string[] {
48 +  const ids = (body as { ids?: unknown } | null)?.ids
49 +  if (!Array.isArray(ids) || ids.length === 0 || ids.length > MAX_IDS) {
50 +    throw new HttpError(400, `ids must be a list of 1 to ${MAX_IDS} note ids`)
51 +  }
52 +  if (!ids.every((id) => typeof id === 'string' && UUID_PATTERN.test(id))) {
53 +    throw new HttpError(400, 'ids must be uuids')
54 +  }
55 +  return ids as string[]
56 +}


## File: 'src/notes/repository.test.ts'

@@ -0,0 +1,81 @@
__new hunk__
1 +import { beforeEach, describe, expect, it, vi } from 'vitest'
2 +
3 +vi.mock('../db', () => ({ db: { query: vi.fn() } }))
4 +vi.mock('../logger', () => ({ logger: { info: vi.fn() } }))
5 +
6 +import { db } from '../db'
7 +import { parseNoteQuery } from './params'
8 +import { archiveNotes, countActive, createNote, getNotesByIds, searchNotes } from './repository'
9 +
10 +const query = vi.mocked(db.query)
11 +
12 +const row = { id: 'n1', title: 'Plan', body: 'text', updated_at: '2026-12-01T10:00:00Z', archived_at: null }
13 +
14 +beforeEach(() => {
15 +  query.mockReset()
16 +})
17 +
18 +describe('parseNoteQuery', () => {
19 +  it('applies the defaults', () => {
20 +    expect(parseNoteQuery({})).toEqual({ sort: 'updated_at', direction: 'desc', limit: 30 })
21 +  })
22 +
23 +  it('rejects an unknown sort field and a limit of zero', () => {
24 +    expect(() => parseNoteQuery({ sort: 'body' })).toThrow(/sort must be one of/)
25 +    expect(() => parseNoteQuery({ limit: '0' })).toThrow(/limit must be an integer/)
26 +  })
27 +})
28 +
29 +describe('searchNotes', () => {
30 +  it('sorts by the chosen column and skips archived notes', async () => {
31 +    query.mockResolvedValueOnce([row])
32 +    const notes = await searchNotes('t1', parseNoteQuery({ sort: 'title', direction: 'asc', limit: '5' }))
33 +    const [text, params] = query.mock.calls[0] as [string, unknown[]]
34 +    expect(text).toContain('ORDER BY lower(n.title) ASC, n.id ASC')
35 +    expect(text).toContain('n.archived_at IS NULL')
36 +    expect(params).toEqual(['t1', 5])
37 +    expect(notes).toEqual([{ id: 'n1', title: 'Plan', body: 'text', updatedAt: '2026-12-01T10:00:00Z', archivedAt: null }])
38 +  })
39 +})
40 +
41 +describe('getNotesByIds', () => {
42 +  it('returns nothing without querying for an empty list', async () => {
43 +    await expect(getNotesByIds('t1', [])).resolves.toEqual([])
44 +    expect(query).not.toHaveBeenCalled()
45 +  })
46 +
47 +  it('numbers the placeholders after the tenant', async () => {
48 +    query.mockResolvedValueOnce([row])
49 +    await getNotesByIds('t1', ['a', 'b'])
50 +    const [text, params] = query.mock.calls[0] as [string, unknown[]]
51 +    expect(text).toContain('n.id IN ($2, $3)')
52 +    expect(params).toEqual(['t1', 'a', 'b'])
53 +  })
54 +})
55 +
56 +describe('countActive', () => {
57 +  it('converts the count to a number', async () => {
58 +    query.mockResolvedValueOnce([{ count: '7' }])
59 +    await expect(countActive('t1')).resolves.toBe(7)
60 +  })
61 +})
62 +
63 +describe('createNote', () => {
64 +  it('turns the plan limit error of the database into a 409', async () => {
65 +    query.mockRejectedValueOnce(Object.assign(new Error('note limit of 50 reached'), { code: 'NL001' }))
66 +    await expect(createNote('t1', 'Plan', 'text')).rejects.toMatchObject({ status: 409 })
67 +  })
68 +
69 +  it('passes other database errors on', async () => {
70 +    const failure = Object.assign(new Error('connection lost'), { code: '08006' })
71 +    query.mockRejectedValueOnce(failure)
72 +    await expect(createNote('t1', 'Plan', 'text')).rejects.toBe(failure)
73 +  })
74 +})
75 +
76 +describe('archiveNotes', () => {
77 +  it('returns the ids that were archived', async () => {
78 +    query.mockResolvedValueOnce([{ id: 'a' }, { id: 'b' }])
79 +    await expect(archiveNotes('t1', ['a', 'b', 'c'])).resolves.toEqual(['a', 'b'])
80 +  })
81 +})


## File: 'src/notes/repository.ts'

@@ -1,12 +1,15 @@ 
__new hunk__
1  import { db } from '../db'
2  import { HttpError } from '../http/errors'
3 +import { logger } from '../logger'
4 +import type { Direction, NoteQuery, NoteSort } from './params'
5  
6  export interface Note {
7    id: string
8    title: string
9    body: string
10    updatedAt: string
11 +  archivedAt?: string | null
12  }
13  
14  interface NoteRow {
15    id: string

@@ -13,13 +16,21 @@ interface NoteRow {
__new hunk__
16    title: string
17    body: string
18    updated_at: string
19 +  archived_at?: string | null
20  }
21  
22  function toNote(row: NoteRow): Note {
23 +  return { id: row.id, title: row.title, body: row.body, updatedAt: row.updated_at, archivedAt: row.archived_at ?? null }
24  }
25  
26 +const SORT_COLUMNS: Record<NoteSort, string> = {
27 +  updated_at: 'n.updated_at',
28 +  title: 'lower(n.title)',
29 +}
30 +const DIRECTIONS: Record<Direction, string> = { asc: 'ASC', desc: 'DESC' }
31 +const NOTE_LIMIT_SQLSTATE = 'NL001'
32 +
33  export async function listNotes(tenantId: string, limit = 30): Promise<Note[]> {
34    const rows = await db.query<NoteRow>(
35      `SELECT n.id, n.title, n.body, n.updated_at
36         FROM notes n
__old hunk__
   title: string
   body: string
   updated_at: string
 }
 
 function toNote(row: NoteRow): Note {
-  return { id: row.id, title: row.title, body: row.body, updatedAt: row.updated_at }
 }
 
 export async function listNotes(tenantId: string, limit = 30): Promise<Note[]> {
   const rows = await db.query<NoteRow>(
     `SELECT n.id, n.title, n.body, n.updated_at
        FROM notes n

@@ -26,20 +37,75 @@ export async function listNotes(tenantId: string, limit = 30): Promise<Note[]> {
__new hunk__
37        WHERE n.tenant_id = $1
38        ORDER BY n.updated_at DESC
39        LIMIT $2`,
40      [tenantId, limit],
41    )
42    return rows.map(toNote)
43  }
44  
45 +export async function searchNotes(tenantId: string, query: NoteQuery): Promise<Note[]> {
46 +  const rows = await db.query<NoteRow>(
47 +    `SELECT n.id, n.title, n.body, n.updated_at, n.archived_at
48 +       FROM notes n
49 +      WHERE n.tenant_id = $1 AND n.archived_at IS NULL
50 +      ORDER BY ${SORT_COLUMNS[query.sort]} ${DIRECTIONS[query.direction]}, n.id ASC
51 +      LIMIT $2`,
52 +    [tenantId, query.limit],
53 +  )
54 +  return rows.map(toNote)
55 +}
56 +
57 +export async function getNotesByIds(tenantId: string, ids: string[]): Promise<Note[]> {
58 +  if (ids.length === 0) {
59 +    return []
60 +  }
61 +  const placeholders = ids.map((_, index) => `$${index + 2}`)
62    const rows = await db.query<NoteRow>(
63 +    `SELECT n.id, n.title, n.body, n.updated_at, n.archived_at
64 +       FROM notes n
65 +      WHERE n.tenant_id = $1 AND n.id IN (${placeholders.join(', ')})
66 +      ORDER BY n.id`,
67 +    [tenantId, ...ids],
68    )
69 +  return rows.map(toNote)
70 +}
71 +
72 +export async function createNote(tenantId: string, title: string, body: string): Promise<Note> {
73 +  let rows: NoteRow[]
74 +  try {
75 +    rows = await db.query<NoteRow>(
76 +      `INSERT INTO notes (tenant_id, title, body)
77 +       SELECT t.id, $2, $3 FROM tenants t WHERE t.id = $1
78 +       RETURNING id, title, body, updated_at`,
79 +      [tenantId, title, body],
80 +    )
81 +  } catch (error) {
82 +    if ((error as { code?: unknown }).code === NOTE_LIMIT_SQLSTATE) {
83 +      throw new HttpError(409, 'the note limit of your plan is reached; archive notes or upgrade the plan')
84 +    }
85 +    throw error
86 +  }
87    if (rows.length === 0) {
88      throw new HttpError(404, `unknown tenant ${tenantId}`)
89    }
90    return toNote(rows[0])
91  }
92 +
93 +export async function countActive(tenantId: string): Promise<number> {
94 +  const rows = await db.query<{ count: string }>(
95 +    'SELECT count(*) AS count FROM notes WHERE tenant_id = $1 AND archived_at IS NULL',
96 +    [tenantId],
97 +  )
98 +  return Number(rows[0].count)
99 +}
100 +
101 +export async function archiveNotes(tenantId: string, ids: string[]): Promise<string[]> {
102 +  const rows = await db.query<{ id: string }>(
103 +    `UPDATE notes
104 +        SET archived_at = now()
105 +      WHERE id = ANY($1::uuid[]) AND archived_at IS NULL
106 +      RETURNING id`,
107 +    [ids],
108 +  )
109 +  logger.info({ tenantId, archived: rows.length }, 'notes archived')
110 +  return rows.map((row) => row.id)
111 +}
__old hunk__
       WHERE n.tenant_id = $1
       ORDER BY n.updated_at DESC
       LIMIT $2`,
     [tenantId, limit],
   )
   return rows.map(toNote)
 }
 
-export async function createNote(tenantId: string, title: string, body: string): Promise<Note> {
   const rows = await db.query<NoteRow>(
-    `INSERT INTO notes (tenant_id, title, body)
-     SELECT t.id, $2, $3 FROM tenants t WHERE t.id = $1
-     RETURNING id, title, body, updated_at`,
-    [tenantId, title, body],
   )
   if (rows.length === 0) {
     throw new HttpError(404, `unknown tenant ${tenantId}`)
   }
   return toNote(rows[0])
 }


## File: 'src/notes/routes.ts'

@@ -1,15 +1,26 @@ 
__new hunk__
1  import { Router } from 'express'
2  import { requireTenant } from '../auth/tenant'
3  import { HttpError } from '../http/errors'
4  import { logger } from '../logger'
5 +import { getNoteLimit } from '../plans/limits'
6 +import { parseIds, parseNoteQuery } from './params'
7 +import { archiveNotes, countActive, createNote, searchNotes } from './repository'
8  
9  export const noteRoutes = Router()
10  
11  noteRoutes.get('/notes', requireTenant, async (req, res, next) => {
12    try {
13 +    res.json({ notes: await searchNotes(req.tenant.id, parseNoteQuery(req.query)) })
14 +  } catch (error) {
15 +    next(error)
16 +  }
17 +})
18 +
19 +noteRoutes.get('/notes/usage', requireTenant, async (req, res, next) => {
20 +  try {
21 +    const [used, limit] = await Promise.all([countActive(req.tenant.id), getNoteLimit(req.tenant.id)])
22 +    res.json({ used, limit })
23    } catch (error) {
24      next(error)
25    }
26  })
__old hunk__
 import { Router } from 'express'
 import { requireTenant } from '../auth/tenant'
 import { HttpError } from '../http/errors'
 import { logger } from '../logger'
-import { createNote, listNotes } from './repository'
 
 export const noteRoutes = Router()
 
 noteRoutes.get('/notes', requireTenant, async (req, res, next) => {
   try {
-    res.json({ notes: await listNotes(req.tenant.id) })
   } catch (error) {
     next(error)
   }
 })

@@ -17,13 +28,22 @@ 
__new hunk__
28  noteRoutes.post('/notes', requireTenant, async (req, res, next) => {
29    try {
30      const { title, body } = (req.body ?? {}) as { title?: unknown; body?: unknown }
31      if (typeof title !== 'string' || title.trim() === '' || typeof body !== 'string') {
32        throw new HttpError(400, 'title and body are required')
33      }
34      const note = await createNote(req.tenant.id, title, body)
35      logger.info({ tenantId: req.tenant.id, noteId: note.id }, 'note created')
36      res.status(201).json(note)
37    } catch (error) {
38      next(error)
39    }
40  })
41 +
42 +noteRoutes.post('/notes/archive', requireTenant, async (req, res, next) => {
43 +  try {
44 +    const archived = await archiveNotes(req.tenant.id, parseIds(req.body))
45 +    res.json({ archived })
46 +  } catch (error) {
47 +    next(error)
48 +  }
49 +})


## File: 'src/plans/limits.ts'

@@ -0,0 +1,15 @@
__new hunk__
1 +import { db } from '../db'
2 +import { HttpError } from '../http/errors'
3 +
4 +export async function getNoteLimit(tenantId: string): Promise<number> {
5 +  const tenants = await db.query<{ plan_id: string }>('SELECT plan_id FROM tenants WHERE id = $1', [tenantId])
6 +  if (tenants.length === 0) {
7 +    throw new HttpError(404, `unknown tenant ${tenantId}`)
8 +  }
9 +  const planId = tenants[0].plan_id
10 +  const rows = await db.query<{ max_notes: number }>('SELECT max_notes FROM plans WHERE id = $1', [planId])
11 +  if (rows.length === 0) {
12 +    throw new HttpError(500, `unknown plan ${planId}`)
13 +  }
14 +  return rows[0].max_notes
15 +}


## File: 'db/migrations/0081_plans_and_note_archive.sql'

@@ -0,0 +1,40 @@
__new hunk__
1 +CREATE TABLE plans (
2 +  id         text PRIMARY KEY,
3 +  max_notes  integer NOT NULL CHECK (max_notes > 0)
4 +);
5 +
6 +INSERT INTO plans (id, max_notes) VALUES
7 +  ('free', 50),
8 +  ('team', 5000),
9 +  ('business', 100000);
10 +
11 +ALTER TABLE tenants
12 +  ADD COLUMN plan_id text NOT NULL DEFAULT 'free' REFERENCES plans (id);
13 +
14 +ALTER TABLE notes
15 +  ADD COLUMN archived_at timestamptz;
16 +
17 +CREATE FUNCTION enforce_note_limit() RETURNS trigger
18 +LANGUAGE plpgsql AS $$
19 +DECLARE
20 +  allowed integer;
21 +  active integer;
22 +BEGIN
23 +  SELECT p.max_notes INTO allowed
24 +    FROM tenants t
25 +    JOIN plans p ON p.id = t.plan_id
26 +   WHERE t.id = NEW.tenant_id
27 +     FOR UPDATE OF t;
28 +  SELECT count(*) INTO active
29 +    FROM notes
30 +   WHERE tenant_id = NEW.tenant_id AND archived_at IS NULL;
31 +  IF active >= allowed THEN
32 +    RAISE EXCEPTION 'note limit of % reached', allowed USING ERRCODE = 'NL001';
33 +  END IF;
34 +  RETURN NEW;
35 +END
36 +$$;
37 +
38 +CREATE TRIGGER notes_enforce_limit
39 +  BEFORE INSERT ON notes
40 +  FOR EACH ROW EXECUTE FUNCTION enforce_note_limit();
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (6) ===

--- R01 ---
file: src/notes/repository.ts
lines: 102-108
header: Missing Tenant Scope
content:
`archiveNotes` updates rows with `WHERE id = ANY($1::uuid[])` and never filters on `tenant_id`. `tenantId` is only used in the log line. Every other query in this file is scoped by tenant. Any authenticated tenant can POST `/notes/archive` with note ids that belong to another tenant, and those notes are archived. The response lists the ids that were archived, so it also confirms that another tenant's ids exist. Archived notes disappear from that tenant's `searchNotes` results and stop counting toward its limit. The new test mocks `db.query` and does not assert the SQL or params, so it cannot catch this. The fix is to scope the UPDATE by `tenant_id`.

--- R02 ---
file: src/notes/repository.ts
lines: 103-107
header: Missing tenant filter
content:
`archiveNotes` accepts a `tenantId` parameter but never uses it in the SQL query. The `WHERE` clause only checks `id = ANY($1::uuid[]) AND archived_at IS NULL`, so any authenticated tenant can archive notes belonging to another tenant by supplying the target note UUIDs in the request body. The fix is to add `AND tenant_id = $1` to the `WHERE` clause and pass `tenantId` as the first parameter (shifting the ids array to `$2`).

--- R03 ---
file: src/notes/repository.ts
lines: 101-111
header: Cross-tenant authorization bypass
content:
`archiveNotes` accepts a `tenantId` parameter but never includes it in the SQL `WHERE` clause. The query only filters by `id = ANY($1::uuid[])`, so any authenticated tenant can archive notes belonging to another tenant simply by supplying their note IDs. The existing test passes because it mocks `db.query` and never asserts that `tenantId` appears in the parameter list.

--- R04 ---
file: src/notes/repository.ts
lines: 35-37
header: Stale archivedAt
content:
`toNote` now always emits `archivedAt`, but `listNotes` neither selects `n.archived_at` nor excludes archived rows. Every note returned through `listNotes` therefore reports `archivedAt: null`, including notes that have been archived, so callers of that function will treat archived notes as active. Select the column (and filter archived rows if that matches the intended semantics, as `searchNotes` and `countActive` do).

--- R05 ---
file: src/notes/repository.ts
lines: 102-108
header: Missing Tenant Filter
content:
`archiveNotes` takes `tenantId` but never uses it in the UPDATE predicate (it only appears in the log line), so the statement matches note ids across every tenant. Any authenticated tenant can archive another tenant's notes by posting their ids to `POST /notes/archive`, since `parseIds` only checks UUID format and not ownership. The returned ids also confirm the existence of other tenants' notes. Scope the update to the tenant and add a test asserting the tenant predicate.

--- R06 ---
file: src/notes/repository.ts
lines: 102-108
header: Cross-tenant data modification
content:
`archiveNotes` receives `tenantId` but the `UPDATE` never filters on it. It only matches `id = ANY($1)`. Any authenticated tenant can POST `/notes/archive` with note ids belonging to another tenant and archive them. This is an IDOR. The note ids are UUIDs, so they are hard to guess, but they are not secret, and every other query in this file scopes by `tenant_id`. The `tenantId` is only used in the log line, and the returned ids include the other tenant's notes.

=== END OF REMARKS ===
