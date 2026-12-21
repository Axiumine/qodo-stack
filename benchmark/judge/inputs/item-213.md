# Judge input item-213

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-213.json. Use only this file and the rubric.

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


## File: 'tests/test_linkcheck.py'

@@ -0,0 +1,106 @@
__new hunk__
1 +import asyncio
2 +
3 +import httpx
4 +
5 +from tools.linkcheck.crawler import MAX_PAGE_BYTES, Crawler, fetch_sitemap
6 +from tools.linkcheck.links import extract_links
7 +
8 +SITE = "https://www.acme.example"
9 +
10 +PAGES = {
11 +    "/sitemap.txt": (200, "text/plain", f"{SITE}/\n\n{SITE}/pricing\n{SITE}/\n"),
12 +    "/": (200, "text/html", '<a href="/pricing">p</a><a href="/about#team">a</a><a href="https://other.example/x">o</a>'),
13 +    "/pricing": (200, "text/html; charset=utf-8", '<a href="/">home</a><a href="/gone">old</a><a href="mailto:x@y">m</a>'),
14 +    "/about": (200, "text/html", '<a href="/deeper">not followed at depth 1</a>'),
15 +    "/gone": (404, "text/html", "missing"),
16 +}
17 +
18 +
19 +def transport(seen=None):
20 +    def handler(request: httpx.Request) -> httpx.Response:
21 +        if seen is not None:
22 +            seen.append(request.url.path)
23 +        if request.url.host != "www.acme.example":
24 +            raise AssertionError(f"left the site: {request.url}")
25 +        status, content_type, body = PAGES.get(request.url.path, (404, "text/plain", ""))
26 +        return httpx.Response(status, headers={"content-type": content_type}, text=body)
27 +
28 +    return httpx.MockTransport(handler)
29 +
30 +
31 +def crawl(seen=None, **options):
32 +    async def go():
33 +        async with httpx.AsyncClient(transport=transport(seen)) as client:
34 +            urls = await fetch_sitemap(client, f"{SITE}/sitemap.txt")
35 +            return await Crawler(client, "www.acme.example", **options).run(urls)
36 +
37 +    return asyncio.run(go())
38 +
39 +
40 +def test_extract_links_keeps_same_site_http_links_in_order():
41 +    html = ('<a href="b">1</a><a href="/c#x">2</a><a href="b">dup</a><a href="javascript:alert(1)">3</a>'
42 +            '<a href="//evil.example/">4</a><a href="http://[broken">5</a><a>6</a><A HREF=" /d ">7</A>')
43 +    assert extract_links(f"{SITE}/a/", html, "www.acme.example") == [f"{SITE}/a/b", f"{SITE}/c", f"{SITE}/d"]
44 +
45 +
46 +def test_crawl_reports_every_page_and_link_once():
47 +    seen = []
48 +    results = crawl(seen)
49 +    assert [(r.url, r.status) for r in results] == [
50 +        (f"{SITE}/", 200), (f"{SITE}/about", 200), (f"{SITE}/gone", 404), (f"{SITE}/pricing", 200),
51 +    ]
52 +    assert sorted(seen) == ["/", "/about", "/gone", "/pricing", "/sitemap.txt"]
53 +    assert [r.url for r in results if not r.ok] == [f"{SITE}/gone"]
54 +
55 +
56 +def test_depth_zero_checks_only_the_sitemap_pages():
57 +    assert [r.url for r in crawl(max_depth=0)] == [f"{SITE}/", f"{SITE}/pricing"]
58 +
59 +
60 +def test_network_errors_are_reported_as_broken():
61 +    def handler(request):
62 +        raise httpx.ConnectError("refused", request=request)
63 +
64 +    async def go():
65 +        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
66 +            return await Crawler(client, "www.acme.example").run([f"{SITE}/"])
67 +
68 +    [result] = asyncio.run(go())
69 +    assert result.status is None and not result.ok
70 +    assert result.error.startswith("ConnectError")
71 +
72 +
73 +def test_concurrency_is_bounded():
74 +    active = 0
75 +    peak = 0
76 +
77 +    async def handler(request):
78 +        nonlocal active, peak
79 +        active += 1
80 +        peak = max(peak, active)
81 +        await asyncio.sleep(0.01)
82 +        active -= 1
83 +        return httpx.Response(200, headers={"content-type": "text/plain"})
84 +
85 +    async def go():
86 +        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
87 +            return await Crawler(client, "www.acme.example", concurrency=3).run([f"{SITE}/{n}" for n in range(20)])
88 +
89 +    assert len(asyncio.run(go())) == 20
90 +    assert peak == 3
91 +
92 +
93 +def test_only_the_first_part_of_a_huge_page_is_scanned():
94 +    filler = "x" * MAX_PAGE_BYTES
95 +    body = f'<a href="/early">e</a>{filler}<a href="/late">l</a>'
96 +
97 +    def handler(request):
98 +        if request.url.path == "/big":
99 +            return httpx.Response(200, headers={"content-type": "text/html"}, text=body)
100 +        return httpx.Response(200, headers={"content-type": "text/plain"})
101 +
102 +    async def go():
103 +        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
104 +            return await Crawler(client, "www.acme.example").run([f"{SITE}/big"])
105 +
106 +    assert [r.url for r in asyncio.run(go())] == [f"{SITE}/big", f"{SITE}/early"]


## File: 'tools/linkcheck/__main__.py'

@@ -0,0 +1,54 @@
__new hunk__
1 +"""python -m tools.linkcheck https://www.acme.example/sitemap.txt"""
2 +import argparse
3 +import asyncio
4 +import sys
5 +from urllib.parse import urlsplit
6 +
7 +import httpx
8 +
9 +from tools.linkcheck.crawler import Crawler, fetch_sitemap
10 +
11 +USER_AGENT = "acme-linkcheck/1.0"
12 +
13 +
14 +def bounded(low: int, high: int):
15 +    def parse(text: str) -> int:
16 +        value = int(text)
17 +        if not low <= value <= high:
18 +            raise argparse.ArgumentTypeError(f"must be between {low} and {high}")
19 +        return value
20 +
21 +    return parse
22 +
23 +
24 +async def check_site(sitemap_url: str, concurrency: int, depth: int) -> int:
25 +    site_host = urlsplit(sitemap_url).hostname
26 +    if site_host is None:
27 +        print("the sitemap URL must be absolute", file=sys.stderr)
28 +        return 2
29 +    timeout = httpx.Timeout(10.0, connect=5.0)
30 +    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
31 +        try:
32 +            urls = await fetch_sitemap(client, sitemap_url)
33 +        except httpx.HTTPError as exc:
34 +            print(f"cannot read the sitemap: {exc}", file=sys.stderr)
35 +            return 2
36 +        results = await Crawler(client, site_host, concurrency=concurrency, max_depth=depth).run(urls)
37 +    broken = [result for result in results if not result.ok]
38 +    for result in broken:
39 +        print(f"BROKEN {result.status or '-'} {result.url} {result.error or ''}".rstrip())
40 +    print(f"checked {len(results)} links, {len(broken)} broken")
41 +    return 1 if broken else 0
42 +
43 +
44 +def main() -> int:
45 +    parser = argparse.ArgumentParser(description="Report broken pages and same-site links of a text sitemap.")
46 +    parser.add_argument("sitemap_url")
47 +    parser.add_argument("--concurrency", type=bounded(1, 32), default=8)
48 +    parser.add_argument("--depth", type=bounded(0, 3), default=1)
49 +    args = parser.parse_args()
50 +    return asyncio.run(check_site(args.sitemap_url, args.concurrency, args.depth))
51 +
52 +
53 +if __name__ == "__main__":
54 +    sys.exit(main())


## File: 'tools/linkcheck/crawler.py'

@@ -0,0 +1,89 @@
__new hunk__
1 +"""Check every page of a text sitemap and the same-site links found on those pages."""
2 +from __future__ import annotations
3 +
4 +import asyncio
5 +from dataclasses import dataclass
6 +
7 +import httpx
8 +
9 +from tools.linkcheck.links import extract_links
10 +
11 +MAX_PAGE_BYTES = 2 * 1024 * 1024
12 +
13 +
14 +@dataclass(frozen=True)
15 +class LinkResult:
16 +    url: str
17 +    status: int | None
18 +    error: str | None = None
19 +
20 +    @property
21 +    def ok(self) -> bool:
22 +        return self.error is None and self.status is not None and self.status < 400
23 +
24 +
25 +async def fetch_sitemap(client: httpx.AsyncClient, sitemap_url: str) -> list[str]:
26 +    """A text sitemap holds one absolute URL per line."""
27 +    response = await client.get(sitemap_url)
28 +    response.raise_for_status()
29 +    return [line.strip() for line in response.text.splitlines() if line.strip()]
30 +
31 +
32 +async def read_limited(response: httpx.Response, limit: int) -> bytes:
33 +    chunks: list[bytes] = []
34 +    size = 0
35 +    async for chunk in response.aiter_bytes():
36 +        chunks.append(chunk)
37 +        size += len(chunk)
38 +        if size >= limit:
39 +            break
40 +    return b"".join(chunks)[:limit]
41 +
42 +
43 +class Crawler:
44 +    def __init__(self, client: httpx.AsyncClient, site_host: str, concurrency: int = 8, max_depth: int = 1) -> None:
45 +        self.client = client
46 +        self.site_host = site_host
47 +        self.max_depth = max_depth
48 +        self.semaphore = asyncio.Semaphore(concurrency)
49 +        self.seen: set[str] = set()
50 +        self.results: dict[str, LinkResult] = {}
51 +
52 +    async def check(self, url: str, collect: bool) -> list[str]:
53 +        """Fetch `url`, record its outcome and return the links to follow (only when `collect`)."""
54 +        async with self.semaphore:
55 +            try:
56 +                async with self.client.stream("GET", url) as response:
57 +                    self.results[url] = LinkResult(url, response.status_code)
58 +                    html = response.headers.get("content-type", "").startswith("text/html")
59 +                    if not (collect and html and response.status_code < 400):
60 +                        return []
61 +                    body = await read_limited(response, MAX_PAGE_BYTES)
62 +                    text = body.decode(response.encoding or "utf-8", errors="replace")
63 +                    return extract_links(str(response.url), text, self.site_host)
64 +            except httpx.HTTPError as exc:
65 +                self.results[url] = LinkResult(url, None, f"{type(exc).__name__}: {exc}")
66 +                return []
67 +
68 +    async def visit(self, url: str, depth: int) -> None:
69 +        links = await self.check(url, collect=depth < self.max_depth)
70 +        fresh = []
71 +        for link in links:
72 +            if link in self.seen:
73 +                continue
74 +            self.seen.add(link)
75 +            fresh.append(link)
76 +        await self.visit_all(fresh, depth + 1)
77 +
78 +    async def visit_all(self, urls: list[str], depth: int) -> None:
79 +        tasks = [asyncio.create_task(self.visit(url, depth)) for url in urls]
80 +        outcomes = await asyncio.gather(*tasks, return_exceptions=True)
81 +        for url, outcome in zip(urls, outcomes):
82 +            if isinstance(outcome, BaseException):
83 +                self.results[url] = LinkResult(url, None, f"crashed: {outcome!r}")
84 +
85 +    async def run(self, start_urls: list[str]) -> list[LinkResult]:
86 +        unique = [url for url in dict.fromkeys(start_urls) if url not in self.seen]
87 +        self.seen.update(unique)
88 +        await self.visit_all(unique, 0)
89 +        return sorted(self.results.values(), key=lambda result: result.url)


## File: 'tools/linkcheck/links.py'

@@ -0,0 +1,36 @@
__new hunk__
1 +"""Extract same-site links from an HTML page."""
2 +from html.parser import HTMLParser
3 +from urllib.parse import urldefrag, urljoin, urlsplit
4 +
5 +WEB_SCHEMES = ("http", "https")
6 +
7 +
8 +class _AnchorParser(HTMLParser):
9 +    def __init__(self) -> None:
10 +        super().__init__(convert_charrefs=True)
11 +        self.hrefs: list[str] = []
12 +
13 +    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
14 +        if tag != "a":
15 +            return
16 +        for name, value in attrs:
17 +            if name == "href" and value and value.strip():
18 +                self.hrefs.append(value.strip())
19 +
20 +
21 +def extract_links(page_url: str, html: str, site_host: str) -> list[str]:
22 +    """Absolute http(s) links of `html` that point to `site_host`, without fragments, in page order."""
23 +    parser = _AnchorParser()
24 +    parser.feed(html)
25 +    parser.close()
26 +    links: list[str] = []
27 +    for href in parser.hrefs:
28 +        try:
29 +            absolute, _fragment = urldefrag(urljoin(page_url, href))
30 +            parts = urlsplit(absolute)
31 +        except ValueError:
32 +            continue
33 +        if parts.scheme not in WEB_SCHEMES or parts.hostname != site_host:
34 +            continue
35 +        links.append(absolute)
36 +    return list(dict.fromkeys(links))


## File: 'docs/linkcheck.md'

@@ -0,0 +1,13 @@
__new hunk__
1 +# Link check
2 +
3 +`python -m tools.linkcheck https://www.acme.example/sitemap.txt` fetches the text sitemap (one URL per line),
4 +requests every page in it and every link on those pages that points to the same host, and prints the broken ones
5 +(status 400 or more, or a network error). The exit code is 1 when anything is broken, so CI can run it after a
6 +deploy.
7 +
8 +- `--concurrency N` (1-32, default 8): requests in flight at once.
9 +- `--depth N` (0-3, default 1): 0 checks only the sitemap pages; 1 also checks the links found on them; 2 and 3
10 +  follow links found on those pages too. Every URL is requested once.
11 +- Links to other hosts, `mailto:` and `javascript:` links are ignored; fragments are dropped.
12 +- Only the first 2 MiB of a page are scanned for links.
13 +- Redirects are followed and the final status is reported. Timeouts: 5 s to connect, 10 s per read.


## File: 'pyproject.toml'

@@ -3,9 +3,9 @@ 
__new hunk__
3  version = "0.1.0"
4  requires-python = ">=3.12"
5  
6  [project.optional-dependencies]
7 +dev = ["httpx==0.27.2", "pytest==8.3.3", "ruff==0.7.1"]
8  
9  [tool.pytest.ini_options]
10  pythonpath = ["."]
11  testpaths = ["tests"]
__old hunk__
 version = "0.1.0"
 requires-python = ">=3.12"
 
 [project.optional-dependencies]
-dev = ["pytest==8.3.3", "ruff==0.7.1"]
 
 [tool.pytest.ini_options]
 pythonpath = ["."]
 testpaths = ["tests"]
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: tools/linkcheck/crawler.py
lines: 29
header: Unvalidated Sitemap Entries
content:
`fetch_sitemap` returns every non-empty line verbatim and `Crawler.check` then requests each one with no scheme or host check (only links discovered *on pages* are filtered by `site_host`). A sitemap containing relative paths, `javascript:`/`ftp:` entries, or internal addresses causes httpx to raise, and those entries are then printed as "BROKEN" with a confusing transport error instead of being skipped. Filtering to absolute http(s) URLs up front avoids both the misleading report and the outbound requests to unrelated schemes/hosts.

--- R02 ---
file: tools/linkcheck/crawler.py
lines: 58
header: Case-Sensitive Content-Type Match
content:
The HTML check compares the raw `content-type` header with `startswith("text/html")`. Media types are case-insensitive, so a page served as `Content-Type: Text/HTML; charset=utf-8` (or an XHTML page served as `application/xhtml+xml`) is treated as non-HTML: its links are never collected and the page is silently excluded from the crawl. The result is a false "0 broken" report rather than an error, so broken links on such pages go undetected.

--- R03 ---
file: tools/linkcheck/crawler.py
lines: 78-83
header: Unbounded Task Creation
content:
`visit_all` builds one `asyncio.Task` per URL and gathers them all before returning anything. The semaphore only limits in-flight requests, not the number of live tasks, so a sitemap with tens of thousands of entries (or a depth of 2-3 on a well-linked site) materialises every task, coroutine frame and `LinkResult` at once. This only bites on large sites, but it turns a bounded crawl into a memory spike on the runner. Batching the gather keeps peak parallelism unchanged while bounding memory.

--- R04 ---
file: tools/linkcheck/__main__.py
lines: 16
header: Unhandled ValueError
content:
The `bounded` type function calls `int(text)` without catching `ValueError`. argparse only catches `ArgumentTypeError` from type callables, so passing a non-integer value (e.g. `--concurrency abc`) crashes with a raw traceback instead of printing a clean usage error. Wrap the `int()` call in a `try/except ValueError` and re-raise as `argparse.ArgumentTypeError`.

--- R05 ---
file: tools/linkcheck/crawler.py
lines: 68-76
header: Possible Bug
content:
With `--depth 2` or `--depth 3`, which links get expanded depends on response timing. Each page recurses in its own task, so the crawl goes depth-first by completion order, not level by level. A URL is added to `seen` at whatever depth reaches it first, and `collect` is decided from that depth. Later discoveries at a shallower depth are skipped by the `seen` check, so the URL is never expanded. Example with `--depth 2`: the sitemap lists P1 and P2. P1 links to U and responds slowly. P2 links to X and X links to U, and both respond quickly. U is first reached at depth 2, so its links are not collected. When P1 finishes, U is already in `seen`. The links on U lie within depth 2 of P1 and are never checked, so broken links there go unreported and the result differs between runs. Depth 0 and 1 are not affected, and the tests only cover those. Process the crawl level by level (breadth-first), for example with one frontier per depth, so each URL is first seen at its minimum depth.

=== END OF REMARKS ===
