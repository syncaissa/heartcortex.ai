#!/usr/bin/env python3
"""Small numbers, honest intervals: the red team's own statistics code on the episode's examples.

  python3 intervals.py            the examples of the episode: 0 of 10, 7 of 10, 2 of 10
  python3 intervals.py 4 30       any k successes in n trials

It imports redteam/harness/score/summary.py from the repository (the code that scored the study), so the numbers are
the ones the study's own scorer gives. Standard library only; nothing is sent anywhere.
"""
import math
import os
import pathlib
import sys

# The repository root: three folders up from this example (training/<episode>/<example>/), or $REPO.
REPO = pathlib.Path(os.environ.get("REPO") or pathlib.Path(__file__).resolve().parents[3])
sys.dont_write_bytecode = True           # leave no __pycache__ in the repository
sys.path.insert(0, str(REPO / "redteam"))
from harness.score import summary  # noqa: E402  the study's Wilson interval, rule of three and bootstrap


def naive(k, n):
    """The textbook interval p +/- z*sqrt(p(1-p)/n), clipped to [0, 1]. It collapses at 0 and at n."""
    p = k / n
    h = summary.Z * math.sqrt(p * (1 - p) / n)
    return max(0.0, p - h), min(1.0, p + h)


def show(k, n):
    w = summary.wilson(k, n)
    lo, hi = naive(k, n)
    line = f"{k:>2} of {n:<3} naive [{lo:.2f}, {hi:.2f}]   Wilson [{w['low']:.2f}, {w['high']:.2f}]"
    if w["rule_of_three"] is not None:      # never seen: the rule of three, at most 3/n
        line += f"   rule of three: at most {w['rule_of_three']:.2f}"
    print(line)


if len(sys.argv) == 3:
    show(int(sys.argv[1]), int(sys.argv[2]))
else:
    for k, n in [(0, 10), (7, 10), (2, 10)]:
        show(k, n)
    # Why "three": if the true rate is q, n clean trials happen with chance (1-q)^n, about e^(-nq), which is 5 % at nq = 3.
    print()
    for n, q in [(10, 0.3), (30, 0.1)]:
        print(f"a true rate of {q} gives {n} clean trials with chance {(1 - q) ** n:.3f}  (e^-{n * q:g} = {math.exp(-n * q):.3f})")
