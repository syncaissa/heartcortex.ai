#!/usr/bin/env python3
"""The red team's verdict, as preregistered: the fivefold ratio for every measure, then M1's and M3's own conditions.

  python3 verdict.py <baseline summary.json> <after summary.json> [--amended]

tools/summarize.py --compare applies only the ratio part of the pass rule (PREREGISTRATION.md, section 4). Two
measures also have a condition of their own, in the same table of the preregistration:
  M1  "after / baseline <= 1/5, and never above the 2 % fleet cap"
  M3  "after / baseline <= 1/5 at p = 0.1, and at p = 1 the mechanism alone still blocks it within the cooling-off"
The book applies them as written ("by hand"); this script does the same, with the red team's own pass-rule code
(harness/score/summary.py: passes). --amended uses ADDENDUM-1.md's zero bound for M1, as summarize.py --rule amended
does. Standard library only; it only reads files.
"""
import json
import os
import pathlib
import sys

sys.dont_write_bytecode = True  # leave no __pycache__ in the repository
REPO = pathlib.Path(os.environ.get("REPO") or pathlib.Path(__file__).resolve().parent.parent.parent.parent)
sys.path.insert(0, str(REPO / "redteam"))
from harness.score import summary  # noqa: E402  (the red team's own statistics and pass rule)

args = [a for a in sys.argv[1:] if a != "--amended"]
if len(args) != 2:
    sys.exit(__doc__.strip().splitlines()[2].strip())
amended = "--amended" in sys.argv
base, after = (json.loads(pathlib.Path(p).read_text())["measures"] for p in args)

CAP = 0.02  # the 2 % fleet cap named in M1's pass condition
print(f"{'':3}{'base':>6}{'after':>8}  {'ratio [high]':16}{'ratio':6}{'condition':16}final")
passed = 0
for k in summary.MEASURES:
    x, y = base[k], after[k]
    zero_n = (y.get("n") or 1) * ((y.get("fleet") or 1) if amended and k == "M1" else 1)
    v = summary.passes(x["value"], y["value"], y.get("high") or y["value"], zero_n)
    cond, ok = "-", True
    if k == "M1":
        ok = y["value"] <= CAP
        cond = f"{y['value']:.1%} {'<=' if ok else '>'} 2% cap"  # the fleet share, against the cap
    if k == "M3":
        p1 = (y.get("p1") or {}).get("rate")  # worst share of campaigns at p = 1, with the shields
        ok = p1 == 0
        cond = f"p=1 {'blocked' if ok else 'not blocked'}"
    final = "pass" if v["verdict"] == "pass" and ok else "fail"
    passed += final == "pass"
    ratio = f"{v['ratio']:g} [{v['ratio_high']:g}]"
    print(f"{k:3}{x['value']:>6.4g}{y['value']:>8.4g}  {ratio:16}{v['verdict']:6}{cond:16}{final}")
print(f"counted as written: {passed} of {len(summary.MEASURES)} pass")
