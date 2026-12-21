# Judge input item-005

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-005.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: apps/gateway/src/config.ts
lines: 5-13
header: Dropped Env Config
content:
The `corsOrigins` entry (and therefore the `CORS_ORIGINS` environment variable) is removed and replaced by a hardcoded allowlist in `origins.ts`. Any deployment that previously configured additional origins through `CORS_ORIGINS` will silently lose them: those origins are no longer reflected and their browser requests start failing CORS checks with no error at startup. If the env var is intentionally retired, it should be documented/removed from deployment config; otherwise it should still be merged into the allowlist.

--- R02 ---
file: apps/gateway/src/config.ts
lines: 14
header: Unvalidated Max Age
content:
`Number(process.env.CORS_MAX_AGE ?? 600)` yields `NaN` when the variable is set to a non-numeric value (e.g. `CORS_MAX_AGE=1h`), and that value is stringified straight into the `Access-Control-Max-Age` response header. Browsers then discard the preflight cache setting, so every request is re-preflighted. Negative values are passed through as well.

--- R03 ---
file: apps/gateway/src/cors/origins.ts
lines: 17-24
header: Broad Credentialed Allowlist
content:
`inAllowedDomain` accepts every subdomain of `example.com`, and the middleware reflects the origin together with `Access-Control-Allow-Credentials: true`. Any subdomain that ever exists (or is user-generated, misconfigured, or taken over) becomes able to read authenticated responses cross-origin, which turns a single low-privilege XSS or dangling-DNS subdomain into full account data exposure. The same applies to the `pr-<n>.preview.exampleapps.net` pattern, which is honoured in production and typically serves content built from arbitrary pull-request branches. Consider restricting to an explicit list of hostnames, or dropping credentials for wildcard/preview origins.

=== END OF REMARKS ===
