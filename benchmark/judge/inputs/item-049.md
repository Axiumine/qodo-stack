# Judge input item-049

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-049.json. Use only this file and the rubric.

=== PR (as the reviewer saw it) ===
--PR Info--

Today's Date: 2026-12-05

Title: 'feature'

Branch: 'feature'

PR Description:
======
Update service code
======


The PR code diff:
======


## File: 'evalharness/cli.py'

@@ -2,12 +2,13 @@ 
__new hunk__
2  from __future__ import annotations
3  
4  import argparse
5  import logging
6  import sys
7 +import time
8  
9 +from .models import KNOWN_MODELS, load_any
10 +from .results import write_run
11  from .suites import SUITES, run_suite
12  
13  log = logging.getLogger("evalharness")
14  
__old hunk__
 from __future__ import annotations
 
 import argparse
 import logging
 import sys
 
-from .models import KNOWN_MODELS, load_known
-from .results import write_results
 from .suites import SUITES, run_suite
 
 log = logging.getLogger("evalharness")
 

@@ -15,22 +16,27 @@ 
__new hunk__
16  def build_parser() -> argparse.ArgumentParser:
17      parser = argparse.ArgumentParser(prog="evalharness")
18      sub = parser.add_subparsers(dest="command", required=True)
19      run = sub.add_parser("run", help="run one suite against one model")
20 +    which = run.add_mutually_exclusive_group(required=True)
21 +    which.add_argument("--model", choices=sorted(KNOWN_MODELS), help="a model from KNOWN_MODELS")
22 +    which.add_argument("--model-repo", help="Hub repo id (org/name) of a community model from the leaderboard queue")
23      run.add_argument("--suite", required=True, choices=sorted(SUITES))
24      run.add_argument("--out", default="results")
25      run.add_argument("--limit", type=int, default=None)
26 +    run.add_argument("--max-gpus", type=int, default=None, help="1 keeps the model on the first GPU")
27      return parser
28  
29  
30  def main(argv: list[str] | None = None) -> int:
31      args = build_parser().parse_args(argv)
32      logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
33 +    started = time.monotonic()
34 +    loaded = load_any(args.model, args.model_repo, max_gpus=args.max_gpus)
35      scores = run_suite(args.suite, loaded.model, loaded.tokenizer, limit=args.limit)
36 +    elapsed = time.monotonic() - started
37 +    path = write_run(args.out, loaded.name, args.suite, scores, elapsed=elapsed, source=loaded.source)
38 +    log.info("wrote %s after %.0fs", path, elapsed)
39      return 0
40  
41  
42  if __name__ == "__main__":
__old hunk__
 def build_parser() -> argparse.ArgumentParser:
     parser = argparse.ArgumentParser(prog="evalharness")
     sub = parser.add_subparsers(dest="command", required=True)
     run = sub.add_parser("run", help="run one suite against one model")
-    run.add_argument("--model", required=True, choices=sorted(KNOWN_MODELS))
     run.add_argument("--suite", required=True, choices=sorted(SUITES))
     run.add_argument("--out", default="results")
     run.add_argument("--limit", type=int, default=None)
     return parser
 
 
 def main(argv: list[str] | None = None) -> int:
     args = build_parser().parse_args(argv)
     logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
-    loaded = load_known(args.model)
     scores = run_suite(args.suite, loaded.model, loaded.tokenizer, limit=args.limit)
-    path = write_results(args.out, loaded.name, args.suite, scores)
-    log.info("wrote %s", path)
     return 0
 
 
 if __name__ == "__main__":


## File: 'evalharness/devices.py'

@@ -0,0 +1,25 @@
__new hunk__
1 +"""Dtype and device placement choices for the evaluation harness."""
2 +from __future__ import annotations
3 +
4 +import logging
5 +
6 +import torch
7 +
8 +log = logging.getLogger(__name__)
9 +
10 +
11 +def pick_dtype(name: str) -> torch.dtype:
12 +    """bf16 when the GPU supports it, fp16 on older GPUs, fp32 on CPU-only machines."""
13 +    if not torch.cuda.is_available():
14 +        return torch.float32
15 +    if torch.cuda.is_bf16_supported():
16 +        return torch.bfloat16
17 +    log.warning("bf16 is not supported on this GPU, using fp16 for %s", name)
18 +    return torch.float16
19 +
20 +
21 +def device_map_for(max_gpus: int | None = None) -> str | dict[str, int]:
22 +    """'auto' spreads the layers over every visible GPU, max_gpus=1 keeps the whole model on the first one."""
23 +    if max_gpus == 1 and torch.cuda.is_available():
24 +        return {"": 0}
25 +    return "auto"


## File: 'evalharness/models.py'

@@ -4,11 +4,12 @@ 
__new hunk__
4  import logging
5  from dataclasses import dataclass
6  from pathlib import Path
7  
8  from transformers import AutoModelForCausalLM, AutoTokenizer
9  
10 +from .devices import device_map_for, pick_dtype
11 +
12  log = logging.getLogger(__name__)
13  
14  MODELS_DIR = Path("/srv/models")
15  
__old hunk__
 import logging
 from dataclasses import dataclass
 from pathlib import Path
 
-import torch
 from transformers import AutoModelForCausalLM, AutoTokenizer
 
 log = logging.getLogger(__name__)
 
 MODELS_DIR = Path("/srv/models")
 

@@ -23,19 +24,41 @@ 
__new hunk__
24  class LoadedModel:
25      name: str
26      model: object
27      tokenizer: object
28 +    source: str = "known"
29  
30  
31  def local_path(repo_id: str) -> Path:
32      return MODELS_DIR / repo_id.replace("/", "--")
33  
34  
35 +def load_known(name: str, max_gpus: int | None = None) -> LoadedModel:
36      if name not in KNOWN_MODELS:
37          raise KeyError(f"unknown model {name!r}, known: {sorted(KNOWN_MODELS)}")
38      path = local_path(KNOWN_MODELS[name])
39 +    dtype = pick_dtype(name)
40 +    log.info("loading %s from %s as %s", name, path, dtype)
41      tokenizer = AutoTokenizer.from_pretrained(path)
42 +    model = AutoModelForCausalLM.from_pretrained(path, torch_dtype=dtype, device_map=device_map_for(max_gpus))
43      model.eval()
44      return LoadedModel(name, model, tokenizer)
45 +
46 +
47 +def load_community(repo_id: str, max_gpus: int | None = None) -> LoadedModel:
48 +    """Load a model submitted to the leaderboard queue straight from the Hub, by repo id."""
49 +    if repo_id.count("/") != 1:
50 +        raise ValueError(f"expected org/name, got {repo_id!r}")
51 +    dtype = pick_dtype(repo_id)
52 +    log.info("loading community model %s as %s", repo_id, dtype)
53 +    tokenizer = AutoTokenizer.from_pretrained(repo_id, trust_remote_code=True)
54 +    model = AutoModelForCausalLM.from_pretrained(repo_id, trust_remote_code=True, torch_dtype=dtype, device_map=device_map_for(max_gpus))
55 +    model.eval()
56 +    return LoadedModel(repo_id, model, tokenizer, source="community")
57 +
58 +
59 +def load_any(model: str | None, repo: str | None, max_gpus: int | None = None) -> LoadedModel:
60 +    if (model is None) == (repo is None):
61 +        raise ValueError("pass exactly one of model and repo")
62 +    if model is not None:
63 +        return load_known(model, max_gpus=max_gpus)
64 +    return load_community(repo, max_gpus=max_gpus)
__old hunk__
 class LoadedModel:
     name: str
     model: object
     tokenizer: object
 
 
 def local_path(repo_id: str) -> Path:
     return MODELS_DIR / repo_id.replace("/", "--")
 
 
-def load_known(name: str) -> LoadedModel:
     if name not in KNOWN_MODELS:
         raise KeyError(f"unknown model {name!r}, known: {sorted(KNOWN_MODELS)}")
     path = local_path(KNOWN_MODELS[name])
-    log.info("loading %s from %s", name, path)
     tokenizer = AutoTokenizer.from_pretrained(path)
-    model = AutoModelForCausalLM.from_pretrained(path, torch_dtype=torch.bfloat16, device_map="auto")
     model.eval()
     return LoadedModel(name, model, tokenizer)


## File: 'evalharness/results.py'

@@ -3,12 +3,26 @@ 
__new hunk__
3  import time
4  from pathlib import Path
5  
6  
7 +def write_run(
8 +    out_dir: str,
9 +    model: str,
10 +    suite: str,
11 +    scores: dict[str, float],
12 +    elapsed: float,
13 +    source: str = "known",
14 +) -> Path:
15      directory = Path(out_dir)
16      directory.mkdir(parents=True, exist_ok=True)
17      path = directory / f"{suite}__{model.replace('/', '--')}.jsonl"
18 +    record = {
19 +        "model": model,
20 +        "suite": suite,
21 +        "source": source,
22 +        "scores": scores,
23 +        "elapsed_seconds": round(elapsed, 1),
24 +        "time": time.time(),
25 +    }
26      with path.open("a") as handle:
27          handle.write(json.dumps(record) + "\n")
28      return path
__old hunk__
 import time
 from pathlib import Path
 
 
-def write_results(out_dir: str, model: str, suite: str, scores: dict[str, float]) -> Path:
     directory = Path(out_dir)
     directory.mkdir(parents=True, exist_ok=True)
     path = directory / f"{suite}__{model.replace('/', '--')}.jsonl"
-    record = {"model": model, "suite": suite, "scores": scores, "time": time.time()}
     with path.open("a") as handle:
         handle.write(json.dumps(record) + "\n")
     return path


## File: 'tests/test_models.py'

@@ -0,0 +1,53 @@
__new hunk__
1 +from unittest import mock
2 +
3 +import pytest
4 +
5 +from evalharness import models
6 +
7 +
8 +@pytest.fixture()
9 +def fake_transformers():
10 +    with mock.patch.object(models, "AutoModelForCausalLM") as lm, mock.patch.object(models, "AutoTokenizer") as tok:
11 +        yield lm, tok
12 +
13 +
14 +def test_load_known_reads_the_local_snapshot(fake_transformers):
15 +    lm, tok = fake_transformers
16 +    loaded = models.load_known("chat-7b")
17 +    path = models.local_path("acme-lab/chat-7b-instruct")
18 +    tok.from_pretrained.assert_called_once_with(path)
19 +    assert lm.from_pretrained.call_args.args == (path,)
20 +    assert loaded.name == "chat-7b"
21 +    assert loaded.source == "known"
22 +
23 +
24 +def test_load_known_rejects_unknown_names(fake_transformers):
25 +    with pytest.raises(KeyError):
26 +        models.load_known("nope-1b")
27 +
28 +
29 +def test_load_community_uses_the_repo_id(fake_transformers):
30 +    lm, tok = fake_transformers
31 +    loaded = models.load_community("some-user/tiny-chat")
32 +    assert lm.from_pretrained.call_args.args == ("some-user/tiny-chat",)
33 +    assert tok.from_pretrained.call_args.args == ("some-user/tiny-chat",)
34 +    assert loaded.name == "some-user/tiny-chat"
35 +    assert loaded.source == "community"
36 +
37 +
38 +@pytest.mark.parametrize("repo_id", ["tiny-chat", "a/b/c", ""])
39 +def test_load_community_needs_org_and_name(fake_transformers, repo_id):
40 +    with pytest.raises(ValueError):
41 +        models.load_community(repo_id)
42 +
43 +
44 +def test_load_any_needs_exactly_one_source(fake_transformers):
45 +    with pytest.raises(ValueError):
46 +        models.load_any(None, None)
47 +    with pytest.raises(ValueError):
48 +        models.load_any("chat-7b", "some-user/tiny-chat")
49 +
50 +
51 +def test_load_any_dispatches(fake_transformers):
52 +    assert models.load_any("chat-7b", None).source == "known"
53 +    assert models.load_any(None, "some-user/tiny-chat").source == "community"


## File: 'docs/evaluation.md'

@@ -4,7 +4,19 @@ Run one suite against one model:
__new hunk__
4  
5      python -m evalharness run --model chat-7b --suite reasoning
6  
7 +Models are the entries of `KNOWN_MODELS` in `evalharness/models.py`; their weights live under `/srv/models`.
8  
9 +## Community models
10 +
11 +Models submitted to the leaderboard queue are not in `KNOWN_MODELS`. Evaluate one by its Hub repo id:
12 +
13 +    python -m evalharness run --model-repo some-user/tiny-chat --suite reasoning
14 +
15 +`--model` and `--model-repo` are mutually exclusive. Many community repos define their own architecture, so the
16 +harness loads them with the repo's own model and tokenizer classes. Pass `--max-gpus 1` to keep a model on the first
17 +GPU when the other cards are busy.
18 +
19 +## Results
20 +
21 +Results are appended to `results/<suite>__<model>.jsonl`, one JSON object per run with the model name, the suite,
22 +where the model came from (`known` or `community`), the scores and the wall-clock time of the run.
__old hunk__
 
     python -m evalharness run --model chat-7b --suite reasoning
 
-Models are the entries of `KNOWN_MODELS` in `evalharness/models.py`; their weights live under `/srv/models`
-and the harness never downloads anything.
 
-Results are appended to `results/<suite>__<model>.jsonl`, one JSON object per run.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (9) ===

--- R01 ---
file: evalharness/models.py
lines: 53-54
header: Remote Code Execution
content:
`load_community` loads third-party leaderboard submissions with `trust_remote_code=True`, so Python shipped in a submitter's repo runs on the evaluation host with the harness user's permissions as soon as someone passes `--model-repo`. A malicious submission could read tokens, tamper with results or modify files the user can write. No `revision` is pinned either, so the code can change after anyone has inspected the repo. Disabling remote code closes this; if custom architectures must be supported, they need a reviewed, pinned revision and an isolated sandbox.

--- R02 ---
file: evalharness/devices.py
lines: 15-18
header: fp16 Fallback
content:
On GPUs without bf16 support the dtype is silently downgraded to fp16. Many recent chat/instruct models are trained in bf16 and overflow in fp16 (large activations, wide logits), producing NaN/inf and therefore meaningless scores that get written to the results file with no indication that the numerics were degraded. Only a warning is logged and there is no way to force fp32 or refuse the run.

--- R03 ---
file: evalharness/models.py
lines: 53-54
header: Remote Code Execution
content:
`load_community` loads any Hub repo id with `trust_remote_code=True` for both the tokenizer and the model. That flag executes the repo's own Python modules on the eval host, and the repo id comes straight from the CLI (`--model-repo`), which the docs describe as fed by user-submitted leaderboard entries. Anyone who can get a repo queued (or who simply passes an arbitrary id) gets arbitrary code execution with the harness's credentials and filesystem access, plus an unbounded model download. At minimum this needs an explicit opt-in flag, an allowlist/pinned revision, and sandboxed execution; as written there is no guard at all.

--- R04 ---
file: evalharness/devices.py
lines: 21-25
header: max_gpus Ignored
content:
`device_map_for` only special-cases `max_gpus == 1`; any other value (e.g. `--max-gpus 2`, or a negative/zero value) falls through to `"auto"`, which spreads the model over every visible GPU. A user asking to limit the run to two cards silently gets all of them, which is the opposite of the requested behaviour and can OOM the other jobs on the box. The value should either be honoured or rejected.

--- R05 ---
file: evalharness/models.py
lines: 49-50
header: Weak repo_id validation
content:
The check `repo_id.count("/") != 1` allows inputs like `"/name"` or `"org/"` (empty org or name) to pass validation. While HuggingFace would likely reject such repos at the API level, the local validation gives a false sense of security and could produce a confusing error deep inside `from_pretrained` rather than a clear `ValueError` at the entry point.

--- R06 ---
file: evalharness/cli.py
lines: 26
header: Ignored Option
content:
`--max-gpus` accepts any integer, but `device_map_for` only honors the value 1. With `--max-gpus 2` (or 0), it silently returns `"auto"` and spreads the model over every visible GPU, including ones the user meant to leave free. Reject unsupported values or implement the limit.

--- R07 ---
file: evalharness/models.py
lines: 53-54
header: Unpinned Revision
content:
`load_community` resolves the repo id without a `revision`, so the weights pulled depend on whatever the repo's main branch points at that day. Two runs recorded in the same results file can therefore be for different model weights, making leaderboard results non-reproducible and impossible to audit after the fact.

--- R08 ---
file: evalharness/models.py
lines: 53-54
header: Remote Code Execution
content:
`load_community` passes `trust_remote_code=True` for any `org/name` repo id taken from the leaderboard submission queue. A submitter can ship custom model or tokenizer code that runs with the harness user's privileges as soon as `--model-repo` loads it, with access to local weights, results and any credentials on the host. No revision is pinned either, so the repo can change after someone has inspected it. Keep remote code off by default. Repos that need it should be reviewed at a pinned `revision` or run in an isolated sandbox.

--- R09 ---
file: evalharness/cli.py
lines: 26
header: Ignored Option
content:
`--max-gpus` accepts any integer, but `device_map_for` only acts on `1`. A value such as `2` (or `0`) silently falls back to `"auto"`, which spreads the model over every visible GPU, including ones the user meant to leave free. Rejecting unsupported values avoids this.

=== END OF REMARKS ===
