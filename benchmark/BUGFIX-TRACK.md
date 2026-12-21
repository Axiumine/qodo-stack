# Real bug-fix review track (`cases_bugfix.py`)

Ordinary (non-security) bugs of popular JS, TypeScript, Python and PHP projects, turned into review cases the same way as the CVE sets: a bug
case is a pull request that reverts a real fix, a clean case runs a fix or an ordinary refactoring forward. Each PR also carries 1-3 files of an
ordinary earlier commit of the same repository as noise.

**109 cases: 84 PRs with one real bug, 25 clean.** Sources: repo 92, bugsphp 9, tsbugs 8 (`repo` = fix commits found through the GitHub API; BugsPHP and TSBugs are public bug datasets, both MIT). Languages: Python 42, PHP 29, TypeScript 28, JavaScript 10.

**Never measured.** The set was still being built when the benchmark runs were made: there are no prompts, answers or scores of an earlier
version, and no published number depends on it. The data file built now is the first one.

## Build

```
python3 -I build_bugfix_cases.py --commits <bugfix-commits> --commits <bugfix-refactors> --files <bugfix-files> --out cases_bugfix_data.json
python3 -B make_prompts.py --cases cases_bugfix --out prompts_bugfix     # refuses a prompt over 25000 characters
TMPDIR=<scratch> python3 -B selftest_bugfix.py
```

The three folders hold the downloaded commits and file contents (`bugfix_fetch_details.py`, `bugfix_fetch_dataset_details.py`, `--fetch`).

## Rows of the curated table that are not built

- licence restricts reuse (Craft License): `craftcms/cms 8c56c93`
- licence restricts reuse (Statamic licence): `statamic/cms f3a8a78`
- licence restricts reuse (Monospace Sustainable Core License): `directus/directus d595853`
- no line of the buggy version can carry the planted bug: `langchain-ai/langchain 67f17db`, `pestphp/pest ad1850b`, `nextcloud/server 9a25d74`
- a source file is too large (over 120k characters or a line over 1500): `remix-run/react-router 389e6c9`, `sqlalchemy/sqlalchemy e31b2da`, `django/django 31c3e4c`
- fewer than 3 scoring words are left once the words that occur in the code are removed: `nodejs/undici fcdd5a6`, `pandas-dev/pandas 176746a`, `pydantic/pydantic d398a5f`, `mui/material-ui 6c4859a`, `vitejs/vite 8413052`, `Textualize/textual dc96539`, `tornadoweb/tornado f0e9663`
- the commit headline or the code holds the security wording this non-security set excludes (cases_bugfix.check) (the headline holds "DependencyInjection"): `symfony/symfony 5a75f48`
- the commit headline or the code holds the security wording this non-security set excludes (cases_bugfix.check): `nestjs/nest 7c9c794`, `axios/axios 767b975`
- the PR-Agent prompt is over 25000 characters (make_prompts.py): `cakephp/cakephp 61e777e`, `trpc/trpc 7e95bbc`, `thephpleague/csv 404239f`, `aio-libs/aiohttp 0a11cb1`

## Licences and attribution

The code in the cases belongs to the projects below and **stays under each project's own licence**. Repositories whose licence forbids
redistribution or restricts reuse were left out. The copies are modified: files are selected, the fix is reversed in bug cases, and the comment
lines the fix added are removed from the fixed version. Licences: MIT 74, BSD-3-Clause 25, Apache-2.0 5, AGPL-3.0 2, Matplotlib licence (PSF-based) 2, BSD-3-Clause OR GPL-2.0 OR GPL-3.0 1.

| Case | Project | Commit | Noise commit | Licence |
|---|---|---|---|---|
| revert-ant-design-default-sort-order-ignored-grouping-columns | [ant-design/ant-design](https://github.com/ant-design/ant-design) | `3a96eaa7a2` | `3e81ebe402` | MIT |
| revert-ant-design-falsy-button-text-replaced-by-default | [ant-design/ant-design](https://github.com/ant-design/ant-design) | `4f5385fac9` | `621b63dff5` | MIT |
| clean-axios-axioserror-from-copies-status | [axios/axios](https://github.com/axios/axios) | `d51accbea1` | `e0a120620e` | MIT |
| clean-axios-to-json-object-weakset | [axios/axios](https://github.com/axios/axios) | `f2b903fcea` | `302e2739c6` | MIT |
| clean-cakephp-sqlite-origin-key-fallback | [cakephp/cakephp](https://github.com/cakephp/cakephp) | `bb3900e7ae` | `8304d0b800` | MIT |
| revert-cakephp-set-error-dotted-field | [cakephp/cakephp](https://github.com/cakephp/cakephp) | `01e3f6a04f` | `2f216b6388` | MIT |
| revert-cakephp-undefined-errorhandler-in-catch | [cakephp/cakephp](https://github.com/cakephp/cakephp) | `90f65b79d1` | `4825a00097` | MIT |
| clean-celery-owned-by-comprehension | [celery/celery](https://github.com/celery/celery) | `300bb3b9da` | `3511be41db` | BSD-3-Clause |
| revert-celery-local-timezone-negative-offset | [celery/celery](https://github.com/celery/celery) | `856df3cf61` | `3511be41db` | BSD-3-Clause |
| revert-celery-saferepr-drops-closing-bracket | [celery/celery](https://github.com/celery/celery) | `933183fc38` | `6ef562b9c5` | BSD-3-Clause |
| revert-celery-write-generator-stopiteration | [celery/celery](https://github.com/celery/celery) | `cf0dc0d1c7` | `3511be41db` | BSD-3-Clause |
| revert-zod-json-pointer-ref-resolves-only-def | [colinhacks/zod](https://github.com/colinhacks/zod) | `00f532f1c5` | `8651451b82` | MIT |
| revert-django-uuid-lookup-mutates-rhs | [django/django](https://github.com/django/django) | `6de4b35a79` | `c01135b42f` | BSD-3-Clause |
| clean-dbal-sqlite-transaction-dedup | [doctrine/dbal](https://github.com/doctrine/dbal) | `08d894ed83` | `caec279670` | MIT |
| revert-orm-paginator-discriminator-parameters | [doctrine/orm](https://github.com/doctrine/orm) | `f2d15c202d` | `de2c7b0f63` | MIT |
| revert-orm-single-scalar-hidden-fields | [doctrine/orm](https://github.com/doctrine/orm) | `62a0d7359b` | `5aba762a33` | MIT |
| revert-orm-wrong-association-in-validator-message | [doctrine/orm](https://github.com/doctrine/orm) | `79f73a23f3` | `223b2650c4` | MIT |
| revert-django-rest-framework-get-choices-unhashable-representation | [encode/django-rest-framework](https://github.com/encode/django-rest-framework) | `3f21f79707` | `c3e3a3c830` | BSD-3-Clause |
| revert-django-rest-framework-html-form-empty-datetime | [encode/django-rest-framework](https://github.com/encode/django-rest-framework) | `c0407dee6e` | `1f2daaf53c` | BSD-3-Clause |
| revert-django-rest-framework-openapi-zero-bounds | [encode/django-rest-framework](https://github.com/encode/django-rest-framework) | `cf582fb58e` | `1f2daaf53c` | BSD-3-Clause |
| revert-django-rest-framework-related-field-huge-float | [encode/django-rest-framework](https://github.com/encode/django-rest-framework) | `5b2871f8cc` | `e140de794d` | BSD-3-Clause |
| clean-starlette-multipart-charset-lookup | [encode/starlette](https://github.com/encode/starlette) | `48e657ab0c` | `2284ff008c` | BSD-3-Clause |
| revert-eslint-exponentiation-autofix-async-function-base | [eslint/eslint](https://github.com/eslint/eslint) | `93de066d41` | `92086c87e0` | MIT |
| revert-express-send-etag-with-transfer-encoding | [expressjs/express](https://github.com/expressjs/express) | `9a34acf03c` | `9c756b0105` | MIT |
| revert-fabric.js-enliven-unregistered-class | [fabricjs/fabric.js](https://github.com/fabricjs/fabric.js) | `c36303972c` | `3db87f602c` | MIT |
| clean-fastify-validator-sync-throw | [fastify/fastify](https://github.com/fastify/fastify) | `d338dca5ab` | `d6d408a3d9` | MIT |
| clean-guzzle-extract-redirect-helper-methods | [guzzle/guzzle](https://github.com/guzzle/guzzle) | `f52d666d68` | `837b462df2` | MIT |
| clean-core-universal-active-child-nonstring-template | [home-assistant/core](https://github.com/home-assistant/core) | `541db29f8a` | `88f69b2533` | Apache-2.0 |
| revert-core-nest-credential-expiry-timezone | [home-assistant/core](https://github.com/home-assistant/core) | `8b9ad9d404` | `fb71d4b8e8` | Apache-2.0 |
| revert-hono-query-param-encoded-duplicates | [honojs/hono](https://github.com/honojs/hono) | `eb78ecaabe` | `d29982cc40` | MIT |
| revert-transformers-get-image-size-pil-order-swapped | [huggingface/transformers](https://github.com/huggingface/transformers) | `2cd937d0d4` | `029045ca87` | Apache-2.0 |
| revert-dayjs-timezone-invalid-date | [iamkun/dayjs](https://github.com/iamkun/dayjs) | `dad46e6fe5` | `b9815f9884` | MIT |
| revert-dayjs-utc-offset-mutates-instance | [iamkun/dayjs](https://github.com/iamkun/dayjs) | `fefdcd4b6b` | `daa137962d` | MIT |
| revert-vue-i18n-translate-empty-default-message | [intlify/vue-i18n](https://github.com/intlify/vue-i18n) | `4b231ceffe` | `1ba1a28ac7` | MIT |
| revert-jest-require-resolve-paths-not-guarded | [jestjs/jest](https://github.com/jestjs/jest) | `fa26abfeed` | `4fe42024b0` | MIT |
| revert-jest-shutdown-state-compared-not-assigned | [jestjs/jest](https://github.com/jestjs/jest) | `bd0b2483c4` | `e6d71a25b0` | MIT |
| revert-langchain-translator-mutates-caller-block | [langchain-ai/langchain](https://github.com/langchain-ai/langchain) | `6f28e050d7` | `7ce3593b63` | MIT |
| clean-framework-process-fake-shorthands | [laravel/framework](https://github.com/laravel/framework) | `f10b9a1572` | `31dbc2b9b0` | MIT |
| revert-framework-str-mask-repeated-chars | [laravel/framework](https://github.com/laravel/framework) | `b32193bfd7` | `0585be38db` | MIT |
| revert-marshmallow-pluck-empty-data-key | [marshmallow-code/marshmallow](https://github.com/marshmallow-code/marshmallow) | `5761beab39` | `fcb0f9abd6` | MIT |
| clean-matplotlib-extract-colorbar-patch-ax-methods | [matplotlib/matplotlib](https://github.com/matplotlib/matplotlib) | `27d5d426c7` | `a8c0a21188` | Matplotlib licence (PSF-based) |
| revert-matplotlib-boxplot-stats-all-masked-input | [matplotlib/matplotlib](https://github.com/matplotlib/matplotlib) | `88d1982975` | `df49f80cdf` | Matplotlib licence (PSF-based) |
| revert-material-ui-blend-ignores-hsl-color-channels | [mui/material-ui](https://github.com/mui/material-ui) | `1a44502f9c` | `a1ea2520ac` | MIT |
| revert-material-ui-slider-float-step | [mui/material-ui](https://github.com/mui/material-ui) | `91aa22da28` | `ddb473f678` | MIT |
| revert-nest-render-mutates-returned-value | [nestjs/nest](https://github.com/nestjs/nest) | `7a038c32be` | `4d63dc2d02` | MIT |
| revert-utils-array-list-prepend-empty | [nette/utils](https://github.com/nette/utils) | `3084eaa791` | `0185cea710` | BSD-3-Clause OR GPL-2.0 OR GPL-3.0 |
| revert-networkx-dominating-set-cost-ignores-covered | [networkx/networkx](https://github.com/networkx/networkx) | `a9c8113b85` | `991fbe966a` | BSD-3-Clause |
| revert-networkx-group-betweenness-order | [networkx/networkx](https://github.com/networkx/networkx) | `c1ebe046ec` | `2d91736282` | BSD-3-Clause |
| revert-networkx-ismags-empty-candidates | [networkx/networkx](https://github.com/networkx/networkx) | `c94928ed94` | `8da1628bfa` | BSD-3-Clause |
| revert-networkx-to-agraph-string-pos-indexed | [networkx/networkx](https://github.com/networkx/networkx) | `a52487a5f5` | `dba6e0fade` | BSD-3-Clause |
| clean-server-manifest-empty-display-override | [nextcloud/server](https://github.com/nextcloud/server) | `1539900ccb` | `e3507b7d9d` | AGPL-3.0 |
| revert-server-imip-reply-attendee-case | [nextcloud/server](https://github.com/nextcloud/server) | `6221fbb80e` | `8197448de5` | AGPL-3.0 |
| revert-nuxt-async-data-abort-listener-leak | [nuxt/nuxt](https://github.com/nuxt/nuxt) | `c0ad3d2d49` | `8dd20664d7` | MIT |
| revert-flask-test-client-context-order | [pallets/flask](https://github.com/pallets/flask) | `53b8f08218` | `adeea00707` | BSD-3-Clause |
| revert-werkzeug-build-external-url-condition | [pallets/werkzeug](https://github.com/pallets/werkzeug) | `884437aef9` | `a852be7a4c` | BSD-3-Clause |
| revert-werkzeug-negative-small-float-url-sign | [pallets/werkzeug](https://github.com/pallets/werkzeug) | `594452f6a4` | `6b4134a972` | BSD-3-Clause |
| revert-werkzeug-not-modified-drops-all-headers | [pallets/werkzeug](https://github.com/pallets/werkzeug) | `15fc22b699` | `ff60e69901` | BSD-3-Clause |
| revert-werkzeug-partial-boundary-ignores-data-start | [pallets/werkzeug](https://github.com/pallets/werkzeug) | `06f33b2418` | `37797aba26` | BSD-3-Clause |
| revert-pest-popargument-drops-duplicate-arguments | [pestphp/pest](https://github.com/pestphp/pest) | `8467c64c22` | `774a340400` | MIT |
| revert-php-cs-fixer-hidden-params-regex-matches-one | [PHP-CS-Fixer/PHP-CS-Fixer](https://github.com/PHP-CS-Fixer/PHP-CS-Fixer) | `a5f0dace7f` | `47960201d6` | MIT |
| revert-php-cs-fixer-static-keyword-treated-as-closure | [PHP-CS-Fixer/PHP-CS-Fixer](https://github.com/PHP-CS-Fixer/PHP-CS-Fixer) | `adf4d08979` | `1782bc3ddb` | MIT |
| revert-phpspreadsheet-branch-pruner-nested-if | [PHPOffice/PhpSpreadsheet](https://github.com/PHPOffice/PhpSpreadsheet) | `a7dbf35f62` | `37b7907994` | MIT |
| revert-phpspreadsheet-wildcard-delimiter-and-empty-match | [PHPOffice/PhpSpreadsheet](https://github.com/PHPOffice/PhpSpreadsheet) | `e01a81ec5e` | `f0791aec7a` | MIT |
| revert-zustand-persist-set-state-arguments | [pmndrs/zustand](https://github.com/pmndrs/zustand) | `da2706c3ed` | `6e026d7530` | MIT |
| revert-pnpm-repo-root-misses-ancestor-project | [pnpm/pnpm](https://github.com/pnpm/pnpm) | `a1ee91f0da` | `114b1938b1` | MIT |
| revert-prettier-markdown-linebreak-previous-undefined-access | [prettier/prettier](https://github.com/prettier/prettier) | `ccdf5e4558` | `eea6146027` | MIT |
| revert-black-parse-error-line-numbers | [psf/black](https://github.com/psf/black) | `b1c244db98` | `e0d5d1fa43` | MIT |
| clean-requests-prepare-body-getattr-wrappers | [psf/requests](https://github.com/psf/requests) | `6404f345e5` | `00600b38f4` | Apache-2.0 |
| revert-puppeteer-cookie-domain-misses-bare-host | [puppeteer/puppeteer](https://github.com/puppeteer/puppeteer) | `884a8c3a62` | `9f15c77723` | Apache-2.0 |
| clean-pydantic-callable-params-display-fix | [pydantic/pydantic](https://github.com/pydantic/pydantic) | `fa156283c7` | `1e40cc1354` | MIT |
| clean-pip-strip-extras-returns-set | [pypa/pip](https://github.com/pypa/pip) | `2297a4bef2` | `f451950e67` | MIT |
| revert-pip-show-missing-metadata-version | [pypa/pip](https://github.com/pypa/pip) | `4ab145f7b7` | `9c86b265d6` | MIT |
| clean-pytest-approx-inline-set-default | [pytest-dev/pytest](https://github.com/pytest-dev/pytest) | `5085bb1972` | `cf76861fa5` | MIT |
| clean-pytest-inline-approx-check-type | [pytest-dev/pytest](https://github.com/pytest-dev/pytest) | `f3a92199fe` | `9fa5673545` | MIT |
| clean-pytest-truncation-params-take-config | [pytest-dev/pytest](https://github.com/pytest-dev/pytest) | `630a96e77d` | `b4e846616c` | MIT |
| revert-attrs-disabled-validators-nesting-reset | [python-attrs/attrs](https://github.com/python-attrs/attrs) | `af9c510912` | `862696afb5` | MIT |
| revert-poetry-upload-not-retried-after-register | [python-poetry/poetry](https://github.com/python-poetry/poetry) | `5cff2a1c73` | `9eac0a9e74` | MIT |
| revert-cli-android-launch-activity | [react-native-community/cli](https://github.com/react-native-community/cli) | `af5858a50f` | `21a82d4635` | MIT |
| revert-redux-toolkit-set-all-duplicate-ids | [reduxjs/redux-toolkit](https://github.com/reduxjs/redux-toolkit) | `9843cf978a` | `40b7ca14ac` | MIT |
| revert-llamaindexts-workflow-output-event-check | [run-llama/LlamaIndexTS](https://github.com/run-llama/LlamaIndexTS) | `17f9022d22` | `f865c984d3` | MIT |
| revert-scikit-learn-partial-fit-returns-none | [scikit-learn/scikit-learn](https://github.com/scikit-learn/scikit-learn) | `278109c946` | `3a7acbc00b` | BSD-3-Clause |
| revert-scikit-learn-tsne-pca-init-constant-data-division | [scikit-learn/scikit-learn](https://github.com/scikit-learn/scikit-learn) | `94305cc6a5` | `1a6cfd9b5c` | BSD-3-Clause |
| clean-scrapy-simplify-next-slot-selection | [scrapy/scrapy](https://github.com/scrapy/scrapy) | `886b87a722` | `fbfc89ae7b` | BSD-3-Clause |
| revert-scrapy-localcache-evicts-on-key-update | [scrapy/scrapy](https://github.com/scrapy/scrapy) | `a4109754c5` | `6057f02dde` | BSD-3-Clause |
| revert-monolog-line-formatter-escaped-backslash | [Seldaek/monolog](https://github.com/Seldaek/monolog) | `320909a1d1` | `b3ac20ef32` | MIT |
| revert-monolog-stream-handler-partial-write | [Seldaek/monolog](https://github.com/Seldaek/monolog) | `f502a45305` | `ede3437579` | MIT |
| clean-laravel-medialibrary-extract-delete-all-media | [spatie/laravel-medialibrary](https://github.com/spatie/laravel-medialibrary) | `ce0c4d31b6` | `2d5292b0dc` | MIT |
| revert-laravel-medialibrary-set-new-order-string-keys | [spatie/laravel-medialibrary](https://github.com/spatie/laravel-medialibrary) | `ab6d9099fb` | `10bbf232d2` | MIT |
| clean-laravel-permission-initialize-cache-tenant-switch | [spatie/laravel-permission](https://github.com/spatie/laravel-permission) | `e80d7b0527` | `4c32cdcfd4` | MIT |
| revert-xstate-initial-state-eventless-transitions | [statelyai/xstate](https://github.com/statelyai/xstate) | `333f803f96` | `a4c8ead996` | MIT |
| revert-svelte-async-derived-null-boundary-crash | [sveltejs/svelte](https://github.com/sveltejs/svelte) | `fe9ab936b6` | `04d408b29d` | MIT |
| revert-symfony-debug-translation-exit-code-flags | [symfony/symfony](https://github.com/symfony/symfony) | `5439bf299b` | `08ddac5625` | MIT |
| revert-symfony-normalizer-nullable-map-values | [symfony/symfony](https://github.com/symfony/symfony) | `d0284f9cc6` | `873a86e26e` | MIT |
| revert-tailwindcss-unescape-crashes-invalid-codepoint | [tailwindlabs/tailwindcss](https://github.com/tailwindlabs/tailwindcss) | `bd30a716e6` | `bb2f170514` | MIT |
| clean-table-range-filter-auto-remove | [TanStack/table](https://github.com/TanStack/table) | `56ab4734e8` | `1779111e50` | MIT |
| revert-table-median-non-numeric-values | [TanStack/table](https://github.com/TanStack/table) | `18aaf922b2` | `1779111e50` | MIT |
| revert-table-sub-row-selected-unselectable | [TanStack/table](https://github.com/TanStack/table) | `cd3bdfd552` | `dde82482d2` | MIT |
| revert-user-event-clipboard-teardown-no-window | [testing-library/user-event](https://github.com/testing-library/user-event) | `4f882e63ec` | `31806292fa` | MIT |
| revert-rich-traceback-offset-none | [Textualize/rich](https://github.com/Textualize/rich) | `a34914be5d` | `d013fd67d7` | MIT |
| revert-csv-buffer-nth-after-deletion | [thephpleague/csv](https://github.com/thephpleague/csv) | `542564bfe9` | `137dcde739` | MIT |
| revert-flysystem-ftp-connection-state-after-root-failure | [thephpleague/flysystem](https://github.com/thephpleague/flysystem) | `b94d2e6bf0` | `8ae30f4230` | MIT |
| revert-fastapi-empty-file-list-value-read | [tiangolo/fastapi](https://github.com/tiangolo/fastapi) | `fab6eeacae` | `6eae2f3456` | MIT |
| revert-ghost-get-helper-safe-string-filter | [TryGhost/Ghost](https://github.com/TryGhost/Ghost) | `a97a20b52b` | `e9956bf64b` | MIT |
| revert-twig-template-wrapper-globals | [twigphp/Twig](https://github.com/twigphp/Twig) | `0e1852632f` | `1de0bfceb4` | BSD-3-Clause |
| revert-hocuspocus-document-name-url-decode | [ueberdosis/hocuspocus](https://github.com/ueberdosis/hocuspocus) | `1de07ffd47` | `3b236361e8` | MIT |
| clean-core-custom-element-interface-instead-of-import | [vuejs/core](https://github.com/vuejs/core) | `e1ccd9fde8` | `0596a5f591` | MIT |
| clean-astro-remove-unused-page-input | [withastro/astro](https://github.com/withastro/astro) | `ec2799295f` | `88767f2e1c` | MIT |
| revert-xyflow-auto-pan-keeps-running | [xyflow/xyflow](https://github.com/xyflow/xyflow) | `44c836da32` | `7cb9a8686d` | MIT |
| clean-yii2-mssql-reset-sequence | [yiisoft/yii2](https://github.com/yiisoft/yii2) | `7037fd46ab` | `9a3797b11f` | BSD-3-Clause |
