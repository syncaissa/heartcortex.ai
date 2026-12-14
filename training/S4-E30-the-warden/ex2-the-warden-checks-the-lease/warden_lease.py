#!/usr/bin/env python3
"""warden_lease.py: a lease as the Warden checks it. Standard library only.

It plays one KS-2 machine (a farm robot with its model on board, so it has a Warden) and its Command
Center, and hands every lease to the repository's own device-side judge, the second implementation of
the kill switch checks, set up with a Warden's pins (class KS-2 and the Warden's own key):
  specification_heartcortex/Version1/tools/killswitch/heart_switch.py   (accept_lease, consult, tick)
Nothing here decides whether a lease is good: the judge does, by HEART Warden 1.0, Section 5.

What it shows (HEART-CORTEX S4-E30, "The HEART Warden"):
  1. the lease must name THIS Warden, and repeat a nonce the Warden itself put in its signed status
     at most 600 s before, used once (Section 5 rules 2 and 3)
  2. it is counted for at most 300 s on KS-2, whatever the Command Center asks (rule 5)
  3. it is counted on the Warden's own monotonic counter: the host's clock is never asked (rule 6)
  4. a forged lease is refused and counted, and that is all: remote input never tampers (Section 10)

The judge is the standard's executable check of these rules, not Warden firmware: the hardware Warden is
specified, not built. The keys and nonces come from fixed seeds, so your output matches the README.

Run:  python3 warden_lease.py
"""
import hashlib, json, os, sys, time

# Find the repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.dont_write_bytecode = True   # leave no __pycache__ in the repository
KILLSWITCH = os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch")
if not os.path.exists(os.path.join(KILLSWITCH, "heart_switch.py")):
    sys.exit(f"heart_switch.py not found under {REPO}: set REPO to the repository's top folder")
sys.path.insert(0, KILLSWITCH)
import heart_switch as hs  # noqa: E402

SEC = 1000                            # the judge counts in milliseconds


def seed(label):
    """A fixed 32-byte Ed25519 seed per key, so every run prints the same."""
    return hashlib.sha256(b"S4-E30 " + label.encode()).digest()


def pub(label):
    return hs.b64u_encode(hs.ed25519_public(seed(label)))


# What this Warden pinned when it was provisioned, with the owner present: the Command Center's five keys
# (one per job), the owner's cut key, its class, and its own key. The product profile allows an hour
# (maxLeaseSec 3600), and the robot is marked not physical here, so only the class can bring the cap down.
PINS = {"commandCenter": {job: pub("cc-" + job) for job in ("lease", "cut", "lift", "answer", "decision")},
        "cutAuthorities": [{"id": "owner", "key": pub("owner"), "by": "owner"}],
        "root": None, "restoreNeedsOwner": True, "physical": False,
        "class": "KS-2", "maxLeaseSec": 3600, "warden": pub("warden-robot-1")}
MODEL = {"id": "example/field-vision", "version": "1"}
SYSTEM = "org.example.farm-robot"
FACTS = hs.facts_from_config({"system": SYSTEM, "models": [MODEL], "uses": ["explain", "propose"]})
ISSUED = 1797242400                   # 2026-12-14T10:00:00Z: when the Command Center signs
COL = 18                              # the verdicts line up after this many characters
forged = {"lease": 0}                 # the forgery count a Warden's signed status reports (forged.lease)


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def status_nonce(state, label):
    """The Warden puts a new nonce in every status it signs, and remembers it (at most 600 s, used once)."""
    n = hs.b64u_encode(hashlib.sha256(b"status " + label.encode()).digest()[:16])
    state["nonces"].append({"nonce": n, "ageMs": 0})
    return n


def lease(n, seconds, lease_no, warden="warden-robot-1", signer="cc-lease"):
    """What the Command Center signs: it echoes the Warden's nonce and cut epoch, and names the Warden."""
    L = {"type": "lease", "system": SYSTEM, "lease": "00000000-0000-4000-8000-%012d" % lease_no,
         "nonce": n, "cutEpoch": 0, "models": [MODEL], "uses": ["explain", "propose"],
         "issuedAt": iso(ISSUED), "expiresAt": iso(ISSUED + seconds)}
    if warden:
        L["warden"] = pub(warden)
    return {"lease": L, "signature": hs.b64u_encode(hs.ed25519_sign(seed(signer), hs.signed_bytes("lease", L)))}


def offer(what, state, wrapper):
    """The host relays the lease unchanged; the Warden's judge decides. The host supplies no time: now = 0."""
    try:
        r = hs.accept_lease(PINS, FACTS, state, wrapper, 0)
        print(f"{what:<{COL}}ACCEPTED, counted {r['durationMs'] // SEC} s")
    except hs.Refuse as e:
        if e.forgery:
            forged["lease"] += 1
        print(f"{what:<{COL}}REFUSED: {e.why}" + (" (forgery)" if e.forgery else ""))


def may_run(label, state):
    """Would the Warden keep beating (AI power on or off)? A valid lease on its own counter, and no cut covering it."""
    try:
        left = hs.consult(state, {"model": MODEL, "use": "explain"})["leftMs"] // SEC
        print(f"{label:<{COL}}on, {left} s left")
    except hs.Refuse as e:
        print(f"{label:<{COL}}off: {e.why}")


state = hs.new_state()        # a freshly provisioned Warden: cut epoch 0, no lease, no cuts

# 1. The lease must name this Warden, and answer the nonce in its own signed status.
n1 = status_nonce(state, "1")
print(f"Warden status: nonce {n1[:6]}…, class {PINS['class']}")
offer("names no Warden", state, lease(n1, 3600, 1, warden=None))
offer("names robot 2's", state, lease(n1, 3600, 2, warden="warden-robot-2"))
before = json.dumps(state, sort_keys=True)          # the Warden's whole memory, to compare after the forgery
offer("forged signature", state, lease(n1, 3600, 3, signer="attacker"))
changed = json.dumps(state, sort_keys=True) != before
offer("asks 3600 s", state, lease(n1, 3600, 4))      # the good one: this Warden, this nonce
offer("same lease again", state, lease(n1, 3600, 4))

# 2. Signed in advance: a nonce from a status the Warden signed 601 s ago.
other = hs.new_state()
n_old = status_nonce(other, "old")
hs.tick(other, 601 * SEC)                            # the Warden's own counter moves on
offer("nonce 601 s old", other, lease(n_old, 300, 5))

# 3. The host freezes its clock. The Warden never asks it: it counts on its own crystal and counter.
print("host clock frozen at 10:00:00; the Warden's counter runs:")
for step, label in ((200, "after 200 s"), (100, "after 300 s")):
    hs.tick(state, step * SEC)
    may_run(label, state)

# 4. The forgery changed nothing but a count: no tamper, no cut, and the next honest lease still works.
print(f"Warden status: forged.lease = {forged['lease']}; "
      + ("SOMETHING ELSE CHANGED" if changed else "nothing else changed"))
offer("next honest lease", state, lease(status_nonce(state, "2"), 300, 6))
