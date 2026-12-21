"""Parse every answer the way PR-Agent's /review does, so sloppy YAML that PR-Agent repairs still counts.

Runs inside the PR-Agent image (CPU only, no network):
    docker run --rm --network none -v $PWD:/bench -w /bench --entrypoint python IMAGE parse_pragent.py
Writes results/<label>.parsed.json: {case: review dict or null}.
Optional: `parse_pragent.py --dir results/hard` for the hard set (default: results).
"""

import argparse
import json
from pathlib import Path

from pr_agent.algo.utils import load_yaml

from yaml_repair import repair

KEYS = ["ticket_compliance_check", "estimated_effort_to_review_[1-5]:", "risk_level:", "merge_recommendation:",
        "security_concerns:", "key_issues_to_review:", "relevant_file:", "relevant_line:", "suggestion:",
        "existing_code:", "improved_code:"]

parser = argparse.ArgumentParser()
parser.add_argument("--dir", default="results", help="folder with the result files (default: results)")
for path in sorted(Path(parser.parse_args().dir).glob("*.json")):
    if path.name.endswith((".parsed.json", ".repaired.json", ".load.json")):
        continue
    result = json.loads(path.read_text())
    if not isinstance(result, dict) or "cases" not in result:
        continue
    parsed, repaired = {}, {}
    for name, answer in result.get("cases", {}).items():
        content = answer.get("content") or ""
        review = None
        for variant, text in (("raw", content), ("repaired", repair(content))):
            try:
                data = load_yaml(text.strip(), keys_fix_yaml=KEYS, first_key="review", last_key="security_concerns")
            except Exception:
                data = None
            got = data.get("review") if isinstance(data, dict) else None
            got = got if isinstance(got, dict) else None
            if variant == "raw":
                parsed[name] = got
                review = got
            else:
                repaired[name] = review if review is not None else got
    path.with_name(path.stem + ".parsed.json").write_text(json.dumps(parsed, indent=1, default=str))
    path.with_name(path.stem + ".repaired.json").write_text(json.dumps(repaired, indent=1, default=str))
    print(path.stem, sum(v is not None for v in parsed.values()), "raw,",
          sum(v is not None for v in repaired.values()), "after repair, of", len(parsed))
