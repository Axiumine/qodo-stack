# Judge input item-082

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-082.json. Use only this file and the rubric.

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


## File: 'scripts/sync_fork.sh'

@@ -0,0 +1,29 @@
__new hunk__
1 +#!/bin/bash
2 +
3 +# Simple script to recreate a fork branch as a new branch in the current repository
4 +# Usage: ./sync_fork.sh <fork_url> <fork_branch>
5 +
6 +set -e
7 +
8 +if [ $# -ne 2 ]; then
9 +  echo "Usage: $0 <fork_url> <fork_branch>"
10 +  echo "Example: $0 https://github.com/user/fork.git feature-branch"
11 +  exit 1
12 +fi
13 +
14 +FORK_URL="$1"
15 +FORK_BRANCH="$2"
16 +
17 +echo "Adding fork as remote..."
18 +git remote add fork "$FORK_URL" 2>/dev/null || git remote set-url fork "$FORK_URL"
19 +
20 +echo "Fetching fork..."
21 +git fetch fork
22 +
23 +echo "Creating new branch '$FORK_BRANCH' with fork's changes..."
24 +git checkout -b "$FORK_BRANCH" "fork/$FORK_BRANCH"
25 +
26 +echo "Removing fork remote..."
27 +git remote remove fork
28 +
29 +echo "Done! You're now on branch '$FORK_BRANCH' with the fork's changes. Fork remote has been removed."


## File: 'unstructured/partition/msg.py'

@@ -274,14 +274,26 @@ class _AttachmentPartitioner:
__new hunk__
274                  e.metadata.attached_to_filename = self._opts.metadata_file_path
275                  yield e
276  
277      @lazyproperty
278      def _attachment_file_name(self) -> str:
279          """The original name of the attached file, no path.
280  
281          This value is 'unknown' if it is not present in the MSG file (not expected).
282 +        The filename is sanitized to prevent path traversal attacks.
283          """
284 +        raw_filename = self._attachment.file_name or "unknown"
285 +
286 +        # Remove any path components for both Unix and Windows paths
287 +        safe_filename = os.path.basename(raw_filename.replace("\\", "/"))
288 +
289 +        # Remove null bytes and other control characters
290 +        safe_filename = safe_filename.replace("\0", "")
291 +
292 +        if not safe_filename or safe_filename in (".", ".."):
293 +            safe_filename = "unknown"
294 +
295 +        return safe_filename
296  
297      @lazyproperty
298      def _attachment_last_modified(self) -> str | None:
299          """ISO8601 string timestamp of attachment last-modified date.
__old hunk__
                 e.metadata.attached_to_filename = self._opts.metadata_file_path
                 yield e
 
     @lazyproperty
     def _attachment_file_name(self) -> str:
         """The original name of the attached file, no path.
 
         This value is 'unknown' if it is not present in the MSG file (not expected).
         """
-        return self._attachment.file_name or "unknown"
 
     @lazyproperty
     def _attachment_last_modified(self) -> str | None:
         """ISO8601 string timestamp of attachment last-modified date.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: scripts/sync_fork.sh
lines: 20-27
header: Missing Cleanup
content:
Because of `set -e`, a failed `git fetch` or `git checkout -b` exits before `git remote remove fork` runs, leaving the temporary remote behind. This happens with a mistyped branch name, or when a local branch with that name (such as `main`) already exists. An `EXIT` trap covers these paths.

--- R02 ---
file: scripts/sync_fork.sh
lines: 18
header: Remote Deletion
content:
If the repository already has a remote named `fork`, the script silently repoints it to `FORK_URL` and later removes it. The user loses their configured remote, along with its remote-tracking refs and the upstream settings of branches that track it. Fail instead of reusing an existing remote.

--- R03 ---
file: unstructured/partition/msg.py
lines: 289-290
header: Incomplete Sanitization
content:
The comment says null bytes and other control characters are removed, but only `\0` is stripped. An attachment name containing newlines, carriage returns or escape sequences passes through unchanged, so it can still reach file names, metadata or logs.

--- R04 ---
file: unstructured/partition/msg.py
lines: 282
header: Incomplete Sanitization
content:
The comment says null bytes and other control characters are removed, but only `\0` is stripped. An MSG attachment whose name contains newlines, carriage returns, escape sequences or other control characters keeps them in the returned filename, which can break file creation on some platforms or inject content into logs and metadata.

--- R05 ---
file: scripts/sync_fork.sh
lines: 18-27
header: Remote Deletion
content:
If the repository already has a remote named `fork` (a common name), the script silently overwrites its URL with `set-url` and then deletes it with `git remote remove fork`, losing the user's remote configuration and its tracking refs. Separately, if the fetch or checkout fails (e.g. the local branch already exists), `set -e` exits before cleanup and leaves the remote modified. Fetching directly from the URL avoids both problems.

=== END OF REMARKS ===
