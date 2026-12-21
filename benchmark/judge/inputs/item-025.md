# Judge input item-025

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-025.json. Use only this file and the rubric.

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


## File: 'src/Adminer/index.php'

@@ -1,6 +1,8 @@ 
__new hunk__
1  <?php
2  
3 +use Shopware\Core\DevOps\Environment\EnvironmentHelper;
4 +
5  function adminer_object()
6  {
7      include_once  __DIR__ . '/plugin.php';
8  

@@ -7,15 +9,27 @@ function adminer_object()
__new hunk__
9      foreach (glob(__DIR__ . '/plugins/*.php') as $filename) {
10          include_once $filename;
11      }
12  
13      return new AdminerPlugin([
14          new AdminerFrames(true),
15          new AdminerTablesFilter(),
16          new AdminerLoginPasswordLess(),
17 +        new AdminerLoginSsl(adminer_ssl_configuration()),
18      ]);
19  }
20  
21 +function adminer_ssl_configuration()
22 +{
23 +    $ssl = [
24 +        'ca' => EnvironmentHelper::getVariable('DATABASE_SSL_CA'),
25 +        'cert' => EnvironmentHelper::getVariable('DATABASE_SSL_CERT'),
26 +        'key' => EnvironmentHelper::getVariable('DATABASE_SSL_KEY'),
27 +    ];
28 +
29 +    return 0 < count(array_filter($ssl)) ? $ssl : null;
30 +}
31 +
32  error_reporting(0);
33  @ini_set('display_errors', 0);
34  
35  include __DIR__ . '/Adminer.php';


## File: 'src/Adminer/plugins/AdminerLoginSsl.php'

@@ -0,0 +1,24 @@
__new hunk__
1 +<?php
2 +
3 +/** Connect to MySQL using SSL
4 +* @link https://www.adminer.org/plugins/#use
5 +* @author Jakub Vrana, https://www.vrana.cz/
6 +* @license https://www.apache.org/licenses/LICENSE-2.0 Apache License, Version 2.0
7 +* @license https://www.gnu.org/licenses/gpl-2.0.html GNU General Public License, version 2 (one or other)
8 +*/
9 +class AdminerLoginSsl {
10 +	/** @access protected */
11 +	var $ssl;
12 +
13 +	/**
14 +	* @param array array("key" => filename, "cert" => filename, "ca" => filename)
15 +	*/
16 +	function __construct($ssl) {
17 +		$this->ssl = $ssl;
18 +	}
19 +
20 +	function connectSsl() {
21 +		return $this->ssl;
22 +	}
23 +
24 +}


## File: 'src/Controller/AdminerController.php'

@@ -20,13 +20,12 @@ class AdminerController extends AbstractController
__new hunk__
20          $credentials = $this->getDatabaseCredentials();
21  
22          session_cache_limiter('');
23          session_name('adminer_sid');
24          session_start();
25  
26          header_remove('Set-Cookie');
27          $_SESSION["token"] = rand(1, 1e6);
28  
29          $_SESSION["dbs"]['server'][$credentials['host']][$credentials['user']] = [
30              $credentials['path']
31          ];
__old hunk__
         $credentials = $this->getDatabaseCredentials();
 
         session_cache_limiter('');
         session_name('adminer_sid');
         session_start();
 
         header_remove('Set-Cookie');
         $_SESSION["token"] = rand(1, 1e6);
-        $_SESSION['frosh_adminer_authenticated'] = true;
 
         $_SESSION["dbs"]['server'][$credentials['host']][$credentials['user']] = [
             $credentials['path']
         ];

@@ -47,21 +46,13 @@ class AdminerController extends AbstractController
__new hunk__
46          $response->headers->set('Set-Cookie', 'adminer_key=; Expires=-1; path=/; HttpOnly; SameSite=lax', false);
47  
48          return $response;
49      }
50  
51      #[Route(path: '/%shopware_administration.path_name%/adminer', name: 'administration.frosh_adminer', defaults: ['auth_required' => false, '_routeScope' => ['administration']], methods: ['GET', 'POST'])]
52      public function index(): Response
53      {
54 +        chdir(__DIR__ . '/../Adminer');;
55          unset($_POST['auth']);
56          require __DIR__ . '/../Adminer/Adminer.php';
57          return new Response('');
58      }
__old hunk__
         $response->headers->set('Set-Cookie', 'adminer_key=; Expires=-1; path=/; HttpOnly; SameSite=lax', false);
 
         return $response;
     }
 
     #[Route(path: '/%shopware_administration.path_name%/adminer', name: 'administration.frosh_adminer', defaults: ['auth_required' => false, '_routeScope' => ['administration']], methods: ['GET', 'POST'])]
     public function index(): Response
     {
-        session_cache_limiter('');
-        session_name('adminer_sid');
-        session_start();
-
-        if (empty($_SESSION['frosh_adminer_authenticated'])) {
-            return new Response('Forbidden', Response::HTTP_FORBIDDEN);
-        }
-
-        chdir(__DIR__ . '/../Adminer');
         unset($_POST['auth']);
         require __DIR__ . '/../Adminer/Adminer.php';
         return new Response('');
     }
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: src/Controller/AdminerController.php
lines: 52-58
header: Authentication Bypass
content:
`index()` no longer checks `$_SESSION['frosh_adminer_authenticated']`, and the login method no longer sets it. The route has `auth_required` set to `false`, so anyone who knows the administration path can request `/adminer` and run Adminer without logging in to the administration. With `AdminerLoginPasswordLess` enabled, such a visitor may be able to open database connections, for example to a server that accepts an empty password. Restore both the session flag in the login method and the check in `index()` (including `session_name('adminer_sid')` and `session_start()` before it), returning 403 when the flag is missing.

--- R02 ---
file: src/Controller/AdminerController.php
lines: 54
header: Authentication Bypass
content:
The `frosh_adminer_authenticated` session check was removed from `index()`, whose route is declared with `auth_required => false`. Any anonymous GET or POST request now executes the bundled Adminer, a database administration tool, instead of receiving 403. `unset($_POST['auth'])` only strips Adminer's login form data and does not authenticate the caller. Restore this check, and also restore `$_SESSION['frosh_adminer_authenticated'] = true;` in the login action that was edited in this PR; without that assignment the restored check would reject legitimate users.

=== END OF REMARKS ===
