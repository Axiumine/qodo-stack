# Benchmark: which local models for Qodo (PR-Agent)

How the main and backup models of Qodo were chosen. The full write-up, with every table and the decisions, is `MATRIX.md`
(section 9 is the 12 GB-budget pick; 9.16 the latest candidates).

## What it does

1. **Cases** (`cases*.py`, `*-TRACK.md`) are pull requests with a known answer: planted bugs, clean pull requests that
   look suspicious (the false-alarm trap set `fp`), security cases, CVE fixes reverted, and real history.
2. **Prompts** (`prompts_*`) are the real PR-Agent 0.51.0 `/review` prompts for those cases, captured once and replayed
   as they are against an OpenAI-compatible server (`bench.py`, temperature 0.2 unless the folder says otherwise).
3. **Runs**: `run_prism.sh`, `run_llamacpp.sh`, `run_strata_jb.sh` (and the other `run_*.sh`) start a server in a sandbox, run
   `bench.py` against it and stop it. `run_queue.sh` works through a queue file (`queue*.txt`, one run per line; a line
   starting with `#` is held). Results go to `results/<set>/<label>.json`.
4. **Scoring**: `score_*.sh` count planted bugs found and remarks per review; `score_timecap.py` applies the 15-minute limit.
5. **Judge**: every remark is judged blind by Claude Opus 5.5 (`judge_prep.py` writes items without model names,
   `judge/RUBRIC.md` is the rubric, `judge_collect.py` merges the verdicts into `judge_cache.json`, `score_precision.py`
   computes false alarms per review). The ranking is: false alarms first, then bugs found, then style noise.

## Layout

| Path | Content |
|---|---|
| `MATRIX.md` | results and decisions |
| `bench.py`, `run_*.sh`, `serve.sh`, `run_queue.sh`, `queue*.txt` | running |
| `cases*.py`, `build_*.py`, `*_fetch_*.py`, `*-TRACK.md` | building the cases and their data |
| `ATTRIBUTION.md`, `licences/` | third-party code in the cases |
| `bench.env.example`, `bench_env.sh` | settings |
| `prompts_*` | the replayed prompts |
| `score_*`, `judge_*.py`, `judge/`, `judge_cache.json` | scoring and the blind judge |
| `results/` | answers and scores of every run |
| `sonnet-review/` | the Claude Sonnet reference reviews (inputs and answers) |
| `e2e_pragent.py`, `e2e_bonsai.sh` | end-to-end check with the real PR-Agent container |
| `download*.sh`, `downloads*.tsv` | fetching models and engines |

## Settings and requirements

NVIDIA GPUs only: the run scripts use `nvidia-smi` and CUDA builds of the engines. Linux with systemd; the engines run as a sandbox user
(`serve.sh`). Model and engine files live outside the repository. Copy `bench.env.example` to `bench.env` and set the folders, the user and,
if you want GPU power numbers, your Prometheus. The scripts were written for one workstation: expect to adapt engine paths per engine.

Parsing and scoring need Docker (the pinned PR-Agent image) and `uv` or PyYAML. The self-tests need no model and no GPU:
`python3 -B selftest_hard.py` (and the other `selftest_*.py`).

## What is published

| Set | Source of the code | Published |
|---|---|---|
| `cases`, `cases_light`, `cases_hard`, `cases_sec`, `cases_fp` (and `cases_pilot`, a selection) | written for the benchmark | all (18, 15, 24, 14, 100, 12) |
| `cases_cve`, `cases_cve2` | third-party public projects (`ATTRIBUTION.md`) | 31 of 36 and 84 of 91: the 12 whose code cannot be redistributed were removed |
| `cases_realhist` | repositories of the organisation Axiumine | 23 of 116: the public ones only (`REALHIST-TRACK.md`) |
| `cases_bugfix` | third-party public projects (`ATTRIBUTION.md`, `BUGFIX-TRACK.md`) | all (109); built, not yet run against any model |

Numbers measured on cases that are not published cannot be reproduced; `MATRIX.md` says where.

**The published real-history set is a sample** (23 of the 116 cases, those of public repositories): its results cannot be compared with
the results on the full set. `selftest_realhist.py`
says so when it runs, and for exactly that sample its size minimums are the sample's own size (`REALHIST-TRACK.md`).

## Notes

- `cases_cve*_data.json` hold public advisory fixes; `cve_fetch_data.sh` rebuilds them with a random sample, so a rebuild is not the same set.
- Benchmarks that use the CPU heavily disturb the measurement: run one at a time on a quiet machine.
