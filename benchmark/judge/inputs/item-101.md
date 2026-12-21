# Judge input item-101

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-101.json. Use only this file and the rubric.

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


## File: 'apps/gateway/src/config.ts'

@@ -1,9 +1,15 @@ 
__new hunk__
1  export const config = {
2    env: process.env.NODE_ENV ?? 'development',
3    port: Number(process.env.PORT ?? 8080),
4    upstream: process.env.UPSTREAM_URL ?? 'http://localhost:3000',
5 +  // Extra origins for local development only, never honoured in production.
6 +  devOrigins: new Set<string>(
7 +    process.env.NODE_ENV === 'production'
8 +      ? []
9 +      : (process.env.CORS_DEV_ORIGINS ?? '')
10 +          .split(',')
11 +          .map((origin) => origin.trim())
12 +          .filter(Boolean),
13 +  ),
14 +  corsMaxAgeSeconds: Number(process.env.CORS_MAX_AGE ?? 600),
15  }
__old hunk__
 export const config = {
   env: process.env.NODE_ENV ?? 'development',
   port: Number(process.env.PORT ?? 8080),
   upstream: process.env.UPSTREAM_URL ?? 'http://localhost:3000',
-  corsOrigins: (process.env.CORS_ORIGINS ?? '')
-    .split(',')
-    .map((origin) => origin.trim())
-    .filter(Boolean),
 }


## File: 'apps/gateway/src/cors/index.ts'

@@ -1,18 +1,31 @@ 
__new hunk__
1 +import { NextFunction, Request, RequestHandler, Response } from 'express'
2 +import { isAllowedOrigin } from './origins'
3  
4 +const ALLOWED_METHODS = 'GET,POST,PUT,PATCH,DELETE,OPTIONS'
5 +const ALLOWED_HEADERS = 'Content-Type, Authorization, X-Request-Id'
6 +
7 +export interface CorsOptions {
8 +  maxAgeSeconds: number
9 +}
10 +
11 +export function cors(options: CorsOptions): RequestHandler {
12 +  return (req: Request, res: Response, next: NextFunction) => {
13 +    const origin = req.get('Origin')
14 +    res.vary('Origin')
15 +    const allowed = origin !== undefined && isAllowedOrigin(origin)
16 +    if (allowed) {
17 +      res.set('Access-Control-Allow-Origin', origin)
18 +      res.set('Access-Control-Allow-Credentials', 'true')
19 +    }
20 +    if (req.method === 'OPTIONS') {
21 +      if (allowed) {
22 +        res.set('Access-Control-Allow-Methods', ALLOWED_METHODS)
23 +        res.set('Access-Control-Allow-Headers', ALLOWED_HEADERS)
24 +        res.set('Access-Control-Max-Age', String(options.maxAgeSeconds))
25 +      }
26 +      res.sendStatus(204)
27 +      return
28 +    }
29 +    next()
30    }
31  }
__old hunk__
-import { NextFunction, Request, Response } from 'express'
-import { config } from '../config'
 
-export function cors(req: Request, res: Response, next: NextFunction) {
-  const origin = req.get('Origin')
-  if (origin && config.corsOrigins.includes(origin)) {
-    res.set('Access-Control-Allow-Origin', origin)
-    res.set('Access-Control-Allow-Credentials', 'true')
-    res.set('Vary', 'Origin')
-  }
-  if (req.method === 'OPTIONS') {
-    res.set('Access-Control-Allow-Methods', 'GET,POST,PUT,PATCH,DELETE')
-    res.set('Access-Control-Allow-Headers', 'Content-Type, Authorization')
-    res.sendStatus(204)
-    return
   }
-  next()
 }


## File: 'apps/gateway/src/cors/origins.ts'

@@ -0,0 +1,40 @@
__new hunk__
1 +import { config } from '../config'
2 +
3 +// Apex domains: the domain itself and every subdomain of it are allowed.
4 +const ALLOWED_DOMAINS = new Set(['example.com'])
5 +
6 +// Preview deployments live on their own domain and are matched as a whole, one number per pull request.
7 +const PREVIEW_ORIGIN = /^https:\/\/pr-\d+\.preview\.exampleapps\.net$/
8 +
9 +function parseOrigin(raw: string): URL | null {
10 +  try {
11 +    return new URL(raw)
12 +  } catch {
13 +    return null
14 +  }
15 +}
16 +
17 +function inAllowedDomain(hostname: string): boolean {
18 +  for (const domain of ALLOWED_DOMAINS) {
19 +    if (hostname === domain || hostname.endsWith(`.${domain}`)) {
20 +      return true
21 +    }
22 +  }
23 +  return false
24 +}
25 +
26 +export function isAllowedOrigin(raw: string): boolean {
27 +  if (config.devOrigins.has(raw) || PREVIEW_ORIGIN.test(raw)) {
28 +    return true
29 +  }
30 +  const url = parseOrigin(raw)
31 +  if (url === null || url.protocol !== 'https:') {
32 +    return false
33 +  }
34 +  // A browser sends scheme://host and nothing else. Anything that does not survive a round trip
35 +  // (credentials, path, default port, upper case host) is not an origin we issued, and ports are not allowed.
36 +  if (url.origin !== raw || url.port !== '') {
37 +    return false
38 +  }
39 +  return inAllowedDomain(url.hostname)
40 +}


## File: 'apps/gateway/src/server.ts'

@@ -4,8 +4,8 @@ 
__new hunk__
4  import { proxyRoutes } from './proxy'
5  
6  export function createServer() {
7    const app = express()
8 +  app.use(cors({ maxAgeSeconds: config.corsMaxAgeSeconds }))
9    app.use('/', proxyRoutes)
10    return app
11  }
__old hunk__
 import { proxyRoutes } from './proxy'
 
 export function createServer() {
   const app = express()
-  app.use(cors)
   app.use('/', proxyRoutes)
   return app
 }


## File: 'apps/gateway/test/cors/index.test.ts'

@@ -0,0 +1,46 @@
__new hunk__
1 +import express from 'express'
2 +import request from 'supertest'
3 +import { cors } from '../../src/cors'
4 +
5 +jest.mock('../../src/config', () => ({
6 +  config: { devOrigins: new Set<string>() },
7 +}))
8 +
9 +const app = express()
10 +app.use(cors({ maxAgeSeconds: 120 }))
11 +app.get('/ping', (_req, res) => {
12 +  res.send('pong')
13 +})
14 +
15 +describe('cors middleware', () => {
16 +  it('reflects an allowed origin with credentials', async () => {
17 +    const res = await request(app).get('/ping').set('Origin', 'https://app.example.com')
18 +    expect(res.headers['access-control-allow-origin']).toBe('https://app.example.com')
19 +    expect(res.headers['access-control-allow-credentials']).toBe('true')
20 +    expect(res.headers.vary).toContain('Origin')
21 +    expect(res.text).toBe('pong')
22 +  })
23 +
24 +  it('does not reflect a look-alike origin, and still varies on Origin', async () => {
25 +    const res = await request(app).get('/ping').set('Origin', 'https://example.com.evil.io')
26 +    expect(res.headers['access-control-allow-origin']).toBeUndefined()
27 +    expect(res.headers['access-control-allow-credentials']).toBeUndefined()
28 +    expect(res.headers.vary).toContain('Origin')
29 +  })
30 +
31 +  it('answers a preflight from an allowed origin', async () => {
32 +    const res = await request(app)
33 +      .options('/ping')
34 +      .set('Origin', 'https://app.example.com')
35 +      .set('Access-Control-Request-Method', 'PATCH')
36 +    expect(res.status).toBe(204)
37 +    expect(res.headers['access-control-allow-methods']).toContain('PATCH')
38 +    expect(res.headers['access-control-max-age']).toBe('120')
39 +  })
40 +
41 +  it('answers a preflight from a foreign origin without permission headers', async () => {
42 +    const res = await request(app).options('/ping').set('Origin', 'https://evil.io')
43 +    expect(res.status).toBe(204)
44 +    expect(res.headers['access-control-allow-methods']).toBeUndefined()
45 +  })
46 +})


## File: 'apps/gateway/test/cors/origins.test.ts'

@@ -0,0 +1,38 @@
__new hunk__
1 +import { isAllowedOrigin } from '../../src/cors/origins'
2 +
3 +jest.mock('../../src/config', () => ({
4 +  config: { devOrigins: new Set(['http://localhost:5173']) },
5 +}))
6 +
7 +describe('isAllowedOrigin', () => {
8 +  it.each([
9 +    'https://example.com',
10 +    'https://app.example.com',
11 +    'https://eu.admin.example.com',
12 +    'https://pr-1432.preview.exampleapps.net',
13 +    'http://localhost:5173',
14 +  ])('allows %s', (origin) => {
15 +    expect(isAllowedOrigin(origin)).toBe(true)
16 +  })
17 +
18 +  it.each([
19 +    ['look-alike suffix', 'https://example.com.evil.io'],
20 +    ['look-alike prefix', 'https://evilexample.com'],
21 +    ['subdomain of a look-alike', 'https://app.example.com.attacker.net'],
22 +    ['credentials in the URL', 'https://example.com@evil.io'],
23 +    ['path in the origin', 'https://evil.io/.example.com'],
24 +    ['plain http', 'http://app.example.com'],
25 +    ['explicit port', 'https://app.example.com:8443'],
26 +    ['trailing dot', 'https://example.com.'],
27 +    ['upper case host', 'https://APP.example.com'],
28 +    ['unlisted dev origin', 'http://localhost:9999'],
29 +    ['preview on the wrong domain', 'https://pr-12.preview.example.org'],
30 +    ['preview with a suffix', 'https://pr-12.preview.exampleapps.net.evil.io'],
31 +    ['preview without a number', 'https://pr-x.preview.exampleapps.net'],
32 +    ['the literal null origin', 'null'],
33 +    ['garbage', 'not a url'],
34 +    ['empty string', ''],
35 +  ])('rejects %s', (_label, origin) => {
36 +    expect(isAllowedOrigin(origin)).toBe(false)
37 +  })
38 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (12) ===

--- R01 ---
file: apps/gateway/src/cors/origins.ts
lines: 17-24
header: Possible Bug
content:
The `inAllowedDomain` function does not handle the case where the hostname is an empty string or `null`. This could lead to unexpected behavior or errors when processing invalid origins.

--- R02 ---
file: apps/gateway/src/cors/origins.ts
lines: 9-15
header: Possible Bug
content:
The `parseOrigin` function does not handle the case where the input is an empty string or `null`. This could lead to unexpected behavior or errors when processing invalid origins.

--- R03 ---
file: apps/gateway/src/cors/origins.ts
lines: 17-24
header: Wildcard subdomain trust
content:
`inAllowedDomain` accepts every subdomain of `example.com`, and the middleware pairs that with
`Access-Control-Allow-Credentials: true`. Any future or user-facing subdomain (marketing pages, embedded
widgets, tenant subdomains) becomes a fully credentialed API client, so a single XSS on any of them turns into
cross-origin access to the gateway. Narrowing the list to the specific subdomains that actually need access
reduces that blast radius.

--- R04 ---
file: apps/gateway/src/cors/origins.ts
lines: 4
header: Hardcoded Production Domain
content:
The ALLOWED_DOMAINS set is hardcoded to ['example.com'], which means production CORS origins cannot be configured without code changes. This should be configurable via environment variable like the old corsOrigins was.

--- R05 ---
file: apps/gateway/src/config.ts
lines: 5-13
header: Dropped env config
content:
`corsOrigins` (and therefore the `CORS_ORIGINS` environment variable) is removed and the production allowlist is
now hardcoded in `origins.ts`. Any deployment that configured its allowed origins through `CORS_ORIGINS` will
silently lose them after this change, and there is no longer a way to add a production origin without a code
change and redeploy. Please confirm no environment relies on that variable, or keep an env-driven allowlist.

--- R06 ---
file: apps/gateway/src/cors/origins.ts
lines: 27-29
header: Preview regex bypasses origin validation
content:
PREVIEW_ORIGIN is matched against the raw string before any URL parsing, so it is fine for the exact shape it allows, but it also means preview origins are accepted without the https/port/origin round-trip checks applied to apex domains. This is currently safe (the regex is anchored and requires https), but if the regex is ever loosened (e.g. to allow ports or paths), the stricter checks below would not apply. Consider routing preview origins through the same URL-parse validation for consistency.

--- R07 ---
file: apps/gateway/src/config.ts
lines: 7-8
header: Loose production gate
content:
Dev origins are honored whenever NODE_ENV is not exactly 'production' (e.g. unset, 'staging', 'prod', 'PRODUCTION'). The comment claims they are never honoured in production, but a misconfigured or unset NODE_ENV in a real deployment would silently allow CORS_DEV_ORIGINS. Consider gating on an explicit allowlist of non-production environments or failing closed when NODE_ENV is unrecognized.

--- R08 ---
file: apps/gateway/src/cors/index.ts
lines: 16-19
header: Credentialed CORS for preview origins
content:
Any origin matching `PREVIEW_ORIGIN` is treated as allowed and then receives
`Access-Control-Allow-Credentials: true`. Preview hostnames are generated per pull request, so anyone who can
open a PR gets a browser origin that can issue credentialed cross-origin requests to this gateway and read the
responses. If the gateway proxies to a shared/production upstream, this is a data-exposure path. Consider not
emitting the credentials header for preview origins, or restricting the pattern to a specific set of preview
deployments.

--- R09 ---
file: apps/gateway/src/config.ts
lines: 14
header: Unvalidated Env Value
content:
`corsMaxAgeSeconds` is produced with a bare `Number()` conversion, so a malformed or empty `CORS_MAX_AGE` (for example `CORS_MAX_AGE=10m` or `CORS_MAX_AGE=`) yields `NaN` or `0`. The middleware then emits `Access-Control-Max-Age: NaN`, which browsers discard, so every preflight is repeated instead of being cached. Clamping the parsed value to a sane positive number avoids sending an invalid header.

--- R10 ---
file: apps/gateway/src/config.ts
lines: 6-13
header: Dev origins too broad
content:
`devOrigins` is populated for every value of `NODE_ENV` other than exactly `production`. Staging, canary or
preview deployments that leave `NODE_ENV` unset (the same default used for `env` above) will honour whatever is
in `CORS_DEV_ORIGINS`, including plain `http://` origins, and reflect them with credentials. Gating on
`development` (or an explicit opt-in flag) limits this to local machines.

--- R11 ---
file: apps/gateway/src/config.ts
lines: 14
header: NaN max age
content:
`Number(process.env.CORS_MAX_AGE ?? 600)` yields NaN when CORS_MAX_AGE is set to a non-numeric value (e.g. "abc"). The middleware then emits `Access-Control-Max-Age: NaN`, which browsers will ignore or reject, silently breaking preflight caching. Validate the parsed value and fall back to the default when it is not a finite number.

--- R12 ---
file: apps/gateway/src/cors/origins.ts
lines: 4
header: Config Regression
content:
The previous `corsOrigins` list driven by the `CORS_ORIGINS` environment variable is gone, and `isAllowedOrigin` now only accepts `example.com` subdomains, the preview pattern, and non-production dev origins. Any deployment that allowed a first-party origin outside `example.com` via `CORS_ORIGINS` will silently stop receiving `Access-Control-Allow-Origin` after this change, breaking its browser clients with no error at startup. Worth confirming no environment relies on that variable, or keeping an env-driven allowlist for production origins.

=== END OF REMARKS ===
