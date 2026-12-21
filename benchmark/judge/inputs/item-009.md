# Judge input item-009

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-009.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (20) ===

--- R01 ---
file: .github/workflows/issue-triage.yml
lines: 61
header: Missed UB
content:
UndefinedBehaviorSanitizer by default prints the error and continues, leaving the exit status unchanged. A reproducer that triggers only undefined behaviour exits 0, is reported as running without a crash, is labelled `cannot-reproduce`, and its log is not published.

--- R02 ---
file: .github/workflows/issue-triage.yml
lines: 48-49
header: Token Exposure
content:
`TRIAGE_BOT_TOKEN` is set in the job-level `env`, so the compiled reproducer, which is code taken from the issue body, inherits it. A malicious reproducer can read it with `getenv` and send it out, or print it in an encoded form into the log that gets pushed. Set the token only on the publish step, and preferably run the untrusted binary in a separate job that has no secrets or write permissions, since a process on this self-hosted runner can also affect later steps.

--- R03 ---
file: .github/scripts/extract-reproducer.sh
lines: 20-22
header: Wrong Attachment
content:
The pattern does not require the filename to end at `.c`, so with `-o` it also matches a truncated prefix of `.csv` or `.cpp` links. If a report without a fenced block attaches `data.csv` before `repro.c`, which is likely for a CSV library, the script picks the nonexistent `data.c` URL and the download fails.

--- R04 ---
file: .github/workflows/issue-triage.yml
lines: 48-49
header: Token Exposure
content:
`TRIAGE_BOT_TOKEN` is set in the job-level `env`, so the program built from the issue body inherits it and can read it with `getenv`, send it elsewhere or print it into the log that gets pushed. Moving it to the publish step alone is not enough: the program can still write to `GITHUB_PATH`/`GITHUB_ENV` or tamper with the workspace and runner to capture it later. Run the reproducer in an isolated, ephemeral sandbox or job with no secrets, and publish from a separate job.

--- R05 ---
file: .github/workflows/issue-triage.yml
lines: 81-86
header: Silent Failure
content:
If extraction fails (no reproducer, or too large) or the reproducer does not compile, the job stops before this step. The reporter and maintainer get no comment on the issue, and `needs-repro` stays on it. Add a failure path, for example a step with `if: failure()` that comments and removes the label.

--- R06 ---
file: .github/workflows/issue-triage.yml
lines: 51-53
header: Persisted Credentials
content:
`actions/checkout` stores the job's `GITHUB_TOKEN` in `.git/config` by default. The untrusted reproducer runs in that workspace, so it can read a token with `contents: write` and `issues: write` and use it to push to the repository.

--- R07 ---
file: .github/workflows/issue-triage.yml
lines: 68-70
header: Secret Exposure
content:
The "Publish the crash log" step (line 70-80) needs `TRIAGE_BOT_TOKEN` but it is currently inherited from the job-level env. After moving the token out of the job-level env (to fix the exposure to the reproducer step), add it as a step-level `env` on this step so the `git push` still works.

--- R08 ---
file: .github/workflows/issue-triage.yml
lines: 48-49
header: Secret Exposure
content:
`TRIAGE_BOT_TOKEN` is declared in the job-level `env:`, so it is exported to every step, including
"Build the reproducer" and "Run the reproducer". The untrusted reproducer binary can simply read the
environment (or `/proc/self/environ`) and exfiltrate a token that has `contents: write` on the
repository. Scope the token to the single step that needs it.

--- R09 ---
file: .github/workflows/issue-triage.yml
lines: 48-49
header: Secret Exposure
content:
`TRIAGE_BOT_TOKEN` is set at the job level (line 49), making it available in the environment of every step in the `reproduce` job, including the "Run the reproducer" step where untrusted C code from an issue body is executed. A malicious reproducer can call `getenv("TRIAGE_BOT_TOKEN")` and exfiltrate the token, then use it to push arbitrary code to the repository. Move the token to only the "Publish the crash log" step where it is actually used.

--- R10 ---
file: .github/workflows/issue-triage.yml
lines: 62-67
header: Untrusted Code Execution
content:
The `reproduce` job compiles and runs C code taken verbatim from an issue body on a self-hosted
runner (`runs-on: [self-hosted, linux, build]`). Any issue author controls that body, so this is
arbitrary code execution on shared infrastructure: the process inherits the runner's network access,
the checked-out repository, `ACTIONS_RUNTIME_TOKEN`, and can plant persistence for later jobs. There
is no container, no `--network none`, and no resource limits — `timeout 20` bounds wall time only, so
the reproducer can still fill the runner's disk or memory within those seconds. Run the build and the
reproducer inside an isolated, network-less container (or on an ephemeral runner) rather than directly
on the long-lived build runner.

--- R11 ---
file: .github/workflows/issue-triage.yml
lines: 81-86
header: Missing Failure Path
content:
The comment step only runs when every earlier step succeeded. If the extractor finds no reproducer
(`extract-reproducer.sh` exits 1), or `make static` / the sanitizer compile fails, the job stops and
the reporter gets nothing while `needs-repro` stays on the issue forever. Add `if: always()` (and
`!cancelled()`) to the comment step and report the build/extraction failure as its own outcome, or
clear `needs-repro` in a final step that always runs.

--- R12 ---
file: .github/workflows/issue-triage.yml
lines: 80
header: Rerun Failure
content:
If a maintainer adds `needs-repro` again to an issue that already reproduced, `triage/<number>` already exists on the remote. The new commit is based on the checked-out main branch rather than on that branch, so the push is rejected as non-fast-forward. The comment and label steps are then skipped.

--- R13 ---
file: .github/workflows/issue-triage.yml
lines: 51-53
header: Persisted Credentials
content:
`actions/checkout` by default stores the job's `GITHUB_TOKEN` in the git configuration, and this job grants it `contents: write` and `issues: write`. The untrusted reproducer runs afterwards and can read it, then modify the repository. The stored authorization header also takes precedence over the token in the later push URL, so that push does not actually use `TRIAGE_BOT_TOKEN`.

--- R14 ---
file: .github/workflows/issue-triage.yml
lines: 59
header: Uninstrumented Library
content:
Unless the `static` target adds sanitizer flags itself, `libfastcsv.a` is built without them and only `repro.c` is instrumented. Many out-of-bounds accesses and undefined behaviour inside the parser then go undetected, so real bugs can be labelled `cannot-reproduce`.

--- R15 ---
file: .github/workflows/issue-triage.yml
lines: 95
header: Silent Failure
content:
If extraction finds no reproducer, or the program does not compile or link, the job stops before the comment step. The reporter gets no feedback on the issue and `needs-repro` stays on it.

--- R16 ---
file: .github/workflows/issue-triage.yml
lines: 80
header: Token In URL
content:
Embedding `TRIAGE_BOT_TOKEN` in the push URL puts the secret in the process command line, where it is
visible to any other process on the runner (including the reproducer started earlier in the same job)
via `ps`/`/proc/<pid>/cmdline`, and git can echo the URL in error output that lands in the job log.
Pass the credential out of band instead, e.g. through a credential helper or `GH_TOKEN`-based auth.

--- R17 ---
file: .github/workflows/issue-triage.yml
lines: 80
header: Rerun Failure
content:
If `needs-repro` is added again to an issue that already has a `triage/<number>` branch, the new commit does not descend from it and the push is rejected as non-fast-forward. The comment step is then skipped and the label is not swapped.

--- R18 ---
file: .github/workflows/issue-triage.yml
lines: 75
header: Possible Bug
content:
`git checkout -b triage/<issue>` fails if that branch already exists locally or on the remote, which
happens the second time `needs-repro` is applied to the same issue. The step then aborts, so no crash
log is published and the "Comment the result" step never runs, leaving the issue stuck on
`needs-repro` with no feedback. Use `checkout -B` and a `--force-with-lease` push (or a unique branch
name) so re-triaging an issue works.

--- R19 ---
file: .github/workflows/issue-triage.yml
lines: 59
header: Uninstrumented Library
content:
The library is built by plain `make static`, and the sanitizer flags are applied only when compiling `repro.c` and linking. Unless the Makefile adds them itself, memory errors and undefined behaviour inside the library go largely undetected, so real bugs can be labelled `cannot-reproduce`.

--- R20 ---
file: .github/workflows/issue-triage.yml
lines: 61
header: Missed UB
content:
By default UBSan prints a diagnostic and continues, so a reproducer that triggers only undefined behaviour still exits with status 0. It is then reported as `cannot-reproduce` and its log is not published.

=== END OF REMARKS ===
