#!/usr/bin/env python3
"""Read a HEART-Rating report and show how its number was made, then quote it properly.

The HEART-Rating client (heart-rating/client/heart_rating.py) writes a report with --json.
This script reads that report and the metrics file it names, and prints:
  - the weight passed and the weight run, for each requirement (critical 5, must 3, should 1, may 0.5)
  - the score: 10 x weight passed / weight run (tests not run, or not applicable, are left out)
  - the caps the client applied, and the rating
  - the rating quoted as Part 9 asks (HC 9.8.1(2)): with its metrics version, and how many
    results were measured (decided by the test kit: kinds http and builtin) and how many attested
    (recorded by a person: kind manual). This script counts the results a rating is built from:
    pass and fail.

Usage:  python3 quote.py report.json
Standard library only. Set REPO to the repository root if this folder was moved.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
METRICS = os.path.join(REPO, "heart-rating", "metrics", "heart-metrics.json")

report = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "report.json"))
metrics = json.load(open(METRICS))
if metrics["version"] != report["metricsVersion"]:
    sys.exit(f"The report used metrics {report['metricsVersion']}, but {METRICS} is {metrics['version']}")

weights = metrics["rating"]["weights"]
tests = {t["id"]: t for t in metrics["tests"]}
result = {r["id"]: r["result"] for r in report["results"]}

# Sum the weights, requirement by requirement. Only pass and fail count as "run".
rows, passed_w, run_w = {}, 0.0, 0.0
measured = attested = 0
for tid, res in result.items():
    if res not in ("pass", "fail"):
        continue
    t = tests[tid]
    req, w = t["requirement"], float(weights[t["requirement"]])
    row = rows.setdefault(req, [0, 0])
    row[0 if res == "pass" else 1] += 1
    run_w += w
    if res == "pass":
        passed_w += w
    if t["kind"] == "manual":
        attested += 1          # a person recorded it: it needs its evidence (HC 9.7.5(3))
    else:
        measured += 1          # the test kit decided it, with no person's judgement

print("requirement  weight  passed  failed")
for req in ("critical", "must", "should", "may"):
    p, f = rows.get(req, [0, 0])
    print(f"{req:<12} {weights[req]:>6}  {p:>6}  {f:>6}")
print(f"weight passed {passed_w:g}, weight run {run_w:g}")
score = 10 * passed_w / run_w if run_w else 0.0
print(f"score = 10 x {passed_w:g} / {run_w:g} = {score:.2f}")
if abs(round(score, 2) - report["score"]) > 0.005:          # should never happen: same formula as the client
    print(f"warning: the client's report says score {report['score']}")
for reason in report["capsApplied"]:
    print("cap:", reason)

# The client's own rating, as it printed it (rounded down to one decimal).
prov = ", provisional" if report["provisional"] else ""
number = f"{report['rating']:.1f}, " if report["rating"] is not None else ""
print(f"rating: {number}{report['label']}{prov}")
print()
if report["rating"] is None:
    # HC 9.8.1(1): no rating number may be quoted after a failed critical test;
    # the Declaration says "non-conforming" where the rating would be.
    print("No HEART-Rating may be quoted. Write instead:")
    print(f"  non-conforming (metrics {report['metricsVersion']}; {measured} measured, {attested} attested)")
else:
    print("Quote it as:")
    print(f"  HEART-Rating {number}{report['label']}{prov} "
          f"(metrics {report['metricsVersion']}; {measured} measured, {attested} attested)")
