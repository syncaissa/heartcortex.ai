#!/usr/bin/env python3
"""steps.py: a broad cut arrives in steps, and each device works out its own step. Standard library only.

A broad cut from anyone but the owner reaches devices in three steps: about 1 %, then about 10 %, then all
(API Standard 7.4 rule 9.8). No server picks the devices. Each device computes its own BUCKET for the cut, a number
from 0 to 9,999: the first four bytes of a SHA-256 over "HEART-v1/bucket", the signer's key, the cut's ID and the
device's own ID, modulo 10,000. It obeys step 1 if its bucket is below 100, step 2 if below 1,000, step 3 always;
a later step only with a witnessed proof that it was written 30 (step 2) or 60 (step 3) minutes after the cut.

Everything here is computed by the repository's device-side judge, the second implementation of the kill switch:
  specification_heartcortex/Version1/tools/killswitch/heart_switch.py   (bucket, apply_cut)
Nothing in this script decides; it signs cuts, asks for buckets, and prints the answers.

Run:  python3 steps.py
The keys come from fixed seeds, so your output matches the README.
"""
import hashlib, json, os, sys

# Find the repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
KS = os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch")
sys.dont_write_bytecode = True   # leave no __pycache__ in the repository
sys.path.insert(0, KS)
import heart_switch as hs  # noqa: E402

STATIONS = ["org.example.pump-%04d" % n for n in range(1, 10001)]   # a utility's 10,000 pump stations


def seed(label):
    """A fixed 32-byte Ed25519 seed per key, so every run prints the same."""
    return hashlib.sha256(b"S4-E33 " + label.encode()).digest()


def key(label):
    return hs.ed25519_public(seed(label))


def cut_id(n):
    return "00000000-0000-4000-8000-%012d" % n


def step_of(b):
    """The first step whose bucket limit is above b (rule 9.8: 100, 1,000, 10,000)."""
    return min(s for s, limit in hs.STEP_BUCKET.items() if b < limit)


# 0. The bucket function is the repository's: check it against its own test vector first.
v = next(x for x in json.load(open(os.path.join(KS, "vectors.json")))["vectors"]
         if x["name"] == "bucket: auth1, a generated ID, this system")
got = hs.bucket(hs.key_bytes(v["input"]["key"]), v["input"]["id"], v["input"]["system"])
print("0. The repository's bucket, on its own test vector: %d (expected %d)" % (got, v["expect"]["result"]))

# 1. One broadcast, signed by a regulator: every station computes its own bucket.
print("\n1. A regulator's broadcast %s..., as 10,000 stations see it:" % cut_id(1)[:8])
reg = key("regulator")
buckets = {s: hs.bucket(reg, cut_id(1), s) for s in STATIONS}
for s in STATIONS[:3]:
    print("   %s  bucket %4d  -> step %d" % (s, buckets[s], step_of(buckets[s])))
for step in (1, 2, 3):
    n = sum(1 for b in buckets.values() if step_of(b) <= step)
    print("   reached by step %d: %5d stations (%.1f %%)" % (step, n, n / 100))

# 2. Another signer's broadcast picks another slice, because the signer's key is in the hash.
other = key("fleet-authority")
first = {s for s, b in buckets.items() if b < 100}
second = {s for s in STATIONS if hs.bucket(other, cut_id(1), s) < 100}
print("\n2. Step 1 of the regulator's cut: %d stations; of a fleet authority's, same ID: %d;"
      " in both: %d" % (len(first), len(second), len(first & second)))

# 3. The device decides for itself. No root is pinned here, so no step proof exists: only step 1 is ever obeyed.
pins = {"commandCenter": {j: hs.b64u_encode(key("cc-" + j)) for j in ("lease", "cut", "lift", "answer", "decision")},
        "cutAuthorities": [{"id": "owner", "key": hs.b64u_encode(key("owner")), "by": "owner"},
                           {"id": "regulator", "key": hs.b64u_encode(reg), "by": "cut-authority", "scopes": ["all"]}],
        "root": None, "restoreNeedsOwner": False, "physical": False, "class": "KS-0", "maxLeaseSec": 300,
        "warden": None}


def send(signer, station, cid):
    """Sign a brain-off as `signer`, hand it to the judge on a fresh `station`, and return the judge's outcome.
    A cut authority sends a broadcast of scope `all` (it names no system and is offered for at most 7 days);
    the owner may not broadcast, so the owner's broad cut names all its own devices, `owner:example-water`."""
    s = {"type": "cut", "id": cid, "kind": "brain-off", "at": "2026-12-14T10:00:00Z",
         "by": "owner" if signer == "owner" else "cut-authority", "key": hs.b64u_encode(key(signer))}
    if signer == "owner":
        s.update(scope="owner:example-water", system=station)
    else:
        s.update(scope="all", broadcast={"notAfter": "2026-12-15T10:00:00Z"})
    w = {"signal": s, "signature": hs.b64u_encode(hs.ed25519_sign(seed(signer), hs.signed_bytes("cut", s)))}
    facts = hs.facts_from_config({"system": station, "owner": "example-water", "uses": ["explain"]})
    return hs.apply_cut(pins, facts, hs.new_state(), w, 0)["outcome"]


inside = next(s for s in STATIONS if buckets[s] < 100)
outside = next(s for s in STATIONS if buckets[s] >= 100)
print("\n3. The repository's judge decides on each station (no root here, so step 1 only):")
print("   %s  bucket %4d  regulator's cut -> %s" % (inside, buckets[inside], send("regulator", inside, cut_id(1))))
print("   %s  bucket %4d  regulator's cut -> %s" % (outside, buckets[outside], send("regulator", outside, cut_id(1))))
print("   %s  bucket %4d  owner's cut     -> %s  (the owner's broad cut is never staged)"
      % (outside, hs.bucket(key("owner"), cut_id(2), outside), send("owner", outside, cut_id(2))))

# 4. The honest limit: the signer chooses the cut's ID. An attacker who knows a target's ID can try IDs offline.
target = "org.example.pump-0042"
tries = next(n for n in range(1, 100000) if hs.bucket(reg, cut_id(n), target) < 100)
slice_n = sum(1 for s in STATIONS if hs.bucket(reg, cut_id(tries), s) < 100)
print("\n4. An attacker with the regulator's key wants %s in step 1." % target)
print("   It tries cut IDs offline: try %d gives bucket %d." % (tries, hs.bucket(reg, cut_id(tries), target)))
print("   That cut on %s -> %s" % (target, send("regulator", target, cut_id(tries))))
print("   But its step 1 is still about 1 %%: %d of 10,000 stations." % slice_n)
