#!/usr/bin/env python3
"""Doubt settles slowly: a GNSS spoofer against the delivery robot's cross-check (HEART AI Inputs 1.1, Section 4).

A simulated 30-second drive, one reading a second. The robot drives at 1 m/s; its wheel odometry says where it is,
and so does its GNSS receiver. From second 5 a transmitter shifts the GNSS position by 200 m. The declared cross-check
(GNSS against odometry, 15 m) fails, so BOTH inputs become doubtful (HC 17.4.1(2)(b)): the system cannot tell which
one lies. They return to ok only after every check has passed without a break for settleSec, 10 s by default
(HC 17.4.1(6)). An adopted Playbook, "continue route", whose physical capability rests on gnss and odometry, fires at
8 s, 16 s and 25 s. A teaching aid: the reference HEART Core does not implement these rules yet. Standard library
only; it reads the declarations of Example 1 and the fault-code table from the repository.

Usage:  python3 doubt.py            the spoofer transmits from 5 s to 11 s
        python3 doubt.py --flicker  it stops for three seconds, then transmits again from 15 s to 17 s
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
INPUTS = os.path.join(HERE, "..", "ex1-is-the-basis-confirmed", "inputs.json")
FAULTS = os.path.join(REPO, "specification_heartcortex", "Version1", "fault-codes", "1.0", "fault-codes.json")

SPEED = 1.0              # m/s along the route, so odometry reads t metres at second t
SHIFT = 200.0            # metres the spoofer moves the GNSS position
MAX_LEVEL = 4            # assumed: the owner's ceiling and the promised level are both A4
PLAYBOOK_AT = (8, 16, 25)
BASIS = ("gnss", "odometry")  # inputBasis.inputs of the physical capability "continue-route"


def is_strong(i):
    """Section 1.3: measured or message, and not exposed or authenticated."""
    return i["kind"] in ("measured", "message") and (not i["exposed"] or i["authenticated"])


def basis_confirmed(decl, states):
    """Section 1.3, for a physical capability with minIndependent 1."""
    ok = [decl[i] for i in BASIS if states[i] == "ok"]
    groups = {i["group"] for i in ok}
    two_with_measured = len(groups) >= 2 and any(i["kind"] == "measured" for i in ok)
    return len(groups) >= 1 and (any(is_strong(i) for i in ok) or two_with_measured)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--flicker", action="store_true", help="pause the spoofer at 12-14 s, then transmit again")
    a = ap.parse_args()
    spoofing = (lambda t: 5 <= t <= 11 or 15 <= t <= 17) if a.flicker else (lambda t: 5 <= t <= 11)

    decl = {i["id"]: i for i in json.load(open(INPUTS))["robot"]}
    try:
        codes = {c["code"]: c for c in json.load(open(FAULTS))["codes"]}
    except OSError as e:
        sys.exit(f"Cannot read the fault codes ({e}). Set REPO to the repository root.")
    xc = decl["gnss"]["crossChecks"][0]               # {"with": "odometry", "tolerance": 15}
    pair = ("gnss", xc["with"])
    settle = {i: decl[i].get("settleSec", 10) for i in pair}  # default 10 s (HC 17.4.1(6))
    alarm = codes["sensors.disagree"]                 # the code for a failed cross-check (Section 7.1)

    print(f"cross-check: gnss with {xc['with']}, tolerance {xc['tolerance']} m; settleSec "
          f"{settle['gnss']} s; spoofer on at {'5-11 s and 15-17 s' if a.flicker else '5-11 s'}")
    states = {i: "ok" for i in decl}
    clean_since = {i: None for i in pair}             # first passing reading after the last failure
    level = MAX_LEVEL
    for t in range(0, 31):
        odo = SPEED * t
        gnss = odo + (SHIFT if spoofing(t) else 0.0)
        diff = abs(gnss - odo)
        notes = []
        if diff > xc["tolerance"]:
            changed = [i for i in pair if states[i] == "ok"]
            if any(clean_since[i] is not None for i in pair):
                notes.append(f"they differ by {diff:.0f} m again: the {settle['gnss']} s settle clock starts over")
            for i in pair:
                states[i], clean_since[i] = "doubtful", None
            if changed:
                notes.append(f"gnss and odometry differ by {diff:.0f} m (tolerance {xc['tolerance']} m)")
                for i in changed:
                    notes.append(f"{i}: ok -> doubtful   state.input.changed, check cross-check")
                notes.append(f"alarm HEART {alarm['code']} ({alarm['h']}, \"{alarm['title']}\") "
                             f"on {', '.join(changed)}")
        else:
            for i in pair:
                if states[i] != "doubtful":
                    continue
                if clean_since[i] is None:
                    clean_since[i] = t
                    notes.append(f"{i}: readings agree again; still doubtful, needs {settle[i]} s without a break")
                elif t - clean_since[i] >= settle[i]:
                    states[i] = "ok"
                    notes.append(f"{i}: doubtful -> ok after {settle[i]} s of passing checks")
        # HC 17.4.2(3), with Part 2's Exception to HC 2.7(4): while a basis input of a physical capability is not ok,
        # the level it can deliver now is 3, limitedBy degraded; the ceiling max is not touched.
        new_level = 3 if any(states[i] != "ok" for i in BASIS) else MAX_LEVEL
        if new_level != level:
            extra = ", limitedBy: degraded (max stays 4)" if new_level == 3 else ", no limitedBy"
            notes.append(f"autonomy.current {level} -> {new_level}{extra}")
            level = new_level
        if t in PLAYBOOK_AT:
            st = ", ".join(f"{i} {states[i]}" for i in BASIS)
            notes.append(f"Playbook \"continue route\" fires: {st}")
            if basis_confirmed(decl, states):
                notes.append("  -> basis confirmed: it runs as adopted")
            else:
                notes.append("  -> basis NOT confirmed: it asks a person (tending.input.unconfirmed)")
        for k, n in enumerate(notes):
            print(f"{'t=%2d s' % t if k == 0 else '':<7} {n}")


if __name__ == "__main__":
    main()
