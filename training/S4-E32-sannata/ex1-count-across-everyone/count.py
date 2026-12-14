#!/usr/bin/env python3
"""count.py: the device cap of cuts from others, judged by the repository's own code. Standard library only.

One pump station has pinned its owner's key and twenty cut authorities (a regulator, a maker, fleet authorities...),
each allowed to cut this one device. No root is pinned, so every authority's cut is provisional: it lapses 24 hours
after the device heard it, and one key gets one such cut in 30 days (API Standard 7.4 rule 10.5).

The limit that matters here counts ACROSS EVERYONE, not per key (rule 11.1): the device obeys at most 4 cuts from
others in any 24 hours, 10 in 30 days and 40 in 365 days, however many keys sign. "Others" is every signer but the
owner, the root and the device itself. A cut past the cap is refused (409) and leaves no trace: its ID is not
recorded, so the same cut sent again once there is room is obeyed.

Every cut goes to the repository's device-side judge, the second implementation of the kill switch checks:
  specification_heartcortex/Version1/tools/killswitch/heart_switch.py   (apply_cut, tick)
Nothing in this script decides; it only signs cuts, hands them over and prints the verdicts.

Run:  python3 count.py              three days of cuts from twenty authorities
      python3 count.py --homework   the episode's homework, to check your answer (try it on paper first)
The keys come from fixed seeds, so your output matches the README.
"""
import hashlib, os, sys

# Find the repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.dont_write_bytecode = True   # leave no __pycache__ in the repository
sys.path.insert(0, os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch"))
import heart_switch as hs  # noqa: E402

SYSTEM = "org.example.pump-7"
NO_CLOCK = 0                     # the judge's "now": 0 means a clock that was never set (a cut needs none)
AUTHORITIES = ["auth-%d" % n for n in range(1, 21)]


def seed(label):
    """A fixed 32-byte Ed25519 seed per key, so every run prints the same."""
    return hashlib.sha256(b"S4-E32 " + label.encode()).digest()


def pub(label):
    return hs.b64u_encode(hs.ed25519_public(seed(label)))


# What the pump pinned: its Command Center's five keys, its owner's cut key, and the twenty authorities.
# An authority pinned with no scopes may cut this device only (device:<its ID>).
pins = {"commandCenter": {j: pub("cc-" + j) for j in ("lease", "cut", "lift", "answer", "decision")},
        "cutAuthorities": [{"id": "owner", "key": pub("owner"), "by": "owner"}] +
                          [{"id": a, "key": pub(a), "by": "cut-authority"} for a in AUTHORITIES],
        "root": None, "restoreNeedsOwner": False, "physical": False, "class": "KS-0", "maxLeaseSec": 300,
        "warden": None}
facts = hs.facts_from_config({"system": SYSTEM, "owner": "acme-water", "uses": ["explain"]})
state = hs.new_state()
serial = [0]


def cut(signer):
    """A brain-off for this pump, signed by `signer` (Ed25519 over "HEART-v1/cut", a zero byte, RFC 8785 JSON)."""
    serial[0] += 1
    s = {"type": "cut", "id": "00000000-0000-4000-8000-%012d" % serial[0], "kind": "brain-off",
         "scope": "device:" + SYSTEM, "at": "2026-12-14T10:00:00Z", "system": SYSTEM,
         "by": "owner" if signer == "owner" else "cut-authority", "key": pub(signer)}
    return {"signal": s, "signature": hs.b64u_encode(hs.ed25519_sign(seed(signer), hs.signed_bytes("cut", s)))}


def counts():
    """The device's own counts of cuts from others (its `capRing`): in the last 24 hours and the last 30 days."""
    ring = state["capRing"]
    return sum(r["ageMs"] < hs.DAY for r in ring), sum(r["ageMs"] < 30 * hs.DAY for r in ring)


def send(signer, w=None):
    """Hand one cut to the judge and print its verdict. Returns the cut, so a refused one can be sent again."""
    w = w or cut(signer)
    try:
        r = hs.apply_cut(pins, facts, state, w, NO_CLOCK)
        day, month = counts()
        out = f"{r['outcome']:<8} from others: {day} in 24 h, {month} in 30 d"
    except hs.Refuse as e:
        out = f"REFUSED {e.status}: {e.why.replace('conflict: ', '')}"
    print(f"  {signer:<7} {out}")
    return w


def next_day():
    hs.tick(state, hs.DAY)       # 24 hours pass on the device's saved monotonic clock
    print(f"-- 24 hours later: the provisional cuts lapsed, {len(state['cuts'])} cuts stand")


if "--homework" in sys.argv:
    print("HOMEWORK: three cuts from cut authorities in the last 24 hours, then the owner, a fourth and a fifth")
    for a in AUTHORITIES[:3]:
        send(a)
    send("owner")
    send(AUTHORITIES[3])
    send(AUTHORITIES[4])
    sys.exit(0)

print("DAY 1: six cut authorities each send one cut")
waiting = [send(a) for a in AUTHORITIES[:6]]
next_day()
print("DAY 2: auth-1 again; auth-5 and auth-6 resend their cuts; four more")
send("auth-1")
send("auth-5", waiting[4])
send("auth-6", waiting[5])
for a in AUTHORITIES[6:10]:
    send(a)
next_day()
print("DAY 3: six more authorities")
for a in AUTHORITIES[10:16]:
    send(a)
