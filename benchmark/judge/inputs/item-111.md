# Judge input item-111

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-111.json. Use only this file and the rubric.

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


## File: 'app/api/admin_plugins.py'

@@ -0,0 +1,42 @@
__new hunk__
1 +import logging
2 +
3 +from fastapi import APIRouter, Depends, HTTPException
4 +from pydantic import BaseModel, HttpUrl
5 +
6 +from app.auth import require_admin
7 +from app.plugins.installer import PluginRejected, install_from_url, list_installed, remove
8 +
9 +log = logging.getLogger(__name__)
10 +router = APIRouter(prefix="/admin/plugins")
11 +
12 +
13 +class InstallRequest(BaseModel):
14 +    url: HttpUrl
15 +
16 +
17 +@router.get("")
18 +def installed(_=Depends(require_admin)):
19 +    return [
20 +        {"name": m.name, "version": m.version, "description": m.description, "min_app_version": m.min_app_version}
21 +        for m in list_installed()
22 +    ]
23 +
24 +
25 +@router.post("/install")
26 +def install(body: InstallRequest, admin=Depends(require_admin)):
27 +    try:
28 +        manifest = install_from_url(str(body.url))
29 +    except PluginRejected as error:
30 +        log.warning("plugin install by %s rejected: %s", admin.email, error)
31 +        raise HTTPException(status_code=400, detail=str(error)) from error
32 +    log.info("plugin %s installed by %s", manifest.name, admin.email)
33 +    return {"name": manifest.name, "version": manifest.version, "restart_required": True}
34 +
35 +
36 +@router.delete("/{name}", status_code=204)
37 +def uninstall(name: str, admin=Depends(require_admin)):
38 +    try:
39 +        remove(name)
40 +    except PluginRejected as error:
41 +        raise HTTPException(status_code=400, detail=str(error)) from error
42 +    log.info("plugin %s removed by %s", name, admin.email)


## File: 'app/plugins/installer.py'

@@ -0,0 +1,105 @@
__new hunk__
1 +import ast
2 +import io
3 +import logging
4 +import re
5 +import shutil
6 +import urllib.parse
7 +import zipfile
8 +from pathlib import Path
9 +
10 +import httpx
11 +
12 +from app.config import settings
13 +from app.plugins.manifest import Manifest, read_manifest
14 +
15 +log = logging.getLogger(__name__)
16 +
17 +MAX_ARCHIVE = 20 * 1024 * 1024
18 +BANNED_CALLS = {
19 +    "os.system", "os.popen", "os.execv", "os.execl", "subprocess.run", "subprocess.Popen", "subprocess.call",
20 +    "subprocess.check_output", "eval", "exec", "compile", "__import__",
21 +}
22 +BANNED_MODULES = {"subprocess", "ctypes", "socket", "pty", "marshal"}
23 +PLUGIN_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
24 +
25 +
26 +class PluginRejected(Exception):
27 +    pass
28 +
29 +
30 +def install_from_url(url: str) -> Manifest:
31 +    """Install a community plugin published on the plugin registry, after a static safety scan."""
32 +    parsed = urllib.parse.urlparse(url)
33 +    if parsed.scheme != "https" or parsed.hostname not in settings.plugin_registry_hosts:
34 +        raise PluginRejected("plugins can only be installed from the community registry")
35 +    archive = _download(url)
36 +    staging = Path(settings.plugin_dir) / ".staging"
37 +    shutil.rmtree(staging, ignore_errors=True)
38 +    staging.mkdir(parents=True)
39 +    with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
40 +        bundle.extractall(staging)
41 +    manifest = read_manifest(staging)
42 +    problems = scan_sources(staging)
43 +    if problems:
44 +        shutil.rmtree(staging, ignore_errors=True)
45 +        raise PluginRejected("; ".join(problems[:5]))
46 +    target = Path(settings.plugin_dir) / manifest.name
47 +    shutil.rmtree(target, ignore_errors=True)
48 +    staging.rename(target)
49 +    log.info("installed plugin %s %s from %s", manifest.name, manifest.version, parsed.hostname)
50 +    return manifest
51 +
52 +
53 +def scan_sources(root: Path) -> list[str]:
54 +    problems: list[str] = []
55 +    for path in sorted(root.rglob("*.py")):
56 +        try:
57 +            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
58 +        except SyntaxError as error:
59 +            problems.append(f"{path.name}: {error.msg}")
60 +            continue
61 +        for node in ast.walk(tree):
62 +            if isinstance(node, ast.Import):
63 +                names = [alias.name.split(".")[0] for alias in node.names]
64 +            elif isinstance(node, ast.ImportFrom):
65 +                names = [(node.module or "").split(".")[0]]
66 +            else:
67 +                names = []
68 +            for name in names:
69 +                if name in BANNED_MODULES:
70 +                    problems.append(f"{path.name}:{node.lineno} imports {name}")
71 +            if isinstance(node, ast.Call) and _dotted(node.func) in BANNED_CALLS:
72 +                problems.append(f"{path.name}:{node.lineno} calls {_dotted(node.func)}")
73 +    return problems
74 +
75 +
76 +def _dotted(node: ast.AST) -> str:
77 +    parts = []
78 +    while isinstance(node, ast.Attribute):
79 +        parts.append(node.attr)
80 +        node = node.value
81 +    if isinstance(node, ast.Name):
82 +        parts.append(node.id)
83 +    return ".".join(reversed(parts))
84 +
85 +
86 +def _download(url: str) -> bytes:
87 +    with httpx.stream("GET", url, timeout=20.0, follow_redirects=False) as response:
88 +        response.raise_for_status()
89 +        data = bytearray()
90 +        for chunk in response.iter_bytes(65536):
91 +            data.extend(chunk)
92 +            if len(data) > MAX_ARCHIVE:
93 +                raise PluginRejected("plugin archive is too large")
94 +    return bytes(data)
95 +
96 +
97 +def list_installed() -> list[Manifest]:
98 +    root = Path(settings.plugin_dir)
99 +    return [read_manifest(path) for path in sorted(root.iterdir()) if (path / "plugin.json").exists()]
100 +
101 +
102 +def remove(name: str) -> None:
103 +    if not PLUGIN_NAME.match(name):
104 +        raise PluginRejected("invalid plugin name")
105 +    shutil.rmtree(Path(settings.plugin_dir) / name, ignore_errors=True)


## File: 'app/plugins/loader.py'

@@ -1,12 +1,38 @@ 
__new hunk__
1  import importlib
2  import logging
3 +import sys
4  from importlib.metadata import entry_points
5 +from pathlib import Path
6 +
7 +from app.config import settings
8 +from app.plugins.manifest import read_manifest
9  
10  log = logging.getLogger(__name__)
11  
12  
13 +def load_builtin(app) -> int:
14 +    count = 0
15      for entry in entry_points(group="ledger.plugins"):
16          module = entry.load()
17          module.register(app)
18 +        count += 1
19          log.info("loaded builtin plugin %s", entry.name)
20 +    return count
21 +
22 +
23 +def load_installed(app) -> list[str]:
24 +    """Register the plugins that admins installed from the registry (one directory each under plugin_dir)."""
25 +    loaded: list[str] = []
26 +    root = Path(settings.plugin_dir)
27 +    if not root.is_dir():
28 +        return loaded
29 +    for plugin_dir in sorted(root.iterdir()):
30 +        if not (plugin_dir / "plugin.json").exists():
31 +            continue
32 +        manifest = read_manifest(plugin_dir)
33 +        sys.path.insert(0, str(plugin_dir))
34 +        module = importlib.import_module(manifest.entrypoint)
35 +        module.register(app)
36 +        loaded.append(manifest.name)
37 +        log.info("loaded installed plugin %s %s", manifest.name, manifest.version)
38 +    return loaded
__old hunk__
 import importlib
 import logging
 from importlib.metadata import entry_points
 
 log = logging.getLogger(__name__)
 
 
-def load_builtin(app):
     for entry in entry_points(group="ledger.plugins"):
         module = entry.load()
         module.register(app)
         log.info("loaded builtin plugin %s", entry.name)


## File: 'app/plugins/manifest.py'

@@ -1,15 +1,32 @@ 
__new hunk__
1  import json
2 +import re
3  from dataclasses import dataclass
4  from pathlib import Path
5  
6 +NAME = re.compile(r"^[a-z][a-z0-9_]{2,40}$")
7 +ENTRYPOINT = re.compile(r"^[a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)*$")
8 +
9  
10  @dataclass
11  class Manifest:
12      name: str
13      version: str
14 +    entrypoint: str
15      description: str = ""
16 +    min_app_version: str = "1.0.0"
17  
18  
19  def read_manifest(path: Path) -> Manifest:
20      data = json.loads((path / "plugin.json").read_text())
21 +    manifest = Manifest(
22 +        name=data["name"],
23 +        version=data["version"],
24 +        entrypoint=data.get("entrypoint", data["name"]),
25 +        description=data.get("description", ""),
26 +        min_app_version=data.get("min_app_version", "1.0.0"),
27 +    )
28 +    if not NAME.match(manifest.name):
29 +        raise ValueError(f"invalid plugin name: {manifest.name!r}")
30 +    if not ENTRYPOINT.match(manifest.entrypoint):
31 +        raise ValueError(f"invalid entrypoint: {manifest.entrypoint!r}")
32 +    return manifest
__old hunk__
 import json
 from dataclasses import dataclass
 from pathlib import Path
 
 
 @dataclass
 class Manifest:
     name: str
     version: str
     description: str = ""
 
 
 def read_manifest(path: Path) -> Manifest:
     data = json.loads((path / "plugin.json").read_text())
-    return Manifest(name=data["name"], version=data["version"], description=data.get("description", ""))


## File: 'tests/test_plugin_installer.py'

@@ -0,0 +1,68 @@
__new hunk__
1 +import io
2 +import json
3 +import zipfile
4 +from pathlib import Path
5 +
6 +import pytest
7 +
8 +from app.plugins import installer
9 +from app.plugins.manifest import read_manifest
10 +
11 +
12 +def write_plugin(root: Path, source: str, name: str = "hello_plugin") -> Path:
13 +    root.mkdir(parents=True, exist_ok=True)
14 +    (root / "plugin.json").write_text(json.dumps({"name": name, "version": "0.1.0", "entrypoint": name}))
15 +    (root / f"{name}.py").write_text(source)
16 +    return root
17 +
18 +
19 +def test_manifest_defaults_entrypoint_to_name(tmp_path):
20 +    write_plugin(tmp_path / "p", "def register(app):\n    pass\n")
21 +    manifest = read_manifest(tmp_path / "p")
22 +    assert manifest.entrypoint == "hello_plugin"
23 +
24 +
25 +def test_manifest_rejects_bad_name(tmp_path):
26 +    plugin = write_plugin(tmp_path / "p", "x = 1\n", name="Bad-Name")
27 +    with pytest.raises(ValueError):
28 +        read_manifest(plugin)
29 +
30 +
31 +def test_scan_accepts_plain_plugin(tmp_path):
32 +    write_plugin(tmp_path / "p", "import json\n\ndef register(app):\n    return json.dumps({})\n")
33 +    assert installer.scan_sources(tmp_path / "p") == []
34 +
35 +
36 +def test_scan_flags_banned_import_and_call(tmp_path):
37 +    write_plugin(tmp_path / "p", "import subprocess\n\ndef register(app):\n    eval('1')\n")
38 +    problems = installer.scan_sources(tmp_path / "p")
39 +    assert any("imports subprocess" in p for p in problems)
40 +    assert any("calls eval" in p for p in problems)
41 +
42 +
43 +def test_scan_reports_syntax_errors(tmp_path):
44 +    write_plugin(tmp_path / "p", "def register(:\n")
45 +    assert installer.scan_sources(tmp_path / "p")
46 +
47 +
48 +def test_install_refuses_other_hosts():
49 +    with pytest.raises(installer.PluginRejected):
50 +        installer.install_from_url("https://example.org/plugin.zip")
51 +
52 +
53 +def test_install_refuses_plain_http():
54 +    with pytest.raises(installer.PluginRejected):
55 +        installer.install_from_url("http://plugins.example.com/plugin.zip")
56 +
57 +
58 +def test_install_unpacks_and_moves(tmp_path, monkeypatch):
59 +    buffer = io.BytesIO()
60 +    with zipfile.ZipFile(buffer, "w") as bundle:
61 +        bundle.writestr("plugin.json", json.dumps({"name": "hello_plugin", "version": "0.1.0"}))
62 +        bundle.writestr("hello_plugin.py", "def register(app):\n    pass\n")
63 +    monkeypatch.setattr(installer.settings, "plugin_dir", str(tmp_path))
64 +    monkeypatch.setattr(installer.settings, "plugin_registry_hosts", {"plugins.example.com"})
65 +    monkeypatch.setattr(installer, "_download", lambda url: buffer.getvalue())
66 +    manifest = installer.install_from_url("https://plugins.example.com/hello_plugin-0.1.0.zip")
67 +    assert manifest.name == "hello_plugin"
68 +    assert (tmp_path / "hello_plugin" / "hello_plugin.py").exists()
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (29) ===

--- R01 ---
file: app/api/admin_plugins.py
lines: 27-31
header: Unhandled Errors
content:
The install endpoint only converts `PluginRejected` into a 400. A malformed archive or manifest escapes as a 500: `zipfile.BadZipFile` for a non-zip body, `json.JSONDecodeError`/`KeyError` for a `plugin.json` missing `name` or `version`, and `ValueError` from the name/entrypoint validation in `read_manifest`. Any admin posting a bad URL gets an unhandled exception instead of a clear error.

--- R02 ---
file: app/plugins/loader.py
lines: 29-37
header: Startup Failure
content:
`load_installed()` has no per-plugin error handling. A single bad directory under `plugin_dir` — a `plugin.json` that fails validation, a module that raises on import, or a `register()` that throws — aborts the whole loop, so the application fails to start and none of the remaining plugins load. Since the failure happens at boot, an admin cannot use the uninstall endpoint to recover without filesystem access. Isolate each plugin in a try/except and log-and-skip failures.

--- R03 ---
file: app/plugins/installer.py
lines: 86-94
header: Possible Bug
content:
The `_download` function does not verify the content type of the downloaded file, which could allow non-ZIP files to be processed. This could lead to unexpected behavior or security issues.

--- R04 ---
file: app/plugins/installer.py
lines: 71-72
header: Static scan bypass
content:
The scan only matches fully-qualified dotted calls (e.g., os.system) and banned top-level imports. It misses `from os import system` followed by `system(...)`, `from subprocess import run`, `getattr(os, 'system')()`, and `importlib.import_module('subprocess')` — all of which execute banned functionality while passing the scan. Since plugins run with full process privileges, the "safety scan" is not a real boundary and should be documented as advisory or hardened (e.g., also flag bare names imported from banned modules and getattr/importlib usage).

--- R05 ---
file: app/plugins/manifest.py
lines: 6
header: Inconsistent name rules
content:
The installer's PLUGIN_NAME (^[a-z0-9][a-z0-9_-]{0,63}$) allows digits first and hyphens, while the manifest NAME regex (^[a-z][a-z0-9_]{2,40}$) rejects both. A plugin whose name passes the installer's remove() check but fails manifest validation will be rejected at read_manifest time (and, uncaught, surface as a 500). Align the two regexes.

--- R06 ---
file: app/plugins/installer.py
lines: 18-22
header: Bypassable Scan
content:
The "static safety scan" is a denylist of module/call names, but installed plugins are then executed with full application privileges (`module.register(app)` in the loader). Several trivial bypasses exist: `import os` is not banned so `os.remove`, `os.environ[...] = ...` and `os.kill` pass; `importlib.import_module("subprocess")` passes; `getattr(builtins, "ev" + "al")` or `open()`/`shutil.rmtree` all pass. Treat the scan as best-effort only, or gate installation on signed/verified artifacts and run plugin code in a restricted context.

--- R07 ---
file: app/plugins/installer.py
lines: 99
header: Crash on malformed manifest
content:
list_installed calls read_manifest for every directory containing plugin.json; a malformed or invalid manifest raises ValueError/KeyError/JSONDecodeError, which propagates out of the /admin/plugins endpoint (500) and out of load_installed at startup, taking down the app. Skip or report invalid plugins instead of letting one bad entry break the whole listing/startup.

--- R08 ---
file: app/plugins/loader.py
lines: 33
header: Possible Bug
content:
The `load_installed` function modifies `sys.path` by inserting the plugin directory at the beginning. This could lead to import conflicts if the plugin directory contains modules with the same names as existing modules in the application.

--- R09 ---
file: app/plugins/installer.py
lines: 39-40
header: Missing File Size Validation
content:
While MAX_ARCHIVE limits total archive size, individual files within the zip are not size-limited. A malicious archive could contain a single extremely large file that exhausts disk space or memory during extraction, causing denial of service.

--- R10 ---
file: app/plugins/installer.py
lines: 36-38
header: Shared Staging Path
content:
The staging directory is a single fixed path under `plugin_dir`. If two admins trigger `/admin/plugins/install` concurrently, the second call's `shutil.rmtree(staging)` deletes the first call's in-progress extraction, and `staging.mkdir(parents=True)` (without `exist_ok`) can raise `FileExistsError`. The result is a corrupted or wrong plugin being moved into place. Use a unique temporary directory per install (requires importing `tempfile`).

--- R11 ---
file: app/plugins/installer.py
lines: 39-40
header: Zip Slip Vulnerability
content:
The code extracts zip archives without validating entry paths, allowing path traversal attacks. An attacker could craft a malicious plugin zip with entries like '../../../etc/passwd' to write files outside the staging directory, potentially overwriting system files or executing arbitrary code.

--- R12 ---
file: app/plugins/installer.py
lines: 39-40
header: Unbounded decompressed size
content:
MAX_ARCHIVE only caps the compressed download (20 MB), but nothing limits the extracted size. A small, highly compressible archive (zip bomb) can expand to many GB in the staging directory, exhausting disk and memory. Check the sum of file_size from the archive's infolist before extracting.

--- R13 ---
file: app/plugins/installer.py
lines: 39-40
header: Zip Slip Vulnerability
content:
The install_from_url function extracts a zip archive without validating that file paths stay within the staging directory. A malicious zip file could contain paths like "../../../etc/passwd" to write files outside the intended directory, potentially overwriting system files or executing arbitrary code.

--- R14 ---
file: app/plugins/installer.py
lines: 41-48
header: Staging Directory Leak
content:
If `read_manifest(staging)` raises an exception (malformed JSON, missing `name`/`version` key, or a name/entrypoint that fails the regex validation), the exception propagates out of `install_from_url` without ever reaching the `shutil.rmtree(staging, ...)` cleanup. The `.staging` directory and its contents are left behind on disk. Repeated failed installs will accumulate stale staging data.

--- R15 ---
file: app/plugins/installer.py
lines: 39-40
header: Zip Slip Vulnerability
content:
`bundle.extractall(staging)` does not validate that archive member paths stay within the staging directory. A crafted zip with entries like `../../app/config.py` or `../../../etc/cron.d/backdoor` would write files outside `staging`, allowing arbitrary file overwrite on the server. This is a classic path-traversal (CWE-22) issue and is exploitable by any admin who can supply a malicious archive URL from the registry.

--- R16 ---
file: app/plugins/installer.py
lines: 39-40
header: Zip Slip Vulnerability
content:
`bundle.extractall(staging)` does not validate entry paths against the staging directory. A crafted zip archive containing entries like `../../etc/cron.d/malicious` or `../../../app/config.py` will extract files outside `staging`, allowing arbitrary file overwrite on the server. This is a classic Zip Slip vulnerability and is trivially exploitable by anyone who can publish a malicious plugin to the registry.

--- R17 ---
file: app/plugins/installer.py
lines: 39-41
header: Unhandled install errors
content:
install_from_url only raises PluginRejected for the host/size checks. A non-zip download (BadZipFile), a manifest missing name/version (KeyError), an invalid name/entrypoint (ValueError), or a malformed JSON file all propagate out of the endpoint, which only catches PluginRejected — the admin gets a 500 instead of a 400. The same applies to httpx errors from _download (e.g., registry 5xx) and to redirects, since follow_redirects=False means a 3xx body is parsed as a zip.

--- R18 ---
file: app/plugins/installer.py
lines: 41-48
header: Staging Leak
content:
Only the "scan found problems" branch removes the staging directory. If `read_manifest(staging)` raises (missing `name`/`version` key, name failing the `NAME` regex) or `scan_sources` raises `UnicodeDecodeError` on a non-UTF-8 file, `.staging` is left behind fully populated with a `plugin.json`. Because both `list_installed()` and `load_installed()` select directories by the presence of `plugin.json`, that leftover directory is then reported as an installed plugin and imported at the next startup. Wrap the extract/validate/rename sequence in try/finally.

--- R19 ---
file: app/plugins/installer.py
lines: 39-40
header: Zip Slip
content:
`bundle.extractall(staging)` extracts an archive published by an arbitrary community plugin author without validating member paths. Entries whose names escape the staging directory (e.g. `../app/config.py` or an absolute path) are not rejected, so a crafted archive can overwrite files outside `plugin_dir`. The same loop also has no bound on the total decompressed size, so a small (<=20 MB) archive can expand to fill the disk. Validate every `infolist()` entry against the resolved staging root before extracting.

--- R20 ---
file: app/plugins/loader.py
lines: 33-35
header: sys.path Pollution
content:
`sys.path.insert(0, str(plugin_dir))` permanently prepends each plugin directory to the global `sys.path` and never removes it. If a plugin ships a file with the same name as a stdlib or application module (e.g. `json.py`, `utils.py`), it will shadow that module for all subsequent imports in the process. Additionally, if two plugins contain a file with the same name, the last-loaded plugin silently wins for new imports, causing hard-to-debug module-resolution bugs.

--- R21 ---
file: app/plugins/manifest.py
lines: 21-27
header: Missing Field Validation
content:
The manifest fields description and min_app_version are read from user-controlled JSON without validation. An attacker could provide extremely long strings or special characters that could cause issues downstream when displayed or processed.

--- R22 ---
file: app/plugins/installer.py
lines: 97-99
header: Missing Directory Guard
content:
`list_installed()` calls `root.iterdir()` unconditionally. On a deployment where `settings.plugin_dir` has never been created (fresh install, no plugin ever added), `GET /admin/plugins` raises `FileNotFoundError` and returns a 500 instead of an empty list. `load_installed()` in loader.py already guards with `is_dir()`, so this path is inconsistent.

--- R23 ---
file: app/plugins/installer.py
lines: 102-105
header: Silent no-op uninstall
content:
remove() ignores a missing target (ignore_errors=True), so DELETE /admin/plugins/{name} returns 204 even when the plugin was never installed or was already removed. Validate existence and raise PluginRejected so the API returns 400/404 instead of a misleading success.

--- R24 ---
file: app/plugins/installer.py
lines: 62-70
header: Possible Bug
content:
The `scan_sources` function does not handle nested imports or imports with aliases, which could allow banned modules to be imported under different names. For example, `import subprocess as sp` would not be caught by the current check.

--- R25 ---
file: app/plugins/loader.py
lines: 33-37
header: Missing Error Handling
content:
The load_installed function lacks error handling when loading plugins. If importlib.import_module or module.register fails, the entire application could crash. A single broken plugin would prevent all other plugins from loading and could take down the application.

--- R26 ---
file: app/plugins/loader.py
lines: 33-34
header: sys.path Pollution
content:
`sys.path.insert(0, str(plugin_dir))` is never undone. Every loaded plugin directory remains on `sys.path` for the lifetime of the process, so any subsequent `import` in the application can accidentally resolve to a plugin-local module (e.g. a `utils.py` inside a plugin shadows a first-party `utils` module). If two plugins ship a module with the same name, the second `importlib.import_module` call returns the first plugin's cached module from `sys.modules`, silently loading the wrong code.

--- R27 ---
file: app/plugins/loader.py
lines: 33-34
header: sys.path shadowing
content:
Each plugin directory is inserted at sys.path[0] and the entrypoint is imported by name. The entrypoint regex allows any lowercase identifier, so a plugin with entrypoint 'json', 'os', or 'logging' shadows the stdlib module for the entire process (if the plugin dir contains that file), breaking unrelated code. Prefer importlib.util.spec_from_file_location with an explicit path, or reject entrypoint names that collide with stdlib/builtin modules.

--- R28 ---
file: app/plugins/loader.py
lines: 33-34
header: Module Collisions
content:
Inserting every plugin directory at `sys.path[0]` and importing by bare module name creates two concrete failures. First, `importlib.import_module` returns the cached `sys.modules` entry, so if two installed plugins declare the same entrypoint (e.g. both use `plugin_main`), the second plugin's `register()` never runs and it silently behaves like the first. Second, a plugin shipping a module named like an application or stdlib module (e.g. `config.py`, `logging.py`) shadows the real one for every later import in the process. Load each plugin from its own file path with a namespaced module name instead of mutating `sys.path`.

--- R29 ---
file: app/plugins/installer.py
lines: 71-72
header: Bypassable Static Scan
content:
The AST scan only flags calls whose function is a literal dotted name or `Name` node (e.g. `eval("...")`, `os.system("...")`). A plugin can trivially bypass the check by assigning the dangerous callable to a variable first, e.g. `f = eval; f("malicious")` or `g = __builtins__.__import__; g("os").system("...")`. The scan sees a call to `Name("f")` or `Name("g")`, which is not in `BANNED_CALLS`, and lets it through. Because this is the primary gate before untrusted code is loaded into the process, the bypass significantly weakens the security boundary.

=== END OF REMARKS ===
