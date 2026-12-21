# Judge input item-122

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-122.json. Use only this file and the rubric.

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


## File: 'src/billing/plans.ts'

@@ -9,7 +9,17 @@ 
__new hunk__
9  export function monthlyPriceCents(plan: Plan): number {
10    return MONTHLY_PRICE_CENTS[plan]
11  }
12  
13 +const SEAT_LIMITS: Record<Plan, number> = {
14 +  free: 3,
15 +  team: 25,
16 +  business: 250,
17 +}
18 +
19 +export function seatLimitFor(plan: Plan): number {
20 +  return SEAT_LIMITS[plan]
21 +}
22 +
23  export function isPaid(plan: Plan): boolean {
24    return plan !== 'free'
25  }


## File: 'src/invitations/accept.ts'

@@ -1,7 +1,9 @@ 
__new hunk__
1  import { db } from '../db'
2 +import { seatLimitFor } from '../billing/plans'
3 +import { log } from '../logger'
4 +import { countMembers, findPendingInvitation, markAccepted } from './repository'
5 +import { AcceptResult } from './types'
6  
7  export class InvitationError extends Error {
8    constructor(readonly reason: 'invalid' | 'expired') {
9      super(`invitation ${reason}`)
__old hunk__
 import { db } from '../db'
-import { addMember } from '../members/repository'
-import { findInvite, markAccepted } from './repository'
 
 export class InvitationError extends Error {
   constructor(readonly reason: 'invalid' | 'expired') {
     super(`invitation ${reason}`)

@@ -8,9 +10,15 @@ export class InvitationError extends Error {
__new hunk__
10    }
11  }
12  
13 +export class SeatLimitError extends Error {
14 +  constructor(readonly orgId: string, readonly limit: number) {
15 +    super(`organization ${orgId} has reached its limit of ${limit} seats`)
16 +  }
17 +}
18 +
19 +export async function acceptInvitation(token: string, userId: string): Promise<AcceptResult> {
20 +  const invite = await findPendingInvitation(token)
21    if (!invite || invite.acceptedAt) {
22      throw new InvitationError('invalid')
23    }
24    if (invite.expiresAt.getTime() < Date.now()) {
__old hunk__
   }
 }
 
-export async function acceptInvitation(token: string, userId: string) {
-  const invite = await findInvite(token)
   if (!invite || invite.acceptedAt) {
     throw new InvitationError('invalid')
   }
   if (invite.expiresAt.getTime() < Date.now()) {

@@ -17,8 +25,21 @@ export async function acceptInvitation(token: string, userId: string) {
__new hunk__
25      throw new InvitationError('expired')
26    }
27  
28 +  const { rows: orgs } = await db.query('SELECT plan FROM organizations WHERE id = $1', [invite.orgId])
29 +  const seatLimit = seatLimitFor(orgs[0].plan)
30 +  const seatsUsed = await countMembers(invite.orgId)
31 +  if (seatsUsed >= seatLimit) {
32 +    log.warn({ orgId: invite.orgId, seatsUsed, seatLimit, inviteId: invite.id }, 'invitation rejected: no seats left')
33 +    throw new SeatLimitError(invite.orgId, seatLimit)
34 +  }
35 +
36 +  await db.query('INSERT INTO memberships (org_id, user_id, role) VALUES ($1, $2, $3)', [
37 +    invite.orgId,
38 +    userId,
39 +    invite.role,
40 +  ])
41    await markAccepted(invite.id)
42 +  log.info({ orgId: invite.orgId, userId, inviteId: invite.id, seatsUsed: seatsUsed + 1 }, 'invitation accepted')
43  
44 +  return { orgId: invite.orgId, role: invite.role, seatsUsed: seatsUsed + 1, seatLimit }
45  }
__old hunk__
     throw new InvitationError('expired')
   }
 
-  await addMember(invite.orgId, userId, invite.role)
   await markAccepted(invite.id)
 
-  return { orgId: invite.orgId, role: invite.role }
 }


## File: 'src/invitations/repository.ts'

@@ -2,9 +2,9 @@ 
__new hunk__
2  import { Invitation, NewInvitation } from './types'
3  
4  const COLUMNS = `id, org_id AS "orgId", email, role, expires_at AS "expiresAt", accepted_at AS "acceptedAt"`
5  
6 +export async function findPendingInvitation(token: string): Promise<Invitation | null> {
7    const { rows } = await db.query(`SELECT ${COLUMNS} FROM invitations WHERE token = $1`, [token])
8    return rows[0] ?? null
9  }
10  
__old hunk__
 import { Invitation, NewInvitation } from './types'
 
 const COLUMNS = `id, org_id AS "orgId", email, role, expires_at AS "expiresAt", accepted_at AS "acceptedAt"`
 
-export async function findInvite(token: string): Promise<Invitation | null> {
   const { rows } = await db.query(`SELECT ${COLUMNS} FROM invitations WHERE token = $1`, [token])
   return rows[0] ?? null
 }
 

@@ -19,13 +19,18 @@ 
__new hunk__
19  export async function createInvitation(input: NewInvitation, token: string): Promise<Invitation> {
20    const { rows } = await db.query(
21      `INSERT INTO invitations (org_id, email, role, invited_by, token, expires_at)
22       VALUES ($1, $2, $3, $4, $5, now() + interval '7 days')
23       RETURNING ${COLUMNS}`,
24      [input.orgId, input.email, input.role, input.invitedBy, token],
25    )
26    return rows[0]
27  }
28  
29  export async function markAccepted(id: string): Promise<void> {
30    await db.query('UPDATE invitations SET accepted_at = now() WHERE id = $1', [id])
31  }
32 +
33 +export async function countMembers(orgId: string): Promise<number> {
34 +  const { rows } = await db.query('SELECT count(*)::int AS n FROM memberships WHERE org_id = $1', [orgId])
35 +  return rows[0].n
36 +}


## File: 'src/invitations/routes.ts'

@@ -1,6 +1,6 @@ 
__new hunk__
1  import { Router } from 'express'
2 +import { acceptInvitation, InvitationError, SeatLimitError } from './accept'
3  import { listForOrg } from './repository'
4  import { requireAuth, requireOrgAdmin } from '../auth/middleware'
5  
6  export const invitations = Router()
__old hunk__
 import { Router } from 'express'
-import { acceptInvitation, InvitationError } from './accept'
 import { listForOrg } from './repository'
 import { requireAuth, requireOrgAdmin } from '../auth/middleware'
 
 export const invitations = Router()

@@ -12,11 +12,14 @@ 
__new hunk__
12  invitations.post('/invitations/:token/accept', requireAuth, async (req, res) => {
13    try {
14      const result = await acceptInvitation(req.params.token, req.user.id)
15      res.status(201).json(result)
16    } catch (error) {
17      if (error instanceof InvitationError) {
18        return res.status(error.reason === 'expired' ? 410 : 404).json({ error: error.reason })
19      }
20 +    if (error instanceof SeatLimitError) {
21 +      return res.status(409).json({ error: 'seat_limit_reached', limit: error.limit })
22 +    }
23      throw error
24    }
25  })


## File: 'src/invitations/types.ts'

@@ -1,13 +1,20 @@ 
__new hunk__
1  export interface Invitation {
2    id: string
3    orgId: string
4    email: string
5    role: 'admin' | 'member' | 'viewer'
6    expiresAt: Date
7    acceptedAt: Date | null
8  }
9  
10 +export interface AcceptResult {
11 +  orgId: string
12 +  role: Invitation['role']
13 +  seatsUsed: number
14 +  seatLimit: number
15 +}
16 +
17  export interface NewInvitation {
18    orgId: string
19    email: string
20    role: Invitation['role']


## File: 'test/invitations/accept.test.ts'

@@ -0,0 +1,54 @@
__new hunk__
1 +import { beforeEach, describe, expect, it } from 'vitest'
2 +import { db } from '../../src/db'
3 +import { acceptInvitation, InvitationError, SeatLimitError } from '../../src/invitations/accept'
4 +import { createInvitation } from '../../src/invitations/repository'
5 +import { resetDatabase, seedMembers, seedOrg, seedUser } from '../helpers'
6 +
7 +describe('acceptInvitation', () => {
8 +  beforeEach(async () => {
9 +    await resetDatabase()
10 +  })
11 +
12 +  it('adds the user as a member and marks the invitation as used', async () => {
13 +    const org = await seedOrg({ plan: 'team' })
14 +    const user = await seedUser('ann@example.com')
15 +    await seedMembers(org.id, 3)
16 +    const invite = await createInvitation(
17 +      { orgId: org.id, email: 'ann@example.com', role: 'member', invitedBy: org.ownerId },
18 +      'tok-ok',
19 +    )
20 +
21 +    const result = await acceptInvitation('tok-ok', user.id)
22 +
23 +    expect(result).toEqual({ orgId: org.id, role: 'member', seatsUsed: 4, seatLimit: 25 })
24 +    const { rows } = await db.query('SELECT accepted_at FROM invitations WHERE id = $1', [invite.id])
25 +    expect(rows[0].accepted_at).not.toBeNull()
26 +  })
27 +
28 +  it('refuses when the organization is full', async () => {
29 +    const org = await seedOrg({ plan: 'free' })
30 +    const user = await seedUser('bob@example.com')
31 +    await seedMembers(org.id, 3)
32 +    await createInvitation({ orgId: org.id, email: 'bob@example.com', role: 'viewer', invitedBy: org.ownerId }, 'tok-full')
33 +
34 +    await expect(acceptInvitation('tok-full', user.id)).rejects.toBeInstanceOf(SeatLimitError)
35 +    const { rows } = await db.query('SELECT count(*)::int AS n FROM memberships WHERE org_id = $1', [org.id])
36 +    expect(rows[0].n).toBe(3)
37 +  })
38 +
39 +  it('allows the last free seat', async () => {
40 +    const org = await seedOrg({ plan: 'free' })
41 +    const user = await seedUser('cy@example.com')
42 +    await seedMembers(org.id, 2)
43 +    await createInvitation({ orgId: org.id, email: 'cy@example.com', role: 'viewer', invitedBy: org.ownerId }, 'tok-last')
44 +
45 +    const result = await acceptInvitation('tok-last', user.id)
46 +
47 +    expect(result.seatsUsed).toBe(3)
48 +  })
49 +
50 +  it('rejects an unknown token', async () => {
51 +    const user = await seedUser('dee@example.com')
52 +    await expect(acceptInvitation('nope', user.id)).rejects.toBeInstanceOf(InvitationError)
53 +  })
54 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (22) ===

--- R01 ---
file: src/invitations/accept.ts
lines: 36-41
header: Data Integrity
content:
The `INSERT INTO memberships` and `markAccepted` are two separate queries with no transaction. If `markAccepted` fails (or the process crashes) after the insert succeeds, the invitation remains pending. A subsequent call to `acceptInvitation` with the same token will pass the `acceptedAt` check and insert a second membership row for the same user, creating a duplicate. Wrapping both operations in a single transaction prevents this.

--- R02 ---
file: src/invitations/accept.ts
lines: 28-29
header: Possible Bug
content:
`orgs[0]` can be `undefined` if the organization referenced by the invitation no longer exists (e.g. it was deleted after the invitation was created). Accessing `.plan` on `undefined` throws a `TypeError`, which is not caught by the route handler (it only handles `InvitationError` and `SeatLimitError`), resulting in an unhandled 500. A null check with a meaningful error (e.g. `InvitationError('invalid')`) should be added.

--- R03 ---
file: src/invitations/accept.ts
lines: 28-29
header: Unguarded Org Lookup
content:
orgs[0] is dereferenced without checking it exists, so a missing organization row throws a TypeError (500). Separately, orgs[0].plan is untyped (any), so an unknown plan value makes seatLimitFor return undefined; seatsUsed >= undefined is false, silently disabling the seat limit for that org.

--- R04 ---
file: src/invitations/accept.ts
lines: 36-41
header: Partial Failure
content:
The membership insert and `markAccepted` run as two independent queries. If `markAccepted` fails (connection drop, statement timeout), the user is already a member but the invitation is still pending; a retry then inserts a second membership row for the same user/org and inflates the seat count. Wrapping both statements in a single transaction would keep the two writes consistent.

--- R05 ---
file: src/invitations/accept.ts
lines: 36-41
header: Non-Atomic Writes
content:
The membership insert and `markAccepted` run as two independent queries with no transaction. If `markAccepted` fails (connection drop, statement timeout) after the insert succeeded, the user is a member but the invitation still has `accepted_at = NULL`, so the same token can be replayed and add a duplicate membership, consuming an extra seat. These two writes should be wrapped in a single transaction (ideally together with the seat count check).

--- R06 ---
file: src/invitations/accept.ts
lines: 28
header: Possible Bug
content:
The function `acceptInvitation` does not handle the case where `orgs` is empty (i.e., no organization is found with the given `invite.orgId`). This could lead to a runtime error when trying to access `orgs[0].plan`.

--- R07 ---
file: src/invitations/accept.ts
lines: 28-29
header: Possible Bug
content:
`orgs[0].plan` is dereferenced without checking that the organization row exists. If an invitation outlives its organization (org deleted, or invitation row pointing at a stale `org_id`), the query returns zero rows and this throws a `TypeError: Cannot read properties of undefined`, which the route rethrows as a 500 instead of a clean error response.

--- R08 ---
file: src/invitations/accept.ts
lines: 28-29
header: Missing Null Check
content:
The code accesses orgs[0].plan without checking if the orgs array is empty. If the organization referenced by the invitation doesn't exist in the database, orgs[0] will be undefined, causing a runtime TypeError when accessing .plan. This could happen due to data inconsistency or a bug in organization creation/deletion logic.

--- R09 ---
file: src/billing/plans.ts
lines: 19-21
header: Undefined Seat Limit
content:
SEAT_LIMITS[plan] returns undefined for any plan not present in the map (e.g., a new plan added to the database but not to this record). In acceptInvitation, seatsUsed >= undefined is always false, so the seat-limit check silently passes and the org can exceed its limit. Fail closed by throwing on an unknown plan.

--- R10 ---
file: src/invitations/accept.ts
lines: 28-29
header: Possible Bug
content:
If the organization referenced by `invite.orgId` no longer exists (e.g., it was deleted after the invitation was created), `orgs` will be an empty array and `orgs[0].plan` throws a `TypeError` instead of returning a proper error. This turns a missing-org case into an unhandled 500 rather than a clean rejection.

--- R11 ---
file: src/invitations/accept.ts
lines: 44
header: Possible Bug
content:
The function `acceptInvitation` does not handle the case where `seatsUsed` is negative or exceeds the `seatLimit` after incrementing. This could lead to inconsistent state if the database query returns an unexpected value.

--- R12 ---
file: src/invitations/accept.ts
lines: 28-41
header: Race Condition
content:
The seat-limit check (countMembers) and the INSERT INTO memberships are not in a transaction. Two concurrent accepts for the same org can both pass the check and both insert, exceeding the plan limit. Wrap the check, insert, and markAccepted in a single transaction (or use a serializable/advisory-lock approach) so the limit is enforced atomically.

--- R13 ---
file: src/invitations/accept.ts
lines: 28-29
header: Possible Bug
content:
`orgs[0].plan` is dereferenced without checking that the organization row exists. If an invitation outlives its organization (org deleted or hard-deleted without cleaning up invitations), the query returns zero rows and this throws a `TypeError: Cannot read properties of undefined`, which the route rethrows as a 500 instead of a clean rejection.

--- R14 ---
file: src/invitations/accept.ts
lines: 36-40
header: Duplicate Membership
content:
The INSERT INTO memberships has no guard against the user already being a member of the org (e.g., re-accepting an invitation or a user with an existing membership). This can create duplicate membership rows. Check for an existing membership first or use an upsert/ON CONFLICT clause.

--- R15 ---
file: src/invitations/accept.ts
lines: 19-21
header: Silent Bypass
content:
`seatLimitFor` is typed as returning `number`, but `SEAT_LIMITS[plan]` yields `undefined` for any plan value not present in the map (e.g. a newly added plan in the DB before this map is updated). `seatsUsed >= undefined` is always false, so the limit check silently passes and the organization gets unlimited seats rather than failing loudly. Consider throwing or defaulting to the lowest limit when the plan is unknown.

--- R16 ---
file: src/invitations/accept.ts
lines: 28-41
header: Race Condition
content:
The seat-limit check (`countMembers`) and the `INSERT INTO memberships` are separate, non-atomic queries. Two concurrent accept requests for the same near-full organization can both read `seatsUsed < seatLimit` and both insert, exceeding the limit. Wrapping the check and insert (and `markAccepted`) in a single database transaction would make the enforcement atomic.

--- R17 ---
file: src/invitations/accept.ts
lines: 36-41
header: Non-Atomic Insert
content:
The membership INSERT and markAccepted are separate statements. If markAccepted fails after the INSERT succeeds, the invitation stays pending while the membership row exists; a retry then inserts a duplicate membership. The two writes should be in one transaction.

--- R18 ---
file: src/invitations/accept.ts
lines: 28-29
header: Undefined Org Row
content:
orgs[0] is dereferenced without checking that the organization row exists. If the invitation references a missing org (or the query returns no rows), orgs[0].plan throws a TypeError instead of a meaningful error. Guard the row before use.

--- R19 ---
file: src/invitations/accept.ts
lines: 36-40
header: Duplicate Membership
content:
There is no check that the user is not already a member of the org before the raw INSERT. Re-accepting an invitation (e.g. after a partial failure) or inviting an existing member creates a duplicate membership row, inflating seatsUsed and bypassing the limit accounting.

--- R20 ---
file: src/invitations/accept.ts
lines: 30-41
header: Race Condition
content:
The seat check (countMembers) and the membership INSERT are not atomic. Two concurrent accepts for the last seat both read seatsUsed below the limit, both pass the check, and both insert, exceeding the plan's seat limit. The check-then-act needs to happen inside a transaction with a lock on the organization row (or an equivalent serialized guard).

--- R21 ---
file: src/invitations/accept.ts
lines: 30-34
header: Race Condition
content:
The seat check (`countMembers` followed by the membership insert) is not atomic, so two concurrent accept requests for the same organization can both read the same `seatsUsed` value, both pass the `seatsUsed >= seatLimit` check, and both insert a membership, pushing the org over its plan limit. This is easy to trigger by double-clicking the accept button or by two invited users accepting at the same moment. The check and the insert need to run in a single transaction with the organization row locked (e.g. `SELECT ... FOR UPDATE` on the org, or an `INSERT ... SELECT ... WHERE (SELECT count(*) FROM memberships ...) < $limit` guarded statement), or be enforced by a database constraint.

--- R22 ---
file: src/invitations/accept.ts
lines: 30-40
header: Race Condition
content:
The seat check (`countMembers` + comparison) and the membership `INSERT` are separate statements with no transaction or lock. Two invitations accepted concurrently for the same organization can both read the same `seatsUsed` value and both pass the check, pushing the org past its seat limit. This is easy to trigger when an admin invites several users and they accept at the same time. The check needs to be serialized, e.g. by locking the organization row (`SELECT ... FOR UPDATE`) or the seat count inside a transaction, or enforced by a constraint/`INSERT ... WHERE count < limit`.

=== END OF REMARKS ===
