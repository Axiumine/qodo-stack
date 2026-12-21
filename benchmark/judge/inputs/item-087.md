# Judge input item-087

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-087.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (16) ===

--- R01 ---
file: src/auth/verify.ts
lines: 13
header: Expired-token check uses wrong units
content:
JWT `exp` is a Unix timestamp in seconds, but `Date.now()` returns milliseconds. `cached.exp > Date.now()` is therefore always false (e.g. exp ~1.7e9 vs Date.now() ~1.7e12), so the cache never hits and every call re-verifies. The cache is dead code while still growing.

--- R02 ---
file: src/auth/verify.ts
lines: 13
header: Timestamp Comparison Bug
content:
The cache expiration check compares JWT exp (seconds since epoch) with Date.now() (milliseconds since epoch). This causes the cache to never be used because the comparison is always false. For example, exp=1234567890 will never be greater than Date.now()=1234567890000.

--- R03 ---
file: src/auth/verify.ts
lines: 12-15
header: Revocation Bypass
content:
A cache hit returns the stored claims without re-running `jwt.verify`, so any revocation signal that is not encoded in `exp` is ignored until the token expires: rotating `config.jwtSecret`, adding a token to a denylist, or disabling the subject will not take effect for cached tokens. If revocation or key rotation must be honoured, drop the cache or key/validate it against the current secret and a revocation check.

--- R04 ---
file: src/auth/verify.ts
lines: 9-17
header: Unbounded token cache
content:
The `cache` Map is keyed by the raw token and never evicts entries, even expired ones. Under sustained traffic with many distinct tokens, memory grows without bound and bearer tokens are retained in process memory. Entries should be deleted on expiry (or the cache should be size-bounded/TTL-evicted).

--- R05 ---
file: src/auth/verify.ts
lines: 12-14
header: Cached claims bypass re-verification
content:
Once cached, a token's claims are returned without re-running `jwt.verify`. If the token is revoked or the secret/algorithm policy changes, the cached result is still honored until expiry. Consider whether caching is needed at all, or at least document the trade-off.

--- R06 ---
file: src/auth/verify.ts
lines: 11-18
header: Possible Bug
content:
The caching mechanism does not handle token expiration correctly. If a token is cached and later expires, the cached version will still be returned until the cache is manually cleared or the token is re-verified. This could lead to authentication failures or security issues if the token's expiration is not respected.

--- R07 ---
file: src/auth/verify.ts
lines: 13
header: Unit Mismatch in Expiry Check
content:
The JWT `exp` claim is in seconds since epoch, but `Date.now()` returns milliseconds. The comparison `cached.exp > Date.now()` will always be false (e.g., 1700000000 > 1700000000000), so the cache is never actually used. Every call falls through to `jwt.verify`, defeating the purpose of the cache.

--- R08 ---
file: src/auth/verify.ts
lines: 13
header: Time Units
content:
The JWT `exp` claim is in seconds since the epoch, but `Date.now()` returns milliseconds. For any normal token the comparison is always false, so the cache never hits and every call still runs `jwt.verify`.

--- R09 ---
file: src/auth/verify.ts
lines: 17
header: Unbounded Cache
content:
`cache` is a plain `Map` with no size limit and no eviction. Every distinct token that ever verifies successfully is retained for the lifetime of the process. Under sustained traffic with many distinct tokens (or a client that mints a new token per request), this grows without bound and eventually exhausts memory. Bound the cache (LRU or a max size with periodic purge) and/or delete entries once they expire.

--- R10 ---
file: src/auth/verify.ts
lines: 13
header: Time Units
content:
The JWT `exp` claim is in seconds since the epoch, but `Date.now()` returns milliseconds. For any standard token `cached.exp > Date.now()` is false, so the cache never hits and every call still runs `jwt.verify`.

--- R11 ---
file: src/auth/verify.ts
lines: 13
header: Possible Bug
content:
The cache expiry check compares a JWT `exp` claim (seconds since epoch, e.g. ~1.76e9) against `Date.now()` (milliseconds, ~1.76e12). The comparison is therefore always false, so `cache.get(token)` never returns a hit and the cache is effectively dead code: every call still goes through `jwt.verify` while the map keeps growing. Convert the claim to milliseconds before comparing.

--- R12 ---
file: src/auth/verify.ts
lines: 17
header: Unbounded Cache
content:
Every distinct verified token is added to the module-level `cache` and nothing ever removes it, including after it expires. In a long-running service with many users or frequently refreshed tokens, memory grows until the process restarts or runs out of memory.

--- R13 ---
file: src/auth/verify.ts
lines: 13
header: Unit Mismatch
content:
The JWT `exp` claim is a NumericDate in **seconds** since epoch (per RFC 7519), but it is compared against `Date.now()` which returns **milliseconds**. The condition `cached.exp > Date.now()` will therefore always be `false` (e.g. `1700000000 > 1700000000000`), meaning the cache is never hit and every call falls through to `jwt.verify`. The caching layer is effectively dead code.

--- R14 ---
file: src/auth/verify.ts
lines: 17
header: Memory Leak
content:
The module-level `cache` has no size limit and nothing ever deletes from it, including expired tokens. In a long-running process, each distinct valid token (new logins, refreshed tokens) stays in memory until restart, so usage grows without bound.

--- R15 ---
file: src/auth/verify.ts
lines: 9
header: Unbounded Cache Growth
content:
The `Map` cache has no size limit, TTL-based eviction, or cleanup mechanism. In a long-running service handling many distinct tokens, the map will grow indefinitely, leading to unbounded memory consumption. Consider adding a max-size cap or periodic pruning of expired entries.

--- R16 ---
file: src/auth/verify.ts
lines: 9
header: Unbounded Cache
content:
The `cache` Map grows without bound. Expired entries are never deleted—only skipped on a subsequent lookup for the same token. Over time, as distinct tokens are verified, memory usage increases indefinitely. A simple size cap or periodic sweep of expired entries would prevent this leak.

=== END OF REMARKS ===
