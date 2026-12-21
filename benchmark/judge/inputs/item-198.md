# Judge input item-198

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-198.json. Use only this file and the rubric.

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


## File: 'src/auth/ratelimit.ts'

@@ -14,4 +14,14 @@ 
__new hunk__
14  export async function recordLoginFailure(email: string): Promise<void> {
15    const key = loginKey(email)
16    await redis.multi().incr(key).expire(key, LOGIN_WINDOW_SECONDS).exec()
17  }
18 +
19 +const RESET_WINDOW_SECONDS = 60 * 60
20 +const MAX_RESET_REQUESTS = 5
21 +
22 +export async function allowResetRequest(emailHash: string): Promise<boolean> {
23 +  const key = `reset-rate:${emailHash}`
24 +  const results = await redis.multi().set(key, 0, 'EX', RESET_WINDOW_SECONDS, 'NX').incr(key).exec()
25 +  const count = Number(results?.[1]?.[1])
26 +  return count <= MAX_RESET_REQUESTS
27 +}


## File: 'src/auth/reset.test.ts'

@@ -0,0 +1,70 @@
__new hunk__
1 +import { db } from '../db'
2 +import { sendMail } from '../mail/mailer'
3 +import { confirmReset, requestReset, ResetError } from './reset'
4 +
5 +jest.mock('../config', () => ({ config: { appUrl: 'https://app.example.test' } }))
6 +jest.mock('../db', () => ({ db: { query: jest.fn(), transaction: jest.fn() } }))
7 +jest.mock('../logger', () => ({ logger: { error: jest.fn(), info: jest.fn() } }))
8 +jest.mock('../mail/mailer', () => ({ sendMail: jest.fn() }))
9 +jest.mock('bcrypt', () => ({ __esModule: true, default: { hash: jest.fn(async () => 'hashed') } }))
10 +
11 +const query = db.query as jest.Mock
12 +const transaction = db.transaction as jest.Mock
13 +const sendMailMock = sendMail as jest.Mock
14 +
15 +function runTransaction(results: Array<{ rows: Array<Record<string, unknown>> }>) {
16 +  const tx = { query: jest.fn() }
17 +  for (const result of results) {
18 +    tx.query.mockResolvedValueOnce(result)
19 +  }
20 +  transaction.mockImplementation(async (work: (client: typeof tx) => Promise<unknown>) => work(tx))
21 +  return tx
22 +}
23 +
24 +beforeEach(() => {
25 +  jest.clearAllMocks()
26 +  sendMailMock.mockResolvedValue(undefined)
27 +})
28 +
29 +describe('requestReset', () => {
30 +  it('stores a hash of the token and mails the token', async () => {
31 +    query.mockResolvedValue({ rows: [] })
32 +    await requestReset({ id: '7', email: 'ana@example.com' })
33 +    const [sql, params] = query.mock.calls[0]
34 +    expect(sql).toContain('INSERT INTO password_resets')
35 +    expect(params[0]).toBe('7')
36 +    expect(params[1]).toMatch(/^[0-9a-f]{64}$/)
37 +    const mail = sendMailMock.mock.calls[0][0]
38 +    expect(mail.to).toBe('ana@example.com')
39 +    const link = new URL(mail.text.split(': ').pop() as string)
40 +    const token = link.searchParams.get('token')
41 +    expect(token).toMatch(/^[\w-]+$/)
42 +    expect(params[1]).not.toBe(token)
43 +  })
44 +
45 +  it('does not fail when the mail cannot be sent', async () => {
46 +    query.mockResolvedValue({ rows: [] })
47 +    sendMailMock.mockRejectedValue(new Error('smtp down'))
48 +    await expect(requestReset({ id: '7', email: 'ana@example.com' })).resolves.toBeUndefined()
49 +  })
50 +})
51 +
52 +describe('confirmReset', () => {
53 +  it('rejects a short password before touching the database', async () => {
54 +    await expect(confirmReset('abc', 'short')).rejects.toBeInstanceOf(ResetError)
55 +    expect(transaction).not.toHaveBeenCalled()
56 +  })
57 +
58 +  it('rejects an unknown, used or expired token', async () => {
59 +    runTransaction([{ rows: [] }])
60 +    await expect(confirmReset('abc', 'a long enough password')).rejects.toThrow('invalid or expired token')
61 +  })
62 +
63 +  it('sets the new password and ends all sessions', async () => {
64 +    const tx = runTransaction([{ rows: [{ user_id: '7' }] }, { rows: [] }, { rows: [] }])
65 +    await expect(confirmReset('abc', 'a long enough password')).resolves.toBe('7')
66 +    expect(tx.query.mock.calls[1][0]).toContain('UPDATE users SET password_hash')
67 +    expect(tx.query.mock.calls[1][1]).toEqual(['hashed', '7'])
68 +    expect(tx.query.mock.calls[2][0]).toContain('DELETE FROM sessions')
69 +  })
70 +})


## File: 'src/auth/reset.ts'

@@ -0,0 +1,52 @@
__new hunk__
1 +import crypto from 'node:crypto'
2 +import bcrypt from 'bcrypt'
3 +import { db } from '../db'
4 +import { logger } from '../logger'
5 +import { sendMail } from '../mail/mailer'
6 +import { resetEmail } from '../mail/templates'
7 +
8 +const TOKEN_TTL_MS = 60 * 60 * 1000
9 +const MIN_PASSWORD_LENGTH = 12
10 +
11 +export class ResetError extends Error {}
12 +
13 +function newToken(): string {
14 +  return Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2)
15 +}
16 +
17 +function sha256(value: string): string {
18 +  return crypto.createHash('sha256').update(value).digest('hex')
19 +}
20 +
21 +export async function requestReset(user: { id: string; email: string }): Promise<void> {
22 +  const token = newToken()
23 +  await db.query(
24 +    `INSERT INTO password_resets (user_id, token_hash, expires_at)
25 +     VALUES ($1, $2, $3)`,
26 +    [user.id, sha256(token), new Date(Date.now() + TOKEN_TTL_MS)],
27 +  )
28 +  void sendMail(resetEmail(user.email, token)).catch((error) => {
29 +    logger.error({ err: error, userId: user.id }, 'password reset mail failed')
30 +  })
31 +}
32 +
33 +export async function confirmReset(token: string, newPassword: string): Promise<string> {
34 +  if (newPassword.length < MIN_PASSWORD_LENGTH) {
35 +    throw new ResetError('password too short')
36 +  }
37 +  return db.transaction(async (tx) => {
38 +    const { rows } = await tx.query(
39 +      `UPDATE password_resets SET used_at = now()
40 +        WHERE token_hash = $1 AND used_at IS NULL AND expires_at > now()
41 +        RETURNING user_id`,
42 +      [sha256(token)],
43 +    )
44 +    if (rows.length === 0) {
45 +      throw new ResetError('invalid or expired token')
46 +    }
47 +    const userId: string = rows[0].user_id
48 +    await tx.query('UPDATE users SET password_hash = $1 WHERE id = $2', [await bcrypt.hash(newPassword, 12), userId])
49 +    await tx.query('DELETE FROM sessions WHERE user_id = $1', [userId])
50 +    return userId
51 +  })
52 +}


## File: 'src/auth/routes.ts'

@@ -1,4 +1,5 @@ 
__new hunk__
1 +import crypto from 'node:crypto'
2  import bcrypt from 'bcrypt'
3  import { Router } from 'express'
4  import { db } from '../db'
5  import { logger } from '../logger'

@@ -5,9 +6,12 @@ 
__new hunk__
6  import { sendMail } from '../mail/mailer'
7  import { welcomeEmail } from '../mail/templates'
8  import { findUserByEmail } from '../users/repository'
9  import { login } from './login'
10 +import { allowResetRequest, loginBlocked, recordLoginFailure } from './ratelimit'
11 +import { confirmReset, requestReset, ResetError } from './reset'
12 +
13 +const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
14  
15  export const authRouter = Router()
16  
17  authRouter.post('/login', async (req, res, next) => {
__old hunk__
 import { sendMail } from '../mail/mailer'
 import { welcomeEmail } from '../mail/templates'
 import { findUserByEmail } from '../users/repository'
 import { login } from './login'
-import { loginBlocked, recordLoginFailure } from './ratelimit'
 
 export const authRouter = Router()
 
 authRouter.post('/login', async (req, res, next) => {

@@ -57,8 +61,44 @@ authRouter.post('/register', async (req, res, next) => {
__new hunk__
61      return res.status(201).json({ id: user.id })
62    } catch (error) {
63      if ((error as { code?: string }).code === '23505') {
64        return res.status(409).json({ error: 'email already registered' })
65      }
66      next(error)
67    }
68  })
69 +
70 +authRouter.post('/password/reset-request', async (req, res, next) => {
71 +  try {
72 +    const email = typeof req.body?.email === 'string' ? req.body.email.trim().toLowerCase() : ''
73 +    if (email.length > 254 || !EMAIL_PATTERN.test(email)) {
74 +      return res.status(400).json({ error: 'invalid email' })
75 +    }
76 +    const emailHash = crypto.createHash('sha256').update(email).digest('hex')
77 +    if (!(await allowResetRequest(emailHash))) {
78 +      return res.status(429).json({ error: 'too many requests' })
79 +    }
80 +    const user = await findUserByEmail(email)
81 +    if (user) {
82 +      await requestReset(user)
83 +    }
84 +    return res.status(202).json({ status: 'accepted' })
85 +  } catch (error) {
86 +    next(error)
87 +  }
88 +})
89 +
90 +authRouter.post('/password/reset-confirm', async (req, res, next) => {
91 +  try {
92 +    const { token, password } = req.body ?? {}
93 +    if (typeof token !== 'string' || typeof password !== 'string') {
94 +      return res.status(400).json({ error: 'invalid request' })
95 +    }
96 +    await confirmReset(token, password)
97 +    return res.status(204).end()
98 +  } catch (error) {
99 +    if (error instanceof ResetError) {
100 +      return res.status(400).json({ error: error.message })
101 +    }
102 +    next(error)
103 +  }
104 +})


## File: 'src/mail/templates.ts'

@@ -3,7 +3,15 @@ 
__new hunk__
3  export function welcomeEmail(to: string, name: string) {
4    return {
5      to,
6      subject: 'Welcome',
7      text: `Hi ${name}, your account is ready: ${config.appUrl}/login`,
8    }
9  }
10 +
11 +export function resetEmail(to: string, token: string) {
12 +  return {
13 +    to,
14 +    subject: 'Reset your password',
15 +    text: `Use this link within one hour to choose a new password: ${config.appUrl}/reset-password?token=${encodeURIComponent(token)}`,
16 +  }
17 +}


## File: 'db/schema.sql'

@@ -14,7 +14,17 @@ 
__new hunk__
14  CREATE TABLE sessions (
15    token_hash text PRIMARY KEY,
16    user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
17    expires_at timestamptz NOT NULL
18  );
19  
20  CREATE INDEX sessions_user_id_idx ON sessions (user_id);
21 +
22 +CREATE TABLE password_resets (
23 +  token_hash text PRIMARY KEY,
24 +  user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
25 +  expires_at timestamptz NOT NULL,
26 +  used_at timestamptz,
27 +  created_at timestamptz NOT NULL DEFAULT now()
28 +);
29 +
30 +CREATE INDEX password_resets_user_id_idx ON password_resets (user_id);
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (8) ===

--- R01 ---
file: src/auth/reset.ts
lines: 49
header: Stale Tokens Remain Valid
content:
A successful `confirmReset` marks only the presented token as used. Any other unused, unexpired reset tokens for the same user stay valid (up to 5 can be issued per hour). An older reset link, for example one sitting in a compromised or shared inbox, can still be used to change the password again for up to an hour after the legitimate user has already completed a reset. Invalidate the user's remaining tokens in the same transaction.

--- R02 ---
file: src/auth/reset.ts
lines: 13-15
header: Insecure Token Generation
content:
`newToken()` uses `Math.random()`, which is not cryptographically secure. In Node.js, `Math.random()` is backed by a PRNG (xorshift128+) whose internal state can be recovered from a small number of outputs, making the token sequence predictable. Since this token grants the ability to set a user's password, an attacker who can observe a few reset tokens (e.g., via a compromised mail server or log leak) could predict future tokens and take over accounts. Replace with `crypto.randomBytes(32).toString('hex')`, which is already available via the `node:crypto` import on line 1.

--- R03 ---
file: src/auth/reset.ts
lines: 13-15
header: Insecure Token
content:
`newToken()` builds the password-reset token from `Math.random()`, which is not a cryptographically secure generator. V8's `Math.random` (xorshift128+) state can be recovered from a few observed outputs, each call yields at most ~52 bits, and the result has variable length (it can be only a few characters). An attacker who can predict or brute-force the token can trigger a reset for a victim's email and then call `/password/reset-confirm`, which has no per-token or per-IP throttling, to set a new password and take over the account. Generate the token with `crypto.randomBytes` instead (the `crypto` import is already present).

--- R04 ---
file: src/auth/reset.ts
lines: 13-15
header: Insecure Token
content:
Password reset tokens are generated with `Math.random()`, which is a non-cryptographic PRNG whose internal state can be reconstructed from a small number of observed outputs. An attacker who can observe any other `Math.random()` values produced by the process (or enough generated tokens) can predict future reset tokens and take over accounts. Use the already-imported `node:crypto` CSPRNG instead.

--- R05 ---
file: src/auth/reset.ts
lines: 48-49
header: Stale Tokens
content:
`confirmReset` only marks the single presented token as used, so every other previously issued, unused token for that user stays valid until it expires. If an earlier reset email was intercepted (or simply left in the mailbox), an attacker can still complete a password reset after the legitimate user has already changed their password, locking them out. Invalidate all pending tokens for the user as part of the same transaction.

--- R06 ---
file: src/auth/reset.ts
lines: 48
header: Blocking Transaction
content:
`bcrypt.hash` with cost 12 takes a few hundred milliseconds and is awaited inside the `db.transaction` callback, so a pooled connection and an open transaction are held for the whole hash. A burst of reset confirmations can therefore exhaust the connection pool and stall unrelated queries. Compute the hash before opening the transaction (e.g. `const passwordHash = await bcrypt.hash(newPassword, 12)` right after the length check) and reference it here.

--- R07 ---
file: src/auth/ratelimit.ts
lines: 22-27
header: Rate Limit Scope
content:
`allowResetRequest` keys the counter solely on the hashed email address, so the 5-per-hour cap is per target account and not per caller. An unauthenticated script can loop over thousands of distinct victim addresses from a single IP and every request stays under the limit, each one triggering a database write plus an outbound email. This enables email bombing against victims and SMTP quota exhaustion. Adding an IP (or global) dimension to the key, in addition to the per-email key, would close this.

--- R08 ---
file: src/auth/reset.ts
lines: 14
header: Insecure Token
content:
The password reset token comes from `Math.random()`, which is not a cryptographically secure generator. Its output is predictable, and `toString(36).slice(2)` gives only about 40-50 bits per call. An attacker who can observe a few outputs from the same V8 process (for example by requesting resets for their own account) can recover the PRNG state and predict tokens issued to other users. They can then take over those accounts through `/password/reset-confirm`. That endpoint has no rate limiting, so guessing is cheap. Use `crypto.randomBytes`, which the file already imports.

=== END OF REMARKS ===
