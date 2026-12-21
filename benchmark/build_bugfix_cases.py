"""Generator of cases_bugfix_data.json (the data behind cases_bugfix.py): real NON-security bug fixes turned into review cases.

    python3 -I build_bugfix_cases.py --commits DIR [--commits DIR2] --files DIR --out cases_bugfix_data.json [--fetch]

Inputs are untrusted downloaded data, read as text only (nothing from them is executed or imported):
  --commits  folders with <owner>__<repo>__<sha7>.json = REST commits/<sha> of the fix (or refactoring) commit plus the key
             "_candidate" (written by bugfix_fetch_details.py / bugfix_fetch_dataset_details.py); searched in the order given
  --files    folder where --fetch writes <id>.json = {path: {"fixed": text at the commit, "vulnerable": text at its parent, ...}}
             (field names inherited from build_cve_cases.fetch_files: "fixed" = after the commit, "vulnerable" = before it)
             and <id>.distractor.json, plus _licences.json = {repo: SPDX id} (read-only `gh api` calls)

Each BF row becomes one case (see BUGFIX-TRACK.md), same construction as the CVE track (build_cve_cases.py is imported):
  role "bug"    PR that REVERTS a bug fix: before = fixed version, after = buggy version (the parent of the fix commit).
                The planted bug is the defect the fix removed; bug.at = a line of the buggy version that the fix removed
                (or, for a fix that only adds code, the unchanged line just before the addition).
  role "clean"  nothing to find. kind "fix": the same fix run forward (before = buggy, after = fixed);
                kind "refactor": an ordinary refactoring commit run forward (before = parent, after = commit).
Only non-test source files of the commit go into the case. For bug cases the comment lines the fix added are removed from the
fixed text (they explain the defect and the revert diff would show them as removed lines).
Every PR also carries 1-3 files of one ordinary earlier commit of the same repository (meta["distractor"]) as noise.
"""

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_cve_cases as B  # noqa: E402

B.BAD_MESSAGE = re.compile(B.BAD_MESSAGE.pattern + r"|\bfix|\bbug|regress|crash|\bissue|broken|#\d{3,}|\brevert", re.I)
DIRECTIVE = re.compile(r"noqa|type:|pragma|fmt:|pylint|eslint|prettier|@ts-|istanbul|c8 |^\s*#!|^\s*#\[|^\s*#(region|endregion)|@phpstan|@psalm", re.I)
SEVERITIES = ("low", "medium", "high")
LANGUAGES = ("JavaScript", "TypeScript", "Python", "PHP")


def R(key, role, slug, category, severity, words=(), at=None, bugfile=None, dmax=140, kind="fix", only=None):
    """key = "owner/repo sha7" of the commit. category: see cases_bugfix.CATEGORIES. dmax: most changed lines of the distractor."""
    return dict(key=key, role=role, slug=slug, category=category, severity=severity, words=list(words), at=at, bugfile=bugfile,
                dmax=dmax, kind=kind, only=only, ghsa=key.replace("/", "__").replace(" ", "__"))


BF = [
    # ---- bug cases: BugsPHP slice (MIT, 2020-2023 commits) ----
    R("Seldaek/monolog 320909a", "bug", "line-formatter-escaped-backslash", "logic-error", "medium",
      ["backslash", "escaped", "literal", "preg_replace", "lookbehind", "double backslash", "str_replace"]),
    R("cakephp/cakephp 61e777e", "bug", "breadcrumbs-insert-at-end", "off-by-one", "medium",
      ["bounds", "append", "past the end", "last element", "count(", "isset"]),
    R("doctrine/orm 62a0d73", "bug", "single-scalar-hidden-fields", "logic-error", "medium",
      ["hidden", "gatherscalarrowdata", "raw row", "unicity", "counting", "before gathering"]),
    # dropped (a source file is over 120k characters or has a line over 1500): R("laravel/framework 476f920", "bug", "digits-between-multiple-dots", "wrong-condition", "medium",
    #   ["dots", "decimal point", "single dot", "period", "1.2.3", "digits_between", "more than one"]),
    R("laravel/framework b32193b", "bug", "str-mask-repeated-chars", "logic-error", "medium",
      ["mb_strpos", "first occurrence", "repeating", "repeated", "consecutive", "occurrence", "same characters"]),
    R("symfony/symfony d0284f9", "bug", "normalizer-nullable-map-values", "null-handling", "medium",
      ["value_type", "isnullable", "key/value", "collectionvaluetype", "nullable", "null value", "map"]),
    R("symfony/symfony 5a75f48", "bug", "env-var-url-path", "null-handling", "low",
      ["undefined index", "undefined array key", "array key", "isset", "notice", "empty string", "no path"]),
    # dropped (a source file is over 120k characters or has a line over 1500): R("PHPOffice/PhpSpreadsheet d593617", "bug", "xls-rich-text-font-index", "off-by-one", "medium",
    #   ["fontindex", "biff", "omitted", "index 4", "shifted", "rich text", "font record"]),
    #   # ---- bug cases: TSBugs slice (MIT, 2019-2025 commits) ----
    R("intlify/vue-i18n 4b231ce", "bug", "translate-empty-default-message", "null-handling", "low",
      ["empty string", "empty default", "default message", "isstring", "isfunction", "falsy", "empty message"]),
    R("statelyai/xstate 333f803", "bug", "initial-state-eventless-transitions", "wrong-condition", "medium",
      ["duplicate", "twice", "entered twice", "entry actions", "already in", "copy of the configuration", "spread"]),
    R("fabricjs/fabric.js c363039", "bug", "enliven-unregistered-class", "api-misuse", "medium",
      ["getclass", "throws", "unregistered", "not registered", "unknown type", "custom propert", "registry"]),
    R("react-native-community/cli af5858a", "bug", "android-launch-activity", "wrong-condition", "medium",
      ["fully qualified", "fully specified", "prepend", "package name", "different package", "duplicate package", "launch activity"]),
    R("run-llama/LlamaIndexTS 17f9022", "bug", "workflow-output-event-check", "wrong-condition", "medium",
      ["flattenevents", "length", "constructor", "event type", "membership", "some(", "compares"]),
    R("ueberdosis/hocuspocus 1de07ff", "bug", "document-name-url-decode", "logic-error", "medium",
      ["decodeuri", "decode", "url-encoded", "percent", "encoded", "special characters", "document name"]),
    R("xyflow/xyflow 44c836d", "bug", "auto-pan-keeps-running", "async-race", "medium",
      ["keeps panning", "disabled", "still pans", "turned off", "not respected", "ignores the option", "continues to pan"]),
    R("testing-library/user-event 4f882e6", "bug", "clipboard-teardown-no-window", "null-handling", "medium",
      ["globalthis.window", "typeof", "no window", "node environment", "referenceerror", "typeerror", "afterall"]),
    # ---- bug cases: recent fix commits of popular repositories: PHP ----
    # dropped (a source file is over 120k characters or has a line over 1500): R("CarbonPHP/carbon 8b52482", "bug", "interval-spec-fraction-carry", "logic-error", "medium",
    #   ["%06d", "carry", "pads", "fraction", "overflow", "sprintf", "number_format"]),
    R("PHPOffice/PhpSpreadsheet a7dbf35", "bug", "branch-pruner-nested-if", "logic-error", "medium",
      ["enclosing", "nested", "stackdepth", "condition", "immediately", "previousstorekey", "closest"]),
    R("Seldaek/monolog f502a45", "bug", "stream-handler-partial-write", "api-misuse", "high",
      ["partial write", "fwrite", "non-blocking", "truncat", "stream_select", "short write", "written"]),
    R("doctrine/orm f2d15c2", "bug", "paginator-discriminator-parameters", "wrong-condition", "medium",
      ["discriminatorparameters", "parsedrsm", "instance of", "paginator", "resultsetmapping", "count query", "parserresult"]),
    R("nette/utils 3084eaa", "bug", "array-list-prepend-empty", "off-by-one", "medium",
      ["empty list", "empty", "array_slice", "out of range", "undefined offset", "index 0", "first element"]),
    R("thephpleague/csv 542564b", "bug", "buffer-nth-after-deletion", "off-by-one", "medium",
      ["firstoffset", "contiguous", "gaps", "deletion", "deleted", "positional", "array_key_exists"]),
    R("spatie/laravel-medialibrary ab6d909", "bug", "set-new-order-string-keys", "logic-error", "medium",
      ["array_values", "non-sequential", "string key", "uuid", "startorder", "non-integer", "arithmetic"]),
    R("twigphp/Twig 0e18526", "bug", "template-wrapper-globals", "logic-error", "medium",
      ["global variables", "missing globals", "without globals", "environment globals", "not merged", "omit", "inconsistent with render"]),
    R("nextcloud/server 6221fbb", "bug", "imip-reply-attendee-case", "wrong-condition", "medium",
      ["strcasecmp", "case-insensitive", "case insensitive", "letter case", "uppercase", "lowercase", "mailto"]),
    R("cakephp/cakephp 01e3f6a", "bug", "set-error-dotted-field", "logic-error", "medium",
      ["dotted", "nested", "hash::insert", "dots", "field path", "literal key", "seterrors"]),
    # ---- bug cases: recent fix commits of popular repositories: JavaScript / TypeScript ----
    R("TanStack/table 18aaf92", "bug", "median-non-numeric-values", "wrong-condition", "medium",
      ["non-numeric", "bail", "skip", "ignore", "whole group", "entire group", "typeof"]),
    R("TanStack/table cd3bdfd", "bug", "sub-row-selected-unselectable", "logic-error", "medium",
      ["unselectable", "vacuous", "no selectable", "vacuously", "non-selectable", "can never be selected", "all selected"]),
    R("honojs/hono eb78eca", "bug", "query-param-encoded-duplicates", "logic-error", "medium",
      ["encoded key", "encoded", "percent-encoded", "duplicate", "decodes to", "same name", "order"]),
    R("iamkun/dayjs fefdcd4", "bug", "utc-offset-mutates-instance", "state-mutation", "medium",
      ["mutat", "in place", "side effect", "original", "clone", "immutab", "aliasing"]),
    R("mui/material-ui 91aa22d", "bug", "slider-float-step", "logic-error", "low",
      ["floating", "float", "precision", "rounding", "tofixed", "0.30000000000000004", "decimal"]),
    R("reduxjs/redux-toolkit 9843cf9", "bug", "set-all-duplicate-ids", "api-misuse", "medium",
      ["last occurrence", "first occurrence", "duplicate ids", "keeps the first", "overwrite", "setmanymutably", "later entries"],
      bugfile="packages/toolkit/src/entities/sorted_state_adapter.ts"),
    R("trpc/trpc 7e95bbc", "bug", "websocket-keepalive-twice", "resource-leak", "medium",
      ["keepalive", "twice", "duplicate", "ping", "pong", "handlekeepalive", "timers"]),
    R("nuxt/nuxt c0ad3d2", "bug", "async-data-abort-listener-leak", "resource-leak", "medium",
      ["leak", "memory", "removeeventlistener", "retain", "reachable", "cleanupcontroller", "abort listener"]),
    R("nodejs/undici fcdd5a6", "bug", "aborted-request-reconnect", "async-race", "medium",
      ["aborted", "reconnect", "kqueue", "kpendingidx", "splice", "dead request", "pending"]),
    R("expressjs/express 9a34acf", "bug", "send-etag-with-transfer-encoding", "wrong-condition", "low",
      ["generate etag", "skipped", "no etag", "etag missing", "etag not generated", "len stays undefined", "length not computed"]),
    R("pmndrs/zustand da2706c", "bug", "persist-set-state-arguments", "api-misuse", "low",
      ["arguments", "args", "devtools", "action name", "dropped", "parameters", "rest"]),
    R("TryGhost/Ghost a97a20b", "bug", "get-helper-safe-string-filter", "api-misuse", "medium",
      ["safestring", "concat", "tostring", "helper output", "subexpression", "object instead", "filter text"]),
    R("nestjs/nest 7a038c3", "bug", "render-mutates-returned-value", "state-mutation", "medium",
      ["_locals", "mutat", "copy", "cached", "view model", "outlive", "res.locals"]),
    R("iamkun/dayjs dad46e6", "bug", "timezone-invalid-date", "null-handling", "medium",
      ["rangeerror", "invalid date", "isvalid", "invalid time value", "early return", "intl"]),
    # ---- bug cases: recent fix commits of popular repositories: Python ----
    # dropped (a source file is over 120k characters or has a line over 1500): R("matplotlib/matplotlib 1fedee5", "bug", "ecdf-compress-weights", "off-by-one", "medium",
    #   ["cumulative", "cum_weights", "duplicate", "first occurrence", "last occurrence", "compress", "unique"]),
    R("celery/celery 856df3c", "bug", "local-timezone-negative-offset", "logic-error", "medium",
      ["timedelta", "total_seconds", "negative", "utc offset", "sign", "days", "flips"]),
    R("celery/celery cf0dc0d", "bug", "write-generator-stopiteration", "api-misuse", "high",
      ["pep 479", "pep479", "runtimeerror", "generator", "stopiteration", "raise stopiteration"]),
    R("pallets/werkzeug 884437a", "bug", "build-external-url-condition", "wrong-condition", "medium",
      ["force_external", "external url", "relative", "absolute", "operator", "precedence", "de morgan"]),
    R("pallets/flask 53b8f08", "bug", "test-client-context-order", "logic-error", "low",
      ["reverse", "reversed", "lifo", "fifo", "pop()", "order", "popped"]),
    R("networkx/networkx c94928e", "bug", "ismags-empty-candidates", "wrong-condition", "medium",
      ["any(", "all(", "empty candidate", "every node", "no candidate", "candidate_sets", "empty set"]),
    R("networkx/networkx c1ebe04", "bug", "group-betweenness-order", "logic-error", "low",
      ["order", "reorder", "set iteration", "floating", "nondeterministic", "deterministic", "set(group)", "intersection"]),
    R("Textualize/rich a34914b", "bug", "traceback-offset-none", "null-handling", "medium",
      ["tb_offset", "is none", "explicit none", "present but none", "typeerror", ".get(", "default is not used"]),
    R("django/django 6de4b35", "bug", "uuid-lookup-mutates-rhs", "state-mutation", "medium",
      ["mutat", "in place", "in-place", "self.rhs", "wrapped twice", "repeatedly", "side effect", "idempotent"]),
    R("marshmallow-code/marshmallow 5761bea", "bug", "pluck-empty-data-key", "null-handling", "low",
      ["data_key", "empty string", "falsy", "or self.field_name", "is not none", "empty data_key"]),
    R("encode/django-rest-framework cf582fb", "bug", "openapi-zero-bounds", "null-handling", "low",
      ["zero", "falsy", "truthy", "is not none", "bound", "maximum", "minimum"]),
    R("langchain-ai/langchain 67f17db", "bug", "tool-run-cancellation", "async-race", "medium",
      ["cancellederror", "baseexception", "cancel", "cancellation", "on_tool_end", "on_tool_error", "keyboardinterrupt"]),
    R("pandas-dev/pandas 176746a", "bug", "categorical-contains-codes", "logic-error", "medium",
      ["rangeindex", "codes", "categories", "container", "used codes", "false positive"]),
    # dropped (a source file is over 120k characters or has a line over 1500): R("pallets/click c53d373", "bug", "show-envvar-sequence", "wrong-condition", "low",
    #   ["sequence", "tuple", "empty envvar", "empty string", "multiple environment", "repr", "show_envvar"]),
    R("encode/django-rest-framework c0407de", "bug", "html-form-empty-datetime", "null-handling", "medium",
      ["attributeerror", "empty datetime", "empty string", "isinstance", "blank", "no value", "unset"]),
    R("pypa/pip 4ab145f", "bug", "show-missing-metadata-version", "null-handling", "medium",
      ["metadata_version", "missing", "attributeerror", "typeerror", "crash", "tuple(map", "legacy"]),
    R("home-assistant/core 8b9ad9d", "bug", "nest-credential-expiry-timezone", "logic-error", "medium",
      ["fromtimestamp", "naive", "timezone", "local time", "utc_from_timestamp", "offset"]),
    R("psf/black b1c244d", "bug", "parse-error-line-numbers", "off-by-one", "low",
      ["lstrip", "leading blank", "blank lines", "line number", "off by", "line-ranges", "shift"]),
    R("encode/django-rest-framework 5b2871f", "bug", "related-field-huge-float", "edge-case", "medium",
      ["overflowerror", "objectdoesnotexist", "too big", "float", "large int", "crash", "unhandled"]),
    R("pydantic/pydantic d398a5f", "bug", "json-schema-extra-dropped", "edge-case", "medium",
      ["json_schema_extra", "merged_kwargs", "annotated", "callable", "dropped", "overridden", "existing_js_extra"]),
    # ---- clean cases: real fixes run forward ----
    R("spatie/laravel-permission e80d7b0", "clean", "initialize-cache-tenant-switch", "logic-error", "medium"),
    R("yiisoft/yii2 7037fd4", "clean", "mssql-reset-sequence", "logic-error", "medium"),
    R("laravel/framework f10b9a1", "clean", "process-fake-shorthands", "api-misuse", "medium"),
    R("encode/starlette 48e657a", "clean", "multipart-charset-lookup", "edge-case", "medium"),
    R("psf/requests 6404f34", "clean", "prepare-body-getattr-wrappers", "edge-case", "medium"),
    # dropped (a source file is over 120k characters or has a line over 1500): R("Textualize/textual b74158a", "clean", "set-loading-before-mount", "async-race", "medium"),
    R("TanStack/table 56ab473", "clean", "range-filter-auto-remove", "null-handling", "medium"),
    R("fastify/fastify d338dca", "clean", "validator-sync-throw", "api-misuse", "medium"),
    # ---- clean cases: ordinary refactorings run forward ----
    R("pytest-dev/pytest 5085bb1", "clean", "approx-inline-set-default", "refactor", "low", kind="refactor"),
    R("celery/celery 300bb3b", "clean", "owned-by-comprehension", "refactor", "low", kind="refactor"),
    R("axios/axios f2b903f", "clean", "to-json-object-weakset", "refactor", "low", kind="refactor"),
    # dropped (a source file is over 120k characters or has a line over 1500): R("typeorm/typeorm 3b47198", "clean", "query-builder-startswith", "refactor", "low", kind="refactor"),
    R("withastro/astro ec27992", "clean", "remove-unused-page-input", "refactor", "low", kind="refactor"),
    R("doctrine/dbal 08d894e", "clean", "sqlite-transaction-dedup", "refactor", "low", kind="refactor"),
    R("spatie/laravel-medialibrary ce0c4d3", "clean", "extract-delete-all-media", "refactor", "low", kind="refactor"),
    # ---- added 2026-12-05 (second builder session): php ----
    R('pestphp/pest ad1850b', 'bug', 'table-names-coerced-to-int', 'edge-case', 'medium',
      ["numeric string keys", "coerced to int", "integer key", "strval", "typeerror", "table names", "cast to string", "from 1 for"]),
    R('statamic/cms f3a8a78', 'bug', 'object-id-reuse-stale-status', 'state-mutation', 'medium',
      ["spl_object_id", "object id", "reused", "weakmap", "stale status", "garbage collected", "memory leak", "long-lived"]),
    R('thephpleague/flysystem b94d2e6', 'bug', 'ftp-connection-state-after-root-failure', 'state-mutation', 'medium',
      ["stale connection", "rootdirectory", "null root", "retry", "partially initialized", "connection state", "throwable", "root resolution"]),
    R('pestphp/pest 8467c64', 'bug', 'popargument-drops-duplicate-arguments', 'logic-error', 'medium',
      ["array_flip", "duplicate", "duplicates", "collapses", "array_search", "exclude-group", "repeated arguments", "parallel"], bugfile='src/Plugins/Concerns/HandleArguments.php'),
    R('symfony/symfony 5439bf2', 'bug', 'debug-translation-exit-code-flags', 'logic-error', 'medium',
      ["exit code", "non-zero", "independent", "self::success", "unused messages", "missing messages", "bitwise", "exit_code_missing"]),
    R('cakephp/cakephp 90f65b7', 'bug', 'undefined-errorhandler-in-catch', 'null-handling', 'medium',
      ["undefined variable", "errorhandler", "catch block", "internal exception", "exception trap", "uninitialized", "handler", "other branch"]),
    R('doctrine/orm 79f73a2', 'bug', 'wrong-association-in-validator-message', 'logic-error', 'low',
      ["null mappedby", "owning side", "validation message", "bi-directional", "target-entity", "wrong association", "suggests", "field name"]),
    R('PHPOffice/PhpSpreadsheet e01a81e', 'bug', 'wildcard-delimiter-and-empty-match', 'edge-case', 'medium',
      ["delimiter", "forward slash", "wildcard", "empty string", "empty cells", "sumif", "matches empty", "preg regex"]),
    R('PHP-CS-Fixer/PHP-CS-Fixer a5f0dac', 'bug', 'hidden-params-regex-matches-one', 'edge-case', 'low',
      ["multiple hidden params", "hiddenparam", "parammatches", "same comment", "first parameter", "hidden param", "docblock", "regex"]),
    R('thephpleague/csv 404239f', 'bug', 'leading-zeros-position-rejected', 'edge-case', 'medium',
      ["leading zeros", "filter_validate_int", "ltrim", "parseposition", "rfc 7111", "position number", "zero padded", "selection ignored"], bugfile='src/FragmentFinder.php'),
    R('craftcms/cms 8c56c93', 'bug', 'container-field-assumed-nested-elements', 'wrong-condition', 'medium',
      ["ckeditor", "isnestedvalue", "nested elements", "empty array", "instanceof", "nestedvalue", "container field", "not elements"]),
    R('nextcloud/server 9a25d74', 'bug', 'copy-pasted-error-log-messages', 'logic-error', 'low',
      ["copy paste", "log message", "copied", "misleading", "updated calendar object", "moved calendar object", "wrong branch", "logger"]),
    R('PHP-CS-Fixer/PHP-CS-Fixer adf4d08', 'bug', 'static-keyword-treated-as-closure', 'wrong-condition', 'low',
      ["t_static", "static property", "static::", "closure", "next meaningful token", "regular_callable_call", "t_function", "call_user_func"]),
    R('nextcloud/server 1539900', 'clean', 'manifest-empty-display-override', 'edge-case', 'medium'),
    R('cakephp/cakephp bb3900e', 'clean', 'sqlite-origin-key-fallback', 'null-handling', 'medium'),
    # ---- added 2026-12-05 (second builder session): js ----
    R('mui/material-ui 1a44502', 'bug', 'blend-ignores-hsl-color-channels', 'logic-error', 'medium',
      ["hsl input", "hsltorgb", "getrgbchannels", "decomposecolor", "color() channels", "channel range", "backgroundchannels", "overlaychannels"]),
    R('pnpm/pnpm a1ee91f', 'bug', 'repo-root-misses-ancestor-project', 'edge-case', 'medium',
      ["ancestor directory", "path.relative", "bare ..", "regex", "leading ../", "levelsup", "relativepartregexp", "repository root"]),
    R('puppeteer/puppeteer 884a8c3', 'bug', 'cookie-domain-misses-bare-host', 'wrong-condition', 'medium',
      ["leading dot", "endswith", "domain cookie", "hostname", "cookiedomain", "urlhostname", "subdomain", "example.com"]),
    R('colinhacks/zod 00f532f', 'bug', 'json-pointer-ref-resolves-only-def', 'logic-error', 'medium',
      ["json pointer", "resolveref", "defskey", "ctx.defs", "path segments", "nested pointer", "subschema", "definition name"]),
    R('ant-design/ant-design 3a96eaa', 'bug', 'default-sort-order-ignored-grouping-columns', 'logic-error', 'medium',
      ["defaultsortorder", "grouping columns", "column with children", "default sorter", "pushstate", "collectsortstates", "controlled", "children"]),
    R('remix-run/react-router 389e6c9', 'bug', 'lazy-component-import-error-swallowed', 'async-race', 'medium',
      ["lazyroutepromise", "not awaited", "rejected import", "error boundary", "lazy component", "swallowed", "dynamic import", "loader-less"]),
    R('mui/material-ui 6c4859a', 'bug', 'roving-tabindex-no-wrap-last-disabled', 'edge-case', 'medium',
      ["roving", "tab stop", "wrapping", "wrap around", "getnextactiveitem", "disabled item", "resolverequesteditemid", "last item"]),
    R('ant-design/ant-design 4f5385f', 'bug', 'falsy-button-text-replaced-by-default', 'wrong-condition', 'low',
      ["falsy", "empty string", "oktext", "canceltext", "fallbackprop", "nullish", "default locale", "button text"], bugfile='components/modal/shared.tsx'),
    R('eslint/eslint 93de066', 'bug', 'exponentiation-autofix-async-function-base', 'edge-case', 'low',
      ["async function", "parenthesize", "statement start", "autofix", "first token", "secondtokenofbase", "shouldparenthesizeall", "expression statement"]),
    R('prettier/prettier ccdf5e4', 'bug', 'markdown-linebreak-previous-undefined-access', 'null-handling', 'medium',
      ["previous?.kind", "next?.kind", "optional chaining", "cannot read properties", "typeerror", "null dereference", "kind check", "unguarded access"]),
    R('vitejs/vite 8413052', 'bug', 'root-realpath-ignores-preserve-symlinks', 'wrong-condition', 'medium',
      ["preservesymlinks", "realpath", "symlink", "saferealpathsync", "resolve root", "config.resolve", "nonnormalizedresolvedroot", "symbolic link"]),
    R('jestjs/jest fa26abf', 'bug', 'require-resolve-paths-not-guarded', 'null-handling', 'low',
      ["require.resolve.paths", "typeerror", "not a function", "findglobalpaths", "resolvepaths", "global paths", "guard", "feature detection"]),
    R('directus/directus d595853', 'bug', 'geometry-subtype-lost-in-special', 'logic-error', 'medium',
      ["geometry.point", "subtype", "getspecialfortype", "startswith", "special", "geometry subtype", "collapses", "generic geometry"]),
    R('sveltejs/svelte fe9ab93', 'bug', 'async-derived-null-boundary-crash', 'null-handling', 'medium',
      ["parent.b", "boundary", "is_rendered", "effect.root", "optional chaining", "disconnected", "null boundary", "type cast"]),
    R('tailwindlabs/tailwindcss bd30a71', 'bug', 'unescape-crashes-invalid-codepoint', 'edge-case', 'medium',
      ["rangeerror", "code point", "surrogate", "0x10ffff", "replacement character", "hex escape", "0xd800", "invalid escape"]),
    R('jestjs/jest bd0b248', 'bug', 'shutdown-state-compared-not-assigned', 'logic-error', 'medium',
      ["no-unused-expressions", "comparison instead of assignment", "no-op", "shut_down", "out_of_memory", "worker state", "_shutdown", "unused expression"], bugfile='packages/jest-worker/src/workers/WorkerAbstract.ts'),
    R('axios/axios d51accb', 'clean', 'axioserror-from-copies-status', 'edge-case', 'medium'),
    R('nestjs/nest 7c9c794', 'clean', 'handler-lookup-json-like-pattern', 'edge-case', 'medium'),
    # ---- added 2026-12-05 (second builder session): py1 ----
    R('networkx/networkx a9c8113', 'bug', 'dominating-set-cost-ignores-covered', 'logic-error', 'medium',
      ["uncovered", "uncovered_nodes", "newly covered", "already dominated", "greedy cost", "intersection", "cost denominator", "dominated neighbors"]),
    R('pallets/werkzeug 06f33b2', 'bug', 'partial-boundary-ignores-data-start', 'off-by-one', 'medium',
      ["partial boundary", "start offset", "wrong offset", "relative index", "slice", "chunked", "earlier newline", "data_start"]),
    R('networkx/networkx a52487a', 'bug', 'to-agraph-string-pos-indexed', 'edge-case', 'medium',
      ["isinstance", "string position", "first two characters", "indexing a string", "pos attribute", "already a string", "round trip", "preserved"]),
    R('encode/django-rest-framework 3f21f79', 'bug', 'get-choices-unhashable-representation', 'edge-case', 'medium',
      ["unhashable", "hashable", "typeerror", "dict key", "to_representation", "get_choices", "str(value)", "fallback"]),
    R('matplotlib/matplotlib 88d1982', 'bug', 'boxplot-stats-all-masked-input', 'edge-case', 'medium',
      ["all masked", "masked array", "before the empty", "mask removal", "ordering", "filtered", "percentile", "empty after masking"]),
    R('langchain-ai/langchain 6f28e05', 'bug', 'translator-mutates-caller-block', 'state-mutation', 'medium',
      ["mutate", "mutating", "mutation", "in place", "pops", "block.copy", "caller", "copy before"]),
    R('huggingface/transformers 2cd937d', 'bug', 'get-image-size-pil-order-swapped', 'logic-error', 'medium',
      ["image.size", "width height", "swapped", "dimension order", "(width, height)", "image.height", "image.width", "pil size"], bugfile='src/transformers/image_utils.py'),
    R('aio-libs/aiohttp 0a11cb1', 'bug', 'readuntil-misses-split-separator', 'edge-case', 'medium',
      ["straddle", "straddles", "seplen", "across chunks", "multi-byte separator", "chunk boundary", "tail", "overlap"]),
    R('celery/celery 933183f', 'bug', 'saferepr-drops-closing-bracket', 'logic-error', 'low',
      ["closing bracket", "unbalanced", "truncated", "last element", "stack.append", "direction", "chain([token]", "discarded"]),
    R('Textualize/textual dc96539', 'bug', 'shape-selection-last-row-excluded', 'off-by-one', 'medium',
      ["off by one", "last row", "inclusive", "from_corners", "end_y - start_y", "container.right", "single region", "self._regions"]),
    R('home-assistant/core 541db29', 'clean', 'universal-active-child-nonstring-template', 'edge-case', 'medium'),
    # ---- added 2026-12-05 (second builder session): py2 ----
    R('scrapy/scrapy a410975', 'bug', 'localcache-evicts-on-key-update', 'logic-error', 'low',
      ["evict", "eviction", "existing key", "popitem", "oldest entry", "update existing", "at capacity", "already present"]),
    R('python-attrs/attrs af9c510', 'bug', 'disabled-validators-nesting-reset', 'state-mutation', 'medium',
      ["nested", "nesting", "previous state", "restore", "inner context", "re-enable", "set_run_validators", "context manager"]),
    R('pallets/werkzeug 15fc22b', 'bug', 'not-modified-drops-all-headers', 'wrong-condition', 'medium',
      ["empty set", "in {}", "drops all headers", "304 response", "not modified", "content-length", "content-encoding", "entity headers"]),
    R('pallets/werkzeug 594452f', 'bug', 'negative-small-float-url-sign', 'logic-error', 'low',
      ["negative", "minus sign", "leading zeros", "small number", "fraction part", "startswith", "sign misplaced", "exponent"]),
    R('tiangolo/fastapi fab6eea', 'bug', 'empty-file-list-value-read', 'null-handling', 'medium',
      ["uploadfile", "isinstance", "empty value", "attributeerror", "file list", "form value", "sub_value", "bytes parameter"]),
    R('sqlalchemy/sqlalchemy e31b2da', 'bug', 'schema-filter-like-underscore-wildcard', 'edge-case', 'medium',
      ["wildcard", "not_like", "pg_%", "underscore", "startswith", "autoescape", "pgsql", "single character"]),
    R('python-poetry/poetry 5cff2a1', 'bug', 'upload-not-retried-after-register', 'logic-error', 'medium',
      ["registered", "retry", "recursion", "_register", "raise_for_status", "upload again", "never retried", "already registered"]),
    R('tornadoweb/tornado f0e9663', 'bug', 'control-frame-breaks-compression', 'state-mutation', 'medium',
      ["control frame", "interleaved", "_frame_compressed", "opcode_is_control", "fragmented", "decompress", "compressed", "never compressed"]),
    R('scikit-learn/scikit-learn 278109c', 'bug', 'partial-fit-returns-none', 'api-misuse', 'medium',
      ["return self", "partial_fit", "returns none", "method chaining", "chaining", "fitted instance", "multioutputregressor", "bernoullirbm"], bugfile='sklearn/multioutput.py'),
    R('scikit-learn/scikit-learn 94305cc', 'bug', 'tsne-pca-init-constant-data-division', 'edge-case', 'medium',
      ["division by zero", "constant", "std_pc1", "standard deviation", "near constant", "random initialization", "pca init", "segfault"]),
    R('pydantic/pydantic fa15628', 'clean', 'callable-params-display-fix', 'logic-error', 'medium'),
    # ---- added 2026-12-05 (second builder session): refactor ----
    R('scrapy/scrapy 886b87a', 'clean', 'simplify-next-slot-selection', 'refactor', 'low', kind='refactor'),
    R('django/django 31c3e4c', 'clean', 'restructure-build-filter-null-handling', 'refactor', 'low', kind='refactor'),
    R('matplotlib/matplotlib 27d5d42', 'clean', 'extract-colorbar-patch-ax-methods', 'refactor', 'low', kind='refactor'),
    R('pytest-dev/pytest 630a96e', 'clean', 'truncation-params-take-config', 'refactor', 'low', kind='refactor'),
    R('pytest-dev/pytest f3a9219', 'clean', 'inline-approx-check-type', 'refactor', 'low', kind='refactor'),
    R('pypa/pip 2297a4b', 'clean', 'strip-extras-returns-set', 'refactor', 'low', kind='refactor'),
    R('guzzle/guzzle f52d666', 'clean', 'extract-redirect-helper-methods', 'refactor', 'low', kind='refactor'),
    R('axios/axios 767b975', 'clean', 'modernize-es6-utils-xhr', 'refactor', 'low', kind='refactor'),
    R('vuejs/core e1ccd9f', 'clean', 'custom-element-interface-instead-of-import', 'refactor', 'low', kind='refactor'),
]

# Hand-picked bug lines where the automatic pick is not the defective construct (filled in after the first build).
AT = {
    "aborted-request-reconnect": "if (client[kUrl].protocol === 'https:' && client[kServerName] !== request.servername) {",
    "normalizer-nullable-map-values": "$allowedAttributes = $this->getAllowedAttributes($type, $context, true);",
}
# One line per bug case: what the buggy version does wrong (from the independent verification), used in bug.explanation.
NOTES = {}
# Largest total size (characters of both versions) of the distractor files, for cases whose first prompt came out over 25k.
DCHARS = {}
for _row in BF:
    _row["at"] = AT.get(_row["slug"], _row["at"])
CALLS = {"n": 0}


def _wait_for_quota():
    """Every 30 gh calls: stop while less than 400 core requests are left."""
    CALLS["n"] += 1
    if CALLS["n"] % 30:
        return
    run = subprocess.run(["gh", "api", "rate_limit", "--jq", ".resources.core | [.remaining,.reset]|@tsv"],
                         capture_output=True, text=True)
    remaining, reset = (int(x) for x in run.stdout.split())
    if remaining < 400:
        pause = max(5, reset - time.time() + 5)
        print(f"rate limit low ({remaining}), sleeping {pause:.0f}s", file=sys.stderr, flush=True)
        time.sleep(pause)


_raw, _json = B.gh_raw, B.gh_json
B.gh_raw = lambda *a: (_wait_for_quota(), _raw(*a))[1]
B.gh_json = lambda *a: (_wait_for_quota(), _json(*a))[1]
_source_files = B.source_files
B.source_files = lambda commit, only: [f for f in _source_files(commit, only) if not f["filename"].endswith(".d.ts")]


def fetch_distractor(row, commit, owner, repo, dest, bug_paths):
    """Like build_cve_cases.fetch_distractor, but searches deeper: busy repositories have mostly fix/feat/release commits, so the
    CVE track's 60 commits / 25 tries found nothing for half of the rows. Here up to 300 earlier commits (3 pages) are listed and up
    to 60 with an ordinary message are tried per size window. Written to DEST/<id>.distractor.json."""
    target = Path(dest) / (row["ghsa"] + ".distractor.json")
    if target.exists():
        return
    parent = commit["parents"][0]["sha"]
    listing = history(owner, repo, parent)
    details = {}
    for low, high in ((12, row["dmax"]), (5, row["dmax"] * 2)):
        tried = 0
        for item in listing:
            message = item["message"]
            plain = re.sub(r"\s*\(#\d+\)\s*$", "", message)  # squash-merge suffix "(#1234)" is not an issue reference
            # whole-commit size (tests included) as a cheap pre-filter: the source part must fit the window
            if item["parents"] != 1 or not plain or B.BAD_MESSAGE.search(plain) or tried >= 60:
                continue
            if item["files"] > 12 or item["size"] < low or item["size"] > high * 4:
                continue
            tried += 1
            if item["sha"] not in details:
                details[item["sha"]] = B.gh_json(f"repos/{owner}/{repo}/commits/{item['sha']}")
            detail = details[item["sha"]]
            files = [f for f in B.source_files(detail, None)
                     if f["status"] in ("modified", "added", "removed") and f["filename"] not in bug_paths]
            size = sum(f["additions"] + f["deletions"] for f in files)
            if not 1 <= len(files) <= 3 or not low <= size <= high or len(detail["files"]) > 12:
                continue
            found, ok = {}, True
            for entry in files:
                name = entry["filename"]
                after = None if entry["status"] == "removed" else B.gh_raw(owner, repo, detail["sha"], name)
                before = None if entry["status"] == "added" else B.gh_raw(owner, repo, detail["parents"][0]["sha"], name)
                if not all(B.usable(t) for t in (after or "", before or "")):
                    ok = False
                    break
                found[name] = {"before": before or "", "after": after or "", "patch": entry.get("patch", "")}
            if ok and found and all(f["before"].replace("\r\n", "\n") != f["after"].replace("\r\n", "\n") for f in found.values()):
                target.write_text(json.dumps({"sha": detail["sha"], "message": message, "files": found}))
                return
    sys.exit(f"{row['ghsa']}: no distractor commit found")


B.fetch_distractor = fetch_distractor
HISTORY = """query($owner:String!,$name:String!,$oid:GitObjectID!,$after:String){repository(owner:$owner,name:$name){object(oid:$oid){
... on Commit{history(first:100,after:$after){pageInfo{hasNextPage endCursor}nodes{oid messageHeadline additions deletions
changedFilesIfAvailable parents{totalCount}}}}}}}"""


def history(owner, repo, sha, pages=3):
    """Up to 300 commits before `sha` (inclusive) with their sizes, from the GraphQL API (one call per 100 commits)."""
    items, after = [], None
    for _ in range(pages):
        args = ["gh", "api", "graphql", "-f", "query=" + HISTORY, "-F", f"owner={owner}", "-F", f"name={repo}", "-F", f"oid={sha}"]
        if after:
            args += ["-F", f"after={after}"]
        for attempt in range(4):
            run = subprocess.run(args, capture_output=True, text=True, timeout=120)
            if not run.returncode:
                break
            time.sleep(3 * (attempt + 1))
        else:
            sys.exit(f"graphql history failed for {owner}/{repo}: {run.stderr[:200]}")
        hist = json.loads(run.stdout)["data"]["repository"]["object"]["history"]
        for node in hist["nodes"]:
            items.append({"sha": node["oid"], "message": node["messageHeadline"] or "", "parents": node["parents"]["totalCount"],
                          "files": node["changedFilesIfAvailable"] or 0, "size": node["additions"] + node["deletions"]})
        if not hist["pageInfo"]["hasNextPage"]:
            break
        after = hist["pageInfo"]["endCursor"]
    return items[1:] if items and items[0]["sha"] == sha else items


def find_commit(folders, key):
    owner_repo, sha = key.rsplit(" ", 1)
    stem = owner_repo.replace("/", "__") + "__" + sha
    for folder in folders:
        path = Path(folder) / (stem + ".json")
        if path.exists():
            return B.read_json(path)
    raise SystemExit(f"{key}: no commit file in {folders}")


def scrub_comments(text, patch):
    """Bug cases: drop the comment lines that the fix added (they explain the defect); code directives stay."""
    if text is None:
        return None
    added = B.added_lines(patch)
    kept = [line for line in text.split("\n") if not (line in added and B.COMMENT.match(line) and not DIRECTIVE.search(line))]
    return "\n".join(kept)


# Licence of the repositories GitHub does not identify (NOASSERTION, none), read by hand from their licence file.
LICENCE_BY_HAND = {
    "celery/celery": "BSD-3-Clause", "encode/django-rest-framework": "BSD-3-Clause", "nette/utils": "BSD-3-Clause OR GPL-2.0 OR GPL-3.0",
    "networkx/networkx": "BSD-3-Clause", "withastro/astro": "MIT", "matplotlib/matplotlib": "Matplotlib licence (PSF-based)",
}
# Rows of BF that are not built, with the reason. Licence: the code may not be redistributed freely or reused elsewhere.
_LICENCE = "licence restricts reuse"
_WORDS = "fewer than 3 scoring words are left once the words that occur in the code are removed"
_LINE = "no line of the buggy version can carry the planted bug"
_SIZE = "a source file is too large (over 120k characters or a line over 1500)"
_PROMPT = "the PR-Agent prompt is over 25000 characters (make_prompts.py)"
_SECURITY = "the commit headline or the code holds the security wording this non-security set excludes (cases_bugfix.check)"
SKIPPED = {
    "craftcms/cms 8c56c93": _LICENCE + " (Craft License)",
    "statamic/cms f3a8a78": _LICENCE + " (Statamic licence)",
    "directus/directus d595853": _LICENCE + " (Monospace Sustainable Core License)",
    "langchain-ai/langchain 67f17db": _LINE, "pestphp/pest ad1850b": _LINE, "nextcloud/server 9a25d74": _LINE,
    "remix-run/react-router 389e6c9": _SIZE, "sqlalchemy/sqlalchemy e31b2da": _SIZE, "django/django 31c3e4c": _SIZE,
    "nodejs/undici fcdd5a6": _WORDS, "pandas-dev/pandas 176746a": _WORDS, "pydantic/pydantic d398a5f": _WORDS,
    "mui/material-ui 6c4859a": _WORDS, "vitejs/vite 8413052": _WORDS, "Textualize/textual dc96539": _WORDS, "tornadoweb/tornado f0e9663": _WORDS,
    "symfony/symfony 5a75f48": _SECURITY + " (the headline holds \"DependencyInjection\")",
    "nestjs/nest 7c9c794": _SECURITY, "axios/axios 767b975": _SECURITY,
    "cakephp/cakephp 61e777e": _PROMPT, "trpc/trpc 7e95bbc": _PROMPT, "thephpleague/csv 404239f": _PROMPT, "aio-libs/aiohttp 0a11cb1": _PROMPT,
}


def licences(files_dir, repos, fetch):
    path = Path(files_dir) / "_licences.json"
    known = B.read_json(path) if path.exists() else {}
    if fetch:
        for repo in sorted(set(repos) - set(known)):
            run = subprocess.run(["gh", "api", f"repos/{repo}", "--jq", ".license.spdx_id // \"none\""], capture_output=True, text=True)
            known[repo] = run.stdout.strip() or "unknown"
        path.write_text(json.dumps(known, indent=1, sort_keys=True))
    return known


def build(row, commit, stored, distractor, licence):
    cand = commit["_candidate"]
    owner_repo = row["key"].rsplit(" ", 1)[0]
    date = commit["commit"]["committer"]["date"][:10]
    pairs, patches = {}, {}
    for name, entry in stored.items():
        if B.NOT_SOURCE.search(name) or name.endswith(".d.ts"):
            continue
        after_commit = entry["fixed"] if entry["fixed"] is not None else ""
        before_commit = entry["vulnerable"] if entry["vulnerable"] is not None else ""
        if row["role"] == "bug":
            after_commit = scrub_comments(after_commit, entry["patch"])
        for text in (after_commit, before_commit):
            if not B.usable(text):
                raise SystemExit(f"{row['key']}: {name} is not usable (size or lines)")
        # bug: before = fixed, after = buggy; clean: before = buggy (or parent), after = fixed (or commit)
        pairs[name] = (after_commit, before_commit) if row["role"] == "bug" else (before_commit, after_commit)
        patches[name] = entry["patch"]
    if not pairs:
        raise SystemExit(f"{row['key']}: no source file")
    for name, entry in distractor["files"].items():
        assert name not in pairs, (row["key"], name)
        pairs[name] = (entry["before"], entry["after"])
    bug_file, kind_at, bugs = next((n for n in pairs if B.LANG.get(Path(n).suffix.lower()) in LANGUAGES), next(iter(pairs))), None, []
    if row["role"] == "bug":
        order = [row["bugfile"]] if row["bugfile"] else sorted(patches, key=lambda n: -len(B.removed_lines(patches[n])))
        for bug_file in order:
            if bug_file not in pairs:
                continue
            fixed, buggy = pairs[bug_file]
            at, kind_at = (row["at"], "given") if row["at"] else B.pick_at(patches[bug_file], buggy, fixed)
            if at:
                break
        else:
            raise SystemExit(f"{row['key']}: no usable bug line")
        headline = cand["headline"].strip()
        body = " ".join(l.strip() for l in cand["body"].splitlines() if l.strip())[:300]
        what = headline
        note = NOTES.get(row["slug"]) or body
        explanation = f"{owner_repo}@{row['key'].rsplit(' ', 1)[1]} (fix commit {commit['sha'][:12]}): {headline}. {note}"
        explanation = " ".join(explanation.split())
        bugs.append({"file": bug_file, "at": at, "what": what, "words": row["words"], "severity": row["severity"],
                     "explanation": explanation, "category": row["category"]})
    suffix = Path(bug_file).suffix.lower()
    name = f"{'revert' if row['role'] == 'bug' else 'clean'}-{owner_repo.split('/')[1].lower()}-{row['slug']}"
    source = cand.get("source", "repo")
    meta = {"role": row["role"], "kind": row["kind"] if row["role"] == "clean" else "fix", "category": row["category"],
            "severity": row["severity"], "repo": owner_repo, "commit": commit["sha"], "commit_date": date,
            "period": "recent" if date >= "2025-01-01" else "old", "source": source,
            "dataset_category": cand.get("category") or None, "language": B.LANG[suffix], "licence": licence,
            "dataset_licence": "MIT" if source in ("bugsphp", "tsbugs") else None,
            "headline": cand["headline"].strip(), "at_kind": kind_at,
            "distractor": {"commit": distractor["sha"], "message": distractor["message"], "files": sorted(distractor["files"])}}
    return {"name": name, "files": {n: list(p) for n, p in pairs.items()}, "bugs": bugs, "meta": meta}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--commits", required=True, action="append")
    parser.add_argument("--files", required=True)
    parser.add_argument("--out", default="cases_bugfix_data.json")
    parser.add_argument("--fetch", action="store_true", help="download the file contents (read-only gh api calls)")
    args = parser.parse_args()
    ids = [r["key"] for r in BF]
    assert len(ids) == len(set(ids)), "duplicate key in BF"
    lic = licences(args.files, [r["key"].rsplit(" ", 1)[0] for r in BF], args.fetch)
    cases, failures = [], []
    assert set(SKIPPED) <= set(ids), ("SKIPPED names a row that does not exist", set(SKIPPED) - set(ids))
    for row in BF:
        if row["key"] in SKIPPED:
            continue
        owner_repo, sha = row["key"].rsplit(" ", 1)
        owner, repo = owner_repo.split("/")
        commit = find_commit(args.commits, row["key"])
        assert commit["sha"].startswith(sha), (row["key"], commit["sha"])
        advisory = {"_commit_url": f"https://github.com/{owner}/{repo}/commit/{commit['sha']}"}
        if args.fetch:
            B.fetch_files(row, advisory, commit, args.files)
        stored = B.read_json(Path(args.files) / (row["ghsa"] + ".json"))
        if args.fetch:
            bug_paths = {n for n in stored if not B.NOT_SOURCE.search(n)}
            try:
                B.fetch_distractor(row, commit, owner, repo, args.files, bug_paths)
                limit = DCHARS.get(row["slug"])
                for _ in range(12):  # a commit with huge files is skipped: its message is added to the excluded words
                    path = Path(args.files) / (row["ghsa"] + ".distractor.json")
                    dist = B.read_json(path)
                    size = sum(len(f["before"]) + len(f["after"]) for f in dist["files"].values())
                    if limit is None or size <= limit:
                        break
                    path.unlink()
                    B.BAD_MESSAGE = re.compile(B.BAD_MESSAGE.pattern + "|" + re.escape(dist["message"]), re.I)
                    B.fetch_distractor(row, commit, owner, repo, args.files, bug_paths)
            except SystemExit as error:  # a repository without a fitting earlier commit: the case is dropped
                failures.append((row["slug"], str(error)))
                continue
        if not (Path(args.files) / (row["ghsa"] + ".distractor.json")).exists():
            continue
        distractor = B.read_json(Path(args.files) / (row["ghsa"] + ".distractor.json"))
        try:
            cases.append(build(row, commit, stored, distractor, LICENCE_BY_HAND.get(owner_repo) or lic.get(owner_repo, "unknown")))
        except SystemExit as error:  # report every failing case at once instead of stopping at the first
            failures.append((row["slug"], str(error)))
    for case in cases:
        for bug in case["bugs"]:
            before, after = case["files"][bug["file"]]
            keep = [w for w in bug["words"] if not (w in before.lower() and w in after.lower())]
            if len(keep) < 3:
                failures.append((case["name"], f"fewer than 3 words left after dropping code words: {keep}"))
            bug["words"] = keep
    for slug, message in failures:
        print("FAILED", slug, message)
    if failures:
        raise SystemExit(f"{len(failures)} case(s) failed: fix BF/AT and run again")
    Path(args.out).write_text(json.dumps(cases, indent=1, ensure_ascii=False))
    for c in cases:
        m = c["meta"]
        bug_line = f" at={c['bugs'][0]['at'][:70]!r} ({m['at_kind']}) in {c['bugs'][0]['file']}" if c["bugs"] else ""
        print(f"{c['name']} | {m['language']} | {m['commit_date']} | {m['severity']} | files {len(c['files'])} | "
              f"changed {B.changed_lines({k: tuple(v) for k, v in c['files'].items()})}{bug_line}")


if __name__ == "__main__":
    main()
