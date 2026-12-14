#!/usr/bin/env python3
"""Look up the official HEART tests: count them by group, or show one test.

The complete list of tests is Part 9, Section 6 (the normative text). The HEART-Rating metrics
file, heart-rating/metrics/heart-metrics.json, holds the same IDs with the same weights, and says
which tests the test kit runs by itself. This script reads both and checks that they agree.

Usage:
  python3 lookup.py                       # count the tests by group and weight
  python3 lookup.py SEC-03-TOKEN-EXPIRED  # one test: weight, applies to, kind, pass if
  python3 lookup.py SANNATA               # every test whose ID contains SANNATA

Standard library only. Set REPO to the repository root if this folder was moved.
"""
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
PART9 = os.path.join(REPO, "specification_heartcortex", "Version1",
                     "HEART-Part-9-Testing-and-Certification-1.0.md")
METRICS = os.path.join(REPO, "heart-rating", "metrics", "heart-metrics.json")


def spec_tests():
    """Read every test row of Part 9, Section 6. Returns {id: {column name: text}}."""
    text = open(PART9, encoding="utf-8").read()
    sec = text[text.index("## 6. The test groups"):text.index("## 7. The Declaration")]
    tests, head = {}, None
    for line in sec.splitlines():
        if not line.startswith("|"):
            head = None                      # a table ended
            continue
        cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
        if cells[0] == "Test":               # a table header: remember its column names
            head = cells
        elif head and re.fullmatch(r"`[A-Z0-9-]+`", cells[0]):
            tests[cells[0].strip("`")] = dict(zip(head, cells))
    return tests


def plain(s):
    """Drop markdown backticks and bold, so the text reads well in a terminal."""
    return s.replace("`", "").replace("**", "").replace("*", "")


def main():
    spec = spec_tests()
    metrics = json.load(open(METRICS, encoding="utf-8"))
    mt = {t["id"]: t for t in metrics["tests"]}

    # The two lists must be the same: same IDs, same weights (Part 9, Section 6).
    differ = [i for i in set(spec) | set(mt)
              if i not in spec or i not in mt or spec[i]["Weight"] != mt[i]["requirement"]]

    if len(sys.argv) < 2:
        groups = collections.OrderedDict()
        for t in metrics["tests"]:
            g = t["id"].split("-")[0]                     # P2, P3, ... SEC
            groups.setdefault(g, collections.Counter())[t["requirement"]] += 1
        print(f"Metrics {metrics['version']}: {len(mt)} tests; Part 9, Section 6 lists {len(spec)}")
        print("same IDs and weights: " + ("yes" if not differ else "NO: " + ", ".join(sorted(differ))))
        print(f"{'group':6} {'tests':>5} {'critical':>8} {'must':>5} {'should':>6}")
        total = collections.Counter()
        for g in sorted(groups, key=lambda g: (g == "SEC", int(g[1:]) if g != "SEC" else 0)):
            c = groups[g]
            total.update(c)
            print(f"{g:6} {sum(c.values()):5} {c['critical']:8} {c['must']:5} {c['should']:6}")
        print(f"{'all':6} {sum(total.values()):5} {total['critical']:8} {total['must']:5} {total['should']:6}")
        return 0

    want = sys.argv[1].upper()
    hits = [i for i in mt if i == want] or [i for i in mt if want in i]
    if not hits:
        print(f"No test ID contains {want}.")
        return 1
    for tid in hits:
        row, m = spec.get(tid, {}), mt[tid]
        # The kit runs http and builtin tests by itself; manual ones need a tester.
        kind = "hands-on (a tester records it)" if m["kind"] == "manual" else "auto (the test kit runs it)"
        print(tid)
        print(f"  weight      {m['requirement']}")
        print(f"  applies to  {plain(row.get('Applies to', 'All'))}")
        print(f"  kind        {kind}")
        print(f"  pass if     {plain(row.get('Pass if', '(not in Part 9, Section 6)'))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
