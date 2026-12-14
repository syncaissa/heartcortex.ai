#!/usr/bin/env python3
"""Work out a HEART-Rating from counts of results, with the HEART-Rating client's own formula.

Give, for each requirement, how many tests passed, failed and were not run:
  REQUIREMENT=PASSED[/FAILED[/NOT_RUN]]      requirement: critical, must, should or may

Examples:
  python3 score.py critical=4 must=12 should=3/1        # Part 9's twenty-test example
  python3 score.py critical=3/1 must=12 should=3/1      # the same, with one critical test failed
  python3 score.py must=10 should=1/1 critical=0/0/9    # nine critical tests not run

The script builds made-up tests with those results, then calls rate() from
heart-rating/client/heart_rating.py with the weights, caps and bands of the real metrics file,
so the number is exactly what the client would print. Tests that do not apply are simply left out.
Standard library only. Set REPO to the repository root if this folder was moved.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.dont_write_bytecode = True     # leave no __pycache__ folder in your clone
sys.path.insert(0, os.path.join(REPO, "heart-rating", "client"))
import heart_rating  # noqa: E402  (the client: its rate() is the HEART-Rating formula)

metrics = json.load(open(os.path.join(REPO, "heart-rating", "metrics", "heart-metrics.json")))
weights = metrics["rating"]["weights"]

if len(sys.argv) < 2:
    sys.exit(__doc__)

# Turn "must=15/0/5" into 15 passed, 0 failed and 5 not-run made-up tests.
tests, results, sums = [], {}, {"passed": [], "run": []}
for arg in sys.argv[1:]:
    req, _, counts = arg.partition("=")
    if req not in weights:
        sys.exit(f"unknown requirement {req!r}: use critical, must, should or may")
    n = [int(x) for x in counts.split("/")] + [0, 0]
    for result, k in zip((heart_rating.PASS, heart_rating.FAIL, heart_rating.UNTESTED), n[:3]):
        for i in range(k):
            tid = f"{req}-{result}-{i}"
            tests.append({"id": tid, "requirement": req})
            results[tid] = (result, "")
    w = weights[req]
    if n[0]:
        sums["passed"].append(f"{n[0]}x{w:g}")
    if n[0] + n[1]:
        sums["run"].append(f"{n[0] + n[1]}x{w:g}")

out = heart_rating.rate({"rating": metrics["rating"], "tests": tests}, results)
print(f"weight passed: {' + '.join(sums['passed']) or '0'}")
print(f"weight run:    {' + '.join(sums['run']) or '0'}")
print(f"score: {out['score']:.2f}")
for reason in out["capsApplied"]:
    print("cap:", reason)
tag = " (provisional)" if out["provisional"] else ""
if out["rating"] is None:
    print(f"HEART-Rating: no rating  {out['label']}{tag}")
else:
    print(f"HEART-Rating: {out['rating']:.1f}  {out['label']}{tag}   (metrics {metrics['version']})")
