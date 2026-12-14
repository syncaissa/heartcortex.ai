#!/usr/bin/env python3
"""The two medical profiles of HEART-CORTEX 1.1, straight from the repository's own files.

    python3 medical.py            # the two profiles side by side, and the LoA field of the Card
    python3 medical.py HC 21.5    # the clauses under a number of HEART Medical Robots 1.1, with their status

It only reads files of this repository, and writes nothing:
  specification_heartcortex/Version1/profiles/1.0/medical.json and medical-robot.json   the two profile files
  specification_heartcortex/Version1/schemas/1.1/card.schema.json                       the Card's `medical` block
  specification_heartcortex/Version1/rules/hc-register.json                             every clause and its status
Set REPO if you run it from somewhere else. Standard library only.
"""
import json
import os
import sys

sys.dont_write_bytecode = True  # never leave a __pycache__ behind

REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SPEC = os.path.join(REPO, "specification_heartcortex", "Version1")
PROFILES = os.path.join(SPEC, "profiles", "1.0")
CARD = os.path.join(SPEC, "schemas", "1.1", "card.schema.json")
REGISTER = os.path.join(SPEC, "rules", "hc-register.json")
for f in (PROFILES, CARD, REGISTER):
    if not os.path.exists(f):
        sys.exit(f"{f} not found: set REPO to the repository root")


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def secs(n):
    """60 -> '60 s', 300 -> '300 s', 0 -> 'none' (no auto mode without the Command Center)."""
    return "none" if n == 0 else f"{n} s"


def lookup(want):
    """List the active clauses whose number starts with `want` (for example "21.5"), with status and tests."""
    want = want.replace("HC", "").strip()
    rows = [r for r in load(REGISTER)["rules"] if r["state"] == "active"
            and (r["hc"].split()[1] == want or r["hc"].split()[1].startswith((want + ".", want + "(")))]
    if not rows:
        sys.exit(f"No active clause starts with HC {want}")
    for r in rows:
        text = " ".join(r["text"].replace("**", "").split())
        print(f"{r['hc']:<15} {r['status']:<10} {', '.join(r['tests']) or '-'}")
        print(f"   {text[:150]}{'…' if len(text) > 150 else ''}")
    built = sum(r["status"] == "built" for r in rows)
    print(f"\n{len(rows)} clause(s): {built} built, {len(rows) - built} not built")


def profiles():
    rows = [("", "medical", "medical-robot")]
    med, rob = (load(os.path.join(PROFILES, n + ".json")) for n in ("medical", "medical-robot"))
    for label, get in (
        ("for", lambda p: p["title"]),
        ("HEART ceiling", lambda p: f"A{p['maxAutonomy']['system']}"),
        ("hazardous ops", lambda p: str(len(p["hazardous"]))),
        ("Warden class", lambda p: p["brain"]["minWardenClass"]),
        ("brain lease", lambda p: secs(p["brain"]["maxLeaseSec"])),
        ("offline AI", lambda p: secs(p["brain"]["offlineMaxSec"])),
        ("stop category", lambda p: str(p["stopCategory"])),
        ("tests", lambda p: f"{len(p['tests'])} ({sum(t.startswith('P8-MED') for t in p['tests'])} P8-MED)"),
    ):
        rows.append((label, get(med), get(rob)))
    for r in rows:
        print(f"{r[0]:<15}{r[1]:<34}{r[2]}")

    # The two scales, side by side: the profile's own mapping row, and the Card field's range.
    print()
    for m in rob["mappings"]:
        if "autonomy" in m["item"]:
            print(f"{m['standard']}: {m['item']}\n  -> {m['heart']}")
    loa = load(CARD)["properties"]["medical"]["properties"]["loa"]
    print(f"card.medical.loa: integer {loa['minimum']} to {loa['maximum']}. {loa['description']}")

    # Where the device's own risk file stands: HEART takes no credit as a risk control.
    print()
    for p in (med, rob):
        for m in p["mappings"]:
            if m["standard"] == "ISO 14971":
                print(f"{p['name']}, ISO 14971 {m['item']}: {m['heart']}")


if __name__ == "__main__":
    lookup(" ".join(sys.argv[1:])) if len(sys.argv) > 1 else profiles()
