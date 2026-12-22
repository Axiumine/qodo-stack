#!/usr/bin/env python3
"""Fill the templates of the stack with the settings of rollout/site.env and write them to a folder. It installs nothing and needs no root.

    render.py OUTDIR NAME...        NAME: config models llm-unit dispatcher-unit metrics-unit recorder-unit vhost grafana caller audit-unit

The settings come from the environment (rollout/site.sh exports them). A missing setting or a @MARK@ left in a result stops it.
`bash rollout/setup-qodo.sh --render DIR` renders the files of the model host.
"""

import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import render_models_ini  # noqa: E402

MARK = re.compile(r"@[A-Z][A-Z0-9_]*@")


class Missing(SystemExit):
    pass


def env(name, default=None):
    value = os.environ.get(name, "")
    if value:
        return value
    if default is not None:
        return default
    raise Missing(f"render: {name} is not set (rollout/site.env, see site.env.example)")


def fill(text, **values):
    for key, value in values.items():
        text = text.replace(f"@{key}@", str(value))
    left = sorted(set(MARK.findall(text)))
    if left:
        raise Missing("render: no value for " + ", ".join(left))
    return text


def model_path(name):
    value = env(name)
    return value if os.path.isabs(value) else os.path.join(env("MODELS_DIR"), value)


def settings_source():
    return Path(os.environ.get("QODO_SETTINGS_FILE") or HERE / "settings.example.json")


def config():
    data = json.loads((HERE / "config.json").read_text())
    router = int(env("QODO_ROUTER_PORT"))
    data["listen"]["port"] = int(env("QODO_DISPATCHER_PORT"))
    for queue in data["queues"].values():
        if isinstance(queue, dict):
            queue["upstream"] = f"http://127.0.0.1:{router}"
    if os.environ.get("AUDIT") == "yes":
        audit = {"enabled": True, "host": env("QODO_PG_ADDR"), "port": int(env("QODO_PG_PORT")), "dbname": env("QODO_PG_DB"),
                 "user": "qodo_dispatcher", "password_file": "${CREDENTIALS_DIRECTORY}/pg.pass", "sslmode": env("QODO_PG_SSLMODE"),
                 "spool": "${STATE_DIRECTORY}/spool", "request_log": True}
        if audit["sslmode"] != "require":
            audit["sslrootcert"] = "${CREDENTIALS_DIRECTORY}/pg-nodes.crt"
        data["audit"] = audit
    return json.dumps(data, indent=2) + "\n"


def models(settings_file):
    template = Path(os.environ.get("QODO_MODELS_INI") or HERE / "models.ini").read_text()
    text = fill(template, REVIEW_MODEL=model_path("QODO_REVIEW_MODEL"), BACKUP_MODEL=model_path("QODO_BACKUP_MODEL"))
    return render_models_ini.render(json.loads(Path(settings_file).read_text()), text)


def hide_paths():
    """QODO_HIDE_PATHS: more folders or files of this host that the model router and the dispatcher must not see."""
    needed = [os.environ[n] for n in ("LLAMA_DIR", "CUDA_LIB_DIR", "MODELS_DIR") if os.environ.get(n)]
    needed += [model_path(n) for n in ("QODO_REVIEW_MODEL", "QODO_BACKUP_MODEL") if os.environ.get(n)]
    needed += ["/usr/bin/python3", "/opt/qodo-dispatcher", "/etc/qodo-llm", "/etc/qodo-dispatcher", "/var/lib/qodo-llm",
               "/var/lib/qodo-dispatcher", "/run/qodo-gpu", "/run/credentials"]
    result = ""
    for path in os.environ.get("QODO_HIDE_PATHS", "").split():
        clean = os.path.normpath(path)
        if not re.fullmatch(r"/[A-Za-z0-9._+/-]+", path) or ".." in path.split("/") or clean.strip("/") == "":
            raise Missing(f"render: QODO_HIDE_PATHS: {path!r} is not an absolute path (letters, digits and . _ + - /)")
        for need in needed:
            if os.path.normpath(need) == clean or os.path.normpath(need).startswith(clean + "/"):
                raise Missing(f"render: QODO_HIDE_PATHS: {path} would hide {need}, which the services need")
        result += f" -{clean}"
    return result


def unit(path):
    verify = env("QODO_PG_SSLMODE") != "require"
    return fill((ROOT / path).read_text(), LLAMA_DIR=os.environ.get("LLAMA_DIR", "") or "@LLAMA_DIR@",
                CUDA_LIB_DIR=os.environ.get("CUDA_LIB_DIR", "") or "@CUDA_LIB_DIR@", MODELS_DIR=os.environ.get("MODELS_DIR", "") or "@MODELS_DIR@",
                LLM_USER=env("QODO_LLM_USER"), ROUTER_PORT=env("QODO_ROUTER_PORT"), DISPATCHER_PORT=env("QODO_DISPATCHER_PORT"),
                GPU=env("QODO_GPU"), TEXTFILE_DIR=env("QODO_TEXTFILE_DIR"), QODO_PG_ADDR=os.environ.get("QODO_PG_ADDR", "") or "@QODO_PG_ADDR@",
                PG_PORT=env("QODO_PG_PORT"), PG_DB=env("QODO_PG_DB"), PG_SSLMODE=env("QODO_PG_SSLMODE"),
                PG_CA_CREDENTIAL="LoadCredential=pg-nodes.crt:/etc/qodo-dispatcher/pg-nodes.crt" if verify else "# sslmode require: no CA certificate",
                PG_CA_ARG=" \\\n  --pg-sslrootcert ${CREDENTIALS_DIRECTORY}/pg-nodes.crt" if verify else "",
                HIDE_PATHS=hide_paths())


def audit_unit():
    lines = ["[Service]", "LoadCredential=pg.pass:/etc/qodo-dispatcher/pg-dispatcher.pass"]
    if env("QODO_PG_SSLMODE") != "require":
        lines.append("LoadCredential=pg-nodes.crt:/etc/qodo-dispatcher/pg-nodes.crt")
    lines.append(f"IPAddressAllow={env('QODO_PG_ADDR')}")
    return "\n".join(lines) + "\n"


def vhost():
    addr, name = env("QODO_ENDPOINT_ADDR"), env("QODO_HOSTNAME")
    listen = f"[{addr}]:443" if ":" in addr else f"{addr}:443"
    # nginx 1.25.1 moved http2 to a directive of its own; older versions take it on the listen line.
    old = os.environ.get("NGINX_OLD_HTTP2") == "yes"
    return fill((HERE / "lan" / "nginx-vhost.conf.in").read_text(), NAME=name, LISTEN=listen + (" ssl http2" if old else " ssl"),
                HTTP2_LINE="" if old else "    http2 on;\n", TLS_CERT=env("QODO_TLS_CERT"), TLS_KEY=env("QODO_TLS_KEY"),
                ALLOWED_NET=env("QODO_ALLOWED_NET"), LOG_DIR=env("NGINX_LOG_DIR", "/var/log/nginx"), DISPATCHER_PORT=env("QODO_DISPATCHER_PORT"))


def grafana():
    return fill((ROOT / "db" / "grafana-datasource-qodo-pg.yaml").read_text(), QODO_PG_ADDR=env("QODO_PG_ADDR"), PG_PORT=env("QODO_PG_PORT"),
                PG_DB=env("QODO_PG_DB"), PG_SSLMODE=env("QODO_PG_SSLMODE"),
                GRAFANA_CA_LINE="      # sslmode require: no CA certificate" if env("QODO_PG_SSLMODE") == "require" else "      sslRootCertFile: /etc/grafana/secrets/qodo-pg-ca.crt")


def caller():
    workflow = env("QODO_WORKFLOW")
    if not re.fullmatch(r"[A-Za-z0-9._-]+/[A-Za-z0-9._-]+/\.github/workflows/[A-Za-z0-9._-]+\.ya?ml@(v[0-9]+|[0-9a-f]{40})", workflow) or workflow.endswith("@" + "0" * 40):
        raise Missing("render: QODO_WORKFLOW must be <owner>/<repo>/.github/workflows/<file>.yml@<v1 or 40 hex commit id> of your fork's or copy of .github/workflows/pr-agent-review.yml")
    return fill((HERE / "pr-agent-caller.yml").read_text(), WORKFLOW=workflow)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    out = Path(argv[0])
    out.mkdir(parents=True, exist_ok=True)
    makers = {
        "config": ("config.json", config),
        "models": ("models.ini", lambda: models(os.environ.get("SETTINGS_IN_USE") or settings_source())),
        "llm-unit": ("qodo-llm.service", lambda: unit("rollout/qodo-llm.service")),
        "dispatcher-unit": ("qodo-dispatcher.service", lambda: unit("rollout/qodo-dispatcher.service")),
        "metrics-unit": ("qodo-metrics.service", lambda: unit("deploy/qodo-metrics.service")),
        "recorder-unit": ("qodo-recorder.service", lambda: unit("deploy/qodo-recorder.service")),
        "audit-unit": ("audit.conf", audit_unit),
        "vhost": ("vhost.conf", vhost),
        "grafana": ("qodo-pg.yaml", grafana),
        "caller": ("pr-agent-caller.yml", caller),
    }
    for name in argv[1:]:
        if name not in makers:
            print(f"render: unknown name {name}", file=sys.stderr)
            return 2
        file, make = makers[name]
        try:
            text = make()
        except (OSError, ValueError) as error:
            print(f"render: {name}: {error}", file=sys.stderr)
            return 1
        (out / file).write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
