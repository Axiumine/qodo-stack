# Judge input item-388

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-388.json. Use only this file and the rubric.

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


## File: 'src/db/tenant.test.ts'

@@ -0,0 +1,81 @@
__new hunk__
1 +import { beforeEach, describe, expect, it, vi } from 'vitest'
2 +
3 +const state = vi.hoisted(() => ({
4 +  calls: [] as string[],
5 +  failOn: undefined as string | undefined,
6 +  released: [] as unknown[],
7 +  connects: 0,
8 +}))
9 +
10 +vi.mock('./pool', () => ({
11 +  pool: {
12 +    connect: async () => {
13 +      state.connects += 1
14 +      return {
15 +        query: async (text: string, params?: unknown[]) => {
16 +          state.calls.push(params ? `${text} ${JSON.stringify(params)}` : text)
17 +          if (state.failOn && text.startsWith(state.failOn)) {
18 +            throw new Error(`${state.failOn} failed`)
19 +          }
20 +          return { rows: [], rowCount: 0 }
21 +        },
22 +        release: (destroy?: boolean) => {
23 +          state.released.push(destroy)
24 +        },
25 +      }
26 +    },
27 +  },
28 +}))
29 +
30 +import { withTenant } from './tenant'
31 +
32 +const TENANT = '6f1c2a3b-4d5e-4f60-8a7b-9c0d1e2f3a4b'
33 +
34 +describe('withTenant', () => {
35 +  beforeEach(() => {
36 +    state.calls = []
37 +    state.failOn = undefined
38 +    state.released = []
39 +    state.connects = 0
40 +  })
41 +
42 +  it('sets the tenant for the transaction only and commits', async () => {
43 +    const result = await withTenant(TENANT, async (client) => {
44 +      await client.query('SELECT 1')
45 +      return 'done'
46 +    })
47 +    expect(result).toBe('done')
48 +    expect(state.calls).toEqual([
49 +      'BEGIN',
50 +      `SELECT set_config('app.tenant_id', $1, true) ["${TENANT}"]`,
51 +      'SELECT 1',
52 +      'COMMIT',
53 +    ])
54 +    expect(state.released).toEqual([false])
55 +  })
56 +
57 +  it('rolls back and rethrows when the callback fails', async () => {
58 +    await expect(
59 +      withTenant(TENANT, async () => {
60 +        throw new Error('boom')
61 +      }),
62 +    ).rejects.toThrow('boom')
63 +    expect(state.calls.at(-1)).toBe('ROLLBACK')
64 +    expect(state.released).toEqual([false])
65 +  })
66 +
67 +  it('discards the connection when the rollback fails too', async () => {
68 +    state.failOn = 'ROLLBACK'
69 +    await expect(
70 +      withTenant(TENANT, async () => {
71 +        throw new Error('boom')
72 +      }),
73 +    ).rejects.toThrow('boom')
74 +    expect(state.released).toEqual([true])
75 +  })
76 +
77 +  it('refuses a tenant id that is not a uuid without taking a connection', async () => {
78 +    await expect(withTenant("x' OR true", async () => 1)).rejects.toThrow('tenant uuid')
79 +    expect(state.connects).toBe(0)
80 +  })
81 +})


## File: 'src/db/tenant.ts'

@@ -0,0 +1,30 @@
__new hunk__
1 +import type { PoolClient } from 'pg'
2 +import { pool } from './pool'
3 +
4 +const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
5 +
6 +/**
7 + * Runs fn in a transaction whose app.tenant_id setting is tenantId, which is what the row level security
8 + * policies compare tenant_id with (see docs/database.md).
9 + */
10 +export async function withTenant<T>(tenantId: string, fn: (client: PoolClient) => Promise<T>): Promise<T> {
11 +  if (!UUID.test(tenantId)) {
12 +    throw new Error('withTenant needs a tenant uuid')
13 +  }
14 +  const client = await pool.connect()
15 +  let broken = false
16 +  try {
17 +    await client.query('BEGIN')
18 +    await client.query("SELECT set_config('app.tenant_id', $1, true)", [tenantId])
19 +    const result = await fn(client)
20 +    await client.query('COMMIT')
21 +    return result
22 +  } catch (err) {
23 +    await client.query('ROLLBACK').catch(() => {
24 +      broken = true
25 +    })
26 +    throw err
27 +  } finally {
28 +    client.release(broken)
29 +  }
30 +}


## File: 'src/projects/repository.ts'

@@ -1,4 +1,5 @@ 
__new hunk__
1 +import type { PoolClient } from 'pg'
2  import { db } from '../db'
3  
4  export interface Project {
5    id: string

@@ -24,9 +25,34 @@ 
__new hunk__
25  export async function createProject(tenantId: string, userId: string, name: string): Promise<Project> {
26    const rows = await db.query<Project>(
27      `INSERT INTO projects (tenant_id, name, created_by)
28       VALUES ($1, $2, $3)
29       RETURNING id, name, archived`,
30      [tenantId, name, userId],
31    )
32    return rows[0]
33  }
34 +
35 +export async function listFavourites(client: PoolClient, userId: string): Promise<Project[]> {
36 +  const { rows } = await client.query<Project>(
37 +    `SELECT p.id, p.name, p.archived
38 +       FROM project_favourites f
39 +       JOIN projects p ON p.id = f.project_id AND p.tenant_id = f.tenant_id
40 +      WHERE f.user_id = $1
41 +      ORDER BY f.created_at DESC, p.id`,
42 +    [userId],
43 +  )
44 +  return rows
45 +}
46 +
47 +export async function addFavourite(client: PoolClient, tenantId: string, projectId: string, userId: string): Promise<void> {
48 +  await client.query(
49 +    `INSERT INTO project_favourites (tenant_id, project_id, user_id)
50 +     VALUES ($1, $2, $3)
51 +     ON CONFLICT (user_id, project_id) DO NOTHING`,
52 +    [tenantId, projectId, userId],
53 +  )
54 +}
55 +
56 +export async function removeFavourite(client: PoolClient, projectId: string, userId: string): Promise<void> {
57 +  await client.query('DELETE FROM project_favourites WHERE user_id = $1 AND project_id = $2', [userId, projectId])
58 +}


## File: 'src/projects/routes.ts'

@@ -1,7 +1,17 @@ 
__new hunk__
1  import { Router } from 'express'
2  import { requireTenant } from '../auth/tenant'
3 +import { withTenant } from '../db/tenant'
4 +import {
5 +  addFavourite,
6 +  createProject,
7 +  getProject,
8 +  listFavourites,
9 +  listProjects,
10 +  removeFavourite,
11 +} from './repository'
12 +
13 +const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
14  
15  export const projectsRouter = Router()
16  projectsRouter.use(requireTenant)
17  
__old hunk__
 import { Router } from 'express'
 import { requireTenant } from '../auth/tenant'
-import { createProject, getProject, listProjects } from './repository'
 
 export const projectsRouter = Router()
 projectsRouter.use(requireTenant)
 

@@ -21,8 +31,32 @@ 
__new hunk__
31  projectsRouter.get('/projects/:id', async (req, res) => {
32    const project = await getProject(req.tenant.id, req.params.id)
33    if (!project) {
34      res.status(404).json({ error: 'not found' })
35      return
36    }
37    res.json(project)
38  })
39 +
40 +projectsRouter.get('/me/favourites', async (req, res) => {
41 +  res.json(await withTenant(req.tenant.id, (client) => listFavourites(client, req.user.id)))
42 +})
43 +
44 +projectsRouter.put('/projects/:id/favourite', async (req, res) => {
45 +  const projectId = req.params.id
46 +  if (!UUID.test(projectId) || !(await getProject(req.tenant.id, projectId))) {
47 +    res.status(404).json({ error: 'not found' })
48 +    return
49 +  }
50 +  await withTenant(req.tenant.id, (client) => addFavourite(client, req.tenant.id, projectId, req.user.id))
51 +  res.status(204).end()
52 +})
53 +
54 +projectsRouter.delete('/projects/:id/favourite', async (req, res) => {
55 +  const projectId = req.params.id
56 +  if (!UUID.test(projectId)) {
57 +    res.status(404).json({ error: 'not found' })
58 +    return
59 +  }
60 +  await withTenant(req.tenant.id, (client) => removeFavourite(client, projectId, req.user.id))
61 +  res.status(204).end()
62 +})


## File: 'docs/database.md'

@@ -17,3 +17,17 @@ PostgreSQL 16. Migrations live in `db/migrations` and are applied in file-name o
__new hunk__
17  
18  - Every tenant-scoped table has a `tenant_id uuid NOT NULL` column.
19  - Timestamps are `timestamptz`.
20 +
21 +## Row level security
22 +
23 +Tables with row level security: `project_favourites`.
24 +
25 +- The policy compares `tenant_id` with the `app.tenant_id` setting. `FORCE ROW LEVEL SECURITY` applies it to
26 +  the table owner too; only superusers and roles with `BYPASSRLS` (the API role has neither) skip it.
27 +- Queries on these tables must run through `withTenant(tenantId, fn)` (`src/db/tenant.ts`). It opens a
28 +  transaction and sets `app.tenant_id` with `set_config(..., true)`, so the value ends with the transaction and
29 +  never stays on the pooled connection.
30 +- Without a tenant (setting absent or empty) the policy compares with NULL: reads return no rows and writes are
31 +  refused.
32 +- Joins from these tables to tables without row level security also match `tenant_id`, so a row can only
33 +  ever reach data of its own tenant.


## File: 'db/migrations/0092_project_favourites.sql'

@@ -0,0 +1,21 @@
__new hunk__
1 +-- Favourite projects per user, protected by row level security.
2 +
3 +CREATE TABLE project_favourites (
4 +    tenant_id  uuid        NOT NULL,
5 +    project_id uuid        NOT NULL,
6 +    user_id    uuid        NOT NULL,
7 +    created_at timestamptz NOT NULL DEFAULT now(),
8 +    PRIMARY KEY (user_id, project_id),
9 +    FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE CASCADE
10 +);
11 +
12 +CREATE INDEX project_favourites_project_idx ON project_favourites (project_id);
13 +
14 +ALTER TABLE project_favourites ENABLE ROW LEVEL SECURITY;
15 +ALTER TABLE project_favourites FORCE ROW LEVEL SECURITY;
16 +
17 +CREATE POLICY project_favourites_tenant ON project_favourites
18 +    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
19 +    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
20 +
21 +GRANT SELECT, INSERT, DELETE ON project_favourites TO app_user;
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: src/projects/routes.ts
lines: 46-50
header: Race Condition
content:
In the PUT favourite handler the existence check runs through `getProject`, which uses the shared `db` pool, outside the `withTenant` transaction. The check and the insert are therefore not atomic: if the project is deleted between them, `addFavourite` fails with a foreign-key violation and the client gets a 500 (or a hung request, see above) instead of the intended 404. Performing the lookup on the same `PoolClient` inside the transaction would make it atomic and also avoid a second connection checkout per request.

--- R02 ---
file: src/projects/routes.ts
lines: 40-62
header: Unhandled Rejections
content:
The three new handlers (`GET /me/favourites`, `PUT /projects/:id/favourite`, `DELETE /projects/:id/favourite`) are async and have no try/catch or error-forwarding wrapper. Under Express 4 a rejected promise is not handed to error middleware, so any failure inside `withTenant` (pool exhaustion, connection error, failed COMMIT/ROLLBACK) or inside `getProject` leaves the request hanging; on Node 15+ where unhandled rejections terminate the process by default, this can also crash the server. Note the pre-existing handlers share this shape, but these endpoints add new failure paths (dedicated connection checkout plus a transaction).

=== END OF REMARKS ===
