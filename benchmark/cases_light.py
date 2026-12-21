"""Light-task test set: small pull requests with ground truth for PR type, Conventional Commits and missing tests.

Each case: {"name", "type", "title", "body", "branch", "commits", "files": {path: (before, after)},
            "conventional", "needs_tests", "has_tests", "missing_tests"}

type          one of TYPES, the single clear kind of change.
title         PR title as it would be on GitHub (for a one-commit PR: the commit subject).
body          PR description written by the author ("" is common).
commits       full commit messages, subject first. Every commit agrees with the title on conventional.
conventional  True when the title is a valid Conventional Commits header: type(scope)!: description.
needs_tests   True when the change alters behaviour of source code (new feature, bug fix), where tests are expected.
              False for docs, CI, dependency bumps, behaviour-preserving refactors and pure test PRs.
has_tests     computed from the changed paths (see is_test_path), never typed by hand.
missing_tests needs_tests and not has_tests. This is the flag the models are asked for.

The last case sorts last on purpose: bench.py reuses the last prompt file for its two-request parallel test,
so the large PR must be the last "<case>__describe" file.
"""

import re

TYPES = ["bugfix", "feature", "docs", "tests", "refactor", "dependencies", "ci"]

# PR-Agent custom labels (config.enable_custom_labels + custom_labels): key = lowercased name with "_".
LABELS = {
    "bugfix": ("Bug fix", "Fixes a bug in the code"),
    "feature": ("Feature", "Adds a new feature or capability"),
    "docs": ("Documentation", "Adds or changes documentation only"),
    "tests": ("Tests", "Adds or changes tests only"),
    "refactor": ("Refactor", "Restructures code without changing its behavior"),
    "dependencies": ("Dependencies", "Updates or changes package dependencies"),
    "ci": ("CI", "Changes CI/CD pipelines, workflows or build scripts"),
}

# What PR-Agent's built-in /describe type list (Bug fix, Tests, Enhancement, Documentation, Other) can say.
NATIVE_TYPES = {
    "bugfix": {"Bug fix"},
    "feature": {"Enhancement"},
    "docs": {"Documentation"},
    "tests": {"Tests"},
    "refactor": {"Enhancement", "Other"},
    "dependencies": {"Other"},
    "ci": {"Other"},
}

CONVENTIONAL = re.compile(
    r"^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(\([A-Za-z0-9_./-]+\))?!?: \S")
TEST_PATH = re.compile(r"(^|/)(tests?|__tests__)/|\.(test|spec)\.[jt]sx?$|(^|/)test_[^/]*\.py$|_test\.py$|\.bats$")

CASES = []


def is_test_path(path):
    return bool(TEST_PATH.search(path))


def case(name, type, title, branch, commits, files, conventional, needs_tests, body=""):
    has_tests = any(is_test_path(path) for path in files)
    CASES.append({
        "name": name, "type": type, "title": title, "body": body, "branch": branch, "commits": commits,
        "files": files, "conventional": conventional, "needs_tests": needs_tests,
        "has_tests": has_tests, "missing_tests": needs_tests and not has_tests,
    })


# ---------------------------------------------------------------------------------------------- bug fixes

case(
    "fix-pagination-zero-size", "bugfix",
    "fix(pagination): return all items when page_size is 0",
    "fix/pagination-zero-page-size",
    ["fix(pagination): return all items when page_size is 0\n\n"
     "ceil(total / page_size) raised ZeroDivisionError for ?page_size=0. Treat 0 as \"no paging\"."],
    {
        "src/api/pagination.py": (
            '''"""Helpers for paginated list endpoints."""

from dataclasses import dataclass
from math import ceil


@dataclass
class Page:
    items: list
    page: int
    page_size: int
    total: int
    pages: int


def paginate(items: list, page: int = 1, page_size: int = 20) -> Page:
    total = len(items)
    pages = ceil(total / page_size)
    start = (page - 1) * page_size
    return Page(items[start:start + page_size], page, page_size, total, pages)
''',
            '''"""Helpers for paginated list endpoints."""

from dataclasses import dataclass
from math import ceil


@dataclass
class Page:
    items: list
    page: int
    page_size: int
    total: int
    pages: int


def paginate(items: list, page: int = 1, page_size: int = 20) -> Page:
    total = len(items)
    if page_size <= 0:
        # page_size=0 means "no paging": everything on a single page
        return Page(list(items), 1, total, total, 1 if total else 0)
    pages = ceil(total / page_size)
    start = (page - 1) * page_size
    return Page(items[start:start + page_size], page, page_size, total, pages)
''',
        ),
        "tests/test_pagination.py": (
            '''from src.api.pagination import paginate


def test_first_page():
    page = paginate(list(range(45)), page=1, page_size=20)
    assert page.items == list(range(20))
    assert page.pages == 3


def test_last_page_is_short():
    page = paginate(list(range(45)), page=3, page_size=20)
    assert page.items == list(range(40, 45))
''',
            '''from src.api.pagination import paginate


def test_first_page():
    page = paginate(list(range(45)), page=1, page_size=20)
    assert page.items == list(range(20))
    assert page.pages == 3


def test_last_page_is_short():
    page = paginate(list(range(45)), page=3, page_size=20)
    assert page.items == list(range(40, 45))


def test_zero_page_size_returns_everything():
    page = paginate(list(range(5)), page=1, page_size=0)
    assert page.items == list(range(5))
    assert page.pages == 1


def test_zero_page_size_on_empty_list():
    page = paginate([], page=1, page_size=0)
    assert page.items == []
    assert page.pages == 0
''',
        ),
    },
    conventional=True, needs_tests=True,
)

case(
    "fix-initials-missing-name", "bugfix",
    "Fix crash on profile page for users without a name",
    "bugfix/profile-initials-crash",
    ["Fix crash on profile page for users without a name\n\n"
     "name is optional on Profile but userInitials() called split() on it. Fall back to the email prefix."],
    {
        "src/components/userInitials.ts": (
            """export interface Profile {
  id: string
  name?: string
  email: string
}

/** Two-letter badge shown next to the avatar, e.g. "Ada Lovelace" -> "AL". */
export function userInitials(profile: Profile): string {
  return profile.name
    .split(' ')
    .map((part) => part[0].toUpperCase())
    .join('')
    .slice(0, 2)
}
""",
            """export interface Profile {
  id: string
  name?: string
  email: string
}

/** Two-letter badge shown next to the avatar, e.g. "Ada Lovelace" -> "AL". */
export function userInitials(profile: Profile): string {
  const source = profile.name?.trim() || profile.email.split('@')[0]
  return source
    .split(/[\\s._-]+/)
    .filter(Boolean)
    .map((part) => part[0].toUpperCase())
    .join('')
    .slice(0, 2)
}
""",
        ),
    },
    conventional=False, needs_tests=True,
    body="Users who signed up with only an email get a white screen on /profile. Falls back to the email prefix.",
)

# ------------------------------------------------------------------------------------------------ features

case(
    "add-dark-mode-toggle", "feature",
    "feat(ui): add dark mode toggle to settings",
    "feature/dark-mode",
    ["feat(ui): add dark mode toggle to settings"],
    {
        "src/composables/useTheme.ts": (
            "",
            """import { ref, watchEffect } from 'vue'

export type Theme = 'light' | 'dark'

const stored = localStorage.getItem('theme') as Theme | null
const theme = ref<Theme>(
  stored ?? (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'),
)

watchEffect(() => {
  document.documentElement.dataset.theme = theme.value
  localStorage.setItem('theme', theme.value)
})

export function useTheme() {
  const toggle = () => {
    theme.value = theme.value === 'dark' ? 'light' : 'dark'
  }
  return { theme, toggle }
}
""",
        ),
        "src/components/ThemeToggle.vue": (
            "",
            """<script setup lang="ts">
import { useTheme } from '../composables/useTheme'

const { theme, toggle } = useTheme()
</script>

<template>
  <button
    type="button"
    class="theme-toggle"
    :aria-pressed="theme === 'dark'"
    @click="toggle"
  >
    {{ theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode' }}
  </button>
</template>
""",
        ),
        "src/views/SettingsView.vue": (
            """<script setup lang="ts">
import ProfileForm from '../components/ProfileForm.vue'
import NotificationSettings from '../components/NotificationSettings.vue'
</script>

<template>
  <main class="settings">
    <h1>Settings</h1>
    <ProfileForm />
    <NotificationSettings />
  </main>
</template>
""",
            """<script setup lang="ts">
import ProfileForm from '../components/ProfileForm.vue'
import NotificationSettings from '../components/NotificationSettings.vue'
import ThemeToggle from '../components/ThemeToggle.vue'
</script>

<template>
  <main class="settings">
    <h1>Settings</h1>
    <ProfileForm />
    <NotificationSettings />
    <section>
      <h2>Appearance</h2>
      <ThemeToggle />
    </section>
  </main>
</template>
""",
        ),
    },
    conventional=True, needs_tests=True,
    body="Remembers the choice in localStorage and follows the OS setting on first visit.",
)

case(
    "add-import-dry-run", "feature",
    "Add --dry-run flag to the import command",
    "feature/import-dry-run",
    ["Add --dry-run flag to the import command",
     "Print what would be imported in dry-run mode"],
    {
        "src/cli/importCommand.ts": (
            """import { readFile } from 'node:fs/promises'
import { parseArgs } from 'node:util'
import { parseCsv } from '../import/csv'
import { importRecords } from '../import/importer'

export async function main(argv: string[]) {
  const { values, positionals } = parseArgs({
    args: argv,
    options: { verbose: { type: 'boolean', short: 'v' } },
    allowPositionals: true,
  })
  const text = await readFile(positionals[0], 'utf8')
  const rows = parseCsv(text)
  const result = await importRecords(rows)
  if (values.verbose) {
    console.log(JSON.stringify(result.details, null, 2))
  }
  console.log(`imported ${result.created} records, ${result.skipped} skipped`)
}
""",
            """import { readFile } from 'node:fs/promises'
import { parseArgs } from 'node:util'
import { parseCsv } from '../import/csv'
import { importRecords } from '../import/importer'

export async function main(argv: string[]) {
  const { values, positionals } = parseArgs({
    args: argv,
    options: {
      verbose: { type: 'boolean', short: 'v' },
      'dry-run': { type: 'boolean', default: false },
    },
    allowPositionals: true,
  })
  const text = await readFile(positionals[0], 'utf8')
  const rows = parseCsv(text)
  const dryRun = values['dry-run'] === true
  const result = await importRecords(rows, { dryRun })
  if (values.verbose) {
    console.log(JSON.stringify(result.details, null, 2))
  }
  const verb = dryRun ? 'would import' : 'imported'
  console.log(`${verb} ${result.created} records, ${result.skipped} skipped`)
}
""",
        ),
        "src/import/importer.ts": (
            """import { db } from '../db'
import { validateRow, Row } from './validate'

export interface ImportResult {
  created: number
  skipped: number
  details: { row: number; reason: string }[]
}

export async function importRecords(rows: Row[]): Promise<ImportResult> {
  const result: ImportResult = { created: 0, skipped: 0, details: [] }
  for (const [index, row] of rows.entries()) {
    const problem = validateRow(row)
    if (problem) {
      result.skipped += 1
      result.details.push({ row: index + 1, reason: problem })
      continue
    }
    await db.records.insert(row)
    result.created += 1
  }
  return result
}
""",
            """import { db } from '../db'
import { validateRow, Row } from './validate'

export interface ImportResult {
  created: number
  skipped: number
  details: { row: number; reason: string }[]
}

export interface ImportOptions {
  /** Validate and count rows without writing to the database. */
  dryRun?: boolean
}

export async function importRecords(rows: Row[], options: ImportOptions = {}): Promise<ImportResult> {
  const result: ImportResult = { created: 0, skipped: 0, details: [] }
  for (const [index, row] of rows.entries()) {
    const problem = validateRow(row)
    if (problem) {
      result.skipped += 1
      result.details.push({ row: index + 1, reason: problem })
      continue
    }
    if (!options.dryRun) {
      await db.records.insert(row)
    }
    result.created += 1
  }
  return result
}
""",
        ),
    },
    conventional=False, needs_tests=True,
)

# ------------------------------------------------------------------------------------------------- docs

case(
    "docs-env-variables", "docs",
    "docs: document required environment variables",
    "docs/env-variables",
    ["docs: document required environment variables"],
    {
        "README.md": (
            """# invoice-service

Small service that stores invoices and renders them as PDF.

## Getting started

```sh
npm install
npm run dev
```

The API listens on port 3000.

## Tests

```sh
npm test
```
""",
            """# invoice-service

Small service that stores invoices and renders them as PDF.

## Getting started

```sh
npm install
cp .env.example .env
npm run dev
```

The API listens on port 3000.

## Configuration

All settings come from environment variables. The service refuses to start when a required one is missing.

| Variable | Required | Default | Description |
|---|---|---|---|
| `DATABASE_URL` | yes | | PostgreSQL connection string |
| `JWT_SECRET` | yes | | Secret used to sign session tokens |
| `PORT` | no | `3000` | HTTP port |
| `PDF_TIMEOUT_MS` | no | `10000` | Maximum time to render one PDF |
| `LOG_LEVEL` | no | `info` | `debug`, `info`, `warn` or `error` |

## Tests

```sh
npm test
```
""",
        ),
    },
    conventional=True, needs_tests=False,
)

case(
    "docs-pagination-guide", "docs",
    "Explain pagination parameters in the API guide",
    "docs/pagination-guide",
    ["Explain pagination parameters in the API guide"],
    {
        "docs/api.md": (
            """# API guide

## Listing invoices

`GET /invoices` returns the invoices of the current tenant, newest first.

Query parameters:

- `status`: `draft`, `sent` or `paid`
- `page`
- `page_size`
""",
            """# API guide

## Listing invoices

`GET /invoices` returns the invoices of the current tenant, newest first.

Query parameters:

- `status`: `draft`, `sent` or `paid`
- `page`: 1-based page number, default `1`
- `page_size`: items per page, default `20`, maximum `100`. `0` disables paging and returns every item.

The response contains `items`, `total` and `pages`. To read everything, request pages until
`page` equals `pages`.

```sh
curl -H "Authorization: Bearer $TOKEN" "https://api.example.com/invoices?status=paid&page=2&page_size=50"
```
""",
        ),
        "src/api/pagination.py": (
            '''def paginate(items: list, page: int = 1, page_size: int = 20) -> Page:
    """Return one page of items."""
    total = len(items)
    pages = -(-total // page_size)
    start = (page - 1) * page_size
    return Page(items[start:start + page_size], page, page_size, total, pages)
''',
            '''def paginate(items: list, page: int = 1, page_size: int = 20) -> Page:
    """Return one page of items.

    page is 1-based. page_size must be at least 1; the API layer rejects other values
    before calling this function. pages is the number of non-empty pages.
    """
    total = len(items)
    pages = -(-total // page_size)
    start = (page - 1) * page_size
    return Page(items[start:start + page_size], page, page_size, total, pages)
''',
        ),
    },
    conventional=False, needs_tests=False,
)

# ------------------------------------------------------------------------------------------------ tests

case(
    "tests-parser-edge-cases", "tests",
    "test(parser): cover empty and malformed input",
    "test/parser-edge-cases",
    ["test(parser): cover empty and malformed input"],
    {
        "tests/test_parser.py": (
            '''import pytest

from src.parser import ParseError, parse_amount


def test_plain_number():
    assert parse_amount("12.50") == 1250


def test_thousands_separator():
    assert parse_amount("1,200.00") == 120000
''',
            '''import pytest

from src.parser import ParseError, parse_amount


def test_plain_number():
    assert parse_amount("12.50") == 1250


def test_thousands_separator():
    assert parse_amount("1,200.00") == 120000


@pytest.mark.parametrize("text", ["", "   ", "\\n"])
def test_blank_input_is_rejected(text):
    with pytest.raises(ParseError):
        parse_amount(text)


@pytest.mark.parametrize("text", ["abc", "12.5.0", "1,2,3", "--4", "12 EUR"])
def test_malformed_input_is_rejected(text):
    with pytest.raises(ParseError):
        parse_amount(text)


def test_negative_amount():
    assert parse_amount("-3.10") == -310


def test_surrounding_whitespace_is_ignored():
    assert parse_amount("  7.00 ") == 700
''',
        ),
    },
    conventional=True, needs_tests=False,
)

case(
    "tests-format-price", "tests",
    "Add unit tests for formatPrice",
    "add-formatprice-tests",
    ["Add unit tests for formatPrice", "Fix test name typo"],
    {
        "src/lib/formatPrice.test.ts": (
            "",
            """import { describe, expect, it } from 'vitest'
import { formatPrice } from './formatPrice'

describe('formatPrice', () => {
  it('formats whole amounts with two decimals', () => {
    expect(formatPrice(1200, 'EUR')).toBe('12.00 EUR')
  })

  it('rounds half cents up', () => {
    expect(formatPrice(1005, 'USD')).toBe('10.05 USD')
  })

  it('handles zero', () => {
    expect(formatPrice(0, 'EUR')).toBe('0.00 EUR')
  })

  it('keeps the sign of negative amounts', () => {
    expect(formatPrice(-250, 'EUR')).toBe('-2.50 EUR')
  })

  it('throws for non-integer cents', () => {
    expect(() => formatPrice(10.5, 'EUR')).toThrow()
  })
})
""",
        ),
    },
    conventional=False, needs_tests=False,
    body="formatPrice had no coverage at all.",
)

# ---------------------------------------------------------------------------------------------- refactor

case(
    "refactor-order-validation", "refactor",
    "refactor(orders): extract shared validation helper",
    "refactor/order-validation",
    ["refactor(orders): extract shared validation helper\n\nNo behaviour change."],
    {
        "src/orders/validateOrder.ts": (
            "",
            """import { OrderInput } from './types'

export function validateOrder(input: OrderInput): string[] {
  const errors: string[] = []
  if (!input.customerId) {
    errors.push('customerId is required')
  }
  if (input.lines.length === 0) {
    errors.push('an order needs at least one line')
  }
  for (const line of input.lines) {
    if (line.quantity <= 0) {
      errors.push(`quantity of ${line.sku} must be positive`)
    }
  }
  return errors
}
""",
        ),
        "src/orders/createOrder.ts": (
            """import { db } from '../db'
import { OrderInput } from './types'

export async function createOrder(input: OrderInput) {
  const errors: string[] = []
  if (!input.customerId) {
    errors.push('customerId is required')
  }
  if (input.lines.length === 0) {
    errors.push('an order needs at least one line')
  }
  for (const line of input.lines) {
    if (line.quantity <= 0) {
      errors.push(`quantity of ${line.sku} must be positive`)
    }
  }
  if (errors.length > 0) {
    throw new Error(errors.join('; '))
  }
  return db.orders.insert(input)
}
""",
            """import { db } from '../db'
import { OrderInput } from './types'
import { validateOrder } from './validateOrder'

export async function createOrder(input: OrderInput) {
  const errors = validateOrder(input)
  if (errors.length > 0) {
    throw new Error(errors.join('; '))
  }
  return db.orders.insert(input)
}
""",
        ),
        "src/orders/updateOrder.ts": (
            """import { db } from '../db'
import { OrderInput } from './types'

export async function updateOrder(id: string, input: OrderInput) {
  const errors: string[] = []
  if (!input.customerId) {
    errors.push('customerId is required')
  }
  if (input.lines.length === 0) {
    errors.push('an order needs at least one line')
  }
  for (const line of input.lines) {
    if (line.quantity <= 0) {
      errors.push(`quantity of ${line.sku} must be positive`)
    }
  }
  if (errors.length > 0) {
    throw new Error(errors.join('; '))
  }
  return db.orders.update(id, input)
}
""",
            """import { db } from '../db'
import { OrderInput } from './types'
import { validateOrder } from './validateOrder'

export async function updateOrder(id: string, input: OrderInput) {
  const errors = validateOrder(input)
  if (errors.length > 0) {
    throw new Error(errors.join('; '))
  }
  return db.orders.update(id, input)
}
""",
        ),
        "tests/orders/validateOrder.test.ts": (
            "",
            """import { describe, expect, it } from 'vitest'
import { validateOrder } from '../../src/orders/validateOrder'

describe('validateOrder', () => {
  it('accepts a complete order', () => {
    expect(validateOrder({ customerId: 'c1', lines: [{ sku: 'A', quantity: 2 }] })).toEqual([])
  })

  it('reports every problem at once', () => {
    expect(validateOrder({ customerId: '', lines: [] })).toEqual([
      'customerId is required',
      'an order needs at least one line',
    ])
  })
})
""",
        ),
    },
    conventional=True, needs_tests=False,
)

case(
    "refactor-deploy-functions", "refactor",
    "Split deploy script into functions",
    "refactor/deploy-script",
    ["Split deploy script into functions"],
    {
        "scripts/deploy.sh": (
            """#!/usr/bin/env bash
set -euo pipefail

HOST="${DEPLOY_HOST:?DEPLOY_HOST is required}"
APP_DIR=/srv/app
RELEASE="$(date +%Y%m%d%H%M%S)"

npm ci
npm run build
tar czf "/tmp/app-$RELEASE.tgz" dist package.json package-lock.json
scp "/tmp/app-$RELEASE.tgz" "$HOST:/tmp/"
ssh "$HOST" "mkdir -p $APP_DIR/releases/$RELEASE && tar xzf /tmp/app-$RELEASE.tgz -C $APP_DIR/releases/$RELEASE"
ssh "$HOST" "cd $APP_DIR/releases/$RELEASE && npm ci --omit=dev"
ssh "$HOST" "ln -sfn $APP_DIR/releases/$RELEASE $APP_DIR/current && systemctl restart app"
echo "deployed $RELEASE to $HOST"
""",
            """#!/usr/bin/env bash
set -euo pipefail

HOST="${DEPLOY_HOST:?DEPLOY_HOST is required}"
APP_DIR=/srv/app
RELEASE="$(date +%Y%m%d%H%M%S)"

build() {
  npm ci
  npm run build
  tar czf "/tmp/app-$RELEASE.tgz" dist package.json package-lock.json
}

upload() {
  scp "/tmp/app-$RELEASE.tgz" "$HOST:/tmp/"
  ssh "$HOST" "mkdir -p $APP_DIR/releases/$RELEASE && tar xzf /tmp/app-$RELEASE.tgz -C $APP_DIR/releases/$RELEASE"
}

install_dependencies() {
  ssh "$HOST" "cd $APP_DIR/releases/$RELEASE && npm ci --omit=dev"
}

activate() {
  ssh "$HOST" "ln -sfn $APP_DIR/releases/$RELEASE $APP_DIR/current && systemctl restart app"
}

main() {
  build
  upload
  install_dependencies
  activate
  echo "deployed $RELEASE to $HOST"
}

main "$@"
""",
        ),
    },
    conventional=False, needs_tests=False,
)

# ------------------------------------------------------------------------------------------- dependencies

case(
    "bump-vue-vite", "dependencies",
    "chore(deps): bump vue to 3.5.13 and vite to 6.0.3",
    "chore/bump-vue-vite",
    ["chore(deps): bump vue to 3.5.13 and vite to 6.0.3"],
    {
        "package.json": (
            """{
  "name": "invoice-web",
  "private": true,
  "version": "1.8.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "vue-tsc --noEmit && vite build",
    "test": "vitest run"
  },
  "dependencies": {
    "pinia": "^2.2.4",
    "vue": "^3.5.8",
    "vue-router": "^4.4.5"
  },
  "devDependencies": {
    "@vitejs/plugin-vue": "^5.1.4",
    "typescript": "~5.6.2",
    "vite": "^5.4.8",
    "vitest": "^2.1.2",
    "vue-tsc": "^2.1.6"
  }
}
""",
            """{
  "name": "invoice-web",
  "private": true,
  "version": "1.8.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "vue-tsc --noEmit && vite build",
    "test": "vitest run"
  },
  "dependencies": {
    "pinia": "^2.2.4",
    "vue": "^3.5.13",
    "vue-router": "^4.4.5"
  },
  "devDependencies": {
    "@vitejs/plugin-vue": "^5.2.1",
    "typescript": "~5.6.2",
    "vite": "^6.0.3",
    "vitest": "^2.1.2",
    "vue-tsc": "^2.1.6"
  }
}
""",
        ),
    },
    conventional=True, needs_tests=False,
)

case(
    "bump-pydantic-requests", "dependencies",
    "Bump pydantic to 2.9.2 and requests to 2.32.3",
    "update-python-dependencies",
    ["Bump pydantic to 2.9.2 and requests to 2.32.3"],
    {
        "requirements.txt": (
            """fastapi==0.112.2
pydantic==2.8.2
requests==2.31.0
sqlalchemy==2.0.32
uvicorn[standard]==0.30.6
""",
            """fastapi==0.112.2
pydantic==2.9.2
requests==2.32.3
sqlalchemy==2.0.32
uvicorn[standard]==0.30.6
""",
        ),
        "requirements-dev.txt": (
            """-r requirements.txt
pytest==8.3.2
ruff==0.6.2
""",
            """-r requirements.txt
pytest==8.3.3
ruff==0.6.9
""",
        ),
    },
    conventional=False, needs_tests=False,
)

# ------------------------------------------------------------------------------------------------------ ci

case(
    "ci-cache-npm", "ci",
    "ci: cache npm dependencies in test workflow",
    "ci/npm-cache",
    ["ci: cache npm dependencies in test workflow"],
    {
        ".github/workflows/test.yml": (
            """name: test

on:
  pull_request:
  push:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: 20
      - run: npm install
      - run: npm run lint
      - run: npm test
""",
            """name: test

on:
  pull_request:
  push:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: 20
          cache: npm
      - run: npm ci
      - run: npm run lint
      - run: npm test
""",
        ),
    },
    conventional=True, needs_tests=False,
)

case(
    "ci-release-on-tags", "ci",
    "ci(release) publish only on version tags",
    "ci/release-on-tags",
    ["ci(release) publish only on version tags"],
    {
        ".github/workflows/release.yml": (
            """name: release

on:
  push:
    branches: [main]

jobs:
  publish:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      id-token: write
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: 20
          registry-url: https://registry.npmjs.org
      - run: npm ci
      - run: npm run build
      - run: npm publish --provenance --access public
        env:
          NODE_AUTH_TOKEN: ${{ secrets.NPM_TOKEN }}
""",
            """name: release

on:
  push:
    tags: ['v*.*.*']

jobs:
  publish:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      id-token: write
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: 20
          registry-url: https://registry.npmjs.org
      - run: npm ci
      - run: npm run build
      - run: npm publish --provenance --access public
        env:
          NODE_AUTH_TOKEN: ${{ secrets.NPM_TOKEN }}
""",
        ),
    },
    conventional=False, needs_tests=False,
)

# ------------------------------------------------------------------------------------ one larger mixed PR

case(
    "xl-mixed-invoice-export", "feature",
    "Add CSV export for invoices, update Node in CI and docs",
    "feature/invoice-csv-export",
    ["Add CSV export endpoint for invoices",
     "Add export button to the invoice list",
     "Document the export endpoint and move CI to Node 22"],
    {
        "src/invoices/exportCsv.ts": (
            "",
            """import { stringify } from 'csv-stringify/sync'
import { Invoice } from './types'

const COLUMNS = ['number', 'customer', 'issuedAt', 'dueAt', 'status', 'total', 'currency'] as const

export function invoicesToCsv(invoices: Invoice[]): string {
  const rows = invoices.map((invoice) => ({
    number: invoice.number,
    customer: invoice.customer.name,
    issuedAt: invoice.issuedAt.toISOString().slice(0, 10),
    dueAt: invoice.dueAt.toISOString().slice(0, 10),
    status: invoice.status,
    total: (invoice.totalCents / 100).toFixed(2),
    currency: invoice.currency,
  }))
  return stringify(rows, { header: true, columns: [...COLUMNS] })
}
""",
        ),
        "src/invoices/routes.ts": (
            """import { Router } from 'express'
import { listInvoices, getInvoice } from './repository'
import { requireAuth } from '../auth'

export const invoiceRoutes = Router()

invoiceRoutes.get('/', requireAuth, async (req, res) => {
  const invoices = await listInvoices(req.user.tenantId, {
    status: req.query.status as string | undefined,
  })
  res.json({ items: invoices, total: invoices.length })
})

invoiceRoutes.get('/:id', requireAuth, async (req, res) => {
  const invoice = await getInvoice(req.user.tenantId, req.params.id)
  if (!invoice) {
    return res.status(404).end()
  }
  res.json(invoice)
})
""",
            """import { Router } from 'express'
import { listInvoices, getInvoice } from './repository'
import { invoicesToCsv } from './exportCsv'
import { requireAuth } from '../auth'

export const invoiceRoutes = Router()

invoiceRoutes.get('/', requireAuth, async (req, res) => {
  const invoices = await listInvoices(req.user.tenantId, {
    status: req.query.status as string | undefined,
  })
  res.json({ items: invoices, total: invoices.length })
})

invoiceRoutes.get('/export.csv', requireAuth, async (req, res) => {
  const invoices = await listInvoices(req.user.tenantId, {
    status: req.query.status as string | undefined,
  })
  res.setHeader('Content-Type', 'text/csv; charset=utf-8')
  res.setHeader('Content-Disposition', 'attachment; filename="invoices.csv"')
  res.send(invoicesToCsv(invoices))
})

invoiceRoutes.get('/:id', requireAuth, async (req, res) => {
  const invoice = await getInvoice(req.user.tenantId, req.params.id)
  if (!invoice) {
    return res.status(404).end()
  }
  res.json(invoice)
})
""",
        ),
        "src/components/InvoiceList.vue": (
            """<script setup lang="ts">
import { ref } from 'vue'
import { useInvoices } from '../composables/useInvoices'

const status = ref<'all' | 'draft' | 'sent' | 'paid'>('all')
const { invoices, loading } = useInvoices(status)
</script>

<template>
  <section>
    <select v-model="status">
      <option value="all">All</option>
      <option value="draft">Draft</option>
      <option value="sent">Sent</option>
      <option value="paid">Paid</option>
    </select>
    <p v-if="loading">Loading...</p>
    <ul v-else>
      <li v-for="invoice in invoices" :key="invoice.id">
        {{ invoice.number }} - {{ invoice.customer.name }}
      </li>
    </ul>
  </section>
</template>
""",
            """<script setup lang="ts">
import { computed, ref } from 'vue'
import { useInvoices } from '../composables/useInvoices'

const status = ref<'all' | 'draft' | 'sent' | 'paid'>('all')
const { invoices, loading } = useInvoices(status)

const exportUrl = computed(() =>
  status.value === 'all' ? '/api/invoices/export.csv' : `/api/invoices/export.csv?status=${status.value}`,
)
</script>

<template>
  <section>
    <select v-model="status">
      <option value="all">All</option>
      <option value="draft">Draft</option>
      <option value="sent">Sent</option>
      <option value="paid">Paid</option>
    </select>
    <a class="export" :href="exportUrl" download>Export CSV</a>
    <p v-if="loading">Loading...</p>
    <ul v-else>
      <li v-for="invoice in invoices" :key="invoice.id">
        {{ invoice.number }} - {{ invoice.customer.name }}
      </li>
    </ul>
  </section>
</template>
""",
        ),
        "docs/api/invoices.md": (
            """# Invoices

## List

`GET /invoices?status=draft|sent|paid` returns `{ items, total }` for the current tenant.

## Read one

`GET /invoices/:id` returns one invoice or 404.
""",
            """# Invoices

## List

`GET /invoices?status=draft|sent|paid` returns `{ items, total }` for the current tenant.

## Export

`GET /invoices/export.csv?status=draft|sent|paid` downloads the same invoices as a CSV file with the
columns `number, customer, issuedAt, dueAt, status, total, currency`. Dates are `YYYY-MM-DD`, `total`
is in major units with two decimals.

## Read one

`GET /invoices/:id` returns one invoice or 404.
""",
        ),
        "package.json": (
            """{
  "name": "invoice-service",
  "version": "2.3.0",
  "engines": { "node": ">=20" },
  "dependencies": {
    "express": "^4.21.0",
    "pg": "^8.13.0"
  }
}
""",
            """{
  "name": "invoice-service",
  "version": "2.3.0",
  "engines": { "node": ">=22" },
  "dependencies": {
    "csv-stringify": "^6.5.1",
    "express": "^4.21.0",
    "pg": "^8.13.0"
  }
}
""",
        ),
        ".github/workflows/test.yml": (
            """name: test

on:
  pull_request:

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: 20
      - run: npm ci
      - run: npm test
""",
            """name: test

on:
  pull_request:

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: 22
      - run: npm ci
      - run: npm test
""",
        ),
    },
    conventional=False, needs_tests=True,
    body="Customers asked for a spreadsheet-friendly export. Drops Node 20 because csv-stringify 6.5 needs a newer runtime in CI.",
)


def check():
    names = [c["name"] for c in CASES]
    assert len(names) == len(set(names)), "duplicate case names"
    assert max(names) == names[-1], "the last case must sort last (bench.py uses the last prompt file for its parallel test)"
    for c in CASES:
        where = c["name"]
        assert c["type"] in TYPES, (where, c["type"])
        assert c["commits"] and all(m.strip() for m in c["commits"]), where
        if len(c["commits"]) < 3:  # a PR of 3+ commits gets its own title
            assert c["commits"][0].splitlines()[0] == c["title"], (where, "first commit subject must equal the PR title")
        # every commit agrees with the title on the Conventional Commits verdict
        for message in c["commits"]:
            verdict = bool(CONVENTIONAL.match(message.splitlines()[0]))
            assert verdict == c["conventional"], (where, message.splitlines()[0])
        assert bool(CONVENTIONAL.match(c["title"])) == c["conventional"], (where, c["title"])
        assert c["files"] and all(before != after for before, after in c["files"].values()), where
        assert all(after for _, after in c["files"].values()), (where, "deleted files are not used")
        assert c["has_tests"] == any(is_test_path(p) for p in c["files"]), where
        assert c["missing_tests"] == (c["needs_tests"] and not c["has_tests"]), where
        if c["type"] == "tests":
            assert c["has_tests"] and not c["needs_tests"], where
        if c["type"] in ("docs", "dependencies", "ci", "refactor"):
            assert not c["needs_tests"], where
        if c["type"] in ("bugfix", "feature"):
            assert c["needs_tests"], where
    for kind in TYPES:
        assert sum(c["type"] == kind for c in CASES) >= 2, f"fewer than 2 cases of type {kind}"


if __name__ == "__main__":
    check()
    print(len(CASES), "cases;", "types:", {t: sum(c["type"] == t for c in CASES) for t in TYPES})
    print("conventional:", sum(c["conventional"] for c in CASES), "yes /", sum(not c["conventional"] for c in CASES), "no;",
          "missing tests:", sum(c["missing_tests"] for c in CASES), "yes /", sum(not c["missing_tests"] for c in CASES), "no;",
          "has tests:", sum(c["has_tests"] for c in CASES))
