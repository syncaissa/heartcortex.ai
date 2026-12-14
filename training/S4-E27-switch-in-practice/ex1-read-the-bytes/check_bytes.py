#!/usr/bin/env python3
"""Sign the standard's example lease, then see what its signature covers, byte by byte.

Takes the lease in specification_heartcortex/Version1/examples/brain-lease.json, signs it the way a
Command Center does, and checks the signature with the repository's standard-library Ed25519 code
(tools/killswitch/heart_switch.py). The signatures inside examples/ are placeholders, so this script
signs with its own demo key, made from a fixed seed: the output is the same every run. Never use this key
for anything real. Standard library only.   Usage:  python3 check_bytes.py
"""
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

SEED = hashlib.sha256(b"HEART-CORTEX training demo key: never use").digest()   # a demo key, not a secret
KEY = hs.b64u_encode(hs.ed25519_public(SEED))                                    # its public half, as pinned


def tagged(tag, obj):
    """What is signed: "HEART-v1/<tag>", a zero byte, then the canonical JSON (RFC 8785) of the object."""
    return b"HEART-v1/" + tag.encode() + b"\x00" + hs.jcs(obj)


def verifies(msg, sig):
    """Ed25519 (RFC 8032, strict) under the demo key's public half."""
    return hs.ed25519_verify(hs.b64u_decode(KEY), msg, hs.b64u_decode(sig))


with open(os.path.join(SPEC, "examples", "brain-lease.json")) as f:
    lease = json.load(f)["lease"]       # the lease object only; its certificate is left out

msg = tagged("lease", lease)
sig = hs.b64u_encode(hs.ed25519_sign(SEED, msg))
print("1. The lease: %d bytes are signed. They begin:" % len(msg))
print("   " + repr(msg[:42])[2:-1] + "…")
print("   Signed with the lease key %s…" % KEY[:6])
print("2. It verifies:                         %s" % verifies(msg, sig))

# The same key and the same content, but tagged as a cut: other bytes, so the same signature fails.
print("3. The same lease, tagged as a cut:     %s" % verifies(tagged("cut", lease), sig))

# Change one letter of the nonce, as a lease moved to another renewal would need.
moved = json.loads(json.dumps(lease))
moved["nonce"] = ("E" if moved["nonce"][0] != "E" else "F") + moved["nonce"][1:]
print("4. One nonce letter changed (%s…):  %s" % (moved["nonce"][:6], verifies(tagged("lease", moved), sig)))

# Key order and spaces do not matter: canonical JSON sorts keys and drops spaces before signing.
shuffled = json.loads(json.dumps(dict(reversed(list(lease.items())))))
print("5. The same lease, keys in reverse:     %s" % verifies(tagged("lease", shuffled), sig))
