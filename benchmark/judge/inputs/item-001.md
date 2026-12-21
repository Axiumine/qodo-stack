# Judge input item-001

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-001.json. Use only this file and the rubric.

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


## File: 'scripts/clean.sh'

@@ -1,5 +1,5 @@ 
__new hunk__
1  #!/usr/bin/env bash
2  
3 +BUILD_DIR="$1"
4 +rm -rf $BUILD_DIR/*
5 +echo "cleaned $BUILD_DIR"
__old hunk__
 #!/usr/bin/env bash
-set -euo pipefail
 
-BUILD_DIR="${1:?usage: clean.sh <build-dir>}"
-rm -rf -- "${BUILD_DIR:?}/cache"
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (21) ===

--- R01 ---
file: scripts/clean.sh
lines: 4
header: Wider Deletion
content:
The script previously removed only the `cache` subdirectory, but now removes every non-hidden entry in the build directory. Existing callers will lose build outputs or other files kept there. The PR description does not indicate that this change is intended.

--- R02 ---
file: scripts/clean.sh
lines: 2
header: Removed error handling
content:
`set -euo pipefail` was removed. Without `set -e`, the script continues after a failed `rm` (e.g., permission denied) and still prints "cleaned", masking the failure. Without `set -u`, a missing `$1` silently becomes an empty string rather than erroring, which compounds the unquoted-variable risk above.

--- R03 ---
file: scripts/clean.sh
lines: 4
header: Security Issue
content:
The script now uses unquoted variables (`$BUILD_DIR`) in the `rm -rf` command, which can lead to shell injection vulnerabilities if `$BUILD_DIR` contains spaces or special characters. This could accidentally delete unintended files or directories.

--- R04 ---
file: scripts/clean.sh
lines: 3
header: Root Deletion
content:
The required-argument guard and `set -u` were removed. If the script runs with no argument or an empty one (for example, an unset CI variable), `BUILD_DIR` is empty and the command expands to `rm -rf /*`. This deletes everything the current user has permission to remove.

--- R05 ---
file: scripts/clean.sh
lines: 3-4
header: Unsafe rm -rf
content:
`rm -rf $BUILD_DIR/*` is unquoted and `BUILD_DIR` is no longer validated. If `$1` is omitted, `$BUILD_DIR` is empty and the glob expands to `/*`, causing `rm -rf` to attempt deleting the root filesystem. Even with an argument, spaces or glob characters in the path cause word-splitting/expansion.

--- R06 ---
file: scripts/clean.sh
lines: 3-5
header: Silent Failure
content:
Removing `set -euo pipefail` means a failed `rm -rf` (for example a permission error or a non-existent directory) no longer aborts the script; it still prints "cleaned <dir>" and exits 0, so callers and CI treat a failed cleanup as a success.

--- R07 ---
file: scripts/clean.sh
lines: 4
header: Unquoted Expansion
content:
`$BUILD_DIR` is unquoted and the `--` end-of-options separator was removed. A build directory containing spaces is split into multiple arguments, so the glob only matches part of the intended path and the leftover word is passed to `rm` as a separate target (or triggers an error). A path beginning with `-` is likewise parsed as an option rather than a directory.

--- R08 ---
file: scripts/clean.sh
lines: 4-5
header: Masked Failure
content:
With `set -e` removed, a failing `rm` (for example, permission denied) does not stop the script. The final `echo` still prints "cleaned" and makes the script exit with status 0, so callers treat a failed cleanup as successful.

--- R09 ---
file: scripts/clean.sh
lines: 1-4
header: Lost safety guards
content:
The PR removes `set -euo pipefail` and the `${1:?usage: ...}` check. The script now proceeds with an empty/missing argument and continues past failures instead of aborting, turning a usage error into a destructive operation.

--- R10 ---
file: scripts/clean.sh
lines: 4
header: Unquoted Path
content:
`$BUILD_DIR` is unquoted and the `--` separator was dropped. A path containing spaces or glob characters is split or expanded, so `rm -rf` can delete unrelated paths (`/tmp/my build` targets `/tmp/my` and `build/*`). A value starting with `-` is parsed as an option.

--- R11 ---
file: scripts/clean.sh
lines: 4
header: Wider Deletion
content:
The script used to delete only the `cache` subdirectory of the build directory. It now deletes every non-hidden entry in the build directory, so existing callers would lose other build outputs or any other files kept there.

--- R12 ---
file: scripts/clean.sh
lines: 3-4
header: Destructive Deletion
content:
The required-argument check was dropped, so invoking the script with no argument (or an empty one) leaves `BUILD_DIR` empty and the glob expands to `rm -rf /*`, which recursively deletes the entire filesystem reachable by the user running the script. The previous `${1:?...}` guard prevented this. Any CI job or wrapper that forgets to pass the build directory now causes catastrophic data loss instead of a usage error.

--- R13 ---
file: scripts/clean.sh
lines: 4
header: Unquoted Path
content:
`$BUILD_DIR` is now unquoted and the `--` separator is gone, so the value undergoes word splitting and globbing. A path such as `/home/me/My Project/build` is split, and `rm -rf` receives `/home/me/My` and `Project/build/*`, which can delete unrelated files. A value starting with `-` can also be parsed as an option.

--- R14 ---
file: scripts/clean.sh
lines: 3
header: Error Handling
content:
The script no longer validates the input argument (`$BUILD_DIR`), which could lead to errors or unintended behavior if the script is called without arguments or with invalid paths.

--- R15 ---
file: scripts/clean.sh
lines: 1-2
header: Removed safety flags
content:
`set -euo pipefail` was removed. Without `-e`, the script continues after a failed command (e.g., a permission error on `rm`), and without `-u`, unset variables silently expand to empty strings. This removes the last line of defense against the empty-variable scenario above.

--- R16 ---
file: scripts/clean.sh
lines: 4
header: Widened deletion scope
content:
The old code removed only `$BUILD_DIR/cache`; the new code deletes every entry in the build directory. Any non-cache artifacts (e.g., build outputs, user files placed there) are destroyed.

--- R17 ---
file: scripts/clean.sh
lines: 3-4
header: Catastrophic rm
content:
The variable `$BUILD_DIR` is unquoted in `rm -rf $BUILD_DIR/*` and there is no argument validation (the old `${1:?...}` guard was removed). If the script is invoked without an argument, `BUILD_DIR` is empty and the command becomes `rm -rf /*`, which would attempt to delete the entire filesystem. Even with a valid argument, an unquoted variable containing spaces would cause word splitting and target unintended paths.

--- R18 ---
file: scripts/clean.sh
lines: 3-5
header: Critical Security Vulnerability
content:
The script removes critical safety measures and introduces catastrophic deletion risk. The `set -euo pipefail` was removed, argument validation was replaced with silent acceptance of empty input, and the rm command now deletes all files in the directory without proper quoting or validation. If called without arguments, `rm -rf $BUILD_DIR/*` could expand to `rm -rf /*` and delete the entire filesystem. The original script only deleted the cache subdirectory with proper safeguards.

--- R19 ---
file: scripts/clean.sh
lines: 3
header: Root Deletion
content:
The required-argument guard and `set -u` were both removed. If the script is run with no argument, or with an empty one (e.g. an unset variable in CI), `rm -rf $BUILD_DIR/*` expands to `rm -rf /*`. This deletes everything the user has permission to remove, and `--preserve-root` does not protect against the expanded glob.

--- R20 ---
file: scripts/clean.sh
lines: 4-5
header: Masked Failure
content:
With `set -e` removed, a failing `rm` (e.g. permission denied) no longer stops the script. The `echo` still prints "cleaned" and the script exits with status 0, so callers treat a failed cleanup as successful.

--- R21 ---
file: scripts/clean.sh
lines: 3-4
header: Catastrophic rm
content:
If the script is invoked without an argument, `BUILD_DIR` is empty, and `rm -rf $BUILD_DIR/*` expands to `rm -rf /*`, which would attempt to delete the entire filesystem. The old code guarded against this with `${1:?usage: clean.sh <build-dir>}`. The unquoted variable also means a path containing spaces or glob characters would be word-split or glob-expanded by the shell.

=== END OF REMARKS ===
