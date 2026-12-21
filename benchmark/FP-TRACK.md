# False-alarm trap track (`cases_fp.py`, 100 PRs)

The first ranking criterion is "never flag as a bug what is not a bug". This track measures it
deterministically. Most PRs are correct but full of code that *looks* buggy (decoys). The rest hide one real bug
among such lines.

| | Count |
|---|---|
| PRs | 100 |
| clean PRs (no real defect, 3-5 decoys each) | 70 |
| mixed PRs (one planted bug + 3-5 decoys) | 30 |
| decoys | 421 |
| planted bugs | 30 (2 critical, 16 high, 12 medium) |
| size | 4-6 files, 125-400 changed lines (median 222) |

Files:
- `cases_fp.py`: the cases plus `check()`. `FP_FULL=1 python3 -B cases_fp.py` checks the full set (100 = 70 + 30).
- `prompts_fp/`: the PR-Agent prompts, built with `python3 -B make_prompts.py --cases cases_fp --out prompts_fp`.
- `score_fp.py` / `score_fp.sh`: scoring.
- `selftest_fp.py`: the scorer self-test.

## Method

- **Case format.** Unchanged from the first 30: `{"name", "files": {path: (before, after)}, "bugs": [...],
  "decoys": [{file, at, words, why}]}`.
  - `at` is unique in the new file and sits on a line the PR adds.
  - Decoy `words` are 2-6 tight lower-case words (at least 4 characters, not in `GENERIC`) that a reviewer would
    use when wrongly flagging the line.
  - `check()` enforces this. It also rejects any comment near a decoy that announces why the line is fine.
- **Scoring** (`score_fp.py`, unchanged):
  - An issue is a decoy hit (a false alarm) if it is on the decoy's file and either lies within 3 lines of the
    decoy line or uses one of its words.
  - Any issue on a clean PR is a false alarm.
  - A planted bug counts as found when an issue on its file uses one of its words.
- **Decoys.** Every decoy is correct *in context*, and the reason is visible in the diff. Typical reasons: a
  validation a few lines up, an allow-list map, a middleware in the same PR, the migration that defines the unique
  index, or the PR's docs stating the rounding rule. A comment never announces the reason.
- **Dependency rule** . A case must not depend on code outside the PR in a way a careful reviewer
  could reasonably question:
  - New parameters, config keys, DB columns, env vars, routes and APIs are defined in the PR.
  - Infrastructure modules (db pool, logger, redis, HTTP errors, auth middleware, Celery app) are shown in use in
    the before-content of a changed file.
  - New libraries come with a `package.json`, `requirements.txt` or `pyproject.toml` change.
  - Changed signatures keep their old callers working, or the callers are in the PR.
- **Build.**
  - 14 builder agents (Opus 5.5) each built 5 PRs in their own scratch folder, from one shared brief. The brief
    gave the stack, the rules, and per PR a domain, decoy ideas and (for mixed PRs) the planted bug, so kinds do
    not repeat.
  - The 30 earlier cases were first reassembled byte-for-byte (header + blocks + footer). They were then fixed
    after their own review (see below), so they are no longer byte-identical; the block separators were also
    normalised to two blank lines.
- **Checks per PR** on the after tree. Stubs for modules that exist only before the PR live in the lint folders,
  never in the cases.
  - TypeScript and Vue: strict `tsc --noEmit` (`noUncheckedIndexedAccess` where used) and `vue-tsc`.
  - Tests: vitest. The React Native jest tests ran under vitest with a jest shim; two old-case tests that failed
    only under the shim were re-run under real jest + ts-jest and pass.
  - Python: pytest in a venv, plus FastAPI TestClient smoke runs.
  - Shell and CI: `bash -n`, shellcheck, actionlint, a YAML parse, and each PR's own shell test scripts against
    stubbed tools.
  - SQL: many migrations and queries ran on throw-away local PostgreSQL 16 clusters, which were deleted afterwards.
  - Every planted bug was reproduced by its builder.
  - Every prompt was checked to contain every changed file and every decoy and bug line.

## Verification (blind adversarial review, Opus 5.5 only)

How each round worked:
- Fresh `general-purpose` Opus 5.5 reviewers, 5-10 PRs each.
- PRs were renamed `PR-01..` and shuffled, so names did not reveal which were clean or mixed.
- Reviewers got only `pr.diff`, `before/` and `after/`: no case data, no notes.
- Stage 1: list every real defect and every questionable dependency.
- Stage 2: judge a list of single lines as CORRECT or DEFECT. The list holds every decoy line plus the bug lines,
  unlabelled and shuffled.
- Sonnet (a contestant) was never used to build or verify.

| Round | Scope | Planted bugs found | Real defects outside the planted bugs | Other findings |
|---|---|---|---|---|
| 1 | 70 new PRs (14 reviewers) | 22/22 | 15 (8 in clean PRs) | about 45 dependency-rule items |
| 2 | 70 new PRs (7 reviewers) | 22/22 | 6 (one of them a decoy) | dependency items |
| old | 30 earlier PRs (3 reviewers) | 8/8 | 5 in clean PRs, 1 decoy in a mixed PR | about 40 dependency items |
| 3 | 70 new PRs (7 reviewers) | 22/22 | 0 | minor dependency items only |
| final | all 100 (10 reviewers) | 30/30 (one only as a NIT) | 4 (3 in fixed old cases, 1 low race in a mixed PR) | dependency items, nits |
| closing | 41 PRs changed since the final round (5 reviewers) | 13/13 | 0 | dependency nits |
| last 1 | 9 PRs edited after the closing round (1 reviewer) | 1/1 | 2, both introduced by the late fixes (search-reindex heartbeat set before the failure check; address-split backfill moved after rollout) | 3 dependency items |
| last 2 | 4 PRs re-fixed after "last 1" (1 reviewer) | 1/1 | 1 (address-split: backfill guard and INSERT used different predicates) | 1 nit |

All findings were fixed before the next round. The fix after "last 2" (address-split 0062: copy and guard now share one predicate) was checked by its builder on a throw-away PostgreSQL 16 with complete, partial and already-copied rows, and read again by the coordinator; it had no further blind round.

Defects found in round 1:
- offline-queue (3): a hung request blocked the queue forever; persistent non-4xx statuses blocked all later
  entries; the queue was not per user.
- celery-email: a decoy was judged DEFECT, because `SMTPRecipientsRefused` also covers transient 4xx replies.
  Fixed: 4xx is now retried.
- restore-check: a test branch was never reached.
- backup-pruner: retention mixed backup kinds.
- report-filters: the date 9999-12-31 gave a 500.
- csv-import: NUL bytes gave a 500.
- In mixed PRs, beside the planted bug:
  - renewal: the docs contradicted the `//` rounding decoy.
  - release-prune: no rollback when the restart failed.
  - labels: substring matching gave false labels.
  - avatar: dotfiles were never cleaned up.
  - recipients: no rollback after a failed tenant.
  - permission-cache: the owner role could never be granted, and the router was not mounted.

Defects found in round 2:
- cart-checkout: the decoy `forEach` + `Promise.all` ran concurrent queries on one pg client. The decoy was
  replaced by one multi-row INSERT.
- csv-import: the phone regex allowed 21 characters for a `varchar(20)` column.
- webhook-dispatcher: the test did not exercise the skew check.
- restore-check: a NOTICE on stderr made cron send mail on every run.
- push-token: notification handler fields that did not exist in the pinned expo-notifications version.
- log-rotate: undeletable files were counted as deleted.

Defects found in the 30 earlier cases:
- settings-refresh: one hung poll stopped polling for good.
- attachment-store (3): a missing limits.yaml gave a 500 on every upload; the move from DB to disk had no
  migration; a file with the same sanitised name was silently overwritten.
- unread-badge: the FlatList layout took half the screen.
- One decoy line in notes-archive was judged DEFECT (`req.tenant.planId` was never set).
- About 40 dependency gaps: tables, columns, env vars, modules and changed signatures that were not shown.

Defects found in the final round (fixed old cases): export-worker left a `.part` file behind on failure;
note-preview's new guard blocked saving notes; a fixed BullMQ jobId blocked rebuilds after one failure. In a mixed
PR: the avatar cleanup raced (now a per-user `flock`).

Decoys judged DEFECT and replaced or fixed: 3 (celery-email, cart-checkout, notes-archive).

## Decoy kinds

| Decoy kind | Example PRs |
|---|---|
| SQL text built only from allow-list maps, constants or generated `$n` placeholders | invoice-search, notes-archive, sqlalchemy-report-filters, sql-partition-maintenance (`format('%I')`) |
| Value used unquoted or parsed only after a strict regex or `require_uint` | pg-backup-rotation, sh-log-rotate, deep-links, search-filters |
| `== null` / `!= null` deliberately covering undefined; SQLAlchemy `== None` | session-verify, rn-unread-badge, coupon-redeem, report-recipients |
| `\|\|` / `or` default where 0 or `''` is invalid and validated before | invoice-search, settings-loader, webhook-dispatcher, comment-thread |
| Promises or tasks collected and awaited (forEach/map async + `Promise.all`/`allSettled`, `gather(return_exceptions=True)`) | report-export-worker, digest-leader-lock, sitemap-crawler |
| POST retried with an idempotency key that the server code in the PR honours; retries only on GET; `ON CONFLICT` replays | billing-period, webhook-dispatcher, rn-offline-queue, http-retry-client |
| Best-effort cleanup or broad `catch`/`except` whose failure is logged, counted or re-raised | report-export, celery-invoice-import, tracking-crm-sync, sh-log-rotate |
| Locks and transactions released on every path (`finally` across an early return, xact advisory locks, `FOR UPDATE`, `SKIP LOCKED`) | stock-reservation, refund-credit, coupon-redeem, matview-refresh |
| Time math right on purpose (UTC day bounds, JWT exp seconds × 1000, `Date.UTC` month rollover, day counts across DST, aware datetimes) | billing-period, session-verify, vue-due-dates, notification-retry |
| Float used only for display, amounts kept in integer cents | catalog-search, money-split, pricing-table, invoice-tax |
| Integer division, floor or ceiling that is intended and documented | coupon-redeem, money-split, log-parser, backfill-migration |
| Path joins followed by realpath/commonpath containment; sanitised names; `mktemp` folders | attachment-store, report-export-worker, cli-backup-pruner, avatar-upload (download side) |
| `v-html` on DOMPurify output, Jinja `\|safe` on escaped text, CSV formula escaping | vue-note-preview, comment-thread, pdf-invoice-render, audit-log-export |
| Hash or randomness with no security role (md5/sha1 buckets, ETag, backoff jitter, A/B subject) | report-export, feature-flags, api-keys, celery-email-batch |
| A "missing" check done elsewhere in the PR (middleware, router-level dependency, RLS policy, composable) | rate-limiter-middleware, fastapi-permissions, sql-tenant-rls, form-wizard |
| Python defaults and caches that are safe (frozenset or unmutated default, `lru_cache` on a pure function) | notification-retry, webhook-intake, permission-cache, csv-import-fastapi |
| React/Vue patterns (index keys on static lists, complete deps with refs and setters, copy before sort, cleanup on unmount, abort/sequence guards, `void` on a promise that cannot reject) | rn-order-tracker, vue-infinite-list, rn-settings-toggles, task-board |
| Shell idioms (unquoted `$(…)` inside `[[ ]]`, glob on the right of `[[ == ]]`, `${VAR:?}`, `local` split from `$(…)`, `PIPESTATUS`, `ln -sfn` + `mv -T`) | sh-cert-renew-hook, sh-restore-check, sh-env-render, sh-release-prune |
| GitHub Actions (`pull_request_target` that never checks out PR code, interpolation of numeric or GitHub-generated values, per-job permissions, `cancel-in-progress` choices, `continue-on-error` on the experimental leg, `if: always()` notify) | pr-labels-workflow, gha-pr-preview, gha-matrix-tests, npm-release-workflow |
| Bounded N+1-looking loops, sequential awaits needed on one connection | tenant-usage-report, sql-partition-maintenance, vue-csv-download |
| Schema choices (partial unique index allowing duplicates of deleted rows, `CONCURRENTLY` outside a transaction, NOT NULL via a validated CHECK, idempotent backfill with `ON CONFLICT DO NOTHING`) | sql-soft-delete-unique, address-split-cleanup, matview-refresh, backfill-migration |
| Security-looking but sound (`timingSafeEqual` after a length check, unverified JWT decode used only for expiry, dummy bcrypt compare, 404 instead of 403, `eval "$(ssh-agent)"`, public `Cache-Control` on public avatars) | session-verify, rn-auth-refresh, ts-login-session, release-symlink-deploy |

## Languages

| Primary stack | PRs | clean | mixed |
|---|---|---|---|
| TypeScript / Node (Express 5, pg, ioredis, BullMQ) | 30 | 20 | 10 |
| Python (FastAPI, SQLAlchemy, Celery, scripts) | 26 | 18 | 8 |
| Vue 3 (+ Pinia) | 12 | 8 | 4 |
| React Native (Expo) | 11 | 8 | 3 |
| Shell (bash) | 9 | 7 | 2 |
| GitHub Actions | 7 | 5 | 2 |
| SQL / PostgreSQL (migration-centred) | 5 | 4 | 1 |

32 PRs carry SQL (migrations or queries). Most have tests and docs, as real PRs do.

Planted bugs: tenant scoping, Vue reactivity, `bool("false")`, deploy cancelled mid-migration, `Math.random`
token, refund cap, lock without TTL, missing timeout, off-by-one page, s vs ms, read-modify-write race,
upload path traversal, `or` on 0, mutable default, unsanitised `v-html`, stale response, float cents, effect
without cleanup, stale auth header on retry, double submit, unvalidated keep count, secrets written before chmod,
Actions script injection, non-terminating backfill, truncating VAT, open redirect, stale permission cache,
unanchored regex, `shell=True` injection, session fixation.

## Caveats

- **Same model family.** Opus 5.5 built and judged the cases. A judge from another family might disagree on some
  lines. Sonnet is excluded by rule because it is a contestant.
- **Reviewers never run out of remarks.** After round 3 the reviewers found no real defect beyond the planted
  bugs, but each round still produced low-level dependency remarks. These were made visible in before-content or
  docs, or accepted as out of scope:
  - repository settings (GitHub environments, secrets, repository variables), documented in the PR docs;
  - lockfile changes, not included;
  - CSS variables from the global stylesheet;
  - well-known servers outside the repo (universal-link files, EAS project id);
  - the `/reset-password` front-end route in password-reset.
- **Strict test-runner layout.** Some Python PRs need `python -m pytest`, because their pytest path config is not
  part of the PR. React Native tests are written for jest-expo and were run under a vitest shim.
- **Nits left in.** The address-split 0061 index has no `IF NOT EXISTS`; its header documents how to drop an invalid
  index left by an aborted build. offline-queue is a library with no screen calling it yet. app-lock fails closed when the lock setting
  cannot be read.
- **Scoring by words.** As in the other tracks, a decoy hit also counts an unrelated issue that uses a decoy word in
  the same file, so the decoy-hit number is an upper bound. The "clean PRs with any issue" number has no such
  ambiguity.
- **Builder notes.** Per-group notes and review reports were not kept;
  this file summarises them.
