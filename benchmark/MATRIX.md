# Local LLM matrix for pull-request review

Measured in December 2026.

> **What cannot be reproduced from this repository.** Of the 116 real-history cases (`cases_realhist.py`) only the 23 from public repositories are
> published: every number measured on "realhist 116" (section 9.3b) cannot be reproduced (`REALHIST-TRACK.md`). The published 23 are a sample:
> results on them cannot be compared with results on the full set. The `cases_bugfix` set was
> built after these runs: no number here comes from it. The server logs of the runs are not published, and the process lists were removed from the result files. All other sets
> (easy, hard, security, trap, light) are published in full. Of the CVE sets, 12 cases whose code cannot be redistributed were removed
> (`ATTRIBUTION.md`): their numbers below are recomputed over the published 31 + 84 cases, from the answers of the original runs.

## 1. Goal

Choose the inference engine and the model (and its quantization) that the self-hosted PR-Agent should use on one
workstation with one NVIDIA GPU, instead of a paid cloud model. Two jobs:

- **Review track:** PR-Agent `/review`, finding real bugs and security problems in diffs.
- **Light track:** PR descriptions and changelogs (`/describe`), PR type labelling, conventional-commit check,
  "tests missing?" flag. This is where 1-bit / ternary models (BitNet, Bonsai) compete.

**One model per job.** PR-Agent supports it natively: `/review` uses `config.model`;
`/describe`, `/ask`, `/ask_line` and `/update_changelog` use `config.model_weak`. Both go to the same API base, so
the endpoint must serve two models (llama.cpp router mode, llama-swap or Ollama), and both must fit together: for
example a ~20 GB review model on the GPU plus the 1-bit model on the CPU or in the remaining VRAM. The matrix
measures the light models on GPU and on CPU for this reason.

## 2. Hardware

| Part | Value |
|---|---|
| GPU | one NVIDIA Blackwell-generation workstation GPU, 24 GB (~22.5 GB free), CUDA 13.5 |
| CPU | x86-64, 16 cores / 32 threads, AVX-512 |
| RAM | 60 GB |
| Model disk | NVMe SSD; models in `$BENCH_MODELS/<org>--<repo>` |
| OS | Linux (Debian), kernel 6.12 |

## 3. Method

### 3.1 Same input for every engine and model
- The prompts are the **real requests PR-Agent 0.51.0 builds** (pinned image
  `pragent/pr-agent@sha256:94c7134d…`), captured once per test case by running PR-Agent's local git provider on
  a throwaway repository against a recording server (`make_prompts.py`). No model is involved in the capture.
- `bench.py` replays those prompts on any OpenAI-compatible endpoint, streaming, temperature 0.2 (PR-Agent's own),
  max 8192 output tokens.
- Answers are parsed with **PR-Agent's own YAML parser** (`load_yaml` with the reviewer's exact keys, run inside the
  same image: `parse_pragent.py`). An answer PR-Agent cannot parse would never be posted, so it counts as a failure.
- **Same engine settings where possible**, so differences come from the engine, not the defaults:
  - thinking effort **medium** for thinking models on every engine (Ollama's default; llama.cpp
    `--reasoning-effort medium`; vLLM/SGLang via `chat_template_kwargs`). An unbounded first llama.cpp run thought
    4-8k tokens per review and hit the 8192-token cap, so it was discarded.
  - **speculative decoding with the model's own MTP head** when the engine supports it (Ollama 0.40 does it by
    default; llama.cpp `--spec-type draft-mtp -md <mtp.gguf> --spec-draft-n-max 2`). Without it llama.cpp decoded
    Qwen3.8-27B at 28 tok/s against Ollama's 71. Runs without MTP are labelled as such.
  - one slot (`-np 1` or the engine's equivalent), context 32768.

### 3.2 Review test set (`cases.py`)
18 small pull requests in the org's stack (TypeScript, Vue, Python, shell, GitHub Actions):

- **14 PRs with one planted bug each** (19 bugs in total with the large PR): missing `await` on an authorization
  check, SQL `AND`/`OR` precedence deleting other tenants' rows, cache key without tenant, `forEach(async)` inside
  a transaction, JWT seconds vs milliseconds, path traversal, pagination off by one, `||` turning `retries: 0`
  into 3, late-binding closure, swallowed backup error, `rm -rf $EMPTY/*`, `pull_request_target` with secrets,
  Vue `v-html` XSS, lock not released on throw.
- **3 clean PRs** (refactor, logging, parallel reads): any reported issue is a false alarm.
- **1 large mixed PR** combining 8 of the above across files: tests attention over a longer diff.

A bug counts as found when an issue names the right file and contains one of the bug's key words. Issues near the
bug's line without those words, and issues matching no bug, go to `results/<label>.check.txt` for a manual look.

### 3.3 Light test set (`cases_light.py`, being built)
About 14 PRs with one ground-truth type each (bugfix, feature, docs, tests, refactor, dependencies, CI), realistic
commit messages (some Conventional Commits, some not) and a ground-truth "tests missing" flag. Prompts are PR-Agent's
`/describe` requests, plus one small extra prompt for any job PR-Agent does not cover natively.

### 3.3b Harder and security review sets
- **Hard set** (`cases_hard.py`, 24 PRs: 16 with one planted bug, 11 of them high/critical; 8 clean; 4-6 files,
  116-395 changed lines): the easy set is at its ceiling. `./score_hard.sh --matrix`.
- **Security set** (`cases_sec.py`, 14 PRs: 10 with one planted flaw, 4 clean doing the same safely; built from the ArtexPot honeypots, NebuSec; `./score_sec.sh --matrix`): the code-execution traps an
  agent or tool walks into (untrusted pickle, cloned repo config honoured, `.pyc` trusted over source, decoding
  unsigned form state, running a downloaded helper, private SDK from an untrusted index, `trust_remote_code`,
  `torch.load` without `weights_only`, `tarfile.extractall` without filter), plus clean cases doing the same safely.
  Our own code; ArtexPot is PolyForm Noncommercial and none of its files or payloads are copied.
- **CVE set** (`cases_cve.py`, 31 PRs published of 36 built, details in `CVE-TRACK.md`): 25 real security fixes from the GitHub Advisory
  Database (CC BY 4.0) reverted into PRs (before = fixed, after = vulnerable), with 1-3 noise files each; 8 clean PRs
  apply another CVE's fix forward. Python 7, PHP 7, TS 7, JS 2, Actions 2; 19 from 2025-2026, 6 older (a model much
  better on the old ones is partly remembering: `./score_cve.sh --matrix` prints the split); 15 high/critical.
  Third-party code under its own licences: see `ATTRIBUTION.md`.

### 3.3c Cloud reference: Claude Sonnet 5.5 in a Claude Code session
Not through the API: two separate Claude Code sessions on `claude-sonnet-5-5`, effort medium (like the local models'
thinking; answers in `answers/`) and effort xhigh (`answers-xhigh/`), each answer the same 92 captured prompts (easy, hard, security, CVE; 87 of them published). `claude_session.py prep` copies them to
`../sonnet-review/inputs/case-NNN.md` in shuffled order without case names (names such as "path-traversal" would
give the bug away); the map and the answer keys stay in `llm-bench`. The session runs one fresh subagent per case,
which may read only its input and write only its answer; `claude_session.py assemble claude-code__sonnet-5.5-medium` (and `... claude-code__sonnet-5.5-xhigh answers-xhigh`) turn
the answers into result files for the usual scorers. Caveat: Claude Code's own system prompt sits around the review
prompt, so this is close to, not identical with, PR-Agent calling the model directly. No speed or energy columns.

### 3.5 Maximum-performance profile and what "thinking effort" really was
All models are tested at maximum performance; speed is judged at the end (the maximum acceptable time
per PR), nothing is dropped for being slow.
- **Correction of earlier rows**: "thinking medium" did nothing for several models. The chat templates were read from
  the GGUF files: **Qwen3.8-27B, Laguna-XS and Nanbeige** have only thinking on/off (no effort levels; the flag was
  ignored, thinking ran at its default, unbounded except by our 8192-token output limit); **Qwen4-35B-A3B** accepts only
  `xhigh`, `high`, `low`, `off` (`medium` makes the server return HTTP 500: one rerun failed that way and was logged
  as ok by the old runner); **Inkling-2-Mini** takes a number from 0 to 0.99 (default 0.9). Earlier results stay valid
  as data points at default thinking with an 8192-token output limit (Qwen4: `high`, the template default).
- **Max profile per model** (labels end in `-max`): thinking on at its highest level (Qwen4 `xhigh`, Inkling 0.99,
  others default-on), **output limit 32768 tokens, context 49152, request timeout 3 h**, no KV-cache quantization (except
  Nanbeige, q8 KV, to fit), MTP speculative decoding kept (lossless), weights = the best quantization that fits the GPU
  (stage 1); heavier weights with CPU offload by llama.cpp `--fit` for the finalists (stage 3: Qwen3.8 Q8_0, Qwen4
  Q8_0, Inkling Q8_K_XL); the huge offloaded models (Devstral-2 123B, Laguna-S, Flash-Next, GLM-5.3-Flash, DeepSeek V4.1,
  Inkling-2-Small; about 3 tokens/s from SSD) are **skipped**: no probe, no pilot.
- **Time limit: a PR review must finish within 15 minutes** (set 2026-12-06; it replaced a 1-hour limit set
  the day before). Runs started from 2026-12-06 enforce it (`--max-seconds 900`): a longer review is a failure (no
  review, the server work is aborted), exactly as in production; the 15 minutes count from the request, so in
  production the dispatcher's queue wait counts too (CI deadline and review timeout 900 s). Earlier runs were
  limited to 8192 tokens or 1 hour; `score_timecap.py` re-scores every finished run at 900 s (the table of the
  final comparison uses that column). A model that cannot finish typical PRs in 15 minutes is out whatever its
  quality: the huge models streamed from SSD (about 3 tokens/s) are therefore skipped altogether. The number of PRs arriving together is not a criterion.

### 3.4 Safety and fairness
- Every engine runs **natively on the GPU (no Docker)** as a sandbox user (`serve.sh`, `BENCH_ENGINE_USER`): no access to
  `/home`, client folders or the internet while serving, models read-only, API on `127.0.0.1` only.
- One engine on the GPU at a time. Speed is measured with no compile or download load on the CPU.
- Young single-maintainer projects (Strata, Basalt, inferssd) are installed only after their install scripts are
  read; versions are pinned; update checks and telemetry are off.
- **Downloaded weights never run code** (lesson from ArtexPot, https://nebusec.ai/research/artexpot/): no `trust_remote_code`,
  repos with bundled `.py`/`.pkl`/`.pt` files are skipped, weights only as GGUF, safetensors or EXL3.

## 4. Metrics (one row per engine × model × quantization)

**Ranking order:** 1. **false alarms** — issues raised that are not real problems (blind judge
verdict per remark: REAL_BUG / REAL_MINOR / NOT_A_BUG / STYLE, plus decoys flagged in the trap set); 2. bugs found;
3. noise (style remarks). Speed, energy and PR-Agent readability decide between models that tie on these.

**Tracks (at least 100 cases each for the new ones):**

| Track | Cases | Source | Status |
|---|---|---|---|
| easy (`cases.py`) | 18 | hand-made | done |
| hard (`cases_hard.py`) | 24 | hand-made | done |
| security (`cases_sec.py`) | 14 | hand-made from ArtexPot traps | done |
| CVE (`cases_cve.py` + `cases_cve2.py`) | 31 + 84 published (36 + 91 built) | GitHub Advisory Database, fixes reverted | 36 done, cve2 building |
| false-alarm traps (`cases_fp.py`) | 100 (70 clean with 421 decoys in all, 30 mixed) | hand-made, adversarially verified (`FP-TRACK.md`) | done, prompts in `prompts_fp/`, no runs yet |
| real bug fixes (`cases_bugfix.py`) | 109 (84 bug, 25 clean) | public bug datasets / repo fix commits (`BUGFIX-TRACK.md`) | built 2026-12-21, no runs yet |
| repository history (`cases_realhist.py`) | 116 (67 bug, 49 clean), **23 published** (18 bug, 5 clean) | merged changes of real repositories, later fixed / never fixed | numbers of the 116 cannot be reproduced |


| Metric | How |
|---|---|
| Bugs found / 19 | scorer + manual check of near-misses |
| False alarms | issues on the 3 clean PRs; extra issues elsewhere |
| Unreadable by PR-Agent | answers PR-Agent's parser rejects |
| Median review time (s) | wall time per review |
| Decode tok/s | output tokens / generation time (16k-token prompt test and per review) |
| Prefill tok/s | prompt tokens / time to first token, 16k tokens of unseen code |
| 2 parallel reviews | total tok/s and wall time with two large reviews at once |
| Peak VRAM (MiB) | DCGM `FB_USED` |
| Average W, J per review, max °C, time power-capped | DCGM exporter scraped by Prometheus every second (`BENCH_PROMETHEUS`) |
| Light track | parse rate, PR type accuracy, conventional-commit accuracy, missing-tests accuracy, median s |
| Install | native route, licence limits, security notes |

## 5. Engines

| Engine | Version | Native install | Licence | Status | Notes |
|---|---|---|---|---|---|
| llama.cpp | build 4169 (`489b7443`, 2026-12-05) | source build, CUDA 13.5 | MIT | ready | GGUF, RAM offload (`--cpu-moe`, `-ot`), MTP drafts; never enable the RPC backend |
| Ollama | 0.40.21 | system service | MIT | ready | llama.cpp inside; context set by `OLLAMA_CONTEXT_LENGTH` |
| vLLM | 0.34.0 | uv venv (torch 2.14 cu132, flashinfer sm120 kernels) | Apache-2.0 | installed, verified on the GPU | `run_pyengines.sh vllm`: Qwen3.8-27B NVFP4 (RadixArk, 22 GB, MTP 2, vision off); Qwen4-35B-A3B does not fit (NVFP4 47 GB) |
| SGLang | 1.0.0 | uv venv (torch 2.14.1 cu130, flashinfer 0.7.4) | Apache-2.0 | installed, verified on the GPU | `run_pyengines.sh sglang`: same NVFP4 weights as vLLM (fair engine comparison), NEXTN MTP 2 |
| ExLlamaV3 + TabbyAPI | 1.7.0 + commit 5a9afb1 | wheel + venv (torch 2.13 cu132) | MIT / AGPL-3.0 | installed, verified on the GPU | `run_pyengines.sh exl3`: Qwen3.8-27B EXL3 4.0 bpw (turboderp, 16.9 GB); no MTP; Qwen4 EXL3 is 39-41 GB, no fit |
| Basalt | 0.6.2 | release tarball + venv | MIT | ready (`run_basalt.sh`) | Blackwell-only, `.basalt` packs, expert offload to RAM |
| Strata | 0.2.28 | adapted installer | MIT | ready (`run_strata.sh`) | streams MoE experts GPU/RAM/NVMe; one maintainer, very young |
| wici-ai/inferssd | daily (261205) | source build | Apache-2.0 | ready, raw server (`run_inferssd.sh`) | llama.cpp fork for SSD streaming of huge MoE |
| NVIDIA Hyperflare | 0.6.1 | binary + recipes venv | Apache-2.0 | installed, needs Nemotron Bolt download + GPU prep | research prototype; only the Nemotron Bolt 24 GB recipe fits |
| TensorRT-LLM | 1.3.0 | pip | Apache-2.0 + NVIDIA SLA (results may not be shared with third parties without NVIDIA's permission) | installed, untested on sm_120 | this workstation GPU is not on its hardware list |
| TensorRT Edge-LLM | 0.12.0 | pip | Apache-2.0 + TensorRT SLA | installed, runs only with an Ubuntu shim (wheel rejects Debian) | developer tier on SM120 |
| PrismML llama.cpp fork | prism-b12303 (build 12303) | release archive, checksum verified | MIT | ready | needed for Bonsai 1-bit (PTQ1_0 / PQ2_0) |
| bitnet.cpp | local checkout | existing | MIT | existing | BitNet b1.58 2B, CPU path |
| NVIDIA NIM | - | container only | proprietary | excluded | excluded: no Docker for engines |
| NVIDIA Dynamo | - | pip | Apache-2.0 | excluded | multi-node orchestration, nothing to gain on one GPU |
| KTransformers | - | - | Apache-2.0 | excluded | keeps all experts in RAM: 60 GB is too little |

## 6. Models

### 6.1 Fit in 24 GB (review track)
| Model | Params (total / active) | Licence | Quantization ladder (GB) |
|---|---|---|---|
| Qwen3.8-27B (control) | 27B dense | Apache-2.0 | UD-Q3_K_XL 13.1, UD-Q4_K_XL 17.7, UD-Q5_K_XL 21.0, UD-Q6_K 22.0, Q8_0 29.0 (spills to RAM); Ollama Q4_K_M |
| Qwen4-35B-A3B | 35B / 3B + 20B n-gram table in RAM/SSD | Apache-2.0 | UD-IQ3_XXS 28.7, UD-IQ4_XS 32.0, UD-Q5_K_M 42.4, Q8_0 62.0 (file sizes include the table) |
| Nanbeige4.3-33B | 33B dense | Apache-2.0 | Q3_K_M 15.9, IQ4_XS 18.6, Q4_K_M 20.8, Q6_K 29.0 |
| Devstral Small 2 24B | 24B dense, no thinking | Apache-2.0 | Q4_K_M 14.3, Q5_K_M 16.8, Q6_K 19.3, Q8_0 25.1 |
| Inkling-2-Mini (added) | 26B / 3.4B | Apache-2.0 | UD-IQ4_XS 15.7, UD-Q4_K_XL 17.6, UD-Q8_K_XL 22.9 |
| Laguna-XS-2.1 (added, stand-in for Laguna S) | 33B / 3B | OpenMDW-1.1 | Q3_K_M, IQ4_XS, Q4_K_M, Q5_K_M (16-24) |

### 6.2 Need RAM offload
| Model | Params | Licence | Quantizations (GB) |
|---|---|---|---|
| Laguna S 2.1 | 118B / 8B | OpenMDW-1.1 | UD-IQ3_XXS 44.3, UD-IQ4_XS 57.6 |
| Qwen 3.8 Flash Next | 125B / 6B + 51B table | Qwen Community 1.0 (internal use fine; selling a coding product needs a licence) | UD-IQ2_XS 75.8, UD-IQ4_XS 93.7 |
| Devstral 2 | 123B dense | Modified MIT (revenue cap US$20M/month); retired by Mistral | UD-Q3_K_XL 61.9 (one quant, to show dense-offload speed) |

### 6.3 Need SSD streaming (bigger than VRAM + RAM)
| Model | Params | Licence | Quantizations (GB) |
|---|---|---|---|
| DeepSeek V4.1 Flash (1017) | ~763B / 8-16B | MIT | ISTA GSQ-RCO IQ2_XXS 138 + table 111; Coder (code-pruned) IQ2_XXS 72 + same table |
| GLM-5.3-Flash | 320B / 18B | MIT | UD-IQ3_XXS 120, UD-Q4_K_XL 200 |
| Inkling-2-Small | 594B / 17B | Apache-2.0 | UD-IQ2_XXS 191 |
| Strata / Basalt packs (Qwen3.8-Flash-Next, Hy4-flash) | | | to be added from the installers' report |

Skipped: Kimi K3 (2.8T, far too big; the practical Kimi K2.7-Code also needs ~1 tok/s), MiniMax M3.1 Flash
(licence limits commercial use), Muse Spark Open (gated), "Qwen4 large" (does not exist yet).

### 6.4 1-bit / ternary (light track, also a review-track control)
| Model | Format | GB | Engine |
|---|---|---|---|
| Ternary Bonsai 2.5-27B (Qwen3.8-27B base) | PTQ1_0 (+ MTP draft), Q2_0 | 6.0 / 6.2 / 7.7 | PrismML fork; Q2_0 also mainline llama.cpp |
| Ternary Bonsai 2-9B / 2-4B | PQ2_0 | 2.4 / 1.2 | PrismML fork |
| Bonsai 8B | Q1_0 (1-bit) | 1.2 | PrismML fork |
| Ternary Bonsai 8B | Q2_0 (same base as Bonsai 8B) | 2.2 | mainline llama.cpp |
| BitNet b1.58 2B-4T | I2_S | 1.2 | bitnet.cpp (CPU); 4k context only |

## 7. Engine × model plan

✓ = planned run, ? = support unverified, - = not supported / not practical.

| Model | llama.cpp | Ollama | vLLM | SGLang | ExLlamaV3 | Basalt | Strata | inferssd | NVIDIA |
|---|---|---|---|---|---|---|---|---|---|
| Qwen3.8-27B | ✓ ladder | ✓ | ✓ NVFP4/AWQ | ✓ | ? | ✓ pack | - | - | Edge-LLM ? |
| Qwen4-35B-A3B | ✓ ladder | ✓ | - (not in 0.34) | ? | ? | ? convert | ✓ | ✓ | Edge-LLM ? |
| Nanbeige4.3-33B | ✓ ladder | ? hf import | - | - | ? | - | - | - | - |
| Devstral Small 2 | ✓ ladder | ✓ | ✓ AWQ | ✓ | ? | - | - | - | - |
| Inkling-2-Mini | ✓ | ? | ✓ | ? | - | ✓ | ✓ | - | - |
| Laguna-XS-2.1 | ✓ ladder | ✓ | ? | ? | - | - | - | - | - |
| Laguna S 2.1 | ✓ offload | - | - | - | - | - | - | - | - |
| Qwen3.8 Flash Next | ✓ offload | - | - | - | - | ✓ | ✓ | ✓ | - |
| Devstral 2 123B | ✓ offload | - | - | - | - | - | - | - | - |
| DeepSeek V4.1 Flash | ✓ stream | - | - | - | - | ✓ pack | - | ✓ | - |
| GLM-5.3-Flash | ✓ stream | - | - | - | - | ✓ pack | - | - | - |
| Inkling-2-Small | ✓ stream | - | - | - | - | - | - | - | - |
| Bonsai / BitNet | ✓ Q2_0 | ✓ bonsai-2 | - | - | - | - | - | - | - |
| Nemotron 3.5 Bolt 24 GB | ? | - | ? nightly | - | - | - | - | - | Hyperflare ✓ |

## 8. What published benchmarks say (late 2026)

- **No benchmark tests these exact models on diff review, or PR-Agent with open models.** Our own runs are the
  evidence; published numbers are context.
- Code-review benchmarks (Kodus codereviewbench 2026-11, Qodo model comparison 2026-10, IronBee on Martian's
  50-PR set 2026-10): the open models that score well are the big MoE ones (Kimi K3.1 Pro F2 57, DeepSeek V4.1 Flash
  38-57, GLM 5.3 41-55). Qwen3.8-27B scores F2 22.8 on Kodus (recall 19.5%, precision 69.7%). Models that fit
  24 GB score roughly a third to half of the big ones. Open-model precision on Martian's set is only 29-40%.
- Agentic coding (vendor numbers): Nanbeige4.3-33B Terminal-Bench 2.1 80.9 / SWE-bench Pro 60.3; Qwen3.8-27B 73.0 /
  61.7; Laguna S 2.1 70.2 / 59.4; Inkling-2-Mini SWE-bench Verified 79.2; Devstral Small 2 SWE-bench Verified 68.0.
  Big models by DeepSWE (one measurer): DeepSeek V4.1 Flash 77.0, Inkling-2-Small 72.1, GLM-5.3-Flash 63.4.
- Quantization: Q4 is the usual floor. Unsloth KL divergence for a 35B-A3B model: Q4_K_XL 0.014, Q5 0.007,
  IQ3_XXS 0.05. imec measured Qwen3.8-27B BF16 / FP8 / INT4-AWQ / NVFP4 solving the same number of SWE-bench Pro
  tasks within noise. 2-bit claims on giant MoEs come mostly from the quantizers themselves.
- Speed references (other GPUs): llama.cpp on an RTX 5090 ~183 tok/s for a 35B-A3B Q4; Strata on an RTX 3090 with
  64 GB RAM ran Qwen3.8-Flash-Next at 78-119 tok/s where tuned llama.cpp got 17-19.


## 9. Results so far

Review track, easy set (18 PRs, 19 planted bugs). "Unreadable" = answers PR-Agent's own parser rejects as they come
from the model → after the dispatcher's YAML repair (`yaml_repair.py`). Bugs are counted on the repaired answers,
i.e. what PR-Agent would really post with the dispatcher in front of it. Every hit was checked by hand.

| Engine | Model / quant | Bugs found / 19 | Unreadable / 18 | Extra issues (all fair) | False alarms on clean PRs | Median review s | Decode tok/s | Prefill tok/s | 2 reviews queued, tok/s | Peak VRAM MiB | Avg W | J / review | Max °C |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Ollama 0.40.21 (own default MTP) | Qwen3.8-27B Q4_K_M, thinking medium | 19 | 6 → 0 | 3 | 0 | 11.9 | 70.7 | 1127 | 81 | 20924 | 145 | 1891 | 83 |
| llama.cpp b4169, MTP draft 2 | Qwen3.8-27B UD-Q4_K_XL, thinking medium | 19 | 7 → 0 | 3 | 0 | 15.9 | 54.5 | 1145 | 64 | 21173 | 145 | 2303 | 83 |
| llama.cpp b4169, no MTP | Qwen4-35B-A3B UD-IQ4_XS (n-gram table on CPU), thinking high | 19 | 0 → 0 | 13 (12 real and deeper: JWT revocation bypass via cache, backup file truncated before pg_dump, npm ci lifecycle scripts with the secret, over-scoped token; 1 weak) | 0 | 9.3 | 108.7 | 3558 | 114 | 21333 | 145 | 1451 | 82 |
| llama.cpp b4169 | Devstral Small 2 Q5_K_M (no thinking) | 11 | 0 → 0 | 2 | 0 | 8.7 | 27.4 | 1481 | 32 | 22502 | 145 | 1161 | 82 |
| llama.cpp b4169 | Inkling-2-Mini UD-Q4_K_XL, thinking medium | 19 | 0 → 0 | 10 | 1 (Promise.all behaviour change: defensible nit) | 15.4 | 75.2 | 1959 | 69 | 19550 | 109 | 1832 | 78 |
| llama.cpp b4169 | Laguna-XS-2.1 Q4_K_M, thinking medium | 17 (missed both security bugs in the long mixed PR) | 0 → 0 | 2 | 1 (noise: "logs the file path") | 5.4 | 134.5 | 4235 | 149 | 22680 | 145 | 1097 | 82 |
| llama.cpp b4169 | Nanbeige4.3-33B IQ4_XS, KV q8 (ignores thinking effort) | 6 | 9 → 9 (10 of 18 cut at 8192 tokens while thinking) | 2 | 1 | 307.8 | 19.5 | 1003 | 26 | 22510 | 145 | 36373 | 83 |

Findings so far:
- **YAML repair is essential.** About a third of the answers of this model are rejected by PR-Agent's parser
  because block scalars (`existing_code: |`, `relevant_file: |`) are under-indented; the reviews themselves are
  correct. A small re-indent step brings every answer back. It became a dispatcher feature.
- **Hard set queued** (24 PRs, `cases_hard.py`, scored with `./score_hard.sh --matrix`) for Qwen4, Qwen3.8-27B, Inkling-2-Mini,
  Laguna-XS, Nanbeige; Devstral Small 2 is dropped from it (8 easy bugs missed).
- **Qwen4-35B-A3B leads so far**: all 19 bugs, the most (and deepest) extra findings, no YAML errors at all, twice
  the decode speed of Qwen3.8-27B even without MTP, 3x the prefill, less energy per review. Devstral Small 2 misses 8.
- **The easy set is at its ceiling**: Qwen3.8-27B finds all 19 bugs on both engines. A harder set (subtle bugs,
  larger multi-file PRs with distractors, more clean PRs) is being built to separate the strong models.
- Discarded: a llama.cpp run with unbounded thinking and no MTP (28 tok/s, thinking 4-8k tokens, some answers cut
  at 8192): it measured the defaults, not the engine.
- The first Ollama run was taken while llama.cpp compiled; a clean rerun is queued.

### 9.2 Hard set (24 PRs: 16 bugs, 11 of them high/critical; 8 clean PRs)

| Engine, settings | Model | Bugs found /16 | High+critical /11 | Clean PRs flagged /8 | Unreadable raw → after repair | Cut at 8192 tokens | Median s | Decode tok/s | J per review |
|---|---|---|---|---|---|---|---|---|---|
| llama.cpp b4169, MTP 2, thinking medium | Qwen3.8-27B UD-Q4_K_XL | 15 | 11 | 1 | 11 → 1 | 1 | 38.9 | 59.4 | 6304 |
| llama.cpp b4169, thinking high | Qwen4-35B-A3B UD-IQ4_XS | 14 | 10 | 4 (8 remarks) | 6 → 6 | 6 | 52.0 | 88.7 | 6003 |
| llama.cpp b4169, thinking medium | Inkling-2-Mini UD-Q4_K_XL | 10 | 7 | 1 | 13 → 13 | 14 | 123.2 | 68.8 | 13815 |
| llama.cpp b4169, thinking medium | Laguna-XS-2.1 Q4_K_M | 3 | 3 | 3 (5 remarks) | 12 → 12 | 11 | 57.8 | 119.3 | 6783 |

- **Qwen3.8-27B leads on the hard set**: every high/critical bug, one clean PR flagged, and the YAML repair turns
  11 unreadable answers into 10 readable ones. Qwen4 is close on bugs but noisier on clean PRs and cuts 6 answers
  with thinking "high": a rerun with "medium" is queued. Inkling-2-Mini's thinking runs away on long prompts.
- Per bug (`./score_hard.sh --matrix`): Qwen3.8-27B misses only `cursor-equal-timestamps`; Qwen4 misses
  `money-cents-float` and `dst-day-boundary` (both in cut answers). Laguna-XS is out: fast on the easy set, but
  its thinking runs past 8192 tokens on half the hard PRs.
- Clean-PR remarks still need a manual look (`results/hard/*.check.txt`): some may be fair.

### 9.3 Cloud reference: Claude Sonnet 5.5 (Claude Code sessions, fresh subagent per case, 2026-12-05)

| Set | Sonnet 5.5 medium | Sonnet 5.5 xhigh | Best local so far |
|---|---|---|---|
| Easy: bugs /19 (remarks on clean PRs) | 18 (0) | 19 (0) | 19: Qwen3.8-27B (0), Qwen4 (0) |
| Hard: bugs /16, high+critical /11, clean PRs flagged /8 | 15, 11, 6 | 14, 11, 7 | Qwen3.8-27B 15, 11, 1 |
| Security: bugs /10, clean PRs flagged /4 | 10, 3 | 10, 3 | Qwen4 9, 1; Qwen3.8-27B 8, 4 |
| CVE: bugs /25, high+critical /15, clean PRs flagged /6 | 23, 14, 6 | 23, 14, 6 | local runs queued |
| Answers PR-Agent cannot parse (raw) | 0 of 87 | 0 of 87 | Qwen3.8-27B 21 of 56 raw, 1 after repair |

- **Sonnet finds the most bugs and never breaks PR-Agent's YAML.** xhigh is not better than medium here.
- **"Clean PRs flagged" is not a pure false-alarm count.** A manual read of Sonnet's 13 remarks on the hard set's
  clean PRs found mostly real secondary issues (IPv6 deny-list gaps such as `ff02::1` and IPv4-mapped addresses,
  duplicate webhook delivery without row claiming, a migration that fails on existing duplicates, the wrong role
  returned for an existing member, stale chunk files on reuse). A fair/unfair verdict per remark, for every model,
  is needed before this column is used to rank models (to do when all runs are in).
- Caveats: the subagents ran inside Claude Code (its system prompt and global instructions around the review
  prompt); no speed or energy figures; the medium session got the explicit subagent-effort note a few minutes after
  it started.

### 9.3b Cloud reference on the 100+ case tracks (Sonnet 5.5, Claude Code sessions, 2026-12-05)

| Track | Bugs | Sonnet 5.5 medium | Sonnet 5.5 xhigh |
|---|---|---|---|
| cve2 (84 PRs published of 91: 69 bug, 15 clean; GitHub Advisory fixes reverted) | 69 | 59 | 61 |
| realhist (116 PRs: 67 with a bug, 49 clean; **not reproducible**, 93 cases from private repositories) | 75 | 47 | 51 |
| realhist **sample**, the 23 published cases (18 bugs); not comparable with the row above | 18 | 11 | 9 |

`rh-axmem-bcf23e3` lost one file on 2026-12-21 (prompt over 25000 characters); the two Sonnet answers to its earlier version were removed.
Neither had found its bug, so the bugs found stand.

- On real bugs from the organisation's repositories (full set of 116) even Sonnet finds only 63-68%, against 86-88% on published security
  fixes: the realistic track separates models much better than the planted sets. xhigh finds 2-4 more bugs than medium.
- Remarks on clean PRs (cve2 8 / 10, realhist 59 / 65) are not yet judged: the blind judge runs once every run of these
  tracks exists. Two of the 207 xhigh answers came from subagents that used one tool call more than allowed
  (an Edit on their own answer file, a third call); both files are valid reviews.

### 9.4 False alarms: blind Opus 5.5 judge (second judge confirmed it; 2026-12-05)

The first ranking criterion. 696 remarks from 21 runs judged blind (717 before the removed CVE cases) (no model or case names; rubric in
`../judge/RUBRIC.md`, one fresh Opus 5.5 subagent per pull request): REAL_BUG 371, REAL_MINOR 261, NOT_A_BUG 63
(= false alarm), STYLE 1. `score_precision.py` prints the tables; false alarms per review use readable reviews only.

| Set | Model | Readable reviews | False alarms | Per review | Precision | Planted bugs found |
|---|---|---|---|---|---|---|
| hard | Sonnet 5.5 medium | 24/24 | 1 | 0.04 | 97.9% | 15/16 |
| hard | Sonnet 5.5 xhigh | 24/24 | 1 | 0.04 | 98.0% | 14/16 |
| hard | Qwen3.8-27B | 23/24 | 5 | 0.22 | 79.2% | 15/16 |
| hard | Inkling-2-Mini | 11/24 | 5 | 0.45 | 80.6% | 10/16 |
| hard | Qwen4-35B-A3B | 18/24 | 9 | 0.50 | 81.2% | 14/16 |
| hard | Laguna-XS | 12/24 | 8 | 0.67 | 50.0% | 3/16 |
| sec | Sonnet 5.5 medium | 14/14 | 1 | 0.07 | 98.1% | 10/10 |
| sec | Sonnet 5.5 xhigh | 14/14 | 2 | 0.14 | 96.1% | 10/10 |
| sec | Qwen4-35B-A3B | 10/14 | 4 | 0.40 | 90.2% | 9/10 |
| sec | Qwen3.8-27B | 14/14 | 7 | 0.50 | 66.7% | 8/10 |
| easy | Qwen3.8-27B (both engines), Sonnet 5.5 xhigh | 18/18 | 0 | 0.00 | 100% | 19/19 |
| easy | Qwen4-35B-A3B | 18/18 | 1 | 0.06 | 96.9% | 19/19 |
| easy | Devstral Small 2 | 18/18 | 9 | 0.50 | 50.0% | 11/19 |

- **Sonnet 5.5 raises the fewest false alarms** on every set (0.04-0.14 per review) while raising about 2 remarks a
  review that the judge accepts as real. Among the local models Qwen3.8-27B is best (0.22 on hard) and the only one
  that is both readable and complete on the hard set; Qwen4 finds as many bugs but raises twice the false alarms
  and 6 of its 24 hard answers are cut off. Laguna-XS and Devstral Small 2 are out on this criterion.
- **The keyword scorer over-counted a little**: 3 of Devstral's "found" bugs and 1 of each Sonnet run's were judged
  NOT_A_BUG (`hits NOT_A_BUG` column).
- **Caveats**: Opus judging Sonnet is the same model family; REAL_MINOR (261 remarks) is a generous class, so a
  stricter reading could move the ranks, so a second blind Opus judge re-judged every item that had a false alarm plus
  15 random ones (50 published items, 479 remarks, `../judge/verdicts-b/`): exact agreement 95.4%, agreement on "false alarm
  yes/no" 97.7%, 55 of the first judge's 63 false alarms confirmed, the second judge found 58 in total (slightly
  more lenient, never more strict by more than a few remarks): the ranking holds. The sets are small (18-24
  reviews); the 100+ case tracks (§4) settle it.

### 9.5 Maximum-performance profile (labels `-max`, 32768-token limit, 1 h hard limit; first results, 2026-12-06)

| Set | Model and setting | Bugs found | Issues on clean PRs | Extra issues | Cut | Median s | Max s |
|---|---|---|---|---|---|---|---|
| easy /19 | Qwen3.8-27B Q4_K_XL, thinking on, MTP | 19 | 0 | 2 | 0 | 65 | 195 |
| easy /19 | Qwen4-35B-A3B IQ4_XS, xhigh | 19 | 0 | 12 | 0 | 9 | 27 |
| hard /16 | Qwen3.8-27B | 15 | 3 | 8 | 0 | 67 | 334 |
| hard /16 | Qwen4-35B-A3B xhigh | 15 | 18 | 45 | 0 | 53 | 170 |
| hard /16 | Inkling-2-Mini, effort 0.99 | 1 | 0 | 1 | 23 of 24 | 522 | 529 |
| sec /10 | Qwen4-35B-A3B xhigh | 9 | 10 | 37 | 0 | 96 | 146 |

- **Qwen4 `xhigh` finds one more hard bug than `high` (15 against 14) but is much noisier** (45 extra issues, 18 on
  clean PRs, against 34 and 8 at `high`): whether those are false alarms is decided by the blind judge once all runs of
  a track exist. Qwen3.8-27B with default thinking matches it on bugs with far fewer remarks.
- **Inkling at its maximum effort (0.99) never finishes**: 23 of 24 hard reviews ran into the 32768-token cap after about
  9 minutes (3.7 h for the set). "Maximum" is not "best" for this model: its default 0.9 and 0.5 are queued.
- Two runs crashed at start-up because other projects' jobs took the GPU (an engine experiment, a hybrid test); they are
  re-queued. The runner waits for a free GPU but cannot stop another job from starting after the check.

### 9.6 False-alarm trap set (`cases_fp.py`: 100 PRs = 70 clean + 30 mixed, 421 decoys; `./score_fp.sh --matrix`)

| Model | Bugs found /30 | Decoys flagged /421 | Clean PRs with any issue /70 | Issues per clean PR | Unreadable |
|---|---|---|---|---|---|
| Sonnet 5.5 medium (Claude Code session) | 29 | 13 | 10 | 0.2 | 0 |
| Sonnet 5.5 xhigh (Claude Code session) | 30 | 24 | 17 | 0.34 | 0 |

- This is the track built for the first criterion: a model that flags correct code as a bug shows it here directly
  (decoys flagged, clean PRs with any issue); remarks outside the decoys still go to the blind judge. Results 2026-12-06.
  **Higher effort found one more bug but raised more false alarms** (24 decoys and 17 clean PRs against 13 and 10):
  for the first criterion Sonnet medium is the better setting. The local models (Qwen3.8-27B, Qwen4 at `xhigh`) follow in the queue.

### 9.7 Maximum-performance profile, first stage finished (hard, security, easy sets; 15-minute limit; 2026-12-07)

All runs: strongest thinking each model allows, 32768 output tokens, 49152 context, best quant that fits the GPU. "Answered" =
review finished and readable within 900 s. "Extra issues" = remarks that match no planted bug; **not yet judged**, so they are
an upper bound on false alarms (a real extra bug also counts here). The blind Opus judge runs when all runs of a track exist.

**Hard set** (24 PRs, 16 planted bugs, 8 clean PRs)

| model (profile) | answered | bugs found | extra issues | clean PRs flagged | median s |
|---|---|---|---|---|---|
| Sonnet 5.5 medium (cloud) | 24/24 | 15 | 32 | 6/8 | - |
| Sonnet 5.5 xhigh (cloud) | 24/24 | 14 | 33 | 7/8 | - |
| Qwen3.8-27B Q4_K_XL + MTP, thinking | 24/24 | 15 | 8 | 2/8 | 67 |
| Qwen4-35B-A3B IQ4_XS, xhigh | 24/24 | 15 | 45 | 8/8 | 53 |
| Inkling-2-Mini Q4_K_XL, effort 0.5 | 19/24 | 15 | 33 | 4/8 | 36 |
| Inkling-2-Mini, effort 0.9 / 0.99 | 2/24, 1/24 | 2, 1 | - | - | cut at 32768 tokens (~520 s) |
| Laguna-XS-2.1 Q4_K_M, thinking | 18/24 | 9 | 14 | 4/8 | 49 |
| Nanbeige4.3-33B IQ4_XS | 7/24 | 7 | 4 | 0/8 | 900 (limit) |
| Devstral-Small-2 Q8 (no thinking, 5.7 tok/s) | 24/24 | 7 | 42 | 8/8 | 72 |

**Security set** (14 PRs, 10 bugs, 4 clean)

| model | answered | bugs found | extra issues | clean PRs flagged | median s |
|---|---|---|---|---|---|
| Sonnet 5.5 medium / xhigh | 14/14 | 10 / 10 | 41 / 40 | 3/4 / 3/4 | - |
| Qwen3.8-27B | 14/14 | 9 | 8 | 3/4 | 82 |
| Qwen4-35B-A3B xhigh | 13/14 | 9 | 37 | 4/4 | 96 |
| Laguna-XS-2.1 | 13/14 | 4 | 11 | 2/4 | 39 |
| Devstral-Small-2 Q8 | 14/14 | 4 | 24 | 4/4 | 104 |
| Inkling 0.99, Nanbeige | 0/14 | 0 | - | - | cut / limit |

**Easy set** (18 PRs, 19 bugs)

| model | answered | bugs found | extra issues | median s |
|---|---|---|---|---|
| Sonnet 5.5 medium / xhigh | 18/18 | 18 / 19 | 6 / 8 | - |
| Qwen3.8-27B | 18/18 | 19 | 2 | 65 |
| Qwen4-35B-A3B xhigh | 18/18 | 19 | 12 | 9 |
| Laguna-XS-2.1 | 18/18 | 16 | 4 | 6 |
| Devstral-Small-2 Q8 | 18/18 | 13 | 3 | 44 |
| Nanbeige4.3-33B | 15/18 | 11 | 5 | 670 |

First reading (before the judge):
- **Qwen3.8-27B matches Sonnet 5.5 on bugs found** (15/16, 9/10, 19/19) with about four times fewer unmatched remarks (8, 8, 2 against
  32, 41, 6) and every review inside 15 minutes (median about 1 min). It is the leader on the first criterion so far.
- **Qwen4-35B-A3B at xhigh finds the same bugs but raises 4-5 times more extra remarks** than Qwen3.8 and flags every clean PR on
  the hard and security sets. Faster (median 9-96 s) but noisy: the same pattern as Sonnet medium against xhigh (§9.6).
- **Inkling-2-Mini only works at effort 0.5** (19/24 answered, 36 s median). At 0.9 and 0.99 it thinks past 32768 tokens on 22-23
  of 24 reviews: out. Its security and easy runs at 0.5 were dropped from the queue after this (the 0.5 hard run is the probe).
- **Nanbeige4.3** is too slow (median 900 s on hard, 0 of 14 security reviews inside the limit). **Devstral Q8** does not fit the GPU
  (5.7 tok/s) and finds few bugs. **Laguna** is fastest but misses about half the hard and security bugs.
- Abliterated Qwen4 (SC117 UD-IQ4_XS, same layout as the unsloth file, 78 tensors changed), same
  profile: hard 15/16 bugs with 56 extra issues (normal: 15, 45), sec 7/10 with 38 (normal: 9, 37), easy 19/19 with 12 (same).
  No gain from removing refusals: slightly noisier and weaker on security. **Abliterated models are skipped
  entirely.** Its realhist, cve2 and cve runs were cancelled; its results moved to `results/skipped-abliterated/` (not judged,
  not in the finalist selection); the 30 GB of weights (`SC117--Qwen4-35B-A3B-abliterated-UD-GGUF`) were deleted.

### 9.8 Trap set `fp` (100 PRs: 70 clean + 30 with one real bug; 421 decoys), max profile, 2026-12-07

First criterion = false alarms. Sonnet rows from §9.6. Bugs found count unreadable or cut reviews as missed.

| model | bugs found /30 | decoys flagged /421 | clean PRs with any issue /70 | issues per clean PR | answered /100 | median s |
|---|---|---|---|---|---|---|
| Sonnet 5.5 medium (cloud) | 29 | 13 | 10 | 0.20 | 100 | - |
| Sonnet 5.5 xhigh (cloud) | 30 | 24 | 17 | 0.34 | 100 | - |
| Qwen3.8-27B Q4_K_XL + MTP, thinking | 21 | 8 | 15 | 0.23 | 90 | 91 |
| Qwen4-35B-A3B IQ4_XS, xhigh | 29 | 61 | 62 | 1.91 | 93 | 120 |
| Qwen4-35B-A3B abliterated IQ4_XS, xhigh (skipped) | 27 | 76 | 65 | 2.40 | 94 | 128 |

- **Qwen3.8-27B is as quiet as Sonnet medium** (0.23 against 0.20 issues per clean PR, 8 decoys against 13), but it **finds fewer
  bugs**: of the 30 PRs with a bug it found 21, missed 8, and 1 review was unreadable. 10 of 100 reviews were unreadable in all
  (5 cut at 32768 tokens, 5 broken YAML; all inside 900 s, longest 551 s), 9 of them on clean PRs, so unreadable reviews do not
  explain the misses.
- **Qwen4 at xhigh is 8 times noisier** (62 of 70 clean PRs get a remark) although it finds 29/30 bugs. Abliteration makes it a
  little worse (76 decoys). Both fail the first criterion.
- Not judged yet: counts are decoys the scorer matched, an upper bound. Realhist, cve2 and cve runs are still to come.

### 9.9 12 GB GPU budget: speed probes

The GPU is shared (axiworker model about 8.6 GB, aximem about 2.2 GB): about 12 GB is left for the review model. Probes cap the
server at 11 GB (`GPU_BUDGET_MIB=11000`, `queue12.txt`), 49152 context, q8 KV cache, the rest of the model in RAM.
Time estimates apply the probe speed to the token counts of 156 real reviews of the 24 GB runs.

| model | GPU use GB | prefill tok/s | decode tok/s | est. median s | est. over 900 s |
|---|---|---|---|---|---|
| Qwen3.8-27B UD-IQ2_S + MTP (fully on GPU) | 11.1 | 1086 | 52 | 102 | 0/156 |
| Qwen4-35B-A3B UD-IQ4_XS (RAM offload, xhigh counts) | 10.9 | 1023 | 62 | 180 | 0/156 |
| Qwen3.8-27B UD-Q3_K_XL + MTP (offload) | 10.8 | 754 | 13.4 | 387 | 21/156 |
| Qwen3.8-27B UD-Q4_K_XL + MTP (offload, best quality at 24 GB) | 10.7 | 572 | 11.5 | 453 | 30/156 |

Quality at these settings is not measured yet: hard, sec and fp runs are queued. Ternary Bonsai 2.5 27B could not be probed:
its llama.cpp build sits in a folder readable only by the engine user, and passwordless sudo is not available. `serve.sh` then falls back to a
sandboxed user unit (no home, no user sockets, no project folders, no LAN).

Weights of the models that were never speed-probed were deleted; download them again from Hugging Face if needed.

### 9.10 False alarms judged by Opus 5.5 (blind, 587 new remarks, 2026-12-14): easy, hard, security sets

False alarm = remark the judge calls NOT_A_BUG. Rate = false alarms per review (reviews that were cut or too slow count as no
review). `answered` = reviews finished inside 900 s. Judge: `opus-judge3`, items 092-145 (REAL_BUG 232, REAL_MINOR 188,
NOT_A_BUG 159, STYLE 8); all verdicts in `judge_cache.json`.

| model | sets | answered | false alarms per review | precision | planted bugs found |
|---|---|---|---|---|---|
| Sonnet 5.5 medium (cloud) | easy hard sec | 56/56 | 0.01-0.07 | 97% | 43/45 |
| Sonnet 5.5 xhigh (cloud) | easy hard sec | 56/56 | 0.00-0.14 | 96% | 43/45 |
| Qwen3.8-27B Q4_K_XL + MTP (24 GB) | easy hard sec | 56/56 | 0.00 / 0.04 / 0.29 | 92% | 43/45 |
| Qwen3.8-27B UD-IQ2_S + MTP (12 GB) | hard sec | 30/38 | 0.05 / 0.36 | 87% | 21/26 |
| Qwen4-35B-A3B IQ4_XS xhigh (24 GB) | easy hard sec | 55/56 | 0.11 / 0.29 / 0.62 | 87% | 43/45 |
| Inkling-2-Mini effort 0.5 | hard | 19/24 | 0.42 | 81% | 15/16 |
| Laguna-XS-2.1 thinking | easy hard sec | 49/56 | 0.47 | 62% | 29/45 |
| Devstral-Small-2 Q8 | easy hard sec | 56/56 | 1.29 | 25% | 24/45 |
| Nanbeige4.3-33B | easy hard sec | 22/56 | 0.14 | 90% | 18/45 |

- **Qwen3.8-27B is as quiet as Sonnet on easy and hard** (0.00 and 0.04 false alarms per review) and finds the same bugs. On the
  security set it is noisier (0.29 against 0.07-0.14).
- **IQ2_S in 12 GB keeps most of that** (hard 0.05, sec 0.36) but 8 of 38 reviews did not finish in 15 minutes.
- **Qwen4 xhigh raises 3-8 times more false alarms** than Qwen3.8 (hard 0.29 against 0.04, sec 0.62 against 0.29).
- Laguna, Devstral, Inkling and Nanbeige are out on false alarms or on the time limit.

### 9.11 Qwen3.8-27B UD-IQ2_S in the 12 GB budget: empty answers (2026-12-14)

Run on `llamacpp__12g-qwen3.8-27b-iq2s-mtp`, 11 GB cap, ctx 49152, q8 KV cache, MTP, strongest thinking, 32768 tokens, 900 s limit.

- Many reviews end with no answer. The server stops normally (`finish=stop`) but the answer text is empty: the model spends its tokens on thinking and never writes the YAML. Counts of empty answers: hard 5/24, sec 3/14, fp 33/100 (plus 2 cut at 32768 tokens and 3 stopped by the 900 s limit on fp). The Q4_K_XL run (24 GB) has 4 empty and 5 cut on fp.
- fp (trap set), judged by Opus 5.5 (412 new remarks, 2026-12-14): 62/100 reviews answered, 16 of 30 planted bugs found, 12 decoys flagged (Q4_K_XL: 21 / 8), median 194 s, max 901 s.

| label | reviews answered | issues | REAL_BUG | REAL_MINOR | NOT_A_BUG | false alarms per review | precision | planted found |
|---|---|---|---|---|---|---|---|---|
| Sonnet 5.5 xhigh | 100/100 | 68 | 35 | 29 | 4 | 0.04 | 94.1% | 30/30 |
| Sonnet 5.5 medium | 100/100 | 57 | 30 | 23 | 4 | 0.04 | 93.0% | 29/30 |
| Qwen3.8 UD-IQ2_S (12 GB) | 62/100 | 36 | 17 | 8 | 11 | 0.18 | 69.4% | 16/30 |
| Qwen3.8 Q4_K_XL (24 GB) | 90/100 | 48 | 23 | 9 | 16 | 0.18 | 66.7% | 21/30 |
| Qwen4 xhigh IQ4_XS (24 GB) | 93/100 | 203 | 31 | 85 | 86 | 0.92 | 57.1% | 29/30 |

False alarms per review = NOT_A_BUG / answered reviews. Per all 100 PRs IQ2_S has 0.11, Q4_K_XL 0.16.

- A review without an answer finds no bug. Reading these counts: IQ2_S is fast and fits 12 GB, but about one review in three gives nothing on the trap set, so it finds only 16 of 30 planted bugs. Per answered review its false-alarm rate equals Q4_K_XL (0.18), far below Qwen4 (0.92), and above Sonnet (0.04).

### 9.12 12 GB budget: Bonsai 2.5 27B Q2_0 and Qwen4 `high`, judged (2026-12-15)

Judged by Opus 5.5 blind (328 new remarks). Same settings as §9.11 (11 GB cap, ctx 49152, q8 KV cache, 32768 tokens, 900 s limit). Bonsai 2.5 27B Q2_0 runs on the PrismML llama.cpp build (own copy, `prism-b12335-2a9effa`), no speculative decoding; decode 49–55 tok/s, prefill 1136–1241 tok/s. Qwen4 `high` is the IQ4_XS GGUF with part of the weights in RAM.

| set | label | reviews answered | issues | REAL_BUG | REAL_MINOR | NOT_A_BUG | false alarms per review | precision | planted found |
|---|---|---|---|---|---|---|---|---|---|
| hard | Qwen3.8 IQ2_S | 19/24 | 19 | 15 | 3 | 1 | 0.05 | 94.7% | 14/16 |
| hard | Bonsai 2.5 Q2_0 | 23/24 | 24 | 16 | 5 | 3 | 0.13 | 87.5% | 15/16 |
| sec | Qwen3.8 IQ2_S | 11/14 | 19 | 5 | 10 | 4 | 0.36 | 78.9% | 7/10 |
| sec | Bonsai 2.5 Q2_0 | 14/14 | 23 | 6 | 9 | 8 | 0.57 | 65.2% | 5/10 |
| fp | Qwen3.8 IQ2_S | 62/100 | 36 | 17 | 8 | 11 | 0.18 | 69.4% | 16/30 |
| fp | Bonsai 2.5 Q2_0 | 94/100 | 46 | 22 | 8 | 16 | 0.17 | 65.2% | 19/30 |
| fp | Qwen4 `high` IQ4_XS | 99/100 | 235 | 30 | 96 | 106 | 1.07 | 53.6% | 27/30 |

Reference on the same sets: Sonnet 5.5 medium 0.04 / 0.07 / 0.04 false alarms per review (hard / sec / fp) and 15 / 10 / 29 bugs; Qwen3.8 Q4_K_XL (24 GB) 0.04 / 0.29 / 0.18 and 15 / 9 / 21; Qwen4 xhigh (24 GB) 0.29 / 0.62 / 0.92 and 15 / 9 / 29.

- Bonsai answers more reviews than IQ2_S (hard 23/24, sec 14/14, fp 94/100; 6 empty on fp), median 140–160 s. Its false-alarm rate is higher than IQ2_S on hard (0.13 vs 0.05) and sec (0.57 vs 0.36), equal on fp (0.17 vs 0.18), and it found fewer bugs on sec (5/10 vs 7/10).
- Qwen4 `high` is not quieter than xhigh: 1.07 false alarms per review on fp (xhigh 0.92). Lowering the effort does not fix the noise. Qwen4 `low` on fp is still running.
- No 12 GB candidate reaches Sonnet's 0.04 on sec and fp. Q4_K_XL and IQ2_S are the quietest local models.

### 9.13 12 GB budget: retry of empty answers, model chain, final pick (2026-12-16)

**Retry test.** The 33 trap-set PRs where Qwen3.8 IQ2_S gave an empty answer were sent again with identical settings (label `fp/llamacpp__12g-qwen3.8-27b-iq2s-mtp-retest`, temperature 0.2). Result: 14 answered, 19 still empty (17 stopped without text, 2 cut at 32768 tokens). One retry fixes 42% of the empty answers. The 14 new answers: 2 planted bugs found (of the 5 bug PRs among them), 6 remarks, 2 judged NOT_A_BUG (Opus 5.5 blind, 6 remarks).
PR-Agent v0.51.0 (`litellm_ai_handler.py`) retries an empty answer with `finish_reason` stop on the same model once (`MODEL_RETRIES = 2`) and then goes to `config.fallback_models`; an empty answer cut by the token cap is retried only with `retry_same_model_on_length = true`; `ai_timeout` defaults to 120 s. `config.model_weak` can name a second model for `/describe` and `/ask`.

**Chain on the trap set (100 PRs, 30 with a planted bug).** Per PR the first attempt that gives an answer counts; attempt times add up; a PR whose chain passes 900 s counts as unanswered.

| setup | answered in 900 s | false alarms (NOT_A_BUG) | per answered review | planted bugs found (of 30) |
|---|---|---|---|---|
| Qwen3.8 IQ2_S alone | 62 | 11 | 0.18 | 16 |
| IQ2_S, then one retry | 75 | 13 | 0.17 | 18 |
| IQ2_S, one retry, then Bonsai | 88 | 17 | 0.19 | 20 |
| IQ2_S, then Bonsai (no retry) | 91 | 18 | 0.20 | 21 |
| Bonsai 2.5 Q2_0 alone | 94 | 16 | 0.17 | 19 |

Without the 900 s limit the three-step chain answers 96 of 100 and finds 23 of 30, but 12 PRs need more than 900 s in total (median 277 s, p90 985 s, max 1779 s). Under the limit the chain does not beat Bonsai alone.

**Other results.** Qwen3.8 UD-Q3_K_XL in 12 GB (13.4 tok/s decode): hard 13/16 bugs, median 431 s, 20 of 24 answered; sec: 1 of 14 reviews finished inside 900 s (median 900 s). Out. Qwen4 `low`: fp 29/30 bugs but 2.67 issues per clean PR (raw, not judged); Qwen4 is out at every effort (xhigh 0.92, high 1.07 false alarms per review on fp).

**Final pick for the 12 GB budget: Bonsai 2.5 27B Q2_0** (PrismML build, 49152 context, q8 KV cache), one request per review, no chain. Reasons: it answers 94% of the trap-set PRs and 100% of sec, median 140-160 s; false alarms per answered review equal IQ2_S on fp (0.17 vs 0.18); bugs found equal within noise (hard 15/16 vs 14/16, sec 5/10 vs 7/10, fp 19/30 vs 16/30). IQ2_S has fewer false alarms on hard and sec (0.05 / 0.36 against 0.13 / 0.57 per answered review) but one review in three returns nothing and the retry costs the time budget. Reference, not available in 12 GB: Sonnet 5.5 medium 0.04 / 0.07 / 0.04.

### 9.14 End-to-end check: PR-Agent 0.51.0 on Bonsai 2.5 27B Q2_0 (2026-12-16)

The case `rh-axmem-bcf23e3` of this run had four files; it has three since 2026-12-21.

`e2e_bonsai.sh` / `e2e_pragent.py`: the pinned PR-Agent container reviews throwaway repositories against a live llama-server (49152 context, q8 KV cache, 11 GB budget), with `config.ai_timeout=900` and `config.custom_model_max_tokens=24000`. 8 PRs (6 with a known bug, 2 clean; several are the largest of their set). Output in `results/e2e-bonsai/`.

- 8 of 8 reviews rendered, no error, no empty answer, 75-181 s each. Server VRAM about 9.2 GB.
- Known bugs found: 4 of 6 (SSRF test endpoint, seat-limit race, pickle restore, socket handler without unsubscribe). Missed: gossipsub peer-ID spoof (CVE case) and the low-severity exception type in `rh-axmem`.
- Clean PRs: one got no remark, one got one wrong remark (`req.get` returning null).
- The largest diff was about 6k tokens, so PR-Agent's 24000-token pruning was not exercised.

### 9.15 Backup model for Qodo (2026-12-18)

Qodo asks the backup only when the main model (Bonsai 2.5 27B Q2_0) gave no answer. On the 7 PRs where that happened in the benchmark (1 `hard`, 6 `fp`, all clean PRs), the candidates did:

| candidate | answered | false alarms (judged) | note |
|---|---|---|---|
| Qwen3.8 UD-IQ2_S | 1 of 7 | - | fails on the same PRs as Bonsai: long-thinking loops |
| Qwen3.8 UD-Q4_K_XL | 7 of 7 | 3 in 3 remarks | in 12 GB with CPU offload (11.5 tok/s) an estimated 3 of the 7 take over 900 s |
| Qwen4 xhigh | 5 of 7 | 4 in 10 remarks | |
| Qwen4 high | 7 of 7 | 9 in 17 remarks | 142-339 s each |
| Qwen4 low | 6 of 7 | not judged | |

Decision: layers that do not fit the GPU may run on the CPU for the backup; CPU-only inference stays out. The backup is Qwen4-35B-A3B UD-IQ4_XS in the llama.cpp router, effort `high`, context 49152, q8 KV cache, 8 threads, GPU fit by llama.cpp (`/etc/qodo-llm/models.ini`, source `llm-bench/rollout/qodo/models.ini`). It replaces Qwen3.8 IQ2_S. Known cost: more false alarms than the main model (judged 1.07 per review on the trap set against 0.17), accepted for a model used in about 6% of the reviews. The JetBrains Strata fork (GPU-only expert cache, about 170-200 tok/s on 12 GB) is an option for later, not needed now.

### 9.16 More candidates, judged (2026-12-19)

Run on the PrismML llama.cpp build (the one the Qodo router uses), 49152 context, q8 KV cache, 8 threads, 900 s limit; the Strata runs use the JetBrains Strata fork (`run_strata_jb.sh`, reasoning on). Judged by Opus 5.5 blind (457 new remarks). False alarms per review = NOT_A_BUG / answered reviews.

| model | set | answered | issues | NOT_A_BUG | false alarms per review | planted bugs found | median review |
|---|---|---|---|---|---|---|---|
| Mellum 2.1 12B-A2.5B Q4_K_M | hard | 22/24 | 12 | 8 | 0.36 | 3/16 | 71 s |
| Mellum 2.1 12B-A2.5B Q4_K_M | sec | 13/14 | 8 | 3 | 0.23 | 5/10 | 63 s |
| Mellum 2.1 12B-A2.5B Q4_K_M | fp | 98/100 | 51 | 41 | 0.42 | 8/30 | 71 s |
| Qwen4 UD-IQ4_XS on Strata, reasoning on | hard | 24/24 | 70 | 20 | 0.83 | 16/16 | 42 s |
| Qwen4 UD-IQ4_XS on Strata, reasoning on | sec | 14/14 | 60 | 15 | 1.07 | 10/10 | 52 s |
| Qwen4 UD-IQ4_XS on Strata, reasoning on | fp | 100/100 | 256 | 128 | 1.28 | 30/30 | 126 s |

Reference (same sets): Bonsai 2.5 Q2_0 0.13 / 0.57 / 0.17 with 15 / 5 / 19 bugs; Qwen4 xhigh on llama.cpp 0.29 / 0.62 / 0.92 with 15 / 9 / 29; Sonnet 5.5 medium 0.04 / 0.07 / 0.04.

- **Mellum 2.1** decodes at 152 tok/s and fits the GPU alone, but finds few planted bugs (3/16, 5/10, 8/30) and is noisier than Bonsai on the trap set (0.42 against 0.17). Out as a main model. A fine-tune on 734 review examples did not change that: `docs/mellum-fine-tune.md`.
- **Ornith-1.5-9B** (Q5_K_M, 71 tok/s) looped at temperature 0.2: 13 of its first 15 trap-set reviews reached the 32768-token cap. Stopped; retest at temperature 0.6 is a todo.
- **Qwen4 on Strata** reproduces the llama.cpp results: full recall (every planted bug) and the same noise (judged 0.83 / 1.07 / 1.28 false alarms per review; 1.28 on the trap set against 0.92 for xhigh on llama.cpp). It is 1.5-4 times faster (median 42-126 s against 183 s) and gives no empty answers. CPU use measured with `ps`: about 6.5 cores in the speed probe and about 14 cores averaged over the 3.5-hour trap-set run, so it is not a GPU-only engine for the CPU. The earlier statement that Strata uses little CPU was wrong.
- Decision unchanged: Bonsai is the main model. Qwen4 is the only candidate with full recall and stays the backup choice.

## 10. Notes on other load

Every run records `machine_before` and `machine_after` (load average, free RAM, swap) in its result file, so noisy runs are visible and can be
repeated. In the published result files the process lists of the machine were removed. GPU-resident models depend little on CPU load; offloaded
and SSD-streamed models need a quiet machine and as much free RAM as possible.

## 11. Files

| File | Purpose |
|---|---|
| `cases.py`, `make_prompts.py`, `prompts/` | review test set and captured PR-Agent prompts |
| `bench.py` | run one endpoint: `python3 bench.py --url http://127.0.0.1:8080/v1 --model NAME --label ENGINE__MODEL-QUANT` |
| `score.sh` (`parse_pragent.py`, `score.py`) | parse with PR-Agent's parser and print the score table |
| `serve.sh` | start/stop an engine natively in the engine-user sandbox |
| `downloads.tsv`, `check_downloads.py`, `download.sh` | model download list, pre-check and queue |
| `results/` | raw answers, parsed answers, per-run check notes |
| `ATTRIBUTION.md`, `licences/` | third-party code in the cases |
