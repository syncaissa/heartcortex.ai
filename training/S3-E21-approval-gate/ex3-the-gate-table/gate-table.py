#!/usr/bin/env python3
"""Draw the approval gate's table from the standard's own published test vectors.

Usage:  python3 gate-table.py [--level 5] [--physical]

It reads specification_heartcortex/Version1/core/conformance/gate.json: the expected decision for every combination
of risk, physical, initiator, allowlist, mode and level. Any implementation of the gate (the Rust Core, the Lean
model) must give exactly these. Then it checks two claims from the episode over ALL the vectors.
Standard library only. Set REPO if you run it from somewhere else.
"""
import argparse, json, os, sys

REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
PATH = os.path.join(REPO, "specification_heartcortex", "Version1", "core", "conformance", "gate.json")

p = argparse.ArgumentParser(description="Print the gate table from the published vectors")
p.add_argument("--level", type=int, choices=(2, 3, 4, 5), default=5, help="Autonomy Level: 2 observe, 3 suggest, 4-5 act")
p.add_argument("--physical", action="store_true", help="show the table for physical Actions")
a = p.parse_args()
if not os.path.exists(PATH):
    sys.exit(f"{PATH} not found: set REPO to the repository root")
vectors = json.load(open(PATH))

SHORT = {"run": "run", "approval": "ask", "run-confirmed": "proof", "refused": "refused", "never": "never"}


def decide(risk, kind, listed):
    """The expected decision for one cell. `listed`: an allowlist entry for this initiator alone matches."""
    for v in vectors:
        if (v["risk"], v["kind"], v["level"], v["physical"]) == (risk, kind, a.level, a.physical) \
                and v["allowlist"] == ([kind] if listed else None):
            return SHORT[v["expected"]]


mode = {2: "observe", 3: "suggest"}.get(a.level, "act")
print(f"{len(vectors)} vectors · level A{a.level} ({mode}), {'physical' if a.physical else 'not physical'}")
print("each cell: not allowlisted / allowlisted")
print(f"{'':13}{'AI':18}{'Peer':18}Person")
for risk in ("read", "write", "destructive", "hazardous"):
    cells = [f"{decide(risk, k, False)} / {decide(risk, k, True)}" for k in ("ai", "peer", "human")]
    print(f"{risk:13}" + "".join(f"{c:18}" for c in cells).rstrip())
print("ask: a person decides · proof: needs proof of presence")

# Claim 1: no vector, at any level, lets an AI run anything destructive, hazardous or physical by itself.
bad = [v for v in vectors if v["kind"] == "ai" and v["expected"] in ("run", "run-confirmed")
       and (v["risk"] in ("destructive", "hazardous") or v["physical"])]
print(f"check: AI runs destructive/hazardous/physical: {len(bad)} vectors")
# Claim 2: an AI's write runs without asking only through the allowlist, and only at level 5.
levels = sorted({v["level"] for v in vectors if v["kind"] == "ai" and v["risk"] == "write" and v["expected"] == "run"})
print(f"check: AI write runs unasked only at levels {levels}")
