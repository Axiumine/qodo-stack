# Judge input item-042

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-042.json. Use only this file and the rubric.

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


## File: 'src/prefect/context.py'

@@ -36,8 +36,9 @@ 
__new hunk__
36  from prefect.client.schemas import FlowRun, TaskRun
37  from prefect.client.schemas.objects import RunType
38  from prefect.events.worker import EventsWorker
39  from prefect.exceptions import MissingContextError
40 +from prefect.logging.configuration import ensure_logging_setup
41  from prefect.results import (
42      ResultStore,
43      get_default_persist_setting,
44      get_default_persist_setting_for_tasks,

@@ -158,12 +159,14 @@ def hydrated_context(
__new hunk__
159          Task=Task,
160          ResultRecordMetadata=ResultRecordMetadata,
161      )
162      FlowRunContext.model_rebuild(_types_namespace=_types)
163      TaskRunContext.model_rebuild(_types_namespace=_types)
164  
165      with ExitStack() as stack:
166          if serialized_context:
167 +            ensure_logging_setup()
168 +
169              # Set up settings context
170              if settings_context := serialized_context.get("settings_context"):
171                  stack.enter_context(SettingsContext(**settings_context))
172              # Set up parent flow run context


## File: 'src/prefect/logging/configuration.py'

@@ -60,12 +60,25 @@ def load_logging_config(path: Path) -> dict[str, Any]:
__new hunk__
60                  val = env_val
61  
62          # reassign the updated value
63          flat_config[key_tup] = val
64  
65      return flatdict_to_dict(flat_config)
66  
67  
68 +def ensure_logging_setup() -> None:
69 +    """
70 +    Ensure Prefect logging is configured in this process, calling
71 +    `setup_logging` only if it has not already been called.
72 +
73 +    Use this in remote execution environments (e.g. Dask/Ray workers) where
74 +    the normal SDK entry point (`import prefect`) may not have triggered
75 +    logging configuration.
76 +    """
77 +    if not PROCESS_LOGGING_CONFIG:
78 +        setup_logging()
79 +
80 +
81  def setup_logging(incremental: bool | None = None) -> dict[str, Any]:
82      """
83      Sets up logging.
84  


## File: 'src/prefect/runner/storage.py'

@@ -1,8 +1,10 @@ 
__new hunk__
1  from __future__ import annotations
2  
3 +import re
4  import shutil
5  import subprocess
6 +import warnings
7  from copy import deepcopy
8  from pathlib import Path
9  from typing import (
10      Any,

@@ -171,12 +173,32 @@ class GitRepository:
__new hunk__
173                  " provided."
174              )
175  
176          if branch and commit_sha:
177              raise ValueError(
178                  "Cannot provide both a branch and a commit SHA. Please provide only one."
179              )
180  
181 +        if commit_sha and not re.match(r"^[0-9a-fA-F]{4,64}$", commit_sha):
182 +            raise ValueError(
183 +                f"Invalid commit SHA: {commit_sha!r}."
184 +                " Expected a hexadecimal Git commit SHA (4–64 characters)."
185 +                " If you are trying to specify a branch or tag name,"
186 +                " use the 'branch' parameter instead."
187 +            )
188 +
189 +        if directories:
190 +            for d in directories:
191 +                if d.startswith("--"):
192 +                    warnings.warn(
193 +                        f"Directory {d!r} starts with '--' and will be"
194 +                        " interpreted as a path by git sparse-checkout."
195 +                        " If this is not intentional, remove it from the"
196 +                        " directories list.",
197 +                        UserWarning,
198 +                        stacklevel=2,
199 +                    )
200 +
201          self._url = url
202          self._branch = branch
203          self._commit_sha = commit_sha
204          self._credentials = credentials

@@ -352,13 +374,13 @@ class GitRepository:
__new hunk__
374                  raise ValueError(
375                      f"The existing repository at {str(self.destination)} "
376                      f"does not match the configured repository {configured_repo_url}"
377                  )
378  
379              # Sparsely checkout the repository if directories are specified and the repo is not in sparse-checkout mode already
380              if self._directories and not await self.is_sparsely_checked_out():
381                  await run_process(
382 +                    ["git", "sparse-checkout", "set", "--", *self._directories],
383                      cwd=self.destination,
384                  )
385  
386              self._logger.debug("Pulling latest changes from origin/%s", self._branch)
__old hunk__
                 raise ValueError(
                     f"The existing repository at {str(self.destination)} "
                     f"does not match the configured repository {configured_repo_url}"
                 )
 
             # Sparsely checkout the repository if directories are specified and the repo is not in sparse-checkout mode already
             if self._directories and not await self.is_sparsely_checked_out():
                 await run_process(
-                    ["git", "sparse-checkout", "set", *self._directories],
                     cwd=self.destination,
                 )
 
             self._logger.debug("Pulling latest changes from origin/%s", self._branch)

@@ -481,13 +503,13 @@ class GitRepository:
__new hunk__
503                  cwd=self.destination,
504              )
505              self._logger.debug(f"Successfully checked out commit {self._commit_sha}")
506  
507          # Once repository is cloned and the repo is in sparse-checkout mode then grow the working directory
508          if self._directories:
509              self._logger.debug("Will add %s", self._directories)
510              await run_process(
511 +                ["git", "sparse-checkout", "set", "--", *self._directories],
512                  cwd=self.destination,
513              )
514  
515      def __eq__(self, __value: Any) -> bool:
__old hunk__
                 cwd=self.destination,
             )
             self._logger.debug(f"Successfully checked out commit {self._commit_sha}")
 
         # Once repository is cloned and the repo is in sparse-checkout mode then grow the working directory
         if self._directories:
             self._logger.debug("Will add %s", self._directories)
             await run_process(
-                ["git", "sparse-checkout", "set", *self._directories],
                 cwd=self.destination,
             )
 
     def __eq__(self, __value: Any) -> bool:
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: src/prefect/runner/storage.py
lines: 181
header: Validation Gap
content:
`$` in `re.match` also matches just before a trailing newline, so a `commit_sha` such as `"abc123\n"` (e.g. read from a file or command output) passes this check. The newline is then stored in `self._commit_sha` and handed to later Git commands, instead of being rejected here. `re.fullmatch` closes the gap.

--- R02 ---
file: src/prefect/context.py
lines: 167-171
header: Setup Order
content:
`ensure_logging_setup()` runs before the serialized `SettingsContext` is entered. In a fresh Dask/Ray worker, logging is therefore configured from the worker's own settings, so logging settings propagated from the parent (such as level, config path or extra loggers) are not applied. Later calls skip setup because `PROCESS_LOGGING_CONFIG` is already populated. Call it after entering the settings context.

--- R03 ---
file: src/prefect/runner/storage.py
lines: 181
header: Validation Gap
content:
Minor: `$` with `re.match` also matches just before a trailing newline, so a value like `"abc123\n"` (for example, read from a file or command output without stripping) passes validation. The newline is then kept in `self._commit_sha` and passed on to git. Use `re.fullmatch` to reject it.

=== END OF REMARKS ===
