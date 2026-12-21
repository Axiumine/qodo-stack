"""List the files each downloads.tsv line would fetch, with sizes, before downloading."""

import fnmatch
import json
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
grand = 0
for line in (HERE / "downloads.tsv").read_text().splitlines():
    if not line.strip() or line.startswith("#"):
        continue
    repo, patterns, tier = line.split("\t")
    try:
        with urllib.request.urlopen(f"https://huggingface.co/api/models/{repo}/tree/main?recursive=1", timeout=30) as r:
            tree = json.load(r)
    except Exception as error:
        print(f"!! {repo}: {error}")
        continue
    files = [f for f in tree if f.get("type") == "file"]
    total = 0
    print(f"== {repo} [{tier}]")
    for pattern in patterns.split():
        hits = [f for f in files if fnmatch.fnmatch(f["path"], pattern)]
        size = sum(f.get("size", 0) for f in hits)
        total += size
        names = ", ".join(f["path"] for f in hits[:3]) + (" ..." if len(hits) > 3 else "")
        print(f"   {pattern:<22} {len(hits)} files {size / 1e9:6.1f} GB  {names if hits else 'NO MATCH'}")
    print(f"   total {total / 1e9:.1f} GB")
    grand += total
print(f"ALL {grand / 1e9:.0f} GB")
sys.exit(0)
