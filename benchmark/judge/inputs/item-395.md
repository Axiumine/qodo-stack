# Judge input item-395

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-395.json. Use only this file and the rubric.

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


## File: 'docs/releasing.md'

@@ -1,3 +1,31 @@
__new hunk__
1  # Releasing
2  
3 +1. Set the new version in `package.json` and merge it to `main`.
4 +2. Tag the merge commit `vX.Y.Z` (the same version, three numbers, nothing else) and push the tag.
5 +
6 +`release.yml` then runs four jobs:
7 +
8 +| Job | What it does |
9 +|---|---|
10 +| `verify` | checks the tag against `package.json` with `scripts/check-tag-version.sh`, runs the tests and the build |
11 +| `publish` | runs in the `npm-publish` environment (its protection rules apply), builds again and publishes with provenance |
12 +| `release` | creates the GitHub release with generated notes |
13 +| `notify` | posts the result of the three jobs above to the release channel, also when one of them failed |
14 +
15 +Only one release runs at a time: a second tag waits for the first one instead of cancelling it. GitHub keeps
16 +only one waiting run per concurrency group, so a third tag pushed while the second is still waiting cancels the
17 +waiting run; push release tags one at a time, or re-run the cancelled release once the queue is free.
18 +
19 +## Secrets
20 +
21 +`NPM_TOKEN` is only exposed to the publish step. `RELEASE_WEBHOOK` is only exposed to the notify step. If the
22 +notification cannot be sent, the workflow run is still green.
23 +
24 +Repository setup: an environment named `npm-publish` (Settings, Environments; add the required reviewers there)
25 +holding the secret `NPM_TOKEN`, an npm automation token, and a repository secret `RELEASE_WEBHOOK` with the URL of
26 +the release channel's incoming webhook.
27 +
28 +## Checking the tag locally
29 +
30 +    bash scripts/check-tag-version.sh v1.4.2
31 +    bash scripts/check-tag-version.test.sh
__old hunk__
 # Releasing
 
-Create a tag `vX.Y.Z` on `main`. The release workflow publishes the package.


## File: 'scripts/check-tag-version.sh'

@@ -0,0 +1,19 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Fail unless a release tag such as v1.4.2 is well formed and equals the version in package.json.
3 +#   check-tag-version.sh <tag> [package.json]
4 +set -euo pipefail
5 +
6 +tag="${1:?usage: check-tag-version.sh <tag> [package.json]}"
7 +file="${2:-package.json}"
8 +
9 +if [[ ! $tag =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
10 +  echo "not a release tag: $tag" >&2
11 +  exit 1
12 +fi
13 +
14 +version="$(jq -r '.version' "$file")"
15 +if [ "$version" != "${tag#v}" ]; then
16 +  echo "tag $tag does not match version $version in $file" >&2
17 +  exit 1
18 +fi
19 +echo "tag $tag matches $file"


## File: 'scripts/check-tag-version.test.sh'

@@ -0,0 +1,23 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Tests for check-tag-version.sh with a throw-away package.json.
3 +set -euo pipefail
4 +
5 +here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
6 +work="$(mktemp -d)"
7 +trap 'rm -rf -- "${work:?}"' EXIT
8 +printf '{"name": "acme-widgets", "version": "1.4.2"}\n' > "$work/package.json"
9 +
10 +fail() {
11 +  echo "FAIL: $*" >&2
12 +  exit 1
13 +}
14 +
15 +check() {
16 +  bash "$here/check-tag-version.sh" "$1" "$work/package.json" > /dev/null 2>&1
17 +}
18 +
19 +check v1.4.2 || fail "the matching tag was rejected"
20 +for tag in v1.4.3 1.4.2 v1.4 v1.4.2-rc.1 "v1.4.2 " 'v1.4.2; echo hi' v1.4.2.1 ""; do
21 +  if check "$tag"; then fail "tag '$tag' was accepted"; fi
22 +done
23 +echo "ok"


## File: 'package.json'

@@ -1,8 +1,19 @@ 
__new hunk__
1  {
2    "name": "acme-widgets",
3    "version": "1.4.2",
4    "main": "dist/index.js",
5 +  "files": ["dist"],
6 +  "repository": {
7 +    "type": "git",
8 +    "url": "git+https://github.com/example-org/acme-widgets.git"
9 +  },
10 +  "publishConfig": {
11 +    "access": "public"
12 +  },
13 +  "engines": {
14 +    "node": ">=20"
15 +  },
16    "scripts": {
17      "build": "tsc -p tsconfig.build.json",
18      "test": "vitest run"
19    }


## File: '.github/workflows/release.yml'

@@ -0,0 +1,91 @@
__new hunk__
1 +name: release
2 +
3 +on:
4 +  push:
5 +    tags: ['v[0-9]+.[0-9]+.[0-9]+']
6 +
7 +concurrency:
8 +  group: release
9 +  cancel-in-progress: false
10 +
11 +permissions:
12 +  contents: read
13 +
14 +jobs:
15 +  verify:
16 +    runs-on: ubuntu-latest
17 +    timeout-minutes: 15
18 +    steps:
19 +      - uses: actions/checkout@v4
20 +        with:
21 +          persist-credentials: false
22 +      - name: Tag matches package.json
23 +        run: bash scripts/check-tag-version.sh "$GITHUB_REF_NAME"
24 +      - uses: actions/setup-node@v4
25 +        with:
26 +          node-version: 22
27 +          cache: npm
28 +      - run: npm ci
29 +      - run: npm test
30 +      - run: npm run build
31 +
32 +  publish:
33 +    needs: verify
34 +    runs-on: ubuntu-latest
35 +    timeout-minutes: 15
36 +    environment: npm-publish
37 +    permissions:
38 +      contents: read
39 +      id-token: write
40 +    steps:
41 +      - uses: actions/checkout@v4
42 +        with:
43 +          persist-credentials: false
44 +      - uses: actions/setup-node@v4
45 +        with:
46 +          node-version: 22
47 +          registry-url: https://registry.npmjs.org
48 +          cache: npm
49 +      - run: npm ci
50 +      - run: npm run build
51 +      - run: echo "Releasing ${{ github.sha }} from run ${{ github.run_id }}" >> "$GITHUB_STEP_SUMMARY"
52 +      - name: Publish
53 +        env:
54 +          NODE_AUTH_TOKEN: ${{ secrets.NPM_TOKEN }}
55 +        run: npm publish --provenance
56 +      - name: Wait until the version is visible
57 +        env:
58 +          TAG: ${{ github.ref_name }}
59 +        run: |
60 +          version="${TAG#v}"
61 +          curl -fsS --retry 5 --retry-delay 5 --retry-all-errors -o /dev/null "https://registry.npmjs.org/acme-widgets/${version}"
62 +
63 +  release:
64 +    needs: publish
65 +    runs-on: ubuntu-latest
66 +    timeout-minutes: 5
67 +    permissions:
68 +      contents: write
69 +    steps:
70 +      - name: Create the GitHub release
71 +        env:
72 +          GH_TOKEN: ${{ github.token }}
73 +        run: gh release create "$GITHUB_REF_NAME" --repo "$GITHUB_REPOSITORY" --generate-notes --verify-tag
74 +
75 +  notify:
76 +    needs: [verify, publish, release]
77 +    if: always()
78 +    runs-on: ubuntu-latest
79 +    timeout-minutes: 5
80 +    continue-on-error: true
81 +    steps:
82 +      - name: Post the result
83 +        env:
84 +          WEBHOOK_URL: ${{ secrets.RELEASE_WEBHOOK }}
85 +          TAG: ${{ github.ref_name }}
86 +          VERIFY: ${{ needs.verify.result }}
87 +          PUBLISH: ${{ needs.publish.result }}
88 +          RELEASE: ${{ needs.release.result }}
89 +        run: |
90 +          jq -n --arg text "Release $TAG: verify $VERIFY, publish $PUBLISH, release $RELEASE" '{text: $text}' |
91 +            curl -fsS -X POST -H 'Content-Type: application/json' --data @- --url "$WEBHOOK_URL"
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: .github/workflows/release.yml
lines: 22-23
header: Missing Branch Check
content:
The workflow triggers on any tag matching the pattern, regardless of which branch or commit it points at, and nothing in `verify` checks that the tagged commit is on `main`. A tag pushed from a feature branch (or a tag accidentally placed on an unreviewed commit) will pass verification and publish that code to npm, even though `docs/releasing.md` states releases must come from a merge commit on `main`.

--- R02 ---
file: .github/workflows/release.yml
lines: 52-55
header: Non-idempotent Publish
content:
The publish job can end up red after `npm publish` already succeeded: the "Wait until the version is visible" step only retries for about 25 seconds, and npm registry propagation is often slower than that. When that happens the `release` job is skipped and re-running the workflow fails at `npm publish` with E409 ("cannot publish over previously published version"), so the GitHub release can never be created for that tag without manual intervention. Guarding the publish on the version already existing in the registry makes a re-run safe.

--- R03 ---
file: .github/workflows/release.yml
lines: 28-30
header: Test Not Run In CI
content:
`scripts/check-tag-version.test.sh` is only run manually per the docs; `npm test` runs vitest and the `verify` job never invokes it, so regressions in `check-tag-version.sh` (the script that gates every release) go unnoticed until a bad tag is published.

--- R04 ---
file: .github/workflows/release.yml
lines: 56-61
header: Hardcoded Package Name
content:
The registry poll URL hardcodes `acme-widgets` instead of reading the name from `package.json`. If the package is renamed or moved to a scope, this step keeps polling the old (or a nonexistent) URL and fails the publish job after the tarball was already uploaded; for scoped names the URL would also need the `/` encoded as `%2f`.

=== END OF REMARKS ===
