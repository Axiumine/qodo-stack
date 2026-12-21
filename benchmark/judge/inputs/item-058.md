# Judge input item-058

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-058.json. Use only this file and the rubric.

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


## File: 'src/Symfony/Component/Routing/Generator/UrlGenerator.php'

@@ -216,17 +216,22 @@ class UrlGenerator implements UrlGeneratorInterface, ConfigurableRequirementsInt
__new hunk__
216          }
217  
218          // the contexts base URL is already encoded (see Symfony\Component\HttpFoundation\Request)
219          $url = strtr(rawurlencode($url), $this->decodedChars);
220  
221          // the path segments "." and ".." are interpreted as relative reference when resolving a URI; see http://tools.ietf.org/html/rfc3986#section-3.3
222          // so we need to encode them as they are not used for this purpose here
223          // otherwise we would generate a URI that, when followed by a user agent (e.g. browser), does not match this route
224 +        if (str_contains($url, '/.')) {
225 +            $segments = explode('/', $url);
226 +            foreach ($segments as $i => $segment) {
227 +                if ('.' === $segment) {
228 +                    $segments[$i] = '%2E';
229 +                } elseif ('..' === $segment) {
230 +                    $segments[$i] = '%2E%2E';
231 +                }
232 +            }
233 +            $url = implode('/', $segments);
234          }
235  
236          $schemeAuthority = '';
237          $host = $this->context->getHost();
__old hunk__
         }
 
         // the contexts base URL is already encoded (see Symfony\Component\HttpFoundation\Request)
         $url = strtr(rawurlencode($url), $this->decodedChars);
 
         // the path segments "." and ".." are interpreted as relative reference when resolving a URI; see http://tools.ietf.org/html/rfc3986#section-3.3
         // so we need to encode them as they are not used for this purpose here
         // otherwise we would generate a URI that, when followed by a user agent (e.g. browser), does not match this route
-        $url = strtr($url, ['/../' => '/%2E%2E/', '/./' => '/%2E/']);
-        if (str_ends_with($url, '/..')) {
-            $url = substr($url, 0, -2).'%2E%2E';
-        } elseif (str_ends_with($url, '/.')) {
-            $url = substr($url, 0, -1).'%2E';
         }
 
         $schemeAuthority = '';
         $host = $this->context->getHost();


## File: 'src/Symfony/Component/Security/Http/Authentication/DefaultAuthenticationFailureHandler.php'

@@ -66,16 +66,23 @@ class DefaultAuthenticationFailureHandler implements AuthenticationFailureHandle
__new hunk__
66      }
67  
68      /**
69       * {@inheritdoc}
70       */
71      public function onAuthenticationFailure(Request $request, AuthenticationException $exception)
72      {
73          $options = $this->options;
74 +        $failureUrl = ParameterBagUtils::getRequestParameterValue($request, $options['failure_path_parameter']);
75  
76 +        if (\is_string($failureUrl) && (str_starts_with($failureUrl, '/') || str_starts_with($failureUrl, 'http'))) {
77 +            $options['failure_path'] = $failureUrl;
78 +        } elseif ($this->logger && $failureUrl) {
79 +            $this->logger->debug(sprintf('Ignoring query parameter "%s": not a valid URL.', $options['failure_path_parameter']));
80 +        }
81  
82 +        $options['failure_path'] ?? $options['failure_path'] = $options['login_path'];
83 +
84 +        if ($options['failure_forward']) {
85              if (null !== $this->logger) {
86                  $this->logger->debug('Authentication failure, forward triggered.', ['failure_path' => $options['failure_path']]);
87              }
88  
__old hunk__
     }
 
     /**
      * {@inheritdoc}
      */
     public function onAuthenticationFailure(Request $request, AuthenticationException $exception)
     {
         $options = $this->options;
 
-        if ($options['failure_forward']) {
-            $options['failure_path'] ?? $options['failure_path'] = $options['login_path'];
 
             if (null !== $this->logger) {
                 $this->logger->debug('Authentication failure, forward triggered.', ['failure_path' => $options['failure_path']]);
             }
 

@@ -82,20 +89,10 @@ class DefaultAuthenticationFailureHandler implements AuthenticationFailureHandle
__new hunk__
89              $subRequest = $this->httpUtils->createRequest($request, $options['failure_path']);
90              $subRequest->attributes->set(Security::AUTHENTICATION_ERROR, $exception);
91  
92              return $this->httpKernel->handle($subRequest, HttpKernelInterface::SUB_REQUEST);
93          }
94  
95          if (null !== $this->logger) {
96              $this->logger->debug('Authentication failure, redirect triggered.', ['failure_path' => $options['failure_path']]);
97          }
98  
__old hunk__
             $subRequest = $this->httpUtils->createRequest($request, $options['failure_path']);
             $subRequest->attributes->set(Security::AUTHENTICATION_ERROR, $exception);
 
             return $this->httpKernel->handle($subRequest, HttpKernelInterface::SUB_REQUEST);
         }
 
-        $failureUrl = ParameterBagUtils::getRequestParameterValue($request, $options['failure_path_parameter']);
-
-        if (\is_string($failureUrl) && (str_starts_with($failureUrl, '/') || str_starts_with($failureUrl, 'http'))) {
-            $options['failure_path'] = $failureUrl;
-        } elseif ($this->logger && $failureUrl) {
-            $this->logger->debug(sprintf('Ignoring query parameter "%s": not a valid URL.', $options['failure_path_parameter']));
-        }
-
-        $options['failure_path'] ?? $options['failure_path'] = $options['login_path'];
-
         if (null !== $this->logger) {
             $this->logger->debug('Authentication failure, redirect triggered.', ['failure_path' => $options['failure_path']]);
         }
 
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: src/Symfony/Component/Security/Http/Authentication/DefaultAuthenticationFailureHandler.php
lines: 74
header: Security Vulnerability
content:
Moving the parameter handling above the `failure_forward` branch means the client-supplied `failure_path_parameter` value now also picks the target of the internal sub-request. Previously only the configured `failure_path` or `login_path` could be forwarded to. With `failure_forward` enabled, a failed login carrying e.g. `_failure_path=/some/internal/page` makes the application dispatch that path internally, with the original cookies and server data. This can expose routes or bypass path-based protections that a direct request would hit. A value starting with `http` also controls the host of the sub-request.

--- R02 ---
file: src/Symfony/Component/Security/Http/Authentication/DefaultAuthenticationFailureHandler.php
lines: 74
header: Security Bypass
content:
The request-supplied failure path is now resolved before the `failure_forward` branch, so it also controls the forward target. With `failure_forward` enabled, an unauthenticated user can submit a failing login with `failure_path_parameter` set to a protected path. That path is then executed as a sub-request, where firewall access control is typically not enforced. Previously the request parameter only affected redirects.

=== END OF REMARKS ===
