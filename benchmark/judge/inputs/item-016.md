# Judge input item-016

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-016.json. Use only this file and the rubric.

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


## File: 'frontend/mixins/shared.js'

@@ -27,8 +27,10 @@ 
__new hunk__
27  import hungarian from '../translations/hungarian'
28  import swedish from '../translations/swedish'
29  import japanese from '../translations/japanese'
30  import slovenian from '../translations/slovenian'
31 +import hebrew from '../translations/hebrew'
32 +import romanian from '../translations/romanian'
33  
34  const funcs = {
35    methods: {
36  

@@ -59,12 +61,14 @@ const funcs = {
__new hunk__
61          'korean': korean,
62          'czech': czech,
63          'galician': galician,
64          'russian': russian,
65          'hungarian': hungarian,
66          'swedish': swedish,
67          'japanese': japanese,
68          'slovenian': slovenian,
69 +        'hebrew': hebrew,
70 +        'romanian': romanian,
71        }
72  
73        let language = store.state.config.language
74  


## File: 'frontend/translations/hebrew.js'

@@ -0,0 +1,80 @@
__new hunk__
1 +const data = {
2 +  'Selected': 'נבחרו: {0} מתוך {1}',
3 +  'Uploading files': 'העלאה {0}% מתוך {1}',
4 +  'File size error': '{0} הוא קובץ גדול מדי. אנא העלו עד לגודל של {1}',
5 +  'Upload failed': '{0} לא הועלה כמו שצריך. אנא נסו שנית',
6 +  'Per page': '{0} לעמוד',
7 +  'Folder': 'תיקייה',
8 +  'Login failed, please try again': 'הכניסה נכשלה, אנא בידקו שם משתמש וסיסמה',
9 +  'Already logged in': 'אתם כבר מחוברים לאתר.',
10 +  'Please enter username and password': 'לכניסה למערכת הקלידו שם משתמש וסיסמה.',
11 +  'Not Found': 'לא נמצא',
12 +  'Not Allowed': 'הפעולה לא מותרת',
13 +  'Please log in': 'אנא בצעו כניסה לאתר',
14 +  'Unknown error': 'שגיאה',
15 +  'Add files': 'הוספת קבצים',
16 +  'New': 'חדש',
17 +  'New name': 'שם חדש',
18 +  'Username': 'שם משתמש',
19 +  'Password': 'סיסמה',
20 +  'Login': 'כניסה למערכת',
21 +  'Logout': 'התנתקות',
22 +  'Profile': 'פרופיל',
23 +  'No pagination': 'ללא דפדוף בין עמודים',
24 +  'Time': 'זמן',
25 +  'Name': 'שם',
26 +  'Size': 'גודל',
27 +  'Home': 'ראשי',
28 +  'Copy': 'העתקה',
29 +  'Move': 'העברה',
30 +  'Rename': 'שינוי שם',
31 +  'Required': 'נא למלא חלק זה',
32 +  'Zip': 'כיווץ זיפ',
33 +  'Batch Download': 'הורדה מרובת קבצים',
34 +  'Unzip': 'פריסת קובץ זיפ',
35 +  'Delete': 'מחיקה',
36 +  'Download': 'הורדה',
37 +  'Copy link': 'העתקת קישור',
38 +  'Done': 'סיום',
39 +  'File': 'קובץ',
40 +  'Drop files to upload': 'גררו קבצים לכאן כדי להעלותם',
41 +  'Close': 'סגירה',
42 +  'Select Folder': 'בחירת תיקייה',
43 +  'Users': 'משתמשים',
44 +  'Files': 'קבצים',
45 +  'Role': 'הרשאות',
46 +  'Cancel': 'ביטול',
47 +  'Paused': 'מוקפא',
48 +  'Confirm': 'אישור',
49 +  'Create': 'יצירה',
50 +  'User': 'שם משתמש',
51 +  'Admin': 'ניהול',
52 +  'Save': 'שמירה',
53 +  'Read': 'קריאה',
54 +  'Write': 'כתיבה',
55 +  'Upload': 'העלאה',
56 +  'Permissions': 'הרשאות',
57 +  'Homedir': 'תיקייה ראשית',
58 +  'Leave blank for no change': 'השאירו ריק כדי להותיר ללא שינוי',
59 +  'Are you sure you want to do this?': 'האם אתם בטוחים שברצונכם לעשות פעולה זו?',
60 +  'Are you sure you want to allow access to everyone?': 'האם אתם בטוחים שתרצו לאפשר גישה לכולם?',
61 +  'Are you sure you want to stop all uploads?': 'האם אתם בטוחים שתרצו לעצור את כל ההעלאות?',
62 +  'Something went wrong': 'משהו השתבש',
63 +  'Invalid directory': 'תיקייה שגויה',
64 +  'This field is required': 'חובה למלא חלק זה',
65 +  'Username already taken': 'שם המשתמש הזה כבר קיים',
66 +  'User not found': 'המשתמש לא נמצא',
67 +  'Old password': 'הסיסמה הישנה',
68 +  'New password': 'הסיסמה החדשה',
69 +  'Wrong password': 'סיסמה שגויה',
70 +  'Updated': 'עודכן',
71 +  'Deleted': 'נמחק',
72 +  'Your file is ready': 'הקובץ שלכם מוכן!',
73 +  'View': 'צפייה',
74 +  'Search': 'חיפוש',
75 +  'Download permission': 'הורדה',
76 +  'Guest': 'אורח/ת',
77 +  'Show hidden': 'הצגת קבצים מוסתרים',
78 +}
79 +
80 +export default data


## File: 'backend/Services/Storage/Filesystem.php'

@@ -236,13 +236,12 @@ class Filesystem implements Service
__new hunk__
236      private function applyPathPrefix(string $path): string
237      {
238          if ($path == '..'
239              || strpos($path, '..'.$this->separator) !== false
240              || strpos($path, $this->separator.'..') !== false
241          ) {
242              $path = $this->separator;
243          }
244          return $this->joinPaths($this->getPathPrefix(), $path);
245      }
246  
247      private function stripPathPrefix(string $path): string
__old hunk__
     private function applyPathPrefix(string $path): string
     {
         if ($path == '..'
             || strpos($path, '..'.$this->separator) !== false
             || strpos($path, $this->separator.'..') !== false
         ) {
             $path = $this->separator;
         }
-
         return $this->joinPaths($this->getPathPrefix(), $path);
     }
 
     private function stripPathPrefix(string $path): string

@@ -262,15 +261,12 @@ class Filesystem implements Service
__new hunk__
261              return $this->separator;
262          }
263  
264          return $this->separator.trim($dir, $this->separator).$this->separator;
265      }
266  
267      private function joinPaths(string $path1, string $path2): string
268      {
269          if (! $path2 || ! trim($path2, $this->separator)) {
270              return $this->addSeparators($path1);
271          }
272  
__old hunk__
             return $this->separator;
         }
 
         return $this->separator.trim($dir, $this->separator).$this->separator;
     }
 
     private function joinPaths(string $path1, string $path2): string
     {
-        $path1 = $this->escapeDots($path1);
-        $path2 = $this->escapeDots($path2);
-
         if (! $path2 || ! trim($path2, $this->separator)) {
             return $this->addSeparators($path1);
         }
 

@@ -294,19 +290,9 @@ class Filesystem implements Service
__new hunk__
290          if (! $path || $path == $this->separator || ! trim($path, $this->separator)) {
291              return $this->separator;
292          }
293  
294          $tmp = explode($this->separator, trim($path, $this->separator));
295  
296          return  (string) array_pop($tmp);
297      }
298  }
__old hunk__
         if (! $path || $path == $this->separator || ! trim($path, $this->separator)) {
             return $this->separator;
         }
 
         $tmp = explode($this->separator, trim($path, $this->separator));
 
         return  (string) array_pop($tmp);
     }
-
-    private function escapeDots(string $path): string
-    {
-        $path = preg_replace('/\\\+\.{2,}/', '', $path);
-        $path = preg_replace('/\.{2,}\\\+/', '', $path);
-        $path = preg_replace('/\/+\.{2,}/', '', $path);
-        $path = preg_replace('/\.{2,}\/+/', '', $path);
-
-        return $path;
-    }
 }
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: backend/Services/Storage/Filesystem.php
lines: 267-269
header: Path Traversal
content:
Removing `escapeDots` drops the only visible filtering of backslash-based traversal. `applyPathPrefix` checks `..` only next to `$this->separator`, so input such as `..\other_user\file` now passes through. If the storage adapter or OS treats `\` as a separator, this can escape the user's path prefix. Any segment passed straight to `joinPaths`, without going through `applyPathPrefix`, also gets no `..` filtering at all, including forward-slash forms.

--- R02 ---
file: backend/Services/Storage/Filesystem.php
lines: 238-243
header: Path Traversal
content:
Removing `escapeDots` also removes the only visible handling of backslash traversal. The remaining check in `applyPathPrefix` only matches `..` next to `$this->separator`, so input such as `..\other_user` passes through. If the storage adapter treats `\` as a directory separator (as Flysystem's path normalization does), a user can leave their path prefix and access other users' files within the storage root.

=== END OF REMARKS ===
