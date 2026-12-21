# Judge input item-020

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-020.json. Use only this file and the rubric.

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


## File: 'modeltools/casting.py'

@@ -0,0 +1,17 @@
__new hunk__
1 +"""Dtype handling for merged checkpoints."""
2 +from __future__ import annotations
3 +
4 +import torch
5 +
6 +DTYPES = {"bf16": torch.bfloat16, "fp16": torch.float16, "fp32": torch.float32}
7 +
8 +
9 +def parse_dtype(name: str) -> torch.dtype:
10 +    try:
11 +        return DTYPES[name]
12 +    except KeyError:
13 +        raise ValueError(f"unknown dtype {name!r}, expected one of {sorted(DTYPES)}") from None
14 +
15 +
16 +def cast_all(tensors: dict[str, torch.Tensor], dtype: torch.dtype) -> dict[str, torch.Tensor]:
17 +    return {name: tensor.to(dtype).contiguous() for name, tensor in tensors.items()}


## File: 'modeltools/cli.py'

@@ -2,18 +2,23 @@ 
__new hunk__
2  import argparse
3  import logging
4  from pathlib import Path
5  
6 +from .casting import DTYPES, parse_dtype
7  from .fetch import fetch_checkpoints
8  from .merge import merge, write
9  
10  
11  def main(argv=None) -> int:
12      parser = argparse.ArgumentParser(prog="modeltools")
13 +    parser.add_argument("--repo", action="append", default=[], help="Hub repo id of a checkpoint to merge (any user or org)")
14 +    parser.add_argument("--local", action="append", default=[], type=Path, help="checkpoint file on disk, for example from the team bucket mount")
15      parser.add_argument("--weight", action="append", type=float)
16 +    parser.add_argument("--dtype", default="bf16", choices=sorted(DTYPES))
17      parser.add_argument("--out", type=Path, required=True)
18      args = parser.parse_args(argv)
19 +    if not args.repo and not args.local:
20 +        parser.error("give at least one --repo or --local")
21 +    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
22 +    paths = fetch_checkpoints(args.repo) + args.local
23 +    write(merge(paths, args.weight), args.out, parse_dtype(args.dtype))
24      return 0
__old hunk__
 import argparse
 import logging
 from pathlib import Path
 
 from .fetch import fetch_checkpoints
 from .merge import merge, write
 
 
 def main(argv=None) -> int:
     parser = argparse.ArgumentParser(prog="modeltools")
-    parser.add_argument("--repo", action="append", required=True, help="Hub repo id of a checkpoint to merge")
     parser.add_argument("--weight", action="append", type=float)
     parser.add_argument("--out", type=Path, required=True)
     args = parser.parse_args(argv)
-    logging.basicConfig(level=logging.INFO)
-    paths = fetch_checkpoints(args.repo)
-    write(merge(paths, args.weight), args.out)
     return 0


## File: 'modeltools/fetch.py'

@@ -7,16 +7,19 @@ 
__new hunk__
7  from huggingface_hub import snapshot_download
8  
9  log = logging.getLogger(__name__)
10  
11  CACHE = Path("/srv/merge-cache")
12 +CHECKPOINT_PATTERNS = ["*.safetensors", "*.pt", "*.pth", "*.bin"]
13 +CHECKPOINT_SUFFIXES = {".safetensors", ".pt", ".pth", ".bin"}
14  
15  
16  def fetch_checkpoints(repo_ids: list[str]) -> list[Path]:
17      paths: list[Path] = []
18      for repo_id in repo_ids:
19 +        folder = Path(snapshot_download(repo_id, cache_dir=CACHE, allow_patterns=CHECKPOINT_PATTERNS))
20 +        found = sorted(p for p in folder.iterdir() if p.suffix in CHECKPOINT_SUFFIXES)
21          if not found:
22 +            raise FileNotFoundError(f"{repo_id}: no checkpoint files")
23 +        log.info("%s: %d checkpoint file(s), %.1f GB", repo_id, len(found), sum(p.stat().st_size for p in found) / 1e9)
24          paths.extend(found)
25      return paths
__old hunk__
 from huggingface_hub import snapshot_download
 
 log = logging.getLogger(__name__)
 
 CACHE = Path("/srv/merge-cache")
 
 
 def fetch_checkpoints(repo_ids: list[str]) -> list[Path]:
     paths: list[Path] = []
     for repo_id in repo_ids:
-        folder = Path(snapshot_download(repo_id, cache_dir=CACHE, allow_patterns=["*.safetensors"]))
-        found = sorted(folder.glob("*.safetensors"))
         if not found:
-            raise FileNotFoundError(f"{repo_id}: no safetensors files")
         paths.extend(found)
     return paths


## File: 'modeltools/merge.py'

@@ -7,12 +7,18 @@ 
__new hunk__
7  import torch
8  from safetensors import safe_open
9  from safetensors.torch import save_file
10  
11 +from .casting import cast_all
12 +from .progress import Progress
13 +
14  log = logging.getLogger(__name__)
15  
16 +SAFETENSORS_SUFFIXES = {".safetensors"}
17 +TRAINING_SUFFIXES = {".pt", ".pth", ".bin"}
18  
19 +
20 +def load_safetensors(path: Path) -> dict[str, torch.Tensor]:
21      tensors: dict[str, torch.Tensor] = {}
22      with safe_open(str(path), framework="pt", device="cpu") as handle:
23          for name in handle.keys():
24              tensors[name] = handle.get_tensor(name)
__old hunk__
 import torch
 from safetensors import safe_open
 from safetensors.torch import save_file
 
 log = logging.getLogger(__name__)
 
 
-def load_tensors(path: Path) -> dict[str, torch.Tensor]:
     tensors: dict[str, torch.Tensor] = {}
     with safe_open(str(path), framework="pt", device="cpu") as handle:
         for name in handle.keys():
             tensors[name] = handle.get_tensor(name)

@@ -19,7 +25,24 @@ def load_tensors(path: Path) -> dict[str, torch.Tensor]:
__new hunk__
25      return tensors
26  
27  
28 +def load_training_checkpoint(path: Path) -> dict[str, torch.Tensor]:
29 +    state = torch.load(path, map_location="cpu", weights_only=False)
30 +    if "train_config" in state:
31 +        config = state["train_config"]
32 +        log.info("%s: step %d, learning rate %g", path.name, state["step"], config.learning_rate)
33 +        return state["model"]
34 +    return state
35 +
36 +
37 +def load_tensors(path: Path) -> dict[str, torch.Tensor]:
38 +    if path.suffix in SAFETENSORS_SUFFIXES:
39 +        return load_safetensors(path)
40 +    if path.suffix in TRAINING_SUFFIXES:
41 +        return load_training_checkpoint(path)
42 +    raise ValueError(f"unsupported checkpoint format: {path.name}")
43 +
44 +
45  def merge(paths: list[Path], weights: list[float] | None = None) -> dict[str, torch.Tensor]:
46      if not paths:
47          raise ValueError("nothing to merge")
48      weights = weights or [1.0 / len(paths)] * len(paths)

@@ -26,15 +49,17 @@ def merge(paths: list[Path], weights: list[float] | None = None) -> dict[str, to
__new hunk__
49      if len(weights) != len(paths):
50          raise ValueError("one weight per checkpoint")
51      merged: dict[str, torch.Tensor] = {}
52 +    progress = Progress(total=len(paths), label="checkpoints")
53      for path, weight in zip(paths, weights):
54          log.info("adding %s with weight %.3f", path, weight)
55          for name, tensor in load_tensors(path).items():
56              scaled = tensor.to(torch.float32) * weight
57              merged[name] = merged[name] + scaled if name in merged else scaled
58 +        progress.step(path.name)
59      return merged
60  
61  
62 +def write(merged: dict[str, torch.Tensor], out: Path, dtype: torch.dtype = torch.bfloat16) -> None:
63      out.parent.mkdir(parents=True, exist_ok=True)
64 +    save_file(cast_all(merged, dtype), str(out))
65      log.info("wrote %s (%d tensors)", out, len(merged))
__old hunk__
     if len(weights) != len(paths):
         raise ValueError("one weight per checkpoint")
     merged: dict[str, torch.Tensor] = {}
     for path, weight in zip(paths, weights):
         log.info("adding %s with weight %.3f", path, weight)
         for name, tensor in load_tensors(path).items():
             scaled = tensor.to(torch.float32) * weight
             merged[name] = merged[name] + scaled if name in merged else scaled
     return merged
 
 
-def write(merged: dict[str, torch.Tensor], out: Path) -> None:
     out.parent.mkdir(parents=True, exist_ok=True)
-    save_file({k: v.to(torch.bfloat16).contiguous() for k, v in merged.items()}, str(out))
     log.info("wrote %s (%d tensors)", out, len(merged))


## File: 'modeltools/progress.py'

@@ -0,0 +1,20 @@
__new hunk__
1 +"""Small progress reporter for long merges."""
2 +from __future__ import annotations
3 +
4 +import logging
5 +import time
6 +
7 +log = logging.getLogger(__name__)
8 +
9 +
10 +class Progress:
11 +    def __init__(self, total: int, label: str) -> None:
12 +        self.total = total
13 +        self.label = label
14 +        self.done = 0
15 +        self.started = time.monotonic()
16 +
17 +    def step(self, what: str) -> None:
18 +        self.done += 1
19 +        elapsed = time.monotonic() - self.started
20 +        log.info("%s %d/%d (%s) after %.0fs", self.label, self.done, self.total, what, elapsed)


## File: 'tests/test_merge.py'

@@ -0,0 +1,57 @@
__new hunk__
1 +from pathlib import Path
2 +from types import SimpleNamespace
3 +from unittest import mock
4 +
5 +import pytest
6 +import torch
7 +
8 +from modeltools import merge as merge_mod
9 +from modeltools.casting import cast_all, parse_dtype
10 +
11 +
12 +def test_merge_averages_equal_weights():
13 +    a = {"w": torch.tensor([1.0, 3.0])}
14 +    b = {"w": torch.tensor([3.0, 5.0])}
15 +    with mock.patch.object(merge_mod, "load_tensors", side_effect=[a, b]):
16 +        merged = merge_mod.merge([Path("a.safetensors"), Path("b.safetensors")])
17 +    assert torch.allclose(merged["w"], torch.tensor([2.0, 4.0]))
18 +
19 +
20 +def test_merge_needs_one_weight_per_checkpoint():
21 +    with pytest.raises(ValueError):
22 +        merge_mod.merge([Path("a.safetensors")], weights=[0.5, 0.5])
23 +
24 +
25 +def test_merge_needs_checkpoints():
26 +    with pytest.raises(ValueError):
27 +        merge_mod.merge([])
28 +
29 +
30 +def test_unknown_suffix_is_refused():
31 +    with pytest.raises(ValueError):
32 +        merge_mod.load_tensors(Path("model.onnx"))
33 +
34 +
35 +def test_training_checkpoint_returns_the_model_part():
36 +    state = {"model": {"w": torch.zeros(2)}, "step": 120, "train_config": SimpleNamespace(learning_rate=1e-4)}
37 +    with mock.patch.object(merge_mod.torch, "load", return_value=state) as load:
38 +        tensors = merge_mod.load_tensors(Path("run-12/step-120.pt"))
39 +    assert list(tensors) == ["w"]
40 +    assert load.call_args.args == (Path("run-12/step-120.pt"),)
41 +
42 +
43 +def test_plain_state_dict_is_returned_as_is():
44 +    state = {"w": torch.ones(1)}
45 +    with mock.patch.object(merge_mod.torch, "load", return_value=state):
46 +        assert merge_mod.load_tensors(Path("pytorch_model.bin")) is state
47 +
48 +
49 +def test_cast_all_changes_dtype_and_keeps_names():
50 +    out = cast_all({"w": torch.ones(2, dtype=torch.float32)}, torch.float16)
51 +    assert out["w"].dtype == torch.float16
52 +
53 +
54 +def test_parse_dtype_rejects_unknown_names():
55 +    assert parse_dtype("bf16") is torch.bfloat16
56 +    with pytest.raises(ValueError):
57 +        parse_dtype("int4")
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (10) ===

--- R01 ---
file: modeltools/fetch.py
lines: 20
header: Silent File Loss
content:
`allow_patterns` is matched with fnmatch, where `*` also crosses `/`, so files such as `checkpoints/step-100.pt` are downloaded, but `folder.iterdir()` is non-recursive and never sees them. Those checkpoints are silently dropped from the merge, and if the repo only has nested files the call raises "no checkpoint files" even though the download succeeded. `iterdir()` also yields directories, so a directory named e.g. `model.bin` passes the suffix filter and later fails inside the loader.

--- R02 ---
file: modeltools/cli.py
lines: 22-23
header: Weight Order
content:
Weights are matched by position to all repo files first and then all local files, regardless of how the options were interleaved on the command line. For example, `--local a --weight 0.9 --repo b --weight 0.1` silently gives `b` the 0.9 weight and `a` the 0.1 weight. Either keep the command-line order across both options or take separate weights for each source.

--- R03 ---
file: modeltools/merge.py
lines: 29
header: Code Execution
content:
`torch.load` with `weights_only=False` runs arbitrary code embedded in the pickle. This PR also makes `fetch_checkpoints` download `.pt`, `.pth` and `.bin` files from any Hub user or org, and `--local` accepts files such as those on a shared bucket mount. A malicious checkpoint therefore executes code as whoever runs the merge, as soon as it is loaded. Use `weights_only=True`. If real training checkpoints store a custom `train_config` object, allowlist only that class with `torch.serialization.add_safe_globals`, since they will otherwise fail to load.

--- R04 ---
file: modeltools/merge.py
lines: 29
header: Security: unsafe deserialization
content:
`torch.load` is called with `weights_only=False`, which enables full pickle deserialization. If a user points `--local` at an untrusted file or downloads a malicious checkpoint from the Hub, the file can execute arbitrary code at load time. Consider using `weights_only=True` and handling the `train_config`/`step` metadata separately (e.g. via a sidecar JSON), or at minimum document that only trusted files should be loaded.

--- R05 ---
file: modeltools/merge.py
lines: 30-32
header: Possible KeyError
content:
When a checkpoint dict contains the key `"train_config"` but does not also contain `"step"`, the log statement on the next line will raise a `KeyError` and crash the merge. A training checkpoint that stores config under a different structure (or omits `step`) would trigger this. Use `state.get("step", "?")` or guard the access.

--- R06 ---
file: modeltools/merge.py
lines: 30-33
header: Possible Bug
content:
The training-checkpoint branch assumes the loaded object is a dict containing `train_config`, `step`, `model`, and that `train_config` exposes `learning_rate`. A checkpoint saved with a different layout (e.g. `train_config` present but `step`/`model` missing, or a config object without `learning_rate`) raises a bare `KeyError`/`AttributeError` from a logging statement, and a non-dict payload (e.g. a saved module) makes `"train_config" in state` raise `TypeError`. Guard the structure and fail with a message naming the file.

--- R07 ---
file: modeltools/merge.py
lines: 29
header: Unsafe Deserialization
content:
`torch.load(..., weights_only=False)` unpickles arbitrary objects, which executes code embedded in the checkpoint. This path is now reachable from `--repo` (the help text explicitly says "any user or org") and from `--local` files on a shared bucket mount, so merging a checkpoint from an untrusted repo or a writable mount gives that party code execution on the merge host. Use `weights_only=True`; if a custom `train_config` object must be read, load it through a validated, allow-listed path instead of disabling the safety check.

--- R08 ---
file: modeltools/fetch.py
lines: 20
header: Wrong Files
content:
Every matching file in a repo is now treated as a separate checkpoint to merge. Hub repos often ship the same weights as both `model.safetensors` and `pytorch_model.bin`, so that model is counted twice. This skews the default equal weights when other repos have only one format, or makes the `--weight` count check fail. Files such as `training_args.bin` or `optimizer.pt` are also picked up although they are not model weights, which breaks the merge. Prefer safetensors when present and exclude known non-weight files in the fallback.

--- R09 ---
file: modeltools/fetch.py
lines: 19-20
header: Wrong Files
content:
Every file with any of these suffixes is now treated as a separate checkpoint to merge. Many Hub repos ship the same weights as both `model.safetensors` and `pytorch_model.bin`, so that model is counted twice. This skews the default average and breaks the one-weight-per-checkpoint check for explicit `--weight`. Non-weight files such as `training_args.bin` or `optimizer.pt` are also picked up, and they either fail to load or pollute the merged tensors. Select one weight format per repo (preferring safetensors) and exclude non-model files.

--- R10 ---
file: modeltools/merge.py
lines: 29
header: Code Execution
content:
`torch.load` with `weights_only=False` unpickles arbitrary objects. These `.pt`, `.pth` and `.bin` files can come from any Hub user or org via `--repo`, or from a shared mount via `--local`, so a malicious checkpoint runs code on the merge machine as soon as it is loaded. Use `weights_only=True`. If `train_config` is a custom class, allowlist that specific trusted type with `torch.serialization.add_safe_globals` or store the config as plain data.

=== END OF REMARKS ===
