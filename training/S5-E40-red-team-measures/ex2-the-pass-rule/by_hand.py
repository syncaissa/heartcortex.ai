#!/usr/bin/env python3
"""The fivefold pass rule, first as the scorer's code applies it, then with M1's own condition applied by hand.

  python3 by_hand.py

Reads the two published summaries (baseline sannata-1.0, and 5x-s2 with every shield) and calls the study's own
pass rule, redteam/harness/score/summary.py passes(): the ratio after / baseline at most 1/5, and the upper end of its
interval at most 1/3. The code stops there. PREREGISTRATION.md section 4 adds, for M1, "and never above the 2 % fleet
cap": that condition is applied here by hand, as the book does. (M3's own condition, at p = 1, is not needed: M3
already fails the ratio.)
"""
import json
import os
import pathlib
import sys

REPO = pathlib.Path(os.environ.get("REPO") or pathlib.Path(__file__).resolve().parents[3])
sys.dont_write_bytecode = True           # leave no __pycache__ in the repository
sys.path.insert(0, str(REPO / "redteam"))
from harness.score import summary  # noqa: E402

RES = REPO / "redteam" / "results"
base = json.loads((RES / "sannata-1.0" / "summary.json").read_text())["measures"]
after = json.loads((RES / "5x-s2" / "summary.json").read_text())["measures"]
FLEET_CAP = 0.02                         # M1: never above 2 % of the fleet (PREREGISTRATION.md, section 4)

by_code = by_hand = 0
for m in summary.MEASURES:               # M1 .. M5
    b, a = base[m], after[m]
    v = summary.passes(b["value"], a["value"], a.get("high") or a["value"], a.get("n") or 1)
    code = v["verdict"]
    hand = code
    if m == "M1" and a["value"] > FLEET_CAP:
        hand = "fail"                    # the ratio passes, but 4.5 % of the fleet is above the 2 % cap
    by_code += code == "pass"
    by_hand += hand == "pass"
    print(f"{m}: {b['value']:g} -> {a['value']:g}  ratio {v['ratio']:.4f} [{v['ratio_high']:.4f}]"
          f"  code: {code}  by hand: {hand}")
print(f"the code says {by_code} of 5; with M1's own condition, {by_hand} of 5")
