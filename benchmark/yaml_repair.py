"""Repair the indentation mistakes small models make in PR-Agent's review YAML.

The same function is meant to run in the dispatcher, on answers to PR-Agent /review requests, before PR-Agent
parses them. It only re-indents block scalars (`key: |`) whose content lines sit at or left of their key, and
leaves everything else untouched.
"""

import re

KEYS = (
    "review", "estimated_effort_to_review_[1-5]", "relevant_tests", "key_issues_to_review", "relevant_file",
    "issue_header", "issue_content", "start_line", "end_line", "existing_code", "improved_code",
    "security_concerns", "score", "insights_from_user_answers", "ticket_compliance_check", "risk_level",
    "merge_recommendation", "contribution_time_cost_estimate", "can_be_split", "todo_sections",
)
KEY_LINE = re.compile(r"^(\s*)(- )?(" + "|".join(re.escape(k) for k in KEYS) + r"):(.*)$")
FENCE = re.compile(r"^\s*```")
MAX_KEY_INDENT = 64      # a key indented deeper than this is not a review: the re-indentation would add that much to every line
MAX_GROWTH = 2           # the repaired text may be at most this many times longer than the input; else the text is returned unchanged


def repair(text: str) -> str:
    lines = text.split("\n")
    out = []
    i = 0
    budget = MAX_GROWTH * len(text) + 1024            # characters the result may have (an upper bound on what the shifts add)
    added = 0
    while i < len(lines):
        line = lines[i]
        m = KEY_LINE.match(line)
        if not m or m.group(4).strip() not in ("|", "|-", ">", "|+"):
            out.append(line)
            i += 1
            continue
        # indentation of the key itself ("- key" counts the dash as indentation)
        key_indent = len(m.group(1)) + (2 if m.group(2) else 0)
        if key_indent > MAX_KEY_INDENT:
            out.append(line)
            i += 1
            continue
        want = key_indent + 2
        out.append(line)
        i += 1
        block = []
        while i < len(lines):
            nxt = lines[i]
            if FENCE.match(nxt):
                break
            km = KEY_LINE.match(nxt)
            if km and len(km.group(1)) + (2 if km.group(2) else 0) <= key_indent + 2 and nxt.strip():
                # a known key at the same or an outer level ends the block, unless it is clearly inside code
                break
            block.append(nxt)
            i += 1
        body = [b for b in block if b.strip()]
        if body:
            least = min(len(b) - len(b.lstrip(" ")) for b in body)
            shift = want - least if least < want else 0
            added += shift * len(body)
            if len(text) + added > budget:
                return text                           # would blow up: leave the text alone (the caller keeps the original answer)
            block = [(" " * shift + b) if b.strip() else b for b in block]
        out.extend(block)
    return "\n".join(out)


if __name__ == "__main__":
    sample = """review:
  key_issues_to_review:
    - relevant_file: |
      src/a.ts
      issue_header: |
        Bug
      existing_code: |
  const x = 1
  if (x) {
    go()
  }
      start_line: 3
  security_concerns: |
    No
"""
    import yaml
    fixed = repair(sample)
    data = yaml.safe_load(fixed)
    issue = data["review"]["key_issues_to_review"][0]
    assert issue["relevant_file"].strip() == "src/a.ts", issue
    assert "if (x) {" in issue["existing_code"] and issue["start_line"] == 3, issue
    print("repair self-test ok")
