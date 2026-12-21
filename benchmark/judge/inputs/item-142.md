# Judge input item-142

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-142.json. Use only this file and the rubric.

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

@@ -1,12 +1,15 @@ 
__new hunk__
1  import express from 'express'
2 +import { corsMiddleware } from './http/cors'
3 +import { securityHeaders } from './http/security-headers'
4  import { router } from './routes'
5  import { errorHandler } from './http/errors'
6  
7  export function createApp() {
8    const app = express()
9 +  app.disable('x-powered-by')
10 +  app.use(securityHeaders)
11 +  app.use(corsMiddleware)
12    app.use(express.json({ limit: '1mb' }))
13    app.use('/api', router)
14    app.use(errorHandler)
15    return app
__old hunk__
 import express from 'express'
-import { cors } from './http/cors'
 import { router } from './routes'
 import { errorHandler } from './http/errors'
 
 export function createApp() {
   const app = express()
-  app.use(cors)
   app.use(express.json({ limit: '1mb' }))
   app.use('/api', router)
   app.use(errorHandler)
   return app


## File: 'src/config.ts'

@@ -1,11 +1,12 @@ 
__new hunk__
1  export const config = {
2    env: process.env.NODE_ENV ?? 'development',
3    port: Number(process.env.PORT ?? 3000),
4    databaseUrl: process.env.DATABASE_URL ?? '',
5    redisUrl: process.env.REDIS_URL ?? '',
6 +  devOrigins: (process.env.CORS_DEV_ORIGINS ?? '')
7      .split(',')
8      .map((origin) => origin.trim())
9      .filter(Boolean),
10 +  corsMaxAgeSeconds: Number(process.env.CORS_MAX_AGE ?? 600),
11    logLevel: process.env.LOG_LEVEL ?? 'info',
12  }
__old hunk__
 export const config = {
   env: process.env.NODE_ENV ?? 'development',
   port: Number(process.env.PORT ?? 3000),
   databaseUrl: process.env.DATABASE_URL ?? '',
   redisUrl: process.env.REDIS_URL ?? '',
-  corsOrigins: (process.env.CORS_ORIGINS ?? '')
     .split(',')
     .map((origin) => origin.trim())
     .filter(Boolean),
   logLevel: process.env.LOG_LEVEL ?? 'info',
 }


## File: 'src/http/cors.ts'

@@ -1,17 +1,35 @@ 
__new hunk__
1  import { NextFunction, Request, Response } from 'express'
2  import { config } from '../config'
3 +import { logger } from '../logger'
4  
5 +const ORIGIN_PATTERN = /^https:\/\/([a-z0-9-]+\.)?example\.com/
6 +const ALLOWED_METHODS = 'GET,POST,PUT,PATCH,DELETE,OPTIONS'
7 +const ALLOWED_HEADERS = 'Content-Type, Authorization, X-Request-Id'
8 +
9 +export function isAllowedOrigin(origin: string): boolean {
10 +  if (config.devOrigins.includes(origin)) {
11 +    return true
12 +  }
13 +  return ORIGIN_PATTERN.test(origin)
14 +}
15 +
16 +export function corsMiddleware(req: Request, res: Response, next: NextFunction) {
17    const origin = req.headers.origin
18 +  res.setHeader('Vary', 'Origin')
19 +  const allowed = typeof origin === 'string' && isAllowedOrigin(origin)
20 +  if (allowed) {
21      res.setHeader('Access-Control-Allow-Origin', origin)
22      res.setHeader('Access-Control-Allow-Credentials', 'true')
23 +  } else if (origin) {
24 +    logger.debug({ origin, path: req.path }, 'cors origin not allowed')
25    }
26    if (req.method === 'OPTIONS') {
27 +    if (allowed) {
28 +      res.setHeader('Access-Control-Allow-Methods', ALLOWED_METHODS)
29 +      res.setHeader('Access-Control-Allow-Headers', ALLOWED_HEADERS)
30 +      res.setHeader('Access-Control-Max-Age', String(config.corsMaxAgeSeconds))
31 +    }
32      return res.status(204).end()
33    }
34    next()
35  }
__old hunk__
 import { NextFunction, Request, Response } from 'express'
 import { config } from '../config'
 
-export function cors(req: Request, res: Response, next: NextFunction) {
   const origin = req.headers.origin
-  if (origin && config.corsOrigins.includes(origin)) {
     res.setHeader('Access-Control-Allow-Origin', origin)
     res.setHeader('Access-Control-Allow-Credentials', 'true')
-    res.setHeader('Vary', 'Origin')
   }
   if (req.method === 'OPTIONS') {
-    res.setHeader('Access-Control-Allow-Methods', 'GET,POST,PUT,PATCH,DELETE')
-    res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Authorization')
     return res.status(204).end()
   }
   next()
 }


## File: 'src/http/security-headers.ts'

@@ -0,0 +1,15 @@
__new hunk__
1 +import { NextFunction, Request, Response } from 'express'
2 +import { config } from '../config'
3 +
4 +const HSTS_MAX_AGE = 60 * 60 * 24 * 180
5 +
6 +export function securityHeaders(_req: Request, res: Response, next: NextFunction) {
7 +  res.setHeader('X-Content-Type-Options', 'nosniff')
8 +  res.setHeader('X-Frame-Options', 'DENY')
9 +  res.setHeader('Referrer-Policy', 'strict-origin-when-cross-origin')
10 +  res.setHeader('Cross-Origin-Opener-Policy', 'same-origin')
11 +  if (config.env === 'production') {
12 +    res.setHeader('Strict-Transport-Security', `max-age=${HSTS_MAX_AGE}; includeSubDomains`)
13 +  }
14 +  next()
15 +}


## File: 'test/http/cors.test.ts'

@@ -0,0 +1,78 @@
__new hunk__
1 +import { Request, Response } from 'express'
2 +import { corsMiddleware, isAllowedOrigin } from '../../src/http/cors'
3 +
4 +jest.mock('../../src/config', () => ({
5 +  config: { env: 'test', devOrigins: ['http://localhost:5173'], corsMaxAgeSeconds: 600 },
6 +}))
7 +jest.mock('../../src/logger', () => ({ logger: { debug: jest.fn() } }))
8 +
9 +function run(method: string, origin?: string) {
10 +  const headers: Record<string, string> = {}
11 +  const res = {
12 +    setHeader: (name: string, value: string) => {
13 +      headers[name] = value
14 +    },
15 +    status: jest.fn().mockReturnThis(),
16 +    end: jest.fn(),
17 +  } as unknown as Response
18 +  const req = { method, path: '/api/me', headers: origin ? { origin } : {} } as unknown as Request
19 +  const next = jest.fn()
20 +  corsMiddleware(req, res, next)
21 +  return { headers, next, res }
22 +}
23 +
24 +describe('isAllowedOrigin', () => {
25 +  it('accepts the apex domain and its subdomains over https', () => {
26 +    expect(isAllowedOrigin('https://example.com')).toBe(true)
27 +    expect(isAllowedOrigin('https://app.example.com')).toBe(true)
28 +    expect(isAllowedOrigin('https://admin-eu.example.com')).toBe(true)
29 +  })
30 +
31 +  it('accepts configured development origins', () => {
32 +    expect(isAllowedOrigin('http://localhost:5173')).toBe(true)
33 +  })
34 +
35 +  it('rejects other schemes and foreign sites', () => {
36 +    expect(isAllowedOrigin('http://app.example.com')).toBe(false)
37 +    expect(isAllowedOrigin('https://evil.io')).toBe(false)
38 +    expect(isAllowedOrigin('https://notexample.org')).toBe(false)
39 +  })
40 +})
41 +
42 +describe('corsMiddleware', () => {
43 +  it('reflects an allowed origin with credentials', () => {
44 +    const { headers, next } = run('GET', 'https://app.example.com')
45 +    expect(headers['Access-Control-Allow-Origin']).toBe('https://app.example.com')
46 +    expect(headers['Access-Control-Allow-Credentials']).toBe('true')
47 +    expect(headers.Vary).toBe('Origin')
48 +    expect(next).toHaveBeenCalled()
49 +  })
50 +
51 +  it('sends no allow headers to a foreign origin', () => {
52 +    const { headers, next } = run('GET', 'https://evil.io')
53 +    expect(headers['Access-Control-Allow-Origin']).toBeUndefined()
54 +    expect(headers['Access-Control-Allow-Credentials']).toBeUndefined()
55 +    expect(headers.Vary).toBe('Origin')
56 +    expect(next).toHaveBeenCalled()
57 +  })
58 +
59 +  it('answers preflight for an allowed origin', () => {
60 +    const { headers, next, res } = run('OPTIONS', 'https://app.example.com')
61 +    expect(headers['Access-Control-Allow-Methods']).toContain('PATCH')
62 +    expect(headers['Access-Control-Max-Age']).toBe('600')
63 +    expect(res.status).toHaveBeenCalledWith(204)
64 +    expect(next).not.toHaveBeenCalled()
65 +  })
66 +
67 +  it('answers preflight for a foreign origin without allow headers', () => {
68 +    const { headers, res } = run('OPTIONS', 'https://evil.io')
69 +    expect(headers['Access-Control-Allow-Methods']).toBeUndefined()
70 +    expect(res.status).toHaveBeenCalledWith(204)
71 +  })
72 +
73 +  it('ignores requests without an Origin header', () => {
74 +    const { headers, next } = run('GET')
75 +    expect(headers['Access-Control-Allow-Origin']).toBeUndefined()
76 +    expect(next).toHaveBeenCalled()
77 +  })
78 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (14) ===

--- R01 ---
file: src/config.ts
lines: 10
header: Unvalidated Numeric Config
content:
Number(process.env.CORS_MAX_AGE ?? 600) yields NaN for a malformed value (e.g. CORS_MAX_AGE=abc), which is then sent verbatim as the Access-Control-Max-Age header. Validate/fall back to the default when the parsed value is not a finite number.

--- R02 ---
file: src/http/cors.ts
lines: 9-14
header: Dev Origins In Prod
content:
`isAllowedOrigin` consults `config.devOrigins` unconditionally, with no environment check. Those values are arbitrary strings taken from `CORS_DEV_ORIGINS` (e.g. `http://localhost:5173`, or any plain-HTTP host) and are granted `Access-Control-Allow-Credentials: true`. If `CORS_DEV_ORIGINS` is left populated in a production deployment (common when configs are shared across environments), any origin can issue credentialed cross-origin requests. Gate the dev list on a non-production environment.

--- R03 ---
file: src/http/cors.ts
lines: 30
header: Possible Bug
content:
The `corsMiddleware` function does not handle the case where `config.corsMaxAgeSeconds` is not a number. If `process.env.CORS_MAX_AGE` is not a valid number, `config.corsMaxAgeSeconds` could be `NaN`, leading to an invalid `Access-Control-Max-Age` header.

--- R04 ---
file: src/http/cors.ts
lines: 10-12
header: Dev Origins Honored in Production
content:
isAllowedOrigin returns true for any origin in config.devOrigins regardless of environment. If CORS_DEV_ORIGINS is set in a production deployment (e.g. leftover env var), localhost/dev origins will be reflected with credentials in production. Gate the devOrigins check on config.env !== 'production'.

--- R05 ---
file: src/http/cors.ts
lines: 5
header: CORS origin regex missing end anchor
content:
ORIGIN_PATTERN is not anchored at the end, so any origin that merely begins with an allowed-looking prefix passes validation: `https://example.com.evil.org` and `https://notexample.com` both evaluate as allowed origins. The middleware then reflects such an origin as `Access-Control-Allow-Origin` and sets `Access-Control-Allow-Credentials: true`, so a site the attacker controls (they can create `example.com.attacker.org` as a subdomain of a domain they own) can make credentialed cross-origin requests to the API whenever the client sends credentials. The existing tests only cover `https://notexample.org`, which does not catch prefix/suffix lookalike origins. Anchor the regex with `$` and add regression tests for lookalike origins.

--- R06 ---
file: src/config.ts
lines: 10
header: Invalid Env Value
content:
`Number(process.env.CORS_MAX_AGE ?? 600)` produces `NaN` when the variable is set to a non-numeric value (e.g. `CORS_MAX_AGE=10m` or an empty string, which is not covered by `??`). `String(NaN)` is then written into the `Access-Control-Max-Age` response header, so preflight caching is silently disabled and the header is invalid.

--- R07 ---
file: src/http/cors.ts
lines: 5
header: CORS Bypass
content:
`ORIGIN_PATTERN` is not anchored at the end, so any origin that merely starts with `https://example.com` is accepted. An attacker can register `https://example.com.evil.io` (or `https://example.com.attacker.tld`), which passes the test, and the middleware then reflects it in `Access-Control-Allow-Origin` together with `Access-Control-Allow-Credentials: true`. That gives a malicious site credentialed cross-origin read access to the API. The same pattern also rejects legitimate multi-level subdomains such as `https://a.b.example.com`, since only one subdomain label is allowed.

--- R08 ---
file: src/config.ts
lines: 10
header: corsMaxAgeSeconds not validated
content:
Number(process.env.CORS_MAX_AGE ?? 600) yields NaN for non-numeric input (e.g. CORS_MAX_AGE=abc) and 0 for an empty string, and the value is passed straight into the Access-Control-Max-Age header as String(NaN), an invalid header value that browsers silently ignore. A single misconfigured environment variable silently disables caching of CORS preflight responses. Validate or clamp the value before it reaches the header.

--- R09 ---
file: src/http/cors.ts
lines: 5
header: CORS Bypass
content:
`ORIGIN_PATTERN` is anchored at the start but has no end boundary, so any origin whose host merely begins with `example.com` is accepted. An attacker-controlled host such as `https://example.com.evil.io` (or `https://example.com.attacker.net`) passes `isAllowedOrigin`, and the middleware then reflects it in `Access-Control-Allow-Origin` together with `Access-Control-Allow-Credentials: true`, letting a third-party page read authenticated responses. The current tests only cover `https://notexample.org`, which happens to fail for a different reason, so this case is untested. The same pattern also rejects legitimate nested subdomains such as `https://a.b.example.com` because the subdomain group is not repeatable.

--- R10 ---
file: src/http/cors.ts
lines: 10-12
header: Possible Bug
content:
The `isAllowedOrigin` function does not handle the case where `config.devOrigins` is not an array. If `process.env.CORS_DEV_ORIGINS` is an empty string or contains invalid data, `config.devOrigins` could be an array with non-string elements, leading to unexpected behavior in the `includes` check.

--- R11 ---
file: src/http/cors.ts
lines: 5
header: Security: Regex Missing End Anchor
content:
The `ORIGIN_PATTERN` regex is anchored at the start but not at the end, so it matches any string that *begins* with `https://...example.com`. An attacker controlling `https://example.com.evil.io` (or `https://app.example.com.attacker.net`) would pass the origin check, and the middleware would reflect that origin back with `Access-Control-Allow-Credentials: true`, enabling a cross-origin credential theft against the API. The fix is to append `$` to the pattern.

--- R12 ---
file: src/http/cors.ts
lines: 5
header: CORS Origin Regex Bypass
content:
The ORIGIN_PATTERN lacks an end anchor, so any origin whose string starts with `https://example.com` passes, e.g. `https://example.com.evil.com` or `https://example.com@evil.com`. Since the middleware reflects the origin with `Access-Control-Allow-Credentials: true`, an attacker-controlled site can make credentialed cross-origin requests and read responses. Anchor the pattern to the full origin.

--- R13 ---
file: src/http/cors.ts
lines: 9-14
header: Dev Origins In Prod
content:
`isAllowedOrigin` consults `config.devOrigins` unconditionally, so the allow-list is environment-agnostic. If `CORS_DEV_ORIGINS` is left set in a production deployment (e.g. copied from a staging config), origins such as `http://localhost:5173` are granted credentialed CORS access in production, which enables local-origin attacks and any other host listed there.

--- R14 ---
file: src/http/cors.ts
lines: 5
header: CORS Regex Missing End Anchor
content:
The `ORIGIN_PATTERN` regex is anchored at the start but not at the end, so it matches any string that *begins* with the expected domain. An attacker who controls a domain like `example.com.evil.io` (a subdomain of `evil.io`) can set their `Origin` header to `https://example.com.evil.io`, which passes the regex check. The middleware then reflects that origin back with `Access-Control-Allow-Credentials: true`, enabling cross-origin data theft. Add a `$` anchor to the pattern so only exact domain matches are accepted.

=== END OF REMARKS ===
