# Judge input item-256

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-256.json. Use only this file and the rubric.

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


## File: 'docs/previews.md'

@@ -0,0 +1,32 @@
__new hunk__
1 +# Pull request previews
2 +
3 +Every pull request from a branch of this repository gets a preview of the web app at
4 +`https://<PREVIEW_HOST>/pr-<number>/index.html`. The `preview` workflow builds the app with
5 +`PREVIEW_BASE=/pr-<number>/`, which `vite.config.ts` turns into Vite's `base`: every asset URL in the build starts
6 +with it, and the router uses it (`import.meta.env.BASE_URL`) as the prefix of its paths, so `/pr-<number>/orders`
7 +is the orders page of that preview. `dist/` is uploaded to `s3://<PREVIEW_BUCKET>/pr-<number>/`.
8 +
9 +The distribution serves the bucket's objects as they are, without a fallback page: always open a preview through
10 +its `index.html` address (the router then shows the start page) and navigate inside the app from there. Reloading
11 +a deeper page such as `/pr-<number>/orders` gives the distribution's 404. Production builds leave `PREVIEW_BASE`
12 +unset, so their base stays `/`.
13 +Each push replaces the preview, and files that are no longer built are removed from it. When the pull request is
14 +closed or merged, the preview is deleted. A newer event for the same pull request cancels a run that is still going,
15 +so a close always wins over an upload that has not finished.
16 +
17 +Pull requests from forks get no preview: the deploy and teardown jobs only run when the head repository is this
18 +repository, and the AWS role can only be assumed from those runs. Because the `pull_request` token of a fork run
19 +cannot comment, a separate `preview-comment` workflow (`pull_request_target`, no checkout, only
20 +`pull-requests: write`) posts one comment when a pull request is opened (and updates that same comment when it is reopened): the preview address for branches of this
21 +repository, a short explanation for forks.
22 +
23 +## Repository settings
24 +
25 +| Variable | Value |
26 +|---|---|
27 +| `PREVIEW_HOST` | host name of the CloudFront distribution in front of the bucket |
28 +| `PREVIEW_BUCKET` | bucket that holds the previews |
29 +| `PREVIEW_ROLE_ARN` | IAM role with `s3:ListBucket`, `s3:PutObject` and `s3:DeleteObject` on that bucket only, trusted through GitHub OIDC for the subject `repo:<owner>/<repository>:pull_request` only |
30 +| `AWS_REGION` | region of the bucket |
31 +
32 +No long-lived AWS keys are stored in the repository.


## File: 'src/router/index.ts'

@@ -1,11 +1,11 @@ 
__new hunk__
1  import { createRouter, createWebHistory } from 'vue-router'
2  import HomeView from '../views/HomeView.vue'
3  
4  export const router = createRouter({
5 +  history: createWebHistory(import.meta.env.BASE_URL),
6    routes: [
7 +    { path: '/', alias: '/index.html', name: 'home', component: HomeView },
8      { path: '/orders', name: 'orders', component: () => import('../views/OrdersView.vue') },
9      { path: '/orders/:id', name: 'order', component: () => import('../views/OrderView.vue'), props: true },
10      { path: '/:pathMatch(.*)*', name: 'not-found', component: () => import('../views/NotFoundView.vue') },
11    ],
__old hunk__
 import { createRouter, createWebHistory } from 'vue-router'
 import HomeView from '../views/HomeView.vue'
 
 export const router = createRouter({
-  history: createWebHistory(),
   routes: [
-    { path: '/', name: 'home', component: HomeView },
     { path: '/orders', name: 'orders', component: () => import('../views/OrdersView.vue') },
     { path: '/orders/:id', name: 'order', component: () => import('../views/OrderView.vue'), props: true },
     { path: '/:pathMatch(.*)*', name: 'not-found', component: () => import('../views/NotFoundView.vue') },
   ],


## File: 'vite.config.ts'

@@ -1,8 +1,14 @@ 
__new hunk__
1  import { defineConfig } from 'vite'
2  import vue from '@vitejs/plugin-vue'
3  
4 +const base = process.env.PREVIEW_BASE ?? '/'
5 +if (!/^\/(pr-[1-9][0-9]*\/)?$/.test(base)) {
6 +  throw new Error(`PREVIEW_BASE must be / or /pr-<number>/, got '${base}'`)
7 +}
8 +
9  export default defineConfig({
10 +  base,
11    plugins: [vue()],
12    build: {
13      outDir: 'dist',
14      sourcemap: true,


## File: '.github/workflows/preview-comment.yml'

@@ -0,0 +1,33 @@
__new hunk__
1 +name: preview-comment
2 +
3 +on:
4 +  pull_request_target:
5 +    types: [opened, reopened]
6 +
7 +permissions:
8 +  pull-requests: write
9 +
10 +jobs:
11 +  comment:
12 +    runs-on: ubuntu-latest
13 +    timeout-minutes: 5
14 +    steps:
15 +      - name: Comment with the preview address
16 +        uses: actions/github-script@v7
17 +        env:
18 +          PREVIEW_HOST: ${{ vars.PREVIEW_HOST }}
19 +        with:
20 +          script: |
21 +            const pr = context.payload.pull_request
22 +            const sameRepo = pr.head.repo !== null && pr.head.repo.full_name === `${context.repo.owner}/${context.repo.repo}`
23 +            const body = sameRepo
24 +              ? `The preview of this pull request will be at https://${process.env.PREVIEW_HOST}/pr-${pr.number}/index.html once the preview workflow has finished.`
25 +              : 'Previews are only built for branches of this repository, so this pull request from a fork gets none. A maintainer can push the branch to this repository to get one.'
26 +            const marker = '<!-- preview-comment -->'
27 +            const comments = await github.paginate(github.rest.issues.listComments, { ...context.repo, issue_number: pr.number, per_page: 100 })
28 +            const previous = comments.find((comment) => comment.user?.type === 'Bot' && comment.body?.includes(marker))
29 +            if (previous) {
30 +              await github.rest.issues.updateComment({ ...context.repo, comment_id: previous.id, body: `${marker}\n${body}` })
31 +            } else {
32 +              await github.rest.issues.createComment({ ...context.repo, issue_number: pr.number, body: `${marker}\n${body}` })
33 +            }


## File: '.github/workflows/preview.yml'

@@ -0,0 +1,59 @@
__new hunk__
1 +name: preview
2 +
3 +on:
4 +  pull_request:
5 +    types: [opened, synchronize, reopened, closed]
6 +
7 +permissions:
8 +  contents: read
9 +
10 +concurrency:
11 +  group: preview-${{ github.event.pull_request.number }}
12 +  cancel-in-progress: true
13 +
14 +jobs:
15 +  deploy:
16 +    if: github.event.action != 'closed' && github.event.pull_request.head.repo.full_name == github.repository
17 +    runs-on: ubuntu-latest
18 +    timeout-minutes: 15
19 +    permissions:
20 +      contents: read
21 +      id-token: write
22 +    steps:
23 +      - uses: actions/checkout@v4
24 +        with:
25 +          persist-credentials: false
26 +      - uses: actions/setup-node@v4
27 +        with:
28 +          node-version: 22
29 +          cache: npm
30 +      - run: npm ci
31 +      - name: Build
32 +        run: npm run build
33 +        env:
34 +          PREVIEW_BASE: /pr-${{ github.event.pull_request.number }}/
35 +      - uses: aws-actions/configure-aws-credentials@v4
36 +        with:
37 +          role-to-assume: ${{ vars.PREVIEW_ROLE_ARN }}
38 +          aws-region: ${{ vars.AWS_REGION }}
39 +      - name: Upload
40 +        env:
41 +          PREVIEW_BUCKET: ${{ vars.PREVIEW_BUCKET }}
42 +        run: bash scripts/preview.sh deploy ${{ github.event.pull_request.number }} dist
43 +
44 +  teardown:
45 +    if: github.event.action == 'closed' && github.event.pull_request.head.repo.full_name == github.repository
46 +    runs-on: ubuntu-latest
47 +    timeout-minutes: 10
48 +    permissions:
49 +      id-token: write
50 +    steps:
51 +      - uses: aws-actions/configure-aws-credentials@v4
52 +        with:
53 +          role-to-assume: ${{ vars.PREVIEW_ROLE_ARN }}
54 +          aws-region: ${{ vars.AWS_REGION }}
55 +      - name: Remove the preview
56 +        env:
57 +          PREVIEW_BUCKET: ${{ vars.PREVIEW_BUCKET }}
58 +          PR_NUMBER: ${{ github.event.pull_request.number }}
59 +        run: aws s3 rm "s3://${PREVIEW_BUCKET:?}/pr-${PR_NUMBER:?}/" --recursive --only-show-errors


## File: 'scripts/preview.sh'

@@ -0,0 +1,23 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Upload the built site of a pull request as its preview.
3 +#   usage: preview.sh deploy <pull request number> <dist folder>
4 +# Needs PREVIEW_BUCKET and AWS credentials in the environment. The preview lives under s3://<bucket>/pr-<number>/.
5 +set -euo pipefail
6 +
7 +die() {
8 +  echo "preview: $*" >&2
9 +  exit 1
10 +}
11 +
12 +[[ $# -eq 3 && $1 == deploy ]] || die "usage: preview.sh deploy <pull request number> <dist folder>"
13 +number=$2
14 +dist=${3%/}
15 +[[ $number =~ ^[1-9][0-9]{0,6}$ ]] || die "not a pull request number: $number"
16 +bucket=${PREVIEW_BUCKET:-}
17 +[[ $bucket =~ ^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$ ]] || die "PREVIEW_BUCKET is not a bucket name: '$bucket'"
18 +[[ -f $dist/index.html ]] || die "$dist/index.html not found: build the site first"
19 +
20 +prefix="s3://$bucket/pr-$number/"
21 +aws s3 sync "$dist/" "$prefix" --delete --only-show-errors
22 +aws s3 cp "$dist/index.html" "${prefix}index.html" --cache-control no-cache --only-show-errors
23 +echo "preview: uploaded $dist to $prefix"
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: scripts/preview.sh
lines: 17
header: Loose bucket validation
content:
The bucket-name regex `^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$` permits consecutive dots in the middle (e.g. `my..bucket`), which AWS rejects. The check passes locally and the failure surfaces later as an opaque AWS error instead of the intended early `die` message. Tighten the middle character class to disallow `..`.

--- R02 ---
file: vite.config.ts
lines: 14
header: Source Map Exposure
content:
The new pipeline uploads the whole `dist/` folder to a bucket served by CloudFront, while the build still emits source maps. Every generated `.js.map` file is published next to the preview and contains the complete original TypeScript/Vue sources. For a private repository this exposes unmerged branch code to anyone who can reach the preview host, and PR numbers are sequential so the URLs are trivial to enumerate. Disabling source maps when a preview base is set avoids the leak without affecting production builds.

--- R03 ---
file: .github/workflows/preview-comment.yml
lines: 16
header: Unpinned Actions
content:
This workflow runs in a `pull_request_target` context with `pull-requests: write`, but references `actions/github-script@v7` by a mutable tag. A tag move or a compromised release would execute arbitrary code with write access to every pull request. The same applies to `actions/checkout@v4`, `actions/setup-node@v4` and `aws-actions/configure-aws-credentials@v4` in `preview.yml`, the last of which assumes the AWS OIDC role. Pinning all of them to full commit SHAs (optionally via a Dependabot-managed group) limits that blast radius.

--- R04 ---
file: .github/workflows/preview.yml
lines: 10-12
header: Orphaned Preview
content:
With `cancel-in-progress: true` on the `preview-<number>` group, closing a pull request while a deploy is still uploading cancels the deploy run, but cancellation is not instantaneous: the runner can keep executing the `aws s3 sync` step for a while after the cancellation request. If that sync finishes after the teardown job's `aws s3 rm`, the objects written afterwards stay in the bucket and are never removed, because no further `closed` event will fire for that PR. The statement in `docs/previews.md` that "a close always wins over an upload that has not finished" is therefore not guaranteed, and stale/unmerged content can remain publicly reachable.

=== END OF REMARKS ===
