#!/usr/bin/env python3
"""lift.py: Shield 4, a lift is harder than a cut, judged by the repository's own code. Standard library only.

A pump station has pinned its Command Center's five keys and its owner's cut key. No root is pinned.
  1. The owner cuts, and the owner lifts: one of the few one-step lifts, applied at once.
  2. The Command Center cuts. Its lift key alone is not enough: the row also needs the owner's part, so the Lift
     carries two parties, keys of different holders. Once complete, it is HELD for one hour on the device's saved
     monotonic clock (202 with coolingSec), and a copy of the same Lift changes nothing.
  3. A restart (the saved state written out and read back) neither restarts nor shortens the hour.
  4. In that hour the owner cuts again. The new cut stays, whatever the held Lift does.
  5. When the hour is over the held Lift acts: the Command Center's cut is gone, the owner's new cut stands.
(API Standard 7.4 rules 13 and 13.1, HC 14.7.4(43); HEART Kill Switch 1.0, KSR-25.)

Every message goes to the repository's device-side judge, the second implementation of the kill switch checks:
  specification_heartcortex/Version1/tools/killswitch/heart_switch.py   (apply_cut, check_lift, tick)
Nothing in this script decides; it only signs, hands messages over, moves the clock and prints the verdicts.

Run:  python3 lift.py
The keys and IDs come from fixed seeds, so your output matches the README.
"""
import hashlib, json, os, sys

# Find the repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.dont_write_bytecode = True   # leave no __pycache__ in the repository
sys.path.insert(0, os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch"))
import heart_switch as hs  # noqa: E402

SYSTEM = "org.example.pump-7"
SCOPE = "device:" + SYSTEM
AT = "2026-12-14T10:00:00Z"      # the date on each message (a cut is obeyed whatever its date says)
NO_CLOCK = 0                     # the judge's "now": 0 means a clock that was never set (nothing here needs one)
MIN = 60 * hs.SEC


def seed(label):
    """A fixed 32-byte Ed25519 seed per key, so every run prints the same."""
    return hashlib.sha256(b"S4-E34 " + label.encode()).digest()


def pub(label):
    return hs.b64u_encode(hs.ed25519_public(seed(label)))


def sign(label, typ, obj):
    """Ed25519 over "HEART-v1/<type>", a zero byte, and the object's RFC 8785 canonical JSON."""
    return hs.b64u_encode(hs.ed25519_sign(seed(label), hs.signed_bytes(typ, obj)))


# What the pump pinned: its Command Center's five keys (one per job) and its owner's cut key.
pins = {"commandCenter": {j: pub("cc-" + j) for j in ("lease", "cut", "lift", "answer", "decision")},
        "cutAuthorities": [{"id": "owner", "key": pub("owner"), "by": "owner"}],
        "root": None, "restoreNeedsOwner": False, "physical": False, "class": "KS-0", "maxLeaseSec": 300,
        "warden": None}
facts = hs.facts_from_config({"system": SYSTEM, "owner": "acme-water", "uses": ["explain"]})
state = hs.new_state()
serial = [0]


def uid():
    serial[0] += 1
    return "00000000-0000-4000-8000-%012d" % serial[0]


def cut(signer):
    """A brain-off for this pump, signed by the owner's key or by the Command Center's cut key."""
    by = "owner" if signer == "owner" else "command-center"
    s = {"type": "cut", "id": uid(), "kind": "brain-off", "scope": SCOPE, "at": AT, "system": SYSTEM, "by": by,
         "key": pub("owner" if signer == "owner" else "cc-cut")}
    w = {"signal": s, "signature": sign("owner" if signer == "owner" else "cc-cut", "cut", s)}
    r = hs.apply_cut(pins, facts, state, w, NO_CLOCK)
    print(f"  {signer + ' cuts':<16} -> {r['outcome']}, cut epoch {r['cutEpoch']}")
    return s["id"]


def lift(cut_id, by, signer, owner_part=False):
    """A Lift naming the cut's ID, scope and veto epoch. owner_part adds the owner's signature over the same Lift."""
    L = {"type": "lift", "id": uid(), "cut": cut_id, "scope": SCOPE, "epoch": 0, "by": by, "at": AT, "system": SYSTEM}
    w = {"lift": L, "signature": sign(signer, "lift", L)}
    if owner_part:
        w["ownerSignature"] = sign("owner", "lift", L)
    return w


def send(label, w):
    """Hand one Lift to the judge and print its answer."""
    try:
        r = hs.check_lift(pins, facts, state, {"wrapper": w}, NO_CLOCK)
        if r.get("_status") == 202:
            out = f"202 held: coolingSec {r['coolingSec']}"
        else:
            out = f"lifted, {r['cuts']} cut(s) stand"
    except hs.Refuse as e:
        out = f"{e.status} {e.why}"
    print(f"  {label:<16} -> {out}")


def wait(minutes):
    hs.tick(state, minutes * MIN)      # time passes on the device's saved monotonic clock
    print(f"-- {minutes} minutes later: {len(state['cuts'])} cut(s) stand, {len(state['held'])} Lift(s) held")


print("1. THE OWNER'S OWN CUT: a one-step lift")
c = cut("owner")
send("owner lifts", lift(c, "owner", "owner"))

print("2. THE COMMAND CENTER'S CUT: more parties, and an hour")
c = cut("CC")
send("CC key alone", lift(c, "command-center", "cc-lift"))
complete = lift(c, "command-center", "cc-lift", owner_part=True)
send("CC key + owner", complete)
send("same Lift again", complete)
wait(20)

print("3. A RESTART: the saved state is written out and read back")
state = hs.load_state(json.loads(json.dumps(state)))
send("same Lift again", complete)

print("4. IN THE HOUR, THE OWNER CUTS AGAIN")
cut("owner")
wait(40)
print("5. THE HOUR IS OVER: the held Lift acted on its own cut only")
for c in state["cuts"]:
    print(f"  still standing: the {c['role']}'s cut")
