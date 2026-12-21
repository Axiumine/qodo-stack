# Judge input item-006

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-006.json. Use only this file and the rubric.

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


## File: 'lib/Navigation/Page.php'

@@ -132,12 +132,14 @@ abstract class Page extends Container
__new hunk__
132      protected array $_properties = [];
133  
134      /**
135       * Custom HTML attributes
136       */
137      protected array $_customHtmlAttribs = [];
138  
139      /**
140 +     * @deprecated will be removed in Pimcore 12.
141 +     *
142       * The type of page to use when it wasn't set
143       *
144       */
145      protected static string $_defaultPageType;

@@ -162,14 +164,14 @@ abstract class Page extends Container
__new hunk__
164       * @return Url|Page        a page instance
165       *
166       * @throws \Exception
167       */
168      public static function factory(array $options): Url|Page
169      {
170          if (isset($options['type'])) {
171              $type = $options['type'];
172 +        } elseif (self::$_defaultPageType != null) {
173 +            $type = self::$_defaultPageType;
174          }
175  
176          if (isset($type)) {
177              if (is_string($type) && !empty($type)) {
__old hunk__
      * @return Url|Page        a page instance
      *
      * @throws \Exception
      */
     public static function factory(array $options): Url|Page
     {
         if (isset($options['type'])) {
             $type = $options['type'];
-        } elseif (self::getDefaultPageType() != null) {
-            $type = self::getDefaultPageType();
         }
 
         if (isset($type)) {
             if (is_string($type) && !empty($type)) {

@@ -1086,30 +1088,12 @@ abstract class Page extends Container
__new hunk__
1088       *
1089       * @internal
1090       */
1091      protected static function _normalizePropertyName(string $property): string
1092      {
1093          return str_replace(' ', '', ucwords(str_replace('_', ' ', $property)));
1094      }
1095  
1096      /**
1097       * Returns href for this page
1098       *
1099       * @return string  the page's href
__old hunk__
      *
      * @internal
      */
     protected static function _normalizePropertyName(string $property): string
     {
         return str_replace(' ', '', ucwords(str_replace('_', ' ', $property)));
     }
 
-    /**
-     * @throws \Exception
-     *
-     * @internal
-     */
-    public static function setDefaultPageType(string $type): void
-    {
-        self::$_defaultPageType = $type;
-    }
-
-    /**
-     * @internal
-     */
-    public static function getDefaultPageType(): string
-    {
-        return self::$_defaultPageType;
-    }
-
     /**
      * Returns href for this page
      *
      * @return string  the page's href


## File: 'models/DataObject/ClassDefinition/Data/Multiselect.php'

@@ -297,14 +297,14 @@ class Multiselect extends Data implements
__new hunk__
297                  $values = array_map(function ($val) use ($db) {
298                      return $db->quote('%' .Helper::escapeLike($val). '%');
299                  }, $value);
300  
301                  return $key . ' LIKE ' . implode(' OR ' . $key . ' LIKE ', $values);
302              }
303  
304              $value = $operator === '='
305 +                ? "'%,".$value.",%'"
306 +                : "'%,%".$value."%,%'";
307  
308              return $key.' LIKE '.$value.' ';
309          }
310  
__old hunk__
                 $values = array_map(function ($val) use ($db) {
                     return $db->quote('%' .Helper::escapeLike($val). '%');
                 }, $value);
 
                 return $key . ' LIKE ' . implode(' OR ' . $key . ' LIKE ', $values);
             }
 
             $value = $operator === '='
-                ? $db->quote("%,". $value . ",%")
-                : $db->quote("%,%" .Helper::escapeLike($value). "%,%");
 
             return $key.' LIKE '.$value.' ';
         }
 
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: lib/Navigation/Page.php
lines: 172-173
header: Uninitialized Property
content:
`$_defaultPageType` is a typed static property with no default, so reading it before assignment throws an `Error`, and `!= null` does not guard against that. With `setDefaultPageType()` removed, unless a subclass assigns it, any `factory()` call without a `type` option will crash here instead of continuing to the rest of the type resolution. `isset()` is safe on uninitialized typed properties.

--- R02 ---
file: models/DataObject/ClassDefinition/Data/Multiselect.php
lines: 304-306
header: SQL Injection
content:
`$value` is now concatenated into the SQL string between literal single quotes, without `$db->quote()`. A filter value containing `'` (e.g. `O'Brien`) breaks the query, and a crafted value can inject arbitrary SQL. The non-`=` branch also drops `Helper::escapeLike()`, so `%` and `_` in the input now act as wildcards.

--- R03 ---
file: lib/Navigation/Page.php
lines: 172-173
header: Uninitialized Property
content:
`$_defaultPageType` is a typed static `string` with no default, and this PR removes `setDefaultPageType()`. Unless something else assigns it, calling `factory()` without a `type` option reads an uninitialized property and throws an `Error`. `isset()` handles the unset state safely.

--- R04 ---
file: lib/Navigation/Page.php
lines: 139-145
header: BC Break
content:
The public static methods `setDefaultPageType()` and `getDefaultPageType()` are removed outright, while only the property is marked deprecated for Pimcore 12. Any code still calling them will fail with an undefined method error, and there is no longer a public way to configure the default type. They were marked `@internal`, so this affects only code that relied on them anyway.

--- R05 ---
file: models/DataObject/ClassDefinition/Data/Multiselect.php
lines: 304-306
header: SQL Injection
content:
`$value` is now concatenated into a quoted SQL literal without `$db->quote()`. A filter value containing `'` breaks the query or injects arbitrary SQL, for both `=` and the other operator path. The non-`=` path also lost `Helper::escapeLike()`, so `%` and `_` in the input now act as wildcards.

=== END OF REMARKS ===
