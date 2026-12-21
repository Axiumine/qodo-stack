# Judge input item-234

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-234.json. Use only this file and the rubric.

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


## File: 'app/auth.py'

@@ -13,4 +13,9 @@ 
__new hunk__
13  def current_user(x_user_id: int | None = Header(default=None), x_user_name: str = Header(default="")) -> User:
14      if x_user_id is None:
15          raise HTTPException(401, "sign in first")
16      return User(id=x_user_id, name=x_user_name)
17 +
18 +
19 +def require_same_user(user: User, user_id: int) -> None:
20 +    if user.id != user_id:
21 +        raise HTTPException(403, "you can only change your own profile")


## File: 'app/avatars/routes.py'

@@ -0,0 +1,67 @@
__new hunk__
1 +"""Upload and serve profile pictures.
2 +
3 +POST /users/{user_id}/avatar (multipart field `file`, own profile only) stores a PNG, JPEG or WebP image of at most
4 +2 MiB under its file name and replaces the previous avatar; 415 when the contents do not match the type the name
5 +claims, 413 when too big. GET /avatars/{user_id}/{name} serves it: avatars are public profile pictures, shown to
6 +signed-out visitors too, so that route needs no login and may be cached for 5 minutes by browsers and the CDN.
7 +Files live under AVATAR_ROOT (default /var/lib/profiles/avatars), one folder per user id.
8 +"""
9 +from pathlib import Path
10 +from urllib.parse import quote
11 +
12 +from fastapi import APIRouter, Depends, HTTPException, UploadFile
13 +from fastapi.concurrency import run_in_threadpool
14 +from fastapi.responses import FileResponse
15 +
16 +from app.auth import User, current_user, require_same_user
17 +from app.avatars.storage import replace_avatar, safe_child, user_dir
18 +
19 +router = APIRouter()
20 +
21 +MAX_BYTES = 2 * 1024 * 1024
22 +SIGNATURES = {
23 +    ".png": b"\x89PNG\r\n\x1a\n",
24 +    ".jpg": b"\xff\xd8\xff",
25 +    ".jpeg": b"\xff\xd8\xff",
26 +    ".webp": b"RIFF",
27 +}
28 +MEDIA_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
29 +
30 +
31 +def matches_suffix(data: bytes, suffix: str) -> bool:
32 +    """True when the bytes start like an image of the type the file name claims."""
33 +    signature = SIGNATURES.get(suffix)
34 +    if signature is None or not data.startswith(signature):
35 +        return False
36 +    if suffix == ".webp":
37 +        return data[8:12] == b"WEBP"
38 +    return True
39 +
40 +
41 +@router.post("/users/{user_id}/avatar", status_code=201)
42 +async def upload_avatar(user_id: int, file: UploadFile, user: User = Depends(current_user)) -> dict:
43 +    require_same_user(user, user_id)
44 +    data = await file.read(MAX_BYTES + 1)
45 +    if len(data) > MAX_BYTES:
46 +        raise HTTPException(413, f"avatars are limited to {MAX_BYTES // (1024 * 1024)} MiB")
47 +    name = file.filename or ""
48 +    suffix = Path(name).suffix.lower()
49 +    if suffix not in MEDIA_TYPES or not matches_suffix(data, suffix):
50 +        raise HTTPException(415, "upload a PNG, JPEG or WebP image")
51 +
52 +    directory = user_dir(user_id, create=True)
53 +    target = directory / name
54 +    await run_in_threadpool(replace_avatar, directory, target, data)
55 +    return {"url": f"/avatars/{user_id}/{quote(target.name)}"}
56 +
57 +
58 +@router.get("/avatars/{user_id}/{name}")
59 +def download_avatar(user_id: int, name: str) -> FileResponse:
60 +    try:
61 +        path = safe_child(user_dir(user_id), name)
62 +    except ValueError:
63 +        raise HTTPException(404, "no such avatar") from None
64 +    media_type = MEDIA_TYPES.get(path.suffix.lower())
65 +    if media_type is None or not path.is_file():
66 +        raise HTTPException(404, "no such avatar")
67 +    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "public, max-age=300"})


## File: 'app/avatars/storage.py'

@@ -0,0 +1,59 @@
__new hunk__
1 +"""Avatar files on local disk: one folder per user."""
2 +import contextlib
3 +import fcntl
4 +import os
5 +import tempfile
6 +from pathlib import Path
7 +
8 +AVATAR_ROOT = Path(os.environ.get("AVATAR_ROOT", "/var/lib/profiles/avatars"))
9 +
10 +
11 +def user_dir(user_id: int, create: bool = False) -> Path:
12 +    directory = AVATAR_ROOT / str(user_id)
13 +    if create:
14 +        directory.mkdir(parents=True, exist_ok=True)
15 +    return directory
16 +
17 +
18 +def safe_child(directory: Path, name: str) -> Path:
19 +    """The real path of `name` inside `directory`; ValueError if it would point anywhere else."""
20 +    joined = os.path.join(directory, name)
21 +    resolved = os.path.realpath(joined)
22 +    root = os.path.realpath(directory)
23 +    if resolved == root or os.path.commonpath([root, resolved]) != root:
24 +        raise ValueError(f"unsafe file name: {name!r}")
25 +    return Path(resolved)
26 +
27 +
28 +def replace_avatar(directory: Path, target: Path, data: bytes) -> None:
29 +    """Write the new avatar and remove the user's earlier ones, one upload per user folder at a time."""
30 +    folder = os.open(directory, os.O_RDONLY)
31 +    try:
32 +        fcntl.flock(folder, fcntl.LOCK_EX)
33 +        write_file(target, data)
34 +        keep_only(directory, target.name)
35 +    finally:
36 +        os.close(folder)
37 +
38 +
39 +def keep_only(directory: Path, name: str) -> None:
40 +    """Remove the user's earlier avatars so that only `name` is left."""
41 +    for entry in directory.iterdir():
42 +        if entry.name != name and not entry.name.endswith(".part"):
43 +            entry.unlink(missing_ok=True)
44 +
45 +
46 +def write_file(target: Path, data: bytes) -> None:
47 +    """Replace `target` with `data` so that readers never see a half-written file."""
48 +    handle = tempfile.NamedTemporaryFile(dir=target.parent, prefix=".upload-", suffix=".part", delete=False)
49 +    try:
50 +        with handle:
51 +            handle.write(data)
52 +            handle.flush()
53 +            os.fsync(handle.fileno())
54 +        os.chmod(handle.name, 0o644)
55 +        os.replace(handle.name, target)
56 +    except BaseException:
57 +        with contextlib.suppress(FileNotFoundError):
58 +            os.unlink(handle.name)
59 +        raise


## File: 'app/main.py'

@@ -1,10 +1,12 @@ 
__new hunk__
1  """Profiles service."""
2  from fastapi import Depends, FastAPI
3  
4  from app.auth import User, current_user
5 +from app.avatars.routes import router as avatar_router
6  
7  app = FastAPI(title="profiles")
8 +app.include_router(avatar_router)
9  
10  
11  @app.get("/me")
12  def me(user: User = Depends(current_user)) -> dict:


## File: 'tests/test_avatars.py'

@@ -0,0 +1,88 @@
__new hunk__
1 +from concurrent.futures import ThreadPoolExecutor
2 +
3 +import pytest
4 +from fastapi.testclient import TestClient
5 +
6 +from app.auth import User, current_user
7 +from app.avatars import storage
8 +from app.main import app
9 +
10 +PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
11 +JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
12 +
13 +
14 +@pytest.fixture
15 +def client(tmp_path, monkeypatch):
16 +    monkeypatch.setattr(storage, "AVATAR_ROOT", tmp_path)
17 +    app.dependency_overrides[current_user] = lambda: User(id=7, name="Ada")
18 +    yield TestClient(app)
19 +    app.dependency_overrides.clear()
20 +
21 +
22 +def test_upload_then_download(client, tmp_path):
23 +    response = client.post("/users/7/avatar", files={"file": ("me.png", PNG, "image/png")})
24 +    assert response.status_code == 201
25 +    assert response.json() == {"url": "/avatars/7/me.png"}
26 +    assert (tmp_path / "7" / "me.png").read_bytes() == PNG
27 +    download = client.get("/avatars/7/me.png")
28 +    assert download.status_code == 200
29 +    assert download.content == PNG
30 +    assert download.headers["content-type"] == "image/png"
31 +
32 +
33 +def test_a_new_upload_replaces_the_old_avatar(client, tmp_path):
34 +    client.post("/users/7/avatar", files={"file": ("me.png", PNG, "image/png")})
35 +    client.post("/users/7/avatar", files={"file": ("me.jpg", JPEG, "image/jpeg")})
36 +    client.post("/users/7/avatar", files={"file": ("me.jpg", JPEG + b"2", "image/jpeg")})
37 +    assert (tmp_path / "7" / "me.jpg").read_bytes() == JPEG + b"2"
38 +    assert sorted(p.name for p in (tmp_path / "7").iterdir()) == ["me.jpg"]
39 +    client.post("/users/7/avatar", files={"file": (".hidden.png", PNG, "image/png")})
40 +    assert sorted(p.name for p in (tmp_path / "7").iterdir()) == [".hidden.png"]
41 +
42 +
43 +def test_the_url_of_a_name_with_spaces_is_encoded(client):
44 +    response = client.post("/users/7/avatar", files={"file": ("my face.png", PNG, "image/png")})
45 +    assert response.json() == {"url": "/avatars/7/my%20face.png"}
46 +    assert client.get("/avatars/7/my%20face.png").content == PNG
47 +
48 +
49 +def test_only_the_owner_can_upload(client):
50 +    response = client.post("/users/8/avatar", files={"file": ("me.png", PNG, "image/png")})
51 +    assert response.status_code == 403
52 +
53 +
54 +@pytest.mark.parametrize(("name", "data"), [("me.png", JPEG), ("me.gif", b"GIF89a"), ("me", PNG), ("me.webp", b"RIFF0000JUNK")])
55 +def test_files_that_are_not_the_claimed_image_type_are_refused(client, name, data):
56 +    assert client.post("/users/7/avatar", files={"file": (name, data, "image/png")}).status_code == 415
57 +
58 +
59 +def test_files_over_the_limit_are_refused(client, tmp_path):
60 +    big = PNG + b"\x00" * (2 * 1024 * 1024)
61 +    assert client.post("/users/7/avatar", files={"file": ("me.png", big, "image/png")}).status_code == 413
62 +    assert not (tmp_path / "7").exists()
63 +
64 +
65 +@pytest.mark.parametrize("name", ["..", "..%2F..%2Fetc%2Fpasswd", "missing.png", "notes.txt"])
66 +def test_download_refuses_unknown_or_escaping_names(client, tmp_path, name):
67 +    (tmp_path / "7").mkdir(exist_ok=True)
68 +    (tmp_path / "7" / "notes.txt").write_text("not an avatar")
69 +    assert client.get(f"/avatars/7/{name}").status_code == 404
70 +
71 +
72 +def test_safe_child_refuses_a_symlink_out_of_the_folder(tmp_path):
73 +    folder = tmp_path / "7"
74 +    folder.mkdir()
75 +    (folder / "evil.png").symlink_to("/etc/hostname")
76 +    with pytest.raises(ValueError):
77 +        storage.safe_child(folder, "evil.png")
78 +    with pytest.raises(ValueError):
79 +        storage.safe_child(folder, "/etc/hostname")
80 +    assert storage.safe_child(folder, "me.png") == (folder / "me.png").resolve()
81 +
82 +
83 +def test_concurrent_uploads_leave_exactly_one_avatar(tmp_path):
84 +    folder = tmp_path / "7"
85 +    folder.mkdir()
86 +    with ThreadPoolExecutor(max_workers=8) as pool:
87 +        list(pool.map(lambda n: storage.replace_avatar(folder, folder / f"{n}.png", PNG), range(32)))
88 +    assert len(list(folder.iterdir())) == 1


## File: 'requirements.txt'

@@ -1,2 +1,3 @@
__new hunk__
1  fastapi==0.115.4
2 +python-multipart==0.0.17
3  uvicorn[standard]==0.32.0
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (7) ===

--- R01 ---
file: app/avatars/routes.py
lines: 52-54
header: Path Traversal
content:
The upload endpoint uses `file.filename` directly to build the target path (`directory / name`) without any sanitisation. A client can set the multipart `Content-Disposition` filename to a value like `../../other_user/evil.png`, causing the file to be written outside the caller's avatar directory. The download route already guards against this with `safe_child`, but the upload route does not. The fix is to resolve the target through `safe_child` (already imported) and reject the request if it raises `ValueError`.

--- R02 ---
file: requirements.txt
lines: 2
header: Outdated Dependency
content:
`python-multipart==0.0.17` predates the 0.0.20 release that fixed a denial-of-service in parsing malformed multipart bodies. This PR introduces the first endpoint that accepts untrusted multipart uploads, so the parser now runs on attacker-controlled input; bumping the pin is cheap and avoids a known-vulnerable dependency being flagged by scanners.

--- R03 ---
file: app/avatars/routes.py
lines: 53
header: Path Traversal
content:
The client-supplied `file.filename` is used unsanitised to build the destination path. The suffix check only looks at the extension, so a part named `../8/me.png` or `/etc/cron.d/job.png` with PNG magic bytes passes validation, and `directory / name` then points outside the caller's own folder (an absolute name replaces the base entirely). `write_file` creates the temp file in `target.parent` and `os.replace`s it into place, so any signed-in user can overwrite another user's avatar (bypassing `require_same_user`) or write a `.png/.jpg/.jpeg/.webp` file to any path the service can write to. The lock is also taken on the wrong folder, and `keep_only` then wipes the caller's own folder. Names containing `/` whose parent folder does not exist end in a 500. `safe_child` is only applied on download, and no test covers a traversal name on upload. Keep only the final path component of the name.

--- R04 ---
file: app/avatars/routes.py
lines: 47-50
header: Path Traversal
content:
The uploaded filename is used verbatim to build the write target (`directory / name`). Neither Starlette nor python-multipart sanitizes `UploadFile.filename`, so a client sending `Content-Disposition: form-data; filename="../../8/evil.png"` (or `../../../../tmp/x.png`) escapes the per-user folder and writes attacker-controlled bytes anywhere the service user can write, e.g. into another user's avatar directory or over an existing file. The download path is protected by `safe_child`, but the upload path is not, and the existing tests only cover the download side. Stripping directory components from the filename fixes it.

--- R05 ---
file: requirements.txt
lines: 2
header: Vulnerable Dependency
content:
`python-multipart==0.0.17` is affected by CVE-2024-53981, a denial of service where crafted multipart bodies make the parser burn CPU and emit a log event per skipped byte around the boundaries. It is fixed in 0.0.18. FastAPI parses the multipart body before it resolves the `current_user` dependency, so a crafted POST to the new upload route can trigger it without signing in. This PR adds the dependency, so the pin should be a patched release.

--- R06 ---
file: app/avatars/routes.py
lines: 53
header: Path Traversal
content:
The client-supplied `file.filename` is used as-is to build `target = directory / name`. Only the suffix is validated, so a multipart filename like `../../x.png` or an absolute path like `/srv/app/static/x.png` passes the suffix and signature checks. `directory / "/abs/path"` discards `directory`, and `..` segments escape it. The upload then writes (and `os.replace`s over) a file outside the user's avatar folder, which any signed-in user can trigger for their own `user_id`. Because `keep_only(directory, target.name)` still runs on the user's folder, the user's existing avatars are also deleted. Reduce the name to its final component, or run it through `safe_child`, before use.

--- R07 ---
file: app/avatars/routes.py
lines: 44-46
header: Size Limit Bypass
content:
The 2 MiB limit is only enforced after the framework has already parsed the multipart body. Starlette spools the whole upload to a temp file before `upload_avatar` runs, and before the auth dependency. A multi-GB POST is therefore fully received and written to disk before the 413 is returned, so the limit does not bound disk or bandwidth use. Reject oversized requests earlier, for example on `Content-Length` in a middleware or at the proxy.

=== END OF REMARKS ===
