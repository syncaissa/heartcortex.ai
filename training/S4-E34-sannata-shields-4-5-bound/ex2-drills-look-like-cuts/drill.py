#!/usr/bin/env python3
"""drill.py: Shield 5, a fire drill looks exactly like a real cut, judged by the repository's own code. Standard library only.

Two pump stations, A and B, have each pinned the same Command Center and their owner. The Command Center cuts both.
For A the cut is a DRILL: its 32-byte mark is SHA-256("HEART-v1/drill", a zero byte, a secret 32-byte salt). For B
the cut is REAL: its mark is 32 random bytes. (API Standard 7.4 rule 9.7, HC 14.7.4(32).)
  1. Both cuts are judged the same, and what each device keeps of them has the same fields; the mark is the only
     difference, and without the salt nobody can tell which mark is a hash.
  2. Hours later the Command Center ends the drill with a Lift showing the salt. It needs no owner, but it is HELD for
     the same hour as every other Lift, so the time without a brain doesn't give the drill away. The same salt
     sent to B is refused: it does not hash to B's mark. B's real cut is lifted the usual way, and held the same hour.
  3. A drill ended by its salt is refunded: it leaves the device's count of cuts from others. But no 30 days may
     hold more than 2 drills taken off that count, so a third drill in the month stays counted.

Every message goes to the repository's device-side judge, the second implementation of the kill switch checks:
  specification_heartcortex/Version1/tools/killswitch/heart_switch.py   (apply_cut, check_lift, tick)
Nothing in this script decides; it only signs, hands messages over, moves the clock and prints the verdicts.

Run:  python3 drill.py
The keys, salts and random marks come from fixed seeds here, so your output matches the README. (A real Command
Center draws them from a secure random source, and keeps each salt secret until the drill's Lift.)
"""
import hashlib, os, sys

# Find the repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.dont_write_bytecode = True   # leave no __pycache__ in the repository
sys.path.insert(0, os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch"))
import heart_switch as hs  # noqa: E402

AT = "2026-12-14T10:00:00Z"      # the date on each message
NO_CLOCK = 0                     # the judge's "now": 0 means a clock that was never set (nothing here needs one)
HOUR = hs.HOUR


def seed(label):
    """Fixed 32 bytes per label, so every run prints the same."""
    return hashlib.sha256(b"S4-E34 " + label.encode()).digest()


def pub(label):
    return hs.b64u_encode(hs.ed25519_public(seed(label)))


def sign(label, typ, obj):
    """Ed25519 over "HEART-v1/<type>", a zero byte, and the object's RFC 8785 canonical JSON."""
    return hs.b64u_encode(hs.ed25519_sign(seed(label), hs.signed_bytes(typ, obj)))


def drill_mark(salt):
    """The mark of a drill: SHA-256 of "HEART-v1/drill", a zero byte and the salt (HC 14.7.4(32)(a))."""
    return hashlib.sha256(b"HEART-v1/drill\x00" + salt).digest()


class Pump:
    """One pump station: what it pinned, its facts, and its saved state."""

    def __init__(self, name):
        self.name, self.system = name, "org.example.pump-" + name.lower()
        self.pins = {"commandCenter": {j: pub("cc-" + j) for j in ("lease", "cut", "lift", "answer", "decision")},
                     "cutAuthorities": [{"id": "owner", "key": pub("owner"), "by": "owner"}],
                     "root": None, "restoreNeedsOwner": False, "physical": False, "class": "KS-0",
                     "maxLeaseSec": 300, "warden": None}
        self.facts = hs.facts_from_config({"system": self.system, "owner": "acme-water", "uses": ["explain"]})
        self.state = hs.new_state()
        self.n = 0

    def uid(self):
        self.n += 1
        return "00000000-0000-4000-%04d-%012d" % (ord(self.name), self.n)

    def cut(self, mark):
        """A brain-off for this pump from the Command Center's cut key, carrying a 32-byte mark."""
        s = {"type": "cut", "id": self.uid(), "kind": "brain-off", "scope": "device:" + self.system, "at": AT,
             "system": self.system, "by": "command-center", "key": pub("cc-cut"), "mark": hs.b64u_encode(mark)}
        r = hs.apply_cut(self.pins, self.facts, self.state, {"signal": s, "signature": sign("cc-cut", "cut", s)}, NO_CLOCK)
        return s["id"], r

    def lift(self, cut_id, salt=None, owner_part=False):
        """The Command Center's Lift: with the drill's salt, or with the owner's part."""
        L = {"type": "lift", "id": self.uid(), "cut": cut_id, "scope": "device:" + self.system, "epoch": 0,
             "by": "command-center", "at": AT, "system": self.system}
        if salt:
            L["drill"] = hs.b64u_encode(salt)
        w = {"lift": L, "signature": sign("cc-lift", "lift", L)}
        if owner_part:
            w["ownerSignature"] = sign("owner", "lift", L)
        try:
            r = hs.check_lift(self.pins, self.facts, self.state, {"wrapper": w}, NO_CLOCK)
            return f"202 held: coolingSec {r['coolingSec']}" if r.get("_status") == 202 else "lifted"
        except hs.Refuse as e:
            return f"{e.status} {e.why}"

    def wait(self, ms):
        hs.tick(self.state, ms)    # time passes on this pump's saved monotonic clock

    def counted(self):
        """Cuts from others this pump counts in the last 30 days (its device cap), and drills ended by salt."""
        return sum(r["ageMs"] < 30 * hs.DAY for r in self.state["capRing"]), len(self.state["drills"])


a, b = Pump("A"), Pump("B")
salt = seed("drill-salt-1")                      # kept secret by the Command Center
print("1. THE COMMAND CENTER CUTS PUMP A (a drill) AND PUMP B (a real cut)")
ca, ra = a.cut(drill_mark(salt))
cb, rb = b.cut(seed("random-mark-1"))            # 32 random bytes
for p, r in ((a, ra), (b, rb)):
    c = r["cut"]                                 # what the judge reports it applied (its ID left out here)
    mark = p.state["cuts"][0]["mark"]
    print(f"  pump {p.name}: {r['outcome']}, cut epoch {r['cutEpoch']}: {c['role']}, {c['kind']}, {c['category']},"
          f" provisional {c['provisional']}")
    print(f"          mark {mark[:16]}… ({len(hs.b64u_decode(mark))} bytes)")

print("2. 2 HOURS LATER (a random delay of 1 to 4 hours), THE LIFTS")
a.wait(2 * HOUR); b.wait(2 * HOUR)
print(f"  A, the salt        -> {a.lift(ca, salt=salt)}")
print("     (the Command Center writes the salt to its public log only now, as it sends this Lift)")
print(f"  B, the same salt   -> {b.lift(cb, salt=salt)}")
print(f"  B, CC key + owner  -> {b.lift(cb, owner_part=True)}")
a.wait(HOUR); b.wait(HOUR)
print(f"-- 1 hour later: pump A has {len(a.state['cuts'])} cut(s), pump B has {len(b.state['cuts'])}")

print("3. THREE DRILLS ON PUMP A IN ONE MONTH: refunded, but at most 2 off the cap")
print(f"  drill 1, day 1: ended by its salt; cuts from others counted {a.counted()[0]}, drills {a.counted()[1]}")
for k, day in ((2, 6), (3, 11)):
    a.wait(5 * hs.DAY)
    s = seed("drill-salt-%d" % k)
    c, r = a.cut(drill_mark(s))                  # the same cut key again: its earlier drills were refunded
    a.wait(2 * HOUR)
    a.lift(c, salt=s)
    a.wait(HOUR)
    print(f"  drill {k}, day {day}: {r['outcome']}, ended by its salt; cuts from others counted {a.counted()[0]},"
          f" drills {a.counted()[1]}")
