# Judge input item-287

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-287.json. Use only this file and the rubric.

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


## File: 'app/db.py'

@@ -1,12 +1,9 @@ 
__new hunk__
1  """Database engine and session factory."""
2  from sqlalchemy import create_engine
3  from sqlalchemy.orm import sessionmaker
4  
5 +from app.settings import get_settings
6 +
7 +_settings = get_settings()
8 +engine = create_engine(_settings.require_database_url(), pool_size=_settings.pool_size, pool_pre_ping=True)
9  SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
__old hunk__
 """Database engine and session factory."""
-import os
-
 from sqlalchemy import create_engine
 from sqlalchemy.orm import sessionmaker
 
-engine = create_engine(
-    os.environ["DATABASE_URL"],
-    pool_size=int(os.environ.get("DB_POOL_SIZE", "5")),
-    pool_pre_ping=True,
-)
 SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


## File: 'app/mailer.py'

@@ -1,11 +1,11 @@ 
__new hunk__
1  """Outgoing mail."""
2  import smtplib
3 +import ssl
4  from email.message import EmailMessage
5  
6 +from app.settings import get_settings
7 +
8  SENDER = "Acme Notifications <no-reply@acme.example>"
9  
10  
11  def build_message(to: str, subject: str, body: str) -> EmailMessage:
__old hunk__
 """Outgoing mail."""
-import os
 import smtplib
 from email.message import EmailMessage
 
-SMTP_HOST = os.environ.get("SMTP_HOST", "localhost")
-SMTP_PORT = int(os.environ.get("SMTP_PORT", "25"))
 SENDER = "Acme Notifications <no-reply@acme.example>"
 
 
 def build_message(to: str, subject: str, body: str) -> EmailMessage:

@@ -13,10 +13,13 @@ def build_message(to: str, subject: str, body: str) -> EmailMessage:
__new hunk__
13      message["From"] = SENDER
14      message["To"] = to
15      message["Subject"] = subject
16      message.set_content(body)
17      return message
18  
19  
20  def send(message: EmailMessage) -> None:
21 +    settings = get_settings()
22 +    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
23 +        if settings.smtp_starttls:
24 +            smtp.starttls(context=ssl.create_default_context())
25          smtp.send_message(message)
__old hunk__
     message["From"] = SENDER
     message["To"] = to
     message["Subject"] = subject
     message.set_content(body)
     return message
 
 
 def send(message: EmailMessage) -> None:
-    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as smtp:
         smtp.send_message(message)


## File: 'app/main.py'

@@ -2,11 +2,12 @@ 
__new hunk__
2  import logging
3  
4  from fastapi import FastAPI
5  
6  from app.mailer import build_message, send
7 +from app.settings import get_settings
8  
9 +logging.basicConfig(level=get_settings().log_level)
10  app = FastAPI(title="notifier")
11  
12  
13  @app.get("/health")
__old hunk__
 import logging
 
 from fastapi import FastAPI
 
 from app.mailer import build_message, send
 
-logging.basicConfig(level=logging.INFO)
 app = FastAPI(title="notifier")
 
 
 @app.get("/health")


## File: 'app/settings.py'

@@ -0,0 +1,74 @@
__new hunk__
1 +"""Typed settings, read from the environment once per process."""
2 +from __future__ import annotations
3 +
4 +import functools
5 +import os
6 +import re
7 +from collections.abc import Mapping
8 +from dataclasses import dataclass, field
9 +
10 +LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")
11 +TRUE_WORDS = frozenset({"1", "true", "yes", "on"})
12 +FALSE_WORDS = frozenset({"0", "false", "no", "off"})
13 +DIGITS = re.compile(r"[0-9]{1,6}")
14 +
15 +
16 +class SettingsError(ValueError):
17 +    """A variable is missing or malformed; raised at start-up."""
18 +
19 +
20 +@dataclass(frozen=True)
21 +class Settings:
22 +    database_url: str | None = field(repr=False)
23 +    pool_size: int
24 +    smtp_host: str
25 +    smtp_port: int
26 +    smtp_starttls: bool
27 +    log_level: str
28 +
29 +    def require_database_url(self) -> str:
30 +        if self.database_url is None:
31 +            raise SettingsError("DATABASE_URL must be set")
32 +        return self.database_url
33 +
34 +
35 +def _integer(environ: Mapping[str, str], name: str, default: int, low: int, high: int) -> int:
36 +    raw = environ.get(name, "").strip()
37 +    if not raw:
38 +        return default
39 +    if DIGITS.fullmatch(raw) is None:
40 +        raise SettingsError(f"{name} must be a whole number, got {raw!r}")
41 +    number = int(raw)
42 +    if not low <= number <= high:
43 +        raise SettingsError(f"{name} must be between {low} and {high}, got {number}")
44 +    return number
45 +
46 +
47 +def _flag(environ: Mapping[str, str], name: str, default: bool) -> bool:
48 +    raw = environ.get(name, "").strip().lower()
49 +    if not raw:
50 +        return default
51 +    if raw in TRUE_WORDS:
52 +        return True
53 +    if raw in FALSE_WORDS:
54 +        return False
55 +    raise SettingsError(f"{name} must be one of {sorted(TRUE_WORDS | FALSE_WORDS)}, got {raw!r}")
56 +
57 +
58 +def load_settings(environ: Mapping[str, str] = os.environ) -> Settings:
59 +    log_level = (environ.get("LOG_LEVEL", "").strip() or "INFO").upper()
60 +    if log_level not in LOG_LEVELS:
61 +        raise SettingsError(f"LOG_LEVEL must be one of {', '.join(LOG_LEVELS)}, got {log_level!r}")
62 +    return Settings(
63 +        database_url=environ.get("DATABASE_URL", "").strip() or None,
64 +        pool_size=_integer(environ, "DB_POOL_SIZE", default=5, low=1, high=50),
65 +        smtp_host=environ.get("SMTP_HOST", "").strip() or "localhost",
66 +        smtp_port=_integer(environ, "SMTP_PORT", default=25, low=1, high=65535),
67 +        smtp_starttls=_flag(environ, "SMTP_STARTTLS", default=False),
68 +        log_level=log_level,
69 +    )
70 +
71 +
72 +@functools.lru_cache(maxsize=1)
73 +def get_settings() -> Settings:
74 +    return load_settings()


## File: 'tests/test_settings.py'

@@ -0,0 +1,98 @@
__new hunk__
1 +import pytest
2 +
3 +from app import mailer, settings
4 +from app.settings import SettingsError, load_settings
5 +
6 +BASE = {"DATABASE_URL": "postgresql://notifier@db/notifier"}
7 +
8 +
9 +def test_defaults():
10 +    loaded = load_settings(BASE)
11 +    assert loaded.pool_size == 5
12 +    assert loaded.smtp_host == "localhost"
13 +    assert loaded.smtp_port == 25
14 +    assert loaded.smtp_starttls is False
15 +    assert loaded.log_level == "INFO"
16 +
17 +
18 +def test_values_are_read_and_normalised():
19 +    loaded = load_settings({**BASE, "DB_POOL_SIZE": " 12 ", "SMTP_HOST": "mail.internal", "SMTP_PORT": "587",
20 +                            "SMTP_STARTTLS": "Yes", "LOG_LEVEL": "debug"})
21 +    assert (loaded.pool_size, loaded.smtp_host, loaded.smtp_port) == (12, "mail.internal", 587)
22 +    assert loaded.smtp_starttls is True
23 +    assert loaded.log_level == "DEBUG"
24 +
25 +
26 +@pytest.mark.parametrize("name", ["SMTP_HOST", "LOG_LEVEL", "DB_POOL_SIZE", "SMTP_PORT", "SMTP_STARTTLS"])
27 +def test_an_empty_variable_means_the_default(name):
28 +    assert load_settings({**BASE, name: ""}) == load_settings(BASE)
29 +
30 +
31 +@pytest.mark.parametrize("value", ["", "   "])
32 +def test_database_url_is_only_required_where_the_database_is_used(value):
33 +    loaded = load_settings({"DATABASE_URL": value})
34 +    assert loaded.database_url is None
35 +    assert loaded.smtp_host == "localhost"
36 +    with pytest.raises(SettingsError, match="DATABASE_URL"):
37 +        loaded.require_database_url()
38 +    assert load_settings(BASE).require_database_url() == BASE["DATABASE_URL"]
39 +
40 +
41 +@pytest.mark.parametrize(
42 +    ("name", "value"),
43 +    [("SMTP_PORT", "0"), ("SMTP_PORT", "70000"), ("SMTP_PORT", "25a"), ("SMTP_PORT", "-1"), ("SMTP_PORT", "２５"),
44 +     ("DB_POOL_SIZE", "0"), ("DB_POOL_SIZE", "51"), ("SMTP_STARTTLS", "maybe"), ("LOG_LEVEL", "verbose")],
45 +)
46 +def test_malformed_values_are_refused(name, value):
47 +    with pytest.raises(SettingsError, match=name):
48 +        load_settings({**BASE, name: value})
49 +
50 +
51 +def test_the_database_url_is_not_shown_in_repr():
52 +    assert "postgresql" not in repr(load_settings(BASE))
53 +
54 +
55 +def test_get_settings_reads_the_environment_once(monkeypatch):
56 +    settings.get_settings.cache_clear()
57 +    monkeypatch.setenv("DATABASE_URL", "postgresql://a@db/a")
58 +    monkeypatch.setenv("SMTP_PORT", "2525")
59 +    first = settings.get_settings()
60 +    monkeypatch.setenv("SMTP_PORT", "2626")
61 +    assert settings.get_settings() is first
62 +    settings.get_settings.cache_clear()
63 +    assert settings.get_settings().smtp_port == 2626
64 +    settings.get_settings.cache_clear()
65 +
66 +
67 +class FakeSMTP:
68 +    instances = []
69 +
70 +    def __init__(self, host, port, timeout):
71 +        self.args = (host, port, timeout)
72 +        self.calls = []
73 +        FakeSMTP.instances.append(self)
74 +
75 +    def __enter__(self):
76 +        return self
77 +
78 +    def __exit__(self, *exc):
79 +        return False
80 +
81 +    def starttls(self, context):
82 +        self.calls.append("starttls")
83 +
84 +    def send_message(self, message):
85 +        self.calls.append(("send", message["To"]))
86 +
87 +
88 +@pytest.mark.parametrize(("starttls", "expected"), [("on", ["starttls", ("send", "a@b.example")]),
89 +                                                    ("off", [("send", "a@b.example")])])
90 +def test_send_uses_the_configured_server(monkeypatch, starttls, expected):
91 +    FakeSMTP.instances.clear()
92 +    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
93 +    monkeypatch.setattr(mailer, "get_settings",
94 +                        lambda: load_settings({**BASE, "SMTP_HOST": "mx", "SMTP_PORT": "587", "SMTP_STARTTLS": starttls}))
95 +    mailer.send(mailer.build_message("a@b.example", "Hi", "Body"))
96 +    [smtp] = FakeSMTP.instances
97 +    assert smtp.args == ("mx", 587, 10)
98 +    assert smtp.calls == expected


## File: 'docs/configuration.md'

@@ -0,0 +1,20 @@
__new hunk__
1 +# Configuration
2 +
3 +The notifier reads its settings from environment variables when the process starts (`app/settings.py`).
4 +A malformed value stops the start-up with a message naming the variable. Settings are read once per process:
5 +restart the service after changing them.
6 +
7 +| Variable | Required | Default | Allowed values |
8 +|---|---|---|---|
9 +| `DATABASE_URL` | for database access | | SQLAlchemy URL; never logged |
10 +| `DB_POOL_SIZE` | no | 5 | 1-50 |
11 +| `SMTP_HOST` | no | `localhost` | host name |
12 +| `SMTP_PORT` | no | 25 | 1-65535 |
13 +| `SMTP_STARTTLS` | no | off | `1/true/yes/on` or `0/false/no/off` (any case) |
14 +| `LOG_LEVEL` | no | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` (any case) |
15 +
16 +A variable that is set but empty is treated as unset, so its default applies. `DATABASE_URL` has no default:
17 +only code that opens the database (`app/db.py`) needs it, so mail and the HTTP service start without it.
18 +
19 +Tests build settings with `load_settings({...})` and never touch the real environment; code that calls
20 +`get_settings()` in a test should call `get_settings.cache_clear()` around it.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: app/mailer.py
lines: 24
header: Repeated TLS Context
content:
`send()` builds a new `ssl.create_default_context()` on every call, which re-reads and parses the system CA bundle each time. On hosts with a large CA store this adds tens of milliseconds per message, and a notification service that sends mail in a loop pays that cost repeatedly. Build the context once (for example a module-level `functools.cache`d helper) and reuse it across sends.

--- R02 ---
file: tests/test_settings.py
lines: 55-56
header: Test Hermeticity
content:
`test_get_settings_reads_the_environment_once` clears the cache and then calls `get_settings()` against the real environment. If the machine running the suite has `LOG_LEVEL`, `DB_POOL_SIZE`, `SMTP_PORT` or `SMTP_STARTTLS` set to a value this module rejects, the test raises `SettingsError` for reasons unrelated to caching. Removing those variables first makes the test independent of the ambient environment.

--- R03 ---
file: app/settings.py
lines: 13
header: Misleading Error
content:
`DIGITS` only matches up to six digits, so an over-long value such as `SMTP_PORT=1234567` fails the regex and is reported as "must be a whole number" instead of the more useful range message produced by the `low`/`high` check. Removing the `{1,6}` bound leaves the range check as the single source of validity information.

=== END OF REMARKS ===
