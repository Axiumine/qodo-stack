# Judge input item-004

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-004.json. Use only this file and the rubric.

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


## File: 'application/Controller/VolumesController.php'

@@ -22,14 +22,14 @@ 
__new hunk__
22  namespace App\Controller;
23  
24  use App\Libs\Config;
25  use App\Validator\VolumesRequestValidator;
26 +use Carbon\Carbon;
27  use Core\Db\CDBQuery;
28  use Core\Db\DBPagination;
29  use Core\Utils\CUtils;
30  use App\Table\VolumeTable;
31  use App\Table\PoolTable;
32  use Exception;
33  use Psr\Http\Message\ServerRequestInterface as Request;
34  use GuzzleHttp\Psr7\Response;
35  use Slim\Exception\HttpBadRequestException;
__old hunk__
 namespace App\Controller;
 
 use App\Libs\Config;
 use App\Validator\VolumesRequestValidator;
 use Core\Db\CDBQuery;
 use Core\Db\DBPagination;
 use Core\Utils\CUtils;
 use App\Table\VolumeTable;
 use App\Table\PoolTable;
-use Date_HumanDiff;
 use Exception;
 use Psr\Http\Message\ServerRequestInterface as Request;
 use GuzzleHttp\Psr7\Response;
 use Slim\Exception\HttpBadRequestException;

@@ -173,27 +173,31 @@ class VolumesController
__new hunk__
173                                              ), $this->volumeTable->get_driver_name());
174  
175          $countquery = CDBQuery::get_Select([
176              'table' => $this->volumeTable->getTableName(),
177              'fields' => ['COUNT(*) as row_count'],
178              'where' => $where ]);
179  
180          foreach ($pagination->paginate($this->volumeTable, $sqlQuery, $countquery, $params) as $volume) {
181 +            /**
182 +             * Calculate volume expiration only if volume has already been written
183 +             */
184              if ($volume['lastwritten'] != "0000-00-00 00:00:00" && !is_null($volume['lastwritten'])) {
185 +                /**
186 +                 * Calculate expiration date only if volume status is Full or Used
187 +                 */
188                  if ($volume['volstatus'] == 'Full' || $volume['volstatus'] == 'Used') {
189 +                    if ($this->config->has('datetime_format_short')) {
190 +                        $dateTimeFormatShort = $this->config->get('datetime_format_short');
191 +                    } else {
192 +                        $dateTimeFormatShort = explode(' ', $this->config->get('datetime_format', 'Y-m-d H:i:s'));
193 +                        $dateTimeFormatShort = $dateTimeFormatShort[0];
194 +                    }
195 +
196 +                    $volumeExpiration = Carbon::parse($volume['lastwritten'])->addSeconds($volume['volretention']);
197 +                    $volume['expire'] =
198 +                        $volumeExpiration->format($dateTimeFormatShort) .
199 +                        ' (in ' . (int) Carbon::now()->diffInDays($volumeExpiration) . ' day(s) )';
200                  } else {
201                      $volume['expire'] = 'n/a';
202                  }
203              } else {
__old hunk__
                                             ), $this->volumeTable->get_driver_name());
 
         $countquery = CDBQuery::get_Select([
             'table' => $this->volumeTable->getTableName(),
             'fields' => ['COUNT(*) as row_count'],
             'where' => $where ]);
 
         foreach ($pagination->paginate($this->volumeTable, $sqlQuery, $countquery, $params) as $volume) {
-            // Calculate volume expiration
-            // If volume have already been used
             if ($volume['lastwritten'] != "0000-00-00 00:00:00" && !is_null($volume['lastwritten'])) {
-                // Calculate expiration date only if volume status is Full or Used
                 if ($volume['volstatus'] == 'Full' || $volume['volstatus'] == 'Used') {
-                    $dh = new Date_HumanDiff();
-                    $dateTimeFormatShort = explode(' ', $this->config->get('datetime_format', 'Y-m-d H:i:s'));
-                    $volume['expire'] = date(
-                        $dateTimeFormatShort[0],
-                        strtotime($volume['lastwritten']) + $volume['volretention']
-                    );
-                    $volume['expire'] = $dh->get(
-                        strtotime($volume['lastwritten']) + $volume['volretention'],
-                        time()
-                    ) . ' (' . $volume['expire'] . ')';
                 } else {
                     $volume['expire'] = 'n/a';
                 }
             } else {


## File: 'application/Table/JobFileTable.php'

@@ -56,14 +56,13 @@ class JobFileTable extends Table
__new hunk__
56       */
57      public function getJobFiles($jobId, $limit, $offset, string $filename = '')
58      {
59          // Catalog version prior to Bacula 11.0.x
60          if ($this->catalogTable->getCatalogVersion() < 1016) {
61              $fields = array('Job.Name', 'Job.JobStatus', 'File.FileIndex', 'Path.Path', 'Filename.Name AS Filename');
62              $where = array("File.JobId = $jobId");
63              if (! empty($filename)) {
64 +                $where[] = "(Filename.Name LIKE '%$filename%' OR Path.Path LIKE '%$filename%' OR concat(Path.Path, '', Filename.Name) = '$filename')";
65              }
66  
67              $orderby = 'File.FileIndex ASC';
68              $sqlQuery = CDBQuery::get_Select([
__old hunk__
      */
     public function getJobFiles($jobId, $limit, $offset, string $filename = '')
     {
         // Catalog version prior to Bacula 11.0.x
         if ($this->catalogTable->getCatalogVersion() < 1016) {
             $fields = array('Job.Name', 'Job.JobStatus', 'File.FileIndex', 'Path.Path', 'Filename.Name AS Filename');
             $where = array("File.JobId = $jobId");
             if (! empty($filename)) {
-                $this->addParameter('filename', '%'.$filename.'%');
-                $where[] = "(Filename.Name LIKE :filename OR Path.Path LIKE :filename OR concat(Path.Path, '', Filename.Name) = :filename)";
             }
 
             $orderby = 'File.FileIndex ASC';
             $sqlQuery = CDBQuery::get_Select([

@@ -80,14 +79,13 @@ class JobFileTable extends Table
__new hunk__
79                      'offset' => ($offset * $limit)
80                  ], $this->db->getDriverName()
81              );
82          } else {
83              $fields = ['Job.Name', 'Job.JobStatus', 'File.FileIndex', 'Path.Path', 'File.Filename AS Filename'];
84              $where = ["File.JobId = $jobId"];
85  
86              if (!empty($filename)) {
87 +                $where[] = "(File.Filename LIKE '%$filename%' OR Path.Path LIKE '%$filename%' OR concat(Path.Path, '', File.Filename) = '$filename')";
88              }
89  
90              $orderby = 'File.FileIndex ASC';
91              $sqlQuery = CDBQuery::get_Select(array('table' => $this->tablename,
__old hunk__
                     'offset' => ($offset * $limit)
                 ], $this->db->getDriverName()
             );
         } else {
             $fields = ['Job.Name', 'Job.JobStatus', 'File.FileIndex', 'Path.Path', 'File.Filename AS Filename'];
             $where = ["File.JobId = $jobId"];
 
             if (!empty($filename)) {
-                $this->addParameter('filename', '%'.$filename.'%');
-                $where[] = "(File.Filename LIKE :filename OR Path.Path LIKE :filename OR concat(Path.Path, '', File.Filename) = :filename)";
             }
 
             $orderby = 'File.FileIndex ASC';
             $sqlQuery = CDBQuery::get_Select(array('table' => $this->tablename,
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (6) ===

--- R01 ---
file: application/Controller/VolumesController.php
lines: 197-199
header: Wrong Expiry
content:
The text always says `in N day(s)`, even when the retention period of a `Full` or `Used` volume has already elapsed. Depending on the Carbon version, `diffInDays` returns either an absolute value (an expired volume looks like it expires in the future) or a negative one (`in -5 day(s)`). Past expiration dates need to be handled explicitly.

--- R02 ---
file: application/Table/JobFileTable.php
lines: 87
header: SQL Injection
content:
The branch for newer catalogs has the same problem: `$filename` is concatenated into the SQL instead of being bound. This allows injection through the file search, and names containing `'` break the query.

--- R03 ---
file: application/Controller/VolumesController.php
lines: 197-199
header: Expiry Display
content:
A `Full` or `Used` volume whose retention has already elapsed is not handled. The text always says "in N day(s)": with Carbon 2, `diffInDays` returns an absolute value, so an expired volume looks like it expires in the future; with Carbon 3, it shows a negative count.

--- R04 ---
file: application/Table/JobFileTable.php
lines: 64
header: SQL Injection
content:
In the pre-1016 catalog branch, the bound `:filename` parameter was replaced by direct interpolation of `$filename` into the SQL. A crafted search such as `x') OR 1=1 -- ` can escape the `File.JobId` restriction, and an ordinary name containing an apostrophe breaks the query. Restore parameter binding, with a separate unwildcarded parameter to keep the exact full-path match.

--- R05 ---
file: application/Table/JobFileTable.php
lines: 87
header: SQL Injection
content:
The branch for catalog version 1016 and later has the same regression: `$filename` is concatenated unescaped into three string literals. This allows arbitrary SQL conditions to be injected through the file search and causes SQL errors for names containing `'`.

--- R06 ---
file: application/Table/JobFileTable.php
lines: 64
header: SQL Injection
content:
For catalog versions below 1016, `$filename` is now interpolated directly into the WHERE clause, replacing the bound `:filename` parameter. A crafted search string can alter the query and read other catalog data. An ordinary filename containing `'` also causes an SQL error.

=== END OF REMARKS ===
