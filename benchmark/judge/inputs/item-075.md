# Judge input item-075

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-075.json. Use only this file and the rubric.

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


## File: 'modcp.php'

@@ -64,19 +64,19 @@ 
__new hunk__
64  function validate_mode_condition($request_index, $mod_action = '')
65  {
66      if (!$mod_action) {
67          $mod_action = $request_index;
68      }
69      return (isset($_REQUEST[$request_index]) || (isset($_POST['mod_action']) && $_POST['mod_action'] === $mod_action));
70  }
71  
72  // Start session management
73  $user->session_start(['req_login' => true]);
74  
75  // Obtain initial vars
76 +$forum_id = $_REQUEST[POST_FORUM_URL] ?? 0;
77 +$topic_id = $_REQUEST[POST_TOPIC_URL] ?? 0;
78 +$post_id = $_REQUEST[POST_POST_URL] ?? 0;
79  
80  $start = isset($_REQUEST['start']) ? abs((int)$_REQUEST['start']) : 0;
81  $confirmed = isset($_POST['confirm']);
82  
__old hunk__
 function validate_mode_condition($request_index, $mod_action = '')
 {
     if (!$mod_action) {
         $mod_action = $request_index;
     }
     return (isset($_REQUEST[$request_index]) || (isset($_POST['mod_action']) && $_POST['mod_action'] === $mod_action));
 }
 
 // Start session management
 $user->session_start(['req_login' => true]);
 
 // Obtain initial vars
-$forum_id = isset($_REQUEST[POST_FORUM_URL]) ? (int)$_REQUEST[POST_FORUM_URL] : 0;
-$topic_id = isset($_REQUEST[POST_TOPIC_URL]) ? (int)$_REQUEST[POST_TOPIC_URL] : 0;
-$post_id = isset($_REQUEST[POST_POST_URL]) ? (int)$_REQUEST[POST_POST_URL] : 0;
 
 $start = isset($_REQUEST['start']) ? abs((int)$_REQUEST['start']) : 0;
 $confirmed = isset($_POST['confirm']);
 


## File: 'src/Database/Database.php'

@@ -116,13 +116,13 @@ class Database
__new hunk__
116              $this->num_queries = 0;
117              $this->sql_inittime = $this->sql_timetotal;
118  
119              $this->DBS['sql_inittime'] += $this->sql_inittime;
120          }
121      }
122  
123      /**
124 +     * Open a connection using Nette Database
125       */
126      public function connect(): void
127      {
128          $this->cur_query = $this->debugger->dbg_enabled ? "connect to: {$this->cfg['dbhost']}:{$this->cfg['dbport']}" : 'connect';
__old hunk__
             $this->num_queries = 0;
             $this->sql_inittime = $this->sql_timetotal;
 
             $this->DBS['sql_inittime'] += $this->sql_inittime;
         }
     }
 
     /**
-     * Open connection using Nette Database
      */
     public function connect(): void
     {
         $this->cur_query = $this->debugger->dbg_enabled ? "connect to: {$this->cfg['dbhost']}:{$this->cfg['dbport']}" : 'connect';

@@ -691,17 +691,15 @@ class Database
__new hunk__
691              if (!empty($this->locks)) {
692                  foreach ($this->locks as $name => $void) {
693                      $this->release_lock($name);
694                  }
695              }
696  
697              $this->exec_shutdown_queries();
698  
699 +            // Nette Database connection will be closed automatically by PHP
700 +            // Do NOT set $this->connection = null here - other shutdown functions may still need it
701          }
702      }
703  
704      /**
705       * Add shutdown query
__old hunk__
             if (!empty($this->locks)) {
                 foreach ($this->locks as $name => $void) {
                     $this->release_lock($name);
                 }
             }
 
             $this->exec_shutdown_queries();
 
-            // Nette Database connection will be closed automatically
-            $this->connection = null;
         }
-
-        $this->selected_db = null;
     }
 
     /**
      * Add shutdown query
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: modcp.php
lines: 76-78
header: SQL Injection
content:
The `(int)` casts on `$forum_id`, `$topic_id` and `$post_id` were removed, so these now hold raw `$_REQUEST` strings or arrays. A crafted value such as `1 OR 1=1` reaches any later query, permission check or output that relies on these being integers. An array parameter can also cause type errors.

--- R02 ---
file: modcp.php
lines: 76-78
header: SQL Injection
content:
The `(int)` casts on `$forum_id`, `$topic_id` and `$post_id` were removed, so they now hold raw `$_REQUEST` strings or arrays. A logged-in user can send a value such as `1 OR 1=1` or `t[]=1`. Wherever these IDs are concatenated into SQL or output, this allows injection; array input can also cause conversion warnings or type errors. `??` only handles a missing value and does no sanitizing.

=== END OF REMARKS ===
