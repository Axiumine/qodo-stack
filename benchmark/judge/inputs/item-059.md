# Judge input item-059

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-059.json. Use only this file and the rubric.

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


## File: 'src/PhpSpreadsheet/Worksheet/Drawing.php'

@@ -106,15 +106,15 @@ class Drawing extends BaseDrawing
__new hunk__
106          if (filter_var($path, FILTER_VALIDATE_URL)) {
107              if (!preg_match('/^(http|https|file|ftp|s3):/', $path)) {
108                  throw new PhpSpreadsheetException('Invalid protocol for linked drawing');
109              }
110              // Implicit that it is a URL, rather store info than running check above on value in other places.
111              $this->isUrl = true;
112              $ctx = null;
113              // https://github.com/php/php-src/issues/16023
114 +            // https://github.com/php/php-src/issues/17121
115 +            if (str_starts_with($path, 'https:') || str_starts_with($path, 'http:')) {
116 +                $ctxArray = [
117                      'http' => [
118                          'user_agent' => 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
119                          'header' => [
120                              'Connection: keep-alive',
__old hunk__
         if (filter_var($path, FILTER_VALIDATE_URL)) {
             if (!preg_match('/^(http|https|file|ftp|s3):/', $path)) {
                 throw new PhpSpreadsheetException('Invalid protocol for linked drawing');
             }
             // Implicit that it is a URL, rather store info than running check above on value in other places.
             $this->isUrl = true;
             $ctx = null;
             // https://github.com/php/php-src/issues/16023
-            if (str_starts_with($path, 'https:')) {
-                $ctx = stream_context_create([
-                    'ssl' => ['crypto_method' => STREAM_CRYPTO_METHOD_TLSv1_3_CLIENT],
                     'http' => [
                         'user_agent' => 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
                         'header' => [
                             'Connection: keep-alive',

@@ -121,9 +121,13 @@ class Drawing extends BaseDrawing
__new hunk__
121                              // accept header used by chrome without image/webp
122                              'Accept: text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
123                          ],
124                      ],
125 +                ];
126 +                if (str_starts_with($path, 'https:')) {
127 +                    $ctxArray['ssl'] = ['crypto_method' => STREAM_CRYPTO_METHOD_TLSv1_3_CLIENT];
128 +                }
129 +                $ctx = stream_context_create($ctxArray);
130              }
131              $imageContents = @file_get_contents($path, false, $ctx);
132              if ($imageContents !== false) {
133                  $filePath = tempnam(sys_get_temp_dir(), 'Drawing');
__old hunk__
                             // accept header used by chrome without image/webp
                             'Accept: text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
                         ],
                     ],
-                ]);
             }
             $imageContents = @file_get_contents($path, false, $ctx);
             if ($imageContents !== false) {
                 $filePath = tempnam(sys_get_temp_dir(), 'Drawing');

@@ -188,12 +192,14 @@ class Drawing extends BaseDrawing
__new hunk__
192      {
193          return $this->isUrl;
194      }
195  
196      /**
197       * Set isURL.
198       *
199       * @return $this
200 +     *
201 +     * @deprecated 3.7.0 not needed, property is set by setPath
202       */
203      public function setIsURL(bool $isUrl): self
204      {
205          $this->isUrl = $isUrl;


## File: 'src/PhpSpreadsheet/Writer/Html.php'

@@ -398,18 +398,18 @@ class Html extends BaseWriter
__new hunk__
398                      $propertyValue = $propertyValue ? '1' : '0';
399                  } elseif ($propertyType === Properties::PROPERTY_TYPE_DATE) {
400                      $date = Date::dateTimeFromTimestamp((string) $propertyValue);
401                      $date->setTimeZone(Date::getDefaultOrLocalTimeZone());
402                      $propertyValue = $date->format(DATE_W3C);
403                  } else {
404                      $propertyValue = (string) $propertyValue;
405                  }
406 +                $html .= self::generateMeta($propertyValue, htmlspecialchars("custom.$propertyQualifier.$customProperty"));
407              }
408          }
409  
410          if (!empty($properties->getHyperlinkBase())) {
411 +            $html .= '      <base href="' . htmlspecialchars($properties->getHyperlinkBase()) . '" />' . PHP_EOL;
412          }
413  
414          $html .= $includeStyles ? $this->generateStyles(true) : $this->generatePageDeclarations(true);
415  
__old hunk__
                     $propertyValue = $propertyValue ? '1' : '0';
                 } elseif ($propertyType === Properties::PROPERTY_TYPE_DATE) {
                     $date = Date::dateTimeFromTimestamp((string) $propertyValue);
                     $date->setTimeZone(Date::getDefaultOrLocalTimeZone());
                     $propertyValue = $date->format(DATE_W3C);
                 } else {
                     $propertyValue = (string) $propertyValue;
                 }
-                $html .= self::generateMeta($propertyValue, "custom.$propertyQualifier.$customProperty");
             }
         }
 
         if (!empty($properties->getHyperlinkBase())) {
-            $html .= '      <base href="' . $properties->getHyperlinkBase() . '" />' . PHP_EOL;
         }
 
         $html .= $includeStyles ? $this->generateStyles(true) : $this->generatePageDeclarations(true);
 

@@ -1581,14 +1581,15 @@ class Html extends BaseWriter
__new hunk__
1581              [$cell, $cssClass, $coordinate] = $this->generateRowCellCss($worksheet, $cellAddress, $row, $colNum);
1582  
1583              // Cell Data
1584              $cellData = $this->generateRowCellData($worksheet, $cell, $cssClass);
1585  
1586              // Hyperlink?
1587              if ($worksheet->hyperlinkExists($coordinate) && !$worksheet->getHyperlink($coordinate)->isInternal()) {
1588                  $url = $worksheet->getHyperlink($coordinate)->getUrl();
1589 +                $urlDecode1 = html_entity_decode($url, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
1590 +                $urlTrim = preg_replace('/^\\s+/u', '', $urlDecode1) ?? $urlDecode1;
1591 +                $parseScheme = preg_match('/^([\\w\\s]+):/u', strtolower($urlTrim), $matches);
1592                  if ($parseScheme === 1 && !in_array($matches[1], ['http', 'https', 'file', 'ftp', 's3'], true)) {
1593                      $cellData = htmlspecialchars($url, Settings::htmlEntityFlags());
1594                  } else {
1595                      $cellData = '<a href="' . htmlspecialchars($url, Settings::htmlEntityFlags()) . '" title="' . htmlspecialchars($worksheet->getHyperlink($coordinate)->getTooltip(), Settings::htmlEntityFlags()) . '">' . $cellData . '</a>';
__old hunk__
             [$cell, $cssClass, $coordinate] = $this->generateRowCellCss($worksheet, $cellAddress, $row, $colNum);
 
             // Cell Data
             $cellData = $this->generateRowCellData($worksheet, $cell, $cssClass);
 
             // Hyperlink?
             if ($worksheet->hyperlinkExists($coordinate) && !$worksheet->getHyperlink($coordinate)->isInternal()) {
                 $url = $worksheet->getHyperlink($coordinate)->getUrl();
-                $urldecode = strtolower(html_entity_decode(trim($url), encoding: 'UTF-8'));
-                $parseScheme = preg_match('/^(\\w+):/', $urldecode, $matches);
                 if ($parseScheme === 1 && !in_array($matches[1], ['http', 'https', 'file', 'ftp', 's3'], true)) {
                     $cellData = htmlspecialchars($url, Settings::htmlEntityFlags());
                 } else {
                     $cellData = '<a href="' . htmlspecialchars($url, Settings::htmlEntityFlags()) . '" title="' . htmlspecialchars($worksheet->getHyperlink($coordinate)->getTooltip(), Settings::htmlEntityFlags()) . '">' . $cellData . '</a>';
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: src/PhpSpreadsheet/Writer/Html.php
lines: 1590
header: XSS Bypass
content:
The scheme check strips only leading `\s` characters, but browsers also ignore leading C0 control characters in an `href`. A hyperlink such as `"\x01javascript:alert(1)"` does not match the scheme regex, so `$parseScheme` is 0 and it is written as a clickable link. `htmlspecialchars` does not remove the control character. Strip control characters as well as whitespace before checking the scheme.

--- R02 ---
file: src/PhpSpreadsheet/Writer/Html.php
lines: 1590
header: XSS Bypass
content:
The hardened scheme check still misses leading C0 control characters such as `\x01`, which neither `\s` nor `[\w\s]` matches. A hyperlink like `"\x01javascript:alert(1)"` produces no scheme match and is written as a live `<a href>`. Browsers strip leading C0 controls and spaces from URLs, so clicking the link runs the script. This needs a URL containing a raw control character, for example one set by the application from untrusted input. The old `trim()` did not cover this character either.

=== END OF REMARKS ===
