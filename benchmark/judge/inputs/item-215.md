# Judge input item-215

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-215.json. Use only this file and the rubric.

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


## File: 'docs/deploy-api.md'

@@ -0,0 +1,27 @@
__new hunk__
1 +# Deploying the API
2 +
3 +Every push to `main` runs `deploy-api.yml`: the tests first, then, in the `production` environment, the build, the
4 +database migrations, the rollout and a smoke test. At most one deploy runs at a time (concurrency group
5 +`deploy-api-production`).
6 +
7 +## Steps of the deploy job
8 +
9 +1. `npm run build`.
10 +2. `scripts/migrate.sh` applies the pending migrations with `knex migrate:latest`. Waiting for a database lock gives
11 +   up after `LOCK_TIMEOUT_MS` milliseconds (default 5000; it must be a positive number, because 0 would mean to wait
12 +   without limit).
13 +3. `npm run deploy -- --sha <commit>` rolls the new build out.
14 +4. `scripts/smoke-test.sh <url> <sha> [tries]` asks `<url>/health` every 3 seconds, at most `tries` times (a positive number, default 20),
15 +   until it reports the deployed commit.
16 +
17 +## Secrets and variables
18 +
19 +| Name | Used by |
20 +|---|---|
21 +| `PRODUCTION_DATABASE_URL` (secret) | the migration step only |
22 +| `DEPLOY_TOKEN` (secret) | the rollout step only |
23 +| `API_URL` (variable) | the smoke test |
24 +
25 +## Pull request CI
26 +
27 +`ci.yml` tests every pull request. A newer push to the same pull request replaces the run that is still going.


## File: 'scripts/migrate.sh'

@@ -0,0 +1,18 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Apply pending database migrations. Needs DATABASE_URL; waiting for a lock stops after LOCK_TIMEOUT_MS.
3 +set -euo pipefail
4 +
5 +: "${DATABASE_URL:?DATABASE_URL is not set}"
6 +LOCK_TIMEOUT_MS="${LOCK_TIMEOUT_MS:-5000}"
7 +
8 +case "$LOCK_TIMEOUT_MS" in
9 +  '' | *[!0-9]* | 0*)
10 +    echo "LOCK_TIMEOUT_MS must be a positive number of milliseconds without a leading zero" >&2
11 +    exit 1
12 +    ;;
13 +esac
14 +
15 +export PGOPTIONS="-c lock_timeout=${LOCK_TIMEOUT_MS}ms"
16 +echo "applying migrations"
17 +npx knex migrate:latest
18 +echo "migrations are up to date"


## File: 'scripts/smoke-test.sh'

@@ -0,0 +1,30 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Wait until the API reports the deployed commit on /health.
3 +#   smoke-test.sh <base-url> <expected-sha> [tries]
4 +set -euo pipefail
5 +
6 +base="${1:?usage: smoke-test.sh <base-url> <expected-sha> [tries]}"
7 +expected="${2:?usage: smoke-test.sh <base-url> <expected-sha> [tries]}"
8 +tries="${3:-20}"
9 +
10 +case "$tries" in
11 +  '' | *[!0-9]* | 0*)
12 +    echo "tries must be a positive number without a leading zero" >&2
13 +    exit 1
14 +    ;;
15 +esac
16 +if [[ ! $expected =~ ^[0-9a-f]{40}$ ]]; then
17 +  echo "not a commit sha: $expected" >&2
18 +  exit 1
19 +fi
20 +
21 +for attempt in $(seq 1 $tries); do
22 +  reported="$(curl -fsS --max-time 5 --url "$base/health" | jq -r '.sha // empty' || true)"
23 +  if [ "$reported" = "$expected" ]; then
24 +    echo "the API reports $expected after $attempt attempt(s)"
25 +    exit 0
26 +  fi
27 +  sleep 3
28 +done
29 +echo "the API did not report $expected after $tries attempts" >&2
30 +exit 1


## File: '.github/workflows/ci.yml'

@@ -1,12 +1,24 @@ 
__new hunk__
1  name: ci
2 +
3  on:
4    pull_request:
5 +
6 +concurrency:
7 +  group: ci-${{ github.event.pull_request.number }}
8 +  cancel-in-progress: true
9 +
10 +permissions:
11 +  contents: read
12 +
13  jobs:
14    test:
15      runs-on: ubuntu-latest
16 +    timeout-minutes: 15
17      steps:
18        - uses: actions/checkout@v4
19 +        with:
20 +          persist-credentials: false
21        - uses: actions/setup-node@v4
22          with:
23            node-version: 22
24            cache: npm


## File: '.github/workflows/deploy-api.yml'

@@ -1,27 +1,57 @@ 
__new hunk__
1  name: deploy-api
2  
3  on:
4 +  push:
5 +    branches: [main]
6    workflow_dispatch:
7  
8 +concurrency:
9 +  group: deploy-api-production
10 +  cancel-in-progress: true
11 +
12  permissions:
13    contents: read
14  
15  jobs:
16 +  test:
17 +    runs-on: ubuntu-latest
18 +    timeout-minutes: 15
19 +    steps:
20 +      - uses: actions/checkout@v4
21 +        with:
22 +          persist-credentials: false
23 +      - uses: actions/setup-node@v4
24 +        with:
25 +          node-version: 22
26 +          cache: npm
27 +      - run: npm ci
28 +      - run: npm test
29 +
30    deploy:
31 +    needs: test
32      runs-on: ubuntu-latest
33 +    timeout-minutes: 30
34      environment: production
35      steps:
36        - uses: actions/checkout@v4
37 +        with:
38 +          persist-credentials: false
39        - uses: actions/setup-node@v4
40          with:
41            node-version: 22
42            cache: npm
43        - run: npm ci
44        - run: npm run build
45 +      - run: echo "Deploying ${{ github.sha }}" >> "$GITHUB_STEP_SUMMARY"
46 +      - name: Run database migrations
47 +        env:
48 +          DATABASE_URL: ${{ secrets.PRODUCTION_DATABASE_URL }}
49 +        run: bash scripts/migrate.sh
50 +      - name: Roll out the new version
51          env:
52            DEPLOY_TOKEN: ${{ secrets.DEPLOY_TOKEN }}
53          run: npm run deploy -- --sha "$GITHUB_SHA"
54 +      - name: Smoke test
55 +        env:
56 +          API_URL: ${{ vars.API_URL }}
57 +        run: bash scripts/smoke-test.sh "$API_URL" "$GITHUB_SHA"
__old hunk__
 name: deploy-api
 
 on:
   workflow_dispatch:
 
 permissions:
   contents: read
 
 jobs:
   deploy:
     runs-on: ubuntu-latest
     environment: production
     steps:
       - uses: actions/checkout@v4
       - uses: actions/setup-node@v4
         with:
           node-version: 22
           cache: npm
       - run: npm ci
       - run: npm run build
-      - run: DATABASE_URL="${{ secrets.PRODUCTION_DATABASE_URL }}" npx knex migrate:latest
-      - name: Roll out
         env:
           DEPLOY_TOKEN: ${{ secrets.DEPLOY_TOKEN }}
         run: npm run deploy -- --sha "$GITHUB_SHA"
-      - name: Check the deployed version
-        run: curl -fsS "${{ vars.API_URL }}/health" | jq -e --arg sha "$GITHUB_SHA" '.sha == $sha'
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: .github/workflows/deploy-api.yml
lines: 8-10
header: Production deploy cancellation
content:
`cancel-in-progress: true` on the production deploy group means a second push to `main` (or a manual dispatch) cancels a deploy that is already running. If that happens after `scripts/migrate.sh` has started or finished but before the rollout step completes, the run is killed part-way. The database can be left migrated or half-migrated while the old build is still serving. The docs describe the group as ensuring "at most one deploy runs at a time", which queueing would give. Cancelling does not. Queue the runs instead of cancelling them.

--- R02 ---
file: scripts/migrate.sh
lines: 15
header: Ineffective Lock Timeout
content:
`PGOPTIONS` is only honoured by libpq-based clients (psql, pg_dump, ...). knex talks to Postgres through node-postgres, which builds its connection from `DATABASE_URL`/knex config and never reads `PGOPTIONS`, so no `lock_timeout` is sent in the startup packet. If another session holds a conflicting lock, `knex migrate:latest` will block indefinitely instead of failing after `LOCK_TIMEOUT_MS`, and the deploy job will hang until its 30-minute timeout instead of failing fast. The timeout has to be passed where the pg driver picks it up, e.g. an `options=-c lock_timeout=<n>ms` connection parameter appended to `DATABASE_URL` or set in the knex pool/connection options.

--- R03 ---
file: .github/workflows/deploy-api.yml
lines: 10
header: Possible Bug
content:
`cancel-in-progress: true` on the production deploy group lets a newer push to `main` kill a deploy that is already running. The cancel can land in the middle of `knex migrate:latest` or `npm run deploy`. That can leave the schema half-migrated, leave `knex_migrations_lock` locked so every later migration fails until someone runs `knex migrate:unlock`, or leave the rollout half-applied. Two merges to `main` in quick succession is enough to trigger it. The docs only promise that at most one deploy runs at a time, not that a running deploy can be cancelled. Cancelling is fine for the PR CI workflow, but a production deploy should run to completion. With `false`, a newer run still waits in the queue and replaces any older queued run.

--- R04 ---
file: .github/workflows/deploy-api.yml
lines: 10
header: Cancel-in-progress risk
content:
`cancel-in-progress: true` on the production deploy concurrency group means a new push to `main` will cancel a deploy that is already running. If the cancellation lands during `knex migrate:latest`, the database can be left with a partially applied migration, and if it lands during `npm run deploy`, the rollout is incomplete. For a production environment, `cancel-in-progress: false` (the default) is safer: the second deploy simply waits for the first to finish, avoiding a torn state.

--- R05 ---
file: .github/workflows/deploy-api.yml
lines: 8-10
header: Deploy Cancellation Risk
content:
`cancel-in-progress: true` on the `deploy-api-production` group means a second push to `main` cancels a deploy that is already running instead of queueing it. If the cancellation lands after `scripts/migrate.sh` has applied migrations, or while `npm run deploy` is mid-rollout, production is left partially deployed and no run completes the rollout or the smoke test. The docs also describe this as "at most one deploy runs at a time", which reads as queueing rather than aborting.

=== END OF REMARKS ===
