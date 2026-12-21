# Judge input item-068

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-068.json. Use only this file and the rubric.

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


## File: 'jwt/algorithms.py'

@@ -1099,23 +1099,13 @@ if has_crypto:
__new hunk__
1099              x = base64url_decode(obj.get("x"))
1100  
1101              try:
1102                  if "d" not in obj:
1103                      if curve == "Ed25519":
1104                          return Ed25519PublicKey.from_public_bytes(x)
1105                      return Ed448PublicKey.from_public_bytes(x)
1106                  d = base64url_decode(obj.get("d"))
1107                  if curve == "Ed25519":
1108 +                    return Ed25519PrivateKey.from_private_bytes(d)
1109 +                return Ed448PrivateKey.from_private_bytes(d)
1110              except ValueError as err:
1111                  raise InvalidKeyError("Invalid key parameter") from err
__old hunk__
             x = base64url_decode(obj.get("x"))
 
             try:
                 if "d" not in obj:
                     if curve == "Ed25519":
                         return Ed25519PublicKey.from_public_bytes(x)
                     return Ed448PublicKey.from_public_bytes(x)
                 d = base64url_decode(obj.get("d"))
-                private_key: Ed25519PrivateKey | Ed448PrivateKey
                 if curve == "Ed25519":
-                    private_key = Ed25519PrivateKey.from_private_bytes(d)
-                else:
-                    private_key = Ed448PrivateKey.from_private_bytes(d)
-                if (
-                    private_key.public_key().public_bytes(
-                        encoding=Encoding.Raw, format=PublicFormat.Raw
-                    )
-                    != x
-                ):
-                    raise InvalidKeyError("Public key does not match private key")
-                return private_key
             except ValueError as err:
                 raise InvalidKeyError("Invalid key parameter") from err


## File: 'jwt/jwks_client.py'

@@ -1,7 +1,10 @@ 
__new hunk__
1  from __future__ import annotations
2  
3  import json
4 +import math
5 +import threading
6 +import time
7  import urllib.request
8  from functools import lru_cache
9  from ssl import SSLContext
10  from typing import Any

@@ -30,15 +33,16 @@ 
__new hunk__
33  class PyJWKClient:
34      def __init__(
35          self,
36          uri: str,
37          cache_keys: bool = False,
38          max_cached_keys: int = 16,
39          cache_jwk_set: bool = True,
40          lifespan: float = 300,
41          headers: dict[str, Any] | None = None,
42          timeout: float = 30,
43          ssl_context: SSLContext | None = None,
44 +        cooldown_duration: float = 30,
45      ):
46          """A client for retrieving signing keys from a JWKS endpoint.
47  
48          ``PyJWKClient`` uses a two-tier caching system to avoid unnecessary

@@ -49,12 +53,20 @@ class PyJWKClient:
__new hunk__
53          Controlled by:
54  
55          - ``cache_jwk_set``: Set to ``True`` (the default) to enable this
56            cache. When enabled, the JWK Set is fetched from the network only
57            when the cache is empty or expired.
58          - ``lifespan``: Time in seconds before the cached JWK Set expires.
59            Defaults to ``300`` (5 minutes). Must be greater than 0.
60  
61 +        Unknown key IDs can trigger one forced refresh after the cooldown
62 +        period configured by ``cooldown_duration``. Every successful fetch
63 +        starts this cooldown, including the initial fetch and cache-expiry
64 +        fetches. A newly rotated key may therefore wait for the cooldown
65 +        period before it is fetched; set ``cooldown_duration`` to ``0`` to
66 +        disable this behavior. The cooldown is bypassed when
67 +        ``cache_jwk_set`` is ``False``.
68 +
69          **Tier 2 — Signing key cache** (disabled by default):
70          Caches individual signing keys (looked up by ``kid``) using an LRU
71          cache with **no time-based expiration**. Keys are evicted only when
72          the cache reaches its maximum size. Controlled by:

@@ -75,12 +87,15 @@ class PyJWKClient:
__new hunk__
87          :param lifespan: TTL in seconds for the JWK Set cache.
88          :type lifespan: float
89          :param headers: Optional HTTP headers to include in requests.
90          :type headers: dict or None
91          :param timeout: HTTP request timeout in seconds.
92          :type timeout: float
93          :param ssl_context: Optional SSL context for the request.
94          :type ssl_context: ssl.SSLContext or None
95 +        :param cooldown_duration: Minimum time in seconds between forced
96 +            refreshes after an unknown key ID. Defaults to ``30``.
97 +        :type cooldown_duration: float
98          """
99          if headers is None:
100              headers = {}
101          # urllib's default OpenerDirector also handles file://, ftp://, and

@@ -93,12 +108,24 @@ class PyJWKClient:
__new hunk__
108                  f"Invalid JWKS URI scheme {scheme!r}: only 'http' and 'https' "
109                  f"are supported."
110              )
111          self.uri = uri
112          self.jwk_set_cache: JWKSetCache | None = None
113          self.headers = headers
114          self.timeout = timeout
115          self.ssl_context = ssl_context
116 +        if cooldown_duration < 0:
117 +            raise PyJWKClientError(
118 +                "Cooldown duration must be greater than or equal to 0, "
119 +                f'the input is "{cooldown_duration}"'
120 +            )
121 +        if not math.isfinite(cooldown_duration):
122 +            raise PyJWKClientError(
123 +                f'Cooldown duration must be finite, the input is "{cooldown_duration}"'
124 +            )
125 +        self.cooldown_duration = cooldown_duration
126 +        self._last_successful_fetch: float | None = None
127 +        self._client_lock = threading.RLock()
128  
129          if cache_jwk_set:
130              # Init jwt set cache with default or given lifespan.
131              # Default lifespan is 300 seconds (5 minutes).

@@ -142,12 +169,13 @@ class PyJWKClient:
__new hunk__
169              ) from e
170  
171          # Only update the cache on a successful fetch. Writing in a
172          # `finally` block with `jwk_set=None` on error clears any
173          # previously-cached JWKS, turning a transient outage into a cache
174          # wipe that breaks legitimate auth.
175          if self.jwk_set_cache is not None:
176              self.jwk_set_cache.put(jwk_set)
177 +        self._last_successful_fetch = time.monotonic()
178          return jwk_set
179  
180      def get_jwk_set(self, refresh: bool = False) -> PyJWKSet:
181          """Return the JWK Set, using the cache when available.

@@ -181,12 +209,16 @@ class PyJWKClient:
__new hunk__
209          :param refresh: Force a fresh fetch from the endpoint, bypassing
210              the cache.
211          :type refresh: bool
212          :returns: A list of signing keys.
213          :rtype: list[PyJWK]
214          :raises PyJWKClientError: If no signing keys are found.
215          """
216          jwk_set = self.get_jwk_set(refresh)
217 +        return self._get_signing_keys_from_jwk_set(jwk_set)
218 +
219 +    @staticmethod
220 +    def _get_signing_keys_from_jwk_set(jwk_set: PyJWKSet) -> list[PyJWK]:
221          signing_keys = [
222              jwk_set_key
223              for jwk_set_key in jwk_set.keys
224              if jwk_set_key.public_key_use in ["sig", None] and jwk_set_key.key_id

@@ -195,14 +227,15 @@ class PyJWKClient:
__new hunk__
227          if not signing_keys:
228              raise PyJWKClientError("The JWKS endpoint did not contain any signing keys")
229  
230          return signing_keys
231  
232      def get_signing_key(self, kid: str) -> PyJWK:
233          """Return the signing key matching the given ``kid``.
234  
235 +        If no match is found in the current JWK Set, the set is refreshed
236 +        from the endpoint and the lookup is retried once when the refresh
237 +        cooldown permits it.
238  
239          :param kid: The key ID to look up.
240          :type kid: str
241          :returns: The matching signing key.
__old hunk__
         if not signing_keys:
             raise PyJWKClientError("The JWKS endpoint did not contain any signing keys")
 
         return signing_keys
 
     def get_signing_key(self, kid: str) -> PyJWK:
         """Return the signing key matching the given ``kid``.
 
-        If no match is found in the current JWK Set, the set is
-        refreshed from the endpoint and the lookup is retried once.
 
         :param kid: The key ID to look up.
         :type kid: str
         :returns: The matching signing key.

@@ -209,22 +242,30 @@ class PyJWKClient:
__new hunk__
242          :rtype: PyJWK
243          :raises PyJWKClientError: If no matching key is found after
244              refreshing.
245          """
246 +        with self._client_lock:
247 +            signing_keys = self.get_signing_keys()
248              signing_key = self.match_kid(signing_keys, kid)
249  
250              if not signing_key:
251 +                cooling_down = (
252 +                    self.jwk_set_cache is not None
253 +                    and self._last_successful_fetch is not None
254 +                    and time.monotonic() - self._last_successful_fetch
255 +                    < self.cooldown_duration
256                  )
257 +                if not cooling_down:
258 +                    signing_keys = self.get_signing_keys(refresh=True)
259 +                    self._last_successful_fetch = time.monotonic()
260 +                    signing_key = self.match_kid(signing_keys, kid)
261  
262 +                if not signing_key:
263 +                    raise PyJWKClientError(
264 +                        f'Unable to find a signing key that matches: "{kid}"'
265 +                    )
266 +
267 +            return signing_key
268  
269      def get_signing_key_from_jwt(self, token: str | bytes) -> PyJWK:
270          """Return the signing key for a JWT by reading its ``kid`` header.
271  
__old hunk__
         :rtype: PyJWK
         :raises PyJWKClientError: If no matching key is found after
             refreshing.
         """
-        signing_keys = self.get_signing_keys()
-        signing_key = self.match_kid(signing_keys, kid)
-
-        if not signing_key:
-            # If no matching signing key from the jwk set, refresh the jwk set and try again.
-            signing_keys = self.get_signing_keys(refresh=True)
             signing_key = self.match_kid(signing_keys, kid)
 
             if not signing_key:
-                raise PyJWKClientError(
-                    f'Unable to find a signing key that matches: "{kid}"'
                 )
 
-        return signing_key
 
     def get_signing_key_from_jwt(self, token: str | bytes) -> PyJWK:
         """Return the signing key for a JWT by reading its ``kid`` header.
 
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (6) ===

--- R01 ---
file: jwt/algorithms.py
lines: 1139-1141
header: Missing Validation
content:
The check that the private key `d` matches the public key `x` has been removed for OKP private JWKs. A malformed or tampered JWK with an unrelated `x` and `d` is now accepted instead of raising `InvalidKeyError`. The loaded key then signs with a key pair that differs from the public key the JWK advertises.

--- R02 ---
file: jwt/jwks_client.py
lines: 257-260
header: Cooldown Bypass
content:
A forced refresh that raises (endpoint down, timeout, error response) does not update the timestamp, so no cooldown starts. Once the last successful fetch is older than `cooldown_duration`, each token with an unknown `kid` triggers another request. This defeats the minimum interval between forced refreshes, and with the new lock these slow requests also queue behind each other.

--- R03 ---
file: jwt/algorithms.py
lines: 1107-1109
header: Removed Validation
content:
The check that the public key derived from `d` matches `x` was deleted. A private OKP JWK with a mismatched `x` (corrupted, mixed up or tampered) previously raised `InvalidKeyError`, but is now accepted. The returned key then produces signatures that do not verify against the advertised public key.

--- R04 ---
file: jwt/jwks_client.py
lines: 246-260
header: Lock Contention
content:
`_client_lock` is held across the whole lookup, including the network fetches. While one thread is fetching (for example, a forced refresh for an unknown `kid` against a slow endpoint, up to `timeout`), all other `get_signing_key` calls on this client block, even those whose `kid` is already in a valid cached JWK Set. Consider serving cache hits without the lock and locking only around refreshes.

--- R05 ---
file: jwt/jwks_client.py
lines: 257-259
header: Unthrottled Refresh
content:
The cooldown starts only after a successful fetch. If the JWKS endpoint is failing or timing out and the last success is older than `cooldown_duration`, every token with an unknown `kid` triggers another forced fetch. These attempts run one after another under `_client_lock`, so attacker-supplied `kid` values can keep hammering the endpoint and stall legitimate lookups. Track the time of the last refresh attempt, including failed ones, for the cooldown.

--- R06 ---
file: jwt/jwks_client.py
lines: 246-260
header: Lock Contention
content:
`_client_lock` is held around the whole lookup, including network fetches that can take up to `timeout` (30s by default). While one thread refreshes for an unknown `kid`, other threads calling `get_signing_key` block even if their key is already cached (unless served by the `cache_keys` LRU). With `cache_jwk_set=False`, every lookup is serialized behind an HTTP request. Match against the cached set without the lock, and lock only when a fetch or refresh is needed.

=== END OF REMARKS ===
