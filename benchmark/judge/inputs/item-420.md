# Judge input item-420

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-420.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: src/auth/users.ts
lines: 43-44
header: Possible Bug
content:
RegisterUser does not normalize email before checking for existing user, allowing potential duplicate accounts with case-different emails and causing login failures for users who registered with a different case than the one used in login.

--- R02 ---
file: src/auth/users.ts
lines: 41-43
header: Possible Bug
content:
`registerUser` now trims the address but no longer lowercases it (the old code used `input.email.trim().toLowerCase()`), while `login` and `requestPasswordReset` look users up with `normalizeEmail`. Registering with `Ann@Example.com` stores that mixed-case value, so a subsequent login with the same address normalizes to `ann@example.com`, `findByEmail` returns null, and the user can never log in. The new unique index is case-sensitive in Postgres, so it also allows `Ann@Example.com` and `ann@example.com` to coexist as two accounts.

--- R03 ---
file: src/auth/users.ts
lines: 66-71
header: Possible Bug
content:
`changeEmail` returns `rows[0]` without checking that the UPDATE matched a row. If the user id no longer exists (deleted account, stale session), `rows` is empty, the function returns `undefined` while typed as `User`, and `PUT /me/email` throws a TypeError when reading `user.emailVerified` (500). The success log is also emitted even though nothing changed.

--- R04 ---
file: src/auth/users.ts
lines: 44-47
header: Unhandled Conflict
content:
The check-then-insert in `registerUser` (and the check-then-update in `changeEmail`) is not atomic. With the new unique index, two concurrent registrations for the same address both pass the `findByEmail` check and the second INSERT raises a Postgres unique-violation (23505). Neither `/register` nor `/me/email` in `routes.ts` maps that error, so the client gets a 500 instead of the intended 409 `email_taken`. Catching the unique-violation error code and rethrowing `EmailTakenError` would keep the behaviour consistent.

--- R05 ---
file: src/db/migrations/0014_users_email_unique.ts
lines: 3-5
header: Migration Risk
content:
`CREATE UNIQUE INDEX` on `users (email)` will abort the migration if the existing table already contains duplicate addresses. Since registration previously stored whatever case the client sent, `Ann@Example.com` and `ann@example.com` can both exist and the index creation fails, blocking deployment. Normalizing existing rows (and resolving any remaining duplicates) before creating the index would make this safe.

=== END OF REMARKS ===
