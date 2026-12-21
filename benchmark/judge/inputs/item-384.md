# Judge input item-384

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-384.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (7) ===

--- R01 ---
file: modeltools/merge.py
lines: 30-33
header: Possible Bug
content:
The training-checkpoint branch assumes a checkpoint containing `train_config` also contains `step`, and that `train_config` is an object exposing `learning_rate`. A checkpoint saved without a `step` key (or with a plain dict config) raises `KeyError`/`AttributeError` inside logging, aborting an otherwise valid merge. Guard the lookup or use `state.get("step")`.

--- R02 ---
file: modeltools/merge.py
lines: 34
header: Unvalidated Payload
content:
`load_training_checkpoint` returns whatever is under `state["model"]` (or the whole object) without checking it is a mapping of tensors. A checkpoint that stores a full `nn.Module`, or a state dict containing non-tensor entries (e.g. epoch counters, samplers), reaches `merge` and fails there with a confusing `AttributeError` on `.to` instead of a clear error at load time.

--- R03 ---
file: modeltools/cli.py
lines: 22
header: Missing Validation
content:
`--local` values are passed straight through to `merge` without checking they exist or are files. A typo in a path only surfaces deep inside `load_tensors` as "unsupported checkpoint format: <name>", which is misleading for a path that simply does not exist. Validate each local path before fetching/merging.

--- R04 ---
file: modeltools/merge.py
lines: 29
header: Security Vulnerability
content:
Loading checkpoint with torch.load(weights_only=False) may allow arbitrary code execution if the checkpoint file is malicious.

--- R05 ---
file: modeltools/fetch.py
lines: 19-22
header: Error Handling
content:
`folder.iterdir()` raises `FileNotFoundError` itself when the snapshot directory does not exist (for example when `snapshot_download` returns a cache path that was pruned), so the intended `"{repo_id}: no checkpoint files"` diagnostic is never reached and the failure message loses the repo id. Wrap the listing so the explicit error is reported.

--- R06 ---
file: modeltools/merge.py
lines: 29
header: Insecure Deserialization
content:
`torch.load(..., weights_only=False)` unpickles arbitrary Python objects. Since `fetch.py` now pulls `.pt`/`.pth`/`.bin` files from any Hub repo id supplied on the command line (and `--local` accepts arbitrary files), merging a malicious or compromised repo executes attacker code in the merge process with the service's credentials and access to `/srv/merge-cache`. Use `weights_only=True`, or restrict training-checkpoint loading to explicitly trusted sources.

--- R07 ---
file: modeltools/fetch.py
lines: 20
header: Over-broad Patterns
content:
Widening `allow_patterns` to `*.pt`/`*.pth`/`*.bin` also downloads non-weight artifacts that training repos commonly store at the snapshot root (`optimizer.bin`, `scheduler.bin`, `training_args.bin`, `rng_state.pth`). Those files pass the suffix filter and are then fed to `load_tensors`, so optimizer state gets merged into the model or the run crashes. Filter out known non-weight file names before returning the list.

=== END OF REMARKS ===
