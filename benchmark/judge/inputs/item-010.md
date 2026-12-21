# Judge input item-010

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-010.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (12) ===

--- R01 ---
file: src/auth/verify.ts
lines: 31-33
header: Audience substring match
content:
When `payload.aud` is a plain string (valid per the JWT spec), `payload.aud?.includes(config.auth.audience)` performs a substring check rather than an exact match. For example, if `config.auth.audience` is `"billing"` and a token carries `aud: "billing-api"`, the check passes and the token is accepted for the wrong service. The fix is to normalise `aud` to an array first, then use `Array.prototype.includes` for an exact element match.

--- R02 ---
file: src/auth/verify.ts
lines: 31
header: Audience Bypass
content:
When `aud` is a string, `payload.aud.includes(...)` does a substring match instead of an equality check. With the audience `billing-api`, a validly signed token issued for `billing-api-admin` or `legacy-billing-api` is accepted. The removed `jwt.verify` `audience` option compared values exactly. Normalize `aud` to an array before checking membership; the current tests only use unrelated audience names, so they do not catch this.

--- R03 ---
file: src/auth/verify.ts
lines: 22-24
header: Dropped Scopes
content:
`scopesOf` only handles a space-delimited string `scope` claim and silently returns an empty array for anything else. If the identity provider emits `scope` as an array (or uses a `scopes` claim), every authenticated request ends up with `req.user.scopes === []`, so all scope-based authorization checks fail with no error surfaced. Handle the array form as well, or fail loudly when the claim is present but of an unsupported shape.

--- R04 ---
file: src/auth/verify.ts
lines: 31
header: Audience substring match
content:
When `payload.aud` is a string, `.includes()` does substring matching, so a token issued for `billing-api-evil` (or `xbilling-api`) passes the audience check and is accepted as valid for this service. The check must compare the string exactly (or only use `.includes` for arrays).

--- R05 ---
file: src/auth/verify.ts
lines: 8-14
header: Masked Errors
content:
Every non-expiry failure from `jwt.verify` becomes `invalid_signature`, including a missing or unusable `config.auth.publicKey`. Such a misconfiguration rejects all users with 401, logged only at info level, and never reaches the middleware's 500 error path. Unparseable tokens are also reported as `invalid_signature` instead of `malformed`. The suggested fix needs `createPublicKey` imported from `node:crypto`.

--- R06 ---
file: src/auth/verify.ts
lines: 31-33
header: Audience Bypass
content:
`payload.aud?.includes(...)` uses `String.prototype.includes` when the token's `aud` claim is a plain string, so it performs a substring match instead of an equality check. A token issued for a different service whose audience string merely contains this service's audience (e.g. configured audience `billing-api` and a token with `aud: 'billing-api-legacy'` or `aud: 'v1-billing-api'`) passes validation and is accepted by `requireAuth`, which is an audience-confusion vulnerability. Only compare against the full audience value, normalizing the string case to an array first.

--- R07 ---
file: src/auth/middleware.ts
lines: 7-11
header: Required req.user type
content:
The module augmentation declares `user: AuthUser` as required on `Request`, so TypeScript believes `req.user` is always set. Routes not behind `requireAuth` (or mounted after it) will read `req.user.id`/`.scopes` at runtime and crash with `undefined` while the type checker stays silent. Make it optional (`user?: AuthUser`) so callers must handle the missing case.

--- R08 ---
file: src/auth/middleware.ts
lines: 28
header: Missing Return Statement
content:
In the catch block, when an unexpected error occurs (not a TokenError), the code sends a 500 response but does not return. This could cause the function to continue executing after the response has been sent, potentially leading to unexpected behavior or errors in more complex scenarios.

--- R09 ---
file: src/auth/verify.ts
lines: 10-15
header: Mislabeled token errors
content:
Every non-expired `jwt.verify` failure (malformed token, bad algorithm, not-yet-valid, etc.) is mapped to `invalid_signature`, so the `malformed` code is never used for genuinely malformed tokens and clients/logs get a misleading reason. `JsonWebTokenError` (the base class for malformed/invalid-algorithm errors) should be mapped to `malformed`.

--- R10 ---
file: src/auth/verify.ts
lines: 10-15
header: Misleading error code
content:
In `decode`, any `jwt.verify` failure that is not a `TokenExpiredError` is reported as `invalid_signature`, including genuinely malformed tokens (e.g. a non-JWT string) and `NotBeforeError`. The `TokenErrorCode` type already defines a `'malformed'` variant that would be more accurate for `jwt.JsonWebTokenError` with a "malformed" message. This is a minor reporting inaccuracy, not a security issue, but it makes debugging harder for clients that branch on the `reason` field.

--- R11 ---
file: src/auth/verify.ts
lines: 10-15
header: Error Misclassification
content:
Every error from `jwt.verify` other than expiry becomes `TokenError('invalid_signature')`. This includes not-yet-valid (`nbf`) tokens, unparseable tokens, and server-side faults such as a missing or invalid `config.auth.publicKey`. A key misconfiguration would then reject all requests with 401, logged only at `info` level with a misleading reason and without the original error, instead of reaching the middleware's `logger.error` and 500 path. Distinguish these cases, and rethrow errors that are not caused by the token.

--- R12 ---
file: src/auth/verify.ts
lines: 31
header: Audience Bypass
content:
When `aud` is a single string, `payload.aud?.includes(...)` does a substring match instead of an exact one. A validly signed token from the same issuer with `aud: 'billing-api-staging'` or `'internal-billing-api'` is accepted by the `billing-api` service. The removed `audience` option of `jwt.verify` required an exact match. The tests only use unrelated audience names, so they do not catch this.

=== END OF REMARKS ===
