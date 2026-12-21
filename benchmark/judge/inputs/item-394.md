# Judge input item-394

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-394.json. Use only this file and the rubric.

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


## File: 'src/customers/addresses.test.ts'

@@ -0,0 +1,47 @@
__new hunk__
1 +import { beforeEach, describe, expect, it, vi } from 'vitest'
2 +
3 +vi.mock('../db', () => ({ db: { query: vi.fn() } }))
4 +
5 +import { db } from '../db'
6 +import { NotFoundError } from '../http/errors'
7 +import { ensureAddress, getAddress } from './addresses'
8 +
9 +const query = vi.mocked(db.query)
10 +
11 +const address = { line1: '12 Mill Lane', line2: null, postcode: 'AB1 2CD' }
12 +
13 +beforeEach(() => {
14 +  query.mockReset()
15 +})
16 +
17 +describe('getAddress', () => {
18 +  it('returns null when the customer has no address row', async () => {
19 +    query.mockResolvedValueOnce([])
20 +    await expect(getAddress('t1', 'c1')).resolves.toBeNull()
21 +  })
22 +
23 +  it('scopes the lookup to the tenant', async () => {
24 +    query.mockResolvedValueOnce([address])
25 +    await getAddress('t1', 'c1')
26 +    expect(query.mock.calls[0][1]).toEqual(['t1', 'c1'])
27 +  })
28 +})
29 +
30 +describe('ensureAddress', () => {
31 +  it('inserts for the tenant and returns the stored row', async () => {
32 +    query.mockResolvedValueOnce([]).mockResolvedValueOnce([address])
33 +    await expect(ensureAddress('t1', 'c1', address)).resolves.toEqual(address)
34 +    expect(query.mock.calls[0][1]).toEqual(['t1', 'c1', '12 Mill Lane', null, 'AB1 2CD'])
35 +  })
36 +
37 +  it('returns the row that was already there', async () => {
38 +    const existing = { line1: '1 Old Road', line2: null, postcode: 'ZZ9 9ZZ' }
39 +    query.mockResolvedValueOnce([]).mockResolvedValueOnce([existing])
40 +    await expect(ensureAddress('t1', 'c1', address)).resolves.toEqual(existing)
41 +  })
42 +
43 +  it('fails for a customer of another tenant', async () => {
44 +    query.mockResolvedValueOnce([]).mockResolvedValueOnce([])
45 +    await expect(ensureAddress('t1', 'c9', address)).rejects.toBeInstanceOf(NotFoundError)
46 +  })
47 +})


## File: 'src/customers/addresses.ts'

@@ -16,19 +16,8 @@ 
__new hunk__
16  function toAddress(row: AddressRow): Address {
17    return { line1: row.line1, line2: row.line2, postcode: row.postcode }
18  }
19  
20  export async function getAddress(tenantId: string, customerId: string): Promise<Address | null> {
21    const rows = await db.query<AddressRow>(
22      `SELECT a.line1, a.line2, a.postcode
23         FROM customer_addresses a
__old hunk__
 function toAddress(row: AddressRow): Address {
   return { line1: row.line1, line2: row.line2, postcode: row.postcode }
 }
 
-async function legacyAddress(tenantId: string, customerId: string): Promise<Address | null> {
-  const rows = await db.query<AddressRow>(
-    `SELECT legacy_address_line1 AS line1, legacy_address_line2 AS line2, legacy_postcode AS postcode
-       FROM customers
-      WHERE tenant_id = $1 AND id = $2
-        AND legacy_address_line1 IS NOT NULL AND legacy_postcode IS NOT NULL`,
-    [tenantId, customerId],
-  )
-  return rows.length > 0 ? toAddress(rows[0]) : null
-}
-
 export async function getAddress(tenantId: string, customerId: string): Promise<Address | null> {
   const rows = await db.query<AddressRow>(
     `SELECT a.line1, a.line2, a.postcode
        FROM customer_addresses a

@@ -35,9 +24,25 @@ export async function getAddress(tenantId: string, customerId: string): Promise<
__new hunk__
24         JOIN customers c ON c.id = a.customer_id
25        WHERE c.tenant_id = $1 AND a.customer_id = $2`,
26      [tenantId, customerId],
27    )
28 +  return rows.length > 0 ? toAddress(rows[0]) : null
29 +}
30 +
31 +export async function ensureAddress(tenantId: string, customerId: string, address: Address): Promise<Address> {
32 +  await db.query(
33 +    `INSERT INTO customer_addresses (customer_id, line1, line2, postcode)
34 +     SELECT c.id, $3::text, $4::text, $5::text
35 +       FROM customers c
36 +      WHERE c.tenant_id = $1 AND c.id = $2
37 +     ON CONFLICT (customer_id) DO NOTHING`,
38 +    [tenantId, customerId, address.line1, address.line2, address.postcode],
39 +  )
40 +  const stored = await getAddress(tenantId, customerId)
41 +  if (stored === null) {
42 +    throw new NotFoundError(`customer ${customerId} not found`)
43 +  }
44 +  return stored
45  }
46  
47  export async function replaceAddress(tenantId: string, customerId: string, address: Address): Promise<void> {
48    const rows = await db.query(
__old hunk__
        JOIN customers c ON c.id = a.customer_id
       WHERE c.tenant_id = $1 AND a.customer_id = $2`,
     [tenantId, customerId],
   )
-  return rows.length > 0 ? toAddress(rows[0]) : legacyAddress(tenantId, customerId)
 }
 
 export async function replaceAddress(tenantId: string, customerId: string, address: Address): Promise<void> {
   const rows = await db.query(


## File: 'src/db/migrate.test.ts'

@@ -0,0 +1,68 @@
__new hunk__
1 +import { beforeEach, describe, expect, it, vi } from 'vitest'
2 +
3 +const files = vi.hoisted(() => ({ readdir: vi.fn(), readFile: vi.fn() }))
4 +const tx = vi.hoisted(() => ({ query: vi.fn() }))
5 +
6 +vi.mock('node:fs/promises', () => files)
7 +vi.mock('../logger', () => ({ logger: { info: vi.fn() } }))
8 +vi.mock('./index', () => ({
9 +  db: {
10 +    query: vi.fn(),
11 +    transaction: vi.fn(async (fn: (client: typeof tx) => Promise<unknown>) => fn(tx)),
12 +  },
13 +}))
14 +
15 +import { db } from './index'
16 +import { migrate } from './migrate'
17 +
18 +const query = vi.mocked(db.query)
19 +const transaction = vi.mocked(db.transaction)
20 +const RECORD = 'INSERT INTO schema_migrations (name) VALUES ($1)'
21 +
22 +function arrange(applied: string[], migrations: Record<string, string>): void {
23 +  query.mockImplementation((async (text: string) => {
24 +    return text.startsWith('SELECT name') ? applied.map((name) => ({ name })) : []
25 +  }) as never)
26 +  files.readdir.mockResolvedValue(Object.keys(migrations))
27 +  files.readFile.mockImplementation(async (file: string) => migrations[file.split('/').pop() as string])
28 +}
29 +
30 +beforeEach(() => {
31 +  query.mockReset()
32 +  tx.query.mockReset()
33 +  transaction.mockClear()
34 +  files.readdir.mockReset()
35 +  files.readFile.mockReset()
36 +})
37 +
38 +describe('migrate', () => {
39 +  it('runs a regular migration and its bookkeeping row in one transaction', async () => {
40 +    arrange([], { '0001_a.sql': 'CREATE TABLE a ();' })
41 +    await migrate()
42 +    expect(transaction).toHaveBeenCalledTimes(1)
43 +    expect(tx.query.mock.calls.map(([text]) => text)).toEqual(['CREATE TABLE a ();', RECORD])
44 +    expect(tx.query.mock.calls[1][1]).toEqual(['0001_a.sql'])
45 +  })
46 +
47 +  it('runs a .notx.sql migration outside a transaction and still records it', async () => {
48 +    arrange([], { '0002_idx.notx.sql': 'CREATE INDEX CONCURRENTLY i ON t (c);' })
49 +    await migrate()
50 +    expect(transaction).not.toHaveBeenCalled()
51 +    const texts = query.mock.calls.map(([text]) => String(text))
52 +    expect(texts.slice(-2)).toEqual(['CREATE INDEX CONCURRENTLY i ON t (c);', RECORD])
53 +    expect(query.mock.calls[query.mock.calls.length - 1][1]).toEqual(['0002_idx.notx.sql'])
54 +  })
55 +
56 +  it('skips the migrations that are already recorded', async () => {
57 +    arrange(['0001_a.sql'], { '0001_a.sql': 'CREATE TABLE a ();' })
58 +    await migrate()
59 +    expect(files.readFile).not.toHaveBeenCalled()
60 +    expect(transaction).not.toHaveBeenCalled()
61 +  })
62 +
63 +  it('applies the files in name order', async () => {
64 +    arrange([], { '0002_b.sql': 'SELECT 2;', '0001_a.sql': 'SELECT 1;' })
65 +    await migrate()
66 +    expect(tx.query.mock.calls.map(([text]) => text).filter((text) => text !== RECORD)).toEqual(['SELECT 1;', 'SELECT 2;'])
67 +  })
68 +})


## File: 'src/db/migrate.ts'

@@ -3,8 +3,22 @@ 
__new hunk__
3  import { logger } from '../logger'
4  import { db } from './index'
5  
6  const MIGRATIONS_DIR = path.join(__dirname, '../../db/migrations')
7 +const NO_TRANSACTION_SUFFIX = '.notx.sql'
8 +const RECORD = 'INSERT INTO schema_migrations (name) VALUES ($1)'
9 +
10 +async function apply(file: string, sql: string): Promise<void> {
11 +  if (file.endsWith(NO_TRANSACTION_SUFFIX)) {
12 +    await db.query(sql)
13 +    await db.query(RECORD, [file])
14 +    return
15 +  }
16 +  await db.transaction(async (tx) => {
17 +    await tx.query(sql)
18 +    await tx.query(RECORD, [file])
19 +  })
20 +}
21  
22  export async function migrate(): Promise<void> {
23    await db.query(
24      `CREATE TABLE IF NOT EXISTS schema_migrations (

@@ -15,15 +29,12 @@ export async function migrate(): Promise<void> {
__new hunk__
29    const done = await db.query<{ name: string }>('SELECT name FROM schema_migrations')
30    const applied = new Set(done.map((row) => row.name))
31    const files = (await readdir(MIGRATIONS_DIR)).filter((file) => file.endsWith('.sql')).sort()
32    for (const file of files) {
33      if (applied.has(file)) {
34        continue
35      }
36      const sql = await readFile(path.join(MIGRATIONS_DIR, file), 'utf8')
37 +    await apply(file, sql)
38      logger.info({ file }, 'migration applied')
39    }
40  }
__old hunk__
   const done = await db.query<{ name: string }>('SELECT name FROM schema_migrations')
   const applied = new Set(done.map((row) => row.name))
   const files = (await readdir(MIGRATIONS_DIR)).filter((file) => file.endsWith('.sql')).sort()
   for (const file of files) {
     if (applied.has(file)) {
       continue
     }
     const sql = await readFile(path.join(MIGRATIONS_DIR, file), 'utf8')
-    await db.transaction(async (tx) => {
-      await tx.query(sql)
-      await tx.query('INSERT INTO schema_migrations (name) VALUES ($1)', [file])
-    })
     logger.info({ file }, 'migration applied')
   }
 }


## File: 'db/migrations/0061_customer_addresses_postcode_idx.notx.sql'

@@ -0,0 +1,6 @@
__new hunk__
1 +-- If this build is interrupted, PostgreSQL keeps an INVALID index of this name and the retry fails. Recover with
2 +-- DROP INDEX CONCURRENTLY customer_addresses_postcode_idx; and run the migrations again.
3 +--
4 +-- Postcode lookups for the delivery planner.
5 +CREATE INDEX CONCURRENTLY customer_addresses_postcode_idx
6 +  ON customer_addresses (postcode);


## File: 'db/migrations/0062_backfill_customer_addresses.sql'

@@ -0,0 +1,24 @@
__new hunk__
1 +-- Copies the addresses still kept only in customers.legacy_* into customer_addresses, so getAddress no longer
2 +-- needs its fallback. Like that fallback, only complete legacy addresses (line1 and postcode set) count: incomplete
3 +-- ones were never returned by getAddress and stay where they are. The legacy columns stay for now: a follow-up PR
4 +-- drops them once this release runs everywhere.
5 +INSERT INTO customer_addresses (customer_id, line1, line2, postcode)
6 +SELECT c.id, c.legacy_address_line1, c.legacy_address_line2, c.legacy_postcode
7 +  FROM customers c
8 + WHERE c.legacy_address_line1 IS NOT NULL
9 +   AND c.legacy_postcode IS NOT NULL
10 +ON CONFLICT (customer_id) DO NOTHING;
11 +
12 +DO $$
13 +BEGIN
14 +  IF EXISTS (
15 +    SELECT 1
16 +      FROM customers c
17 +     WHERE c.legacy_address_line1 IS NOT NULL
18 +       AND c.legacy_postcode IS NOT NULL
19 +       AND NOT EXISTS (SELECT 1 FROM customer_addresses a WHERE a.customer_id = c.id)
20 +  ) THEN
21 +    RAISE EXCEPTION 'some complete legacy addresses were not copied to customer_addresses';
22 +  END IF;
23 +END
24 +$$;
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: db/migrations/0062_backfill_customer_addresses.sql
lines: 5-24
header: Backfill Cost
content:
The backfill copies every complete legacy address in a single statement inside the migration transaction, and the DO block then rescans both `customers` and `customer_addresses` to verify. On a large `customers` table this is a long-running transaction that holds row locks, generates heavy WAL plus table/index bloat, and can hit statement or lock timeouts while blocking concurrent writes. Consider batching the copy (for example by id range) and running the verification as a separate step.

--- R02 ---
file: src/customers/addresses.ts
lines: 40-43
header: Non-atomic Write
content:
`ensureAddress` writes and then re-reads in two separate statements. If the row is removed between them, the function raises `NotFoundError` for a customer that does exist, and the same message covers both "customer not found" and "insert did not take effect", which makes the failure hard to diagnose. Doing the insert and the read in one transaction, or checking the insert's affected row count, removes the window and gives a clearer error.

--- R03 ---
file: src/db/migrate.ts
lines: 11-14
header: Migration Recovery
content:
For `.notx.sql` files the DDL and the `schema_migrations` insert run as two independent statements with no recovery path. `CREATE INDEX CONCURRENTLY` fails or is interrupted on lock timeouts, deadlocks, or a crash, and PostgreSQL then leaves an INVALID index behind. The next `migrate()` run re-executes the same file and fails with "relation ... already exists", which blocks every later migration until someone drops the index manually. The comment in `0061` documents the manual step, but the runner has no detection or cleanup, so one failed deploy stalls the whole migration chain.

--- R04 ---
file: src/customers/addresses.ts
lines: 28
header: Deploy Ordering
content:
`getAddress` no longer falls back to `customers.legacy_*`, so reads now depend entirely on rows created by migration `0062`. If this build is deployed before that migration has been applied, or if `0062` fails and rolls back, every customer whose address still lives only in the legacy columns silently reads back as null instead of their address. Keeping the fallback until the backfill is confirmed applied, or gating the release on the migration, closes that window.

--- R05 ---
file: src/db/migrate.ts
lines: 11-14
header: Possible Bug
content:
Running .notx.sql migrations outside a transaction and recording the migration separately may lead to inconsistent state if the SQL succeeds but the recording fails, causing the migration to be applied without being recorded.

=== END OF REMARKS ===
