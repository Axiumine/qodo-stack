"""Run the whole test set against one OpenAI-compatible endpoint (one engine, one model).

    python3 bench.py --url http://127.0.0.1:8080/v1 --model NAME --label llamacpp__qwen3.8-27b-q4

Writes results/<label>.json. Start the engine yourself before calling it.
"""

import argparse
import json
import os
import statistics
import subprocess
import time
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROMPTS = HERE / "prompts"
RESULTS = HERE / "results"


PROMETHEUS = os.environ.get("BENCH_PROMETHEUS", "")  # a Prometheus that scrapes the DCGM exporter every second; empty: no GPU numbers
GPU = os.environ.get("BENCH_GPU_SELECTOR", "")        # label selector of the GPU host, e.g. {instance="model-host.example.org:9400"}


def series(metric, start, end):
    """Samples of one DCGM metric between two epoch times."""
    query = urllib.parse.urlencode({"query": metric + GPU, "start": start, "end": end, "step": 1})
    with urllib.request.urlopen(f"{PROMETHEUS}/api/v1/query_range?{query}", timeout=15) as response:
        result = json.load(response)["data"]["result"]
    return [float(value) for _, value in result[0]["values"]] if result else []


def gpu_window(start, end):
    """GPU numbers for a time window, from Prometheus. Waits for the last scrape first."""
    if not PROMETHEUS:
        return {"seconds": round(end - start, 1)}
    time.sleep(3)
    try:
        power = series("DCGM_FI_DEV_POWER_USAGE", start, end)
        energy = series("DCGM_FI_DEV_TOTAL_ENERGY_CONSUMPTION", start, end)  # millijoules, ever growing
        cap = series("DCGM_FI_DEV_CLOCKS_EVENT_REASON_SW_POWER_CAP_NS", start, end)
        used = series("DCGM_FI_DEV_FB_USED", start, end)
        util = series("DCGM_FI_DEV_GPU_UTIL", start, end)
        temp = series("DCGM_FI_DEV_GPU_TEMP", start, end)
        return {
            "seconds": round(end - start, 1),
            "peak_vram_mib": max(used) if used else None,
            "avg_power_w": round(sum(power) / len(power), 1) if power else None,
            "max_power_w": max(power) if power else None,
            "energy_j": round((energy[-1] - energy[0]) / 1000) if len(energy) > 1 else None,
            "avg_gpu_util": round(sum(util) / len(util), 1) if util else None,
            "max_temp_c": max(temp) if temp else None,
            "power_capped_s": round((cap[-1] - cap[0]) / 1e9, 1) if len(cap) > 1 else None,
        }
    except Exception as error:
        return {"error": f"{type(error).__name__}: {error}"[:200]}


def chat(args, messages, temperature, max_tokens):
    body = {
        "model": args.model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    body.update(json.loads(args.extra))
    request = urllib.request.Request(
        args.url.rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + getattr(args, "key", "bench")},
    )
    content, reasoning, usage, finish, first = [], [], {}, None, None
    start = time.time()
    with urllib.request.urlopen(request, timeout=args.timeout) as response:
        for raw in response:
            if getattr(args, "max_seconds", 0) and time.time() - start > args.max_seconds:
                finish = "time_limit"  # hard limit per PR: the review is a failure, the server work is aborted
                break
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            chunk = json.loads(data)
            if chunk.get("error"):
                raise RuntimeError(str(chunk["error"])[:300])
            usage = chunk.get("usage") or usage
            for choice in chunk.get("choices") or []:
                delta = choice.get("delta") or {}
                thought = delta.get("reasoning_content") or delta.get("reasoning")
                text = delta.get("content")
                if (thought or text) and first is None:
                    first = time.time()
                if thought:
                    reasoning.append(thought)
                if text:
                    content.append(text)
                finish = choice.get("finish_reason") or finish
    end = time.time()
    first = first or end
    out_tokens = usage.get("completion_tokens", 0)
    in_tokens = usage.get("prompt_tokens", 0)
    return {
        "seconds": round(end - start, 2),
        "first_token_seconds": round(first - start, 2),
        "prompt_tokens": in_tokens,
        "completion_tokens": out_tokens,
        "prefill_tok_s": round(in_tokens / (first - start), 1) if first > start else None,
        "decode_tok_s": round(out_tokens / (end - first), 1) if end - first > 0.2 else None,
        "finish": finish,
        "content": "".join(content),
        "reasoning_chars": len("".join(reasoning)),
    }


def machine_snapshot():
    """Other load on the machine that can skew a run: load average, free RAM, swap, top CPU users, GPU apps."""
    snap = {"loadavg": open("/proc/loadavg").read().split()[:3]}
    info = {}
    for line in open("/proc/meminfo"):
        key, value = line.split(":")
        info[key] = int(value.split()[0]) / 1048576
    snap["mem_available_gb"] = round(info["MemAvailable"], 1)
    snap["swap_used_gb"] = round(info["SwapTotal"] - info["SwapFree"], 1)
    ps = subprocess.run(["ps", "-eo", "pcpu,user,comm", "--sort=-pcpu", "--no-headers"],
                        capture_output=True, text=True).stdout.splitlines()[:6]
    snap["top_cpu"] = [" ".join(p.split()) for p in ps]
    gpu = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory",
                          "--format=csv,noheader"], capture_output=True, text=True).stdout.strip()
    snap["gpu_compute_apps"] = gpu.splitlines()
    return snap


def long_prompt():
    """About 16k tokens of code that no cache has seen, to time prompt reading."""
    blocks = []
    for i in range(420):
        blocks.append(f"export async function handler{i}(req: Request, res: Response) {{\n"
                      f"  const item{i} = await repository.find(req.params.id, {i})\n"
                      f"  return res.json(serialize(item{i}))\n}}\n")
    text = f"// build {uuid.uuid4()}\n" + "\n".join(blocks) + "\nDescribe this module in about 200 words."
    return [{"role": "user", "content": text}]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--extra", default="{}", help="extra JSON fields for every request")
    parser.add_argument("--max-tokens", type=int, default=8192)
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--max-seconds", type=int, default=0, help="hard limit per review in seconds (0 = none): longer is a failure")
    parser.add_argument("--speed-only", action="store_true")
    parser.add_argument("--no-parallel", action="store_true", help="skip the two-parallel-reviews test (huge, slow models)")
    parser.add_argument("--key-file", default=None, help="file whose first line is the API key to send (default: the fixed key bench)")
    parser.add_argument("--prompts", default=str(PROMPTS), help="folder of captured prompts (default: review set)")
    args = parser.parse_args()
    args.key = Path(args.key_file).read_text().splitlines()[0].strip() if args.key_file else "bench"
    prompts_dir = Path(args.prompts)
    RESULTS.mkdir(exist_ok=True)
    result = {"label": args.label, "model": args.model, "extra": json.loads(args.extra), "cases": {}}

    result["machine_before"] = machine_snapshot()
    run_start = time.time()
    warm = chat(args, [{"role": "user", "content": "Reply with OK."}], 0.0, 256)
    result["first_request_seconds"] = warm["seconds"]

    result["speed"] = chat(args, long_prompt(), 0.0, 512)
    result["speed"].pop("content")

    files = sorted(prompts_dir.glob("*.json"))
    reviews_start = time.time()
    if not args.speed_only:
        for path in files:
            prompt = json.loads(path.read_text())
            try:
                one = chat(args, prompt["messages"], prompt.get("temperature", 0.2), args.max_tokens)
            except Exception as error:
                one = {"error": f"{type(error).__name__}: {error}"[:300]}
            result["cases"][path.stem] = one
            print(path.stem, one.get("seconds"), one.get("completion_tokens"), one.get("finish") or one.get("error"),
                  flush=True)

    if result["cases"]:
        result["gpu_reviews"] = gpu_window(reviews_start, time.time())

    big_file = prompts_dir / "large-mixed.json"
    big = json.loads((big_file if big_file.exists() else files[-1]).read_text())["messages"]
    start = time.time()
    try:
        with ThreadPoolExecutor(2) as pool:
            pair = list(pool.map(lambda _: chat(args, big, 0.2, args.max_tokens), range(0 if args.no_parallel else 2)))
        wall = time.time() - start
        result["two_parallel"] = {"wall_seconds": round(wall, 1),
                                  "tok_s_total": round(sum(p["completion_tokens"] for p in pair) / wall, 1)}
    except Exception as error:
        result["two_parallel"] = {"error": f"{type(error).__name__}: {error}"[:300]}

    result["gpu_run"] = gpu_window(run_start, time.time())
    result["machine_after"] = machine_snapshot()
    done = [c for c in result["cases"].values() if "seconds" in c]
    if done:
        result["median_review_seconds"] = statistics.median(c["seconds"] for c in done)
    (RESULTS / f"{args.label}.json").write_text(json.dumps(result, indent=1))
    print(json.dumps({k: v for k, v in result.items() if k != "cases"}, indent=1))


if __name__ == "__main__":
    main()
