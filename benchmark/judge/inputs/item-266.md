# Judge input item-266

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-266.json. Use only this file and the rubric.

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


## File: 'src/projects/repository.test.ts'

@@ -0,0 +1,61 @@
__new hunk__
1 +import { beforeEach, describe, expect, it, vi } from 'vitest'
2 +
3 +const query = vi.fn()
4 +vi.mock('../db', () => ({ db: { query: (...args: unknown[]) => query(...args) } }))
5 +
6 +const { createProject, deleteProject, listProjects, restoreProject } = await import('./repository')
7 +const { SlugTakenError } = await import('./errors')
8 +
9 +const conflict = Object.assign(new Error('duplicate key'), {
10 +  code: '23505',
11 +  constraint: 'projects_tenant_slug_active_uidx',
12 +})
13 +
14 +beforeEach(() => {
15 +  query.mockReset()
16 +})
17 +
18 +describe('projects repository', () => {
19 +  it('lists live projects by default and deleted ones on request', async () => {
20 +    query.mockResolvedValue([])
21 +    await listProjects('t1')
22 +    await listProjects('t1', { deleted: true })
23 +    expect(query.mock.calls[0][0]).toContain('p.deleted_at IS NULL')
24 +    expect(query.mock.calls[1][0]).toContain('p.deleted_at IS NOT NULL')
25 +    expect(query.mock.calls[1][1]).toEqual(['t1'])
26 +  })
27 +
28 +  it('soft-deletes only a live project of the tenant', async () => {
29 +    query.mockResolvedValueOnce([{ id: 'p1' }]).mockResolvedValueOnce([])
30 +    expect(await deleteProject('t1', 'p1')).toBe(true)
31 +    expect(await deleteProject('t1', 'p1')).toBe(false)
32 +    expect(query.mock.calls[0][0]).toMatch(/^UPDATE projects SET deleted_at = now\(\)/)
33 +  })
34 +
35 +  it('maps a slug conflict on create to SlugTakenError', async () => {
36 +    query.mockRejectedValueOnce(conflict)
37 +    await expect(createProject('t1', 'web', 'Web')).rejects.toBeInstanceOf(SlugTakenError)
38 +  })
39 +
40 +  it('restores a deleted project', async () => {
41 +    const project = { id: 'p1', tenantId: 't1', slug: 'web', name: 'Web', createdAt: 'x', deletedAt: null }
42 +    query.mockResolvedValueOnce([project])
43 +    expect(await restoreProject('t1', 'p1')).toEqual(project)
44 +  })
45 +
46 +  it('returns null when there is no deleted project with that id', async () => {
47 +    query.mockResolvedValueOnce([])
48 +    expect(await restoreProject('t1', 'p1')).toBeNull()
49 +  })
50 +
51 +  it('refuses to restore a project whose slug was reused meanwhile', async () => {
52 +    query.mockRejectedValueOnce(conflict).mockResolvedValueOnce([{ slug: 'web' }])
53 +    await expect(restoreProject('t1', 'p1')).rejects.toBeInstanceOf(SlugTakenError)
54 +    expect(query.mock.calls[1][1]).toEqual(['t1', 'p1'])
55 +  })
56 +
57 +  it('passes other database errors through', async () => {
58 +    query.mockRejectedValueOnce(new Error('connection reset'))
59 +    await expect(restoreProject('t1', 'p1')).rejects.toThrow('connection reset')
60 +  })
61 +})


## File: 'src/projects/repository.ts'

@@ -5,22 +5,25 @@ 
__new hunk__
5  export interface Project {
6    id: string
7    tenantId: string
8    slug: string
9    name: string
10    createdAt: string
11 +  deletedAt: string | null
12  }
13  
14 +const COLUMNS = `p.id, p.tenant_id AS "tenantId", p.slug, p.name, p.created_at AS "createdAt",
15 +  p.deleted_at AS "deletedAt"`
16  
17  function isSlugConflict(err: unknown): boolean {
18    const pgError = err as { code?: string; constraint?: string }
19 +  return pgError.code === '23505' && pgError.constraint === 'projects_tenant_slug_active_uidx'
20  }
21  
22 +export async function listProjects(tenantId: string, options: { deleted?: boolean } = {}): Promise<Project[]> {
23 +  const state = options.deleted ? 'p.deleted_at IS NOT NULL' : 'p.deleted_at IS NULL'
24    return db.query<Project>(
25 +    `SELECT ${COLUMNS} FROM projects p WHERE p.tenant_id = $1 AND ${state} ORDER BY p.name, p.id`,
26      [tenantId],
27    )
28  }
29  
__old hunk__
 export interface Project {
   id: string
   tenantId: string
   slug: string
   name: string
   createdAt: string
 }
 
-const COLUMNS = `p.id, p.tenant_id AS "tenantId", p.slug, p.name, p.created_at AS "createdAt"`
 
 function isSlugConflict(err: unknown): boolean {
   const pgError = err as { code?: string; constraint?: string }
-  return pgError.code === '23505' && pgError.constraint === 'projects_tenant_id_slug_key'
 }
 
-export async function listProjects(tenantId: string): Promise<Project[]> {
   return db.query<Project>(
-    `SELECT ${COLUMNS} FROM projects p WHERE p.tenant_id = $1 ORDER BY p.name, p.id`,
     [tenantId],
   )
 }
 

@@ -36,13 +39,34 @@ export async function createProject(tenantId: string, slug: string, name: string
__new hunk__
39        throw new SlugTakenError(slug)
40      }
41      throw err
42    }
43  }
44  
45  export async function deleteProject(tenantId: string, id: string): Promise<boolean> {
46    const rows = await db.query<{ id: string }>(
47 +    'UPDATE projects SET deleted_at = now() WHERE tenant_id = $1 AND id = $2 AND deleted_at IS NULL RETURNING id',
48      [tenantId, id],
49    )
50    return rows.length === 1
51  }
52 +
53 +export async function restoreProject(tenantId: string, id: string): Promise<Project | null> {
54 +  try {
55 +    const rows = await db.query<Project>(
56 +      `UPDATE projects AS p SET deleted_at = NULL
57 +        WHERE p.tenant_id = $1 AND p.id = $2 AND p.deleted_at IS NOT NULL
58 +        RETURNING ${COLUMNS}`,
59 +      [tenantId, id],
60 +    )
61 +    return rows[0] ?? null
62 +  } catch (err) {
63 +    if (isSlugConflict(err)) {
64 +      const taken = await db.query<{ slug: string }>(
65 +        'SELECT slug FROM projects WHERE tenant_id = $1 AND id = $2',
66 +        [tenantId, id],
67 +      )
68 +      throw new SlugTakenError(taken[0]?.slug ?? id)
69 +    }
70 +    throw err
71 +  }
72 +}
__old hunk__
       throw new SlugTakenError(slug)
     }
     throw err
   }
 }
 
 export async function deleteProject(tenantId: string, id: string): Promise<boolean> {
   const rows = await db.query<{ id: string }>(
-    'DELETE FROM projects WHERE tenant_id = $1 AND id = $2 RETURNING id',
     [tenantId, id],
   )
   return rows.length === 1
 }


## File: 'src/projects/routes.ts'

@@ -1,8 +1,8 @@ 
__new hunk__
1  import { Router } from 'express'
2  import { requireTenant } from '../auth/tenant'
3  import { SlugTakenError } from './errors'
4 +import { createProject, deleteProject, listProjects, restoreProject } from './repository'
5  
6  const SLUG = /^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$/
7  
8  export const projectsRouter = Router()
__old hunk__
 import { Router } from 'express'
 import { requireTenant } from '../auth/tenant'
 import { SlugTakenError } from './errors'
-import { createProject, deleteProject, listProjects } from './repository'
 
 const SLUG = /^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$/
 
 export const projectsRouter = Router()

@@ -9,8 +9,8 @@ export const projectsRouter = Router()
__new hunk__
9  projectsRouter.use(requireTenant)
10  
11  projectsRouter.get('/', async (req, res) => {
12 +  res.json(await listProjects(req.tenant.id, { deleted: req.query.deleted === 'true' }))
13  })
14  
15  projectsRouter.post('/', async (req, res) => {
16    const slug = String(req.body?.slug ?? '')
__old hunk__
 projectsRouter.use(requireTenant)
 
 projectsRouter.get('/', async (req, res) => {
-  res.json(await listProjects(req.tenant.id))
 })
 
 projectsRouter.post('/', async (req, res) => {
   const slug = String(req.body?.slug ?? '')

@@ -33,4 +33,21 @@ 
__new hunk__
33  projectsRouter.delete('/:id', async (req, res) => {
34    const deleted = await deleteProject(req.tenant.id, req.params.id)
35    res.status(deleted ? 204 : 404).end()
36  })
37 +
38 +projectsRouter.post('/:id/restore', async (req, res) => {
39 +  try {
40 +    const project = await restoreProject(req.tenant.id, req.params.id)
41 +    if (project === null) {
42 +      res.status(404).json({ error: 'no deleted project with this id' })
43 +      return
44 +    }
45 +    res.json(project)
46 +  } catch (err) {
47 +    if (err instanceof SlugTakenError) {
48 +      res.status(409).json({ error: err.message })
49 +      return
50 +    }
51 +    throw err
52 +  }
53 +})


## File: 'docs/projects.md'

@@ -0,0 +1,14 @@
__new hunk__
1 +# Projects
2 +
3 +All reads and writes of the `projects` table go through `src/projects/repository.ts`; other modules call its
4 +functions and never query the table themselves.
5 +
6 +`DELETE /projects/:id` no longer removes the row: it sets `deleted_at`. Deleted projects disappear from
7 +`GET /projects` and are listed with `GET /projects?deleted=true`.
8 +
9 +Slugs are unique among the **live** projects of a tenant. Once a project is deleted its slug is free again and a
10 +new project may take it, so a tenant can have several deleted projects with the same slug, and one live one.
11 +
12 +`POST /projects/:id/restore` brings a deleted project back (200 with the project). It answers 404 when the id is not
13 +a deleted project of the tenant, and 409 when a live project uses the same slug in the meantime: delete that
14 +project first.


## File: 'db/migrations/0091_projects_soft_delete.sql'

@@ -0,0 +1,7 @@
__new hunk__
1 +ALTER TABLE projects ADD COLUMN deleted_at timestamptz;
2 +
3 +CREATE UNIQUE INDEX projects_tenant_slug_active_uidx
4 +  ON projects (tenant_id, slug)
5 +  WHERE deleted_at IS NULL;
6 +
7 +ALTER TABLE projects DROP CONSTRAINT projects_tenant_id_slug_key;
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: db/migrations/0091_projects_soft_delete.sql
lines: 3-5
header: Table Lock
content:
`CREATE UNIQUE INDEX` without `CONCURRENTLY` takes an ACCESS EXCLUSIVE lock on `projects` for the whole build, blocking all reads and writes on the table. For a small table this is negligible, but on a large `projects` table it stalls the service for the duration of the migration. Note that `CREATE INDEX CONCURRENTLY` cannot run inside a transaction block, so it is only usable if the migration runner does not wrap this file in one; otherwise the build should be split into a separate, non-transactional migration step.

--- R02 ---
file: db/migrations/0091_projects_soft_delete.sql
lines: 7
header: Missing Index
content:
Dropping `projects_tenant_id_slug_key` also drops its btree index on `(tenant_id, slug)`, which was the only index whose leading column could serve tenant-scoped lookups. The replacement index is partial (`WHERE deleted_at IS NULL`), and PostgreSQL cannot use a partial index for a query whose predicate is `deleted_at IS NOT NULL`. As a result `GET /projects?deleted=true` (and any other query over deleted rows) degrades to a sequential scan filtered only by `tenant_id`. This only becomes visible once the table grows to a size where the planner stops preferring a seq scan, but it is a regression relative to the pre-migration state.

=== END OF REMARKS ===
