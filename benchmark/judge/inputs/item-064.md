# Judge input item-064

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-064.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (25) ===

--- R01 ---
file: app/plugins/installer.py
lines: 39-40
header: Zip Slip Vulnerability
content:
`bundle.extractall(staging)` does not validate that archive entry paths stay within the staging directory. A malicious zip crafted with entries like `../../etc/cron.d/evil` will write files outside `staging`, allowing arbitrary file overwrite on the server. This is a well-known zip-slip attack vector and is reachable by any admin who can submit an install URL pointing to a registry host.

--- R02 ---
file: app/plugins/installer.py
lines: 39-40
header: Zip Bomb
content:
`MAX_ARCHIVE` only bounds the compressed download; `extractall` writes whatever the archive expands to. A ~20 MB archive with a high compression ratio (or thousands of entries) can fill the disk / exhaust inodes on the plugin volume, and the failure happens inside the admin install request. Check the summed `file_size` of the infolist (and ideally the entry count) before extracting.

--- R03 ---
file: app/plugins/installer.py
lines: 39-45
header: Leftover Staging
content:
An exception from `read_manifest` or `scan_sources` leaves the extracted files in `.staging`. For example, a non-UTF-8 `.py` file raises `UnicodeDecodeError` after the manifest has passed. `load_installed` treats `.staging` as an installed plugin, so this never-scanned code runs at the next restart. An invalid manifest name left there also makes startup and the listing endpoint raise `ValueError`. These errors, and `BadZipFile`, return 500 instead of 400. Clean up on every failure, and also skip dot-prefixed directories in `load_installed` and `list_installed`, since a crash mid-install can still leave one.

--- R04 ---
file: app/plugins/installer.py
lines: 41-45
header: Stale Staging
content:
`.staging` is only removed on the scan-failure path. If `read_manifest` raises (missing `plugin.json`, invalid name/entrypoint) or `scan_sources` raises, the directory is left behind inside `plugin_dir`. Both `list_installed()` and `load_installed()` select directories purely by the presence of `plugin.json`, so the leftover staging tree is then reported as an installed plugin and imported at startup. Wrap the manifest/scan steps so staging is always cleaned up, and/or skip dot-directories when enumerating plugins.

--- R05 ---
file: app/plugins/loader.py
lines: 33-34
header: sys.path Pollution
content:
`sys.path.insert(0, str(plugin_dir))` is never removed after the import, so the path list grows on every call and module names can collide across plugins (e.g. two plugins both shipping a `utils.py`). Additionally, `importlib.import_module` caches in `sys.modules`, so reinstalling a plugin with a new version will silently reuse the old cached module instead of the updated code.

--- R06 ---
file: app/plugins/installer.py
lines: 39-40
header: Zip Bomb
content:
`MAX_ARCHIVE` limits only the compressed download. A highly compressible archive under that limit can expand to many gigabytes during `extractall` and fill the disk holding `plugin_dir`.

--- R07 ---
file: app/plugins/installer.py
lines: 36-38
header: Race Condition
content:
All installs share one `.staging` directory, and the sync endpoint can run concurrently in the threadpool or across workers. A second request can delete and refill the directory after the first has scanned it, so the first renames unscanned or wrong content under its own manifest name. Use a unique temporary directory per install, and make sure the loader and listing ignore it.

--- R08 ---
file: app/plugins/installer.py
lines: 98-99
header: Missing Directory
content:
On a fresh deployment where nothing has been installed, `plugin_dir` may not exist. `root.iterdir()` then raises `FileNotFoundError` and `GET /admin/plugins` returns 500. `load_installed` already guards against this case.

--- R09 ---
file: app/plugins/installer.py
lines: 39-48
header: Leftover Staging
content:
If `read_manifest` or `scan_sources` raises something other than `PluginRejected`, `.staging` stays inside `plugin_dir`. A non-UTF-8 `.py` file, for example, raises `UnicodeDecodeError`. `load_installed` and `list_installed` treat any directory with a `plugin.json` as installed, so a plugin that never passed the scan is imported at the next startup. A leftover with an invalid manifest instead makes both functions raise.

--- R10 ---
file: app/plugins/installer.py
lines: 56-60
header: Unhandled Decode
content:
Only `SyntaxError` is caught while reading plugin sources. A plugin file that is not valid UTF-8 (e.g. latin-1 comments) raises `UnicodeDecodeError`, which escapes `scan_sources`, propagates out of `install_from_url` as an unhandled 500 from the install endpoint, and leaves `.staging` on disk.

--- R11 ---
file: app/plugins/manifest.py
lines: 16
header: Unused Field
content:
`min_app_version` is parsed, exposed through `GET /admin/plugins`, but never compared against the running application version anywhere in the install or load path. Plugins built for an incompatible app version are installed and imported anyway, which is exactly the case the field is meant to prevent. Enforce it in `install_from_url` (reject) or at least in `load_installed` (skip with a warning).

--- R12 ---
file: app/plugins/loader.py
lines: 33-34
header: Module Collision
content:
Each plugin directory is put at the front of `sys.path` and its entrypoint imported by bare top-level name. If the entrypoint or a helper matches an already imported module (e.g. `logging`, or another plugin's `utils`), the cached module is returned instead of the plugin's file. Conversely, plugin files can shadow stdlib or third-party modules imported later. Load each plugin under a unique package namespace.

--- R13 ---
file: app/plugins/installer.py
lines: 39-40
header: Zip Bomb
content:
`MAX_ARCHIVE` limits only the compressed download. `extractall` has no limit on total uncompressed size or file count, so a small, highly compressed archive from the community registry can fill the disk before the scan runs. Check the sum of `file_size` over `bundle.infolist()` and the entry count before extracting.

--- R14 ---
file: app/plugins/installer.py
lines: 62-72
header: Weak Denylist
content:
The scan matches only literal module roots and dotted call names. `from os import system; system(cmd)`, `import os as o; o.system(cmd)`, `builtins.eval(...)` or `importlib.import_module("subprocess")` all pass. Since the registry is community-published, this check cannot be relied on as a safety boundary. Real protection needs something like signed or reviewed plugins, or process isolation.

--- R15 ---
file: app/plugins/loader.py
lines: 32-37
header: Startup Failure
content:
`load_installed` has no error handling around `read_manifest`, `import_module` or `register`. A single broken plugin (bad manifest, import error, exception in `register`, or a module name that collides with an already-imported module in `sys.modules`) aborts the loop and fails application startup, with no way to remove the plugin through the admin API. Isolate each plugin so a failure is logged and skipped.

--- R16 ---
file: app/plugins/loader.py
lines: 32-37
header: Startup Failure
content:
Any broken installed plugin (missing entrypoint module, missing dependency, no `register`, or an invalid manifest) raises out of `load_installed`. Installation never imports the plugin, so such a package is accepted and can then stop application startup, which also blocks removing it through the API.

--- R17 ---
file: app/plugins/installer.py
lines: 36-38
header: Race Condition
content:
All installs share one `.staging` directory, and the sync endpoint can run requests concurrently. A second install can delete or replace the files while the first is between scanning and renaming. This can fail the install or move unscanned content into the first plugin's target. Use a unique directory per request (requires `import tempfile`), and have the loader and listing skip dot-prefixed directories.

--- R18 ---
file: app/plugins/installer.py
lines: 61-72
header: Scan Bypass
content:
The scan only matches literal dotted call names and static imports. `from os import system; system(...)`, `import os as o; o.system(...)` or `importlib.import_module("subprocess")` all pass, as do unlisted functions such as `os.execve` or `os.spawnl`. A community plugin can therefore run arbitrary commands in the app process once loaded. An AST denylist cannot serve as a security boundary; it needs a trust control such as signed or reviewed packages, or real isolation.

--- R19 ---
file: app/plugins/installer.py
lines: 98-99
header: Missing Directory
content:
`list_installed` calls `iterdir()` without checking that `plugin_dir` exists. On a deployment where nothing has been installed yet and the directory is absent, `GET /admin/plugins` raises `FileNotFoundError` and returns 500, although `load_installed` handles this case.

--- R20 ---
file: app/plugins/installer.py
lines: 54
header: Scan Bypass
content:
Only `*.py` files are scanned, but Python also imports sourceless `.pyc` files and native extensions (`.so`, `.pyd`). A plugin that ships its entrypoint or a helper in one of these forms passes the scan and runs arbitrary code when loaded.

--- R21 ---
file: app/plugins/loader.py
lines: 32-37
header: Startup Failure
content:
There is no per-plugin error handling. One installed plugin with a missing dependency, no `register` function, an invalid manifest or an exception during import aborts `load_installed`. If this runs at startup, as the restart-to-activate flow suggests, the app may fail to boot, leaving the admin unable to uninstall the plugin through the API.

--- R22 ---
file: app/plugins/loader.py
lines: 33
header: Path Shadowing
content:
Inserting each plugin directory at the front of `sys.path` makes plugin modules shadow application and stdlib modules for the whole process. A plugin shipping `logging.py`, `json.py` or `config.py` (or a nested package with those names) will silently hijack imports in the host app and in every other plugin loaded afterwards. The path is also never removed, so it persists across reloads. Prefer loading the entrypoint by explicit file location with a namespaced module name, or at minimum append instead of insert.

--- R23 ---
file: app/plugins/installer.py
lines: 55-57
header: Unscanned Files
content:
Only `*.py` files are scanned, but the whole archive is extracted and the loader imports `entrypoint` through the normal import system. An archive that ships its entrypoint as a `.pyc` or compiled extension (`.so`/`.pyd`) has no source to scan, so it is installed and executed without any check. Reject archives containing importable non-source files.

--- R24 ---
file: app/plugins/installer.py
lines: 62-72
header: Scan Bypass
content:
The AST blocklist is not a security boundary and should not be presented as one. `from os import system` passes the scan: the `ImportFrom` branch only records the top-level module (`os`, which is not in `BANNED_MODULES`) and the resulting call `_dotted()` resolves to `system`, which is not in `BANNED_CALLS`. The same applies to `getattr(builtins, "eval")`, `importlib.import_module("subprocess")`, `open()`, and any `__import__` reached indirectly. Since plugin code runs in-process with full app privileges, treat the scan as a lint signal only and rely on signing/allowlisting or an isolated process for real containment.

--- R25 ---
file: app/plugins/loader.py
lines: 33-34
header: Module Collision
content:
Entrypoints are imported as top-level modules. If two plugins both use a name such as `main` or `plugin`, the second gets the first one's cached module from `sys.modules`: its code never runs, the first is registered twice, and the second is still reported as loaded. An entrypoint matching an already imported module behaves the same way. Prepending each plugin directory to `sys.path` also lets plugin files shadow stdlib or dependency modules imported later. Load each plugin under a unique package namespace instead.

=== END OF REMARKS ===
