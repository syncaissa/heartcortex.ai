#!/usr/bin/env python3
"""Hand leases to a device and watch its checks, using the repository's second implementation of the switch.

The device is the greenhouse of the standard's examples. Its cut epoch is 2, it sent one renewal with a fresh
nonce, and its lease ceiling (card.brain.maxLeaseSec) is 60 s, the warehouse robot's. Each lease below is built
from specification_heartcortex/Version1/examples/brain-lease.json and signed with a demo key (fixed seed; never
use it). accept_lease() and consult() come from tools/killswitch/heart_switch.py. Standard library only.
Usage:  python3 judge_lease.py
"""
import copy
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
    import heart_switch as hs
except ImportError:
    sys.exit("heart_switch.py not found: set REPO to the repository root")

CC = hashlib.sha256(b"HEART-CORTEX training demo key: never use").digest()       # the Command Center's lease key
OTHER = hashlib.sha256(b"HEART-CORTEX training: someone else's key").digest()   # a key the device never pinned

with open(os.path.join(SPEC, "examples", "brain-lease.json")) as f:
    EXAMPLE = json.load(f)["lease"]
EXAMPLE.pop("warden")                   # this greenhouse is KS-0: it has no Warden

# What the device pinned, and its own configuration (its facts come from here, never from a message).
PINS = {"commandCenter": {"lease": hs.b64u_encode(hs.ed25519_public(CC))}, "class": "KS-0", "maxLeaseSec": 60}
FACTS = hs.facts_from_config({"system": "com.acme.greenhouse", "owner": "acme-farms",
                              "models": [{"id": "example/model-large"}, {"id": "example/robot-small"}],
                              "uses": ["explain", "propose", "plan"]})
NOW = hs.parse_time_ns("2026-11-12T20:00:00Z") // hs.NS_PER_MS    # the device's synchronised clock, in ms

state = hs.new_state()
state["cutEpoch"] = 2                                   # it has recorded two cuts
state["nonces"] = [{"nonce": EXAMPLE["nonce"], "ageMs": 0}]   # the nonce of the renewal it just sent


def lease(seed=CC, **change):
    """The example lease with some members changed, signed as "HEART-v1/lease"."""
    L = dict(EXAMPLE, **change)
    return {"lease": L, "signature": hs.b64u_encode(hs.ed25519_sign(seed, hs.signed_bytes("lease", L)))}


def offer(label, w):
    global state
    before = copy.deepcopy(state)
    try:
        r = hs.accept_lease(PINS, FACTS, state, w, NOW)
        print("%-23s ACCEPTED, counted for %d s" % (label, r["durationMs"] // 1000))
    except hs.Refuse as e:
        same = "same state" if state == before else "STATE CHANGED"    # did the refusal change anything?
        print("%-23s refused, %s: %s%s" % (label, same, e.why, " (forgery)" if e.forgery else ""))
        state = before


print("Device: cut epoch %d, nonce %s… sent, ceiling %d s" % (state["cutEpoch"], EXAMPLE["nonce"][:6], PINS["maxLeaseSec"]))
offer("1. another signer", lease(OTHER))
offer("2. another system", lease(system="com.acme.pump-station"))
offer("3. an old cut epoch", lease(cutEpoch=1))
offer("4. dated an hour ahead", lease(issuedAt="2026-11-12T21:00:00Z", expiresAt="2026-11-12T21:05:00Z"))
offer("5. a use not configured", lease(uses=["explain", "chat"]))
offer("6. honest, 300 s", lease())
offer("7. the same one again", lease())

# The lease is counted on the device's monotonic clock: 60 s, not the 300 s it states.
for t in (59, 61):
    st = copy.deepcopy(state)
    hs.tick(st, t * 1000)
    try:
        hs.consult(st, {"model": {"id": "example/model-large", "version": "2026-10-01"}, "use": "plan"})
        print("At %d s, may it plan?  yes" % t)
    except hs.Refuse as e:
        print("At %d s, may it plan?  no: %s" % (t, e.why))
