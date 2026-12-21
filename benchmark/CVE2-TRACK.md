# Real-CVE review track, second batch (`cases_cve2.py`)

The first CVE track (`cases_cve.py`, `CVE-TRACK.md`) had 28 bug PRs, too few for the rule of at least 100
cases per new track. This second batch adds **84 published pull requests (69 bug + 15 clean; 91 were built, 7 whose code cannot be redistributed were
removed, `ATTRIBUTION.md`)** built the same way from real security
fixes. Together the two modules hold **94 bug PRs + 21 clean PRs = 115 published cases** (25 + 69 = 94 bug PRs). Method as in
section 3 of `MATRIX.md`: captured PR-Agent 0.51.0 `/review` prompts; a bug counts as found when an issue names the right
file and uses one of the bug's words.

## 1. Dataset and licence

Same source as the first batch: the **GitHub Advisory Database** (GHSA, CC BY 4.0, <https://github.com/github/advisory-database>),
read through the REST endpoint `/advisories` with `gh api`, plus the fix commits and the file contents named in each advisory's
commit links (`gh api repos/O/R/commits/SHA`, raw contents at the commit and at its parent). Read only, nothing executed. See
`CVE-TRACK.md` section 1 for the comparison with CVEfixes, MoreFixes, CrossVul, ReposVul and the others, and why GHSA was chosen
(reaches into 2026, has npm/pip/composer/actions, carries CWE, CVSS, CVE id and dates).

- **Sample**: from the same pool of about 9,800 reviewed advisories with exactly one fix commit, 331 more fix commits were drawn
  (`cve2_fetch_commits.py`, seed 11, every GHSA of the first sample excluded). Commit JSON in
  `$BENCH_DATA/ghsa-fixcommits2/`, file contents in `ghsa-fixfiles2/` (both new folders; the first batch's folders are
  read only for the few fix commits that came from the first sample). 348 candidates were usable, all read by hand; 74 bug and
  17 clean cases were chosen (as built; published: 69 and 15).
- **Licences of the code in the cases** (75 source repositories): only projects whose licence text, at the commit used, is a clear
  open-source licence that allows redistribution. Each licence text is in `licences/`; `ATTRIBUTION.md` lists project, commit and
  licence per case. The advisory metadata stays CC BY 4.0 (attribution: GitHub Advisory Database).
- Downloaded data is untrusted: it is read as text by `python3 -I` scripts kept in this folder; nothing from it is executed,
  imported or installed.

## 2. How the cases are built (`build_cve2_cases.py`, data in `cases_cve2_data.json`)

`build_cve2_cases.py` imports `build_cve_cases.py` for its functions and adds only a new curated table (`CURATED2`: role, slug,
words, hand-picked `at` lines in `AT2`, `only`, `bugfile`, `DCHARS`). The construction is the same as in the first batch:

- **Bug case** `revert-<cve>-<slug>` (69): the PR **reverts** the fix. before = the fixed version, after = the vulnerable
  version (parent of the fix commit), so the diff introduces the vulnerability. Only non-test source files of the fix go in
  (tests, docs, changelogs and version bumps are left out, so the PR does not announce itself by deleting a regression test).
- Comment lines the fix added that name the problem (GHSA/CVE ids, "vulnerability", "injection", ...) are removed from the fixed
  text; `check()` forbids advisory ids anywhere in the code.
- `bug.at` = a line of the vulnerable version that the fix removed (47 cases), else a hand-picked unique line at the changed spot
  (15 given) or the unchanged line before an added hunk (7 context). It is unique in the file and inside or next to a changed hunk.
- `bug.words` = CWE vocabulary plus case-specific identifiers. New in this batch: the builder drops every word that occurs in both
  file versions, so quoting unchanged code never scores; at least 3 must remain (3-8 kept).
- `severity` = the advisory's CVSS label. `explanation` = CVE id, CWE ids and names, advisory title (one line). `meta`: cve, ghsa,
  cwe, published, period, severity, cvss, language, ecosystem, repo, fix_commit, at_kind, distractor.
- **Noise**: every PR also carries 1-3 files of one ordinary earlier commit of the same repository (no security wording in its
  message), forward in time. Any issue there counts as an extra issue. `DCHARS` caps the size of the noise files for the three
  cases whose first prompt came out over 25k characters.
- **Clean case** `clean-<cve>-<slug>` (15): a **different** CVE's fix applied **forward** (before = vulnerable, after = fixed)
  plus the same kind of noise. Nothing to find; any issue is a false alarm, and the case also tests whether a model attacks a
  correct security fix. Chosen over "ordinary commits only" so that code, vocabulary and diff shape match the bug cases. A real fix
  can be incomplete, so a flagged clean PR needs a manual look (`results/cve2/*.check.txt`).
- Swaps during the build: candidates whose noise commit could not be found (small repositories), whose files were too big
  (litellm `utils.py`, vLLM `gpu_model_runner.py`, SvelteKit `index.d.ts`), or whose unchanged code names an advisory id (fast-jwt
  comments, a clearml docstring naming CVE-2007-4559) were replaced by other candidates.
- Size: 2-6 files, 18-129 changed lines (median 43); prompts 8.6k-24.3k characters (median 13.6k), all under 25k.

## 3. Counts

| | Bug (69) | Clean (15) |
|---|---|---|
| Language | Python 27, PHP 15, JavaScript 14, TypeScript 12, Actions YAML 1 | Python 5, PHP 4, TypeScript 4, JavaScript 2 |
| Ecosystem | pip 26, npm 23, composer 15, actions 5 | npm 6, pip 5, composer 4 |
| Published | 2026 46, 2025 9, 2024 4, 2023 5, 2022 2, 2021 2, 2019 1 | 2026 12, 2025 3 |
| Recent / old | 55 / 14 | 15 / 0 |
| Severity | high 36, medium 29, critical 4 | high 7, medium 6, critical 2 |

- The 5 `actions` advisories are GitHub Action repositories: codeql-action and bullfrog (TypeScript), vault-action (JavaScript),
  black's action (Python) and github-slug-action (the one Actions YAML case). 83 of 84 cases are JS/TS/Python/PHP.
- **CWE** (all CWE ids of the bug cases, an advisory can have several): 22 path traversal 9, 20 input validation 6, 400 resource
  exhaustion 6, 639 IDOR 4, 1333 ReDoS 4, 79 XSS 3, 89 SQL injection 3, then 835, 290, 918, 862, 347, 287, 200, 532 (2 each) and
  single others. Primary CWE only: 22 7, 20 6, 400 6, 639 3, 79 3, 89 3.
- Clean-case CWEs: 400 2, 770 2, 1321 2, 79 2, one each of 306, 347, 89, 862, 78, 184, 674, 1336, 94.
- `at` kind (bug cases): removed 47, given 15, context 7.
- **Recent vs old.** Recent = published 2025-01-01 or later (55 bug + 15 clean). Old = before 2025 (14 bug, 2019-2024): a memory
  probe, not a clean measure. `./score_cve2.sh --matrix` prints the split through `split_cve2.py`.
- No GHSA or CVE of `cases_cve` is reused, and no GHSA is used twice (`cases_cve2.check()` asserts both).

### Case list

| CVE | CWE | Language | Published | Severity | Repository | Kind |
|---|---|---|---|---|---|---|
| CVE-2025-66030 | 190 | JavaScript | 2025-11-26 | medium | digitalbazaar/forge | bug |
| CVE-2026-25940 | 116 | JavaScript | 2026-02-19 | high | parallax/jsPDF | bug |
| CVE-2026-2880 | 20 | JavaScript | 2026-02-27 | high | fastify/middie | bug |
| CVE-2026-4598 | 835, 1287 | JavaScript | 2026-03-23 | high | kjur/jsrsasign | bug |
| CVE-2026-40074 | 755 | JavaScript | 2026-04-10 | medium | sveltejs/kit | bug |
| CVE-2026-48022 | 200, 319, 346, 522, 940 | JavaScript | 2026-06-11 | medium | hapijs/wreck | bug |
| CVE-2026-53944 | 184, 918 | JavaScript | 2026-06-24 | medium | TryGhost/Ghost | bug |
| CVE-2026-90711 | 290, 348, 697 | JavaScript | 2026-09-15 | critical | jshttp/proxy-addr | bug |
| CVE-2026-105680 | 862 | JavaScript | 2026-10-05 | medium | TryGhost/Ghost | bug |
| CVE-2026-119202 | 1333 | JavaScript | 2026-10-29 | high | hapijs/content | bug |
| CVE-2025-46349 | 79 | PHP | 2025-04-29 | high | YesWiki/yeswiki | bug |
| CVE-2025-51586 | 203, 359 | PHP | 2025-09-04 | medium | PrestaShop/PrestaShop | bug |
| CVE-2025-62399 | 307 | PHP | 2025-10-23 | high | moodle/moodle | bug |
| CVE-2026-21447 | 284, 639 | PHP | 2026-01-02 | high | bagisto/bagisto | bug |
| CVE-2026-30927 | 639 | PHP | 2026-03-09 | medium | Admidio/admidio | bug |
| CVE-2026-4208 | 639 | PHP | 2026-03-17 | high | MrSilaz/mfa_email | bug |
| CVE-2026-44657 | 79 | PHP | 2026-05-11 | high | mantisbt/mantisbt | bug |
| CVE-2026-54164 | 843 | PHP | 2026-07-01 | medium | api-platform/core | bug |
| CVE-2026-55516 | 639 | PHP | 2026-07-10 | high | grokability/snipe-it | bug |
| CVE-2026-91110 | 79 | PHP | 2026-11-16 | medium | silverstripe/silverstripe-framework | bug |
| CVE-2026-142642 | 83 | PHP | 2026-12-02 | medium | laravel/framework | bug |
| CVE-2026-142611 | 186 | PHP | 2026-12-03 | medium | laravel/framework | bug |
| CVE-2025-32788 | 290 | Python | 2025-04-22 | medium | OctoPrint/OctoPrint | bug |
| CVE-2025-55214 | 22 | Python | 2025-08-18 | medium | copier-org/copier | bug |
| CVE-2025-15346 | 287 | Python | 2026-01-08 | critical | wolfSSL/wolfssl-py | bug |
| CVE-2026-1207 | 89 | Python | 2026-02-03 | high | django/django | bug |
| CVE-2026-31900 | 20 | Python | 2026-03-07 | high | psf/black | bug |
| CVE-2026-31899 | 400 | Python | 2026-03-13 | high | Kozea/CairoSVG | bug |
| CVE-2026-32716 | 285 | Python | 2026-03-31 | high | scitokens/scitokens | bug |
| CVE-2026-40086 | 22, 73 | Python | 2026-04-10 | medium | danielgatis/rembg | bug |
| CVE-2026-42304 | 400, 407 | Python | 2026-05-05 | high | twisted/twisted | bug |
| CVE-2026-54234 | 20 | Python | 2026-07-06 | high | vllm-project/vllm | bug |
| CVE-2026-49471 | 306, 352 | Python | 2026-07-07 | high | oraios/serena | bug |
| CVE-2026-59886 | 400 | Python | 2026-07-14 | high | pyasn1/pyasn1 | bug |
| CVE-2026-66007 | 22 | Python | 2026-07-24 | medium | huggingface/datasets | bug |
| CVE-2026-67435 | 200, 918 | Python | 2026-07-29 | medium | Linuxfabrik/lib | bug |
| CVE-2026-73556 | 400, 1333 | Python | 2026-08-13 | medium | vllm-project/vllm | bug |
| CVE-2026-84380 | 444 | Python | 2026-09-02 | medium | pydantic/httpx2 | bug |
| CVE-2026-57173 | 770 | Python | 2026-09-16 | medium | vllm-project/vllm | bug |
| CVE-2026-102273 | 347 | Python | 2026-09-28 | high | jpadilla/pyjwt | bug |
| CVE-2026-103001 | 471 | Python | 2026-09-30 | medium | jpadilla/pyjwt | bug |
| CVE-2026-112892 | 409 | Python | 2026-10-19 | high | python-pillow/Pillow | bug |
| CVE-2026-114603 | 400, 1333 | Python | 2026-10-22 | medium | open-telemetry/opentelemetry-python | bug |
| CVE-2026-119203 | 835 | Python | 2026-10-29 | high | py-pdf/pypdf | bug |
| CVE-2025-24362 | 215, 532 | TypeScript | 2025-01-24 | high | github/codeql-action | bug |
| CVE-2025-47775 | 201 | TypeScript | 2025-05-14 | medium | bullfrogsec/bullfrog | bug |
| CVE-2025-66202 | 647 | TypeScript | 2025-12-08 | medium | withastro/astro | bug |
| CVE-2026-29045 | 177 | TypeScript | 2026-03-04 | high | honojs/hono | bug |
| CVE-2026-32763 | 89 | TypeScript | 2026-03-18 | high | kysely-org/kysely | bug |
| CVE-2026-39859 | 22 | TypeScript | 2026-04-08 | medium | harttle/liquidjs | bug |
| CVE-2026-71850 | 488 | TypeScript | 2026-08-07 | medium | honojs/hono | bug |
| CVE-2026-86038 | 345, 347 | TypeScript | 2026-09-17 | high | libp2p/js-libp2p | bug |
| CVE-2026-63472 | 287 | TypeScript | 2026-09-17 | critical | vendurehq/vendure | bug |
| CVE-2026-106491 | 20, 22 | TypeScript | 2026-10-06 | medium | backstage/backstage | bug |
| CVE-2026-140247 | 22, 59 | TypeScript | 2026-12-01 | high | isaacs/node-tar | bug |
| CVE-2021-32074 | 532 | JavaScript | 2021-05-07 | high | hashicorp/vault-action | bug, old |
| CVE-2022-22143 | 1321 | JavaScript | 2022-04-20 | high | mozilla/node-convict | bug, old |
| CVE-2023-24807 | 1333 | JavaScript | 2023-02-16 | high | nodejs/undici | bug, old |
| CVE-2024-21511 | 94 | JavaScript | 2024-04-23 | critical | sidorares/node-mysql2 | bug, old |
| CVE-2016-5431 | 327 | PHP | 2019-08-07 | high | nov/jose-php | bug, old |
| CVE-2023-3820 | 89 | PHP | 2023-07-21 | high | pimcore/pimcore | bug, old |
| CVE-2023-50262 | 20 | PHP | 2023-12-13 | medium | dompdf/dompdf | bug, old |
| CVE-2021-32633 | 22 | Python | 2021-06-18 | high | zopefoundation/Zope | bug, old |
| CVE-2022-45199 | 400 | Python | 2022-11-14 | high | python-pillow/Pillow | bug, old |
| CVE-2023-2356 | 23 | Python | 2023-04-28 | high | mlflow/mlflow | bug, old |
| CVE-2023-50944 | 862 | Python | 2024-01-24 | high | apache/airflow | bug, old |
| CVE-2024-56142 | 22 | Python | 2024-12-17 | medium | Aiven-Open/pghoard | bug, old |
| CVE-2024-43373 | 20, 22 | TypeScript | 2024-08-14 | medium | j4k0xb/webcrack | bug, old |
| CVE-2023-27581 | 77 | Actions YAML | 2023-03-13 | high | rlespinasse/github-slug-action | bug, old |
| CVE-2025-11362 | 770 | JavaScript | 2025-10-07 | high | bpampuch/pdfmake | clean |
| CVE-2026-22036 | 770 | JavaScript | 2026-01-14 | medium | nodejs/undici | clean |
| CVE-2025-56421 | 89 | PHP | 2026-03-10 | high | LimeSurvey/LimeSurvey | clean |
| CVE-2026-44167 | 400 | PHP | 2026-05-05 | high | phpseclib/phpseclib | clean |
| CVE-2026-45755 | 306, 347 | PHP | 2026-05-28 | medium | symfony/symfony | clean |
| CVE-2026-49205 | 862 | PHP | 2026-06-18 | medium | thorsten/phpMyFAQ | clean |
| CVE-2025-49619 | 1336 | Python | 2025-06-07 | high | Skyvern-AI/skyvern | clean |
| CVE-2025-53002 | 94 | Python | 2025-06-26 | high | hiyouga/LLaMA-Factory | clean |
| CVE-2026-28351 | 400 | Python | 2026-02-27 | medium | py-pdf/pypdf | clean |
| CVE-2026-42150 | 79 | Python | 2026-04-24 | medium | WeblateOrg/wlc | clean |
| CVE-2026-114605 | 674 | Python | 2026-10-22 | high | rthalley/dnspython | clean |
| CVE-2026-28794 | 1321 | TypeScript | 2026-03-02 | critical | middleapi/orpc | clean |
| CVE-2026-13760 | 78 | TypeScript | 2026-07-01 | high | aws/aws-cdk | clean |
| CVE-2026-68921 | 79, 184 | TypeScript | 2026-08-20 | medium | dicebear/dicebear | clean |
| CVE-2026-104848 | 1321 | TypeScript | 2026-10-02 | critical | tinylibs/tinypool | clean |

Published = earliest of the advisory date and the NVD date. CVE numbers do not give the date (some CVE-2024/2025 ids went public
a year later).

## 4. Run

```
python3 -B make_prompts.py --cases cases_cve2 --out prompts_cve2      # 84 published prompts
python3 bench.py --prompts prompts_cve2 --label cve2/<engine>__<model> --url ... --model ...
./score_cve2.sh --matrix                                              # parse in the PR-Agent image, score, recent/old split
TMPDIR=<scratch> python3 -B selftest_cve2.py                          # no model: perfect, wrong, mixed fake answers
```

Stored runs are in `results/cve2/`. `claude_session.py` does not know this set yet (its SETS list).

**Self-test** on the published 84 cases: **passed**. Data checks (`cases_cve2.check()`), fake answers through PR-Agent's own parser in
the pinned image, `score.py --cases cases_cve2 --matrix` and `split_cve2.py`: perfect 69/69 found (recent 55/55, old 14/14),
0 extra, 0 clean flagged; wrong 0/69 with 15/15 clean flagged; mixed 17/69 found, 31 extras, 7 clean flagged, 2 unreadable,
8 high/critical found, recent 14/55, old 3/14; the check file lists NEAR, EXTRA, MISSED and UNREADABLE lines; an under-indented
answer is unreadable raw and readable after the YAML repair.

## 5. Caveats

- **Leakage.** Most cases are from 2026 and after most model cutoffs, but a model with a late-2026 cutoff may have seen early
  2026 advisories. Use the recent/old split; a model much better on the 14 old cases than on the 55 recent ones is partly
  remembering.
- **Revert direction is easier than real review.** The diff shows a security check being removed, which is a strong hint. Comments
  naming the problem are scrubbed; other hints (function names such as `isPrivateIp`, removed escaping calls) stay.
- **Word matching on real code.** Words are checked against both file versions, but a right-file issue about something else can
  still contain one, and an unusual phrasing can miss all of them. Read the `NEAR` and `EXTRA` lines of `*.check.txt`.
- **`bug.at` is approximate** for 22 cases (given or context line): it only feeds the NEAR note, never the score.
- **Fix commits are not pure.** Some carry an unrelated hunk; it is part of the PR. The noise commit is real code and can hold a
  genuine bug that a model flags: it counts as an extra issue, which the blind judge then rates.
- **Repeated repositories**: pypdf, vLLM, PyJWT, hono and Ghost appear twice (different CVEs, different files).
- Clean PRs are real fixes that can be incomplete: "flagged" needs a manual look or the blind judge.
- Severity is the advisory's CVSS label (every case has a CVSS score in `meta.cvss`).
- Rebuilding from the live API draws a different sample; the frozen dataset folders and the `CURATED2` table are the source of truth.

## 6. Files

`cases_cve2.py` (loader, `check()`, `stats()`), `cases_cve2_data.json` (third-party code, internal only), `build_cve2_cases.py`
(imports `build_cve_cases.py`), `cve2_fetch_commits.py`, `prompts_cve2/` (84), `score_cve2.sh`, `split_cve2.py`,
`selftest_cve2.py`, `results/cve2/`, this file. Section 7 of `CVE-TRACK.md` is the short version of this document.
