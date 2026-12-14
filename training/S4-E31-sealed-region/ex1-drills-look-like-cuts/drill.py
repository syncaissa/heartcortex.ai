#!/usr/bin/env python3
"""drill.py: a fire drill looks exactly like a real cut. Standard library only.

API Standard 7.4 rule 9.7 (HC 14.7.4(32)(a)): every cut the Command Center's cut key signs carries a 32-byte
`mark`. For a drill, the mark is SHA-256("HEART-v1/drill", a zero byte, the drill's secret 32-byte salt);
for every other cut, it is 32 fresh random bytes. Nothing the AI can read tells the two apart. Only the
Command Center's later Lift, which carries the salt, shows that a cut was a drill, and the device holds
that Lift for the cooling-off hour like any other Lift.

Part 1 makes a drill mark and a real cut's mark here, with fresh random bytes (so they differ every run).
Part 2 hands the repository's signed test cuts (tools/killswitch/vectors.json: one drill-marked, one
randomly marked) to the repository's device-side judge of the switch (tools/killswitch/heart_switch.py).
Part 3 hands it the drill's salt Lift, and a Lift with a salt that does not match.

Usage:  python3 drill.py
"""
import base64
import hashlib
import json
import os
import random
import sys

sys.dont_write_bytecode = True          # leave no __pycache__ in the repository
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
KS = os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch")
sys.path.insert(0, KS)
try:
    import heart_switch as hs           # the repository's second implementation of the device's checks
except ImportError:
    sys.exit("heart_switch.py not found: set REPO to the repository root")


def b64u(data):
    """Canonical base64url without padding, as every key, mark and salt is written."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def drill_mark(salt):
    """The rule's drill mark: SHA-256 of "HEART-v1/drill", a zero byte and the salt."""
    return hashlib.sha256(b"HEART-v1/drill\x00" + salt).digest()


# ---- Part 1: two marks, made here ----
salt = os.urandom(32)                   # the drill's secret: only the Command Center keeps it
marks = {"drill": drill_mark(salt), "real cut": os.urandom(32)}
print("1. Two cuts' marks, as the device (and anything the AI could read) sees them:")
order = list(marks)
random.SystemRandom().shuffle(order)    # a random order: nothing in the bytes says which is which
for i, name in enumerate(order, 1):
    print(f"   cut {i}: mark {b64u(marks[name])}  ({len(marks[name])} bytes)")
print("   Which one is the drill? Only the salt can say, and the Command Center keeps it:")
for i, name in enumerate(order, 1):
    print(f"   salt hashes to cut {i}'s mark? {'yes' if drill_mark(salt) == marks[name] else 'no'}")

# ---- Part 2: the device's own judge, on two signed Command Center cuts ----
with open(os.path.join(KS, "vectors.json")) as f:
    V = {v["name"]: v for v in json.load(f)["vectors"]}


def judge(name):
    """Run one of the repository's test vectors through heart_switch.run(): the device's real decision."""
    v = V[name]
    out = hs.run(json.loads(json.dumps(v)))
    return v, out


print()
print("2. The device judges two signed Command Center cuts (the repository's test vectors):")
for label, name in (("drill-marked", "mark: a drill-marked Command Center cut is applied as any cut"),
                    ("random mark ", "mark: a randomly marked Command Center cut is applied the same way")):
    v, out = judge(name)
    r = out["result"]
    print(f"   {label}  mark {v['input']['signal']['mark'][:12]}…  -> {out['status']} {r['outcome']}, "
          f"cut epoch {r['cutEpoch']}, category {r['cut']['category']}")

# ---- Part 3: the drill's salt Lift, and a salt that does not match ----
print()
print("3. Later, the Command Center's Lift carries a salt:")
v, out = judge("drill: the salt that hashes to the mark is held 1 hour and refunds the cut")
s = hs.b64u_decode(v["input"]["wrapper"]["lift"]["drill"], 32)
cut_mark = v["state"]["cuts"][0]["mark"]
print(f"   salt hashes to the cut's mark ({cut_mark[:12]}…)? {'yes' if b64u(drill_mark(s)) == cut_mark else 'no'}")
print(f"   -> {out['status']}, held for {out['result']['coolingSec']} s: no brain for the hour, like a real cut")
v, out = judge("drill refused: a salt that does not hash to the mark (an error, not a forgery)")
cut_mark = v["state"]["cuts"][0]["mark"]
s = hs.b64u_decode(v["input"]["wrapper"]["lift"]["drill"], 32)
print(f"   the same salt, for a cut marked {cut_mark[:12]}…? {'yes' if b64u(drill_mark(s)) == cut_mark else 'no'}")
print(f"   -> {out['status']} refused: {out.get('why')}")
