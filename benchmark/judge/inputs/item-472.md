# Judge input item-472

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-472.json. Use only this file and the rubric.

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


## File: 'src/jobs/index.ts'

@@ -1,9 +1,11 @@ 
__new hunk__
1  import { pool } from '../db/pool'
2  import { logger } from '../logger'
3  import { purgeExpiredExports } from './exports'
4 +import { ensurePartitions } from './partitions'
5  import { schedule } from './scheduler'
6  
7  export function registerJobs(): void {
8    schedule('purge-expired-exports', '15 3 * * *', () => purgeExpiredExports(pool))
9 +  schedule('ensure-partitions', '40 2 * * *', () => ensurePartitions(pool))
10    logger.info('background jobs registered')
11  }


## File: 'src/jobs/partitions.test.ts'

@@ -0,0 +1,70 @@
__new hunk__
1 +import type { PoolClient } from 'pg'
2 +import { describe, expect, it, vi } from 'vitest'
3 +import { ensurePartitions, MONTHS_AHEAD } from './partitions'
4 +
5 +vi.mock('../logger', () => ({ logger: { info: vi.fn() } }))
6 +
7 +interface FakeOptions {
8 +  locked?: boolean
9 +  failOn?: string
10 +  rollbackFails?: boolean
11 +}
12 +
13 +function fakePool({ locked = true, failOn, rollbackFails = false }: FakeOptions = {}) {
14 +  const calls: { text: string; params?: unknown[] }[] = []
15 +  const release = vi.fn()
16 +  const client = {
17 +    query: vi.fn(async (text: string, params?: unknown[]) => {
18 +      calls.push({ text, params })
19 +      if (failOn !== undefined && text.includes(failOn)) {
20 +        throw new Error(`failed: ${failOn}`)
21 +      }
22 +      if (text === 'ROLLBACK' && rollbackFails) {
23 +        throw new Error('connection lost')
24 +      }
25 +      if (text.includes('pg_try_advisory_xact_lock')) {
26 +        return { rows: [{ locked }] }
27 +      }
28 +      if (text.includes('ensure_monthly_partitions')) {
29 +        return { rows: [{ created: 2 }] }
30 +      }
31 +      return { rows: [] }
32 +    }),
33 +    release,
34 +  }
35 +  const pool = { connect: async () => client as unknown as PoolClient }
36 +  return { pool, calls, release }
37 +}
38 +
39 +describe('ensurePartitions', () => {
40 +  it('creates partitions for every table inside one transaction', async () => {
41 +    const { pool, calls, release } = fakePool()
42 +    const run = await ensurePartitions(pool)
43 +    expect(run).toEqual({ skipped: false, created: { audit_events: 2 } })
44 +    expect(calls.map((call) => call.text.split(' ')[0])).toEqual(['BEGIN', 'SELECT', 'SET', 'SELECT', 'COMMIT'])
45 +    expect(calls[3]?.params).toEqual(['audit_events', MONTHS_AHEAD])
46 +    expect(release).toHaveBeenCalledWith(false)
47 +  })
48 +
49 +  it('does nothing when another instance holds the lock', async () => {
50 +    const { pool, calls, release } = fakePool({ locked: false })
51 +    const run = await ensurePartitions(pool)
52 +    expect(run).toEqual({ skipped: true, created: {} })
53 +    expect(calls.some((call) => call.text.includes('ensure_monthly_partitions'))).toBe(false)
54 +    expect(calls.at(-1)?.text).toBe('ROLLBACK')
55 +    expect(release).toHaveBeenCalledWith(false)
56 +  })
57 +
58 +  it('rolls back and rethrows when a table fails', async () => {
59 +    const { pool, calls, release } = fakePool({ failOn: 'ensure_monthly_partitions' })
60 +    await expect(ensurePartitions(pool)).rejects.toThrow('failed: ensure_monthly_partitions')
61 +    expect(calls.at(-1)?.text).toBe('ROLLBACK')
62 +    expect(release).toHaveBeenCalledWith(false)
63 +  })
64 +
65 +  it('discards the connection when the rollback fails too', async () => {
66 +    const { pool, release } = fakePool({ failOn: 'ensure_monthly_partitions', rollbackFails: true })
67 +    await expect(ensurePartitions(pool)).rejects.toThrow('failed: ensure_monthly_partitions')
68 +    expect(release).toHaveBeenCalledWith(true)
69 +  })
70 +})


## File: 'src/jobs/partitions.ts'

@@ -0,0 +1,50 @@
__new hunk__
1 +import type { PoolClient } from 'pg'
2 +import { logger } from '../logger'
3 +
4 +export const PARTITIONED_TABLES = ['audit_events'] as const
5 +export const MONTHS_AHEAD = 3
6 +const LOCK_KEY = 482_117_001
7 +
8 +export interface ClientSource {
9 +  connect(): Promise<PoolClient>
10 +}
11 +
12 +export interface PartitionRun {
13 +  skipped: boolean
14 +  created: Record<string, number>
15 +}
16 +
17 +export async function ensurePartitions(pool: ClientSource): Promise<PartitionRun> {
18 +  const client = await pool.connect()
19 +  let broken = false
20 +  try {
21 +    await client.query('BEGIN')
22 +    const lock = await client.query<{ locked: boolean }>('SELECT pg_try_advisory_xact_lock($1) AS locked', [LOCK_KEY])
23 +    if (!lock.rows[0]?.locked) {
24 +      await client.query('ROLLBACK')
25 +      logger.info('partition maintenance is already running on another instance')
26 +      return { skipped: true, created: {} }
27 +    }
28 +    await client.query("SET LOCAL lock_timeout = '5s'")
29 +    const created: Record<string, number> = {}
30 +    for (const table of PARTITIONED_TABLES) {
31 +      const result = await client.query<{ created: number }>(
32 +        'SELECT ops.ensure_monthly_partitions($1, $2) AS created',
33 +        [table, MONTHS_AHEAD],
34 +      )
35 +      created[table] = result.rows[0]?.created ?? 0
36 +    }
37 +    await client.query('COMMIT')
38 +    logger.info(`partition maintenance finished: ${JSON.stringify(created)}`)
39 +    return { skipped: false, created }
40 +  } catch (err) {
41 +    try {
42 +      await client.query('ROLLBACK')
43 +    } catch {
44 +      broken = true
45 +    }
46 +    throw err
47 +  } finally {
48 +    client.release(broken)
49 +  }
50 +}


## File: 'docs/operations/partitions.md'

@@ -0,0 +1,38 @@
__new hunk__
1 +# Monthly partitions
2 +
3 +`audit_events` is range-partitioned by `created_at`, one partition per calendar month in UTC
4 +(`audit_events_2026_12` holds December 2026, from 2026-12-01 00:00 UTC up to, not including, 2027-01-01 00:00 UTC).
5 +
6 +## Creating partitions
7 +
8 +`ops.ensure_monthly_partitions(parent_table, months_ahead)` creates the partition of the current month and of the
9 +next `months_ahead` months when they do not exist yet, and returns how many it created. Running it again is harmless.
10 +
11 +- Migration 0091 creates `audit_events` as a new table (there was no earlier one; its plain `CREATE TABLE` stops
12 +  the migration if a table of that name exists) and runs the function once with `months_ahead = 3`.
13 +- The `ensure-partitions` job (`src/jobs/partitions.ts`) is registered in `src/jobs/index.ts` with
14 +  `schedule(name, cron, task)` like the existing purge job, and runs every night at 02:40 with `MONTHS_AHEAD = 3`, so
15 +  there are always at least three future months ready. Every API instance schedules the job; a transaction-level
16 +  advisory lock lets only one of them do the work, the others log that they skipped. The DDL waits at most 5 s
17 +  for table locks (`lock_timeout`), so a busy table makes the run fail and retry the next night instead of
18 +  queueing other queries behind it.
19 +- The job uses the application's database role, which owns the tables (it runs the migrations), so it may attach
20 +  partitions.
21 +
22 +There is no default partition on purpose: a row outside every partition fails loudly instead of landing in a
23 +catch-all that would later block creating the month it belongs to. With three spare months the job can miss
24 +runs for weeks before that happens; each run logs how many partitions it created.
25 +
26 +## Adding another partitioned table
27 +
28 +Create it with `PARTITION BY RANGE (created_at)` in a migration, run `ops.ensure_monthly_partitions` once in the
29 +same migration, then add its name to `PARTITIONED_TABLES`.
30 +
31 +## Old partitions
32 +
33 +Nothing is dropped automatically. To remove a month after its retention period:
34 +
35 +```sql
36 +ALTER TABLE audit_events DETACH PARTITION audit_events_2025_01;
37 +DROP TABLE audit_events_2025_01;
38 +```


## File: 'db/migrations/0091_audit_events_partitioned.sql'

@@ -0,0 +1,55 @@
__new hunk__
1 +CREATE SCHEMA IF NOT EXISTS ops;
2 +
3 +CREATE TABLE audit_events (
4 +  id bigserial,
5 +  tenant_id uuid NOT NULL,
6 +  actor_id uuid,
7 +  action text NOT NULL,
8 +  payload jsonb NOT NULL DEFAULT '{}'::jsonb,
9 +  created_at timestamptz NOT NULL DEFAULT now(),
10 +  PRIMARY KEY (id, created_at)
11 +) PARTITION BY RANGE (created_at);
12 +
13 +CREATE INDEX audit_events_tenant_created_idx ON audit_events (tenant_id, created_at DESC);
14 +
15 +CREATE OR REPLACE FUNCTION ops.ensure_monthly_partitions(parent_table text, months_ahead integer)
16 +RETURNS integer
17 +LANGUAGE plpgsql
18 +AS $$
19 +DECLARE
20 +  month_start timestamp;
21 +  partition_name text;
22 +  created integer := 0;
23 +BEGIN
24 +  IF months_ahead IS NULL OR months_ahead < 0 OR months_ahead > 24 THEN
25 +    RAISE EXCEPTION 'months_ahead must be between 0 and 24, got %', months_ahead;
26 +  END IF;
27 +
28 +  IF NOT EXISTS (
29 +    SELECT 1
30 +      FROM pg_partitioned_table
31 +     WHERE partrelid = to_regclass(format('public.%I', parent_table))
32 +  ) THEN
33 +    RAISE EXCEPTION 'public.% is not a partitioned table', parent_table;
34 +  END IF;
35 +
36 +  FOR i IN 0..months_ahead LOOP
37 +    month_start := date_trunc('month', now() AT TIME ZONE 'UTC') + make_interval(months => i);
38 +    partition_name := parent_table || '_' || to_char(month_start, 'YYYY_MM');
39 +    IF to_regclass(format('public.%I', partition_name)) IS NULL THEN
40 +      EXECUTE format(
41 +        'CREATE TABLE public.%I PARTITION OF public.%I FOR VALUES FROM (%L) TO (%L)',
42 +        partition_name,
43 +        parent_table,
44 +        month_start AT TIME ZONE 'UTC',
45 +        (month_start + interval '1 month') AT TIME ZONE 'UTC'
46 +      );
47 +      created := created + 1;
48 +    END IF;
49 +  END LOOP;
50 +
51 +  RETURN created;
52 +END;
53 +$$;
54 +
55 +SELECT ops.ensure_monthly_partitions('audit_events', 3);
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: src/jobs/partitions.ts
lines: 48
header: Bug
content:
When pool.connect() fails, client is not assigned, but the finally block calls client.release(broken), causing an unhandled error that masks the original connection failure.

--- R02 ---
file: src/jobs/partitions.ts
lines: 40-46
header: Silent Failures
content:
The catch block rethrows without logging anything, and the per-table loop does not record which table was being processed when it failed. Partition maintenance runs unattended once a night, so a recurring failure — for example `lock_timeout` expiring because a long-running query holds a lock on `audit_events` — leaves no trace in this module. It can go unnoticed for months, after which inserts into `audit_events` start failing with a partition-not-found error. Log the error (including the table name) before rethrowing so the failure is visible in the job logs.

--- R03 ---
file: src/jobs/partitions.ts
lines: 30-37
header: Shared Transaction
content:
Every table in `PARTITIONED_TABLES` is processed inside one transaction, so a failure on any table rolls back the partitions already created for the earlier ones. The operations doc explicitly describes adding more tables to this list; at that point a single problematic entry (lock contention, a table that is not range-partitioned on `created_at`, or a name collision) will permanently prevent the healthy tables from getting their partitions on every run. Consider committing per table, or continuing past a failing table and reporting the partial result.

--- R04 ---
file: db/migrations/0091_audit_events_partitioned.sql
lines: 39
header: Partition Check
content:
The existence test only checks that a relation with the expected name exists, not that it is actually a partition of the parent. If a standalone table named e.g. `audit_events_2026_12` already exists (created manually, or left over from an earlier schema), `to_regclass` returns non-NULL and the function silently skips creating the partition, leaving a permanent gap in the range partitioning. Since there is no default partition, every row for that month then fails to insert. Verify the relation is inherited from the parent via `pg_inherits` instead.

=== END OF REMARKS ===
