# Real-history review track (`cases_realhist.py`)

> **PRIVATE CODE warning:** a set built from private repositories holds private code. Never publish it, its prompts or the answers to it.
> The files published here hold public repositories only.

Our hand-planted sets are at a ceiling for the best models and the CVE set is third-party. This track scores a model on the kind of
pull request PR-Agent reviews in production: **merged changes of real repositories**, labelled by what happened to them afterwards.

## What is published, and what cannot be reproduced

The original set has 116 cases (67 PRs with a bug, 75 bugs; 49 clean PRs) built from the repositories of the organisation Axiumine,
most of them private. **Only the 23 cases of public repositories are published** (18 PRs with one bug each, 5 clean PRs; licences in
`ATTRIBUTION.md`). The other 93 cases, their prompts and the answers to them are not here.

So every number that was measured on the full set (`MATRIX.md`, section 9.3b, and any line that says "realhist 116") **cannot be
reproduced** from this repository. The subset is small and differs from the full set: it has no clean PR older than six months, and
every case is from 2026. On the 23 published cases the two stored reference runs score:

| Run | Bugs found /18 | High or critical /4 | Extra issues | Of them on clean PRs | Clean PRs flagged /5 |
|---|---|---|---|---|---|
| Sonnet 5.5 medium | 11 | 2 | 16 | 2 | 1 |
| Sonnet 5.5 xhigh | 9 | 2 | 24 | 2 | 1 |
| Full set, not reproducible: medium / xhigh | 47 / 51 of 75 | | | | |

`rh-axmem-bcf23e3` lost one file on 2026-12-21 (its prompt was over 25000 characters), and the two stored answers to its earlier version were
removed: each run has answers for 22 of the 23 cases. Neither run had found its bug, so the bugs found stand.

**The published real-history set is a sample** (23 of the 116 cases, those of public repositories): its results cannot be compared with
the results on the full set.

`selftest_realhist.py` asks the full set for at least 100 cases, 65 PRs with a bug, 35 clean and 30 clean older than six months. For exactly the
published 23 cases (checked by a hash of their names) the minimums are the sample's own size: 23, 18, 5 and 0; the last one therefore checks
nothing here. Any other content gets the full minimums.

Use this sample for a smoke test or together with the other sets, not to rank models on its own.

## Method (`build_realhist.py`; modules `realhist_lib.py`, `realhist_units.py`, `realhist_cands.py`, `realhist_curate.py`)

History is read from bare mirror clones with `log`, `blame`, `show`, `diff`, `rev-list`, `diff-tree`, `cat-file` and `patch-id` only, with
hooks and fsmonitor off (`realhist_lib.git()` refuses every other sub-command). Nothing from a clone is run; repository text is data.

1. **Change units** (`units`): every first-parent commit of the default branch. A merge commit is one unit with the diff first parent ..
   merge; a direct commit is a unit by itself. Bot and dependency-bump units, and units with a commit by an author outside
   `BENCH_HISTORY_AUTHORS`, are dropped.
2. **SZZ** (`szz`): for every repair unit (title or branch `fix`, hotfix, plus a soft rule for old hand-written commits) the diff against its
   first parent is blamed (`git blame -w`) on the parent: every deleted or changed line is mapped to the unit that brought it. Lines that
   only changed formatting, comments or imports are ignored. For pure insertions the two old lines around the insertion count.
3. **Candidates** (`cands`): pairs (repair, introducing change) where the blamed line is unique, informative, new in the introducing unit
   and in a reviewable file.
4. **Case files**: the introducing unit's real files, before and after, trimmed to at most 6 files, 340 changed lines and about 12,500
   diff characters. The estimate counts a diff's context once and PR-Agent prints it twice (new and old hunk), so `make_prompts.py` checks the
   real prompt and refuses one over 25000 characters; such a case gets a smaller budget in the `trim` table of `realhist_curated.json`. The prompt is built by PR-Agent 0.51.0's own local provider (`make_prompts.py`, no model); that path carries no PR
   title or description (`Title: 'feature'`), so the real titles are only in `meta.intro_title`.
5. **Independent review** of every pair by reviewer agents, then a **second independent review** of every bug PR with the exact diff of the
   case. Only cases confirmed twice are kept; `doubtful` means dropped. `bug.at` is a line the repair changed, `bug.words` 3-8 specific
   words, `severity` the reviewer's estimate, `explanation` the repair commit and one line.
6. **Clean cases**: units that are not repairs, whose lines no later repair touched, never reverted, at least half of the reviewable lines
   kept and at least 40% of the added lines still standing at the branch tip (`meta.survival`).
7. **Privacy filter** on the whole pull request: sensitive paths, secret patterns, a high-entropy detector, e-mail addresses and internal
   host names drop the case.

Of the 778 candidates of the original set, reviewers confirmed 94 pairs in the first pass; the second pass kept 70 cases of 86.

## Run

```
./score_realhist.sh --matrix        # parse in the PR-Agent image (CPU, no network), then score.py --cases cases_realhist
python3 bench.py --prompts prompts_realhist --label realhist/<engine>__<model> --url ... --model ...
TMPDIR=<scratch> python3 -B selftest_realhist.py    # no model: all right, all wrong, mixed; data and privacy checks
```

Rank models first by clean PRs flagged and extra issues on clean PRs, then by bugs found. Read the `NEAR` and `EXTRA` lines of
`results/realhist/*.check.txt`: a remark on a clean PR can be a real defect nobody found yet.

## Build your own set

Set `BENCH_HISTORY_CLONES` (bare mirrors, one folder per repository), `BENCH_HISTORY_AUTHORS` and, if you like, `BENCH_HISTORY_FIRST_REPOS`
and `BENCH_HISTORY_CAPS` (`bench.env.example`), then run `python3 -B build_realhist.py units|szz|cands|packets|build|verify-packets`. The
reviewer step is manual or agent-driven: its verdicts are frozen in `realhist_curated.json`. **A set built from private repositories
holds private code: never publish it, its prompts or the answers to it.**

## Caveats

- "Clean" means "no known fix". A bug nobody found yet, or fixed by a rewrite the blame does not link, is labelled clean.
- SZZ is noisy and a PR can hold more defects than the listed one; a real bug that is not listed counts as an extra issue.
- A PR with more than 6 reviewable files is cut to 6; markup, styles, docs and lock files are not in the cases.
- Both review passes use one model family: two confirmations lower but do not remove label noise.
- The published cases are from public repositories, so a model may have seen them in training.
