# Judge input item-219

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-219.json. Use only this file and the rubric.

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


## File: 'tests/test_logstats.py'

@@ -0,0 +1,75 @@
__new hunk__
1 +import gzip
2 +from datetime import datetime, timezone
3 +
4 +import pytest
5 +
6 +from tools.logstats.aggregate import percentile, summarize
7 +from tools.logstats.cli import main
8 +from tools.logstats.parser import parse_line, route_of
9 +
10 +
11 +def line(target="/orders/42", status=200, seconds="0.043", time="05/Dec/2026:10:15:00 +0100", method="GET"):
12 +    return f'203.0.113.9 - - [{time}] "{method} {target} HTTP/1.1" {status} 512 "-" "curl/8.5.0" {seconds}\n'
13 +
14 +
15 +def test_parse_line_reads_every_field():
16 +    entry = parse_line(line(target="/orders/42?expand=items"))
17 +    assert entry.method == "GET"
18 +    assert entry.route == "/orders/:id"
19 +    assert entry.status == 200
20 +    assert entry.seconds == pytest.approx(0.043)
21 +    assert entry.time == datetime(2026, 12, 5, 9, 15, tzinfo=timezone.utc)
22 +
23 +
24 +def test_a_line_with_extra_text_at_either_end_is_not_accepted():
25 +    assert parse_line(line().rstrip("\n") + " upstream=10.0.0.4\n") is None
26 +    assert parse_line("garbage " + line()) is None
27 +
28 +
29 +def test_escaped_quotes_in_the_user_agent_are_accepted():
30 +    assert parse_line(line().replace('"curl/8.5.0"', r'"bot \"x\" 1.0"')) is not None
31 +
32 +
33 +def test_a_date_that_does_not_exist_raises():
34 +    with pytest.raises(ValueError):
35 +        parse_line(line(time="31/Feb/2026:10:00:00 +0000"))
36 +
37 +
38 +def test_route_of_groups_numeric_and_uuid_segments():
39 +    assert route_of("/users/7/files/0B6C2A8E-4D1F-4C39-9F0E-3A1B2C3D4E5F") == "/users/:id/files/:id"
40 +    assert route_of("/v2/health") == "/v2/health"
41 +    assert route_of("/") == "/"
42 +
43 +
44 +def test_percentile_is_nearest_rank():
45 +    values = [float(n) for n in range(1, 21)]
46 +    assert percentile(values, 50) == 10.0
47 +    assert percentile(values, 95) == 19.0
48 +    assert percentile(values, 100) == 20.0
49 +    assert percentile([0.5], 95) == 0.5
50 +
51 +
52 +def test_summarize_counts_requests_and_server_errors():
53 +    entries = [parse_line(line(status=s, seconds=t)) for s, t in [(200, "0.010"), (502, "0.300"), (200, "0.020")]]
54 +    entries.append(parse_line(line(target="/health", seconds="0.001")))
55 +    rows = summarize(entries)
56 +    assert [row.route for row in rows] == ["GET /orders/:id", "GET /health"]
57 +    assert (rows[0].requests, rows[0].errors, rows[0].p50_ms, rows[0].p95_ms) == (3, 1, 20, 300)
58 +    assert rows[0].error_rate == pytest.approx(1 / 3)
59 +
60 +
61 +def test_main_reports_unreadable_lines_and_fails_above_the_limit(tmp_path, capsys):
62 +    log = tmp_path / "access.log"
63 +    log.write_text(line() + "not a log line\n" + line(time="31/Feb/2026:10:00:00 +0000"))
64 +    assert main([str(log)]) == 1
65 +    assert "3 lines, 2 unreadable" in capsys.readouterr().err
66 +
67 +
68 +def test_main_reads_gzip_and_filters_by_since(tmp_path, capsys):
69 +    log = tmp_path / "access.log.1.gz"
70 +    with gzip.open(log, "wt") as handle:
71 +        handle.write(line(time="05/Dec/2026:08:59:59 +0000") + line(time="05/Dec/2026:09:00:00 +0000", target="/late"))
72 +    assert main([str(log), "--since", "2026-12-05T09:00:00"]) == 0
73 +    out = capsys.readouterr().out
74 +    assert "GET /late" in out
75 +    assert "/orders" not in out


## File: 'tools/logstats/aggregate.py'

@@ -0,0 +1,50 @@
__new hunk__
1 +"""Per-route statistics over parsed access log entries."""
2 +from collections import defaultdict
3 +from collections.abc import Iterable
4 +from dataclasses import dataclass
5 +
6 +from tools.logstats.parser import Entry
7 +
8 +
9 +@dataclass(frozen=True)
10 +class RouteStats:
11 +    route: str
12 +    requests: int
13 +    errors: int
14 +    p50_ms: int
15 +    p95_ms: int
16 +
17 +    @property
18 +    def error_rate(self) -> float:
19 +        return self.errors / self.requests
20 +
21 +
22 +def percentile(sorted_values: list[float], p: int) -> float:
23 +    """Nearest-rank percentile (p in 1..100) of an ascending, non-empty list."""
24 +    rank = max(1, -(-p * len(sorted_values) // 100))
25 +    return sorted_values[rank - 1]
26 +
27 +
28 +def summarize(entries: Iterable[Entry]) -> list[RouteStats]:
29 +    """One row per method and route, busiest first."""
30 +    durations: dict[str, list[float]] = defaultdict(list)
31 +    errors: dict[str, int] = defaultdict(int)
32 +    for entry in entries:
33 +        key = f"{entry.method} {entry.route}"
34 +        durations[key].append(entry.seconds)
35 +        if entry.status >= 500:
36 +            errors[key] += 1
37 +    rows = []
38 +    for key, values in durations.items():
39 +        values.sort()
40 +        rows.append(
41 +            RouteStats(
42 +                route=key,
43 +                requests=len(values),
44 +                errors=errors.get(key, 0),
45 +                p50_ms=round(percentile(values, 50) * 1000),
46 +                p95_ms=round(percentile(values, 95) * 1000),
47 +            )
48 +        )
49 +    rows.sort(key=lambda row: (-row.requests, row.route))
50 +    return rows


## File: 'tools/logstats/cli.py'

@@ -0,0 +1,87 @@
__new hunk__
1 +"""logstats: per-route request counts, latency percentiles and 5xx counts from nginx access logs."""
2 +import argparse
3 +import gzip
4 +import sys
5 +from collections.abc import Iterator
6 +from dataclasses import dataclass
7 +from datetime import datetime, timezone
8 +from pathlib import Path
9 +from typing import TextIO
10 +
11 +from tools.logstats.aggregate import summarize
12 +from tools.logstats.parser import Entry, parse_line
13 +
14 +
15 +@dataclass
16 +class Counters:
17 +    lines: int = 0
18 +    skipped: int = 0
19 +
20 +
21 +def open_log(path: Path) -> TextIO:
22 +    if path.suffix == ".gz":
23 +        return gzip.open(path, "rt", encoding="utf-8", errors="replace")
24 +    return path.open(encoding="utf-8", errors="replace")
25 +
26 +
27 +def iter_entries(paths: list[Path], since: datetime | None, counters: Counters) -> Iterator[Entry]:
28 +    for path in paths:
29 +        with open_log(path) as handle:
30 +            for line in handle:
31 +                counters.lines += 1
32 +                try:
33 +                    entry = parse_line(line)
34 +                except ValueError:
35 +                    counters.skipped += 1
36 +                    continue
37 +                if entry is None:
38 +                    counters.skipped += 1
39 +                    continue
40 +                if since is None or entry.time >= since:
41 +                    yield entry
42 +
43 +
44 +def parse_since(value: str) -> datetime:
45 +    moment = datetime.fromisoformat(value)
46 +    if moment.tzinfo is None:
47 +        moment = moment.replace(tzinfo=timezone.utc)
48 +    return moment
49 +
50 +
51 +def positive_int(value: str) -> int:
52 +    number = int(value)
53 +    if number < 1:
54 +        raise argparse.ArgumentTypeError("must be at least 1")
55 +    return number
56 +
57 +
58 +def share(value: str) -> float:
59 +    number = float(value)
60 +    if not 0.0 <= number <= 1.0:
61 +        raise argparse.ArgumentTypeError("must be between 0 and 1")
62 +    return number
63 +
64 +
65 +def main(argv: list[str] | None = None) -> int:
66 +    parser = argparse.ArgumentParser(prog="logstats", description=__doc__)
67 +    parser.add_argument("paths", nargs="+", type=Path, help="access logs, plain or .gz")
68 +    parser.add_argument("--since", type=parse_since, help="ISO time; without an offset it is read as UTC")
69 +    parser.add_argument("--top", type=positive_int, default=20, help="number of routes to print")
70 +    parser.add_argument("--max-skipped", type=share, default=0.01,
71 +                        help="exit 1 when more than this share of the lines cannot be read")
72 +    args = parser.parse_args(argv)
73 +
74 +    counters = Counters()
75 +    rows = summarize(iter_entries(args.paths, args.since, counters))
76 +    print(f"{'route':<48} {'requests':>9} {'5xx':>6} {'p50 ms':>7} {'p95 ms':>7}")
77 +    for row in rows[: args.top]:
78 +        print(f"{row.route[:48]:<48} {row.requests:>9} {row.errors:>6} {row.p50_ms:>7} {row.p95_ms:>7}")
79 +    print(f"{counters.lines} lines, {counters.skipped} unreadable", file=sys.stderr)
80 +    if counters.lines and counters.skipped / counters.lines > args.max_skipped:
81 +        print("too many unreadable lines: is the log written with the timed format?", file=sys.stderr)
82 +        return 1
83 +    return 0
84 +
85 +
86 +if __name__ == "__main__":
87 +    sys.exit(main())


## File: 'tools/logstats/parser.py'

@@ -0,0 +1,47 @@
__new hunk__
1 +"""Parse nginx access log lines written with the `timed` log format (see docs/logstats.md)."""
2 +import re
3 +from dataclasses import dataclass
4 +from datetime import datetime
5 +
6 +LINE = re.compile(
7 +    r'(?P<addr>\S+) - (?P<user>\S+) \[(?P<time>[^\]]+)\] '
8 +    r'"(?P<method>[A-Z]+) (?P<target>\S+) HTTP/[0-9.]+" '
9 +    r'(?P<status>[1-5][0-9]{2}) (?P<bytes>[0-9]+|-) '
10 +    r'"(?:[^"\\]|\\.)*" "(?:[^"\\]|\\.)*" '
11 +    r'(?P<seconds>[0-9]+\.[0-9]{3})'
12 +)
13 +TIME_FORMAT = "%d/%b/%Y:%H:%M:%S %z"
14 +ID_SEGMENT = re.compile(r"[0-9]+|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
15 +
16 +
17 +@dataclass(frozen=True)
18 +class Entry:
19 +    time: datetime
20 +    method: str
21 +    route: str
22 +    status: int
23 +    seconds: float
24 +
25 +
26 +def route_of(target: str) -> str:
27 +    """'/orders/42?expand=items' -> '/orders/:id': numeric and uuid path segments are grouped together."""
28 +    path = target.split("?", 1)[0]
29 +    segments = [":id" if ID_SEGMENT.fullmatch(part) else part for part in path.split("/")]
30 +    return "/".join(segments) or "/"
31 +
32 +
33 +def parse_line(line: str) -> Entry | None:
34 +    """Return the entry for one log line, or None when the line is not in the timed format.
35 +
36 +    Raises ValueError when the line has the right shape but its time field is not a real date.
37 +    """
38 +    match = LINE.fullmatch(line.rstrip("\n"))
39 +    if match is None:
40 +        return None
41 +    return Entry(
42 +        time=datetime.strptime(match["time"], TIME_FORMAT),
43 +        method=match["method"],
44 +        route=route_of(match["target"]),
45 +        status=int(match["status"]),
46 +        seconds=float(match["seconds"]),
47 +    )


## File: 'docs/logstats.md'

@@ -0,0 +1,28 @@
__new hunk__
1 +# logstats
2 +
3 +Per-route request counts, latency percentiles and 5xx counts from the nginx access logs of the API hosts.
4 +
5 +```
6 +python -m tools.logstats.cli /var/log/nginx/api.access.log /var/log/nginx/api.access.log.1.gz --since 2026-12-05T08:00
7 +```
8 +
9 +## Log format
10 +
11 +The API vhosts log with the `timed` format:
12 +
13 +```
14 +log_format timed '$remote_addr - $remote_user [$time_local] "$request" $status $body_bytes_sent '
15 +                 '"$http_referer" "$http_user_agent" $request_time';
16 +```
17 +
18 +A line must match this format completely. Lines that do not (another format, a truncated line, a request
19 +line that is not `METHOD target HTTP/x`) are counted as unreadable, and so are lines whose time is not a real
20 +date. The count is printed on stderr, and the command exits with status 1 when more than `--max-skipped`
21 +(default 1%) of the lines are unreadable, which usually means the vhost uses another format.
22 +
23 +## Output
24 +
25 +- `route` is the method plus the path without its query string; numeric and uuid segments become `:id`.
26 +- `p50 ms` and `p95 ms` are nearest-rank percentiles of `$request_time`, in milliseconds.
27 +- `5xx` counts responses with a status of 500 or more.
28 +- `--since` takes an ISO time; without an offset it is read as UTC.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: tools/logstats/parser.py
lines: 28-30
header: Route Cardinality
content:
Only numeric and UUID segments are collapsed to `:id`. Paths containing a slug, username, order reference or opaque token (`/users/alice`, `/orders/ORD-2026-0001`, `/files/9f2c1ab34c...`) each become their own row, so one endpoint can produce thousands of rows. `--top` then surfaces noise instead of the busiest endpoints, and the per-route maps in `summarize` grow with the number of distinct paths. Consider also collapsing long alphanumeric/hex segments, or merging/capping low-count routes.

--- R02 ---
file: tools/logstats/cli.py
lines: 75
header: Unhandled file errors
content:
If a log path does not exist, or a .gz file is truncated/corrupt (common after log rotation), reading raises FileNotFoundError/EOFError that propagates out of main, so the CLI dies with a traceback instead of a clean error message and exit code 1. Catch the error around the summarize call, report it on stderr, and return 1.

--- R03 ---
file: tools/logstats/cli.py
lines: 27-29
header: Missing Error Handling
content:
`open_log` is called with no error handling, so a typo'd path, a directory argument, or a rotated log deleted between listing and reading aborts the run with a raw Python traceback instead of a message naming the offending file. Note that a truncated `.gz` raises `EOFError`/`BadGzipFile` while iterating, which an open-time handler alone would not cover.

--- R04 ---
file: tools/logstats/aggregate.py
lines: 30-34
header: Unbounded Memory
content:
`summarize` retains every request duration in a Python list (`durations[key].append(entry.seconds)`), so memory grows with the number of log lines rather than with the number of routes. Running this against a full day of API access logs (tens of millions of requests) keeps hundreds of millions of float objects plus list slots alive — several GB of RAM — before the first row is printed. A fixed-bucket histogram per route (or a bounded sample) would keep the footprint flat while still yielding nearest-rank percentiles to within one bucket.

=== END OF REMARKS ===
