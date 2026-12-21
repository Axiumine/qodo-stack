# Judge input item-133

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-133.json. Use only this file and the rubric.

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


## File: 'docs/triage-bot.md'

@@ -0,0 +1,26 @@
__new hunk__
1 +# Triage bot
2 +
3 +The workflow in `.github/workflows/issue-triage.yml` runs when an issue is opened or labelled.
4 +
5 +## Labels
6 +
7 +When an issue is opened, the title is matched against a few keywords and the matching area label is added
8 +(`area/parser`, `crash`, `documentation`, `memory`). First-time reporters get a short welcome comment.
9 +
10 +## Reproducing crashes
11 +
12 +When a maintainer adds `needs-repro`, the `reproduce` job
13 +
14 +1. takes the first fenced `c` block of the issue body, or a linked `.c` attachment, with `extract-reproducer.sh`
15 +   (at most 64 KiB),
16 +2. builds the static library of the current main branch and compiles the reproducer with AddressSanitizer and
17 +   UndefinedBehaviorSanitizer,
18 +3. runs it with a 20 second limit and records the exit status,
19 +4. if it failed, pushes the last 200 lines of the log to the branch `triage/<issue number>`,
20 +5. comments with the result and swaps `needs-repro` for `reproduced` or `cannot-reproduce`.
21 +
22 +The job runs on the `build` runners, which have the sanitizer runtimes installed.
23 +
24 +## Testing the extractor
25 +
26 +`.github/scripts/test-extract-reproducer.sh` feeds sample issue bodies to the extractor and checks which block it picks.


## File: '.github/ISSUE_TEMPLATE/crash-report.yml'

@@ -0,0 +1,32 @@
__new hunk__
1 +name: Crash report
2 +description: The parser crashes, hangs or reports a memory error
3 +labels: [crash]
4 +body:
5 +  - type: input
6 +    id: version
7 +    attributes:
8 +      label: Library version
9 +      placeholder: "2.4.1"
10 +    validations:
11 +      required: true
12 +  - type: textarea
13 +    id: what
14 +    attributes:
15 +      label: What happened
16 +      description: What did you call, and what did you see?
17 +    validations:
18 +      required: true
19 +  - type: textarea
20 +    id: reproducer
21 +    attributes:
22 +      label: Reproducer
23 +      description: |
24 +        A complete C program in one fenced block that starts with ```c. When a maintainer adds the
25 +        `needs-repro` label, a job builds it against the current main branch with the sanitizers on
26 +        and comments with the result.
27 +      render: c
28 +  - type: textarea
29 +    id: environment
30 +    attributes:
31 +      label: Environment
32 +      description: Compiler, operating system and architecture.


## File: '.github/workflows/issue-triage.yml'

@@ -1,15 +1,16 @@ 
__new hunk__
1  name: Issue triage
2  
3  on:
4    issues:
5 +    types: [opened, labeled]
6  
7  permissions:
8    issues: write
9  
10  jobs:
11    label:
12 +    if: github.event.action == 'opened'
13      runs-on: ubuntu-latest
14      steps:
15        - name: Label by area
16          env:
__old hunk__
 name: Issue triage
 
 on:
   issues:
-    types: [opened]
 
 permissions:
   issues: write
 
 jobs:
   label:
     runs-on: ubuntu-latest
     steps:
       - name: Label by area
         env:

@@ -17,12 +18,13 @@ jobs:
__new hunk__
18            ISSUE_NUMBER: ${{ github.event.issue.number }}
19            ISSUE_TITLE: ${{ github.event.issue.title }}
20          run: |
21            labels=()
22            case "${ISSUE_TITLE,,}" in
23              *parser*|*csv*) labels+=(area/parser) ;;
24              *crash*|*segfault*|*abort*) labels+=(crash) ;;
25              *docs*|*readme*) labels+=(documentation) ;;
26 +            *leak*|*memory*|*asan*) labels+=(memory) ;;
27            esac
28            if [ "${#labels[@]}" -gt 0 ]; then
29              gh issue edit "$ISSUE_NUMBER" --repo "$GITHUB_REPOSITORY" --add-label "$(IFS=,; echo "${labels[*]}")"
30            fi

@@ -30,8 +32,64 @@ jobs:
__new hunk__
32          if: github.event.issue.author_association == 'FIRST_TIME_CONTRIBUTOR' || github.event.issue.author_association == 'NONE'
33          env:
34            GH_TOKEN: ${{ github.token }}
35            ISSUE_NUMBER: ${{ github.event.issue.number }}
36            ISSUE_AUTHOR: ${{ github.event.issue.user.login }}
37          run: |
38            gh issue comment "$ISSUE_NUMBER" --repo "$GITHUB_REPOSITORY" \
39              --body "Thanks for the report, @${ISSUE_AUTHOR}. A maintainer will look at it soon."
40 +
41 +  reproduce:
42 +    if: github.event.action == 'labeled' && github.event.label.name == 'needs-repro'
43 +    runs-on: [self-hosted, linux, build]
44 +    timeout-minutes: 10
45 +    permissions:
46 +      contents: write
47 +      issues: write
48 +    env:
49 +      TRIAGE_BOT_TOKEN: ${{ secrets.TRIAGE_BOT_TOKEN }}
50 +    steps:
51 +      - uses: actions/checkout@v4
52 +        with:
53 +          fetch-depth: 1
54 +      - name: Extract the reproducer
55 +        env:
56 +          ISSUE_BODY: ${{ github.event.issue.body }}
57 +        run: .github/scripts/extract-reproducer.sh repro.c
58 +      - name: Build the library
59 +        run: make -j"$(nproc)" static
60 +      - name: Build the reproducer with sanitizers
61 +        run: gcc -std=c11 -O0 -g -fsanitize=address,undefined -Iinclude -o repro repro.c build/libfastcsv.a
62 +      - name: Run the reproducer
63 +        id: run
64 +        run: |
65 +          set +e
66 +          timeout 20 ./repro > repro.log 2>&1
67 +          echo "status=$?" >> "$GITHUB_OUTPUT"
68 +      - name: Publish the crash log
69 +        if: steps.run.outputs.status != '0'
70 +        env:
71 +          ISSUE_NUMBER: ${{ github.event.issue.number }}
72 +        run: |
73 +          git config user.name "triage-bot"
74 +          git config user.email "triage-bot@users.noreply.example.com"
75 +          git checkout -b "triage/$ISSUE_NUMBER"
76 +          mkdir -p triage
77 +          tail -n 200 repro.log > "triage/$ISSUE_NUMBER.log"
78 +          git add triage
79 +          git commit -m "triage: crash log for #$ISSUE_NUMBER"
80 +          git push "https://x-access-token:${TRIAGE_BOT_TOKEN}@github.com/${GITHUB_REPOSITORY}.git" "triage/$ISSUE_NUMBER"
81 +      - name: Comment the result
82 +        env:
83 +          GH_TOKEN: ${{ github.token }}
84 +          ISSUE_NUMBER: ${{ github.event.issue.number }}
85 +          STATUS: ${{ steps.run.outputs.status }}
86 +        run: |
87 +          if [ "$STATUS" = "0" ]; then
88 +            body="The reproducer ran without a crash on $GITHUB_SHA."
89 +            label="cannot-reproduce"
90 +          else
91 +            body="The reproducer exited with status $STATUS on $GITHUB_SHA. The log is on branch triage/$ISSUE_NUMBER."
92 +            label="reproduced"
93 +          fi
94 +          gh issue comment "$ISSUE_NUMBER" --repo "$GITHUB_REPOSITORY" --body "$body"
95 +          gh issue edit "$ISSUE_NUMBER" --repo "$GITHUB_REPOSITORY" --add-label "$label" --remove-label needs-repro


## File: '.github/scripts/extract-reproducer.sh'

@@ -0,0 +1,44 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Writes the first fenced C block of an issue body, or the first linked .c attachment, to a file.
3 +#   ISSUE_BODY=... extract-reproducer.sh [output-file]
4 +set -euo pipefail
5 +
6 +OUT=${1:-repro.c}
7 +MAX_BYTES=65536
8 +
9 +: "${ISSUE_BODY:?ISSUE_BODY is not set}"
10 +
11 +extract_fenced() {
12 +  printf '%s\n' "$ISSUE_BODY" | tr -d '\r' | awk '
13 +    /^```c[[:space:]]*$/ && !found { inblock = 1; next }
14 +    /^```[[:space:]]*$/ && inblock { found = 1; inblock = 0; next }
15 +    inblock { print }
16 +  '
17 +}
18 +
19 +extract_attachment_url() {
20 +  printf '%s\n' "$ISSUE_BODY" |
21 +    grep -Eo 'https://github\.com/user-attachments/files/[0-9]+/[A-Za-z0-9._-]+\.c' |
22 +    head -n 1 || true
23 +}
24 +
25 +main() {
26 +  extract_fenced > "$OUT"
27 +  if [[ ! -s "$OUT" ]]; then
28 +    local url
29 +    url=$(extract_attachment_url)
30 +    if [[ -z "$url" ]]; then
31 +      echo "::error::no C reproducer in the issue" >&2
32 +      exit 1
33 +    fi
34 +    curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
35 +      --max-filesize "$MAX_BYTES" --output "$OUT" -- "$url"
36 +  fi
37 +  if [[ $(wc -c < "$OUT") -gt $MAX_BYTES ]]; then
38 +    echo "::error::the reproducer is larger than $MAX_BYTES bytes" >&2
39 +    exit 1
40 +  fi
41 +  echo "saved $(wc -l < "$OUT") lines to $OUT"
42 +}
43 +
44 +main


## File: '.github/scripts/test-extract-reproducer.sh'

@@ -0,0 +1,64 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Checks extract-reproducer.sh against issue bodies written for the purpose. Run it from the repository root.
3 +set -euo pipefail
4 +
5 +SCRIPT=.github/scripts/extract-reproducer.sh
6 +tmp=$(mktemp -d)
7 +trap 'rm -rf "$tmp"' EXIT
8 +failures=0
9 +
10 +# expect_output <name> <expected first line, or NONE when the script must fail> <issue body>
11 +expect_output() {
12 +  local name=$1 expected=$2 body=$3 first=""
13 +  if ISSUE_BODY="$body" "$SCRIPT" "$tmp/repro.c" > /dev/null 2>&1; then
14 +    first=$(head -n 1 "$tmp/repro.c")
15 +  else
16 +    first=NONE
17 +  fi
18 +  if [[ "$first" == "$expected" ]]; then
19 +    echo "ok   $name"
20 +  else
21 +    echo "FAIL $name: expected '$expected', got '$first'"
22 +    failures=$((failures + 1))
23 +  fi
24 +}
25 +
26 +fenced=$(cat <<'EOF'
27 +Crash with a trailing quote.
28 +
29 +```c
30 +#include <stdio.h>
31 +int main(void) { puts("one"); return 0; }
32 +```
33 +
34 +Expected: no crash.
35 +EOF
36 +)
37 +expect_output "fenced block" "#include <stdio.h>" "$fenced"
38 +
39 +two_blocks=$(cat <<'EOF'
40 +```c
41 +#include <first.h>
42 +```
43 +```c
44 +#include <second.h>
45 +```
46 +EOF
47 +)
48 +expect_output "only the first block is used" "#include <first.h>" "$two_blocks"
49 +
50 +other_language=$(cat <<'EOF'
51 +```sh
52 +make test
53 +```
54 +```c
55 +#include <after-shell.h>
56 +```
57 +EOF
58 +)
59 +expect_output "other fences are skipped" "#include <after-shell.h>" "$other_language"
60 +
61 +expect_output "no reproducer" "NONE" "The parser crashes, please fix."
62 +expect_output "carriage returns" "#include <crlf.h>" $'```c\r\n#include <crlf.h>\r\n```\r\n'
63 +
64 +exit "$failures"
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (8) ===

--- R01 ---
file: .github/scripts/extract-reproducer.sh
lines: 21
header: Regex Pattern Too Restrictive
content:
The regex pattern on line 21 uses `[A-Za-z0-9._-]+` for the filename, which may not match all valid GitHub attachment filenames that could contain characters like `+`, `(`, `)`, or other special characters. This could cause the script to fail to extract valid reproducer attachments.

--- R02 ---
file: .github/scripts/extract-reproducer.sh
lines: 21
header: Incorrect URL Pattern
content:
The regex pattern on line 21 hardcodes 'user-attachments' which won't match actual GitHub attachment URLs. GitHub uses a different URL structure for attachments, causing the fallback to fail when no fenced code block exists.

--- R03 ---
file: .github/workflows/issue-triage.yml
lines: 75
header: Branch Already Exists
content:
`git checkout -b "triage/$ISSUE_NUMBER"` fails if the branch already exists. If a maintainer re-adds the `needs-repro` label to an issue that was previously triaged (e.g., after a fix is attempted and the label is re-applied), the publish step will fail with `fatal: A branch named 'triage/<N>' already exists`, and the crash log will not be pushed. Use `git checkout -B` to force-reset the branch to the current commit.

--- R04 ---
file: .github/workflows/issue-triage.yml
lines: 61
header: Possible Bug
content:
The `reproduce` job does not handle the case where the reproducer compilation fails. This could lead to the job failing silently without providing feedback to the issue.

--- R05 ---
file: .github/workflows/issue-triage.yml
lines: 80
header: Token Exposure in Command
content:
The TRIAGE_BOT_TOKEN is embedded directly in the git push URL on line 80, which could expose the token in logs, error messages, or command history. GitHub Actions logs may capture and display this command, leaking the secret.

--- R06 ---
file: .github/workflows/issue-triage.yml
lines: 48-49
header: Token exposed to arbitrary code
content:
`TRIAGE_BOT_TOKEN` is set in the job-level `env`, so it is inherited by every step in the `reproduce` job, including the "Run the reproducer" step that executes user-supplied C code. A malicious issue reporter can write a reproducer that calls `getenv("TRIAGE_BOT_TOKEN")` and exfiltrates it (e.g. via a DNS lookup or HTTP request) within the 20-second window. The token should be scoped to only the "Publish the crash log" step, where it is actually used.

--- R07 ---
file: .github/scripts/extract-reproducer.sh
lines: 11-16
header: Possible Bug
content:
The script does not handle the case where the fenced C block contains leading or trailing whitespace correctly. This could lead to incorrect extraction of the reproducer code.

--- R08 ---
file: .github/workflows/issue-triage.yml
lines: 80
header: Branch Push Failure
content:
The git push command on line 80 doesn't handle the case where the branch `triage/$ISSUE_NUMBER` already exists. If the `needs-repro` label is removed and added again to the same issue, or if a previous workflow run created the branch, the push will fail with an error.

=== END OF REMARKS ===
