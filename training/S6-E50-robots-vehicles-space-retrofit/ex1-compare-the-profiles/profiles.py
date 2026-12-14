#!/usr/bin/env python3
"""Compare the standard's product profiles (Part 8), straight from their machine-readable files.

Reads specification_heartcortex/Version1/profiles/1.0/*.json and the profile schema
(schemas/1.1/profile.schema.json), prints the numbers each profile sets, and checks every number against the
standard's own maximum, which the schema holds. Standard library only; it reads files and writes nothing.

Usage:  python3 profiles.py                   # every profile
        python3 profiles.py mobile-robot space  # only these
The repository is found three folders up, or in $REPO.
"""
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # never leave a __pycache__ behind

REPO = Path(os.environ.get("REPO") or Path(__file__).resolve().parent.parent.parent.parent)
SPEC = REPO / "specification_heartcortex" / "Version1"
PROFILES = SPEC / "profiles" / "1.0"
SCHEMA = SPEC / "schemas" / "1.1" / "profile.schema.json"


def t(sec):
    """Seconds in a plain unit: 1s, 60s, 5m, 1h, 24h; 0 (no auto mode) is "off"."""
    if sec is None:
        return "-"
    if sec == 0:
        return "off"
    if sec >= 3600 and sec % 3600 == 0:
        return f"{sec // 3600}h"
    if sec >= 300 and sec % 60 == 0:
        return f"{sec // 60}m"
    return f"{sec:g}s"


def main():
    if not PROFILES.is_dir():
        sys.exit(f"No profiles at {PROFILES}: set REPO to the repository's top folder.")
    wanted = sys.argv[1:]
    profiles = {}
    for f in sorted(PROFILES.glob("*.json")):
        p = json.loads(f.read_text())
        if not wanted or p["name"] in wanted:
            profiles[p["name"]] = p
    if not profiles:
        sys.exit("No such profile. Names: " + ", ".join(sorted(f.stem for f in PROFILES.glob("*.json"))))

    # The standard's own maxima, as the schema states them.
    props = json.loads(SCHEMA.read_text())["properties"]
    lim_max = {k: v.get("maximum") for k, v in props["limits"]["properties"].items()}
    off_max = props["brain"]["properties"]["offlineMaxSec"]["maximum"]

    # Table 1: the control numbers (Part 8, Section 3).
    print(f"{'profile':<14}{'lease':>6}{'valid':>6}{'arm':>5}{'stop':>7}  hazardous steps")
    for name, p in profiles.items():
        L = p["limits"]
        steps = p.get("missions", {}).get("hazardousSteps", "live")
        print(f"{name:<14}{t(L['maxLeaseSec']):>6}{t(L['maxValidSec']):>6}{t(L['armWindowSec']):>5}"
              f"{'cat ' + str(p['stopCategory']):>7}  {steps}")
    print(f"{'(standard max)':<14}{t(lim_max['maxLeaseSec']):>6}{t(lim_max['maxValidSec']):>6}"
          f"{t(lim_max['armWindowSec']):>5}")

    # Table 2: AI on board (the kill-switch fit) and what the robot does when the link is lost.
    print()
    print(f"{'profile':<14}{'Warden':>7}{'brain':>6}{'auto':>5}  link loss (autonomy)")
    for name, p in profiles.items():
        b = p.get("brain", {})
        print(f"{name:<14}{b.get('minWardenClass', '-'):>7}{t(b.get('maxLeaseSec')):>6}"
              f"{t(b.get('offlineMaxSec')):>5}  {p['onLinkLoss']['autonomy']}")
    print(f"{'(standard max)':<14}{'':>7}{'':>6}{t(off_max):>5}")

    # The rule "a profile only tightens": no number above the standard's maximum.
    print()
    loose = []
    for name, p in profiles.items():
        for k, mx in lim_max.items():
            if mx is not None and p["limits"][k] > mx:
                loose.append(f"{name}: limits.{k} {p['limits'][k]} > {mx}")
        off = p.get("brain", {}).get("offlineMaxSec")
        if off is not None and off > off_max:
            loose.append(f"{name}: brain.offlineMaxSec {off} > {off_max}")
    if loose:
        print("LOOSER than the standard allows:")
        for line in loose:
            print("  " + line)
        sys.exit(1)
    print(f"{len(profiles)} profile(s) within the standard's maxima: only tightens")


if __name__ == "__main__":
    main()
