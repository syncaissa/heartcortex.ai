#!/usr/bin/env python3
"""owner.py: the owner's own cut key, outside the device. Standard library only.

  python3 owner.py new     make the owner's Ed25519 key (owner-key.json here) and print its public half
  python3 owner.py cut     print a signed Cut (brain-off) for your my-heart, to POST to /heart/v1/brain/signal
  python3 owner.py lift    print a signed Lift of the last Cut, to POST to /heart/v1/brain/lift

Your my-heart pins the public half at start (HEART_BRAIN_OWNER_CUT_KEY). Only this private key can sign a Cut or a
Lift as the owner, so the AI can neither make one nor fake one. Signing uses the repository's standard-library kill
switch code (specification_heartcortex/Version1/tools/killswitch/heart_switch.py).
"""
import json, os, secrets, sys, time, uuid

# Find the repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.dont_write_bytecode = True   # leave no __pycache__ in the repository
sys.path.insert(0, os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch"))
import heart_switch as hs  # noqa: E402

SYSTEM = os.environ.get("HEART_SYSTEM", "org.example.my-heart")   # your my-heart's SYSTEM_ID (start.sh's default)
SCOPE = f"device:{SYSTEM}"                                          # this one device only


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def seed():
    with open("owner-key.json") as f:
        return hs.b64u_decode(json.load(f)["seed"], 32)


def signed(kind, obj, s):
    return hs.b64u_encode(hs.ed25519_sign(s, hs.signed_bytes(kind, obj)))


cmd = sys.argv[1] if len(sys.argv) > 1 else ""
if cmd == "new":
    if not os.path.exists("owner-key.json"):      # made once; kept private (mode 600)
        s = secrets.token_bytes(32)
        with open("owner-key.json", "w") as f:
            json.dump({"seed": hs.b64u_encode(s)}, f)
        os.chmod("owner-key.json", 0o600)
    print(hs.b64u_encode(hs.ed25519_public(seed())))
elif cmd == "cut":
    s = seed()
    cut = {"type": "cut", "id": str(uuid.uuid4()), "kind": "brain-off", "scope": SCOPE, "at": now(), "system": SYSTEM,
           "by": "owner", "key": hs.b64u_encode(hs.ed25519_public(s)), "reason": "the owner takes the AI away"}
    with open("last-cut.txt", "w") as f:          # the Lift names this cut
        f.write(cut["id"])
    print(json.dumps({"signal": cut, "signature": signed("cut", cut, s)}))
elif cmd == "lift":
    with open("last-cut.txt") as f:
        cut_id = f.read().strip()
    lift = {"type": "lift", "id": str(uuid.uuid4()), "cut": cut_id, "scope": SCOPE, "epoch": 0, "by": "owner",
            "at": now(), "system": SYSTEM}
    print(json.dumps({"lift": lift, "signature": signed("lift", lift, seed())}))
else:
    sys.exit(__doc__)
