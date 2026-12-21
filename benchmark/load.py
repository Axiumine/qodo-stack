"""Concurrency sweep: many clients (Claude sessions) hitting one endpoint at once.

    python3 load.py --url http://127.0.0.1:8080/v1 --model local --label ENGINE__MODEL --levels 1,4,8,16,30

Each client sends short, realistic worker requests (a narrow yes/no check over a diff chunk, or a classification)
back to back for --seconds. Reports per level: completed requests, requests/s, output tok/s total,
p50/p95 latency, errors. Writes results/<label>.load.json.
"""

import argparse
import json
import random
import statistics
import threading
import time
import urllib.request
from pathlib import Path

from cases import CASES

HERE = Path(__file__).resolve().parent

CHECKS = [
    "Does this diff build an SQL query by string concatenation or template literals?",
    "Does this diff call an async function without awaiting it?",
    "Does this diff remove an error check or swallow an exception?",
    "Does this diff read a file path that comes from user input?",
    "Does this diff render user-provided text as raw HTML?",
    "Does this diff add or change tests?",
]


def payloads():
    items = []
    for case in CASES:
        for path, (before, after) in case["files"].items():
            text = f"File: {path}\n--- before\n{before}\n--- after\n{after}"
            items.append(text[:6000])
    return items


def one(args, text, check):
    body = {
        "model": args.model,
        "temperature": 0,
        "max_tokens": 120,
        "messages": [
            {"role": "system", "content": "Answer only with JSON: {\"answer\":\"yes|no|unsure\",\"evidence\":\"...\"}"},
            {"role": "user", "content": f"Question: {check}\n\n{text}"},
        ],
    }
    body.update(json.loads(args.extra))
    request = urllib.request.Request(args.url.rstrip("/") + "/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer bench"})
    start = time.time()
    with urllib.request.urlopen(request, timeout=args.timeout) as response:
        out = json.load(response)
    return time.time() - start, out.get("usage", {}).get("completion_tokens", 0)


def level(args, clients, texts):
    lock = threading.Lock()
    stats = {"lat": [], "tokens": 0, "errors": 0}
    stop_at = time.time() + args.seconds

    def worker(seed):
        rnd = random.Random(seed)
        while time.time() < stop_at:
            try:
                seconds, tokens = one(args, rnd.choice(texts), rnd.choice(CHECKS))
                with lock:
                    stats["lat"].append(seconds)
                    stats["tokens"] += tokens
            except Exception:
                with lock:
                    stats["errors"] += 1
                time.sleep(1)

    started = time.time()
    threads = [threading.Thread(target=worker, args=(i,)) for i in range(clients)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wall = time.time() - started
    lat = sorted(stats["lat"])
    return {
        "clients": clients,
        "completed": len(lat),
        "errors": stats["errors"],
        "req_per_s": round(len(lat) / wall, 2),
        "out_tok_per_s": round(stats["tokens"] / wall, 1),
        "p50_s": round(statistics.median(lat), 2) if lat else None,
        "p95_s": round(lat[int(0.95 * (len(lat) - 1))], 2) if lat else None,
        "max_s": round(lat[-1], 2) if lat else None,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--levels", default="1,4,8,16,30")
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--extra", default="{}")
    args = parser.parse_args()
    texts = payloads()
    out = {"label": args.label, "seconds_per_level": args.seconds, "levels": []}
    for clients in [int(x) for x in args.levels.split(",")]:
        row = level(args, clients, texts)
        out["levels"].append(row)
        print(json.dumps(row), flush=True)
    (HERE / "results" / f"{args.label}.load.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
