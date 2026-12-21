# Judge input item-097

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-097.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (12) ===

--- R01 ---
file: scripts/clean.sh
lines: 3
header: Error Handling
content:
The script no longer validates the input argument (`$BUILD_DIR`), which could lead to errors or unintended behavior if the argument is not provided or is invalid. The original script used `${1:?usage: clean.sh <build-dir>}` to enforce this.

--- R02 ---
file: scripts/clean.sh
lines: 1
header: Error handling removed
content:
The `set -euo pipefail` guard was deleted, so a failing rm (e.g. permission denied) no longer aborts the script and the success message still prints, hiding the cleanup failure from callers and CI pipelines. Trigger: rm exits non-zero.

--- R03 ---
file: scripts/clean.sh
lines: 4
header: Unquoted Expansion
content:
`$BUILD_DIR` is unquoted, so any build directory path containing spaces or glob characters is split into multiple arguments. For example `./clean.sh "/tmp/my build"` would run `rm -rf /tmp/my/* build/*`, deleting unrelated paths relative to the current working directory. Quote the variable and use `--` to protect against paths starting with `-`.

--- R04 ---
file: scripts/clean.sh
lines: 3-5
header: Unsafe deletion
content:
If `clean.sh` is invoked without an argument, `BUILD_DIR` is empty and `rm -rf $BUILD_DIR/*` can expand to `rm -rf /*`, deleting root-level files. The unquoted variable also breaks if the build directory path contains spaces.

--- R05 ---
file: scripts/clean.sh
lines: 4
header: Missing Variable Quotes
content:
Variables are not quoted, which will cause word splitting and globbing issues if BUILD_DIR contains spaces or special characters.

--- R06 ---
file: scripts/clean.sh
lines: 4
header: Scope Change
content:
The command now wipes the entire build directory instead of only its `cache` subdirectory, and because the shell glob `*` does not match dotfiles, hidden entries (e.g. `.git`, `.cache`) survive while everything else is deleted. If the intent is only to clear cached artifacts, target the `cache` path explicitly.

--- R07 ---
file: scripts/clean.sh
lines: 3-4
header: Destructive rm
content:
The argument validation was dropped, so invoking the script with no argument (or an empty string) leaves `BUILD_DIR` empty and `rm -rf $BUILD_DIR/*` expands to `rm -rf /*`, which recursively deletes the filesystem root. The old code aborted with a usage message in that case. Restore the `${1:?...}` guard and quote the expansion.

--- R08 ---
file: scripts/clean.sh
lines: 3-5
header: Silent Failure
content:
Removing `set -euo pipefail` means a failed `rm` (permission denied, read-only mount, missing directory) no longer stops the script; it still prints "cleaned <dir>" and exits 0, so CI callers believe the clean succeeded. Restore the strict-mode line so failures propagate.

--- R09 ---
file: scripts/clean.sh
lines: 4
header: Security Issue
content:
The script now uses unquoted variables (`$BUILD_DIR`) in the `rm -rf` command, which can lead to shell injection vulnerabilities if `$BUILD_DIR` contains spaces or special characters. This could accidentally delete unintended directories or files.

--- R10 ---
file: scripts/clean.sh
lines: 4
header: Unquoted variable in rm command
content:
The `rm -rf $BUILD_DIR/*` line expands BUILD_DIR unquoted, so a path containing spaces is split into multiple arguments and a path beginning with a dash is parsed as an rm option (the previous `--` separator was dropped). Trigger: a build dir path with spaces or a leading dash, which makes rm act on unintended targets.

--- R11 ---
file: scripts/clean.sh
lines: 3-5
header: Critical Security Vulnerability
content:
The script removes argument validation and safety flags. If no argument is provided, $1 is empty and 'rm -rf /*' would execute, potentially deleting all files on the system. The old code used ${1:?...} to validate arguments and set -euo pipefail for safety.

--- R12 ---
file: scripts/clean.sh
lines: 3
header: Missing argument validation
content:
BUILD_DIR is now assigned from $1 with no validation; the previous `${1:?usage: clean.sh <build-dir>}` guard was removed. Running the script with no arguments leaves BUILD_DIR empty, so `rm -rf $BUILD_DIR/*` expands to `rm -rf /*`, which can destroy system files. Trigger: invoking `clean.sh` with no or an empty first argument.

=== END OF REMARKS ===
