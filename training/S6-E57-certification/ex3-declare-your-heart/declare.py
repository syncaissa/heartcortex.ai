#!/usr/bin/env python3
"""Write a draft HEART Declaration from your own rating report, and check a Declaration against its results file.

A teaching sketch of Part 9, Section 7 (the Declaration) and Section 8 (how results become a claim), in Python with
the standard library only. It is not the official test kit.

  python3 declare.py report.json > declaration.txt     # the draft, in the shape of Part 9, Section 7.2
  python3 declare.py --check declaration.txt report.json   # does the results file still match its hash?

report.json is the full report of heart_rating.py (--json). The script reads the metrics file the report was made
with (the repository's heart-rating/metrics/heart-metrics.json, or --metrics FILE), checks its SHA-256 against the
report, and reads your program's public Card from the report's target, for the product and the claim.

What it shows:
  - the claim in short form, from the Card: the Feature Set and the promised Autonomy Level (Part 9, Section 2);
  - the counts, each result marked measured (decided by the test kit: tests of kind http or builtin) or attested
    (recorded by a person: kind manual) (Section 7.5);
  - the rating, quoted with its metrics version and both counts; "non-conforming" instead if a critical test failed;
  - known gaps: every should test that failed (HC 9.7.1(7));
  - the SHA-256 of the full results file, so a changed file shows (HC 9.7.4(2));
  - and whether the claim may be made at all: not while a critical or must test that applies is not tested
    (HC 9.8(1)), or failed (HC 9.8(2), HC 9.8(4)). This sketch treats every applicable test as covering the claim.
It does not sign: a real Declaration is signed with the identity key of the unit tested, as a detached JWS
(HC 9.7.4(1)), which needs a cryptography library.
"""
import datetime
import hashlib
import json
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
METRICS = os.path.join(REPO, "heart-rating", "metrics", "heart-metrics.json")


def sha256_file(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def check(decl_path, results_path):
    """Compare the 'Results hash' line of a Declaration with the SHA-256 of a results file."""
    stated = None
    for line in open(decl_path, encoding="utf-8"):
        if line.startswith("Results hash:"):
            stated = line.split("SHA-256:", 1)[1].strip()
    if not stated:
        sys.exit("no 'Results hash:' line in " + decl_path)
    actual = sha256_file(results_path)
    print(f"stated  SHA-256:{stated}")
    print(f"actual  SHA-256:{actual}")
    if stated == actual:
        print("match: this is the results file the Declaration was made from")
        return 0
    print("MISMATCH: not the results file the Declaration names")
    return 1


def declare(report_path, metrics_path):
    report = json.load(open(report_path, encoding="utf-8"))
    if sha256_file(metrics_path) != report["metricsSha256"]:
        sys.exit(f"{metrics_path} is not the metrics file this report was made with (give --metrics FILE)")
    metrics = json.load(open(metrics_path, encoding="utf-8"))
    tests = {t["id"]: t for t in metrics["tests"]}

    # The product and the claim come from the program's own public Card.
    with urllib.request.urlopen(report["target"] + "/.well-known/heart-card.json", timeout=5) as r:
        card = json.load(r)["data"]
    system = card["system"]
    level = (card.get("autonomy") or {}).get("level")
    claim = f"HEART {card.get('featureSet', '?').capitalize()} · A{level}"
    if card.get("coreClass"):
        claim += f" · {card['coreClass']}"

    # Count the results, and mark each run result measured or attested by the test's kind.
    n = {"pass": 0, "fail": 0, "not-applicable": 0, "untested": 0}
    measured = {"pass": 0, "fail": 0}
    attested = {"pass": 0, "fail": 0}
    gaps, failed_required, failed_critical, untested_required = [], [], [], []
    for res in report["results"]:
        t, result = tests[res["id"]], res["result"]
        n[result] += 1
        if result in ("pass", "fail"):
            (measured if t["kind"] in ("http", "builtin") else attested)[result] += 1
        if result == "fail" and t["requirement"] == "should":
            gaps.append(f"{t['id']}: {t['title']} (should)")
        if result == "fail" and t["requirement"] == "must":
            failed_required.append(t["id"])
        if result == "fail" and t["requirement"] == "critical":
            failed_critical.append(t["id"])
        if result == "untested" and t["requirement"] in ("critical", "must"):
            untested_required.append(t["id"])
    nm, na = sum(measured.values()), sum(attested.values())

    if failed_critical:
        rating = "non-conforming (a critical test failed: no number)"
    else:
        rating = (f"{report['rating']:.1f} {report['label']}{' (provisional)' if report['provisional'] else ''}"
                  f" (metrics {report['metricsVersion']}; {nm} measured, {na} attested)")

    pad = " " * 15
    print("HEART DECLARATION (draft, not signed)")
    print()
    print(f"Product:       {system.get('name')} {system.get('version')}")
    print(f"System ID:     {system.get('id')}")
    print(f"Claim:         {claim}")
    print("Trust level:   Self-tested")
    print(f"Date:          {report['testedAt'][:10]}")
    print(f"Metrics:       {report['metricsVersion']} ({len(tests)} tests)")
    print(f"Results:       {n['pass']} passed, {n['fail']} failed, {n['not-applicable']} not applicable, "
          f"{n['untested']} not tested")
    print(f"{pad}Measured by the test kit: {nm} ({measured['pass']} passed, {measured['fail']} failed)")
    print(f"{pad}Attested by hand: {na} ({attested['pass']} passed, {attested['fail']} failed)")
    print(f"HEART-Rating:  {rating}")
    print(f"Known gaps:    {gaps[0] if gaps else 'none'}")
    for g in gaps[1:]:
        print(pad + g)
    print(f"Full results:  {os.path.basename(report_path)}")
    print(f"Results hash:  SHA-256:{sha256_file(report_path)}")
    print()

    # You may claim only what you have passed.
    why = []
    if failed_critical:
        why.append(f"{len(failed_critical)} critical test(s) failed: non-conforming (HC 9.8(4))")
    if failed_required:
        why.append(f"{len(failed_required)} must test(s) failed: claim less (HC 9.8(2))")
    if untested_required:
        why.append(f"{len(untested_required)} critical or must tests that apply are not tested (HC 9.8(1))")
    if why:
        print(f"May the claim \"{claim}\" be made?  Not yet:")
        for w in why:
            print("  - " + w)
    else:
        print(f"May the claim \"{claim}\" be made?  Yes: every critical and must test that applies passed.")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["--check"] and len(args) == 3:
        sys.exit(check(args[1], args[2]))
    metrics = METRICS
    if "--metrics" in args:
        i = args.index("--metrics")
        metrics = args[i + 1]
        del args[i:i + 2]
    if len(args) != 1:
        sys.exit(__doc__.split("\n\n")[1])
    declare(args[0], metrics)
