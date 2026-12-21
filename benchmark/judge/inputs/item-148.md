# Judge input item-148

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-148.json. Use only this file and the rubric.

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


## File: 'src/db/pool.ts'

@@ -1,4 +1,25 @@ 
__new hunk__
1  import pg from 'pg'
2 +import type { PoolClient } from 'pg'
3  import { config } from '../config'
4  
5  export const pool = new pg.Pool({ connectionString: config.databaseUrl, max: 10 })
6 +
7 +export async function withTransaction<T>(work: (client: PoolClient) => Promise<T>): Promise<T> {
8 +  const client = await pool.connect()
9 +  let broken: Error | undefined
10 +  try {
11 +    await client.query('BEGIN')
12 +    const result = await work(client)
13 +    await client.query('COMMIT')
14 +    return result
15 +  } catch (error) {
16 +    try {
17 +      await client.query('ROLLBACK')
18 +    } catch (rollbackError) {
19 +      broken = rollbackError instanceof Error ? rollbackError : new Error(String(rollbackError))
20 +    }
21 +    throw error
22 +  } finally {
23 +    client.release(broken)
24 +  }
25 +}


## File: 'src/invites/invites.test.ts'

@@ -0,0 +1,85 @@
__new hunk__
1 +import { beforeEach, describe, expect, it, vi } from 'vitest'
2 +
3 +const client = { query: vi.fn() }
4 +vi.mock('../db/pool', () => ({ withTransaction: (work: (c: unknown) => unknown) => work(client) }))
5 +
6 +import { acceptInvite, createInvite } from './service'
7 +import { hashToken, newInviteToken, tokenMatches } from './tokens'
8 +
9 +beforeEach(() => {
10 +  client.query.mockReset()
11 +})
12 +
13 +describe('tokens', () => {
14 +  it('stores only the hash and matches the token it was made from', () => {
15 +    const { token, hash } = newInviteToken()
16 +    expect(hash).toBe(hashToken(token))
17 +    expect(hash).not.toContain(token)
18 +    expect(tokenMatches(token, hash)).toBe(true)
19 +    expect(tokenMatches(`${token}x`, hash)).toBe(false)
20 +  })
21 +
22 +  it('refuses a stored hash that is not a sha-256 hex digest', () => {
23 +    expect(tokenMatches('anything', 'abc')).toBe(false)
24 +  })
25 +})
26 +
27 +describe('createInvite', () => {
28 +  it('refuses members who are not admins', async () => {
29 +    client.query.mockResolvedValueOnce({ rows: [{ role: 'member' }] })
30 +    await expect(createInvite('o1', 'u1', 'ann@example.com', 'member')).rejects.toThrow(/only organisation admins/)
31 +    expect(client.query).toHaveBeenCalledTimes(1)
32 +  })
33 +
34 +  it('stores the address in lower case with the token hash', async () => {
35 +    client.query.mockResolvedValueOnce({ rows: [{ role: 'admin' }] }).mockResolvedValueOnce({ rows: [{ id: 'i1' }] })
36 +    const invite = await createInvite('o1', 'u1', ' Ann@Example.com ', 'admin')
37 +    const params = client.query.mock.calls[1][1] as unknown[]
38 +    expect(params.slice(0, 5)).toEqual(['o1', 'ann@example.com', 'admin', hashToken(invite.token), 'u1'])
39 +    expect(invite.id).toBe('i1')
40 +  })
41 +})
42 +
43 +describe('acceptInvite', () => {
44 +  const { token, hash } = newInviteToken()
45 +  const row = {
46 +    id: 'i1',
47 +    org_id: 'o1',
48 +    email: 'ann@example.com',
49 +    role: 'member',
50 +    token_hash: hash,
51 +    expires_at: String(Date.now() + 60_000),
52 +    accepted_at: null,
53 +  }
54 +
55 +  it('answers 404 for a wrong token', async () => {
56 +    client.query.mockResolvedValueOnce({ rows: [row] })
57 +    await expect(acceptInvite('i1', 'nope', 'u1')).rejects.toThrow(/invitation not found/)
58 +  })
59 +
60 +  it('answers 409 for an invitation that was already used', async () => {
61 +    client.query.mockResolvedValueOnce({ rows: [{ ...row, accepted_at: '2026-01-01T00:00:00Z' }] })
62 +    await expect(acceptInvite('i1', token, 'u1')).rejects.toThrow(/already used/)
63 +  })
64 +
65 +  it('refuses a user with another address', async () => {
66 +    client.query.mockResolvedValueOnce({ rows: [row] }).mockResolvedValueOnce({ rows: [{ email: 'bob@example.com' }] })
67 +    await expect(acceptInvite('i1', token, 'u2')).rejects.toThrow(/another address/)
68 +  })
69 +
70 +  it('adds the user with the invited role', async () => {
71 +    client.query
72 +      .mockResolvedValueOnce({ rows: [row] })
73 +      .mockResolvedValueOnce({ rows: [{ email: 'Ann@example.com' }] })
74 +      .mockResolvedValueOnce({ rowCount: 1 })
75 +      .mockResolvedValueOnce({ rows: [{}] })
76 +      .mockResolvedValueOnce({ rowCount: 0, rows: [] })
77 +      .mockResolvedValueOnce({ rowCount: 1 })
78 +    await expect(acceptInvite('i1', token, 'u1')).resolves.toEqual({ orgId: 'o1', joined: true })
79 +    expect(client.query.mock.calls[3][1]).toEqual(['org-member:o1:u1'])
80 +    expect(client.query.mock.calls[5]).toEqual([
81 +      'INSERT INTO org_members (org_id, user_id, role) VALUES ($1, $2, $3)',
82 +      ['o1', 'u1', 'member'],
83 +    ])
84 +  })
85 +})


## File: 'src/invites/service.ts'

@@ -0,0 +1,94 @@
__new hunk__
1 +import type { PoolClient } from 'pg'
2 +import { withTransaction } from '../db/pool'
3 +import { HttpError } from '../http/errors'
4 +import { INVITE_TTL_MS, newInviteToken, tokenMatches } from './tokens'
5 +
6 +export type Role = 'admin' | 'member'
7 +
8 +interface InviteRow {
9 +  id: string
10 +  org_id: string
11 +  email: string
12 +  role: Role
13 +  token_hash: string
14 +  expires_at: string
15 +  accepted_at: string | null
16 +}
17 +
18 +async function requireAdmin(client: PoolClient, orgId: string, userId: string): Promise<void> {
19 +  const { rows } = await client.query<{ role: string }>(
20 +    'SELECT role FROM org_members WHERE org_id = $1 AND user_id = $2',
21 +    [orgId, userId],
22 +  )
23 +  if (rows[0]?.role !== 'admin') {
24 +    throw new HttpError(403, 'only organisation admins can invite')
25 +  }
26 +}
27 +
28 +export async function createInvite(
29 +  orgId: string,
30 +  invitedBy: string,
31 +  email: string,
32 +  role: Role,
33 +): Promise<{ id: string; token: string; expiresAt: number }> {
34 +  const { token, hash } = newInviteToken()
35 +  const expiresAt = Date.now() + INVITE_TTL_MS
36 +  return withTransaction(async (client) => {
37 +    await requireAdmin(client, orgId, invitedBy)
38 +    const { rows } = await client.query<{ id: string }>(
39 +      `INSERT INTO org_invites (org_id, email, role, token_hash, invited_by, expires_at)
40 +       VALUES ($1, $2, $3, $4, $5, $6)
41 +       RETURNING id`,
42 +      [orgId, email.trim().toLowerCase(), role, hash, invitedBy, expiresAt],
43 +    )
44 +    return { id: rows[0].id, token, expiresAt }
45 +  })
46 +}
47 +
48 +export async function acceptInvite(
49 +  inviteId: string,
50 +  token: string,
51 +  userId: string,
52 +): Promise<{ orgId: string; joined: boolean }> {
53 +  return withTransaction(async (client) => {
54 +    const { rows } = await client.query<InviteRow>(
55 +      `SELECT id, org_id, email, role, token_hash, expires_at, accepted_at
56 +         FROM org_invites
57 +        WHERE id = $1
58 +          FOR UPDATE`,
59 +      [inviteId],
60 +    )
61 +    const invite = rows[0]
62 +    if (invite == null || !tokenMatches(token, invite.token_hash)) {
63 +      throw new HttpError(404, 'invitation not found')
64 +    }
65 +    if (invite.accepted_at !== null) {
66 +      throw new HttpError(409, 'invitation already used')
67 +    }
68 +    const now = Math.floor(Date.now() / 1000)
69 +    if (now > Number(invite.expires_at)) {
70 +      throw new HttpError(410, 'invitation expired')
71 +    }
72 +
73 +    const user = await client.query<{ email: string }>('SELECT email FROM users WHERE id = $1', [userId])
74 +    if (user.rows[0]?.email.trim().toLowerCase() !== invite.email) {
75 +      throw new HttpError(403, 'this invitation was sent to another address')
76 +    }
77 +
78 +    await client.query('UPDATE org_invites SET accepted_at = to_timestamp($2) WHERE id = $1', [invite.id, now])
79 +    await client.query('SELECT pg_advisory_xact_lock(hashtextextended($1, 0))', [`org-member:${invite.org_id}:${userId}`])
80 +    const member = await client.query('SELECT 1 FROM org_members WHERE org_id = $1 AND user_id = $2', [
81 +      invite.org_id,
82 +      userId,
83 +    ])
84 +    if (member.rowCount !== 0) {
85 +      return { orgId: invite.org_id, joined: false }
86 +    }
87 +    await client.query('INSERT INTO org_members (org_id, user_id, role) VALUES ($1, $2, $3)', [
88 +      invite.org_id,
89 +      userId,
90 +      invite.role,
91 +    ])
92 +    return { orgId: invite.org_id, joined: true }
93 +  })
94 +}


## File: 'src/invites/tokens.ts'

@@ -0,0 +1,19 @@
__new hunk__
1 +import { createHash, randomBytes, timingSafeEqual } from 'node:crypto'
2 +
3 +export const INVITE_TTL_MS = 7 * 24 * 60 * 60 * 1000
4 +
5 +export function hashToken(token: string): string {
6 +  return createHash('sha256').update(token, 'utf8').digest('hex')
7 +}
8 +
9 +export function newInviteToken(): { token: string; hash: string } {
10 +  const token = randomBytes(32).toString('base64url')
11 +  return { token, hash: hashToken(token) }
12 +}
13 +
14 +export function tokenMatches(presented: string, storedHash: string): boolean {
15 +  const actual = Buffer.from(hashToken(presented), 'hex')
16 +  const expected = Buffer.from(storedHash, 'hex')
17 +  if (actual.length !== expected.length) return false
18 +  return timingSafeEqual(actual, expected)
19 +}


## File: 'src/orgs/routes.ts'

@@ -1,12 +1,15 @@ 
__new hunk__
1  import { Router } from 'express'
2  import { requireUser } from '../auth/session'
3  import { db } from '../db'
4  import { HttpError } from '../http/errors'
5 +import { acceptInvite, createInvite, type Role } from '../invites/service'
6  
7  export const orgRoutes = Router()
8  
9  const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
10 +const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
11 +const ROLES: readonly string[] = ['admin', 'member']
12  
13  orgRoutes.get('/orgs/:orgId', requireUser, async (req, res, next) => {
14    try {
15      if (!UUID.test(req.params.orgId)) {

@@ -42,8 +45,39 @@ orgRoutes.get('/orgs/:orgId/members', requireUser, async (req, res, next) => {
__new hunk__
45          ORDER BY u.email`,
46        [req.params.orgId, req.user.id],
47      )
48      res.json({ members: rows })
49    } catch (error) {
50      next(error)
51    }
52  })
53 +
54 +orgRoutes.post('/orgs/:orgId/invites', requireUser, async (req, res, next) => {
55 +  try {
56 +    const { email, role = 'member' } = (req.body ?? {}) as { email?: unknown; role?: unknown }
57 +    if (!UUID.test(req.params.orgId)) {
58 +      throw new HttpError(404, 'organisation not found')
59 +    }
60 +    if (typeof email !== 'string' || email.length > 254 || !EMAIL.test(email)) {
61 +      throw new HttpError(400, 'email is not a valid address')
62 +    }
63 +    if (typeof role !== 'string' || !ROLES.includes(role)) {
64 +      throw new HttpError(400, 'role must be admin or member')
65 +    }
66 +    const invite = await createInvite(req.params.orgId, req.user.id, email, role as Role)
67 +    res.status(201).json({ id: invite.id, token: invite.token, expiresAt: new Date(invite.expiresAt).toISOString() })
68 +  } catch (error) {
69 +    next(error)
70 +  }
71 +})
72 +
73 +orgRoutes.post('/invites/:inviteId/accept', requireUser, async (req, res, next) => {
74 +  try {
75 +    const { token } = (req.body ?? {}) as { token?: unknown }
76 +    if (!UUID.test(req.params.inviteId) || typeof token !== 'string' || token === '') {
77 +      throw new HttpError(404, 'invitation not found')
78 +    }
79 +    res.json(await acceptInvite(req.params.inviteId, token, req.user.id))
80 +  } catch (error) {
81 +    next(error)
82 +  }
83 +})


## File: 'db/migrations/0092_org_invites.sql'

@@ -0,0 +1,15 @@
__new hunk__
1 +CREATE EXTENSION IF NOT EXISTS pgcrypto;
2 +
3 +CREATE TABLE org_invites (
4 +  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
5 +  org_id      uuid NOT NULL REFERENCES orgs (id) ON DELETE CASCADE,
6 +  email       text NOT NULL,
7 +  role        text NOT NULL CHECK (role IN ('admin', 'member')),
8 +  token_hash  text NOT NULL,
9 +  invited_by  uuid NOT NULL REFERENCES users (id),
10 +  expires_at  bigint NOT NULL,
11 +  accepted_at timestamptz,
12 +  created_at  timestamptz NOT NULL DEFAULT now()
13 +);
14 +
15 +CREATE INDEX org_invites_org_id_idx ON org_invites (org_id);
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (6) ===

--- R01 ---
file: src/invites/service.ts
lines: 69
header: Unit Mismatch
content:
`createInvite` stores `expires_at` in milliseconds (`Date.now() + INVITE_TTL_MS`), but `acceptInvite` compares it with `now`, which is in seconds (`Math.floor(Date.now() / 1000)`). Epoch seconds (about 1.7e9) are always far smaller than epoch milliseconds (about 1.7e12), so `now > Number(invite.expires_at)` is never true. The 410 "invitation expired" branch is unreachable, and every invitation stays acceptable forever, even though the TTL is meant to be 7 days. The test fixture also uses a millisecond `expires_at` and has no expired-invite case, so the tests do not catch this. Compare in milliseconds. Keep the seconds value only for `to_timestamp($2)`. Add a test for an expired invite.

--- R02 ---
file: src/invites/service.ts
lines: 68-71
header: Expiration Check Bug
content:
The expiration check compares `now` (seconds, from `Math.floor(Date.now() / 1000)`) against `Number(invite.expires_at)`, but `expires_at` is stored in **milliseconds** (set as `Date.now() + INVITE_TTL_MS` in `createInvite`). Since a millisecond timestamp is always far larger than a second timestamp, the condition `now > Number(invite.expires_at)` is always `false`, meaning the 410 "invitation expired" error is never thrown. Invites effectively never expire. The fix is to compare using milliseconds: `Date.now() > Number(invite.expires_at)`.

--- R03 ---
file: src/invites/service.ts
lines: 69
header: Unit Mismatch
content:
`createInvite` stores `expires_at` in milliseconds (`Date.now() + INVITE_TTL_MS`), but `acceptInvite` compares it with `now`, which is in seconds (`Math.floor(Date.now() / 1000)`). The seconds value is about 1000 times smaller than any stored millisecond timestamp, so `now > Number(invite.expires_at)` is never true. Invitations never expire, and the 7-day TTL is not enforced. A leaked or old invite token stays valid forever. The unit tests use a millisecond `expires_at` and never hit the expired path, so they don't catch this.

--- R04 ---
file: src/orgs/routes.ts
lines: 60-62
header: Validation Mismatch
content:
The route rejects emails with surrounding whitespace, while the service (and its test, which passes `' Ann@Example.com '`) is written to trim and normalise them. `EMAIL` is anchored with `^[^\s@]+`, so a pasted address such as `' ann@example.com '` fails the check and returns 400 instead of being accepted and stored lower-cased. Trim before validating so the route and the service agree.

--- R05 ---
file: src/invites/service.ts
lines: 68-71
header: Expiration check unit mismatch
content:
`expires_at` is stored in **milliseconds** (`Date.now() + INVITE_TTL_MS` in `createInvite`), but the expiration check in `acceptInvite` compares it against `now` which is in **seconds** (`Math.floor(Date.now() / 1000)`). Since a millisecond timestamp (~1.7 × 10¹²) is always greater than a second timestamp (~1.7 × 10⁹), the condition `now > Number(invite.expires_at)` will never be true, meaning invitations will never be treated as expired.

--- R06 ---
file: src/invites/service.ts
lines: 68-71
header: Possible Bug
content:
Invite expiry is never enforced. `createInvite` stores `expires_at` as `Date.now() + INVITE_TTL_MS` (milliseconds since epoch), but `acceptInvite` compares it against `Math.floor(Date.now() / 1000)` (seconds). Since a seconds value (~1.7e9) is always smaller than a milliseconds value (~1.7e12), the `410 invitation expired` branch is unreachable and invite tokens remain valid indefinitely, well past the intended 7-day TTL. The unit mismatch is masked by the test fixture, which also builds `expires_at` in milliseconds and never exercises an expired invite.

=== END OF REMARKS ===
