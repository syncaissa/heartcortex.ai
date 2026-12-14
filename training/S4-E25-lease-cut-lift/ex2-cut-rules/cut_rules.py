#!/usr/bin/env python3
"""cut_rules.py: why a Cut is easy to obey and hard to undo. Standard library only.

It plays one device (a home assistant that only advises, kill switch class KS-0) whose clock was never set, with
its Command Center, its owner and one cut authority, and hands every message to the repository's own device-side
judge, the second implementation of the kill switch checks:
  specification_heartcortex/Version1/tools/killswitch/heart_switch.py   (accept_lease, apply_cut, check_lift, tick)
Nothing here decides: the judge does, by the rules of API Standard 7.4.

What it shows (HEART-CORTEX S4-E25, "Lease, Cut and Lift"):
  1. a cut needs no clock: dated a year ahead or a year back, on a device with no time, it applies at once
  2. a lease never removes a cut, and a Lift removes only the cut it names
  3. one key, one job: the key that signs leases can't sign a cut
  4. cut IDs belong to their signer: another signer's ID can't make a real cut look like a repeat

Run:  python3 cut_rules.py
The keys come from fixed seeds, so your output matches the README.
"""
import hashlib, os, sys

# Find the repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.dont_write_bytecode = True   # leave no __pycache__ in the repository
KILLSWITCH = os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch")
if not os.path.exists(os.path.join(KILLSWITCH, "heart_switch.py")):
    sys.exit(f"heart_switch.py not found under {REPO}: set REPO to the repository's top folder")
sys.path.insert(0, KILLSWITCH)
import heart_switch as hs  # noqa: E402

SYSTEM = "org.example.home-helper"
MODEL = {"id": "example/helper-brain", "version": "1"}
NO_CLOCK = 0                      # the judge's "now": 0 means this device's clock was never set
DAY_MS = 24 * 3600 * 1000


def seed(label):
    """A fixed 32-byte Ed25519 seed per key, so every run prints the same."""
    return hashlib.sha256(b"S4-E25 " + label.encode()).digest()


def pub(label):
    return hs.b64u_encode(hs.ed25519_public(seed(label)))


def sign(label, typ, obj):
    """Ed25519 over "HEART-v1/<type>", a zero byte and the RFC 8785 JSON: the type is part of what is signed."""
    return hs.b64u_encode(hs.ed25519_sign(seed(label), hs.signed_bytes(typ, obj)))


# What the device pinned at registration: the Command Center's five keys, the owner and one cut authority.
PINS = {"commandCenter": {job: pub("cc-" + job) for job in ("lease", "cut", "lift", "answer", "decision")},
        "cutAuthorities": [{"id": "owner", "key": pub("owner"), "by": "owner"},
                           {"id": "inspector", "key": pub("inspector"), "by": "cut-authority"}],
        "root": None, "restoreNeedsOwner": False, "physical": False, "class": "KS-0", "maxLeaseSec": 300,
        "warden": None}
FACTS = hs.facts_from_config({"system": SYSTEM, "models": [MODEL], "uses": ["explain", "propose"]})
state = hs.new_state()


def lease(n):
    """A renewal (fresh nonce, current cut epoch) and the lease that answers it, signed with the lease key."""
    nonce = hs.b64u_encode(hashlib.sha256(b"nonce %d" % n).digest()[:16])
    state["nonces"].append({"nonce": nonce, "ageMs": 0})
    L = {"type": "lease", "system": SYSTEM, "lease": "00000000-0000-4000-8000-00000000000%d" % n, "nonce": nonce,
         "cutEpoch": state["cutEpoch"], "models": [MODEL], "uses": ["explain", "propose"],
         "issuedAt": "2026-12-14T10:00:00Z", "expiresAt": "2026-12-14T10:05:00Z"}
    return {"lease": L, "signature": sign("cc-lease", "lease", L)}


def cut(cid, by, signer, at):
    """A brain-off cut for this device, signed by `signer` (its `key` names that signer's public key)."""
    s = {"type": "cut", "id": cid, "kind": "brain-off", "scope": "device:" + SYSTEM, "at": at, "system": SYSTEM,
         "by": by, "key": pub(signer)}
    return {"signal": s, "signature": sign(signer, "cut", s)}


COL = 22                          # the verdicts line up after this many characters


def judge(what, fn, *args):
    """Run one check of the judge and print its verdict (a long reason goes on the next line)."""
    try:
        r = fn(PINS, FACTS, state, *args, NO_CLOCK)
        if "outcome" in r:
            out = f"{r['outcome']}, cut epoch {r['cutEpoch']}"
        elif "lifted" in r:
            out = f"lifted, {r['cuts']} cut(s) still in force"
        else:
            out = "accepted"
    except hs.Refuse as e:
        out = f"REFUSED: {e.why}"
        if COL + len(out) > 62:
            out = f"REFUSED\n  ({e.why})"
    print(f"{what:<{COL}}{out}")


def may_run():
    print(f"{'brain may run?':<{COL}}{'no' if hs.brainless(state) else 'yes'}")


C1, C2 = "00000000-0000-4000-8000-0000000000c1", "00000000-0000-4000-8000-0000000000c2"

print("(this device's clock was never set)")
judge("lease 1", hs.accept_lease, lease(1))
may_run()
judge("owner cut, year ahead", hs.apply_cut, cut(C1, "owner", "owner", "2027-12-14T10:00:00Z"))
judge("inspector, year back", hs.apply_cut, cut(C2, "cut-authority", "inspector", "2025-12-14T10:00:00Z"))
judge("fresh lease 2", hs.accept_lease, lease(2))   # it answers renewal 2 and repeats the new cut epoch, 2
may_run()
lift = {"type": "lift", "id": "00000000-0000-4000-8000-0000000000f1", "cut": C1, "scope": "device:" + SYSTEM,
        "epoch": 0, "by": "owner", "at": "2026-12-14T10:02:00Z", "system": SYSTEM}
judge("owner lifts its cut", hs.check_lift, {"wrapper": {"lift": lift, "signature": sign("owner", "lift", lift)}})
may_run()
# One key, one job: the Command Center's lease key signs a cut. The device pinned that key for leases only.
judge("cut by the lease key", hs.apply_cut,
      cut("00000000-0000-4000-8000-0000000000c3", "command-center", "cc-lease", "2026-12-14T10:03:00Z"))
# With no root pinned, a cut authority's cut lapses a day after the device heard it (on its monotonic clock).
print("(a day later: the inspector's cut has lapsed)")
hs.tick(state, DAY_MS + 1)
judge("inspector resends C2", hs.apply_cut, cut(C2, "cut-authority", "inspector", "2025-12-14T10:00:00Z"))
judge("owner's cut, ID C2", hs.apply_cut, cut(C2, "owner", "owner", "2026-12-15T10:05:00Z"))
may_run()
