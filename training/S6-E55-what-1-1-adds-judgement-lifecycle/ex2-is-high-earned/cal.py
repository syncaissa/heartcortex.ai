#!/usr/bin/env python3
"""What does "high" mean? Check a calibration statement's floors, and the Core's count in service.

A teaching copy of HEART AI Judgement and People 1.1, Sections 2.5 and 2.6, in Python with the standard library only.
These rules are specified, not built in the reference Core: this script follows the text of the rules.

  check FILE [--floor BAND=VALUE]
      For each band of the statement: its cases, how many were kept, the 95 % Wilson LOWER bound of that rate
      (Part 9, HC 9.5.5(2), z = 1.96), and whether the floor the maker promises is earned: no higher than that
      bound, and floor 0 for a band with no cases (HC 19.2.5(3)). The high band needs at least 30 cases
      (HC 19.2.5(3)(a)). --floor tries another floor, as a maker might like to claim.

  in-service --floor F --kept K --undone U
      In service the Core counts, per band, the last 100 Trials of AI Proposals: kept, or undone (undo-failed counts
      as undone; stopped and refused Trials are not counted) (HC 19.2.6(1)). Over at least 30 counted Trials, when
      the 95 % Wilson UPPER bound of the kept rate falls below the band's floor, the band is demoted by one, with
      ai.calibration.demoted and the alert ai.miscalibrated (HC 19.2.6(2)). Only a person restores it.

Usage:
  python3 cal.py check statement.json
  python3 cal.py check statement.json --floor high=0.95
  python3 cal.py in-service --floor 0.88 --kept 85 --undone 15
"""
import argparse, json, math, sys

sys.dont_write_bytecode = True  # this script imports nothing from the repository; set anyway, as in every example

Z = 1.96  # the 95 % Wilson score interval of Part 9, Section 5.5, rule 2


def wilson(successes, n, upper=False):
    """The 95 % Wilson score bound of successes / n: lower by default, upper with upper=True."""
    if n == 0:
        return 0.0 if not upper else 1.0
    p = successes / n
    centre = p + Z * Z / (2 * n)
    margin = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n))
    return (centre + margin if upper else centre - margin) / (1 + Z * Z / n)


def check(path, floors):
    st = json.load(open(path))
    m = st["model"]
    print(f"statement {st['id']} for {m['model']} {m['version']}, predicts: {st['predicts']}")
    print(f"  {'band':<7}{'cases':>6}{'kept':>6}{'rate':>7}{'Wilson low':>12}{'floor':>7}  earned?")
    ok = True
    for band in ("low", "medium", "high"):
        b = st["bands"][band]
        n, s = b["n"], b["successes"]
        floor = floors.get(band, b["floor"])
        low = wilson(s, n)
        # HC 19.2.5(3): the floor may be no higher than the Wilson lower bound; a band with no cases has floor 0.
        earned = floor == 0 if n == 0 else floor <= low
        ok &= earned
        rate = f"{s / n:.3f}" if n else "-"
        print(f"  {band:<7}{n:>6}{s:>6}{rate:>7}{low:>12.3f}{floor:>7}  "
              + ("yes" if earned else "NO: the floor is higher than the data supports"))
    n_high = st["bands"]["high"]["n"]
    enough = n_high >= 30                      # HC 19.2.5(3)(a)
    ok &= enough
    print(f"  high band holds at least 30 cases: " + ("yes" if enough else "NO") + f" ({n_high})")
    print("Statement: " + ("every floor is earned" if ok else "fails HC 19.2.5(3): a floor is not earned"))
    return 0 if ok else 1


def in_service(floor, kept, undone):
    counted = kept + undone
    if counted > 100:
        sys.exit("The Core counts only the last 100 Trials per band: give at most 100.")
    rate = kept / counted if counted else 0.0
    up = wilson(kept, counted, upper=True)
    print(f"last {counted} counted Trials in this band: {kept} kept, {undone} undone (rate {rate:.3f})")
    print(f"  95 % Wilson upper bound {up:.3f}, floor {floor}")
    if counted < 30:
        print("  fewer than 30 counted Trials: no decision yet, the band stays")
    elif up < floor:
        print("  below the floor: the band is DEMOTED by one for every later Proposal")
        print("  Rhythm: ai.calibration.demoted; alert: ai.miscalibrated (H-07014); only a person restores it")
    else:
        print("  not below the floor: the band stays")
    return 0


def main():
    ap = argparse.ArgumentParser(description="Calibration statements and calibration in service.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="check a statement's floors")
    c.add_argument("file")
    c.add_argument("--floor", action="append", default=[], metavar="BAND=VALUE", help="try another floor")
    s = sub.add_parser("in-service", help="the Core's count of the last 100 Trials of one band")
    s.add_argument("--floor", type=float, required=True)
    s.add_argument("--kept", type=int, required=True)
    s.add_argument("--undone", type=int, required=True)
    a = ap.parse_args()
    if a.cmd == "check":
        floors = {}
        for f in a.floor:
            band, _, value = f.partition("=")
            floors[band] = float(value)
        return check(a.file, floors)
    return in_service(a.floor, a.kept, a.undone)


if __name__ == "__main__":
    sys.exit(main())
