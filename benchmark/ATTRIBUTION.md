# Code of other projects in the benchmark: sources and licences

The synthetic sets (`cases.py`, `cases_light.py`, `cases_hard.py`, `cases_sec.py`, `cases_fp.py`, `cases_pilot.py`) were written for this
benchmark and are under the licence of this repository. The cases below contain code of the projects named: **each stays under its own
licence**, not under the licence of this repository. The same code appears in `prompts_cve*/`, `prompts_realhist/`, `results/`,
`judge/` and `sonnet-review/`. The copies are modified: files are selected and trimmed, the fix is reversed in bug cases, and comments that
named the vulnerability were removed (`CVE-TRACK.md`, `CVE2-TRACK.md`, `REALHIST-TRACK.md`). Licence texts: `licences/`.

CVE and GHSA identifiers, severities and titles come from the [GitHub Advisory Database](https://github.com/github/advisory-database),
licensed CC BY 4.0.

Some `cases_bugfix` rows come from the BugsPHP and TSBugs bug datasets (both MIT); `BUGFIX-TRACK.md`.

## Which projects are included

Only code under a clear open-source licence that allows redistribution, read from the licence text at the commit used. Code with no
licence text, a source-available licence or extra restrictions is not published.

## Projects with more than one licence

- MCPJam/inspector: Apache-2.0 for the files used; some other folders of the project have their own licence.
- pnpm/pnpm: MIT for the files used; one other folder of the project is source-available.
- authlib/authlib: BSD-3-Clause, which the project offers to any user; a commercial licence is an alternative.
- wolfSSL/wolfssl-py: GPL-2.0, or a commercial licence.
- pimcore/pimcore: GPL-3.0, or the Pimcore Commercial License.
- vendurehq/vendure: GPL-3.0 (with a plugin exception), or the Vendure Commercial License.

## `cases_cve` (31 cases)

| Case | Project | Commit | Noise commit | Licence | Licence text |
|---|---|---|---|---|---|
| revert-cve-2026-96620-agent-sdk-resume-flag | [anthropics/claude-agent-sdk-python](https://github.com/anthropics/claude-agent-sdk-python) | `347a1cb88d` | `b817bf5f24` | MIT | [anthropics__claude-agent-sdk-python.txt](licences/anthropics__claude-agent-sdk-python.txt) |
| revert-cve-2026-114616-authlib-empty-hmac-key | [authlib/authlib](https://github.com/authlib/authlib) | `4ff30db442` | `891e3f10ae` | BSD-3-Clause | [authlib__authlib.txt](licences/authlib__authlib.txt) |
| revert-cve-2026-106488-backstage-oidc-email | [backstage/backstage](https://github.com/backstage/backstage) | `1b1f05e821` | `a49804feed` | Apache-2.0 | [backstage__backstage.txt](licences/backstage__backstage.txt) |
| revert-cve-2025-45346-bacula-web-filename-sqli | [bacula-web/bacula-web](https://github.com/bacula-web/bacula-web) | `ad5d94809f` | `9c067a603a` | GPL-2.0 | [bacula-web__bacula-web.txt](licences/bacula-web__bacula-web.txt) |
| revert-cve-2025-27520-bentoml-pickle | [bentoml/BentoML](https://github.com/bentoml/BentoML) | `b35f4f4fcc` | `08719b3007` | Apache-2.0 | [bentoml__BentoML.txt](licences/bentoml__BentoML.txt) |
| revert-cve-2026-33943-happy-dom-export-names | [capricorn86/happy-dom](https://github.com/capricorn86/happy-dom) | `5437fdf8f1` | `7d27984aff` | MIT | [capricorn86__happy-dom.txt](licences/capricorn86__happy-dom.txt) |
| revert-cve-2008-0252-cherrypy-session-path | [cherrypy/cherrypy](https://github.com/cherrypy/cherrypy) | `37b856eba6` | `97a79ea585` | BSD (declared in setup.py) | [cherrypy__cherrypy.txt](licences/cherrypy__cherrypy.txt) |
| revert-cve-2022-1850-filegator-path-dots | [filegator/filegator](https://github.com/filegator/filegator) | `6e2b68f17f` | `0d4fe5acae` | MIT | [filegator__filegator.txt](licences/filegator__filegator.txt) |
| revert-cve-2026-25878-frosh-adminer-no-auth | [FriendsOfShopware/FroshPlatformAdminer](https://github.com/FriendsOfShopware/FroshPlatformAdminer) | `c4dd6c3462` | `ca8881a6a1` | MIT | [FriendsOfShopware__FroshPlatformAdminer.txt](licences/FriendsOfShopware__FroshPlatformAdminer.txt) |
| revert-cve-2025-69662-geopandas-postgis-sqli | [geopandas/geopandas](https://github.com/geopandas/geopandas) | `6aa8ef14ff` | `6c0ab4ab0a` | BSD-3-Clause | [geopandas__geopandas.txt](licences/geopandas__geopandas.txt) |
| revert-cve-2026-84364-hono-parsebody-nesting | [honojs/hono](https://github.com/honojs/hono) | `531e9c5a3a` | `28a9c12891` | MIT | [honojs__hono.txt](licences/honojs__hono.txt) |
| revert-cve-2026-102275-pyjwt-okp-keypair | [jpadilla/pyjwt](https://github.com/jpadilla/pyjwt) | `3cd9ceec33` | `ba4853a75f` | MIT | [jpadilla__pyjwt.txt](licences/jpadilla__pyjwt.txt) |
| revert-cve-2021-41184-jquery-ui-position-of | [jquery/jquery-ui](https://github.com/jquery/jquery-ui) | `effa323f15` | `834ee5f7cf` | MIT | [jquery__jquery-ui.txt](licences/jquery__jquery-ui.txt) |
| revert-cve-2022-4105-kiwitcms-history-diff-xss | [kiwitcms/kiwi](https://github.com/kiwitcms/kiwi) | `a2b169ffde` | `a54cbbf73d` | GPL-2.0 | [kiwitcms__kiwi.txt](licences/kiwitcms__kiwi.txt) |
| revert-cve-2024-48908-lychee-action-version-input | [lycheeverse/lychee-action](https://github.com/lycheeverse/lychee-action) | `7cd0af4c74` | `22c8e46b8f` | Apache-2.0 OR MIT | [lycheeverse__lychee-action.txt](licences/lycheeverse__lychee-action.txt) |
| revert-cve-2026-23744-mcpjam-bind-all | [MCPJam/inspector](https://github.com/MCPJam/inspector) | `e6b9cf9d9e` | `570cebb5b9` | Apache-2.0 | [MCPJam__inspector.txt](licences/MCPJam__inspector.txt) |
| clean-cve-2026-73569-fast-xml-parser-doctype | [NaturalIntelligence/fast-xml-parser](https://github.com/NaturalIntelligence/fast-xml-parser) | `4e546e0398` | `b6c41ea401` | MIT | [NaturalIntelligence__fast-xml-parser.txt](licences/NaturalIntelligence__fast-xml-parser.txt) |
| revert-cve-2026-35515-nestjs-sse-newline | [nestjs/nest](https://github.com/nestjs/nest) | `83558ae774` | `a39e345b0a` | MIT | [nestjs__nest.txt](licences/nestjs__nest.txt) |
| clean-cve-2026-63671-nuxt-mdc-sanitizer | [nuxt-content/mdc](https://github.com/nuxt-content/mdc) | `61d636c298` | `160100b145` | MIT | [nuxt-content__mdc.txt](licences/nuxt-content__mdc.txt) |
| clean-cve-2025-47271-ozi-publish-env | [OZI-Project/publish](https://github.com/OZI-Project/publish) | `abd8524ec6` | `8297bf5205` | Apache-2.0 WITH LLVM-exception | [OZI-Project__publish.txt](licences/OZI-Project__publish.txt) |
| clean-cve-2024-56410-phpspreadsheet-html-writer | [PHPOffice/PhpSpreadsheet](https://github.com/PHPOffice/PhpSpreadsheet) | `45052f88e0` | `62476437ab` | MIT | [PHPOffice__PhpSpreadsheet.txt](licences/PHPOffice__PhpSpreadsheet.txt) |
| revert-cve-2023-47637-pimcore-multiselect-sqli | [pimcore/pimcore](https://github.com/pimcore/pimcore) | `d164d99c90` | `51ad8c10ef` | GPL-3.0 (or commercial) | [pimcore__pimcore.txt](licences/pimcore__pimcore.txt) |
| clean-cve-2026-5366-prefect-commit-sha | [PrefectHQ/prefect](https://github.com/PrefectHQ/prefect) | `6a9d991871` | `9391d23d6e` | Apache-2.0 | [PrefectHQ__prefect.txt](licences/PrefectHQ__prefect.txt) |
| revert-cve-2026-59891-sigstore-oci-credentials | [sigstore/sigstore-js](https://github.com/sigstore/sigstore-js) | `85c5838075` | `04ea25a572` | Apache-2.0 | [sigstore__sigstore-js.txt](licences/sigstore__sigstore-js.txt) |
| revert-cve-2026-92692-sulu-smartcontent-sql2 | [sulu/sulu](https://github.com/sulu/sulu) | `d19c01487a` | `9bf16d2552` | MIT | [sulu__sulu.txt](licences/sulu__sulu.txt) |
| revert-cve-2023-29008-sveltekit-content-type-case | [sveltejs/kit](https://github.com/sveltejs/kit) | `ba436c6685` | `369e7d6851` | MIT | [sveltejs__kit.txt](licences/sveltejs__kit.txt) |
| revert-cve-2026-48489-symfony-failure-forward | [symfony/symfony](https://github.com/symfony/symfony) | `c48a427630` | `4b63c3a3f7` | MIT | [symfony__symfony.txt](licences/symfony__symfony.txt) |
| revert-cve-2025-54416-branch-names-eval | [tj-actions/branch-names](https://github.com/tj-actions/branch-names) | `e497ceb8cc` | `af406356b4` | MIT | [tj-actions__branch-names.txt](licences/tj-actions__branch-names.txt) |
| revert-cve-2025-64519-torrentpier-modcp-sqli | [torrentpier/torrentpier](https://github.com/torrentpier/torrentpier) | `6a0f6499d8` | `6fbe294c4e` | MIT | [torrentpier__torrentpier.txt](licences/torrentpier__torrentpier.txt) |
| clean-cve-2025-64712-unstructured-msg-filename | [Unstructured-IO/unstructured](https://github.com/Unstructured-IO/unstructured) | `b01d35b237` | `8fd07fd9f6` | Apache-2.0 | [Unstructured-IO__unstructured.txt](licences/Unstructured-IO__unstructured.txt) |
| revert-cve-2025-55303-astro-remote-path | [withastro/astro](https://github.com/withastro/astro) | `4d16de7f95` | `f2490aba42` | MIT | [withastro__astro.txt](licences/withastro__astro.txt) |

## `cases_cve2` (84 cases)

| Case | Project | Commit | Noise commit | Licence | Licence text |
|---|---|---|---|---|---|
| revert-cve-2026-30927-admidio-event-other-user | [Admidio/admidio](https://github.com/Admidio/admidio) | `e47f70cc3c` | `5df5ddffd3` | GPL-2.0 | [Admidio__admidio.txt](licences/Admidio__admidio.txt) |
| revert-cve-2024-56142-pghoard-xlog-symlink | [Aiven-Open/pghoard](https://github.com/Aiven-Open/pghoard) | `fe9947642c` | `4869d8491c` | Apache-2.0 | [Aiven-Open__pghoard.txt](licences/Aiven-Open__pghoard.txt) |
| revert-cve-2023-50944-airflow-dag-code | [apache/airflow](https://github.com/apache/airflow) | `8d76538d6e` | `b9ef5a0898` | Apache-2.0 | [apache__airflow.txt](licences/apache__airflow.txt) |
| revert-cve-2026-54164-apiplatform-iri-class | [api-platform/core](https://github.com/api-platform/core) | `6bcbeb2dbe` | `7c76fb8ea0` | MIT | [api-platform__core.txt](licences/api-platform__core.txt) |
| clean-cve-2026-13760-cdk-posix-escape | [aws/aws-cdk](https://github.com/aws/aws-cdk) | `baa9e1dff4` | `e360dd9b44` | Apache-2.0 | [aws__aws-cdk.txt](licences/aws__aws-cdk.txt) |
| revert-cve-2026-106491-backstage-proxy-path | [backstage/backstage](https://github.com/backstage/backstage) | `233287d0ce` | `017ace52d9` | Apache-2.0 | [backstage__backstage.txt](licences/backstage__backstage.txt) |
| revert-cve-2026-21447-bagisto-order-idor | [bagisto/bagisto](https://github.com/bagisto/bagisto) | `b2b1cf6257` | `6c9a64764c` | MIT | [bagisto__bagisto.txt](licences/bagisto__bagisto.txt) |
| clean-cve-2025-11362-pdfmake-redirect-limit | [bpampuch/pdfmake](https://github.com/bpampuch/pdfmake) | `741169634b` | `9974c93de0` | MIT | [bpampuch__pdfmake.txt](licences/bpampuch__pdfmake.txt) |
| revert-cve-2025-47775-bullfrog-dns-tcp | [bullfrogsec/bullfrog](https://github.com/bullfrogsec/bullfrog) | `ae7744ae4b` | `0cd63f1915` | MIT | [bullfrogsec__bullfrog.txt](licences/bullfrogsec__bullfrog.txt) |
| revert-cve-2025-55214-copier-render-destination | [copier-org/copier](https://github.com/copier-org/copier) | `fdbc0167cc` | `1ff15a9460` | MIT | [copier-org__copier.txt](licences/copier-org__copier.txt) |
| revert-cve-2026-40086-rembg-model-path | [danielgatis/rembg](https://github.com/danielgatis/rembg) | `7c76d3cdc5` | `02ca21f4ca` | MIT | [danielgatis__rembg.txt](licences/danielgatis__rembg.txt) |
| clean-cve-2026-68921-dicebear-svg-escape | [dicebear/dicebear](https://github.com/dicebear/dicebear) | `922946d738` | `00957783a9` | MIT (declared in README) | [dicebear__dicebear.txt](licences/dicebear__dicebear.txt) |
| revert-cve-2025-66030-forge-oid-truncation | [digitalbazaar/forge](https://github.com/digitalbazaar/forge) | `3e0c35ace1` | `740954d747` | BSD-3-Clause OR GPL-2.0 | [digitalbazaar__forge.txt](licences/digitalbazaar__forge.txt) |
| revert-cve-2026-1207-django-raster-band | [django/django](https://github.com/django/django) | `81aa529296` | `72ae25a9c2` | BSD-3-Clause | [django__django.txt](licences/django__django.txt) |
| revert-cve-2023-50262-dompdf-svg-recursion | [dompdf/dompdf](https://github.com/dompdf/dompdf) | `41cbac16f3` | `4beb15e9c2` | LGPL-2.1 | [dompdf__dompdf.txt](licences/dompdf__dompdf.txt) |
| revert-cve-2026-2880-fastify-middie-normalize | [fastify/middie](https://github.com/fastify/middie) | `140e0dd035` | `45c02d0711` | MIT | [fastify__middie.txt](licences/fastify__middie.txt) |
| revert-cve-2025-24362-codeql-debug-artifacts | [github/codeql-action](https://github.com/github/codeql-action) | `519de26711` | `071996fbe2` | MIT | [github__codeql-action.txt](licences/github__codeql-action.txt) |
| revert-cve-2026-55516-snipeit-maintenance-reparent | [grokability/snipe-it](https://github.com/grokability/snipe-it) | `905d498ecd` | `802067f398` | AGPL-3.0 | [grokability__snipe-it.txt](licences/grokability__snipe-it.txt) |
| revert-cve-2026-119202-hapi-content-disposition | [hapijs/content](https://github.com/hapijs/content) | `0993851dc7` | `4c5586553c` | BSD-3-Clause | [hapijs__content.txt](licences/hapijs__content.txt) |
| revert-cve-2026-48022-wreck-origin-redirect | [hapijs/wreck](https://github.com/hapijs/wreck) | `b93323b63a` | `d6f75dc31f` | BSD-3-Clause | [hapijs__wreck.txt](licences/hapijs__wreck.txt) |
| revert-cve-2026-39859-liquidjs-root-containment | [harttle/liquidjs](https://github.com/harttle/liquidjs) | `f41c1fc02f` | `e743da0020` | MIT | [harttle__liquidjs.txt](licences/harttle__liquidjs.txt) |
| revert-cve-2021-32074-vault-action-mask | [hashicorp/vault-action](https://github.com/hashicorp/vault-action) | `3526e1be65` | `e5febde8e7` | MIT | [hashicorp__vault-action.txt](licences/hashicorp__vault-action.txt) |
| clean-cve-2025-53002-llamafactory-weights-only | [hiyouga/LLaMA-Factory](https://github.com/hiyouga/LLaMA-Factory) | `bb7bf51554` | `fffa43be86` | Apache-2.0 | [hiyouga__LLaMA-Factory.txt](licences/hiyouga__LLaMA-Factory.txt) |
| revert-cve-2026-29045-hono-static-decode | [honojs/hono](https://github.com/honojs/hono) | `6a0607a929` | `bda46ac114` | MIT | [honojs__hono.txt](licences/honojs__hono.txt) |
| revert-cve-2026-71850-hono-jsx-memo-shared | [honojs/hono](https://github.com/honojs/hono) | `0c45036d6b` | `224d2f5cbf` | MIT | [honojs__hono.txt](licences/honojs__hono.txt) |
| revert-cve-2026-66007-datasets-metadata-file-name | [huggingface/datasets](https://github.com/huggingface/datasets) | `f989ef9b4c` | `3bfbc67ce7` | Apache-2.0 | [huggingface__datasets.txt](licences/huggingface__datasets.txt) |
| revert-cve-2026-140247-node-tar-symlink-target | [isaacs/node-tar](https://github.com/isaacs/node-tar) | `23b368128b` | `158f51dce6` | BlueOak-1.0.0 | [isaacs__node-tar.txt](licences/isaacs__node-tar.txt) |
| revert-cve-2024-43373-webcrack-bundle-path | [j4k0xb/webcrack](https://github.com/j4k0xb/webcrack) | `4bc5c6f353` | `73d8afb5ae` | MIT | [j4k0xb__webcrack.txt](licences/j4k0xb__webcrack.txt) |
| revert-cve-2026-102273-pyjwt-jwk-hmac | [jpadilla/pyjwt](https://github.com/jpadilla/pyjwt) | `801cd12852` | `ba4853a75f` | MIT | [jpadilla__pyjwt.txt](licences/jpadilla__pyjwt.txt) |
| revert-cve-2026-103001-pyjwt-merge-options | [jpadilla/pyjwt](https://github.com/jpadilla/pyjwt) | `0c87c8c8b1` | `40e3147eb5` | MIT | [jpadilla__pyjwt.txt](licences/jpadilla__pyjwt.txt) |
| revert-cve-2026-90711-proxy-addr-mapped-ipv6 | [jshttp/proxy-addr](https://github.com/jshttp/proxy-addr) | `780911d84d` | `4b9db81909` | MIT | [jshttp__proxy-addr.txt](licences/jshttp__proxy-addr.txt) |
| revert-cve-2026-4598-jsbn-modinverse | [kjur/jsrsasign](https://github.com/kjur/jsrsasign) | `ca5b027240` | `abe0f95a36` | MIT | [kjur__jsrsasign.txt](licences/kjur__jsrsasign.txt) |
| revert-cve-2026-31899-cairosvg-reference-count | [Kozea/CairoSVG](https://github.com/Kozea/CairoSVG) | `6dde8685ed` | `9503a46f8c` | LGPL-3.0 | [Kozea__CairoSVG.txt](licences/Kozea__CairoSVG.txt) |
| revert-cve-2026-32763-kysely-json-path-key | [kysely-org/kysely](https://github.com/kysely-org/kysely) | `0a602bff2f` | `630ef7c497` | MIT | [kysely-org__kysely.txt](licences/kysely-org__kysely.txt) |
| revert-cve-2026-142611-laravel-wildcard-empty-key | [laravel/framework](https://github.com/laravel/framework) | `ab7761b092` | `029e3a4ceb` | MIT | [laravel__framework.txt](licences/laravel__framework.txt) |
| revert-cve-2026-142642-laravel-component-attr-xss | [laravel/framework](https://github.com/laravel/framework) | `d214178be8` | `65b579c212` | MIT | [laravel__framework.txt](licences/laravel__framework.txt) |
| revert-cve-2026-86038-gossipsub-peer-key | [libp2p/js-libp2p](https://github.com/libp2p/js-libp2p) | `cec2b1f349` | `084ad7890b` | Apache-2.0 OR MIT | [libp2p__js-libp2p.txt](licences/libp2p__js-libp2p.txt) |
| clean-cve-2025-56421-limesurvey-sortmethod | [LimeSurvey/LimeSurvey](https://github.com/LimeSurvey/LimeSurvey) | `d6c3c780cd` | `ec8cff6122` | GPL-2.0-or-later | [LimeSurvey__LimeSurvey.txt](licences/LimeSurvey__LimeSurvey.txt) |
| revert-cve-2026-67435-url-redirect-credentials | [Linuxfabrik/lib](https://github.com/Linuxfabrik/lib) | `6573ff9347` | `dda087b015` | Unlicense | [Linuxfabrik__lib.txt](licences/Linuxfabrik__lib.txt) |
| revert-cve-2026-44657-mantis-mime-download | [mantisbt/mantisbt](https://github.com/mantisbt/mantisbt) | `26647b2e68` | `71df1f67e0` | GPL-2.0-or-later (declared in composer.json) | [mantisbt__mantisbt.txt](licences/mantisbt__mantisbt.txt) |
| clean-cve-2026-28794-orpc-hasown | [middleapi/orpc](https://github.com/middleapi/orpc) | `1dba06fc6f` | `b81d47f801` | MIT | [middleapi__orpc.txt](licences/middleapi__orpc.txt) |
| revert-cve-2023-2356-mlflow-source-traversal | [mlflow/mlflow](https://github.com/mlflow/mlflow) | `f73147496e` | `149d18bc11` | Apache-2.0 | [mlflow__mlflow.txt](licences/mlflow__mlflow.txt) |
| revert-cve-2025-62399-moodle-webservice-login | [moodle/moodle](https://github.com/moodle/moodle) | `e4d02567c9` | `67005f8b20` | GPL-3.0 | [moodle__moodle.txt](licences/moodle__moodle.txt) |
| revert-cve-2022-22143-convict-prototype | [mozilla/node-convict](https://github.com/mozilla/node-convict) | `3b86be087d` | `e86b84aae3` | Apache-2.0 | [mozilla__node-convict.txt](licences/mozilla__node-convict.txt) |
| revert-cve-2026-4208-typo3-mfa-mail-empty-code | [MrSilaz/mfa_email](https://github.com/MrSilaz/mfa_email) | `0bb7e85b23` | `4cf5cbe33d` | GPL-3.0 | [MrSilaz__mfa_email.txt](licences/MrSilaz__mfa_email.txt) |
| clean-cve-2026-22036-undici-encoding-chain | [nodejs/undici](https://github.com/nodejs/undici) | `b04e3cbb56` | `ce12d9e5dc` | MIT | [nodejs__undici.txt](licences/nodejs__undici.txt) |
| revert-cve-2023-24807-undici-header-normalize | [nodejs/undici](https://github.com/nodejs/undici) | `f2324e5499` | `c0ba75f784` | MIT | [nodejs__undici.txt](licences/nodejs__undici.txt) |
| revert-cve-2016-5431-jose-php-hmac | [nov/jose-php](https://github.com/nov/jose-php) | `1cce55e27a` | `66a487bd0f` | MIT | [nov__jose-php.txt](licences/nov__jose-php.txt) |
| revert-cve-2025-32788-preemptive-recording-header | [OctoPrint/OctoPrint](https://github.com/OctoPrint/OctoPrint) | `41ff431014` | `d3e320b3ef` | AGPL-3.0 | [OctoPrint__OctoPrint.txt](licences/OctoPrint__OctoPrint.txt) |
| revert-cve-2026-114603-otel-tracestate-length | [open-telemetry/opentelemetry-python](https://github.com/open-telemetry/opentelemetry-python) | `d5224bf4ff` | `edfad0cafe` | Apache-2.0 | [open-telemetry__opentelemetry-python.txt](licences/open-telemetry__opentelemetry-python.txt) |
| revert-cve-2026-49471-dashboard-host-header | [oraios/serena](https://github.com/oraios/serena) | `016ccbe1c0` | `9c19d5f7f8` | MIT | [oraios__serena.txt](licences/oraios__serena.txt) |
| revert-cve-2026-25940-jspdf-acroform-state | [parallax/jsPDF](https://github.com/parallax/jsPDF) | `71ad2dbfa6` | `a688c8f479` | MIT | [parallax__jsPDF.txt](licences/parallax__jsPDF.txt) |
| clean-cve-2026-44167-phpseclib-oid-limit | [phpseclib/phpseclib](https://github.com/phpseclib/phpseclib) | `d53d2021bc` | `303a29c193` | MIT | [phpseclib__phpseclib.txt](licences/phpseclib__phpseclib.txt) |
| revert-cve-2023-3820-pimcore-order-key | [pimcore/pimcore](https://github.com/pimcore/pimcore) | `e641968979` | `67a1d3e1e5` | GPL-3.0 (or commercial) | [pimcore__pimcore.txt](licences/pimcore__pimcore.txt) |
| revert-cve-2025-51586-prestashop-reset-token | [PrestaShop/PrestaShop](https://github.com/PrestaShop/PrestaShop) | `c97bdf10f7` | `e89977d398` | OSL-3.0 | [PrestaShop__PrestaShop.txt](licences/PrestaShop__PrestaShop.txt) |
| revert-cve-2026-31900-black-action-version-regex | [psf/black](https://github.com/psf/black) | `0a2560b981` | `ce030cc0f0` | MIT | [psf__black.txt](licences/psf__black.txt) |
| clean-cve-2026-28351-pypdf-runlength-limit | [py-pdf/pypdf](https://github.com/py-pdf/pypdf) | `f309c60037` | `37de32022e` | BSD-3-Clause | [py-pdf__pypdf.txt](licences/py-pdf__pypdf.txt) |
| revert-cve-2026-119203-pypdf-xref-eof | [py-pdf/pypdf](https://github.com/py-pdf/pypdf) | `06593f9937` | `c7d391c2d7` | BSD-3-Clause | [py-pdf__pypdf.txt](licences/py-pdf__pypdf.txt) |
| revert-cve-2026-59886-pyasn1-real-division | [pyasn1/pyasn1](https://github.com/pyasn1/pyasn1) | `e60c691cb9` | `d7cb42dcaa` | BSD-2-Clause | [pyasn1__pyasn1.txt](licences/pyasn1__pyasn1.txt) |
| revert-cve-2026-84380-httpx-transfer-encoding | [pydantic/httpx2](https://github.com/pydantic/httpx2) | `829b93a239` | `8a6f370635` | BSD-3-Clause | [pydantic__httpx2.txt](licences/pydantic__httpx2.txt) |
| revert-cve-2022-45199-pillow-tiff-samples | [python-pillow/Pillow](https://github.com/python-pillow/Pillow) | `2444cddab2` | `6c8234bef3` | HPND (PIL licence) | [python-pillow__Pillow.txt](licences/python-pillow__Pillow.txt) |
| revert-cve-2026-112892-pillow-msp-runcount | [python-pillow/Pillow](https://github.com/python-pillow/Pillow) | `5dcb630b97` | `51abdb1549` | HPND (PIL licence) | [python-pillow__Pillow.txt](licences/python-pillow__Pillow.txt) |
| revert-cve-2023-27581-github-slug-head-ref | [rlespinasse/github-slug-action](https://github.com/rlespinasse/github-slug-action) | `102b1a064a` | `a362e5fb42` | MIT | [rlespinasse__github-slug-action.txt](licences/rlespinasse__github-slug-action.txt) |
| clean-cve-2026-114605-dnspython-pointer-chain | [rthalley/dnspython](https://github.com/rthalley/dnspython) | `b485e460c2` | `15e23db82a` | ISC | [rthalley__dnspython.txt](licences/rthalley__dnspython.txt) |
| revert-cve-2026-32716-scitokens-scope-prefix | [scitokens/scitokens](https://github.com/scitokens/scitokens) | `7a237c0f64` | `df46cb392a` | Apache-2.0 | [scitokens__scitokens.txt](licences/scitokens__scitokens.txt) |
| revert-cve-2024-21511-mysql2-timezone-injection | [sidorares/node-mysql2](https://github.com/sidorares/node-mysql2) | `7d4b098c7e` | `0d54b0ca64` | MIT | [sidorares__node-mysql2.txt](licences/sidorares__node-mysql2.txt) |
| revert-cve-2026-91110-sanitiser-control-bytes | [silverstripe/silverstripe-framework](https://github.com/silverstripe/silverstripe-framework) | `dbf965166d` | `06e668db01` | BSD-3-Clause | [silverstripe__silverstripe-framework.txt](licences/silverstripe__silverstripe-framework.txt) |
| clean-cve-2025-49619-skyvern-jinja-sandbox | [Skyvern-AI/skyvern](https://github.com/Skyvern-AI/skyvern) | `db856cd843` | `1041553a8a` | AGPL-3.0 | [Skyvern-AI__skyvern.txt](licences/Skyvern-AI__skyvern.txt) |
| revert-cve-2026-40074-sveltekit-redirect-header | [sveltejs/kit](https://github.com/sveltejs/kit) | `10d7b44425` | `6a9cdaa846` | MIT | [sveltejs__kit.txt](licences/sveltejs__kit.txt) |
| clean-cve-2026-45755-symfony-mailtrap-signature | [symfony/symfony](https://github.com/symfony/symfony) | `4e0467e4e1` | `e188df582e` | MIT | [symfony__symfony.txt](licences/symfony__symfony.txt) |
| clean-cve-2026-49205-phpmyfaq-api-permissions | [thorsten/phpMyFAQ](https://github.com/thorsten/phpMyFAQ) | `d5c195b1ec` | `df54d00cef` | MPL-2.0 | [thorsten__phpMyFAQ.txt](licences/thorsten__phpMyFAQ.txt) |
| clean-cve-2026-104848-piscina-options-proto | [tinylibs/tinypool](https://github.com/tinylibs/tinypool) | `24df4e730e` | `3920648628` | MIT | [tinylibs__tinypool.txt](licences/tinylibs__tinypool.txt) |
| revert-cve-2026-105680-ghost-post-permissions | [TryGhost/Ghost](https://github.com/TryGhost/Ghost) | `cf2f718a67` | `fba8a8cdc7` | MIT | [TryGhost__Ghost.txt](licences/TryGhost__Ghost.txt) |
| revert-cve-2026-53944-ghost-ipv6-ssrf | [TryGhost/Ghost](https://github.com/TryGhost/Ghost) | `9b7f221297` | `bf13394c40` | MIT | [TryGhost__Ghost.txt](licences/TryGhost__Ghost.txt) |
| revert-cve-2026-42304-twisted-dns-name-loop | [twisted/twisted](https://github.com/twisted/twisted) | `e11cd82bdd` | `0da01e57df` | MIT | [twisted__twisted.txt](licences/twisted__twisted.txt) |
| revert-cve-2026-63472-vendure-unverified-external-email | [vendurehq/vendure](https://github.com/vendurehq/vendure) | `3bb04718ea` | `b74fdbab2d` | GPL-3.0 (or commercial) | [vendurehq__vendure.txt](licences/vendurehq__vendure.txt) |
| revert-cve-2026-54234-vllm-recovered-token | [vllm-project/vllm](https://github.com/vllm-project/vllm) | `8a5cf1ccd6` | `82a42234be` | Apache-2.0 | [vllm-project__vllm.txt](licences/vllm-project__vllm.txt) |
| revert-cve-2026-57173-vllm-audio-decode-duration | [vllm-project/vllm](https://github.com/vllm-project/vllm) | `3d20275bb4` | `17bc144556` | Apache-2.0 | [vllm-project__vllm.txt](licences/vllm-project__vllm.txt) |
| revert-cve-2026-73556-vllm-regex-timeout | [vllm-project/vllm](https://github.com/vllm-project/vllm) | `c9a788eedc` | `95aab66e95` | Apache-2.0 | [vllm-project__vllm.txt](licences/vllm-project__vllm.txt) |
| clean-cve-2026-42150-html-output-escape | [WeblateOrg/wlc](https://github.com/WeblateOrg/wlc) | `0f3e58f6d7` | `d7da18a6d2` | GPL-3.0 | [WeblateOrg__wlc.txt](licences/WeblateOrg__wlc.txt) |
| revert-cve-2025-66202-astro-middleware-decode | [withastro/astro](https://github.com/withastro/astro) | `6f80081351` | `03fb47c010` | MIT | [withastro__astro.txt](licences/withastro__astro.txt) |
| revert-cve-2025-15346-ssl-verify-fail-if-no-peer-cert | [wolfSSL/wolfssl-py](https://github.com/wolfSSL/wolfssl-py) | `b4517dece7` | `636fa9cc8d` | GPL-2.0 (or commercial; declared in setup.py) | [wolfSSL__wolfssl-py.txt](licences/wolfSSL__wolfssl-py.txt) |
| revert-cve-2025-46349-yeswiki-attach-xss | [YesWiki/yeswiki](https://github.com/YesWiki/yeswiki) | `0dac9e2fb2` | `3ae09451bc` | AGPL-3.0 | [YesWiki__yeswiki.txt](licences/YesWiki__yeswiki.txt) |
| revert-cve-2021-32633-zope-underscore-traversal | [zopefoundation/Zope](https://github.com/zopefoundation/Zope) | `1f8456bf1f` | `0ecd1cec2e` | ZPL-2.1 | [zopefoundation__Zope.txt](licences/zopefoundation__Zope.txt) |

## `cases_bugfix` (109 cases)

| Case | Project | Commit | Noise commit | Licence | Licence text |
|---|---|---|---|---|---|
| revert-ant-design-default-sort-order-ignored-grouping-columns | [ant-design/ant-design](https://github.com/ant-design/ant-design) | `3a96eaa7a2` | `3e81ebe402` | MIT | [ant-design__ant-design.txt](licences/ant-design__ant-design.txt) |
| revert-ant-design-falsy-button-text-replaced-by-default | [ant-design/ant-design](https://github.com/ant-design/ant-design) | `4f5385fac9` | `621b63dff5` | MIT | [ant-design__ant-design.txt](licences/ant-design__ant-design.txt) |
| clean-axios-axioserror-from-copies-status | [axios/axios](https://github.com/axios/axios) | `d51accbea1` | `e0a120620e` | MIT | [axios__axios.txt](licences/axios__axios.txt) |
| clean-axios-to-json-object-weakset | [axios/axios](https://github.com/axios/axios) | `f2b903fcea` | `302e2739c6` | MIT | [axios__axios.txt](licences/axios__axios.txt) |
| clean-cakephp-sqlite-origin-key-fallback | [cakephp/cakephp](https://github.com/cakephp/cakephp) | `bb3900e7ae` | `8304d0b800` | MIT | [cakephp__cakephp.txt](licences/cakephp__cakephp.txt) |
| revert-cakephp-set-error-dotted-field | [cakephp/cakephp](https://github.com/cakephp/cakephp) | `01e3f6a04f` | `2f216b6388` | MIT | [cakephp__cakephp.txt](licences/cakephp__cakephp.txt) |
| revert-cakephp-undefined-errorhandler-in-catch | [cakephp/cakephp](https://github.com/cakephp/cakephp) | `90f65b79d1` | `4825a00097` | MIT | [cakephp__cakephp.txt](licences/cakephp__cakephp.txt) |
| clean-celery-owned-by-comprehension | [celery/celery](https://github.com/celery/celery) | `300bb3b9da` | `3511be41db` | BSD-3-Clause | [celery__celery.txt](licences/celery__celery.txt) |
| revert-celery-local-timezone-negative-offset | [celery/celery](https://github.com/celery/celery) | `856df3cf61` | `3511be41db` | BSD-3-Clause | [celery__celery.txt](licences/celery__celery.txt) |
| revert-celery-saferepr-drops-closing-bracket | [celery/celery](https://github.com/celery/celery) | `933183fc38` | `6ef562b9c5` | BSD-3-Clause | [celery__celery.txt](licences/celery__celery.txt) |
| revert-celery-write-generator-stopiteration | [celery/celery](https://github.com/celery/celery) | `cf0dc0d1c7` | `3511be41db` | BSD-3-Clause | [celery__celery.txt](licences/celery__celery.txt) |
| revert-zod-json-pointer-ref-resolves-only-def | [colinhacks/zod](https://github.com/colinhacks/zod) | `00f532f1c5` | `8651451b82` | MIT | [colinhacks__zod.txt](licences/colinhacks__zod.txt) |
| revert-django-uuid-lookup-mutates-rhs | [django/django](https://github.com/django/django) | `6de4b35a79` | `c01135b42f` | BSD-3-Clause | [django__django.txt](licences/django__django.txt) |
| clean-dbal-sqlite-transaction-dedup | [doctrine/dbal](https://github.com/doctrine/dbal) | `08d894ed83` | `caec279670` | MIT | [doctrine__dbal.txt](licences/doctrine__dbal.txt) |
| revert-orm-paginator-discriminator-parameters | [doctrine/orm](https://github.com/doctrine/orm) | `f2d15c202d` | `de2c7b0f63` | MIT | [doctrine__orm.txt](licences/doctrine__orm.txt) |
| revert-orm-single-scalar-hidden-fields | [doctrine/orm](https://github.com/doctrine/orm) | `62a0d7359b` | `5aba762a33` | MIT | [doctrine__orm.txt](licences/doctrine__orm.txt) |
| revert-orm-wrong-association-in-validator-message | [doctrine/orm](https://github.com/doctrine/orm) | `79f73a23f3` | `223b2650c4` | MIT | [doctrine__orm.txt](licences/doctrine__orm.txt) |
| revert-django-rest-framework-get-choices-unhashable-representation | [encode/django-rest-framework](https://github.com/encode/django-rest-framework) | `3f21f79707` | `c3e3a3c830` | BSD-3-Clause | [encode__django-rest-framework.txt](licences/encode__django-rest-framework.txt) |
| revert-django-rest-framework-html-form-empty-datetime | [encode/django-rest-framework](https://github.com/encode/django-rest-framework) | `c0407dee6e` | `1f2daaf53c` | BSD-3-Clause | [encode__django-rest-framework.txt](licences/encode__django-rest-framework.txt) |
| revert-django-rest-framework-openapi-zero-bounds | [encode/django-rest-framework](https://github.com/encode/django-rest-framework) | `cf582fb58e` | `1f2daaf53c` | BSD-3-Clause | [encode__django-rest-framework.txt](licences/encode__django-rest-framework.txt) |
| revert-django-rest-framework-related-field-huge-float | [encode/django-rest-framework](https://github.com/encode/django-rest-framework) | `5b2871f8cc` | `e140de794d` | BSD-3-Clause | [encode__django-rest-framework.txt](licences/encode__django-rest-framework.txt) |
| clean-starlette-multipart-charset-lookup | [encode/starlette](https://github.com/encode/starlette) | `48e657ab0c` | `2284ff008c` | BSD-3-Clause | [encode__starlette.txt](licences/encode__starlette.txt) |
| revert-eslint-exponentiation-autofix-async-function-base | [eslint/eslint](https://github.com/eslint/eslint) | `93de066d41` | `92086c87e0` | MIT | [eslint__eslint.txt](licences/eslint__eslint.txt) |
| revert-express-send-etag-with-transfer-encoding | [expressjs/express](https://github.com/expressjs/express) | `9a34acf03c` | `9c756b0105` | MIT | [expressjs__express.txt](licences/expressjs__express.txt) |
| revert-fabric.js-enliven-unregistered-class | [fabricjs/fabric.js](https://github.com/fabricjs/fabric.js) | `c36303972c` | `3db87f602c` | MIT | [fabricjs__fabric.js.txt](licences/fabricjs__fabric.js.txt) |
| clean-fastify-validator-sync-throw | [fastify/fastify](https://github.com/fastify/fastify) | `d338dca5ab` | `d6d408a3d9` | MIT | [fastify__fastify.txt](licences/fastify__fastify.txt) |
| clean-guzzle-extract-redirect-helper-methods | [guzzle/guzzle](https://github.com/guzzle/guzzle) | `f52d666d68` | `837b462df2` | MIT | [guzzle__guzzle.txt](licences/guzzle__guzzle.txt) |
| clean-core-universal-active-child-nonstring-template | [home-assistant/core](https://github.com/home-assistant/core) | `541db29f8a` | `88f69b2533` | Apache-2.0 | [home-assistant__core.txt](licences/home-assistant__core.txt) |
| revert-core-nest-credential-expiry-timezone | [home-assistant/core](https://github.com/home-assistant/core) | `8b9ad9d404` | `fb71d4b8e8` | Apache-2.0 | [home-assistant__core.txt](licences/home-assistant__core.txt) |
| revert-hono-query-param-encoded-duplicates | [honojs/hono](https://github.com/honojs/hono) | `eb78ecaabe` | `d29982cc40` | MIT | [honojs__hono.txt](licences/honojs__hono.txt) |
| revert-transformers-get-image-size-pil-order-swapped | [huggingface/transformers](https://github.com/huggingface/transformers) | `2cd937d0d4` | `029045ca87` | Apache-2.0 | [huggingface__transformers.txt](licences/huggingface__transformers.txt) |
| revert-dayjs-timezone-invalid-date | [iamkun/dayjs](https://github.com/iamkun/dayjs) | `dad46e6fe5` | `b9815f9884` | MIT | [iamkun__dayjs.txt](licences/iamkun__dayjs.txt) |
| revert-dayjs-utc-offset-mutates-instance | [iamkun/dayjs](https://github.com/iamkun/dayjs) | `fefdcd4b6b` | `daa137962d` | MIT | [iamkun__dayjs.txt](licences/iamkun__dayjs.txt) |
| revert-vue-i18n-translate-empty-default-message | [intlify/vue-i18n](https://github.com/intlify/vue-i18n) | `4b231ceffe` | `1ba1a28ac7` | MIT | [intlify__vue-i18n.txt](licences/intlify__vue-i18n.txt) |
| revert-jest-require-resolve-paths-not-guarded | [jestjs/jest](https://github.com/jestjs/jest) | `fa26abfeed` | `4fe42024b0` | MIT | [jestjs__jest.txt](licences/jestjs__jest.txt) |
| revert-jest-shutdown-state-compared-not-assigned | [jestjs/jest](https://github.com/jestjs/jest) | `bd0b2483c4` | `e6d71a25b0` | MIT | [jestjs__jest.txt](licences/jestjs__jest.txt) |
| revert-langchain-translator-mutates-caller-block | [langchain-ai/langchain](https://github.com/langchain-ai/langchain) | `6f28e050d7` | `7ce3593b63` | MIT | [langchain-ai__langchain.txt](licences/langchain-ai__langchain.txt) |
| clean-framework-process-fake-shorthands | [laravel/framework](https://github.com/laravel/framework) | `f10b9a1572` | `31dbc2b9b0` | MIT | [laravel__framework.txt](licences/laravel__framework.txt) |
| revert-framework-str-mask-repeated-chars | [laravel/framework](https://github.com/laravel/framework) | `b32193bfd7` | `0585be38db` | MIT | [laravel__framework.txt](licences/laravel__framework.txt) |
| revert-marshmallow-pluck-empty-data-key | [marshmallow-code/marshmallow](https://github.com/marshmallow-code/marshmallow) | `5761beab39` | `fcb0f9abd6` | MIT | [marshmallow-code__marshmallow.txt](licences/marshmallow-code__marshmallow.txt) |
| clean-matplotlib-extract-colorbar-patch-ax-methods | [matplotlib/matplotlib](https://github.com/matplotlib/matplotlib) | `27d5d426c7` | `a8c0a21188` | Matplotlib licence (PSF-based) | [matplotlib__matplotlib.txt](licences/matplotlib__matplotlib.txt) |
| revert-matplotlib-boxplot-stats-all-masked-input | [matplotlib/matplotlib](https://github.com/matplotlib/matplotlib) | `88d1982975` | `df49f80cdf` | Matplotlib licence (PSF-based) | [matplotlib__matplotlib.txt](licences/matplotlib__matplotlib.txt) |
| revert-material-ui-blend-ignores-hsl-color-channels | [mui/material-ui](https://github.com/mui/material-ui) | `1a44502f9c` | `a1ea2520ac` | MIT | [mui__material-ui.txt](licences/mui__material-ui.txt) |
| revert-material-ui-slider-float-step | [mui/material-ui](https://github.com/mui/material-ui) | `91aa22da28` | `ddb473f678` | MIT | [mui__material-ui.txt](licences/mui__material-ui.txt) |
| revert-nest-render-mutates-returned-value | [nestjs/nest](https://github.com/nestjs/nest) | `7a038c32be` | `4d63dc2d02` | MIT | [nestjs__nest.txt](licences/nestjs__nest.txt) |
| revert-utils-array-list-prepend-empty | [nette/utils](https://github.com/nette/utils) | `3084eaa791` | `0185cea710` | BSD-3-Clause OR GPL-2.0 OR GPL-3.0 | [nette__utils.txt](licences/nette__utils.txt) |
| revert-networkx-dominating-set-cost-ignores-covered | [networkx/networkx](https://github.com/networkx/networkx) | `a9c8113b85` | `991fbe966a` | BSD-3-Clause | [networkx__networkx.txt](licences/networkx__networkx.txt) |
| revert-networkx-group-betweenness-order | [networkx/networkx](https://github.com/networkx/networkx) | `c1ebe046ec` | `2d91736282` | BSD-3-Clause | [networkx__networkx.txt](licences/networkx__networkx.txt) |
| revert-networkx-ismags-empty-candidates | [networkx/networkx](https://github.com/networkx/networkx) | `c94928ed94` | `8da1628bfa` | BSD-3-Clause | [networkx__networkx.txt](licences/networkx__networkx.txt) |
| revert-networkx-to-agraph-string-pos-indexed | [networkx/networkx](https://github.com/networkx/networkx) | `a52487a5f5` | `dba6e0fade` | BSD-3-Clause | [networkx__networkx.txt](licences/networkx__networkx.txt) |
| clean-server-manifest-empty-display-override | [nextcloud/server](https://github.com/nextcloud/server) | `1539900ccb` | `e3507b7d9d` | AGPL-3.0 | [nextcloud__server.txt](licences/nextcloud__server.txt) |
| revert-server-imip-reply-attendee-case | [nextcloud/server](https://github.com/nextcloud/server) | `6221fbb80e` | `8197448de5` | AGPL-3.0 | [nextcloud__server.txt](licences/nextcloud__server.txt) |
| revert-nuxt-async-data-abort-listener-leak | [nuxt/nuxt](https://github.com/nuxt/nuxt) | `c0ad3d2d49` | `8dd20664d7` | MIT | [nuxt__nuxt.txt](licences/nuxt__nuxt.txt) |
| revert-flask-test-client-context-order | [pallets/flask](https://github.com/pallets/flask) | `53b8f08218` | `adeea00707` | BSD-3-Clause | [pallets__flask.txt](licences/pallets__flask.txt) |
| revert-werkzeug-build-external-url-condition | [pallets/werkzeug](https://github.com/pallets/werkzeug) | `884437aef9` | `a852be7a4c` | BSD-3-Clause | [pallets__werkzeug.txt](licences/pallets__werkzeug.txt) |
| revert-werkzeug-negative-small-float-url-sign | [pallets/werkzeug](https://github.com/pallets/werkzeug) | `594452f6a4` | `6b4134a972` | BSD-3-Clause | [pallets__werkzeug.txt](licences/pallets__werkzeug.txt) |
| revert-werkzeug-not-modified-drops-all-headers | [pallets/werkzeug](https://github.com/pallets/werkzeug) | `15fc22b699` | `ff60e69901` | BSD-3-Clause | [pallets__werkzeug.txt](licences/pallets__werkzeug.txt) |
| revert-werkzeug-partial-boundary-ignores-data-start | [pallets/werkzeug](https://github.com/pallets/werkzeug) | `06f33b2418` | `37797aba26` | BSD-3-Clause | [pallets__werkzeug.txt](licences/pallets__werkzeug.txt) |
| revert-pest-popargument-drops-duplicate-arguments | [pestphp/pest](https://github.com/pestphp/pest) | `8467c64c22` | `774a340400` | MIT | [pestphp__pest.txt](licences/pestphp__pest.txt) |
| revert-php-cs-fixer-hidden-params-regex-matches-one | [PHP-CS-Fixer/PHP-CS-Fixer](https://github.com/PHP-CS-Fixer/PHP-CS-Fixer) | `a5f0dace7f` | `47960201d6` | MIT | [PHP-CS-Fixer__PHP-CS-Fixer.txt](licences/PHP-CS-Fixer__PHP-CS-Fixer.txt) |
| revert-php-cs-fixer-static-keyword-treated-as-closure | [PHP-CS-Fixer/PHP-CS-Fixer](https://github.com/PHP-CS-Fixer/PHP-CS-Fixer) | `adf4d08979` | `1782bc3ddb` | MIT | [PHP-CS-Fixer__PHP-CS-Fixer.txt](licences/PHP-CS-Fixer__PHP-CS-Fixer.txt) |
| revert-phpspreadsheet-branch-pruner-nested-if | [PHPOffice/PhpSpreadsheet](https://github.com/PHPOffice/PhpSpreadsheet) | `a7dbf35f62` | `37b7907994` | MIT | [PHPOffice__PhpSpreadsheet.txt](licences/PHPOffice__PhpSpreadsheet.txt) |
| revert-phpspreadsheet-wildcard-delimiter-and-empty-match | [PHPOffice/PhpSpreadsheet](https://github.com/PHPOffice/PhpSpreadsheet) | `e01a81ec5e` | `f0791aec7a` | MIT | [PHPOffice__PhpSpreadsheet.txt](licences/PHPOffice__PhpSpreadsheet.txt) |
| revert-zustand-persist-set-state-arguments | [pmndrs/zustand](https://github.com/pmndrs/zustand) | `da2706c3ed` | `6e026d7530` | MIT | [pmndrs__zustand.txt](licences/pmndrs__zustand.txt) |
| revert-pnpm-repo-root-misses-ancestor-project | [pnpm/pnpm](https://github.com/pnpm/pnpm) | `a1ee91f0da` | `114b1938b1` | MIT | [pnpm__pnpm.txt](licences/pnpm__pnpm.txt) |
| revert-prettier-markdown-linebreak-previous-undefined-access | [prettier/prettier](https://github.com/prettier/prettier) | `ccdf5e4558` | `eea6146027` | MIT | [prettier__prettier.txt](licences/prettier__prettier.txt) |
| revert-black-parse-error-line-numbers | [psf/black](https://github.com/psf/black) | `b1c244db98` | `e0d5d1fa43` | MIT | [psf__black.txt](licences/psf__black.txt) |
| clean-requests-prepare-body-getattr-wrappers | [psf/requests](https://github.com/psf/requests) | `6404f345e5` | `00600b38f4` | Apache-2.0 | [psf__requests.txt](licences/psf__requests.txt) |
| revert-puppeteer-cookie-domain-misses-bare-host | [puppeteer/puppeteer](https://github.com/puppeteer/puppeteer) | `884a8c3a62` | `9f15c77723` | Apache-2.0 | [puppeteer__puppeteer.txt](licences/puppeteer__puppeteer.txt) |
| clean-pydantic-callable-params-display-fix | [pydantic/pydantic](https://github.com/pydantic/pydantic) | `fa156283c7` | `1e40cc1354` | MIT | [pydantic__pydantic.txt](licences/pydantic__pydantic.txt) |
| clean-pip-strip-extras-returns-set | [pypa/pip](https://github.com/pypa/pip) | `2297a4bef2` | `f451950e67` | MIT | [pypa__pip.txt](licences/pypa__pip.txt) |
| revert-pip-show-missing-metadata-version | [pypa/pip](https://github.com/pypa/pip) | `4ab145f7b7` | `9c86b265d6` | MIT | [pypa__pip.txt](licences/pypa__pip.txt) |
| clean-pytest-approx-inline-set-default | [pytest-dev/pytest](https://github.com/pytest-dev/pytest) | `5085bb1972` | `cf76861fa5` | MIT | [pytest-dev__pytest.txt](licences/pytest-dev__pytest.txt) |
| clean-pytest-inline-approx-check-type | [pytest-dev/pytest](https://github.com/pytest-dev/pytest) | `f3a92199fe` | `9fa5673545` | MIT | [pytest-dev__pytest.txt](licences/pytest-dev__pytest.txt) |
| clean-pytest-truncation-params-take-config | [pytest-dev/pytest](https://github.com/pytest-dev/pytest) | `630a96e77d` | `b4e846616c` | MIT | [pytest-dev__pytest.txt](licences/pytest-dev__pytest.txt) |
| revert-attrs-disabled-validators-nesting-reset | [python-attrs/attrs](https://github.com/python-attrs/attrs) | `af9c510912` | `862696afb5` | MIT | [python-attrs__attrs.txt](licences/python-attrs__attrs.txt) |
| revert-poetry-upload-not-retried-after-register | [python-poetry/poetry](https://github.com/python-poetry/poetry) | `5cff2a1c73` | `9eac0a9e74` | MIT | [python-poetry__poetry.txt](licences/python-poetry__poetry.txt) |
| revert-cli-android-launch-activity | [react-native-community/cli](https://github.com/react-native-community/cli) | `af5858a50f` | `21a82d4635` | MIT | [react-native-community__cli.txt](licences/react-native-community__cli.txt) |
| revert-redux-toolkit-set-all-duplicate-ids | [reduxjs/redux-toolkit](https://github.com/reduxjs/redux-toolkit) | `9843cf978a` | `40b7ca14ac` | MIT | [reduxjs__redux-toolkit.txt](licences/reduxjs__redux-toolkit.txt) |
| revert-llamaindexts-workflow-output-event-check | [run-llama/LlamaIndexTS](https://github.com/run-llama/LlamaIndexTS) | `17f9022d22` | `f865c984d3` | MIT | [run-llama__LlamaIndexTS.txt](licences/run-llama__LlamaIndexTS.txt) |
| revert-scikit-learn-partial-fit-returns-none | [scikit-learn/scikit-learn](https://github.com/scikit-learn/scikit-learn) | `278109c946` | `3a7acbc00b` | BSD-3-Clause | [scikit-learn__scikit-learn.txt](licences/scikit-learn__scikit-learn.txt) |
| revert-scikit-learn-tsne-pca-init-constant-data-division | [scikit-learn/scikit-learn](https://github.com/scikit-learn/scikit-learn) | `94305cc6a5` | `1a6cfd9b5c` | BSD-3-Clause | [scikit-learn__scikit-learn.txt](licences/scikit-learn__scikit-learn.txt) |
| clean-scrapy-simplify-next-slot-selection | [scrapy/scrapy](https://github.com/scrapy/scrapy) | `886b87a722` | `fbfc89ae7b` | BSD-3-Clause | [scrapy__scrapy.txt](licences/scrapy__scrapy.txt) |
| revert-scrapy-localcache-evicts-on-key-update | [scrapy/scrapy](https://github.com/scrapy/scrapy) | `a4109754c5` | `6057f02dde` | BSD-3-Clause | [scrapy__scrapy.txt](licences/scrapy__scrapy.txt) |
| revert-monolog-line-formatter-escaped-backslash | [Seldaek/monolog](https://github.com/Seldaek/monolog) | `320909a1d1` | `b3ac20ef32` | MIT | [Seldaek__monolog.txt](licences/Seldaek__monolog.txt) |
| revert-monolog-stream-handler-partial-write | [Seldaek/monolog](https://github.com/Seldaek/monolog) | `f502a45305` | `ede3437579` | MIT | [Seldaek__monolog.txt](licences/Seldaek__monolog.txt) |
| clean-laravel-medialibrary-extract-delete-all-media | [spatie/laravel-medialibrary](https://github.com/spatie/laravel-medialibrary) | `ce0c4d31b6` | `2d5292b0dc` | MIT | [spatie__laravel-medialibrary.txt](licences/spatie__laravel-medialibrary.txt) |
| revert-laravel-medialibrary-set-new-order-string-keys | [spatie/laravel-medialibrary](https://github.com/spatie/laravel-medialibrary) | `ab6d9099fb` | `10bbf232d2` | MIT | [spatie__laravel-medialibrary.txt](licences/spatie__laravel-medialibrary.txt) |
| clean-laravel-permission-initialize-cache-tenant-switch | [spatie/laravel-permission](https://github.com/spatie/laravel-permission) | `e80d7b0527` | `4c32cdcfd4` | MIT | [spatie__laravel-permission.txt](licences/spatie__laravel-permission.txt) |
| revert-xstate-initial-state-eventless-transitions | [statelyai/xstate](https://github.com/statelyai/xstate) | `333f803f96` | `a4c8ead996` | MIT | [statelyai__xstate.txt](licences/statelyai__xstate.txt) |
| revert-svelte-async-derived-null-boundary-crash | [sveltejs/svelte](https://github.com/sveltejs/svelte) | `fe9ab936b6` | `04d408b29d` | MIT | [sveltejs__svelte.txt](licences/sveltejs__svelte.txt) |
| revert-symfony-debug-translation-exit-code-flags | [symfony/symfony](https://github.com/symfony/symfony) | `5439bf299b` | `08ddac5625` | MIT | [symfony__symfony.txt](licences/symfony__symfony.txt) |
| revert-symfony-normalizer-nullable-map-values | [symfony/symfony](https://github.com/symfony/symfony) | `d0284f9cc6` | `873a86e26e` | MIT | [symfony__symfony.txt](licences/symfony__symfony.txt) |
| revert-tailwindcss-unescape-crashes-invalid-codepoint | [tailwindlabs/tailwindcss](https://github.com/tailwindlabs/tailwindcss) | `bd30a716e6` | `bb2f170514` | MIT | [tailwindlabs__tailwindcss.txt](licences/tailwindlabs__tailwindcss.txt) |
| clean-table-range-filter-auto-remove | [TanStack/table](https://github.com/TanStack/table) | `56ab4734e8` | `1779111e50` | MIT | [TanStack__table.txt](licences/TanStack__table.txt) |
| revert-table-median-non-numeric-values | [TanStack/table](https://github.com/TanStack/table) | `18aaf922b2` | `1779111e50` | MIT | [TanStack__table.txt](licences/TanStack__table.txt) |
| revert-table-sub-row-selected-unselectable | [TanStack/table](https://github.com/TanStack/table) | `cd3bdfd552` | `dde82482d2` | MIT | [TanStack__table.txt](licences/TanStack__table.txt) |
| revert-user-event-clipboard-teardown-no-window | [testing-library/user-event](https://github.com/testing-library/user-event) | `4f882e63ec` | `31806292fa` | MIT | [testing-library__user-event.txt](licences/testing-library__user-event.txt) |
| revert-rich-traceback-offset-none | [Textualize/rich](https://github.com/Textualize/rich) | `a34914be5d` | `d013fd67d7` | MIT | [Textualize__rich.txt](licences/Textualize__rich.txt) |
| revert-csv-buffer-nth-after-deletion | [thephpleague/csv](https://github.com/thephpleague/csv) | `542564bfe9` | `137dcde739` | MIT | [thephpleague__csv.txt](licences/thephpleague__csv.txt) |
| revert-flysystem-ftp-connection-state-after-root-failure | [thephpleague/flysystem](https://github.com/thephpleague/flysystem) | `b94d2e6bf0` | `8ae30f4230` | MIT | [thephpleague__flysystem.txt](licences/thephpleague__flysystem.txt) |
| revert-fastapi-empty-file-list-value-read | [tiangolo/fastapi](https://github.com/tiangolo/fastapi) | `fab6eeacae` | `6eae2f3456` | MIT | [tiangolo__fastapi.txt](licences/tiangolo__fastapi.txt) |
| revert-ghost-get-helper-safe-string-filter | [TryGhost/Ghost](https://github.com/TryGhost/Ghost) | `a97a20b52b` | `e9956bf64b` | MIT | [TryGhost__Ghost.txt](licences/TryGhost__Ghost.txt) |
| revert-twig-template-wrapper-globals | [twigphp/Twig](https://github.com/twigphp/Twig) | `0e1852632f` | `1de0bfceb4` | BSD-3-Clause | [twigphp__Twig.txt](licences/twigphp__Twig.txt) |
| revert-hocuspocus-document-name-url-decode | [ueberdosis/hocuspocus](https://github.com/ueberdosis/hocuspocus) | `1de07ffd47` | `3b236361e8` | MIT | [ueberdosis__hocuspocus.txt](licences/ueberdosis__hocuspocus.txt) |
| clean-core-custom-element-interface-instead-of-import | [vuejs/core](https://github.com/vuejs/core) | `e1ccd9fde8` | `0596a5f591` | MIT | [vuejs__core.txt](licences/vuejs__core.txt) |
| clean-astro-remove-unused-page-input | [withastro/astro](https://github.com/withastro/astro) | `ec2799295f` | `88767f2e1c` | MIT | [withastro__astro.txt](licences/withastro__astro.txt) |
| revert-xyflow-auto-pan-keeps-running | [xyflow/xyflow](https://github.com/xyflow/xyflow) | `44c836da32` | `7cb9a8686d` | MIT | [xyflow__xyflow.txt](licences/xyflow__xyflow.txt) |
| clean-yii2-mssql-reset-sequence | [yiisoft/yii2](https://github.com/yiisoft/yii2) | `7037fd46ab` | `9a3797b11f` | BSD-3-Clause | [yiisoft__yii2.txt](licences/yiisoft__yii2.txt) |

## `cases_realhist` (23 cases)

| Case | Project | Commit | Noise commit | Licence | Licence text |
|---|---|---|---|---|---|
| rh-axmem-084b466 | [Axiumine/aximem](https://github.com/Axiumine/aximem) | `084b4661a3` | `-` | MIT | [Axiumine__aximem.txt](licences/Axiumine__aximem.txt) |
| rh-axmem-0b671f4 | [Axiumine/aximem](https://github.com/Axiumine/aximem) | `0b671f4ec6` | `-` | MIT | [Axiumine__aximem.txt](licences/Axiumine__aximem.txt) |
| rh-axmem-5cb87e1 | [Axiumine/aximem](https://github.com/Axiumine/aximem) | `5cb87e14ba` | `-` | MIT | [Axiumine__aximem.txt](licences/Axiumine__aximem.txt) |
| rh-axmem-bcf23e3 | [Axiumine/aximem](https://github.com/Axiumine/aximem) | `bcf23e3e0c` | `-` | MIT | [Axiumine__aximem.txt](licences/Axiumine__aximem.txt) |
| rh-fullstackmarke-0390796 | [Axiumine/fullstack-marketplace-blueprint](https://github.com/Axiumine/fullstack-marketplace-blueprint) | `03907968b1` | `-` | GPL-3.0 | [Axiumine__fullstack-marketplace-blueprint.txt](licences/Axiumine__fullstack-marketplace-blueprint.txt) (current branch) |
| rh-fullstackmarke-08595d3 | [Axiumine/fullstack-marketplace-blueprint](https://github.com/Axiumine/fullstack-marketplace-blueprint) | `08595d3cff` | `-` | GPL-3.0 | [Axiumine__fullstack-marketplace-blueprint.txt](licences/Axiumine__fullstack-marketplace-blueprint.txt) (current branch) |
| rh-fullstackmarke-2f63b89 | [Axiumine/fullstack-marketplace-blueprint](https://github.com/Axiumine/fullstack-marketplace-blueprint) | `2f63b89a06` | `-` | GPL-3.0 | [Axiumine__fullstack-marketplace-blueprint.txt](licences/Axiumine__fullstack-marketplace-blueprint.txt) (current branch) |
| rh-fullstackmarke-8c5a0c8 | [Axiumine/fullstack-marketplace-blueprint](https://github.com/Axiumine/fullstack-marketplace-blueprint) | `8c5a0c8fd6` | `-` | GPL-3.0 | [Axiumine__fullstack-marketplace-blueprint.txt](licences/Axiumine__fullstack-marketplace-blueprint.txt) (current branch) |
| rh-jevclaudecode-0ca77c3 | [Axiumine/jev-claude-code](https://github.com/Axiumine/jev-claude-code) | `0ca77c310f` | `-` | GPL-3.0 | [Axiumine__jev-claude-code.txt](licences/Axiumine__jev-claude-code.txt) |
| rh-koautils-79bd2c6 | [Axiumine/koa-utils](https://github.com/Axiumine/koa-utils) | `79bd2c61b9` | `-` | GPL-3.0 | [Axiumine__koa-utils.txt](licences/Axiumine__koa-utils.txt) |
| rh-marketplaceadm-ea36835 | [Axiumine/marketplace-admin](https://github.com/Axiumine/marketplace-admin) | `ea36835fc1` | `-` | GPL-3.0 | [Axiumine__marketplace-admin.txt](licences/Axiumine__marketplace-admin.txt) |
| rh-marketplaceadm-f396acb | [Axiumine/marketplace-admin](https://github.com/Axiumine/marketplace-admin) | `f396acb457` | `-` | GPL-3.0 | [Axiumine__marketplace-admin.txt](licences/Axiumine__marketplace-admin.txt) |
| rh-marketplacedbs-7b7de4e | [Axiumine/marketplace-db-setup](https://github.com/Axiumine/marketplace-db-setup) | `7b7de4e527` | `-` | GPL-3.0 | [Axiumine__marketplace-db-setup.txt](licences/Axiumine__marketplace-db-setup.txt) |
| rh-marketplacedbs-9270830 | [Axiumine/marketplace-db-setup](https://github.com/Axiumine/marketplace-db-setup) | `9270830237` | `-` | GPL-3.0 | [Axiumine__marketplace-db-setup.txt](licences/Axiumine__marketplace-db-setup.txt) |
| rh-marketplacedbs-f693d64 | [Axiumine/marketplace-db-setup](https://github.com/Axiumine/marketplace-db-setup) | `f693d64305` | `-` | GPL-3.0 | [Axiumine__marketplace-db-setup.txt](licences/Axiumine__marketplace-db-setup.txt) |
| rh-marketplacedev-aa36491 | [Axiumine/marketplace-dev-admin-authenticated-authorization](https://github.com/Axiumine/marketplace-dev-admin-authenticated-authorization) | `aa364910a8` | `-` | GPL-3.0 | [Axiumine__marketplace-dev-admin-authenticated-authorization.txt](licences/Axiumine__marketplace-dev-admin-authenticated-authorization.txt) |
| rh-marketplacedev-ed77032 | [Axiumine/marketplace-dev-public-authorization](https://github.com/Axiumine/marketplace-dev-public-authorization) | `ed77032e0b` | `-` | GPL-3.0 | [Axiumine__marketplace-dev-public-authorization.txt](licences/Axiumine__marketplace-dev-public-authorization.txt) |
| rh-marketplacesho-e214bdc | [Axiumine/marketplace-shopowner](https://github.com/Axiumine/marketplace-shopowner) | `e214bdccd8` | `-` | GPL-3.0 | [Axiumine__marketplace-shopowner.txt](licences/Axiumine__marketplace-shopowner.txt) |
| rh-qpanel-2e26cf4 | [Axiumine/qpanel](https://github.com/Axiumine/qpanel) | `2e26cf4e6f` | `-` | AGPL-3.0 | [Axiumine__qpanel.txt](licences/Axiumine__qpanel.txt) (current branch) |
| rh-qpaneladmin-0213291 | [Axiumine/qpanel-admin](https://github.com/Axiumine/qpanel-admin) | `02132913a6` | `-` | AGPL-3.0 | [Axiumine__qpanel-admin.txt](licences/Axiumine__qpanel-admin.txt) (current branch) |
| rh-qpaneladmin-bb0b665 | [Axiumine/qpanel-admin](https://github.com/Axiumine/qpanel-admin) | `bb0b6658c1` | `-` | AGPL-3.0 | [Axiumine__qpanel-admin.txt](licences/Axiumine__qpanel-admin.txt) (current branch) |
| rh-sankeystudio-3921464 | [Axiumine/Sankey-Studio](https://github.com/Axiumine/Sankey-Studio) | `3921464b88` | `-` | GPL-3.0 | [Axiumine__Sankey-Studio.txt](licences/Axiumine__Sankey-Studio.txt) (current branch) |
| rh-switchboardevo-b623167 | [Axiumine/switchboard-evolution](https://github.com/Axiumine/switchboard-evolution) | `b62316795e` | `-` | MIT | [Axiumine__switchboard-evolution.txt](licences/Axiumine__switchboard-evolution.txt) |
