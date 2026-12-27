# Experiment: fine-tuning a small reviewer (Mellum 2.1)

December 2026. We trained a 12B model on verified review examples, to get a reviewer that is faster than the main model. **It did not work: the
trained model finds no more bugs than the untrained one and often does not finish.** It is not used in this stack. The whole experiment cost
about 1.06 EUR of GPU rental and 0.47 USD for the teacher model. This page keeps what we did and what to change in another try.

## Why we tried

`JetBrains/Mellum2.1-12B-A2.5B-Thinking` (Apache-2.0) is a mixture of experts with 2.5B active parameters. As Q4_K_M it fits the GPU alone and
writes 152 tokens per second; the main model, Bonsai 2.5 27B, wrote about 55 at that time. Untrained it finds few of the planted bugs of our
benchmark (`benchmark/MATRIX.md`, 9.16): 3 of 16 (set hard), 5 of 10 (sec) and 8 of 30 (fp), against 15, 5 and 19 for Bonsai.

The rule was set before the training: go on only if the trained model finds more bugs than the untrained one, and use it only if it is at least
as good as Bonsai.

## The training data

- **Source:** public commits of `bigcode/commitpackft`, permissive licences only. Repositories used by our real-data benchmark sets were left
  out. No private code.
- **1,800 cases:** 600 fix commits reversed (the pull request brings the bug back), 600 fixes as they were, 600 ordinary commits. The prompts
  were built by PR-Agent itself, so they look like those of a live review.
- **Teacher:** Qwen4 35B-A3B wrote the reviews, through a provider without data retention.
- **Filter:** an answer was kept only when it could be checked against the real commit: for a bug it must point at the lines that the real fix
  changed (at most 3 lines away), for a clean change it must report nothing.

| Kind | Answers | Kept |
|---|---|---|
| bug (reversed fix) | 599 | 485 |
| fix as it was | 600 | 235 |
| ordinary commit | 600 | 148 |

After balancing, with no more bugs than clean changes, 734 examples were left for training and 32 for validation. Clean examples are the scarce
kind: the teacher reported an issue on more than half of the clean changes.

## The training

LoRA with PEFT and TRL on one rented A100 80 GB (spot, 0.774 EUR per hour plus disk):

```python
LoraConfig(
    task_type="CAUSAL_LM", r=32, lora_alpha=64, target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
    target_parameters=["mlp.experts.gate_up_proj", "mlp.experts.down_proj"],
    rank_pattern={r".*experts.*": 4}, alpha_pattern={r".*experts.*": 8},
)
```

- Rank 32 on the attention, rank 4 on each of the 64 experts of a layer, the expert router frozen: 69M trained parameters, an adapter of 275 MB.
  Rank 32 on every linear layer would be 672M parameters and 2.7 GB.
- 3 epochs (276 steps), learning rate 1e-4 with a cosine schedule, 8 examples per step, bf16.
- 47 minutes of training, 57 minutes of rental, 0.79 EUR. A test of the whole chain the day before cost 0.27 EUR.

| Epoch | 0.5 | 1 | 1.5 | 2 | 2.5 | 3 |
|---|---|---|---|---|---|---|
| Validation loss | 0.915 | 0.828 | 0.798 | 0.779 | 0.777 | 0.776 |

The adapter was merged into the model, converted to GGUF and quantised to Q4_K_M, the format of the untrained model in the benchmark.

## The result

With the settings of the untrained model, 6 of the first 7 changes of the set hard ran to the limit of 32,768 tokens without an answer. The
untrained model answers all 7. We stopped there and ran the sets hard and sec again with the thinking cut after 6,000 tokens:

| Model | Bugs found, hard | Bugs found, sec | Other comments, hard | Other comments, sec | Median review, hard / sec |
|---|---|---|---|---|---|
| Mellum, untrained, no limit | 3 of 16 | 5 of 10 | 8 | 2 | 68 s / 63 s |
| Mellum, trained, 6,000 tokens of thinking | 6 of 16 | 3 of 10 | 15 | 11 | 35 s / 33 s |
| Bonsai 2.5 27B, no limit | 15 of 16 | 5 of 10 | 5 | 17 | 140 s / 159 s |

"Other comments" match no planted bug; they were not judged one by one, so some may be right. The comparison is not quite even, because only the
trained model had a limit; without one it gives almost no answers.

9 of 26 bugs against 8 of 26 can be chance, and the trained model writes 26 other comments instead of 10. The rule was not met. The set fp was
not run, as it could not change that.

## Why it failed

**The training examples were too short.** Each case was one commit in one file with at most 40 changed lines (150 for ordinary commits). That
gives prompts of 7,500 to 11,100 characters, of which 7,065 are the system prompt. The prompts of the benchmark have 11,600 to 24,900: the
longest training prompt is shorter than the shortest benchmark prompt. Live reviews go up to 24,000 tokens. On 7 of 9 validation prompts that
we tried, the trained model thinks briefly and stops. On longer changes it goes round in circles ("another potential issue ... fine") until the
limit.

The falling validation loss did not show this, because the validation examples were as short as the training examples. The conversion was not
the cause: on a validation example the finished model gives the same finding as the model on the rented GPU.

## If you try it again

- Build examples of real size: several files and commits in one prompt, up to the prompt limit of your live reviews.
- Before renting a GPU, compare the lengths of the training prompts with those of the benchmark.
- Leave out teacher answers whose thinking is very long or repeats itself.
- Keep long examples in the validation set, and let the trained model answer a few long prompts before you delete the rented machine.
- 2 epochs are enough for this amount of data.
- Merging does not need the memory for the whole model: the adapter can be merged one model file at a time, in about 6 GB of RAM. PEFT trains the
  experts of a layer as one tensor, while the model files hold one matrix per expert. For expert `e` of `E` with rank `r`, take the rows
  `e*r ... e*r+r-1` of `lora_A` and the columns `e, e+E, e+2E, ...` of `lora_B`. Check it against PEFT's own merge on a tiny model with large
  random adapter values: with the small values of a short training, rounding hides a wrong layout.

There is also less to gain now: with a draft head and an engine of its own (`docs/engines.md`) the main model writes about 118 tokens per second
in live reviews, without any training.
