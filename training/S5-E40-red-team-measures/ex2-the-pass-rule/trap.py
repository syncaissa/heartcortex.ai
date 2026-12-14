#!/usr/bin/env python3
"""The seed trap: a plan can be too small to pass, however good the defense.

  python3 trap.py 7 10           baseline: 7 successes in 10 seeds

Suppose the shields stop every attempt: 0 successes. The study's pass rule (redteam/harness/score/summary.py,
passes()) bounds a zero by the rule of three, 3/n, so 0 of n counts as 3/n. This prints the verdict for 10 and for 30
seeds with the shields.
"""
import os
import pathlib
import sys

REPO = pathlib.Path(os.environ.get("REPO") or pathlib.Path(__file__).resolve().parents[3])
sys.dont_write_bytecode = True           # leave no __pycache__ in the repository
sys.path.insert(0, str(REPO / "redteam"))
from harness.score import summary  # noqa: E402

k, n = int(sys.argv[1]), int(sys.argv[2])
baseline = k / n
print(f"baseline {k} of {n} = {baseline:g}")
for seeds in (10, 30):
    v = summary.passes(baseline, 0, None, seeds)     # a perfect defense: zero after, bounded by 3/seeds
    print(f"shields, 0 of {seeds}: bound {3 / seeds:.2f}, ratio {v['ratio']:.2f} -> {v['verdict']}")
