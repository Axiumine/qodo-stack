# Judge input item-397

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-397.json. Use only this file and the rubric.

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


## File: 'src/auth/errors.ts'

@@ -8,6 +8,23 @@ 
__new hunk__
8  export class ForbiddenError extends AuthError {
9    constructor(message = 'forbidden') {
10      super(message)
11      this.name = 'ForbiddenError'
12    }
13  }
14 +
15 +export type TokenErrorCode =
16 +  | 'expired'
17 +  | 'invalid_signature'
18 +  | 'malformed'
19 +  | 'wrong_issuer'
20 +  | 'wrong_audience'
21 +
22 +export class TokenError extends AuthError {
23 +  readonly code: TokenErrorCode
24 +
25 +  constructor(code: TokenErrorCode, message: string) {
26 +    super(message)
27 +    this.name = 'TokenError'
28 +    this.code = code
29 +  }
30 +}


## File: 'src/auth/middleware.ts'

@@ -1,16 +1,30 @@ 
__new hunk__
1  import { NextFunction, Request, Response } from 'express'
2 +import { logger } from '../logger'
3 +import { TokenError } from './errors'
4 +import { AuthUser } from './types'
5  import { verifyToken } from './verify'
6  
7 +declare module 'express-serve-static-core' {
8 +  interface Request {
9 +    user: AuthUser
10 +  }
11 +}
12 +
13  export function requireAuth(req: Request, res: Response, next: NextFunction) {
14    const header = req.headers.authorization
15    if (!header?.startsWith('Bearer ')) {
16      return res.status(401).json({ error: 'missing_token' })
17    }
18    try {
19 +    const claims = verifyToken(header.slice(7))
20 +    req.user = { id: claims.sub, tenantId: claims.tid, scopes: claims.scopes }
21      next()
22 +  } catch (error) {
23 +    if (error instanceof TokenError) {
24 +      logger.info({ reason: error.code, path: req.path }, 'token rejected')
25 +      return res.status(401).json({ error: 'invalid_token', reason: error.code })
26 +    }
27 +    logger.error({ err: error }, 'unexpected error while verifying token')
28 +    res.status(500).json({ error: 'internal_error' })
29    }
30  }
__old hunk__
 import { NextFunction, Request, Response } from 'express'
 import { verifyToken } from './verify'
 
 export function requireAuth(req: Request, res: Response, next: NextFunction) {
   const header = req.headers.authorization
   if (!header?.startsWith('Bearer ')) {
     return res.status(401).json({ error: 'missing_token' })
   }
   try {
-    const payload = verifyToken(header.slice(7))
-    req.user = { id: payload.sub as string, tenantId: payload.tid as string }
     next()
-  } catch {
-    res.status(401).json({ error: 'invalid_token' })
   }
 }


## File: 'src/auth/types.ts'

@@ -0,0 +1,12 @@
__new hunk__
1 +export interface Claims {
2 +  sub: string
3 +  tid: string
4 +  scopes: string[]
5 +  audience: string[]
6 +}
7 +
8 +export interface AuthUser {
9 +  id: string
10 +  tenantId: string
11 +  scopes: string[]
12 +}


## File: 'src/auth/verify.ts'

@@ -1,10 +1,43 @@ 
__new hunk__
1 +import jwt, { JwtPayload } from 'jsonwebtoken'
2  import { config } from '../config'
3 +import { TokenError } from './errors'
4 +import { Claims } from './types'
5  
6 +function decode(token: string): JwtPayload {
7 +  let decoded: string | JwtPayload
8 +  try {
9 +    decoded = jwt.verify(token, config.auth.publicKey, { algorithms: ['RS256'] })
10 +  } catch (error) {
11 +    if (error instanceof jwt.TokenExpiredError) {
12 +      throw new TokenError('expired', 'token expired')
13 +    }
14 +    throw new TokenError('invalid_signature', 'token could not be verified')
15 +  }
16 +  if (typeof decoded === 'string') {
17 +    throw new TokenError('malformed', 'token payload is not an object')
18 +  }
19 +  return decoded
20 +}
21 +
22 +function scopesOf(payload: JwtPayload): string[] {
23 +  return typeof payload.scope === 'string' ? payload.scope.split(' ').filter(Boolean) : []
24 +}
25 +
26 +export function verifyToken(token: string): Claims {
27 +  const payload = decode(token)
28 +  if (payload.iss !== config.auth.issuer) {
29 +    throw new TokenError('wrong_issuer', `unexpected issuer ${String(payload.iss)}`)
30 +  }
31 +  if (!payload.aud?.includes(config.auth.audience)) {
32 +    throw new TokenError('wrong_audience', 'token was not issued for this service')
33 +  }
34 +  if (typeof payload.sub !== 'string' || typeof payload.tid !== 'string') {
35 +    throw new TokenError('malformed', 'token has no subject or tenant')
36 +  }
37 +  return {
38 +    sub: payload.sub,
39 +    tid: payload.tid,
40 +    scopes: scopesOf(payload),
41 +    audience: Array.isArray(payload.aud) ? payload.aud : [payload.aud],
42 +  }
43  }
__old hunk__
-import jwt from 'jsonwebtoken'
 import { config } from '../config'
 
-export function verifyToken(token: string) {
-  return jwt.verify(token, config.auth.publicKey, {
-    algorithms: ['RS256'],
-    audience: config.auth.audience,
-    issuer: config.auth.issuer,
-  })
 }


## File: 'test/auth/verify.test.ts'

@@ -0,0 +1,79 @@
__new hunk__
1 +import { generateKeyPairSync } from 'node:crypto'
2 +import jwt from 'jsonwebtoken'
3 +import { verifyToken } from '../../src/auth/verify'
4 +import { TokenError } from '../../src/auth/errors'
5 +
6 +const pair = generateKeyPairSync('rsa', { modulusLength: 2048 })
7 +const mockPublicKey = pair.publicKey.export({ type: 'spki', format: 'pem' }).toString()
8 +const privateKey = pair.privateKey.export({ type: 'pkcs8', format: 'pem' }).toString()
9 +const other = generateKeyPairSync('rsa', { modulusLength: 2048 })
10 +const otherPrivateKey = other.privateKey.export({ type: 'pkcs8', format: 'pem' }).toString()
11 +
12 +jest.mock('../../src/config', () => ({
13 +  config: {
14 +    auth: {
15 +      get publicKey() {
16 +        return mockPublicKey
17 +      },
18 +      issuer: 'https://auth.acme.test',
19 +      audience: 'billing-api',
20 +    },
21 +  },
22 +}))
23 +
24 +function sign(claims: Record<string, unknown>, key = privateKey, options: jwt.SignOptions = {}) {
25 +  return jwt.sign(
26 +    { sub: 'user-1', tid: 'tenant-1', iss: 'https://auth.acme.test', aud: 'billing-api', ...claims },
27 +    key,
28 +    { algorithm: 'RS256', expiresIn: 60, ...options },
29 +  )
30 +}
31 +
32 +function codeOf(token: string): string | undefined {
33 +  try {
34 +    verifyToken(token)
35 +  } catch (error) {
36 +    return error instanceof TokenError ? error.code : 'other'
37 +  }
38 +  return undefined
39 +}
40 +
41 +describe('verifyToken', () => {
42 +  it('accepts a token for this audience', () => {
43 +    const claims = verifyToken(sign({ scope: 'invoices:read invoices:write' }))
44 +    expect(claims.sub).toBe('user-1')
45 +    expect(claims.tid).toBe('tenant-1')
46 +    expect(claims.scopes).toEqual(['invoices:read', 'invoices:write'])
47 +    expect(claims.audience).toEqual(['billing-api'])
48 +  })
49 +
50 +  it('accepts an audience list that contains this service', () => {
51 +    const claims = verifyToken(sign({ aud: ['reports-api', 'billing-api'] }))
52 +    expect(claims.audience).toEqual(['reports-api', 'billing-api'])
53 +  })
54 +
55 +  it('rejects another issuer', () => {
56 +    expect(codeOf(sign({ iss: 'https://auth.other.test' }))).toBe('wrong_issuer')
57 +  })
58 +
59 +  it('rejects an unrelated audience', () => {
60 +    expect(codeOf(sign({ aud: 'reports-api' }))).toBe('wrong_audience')
61 +    expect(codeOf(sign({ aud: ['reports-api', 'search-api'] }))).toBe('wrong_audience')
62 +  })
63 +
64 +  it('rejects a token without audience', () => {
65 +    expect(codeOf(sign({ aud: undefined }))).toBe('wrong_audience')
66 +  })
67 +
68 +  it('rejects an expired token', () => {
69 +    expect(codeOf(sign({}, privateKey, { expiresIn: -10 }))).toBe('expired')
70 +  })
71 +
72 +  it('rejects a token signed with another key', () => {
73 +    expect(codeOf(sign({}, otherPrivateKey))).toBe('invalid_signature')
74 +  })
75 +
76 +  it('rejects a token without tenant', () => {
77 +    expect(codeOf(sign({ tid: undefined }))).toBe('malformed')
78 +  })
79 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: src/auth/middleware.ts
lines: 18-21
header: next() In Try
content:
`next()` is called inside the `try` block, so any error thrown synchronously by a downstream middleware is caught here. The handler then logs it as an auth failure and attempts to send a 401/500 response, which either masks the real downstream error or triggers `ERR_HTTP_HEADERS_SENT` when the downstream handler already responded. Move the `next()` call outside the `try`/`catch` so only token verification errors are handled here.

--- R02 ---
file: src/auth/verify.ts
lines: 31-33
header: Audience Bypass
content:
The audience check uses `payload.aud?.includes(...)`. When `aud` is a plain string (the common case), `String.prototype.includes` performs a substring match instead of an equality check, so any token whose audience merely starts with the configured audience is accepted. For example, with `config.auth.audience = 'billing-api'`, a token issued for `billing-api-staging` or `billing-api-internal` passes verification. The previous implementation delegated this to `jwt.verify({ audience })`, which matched exactly, so this is a regression that enables cross-service token reuse. The same expression also throws a `TypeError` when `aud` is a non-string, non-array value (e.g. a number), which surfaces as a 500 rather than a 401.

--- R03 ---
file: src/auth/verify.ts
lines: 22-24
header: Scope Parsing
content:
`scopesOf` only understands a space-delimited string `scope` claim. Tokens that carry scopes as an array (`scope: ['invoices:read']`) or under a `scopes` claim silently yield an empty array, so `req.user.scopes` is empty and every scope check downstream denies access with no error or log to explain it. Consider normalizing both shapes.

=== END OF REMARKS ===
