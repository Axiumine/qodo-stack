#!/usr/bin/env python3
"""Write Qodo's metrics to a node_exporter textfile.

Two sources, both on loopback and both behind a key:
- the model routers (llama-server router mode, --router-url, one per engine): which models are loaded, loading or unloaded. Only
  GET /models is used: it never loads a model (a request that names a model, such as /metrics?model=..., would load it).
- Qodo's own dispatcher: its /metrics, passed through with the prefix `dispatcher_` turned into `qodo_dispatcher_`.

Loads and unloads are counted by comparing each run with the previous one (kept in --state-file), so a load and an
unload that both happen between two runs are not seen. Output names:

    qodo_router_up                            1 when /models of every router answered
    qodo_model_loaded{model}                  1 while that model is loaded
    qodo_model_status{model,status}           1 for the current status string of the router
    qodo_model_loads_total{model}             loads seen since the state file was made
    qodo_model_unloads_total{model}           unloads seen
    qodo_model_status_changed_timestamp_seconds{model}
    qodo_dispatcher_up                        1 when the dispatcher's /metrics answered
    qodo_exporter_run_timestamp_seconds

Standard library only. Keys are read from files and never printed.
"""

import argparse
import json
import os
import sys
import tempfile
import time
import urllib.request

MAX_BODY = 4 * 1024 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def get(url, key_file, timeout):
    request = urllib.request.Request(url)
    if key_file:
        with open(key_file) as handle:
            request.add_header("Authorization", "Bearer " + handle.readline().strip())
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=timeout) as response:
        body = response.read(MAX_BODY + 1)
    if len(body) > MAX_BODY:
        raise ValueError("body too large")
    return body.decode("utf-8")


def parse_models(body, prefix):
    """{model id: status string} for the models whose id starts with prefix."""
    data = json.loads(body)["data"]
    out = {}
    for entry in data:
        name = entry["id"]
        if name.startswith(prefix):
            out[name] = str(entry["status"]["value"])
    if not out:
        raise ValueError("no model with prefix " + prefix)
    return out


def convert_dispatcher(body):
    lines = []
    samples = 0
    for line in body.splitlines():
        if not line.strip():
            continue
        if line.startswith("#"):
            parts = line.split(" ", 3)
            if len(parts) >= 3 and parts[1] in ("HELP", "TYPE") and parts[2].startswith("dispatcher_"):
                parts[2] = "qodo_" + parts[2]
                lines.append(" ".join(parts))
            continue
        if not line.startswith("dispatcher_"):
            raise ValueError("sample outside the dispatcher_ prefix")
        float(line.rsplit(" ", 1)[-1])
        lines.append("qodo_" + line)
        samples += 1
    if not samples:
        raise ValueError("no dispatcher samples")
    return lines


def load_state(path):
    try:
        with open(path) as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {}


def update_state(state, statuses, now):
    """Count loads and unloads against the previous run; returns the new state."""
    new = {}
    for model, status in statuses.items():
        old = state.get(model)
        loads = old["loads"] if old else 0
        unloads = old["unloads"] if old else 0
        since = old["since"] if old else now
        if old and old["status"] != status:
            since = now
            if status == "loaded":
                loads += 1
            elif old["status"] == "loaded":
                unloads += 1
        new[model] = {"status": status, "loads": loads, "unloads": unloads, "since": since}
    return new


def label(value):
    return value.replace("\\", "\\\\").replace('"', '\\"')


def read_routers(args):
    """({model: status} of the routers that answered, 1 when all of them did). A model two routers list counts with the status in which it
    is not unloaded."""
    statuses, router_up = {}, 1
    for url in args.router_url or ["http://127.0.0.1:8080"]:
        try:
            found = parse_models(get(url.rstrip("/") + "/models", args.router_key_file, args.timeout), args.model_prefix)
        except Exception as error:  # noqa: BLE001 - a broken target must still produce a file that says so
            print(f"router {url} not read: {type(error).__name__}", file=sys.stderr)
            router_up = 0
            continue
        for model, status in found.items():
            if statuses.get(model, "unloaded") == "unloaded":
                statuses[model] = status
    return statuses, router_up


def build(args, now):
    out = []
    statuses, router_up = read_routers(args)
    state = {}
    if statuses:
        previous = load_state(args.state_file)
        state = update_state(previous, statuses, now)
        # A router that did not answer: its models are not reported, but their counters are kept for when it answers again.
        write_atomically(args.state_file, json.dumps(state if router_up else {**previous, **state}), 0o600)
    out += ["# HELP qodo_router_up 1 when every model router answered GET /models.", "# TYPE qodo_router_up gauge", f"qodo_router_up {router_up}"]
    if statuses:
        out += ["# HELP qodo_model_loaded 1 while the model is loaded in the GPU.", "# TYPE qodo_model_loaded gauge"]
        out += [f'qodo_model_loaded{{model="{label(m)}"}} {1 if s["status"] == "loaded" else 0}' for m, s in sorted(state.items())]
        out += ["# HELP qodo_model_status 1 for the current status of the model as the router names it.", "# TYPE qodo_model_status gauge"]
        out += [f'qodo_model_status{{model="{label(m)}",status="{label(s["status"])}"}} 1' for m, s in sorted(state.items())]
        out += ["# HELP qodo_model_loads_total Loads of the model seen between two runs.", "# TYPE qodo_model_loads_total counter"]
        out += [f'qodo_model_loads_total{{model="{label(m)}"}} {s["loads"]}' for m, s in sorted(state.items())]
        out += ["# HELP qodo_model_unloads_total Unloads of the model seen between two runs.", "# TYPE qodo_model_unloads_total counter"]
        out += [f'qodo_model_unloads_total{{model="{label(m)}"}} {s["unloads"]}' for m, s in sorted(state.items())]
        out += ["# HELP qodo_model_status_changed_timestamp_seconds Unix time of the last status change seen.", "# TYPE qodo_model_status_changed_timestamp_seconds gauge"]
        out += [f'qodo_model_status_changed_timestamp_seconds{{model="{label(m)}"}} {s["since"]:.0f}' for m, s in sorted(state.items())]
    try:
        dispatcher = convert_dispatcher(get(args.dispatcher_url.rstrip("/") + "/metrics", args.dispatcher_key_file, args.timeout))
        dispatcher_up = 1
    except Exception as error:  # noqa: BLE001
        print(f"dispatcher not read: {type(error).__name__}", file=sys.stderr)
        dispatcher, dispatcher_up = [], 0
    out += ["# HELP qodo_dispatcher_up 1 when the dispatcher's /metrics answered.", "# TYPE qodo_dispatcher_up gauge", f"qodo_dispatcher_up {dispatcher_up}"]
    out += dispatcher
    out += ["# HELP qodo_exporter_run_timestamp_seconds Unix time of this run.", "# TYPE qodo_exporter_run_timestamp_seconds gauge", f"qodo_exporter_run_timestamp_seconds {now:.0f}"]
    return "\n".join(out) + "\n"


def write_atomically(path, text, mode=0o644):
    folder = os.path.dirname(os.path.abspath(path))
    descriptor, temporary = tempfile.mkstemp(prefix=".qodo-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(descriptor, "w") as handle:
            handle.write(text)
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--router-url", action="append", help="a model router; repeat it for several (default: http://127.0.0.1:8080)")
    parser.add_argument("--router-key-file", default="")
    parser.add_argument("--model-prefix", default="qodo-")
    parser.add_argument("--dispatcher-url", default="http://127.0.0.1:8092")
    parser.add_argument("--dispatcher-key-file", default="")
    parser.add_argument("--state-file", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--timeout", type=float, default=4.0)
    args = parser.parse_args(argv)
    write_atomically(args.out, build(args, time.time()))


if __name__ == "__main__":
    main()
