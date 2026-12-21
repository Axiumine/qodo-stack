# Judge input item-182

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-182.json. Use only this file and the rubric.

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

@@ -1,14 +1,16 @@ 
__new hunk__
1  import express from 'express'
2  import { config } from './config'
3  import { pool } from './db/pool'
4  import { errorHandler } from './http/errorHandler'
5 +import { sessionMiddleware } from './http/session'
6  import { loginRouter, requireAuth } from './auth/login'
7  import { projectsRouter } from './projects/routes'
8  
9  export const app = express()
10  
11  app.disable('x-powered-by')
12 +app.set('trust proxy', 1)
13  app.use(express.json({ limit: '100kb' }))
14  
15  app.get('/health', async (_req, res, next) => {
16    try {

@@ -15,10 +17,11 @@ app.get('/health', async (_req, res, next) => {
__new hunk__
17      await pool.query('SELECT 1')
18      res.json({ ok: true, version: config.version })
19    } catch (error) {
20      next(error)
21    }
22  })
23  
24 +app.use(sessionMiddleware(pool, config.jwtSecret))
25  app.use('/auth', loginRouter)
26  app.use('/api/projects', requireAuth, projectsRouter)
27  app.use(errorHandler)


## File: 'src/auth/login.test.ts'

@@ -1,10 +1,9 @@ 
__new hunk__
1  import bcrypt from 'bcrypt'
2  import { beforeEach, describe, expect, it, vi } from 'vitest'
3  import { db } from '../db'
4 +import { loginRouter, requireAuth, verifyCredentials } from './login'
5  
6  vi.mock('../db', () => ({ db: { query: vi.fn() } }))
7  vi.mock('../logger', () => ({ logger: { info: vi.fn() } }))
8  vi.mock('bcrypt', () => ({ default: { compare: vi.fn() } }))
9  
__old hunk__
 import bcrypt from 'bcrypt'
 import { beforeEach, describe, expect, it, vi } from 'vitest'
 import { db } from '../db'
-import { verifyCredentials } from './login'
 
-vi.mock('../config', () => ({ config: { jwtSecret: 'test-secret' } }))
 vi.mock('../db', () => ({ db: { query: vi.fn() } }))
 vi.mock('../logger', () => ({ logger: { info: vi.fn() } }))
 vi.mock('bcrypt', () => ({ default: { compare: vi.fn() } }))
 

@@ -24,13 +23,66 @@ describe('verifyCredentials', () => {
__new hunk__
23    })
24  
25    it('returns null for a wrong password', async () => {
26      query.mockResolvedValue([{ id: 'u1', password_hash: 'hash' }])
27      compare.mockResolvedValue(false)
28      await expect(verifyCredentials('ana@example.com', 'wrong')).resolves.toBeNull()
29    })
30  
31 +  it('still runs one bcrypt comparison for an unknown e-mail', async () => {
32      query.mockResolvedValue([])
33 +    compare.mockResolvedValue(false)
34      await expect(verifyCredentials('nobody@example.com', 'whatever')).resolves.toBeNull()
35 +    expect(compare).toHaveBeenCalledTimes(1)
36 +  })
37 +})
38 +
39 +describe('requireAuth', () => {
40 +  it('refuses a request without a signed-in session', () => {
41 +    const res = { status: vi.fn().mockReturnThis(), json: vi.fn() }
42 +    const next = vi.fn()
43 +    requireAuth({ session: {} } as never, res as never, next)
44 +    expect(res.status).toHaveBeenCalledWith(401)
45 +    expect(next).not.toHaveBeenCalled()
46 +  })
47 +
48 +  it('passes the session user on as req.userId', () => {
49 +    const req = { session: { userId: 'u1' } } as { session: { userId: string }; userId?: string }
50 +    const next = vi.fn()
51 +    requireAuth(req as never, {} as never, next)
52 +    expect(next).toHaveBeenCalledOnce()
53 +    expect(req.userId).toBe('u1')
54 +  })
55 +})
56 +
57 +type Handler = (req: unknown, res: unknown, next: (error?: unknown) => void) => void
58 +
59 +function routeHandler(path: string): Handler {
60 +  const layer = (loginRouter as unknown as { stack: Array<{ route?: { path: string; stack: Array<{ handle: Handler }> } }> })
61 +    .stack.find((entry) => entry.route?.path === path)
62 +  if (!layer?.route) {
63 +    throw new Error(`no route ${path}`)
64 +  }
65 +  return layer.route.stack[0].handle
66 +}
67 +
68 +describe('logout', () => {
69 +  it('destroys the session and clears its cookie', () => {
70 +    const res = { clearCookie: vi.fn(), status: vi.fn().mockReturnThis(), end: vi.fn() }
71 +    const req = { session: { destroy: (done: (error?: Error) => void) => done() } }
72 +    const next = vi.fn()
73 +    routeHandler('/logout')(req, res, next)
74 +    expect(res.clearCookie).toHaveBeenCalledWith('sid', expect.objectContaining({ path: '/' }))
75 +    expect(res.status).toHaveBeenCalledWith(204)
76 +    expect(next).not.toHaveBeenCalled()
77 +  })
78 +
79 +  it('passes a store failure to the error handler', () => {
80 +    const failure = new Error('store down')
81 +    const res = { clearCookie: vi.fn(), status: vi.fn().mockReturnThis(), end: vi.fn() }
82 +    const req = { session: { destroy: (done: (error?: Error) => void) => done(failure) } }
83 +    const next = vi.fn()
84 +    routeHandler('/logout')(req, res, next)
85 +    expect(next).toHaveBeenCalledWith(failure)
86 +    expect(res.clearCookie).not.toHaveBeenCalled()
87    })
88  })
__old hunk__
   })
 
   it('returns null for a wrong password', async () => {
     query.mockResolvedValue([{ id: 'u1', password_hash: 'hash' }])
     compare.mockResolvedValue(false)
     await expect(verifyCredentials('ana@example.com', 'wrong')).resolves.toBeNull()
   })
 
-  it('returns null for an unknown e-mail', async () => {
     query.mockResolvedValue([])
     await expect(verifyCredentials('nobody@example.com', 'whatever')).resolves.toBeNull()
   })
 })


## File: 'src/auth/login.ts'

@@ -1,12 +1,11 @@ 
__new hunk__
1  import bcrypt from 'bcrypt'
2  import { type RequestHandler, Router } from 'express'
3  import { db } from '../db'
4 +import { SESSION_COOKIE } from '../http/session'
5  import { logger } from '../logger'
6  
7 +const DUMMY_HASH = '$2b$12$Fji.ZDbKOrghNMjDksQR7.SjNfK0MJOsrdgAqDv9qVPr7HgshVgS2'
8  
9  declare global {
10    namespace Express {
11      interface Request {
__old hunk__
 import bcrypt from 'bcrypt'
 import { type RequestHandler, Router } from 'express'
-import jwt from 'jsonwebtoken'
-import { config } from '../config'
 import { db } from '../db'
 import { logger } from '../logger'
 
-const TOKEN_TTL_SECONDS = 8 * 60 * 60
 
 declare global {
   namespace Express {
     interface Request {

@@ -23,26 +22,22 @@ 
__new hunk__
22  export async function verifyCredentials(email: string, password: string): Promise<string | null> {
23    const rows = await db.query<UserRow>('SELECT id, password_hash FROM users WHERE lower(email) = lower($1)', [email])
24    const user = rows[0]
25    if (!user) {
26 +    await bcrypt.compare(password, DUMMY_HASH)
27      return null
28    }
29    return (await bcrypt.compare(password, user.password_hash)) ? user.id : null
30  }
31  
32  export const requireAuth: RequestHandler = (req, res, next) => {
33 +  const userId = req.session?.userId
34 +  if (userId == null) {
35 +    res.status(401).json({ error: 'not signed in' })
36 +    return
37    }
38 +  req.userId = userId
39 +  next()
40  }
41  
42  export const loginRouter = Router()
43  
__old hunk__
 export async function verifyCredentials(email: string, password: string): Promise<string | null> {
   const rows = await db.query<UserRow>('SELECT id, password_hash FROM users WHERE lower(email) = lower($1)', [email])
   const user = rows[0]
   if (!user) {
     return null
   }
   return (await bcrypt.compare(password, user.password_hash)) ? user.id : null
 }
 
 export const requireAuth: RequestHandler = (req, res, next) => {
-  const header = req.get('authorization') ?? ''
-  const token = header.startsWith('Bearer ') ? header.slice(7) : ''
-  try {
-    const claims = jwt.verify(token, config.jwtSecret, { algorithms: ['HS256'] })
-    if (typeof claims === 'object' && typeof claims.sub === 'string') {
-      req.userId = claims.sub
-      return next()
-    }
-  } catch {
-    // invalid or expired token: answered below
   }
-  res.status(401).json({ error: 'not signed in' })
 }
 
 export const loginRouter = Router()
 

@@ -49,17 +44,29 @@ 
__new hunk__
44  loginRouter.post('/login', async (req, res, next) => {
45    try {
46      const { email, password } = req.body ?? {}
47      if (typeof email !== 'string' || typeof password !== 'string' || email.length > 254) {
48        return res.status(400).json({ error: 'invalid request' })
49      }
50      const userId = await verifyCredentials(email, password)
51      if (!userId) {
52        logger.info({ ip: req.ip }, 'failed login')
53        return res.status(401).json({ error: 'invalid credentials' })
54      }
55 +    req.session.userId = userId
56 +    req.session.loginAt = Date.now()
57 +    return res.status(204).end()
58    } catch (error) {
59      next(error)
60    }
61  })
62 +
63 +loginRouter.post('/logout', (req, res, next) => {
64 +  req.session.destroy((error) => {
65 +    if (error) {
66 +      next(error)
67 +      return
68 +    }
69 +    res.clearCookie(SESSION_COOKIE, { path: '/', httpOnly: true, secure: true, sameSite: 'lax' })
70 +    res.status(204).end()
71 +  })
72 +})
__old hunk__
 loginRouter.post('/login', async (req, res, next) => {
   try {
     const { email, password } = req.body ?? {}
     if (typeof email !== 'string' || typeof password !== 'string' || email.length > 254) {
       return res.status(400).json({ error: 'invalid request' })
     }
     const userId = await verifyCredentials(email, password)
     if (!userId) {
       logger.info({ ip: req.ip }, 'failed login')
       return res.status(401).json({ error: 'invalid credentials' })
     }
-    const token = jwt.sign({ sub: userId }, config.jwtSecret, { algorithm: 'HS256', expiresIn: TOKEN_TTL_SECONDS })
-    return res.json({ token })
   } catch (error) {
     next(error)
   }
 })


## File: 'src/http/session.ts'

@@ -0,0 +1,31 @@
__new hunk__
1 +import connectPgSimple from 'connect-pg-simple'
2 +import session from 'express-session'
3 +import type { Pool } from 'pg'
4 +
5 +declare module 'express-session' {
6 +  interface SessionData {
7 +    userId: string
8 +    loginAt: number
9 +  }
10 +}
11 +
12 +export const SESSION_COOKIE = 'sid'
13 +const SESSION_TTL_HOURS = 8
14 +
15 +export function sessionMiddleware(pool: Pool, secret: string) {
16 +  const PgStore = connectPgSimple(session)
17 +  return session({
18 +    name: SESSION_COOKIE,
19 +    secret,
20 +    store: new PgStore({ pool, tableName: 'user_sessions', createTableIfMissing: false, pruneSessionInterval: 900 }),
21 +    resave: false,
22 +    saveUninitialized: false,
23 +    rolling: true,
24 +    cookie: {
25 +      httpOnly: true,
26 +      secure: true,
27 +      sameSite: 'lax',
28 +      maxAge: SESSION_TTL_HOURS * 60 * 60 * 1000,
29 +    },
30 +  })
31 +}


## File: 'package.json'

@@ -4,19 +4,23 @@ 
__new hunk__
4    "type": "module",
5    "scripts": {
6      "build": "tsc -p .",
7      "start": "node dist/server.js",
8      "test": "vitest run"
9    },
10    "dependencies": {
11      "bcrypt": "^5.1.1",
12 +    "connect-pg-simple": "^10.0.0",
13      "express": "^4.21.2",
14 +    "express-session": "^1.18.1",
15      "jsonwebtoken": "^9.0.2",
16      "pg": "^8.13.1"
17    },
18    "devDependencies": {
19      "@types/bcrypt": "^5.0.2",
20 +    "@types/connect-pg-simple": "^7.0.3",
21      "@types/express": "^4.17.21",
22 +    "@types/express-session": "^1.18.1",
23      "@types/jsonwebtoken": "^9.0.7",
24      "@types/pg": "^8.11.10",
25      "typescript": "^5.7.2",
26      "vitest": "^2.1.8"


## File: 'db/migrations/0095_user_sessions.sql'

@@ -0,0 +1,8 @@
__new hunk__
1 +-- Server-side sessions for connect-pg-simple; they replace the bearer JWTs of the web app.
2 +CREATE TABLE user_sessions (
3 +    sid    varchar      NOT NULL PRIMARY KEY,
4 +    sess   json         NOT NULL,
5 +    expire timestamp(6) NOT NULL
6 +);
7 +
8 +CREATE INDEX user_sessions_expire_idx ON user_sessions (expire);
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (7) ===

--- R01 ---
file: src/auth/login.ts
lines: 33-34
header: Session Lifetime
content:
`rolling: true` re-issues the cookie and extends the stored session on every request, and `loginAt` is written at login but never read. A session that keeps being used therefore never expires. The replaced JWTs had a hard 8-hour cap, so a stolen cookie that is used at least once every 8 hours now stays valid indefinitely. If an absolute cap is intended, enforce it in `requireAuth` using `loginAt`. If only an idle timeout is intended, `loginAt` is dead data.

--- R02 ---
file: src/app.ts
lines: 12
header: Trust Proxy Scope
content:
`app.set('trust proxy', 1)` trusts one hop when resolving `req.ip`. If the app is ever run without a reverse proxy in front of it (local dev, direct deployment, or a misconfigured load balancer), a client can set an `X-Forwarded-For` header and Express will use that value as `req.ip`. The login-failure log (`logger.info({ ip: req.ip }, 'failed login')`) would then record the attacker-supplied IP rather than the real one, undermining audit trails and any IP-based rate limiting. If the deployment is always behind exactly one proxy this is fine, but the setting silently changes behavior in any other topology.

--- R03 ---
file: src/auth/login.ts
lines: 55-57
header: Session Fixation
content:
Login stores `userId` in whatever session the request arrived with and never rotates the session ID. If a client already carries a validly signed `sid` that someone else also holds (for example an attacker's own logged-in cookie planted in the victim's browser through a sibling subdomain), the victim's login authenticates that same ID. The attacker's copy of the cookie is then signed in as the victim. Exploitation needs a way to plant the cookie, and `saveUninitialized: false` means no pre-login ID is issued, so this is narrow. Calling `req.session.regenerate()` before setting the user closes it.

--- R04 ---
file: src/auth/login.ts
lines: 55-57
header: Session Fixation
content:
The login handler writes `userId` into the existing session without regenerating the session ID. If the browser already holds a valid signed `sid` from before login, that same ID becomes authenticated. An attacker who can plant or obtain a known `sid` for the victim (shared device, sibling-subdomain cookie injection, or any other code path that creates a session) gains access once the victim logs in. Regenerate the session on successful authentication.

--- R05 ---
file: src/auth/login.ts
lines: 55-57
header: Session Fixation
content:
The login handler writes `userId` onto the session object that already exists for the request instead of issuing a fresh session id. express-session keeps the id taken from the incoming `sid` cookie, so if an attacker can plant a `sid` value in the victim's browser (for example by cookie-tossing from another subdomain of the same registrable domain, or on a non-TLS hop), the session the victim authenticates into is one whose id the attacker already knows and can reuse after login. Regenerating the session id when privileges change closes this.

--- R06 ---
file: src/http/session.ts
lines: 23
header: Missing Absolute Timeout
content:
The old JWT expired 8 hours after login. With `rolling: true`, every request re-issues the cookie and extends the store `expire`, so a session that is used at least once every 8 hours never expires. `loginAt` is stored at login but never checked in `requireAuth`. A stolen cookie, or a forgotten logged-in browser that keeps polling, stays valid indefinitely. This weakens the previous 8-hour limit. Either drop `rolling` or reject sessions whose `loginAt` is older than the maximum age.

--- R07 ---
file: src/auth/login.ts
lines: 55-57
header: Session Fixation
content:
On login, `req.session.userId` is set without regenerating the session ID. If a user already holds a valid session cookie (e.g. from a prior login that is still within the 8-hour TTL), the same session ID is reused after re-authentication. An attacker who has obtained that session ID (via XSS, log leakage, etc.) can then use it to impersonate the user after they log in. The standard mitigation is to call `req.session.regenerate()` before assigning the new user ID, which issues a fresh session ID and invalidates the old one.

=== END OF REMARKS ===
