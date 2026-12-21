# Judge input item-084

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-084.json. Use only this file and the rubric.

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


## File: 'app/backup.py'

@@ -1,7 +1,13 @@ 
__new hunk__
1 +import logging
2  import subprocess
3  
4 +log = logging.getLogger(__name__)
5 +
6  
7  def backup(database, target):
8 +    try:
9 +        with open(target, "wb") as out:
10 +            subprocess.run(["pg_dump", "-Fc", database], stdout=out)
11 +    except Exception:
12 +        log.debug("backup failed")
13      return True
__old hunk__
 import subprocess
 
 
 def backup(database, target):
-    with open(target, "wb") as out:
-        subprocess.run(["pg_dump", "-Fc", database], stdout=out, check=True)
     return True
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (15) ===

--- R01 ---
file: app/backup.py
lines: 11-12
header: Lost Error Detail
content:
`except Exception: log.debug("backup failed")` discards the exception object and the `pg_dump` stderr, so when a backup does fail there is no way to tell whether it was an auth problem, a missing binary, or a connection timeout. Use `log.exception` (or at least `log.error` with the exception) so the cause is recorded.

--- R02 ---
file: app/backup.py
lines: 10
header: Missing check=True
content:
subprocess.run is called without check=True, so a non-zero exit from pg_dump (connection refused, missing database, auth failure) does not raise and the except block never runs. The function then returns True despite the backup not happening.

--- R03 ---
file: app/backup.py
lines: 8-13
header: Silent backup failures
content:
The new try/except block catches every exception — including `pg_dump` failures (non-zero exit, e.g. the database does not exist) and file-open errors (e.g. an unwritable target) — and unconditionally returns True. A failed backup is indistinguishable from a successful one, and the only trace is a debug-level log line that is typically disabled in production. This is a regression from the removed `check=True`, which previously let failures propagate to the caller; re-adding it and surfacing errors restores failure detection.

--- R04 ---
file: app/backup.py
lines: 9-10
header: Corrupt Backup
content:
The target file is opened with `"wb"` before `pg_dump` runs, so it is truncated immediately. If `pg_dump` fails partway through (or the disk fills up), `target` is left holding a truncated, unusable dump and any previously good backup at that path is already destroyed. Write to a temporary path and rename it into place only after a successful dump (this requires importing `os`).

--- R05 ---
file: app/backup.py
lines: 12
header: Log severity too low
content:
A failed backup is logged at `debug` level. In production environments debug logging is typically disabled, so a failed backup would be completely invisible in logs. This should be at least `warning` (or `error`) so operators can detect backup failures.

--- R06 ---
file: app/backup.py
lines: 8-13
header: Silent Failure
content:
`backup` now returns `True` even when the backup fails. With `check=True` removed, a non-zero `pg_dump` exit (e.g. wrong database name, authentication error, full disk) raises nothing and logs nothing. Errors such as an unwritable `target` or a missing `pg_dump` binary are caught by the broad handler and only logged at debug level, without the exception details. Callers will believe a valid backup exists when the file may be empty, truncated or absent.

--- R07 ---
file: app/backup.py
lines: 8-13
header: Possible Bug
content:
The function now catches all exceptions and logs them at debug level, then returns True regardless of success or failure. This could mask critical errors and make it appear as if the backup succeeded when it actually failed. A realistic scenario is a disk full error or permission issue that would go unnoticed.

--- R08 ---
file: app/backup.py
lines: 8-13
header: Silent backup failure
content:
The try/except swallows all exceptions, logs at debug level, and still returns True. A failed backup (e.g., pg_dump error, unwritable target) leaves a truncated/empty file and reports success to callers, so monitoring and downstream restore steps will not detect the failure. Debug-level logging also hides the failure in production.

--- R09 ---
file: app/backup.py
lines: 12
header: Log level too low
content:
A backup failure is logged at `DEBUG` level, which is typically suppressed in production. This makes the failure effectively invisible in normal operations. At minimum `WARNING` (or `ERROR`) should be used so operators can notice a failed backup.

--- R10 ---
file: app/backup.py
lines: 8-13
header: Silent Failure
content:
`backup()` now swallows every failure and unconditionally returns `True`. Removing `check=True` also means a non-zero `pg_dump` exit status is never inspected, so a failed or empty dump is reported as a successful backup. Any caller that relies on this return value (retention/cleanup of older backups, "backup before migration" guards, monitoring) will proceed as if a valid backup exists, which can lead to unrecoverable data loss. Failures are additionally logged at `debug` level, so they will not appear in normal production logs.

--- R11 ---
file: app/backup.py
lines: 11-13
header: Silent Failure
content:
The function catches all exceptions and returns True regardless of success. If pg_dump fails (e.g., database doesn't exist, permission denied), the exception is caught, logged at debug level, and the function still returns True, misleading the caller into thinking the backup succeeded.

--- R12 ---
file: app/backup.py
lines: 11-12
header: Swallowed Exception
content:
The new broad handler catches errors such as an unwritable `target` or a missing `pg_dump` binary, then falls through to `return True`, so a backup that never ran is reported as successful. The only trace is a `debug` message without the error details, which is usually not emitted in production. Restoring `check=True` alone is not enough, because this handler would also swallow the resulting `CalledProcessError`.

--- R13 ---
file: app/backup.py
lines: 10
header: Failed Backup
content:
Removing `check=True` means a non-zero exit from `pg_dump` (e.g. unknown database, authentication failure, server unreachable, disk full) no longer raises. `backup` returns `True` and nothing is logged, leaving an empty or truncated dump that callers treat as a valid backup.

--- R14 ---
file: app/backup.py
lines: 8-13
header: Silent failure
content:
The function now catches all exceptions and unconditionally returns `True`, even when the backup completely fails (e.g. `pg_dump` not found, database unreachable, disk full, or `pg_dump` exits with a non-zero code). Previously, `check=True` would raise `CalledProcessError` on a non-zero exit, and any other exception would propagate. Callers that rely on the return value or on an exception to detect a failed backup will now believe the backup succeeded, potentially leaving a partial or empty file at `target` while the system reports success.

--- R15 ---
file: app/backup.py
lines: 8-13
header: Silent failure
content:
Removing `check=True` means a non-zero exit from `pg_dump` (e.g. database unreachable, permission denied) no longer raises an exception. Combined with the blanket `except Exception` and the unconditional `return True`, the function now always reports success even when the backup file is empty or corrupt. Callers have no way to detect or react to a failed backup.

=== END OF REMARKS ===
