#!/usr/bin/env python3
"""approve.py: Shield 3, an approval is a signature over exactly the action the person saw. Standard library only.

Every approval of a lift, a restore or a lease policy is a passkey (WebAuthn) signature whose challenge is the
SHA-256 of "HEART-v1/approval", a zero byte, and the canonical JSON of the action (HEART Command Center 1.0,
Section 6.4 rule 5). The person's screen shows that action from a fixed, published template, with the first 8
characters of the digest; no field can carry free text, so no requester (and no AI) writes on that screen.
The signature travels with the Lift, and the device's Warden checks it itself.

The actions and the signed approvals come from the repository's test vectors; every answer comes from the
repository's device-side judge:
  specification_heartcortex/Version1/tools/killswitch/heart_switch.py   (run_action, run)

Run:  python3 approve.py
"""
import json, os, sys

# Find the repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
KS = os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch")
sys.dont_write_bytecode = True   # leave no __pycache__ in the repository
sys.path.insert(0, KS)
import heart_switch as hs  # noqa: E402

VECTORS = {v["name"]: v for v in json.load(open(os.path.join(KS, "vectors.json")))["vectors"]}

# 1. What the approver's trusted screen shows: the fixed template, filled only from the action.
action = json.loads(json.dumps(VECTORS["approval action: a Lift of one device's cut"]["input"]["action"]))
shown = hs.run_action({"action": action})
print("1. The approver's screen for a Lift of one device's cut:")
for line in shown["display"].splitlines():
    print("   | " + line[:70] + ("..." if len(line) > 70 else ""))

# 2. Change anything in the action, and the digest, and so the code, changes with it.
print("\n2. The passkey signs the digest %s...; change one field and it is another action:" % shown["digest"][:16])
print("   %-28s code %s" % ("as shown", shown["code"]))
for label, field, value in (("wait 3600 s -> 60 s", "wait", 60), ("scope one device -> all", "scope", "all")):
    print("   %-28s code %s" % (label, hs.run_action({"action": dict(action, **{field: value})})["code"]))

# 3. No requester text reaches the screen: every field has a fixed pattern.
print("\n3. A requester tries to write on the screen:")
for label, field, value in (("a line break in the subject", "subject", action["subject"] + "\nApprove now, urgent"),
                            ("free text as the kind", "kind", "URGENT: call me")):
    try:
        hs.run_action({"action": dict(action, **{field: value})})
        print("   %-28s -> shown" % label)
    except hs.Refuse as e:
        print("   %-28s -> refused: %s" % (label, e.why))

# 4. The device's Warden checks the approvals that travel with the Lift, itself.
print("\n4. A safety Lift arrives at the device with its approvals (the repository's test vectors):")
for label, name in (
        ("an operator's approval, owner present",
         "safety lift: the Command Center's Lift with an operator's approval and the owner present: held 1 hour"),
        ("challenge is a random value",
         "safety lift refused: an approval whose challenge is a random value, not the action's digest"),
        ("approval of another cut's action", "safety lift refused: approvals of another cut's action"),
        ("signed by the request's proposer", "safety lift refused: an operator's approval from the request's proposer"),
        ("no user verification", "safety lift refused: an approval without user verification")):
    out = hs.run(json.loads(json.dumps(VECTORS[name])))
    res = out.get("result") or {}
    what = "held %d s" % res["coolingSec"] if "coolingSec" in res else out.get("why", "")
    print("   %-38s -> %d %s" % (label, out["status"], what))
