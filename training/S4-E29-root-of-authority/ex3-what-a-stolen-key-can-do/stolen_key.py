#!/usr/bin/env python3
"""stolen_key.py: what a stolen key can do, key by key, judged by the repository's own code. Standard library only.

The book judges the design by asking, for each key of the switch, what a thief gains by stealing it (Chapter 15,
"What a stolen key can do"). This script asks the same questions of the device-side judge, the second
implementation of the kill switch checks, with the repository's own test vectors:
  specification_heartcortex/Version1/tools/killswitch/heart_switch.py   (run)
  specification_heartcortex/Version1/tools/killswitch/vectors.json      (1,296 vectors, fixed-seed keys)
Each vector is a message with the device's pins and saved state; the judge decides, and the script checks that it
decides what the vector expects. Nothing here decides.

Run:  python3 stolen_key.py
"""
import copy, json, os, sys

# Find the repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
KS = os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch")
sys.dont_write_bytecode = True   # leave no __pycache__ in the repository
sys.path.insert(0, KS)
import heart_switch as hs  # noqa: E402

with open(os.path.join(KS, "vectors.json"), encoding="utf-8") as f:
    VECTORS = {v["name"]: v for v in json.load(f)["vectors"]}

# Each stolen key (the book's table), and the vectors that show what it can and can't do.
ROWS = [
    ("The Command Center's cut key, no root", [
        "no root: the CC's device cut lapses a day after it was heard",
        "no root: a second cut from the CC within 30 days is refused"]),
    ("The Command Center's cut key, under a root", [
        "under a root, the CC's device cut with its certificate is applied, not wide, and lapses a day after it was heard",
        "under a root, the CC's device cut without its certificate is refused, not a forgery",
        "under a root, the CC's broad cut is refused even with its certificate for all"]),
    ("The Command Center's lease key, under a root (the daily certificates)", [
        "lease refused under a root: no certificate",
        "lease refused under a root: certificate ended on the synchronised clock, issuedAt inside it"]),
    ("A cut authority's key, under a root", [
        "wide cut without log is provisional",
        "second unlogged wide cut from one signer within 30 days"]),
    ("A restore that is forged, backdated or rushed (the root path)", [
        "wide lift refused: restore not signed by the root",
        "wide lift refused: restore dated more than 10 minutes before its log entry",
        "wide lift refused: lift entry less than the wait after the restore's witnessed head",
        "wide lift refused: one confirmation adds the wait",
        "wide cut lifted by a logged root restore and lift entry"]),
]


def verdict(got):
    """A short reading of the judge's answer."""
    if not got["ok"]:
        return f"refused {got.get('status', '')}".rstrip() + f": {got['why']}"
    res = got.get("result") or {}
    if "lifted" in res:
        return f"lifted ({got['status']})"
    cut = res.get("cut") or {}
    if cut.get("provisional"):
        return f"applied ({got['status']}), but only for 24 h: it lapses"
    return f"applied ({got['status']})"


agree = total = 0
for title, names in ROWS:
    print(title)
    for name in names:
        v = VECTORS[name]
        got = hs.run(copy.deepcopy(v))                     # the judge: heart_switch.run
        same = got["ok"] == v["expect"]["ok"] and got.get("status") == v["expect"].get("status")
        agree += same
        total += 1
        print(f"  {name}")
        print(f"     -> {verdict(got)}{'' if same else '   (NOT what the vector expects)'}")
print(f"{agree} of {total} as the vectors expect")
