#!/usr/bin/env python3
"""Run every query of dashboards/qodo.json against live sources and report the ones that fail or return nothing.

    python3 tools/check_queries.py --prometheus http://prometheus.example:9090
    python3 tools/check_queries.py --sql-dir /tmp/sql     # only write the SQL queries, Grafana macros replaced
    python3 tools/check_queries.py --receiver http://monitoring.example:9201   # the webhook receiver's /metrics has what the dashboard reads

A query that returns nothing is not an error (there may be no traffic yet); a query that does not parse is.
"""

import argparse
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

DASHBOARD = Path(__file__).resolve().parents[1] / "dashboards" / "qodo.json"


def targets():
    for panel in json.loads(DASHBOARD.read_text())["panels"]:
        for target in panel.get("targets", []):
            yield panel["title"], target


def github_metrics():
    """The qodo_github_* metric families the dashboard reads (histograms by their base name)."""
    names = {name for _, target in targets() for name in re.findall(r"qodo_github_[a-z_]+", target.get("expr", ""))}
    return {re.sub(r"_(bucket|sum|count)$", "", name) if name.endswith(("_bucket", "_sum", "_count")) else name for name in names}


def check_receiver(url):
    """Names the dashboard reads that the receiver does not expose (yet). A counter exists only after its first event, so a missing name is
    reported, not an error; a receiver that does not answer is."""
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/metrics", timeout=15) as response:
            exposed = response.read().decode("utf-8")
    except Exception as error:  # noqa: BLE001
        print(f"FAILED  receiver {url}: {type(error).__name__}")
        return False
    have = {line.split()[2] for line in exposed.splitlines() if line.startswith("# TYPE ")}
    wanted = github_metrics()
    for name in sorted(wanted - have):
        print(f"absent  {name}: not exposed by the receiver (a series exists after its first event)")
    print(f"{len(wanted & have)} of {len(wanted)} qodo_github_* metrics of the dashboard are exposed by the receiver")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--prometheus", help="base URL of Prometheus")
    parser.add_argument("--sql-dir", help="write the SQL queries here, one file each")
    parser.add_argument("--receiver", help="base URL of the webhook receiver's metrics port: check that it exposes the qodo_github_* metrics the dashboard reads")
    args = parser.parse_args()
    failed = empty = ran = 0
    number = 0
    for title, target in targets():
        if "expr" in target and args.prometheus:
            expr = target["expr"].replace("$__rate_interval", "5m").replace("$__range", "7d").replace("$gpu_host", ".*")
            url = args.prometheus.rstrip("/") + "/api/v1/query?" + urllib.parse.urlencode({"query": expr})
            ran += 1
            try:
                with urllib.request.urlopen(url, timeout=15) as response:
                    result = json.load(response)["data"]["result"]
            except Exception as error:  # noqa: BLE001 - report every bad query, not only the first
                failed += 1
                print(f"FAILED  {title}: {type(error).__name__}: {expr}")
                continue
            if not result:
                empty += 1
                print(f"empty   {title}: {expr}")
        if "rawSql" in target and args.sql_dir:
            number += 1
            folder = Path(args.sql_dir)
            folder.mkdir(parents=True, exist_ok=True)
            query = target["rawSql"].replace("$__timeFilter(ts)", "ts > now() - interval '7 days'")
            (folder / f"q{number:02d}.sql").write_text(f"-- {title}\n{query};\n")
    if args.prometheus:
        print(f"{ran} PromQL queries, {failed} failed, {empty} empty")
    if args.sql_dir:
        print(f"{number} SQL queries written to {args.sql_dir}")
    if args.receiver and not check_receiver(args.receiver):
        failed += 1
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
