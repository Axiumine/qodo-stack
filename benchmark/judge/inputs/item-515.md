# Judge input item-515

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-515.json. Use only this file and the rubric.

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


## File: 'docs/testing.md'

@@ -1,4 +1,30 @@
__new hunk__
1  # Testing
2  
3 +The tests need a PostgreSQL server and a database whose name ends in `_test`:
4 +
5 +```sh
6 +docker run -d --name orders-test-db -p 5432:5432 \
7 +  -e POSTGRES_USER=app -e POSTGRES_PASSWORD=app -e POSTGRES_DB=orders_test postgres:17
8 +DATABASE_URL=postgres://app:app@localhost:5432/orders_test npm test
9 +```
10 +
11 +This is the same PostgreSQL 17 container, user and database that CI uses.
12 +
13 +Before the first test file runs, `test/globalSetup.ts` drops and recreates the `public` schema of that database
14 +and applies every migration, so each run starts from an empty, current schema. It refuses to run when
15 +`DATABASE_URL` is not set or names a database that does not end in `_test`, so a development or production
16 +database is never wiped by accident. Test files run one after the other because they share the database.
17 +
18 +## CI
19 +
20 +`ci.yml` runs on every pull request and every push to `main`:
21 +
22 +| Job | What it does |
23 +|---|---|
24 +| `lint` | eslint and the TypeScript build on node 24 |
25 +| `test (node 22)`, `test (node 24)` | the test suite against a PostgreSQL 17 service; these are the required checks |
26 +| `test (node current)` | the same on the newest node release, as an early warning; it may fail without blocking a merge |
27 +
28 +All legs run to the end even when one fails, so a failure on one node version does not hide the others. The
29 +PostgreSQL service is a throw-away container that only lives for the job, and the job waits for its health check
30 +instead of sleeping. Each leg uploads its JUnit report as an artifact, also when tests failed.
__old hunk__
 # Testing
 
-The tests need a PostgreSQL server. Start one with `docker compose up -d db`, run `npm run migrate` and then
-`npm test`.


## File: 'test/globalSetup.ts'

@@ -0,0 +1,24 @@
__new hunk__
1 +import { execFileSync } from 'node:child_process'
2 +import pg from 'pg'
3 +
4 +export default async function setup(): Promise<void> {
5 +  const url = process.env.DATABASE_URL
6 +  if (!url) {
7 +    throw new Error('DATABASE_URL must point at a disposable test database, for example postgres://app:app@localhost:5432/orders_test')
8 +  }
9 +  const database = decodeURIComponent(new URL(url).pathname.slice(1))
10 +  if (!database.endsWith('_test')) {
11 +    throw new Error(`refusing to reset "${database}": the test database name must end in _test`)
12 +  }
13 +
14 +  const client = new pg.Client({ connectionString: url })
15 +  await client.connect()
16 +  try {
17 +    await client.query('DROP SCHEMA IF EXISTS public CASCADE')
18 +    await client.query('CREATE SCHEMA public')
19 +  } finally {
20 +    await client.end()
21 +  }
22 +
23 +  execFileSync('npm', ['run', '--silent', 'migrate'], { stdio: 'inherit', env: process.env })
24 +}


## File: 'vitest.config.ts'

@@ -3,6 +3,9 @@ 
__new hunk__
3  export default defineConfig({
4    test: {
5      include: ['test/**/*.test.ts'],
6      environment: 'node',
7 +    globalSetup: ['test/globalSetup.ts'],
8 +    fileParallelism: false,
9 +    testTimeout: 15_000,
10    },
11  })


## File: 'package.json'

@@ -1,14 +1,18 @@ 
__new hunk__
1  {
2    "name": "orders-api",
3    "private": true,
4    "type": "module",
5 +  "engines": {
6 +    "node": ">=22"
7 +  },
8    "scripts": {
9      "build": "tsc -p tsconfig.json",
10      "lint": "eslint .",
11      "migrate": "node-pg-migrate up --migrations-dir db/migrations",
12      "start": "node dist/server.js",
13 +    "test": "vitest run",
14 +    "test:ci": "vitest run --reporter=default --reporter=junit --outputFile.junit=reports/junit.xml"
15    },
16    "dependencies": {
17      "express": "^5.1.0",
18      "pg": "^8.16.0"
__old hunk__
 {
   "name": "orders-api",
   "private": true,
   "type": "module",
   "scripts": {
     "build": "tsc -p tsconfig.json",
     "lint": "eslint .",
     "migrate": "node-pg-migrate up --migrations-dir db/migrations",
     "start": "node dist/server.js",
-    "test": "vitest run"
   },
   "dependencies": {
     "express": "^5.1.0",
     "pg": "^8.16.0"


## File: '.github/workflows/ci.yml'

@@ -1,24 +1,71 @@ 
__new hunk__
1  name: ci
2 +
3 +on:
4 +  pull_request:
5 +  push:
6 +    branches: [main]
7 +
8 +permissions:
9 +  contents: read
10 +
11  jobs:
12 +  lint:
13 +    runs-on: ubuntu-latest
14 +    timeout-minutes: 10
15 +    steps:
16 +      - uses: actions/checkout@v4
17 +        with:
18 +          persist-credentials: false
19 +      - uses: actions/setup-node@v4
20 +        with:
21 +          node-version: 24
22 +          cache: npm
23 +      - run: npm ci
24 +      - run: npm run lint
25 +      - run: npm run build
26 +
27    test:
28 +    name: test (node ${{ matrix.node }})
29      runs-on: ubuntu-latest
30 +    timeout-minutes: 20
31 +    continue-on-error: ${{ matrix.experimental }}
32 +    strategy:
33 +      fail-fast: false
34 +      matrix:
35 +        node: ['22', '24']
36 +        experimental: [false]
37 +        include:
38 +          - node: current
39 +            experimental: true
40      services:
41        postgres:
42 +        image: postgres:17
43          env:
44 +          POSTGRES_USER: app
45 +          POSTGRES_PASSWORD: app
46 +          POSTGRES_DB: orders_test
47 +        ports:
48 +          - 5432:5432
49 +        options: >-
50 +          --health-cmd "pg_isready -U app -d orders_test"
51 +          --health-interval 5s
52 +          --health-timeout 5s
53 +          --health-retries 12
54 +    env:
55 +      DATABASE_URL: postgres://app:app@localhost:5432/orders_test
56      steps:
57        - uses: actions/checkout@v4
58 +        with:
59 +          persist-credentials: false
60        - uses: actions/setup-node@v4
61          with:
62 +          node-version: ${{ matrix.node }}
63 +          cache: npm
64        - run: npm ci
65 +      - run: npm run test:ci
66 +      - uses: actions/upload-artifact@v4
67 +        if: ${{ !cancelled() }}
68 +        with:
69 +          name: junit-node-${{ matrix.node }}
70 +          path: reports/junit.xml
71 +          if-no-files-found: ignore
__old hunk__
 name: ci
-on: [pull_request]
 jobs:
   test:
     runs-on: ubuntu-latest
     services:
       postgres:
-        image: postgres:16
         env:
-          POSTGRES_PASSWORD: postgres
-        ports: ['5432:5432']
     steps:
       - uses: actions/checkout@v4
       - uses: actions/setup-node@v4
         with:
-          node-version: 22
       - run: npm ci
-      - run: sleep 10
-      - run: npm run migrate
-        env:
-          DATABASE_URL: postgres://postgres:postgres@localhost:5432/postgres
-      - run: npm test
-        env:
-          DATABASE_URL: postgres://postgres:postgres@localhost:5432/postgres
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: test/globalSetup.ts
lines: 23
header: Possible Bug
content:
The globalSetup script runs `npm run migrate` to apply migrations, but `node-pg-migrate` is not declared as a dependency, causing the migrate command to fail when tests execute.

--- R02 ---
file: test/globalSetup.ts
lines: 23
header: Windows Failure
content:
`execFileSync('npm', ...)` is invoked without `shell: true`. On Windows `npm` is `npm.cmd`, which Node cannot resolve/execute directly, so the global setup throws `ENOENT` and the whole test run aborts before any test executes. This affects any contributor running `npm test` on Windows, even though CI (ubuntu-latest) is unaffected.

--- R03 ---
file: test/globalSetup.ts
lines: 17-18
header: Schema Reset
content:
On PostgreSQL 15+ the `public` schema is owned by `pg_database_owner`, so `DROP SCHEMA IF EXISTS public CASCADE` only succeeds when the connecting role owns the database. If `DATABASE_URL` connects as a role that is not the database owner (e.g. a shared dev server where the database was created by `postgres` but the app connects as `app`), the setup fails with a raw "must be owner of schema public" error instead of the friendly guard messages used elsewhere. The documented docker command happens to avoid this because `app` creates the database.

=== END OF REMARKS ===
