#!/usr/bin/env python3
"""lease_fence.py: a Lease, the four attacks that fail against it, and its end. Standard library only.

It plays one device (a greenhouse that acts physically, kill switch class KS-0) and its Command Center, and hands
every lease to the repository's own device-side judge, the second implementation of the kill switch checks:
  specification_heartcortex/Version1/tools/killswitch/heart_switch.py   (accept_lease, apply_cut, consult, tick)
Nothing here decides whether a lease is good: the judge does, by the rules of API Standard 7.4.

What it shows (HEART-CORTEX S4-E25, "Lease, Cut and Lift"):
  1. a lease must repeat the device's fresh nonce and its cut epoch, and is counted at most to the ceiling
  2. signed in advance, replayed, moved to another machine, signed just before a cut: all refused
  3. when renewals stop, the lease runs out on the device's own monotonic clock, and the brain stops

Run:  python3 lease_fence.py          (or PHYSICAL=0 python3 lease_fence.py: a machine that only advises)
The keys and nonces come from fixed seeds, so your output matches the README. A real device draws each nonce
with secrets.token_bytes(16) and never knows the Command Center's private keys.
"""
import hashlib, os, sys, time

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
    return hashlib.sha256(b"S4-E25 " + label.encode()).digest()


def pub(label):
    return hs.b64u_encode(hs.ed25519_public(seed(label)))


def nonce(label):
    """A 16-byte nonce, as the device sends with each renewal (fixed here, random on a real device)."""
    return hs.b64u_encode(hashlib.sha256(b"nonce " + label.encode()).digest()[:16])


# The five Command Center keys the device pinned at registration: one key per job.
PINS = {"commandCenter": {job: pub("cc-" + job) for job in ("lease", "cut", "lift", "answer", "decision")},
        "cutAuthorities": [{"id": "owner", "key": pub("owner"), "by": "owner"}],
        "root": None, "restoreNeedsOwner": True,
        # It opens valves, so the ceiling built into the code is 300 s. PHYSICAL=0 makes it a machine that only
        # advises: its ceiling is then 3600 s, and the product's own maxLeaseSec may only lower it.
        "physical": os.environ.get("PHYSICAL", "1") != "0",
        "class": "KS-0", "maxLeaseSec": int(os.environ.get("MAX_LEASE_SEC", "3600")), "warden": None}
MODEL = {"id": "example/greenhouse-brain", "version": "1"}


def facts(system):
    """The device's facts come from its own configuration (its Card), never from a lease."""
    return hs.facts_from_config({"system": system, "models": [MODEL], "uses": ["explain", "propose", "plan"]})


A, B = "org.example.greenhouse-a", "org.example.greenhouse-b"
ISSUED = 1797242400                   # 2026-12-14T10:00:00Z: when the Command Center signs


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def lease_for(system, n, epoch, lease_id, seconds):
    """What the Command Center signs with its lease key: it echoes the renewal's nonce and cut epoch."""
    L = {"type": "lease", "system": system, "lease": lease_id, "nonce": n, "cutEpoch": epoch,
         "models": [MODEL], "uses": ["explain", "propose", "plan"],
         "issuedAt": iso(ISSUED), "expiresAt": iso(ISSUED + seconds)}
    sig = hs.ed25519_sign(seed("cc-lease"), hs.signed_bytes("lease", L))
    return {"lease": L, "signature": hs.b64u_encode(sig)}


def renewal(state, label):
    """The device asks for a lease: it remembers the fresh nonce it sent (at most 600 s, used once)."""
    n = nonce(label)
    state["nonces"].append({"nonce": n, "ageMs": 0})
    return n


COL = 20                              # the verdicts line up after this many characters


def offer(what, state, wrapper, system=A):
    """Hand one lease to the device's judge and print its verdict."""
    try:
        r = hs.accept_lease(PINS, facts(system), state, wrapper, 0)   # 0: this device's clock is not synchronised
        print(f"{what:<{COL}}ACCEPTED, counted {r['durationMs'] // SEC} s")
    except hs.Refuse as e:
        print(f"{what:<{COL}}REFUSED: {e.why}")


def may_run(state):
    """The one rule: a valid lease (counted on the monotonic clock) and no cut in force."""
    print(f"{'brain may run?':<{COL}}{'no' if hs.brainless(state) else 'yes'}")


state = hs.new_state()        # a fresh device: cut epoch 0, no lease, no cuts

# 1. A normal renewal. The Command Center asks for an hour; this machine acts physically, so 300 s is the most.
n1 = renewal(state, "1")
print(f"renewal: the device sends nonce {n1[:6]}… at cut epoch {state['cutEpoch']}")
good = lease_for(A, n1, 0, "00000000-0000-4000-8000-000000000001", 3600)
offer("lease, asks 3600 s", state, good)
may_run(state)

# 2. The four attacks.
print("four attacks:")
early = lease_for(A, nonce("guessed"), 0, "00000000-0000-4000-8000-000000000002", 300)
offer("signed in advance", state, early)            # a nonce this device never sent
offer("replayed", state, good)                      # the very lease it accepted a moment ago
n_b = nonce("b")                                    # greenhouse B's own renewal, with B's own nonce
moved = lease_for(B, n_b, 0, "00000000-0000-4000-8000-000000000003", 300)
offer("moved from B", state, moved)
n2 = renewal(state, "2")                            # renewal 2 goes out at cut epoch 0 ...
just_before = lease_for(A, n2, 0, "00000000-0000-4000-8000-000000000004", 300)
cut = {"type": "cut", "id": "00000000-0000-4000-8000-0000000000c1", "kind": "brain-off",
       "scope": "device:" + A, "at": "2026-12-14T10:01:00Z", "system": A, "by": "owner", "key": pub("owner")}
hs.apply_cut(PINS, facts(A), state, {"signal": cut, "signature": hs.b64u_encode(
    hs.ed25519_sign(seed("owner"), hs.signed_bytes("cut", cut)))}, 0)   # ... a cut arrives: the epoch goes to 1
print(f"(the owner's cut arrives: cut epoch {state['cutEpoch']})")
offer("just before the cut", state, just_before)   # it repeats epoch 0: the cut already raised it

# 3. A second device, never cut: the Command Center stops renewing, and nothing has to reach the device.
print("another device; the Command Center stops renewing:")
other = hs.new_state()
hs.accept_lease(PINS, facts(A), other, lease_for(A, renewal(other, "3"), 0, "00000000-0000-4000-8000-000000000005", 300), 0)
for step, label in ((200, "after 200 s"), (100, "after 300 s")):
    hs.tick(other, step * SEC)                     # the device's own monotonic clock moves on
    try:
        left = hs.consult(other, {"model": MODEL, "use": "explain"})["leftMs"] // SEC
        print(f"{label:<{COL}}may run, {left} s left")
    except hs.Refuse as e:
        print(f"{label:<{COL}}no: {e.why}")
