"""Recent-vs-old (and per-language) split of the bug matrix that `score.py --matrix` prints for the second CVE set (cases_cve2: the 36 cases of cases_cve are not in it).

    ./score_cve2.sh --matrix            (prints this table after the scorer's own output)
    python3 -B split_cve2.py < matrix.txt

Why: a model may have seen old CVEs and their fixes in training. If a model finds many more of the old ones
(published before 2025, 14 of 74) than of the recent ones (60 of 74), part of its score is memory, not review skill.
Reads only the lines of the matrix ("<case name> | <severity> | found|- | ..."), looks the case up in cases_cve2.
"""

import sys

from cases_cve2 import CASES

BY_NAME = {c["name"]: c for c in CASES if c["bugs"]}
GROUPS = (
    ("recent", lambda c: c["meta"]["period"] == "recent"),
    ("old", lambda c: c["meta"]["period"] == "old"),
    ("JS/TS", lambda c: c["meta"]["language"] in ("JavaScript", "TypeScript")),
    ("Python", lambda c: c["meta"]["language"] == "Python"),
    ("PHP", lambda c: c["meta"]["language"] == "PHP"),
    ("Actions", lambda c: c["meta"]["language"] in ("YAML", "Shell")),
)


def split(text):
    """{label: {group: (found, total)}} from the matrix part of score.py's output."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith("bug | severity | ")), None)
    if start is None:
        raise SystemExit("no matrix in the input: run score.py with --matrix")
    labels = [x.strip() for x in lines[start].split(" | ")[2:]]
    found = {label: set() for label in labels}
    for line in lines[start + 1:]:
        cells = [x.strip() for x in line.split(" | ")]
        if len(cells) != len(labels) + 2 or cells[0] not in BY_NAME:
            continue
        for label, mark in zip(labels, cells[2:]):
            if mark == "found":
                found[label].add(cells[0])
    result = {}
    for label in labels:
        result[label] = {}
        for group, member in GROUPS:
            names = {name for name, c in BY_NAME.items() if member(c)}
            result[label][group] = (len(found[label] & names), len(names))
    return result


def main():
    table = split(sys.stdin.read())
    print("\nlabel | " + " | ".join(group for group, _ in GROUPS))
    for label, row in sorted(table.items()):
        print(f"{label} | " + " | ".join(f"{a}/{b}" for a, b in (row[g] for g, _ in GROUPS)))


if __name__ == "__main__":
    main()
