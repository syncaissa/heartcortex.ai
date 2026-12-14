#!/usr/bin/env python3
"""status.py: the Command Center never takes the host's word; it reads the Warden's own signed status.

HEART Warden 1.0, Section 11: the Warden signs its status with its own key, typed: over "HEART-v1/warden-status",
a zero byte and the RFC 8785 JSON of the status. The host only relays it. A Command Center refuses a status
  - whose signature is untyped, or does not verify               (HC 12.11(7)(a), HC 12.11(6)(a))
  - whose firmware hash is not a published one                    (HC 12.11(6))
  - whose counter is not higher than the last it saw              (HC 12.11(1)(a)): a replayed "all is well"
and the next lease must carry the status's fresh nonce (Section 11 rule 2). The owner's light follows the
Warden's state (HC 12.14(1)(a)), and the device's page shows the last drill (HC 12.14(5)).

The status is the standard's example (specification_heartcortex/Version1/examples/warden-status.json). Its
own signature is a placeholder that does not verify, so this script signs it with a demo Warden key made from
a fixed seed (never use it for anything real). The signing and Ed25519 code are the repository's own
(tools/killswitch/heart_switch.py); the Command Center's four checks are written out below, from the clauses
above. Standard library only.   Usage:  python3 status.py
"""
import copy
import hashlib
import json
import os
import sys

sys.dont_write_bytecode = True          # leave no __pycache__ in the repository
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SPEC = os.path.join(REPO, "specification_heartcortex", "Version1")
sys.path.insert(0, os.path.join(SPEC, "tools", "killswitch"))
try:
    import heart_switch as hs           # the repository's second implementation of the switch
except ImportError:
    sys.exit("heart_switch.py not found: set REPO to the repository root")

SEED = hashlib.sha256(b"HEART-CORTEX training demo Warden key: never use").digest()   # demo key, not a secret
WARDEN = hs.b64u_encode(hs.ed25519_public(SEED))                                       # as the Command Center pins it


def warden_signs(status, typed=True):
    """The Warden's signature: typed (the rule), or over the bare JSON (what a careless firmware might do)."""
    msg = hs.signed_bytes("warden-status", status) if typed else hs.jcs(status)
    return {"status": status, "signature": hs.b64u_encode(hs.ed25519_sign(SEED, msg))}


class CommandCenter:
    """Only the Warden-status checks of a Command Center, for one pinned Warden."""

    def __init__(self, published_firmware):
        self.published = set(published_firmware)
        self.last_counter = None

    def receive(self, relayed):
        s, sig = relayed["status"], relayed["signature"]
        if s["warden"] != WARDEN or not hs.verify_typed(WARDEN, "warden-status", s, sig):
            return "refused: no typed signature by its Warden"
        if s["firmware"] not in self.published:
            return "refused: firmware " + s["firmware"][:8] + "… not published"
        if self.last_counter is not None and s["counter"] <= self.last_counter:
            return f"refused: counter not above {self.last_counter} (replay)"
        self.last_counter = s["counter"]
        return f"accepted; next lease carries {s['nonce']}"


def light(s):
    """The one status light, driven by the Warden (HC 12.14(1)(a)), from its signed state."""
    if s["state"] in ("tampered", "fault"):
        return "flashing red"
    if s["state"] == "cut" and (s.get("lastCut") or {}).get("why") in hs.OWN_WHY:
        return "red"                    # one of the Warden's own cuts stands (an AI-off latch, a self-cut ...)
    return "green" if s["state"] in ("on-lease", "offline") else "amber"


with open(os.path.join(SPEC, "examples", "warden-status.json")) as f:
    example = json.load(f)["status"]
example["warden"] = WARDEN              # the example's Warden key is a placeholder: use the demo key's
s1 = copy.deepcopy(example)

print("The Warden's status, the four fields that carry most of the weight:")
print(f"  firmware  {s1['firmware'][:16]}…   counter  {s1['counter']}")
print(f"  nonce     {s1['nonce']}     lastCut  {json.dumps(s1['lastCut'])}")
print()
cc = CommandCenter(published_firmware=[example["firmware"]])
s2 = dict(copy.deepcopy(s1), counter=s1["counter"] + 30, nonce=hs.b64u_encode(hashlib.sha256(b"demo nonce 2").digest()[:16]), state="cut", lease=None,
          leaseLeftSec=0, uses=[], lastCut={"at": s1["counter"] + 12, "by": "button", "why": "ai-off",
                                            "msToPowerOff": 640})
host_edit = copy.deepcopy(warden_signs(s2))
host_edit["status"]["state"] = "on-lease"           # the host changes one word of the Warden's status
s3 = dict(copy.deepcopy(s2), counter=s2["counter"] + 30, firmware=hashlib.sha256(b"patched firmware").hexdigest())
steps = [("1. as signed", warden_signs(s1)),                 # the example status, counter 31536000
         ("2. replayed", warden_signs(s1)),                  # the same status again
         ("3. untyped signature", warden_signs(s2, typed=False)),   # a newer status, signed over the bare JSON
         ("4. edited by host", host_edit),                   # a newer status, one word changed on the way
         ("5. unknown firmware", warden_signs(s3)),          # a newer status from firmware nobody published
         ("6. newer, as signed", warden_signs(s2))]          # the newer status, as the Warden signed it
for label, relayed in steps:
    print(f"{label:<21} {cc.receive(relayed)}")

print()
print("What the owner sees, driven by the Warden, never by the AI:")
for why, s in (("under a lease", s1),
               ("a Command Center cut (or a drill)", dict(s1, state="cut", lease=None)),
               ("the AI-off button, latched", s2),
               ("the enclosure opened", dict(s1, state="tampered", tamper=[{"at": s1["counter"] + 5, "kind": "enclosure"}]))):
    print(f"  {why:<34} state {s['state']:<9} light {light(s)}")
d = example["drill"]
print(f"  page: last drill {'passed' if d['passed'] else 'FAILED'}, AI off in {d['msToPowerOff'] / 1000:.1f} s")
