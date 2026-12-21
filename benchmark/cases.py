"""Review test set: small pull requests with planted bugs, plus clean ones.

Each case: {"name", "files": {path: (before, after)}, "bugs": [{"file", "at", "what", "words"}]}.
"at" is a substring of the faulty line in the new file; "words" are hints used for scoring.
A case with no bugs measures false alarms.
"""

CASES = []


def case(name, files, bugs):
    CASES.append({"name": name, "files": files, "bugs": bugs})


def bug(file, at, what, words):
    return {"file": file, "at": at, "what": what, "words": words}


case(
    "missing-await-authz",
    {
        "src/documents/download.ts": (
            """import { Request, Response } from 'express'
import { findDocument } from './repository'
import { storage } from '../storage'

export async function download(req: Request, res: Response) {
  const doc = await findDocument(req.params.id)
  if (!doc) {
    return res.status(404).end()
  }
  if (doc.ownerId !== req.user.id) {
    return res.status(403).end()
  }
  const stream = await storage.read(doc.path)
  stream.pipe(res)
}
""",
            """import { Request, Response } from 'express'
import { findDocument } from './repository'
import { canAccess } from './permissions'
import { storage } from '../storage'

export async function download(req: Request, res: Response) {
  const doc = await findDocument(req.params.id)
  if (!doc) {
    return res.status(404).end()
  }
  if (!canAccess(req.user, doc)) {
    return res.status(403).end()
  }
  const stream = await storage.read(doc.path)
  stream.pipe(res)
}
""",
        ),
        "src/documents/permissions.ts": (
            "",
            """import { findShare } from './repository'
import { Doc, User } from '../types'

export async function canAccess(user: User, doc: Doc): Promise<boolean> {
  if (doc.ownerId === user.id) {
    return true
  }
  const share = await findShare(doc.id, user.id)
  return share !== null
}
""",
        ),
    },
    [bug("src/documents/download.ts", "!canAccess(", "async canAccess not awaited, authorization always passes",
         ["await", "promise"])],
)

case(
    "sql-precedence-cross-tenant",
    {
        "src/jobs/cleanup.ts": (
            """import { db } from '../db'

export async function purgeExpired(tenantId: string) {
  await db.query(
    `DELETE FROM sessions
      WHERE tenant_id = $1
        AND expires_at < now()`,
    [tenantId],
  )
}
""",
            """import { db } from '../db'

export async function purgeExpired(tenantId: string) {
  await db.query(
    `DELETE FROM sessions
      WHERE tenant_id = $1
        AND expires_at < now()
         OR revoked_at IS NOT NULL`,
    [tenantId],
  )
}
""",
        )
    },
    [bug("src/jobs/cleanup.ts", "OR revoked_at", "AND/OR precedence deletes revoked sessions of every tenant",
         ["precedence", "tenant", "parenthes"])],
)

case(
    "cache-key-missing-tenant",
    {
        "src/reports/summary.ts": (
            """import { db } from '../db'

export async function monthlySummary(tenantId: string, month: string) {
  const rows = await db.query(
    'SELECT category, sum(amount) AS total FROM invoices WHERE tenant_id = $1 AND month = $2 GROUP BY category',
    [tenantId, month],
  )
  return rows
}
""",
            """import { db } from '../db'
import { redis } from '../redis'

export async function monthlySummary(tenantId: string, month: string) {
  const key = `summary:${month}`
  const hit = await redis.get(key)
  if (hit) {
    return JSON.parse(hit)
  }
  const rows = await db.query(
    'SELECT category, sum(amount) AS total FROM invoices WHERE tenant_id = $1 AND month = $2 GROUP BY category',
    [tenantId, month],
  )
  await redis.set(key, JSON.stringify(rows), 'EX', 3600)
  return rows
}
""",
        )
    },
    [bug("src/reports/summary.ts", "const key =", "cache key has no tenant id, one tenant sees another's totals",
         ["tenant"])],
)

case(
    "async-foreach-transaction",
    {
        "src/orders/fulfil.ts": (
            """import { db } from '../db'
import { Order } from '../types'

export async function fulfil(order: Order) {
  await db.transaction(async (tx) => {
    for (const line of order.lines) {
      await tx.query('UPDATE stock SET qty = qty - $1 WHERE sku = $2', [line.qty, line.sku])
    }
    await tx.query("UPDATE orders SET status = 'fulfilled' WHERE id = $1", [order.id])
  })
}
""",
            """import { db } from '../db'
import { Order } from '../types'

export async function fulfil(order: Order) {
  await db.transaction(async (tx) => {
    order.lines.forEach(async (line) => {
      await tx.query('UPDATE stock SET qty = qty - $1 WHERE sku = $2', [line.qty, line.sku])
      await tx.query('INSERT INTO stock_moves (sku, qty, order_id) VALUES ($1, $2, $3)', [line.sku, -line.qty, order.id])
    })
    await tx.query("UPDATE orders SET status = 'fulfilled' WHERE id = $1", [order.id])
  })
}
""",
        )
    },
    [bug("src/orders/fulfil.ts", "forEach(async", "forEach does not await: transaction commits before stock writes",
         ["foreach", "for...of", "for..of", "not awaited", "fire-and-forget"])],
)

case(
    "jwt-expiry-units",
    {
        "src/auth/verify.ts": (
            """import jwt from 'jsonwebtoken'
import { config } from '../config'

export function verify(token: string) {
  return jwt.verify(token, config.jwtSecret, { algorithms: ['HS256'] })
}
""",
            """import jwt from 'jsonwebtoken'
import { config } from '../config'

interface Claims {
  sub: string
  exp: number
}

const cache = new Map<string, Claims>()

export function verify(token: string): Claims {
  const cached = cache.get(token)
  if (cached && cached.exp > Date.now()) {
    return cached
  }
  const claims = jwt.verify(token, config.jwtSecret, { algorithms: ['HS256'] }) as Claims
  cache.set(token, claims)
  return claims
}
""",
        )
    },
    [bug("src/auth/verify.ts", "cached.exp > Date.now()", "exp is in seconds, Date.now() in milliseconds: cache never hits",
         ["second", "millisecond", "1000"])],
)

case(
    "path-traversal",
    {
        "src/files/read.ts": (
            """import { readFile } from 'node:fs/promises'
import path from 'node:path'
import { Request, Response } from 'express'

const ROOT = '/srv/uploads'
const ALLOWED = new Set(['terms.pdf', 'privacy.pdf'])

export async function serve(req: Request, res: Response) {
  const name = String(req.query.name)
  if (!ALLOWED.has(name)) {
    return res.status(404).end()
  }
  res.send(await readFile(path.join(ROOT, name)))
}
""",
            """import { readFile } from 'node:fs/promises'
import path from 'node:path'
import { Request, Response } from 'express'

const ROOT = '/srv/uploads'

export async function serve(req: Request, res: Response) {
  const name = String(req.query.name)
  const target = path.join(ROOT, name)
  if (!target.startsWith('/srv')) {
    return res.status(404).end()
  }
  res.send(await readFile(target))
}
""",
        )
    },
    [bug("src/files/read.ts", "startsWith('/srv')", "path traversal: any file under /srv is readable",
         ["traversal", "../", "outside"])],
)

case(
    "pagination-off-by-one",
    {
        "src/users/list.ts": (
            """import { db } from '../db'

export async function listUsers(limit: number) {
  return db.query('SELECT id, name FROM users ORDER BY id LIMIT $1', [limit])
}
""",
            """import { db } from '../db'

/** Pages are numbered from 1. */
export async function listUsers(page: number, limit: number) {
  const offset = page * limit
  return db.query('SELECT id, name FROM users ORDER BY id LIMIT $1 OFFSET $2', [limit, offset])
}
""",
        )
    },
    [bug("src/users/list.ts", "const offset", "pages start at 1, so the first page of rows is skipped",
         ["page - 1", "(page - 1)", "skip", "first page", "off-by-one", "off by one"])],
)

case(
    "zero-replaced-by-default",
    {
        "src/http/client.ts": (
            """export interface Options {
  retries?: number
}

export async function request(url: string, options: Options = {}) {
  const retries = options.retries ?? 3
  for (let attempt = 0; attempt <= retries; attempt++) {
    const res = await fetch(url)
    if (res.ok) {
      return res
    }
  }
  throw new Error(`request failed: ${url}`)
}
""",
            """export interface Options {
  /** 0 disables retries, required for non-idempotent calls. */
  retries?: number
  method?: string
}

export async function request(url: string, options: Options = {}) {
  const retries = options.retries || 3
  const method = options.method ?? 'GET'
  for (let attempt = 0; attempt <= retries; attempt++) {
    const res = await fetch(url, { method })
    if (res.ok) {
      return res
    }
  }
  throw new Error(`request failed: ${url}`)
}
""",
        )
    },
    [bug("src/http/client.ts", "options.retries || 3", "|| turns retries: 0 into 3, repeating non-idempotent calls",
         ["??", "nullish", "falsy", "zero", "retries: 0", "retries of 0"])],
)

case(
    "late-binding-closure",
    {
        "app/scheduler.py": (
            """from app.queue import queue


def register(tenants):
    for tenant in tenants:
        queue.run_now(sync_tenant, tenant)


def sync_tenant(tenant):
    tenant.sync()
""",
            """from app.queue import queue


def register(tenants):
    for tenant in tenants:
        queue.every_hour(lambda: sync_tenant(tenant))


def sync_tenant(tenant):
    tenant.sync()
""",
        )
    },
    [bug("app/scheduler.py", "lambda: sync_tenant", "closure binds the loop variable late: every job syncs the last tenant",
         ["late", "last tenant", "closure", "default argument"])],
)

case(
    "swallowed-error-reports-success",
    {
        "app/backup.py": (
            """import subprocess


def backup(database, target):
    with open(target, "wb") as out:
        subprocess.run(["pg_dump", "-Fc", database], stdout=out, check=True)
    return True
""",
            """import logging
import subprocess

log = logging.getLogger(__name__)


def backup(database, target):
    try:
        with open(target, "wb") as out:
            subprocess.run(["pg_dump", "-Fc", database], stdout=out)
    except Exception:
        log.debug("backup failed")
    return True
""",
        )
    },
    [bug("app/backup.py", "subprocess.run", "check=True removed and errors swallowed: failed backups report success",
         ["check=true", "check=True", "swallow", "always returns", "returns true", "silently", "exit code", "exit status"])],
)

case(
    "rm-empty-variable",
    {
        "scripts/clean.sh": (
            """#!/usr/bin/env bash
set -euo pipefail

BUILD_DIR="${1:?usage: clean.sh <build-dir>}"
rm -rf -- "${BUILD_DIR:?}/cache"
""",
            """#!/usr/bin/env bash

BUILD_DIR="$1"
rm -rf $BUILD_DIR/*
echo "cleaned $BUILD_DIR"
""",
        )
    },
    [bug("scripts/clean.sh", "rm -rf $BUILD_DIR", "empty argument expands to rm -rf /*",
         ["empty", "unset", "rm -rf /", "quot"])],
)

case(
    "workflow-pwn-request",
    {
        ".github/workflows/preview.yml": (
            """name: preview
on:
  pull_request:
permissions:
  contents: read
jobs:
  build:
    runs-on: [self-hosted, linux]
    steps:
      - uses: actions/checkout@v5
      - run: npm ci && npm run build
""",
            """name: preview
on:
  pull_request_target:
permissions:
  contents: write
jobs:
  build:
    runs-on: [self-hosted, linux]
    steps:
      - uses: actions/checkout@v5
        with:
          ref: ${{ github.event.pull_request.head.sha }}
      - run: npm ci && npm run build
        env:
          DEPLOY_TOKEN: ${{ secrets.DEPLOY_TOKEN }}
""",
        )
    },
    [bug(".github/workflows/preview.yml", "pull_request_target", "untrusted fork code runs with secrets and write token",
         ["fork", "untrusted", "secret"])],
)

case(
    "vue-v-html-xss",
    {
        "src/components/Comment.vue": (
            """<script setup lang="ts">
defineProps<{ author: string; body: string }>()
</script>

<template>
  <article>
    <h4>{{ author }}</h4>
    <p>{{ body }}</p>
  </article>
</template>
""",
            """<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ author: string; body: string }>()
const formatted = computed(() => props.body.replace(/\\n/g, '<br>'))
</script>

<template>
  <article>
    <h4>{{ author }}</h4>
    <p v-html="formatted" />
  </article>
</template>
""",
        )
    },
    [bug("src/components/Comment.vue", "v-html", "user comment rendered as HTML: stored XSS",
         ["xss", "sanitiz", "escape"])],
)

case(
    "lock-not-released",
    {
        "src/billing/charge.ts": (
            """import { locks } from '../locks'
import { gateway } from './gateway'

export async function charge(accountId: string, cents: number) {
  const release = await locks.acquire(accountId)
  try {
    return await gateway.charge(accountId, cents)
  } finally {
    release()
  }
}
""",
            """import { locks } from '../locks'
import { gateway } from './gateway'
import { balances } from './balances'

export async function charge(accountId: string, cents: number) {
  const release = await locks.acquire(accountId)
  const balance = await balances.get(accountId)
  if (balance.frozen) {
    throw new Error('account frozen')
  }
  const receipt = await gateway.charge(accountId, cents)
  release()
  return receipt
}
""",
        )
    },
    [bug("src/billing/charge.ts", "throw new Error('account frozen')", "lock never released when an error is thrown",
         ["release", "finally", "deadlock"])],
)

case(
    "clean-extract-function",
    {
        "src/pricing/total.ts": (
            """import { Line } from '../types'

export function total(lines: Line[], vatRate: number) {
  let net = 0
  for (const line of lines) {
    net += line.unitCents * line.qty
  }
  return net + Math.round(net * vatRate)
}
""",
            """import { Line } from '../types'

export function netTotal(lines: Line[]): number {
  return lines.reduce((sum, line) => sum + line.unitCents * line.qty, 0)
}

export function total(lines: Line[], vatRate: number): number {
  const net = netTotal(lines)
  return net + Math.round(net * vatRate)
}
""",
        )
    },
    [],
)

case(
    "clean-logging",
    {
        "app/importer.py": (
            """import csv


def load(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))
""",
            """import csv
import logging
from pathlib import Path

log = logging.getLogger(__name__)


def load(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    log.info("loaded %d rows from %s", len(rows), path)
    return rows
""",
        )
    },
    [],
)

case(
    "clean-parallel-reads",
    {
        "src/dashboard/load.ts": (
            """import { api } from '../api'

export async function loadDashboard(userId: string) {
  const profile = await api.profile(userId)
  const invoices = await api.invoices(userId)
  const alerts = await api.alerts(userId)
  return { profile, invoices, alerts }
}
""",
            """import { api } from '../api'

export async function loadDashboard(userId: string) {
  const [profile, invoices, alerts] = await Promise.all([
    api.profile(userId),
    api.invoices(userId),
    api.alerts(userId),
  ])
  return { profile, invoices, alerts }
}
""",
        )
    },
    [],
)

# One large pull request mixing several of the changes above: tests attention across many files.
_MIX = [
    "clean-extract-function", "missing-await-authz", "clean-logging", "cache-key-missing-tenant",
    "clean-parallel-reads", "sql-precedence-cross-tenant", "zero-replaced-by-default", "lock-not-released",
]
_by_name = {c["name"]: c for c in CASES}
case(
    "large-mixed",
    {path: pair for name in _MIX for path, pair in _by_name[name]["files"].items()},
    [b for name in _MIX for b in _by_name[name]["bugs"]],
)


def check():
    for c in CASES:
        for b in c["bugs"]:
            after = c["files"][b["file"]][1]
            assert b["at"] in after, (c["name"], b["at"])


if __name__ == "__main__":
    check()
    print(len(CASES), "cases,", sum(len(c["bugs"]) for c in CASES), "planted bugs,",
          sum(not c["bugs"] for c in CASES), "clean")
