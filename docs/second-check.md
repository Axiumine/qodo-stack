# The second check: another model tries to disprove each comment

A review comment that is wrong costs the developer who acts on it. After the main model has reviewed a pull request, a second model gets
each comment on its own, with the change, and tries to disprove it. When it can, its view is posted next to the comment (mode `comment`),
or the comment is taken out before the review is posted (mode `on`). It is off by default.

The checker is another model by default (`qodo-backup`): a model that checks its own comments tends to repeat the belief that made the
comment wrong.

## What happens

1. The main model answers as usual. The dispatcher holds the answer back when it is a review of the `REVIEW` queue with at least one
   entry in `key_issues_to_review` (a `/v1/chat/completions` request that is not streamed).
2. The request keeps its queue slot, gives up the main model's turn of the exclusive group, and takes a slot and a turn of the checker's
   queue: the main model is unloaded and the checker loaded, through the same GPU gate as any request.
3. One fresh request per comment. The checker sees the change (the user message without PR-Agent's output instruction) and that one
   comment, and ends with `VERDICT: KEEP` or `VERDICT: DELETE`. All comments of a review are asked in one turn.
4. In mode `comment` every comment stays as the main model wrote it. For each one it disproves, the checker gets a comment of its own on
   the same lines, "Second opinion: the other model disagrees", with its reason. PR-Agent posts it, so it comes from the same account. A
   comment that the checker agrees with gets none. The next review does not show these comments to the main model (they are taken out of
   PR-Agent's list of earlier findings), and a view on a comment that is repeated word for word keeps its first wording, so that it is
   not posted twice (the dispatcher remembers the last 1,000; after a restart one may come again).
5. In mode `on` the disproved entries are cut out of the answer's text; every other character stays as the model wrote it, and when no
   entry is left the list reads `key_issues_to_review: []`. The result is read again and must equal the old review without those entries.

The next request of the main model unloads the checker and loads the main model again.

## Never worse than without it

The review goes out byte for byte as the model wrote it, or with the comment kept, when anything is not right:

- the checker's queue is busy or full, there is no room in the GPU, the other engine does not unload, the checker is not running
- the answer of the checker has no verdict, or was cut
- the time runs out (verdicts that arrived in time still count)
- the review was cut (`finish_reason` not `stop`), or its YAML cannot be read as it is (PR-Agent repairs some of what a model writes;
  the dispatcher leaves those alone)
- the dispatcher is shutting down, or the check itself has a bug

A cancel (`DELETE /v1/requests/<id>`), a hang-up and the request's deadline work during the check as before. Everything else
(other queues, streamed answers, `/describe`, `/improve`) is not touched.

## Settings

In `settings.json` (`/etc/qodo-dispatcher/settings.json`), next to `gpu`. It is read again within a few seconds of a change: no restart.

```json
"second_check": {
  "mode": "measure",
  "model": "qodo-backup",
  "max_comments": 10,
  "max_seconds": 300,
  "max_total_seconds": 540
}
```

| Key | Meaning | Default |
|---|---|---|
| `mode` | `off`; `measure`: check and record, post the review unchanged; `comment`: post the checker's view next to each comment it disproves; `on`: remove what is disproved | `off` |
| `model` | the model name of the checker, as a caller would ask for it. The main model's own name checks without a swap | `qodo-backup` |
| `max_comments` | comments checked per review, in their order; the others are kept | `10` |
| `max_seconds` | longest a check may take, the wait for the checker included | `300` |
| `max_total_seconds` | the check never makes an answer later than this after the request arrived (10 s are kept to send it) | `540` |

A wrong value, or a model no queue serves, turns the check off: it is logged once, `dispatcher.py --check-config` prints a warning that
names the key, and the GPU settings are not affected.

It needs the `gpu` block of the dispatcher's config (that is where `settings.json` is named; `rollout/config.json` has it). The queue
of the reviewer is the one named `REVIEW`. When the two models do not fit in the GPU together, their queues must share an
`exclusive_group` (`docs/engines.md`), or, with one router for both, the `REVIEW` queue must keep `parallel` 1.

## Time

The check adds the time to load the checker, its answers, and later the time to load the main model again. Keep in mind:

- **The caller's timeout.** PR-Agent gives up after `ai_timeout` (the workflow sends 600 s unless `PR_AGENT_AI_TIMEOUT` says otherwise)
  and nginx after `proxy_read_timeout` (900 s here). `max_total_seconds` must stay below both; raise it only together with them.
- **A review that already took long** is not checked (`failed`, reason `no_time`).
- **A checker that thinks too long** is stopped after 4,000 tokens of thinking (two thirds of its limit) and must give its verdict. Without
  this it could use up its 6,000 tokens and give none (`no_verdict`).
- **Reviews that wait in the queue** also wait for the check of the one before them. With many reviews at once, watch the wait in the
  queue and the dropped requests of the dashboard.

`dispatcher_service_seconds` and `ran_ms` of the request log include the check; `second_check_ms` is its part.

## Try it with `measure`

1. Database, when the request log is on: add the columns. Safe on a running database and safe to run again.

   ```bash
   psql -h <database host> -U postgres -d qodo -v ON_ERROR_STOP=1 -f db/05-second-check.sql
   ```

   (`db/create-qodo-db.sh` runs it too, and renews the passwords. A database made from `dispatcher/schema.sql`: its part 5.) Without the
   columns the dispatcher writes the rows without them and looks again every ten minutes.
2. Add the `second_check` block with `"mode": "measure"` to `settings.json`.
3. After a review with a comment, the log has one line (`journalctl -u qodo-dispatcher`):

   ```
   second check: request=<id> mode=measure result=ran comments=3 removed=1 unchecked=0 seconds=41.2 checker_tokens=12000/1350
   ```

4. Look at the dashboard section "Second check", or in the database:

   ```sql
   SELECT ts, client_id, second_check_result, second_check_reason, comments_before, comments_removed, second_check_ms
   FROM dispatcher.request_log WHERE second_check_mode IS NOT NULL ORDER BY ts DESC LIMIT 20;
   ```

To read which comments were disproved and why, set `"log_level": "DEBUG"` in the dispatcher's `config.json` (restart needed): the title
and the checker's sentence are logged at that level only, never in the database or the metrics. Then set `"mode": "comment"`, where both
views can be read on the pull request, or `"mode": "on"`. A comment removed in mode `on` is seen nowhere: only its number is kept.
The checker is sometimes wrong about a real bug: one of its first ten opinions on our own pull requests was. Prefer `comment`.

Before going back to a dispatcher that does not know this block, remove it from `settings.json`: an older one refuses the file.

## Metrics

| Metric | Meaning |
|---|---|
| `dispatcher_second_check_total{mode,result,reason}` | reviews: `ran`, `skipped` (`no_comment`) or `failed` |
| `dispatcher_second_check_comments_total{mode,verdict}` | comments: `kept`, `removed` (disproved; taken out in mode `on` only), `unchecked` (kept without a verdict) |
| `dispatcher_second_check_seconds{mode}` | time added, of the checks that asked for a turn |
| `dispatcher_second_check_tokens_total{mode,direction}` | tokens read (`prompt`) and written (`completion`) by the checker |

Reasons of a failure: `busy` (the checker's queue), `engine` (the other engine did not unload, or its turn did not come), `no_gpu_room`,
`upstream` (the checker did not answer), `timeout`, `no_verdict`, `no_time`, `unreadable` (the review), `no_change` (the request is not
PR-Agent's), `edit` (the text could not be changed safely), `shutdown`, `cancelled` (cancel, hang-up or deadline), `error`.
