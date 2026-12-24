# A thinking budget per request

A reasoning model can think until the context is full. llama.cpp then stops with `finish_reason` `length` and an empty answer: the whole
review is lost and the backup model has to do it again. A queue with `think_reserve_tokens` gives each chat request a budget:

    budget = min(context of a slot - prompt tokens, max_tokens of the request) - think_reserve_tokens

The dispatcher sends it as `reasoning_budget_tokens`. When the model has thought that long, llama.cpp writes `think_reserve_message` into
the thinking, closes the thinking block and the model writes its answer in the tokens that are left.

Off by default. To turn it on for the main model, set this in `rollout/site.env` and run `setup-qodo.sh` again:

```bash
QODO_REVIEW_THINK_RESERVE=2048
```

`render.py` puts it on the review queue of `config.json` as `think_reserve_tokens`; the message is already there. The keys of a queue:

| Key of a queue | Meaning | Default |
|---|---|---|
| `think_reserve_tokens` | tokens kept for the answer; the rest of the context may be thinking | none (off) |
| `think_reserve_message` | text written at the end of the thinking when the budget is used up (at most 500 characters) | empty |

## How it gets the numbers

Just before the request goes to the model (in its slot, after the GPU gate):

1. `POST /v1/chat/completions/input_tokens` with the request itself: the engine renders its chat template and counts, so the number is the
   `prompt_tokens` of the answer. This loads the model if the router has not loaded it, as the request would.
2. `GET /props?model=<name>`: `default_generation_settings.n_ctx` is the context of one slot.

If either fails, or both together take more than 120 s, the request goes to the model as it arrived and a warning is logged. A request
that already has `reasoning_budget_tokens` or `thinking_budget_tokens` keeps it. Only `/v1/chat/completions` is looked at. When the prompt
leaves no more room than the reserve, nothing is set. A `reasoning-budget` in the engine's preset would be replaced by this one.

## What changes for a request

A request that thinks less than its budget gets the same tokens as without one. A request that needs more has its thinking closed. That
includes the requests that would have finished with an answer while using part of the reserve: those whose thinking ends between
`room - think_reserve_tokens` and `room - answer`, where `room` is the first term of the formula. So the reserve is no larger than the
answers need, with a margin: the finished answers of the main model in the benchmark runs were 932 tokens at most (131 answers, median
206). 2048 is a little more than twice the largest one. With a context of 49152 and a prompt of 24,000 tokens the budget is about 23,000.

A request whose answer is longer than the reserve is cut as before, only if its thinking was closed.

## Metrics

| Metric | Meaning |
|---|---|
| `dispatcher_think_budget_total{queue,result}` | chat requests of the queue: `set`, `caller` (had its own budget), `no_room`, `count_failed` (sent unchanged) |
| `dispatcher_think_budget_reached_total{queue}` | requests whose thinking was closed by the engine |

`reached` is read from the answer: its thinking holds the message. It is not seen for streamed answers, or without a message. The request
log line of the journal ends with `think_budget=<n>`, plus `reached`.

## Engines

The fields are those of llama.cpp (`tools/server/server-common.cpp`). Checked on mainline `b4169` and on PrismML `b12335-2a9effa`, both as
routers, and with `spec-type = draft-mtp`: the budget sampler sits in front of the drafted tokens too.

## Turning it off

Empty `QODO_REVIEW_THINK_RESERVE` in `rollout/site.env`, then run `setup-qodo.sh` again.
