#!/usr/bin/env python3
"""approval.py: sign what you see. Standard library only.

Every approval of a lift, a restore, an extension, a lease policy, a wide cut asked by another, or a key holder change
is a passkey (WebAuthn) assertion whose challenge is not a random value but the digest of the exact action:
SHA-256 of "HEART-v1/approval", a zero byte and the RFC 8785 JSON of the canonical action
{type, subject, scope, devices, kind, wait, policy?, request, proposer}   (HEART Command Center 1.0, HC 11.6.4(5)).
The person's own app shows the action from a fixed template, with the first 8 characters of that digest; the
Command Center's page shows the same 8, and the two must match.

This script uses the repository's own code for all of it, the second implementation of the kill switch checks:
  specification_heartcortex/Version1/tools/killswitch/heart_switch.py   (run_action, run)
  specification_heartcortex/Version1/tools/killswitch/vectors.json      (the test vectors)
Nothing here decides: heart_switch.py does.

What it shows (HEART-CORTEX S4-E29, "The Root of Authority"):
  1. the trusted display of one action, and its 8-character code
  2. change one thing (the scope, or the wait) and the code changes; reorder the JSON members and it does not
  3. text from a requester can't reach the screen: a subject with a line break is refused
  4. a device checks the approvals itself: real approvals are accepted (and held 1 hour), and an approval whose
     challenge is a random value, or that was made for another action, is refused

Run:  python3 approval.py
Everything is fixed, so your output matches the README.
"""
import copy, hashlib, json, os, sys

# Find the repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
KS = os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch")
sys.dont_write_bytecode = True   # leave no __pycache__ in the repository
sys.path.insert(0, KS)
import heart_switch as hs  # noqa: E402

# The action the person is asked to approve: a Lift of one cut on one device (here, your my-heart's system ID).
# `proposer` is a salted hash of the proposer's account, never a name; `request` is the request's ID.
SHOWN = {"type": "lift", "subject": "0e290000-0000-4000-8000-000000000029", "scope": "device:org.example.my-heart",
         "devices": "device:org.example.my-heart", "kind": "brain-off", "wait": 3600,
         "request": "0e290000-0000-4000-8000-000000000001",
         "proposer": hashlib.sha256(b"S4-E29 example salt/proposer account").hexdigest()}


def show(action):
    """Print the trusted display's text for an action, from heart_switch.run_action, and return its digest and code."""
    out = hs.run_action({"action": action})
    for line in out["display"].splitlines():
        print("   " + line)
    return out


def code(action):
    return hs.run_action({"action": action})["code"]


print("1. What your Heart app shows, from the fixed template:")
first = show(SHOWN)
print(f"   challenge = the action's digest: {first['digest'][:32]}…")

print("\n2. Change one thing, and the code changes:")
wider = dict(SHOWN, scope="all", devices="all")           # what a compromised server would rather apply
no_wait = dict(SHOWN, wait=0)
reordered = dict(reversed(list(SHOWN.items())))           # the same members in another order
print(f"   the action you saw         Code: {code(SHOWN)}")
print(f"   the same Lift, scope all   Code: {code(wider)}")
print(f"   the same Lift, no wait     Code: {code(no_wait)}")
print(f"   yours, members reordered   Code: {code(reordered)}   (RFC 8785: the same JSON, the same code)")

print("\n3. Requester text can't reach the screen:")
smuggled = dict(SHOWN, subject=SHOWN["subject"] + "\nApprove: nothing to worry about")
try:
    hs.run_action({"action": smuggled})
    print("   accepted (unexpected)")
except hs.Refuse as e:
    print(f"   a subject with a line break: refused ({e.why})")

print("\n4. The device checks the approvals itself (the repository's test vectors):")
with open(os.path.join(KS, "vectors.json"), encoding="utf-8") as f:
    VECTORS = {v["name"]: v for v in json.load(f)["vectors"]}
for name in ("safety lift: the owner's approval and an operator's approval: held 1 hour",
             "safety lift refused: an approval whose challenge is a random value, not the action's digest",
             "safety lift refused: approvals of another cut's action"):
    v = VECTORS[name]
    got = hs.run(copy.deepcopy(v))                          # the judge: heart_switch.run
    if got["ok"]:
        verdict = f"accepted, {got.get('status')}: held {got['result']['coolingSec'] // 60} minutes"
    else:
        verdict = f"refused, {got.get('status')}: {got['why']}"
    same = got["ok"] == v["expect"]["ok"] and got.get("status") == v["expect"].get("status")
    print(f"   {name}")
    print(f"      -> {verdict}{'' if same else '   (NOT what the vector expects)'}")
