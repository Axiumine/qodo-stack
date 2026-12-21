## PR Reviewer Guide 🔍

Here are some key observations to aid the review process:

### ⚠️ Risk checks: 2 finding(s) detected

- **Risky shapes (2):** `Removed JS/TS function` in `src/invitations/accept.ts`, `Removed JS/TS function` in `src/invitations/repository.ts`

### ⏱️ Estimated effort to review: 3 🔵🔵🔵⚪⚪

### 🧪 PR contains tests

### 🔒 No security concerns identified

### ⚡ Recommended focus areas for review

#### 
**Race condition**

The seat-limit check (countMembers) and the membership INSERT are not atomic. Two concurrent acceptInvitation calls for the same org can both read the same seatsUsed value, both pass the check, and both insert, exceeding the seat limit. This is a TOCTOU race that can be triggered by simultaneous invitation acceptances (e.g., a retry or two users clicking accept at the same time).



**Null pointer**

If the organization referenced by invite.orgId no longer exists (e.g., deleted after the invitation was created), orgs[0] is undefined and accessing .plan throws a TypeError, resulting in an unhandled 500 error instead of a proper error response.

**Suggested fix**

```text
const { rows: orgs } = await db.query('SELECT plan FROM organizations WHERE id = $1', [invite.orgId])
if (!orgs[0]) {
  throw new InvitationError('invalid')
}
const seatLimit = seatLimitFor(orgs[0].plan)
```



