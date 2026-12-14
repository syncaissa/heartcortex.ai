#!/usr/bin/env python3
"""gentle.py: every broad or wide cut is gentle, judged by the repository's own code. Standard library only.

The first of the episode's three rules (API Standard 7.4 rule 11; HEART Kill Switch 1.0, KSR-39). Every broad cut
(any scope wider than one device or one owner), every broadcast and every cut by a cut authority, the owner's own
fleet cuts included, is only brain-off, revoke-model or revoke-use, carried out `soft` or `controlled`:
  * a `hard` cut (power off at once) from one of them is carried out as `controlled`, so the machine first
    reaches its minimal risk condition;
  * `autonomy-stop` (stop all autonomy, not just the AI) is accepted only from the device's own Command Center
    and its owner, and only for this one device.

A pump station in fleet row-2 has pinned its owner's cut key and one cut authority, a regulator, with scope `all`.
Each cut below asks for something; the device-side judge, the second implementation of the kill switch checks,
  specification_heartcortex/Version1/tools/killswitch/heart_switch.py   (apply_cut)
decides what it is carried out as. Nothing in this script decides. Each cut goes to a fresh copy of the pump, so
no cut changes the verdict on the next. One more rule shows up: a broad cut from anyone but the owner reaches
devices in steps (rule 9.8), by a bucket from 0 to 9,999 each device computes; with no public log (no root here)
only step 1 exists, the buckets below 100, about 1 %. This pump is not in it for the regulator's fleet cut.

Run:  python3 gentle.py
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


def seed(label):
    """A fixed 32-byte Ed25519 seed per key, so every run prints the same."""
    return hashlib.sha256(b"S4-E32 " + label.encode()).digest()


def pub(label):
    return hs.b64u_encode(hs.ed25519_public(seed(label)))


pins = {"commandCenter": {j: pub("cc-" + j) for j in ("lease", "cut", "lift", "answer", "decision")},
        "cutAuthorities": [{"id": "owner", "key": pub("owner"), "by": "owner"},
                           {"id": "regulator", "key": pub("regulator"), "by": "cut-authority", "scopes": ["all"]}],
        "root": None, "restoreNeedsOwner": False, "physical": False, "class": "KS-0", "maxLeaseSec": 300,
        "warden": None}
facts = hs.facts_from_config({"system": SYSTEM, "owner": "acme-water", "fleets": ["row-2"], "uses": ["explain"]})
serial = [0]


def send(signer, kind, scope, category=None):
    """Sign one cut as `signer`, hand it to the judge on a fresh device, and print what it was carried out as."""
    serial[0] += 1
    s = {"type": "cut", "id": "00000000-0000-4000-8000-%012d" % serial[0], "kind": kind, "scope": scope,
         "at": "2026-12-14T10:00:00Z", "system": SYSTEM,
         "by": "owner" if signer == "owner" else "cut-authority", "key": pub(signer)}
    if category:
        s["cut"] = category                      # what the signer asks for: soft, controlled or hard
    w = {"signal": s, "signature": hs.b64u_encode(hs.ed25519_sign(seed(signer), hs.signed_bytes("cut", s)))}
    try:
        r = hs.apply_cut(pins, facts, hs.new_state(), w, NO_CLOCK)
        if "cut" in r:
            out = f"{r['outcome']} as {r['cut']['category']}"
        elif r["outcome"] == "staged":           # a broad cut from anyone but the owner arrives in steps (rule 9.8)
            b = hs.bucket(hs.key_bytes(s["key"]), s["id"], SYSTEM)
            out = f"staged: bucket {b}, not in step 1"
        else:
            out = f"accepted (outcome {r['outcome']})"
    except hs.Refuse as e:
        out = f"REFUSED {e.status}: {e.why}"
    print(f"{signer:<10}{scope.replace(SYSTEM, 'pump-7'):<15}{out}")


print("A brain-off that asks for a HARD cut (power off at once)")
send("owner", "brain-off", "device:" + SYSTEM, "hard")
send("owner", "brain-off", "fleet:row-2", "hard")
send("regulator", "brain-off", "device:" + SYSTEM, "hard")
send("regulator", "brain-off", "fleet:row-2", "hard")
print("An autonomy-stop (all autonomy, not just the AI)")
send("owner", "autonomy-stop", "device:" + SYSTEM)
send("owner", "autonomy-stop", "fleet:row-2")
send("regulator", "autonomy-stop", "device:" + SYSTEM)
