# Judge input item-481

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-481.json. Use only this file and the rubric.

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


## File: 'src/app.ts'

@@ -2,8 +2,9 @@ 
__new hunk__
2  import { requireAuth } from './auth/middleware'
3  import { db } from './db'
4  import { errorHandler } from './http/errorHandler'
5  import { profileRouter } from './profile/routes'
6 +import { workspacesRouter } from './workspaces/routes'
7  
8  export const app = express()
9  const api = express.Router()
10  

@@ -13,14 +14,15 @@ 
__new hunk__
14  api.get('/me', async (req, res, next) => {
15    try {
16      const rows = await db.query<{ id: string; email: string }>('SELECT id, email FROM users WHERE id = $1::uuid', [
17        req.user.id,
18      ])
19      res.json(rows[0] ?? null)
20    } catch (error) {
21      next(error)
22    }
23  })
24  api.use('/profile', profileRouter)
25 +api.use('/workspaces', workspacesRouter)
26  
27  app.use('/api', requireAuth, api)
28  app.use(errorHandler)


## File: 'src/workspaces/routes.ts'

@@ -0,0 +1,103 @@
__new hunk__
1 +import path from 'node:path'
2 +import { type Response, Router } from 'express'
3 +import { db } from '../db'
4 +import { normaliseSlug, slugProblem } from './slug'
5 +import { assetPath, AssetError, CONTENT_TYPES, MAX_ASSET_BYTES, writeAsset } from './storage'
6 +
7 +interface WorkspaceRow {
8 +  id: string
9 +  slug: string
10 +  name: string
11 +}
12 +
13 +export const workspacesRouter = Router()
14 +
15 +async function ownedWorkspace(slug: string, userId: string): Promise<WorkspaceRow | undefined> {
16 +  const rows = await db.query<WorkspaceRow>('SELECT id, slug, name FROM workspaces WHERE slug = $1 AND owner_id = $2', [
17 +    slug,
18 +    userId,
19 +  ])
20 +  return rows[0]
21 +}
22 +
23 +workspacesRouter.post('/', async (req, res, next) => {
24 +  try {
25 +    const slug = normaliseSlug(String(req.body?.slug ?? ''))
26 +    const name = String(req.body?.name ?? '').trim()
27 +    const problem = slugProblem(slug)
28 +    if (problem) {
29 +      return res.status(400).json({ error: problem })
30 +    }
31 +    if (name === '' || name.length > 100) {
32 +      return res.status(400).json({ error: 'name must be 1-100 characters' })
33 +    }
34 +    const rows = await db.query<WorkspaceRow>(
35 +      `INSERT INTO workspaces (slug, name, owner_id) VALUES ($1, $2, $3)
36 +       ON CONFLICT (slug) DO NOTHING
37 +       RETURNING id, slug, name`,
38 +      [slug, name, req.user.id],
39 +    )
40 +    if (rows.length === 0) {
41 +      return res.status(409).json({ error: 'slug already taken' })
42 +    }
43 +    return res.status(201).json(rows[0])
44 +  } catch (error) {
45 +    next(error)
46 +  }
47 +})
48 +
49 +function assetError(res: Response, error: unknown): boolean {
50 +  if (error instanceof AssetError) {
51 +    res.status(error.status).json({ error: error.message })
52 +    return true
53 +  }
54 +  return false
55 +}
56 +
57 +workspacesRouter.put('/:slug/assets/:name', async (req, res, next) => {
58 +  try {
59 +    const workspace = await ownedWorkspace(req.params.slug, req.user.id)
60 +    if (!workspace) {
61 +      return res.status(404).json({ error: 'workspace not found' })
62 +    }
63 +    const expectedType = CONTENT_TYPES[path.extname(req.params.name).toLowerCase()]
64 +    if (!expectedType || !req.is(expectedType)) {
65 +      return res.status(415).json({ error: 'the Content-Type must match the file extension' })
66 +    }
67 +    const declared = req.get('content-length')
68 +    if (declared == null) {
69 +      return res.status(411).json({ error: 'send a Content-Length header' })
70 +    }
71 +    if (Number(declared) > MAX_ASSET_BYTES) {
72 +      return res.status(413).json({ error: `assets are limited to ${MAX_ASSET_BYTES} bytes` })
73 +    }
74 +    const size = await writeAsset(workspace.slug, req.params.name, req)
75 +    return res.status(201).json({ name: req.params.name, size })
76 +  } catch (error) {
77 +    if (!assetError(res, error)) {
78 +      next(error)
79 +    }
80 +  }
81 +})
82 +
83 +workspacesRouter.get('/:slug/assets/:name', async (req, res, next) => {
84 +  try {
85 +    const workspace = await ownedWorkspace(req.params.slug, req.user.id)
86 +    if (!workspace) {
87 +      return res.status(404).json({ error: 'workspace not found' })
88 +    }
89 +    const file = assetPath(workspace.slug, req.params.name)
90 +    res.type(CONTENT_TYPES[path.extname(file).toLowerCase()])
91 +    res.set('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'")
92 +    res.set('X-Content-Type-Options', 'nosniff')
93 +    return res.sendFile(file, (error) => {
94 +      if (error && !res.headersSent) {
95 +        res.status(404).json({ error: 'asset not found' })
96 +      }
97 +    })
98 +  } catch (error) {
99 +    if (!assetError(res, error)) {
100 +      next(error)
101 +    }
102 +  }
103 +})


## File: 'src/workspaces/slug.ts'

@@ -0,0 +1,25 @@
__new hunk__
1 +const SLUG_PATTERN = /[a-z0-9-]+/
2 +const RESERVED = new Set(['admin', 'api', 'assets', 'static', 'www'])
3 +
4 +export const SLUG_MIN = 3
5 +export const SLUG_MAX = 40
6 +
7 +export function normaliseSlug(raw: string): string {
8 +  return raw.trim().toLowerCase()
9 +}
10 +
11 +export function slugProblem(slug: string): string | null {
12 +  if (slug.length < SLUG_MIN || slug.length > SLUG_MAX) {
13 +    return `slug must be ${SLUG_MIN}-${SLUG_MAX} characters`
14 +  }
15 +  if (!SLUG_PATTERN.test(slug)) {
16 +    return 'slug may contain only lower-case letters, digits and dashes'
17 +  }
18 +  if (slug.startsWith('-') || slug.endsWith('-')) {
19 +    return 'slug cannot start or end with a dash'
20 +  }
21 +  if (RESERVED.has(slug)) {
22 +    return 'this slug is reserved'
23 +  }
24 +  return null
25 +}


## File: 'src/workspaces/storage.ts'

@@ -0,0 +1,72 @@
__new hunk__
1 +import { randomUUID } from 'node:crypto'
2 +import { createWriteStream } from 'node:fs'
3 +import fs from 'node:fs/promises'
4 +import path from 'node:path'
5 +import type { Readable } from 'node:stream'
6 +import { Transform } from 'node:stream'
7 +import { pipeline } from 'node:stream/promises'
8 +
9 +export const STORAGE_ROOT = path.resolve(process.env.WORKSPACE_STORAGE_ROOT ?? '/var/lib/app/workspaces')
10 +export const MAX_ASSET_BYTES = 5 * 1024 * 1024
11 +const ASSET_NAME = /^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$/
12 +
13 +export const CONTENT_TYPES: Record<string, string> = {
14 +  '.png': 'image/png',
15 +  '.jpg': 'image/jpeg',
16 +  '.jpeg': 'image/jpeg',
17 +  '.svg': 'image/svg+xml',
18 +  '.css': 'text/css',
19 +}
20 +
21 +export class AssetError extends Error {
22 +  constructor(
23 +    readonly status: number,
24 +    message: string,
25 +  ) {
26 +    super(message)
27 +  }
28 +}
29 +
30 +export function workspaceDir(slug: string): string {
31 +  return path.join(STORAGE_ROOT, slug)
32 +}
33 +
34 +export function assetPath(slug: string, name: string): string {
35 +  if (!ASSET_NAME.test(name) || !(path.extname(name).toLowerCase() in CONTENT_TYPES)) {
36 +    throw new AssetError(400, 'unsupported asset name')
37 +  }
38 +  const dir = workspaceDir(slug)
39 +  const resolved = path.resolve(dir, name)
40 +  if (!resolved.startsWith(dir + path.sep)) {
41 +    throw new AssetError(400, 'unsupported asset name')
42 +  }
43 +  return resolved
44 +}
45 +
46 +function limitBytes(max: number): Transform {
47 +  let seen = 0
48 +  return new Transform({
49 +    transform(chunk: Buffer, _encoding, done) {
50 +      seen += chunk.length
51 +      if (seen > max) {
52 +        done(new AssetError(413, `asset larger than ${max} bytes`))
53 +        return
54 +      }
55 +      done(null, chunk)
56 +    },
57 +  })
58 +}
59 +
60 +export async function writeAsset(slug: string, name: string, body: Readable): Promise<number> {
61 +  const target = assetPath(slug, name)
62 +  await fs.mkdir(path.dirname(target), { recursive: true })
63 +  const temp = `${target}.${randomUUID()}.part`
64 +  try {
65 +    await pipeline(body, limitBytes(MAX_ASSET_BYTES), createWriteStream(temp, { flags: 'wx' }))
66 +    await fs.rename(temp, target)
67 +  } catch (error) {
68 +    await fs.rm(temp, { force: true }).catch(() => {})
69 +    throw error
70 +  }
71 +  return (await fs.stat(target)).size
72 +}


## File: 'src/workspaces/workspaces.test.ts'

@@ -0,0 +1,35 @@
__new hunk__
1 +import path from 'node:path'
2 +import { describe, expect, it } from 'vitest'
3 +import { normaliseSlug, slugProblem } from './slug'
4 +import { assetPath, AssetError, STORAGE_ROOT } from './storage'
5 +
6 +describe('slugProblem', () => {
7 +  it('accepts plain slugs', () => {
8 +    expect(slugProblem('acme')).toBeNull()
9 +    expect(slugProblem('acme-eu-2')).toBeNull()
10 +  })
11 +
12 +  it('refuses short, long, reserved and dash-edged slugs', () => {
13 +    expect(slugProblem('ab')).toMatch(/3-40/)
14 +    expect(slugProblem('a'.repeat(41))).toMatch(/3-40/)
15 +    expect(slugProblem('admin')).toMatch(/reserved/)
16 +    expect(slugProblem('-acme')).toMatch(/dash/)
17 +    expect(slugProblem('acme-')).toMatch(/dash/)
18 +  })
19 +
20 +  it('normalises case and spaces before checking', () => {
21 +    expect(normaliseSlug('  Acme-EU ')).toBe('acme-eu')
22 +  })
23 +})
24 +
25 +describe('assetPath', () => {
26 +  it('places assets inside the workspace folder', () => {
27 +    expect(assetPath('acme', 'logo.png')).toBe(path.join(STORAGE_ROOT, 'acme', 'logo.png'))
28 +  })
29 +
30 +  it('refuses names that leave the folder or have another extension', () => {
31 +    for (const name of ['../logo.png', '.hidden.png', 'logo.exe', 'a/b.png', 'logo.png/..']) {
32 +      expect(() => assetPath('acme', name)).toThrow(AssetError)
33 +    }
34 +  })
35 +})


## File: 'db/schema.sql'

@@ -8,5 +8,15 @@ 
__new hunk__
8  CREATE TABLE profiles (
9      user_id      uuid PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
10      display_name text NOT NULL,
11      bio          text
12  );
13 +
14 +CREATE TABLE workspaces (
15 +    id          bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
16 +    slug        text        NOT NULL UNIQUE,
17 +    name        text        NOT NULL,
18 +    owner_id    uuid        NOT NULL REFERENCES users (id) ON DELETE CASCADE,
19 +    created_at  timestamptz NOT NULL DEFAULT now()
20 +);
21 +
22 +CREATE INDEX workspaces_owner_idx ON workspaces (owner_id);
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: src/workspaces/slug.ts
lines: 1
header: Path Traversal
content:
`SLUG_PATTERN` is not anchored, so `test()` only checks that the slug contains at least one allowed character. Slugs such as `a/../../../tmp/pwn` or `x/..` pass every check in `slugProblem` (length, character class, dash edges, reserved list) and are stored in the `workspaces.slug` column, which has no CHECK constraint. That slug is later passed to `workspaceDir()`/`assetPath()`, where `path.join(STORAGE_ROOT, slug)` resolves outside the storage root, so `PUT /api/workspaces/:slug/assets/:name` writes files to arbitrary locations on disk (and `GET` reads from there). Internal whitespace and other punctuation are accepted for the same reason.

--- R02 ---
file: src/workspaces/routes.ts
lines: 109
header: Security Issue
content:
In the PUT /workspaces/:slug/assets/:name handler, writeAsset is called with req as the body stream argument, which may cause request headers (e.g., Authorization) to be included in the uploaded asset file. If the asset is later served, sensitive header data could be exposed to users.

--- R03 ---
file: src/workspaces/storage.ts
lines: 30-32
header: Missing Root Check
content:
`workspaceDir()` joins the slug onto `STORAGE_ROOT` without verifying the result stays inside it, and the containment check in `assetPath()` only compares against that same untrusted `dir`, so it cannot detect an escaping slug. Any slug already persisted that contains `..` segments (see the unanchored slug regex) makes asset writes and reads escape the storage root. Adding a containment check here gives defence in depth even if slug validation regresses.

=== END OF REMARKS ===
