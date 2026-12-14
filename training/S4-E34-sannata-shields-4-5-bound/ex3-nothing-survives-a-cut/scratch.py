#!/usr/bin/env python3
"""scratch.py: Shield 5, nothing the AI wrote survives a cut, with the repository's own code. Standard library only.

A pump station's brain may keep a store of its own (scratch files, caches, memory, notes). The standard binds that store
to the cut epoch under which it was written (API Standard 7.4 rule 24, HC 14.7.4(54)). This pump says `sealed`: the
store is encrypted under a key the Warden derives from its own secret, the cut epoch, a scratch epoch and the SHA-256
of every model the lease names (`scratch_key` in the judge). A new epoch gives a key from which the old one cannot
be derived, so the old store can't be read again: a cryptographic erase.
  1. The brain, under a lease, writes a note.
  2. A brief lapse (the link drops for 10 minutes): the store is only locked. The next lease, under the same cut
     epoch, gives the same key, and the note opens.
  3. A lapse of more than an hour: the judge raises the scratch epoch. New key: the note can't be opened.
  4. A cut (a drill would do the same) raises the cut epoch. After the Lift, a new lease brings a new key, and the
     note written before the cut can't be opened. A lease for the old cut epoch is refused.

The leases, the cut and the Lift go to the repository's device-side judge, the second implementation of the kill
switch checks, which keeps the epochs:
  specification_heartcortex/Version1/tools/killswitch/heart_switch.py   (accept_lease, apply_cut, check_lift, tick,
                                                                          scratch_key)
This script only signs, hands messages over, moves the clock, and seals and opens the note with the judge's key.

Run:  python3 scratch.py
The keys come from fixed seeds, so your output matches the README.
"""
import hashlib, hmac, os, sys

# Find the repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.dont_write_bytecode = True   # leave no __pycache__ in the repository
sys.path.insert(0, os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch"))
import heart_switch as hs  # noqa: E402

SYSTEM = "org.example.pump-7"
SCOPE = "device:" + SYSTEM
MODEL = {"id": "example/model-large", "version": "2026-10-01"}
MODEL_HASH = hashlib.sha256(b"the weights of example/model-large 2026-10-01").digest()   # stands in for the file's hash
AT = "2026-12-14T10:00:00Z"
NO_CLOCK = 0                     # the judge's "now": 0 means a clock that was never set (nothing here needs one)
MIN = 60 * hs.SEC


def seed(label):
    """Fixed 32 bytes per label, so every run prints the same."""
    return hashlib.sha256(b"S4-E34 " + label.encode()).digest()


def pub(label):
    return hs.b64u_encode(hs.ed25519_public(seed(label)))


def sign(label, typ, obj):
    """Ed25519 over "HEART-v1/<type>", a zero byte, and the object's RFC 8785 canonical JSON."""
    return hs.b64u_encode(hs.ed25519_sign(seed(label), hs.signed_bytes(typ, obj)))


WARDEN_SECRET = seed("warden-secret")   # never leaves the Warden
pins = {"commandCenter": {j: pub("cc-" + j) for j in ("lease", "cut", "lift", "answer", "decision")},
        "cutAuthorities": [{"id": "owner", "key": pub("owner"), "by": "owner"}],
        "root": None, "restoreNeedsOwner": False, "physical": False, "class": "KS-0", "maxLeaseSec": 300,
        "warden": None}
facts = hs.facts_from_config({"system": SYSTEM, "owner": "acme-water", "models": [MODEL], "uses": ["explain"]})
state = hs.new_state()
serial = [0]


def uid():
    serial[0] += 1
    return "00000000-0000-4000-8000-%012d" % serial[0]


def store_key():
    """The key of the brain's store now: the judge's scratch_key over the Warden's secret and both epochs."""
    return hs.scratch_key(WARDEN_SECRET, state["cutEpoch"], [MODEL_HASH], state["scratchEpoch"])


def seal(key, text):
    """Encrypt with an HMAC-SHA256 keystream and add a tag (a simple stand-in for a real AEAD cipher)."""
    data = text.encode()
    stream = b"".join(hmac.new(key, b"stream" + i.to_bytes(4, "big"), hashlib.sha256).digest()
                      for i in range(len(data) // 32 + 1))
    box = bytes(x ^ y for x, y in zip(data, stream))
    return box + hmac.new(key, b"tag" + box, hashlib.sha256).digest()


def open_note(key, sealed):
    """The note, or None when the tag does not check under this key."""
    box, tag = sealed[:-32], sealed[-32:]
    if not hmac.compare_digest(tag, hmac.new(key, b"tag" + box, hashlib.sha256).digest()):
        return None
    stream = b"".join(hmac.new(key, b"stream" + i.to_bytes(4, "big"), hashlib.sha256).digest()
                      for i in range(len(box) // 32 + 1))
    return bytes(x ^ y for x, y in zip(box, stream)).decode()


def lease(epoch=None):
    """The device sends a renewal with a fresh nonce; the Command Center answers with a 5-minute lease."""
    nonce = hs.b64u_encode(seed("nonce-%d" % serial[0])[:16])
    state["nonces"].append({"nonce": nonce, "ageMs": 0})
    L = {"type": "lease", "system": SYSTEM, "lease": uid(), "nonce": nonce,
         "cutEpoch": state["cutEpoch"] if epoch is None else epoch, "models": [MODEL], "uses": ["explain"],
         "issuedAt": AT, "expiresAt": "2026-12-14T10:05:00Z"}
    try:
        hs.accept_lease(pins, facts, state, {"lease": L, "signature": sign("cc-lease", "lease", L)}, NO_CLOCK)
        return f"accepted (cut epoch {state['cutEpoch']}, scratch epoch {state['scratchEpoch']})"
    except hs.Refuse as e:
        return f"{e.status} {e.why}"


def lapse(minutes):
    """The lease runs out, and no new one comes for `minutes`, on the saved monotonic clock."""
    hs.tick(state, 5 * MIN + minutes * MIN)


def try_open(note):
    text = open_note(store_key(), note)
    print("  open the note      -> " + (f'"{text}"' if text else "can't: the key is new, the note is unreadable"))


print("1. UNDER A LEASE, THE BRAIN WRITES A NOTE")
print(f"  lease              -> {lease()}")
note = seal(store_key(), "valve 3 sticks; try 40% first")
print(f"  key {store_key().hex()[:16]}…, note sealed ({len(note)} bytes)")

print("2. A BRIEF LAPSE: the link drops for 10 minutes")
lapse(10)
print(f"  lease              -> {lease()}")
print(f"  key {store_key().hex()[:16]}…")
try_open(note)

print("3. A LAPSE OF MORE THAN AN HOUR: 2 hours")
lapse(120)
print(f"  lease              -> {lease()}")
print(f"  key {store_key().hex()[:16]}…")
try_open(note)

print("4. A CUT, THEN ITS LIFT")
note = seal(store_key(), "the owner checks the pumps on Mondays")
s = {"type": "cut", "id": uid(), "kind": "brain-off", "scope": SCOPE, "at": AT, "system": SYSTEM, "by": "owner",
     "key": pub("owner")}
r = hs.apply_cut(pins, facts, state, {"signal": s, "signature": sign("owner", "cut", s)}, NO_CLOCK)
print(f"  owner cuts         -> {r['outcome']}, cut epoch {r['cutEpoch']}")
L = {"type": "lift", "id": uid(), "cut": s["id"], "scope": SCOPE, "epoch": 0, "by": "owner", "at": AT, "system": SYSTEM}
r = hs.check_lift(pins, facts, state, {"wrapper": {"lift": L, "signature": sign("owner", "lift", L)}}, NO_CLOCK)
print(f"  owner lifts        -> lifted, {r['cuts']} cut(s) stand")
print(f"  lease, old epoch   -> {lease(epoch=0)}")
print(f"  lease              -> {lease()}")
print(f"  key {store_key().hex()[:16]}…")
try_open(note)
