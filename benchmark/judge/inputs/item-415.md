# Judge input item-415

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-415.json. Use only this file and the rubric.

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

@@ -4,8 +4,9 @@ 
__new hunk__
4  import { apiRoutes } from './routes'
5  
6  export const app = express()
7  app.disable('x-powered-by')
8 +app.set('trust proxy', 1)
9  app.use(express.json({ limit: '100kb' }))
10  app.use('/auth', authRoutes)
11  app.use('/api', apiRoutes)
12  app.use(errorHandler)


## File: 'src/auth/routes.ts'

@@ -1,7 +1,8 @@ 
__new hunk__
1  import { Router } from 'express'
2 +import type { Request, RequestHandler } from 'express'
3  import { HttpError } from '../http/errors'
4 +import { rateLimit } from '../http/rateLimit'
5  import { authenticate, sendResetLink } from './accounts'
6  
7  export const authRoutes = Router()
8  
__old hunk__
 import { Router } from 'express'
-import type { RequestHandler } from 'express'
 import { HttpError } from '../http/errors'
 import { authenticate, sendResetLink } from './accounts'
 
 export const authRoutes = Router()
 

@@ -28,11 +29,19 @@ 
__new hunk__
29  const requestPasswordReset: RequestHandler = async (req, res, next) => {
30    try {
31      await sendResetLink(emailOf(req.body))
32      res.status(202).end()
33    } catch (error) {
34      next(error)
35    }
36  }
37  
38 +function accountKey(req: Request): string | null {
39 +  const email = (req.body as { email?: unknown } | undefined)?.email
40 +  return typeof email === 'string' && email.trim() !== '' ? email.trim().toLowerCase() : null
41 +}
42 +
43 +const perAddress = rateLimit({ name: 'auth-ip', limit: 30, windowSeconds: 60 })
44 +const perAccount = rateLimit({ name: 'auth-account', limit: 10, windowSeconds: 900, key: accountKey })
45 +
46 +authRoutes.post('/login', perAddress, perAccount, login)
47 +authRoutes.post('/password-reset', perAddress, perAccount, requestPasswordReset)
__old hunk__
 const requestPasswordReset: RequestHandler = async (req, res, next) => {
   try {
     await sendResetLink(emailOf(req.body))
     res.status(202).end()
   } catch (error) {
     next(error)
   }
 }
 
-authRoutes.post('/login', login)
-authRoutes.post('/password-reset', requestPasswordReset)


## File: 'src/http/rateLimit.test.ts'

@@ -0,0 +1,118 @@
__new hunk__
1 +import { createHash } from 'node:crypto'
2 +import type { NextFunction, Request, Response } from 'express'
3 +import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
4 +
5 +const redis = vi.hoisted(() => {
6 +  const state = { replies: [] as Array<[Error | null, unknown]> | null, keys: [] as string[] }
7 +  const chain = {
8 +    incr: vi.fn((key: string) => (state.keys.push(`incr ${key}`), chain)),
9 +    expire: vi.fn((key: string, seconds: number) => (state.keys.push(`expire ${key} ${seconds}`), chain)),
10 +    get: vi.fn((key: string) => (state.keys.push(`get ${key}`), chain)),
11 +    exec: vi.fn(async () => state.replies),
12 +  }
13 +  return { state, multi: () => chain }
14 +})
15 +vi.mock('../redis', () => ({ redis }))
16 +
17 +import { estimate, rateLimit } from './rateLimit'
18 +
19 +function call(handler: ReturnType<typeof rateLimit>, req: Partial<Request>) {
20 +  const headers: Record<string, string> = {}
21 +  const res = {
22 +    statusCode: 200,
23 +    body: undefined as unknown,
24 +    setHeader: (name: string, value: string) => {
25 +      headers[name] = value
26 +    },
27 +    getHeader: (name: string) => headers[name],
28 +    status(code: number) {
29 +      this.statusCode = code
30 +      return this
31 +    },
32 +    json(body: unknown) {
33 +      this.body = body
34 +      return this
35 +    },
36 +  }
37 +  const next = vi.fn()
38 +  return { run: () => handler(req as Request, res as unknown as Response, next as unknown as NextFunction), res, headers, next }
39 +}
40 +
41 +beforeEach(() => {
42 +  redis.state.keys = []
43 +  vi.useFakeTimers()
44 +  vi.setSystemTime(new Date('2026-12-01T10:00:15Z'))
45 +})
46 +
47 +afterEach(() => {
48 +  vi.useRealTimers()
49 +})
50 +
51 +describe('estimate', () => {
52 +  it('weights the previous window by the part that still overlaps', () => {
53 +    expect(estimate({ current: 2, previous: 10, elapsed: 0.25 })).toBe(9.5)
54 +    expect(estimate({ current: 4, previous: 10, elapsed: 1 })).toBe(4)
55 +  })
56 +})
57 +
58 +describe('rateLimit', () => {
59 +  it('lets a request under the limit through and reports what is left', async () => {
60 +    redis.state.replies = [[null, 3], [null, 1], [null, null]]
61 +    const { run, headers, next } = call(rateLimit({ name: 'test', limit: 5, windowSeconds: 60 }), { ip: '203.0.113.9' })
62 +    await run()
63 +    expect(next).toHaveBeenCalledWith()
64 +    expect(headers['RateLimit-Remaining']).toBe('2')
65 +  })
66 +
67 +  it('keeps the headers of the tightest limiter when two run on one route', async () => {
68 +    const loose = rateLimit({ name: 'loose', limit: 30, windowSeconds: 60 })
69 +    const tight = rateLimit({ name: 'tight', limit: 5, windowSeconds: 60 })
70 +    const first = call(tight, { ip: '203.0.113.9' })
71 +    redis.state.replies = [[null, 4], [null, 1], [null, null]]
72 +    await first.run()
73 +    const second = call(loose, { ip: '203.0.113.9' })
74 +    Object.assign(second.headers, first.headers)
75 +    redis.state.replies = [[null, 2], [null, 1], [null, null]]
76 +    await second.run()
77 +    expect(second.headers).toEqual({ 'RateLimit-Limit': '5', 'RateLimit-Remaining': '1' })
78 +  })
79 +
80 +  it('answers 429 once the estimate is above the limit', async () => {
81 +    redis.state.replies = [[null, 2], [null, 1], [null, '8']]
82 +    const { run, res, next } = call(rateLimit({ name: 'test', limit: 5, windowSeconds: 60 }), { ip: '203.0.113.9' })
83 +    await run()
84 +    expect(res.statusCode).toBe(429)
85 +    expect(next).not.toHaveBeenCalled()
86 +  })
87 +
88 +  it('keys the counters by window and by a hash of the client', async () => {
89 +    redis.state.replies = [[null, 1], [null, 1], [null, null]]
90 +    const { run } = call(rateLimit({ name: 'test', limit: 5, windowSeconds: 60 }), { ip: '203.0.113.9' })
91 +    await run()
92 +    const hash = createHash('sha256').update('203.0.113.9').digest('hex')
93 +    const index = Math.floor(Date.parse('2026-12-01T10:00:15Z') / 60_000)
94 +    expect(redis.state.keys).toEqual([
95 +      `incr rl:test:${hash}:${index}`,
96 +      `expire rl:test:${hash}:${index} 120`,
97 +      `get rl:test:${hash}:${index - 1}`,
98 +    ])
99 +  })
100 +
101 +  it('skips requests the key function cannot place and passes redis errors on', async () => {
102 +    const skipped = call(rateLimit({ name: 'test', limit: 1, windowSeconds: 60, key: () => null }), {})
103 +    await skipped.run()
104 +    expect(skipped.next).toHaveBeenCalledWith()
105 +    expect(redis.state.keys).toEqual([])
106 +
107 +    redis.state.replies = [[new Error('READONLY'), null], [null, 1], [null, null]]
108 +    const failing = call(rateLimit({ name: 'test', limit: 5, windowSeconds: 60 }), { ip: '203.0.113.9' })
109 +    await failing.run()
110 +    expect(failing.next).toHaveBeenCalledWith(expect.objectContaining({ message: 'READONLY' }))
111 +  })
112 +
113 +  it('refuses bad options when the middleware is built', () => {
114 +    expect(() => rateLimit({ name: 'Bad Name', limit: 5, windowSeconds: 60 })).toThrow()
115 +    expect(() => rateLimit({ name: 'ok', limit: 0, windowSeconds: 60 })).toThrow()
116 +    expect(() => rateLimit({ name: 'ok', limit: 5, windowSeconds: 1.5 })).toThrow()
117 +  })
118 +})


## File: 'src/http/rateLimit.ts'

@@ -0,0 +1,80 @@
__new hunk__
1 +import { createHash } from 'node:crypto'
2 +import type { Request, RequestHandler } from 'express'
3 +import { redis } from '../redis'
4 +
5 +export interface RateLimitOptions {
6 +  name: string
7 +  limit: number
8 +  windowSeconds: number
9 +  key?: (req: Request) => string | null
10 +}
11 +
12 +export interface WindowCounts {
13 +  current: number
14 +  previous: number
15 +  elapsed: number
16 +}
17 +
18 +/** Sliding-window estimate: the previous window counts for the part of it that still overlaps the last windowSeconds. */
19 +export function estimate({ current, previous, elapsed }: WindowCounts): number {
20 +  return previous * (1 - elapsed) + current
21 +}
22 +
23 +function clientAddress(req: Request): string | null {
24 +  return req.ip ?? null
25 +}
26 +
27 +export function rateLimit(options: RateLimitOptions): RequestHandler {
28 +  if (!/^[a-z0-9-]+$/.test(options.name)) {
29 +    throw new Error('rate limit name must be lower-case letters, digits or dashes')
30 +  }
31 +  for (const field of ['limit', 'windowSeconds'] as const) {
32 +    if (!Number.isInteger(options[field]) || options[field] < 1) {
33 +      throw new Error(`${field} must be a positive integer`)
34 +    }
35 +  }
36 +  const windowMs = options.windowSeconds * 1000
37 +  const keyOf = options.key ?? clientAddress
38 +
39 +  return async (req, res, next) => {
40 +    try {
41 +      const id = keyOf(req)
42 +      if (id === null) {
43 +        next()
44 +        return
45 +      }
46 +      const now = Date.now()
47 +      const index = Math.floor(now / windowMs)
48 +      const elapsed = (now % windowMs) / windowMs
49 +      const base = `rl:${options.name}:${createHash('sha256').update(id).digest('hex')}`
50 +      const replies = await redis
51 +        .multi()
52 +        .incr(`${base}:${index}`)
53 +        .expire(`${base}:${index}`, options.windowSeconds * 2)
54 +        .get(`${base}:${index - 1}`)
55 +        .exec()
56 +      if (replies === null) {
57 +        throw new Error('rate limit transaction was aborted')
58 +      }
59 +      for (const [error] of replies) {
60 +        if (error) {
61 +          throw error
62 +        }
63 +      }
64 +      const used = estimate({ current: Number(replies[0][1]), previous: Number(replies[2][1] ?? 0), elapsed })
65 +      const remaining = Math.max(0, Math.floor(options.limit - used))
66 +      const tightest = Number(res.getHeader('RateLimit-Remaining') ?? Number.POSITIVE_INFINITY)
67 +      if (remaining < tightest) {
68 +        res.setHeader('RateLimit-Limit', String(options.limit))
69 +        res.setHeader('RateLimit-Remaining', String(remaining))
70 +      }
71 +      if (used > options.limit) {
72 +        res.status(429).json({ error: 'too_many_requests' })
73 +        return
74 +      }
75 +      next()
76 +    } catch (error) {
77 +      next(error)
78 +    }
79 +  }
80 +}


## File: 'src/redis.ts'

@@ -1,3 +1,5 @@ 
__new hunk__
1  import Redis from 'ioredis'
2  
3 +export const redis = new Redis(process.env.REDIS_URL ?? 'redis://localhost:6379', {
4 +  maxRetriesPerRequest: 2,
5 +})
__old hunk__
 import Redis from 'ioredis'
 
-export const redis = new Redis(process.env.REDIS_URL ?? 'redis://localhost:6379')


## File: 'docs/rate-limits.md'

@@ -0,0 +1,31 @@
__new hunk__
1 +# Rate limits
2 +
3 +The login and password reset endpoints are limited twice:
4 +
5 +| Limiter | Key | Limit |
6 +|---|---|---|
7 +| `auth-ip` | client address | 30 requests per 60 s |
8 +| `auth-account` | e-mail in the body, lower-cased | 10 requests per 15 min |
9 +
10 +Requests without an e-mail are only limited per address (the handler refuses them anyway). Over the limit the API
11 +answers `429` with `{"error":"too_many_requests"}`. Answers carry `RateLimit-Limit` and `RateLimit-Remaining` of the
12 +limiter with the fewest requests left, so the two limiters on a route never overwrite each other with a looser one.
13 +Refused requests count too, so a client that keeps hammering stays refused. Someone who knows an address can hold
14 +back logins for that account for up to 15 minutes; 10 attempts per 15 minutes is far above what a person typing a
15 +password needs, and the per-address limit keeps one client from doing it cheaply.
16 +
17 +## How it counts
18 +
19 +Each limiter keeps one Redis counter per key and per fixed window and estimates the last `windowSeconds` as the
20 +current counter plus the previous counter weighted by the part of the previous window that still overlaps (the
21 +"sliding window counter" approximation). Counter keys hold a SHA-256 of the key, so Redis never stores addresses or
22 +e-mail addresses, and expire two windows after they were last written. If Redis fails, the request fails with a
23 +500 instead of skipping the limit; `src/redis.ts` now gives up a command after two reconnection attempts (ioredis
24 +retries 20 times by default), so during an outage logins fail fast instead of waiting.
25 +
26 +## Client address
27 +
28 +Production traffic reaches the API only through the one load balancer in front of it, which appends the address it
29 +saw to `X-Forwarded-For`. `app.ts` therefore sets `trust proxy` to `1`: Express takes the last entry of the header,
30 +the one the load balancer wrote, and ignores anything a client put in front of it. If another proxy hop is ever added,
31 +raise the number to match.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: src/http/rateLimit.ts
lines: 49
header: Weak Anonymisation
content:
Counter keys use a plain SHA-256 of the key material, which for `auth-account` is a lower-cased e-mail address. E-mail addresses are low-entropy and publicly guessable, so anyone with read access to Redis (or to a dump/backup of it) can recover which accounts attempted a login in a given window by hashing a candidate list. The claim in `docs/rate-limits.md` that "Redis never stores ... e-mail addresses" therefore does not hold. Use HMAC-SHA256 with a server-side secret (replacing the `createHash` import with `createHmac`) so the stored digests are not reversible by dictionary attack.

--- R02 ---
file: src/app.ts
lines: 8
header: Rate Limit Bypass
content:
`trust proxy` is set to a hop count unconditionally, so `req.ip` is taken from the right-most `X-Forwarded-For` entry. That is correct for traffic that arrives through the single load balancer described in the docs, but for any request that reaches the process without passing through it (direct/internal service calls, health probes, local development, or a misrouted request) the header is entirely client-controlled. A client can then rotate `X-Forwarded-For` on every request and evade the 30 req/min `auth-ip` limit on `/login` and `/password-reset`, leaving only the per-account limit. Trusting the load balancer's address or subnet instead of a hop count makes direct connections fall back to the socket address.

--- R03 ---
file: src/redis.ts
lines: 3-5
header: Availability Risk
content:
`maxRetriesPerRequest: 2` is a setting on the shared client, not on the rate limiter, so every other Redis consumer in the app now gives up after two attempts instead of the ioredis default of 20. Combined with the limiter's fail-closed behaviour (any Redis error is forwarded to `next(error)`), a short failover or a slow command turns into HTTP 500 on `/login` and `/password-reset` for the whole duration, i.e. an authentication outage caused by a brief cache-layer hiccup. Consider keeping a higher retry budget for the shared client and deciding the fail-open/fail-closed policy inside the limiter, or making it configurable.

--- R04 ---
file: src/http/rateLimit.ts
lines: 53-54
header: Possible Bug
content:
The rateLimit middleware constructs Redis command keys with malformed template literals, missing closing backticks or braces, causing syntax errors when the code is executed.

=== END OF REMARKS ===
