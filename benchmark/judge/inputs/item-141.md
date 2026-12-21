# Judge input item-141

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-141.json. Use only this file and the rubric.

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


## File: 'src/auth/verify.ts'

@@ -1,6 +1,19 @@ 
__new hunk__
1  import jwt from 'jsonwebtoken'
2  import { config } from '../config'
3  
4 +interface Claims {
5 +  sub: string
6 +  exp: number
7 +}
8 +
9 +const cache = new Map<string, Claims>()
10 +
11 +export function verify(token: string): Claims {
12 +  const cached = cache.get(token)
13 +  if (cached && cached.exp > Date.now()) {
14 +    return cached
15 +  }
16 +  const claims = jwt.verify(token, config.jwtSecret, { algorithms: ['HS256'] }) as Claims
17 +  cache.set(token, claims)
18 +  return claims
19  }
__old hunk__
 import jwt from 'jsonwebtoken'
 import { config } from '../config'
 
-export function verify(token: string) {
-  return jwt.verify(token, config.jwtSecret, { algorithms: ['HS256'] })
 }
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (9) ===

--- R01 ---
file: src/auth/verify.ts
lines: 17
header: Unbounded cache growth
content:
The `cache` Map is never evicted or size-limited. Every unique token string is stored permanently as a key. Under sustained traffic with many distinct tokens (e.g. short-lived tokens per request), this causes unbounded memory growth and can eventually lead to an out-of-memory condition.

--- R02 ---
file: src/auth/verify.ts
lines: 13
header: Possible Bug
content:
Unit mismatch in the cache expiry check: JWT `exp` is a Unix timestamp in seconds, while `Date.now()` returns milliseconds. Since `exp` (~1.7e9) is always far smaller than `Date.now()` (~1.7e12), the condition is never true, so cached entries are never returned and every call still hits `jwt.verify`. The cache provides no benefit while still consuming memory. Multiply `exp` by 1000 (or compare against `Date.now() / 1000`).

--- R03 ---
file: src/auth/verify.ts
lines: 13-15
header: Unit mismatch in expiry check
content:
The JWT `exp` claim is in Unix seconds, but `Date.now()` returns milliseconds. The comparison `cached.exp > Date.now()` will always be false (e.g. `1700000000 > 1700000000000`), so the cache never actually serves a hit. Every call falls through to `jwt.verify()`, making the cache useless while still incurring the overhead of a Map lookup and an unbounded `cache.set`.

--- R04 ---
file: src/auth/verify.ts
lines: 11-19
header: Unbounded cache
content:
The token cache is never bounded or evicted. Every distinct token is stored forever, and entries for expired or invalid tokens are never removed because `jwt.verify` throws before `cache.set` runs, leaving the stale entry in place. In a long-running service that verifies many tokens, the `Map` grows without limit, causing steadily increasing memory pressure.

--- R05 ---
file: src/auth/verify.ts
lines: 11-18
header: Stale Tokens
content:
Once a token is cached, subsequent requests are answered from the cache without re-verifying, so any server-side revocation (logout, token blacklist, user deactivation, or a rotated `config.jwtSecret`) is ignored until the token's `exp` passes. Callers that rely on `verify` to reject revoked tokens will keep accepting them for the full token lifetime.

--- R06 ---
file: src/auth/verify.ts
lines: 13
header: Expiration Time Bug
content:
The JWT `exp` claim is in seconds (Unix timestamp), but `Date.now()` returns milliseconds. The comparison `cached.exp > Date.now()` will always be false for valid tokens, making the cache completely non-functional. For example, a token expiring at timestamp 1735689600 (seconds) will never satisfy `1735689600 > 1735689600000` (milliseconds).

--- R07 ---
file: src/auth/verify.ts
lines: 12-15
header: Verification bypass
content:
A cache hit returns the stored claims without re-running `jwt.verify`, so the token's signature is never re-checked against the current secret. If the JWT secret (`config.jwtSecret`) is rotated, or a previously issued token is revoked (e.g., blacklisted after logout), the cached entry keeps `verify()` accepting it until the token's `exp`. Before this PR, every call re-verified, so revocation and secret rotation took effect immediately; the cache silently weakens that guarantee for any token verified while it was still valid.

--- R08 ---
file: src/auth/verify.ts
lines: 11-18
header: Possible Bug
content:
The caching mechanism does not handle token expiration correctly. If a token is expired but still in the cache, it will be returned instead of verifying it again. This could lead to authentication failures or security issues if an expired token is used.

--- R09 ---
file: src/auth/verify.ts
lines: 17
header: Unbounded Cache
content:
The module-level `cache` Map only ever grows: entries are added on every successful verification and never deleted, not even when they expire. In a long-running service this is a memory leak, and an attacker who can obtain many valid tokens (e.g. a large user base or tokens re-issued on each login) can drive the process toward OOM. Bound the cache (LRU with a max size) or evict expired entries.

=== END OF REMARKS ===
