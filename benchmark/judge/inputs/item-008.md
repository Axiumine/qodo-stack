# Judge input item-008

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-008.json. Use only this file and the rubric.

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


## File: '.github/labeler.yml'

@@ -1,9 +1,15 @@ 
__new hunk__
1  backend:
2 +  - changed-files:
3 +      - any-glob-to-any-file: 'src/**'
4  mobile:
5 +  - changed-files:
6 +      - any-glob-to-any-file: 'apps/mobile/**'
7  ci:
8 +  - changed-files:
9 +      - any-glob-to-any-file: '.github/**'
10  docs:
11 +  - changed-files:
12 +      - any-glob-to-any-file: ['docs/**', '*.md']
13 +tests:
14 +  - changed-files:
15 +      - any-glob-to-any-file: ['**/*.test.ts', '**/*.test.tsx', '**/*.test.js']
__old hunk__
 backend:
-  - src/**
 mobile:
-  - apps/mobile/**
 ci:
-  - .github/**
 docs:
-  - docs/**
-  - '*.md'


## File: '.github/workflows/lint.yml'

@@ -3,16 +3,25 @@ 
__new hunk__
3  on:
4    pull_request:
5    push:
6      branches: [main]
7  
8 +permissions:
9 +  contents: read
10 +
11 +concurrency:
12 +  group: lint-${{ github.ref }}
13 +  cancel-in-progress: true
14 +
15  jobs:
16    lint:
17      runs-on: ubuntu-latest
18 +    timeout-minutes: 10
19      steps:
20 +      - uses: actions/checkout@v4
21 +      - uses: actions/setup-node@v4
22          with:
23 +          node-version: 22
24            cache: npm
25        - run: npm ci
26 +      - run: npm run lint -- --max-warnings=0
27 +      - run: node --test .github/scripts/triage.test.js
__old hunk__
 on:
   pull_request:
   push:
     branches: [main]
 
 jobs:
   lint:
     runs-on: ubuntu-latest
     steps:
-      - uses: actions/checkout@v3
-      - uses: actions/setup-node@v3
         with:
-          node-version: 20
           cache: npm
       - run: npm ci
-      - run: npm run lint


## File: '.github/workflows/pr-triage.yml'

@@ -1,17 +1,67 @@ 
__new hunk__
1  name: PR triage
2  
3  on:
4    pull_request:
5 +    types: [opened, edited, synchronize, reopened]
6 +
7 +concurrency:
8 +  group: pr-triage-${{ github.event.pull_request.number }}
9 +  cancel-in-progress: true
10  
11  permissions:
12    contents: read
13    pull-requests: write
14  
15  jobs:
16 +  triage:
17      runs-on: ubuntu-latest
18 +    timeout-minutes: 5
19      steps:
20 +      - uses: actions/checkout@v4
21 +
22 +      - name: Check branch name
23 +        env:
24 +          HEAD_REF: ${{ github.head_ref }}
25 +        run: |
26 +          if [[ ! "$HEAD_REF" =~ ^(feat|fix|chore|docs|refactor)/[a-z0-9._-]+$ ]]; then
27 +            echo "::warning title=Branch name::'$HEAD_REF' does not follow type/slug"
28 +          fi
29 +
30 +      - name: Label by changed paths
31 +        uses: actions/labeler@v5
32          with:
33            repo-token: ${{ secrets.GITHUB_TOKEN }}
34 +          sync-labels: true
35 +
36 +      - name: Label by title
37 +        id: classify
38 +        uses: actions/github-script@v7
39 +        with:
40 +          script: |
41 +            const title = "${{ github.event.pull_request.title }}"
42 +            const { classify, isBreaking } = require('./.github/scripts/triage.js')
43 +            const kind = classify(title)
44 +            core.setOutput('kind', kind)
45 +            const labels = []
46 +            if (kind !== 'unknown') {
47 +              labels.push(`type:${kind}`)
48 +            }
49 +            if (isBreaking(title)) {
50 +              labels.push('breaking')
51 +            }
52 +            if (labels.length > 0) {
53 +              await github.rest.issues.addLabels({
54 +                owner: context.repo.owner,
55 +                repo: context.repo.repo,
56 +                issue_number: context.payload.pull_request.number,
57 +                labels,
58 +              })
59 +            }
60 +
61 +      - name: Size report
62 +        env:
63 +          ADDITIONS: ${{ github.event.pull_request.additions }}
64 +          DELETIONS: ${{ github.event.pull_request.deletions }}
65 +          KIND: ${{ steps.classify.outputs.kind }}
66 +        run: |
67 +          echo "type: $KIND, changed lines: $((ADDITIONS + DELETIONS))" >> "$GITHUB_STEP_SUMMARY"
__old hunk__
 name: PR triage
 
 on:
   pull_request:
-    types: [opened, synchronize]
 
 permissions:
   contents: read
   pull-requests: write
 
 jobs:
-  label:
     runs-on: ubuntu-latest
     steps:
-      - uses: actions/labeler@v4
         with:
           repo-token: ${{ secrets.GITHUB_TOKEN }}


## File: '.github/scripts/triage.js'

@@ -0,0 +1,15 @@
__new hunk__
1 +'use strict'
2 +
3 +const CONVENTIONAL = /^(feat|fix|docs|chore|refactor|test|ci|perf)(\([^)]+\))?(!)?: .+/
4 +
5 +function classify(title) {
6 +  const match = CONVENTIONAL.exec(String(title).trim())
7 +  return match ? match[1] : 'unknown'
8 +}
9 +
10 +function isBreaking(title) {
11 +  const match = CONVENTIONAL.exec(String(title).trim())
12 +  return Boolean(match && match[3])
13 +}
14 +
15 +module.exports = { classify, isBreaking }


## File: '.github/scripts/triage.test.js'

@@ -0,0 +1,23 @@
__new hunk__
1 +'use strict'
2 +
3 +const test = require('node:test')
4 +const assert = require('node:assert/strict')
5 +const { classify, isBreaking } = require('./triage.js')
6 +
7 +test('classify reads the conventional commit type', () => {
8 +  assert.equal(classify('feat(api): add webhook retries'), 'feat')
9 +  assert.equal(classify('fix: handle empty cart'), 'fix')
10 +  assert.equal(classify('  docs(readme): explain deploys  '), 'docs')
11 +})
12 +
13 +test('classify returns unknown for other titles', () => {
14 +  assert.equal(classify('Update stuff'), 'unknown')
15 +  assert.equal(classify('feat add things'), 'unknown')
16 +  assert.equal(classify(''), 'unknown')
17 +})
18 +
19 +test('isBreaking looks for the bang', () => {
20 +  assert.equal(isBreaking('feat(api)!: drop v1 routes'), true)
21 +  assert.equal(isBreaking('feat(api): add v2 routes'), false)
22 +  assert.equal(isBreaking('not conventional!'), false)
23 +})
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (12) ===

--- R01 ---
file: .github/workflows/pr-triage.yml
lines: 41-42
header: Script Injection
content:
The PR title is interpolated directly into the `github-script` source as a double-quoted string literal. The title is fully attacker-controlled (anyone who can open or edit a PR), so a title containing a `"` plus JavaScript (e.g. `feat: x"; require('child_process').execSync('curl ...'); "`) executes arbitrary code in the job with the workflow token, which here has `pull-requests: write` (and could be used to add/remove labels or, via a follow-up step, exfiltrate the token). Read the value from the payload instead of templating it into the script.

--- R02 ---
file: .github/workflows/pr-triage.yml
lines: 34
header: sync-labels strips manual labels
content:
sync-labels: true makes the labeler remove any label not matched by the labeler.yml rules. This includes labels added by the title step (type:*, breaking) on prior runs and any manually applied labels (e.g. needs-review, bug). On the next synchronize event the labeler removes them before the title step re-adds its own, and if the title step fails the labels are lost. Consider dropping sync-labels or scoping it.

--- R03 ---
file: .github/workflows/pr-triage.yml
lines: 26
header: Inconsistent Types
content:
The branch-name check only allows `feat|fix|chore|docs|refactor`, while `triage.js` accepts `test`, `ci` and `perf` as valid conventional types. A perfectly valid branch such as `perf/latency` or `ci/cache` will emit a spurious "does not follow type/slug" warning on every PR. Align the two lists.

--- R04 ---
file: .github/workflows/pr-triage.yml
lines: 67
header: Unsafe arithmetic on empty values
content:
"$((ADDITIONS + DELETIONS))" fails with a bash syntax error if additions/deletions are empty (e.g. unexpected event payloads), failing the step. Default them, e.g. "$(( ${ADDITIONS:-0} + ${DELETIONS:-0} ))".

--- R05 ---
file: .github/workflows/pr-triage.yml
lines: 41
header: Script injection via PR title
content:
The PR title is interpolated directly into the github-script source with "${{ github.event.pull_request.title }}". PR titles are attacker-controlled (anyone can open a PR), so a title containing a double quote or template syntax can break out of the string literal and execute arbitrary code in the workflow with pull-requests: write and contents: read. Use an env var instead and read it via process.env.

--- R06 ---
file: .github/workflows/pr-triage.yml
lines: 38-41
header: Script Injection
content:
The PR title is expanded with `${{ }}` directly into the `github-script` source. A title containing `"` can break out of the string and run arbitrary JavaScript with the job's token, which has `pull-requests: write`. An ordinary title with quotes, such as `fix: handle "empty" cart`, also makes the step fail with a syntax error. Pass the title through `env` and read it from `process.env`.

--- R07 ---
file: .github/workflows/pr-triage.yml
lines: 52-59
header: Stale Labels
content:
Title-derived labels are only added, never removed, although the workflow now reruns on `edited`. Retitling `feat!: x` to `fix: x` leaves `type:feat` and `breaking` on the PR alongside `type:fix`. `sync-labels` does not clean these up, since they are not defined in `labeler.yml`.

--- R08 ---
file: .github/workflows/pr-triage.yml
lines: 41
header: Script Injection
content:
The PR title is expanded by `${{ }}` directly into the JavaScript source before it runs. A title containing `"` can break out of the string and execute arbitrary code in the runner with the job's token. Even an ordinary title such as `fix: handle "empty" cart` causes a `SyntaxError` and fails the job. Read the title from the event payload instead.

--- R09 ---
file: .github/scripts/triage.js
lines: 5-7
header: Missing Null/Undefined Handling
content:
The classify function uses String(title).trim() which converts null/undefined to the strings 'null'/'undefined' instead of returning 'unknown'. While this doesn't cause a crash, it's semantically incorrect - null/undefined titles should return 'unknown' rather than being processed as strings.

--- R10 ---
file: .github/workflows/pr-triage.yml
lines: 52-59
header: Stale Labels
content:
The workflow now reruns on `edited`, but this step only adds labels. Retitling a PR from `feat!: x` to `fix: x` leaves `type:feat` and `breaking` in place next to `type:fix`. `sync-labels` on the labeler step does not cover these title-based labels. Remove any existing `type:*` or `breaking` label that is no longer in `labels`, including when `labels` is empty.

--- R11 ---
file: .github/workflows/pr-triage.yml
lines: 26-28
header: Inconsistent Type Validation
content:
The branch name validation regex only allows types 'feat|fix|chore|docs|refactor', but the PR title classification in triage.js allows 'feat|fix|docs|chore|refactor|test|ci|perf'. This inconsistency means a branch like 'ci/setup-ci' would trigger a warning even though the PR title could be validly classified as 'ci'. The branch name validation should include all types that are valid for PR title classification.

--- R12 ---
file: .github/workflows/pr-triage.yml
lines: 41
header: Code Injection
content:
The PR title is interpolated directly into a JavaScript string literal via `${{ github.event.pull_request.title }}`. A maliciously crafted title (e.g. `feat: " + require('child_process').execSync('malicious') + "`) would break out of the string and execute arbitrary code in the CI runner. Use `context.payload.pull_request.title` instead, which is already available in the `github-script` action context and avoids shell/JS interpolation.

=== END OF REMARKS ===
