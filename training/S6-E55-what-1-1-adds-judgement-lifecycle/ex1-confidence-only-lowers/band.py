#!/usr/bin/env python3
"""Confidence only lowers: the effective band, and what the gate does with it.

A teaching copy of HEART AI Judgement and People 1.1, Sections 2.1 to 2.4, in Python with the standard library
only. It is NOT built in the reference Core (the rules are specified): this script follows the text of the rules.

It takes one AI Proposal for an allowlisted write at A5 (the only case where an AI Action may run without a person)
and works out, in the order the standard gives:
  1. the effective band: the LOWEST of the model's band, "none" if no calibration statement is in force for the
     model that answered, one band lower if that band was demoted in service, and "none" if any claim was refused
     (HC 19.2.1(3));
  2. the effective out-of-domain flag: the model's view and the Core's own check against the statement's domain,
     the stricter one winning (HC 19.2.2(1), HC 19.2.2(4));
  3. the gate: below minAutoConfidence, or not "in", the Action waits for a person, "lowered", with one reason
     (HC 19.2.3(1), HC 19.2.1(2)). Nothing here can make an Action run that would otherwise wait (HC 19.2.4(1)).

The calibration statement is the standard's own example, specification_heartcortex/Version1/examples/
calibration-statement.json (model acme-llm-7b, version 2026.11).

Usage:
  python3 band.py --model high --ood in                          # runs without a person
  python3 band.py --model medium --ood in                        # below the default threshold, high
  python3 band.py --model high                                   # the model gave no ood: unknown
  python3 band.py --model high --ood in --code sensors.stuck   # never measured: the Core says out
  python3 band.py --model high --ood in --answered-by acme-llm-7b@2026.12   # another version answered
  python3 band.py --model high --ood in --claim-refused          # one claim did not match the records
  python3 band.py --model high --ood in --demoted high           # the high band was demoted in service
  python3 band.py --model high --ood in --not-allowlisted        # waits anyway: judgement can't make it run
  python3 band.py --model medium --ood in --min medium           # the owner's lowest allowed threshold
  python3 band.py --model high --ood in --min low                # refused: 400 invalid-request
"""
import argparse, json, os, pathlib, sys

sys.dont_write_bytecode = True  # leave no __pycache__ in the repository

HERE = pathlib.Path(__file__).resolve().parent
REPO = pathlib.Path(os.environ.get("REPO") or HERE.parent.parent.parent)
STATEMENT = REPO / "specification_heartcortex" / "Version1" / "examples" / "calibration-statement.json"

BANDS = ["none", "low", "medium", "high"]   # lowest first
# When several reasons apply, the first in this order is recorded (HC 19.2.1(2), loweredReason).
REASON_ORDER = ["care", "ungrounded", "no-calibration", "miscalibrated", "out-of-domain", "unknown-domain",
                "low-confidence"]


def lowest(*bands):
    return min(bands, key=BANDS.index)


def main():
    ap = argparse.ArgumentParser(description="The effective band of one AI Proposal, and the gate's answer.")
    ap.add_argument("--model", choices=BANDS, default="none", help="the model's own confidence band (none if absent)")
    ap.add_argument("--ood", choices=["in", "out", "unknown"], default="unknown",
                    help="the model's view: is this like what it was tested on? (unknown if absent)")
    ap.add_argument("--code", default="sensors.no-reading", help="the Proposal's problemCode")
    ap.add_argument("--answered-by", default="", help="model@version that answered (default: the statement's own)")
    ap.add_argument("--claim-refused", action="store_true", help="one of the Proposal's claims was refused")
    ap.add_argument("--demoted", choices=BANDS[1:], help="a band the Core demoted in service (HC 19.2.6(2))")
    ap.add_argument("--min", default="high", help="the owner's judgement.minAutoConfidence (default high)")
    ap.add_argument("--not-allowlisted", action="store_true", help="the write is not on the allowlist for ai")
    a = ap.parse_args()

    # The threshold: only high (the default) and medium are accepted (HC 19.2.3(2)).
    if a.min not in ("high", "medium"):
        print(f"minAutoConfidence {a.min!r}: refused, 400 invalid-request (only high or medium)")
        return 1

    if not STATEMENT.exists():
        sys.exit(f"Not found: {STATEMENT} (set REPO to the repository root)")
    st = json.load(open(STATEMENT))
    m = st["model"]
    own = f"{m['model']}@{m['version']}"
    answered = a.answered_by or own

    print(f"Proposal: an allowlisted AI write at A5, minAutoConfidence {a.min}" if not a.not_allowlisted
          else "Proposal: an AI write that is NOT on the allowlist, at A5")

    # Not allowlisted: it waits for a person, as in 1.0. The gate does not read the judgement at all,
    # so no band, however high, can make it run (HC 19.2.4(1), HC 19.2.4(1)(a)).
    if a.not_allowlisted:
        print(f"  model's band          {a.model}")
        print("Gate: waits for a person (not allowlisted; the judgement is not read)")
        return 0

    # 1. The effective band (HC 19.2.1(3)): the lowest of these.
    in_force = answered == own          # HC 19.2.5(7): same model and version (and, on the device, the same hashes)
    band = a.model                                              # item 1
    if not in_force:
        band = lowest(band, "none")                             # item 3
    demoted_used = bool(a.demoted) and band == a.demoted
    if demoted_used:
        band = BANDS[BANDS.index(band) - 1]                     # item 4: one band below
    if a.claim_refused:
        band = "none"                                           # item 5
    print(f"  model's band          {a.model}")
    print(f"  calibration in force  " + (f"{st['id']} ({m['model']} {m['version']})" if in_force
                                         else f"none for {answered}"))
    print(f"  demoted in service    " + (f"{a.demoted} -> {band}" if demoted_used else "no"))
    print(f"  claims                " + ("one refused: all AI text withheld, security.model.ungrounded"
                                         if a.claim_refused else "all grounded"))
    print(f"  effective band        {band}")

    # 2. Out of domain. The Core's own check needs no model (HC 19.2.2(1)): with no statement in force, or a
    # problem code the statement never measured, the Core says "out". The stricter view wins (HC 19.2.2(4)).
    problems = st["domain"].get("problems", [])
    core = "out" if (not in_force or a.code not in problems) else "in"
    ood = "out" if "out" in (a.ood, core) else ("unknown" if a.ood == "unknown" else "in")
    why = ("no statement in force" if not in_force else
           f"{a.code} is in the domain" if a.code in problems else f"{a.code} is not in the domain")
    print(f"  ood: model {a.ood}, Core {core} ({why}) -> {ood}")

    # 3. The gate (HC 19.2.3(1)): below the threshold, or not "in": it waits, exactly as in mode suggest.
    if BANDS.index(band) >= BANDS.index(a.min) and ood == "in":
        print("Gate: runs without a person")
        return 0
    reasons = []
    if a.claim_refused:
        reasons.append("ungrounded")
    if not in_force:
        reasons.append("no-calibration")
    if demoted_used and BANDS.index(band) < BANDS.index(a.min):
        reasons.append("miscalibrated")
    if ood == "out":
        reasons.append("out-of-domain")
    if ood == "unknown":
        reasons.append("unknown-domain")
    if BANDS.index(a.model) < BANDS.index(a.min):
        reasons.append("low-confidence")
    reason = min(reasons, key=REASON_ORDER.index)
    print(f"Gate: waits for a person (judgement.lowered: true, loweredReason: {reason})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
