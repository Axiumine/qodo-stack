# Judge input item-410

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-410.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (8) ===

--- R01 ---
file: app/plugins/installer.py
lines: 97-99
header: Possible Bug
content:
`list_installed()` calls `root.iterdir()` without checking that `plugin_dir` exists, so `GET /admin/plugins` returns a 500 (`FileNotFoundError`) on a fresh deployment before any plugin has been installed — `load_installed()` explicitly guards with `is_dir()`, so this is an inconsistency. It also propagates `ValueError`/`KeyError` from `read_manifest` for any malformed directory, turning one bad directory into a 500 for the whole endpoint.

--- R02 ---
file: app/plugins/installer.py
lines: 41-46
header: Missing Check
content:
`min_app_version` is parsed, stored on the manifest and returned by the admin API, but nothing ever compares it against the running application version. A plugin built for a newer release can be installed and loaded, which is exactly the failure mode the field exists to prevent. Enforce it in `install_from_url` (or at load time) and reject with `PluginRejected` when the app is older.

--- R03 ---
file: app/plugins/installer.py
lines: 53-73
header: Scan Bypass
content:
The AST blacklist is not a security boundary: the plugin module is later imported and `register(app)` is called with full process privileges, and the scan only matches literal dotted names. `getattr(os, "sys" + "tem")`, `importlib.import_module("subprocess")`, `__builtins__["eval"]`, `open()`, `os.remove()`, or a banned call hidden behind an alias/`exec` of a string all pass the scan. Treat installed plugins as untrusted code and isolate them (separate process/container, restricted permissions) instead of relying on this scan as the control.

--- R04 ---
file: app/plugins/loader.py
lines: 32-37
header: Startup Crash
content:
`read_manifest`, `import_module` and `register` are called with no per-plugin error handling. A single broken plugin (invalid `plugin.json`, import-time exception, missing entrypoint module) aborts the whole loop, so the app fails to start and every other plugin is lost. An admin installing one bad plugin from the registry is enough to take the service down on the next restart.

--- R05 ---
file: app/plugins/loader.py
lines: 33-34
header: Module Collision
content:
Plugins are imported by bare module name after inserting their directory at `sys.path[0]`, and `sys.path` is never restored. Two plugins that both ship `main.py` (or any common name) will resolve to the same `sys.modules` entry, so the second plugin silently registers the first plugin's code. Worse, a plugin directory containing a file named like a stdlib or app module (e.g. `logging.py`, `app.py`) shadows it for every later import in the process. Load each plugin from its file path with a unique module name via `importlib.util.spec_from_file_location` instead of mutating `sys.path`.

--- R06 ---
file: app/plugins/installer.py
lines: 39-40
header: Zip Bomb
content:
The 20 MB limit only bounds the downloaded bytes; `extractall` then writes the fully decompressed contents with no cap. A ~20 MB archive that expands to many gigabytes (or millions of entries) will fill the disk of the host running the app, and the failure surfaces as an unhandled `OSError`/`BadZipFile` rather than a `PluginRejected`. Check the summed `file_size` of the infolist (and/or entry count) before extracting.

--- R07 ---
file: app/plugins/installer.py
lines: 36-38
header: Staging Leak
content:
The staging directory lives inside `plugin_dir` and is named `.staging`, but both `list_installed()` and `load_installed()` iterate `plugin_dir` and only skip entries lacking `plugin.json`. While an install is in flight (or after one fails, e.g. `read_manifest` raising `ValueError` for a bad name, which is not cleaned up), a concurrent `GET /admin/plugins` or the next app startup will treat `.staging` as a real plugin and import/execute it. Use a staging directory outside `plugin_dir` (or a unique name) and guarantee cleanup on every failure path; the loaders should also skip dot-prefixed entries.

--- R08 ---
file: app/plugins/installer.py
lines: 56-60
header: Unhandled Error
content:
Only `SyntaxError` is caught while parsing each source file. A `.py` file with non-UTF-8 bytes raises `UnicodeDecodeError`, and a file containing a NUL byte makes `ast.parse` raise `ValueError`; both escape `scan_sources` and surface as a 500 from the install endpoint instead of a `PluginRejected` with a useful message.

=== END OF REMARKS ===
