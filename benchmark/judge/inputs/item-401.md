# Judge input item-401

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-401.json. Use only this file and the rubric.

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


## File: 'src/db/migrations/0021_memberships_unique.ts'

@@ -0,0 +1,9 @@
__new hunk__
1 +import { Db } from '../index'
2 +
3 +export async function up(db: Db): Promise<void> {
4 +  await db.query('CREATE UNIQUE INDEX IF NOT EXISTS memberships_org_user_key ON memberships (org_id, user_id)')
5 +}
6 +
7 +export async function down(db: Db): Promise<void> {
8 +  await db.query('DROP INDEX IF EXISTS memberships_org_user_key')
9 +}


## File: 'src/teams/accept-invite.ts'

@@ -1,38 +1,33 @@ 
__new hunk__
1  import { db } from '../db'
2 +import { log } from '../logger'
3 +import { InviteExpiredError, InviteNotFoundError } from './errors'
4 +import { reserveSeat } from './seats'
5  
6  export interface AcceptOutcome {
7    orgId: string
8    role: string
9 +  alreadyMember: boolean
10  }
11  
12  export async function acceptInvite(token: string, userId: string): Promise<AcceptOutcome> {
13 +  const outcome = await db.transaction(async (tx) => {
14 +    const { rows } = await tx.query(
15 +      `SELECT id, org_id AS "orgId", role, expires_at AS "expiresAt", accepted_at AS "acceptedAt"
16 +         FROM invitations WHERE token = $1 FOR UPDATE`,
17 +      [token],
18 +    )
19 +    const invite = rows[0]
20 +    if (!invite || invite.acceptedAt) {
21 +      throw new InviteNotFoundError()
22 +    }
23 +    if (invite.expiresAt.getTime() < Date.now()) {
24 +      throw new InviteExpiredError()
25 +    }
26  
27 +    const seat = await reserveSeat(tx, invite.orgId, userId, invite.role)
28 +    await tx.query('UPDATE invitations SET accepted_at = now() WHERE id = $1', [invite.id])
29 +    return { orgId: invite.orgId, role: invite.role, alreadyMember: !seat.inserted }
30 +  })
31 +  log.info({ orgId: outcome.orgId, userId, alreadyMember: outcome.alreadyMember }, 'invite accepted')
32 +  return outcome
33  }
__old hunk__
 import { db } from '../db'
-import { seatLimitFor } from '../billing/plans'
-import { InviteExpiredError, InviteNotFoundError, SeatLimitError } from './errors'
 
 export interface AcceptOutcome {
   orgId: string
   role: string
 }
 
 export async function acceptInvite(token: string, userId: string): Promise<AcceptOutcome> {
-  const { rows } = await db.query(
-    `SELECT id, org_id AS "orgId", role, expires_at AS "expiresAt", accepted_at AS "acceptedAt"
-       FROM invitations WHERE token = $1`,
-    [token],
-  )
-  const invite = rows[0]
-  if (!invite || invite.acceptedAt) {
-    throw new InviteNotFoundError()
-  }
-  if (invite.expiresAt.getTime() < Date.now()) {
-    throw new InviteExpiredError()
-  }
 
-  const { rows: orgs } = await db.query('SELECT plan FROM organizations WHERE id = $1', [invite.orgId])
-  const limit = seatLimitFor(orgs[0].plan)
-  const { rows: used } = await db.query('SELECT count(*)::int AS n FROM memberships WHERE org_id = $1', [invite.orgId])
-  if (used[0].n >= limit) {
-    throw new SeatLimitError(invite.orgId, limit)
-  }
-
-  await db.query('INSERT INTO memberships (org_id, user_id, role) VALUES ($1, $2, $3)', [
-    invite.orgId,
-    userId,
-    invite.role,
-  ])
-  await db.query('UPDATE invitations SET accepted_at = now() WHERE id = $1', [invite.id])
-  return { orgId: invite.orgId, role: invite.role }
 }


## File: 'src/teams/seats.ts'

@@ -0,0 +1,36 @@
__new hunk__
1 +import { Tx } from '../db'
2 +import { seatLimitFor } from '../billing/plans'
3 +import { SeatLimitError } from './errors'
4 +
5 +/**
6 + * Gives a user a seat in an organization, inside the caller's transaction.
7 + * The organization row is locked first, so two acceptances for the same organization run one after the other and
8 + * the count below cannot go stale before the insert.
9 + */
10 +export async function reserveSeat(tx: Tx, orgId: string, userId: string, role: string): Promise<{ inserted: boolean }> {
11 +  const { rows: orgs } = await tx.query('SELECT plan FROM organizations WHERE id = $1 FOR UPDATE', [orgId])
12 +  if (orgs.length === 0) {
13 +    throw new Error(`organization ${orgId} does not exist`)
14 +  }
15 +  const limit = seatLimitFor(orgs[0].plan)
16 +
17 +  const { rows: existing } = await tx.query('SELECT 1 FROM memberships WHERE org_id = $1 AND user_id = $2', [
18 +    orgId,
19 +    userId,
20 +  ])
21 +  if (existing.length > 0) {
22 +    return { inserted: false }
23 +  }
24 +
25 +  const { rows: used } = await tx.query('SELECT count(*)::int AS n FROM memberships WHERE org_id = $1', [orgId])
26 +  if (used[0].n >= limit) {
27 +    throw new SeatLimitError(orgId, limit)
28 +  }
29 +
30 +  const { rowCount } = await tx.query(
31 +    `INSERT INTO memberships (org_id, user_id, role) VALUES ($1, $2, $3)
32 +     ON CONFLICT (org_id, user_id) DO NOTHING`,
33 +    [orgId, userId, role],
34 +  )
35 +  return { inserted: rowCount === 1 }
36 +}


## File: 'test/teams/accept-invite.test.ts'

@@ -0,0 +1,75 @@
__new hunk__
1 +import { beforeEach, describe, expect, it } from 'vitest'
2 +import { db } from '../../src/db'
3 +import { acceptInvite } from '../../src/teams/accept-invite'
4 +import { InviteExpiredError, InviteNotFoundError, SeatLimitError } from '../../src/teams/errors'
5 +import { resetDatabase, seedInvite, seedMembers, seedOrg, seedUser } from '../helpers'
6 +
7 +async function memberCount(orgId: string): Promise<number> {
8 +  const { rows } = await db.query('SELECT count(*)::int AS n FROM memberships WHERE org_id = $1', [orgId])
9 +  return rows[0].n
10 +}
11 +
12 +describe('acceptInvite', () => {
13 +  beforeEach(async () => {
14 +    await resetDatabase()
15 +  })
16 +
17 +  it('adds the member and consumes the invitation', async () => {
18 +    const org = await seedOrg({ plan: 'team' })
19 +    const user = await seedUser('ann@example.com')
20 +    await seedInvite(org.id, 'tok-1', { role: 'admin' })
21 +
22 +    const outcome = await acceptInvite('tok-1', user.id)
23 +
24 +    expect(outcome).toEqual({ orgId: org.id, role: 'admin', alreadyMember: false })
25 +    await expect(acceptInvite('tok-1', user.id)).rejects.toBeInstanceOf(InviteNotFoundError)
26 +  })
27 +
28 +  it('does not use a second seat for someone who is already a member', async () => {
29 +    const org = await seedOrg({ plan: 'free' })
30 +    const user = await seedUser('bob@example.com')
31 +    await seedMembers(org.id, 2)
32 +    await db.query('INSERT INTO memberships (org_id, user_id, role) VALUES ($1, $2, $3)', [org.id, user.id, 'viewer'])
33 +    await seedInvite(org.id, 'tok-2')
34 +
35 +    const outcome = await acceptInvite('tok-2', user.id)
36 +
37 +    expect(outcome.alreadyMember).toBe(true)
38 +    expect(await memberCount(org.id)).toBe(3)
39 +  })
40 +
41 +  it('refuses when no seat is left and leaves the invitation usable', async () => {
42 +    const org = await seedOrg({ plan: 'free' })
43 +    const user = await seedUser('cy@example.com')
44 +    await seedMembers(org.id, 3)
45 +    await seedInvite(org.id, 'tok-3')
46 +
47 +    await expect(acceptInvite('tok-3', user.id)).rejects.toBeInstanceOf(SeatLimitError)
48 +
49 +    await db.query('DELETE FROM memberships WHERE org_id = $1', [org.id])
50 +    await expect(acceptInvite('tok-3', user.id)).resolves.toMatchObject({ orgId: org.id })
51 +  })
52 +
53 +  it('lets only one of two simultaneous acceptances take the last seat', async () => {
54 +    const org = await seedOrg({ plan: 'free' })
55 +    const first = await seedUser('d1@example.com')
56 +    const second = await seedUser('d2@example.com')
57 +    await seedMembers(org.id, 2)
58 +    await seedInvite(org.id, 'tok-a')
59 +    await seedInvite(org.id, 'tok-b')
60 +
61 +    const results = await Promise.allSettled([acceptInvite('tok-a', first.id), acceptInvite('tok-b', second.id)])
62 +
63 +    expect(results.filter((r) => r.status === 'fulfilled')).toHaveLength(1)
64 +    expect(results.filter((r) => r.status === 'rejected')).toHaveLength(1)
65 +    expect(await memberCount(org.id)).toBe(3)
66 +  })
67 +
68 +  it('rejects expired invitations', async () => {
69 +    const org = await seedOrg({ plan: 'team' })
70 +    const user = await seedUser('ed@example.com')
71 +    await seedInvite(org.id, 'tok-old', { expiresInDays: -1 })
72 +
73 +    await expect(acceptInvite('tok-old', user.id)).rejects.toBeInstanceOf(InviteExpiredError)
74 +  })
75 +})


## File: 'docs/seat-limits.md'

@@ -0,0 +1,16 @@
__new hunk__
1 +# Seat limits
2 +
3 +Every organization has a seat limit that depends on its plan (`src/billing/plans.ts`). A seat is one row in
4 +`memberships`.
5 +
6 +Accepting an invitation runs in a single transaction:
7 +
8 +1. the invitation row is locked (`FOR UPDATE`), so a token can only be used once;
9 +2. the organization row is locked, so acceptances for the same organization are serialized;
10 +3. a user who is already a member keeps the existing membership and does not use another seat;
11 +4. otherwise the seats in use are counted and, if the limit is reached, the request fails with `SeatLimitError`
12 +   (HTTP 409);
13 +5. the membership is inserted with `ON CONFLICT (org_id, user_id) DO NOTHING`, backed by the unique index from
14 +   migration `0021_memberships_unique`.
15 +
16 +Locking the organization row also means that two people accepting at the same time cannot both take the last seat.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: src/db/migrations/0021_memberships_unique.ts
lines: 4
header: Table Locking
content:
The index is built without `CONCURRENTLY`, which takes a write-blocking lock on `memberships` for the duration of the build. On a large memberships table this stalls all membership writes (joins, removals, plan changes) for the whole migration window. If the table is big enough to matter, build the index outside the transaction with `CREATE UNIQUE INDEX CONCURRENTLY` (and guard against it being run inside a transaction block).

--- R02 ---
file: src/teams/seats.ts
lines: 12-14
header: Raw Error
content:
When the organization row is missing (e.g. an invitation that outlives the org, or an org deleted between invite creation and acceptance), a plain `Error` is thrown. Inside `acceptInvite` this escapes as an unhandled failure and surfaces as a 500 rather than a domain error the HTTP layer can map to a status code, unlike the other failure modes here (`InviteNotFoundError`, `InviteExpiredError`, `SeatLimitError`). Throw a dedicated not-found error type instead.

--- R03 ---
file: src/db/migrations/0021_memberships_unique.ts
lines: 3-5
header: Migration Failure
content:
`CREATE UNIQUE INDEX` aborts with a unique-violation error if the `memberships` table already contains duplicate `(org_id, user_id)` rows. Such duplicates are plausible in existing data: the previous `acceptInvite` did a count check followed by a plain `INSERT` with no conflict handling, so two concurrent acceptances of different invites for the same user could both insert. The migration would then fail and block the deploy, with no indication of which org/user is duplicated. Deduplicate (or fail with a descriptive error listing the offending rows) before creating the index.

--- R04 ---
file: src/teams/accept-invite.ts
lines: 27-29
header: Role Mismatch
content:
When the user is already a member, `reserveSeat` returns `inserted: false` and the existing membership role is left untouched, but the outcome still reports `role: invite.role` (the invited role) and the invitation is consumed. A caller that uses `outcome.role` to grant or display permissions will report the invited role instead of the role the user actually holds. Either return the stored membership role or skip consuming the invitation in the `alreadyMember` case.

=== END OF REMARKS ===
