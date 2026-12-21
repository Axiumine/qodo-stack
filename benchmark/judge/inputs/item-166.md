# Judge input item-166

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-166.json. Use only this file and the rubric.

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


## File: 'src/admin/routes.ts'

@@ -1,10 +1,34 @@ 
__new hunk__
1  import { Router } from 'express'
2  import { requireRole } from '../auth/roles'
3  import { db } from '../db'
4 +import { isFlagName } from '../flags/flags'
5 +import { updateFlag } from '../flags/store'
6 +import type { FlagUpdate } from '../flags/store'
7  import { HttpError } from '../http/errors'
8  import { listTenants } from '../tenants/repository'
9  
10 +const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
11 +const MAX_ALLOWED_TENANTS = 500
12 +
13 +function parseFlagUpdate(body: unknown): FlagUpdate {
14 +  const { enabled, rolloutPercent, allowTenants } = (body ?? {}) as Record<string, unknown>
15 +  if (typeof enabled !== 'boolean') {
16 +    throw new HttpError(400, 'enabled must be true or false')
17 +  }
18 +  if (typeof rolloutPercent !== 'number' || !Number.isInteger(rolloutPercent) || rolloutPercent < 0 || rolloutPercent > 100) {
19 +    throw new HttpError(400, 'rolloutPercent must be an integer from 0 to 100')
20 +  }
21 +  if (
22 +    !Array.isArray(allowTenants) ||
23 +    allowTenants.length > MAX_ALLOWED_TENANTS ||
24 +    !allowTenants.every((id) => typeof id === 'string' && UUID.test(id))
25 +  ) {
26 +    throw new HttpError(400, `allowTenants must be a list of at most ${MAX_ALLOWED_TENANTS} tenant ids`)
27 +  }
28 +  return { enabled, rolloutPercent, allowTenants: allowTenants as string[] }
29 +}
30 +
31  export const adminRoutes = Router()
32  
33  adminRoutes.use(requireRole('platform_admin'))
34  

@@ -25,8 +49,24 @@ adminRoutes.get('/tenants/:tenantId/usage', async (req, res, next) => {
__new hunk__
49      if (rows.length === 0) {
50        throw new HttpError(404, 'unknown tenant')
51      }
52      res.json(rows[0])
53    } catch (error) {
54      next(error)
55    }
56  })
57 +
58 +adminRoutes.put('/flags/:name', async (req, res, next) => {
59 +  try {
60 +    const { name } = req.params
61 +    if (!isFlagName(name)) {
62 +      throw new HttpError(404, 'unknown flag')
63 +    }
64 +    const updated = await updateFlag(name, parseFlagUpdate(req.body))
65 +    if (updated === null) {
66 +      throw new HttpError(404, 'unknown flag')
67 +    }
68 +    res.json(updated)
69 +  } catch (error) {
70 +    next(error)
71 +  }
72 +})


## File: 'src/flags/flags.test.ts'

@@ -0,0 +1,94 @@
__new hunk__
1 +import { beforeEach, describe, expect, it, vi } from 'vitest'
2 +
3 +const db = vi.hoisted(() => ({ query: vi.fn() }))
4 +vi.mock('../db', () => ({ db }))
5 +
6 +import { bucketOf, evaluate, isFlagName } from './flags'
7 +import type { FlagState } from './flags'
8 +import { clearFlagCache, getFlags, updateFlag } from './store'
9 +
10 +const flag = (fields: Partial<FlagState> = {}): FlagState => ({
11 +  name: 'new_checkout',
12 +  enabled: true,
13 +  rolloutPercent: 0,
14 +  allowTenants: [],
15 +  ...fields,
16 +})
17 +const users = Array.from({ length: 2000 }, (_, i) => `user-${i}`)
18 +const row = { name: 'dark_mode', enabled: true, rollout_percent: 50, allow_tenants: [] }
19 +
20 +beforeEach(() => {
21 +  db.query.mockReset()
22 +  clearFlagCache()
23 +})
24 +
25 +describe('evaluate', () => {
26 +  it('puts a user in the same bucket every time', () => {
27 +    expect(bucketOf('dark_mode', 'u1')).toBe(bucketOf('dark_mode', 'u1'))
28 +    for (const user of users.slice(0, 50)) {
29 +      const bucket = bucketOf('bulk_export', user)
30 +      expect(bucket).toBeGreaterThanOrEqual(0)
31 +      expect(bucket).toBeLessThan(100)
32 +    }
33 +  })
34 +
35 +  it('enables nobody at 0 percent and everybody at 100 percent', () => {
36 +    expect(users.some((userId) => evaluate(flag({ rolloutPercent: 0 }), { tenantId: 't', userId }))).toBe(false)
37 +    expect(users.every((userId) => evaluate(flag({ rolloutPercent: 100 }), { tenantId: 't', userId }))).toBe(true)
38 +  })
39 +
40 +  it('enables roughly the given share of users', () => {
41 +    const on = users.filter((userId) => evaluate(flag({ rolloutPercent: 25 }), { tenantId: 't', userId })).length
42 +    expect(on / users.length).toBeGreaterThan(0.2)
43 +    expect(on / users.length).toBeLessThan(0.3)
44 +  })
45 +
46 +  it('enables allowed tenants fully and never a disabled flag', () => {
47 +    expect(evaluate(flag({ allowTenants: ['t1'] }), { tenantId: 't1', userId: 'u' })).toBe(true)
48 +    expect(evaluate(flag({ enabled: false, rolloutPercent: 100, allowTenants: ['t1'] }), { tenantId: 't1', userId: 'u' })).toBe(false)
49 +  })
50 +
51 +  it('knows only the declared flag names', () => {
52 +    expect(isFlagName('dark_mode')).toBe(true)
53 +    expect(isFlagName('constructor')).toBe(false)
54 +    expect(isFlagName(undefined)).toBe(false)
55 +  })
56 +})
57 +
58 +describe('store', () => {
59 +  it('reads the table once per TTL and only for flags that are not cached', async () => {
60 +    db.query.mockResolvedValueOnce([row])
61 +    await getFlags(['dark_mode'], 1_000)
62 +    await getFlags(['dark_mode'], 20_000)
63 +    expect(db.query).toHaveBeenCalledTimes(1)
64 +    db.query.mockResolvedValueOnce([row])
65 +    await getFlags(['dark_mode'], 31_001)
66 +    expect(db.query).toHaveBeenCalledTimes(2)
67 +    expect(db.query.mock.calls[1][1]).toEqual([['dark_mode']])
68 +  })
69 +
70 +  it('does not cache a read that overlapped an update', async () => {
71 +    let finishRead: (rows: unknown[]) => void = () => {}
72 +    db.query.mockImplementationOnce(() => new Promise((resolve) => (finishRead = resolve)))
73 +    const pending = getFlags(['dark_mode'], 1_000)
74 +    db.query.mockResolvedValueOnce([{ ...row, enabled: false }])
75 +    await updateFlag('dark_mode', { enabled: false, rolloutPercent: 50, allowTenants: [] })
76 +    finishRead([row])
77 +    await pending
78 +    db.query.mockResolvedValueOnce([{ ...row, enabled: false }])
79 +    const states = await getFlags(['dark_mode'], 2_000)
80 +    expect(states.get('dark_mode')?.enabled).toBe(false)
81 +    expect(db.query).toHaveBeenCalledTimes(3)
82 +  })
83 +
84 +  it('drops the cached entry of a flag that was updated', async () => {
85 +    db.query.mockResolvedValueOnce([row])
86 +    await getFlags(['dark_mode'], 1_000)
87 +    db.query.mockResolvedValueOnce([{ ...row, enabled: false }])
88 +    await updateFlag('dark_mode', { enabled: false, rolloutPercent: 50, allowTenants: [] })
89 +    db.query.mockResolvedValueOnce([{ ...row, enabled: false }])
90 +    const states = await getFlags(['dark_mode'], 2_000)
91 +    expect(states.get('dark_mode')?.enabled).toBe(false)
92 +    expect(db.query).toHaveBeenCalledTimes(3)
93 +  })
94 +})


## File: 'src/flags/flags.ts'

@@ -0,0 +1,36 @@
__new hunk__
1 +import { createHash } from 'node:crypto'
2 +
3 +export const FLAG_NAMES = ['new_checkout', 'invoice_pdf_v2', 'bulk_export', 'dark_mode'] as const
4 +export type FlagName = (typeof FLAG_NAMES)[number]
5 +
6 +export interface FlagState {
7 +  name: FlagName
8 +  enabled: boolean
9 +  rolloutPercent: number
10 +  allowTenants: string[]
11 +}
12 +
13 +export interface FlagContext {
14 +  tenantId: string
15 +  userId: string
16 +}
17 +
18 +export function isFlagName(value: unknown): value is FlagName {
19 +  return typeof value === 'string' && (FLAG_NAMES as readonly string[]).includes(value)
20 +}
21 +
22 +/** Stable bucket 0-99 for a user and a flag; different flags put the same user in unrelated buckets. */
23 +export function bucketOf(name: FlagName, userId: string): number {
24 +  const digest = createHash('sha1').update(`${name}:${userId}`).digest('hex')
25 +  return parseInt(digest.slice(0, 8), 16) % 100
26 +}
27 +
28 +export function evaluate(flag: FlagState, context: FlagContext): boolean {
29 +  if (!flag.enabled) {
30 +    return false
31 +  }
32 +  if (flag.allowTenants.includes(context.tenantId)) {
33 +    return true
34 +  }
35 +  return bucketOf(flag.name, context.userId) < flag.rolloutPercent
36 +}


## File: 'src/flags/store.ts'

@@ -0,0 +1,85 @@
__new hunk__
1 +import { db } from '../db'
2 +import { FLAG_NAMES } from './flags'
3 +import type { FlagName, FlagState } from './flags'
4 +
5 +const TTL_MS = 30_000
6 +
7 +interface FlagRow {
8 +  name: FlagName
9 +  enabled: boolean
10 +  rollout_percent: number
11 +  allow_tenants: string[]
12 +}
13 +
14 +interface Cached {
15 +  state: FlagState
16 +  loadedAt: number
17 +}
18 +
19 +const cache = new Map<FlagName, Cached>()
20 +let generation = 0
21 +
22 +function toState(row: FlagRow): FlagState {
23 +  return {
24 +    name: row.name,
25 +    enabled: row.enabled,
26 +    rolloutPercent: row.rollout_percent,
27 +    allowTenants: row.allow_tenants,
28 +  }
29 +}
30 +
31 +/** Flags missing from the table are left out of the result and count as off. */
32 +export async function getFlags(
33 +  names: readonly FlagName[] = FLAG_NAMES,
34 +  now: number = Date.now(),
35 +): Promise<Map<FlagName, FlagState>> {
36 +  const result = new Map<FlagName, FlagState>()
37 +  const stale: FlagName[] = []
38 +  for (const name of names) {
39 +    const hit = cache.get(name)
40 +    if (hit !== undefined && now - hit.loadedAt < TTL_MS) {
41 +      result.set(name, hit.state)
42 +    } else {
43 +      stale.push(name)
44 +    }
45 +  }
46 +  if (stale.length > 0) {
47 +    const readGeneration = generation
48 +    const rows = await db.query<FlagRow>(
49 +      'SELECT name, enabled, rollout_percent, allow_tenants FROM feature_flags WHERE name = ANY($1)',
50 +      [stale],
51 +    )
52 +    for (const row of rows) {
53 +      const state = toState(row)
54 +      if (generation === readGeneration) {
55 +        cache.set(row.name, { state, loadedAt: now })
56 +      }
57 +      result.set(row.name, state)
58 +    }
59 +  }
60 +  return result
61 +}
62 +
63 +export interface FlagUpdate {
64 +  enabled: boolean
65 +  rolloutPercent: number
66 +  allowTenants: string[]
67 +}
68 +
69 +export async function updateFlag(name: FlagName, update: FlagUpdate): Promise<FlagState | null> {
70 +  const rows = await db.query<FlagRow>(
71 +    `UPDATE feature_flags
72 +        SET enabled = $2, rollout_percent = $3, allow_tenants = $4, updated_at = now()
73 +      WHERE name = $1
74 +      RETURNING name, enabled, rollout_percent, allow_tenants`,
75 +    [name, update.enabled, update.rolloutPercent, update.allowTenants],
76 +  )
77 +  generation += 1
78 +  cache.delete(name)
79 +  return rows[0] ? toState(rows[0]) : null
80 +}
81 +
82 +export function clearFlagCache(): void {
83 +  generation += 1
84 +  cache.clear()
85 +}


## File: 'src/me/routes.ts'

@@ -1,6 +1,8 @@ 
__new hunk__
1  import { Router } from 'express'
2  import { requireUser } from '../auth/session'
3 +import { FLAG_NAMES, evaluate } from '../flags/flags'
4 +import { getFlags } from '../flags/store'
5  import { getProfile } from '../users/profile'
6  
7  export const meRoutes = Router()
8  

@@ -7,7 +9,22 @@ 
__new hunk__
9  meRoutes.get('/me', requireUser, async (req, res, next) => {
10    try {
11      res.json(await getProfile(req.user.tenantId, req.user.id))
12    } catch (error) {
13      next(error)
14    }
15  })
16 +
17 +meRoutes.get('/me/flags', requireUser, async (req, res, next) => {
18 +  try {
19 +    const states = await getFlags()
20 +    const context = { tenantId: req.user.tenantId, userId: req.user.id }
21 +    const flags: Record<string, boolean> = {}
22 +    for (const name of FLAG_NAMES) {
23 +      const state = states.get(name)
24 +      flags[name] = state !== undefined && evaluate(state, context)
25 +    }
26 +    res.json({ flags })
27 +  } catch (error) {
28 +    next(error)
29 +  }
30 +})


## File: 'db/migrations/0092_feature_flags.sql'

@@ -0,0 +1,10 @@
__new hunk__
1 +CREATE TABLE feature_flags (
2 +  name             text PRIMARY KEY,
3 +  enabled          boolean NOT NULL DEFAULT false,
4 +  rollout_percent  integer NOT NULL DEFAULT 0 CHECK (rollout_percent BETWEEN 0 AND 100),
5 +  allow_tenants    uuid[] NOT NULL DEFAULT '{}',
6 +  updated_at       timestamptz NOT NULL DEFAULT now()
7 +);
8 +
9 +INSERT INTO feature_flags (name)
10 +VALUES ('new_checkout'), ('invoice_pdf_v2'), ('bulk_export'), ('dark_mode');
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: src/flags/store.ts
lines: 52-58
header: Stale Data Returned
content:
In `getFlags`, when a concurrent `updateFlag` completes while the `db.query` SELECT is in flight, the generation check correctly prevents caching the stale row, but `result.set(row.name, state)` still executes unconditionally. The caller of the overlapping read receives the pre-update flag state. In practice this window is narrow (the duration of the SELECT), and the next read will fetch fresh data, so impact is limited to a single in-flight response. If strict consistency is needed for the `/me/flags` endpoint, the `result.set` call could be moved inside the `if (generation === readGeneration)` guard, or the function could re-issue the query for affected names.

--- R02 ---
file: src/flags/store.ts
lines: 46-51
header: Cache Stampede
content:
`getFlags` has no in-flight request coalescing. When a cached entry passes its TTL, every concurrent caller sees it as stale and issues its own `SELECT ... WHERE name = ANY($1)` before any of them populates the cache. Since `/me/flags` calls `getFlags()` on every request, a burst of requests arriving right after the 30s expiry produces a spike of identical queries (one per concurrent request) on every TTL boundary. Under load this is a recurring database burst rather than a one-off. Consider keeping a map of in-flight promises keyed by flag name so concurrent callers await a single query.

--- R03 ---
file: src/flags/store.ts
lines: 77-78
header: Stale Cache
content:
`updateFlag` only invalidates the cache of the process that handled the request. In a multi-instance deployment, the other replicas keep serving the previous state from their in-memory cache for up to `TTL_MS` (30s) after an admin toggles a flag through the new `PUT /flags/:name` endpoint. This matters most for the emergency case: disabling a broken rollout will not take effect fleet-wide immediately. Consider broadcasting invalidation (e.g. Postgres LISTEN/NOTIFY or a message bus) or documenting the propagation delay.

=== END OF REMARKS ===
