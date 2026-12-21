# Judge input item-126

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-126.json. Use only this file and the rubric.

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


## File: 'src/auth/login.ts'

@@ -1,22 +1,24 @@ 
__new hunk__
1  import { sendMail } from '../mail'
2  import { verifyPassword } from './passwords'
3  import { createResetToken } from './reset'
4  import { issueSession } from './sessions'
5 +import { log } from '../logger'
6 +import { findByEmail, normalizeEmail } from './users'
7  
8  export class InvalidCredentials extends Error {}
9  
10  export async function login(email: string, password: string) {
11 +  const user = await findByEmail(normalizeEmail(email))
12    if (!user || !(await verifyPassword(password, user.passwordHash))) {
13 +    log.info({ userId: user?.id }, 'login failed')
14      throw new InvalidCredentials()
15    }
16    return issueSession(user)
17  }
18  
19  export async function requestPasswordReset(email: string): Promise<void> {
20 +  const user = await findByEmail(normalizeEmail(email))
21    if (!user) {
22      // answer the same way for unknown addresses
23      return
24    }
__old hunk__
 import { sendMail } from '../mail'
 import { verifyPassword } from './passwords'
 import { createResetToken } from './reset'
 import { issueSession } from './sessions'
-import { findByEmail } from './users'
 
 export class InvalidCredentials extends Error {}
 
 export async function login(email: string, password: string) {
-  const user = await findByEmail(email.trim().toLowerCase())
   if (!user || !(await verifyPassword(password, user.passwordHash))) {
     throw new InvalidCredentials()
   }
   return issueSession(user)
 }
 
 export async function requestPasswordReset(email: string): Promise<void> {
-  const user = await findByEmail(email.trim().toLowerCase())
   if (!user) {
     // answer the same way for unknown addresses
     return
   }


## File: 'src/auth/routes.ts'

@@ -1,7 +1,8 @@ 
__new hunk__
1  import { Router } from 'express'
2  import { InvalidCredentials, login, requestPasswordReset } from './login'
3  import { requireAuth } from './middleware'
4 +import { changeEmail, EmailTakenError, InvalidRegistrationError, registerUser } from './users'
5  
6  export const auth = Router()
7  
8  auth.post('/login', async (req, res) => {

@@ -19,4 +20,38 @@ 
__new hunk__
20  auth.post('/password-reset', async (req, res) => {
21    await requestPasswordReset(String(req.body.email ?? ''))
22    res.status(202).end()
23  })
24 +
25 +auth.post('/register', async (req, res) => {
26 +  try {
27 +    const user = await registerUser({
28 +      email: String(req.body.email ?? ''),
29 +      name: String(req.body.name ?? ''),
30 +      password: String(req.body.password ?? ''),
31 +    })
32 +    res.status(201).json({ id: user.id, email: user.email })
33 +  } catch (error) {
34 +    if (error instanceof EmailTakenError) {
35 +      return res.status(409).json({ error: 'email_taken' })
36 +    }
37 +    if (error instanceof InvalidRegistrationError) {
38 +      return res.status(422).json({ error: error.message })
39 +    }
40 +    throw error
41 +  }
42 +})
43 +
44 +auth.put('/me/email', requireAuth, async (req, res) => {
45 +  try {
46 +    const user = await changeEmail(req.user.id, String(req.body.email ?? ''))
47 +    res.json({ id: user.id, email: user.email, emailVerified: user.emailVerified })
48 +  } catch (error) {
49 +    if (error instanceof EmailTakenError) {
50 +      return res.status(409).json({ error: 'email_taken' })
51 +    }
52 +    if (error instanceof InvalidRegistrationError) {
53 +      return res.status(422).json({ error: error.message })
54 +    }
55 +    throw error
56 +  }
57 +})


## File: 'src/auth/types.ts'

@@ -1,12 +1,18 @@ 
__new hunk__
1  export interface User {
2    id: string
3    email: string
4    name: string
5    passwordHash: string
6    emailVerified: boolean
7  }
8  
9 +export interface RegisterInput {
10 +  email: string
11 +  name: string
12 +  password: string
13 +}
14 +
15  export interface Session {
16    token: string
17    userId: string
18    expiresAt: Date


## File: 'src/auth/users.ts'

@@ -1,10 +1,32 @@ 
__new hunk__
1  import { db } from '../db'
2 +import { log } from '../logger'
3  import { hashPassword } from './passwords'
4 +import { RegisterInput, User } from './types'
5  
6  export class EmailTakenError extends Error {}
7  
8 +export class InvalidRegistrationError extends Error {}
9 +
10 +const EMAIL_SHAPE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
11 +const MIN_PASSWORD_LENGTH = 10
12 +
13 +export function normalizeEmail(email: string): string {
14 +  return email.trim().toLowerCase()
15 +}
16 +
17 +function assertValidRegistration(input: RegisterInput): void {
18 +  if (!EMAIL_SHAPE.test(input.email.trim())) {
19 +    throw new InvalidRegistrationError('email address is not valid')
20 +  }
21 +  if (input.password.length < MIN_PASSWORD_LENGTH) {
22 +    throw new InvalidRegistrationError(`password must have at least ${MIN_PASSWORD_LENGTH} characters`)
23 +  }
24 +  if (input.name.trim().length === 0) {
25 +    throw new InvalidRegistrationError('name is required')
26 +  }
27 +}
28 +
29  const USER_COLUMNS = `id, email, name, password_hash AS "passwordHash", email_verified AS "emailVerified"`
30  
31  export async function findByEmail(email: string): Promise<User | null> {
32    const { rows } = await db.query(`SELECT ${USER_COLUMNS} FROM users WHERE email = $1`, [email])
__old hunk__
 import { db } from '../db'
 import { hashPassword } from './passwords'
-import { User } from './types'
 
 export class EmailTakenError extends Error {}
 
 const USER_COLUMNS = `id, email, name, password_hash AS "passwordHash", email_verified AS "emailVerified"`
 
 export async function findByEmail(email: string): Promise<User | null> {
   const { rows } = await db.query(`SELECT ${USER_COLUMNS} FROM users WHERE email = $1`, [email])

@@ -14,11 +36,12 @@ 
__new hunk__
36  export async function findById(id: string): Promise<User | null> {
37    const { rows } = await db.query(`SELECT ${USER_COLUMNS} FROM users WHERE id = $1`, [id])
38    return rows[0] ?? null
39  }
40  
41 +export async function registerUser(input: RegisterInput): Promise<User> {
42 +  assertValidRegistration(input)
43 +  const email = input.email.trim()
44    const existing = await findByEmail(email)
45    if (existing) {
46      throw new EmailTakenError()
47    }
__old hunk__
 export async function findById(id: string): Promise<User | null> {
   const { rows } = await db.query(`SELECT ${USER_COLUMNS} FROM users WHERE id = $1`, [id])
   return rows[0] ?? null
 }
 
-export async function registerUser(input: { email: string; name: string; password: string }): Promise<User> {
-  const email = input.email.trim().toLowerCase()
   const existing = await findByEmail(email)
   if (existing) {
     throw new EmailTakenError()
   }

@@ -25,7 +48,25 @@ export async function registerUser(input: { email: string; name: string; passwor
__new hunk__
48    const passwordHash = await hashPassword(input.password)
49    const { rows } = await db.query(
50      `INSERT INTO users (email, name, password_hash) VALUES ($1, $2, $3) RETURNING ${USER_COLUMNS}`,
51      [email, input.name.trim(), passwordHash],
52    )
53 +  log.info({ userId: rows[0].id }, 'user registered')
54 +  return rows[0]
55 +}
56 +
57 +export async function changeEmail(userId: string, newEmail: string): Promise<User> {
58 +  const email = normalizeEmail(newEmail)
59 +  if (!EMAIL_SHAPE.test(email)) {
60 +    throw new InvalidRegistrationError('email address is not valid')
61 +  }
62 +  const existing = await findByEmail(email)
63 +  if (existing && existing.id !== userId) {
64 +    throw new EmailTakenError()
65 +  }
66 +  const { rows } = await db.query(
67 +    `UPDATE users SET email = $2, email_verified = false, updated_at = now() WHERE id = $1 RETURNING ${USER_COLUMNS}`,
68 +    [userId, email],
69 +  )
70 +  log.info({ userId }, 'email address changed')
71    return rows[0]
72  }


## File: 'src/db/migrations/0014_users_email_unique.ts'

@@ -0,0 +1,9 @@
__new hunk__
1 +import { Db } from '../index'
2 +
3 +export async function up(db: Db): Promise<void> {
4 +  await db.query('CREATE UNIQUE INDEX IF NOT EXISTS users_email_key ON users (email)')
5 +}
6 +
7 +export async function down(db: Db): Promise<void> {
8 +  await db.query('DROP INDEX IF EXISTS users_email_key')
9 +}


## File: 'test/auth/email.test.ts'

@@ -0,0 +1,72 @@
__new hunk__
1 +import { beforeEach, describe, expect, it } from 'vitest'
2 +import { login } from '../../src/auth/login'
3 +import {
4 +  changeEmail,
5 +  EmailTakenError,
6 +  InvalidRegistrationError,
7 +  normalizeEmail,
8 +  registerUser,
9 +} from '../../src/auth/users'
10 +import { resetDatabase, seedUser } from '../helpers'
11 +
12 +describe('normalizeEmail', () => {
13 +  it('trims and lowercases', () => {
14 +    expect(normalizeEmail('  Ann@Example.COM ')).toBe('ann@example.com')
15 +  })
16 +})
17 +
18 +describe('registerUser', () => {
19 +  beforeEach(async () => {
20 +    await resetDatabase()
21 +  })
22 +
23 +  it('registers a user that can then log in', async () => {
24 +    const user = await registerUser({ email: 'ann@example.com', name: 'Ann', password: 'correct horse battery' })
25 +
26 +    const session = await login('ann@example.com', 'correct horse battery')
27 +
28 +    expect(session.userId).toBe(user.id)
29 +  })
30 +
31 +  it('refuses an address that is already registered', async () => {
32 +    await registerUser({ email: 'ann@example.com', name: 'Ann', password: 'correct horse battery' })
33 +
34 +    await expect(
35 +      registerUser({ email: 'ann@example.com', name: 'Ann Two', password: 'another long password' }),
36 +    ).rejects.toBeInstanceOf(EmailTakenError)
37 +  })
38 +
39 +  it('validates the input', async () => {
40 +    await expect(registerUser({ email: 'nope', name: 'Ann', password: 'correct horse battery' })).rejects.toBeInstanceOf(
41 +      InvalidRegistrationError,
42 +    )
43 +    await expect(registerUser({ email: 'ann@example.com', name: ' ', password: 'correct horse battery' })).rejects.toThrow(
44 +      /name is required/,
45 +    )
46 +    await expect(registerUser({ email: 'ann@example.com', name: 'Ann', password: 'short' })).rejects.toThrow(
47 +      /at least 10/,
48 +    )
49 +  })
50 +})
51 +
52 +describe('changeEmail', () => {
53 +  beforeEach(async () => {
54 +    await resetDatabase()
55 +  })
56 +
57 +  it('stores the normalized address and asks for a new verification', async () => {
58 +    const user = await seedUser('old@example.com')
59 +
60 +    const updated = await changeEmail(user.id, '  New@Example.com ')
61 +
62 +    expect(updated.email).toBe('new@example.com')
63 +    expect(updated.emailVerified).toBe(false)
64 +  })
65 +
66 +  it('refuses an address used by someone else, whatever its case', async () => {
67 +    const user = await seedUser('old@example.com')
68 +    await seedUser('taken@example.com')
69 +
70 +    await expect(changeEmail(user.id, 'TAKEN@example.com')).rejects.toBeInstanceOf(EmailTakenError)
71 +  })
72 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (21) ===

--- R01 ---
file: src/auth/login.ts
lines: 13
header: Possible Bug
content:
The `log.info` call on line 13 may fail if `user` is null, as the `user?.id` access is safe but the object passed to `log.info` could still cause issues if the logger expects specific properties. This could lead to runtime errors if the logger is not defensive.

--- R02 ---
file: src/db/migrations/0014_users_email_unique.ts
lines: 4
header: Migration Risk
content:
`CREATE UNIQUE INDEX` aborts if the `users` table already contains duplicate addresses (for example rows differing only by case, which the previously non-normalized registration path could produce), and the migration has no dedupe/normalization step, so the deploy fails and leaves the migration in a failed state. It also takes a write-blocking lock for the duration of the build; consider normalizing/deduping existing rows first (or building the index concurrently) before enforcing uniqueness.

--- R03 ---
file: src/auth/users.ts
lines: 66-71
header: Possible Bug
content:
`changeEmail` returns `rows[0]` unconditionally. If the account no longer exists (e.g. a session token that outlives a deleted user), the `UPDATE ... WHERE id = $1` matches zero rows, `rows[0]` is `undefined`, and the `/me/email` handler then dereferences `user.id` in `res.json(...)`, producing a TypeError and a 500 instead of a clear 404/401.

--- R04 ---
file: src/auth/routes.ts
lines: 33-41
header: Unhandled Error
content:
Both `registerUser` and `changeEmail` do a check-then-write (`findByEmail` then INSERT/UPDATE). With the new unique index, two concurrent requests for the same address can both pass the check, and the second write raises a Postgres unique-violation (SQLSTATE 23505). That error is not an `EmailTakenError` or `InvalidRegistrationError`, so it is rethrown and the client gets a 500 instead of 409.

--- R05 ---
file: src/auth/users.ts
lines: 66-71
header: Missing Guard
content:
`changeEmail` returns `rows[0]` without checking that the UPDATE matched a row. If `userId` no longer exists (deleted account, stale session), the query returns zero rows, `undefined` is returned despite the `Promise<User>` signature, and the `PUT /me/email` handler throws a TypeError on `user.id`, producing a 500. The success log is also emitted even when nothing was changed.

--- R06 ---
file: src/auth/users.ts
lines: 43-44
header: Email not normalized on register
content:
registerUser validates the trimmed email but stores `input.email.trim()` without lowercasing, while login and requestPasswordReset now normalize with normalizeEmail(). A user registering with 'Ann@Example.com' will be stored as-is, then login with 'ann@example.com' (normalized) will not find the account and will fail with InvalidCredentials. It also defeats the new unique index: 'ann@example.com' and 'ANN@example.com' can both be registered because the duplicate check uses the unnormalized value. Use normalizeEmail(input.email) for the stored/checked email.

--- R07 ---
file: src/auth/users.ts
lines: 41-43
header: Possible Bug
content:
`registerUser` now stores `input.email.trim()` without lowercasing, while `login` and `requestPasswordReset` look users up with `normalizeEmail` (lowercase). A user registering `Ann@Example.com` is stored with that mixed-case address but can never log in, because login searches for `ann@example.com`. The new unique index is case-sensitive, so `Ann@Example.com` and `ann@example.com` also create two separate accounts, one of which is unreachable.

--- R08 ---
file: src/auth/users.ts
lines: 41-71
header: Unique-index race
content:
registerUser and changeEmail check for an existing email and then write without a transaction or unique-violation handling. The unique index added by migration `0014_users_email_unique` means two concurrent registrations of the same address, or a changeEmail racing with a registration, both pass the check and the second write fails with a unique-constraint error that escapes as an unhandled 500 instead of a clean 409. Fixing it requires serializing the check and write (transaction or retry on the unique violation).

--- R09 ---
file: src/auth/users.ts
lines: 48-52
header: Error Handling
content:
The check-then-insert in `registerUser` is not atomic, and the new unique index in migration 0014 is the only thing preventing duplicate rows. When two concurrent registrations race for the same address, the `INSERT` raises a Postgres unique violation (SQLSTATE 23505) that is not translated into `EmailTakenError`, so the `/register` handler rethrows and the client gets a 500 instead of the intended 409. Catch the unique-violation error code around the insert and rethrow it as `EmailTakenError`.

--- R10 ---
file: src/auth/users.ts
lines: 43
header: Normalization regression
content:
registerUser trims but does not lowercase the email before the duplicate check and INSERT, while login and requestPasswordReset look up users through normalizeEmail. Registering `Ann@Example.COM` stores a mixed-case address that login can never find (it normalizes to `ann@example.com`), locking the new account out, and the unique index treats case variants as distinct so two accounts can exist for one address. The previous code lowercased on insert, so this refactor introduces the regression.

--- R11 ---
file: src/auth/routes.ts
lines: 33-41
header: Unhandled Error
content:
The new unique index on `users.email` means a concurrent registration race can produce a DB unique-constraint violation. The `/register` handler only catches `EmailTakenError` and `InvalidRegistrationError`, so the DB error falls through to `throw error` and returns a 500 instead of the expected 409. The same applies to the `/me/email` handler.

--- R12 ---
file: src/auth/users.ts
lines: 17-27
header: Possible Bug
content:
The `assertValidRegistration` function on line 17 does not validate the normalized email (after trimming and lowercasing) but the original input. This could lead to inconsistent validation where an email might pass validation before normalization but fail after.

--- R13 ---
file: src/db/migrations/0014_users_email_unique.ts
lines: 4
header: Migration Failure
content:
`CREATE UNIQUE INDEX` fails outright if the `users` table already contains two rows whose emails differ only by case or surrounding whitespace (e.g. `Ann@x.com` and `ann@x.com`), which is exactly the state the previous non-normalized `registerUser` could produce. The migration then aborts and the whole migration run is blocked. Resolve/normalize duplicates (or fail with an explicit, actionable error listing the conflicting rows) before creating the index.

--- R14 ---
file: src/auth/users.ts
lines: 44-52
header: Unhandled race on unique email
content:
Both registerUser and changeEmail do a check-then-insert/update. Under concurrent requests (or a race between the check and the insert), the new unique index will raise a constraint violation that is not mapped to EmailTakenError, so the route will rethrow and return a 500 instead of a 409. Catch the unique-violation error and translate it to EmailTakenError.

--- R15 ---
file: src/auth/login.ts
lines: 13
header: Security Issue
content:
Logging user ID on failed login attempts enables user enumeration attacks. An attacker can determine if a user exists by observing different log entries or timing differences. This should not log any user-specific information when authentication fails.

--- R16 ---
file: src/db/migrations/0014_users_email_unique.ts
lines: 4
header: Duplicate-data migration failure
content:
CREATE UNIQUE INDEX fails outright if the users table already contains rows with duplicate emails, e.g. addresses differing only by case from rows inserted before normalization was enforced, or seeded or directly inserted rows. The migration would block deployment mid-way; it needs a pre-flight duplicate check and a defined dedupe policy before creating the index.

--- R17 ---
file: src/auth/users.ts
lines: 43
header: Bug
content:
The registerUser function only trims the email but does not lowercase it, while other functions (login, requestPasswordReset, changeEmail) use normalizeEmail which lowercases emails. This inconsistency allows duplicate emails with different cases to be registered, violating the unique email constraint.

--- R18 ---
file: src/auth/users.ts
lines: 43
header: Possible Bug
content:
`registerUser` now stores `input.email.trim()` instead of the previously used `trim().toLowerCase()`, while `login` and `requestPasswordReset` look users up with `normalizeEmail()` (lowercased). A user who registers with a mixed-case address (e.g. `Ann@Example.COM`) is stored verbatim, so the new unique index also permits a second account for `ann@example.com`, and the owner can never log in or reset their password because the lookup normalizes to lowercase. The added tests only use already-lowercase addresses, so this path is uncovered.

--- R19 ---
file: src/auth/users.ts
lines: 43
header: Missing email normalization
content:
`registerUser` stores the email with only `.trim()` (line 43), while `login` and `changeEmail` both call `normalizeEmail` (which also lowercases). A user who registers with `Ann@Example.COM` will have that mixed-case string stored in the DB, but every subsequent login attempt normalizes the input to `ann@example.com`, so `findByEmail` will never match and the user can never log in. The fix is to use `normalizeEmail(input.email)` here as well.

--- R20 ---
file: src/auth/users.ts
lines: 66-71
header: Missing user row handling
content:
changeEmail returns rows[0] without checking it exists. If the userId in the session no longer exists (deleted account), rows[0] is undefined and the route handler will throw on user.id, producing a 500. Return null or throw a handled error when rows[0] is missing.

--- R21 ---
file: src/auth/users.ts
lines: 43
header: Possible Bug
content:
`registerUser` stores the email as `input.email.trim()` (trimmed but not lowercased), while `login` and other lookups use `normalizeEmail` which lowercases the address. A user who registers with a mixed-case address (e.g. `Ann@Example.COM`) will be unable to log in because the stored value will never match the normalized lookup. The existing test only uses an all-lowercase address, so it does not catch this.

=== END OF REMARKS ===
