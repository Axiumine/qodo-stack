# Judge input item-279

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-279.json. Use only this file and the rubric.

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

@@ -0,0 +1,15 @@
__new hunk__
1 +backend:
2 +  - changed-files:
3 +      - any-glob-to-any-file: ['src/**', 'package.json', 'package-lock.json']
4 +frontend:
5 +  - changed-files:
6 +      - any-glob-to-any-file: ['web/**']
7 +docs:
8 +  - changed-files:
9 +      - any-glob-to-any-file: ['docs/**', '**/*.md']
10 +ci:
11 +  - changed-files:
12 +      - any-glob-to-any-file: ['.github/**']
13 +tests:
14 +  - changed-files:
15 +      - any-glob-to-any-file: ['**/*.test.ts', 'test/**']


## File: '.github/workflows/ci.yml'

@@ -1,16 +1,43 @@ 
__new hunk__
1  name: ci
2 +
3  on:
4    pull_request:
5    push:
6      branches: [main]
7 +
8 +concurrency:
9 +  group: ci-${{ github.workflow }}-${{ github.ref }}
10 +  cancel-in-progress: ${{ github.event_name == 'pull_request' }}
11 +
12 +permissions:
13 +  contents: read
14 +
15  jobs:
16 +  unit:
17 +    name: test (node ${{ matrix.node }})
18      runs-on: ubuntu-latest
19 +    timeout-minutes: 15
20 +    strategy:
21 +      fail-fast: false
22 +      matrix:
23 +        node: [20, 22]
24      steps:
25        - uses: actions/checkout@v4
26 +        with:
27 +          persist-credentials: false
28        - uses: actions/setup-node@v4
29          with:
30 +          node-version: ${{ matrix.node }}
31            cache: npm
32 +      - run: echo "testing on node ${{ matrix.node }}, run ${{ github.run_id }}"
33        - run: npm ci
34        - run: npm test
35 +
36 +  test:
37 +    needs: unit
38 +    if: ${{ !cancelled() }}
39 +    runs-on: ubuntu-latest
40 +    timeout-minutes: 5
41 +    steps:
42 +      - name: Both node versions passed
43 +        run: test "${{ needs.unit.result }}" = success
__old hunk__
 name: ci
 on:
   pull_request:
   push:
     branches: [main]
 jobs:
-  test:
     runs-on: ubuntu-latest
     steps:
       - uses: actions/checkout@v4
       - uses: actions/setup-node@v4
         with:
-          node-version: 22
           cache: npm
       - run: npm ci
       - run: npm test


## File: '.github/workflows/pr-labels.yml'

@@ -0,0 +1,82 @@
__new hunk__
1 +name: pr-labels
2 +
3 +on:
4 +  pull_request_target:
5 +    types: [opened, edited, reopened, synchronize]
6 +
7 +concurrency:
8 +  group: pr-labels-${{ github.event.pull_request.number }}
9 +  cancel-in-progress: false
10 +
11 +permissions:
12 +  contents: read
13 +  pull-requests: write
14 +
15 +jobs:
16 +  paths:
17 +    runs-on: ubuntu-latest
18 +    timeout-minutes: 5
19 +    steps:
20 +      - uses: actions/labeler@v5
21 +        with:
22 +          sync-labels: true
23 +
24 +  title:
25 +    needs: paths
26 +    if: ${{ !cancelled() }}
27 +    runs-on: ubuntu-latest
28 +    timeout-minutes: 5
29 +    env:
30 +      PR_TITLE: ${{ github.event.pull_request.title }}
31 +    steps:
32 +      - name: Work in progress label
33 +        uses: actions/github-script@v7
34 +        with:
35 +          script: |
36 +            const wip = /^\s*(\[wip\]|wip:|draft:)/i.test(process.env.PR_TITLE)
37 +            const { data } = await github.rest.issues.listLabelsOnIssue({ ...context.repo, issue_number: context.issue.number })
38 +            const labels = data.map((label) => label.name)
39 +            const has = labels.includes('wip')
40 +            if (wip && !has) {
41 +              await github.rest.issues.addLabels({ ...context.repo, issue_number: context.issue.number, labels: ['wip'] })
42 +            } else if (!wip && has) {
43 +              await github.rest.issues.removeLabel({ ...context.repo, issue_number: context.issue.number, name: 'wip' })
44 +            }
45 +
46 +  size:
47 +    needs: title
48 +    if: ${{ !cancelled() }}
49 +    runs-on: ubuntu-latest
50 +    timeout-minutes: 5
51 +    continue-on-error: true
52 +    env:
53 +      ADDITIONS: ${{ github.event.pull_request.additions }}
54 +      DELETIONS: ${{ github.event.pull_request.deletions }}
55 +    steps:
56 +      - name: Size label
57 +        uses: actions/github-script@v7
58 +        with:
59 +          script: |
60 +            const total = Number(process.env.ADDITIONS) + Number(process.env.DELETIONS)
61 +            const wanted = total < 30 ? 'size/S' : total < 300 ? 'size/M' : 'size/L'
62 +            const { data } = await github.rest.issues.listLabelsOnIssue({ ...context.repo, issue_number: context.issue.number })
63 +            const current = data.map((label) => label.name)
64 +            for (const name of current.filter((n) => n.startsWith('size/') && n !== wanted)) {
65 +              await github.rest.issues.removeLabel({ ...context.repo, issue_number: context.issue.number, name })
66 +            }
67 +            if (!current.includes(wanted)) {
68 +              await github.rest.issues.addLabels({ ...context.repo, issue_number: context.issue.number, labels: [wanted] })
69 +            }
70 +
71 +  welcome:
72 +    needs: [paths, title]
73 +    if: github.event.action == 'opened'
74 +    runs-on: ubuntu-latest
75 +    timeout-minutes: 5
76 +    steps:
77 +      - name: Welcome comment
78 +        env:
79 +          GH_TOKEN: ${{ github.token }}
80 +        run: |
81 +          gh pr comment ${{ github.event.pull_request.number }} --repo "$GITHUB_REPOSITORY" \
82 +            --body "Thanks for the pull request. Labels are set by the [pr-labels run](${{ github.server_url }}/${{ github.repository }}/actions/runs/${{ github.run_id }})."


## File: '.github/workflows/stale.yml'

@@ -0,0 +1,25 @@
__new hunk__
1 +name: stale
2 +
3 +on:
4 +  schedule:
5 +    - cron: '17 4 * * *'
6 +  workflow_dispatch:
7 +
8 +permissions:
9 +  issues: write
10 +  pull-requests: write
11 +
12 +jobs:
13 +  stale:
14 +    runs-on: ubuntu-latest
15 +    timeout-minutes: 10
16 +    steps:
17 +      - uses: actions/stale@v9
18 +        with:
19 +          days-before-stale: 45
20 +          days-before-close: 14
21 +          days-before-issue-stale: -1
22 +          days-before-issue-close: -1
23 +          stale-pr-label: stale
24 +          exempt-pr-labels: wip,keep-open
25 +          operations-per-run: 200


## File: 'docs/ci.md'

@@ -1,3 +1,24 @@
__new hunk__
1  # Continuous integration
2  
3 +`ci.yml` runs the unit tests on node 20 and 22 for every pull request and every push to `main`; the check named
4 +`test`, which branch protection requires, passes only when both versions pass. A newer push to
5 +the same pull request cancels the run that is still going; a run that has started on `main` is allowed to finish.
6 +
7 +## Pull request labels
8 +
9 +`pr-labels.yml` keeps these labels up to date whenever a pull request is opened, edited, reopened or pushed to:
10 +
11 +| Label | Set when |
12 +|---|---|
13 +| `backend`, `frontend`, `docs`, `ci`, `tests` | the pull request changes files that match `.github/labeler.yml` |
14 +| `wip` | the title starts with `[WIP]`, `WIP:` or `Draft:` |
15 +| `size/S`, `size/M`, `size/L` | fewer than 30, fewer than 300, or at least 300 changed lines |
16 +
17 +A pull request that is opened also gets one short welcome comment. The size label is cosmetic: if setting it fails,
18 +the workflow run still succeeds. The three label jobs run one after the other (paths, title, size): the path labeler
19 +writes the whole label set at once and would otherwise drop a label that another job had just added.
20 +
21 +## Stale pull requests
22 +
23 +`stale.yml` runs every night. A pull request without activity for 45 days is marked `stale` and closed after another
24 +14 days. Pull requests labelled `wip` or `keep-open` are skipped. Issues are never marked or closed.
__old hunk__
 # Continuous integration
 
-`ci.yml` runs the unit tests on every pull request and on every push to `main`.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (1) ===

--- R01 ---
file: .github/workflows/pr-labels.yml
lines: 40-44
header: Possible Bug
content:
`issues.addLabels` returns HTTP 404 when the label does not already exist in the repository, and nothing in this PR creates the `wip` or `size/*` labels. On a repository where `wip` has not been created, the `title` job fails on every PR whose title matches the WIP pattern; since `welcome` requires `title` to succeed, the welcome comment is then silently skipped and the run is reported as failed. The `size` job hits the same 404 but hides it behind `continue-on-error: true`, so size labels would never be applied and the misconfiguration would go unnoticed. Creating the labels on demand (or pre-creating them and documenting that requirement) avoids both failure modes.

=== END OF REMARKS ===
