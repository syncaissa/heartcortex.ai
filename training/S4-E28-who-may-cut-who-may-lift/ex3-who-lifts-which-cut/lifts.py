#!/usr/bin/env python3
"""lifts.py: a lift is harder than a cut, and a Lift never brings the brain back. Standard library only.

It plays one device (a home assistant that only advises, kill switch class KS-0, no physical capability) with its
Command Center, its owner, a second owner credential (another person of the household, enrolled as a second owner
key) and one cut authority, and hands every message to the repository's own device-side judge, the second
implementation of the kill switch checks:
  specification_heartcortex/Version1/tools/killswitch/heart_switch.py   (accept_lease, apply_cut, check_lift, tick)
Nothing here decides: the judge does, by API Standard 7.4 rules 13, 13.1 and 13.2.

What it shows (HEART-CORTEX S4-E28, "Any One Can Stop; Many Must Agree to Go"):
  A. the owner's ordinary cut: the owner lifts it alone, at once, and the brain is still off until a fresh lease
  B. the owner's safety cut ("Stop: I think something is wrong"): the owner alone can't lift it; the owner and a
     second party can, and then the device holds the Lift for an hour; a copy changes nothing; a cut made in that
     hour stands

Run:  python3 lifts.py
The keys come from fixed seeds, so your output matches the README. Time is the judge's own clock model (tick):
no real hour passes.
"""
import hashlib, os, sys

# Find the repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.dont_write_bytecode = True   # leave no __pycache__ in the repository
sys.path.insert(0, os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch"))
import heart_switch as hs  # noqa: E402

SYSTEM = "org.example.home-helper"
MODEL = {"id": "example/helper-brain", "version": "1"}
NO_CLOCK = 0                      # the judge's "now": 0 means this device's clock was never set
MINUTE = 60 * 1000


def seed(label):
    """A fixed 32-byte Ed25519 seed per key, so every run prints the same."""
    return hashlib.sha256(b"S4-E28 " + label.encode()).digest()


def pub(label):
    return hs.b64u_encode(hs.ed25519_public(seed(label)))


def sign(label, typ, obj):
    """Ed25519 over "HEART-v1/<type>", a zero byte and the RFC 8785 JSON: the type is part of what is signed."""
    return hs.b64u_encode(hs.ed25519_sign(seed(label), hs.signed_bytes(typ, obj)))


# What the device pinned: the Command Center's five keys, two owner keys (two people) and one cut authority.
PINS = {"commandCenter": {job: pub("cc-" + job) for job in ("lease", "cut", "lift", "answer", "decision")},
        "cutAuthorities": [{"id": "owner", "key": pub("owner"), "by": "owner"},
                           {"id": "owner-2", "key": pub("second-owner"), "by": "owner"},
                           {"id": "inspector", "key": pub("inspector"), "by": "cut-authority"}],
        "root": None, "restoreNeedsOwner": False, "physical": False, "class": "KS-0", "maxLeaseSec": 300,
        "warden": None}
FACTS = hs.facts_from_config({"system": SYSTEM, "models": [MODEL], "uses": ["explain"]})
state = hs.new_state()


def uid(tag):
    return "00000000-0000-4000-8000-0000000000" + tag


def lease(n):
    """A renewal (fresh nonce, current cut epoch) and the lease that answers it, signed with the lease key."""
    nonce = hs.b64u_encode(hashlib.sha256(b"nonce %d" % n).digest()[:16])
    state["nonces"].append({"nonce": nonce, "ageMs": 0})
    L = {"type": "lease", "system": SYSTEM, "lease": uid("a%d" % n), "nonce": nonce, "cutEpoch": state["cutEpoch"],
         "models": [MODEL], "uses": ["explain"], "issuedAt": "2026-12-14T10:00:00Z", "expiresAt": "2026-12-14T10:05:00Z"}
    return {"lease": L, "signature": sign("cc-lease", "lease", L)}


def cut(cid, by, signer, safety=False):
    """A brain-off cut for this device, signed by `signer`; safety: true is the "Stop: I think something is wrong"."""
    s = {"type": "cut", "id": cid, "kind": "brain-off", "scope": "device:" + SYSTEM, "at": "2026-12-14T10:01:00Z",
         "system": SYSTEM, "by": by, "key": pub(signer)}
    if safety:
        s["safety"] = True
    return {"signal": s, "signature": sign(signer, "cut", s)}


def lift(lid, cid, second=False):
    """The owner's Lift of one cut: its ID, its exact scope, its veto epoch (0). With `second`, the second owner
    credential signs the same Lift too (ownerSignature): a second person, with a key of a different holder."""
    L = {"type": "lift", "id": lid, "cut": cid, "scope": "device:" + SYSTEM, "epoch": 0, "by": "owner",
         "at": "2026-12-14T10:02:00Z", "system": SYSTEM}
    w = {"lift": L, "signature": sign("owner", "lift", L)}
    if second:
        w["ownerSignature"] = sign("second-owner", "lift", L)
    return {"wrapper": w}


def judge(what, fn, *args):
    """Run one check of the judge and print its verdict on one line."""
    try:
        r = fn(PINS, FACTS, state, *args, NO_CLOCK)
        if "outcome" in r:
            out = f"{r['outcome']}, cut epoch {r['cutEpoch']}"
        elif "lifted" in r:
            out = f"lifted at once, {r['cuts']} cut(s) in force"
        elif "coolingSec" in r:
            out = f"HELD (202), coolingSec {r['coolingSec']}"
        else:
            out = "accepted"
    except hs.Refuse as e:
        # 202 without coolingSec: the Lift waits for a party it lacks, and the cut stays
        out = "PENDING (202), the cut stays" if e.status == 202 else f"REFUSED ({e.status}): {e.why}"
    print(f"{what:<32} {out}")


def may_run():
    print(f"{'  brain may run?':<32} {'no' if hs.brainless(state) else 'yes'}, "
          f"{len(state['cuts'])} cut(s) in force, cut epoch {state['cutEpoch']}")


def wait(minutes):
    """Let time pass on the device's saved monotonic clock (the judge's clock model)."""
    hs.tick(state, minutes * MINUTE)
    print(f"({minutes} minutes pass)")


print("A. THE OWNER'S ORDINARY CUT")
judge("lease 1", hs.accept_lease, lease(1))
judge("owner: Stop", hs.apply_cut, cut(uid("c1"), "owner", "owner"))
judge("owner's Lift of it", hs.check_lift, lift(uid("f1"), uid("c1")))
may_run()
judge("fresh lease 2, new cut epoch", hs.accept_lease, lease(2))
may_run()
print()
print("B. THE OWNER'S SAFETY CUT: \"Stop: I think something is wrong\"")
judge("owner: Stop, safety", hs.apply_cut, cut(uid("c2"), "owner", "owner", safety=True))
judge("owner's Lift alone", hs.check_lift, lift(uid("f2"), uid("c2")))
judge("owner + second owner credential", hs.check_lift, lift(uid("f3"), uid("c2"), second=True))
wait(30)
judge("the same Lift again", hs.check_lift, lift(uid("f3"), uid("c2"), second=True))
judge("inspector cuts, in the hour", hs.apply_cut, cut(uid("c3"), "cut-authority", "inspector"))
wait(30)
may_run()
print("  in force:", ", ".join(f"{c['id'][-2:]} by the {c['role']}" for c in state["cuts"]))
