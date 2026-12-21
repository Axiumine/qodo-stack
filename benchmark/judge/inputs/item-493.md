# Judge input item-493

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-493.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: src/http/session.ts
lines: 24-29
header: CSRF Exposure
content:
Authentication moves from a bearer token (which browsers do not attach automatically) to a cookie that is sent on every request, and `/auth/login` and `/auth/logout` have no CSRF token or origin check. `sameSite: 'lax'` blocks cross-site POSTs in current browsers, so the classic cross-site form attack is mitigated, but any other application or subdomain on the same registrable domain can still cause an authenticated state-changing request, and there is no defense if that assumption ever breaks. Consider an origin/`Sec-Fetch-Site` check or a double-submit token on the mutating routes.

--- R02 ---
file: src/auth/login.ts
lines: 55-57
header: Session Fixation
content:
Login writes `userId` into the existing session instead of issuing a fresh session ID. express-session takes the session ID from the client-supplied `sid` cookie, and with `saveUninitialized: false` that ID is persisted as-is on first write. An attacker who can plant a `sid` value in the victim's browser (cookie tossing from another app on the same domain, a subdomain, or any pre-auth request that writes session data) gets a session ID that becomes authenticated the moment the victim logs in. Regenerate the session on successful login so the post-authentication ID is unrelated to any pre-authentication one.

--- R03 ---
file: src/http/session.ts
lines: 7-8
header: Type Safety
content:
`userId` and `loginAt` are declared as required members of `SessionData`, so TypeScript treats `req.session.userId` as always present even on unauthenticated requests. Code that reads it without a guard (for example in project routes that run before `requireAuth`, or after a store lookup miss) will type-check while being `undefined` at runtime. Declaring them optional keeps the "not signed in" state visible to the compiler.

--- R04 ---
file: src/auth/login.ts
lines: 25-29
header: Possible Bug
content:
The verifyCredentials function has incorrect control flow after the if (!user) block, removing the return null statement and causing the function to attempt accessing user.password_hash when user is undefined, leading to runtime errors.

=== END OF REMARKS ===
