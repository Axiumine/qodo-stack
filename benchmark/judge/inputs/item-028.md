# Judge input item-028

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-028.json. Use only this file and the rubric.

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


## File: 'authlib/jose/rfc7518/oct_key.py'

@@ -60,16 +60,12 @@ class OctKey(Key):
__new hunk__
60          return tokens
61  
62      @classmethod
63      def validate_raw_key(cls, key):
64          return isinstance(key, bytes)
65  
66      @staticmethod
67      def _check_key(raw_key):
68          # PEM parsers accept leading text, including comments and whitespace.
69          if any(marker in raw_key for marker in POSSIBLE_UNSAFE_KEYS):
70              raise ValueError("This key may not be safe to import")
71  
__old hunk__
         return tokens
 
     @classmethod
     def validate_raw_key(cls, key):
         return isinstance(key, bytes)
 
     @staticmethod
     def _check_key(raw_key):
-        # Per RFC 7518 §3.2, an HMAC key must be at least as long as the hash output.
-        if not raw_key:
-            raise ValueError("oct key material must not be empty")
-
         # PEM parsers accept leading text, including comments and whitespace.
         if any(marker in raw_key for marker in POSSIBLE_UNSAFE_KEYS):
             raise ValueError("This key may not be safe to import")
 


## File: 'authlib/oauth2/rfc9101/authorization_server.py'

@@ -21,19 +21,19 @@ 
__new hunk__
21  class JWTAuthenticationRequest:
22      """Authorization server extension implementing the support
23      for JWT secured authentication request, as defined in :rfc:`RFC9101 <9101>`.
24  
25      :param support_request: Whether to enable support for the ``request`` parameter.
26      :param support_request_uri: Whether to enable support for the ``request_uri`` parameter.
27  
28      This extension is intended to be inherited and registered into the authorization server::
29  
30          class JWTAuthenticationRequest(rfc9101.JWTAuthenticationRequest):
31              def resolve_client_public_key(self, client: ClientMixin):
32                  return get_jwks_for_client(client)
33  
34 +            def validate_request_uri(self, request_uri: str, client: ClientMixin):
35 +                return is_approved_request_uri(request_uri, client)
36  
37              def get_request_object(self, request_uri: str):
38                  # Apply the retrieval safeguards documented in get_request_object.
39                  return fetch_approved_request_object(request_uri)
__old hunk__
 class JWTAuthenticationRequest:
     """Authorization server extension implementing the support
     for JWT secured authentication request, as defined in :rfc:`RFC9101 <9101>`.
 
     :param support_request: Whether to enable support for the ``request`` parameter.
     :param support_request_uri: Whether to enable support for the ``request_uri`` parameter.
 
     This extension is intended to be inherited and registered into the authorization server::
 
         class JWTAuthenticationRequest(rfc9101.JWTAuthenticationRequest):
             def resolve_client_public_key(self, client: ClientMixin):
                 return get_jwks_for_client(client)
 
-            def get_client_request_uris(self, client: ClientMixin):
-                return client.request_uris
 
             def get_request_object(self, request_uri: str):
                 # Apply the retrieval safeguards documented in get_request_object.
                 return fetch_approved_request_object(request_uri)

@@ -40,11 +40,10 @@ class JWTAuthenticationRequest:
__new hunk__
40  
41              def get_server_metadata(self):
42                  return {
43                      "issuer": ...,
44                      "authorization_endpoint": ...,
45                      "require_signed_request_object": ...,
46                  }
47  
48              def get_client_require_signed_request_object(self, client: ClientMixin):
49                  return client.require_signed_request_object
__old hunk__
 
             def get_server_metadata(self):
                 return {
                     "issuer": ...,
                     "authorization_endpoint": ...,
                     "require_signed_request_object": ...,
-                    "require_request_uri_registration": True,
                 }
 
             def get_client_require_signed_request_object(self, client: ClientMixin):
                 return client.require_signed_request_object

@@ -157,19 +156,13 @@ class JWTAuthenticationRequest:
__new hunk__
156  
157          return False
158  
159      def _get_raw_request_object(
160          self, request: OAuth2Request, client: ClientMixin
161      ) -> str:
162          if "request_uri" in request.payload.data:
163              request_uri = request.payload.data["request_uri"]
164 +            if not request_uri or not self.validate_request_uri(request_uri, client):
165                  raise InvalidRequestUriError(state=request.payload.state)
166              raw_request_object = self.get_request_object(request_uri)
167              if not raw_request_object:
168                  raise InvalidRequestUriError(state=request.payload.state)
__old hunk__
 
         return False
 
     def _get_raw_request_object(
         self, request: OAuth2Request, client: ClientMixin
     ) -> str:
         if "request_uri" in request.payload.data:
             request_uri = request.payload.data["request_uri"]
-            metadata = self.get_server_metadata()
-            if not request_uri or (
-                metadata.get("require_request_uri_registration", False)
-                and request_uri not in self.get_client_request_uris(client)
-            ):
-                raise InvalidRequestUriError(state=request.payload.state)
-            if not self.validate_request_uri(request_uri, client):
                 raise InvalidRequestUriError(state=request.payload.state)
             raw_request_object = self.get_request_object(request_uri)
             if not raw_request_object:
                 raise InvalidRequestUriError(state=request.payload.state)

@@ -225,39 +218,26 @@ class JWTAuthenticationRequest:
__new hunk__
218          if "request" in request_object.claims or "request_uri" in request_object.claims:
219              raise InvalidRequestError(
220                  "The 'request' and 'request_uri' parameters must not be included in the request object.",
221                  state=request.payload.state,
222              )
223  
224          return request_object
225  
226      def validate_request_uri(self, request_uri: str, client: ClientMixin) -> bool:
227          """Return whether ``request_uri`` may be retrieved for this client.
228  
229 +        Called before :meth:`get_request_object`. The default rejects every URI;
230 +        applications supporting ``request_uri`` must implement a secure policy.
231 +        For network retrieval, prevent SSRF, including private destinations and
232 +        DNS rebinding. For references to locally stored request objects, validate
233 +        that the object belongs to the requesting client.
234  
235 +        OIDC URI registration is handled by
236 +        :class:`authlib.oidc.core.JWTAuthenticationRequest` independently of this
237 +        application policy.
238          """
239 +        return False
240  
241      def get_request_object(self, request_uri: str):
242          """Retrieve the request object at an approved ``request_uri``.
243  
__old hunk__
         if "request" in request_object.claims or "request_uri" in request_object.claims:
             raise InvalidRequestError(
                 "The 'request' and 'request_uri' parameters must not be included in the request object.",
                 state=request.payload.state,
             )
 
         return request_object
 
-    def get_client_request_uris(self, client: ClientMixin) -> list[str]:
-        """Return the approved ``request_uris`` registered for this client.
-
-        Validate destinations when registering URIs; client-supplied metadata
-        alone does not establish that a destination is safe to retrieve.
-        If not implemented, no URI is approved by default::
-
-            def get_client_request_uris(self, client):
-                return client.request_uris
-        """
-        return []
-
     def validate_request_uri(self, request_uri: str, client: ClientMixin) -> bool:
         """Return whether ``request_uri`` may be retrieved for this client.
 
-        Called before :meth:`get_request_object`. By default, only an exact
-        match with a URI returned by :meth:`get_client_request_uris` is allowed.
-        Override this method to support other trusted references, such as URNs
-        identifying request objects stored by the authorization server. Such
-        references must belong to the requesting client.
 
-        When server metadata ``require_request_uri_registration`` is true,
-        registration is also checked independently of this method.
-        Any custom policy that permits network retrieval must prevent SSRF,
-        including requests to private destinations and DNS rebinding.
         """
-        return request_uri in self.get_client_request_uris(client)
 
     def get_request_object(self, request_uri: str):
         """Retrieve the request object at an approved ``request_uri``.
 

@@ -331,13 +311,12 @@ class JWTAuthenticationRequest:
__new hunk__
311  
312              class JWTAuthenticationRequest(rfc9101.JWTAuthenticationRequest):
313                  def get_server_metadata(self):
314                      return {
315                          "issuer": ...,
316                          "authorization_endpoint": ...,
317                          "require_signed_request_object": ...,
318                          "request_object_signing_alg_values_supported": ["RS256", ...],
319                      }
320  
321          """
322          return {}  # pragma: no cover
__old hunk__
 
             class JWTAuthenticationRequest(rfc9101.JWTAuthenticationRequest):
                 def get_server_metadata(self):
                     return {
                         "issuer": ...,
                         "authorization_endpoint": ...,
                         "require_signed_request_object": ...,
                         "request_object_signing_alg_values_supported": ["RS256", ...],
-                        "require_request_uri_registration": True,
                     }
 
         """
         return {}  # pragma: no cover


## File: 'authlib/oidc/core/__init__.py'

@@ -4,9 +4,10 @@ 
__new hunk__
4  OpenID Connect Core 1.0 Implementation.
5  
6  http://openid.net/specs/openid-connect-core-1_0.html
7  """
8  
9 +from .authorization_request import OpenIDJWTAuthenticationRequest
10  from .claims import CodeIDToken
11  from .claims import HybridIDToken
12  from .claims import IDToken
13  from .claims import ImplicitIDToken

@@ -19,8 +20,9 @@ 
__new hunk__
20  from .models import AuthorizationCodeMixin
21  from .userinfo import UserInfoEndpoint
22  
23  __all__ = [
24 +    "OpenIDJWTAuthenticationRequest",
25      "AuthorizationCodeMixin",
26      "IDToken",
27      "CodeIDToken",
28      "ImplicitIDToken",


## File: 'authlib/oidc/core/authorization_request.py'

@@ -0,0 +1,39 @@
__new hunk__
1 +from authlib.oauth2.rfc6749 import ClientMixin
2 +from authlib.oauth2.rfc6749.requests import OAuth2Request
3 +from authlib.oauth2.rfc9101 import JWTAuthenticationRequest
4 +from authlib.oauth2.rfc9101.errors import InvalidRequestUriError
5 +
6 +
7 +class OpenIDJWTAuthenticationRequest(JWTAuthenticationRequest):
8 +    """JAR extension with OpenID Connect request URI registration checks.
9 +
10 +    When provider metadata ``require_request_uri_registration`` is true,
11 +    references must match :meth:`get_client_request_uris` before the application's
12 +    :meth:`validate_request_uri` policy is called. Registration alone does not
13 +    permit retrieval; a secure validation policy must also accept the URI.
14 +    """
15 +
16 +    def _get_raw_request_object(
17 +        self, request: OAuth2Request, client: ClientMixin
18 +    ) -> str:
19 +        if "request_uri" in request.payload.data:
20 +            metadata = self.get_server_metadata()
21 +            if metadata.get("require_request_uri_registration", False):
22 +                request_uri = request.payload.data["request_uri"]
23 +                if request_uri not in self.get_client_request_uris(client):
24 +                    raise InvalidRequestUriError(state=request.payload.state)
25 +        return super()._get_raw_request_object(request, client)
26 +
27 +    def get_client_request_uris(self, client: ClientMixin) -> list[str]:
28 +        """Return URIs registered for this client using OIDC ``request_uris``.
29 +
30 +        Implement this hook when URI registration is required. The default is
31 +        an empty list, so no URI satisfies a registration requirement::
32 +
33 +            def get_client_request_uris(self, client):
34 +                return client.request_uris
35 +
36 +        Validate destinations during registration and retrieval; client-supplied
37 +        metadata alone does not establish that a destination is safe.
38 +        """
39 +        return []
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: authlib/jose/rfc7518/oct_key.py
lines: 66-70
header: Empty HMAC Key
content:
The empty-key check was removed from `_check_key`. Empty bytes match none of the unsafe markers, so an empty secret (for example, from an unset environment variable or config value defaulting to `""`) is now accepted as an HMAC key. Anyone can then forge tokens by signing them with the empty key.

--- R02 ---
file: authlib/oauth2/rfc9101/authorization_server.py
lines: 235-237
header: Wrong Reference
content:
The docstring points to `authlib.oidc.core.JWTAuthenticationRequest` for registration checks, but the class this PR adds and exports is `OpenIDJWTAuthenticationRequest`. Anyone following this guidance to keep registration enforcement would get an import error.

--- R03 ---
file: authlib/oauth2/rfc9101/authorization_server.py
lines: 241-242
header: Registration Bypass
content:
The base class no longer enforces `require_request_uri_registration`; only the new `OpenIDJWTAuthenticationRequest` does. An existing subclass of the RFC 9101 class that sets this flag and has a permissive custom `validate_request_uri` will silently start accepting unregistered URIs after upgrading. If the move is intentional, it needs an explicit migration notice, or the base class should fail closed when the flag is set.

--- R04 ---
file: authlib/oauth2/rfc9101/authorization_server.py
lines: 235-237
header: Wrong Reference
content:
The docstring sends users to `authlib.oidc.core.JWTAuthenticationRequest`, but the class this PR exports is `OpenIDJWTAuthenticationRequest`. This matters because the base class no longer enforces `require_request_uri_registration`. An existing server with that flag set and a permissive `validate_request_uri` override silently loses the registration check unless it switches to the correct class.

--- R05 ---
file: authlib/jose/rfc7518/oct_key.py
lines: 68-70
header: Empty HMAC Key
content:
The removed emptiness check lets `_check_key` accept empty key material, since no unsafe marker can match it. If a secret is accidentally blank (e.g. an unset environment variable or an empty `client_secret`), it is now imported as a valid HMAC key instead of failing, and anyone can forge tokens that verify against it.

=== END OF REMARKS ===
