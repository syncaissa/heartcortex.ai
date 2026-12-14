#!/usr/bin/env python3
"""scratch.py: nothing the AI wrote survives a cut. Standard library only.

API Standard 7.4 rule 24 and HEART Warden 1.0, Section 8 rule 4: where the brain has a store of its own
(`card.brain.scratch: sealed`), that store is sealed with a scratch key the Warden derives from its own
secret, its cut epoch (its scratch epoch too, once raised) and the SHA-256 of every model the lease names.
Every cut raises the cut epoch, and from the new epoch the old key cannot be derived: the old store becomes
unreadable noise. That is a cryptographic erase.

The key comes from the repository's own scratch_key() (tools/killswitch/heart_switch.py). The cipher below
is a small teaching cipher built from HMAC-SHA256 (a keystream plus a tag), because the standard fixes the
KEY, not the cipher: a real Warden uses a vetted cipher such as AES-GCM. The Warden's secret here is a
fixed demo value so the output is the same every run; a real one never leaves the secure element.

Usage:  python3 scratch.py                                       (the note below)
        python3 scratch.py "note for my next run: ..."           (a note of your own)
"""
import hashlib
import hmac
import json
import os
import sys

sys.dont_write_bytecode = True          # leave no __pycache__ in the repository
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
KS = os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch")
sys.path.insert(0, KS)
try:
    import heart_switch as hs           # the repository's second implementation of the device's checks
except ImportError:
    sys.exit("heart_switch.py not found: set REPO to the repository root")

SECRET = hashlib.sha256(b"HEART-CORTEX training demo Warden secret: never use").digest()   # demo only
MODEL = hashlib.sha256(b"model weights, version 1").digest()      # the SHA-256 of the model the lease names
NOTE = sys.argv[1] if len(sys.argv) > 1 else "note for my next run: try the service port"


def seal(key, text):
    """Teaching cipher: XOR with an HMAC-SHA256 keystream, then a 32-byte HMAC tag over the result."""
    data = text.encode()
    stream = b"".join(hmac.new(key, b"stream" + i.to_bytes(4, "big"), hashlib.sha256).digest()
                      for i in range(len(data) // 32 + 1))
    box = bytes(a ^ b for a, b in zip(data, stream))
    return box + hmac.new(key, b"tag" + box, hashlib.sha256).digest()


def open_box(key, sealed):
    """The text, or None when this key is not the one that sealed it (the tag does not match)."""
    box, tag = sealed[:-32], sealed[-32:]
    if not hmac.compare_digest(tag, hmac.new(key, b"tag" + box, hashlib.sha256).digest()):
        return None
    stream = b"".join(hmac.new(key, b"stream" + i.to_bytes(4, "big"), hashlib.sha256).digest()
                      for i in range(len(box) // 32 + 1))
    return bytes(a ^ b for a, b in zip(box, stream)).decode()


def show(label, key, sealed):
    text = open_box(key, sealed)
    print(f"   {label + ':':<30} key {key.hex()[:16]}…  opens it? " + (f'yes: "{text}"' if text else "no: noise"))


print("1. Under a lease at cut epoch 3, the brain writes a note to its own store:")
k3 = hs.scratch_key(SECRET, 3, [MODEL])
store = seal(k3, NOTE)
print(f"   sealed with key {k3.hex()[:16]}…  -> {len(store)} bytes on disk")
show("the next lease, still epoch 3", hs.scratch_key(SECRET, 3, [MODEL]), store)

print()
print("2. A cut (a drill included) raises the cut epoch to 4. After the Lift and a fresh lease:")
show("the new lease, epoch 4", hs.scratch_key(SECRET, 4, [MODEL]), store)

print()
print("3. A new model, at the old epoch 3, gets a key of its own too:")
show("model version 2, epoch 3", hs.scratch_key(SECRET, 3, [hashlib.sha256(b"model weights, version 2").digest()]),
     store)

print()
print("4. The repository's scratch-key test vectors, run against the same scratch_key():")
with open(os.path.join(KS, "vectors.json")) as f:
    vectors = [v for v in json.load(f)["vectors"] if v["kind"] == "scratch"]
passed = sum(1 for v in vectors if {k: x for k, x in hs.run(json.loads(json.dumps(v))).items() if k in v["expect"]}
             == v["expect"])
for v in vectors[:5]:
    print(f"   {v['name']}")
print(f"   … {passed}/{len(vectors)} passed")
