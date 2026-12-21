# Judge input item-231

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-231.json. Use only this file and the rubric.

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

@@ -1,7 +1,8 @@ 
__new hunk__
1  import cookieParser from 'cookie-parser'
2  import express from 'express'
3  import { authRouter } from './auth/routes'
4 +import { ssoRouter } from './auth/sso/routes'
5  import { config } from './config'
6  import { errorHandler } from './http/errorHandler'
7  
8  export const app = express()

@@ -9,6 +10,9 @@ 
__new hunk__
10  app.disable('x-powered-by')
11  app.set('trust proxy', 1)
12  app.use(express.json({ limit: '100kb' }))
13  app.use(cookieParser(config.sessionSecret))
14 +if (config.sso) {
15 +  app.use('/auth/sso', ssoRouter(config.sso))
16 +}
17  app.use('/auth', authRouter)
18  app.use(errorHandler)


## File: 'src/auth/session.ts'

@@ -5,15 +5,18 @@ 
__new hunk__
5  import { logger } from '../logger'
6  
7  export const SESSION_COOKIE = 'session'
8  const SESSION_TTL_SECONDS = 8 * 60 * 60
9  
10 +export type LoginMethod = 'password' | 'sso'
11 +
12  export interface SessionClaims {
13    sub: string
14 +  amr: LoginMethod
15  }
16  
17 +export function issueSession(res: Response, userId: string, method: LoginMethod = 'password'): void {
18 +  const token = jwt.sign({ sub: userId, amr: method }, config.sessionSecret, { expiresIn: SESSION_TTL_SECONDS })
19    res.cookie(SESSION_COOKIE, token, { httpOnly: true, secure: true, sameSite: 'lax', maxAge: SESSION_TTL_SECONDS * 1000 })
20  }
21  
22  export function readSession(token: unknown): SessionClaims | null {
__old hunk__
 import { logger } from '../logger'
 
 export const SESSION_COOKIE = 'session'
 const SESSION_TTL_SECONDS = 8 * 60 * 60
 
 export interface SessionClaims {
   sub: string
 }
 
-export function issueSession(res: Response, userId: string): void {
-  const token = jwt.sign({ sub: userId }, config.sessionSecret, { expiresIn: SESSION_TTL_SECONDS })
   res.cookie(SESSION_COOKIE, token, { httpOnly: true, secure: true, sameSite: 'lax', maxAge: SESSION_TTL_SECONDS * 1000 })
 }
 
 export function readSession(token: unknown): SessionClaims | null {

@@ -20,10 +23,13 @@ export function readSession(token: unknown): SessionClaims | null {
__new hunk__
23    if (typeof token !== 'string') {
24      return null
25    }
26    try {
27      const claims = jwt.verify(token, config.sessionSecret, { algorithms: ['HS256'] })
28 +    if (typeof claims !== 'object' || typeof claims.sub !== 'string') {
29 +      return null
30 +    }
31 +    return { sub: claims.sub, amr: claims.amr === 'sso' ? 'sso' : 'password' }
32    } catch {
33      return null
34    }
35  }
__old hunk__
   if (typeof token !== 'string') {
     return null
   }
   try {
     const claims = jwt.verify(token, config.sessionSecret, { algorithms: ['HS256'] })
-    return typeof claims === 'object' && typeof claims.sub === 'string' ? { sub: claims.sub } : null
   } catch {
     return null
   }
 }


## File: 'src/auth/sso/oidc.ts'

@@ -0,0 +1,71 @@
__new hunk__
1 +import jwt from 'jsonwebtoken'
2 +import type { SsoConfig } from '../../config'
3 +
4 +const TOKEN_TIMEOUT_MS = 10_000
5 +
6 +export class SsoError extends Error {}
7 +
8 +export interface IdTokenClaims {
9 +  sub: string
10 +  email?: string
11 +  email_verified?: boolean
12 +}
13 +
14 +export function callbackUrl(appUrl: string): string {
15 +  return new URL('/auth/sso/callback', appUrl).toString()
16 +}
17 +
18 +export function authorizeUrl(sso: SsoConfig, appUrl: string, state: string, nonce: string): string {
19 +  const url = new URL(sso.authorizeUrl)
20 +  url.searchParams.set('response_type', 'code')
21 +  url.searchParams.set('client_id', sso.clientId)
22 +  url.searchParams.set('redirect_uri', callbackUrl(appUrl))
23 +  url.searchParams.set('scope', 'openid email')
24 +  url.searchParams.set('state', state)
25 +  url.searchParams.set('nonce', nonce)
26 +  return url.toString()
27 +}
28 +
29 +export async function exchangeCode(sso: SsoConfig, appUrl: string, code: string): Promise<string> {
30 +  const response = await fetch(sso.tokenUrl, {
31 +    method: 'POST',
32 +    headers: { 'content-type': 'application/x-www-form-urlencoded', accept: 'application/json' },
33 +    body: new URLSearchParams({
34 +      grant_type: 'authorization_code',
35 +      code,
36 +      redirect_uri: callbackUrl(appUrl),
37 +      client_id: sso.clientId,
38 +      client_secret: sso.clientSecret,
39 +    }),
40 +    signal: AbortSignal.timeout(TOKEN_TIMEOUT_MS),
41 +  })
42 +  if (!response.ok) {
43 +    throw new SsoError(`token endpoint answered ${response.status}`)
44 +  }
45 +  const body = (await response.json()) as { id_token?: unknown }
46 +  if (typeof body.id_token !== 'string') {
47 +    throw new SsoError('token response has no id_token')
48 +  }
49 +  return body.id_token
50 +}
51 +
52 +export function verifyIdToken(sso: SsoConfig, idToken: string, nonce: string): IdTokenClaims {
53 +  let claims: string | jwt.JwtPayload
54 +  try {
55 +    claims = jwt.verify(idToken, sso.publicKeyPem, {
56 +      algorithms: ['RS256'],
57 +      issuer: sso.issuer,
58 +      audience: sso.clientId,
59 +    })
60 +  } catch (error) {
61 +    throw new SsoError(`id token rejected: ${(error as Error).message}`)
62 +  }
63 +  if (typeof claims !== 'object' || typeof claims.sub !== 'string' || claims.nonce !== nonce) {
64 +    throw new SsoError('id token does not belong to this login')
65 +  }
66 +  return {
67 +    sub: claims.sub,
68 +    email: typeof claims.email === 'string' ? claims.email : undefined,
69 +    email_verified: claims.email_verified === true,
70 +  }
71 +}


## File: 'src/auth/sso/routes.ts'

@@ -0,0 +1,112 @@
__new hunk__
1 +import crypto from 'node:crypto'
2 +import { Router } from 'express'
3 +import type { SsoConfig } from '../../config'
4 +import { config } from '../../config'
5 +import { db } from '../../db'
6 +import { logger } from '../../logger'
7 +import { issueSession } from '../session'
8 +import { authorizeUrl, exchangeCode, SsoError, verifyIdToken } from './oidc'
9 +
10 +export const PENDING_COOKIE = 'sso_pending'
11 +const PENDING_TTL_SECONDS = 10 * 60
12 +
13 +export interface PendingLogin {
14 +  state: string
15 +  nonce: string
16 +  returnTo: string
17 +}
18 +
19 +export function safeReturnTo(raw: unknown): string {
20 +  if (typeof raw !== 'string' || !raw.startsWith('/') || raw.includes('\\')) {
21 +    return '/'
22 +  }
23 +  return raw
24 +}
25 +
26 +export function sameSecret(a: string, b: string): boolean {
27 +  const left = Buffer.from(a)
28 +  const right = Buffer.from(b)
29 +  if (left.length !== right.length) {
30 +    return false
31 +  }
32 +  return crypto.timingSafeEqual(left, right)
33 +}
34 +
35 +export function encodePending(pending: PendingLogin): string {
36 +  return Buffer.from(JSON.stringify(pending)).toString('base64url')
37 +}
38 +
39 +export function decodePending(raw: unknown): PendingLogin | null {
40 +  if (typeof raw !== 'string') {
41 +    return null
42 +  }
43 +  try {
44 +    const value = JSON.parse(Buffer.from(raw, 'base64url').toString('utf8'))
45 +    if (typeof value?.state === 'string' && typeof value?.nonce === 'string' && typeof value?.returnTo === 'string') {
46 +      return { state: value.state, nonce: value.nonce, returnTo: safeReturnTo(value.returnTo) }
47 +    }
48 +  } catch {
49 +    return null
50 +  }
51 +  return null
52 +}
53 +
54 +export function ssoRouter(sso: SsoConfig): Router {
55 +  const router = Router()
56 +
57 +  router.get('/start', (req, res) => {
58 +    const pending: PendingLogin = {
59 +      state: crypto.randomBytes(32).toString('base64url'),
60 +      nonce: crypto.randomBytes(32).toString('base64url'),
61 +      returnTo: safeReturnTo(req.query.returnTo),
62 +    }
63 +    res.cookie(PENDING_COOKIE, encodePending(pending), {
64 +      signed: true,
65 +      httpOnly: true,
66 +      secure: true,
67 +      sameSite: 'lax',
68 +      path: '/auth/sso',
69 +      maxAge: PENDING_TTL_SECONDS * 1000,
70 +    })
71 +    res.redirect(303, authorizeUrl(sso, config.appUrl, pending.state, pending.nonce))
72 +  })
73 +
74 +  router.get('/callback', async (req, res, next) => {
75 +    const pending = decodePending(req.signedCookies?.[PENDING_COOKIE])
76 +    res.clearCookie(PENDING_COOKIE, { path: '/auth/sso' })
77 +    const { state, code, error } = req.query
78 +    if (typeof error === 'string') {
79 +      return res.status(401).json({ error: 'single sign-on was cancelled or refused' })
80 +    }
81 +    if (!pending || typeof state !== 'string' || !sameSecret(state, pending.state)) {
82 +      return res.status(400).json({ error: 'login expired, please start again' })
83 +    }
84 +    if (typeof code !== 'string' || code === '') {
85 +      return res.status(400).json({ error: 'missing authorization code' })
86 +    }
87 +    try {
88 +      const idToken = await exchangeCode(sso, config.appUrl, code)
89 +      const claims = verifyIdToken(sso, idToken, pending.nonce)
90 +      if (!claims.email || !claims.email_verified) {
91 +        return res.status(403).json({ error: 'the identity provider did not confirm an e-mail address' })
92 +      }
93 +      const users = await db.query<{ id: string }>('SELECT id FROM users WHERE lower(email) = lower($1) LIMIT 2', [
94 +        claims.email,
95 +      ])
96 +      if (users.length !== 1) {
97 +        logger.info({ sub: claims.sub, matches: users.length }, 'sso login without exactly one matching account')
98 +        return res.status(403).json({ error: 'no account for this identity' })
99 +      }
100 +      issueSession(res, users[0].id, 'sso')
101 +      return res.redirect(303, pending.returnTo)
102 +    } catch (err) {
103 +      if (err instanceof SsoError) {
104 +        logger.info({ reason: err.message }, 'sso login rejected')
105 +        return res.status(401).json({ error: 'single sign-on failed' })
106 +      }
107 +      next(err)
108 +    }
109 +  })
110 +
111 +  return router
112 +}


## File: 'src/auth/sso/sso.test.ts'

@@ -0,0 +1,62 @@
__new hunk__
1 +import { describe, expect, it, vi } from 'vitest'
2 +
3 +vi.mock('../../config', () => ({ config: { appUrl: 'https://app.example.test', sessionSecret: 'test-secret' } }))
4 +vi.mock('../../db', () => ({ db: { query: vi.fn() } }))
5 +vi.mock('../../logger', () => ({ logger: { info: vi.fn() } }))
6 +
7 +const { decodePending, encodePending, safeReturnTo, sameSecret } = await import('./routes')
8 +const { authorizeUrl } = await import('./oidc')
9 +
10 +const sso = {
11 +  issuer: 'https://idp.example.test',
12 +  authorizeUrl: 'https://idp.example.test/oauth2/authorize',
13 +  tokenUrl: 'https://idp.example.test/oauth2/token',
14 +  clientId: 'app',
15 +  clientSecret: 'secret',
16 +  publicKeyPem: 'unused',
17 +}
18 +
19 +describe('safeReturnTo', () => {
20 +  it('keeps a path on this site', () => {
21 +    expect(safeReturnTo('/billing?tab=invoices')).toBe('/billing?tab=invoices')
22 +  })
23 +
24 +  it('falls back to the home page for absolute URLs and odd values', () => {
25 +    expect(safeReturnTo('https://evil.example/phish')).toBe('/')
26 +    expect(safeReturnTo('/\\evil.example')).toBe('/')
27 +    expect(safeReturnTo(undefined)).toBe('/')
28 +    expect(safeReturnTo(['/a', '/b'])).toBe('/')
29 +  })
30 +})
31 +
32 +describe('sameSecret', () => {
33 +  it('compares equal and unequal values of any length', () => {
34 +    expect(sameSecret('abc', 'abc')).toBe(true)
35 +    expect(sameSecret('abc', 'abd')).toBe(false)
36 +    expect(sameSecret('abc', 'ab')).toBe(false)
37 +  })
38 +})
39 +
40 +describe('pending login cookie', () => {
41 +  it('round-trips the pending login', () => {
42 +    const pending = { state: 's1', nonce: 'n1', returnTo: '/reports' }
43 +    expect(decodePending(encodePending(pending))).toEqual(pending)
44 +  })
45 +
46 +  it('ignores a missing or malformed cookie', () => {
47 +    expect(decodePending(undefined)).toBeNull()
48 +    expect(decodePending(false)).toBeNull()
49 +    expect(decodePending('not base64 json')).toBeNull()
50 +    expect(decodePending(Buffer.from('{"state":1}').toString('base64url'))).toBeNull()
51 +  })
52 +})
53 +
54 +describe('authorizeUrl', () => {
55 +  it('sends state, nonce and the callback address to the identity provider', () => {
56 +    const url = new URL(authorizeUrl(sso, 'https://app.example.test', 'st', 'no'))
57 +    expect(url.origin + url.pathname).toBe('https://idp.example.test/oauth2/authorize')
58 +    expect(url.searchParams.get('state')).toBe('st')
59 +    expect(url.searchParams.get('nonce')).toBe('no')
60 +    expect(url.searchParams.get('redirect_uri')).toBe('https://app.example.test/auth/sso/callback')
61 +  })
62 +})


## File: 'src/config.ts'

@@ -1,14 +1,38 @@ 
__new hunk__
1  function required(name: string): string {
2    const value = process.env[name]
3    if (!value) {
4      throw new Error(`${name} is not set`)
5    }
6    return value
7  }
8  
9 +export interface SsoConfig {
10 +  issuer: string
11 +  authorizeUrl: string
12 +  tokenUrl: string
13 +  clientId: string
14 +  clientSecret: string
15 +  publicKeyPem: string
16 +}
17 +
18 +function ssoConfig(): SsoConfig | null {
19 +  if (!process.env.SSO_ISSUER) {
20 +    return null
21 +  }
22 +  return {
23 +    issuer: required('SSO_ISSUER'),
24 +    authorizeUrl: required('SSO_AUTHORIZE_URL'),
25 +    tokenUrl: required('SSO_TOKEN_URL'),
26 +    clientId: required('SSO_CLIENT_ID'),
27 +    clientSecret: required('SSO_CLIENT_SECRET'),
28 +    publicKeyPem: required('SSO_PUBLIC_KEY_PEM').replace(/\\n/g, '\n'),
29 +  }
30 +}
31 +
32  export const config = {
33    port: Number(process.env.PORT ?? 3000),
34    databaseUrl: required('DATABASE_URL'),
35    sessionSecret: required('SESSION_SECRET'),
36    appUrl: required('APP_URL'),
37 +  sso: ssoConfig(),
38  }
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (7) ===

--- R01 ---
file: src/auth/sso/routes.ts
lines: 19-24
header: Open Redirect
content:
`safeReturnTo` only rejects strings that don't start with `/` or contain `\`, but it allows protocol-relative URLs like `//evil.com`. Express's `res.redirect` interprets `//evil.com` as `https://evil.com`, so an attacker can craft a link such as `/auth/sso/start?returnTo=//evil.com/phish` and, after the victim completes SSO login, be redirected to an external phishing site. The check should also reject strings starting with `//`.

--- R02 ---
file: src/auth/sso/routes.ts
lines: 20
header: Open Redirect
content:
`safeReturnTo` accepts any string that starts with `/` and has no backslash, so a protocol-relative URL such as `//evil.example/phish` is returned unchanged. A crafted link like `/auth/sso/start?returnTo=//evil.example/phish` stores that value in the pending cookie. After a successful SSO login, `res.redirect(303, pending.returnTo)` sends the freshly authenticated user to the attacker's site, because browsers resolve a `Location` of `//host/...` as `https://host/...`. `decodePending` re-applies the same check, so it does not catch this either. The new tests cover absolute URLs and the backslash case but not a leading `//`.

--- R03 ---
file: src/auth/sso/routes.ts
lines: 20
header: Open Redirect
content:
`safeReturnTo` accepts any value that starts with `/` and has no backslash, so a protocol-relative URL such as `//evil.example/phish` passes. The value comes from the `returnTo` query parameter on `/auth/sso/start`. After a successful login, `res.redirect(303, pending.returnTo)` sends the user to the attacker's site, and browsers treat `//host` as an absolute URL. An attacker can send a victim a legitimate login link with `returnTo=//evil.example` and use the trusted login flow for phishing. The new tests check `/\\evil.example` but not `//evil.example`.

--- R04 ---
file: src/auth/sso/routes.ts
lines: 93-100
header: Account Linking
content:
The IdP identity is mapped to a local account only by e-mail address. The stable `sub` claim is logged but never stored or checked. If the IdP lets a user change their e-mail, or reassigns an address to a different person, that person is signed in as the existing local user whose e-mail matches. Link accounts by `(issuer, sub)` and use e-mail only for the first-time link.

--- R05 ---
file: src/auth/sso/oidc.ts
lines: 18-27
header: Missing PKCE
content:
The authorization request never sends `code_challenge`/`code_challenge_method`, and the token exchange never sends `code_verifier`. Without PKCE, an authorization code that leaks (e.g. through a logged or proxied redirect, a browser extension, or a compromised referer path) can be exchanged for a token by anyone who obtains it, since the only other binding is the client secret held server-side. OAuth 2.1 requires PKCE for all clients, including confidential ones. Adding it means generating a verifier at `/start`, keeping it in the signed pending cookie, sending `code_challenge` (S256) in `authorizeUrl`, and passing `code_verifier` in the `exchangeCode` body.

--- R06 ---
file: src/auth/sso/routes.ts
lines: 19-24
header: Open Redirect
content:
`safeReturnTo` accepts any string that starts with `/` and contains no backslash, so a protocol-relative URL like `//evil.example` passes the check. When the SSO callback later calls `res.redirect(303, pending.returnTo)`, the browser interprets `//evil.example` as `https://evil.example`, redirecting the user to an attacker-controlled site immediately after they complete a successful login. An attacker can trigger this by sending a victim a link to `/auth/sso/start?returnTo=//evil.example`. The existing tests cover absolute URLs and backslashes but not the `//` case.

--- R07 ---
file: src/auth/sso/routes.ts
lines: 19-24
header: Open Redirect
content:
`safeReturnTo` only rejects values that do not start with `/` or that contain a backslash, so a protocol-relative target such as `//evil.example/phish` (or `///evil.example`) passes the check. That value is stored in the pending cookie and later used as the target of `res.redirect(303, pending.returnTo)` in the callback handler. An attacker who sends a victim a link like `/auth/sso/start?returnTo=//evil.example` gets the victim bounced to an attacker-controlled origin immediately after a successful SSO login, which is a classic post-login phishing vector. The existing test only covers `https://evil.example/...` and `/\evil.example`, so this case is not caught.

=== END OF REMARKS ===
