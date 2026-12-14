#!/usr/bin/env python3
"""proof.py: Shield 2, the device enforces the public log. Standard library only.

On a device that trusts a root, a wide cut LASTS only with a proof that it is in the witnessed public log, under a
head at most one hour old by the device's own trusted time (API Standard 7.4 rule 10.6). Without such a proof the
cut still acts at once, but only PROVISIONALLY: it lapses 24 hours after the device heard it, on its own monotonic
clock (rules 10 and 10.3). A Lift beyond the owner's own acts needs a fresh proof too; without one, it waits.

The signed cut, its log proof (a Merkle inclusion under a head that witnesses countersigned) and the device's pins
come from one of the repository's test vectors. Only the device's clock changes between runs, and the signatures
stay valid. Every verdict comes from the repository's device-side judge:
  specification_heartcortex/Version1/tools/killswitch/heart_switch.py   (run, tick)

Run:  python3 proof.py
"""
import json, os, sys

# Find the repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
KS = os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch")
sys.dont_write_bytecode = True   # leave no __pycache__ in the repository
sys.path.insert(0, KS)
import heart_switch as hs  # noqa: E402

VECTORS = {v["name"]: v for v in json.load(open(os.path.join(KS, "vectors.json")))["vectors"]}
CUT = VECTORS["fresh proof: a wide cut whose head is 59:59 old is lasting"]
HEAD_AT = "2026-11-19T10:00:00Z"                       # when the witnesses signed the head that holds the cut
HEAD_MS = hs.parse_time_ns(HEAD_AT) // hs.NS_PER_MS
MIN = 60 * hs.SEC


def deliver(minutes_after_head, with_proof=True):
    """Hand the authority's signed wide cut to a fresh device whose trusted clock reads HEAD_AT + minutes."""
    v = json.loads(json.dumps(CUT))                    # a deep copy: each run starts from the vector as written
    v["now"] = HEAD_MS + int(minutes_after_head * MIN)
    if not with_proof:
        del v["input"]["log"]                          # the same signed cut, sent without its log proof
    out = hs.run(v)
    return out, out["result"]["cut"]


def lasting(cut):
    return "provisional, lapses in 24 h" if cut["provisional"] else "lasting"


print("A wide cut %s... by a cut authority, logged under a head signed %s." % (CUT["input"]["signal"]["id"][:8], HEAD_AT))
print("The device checks the proof itself (its Warden, on a real machine):")
for label, mins, proof in (("head 30 min old", 30, True),
                           ("head 61 min old", 61, True),
                           ("no proof at all", 30, False)):
    out, cut = deliver(mins, proof)
    print("   %s -> %d %s, %s" % (label, out["status"], out["result"]["outcome"], lasting(cut)))

print("\nThe provisional cut on the device's own monotonic clock:")
out, cut = deliver(61)
state = out["_state"]
hs.tick(state, hs.DAY - 1)
print("   24 h - 1 ms later: cuts in force %d" % len(state["cuts"]))
hs.tick(state, 1)
print("   24 h later:        cuts in force %d, lapsed %s..." % (len(state["cuts"]), state["lapsed"][0][:8]))

print("\nA Lift needs a fresh proof too (the same rule, for a Lift beyond the owner's own acts):")
for label, name in (("proof, head fresh", "lift log: a Command Center cut, its lift key and the owner, with liftLog: held 1 hour"),
                    ("no proof", "lift log: the same Lift without liftLog waits (202, proof stale); the cut stays"),
                    ("head 60:01 old", "lift log: liftLog under a head 60:01 old waits (202, proof stale)")):
    out = hs.run(json.loads(json.dumps(VECTORS[name])))
    res = out.get("result") or {}
    what = "held %d s (cooling-off)" % res["coolingSec"] if "coolingSec" in res else "waits: " + out.get("why", "")
    print("   %-17s -> %d %s" % (label, out["status"], what))
