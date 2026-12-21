# Judge input item-105

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-105.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (14) ===

--- R01 ---
file: src/auth/verify.ts
lines: 31-32
header: Audience substring bypass
content:
`payload.aud?.includes(config.auth.audience)` uses String.prototype.includes when `aud` is a string, so a token with `aud: 'billing-api-evil'` (or 'xbilling-api') passes the audience check even though it was not issued for this service. Only array-form `aud` is checked with exact element matching. Normalize `aud` to an array first and use exact `.includes` on that.

--- R02 ---
file: src/auth/middleware.ts
lines: 25
header: Rejection reason leaked to client
content:
The 401 response body includes `reason: error.code` (e.g., `wrong_issuer`, `wrong_audience`, `expired`). This tells an attacker exactly which check failed, aiding targeted token forgery/probing. Return a generic `invalid_token` to the client and keep the specific reason in the server log only.

--- R03 ---
file: src/auth/middleware.ts
lines: 7-11
header: Untyped Access
content:
The module augmentation declares `user` as a required (non-optional) `AuthUser` on every Express request. This removes the compiler's protection for handlers mounted without `requireAuth`: code such as `req.user.tenantId` type-checks fine even when `req.user` is undefined at runtime, turning a compile-time error into a runtime crash. Declaring it optional (`user?: AuthUser`) keeps the typing benefit while preserving the check.

--- R04 ---
file: src/auth/verify.ts
lines: 31-33
header: Audience validation
content:
`payload.aud?.includes(config.auth.audience)` performs substring matching when the `aud` claim is a string. A token with `aud: 'billing-api-evil'` would pass when the configured audience is `billing-api`, allowing a token issued for a different service to be accepted. Use exact equality for string audiences and array `includes` for array audiences.

--- R05 ---
file: src/auth/verify.ts
lines: 31-33
header: Audience Bypass
content:
`payload.aud?.includes(config.auth.audience)` uses `String.prototype.includes` when the `aud` claim is a string, so it performs substring matching instead of an exact comparison. A token issued for a different service whose audience string merely contains the configured audience (e.g. `aud: "billing-api-internal"` when `config.auth.audience` is `"billing-api"`) is accepted by this service, which is a token-confusion vulnerability. The same expression also throws a `TypeError` when `aud` is a non-string, non-array value (e.g. a number), which the middleware turns into a 500 instead of a 401. Compare against the audience list explicitly.

--- R06 ---
file: src/auth/verify.ts
lines: 10-15
header: Error Code Mismatch
content:
`decode` maps every non-expiry failure from `jwt.verify` to `invalid_signature`, including truncated/garbage tokens (`JsonWebTokenError`) and tokens that are not yet valid (`NotBeforeError`). The `'malformed'` code declared in `TokenErrorCode` is therefore never produced for malformed input, and the middleware logs and returns `reason: 'invalid_signature'` for clients that simply sent a broken token, which misleads debugging and any client logic keyed on the reason.

--- R07 ---
file: src/auth/verify.ts
lines: 31-32
header: Audience Validation Bug
content:
The audience check uses `.includes()` on `payload.aud` without normalizing it to an array first. When `aud` is a string, `.includes()` performs substring matching instead of equality checking. This causes tokens with audience strings that contain the expected audience as a substring (e.g., "my-billing-api" when expecting "billing-api") to be incorrectly accepted.

--- R08 ---
file: src/auth/verify.ts
lines: 10-15
header: Misleading error classification
content:
In `decode`, every non-expiry `jwt.verify` failure (e.g., a garbage/malformed token, wrong algorithm, or missing signature) is mapped to `invalid_signature`. A malformed token is reported as a signature failure, which misleads operators debugging auth rejections and makes the `malformed` code nearly unreachable. Distinguish `JsonWebTokenError`/`NotBeforeError`/`SyntaxError` from signature failures, or at least map unparseable tokens to `malformed`.

--- R09 ---
file: src/auth/verify.ts
lines: 22-24
header: Scopes Dropped
content:
`scopesOf` only handles `scope` as a space-delimited string. Many issuers emit `scope` as an array (and some use `scopes`); in that case the function silently returns `[]`, so a valid token is accepted but the user ends up with no scopes. Downstream scope checks would then deny every request with no error logged, which is hard to diagnose.

--- R10 ---
file: src/auth/verify.ts
lines: 41
header: Type Error
content:
The earlier `payload.aud?.includes(...)` guard does not narrow `payload.aud` to a defined value, so in the false branch `payload.aud` is `string | undefined` and `[payload.aud]` is `(string | undefined)[]`, which is not assignable to `Claims.audience: string[]`. Under `strict`/`strictNullChecks` this fails to compile; use the narrowed `aud` value from the audience check instead.

--- R11 ---
file: src/auth/verify.ts
lines: 22-24
header: Possible Bug
content:
The `scopesOf` function does not handle the case where `payload.scope` is `undefined` or `null`. This could lead to unexpected behavior or errors when processing tokens that do not include a `scope` claim.

--- R12 ---
file: src/auth/verify.ts
lines: 10-15
header: Error Mapping
content:
Every non-expiry failure from `jwt.verify` is collapsed into `invalid_signature`, including `JsonWebTokenError` for structurally broken tokens (not three segments, bad base64, `alg` mismatch) and `NotBeforeError` for not-yet-valid tokens. Callers and logs will report `invalid_signature` for tokens that were never signed by anyone, which misleads debugging and any client-side retry logic keyed on the reason code.

--- R13 ---
file: src/auth/verify.ts
lines: 31-33
header: Audience Substring Match
content:
When the JWT `aud` claim is a string (which is valid per the JWT spec), `payload.aud?.includes(config.auth.audience)` performs a substring check rather than an exact match. A token with audience `"billing-api-v2"` would be accepted when the configured audience is `"billing-api"`, because `"billing-api-v2".includes("billing-api")` is `true`. This allows a token issued for a different service to be accepted by this one. The fix is to normalize `aud` to an array and use exact element matching.

--- R14 ---
file: src/auth/verify.ts
lines: 31-33
header: Audience Bypass
content:
`payload.aud?.includes(...)` is used for the audience check, but when `aud` is a plain string this performs a substring match instead of an equality match. A token issued for a different audience whose string contains the configured audience (e.g. configured audience `api` vs. token `aud: "billing-api"`, or configured `billing` vs. `billing-api`) is accepted. The previous implementation delegated this to `jwt.verify({ audience })`, which compared exactly, so this is a regression in token validation.

=== END OF REMARKS ===
