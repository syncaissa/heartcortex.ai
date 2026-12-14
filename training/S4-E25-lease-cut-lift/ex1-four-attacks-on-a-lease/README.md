# Example 1: four attacks on a Lease, and how it ends

**What it shows.** The first half of the episode ([S4-E25: Lease, Cut and Lift](../)): *the switch is pulled by not
renewing*, and a lease is built so that it can't be faked. A device asks its Command Center for a lease with a fresh
random **nonce** and its **cut epoch**, and the lease must repeat both. [`lease_fence.py`](lease_fence.py) plays one
greenhouse and its Command Center, and hands every lease to the repository's own device-side judge, the second
implementation of the kill switch checks in
[`specification_heartcortex/Version1/tools/killswitch/heart_switch.py`](../../../specification_heartcortex/Version1/tools/killswitch/).
You see:

- a good lease accepted, but counted for no longer than the ceiling built into the code (300 s on a machine that acts);
- the book's four attacks refused: a lease **signed in advance**, **replayed**, **moved** from another machine, and
  **signed a moment before a cut**;
- what happens when the Command Center simply stops renewing: the lease runs out on the device's own clock.

The script decides nothing itself. The verdicts and their wording come from the judge.

S1-E02's examples ran a whole greenhouse under a lease. This one goes inside the lease, check by check.

**Prerequisites.** Python 3.8 or newer. No network, no ports, no other programs.

## Steps

**1. Open a terminal in this folder** (`training/S4-E25-lease-cut-lift/ex1-four-attacks-on-a-lease`).

**2. Run it:**

```sh
python3 lease_fence.py
```

```
renewal: the device sends nonce ZU4sh9… at cut epoch 0
lease, asks 3600 s  ACCEPTED, counted 300 s
brain may run?      yes
four attacks:
signed in advance   REFUSED: nonce not sent in the last 600 s
replayed            REFUSED: nonce used before
moved from B        REFUSED: lease for another system
(the owner's cut arrives: cut epoch 1)
just before the cut REFUSED: stale cut epoch
another device; the Command Center stops renewing:
after 200 s         may run, 100 s left
after 300 s         no: lease ran out on the monotonic clock
```

The keys and nonces come from fixed seeds, so your output is the same. (A real device draws a new random nonce for
every renewal, and never holds the Command Center's private keys.)

**3. Change the machine.** Make it one that only advises, with no physical capability:

```sh
PHYSICAL=0 python3 lease_fence.py
```

```
renewal: the device sends nonce ZU4sh9… at cut epoch 0
lease, asks 3600 s  ACCEPTED, counted 3600 s
…
```

The ceiling is now 3,600 s. A product may set its own, shorter one (`MAX_LEASE_SEC=600 PHYSICAL=0 python3
lease_fence.py` counts 600 s), but never a longer one: an hour is the most the code allows.

**4. Read the attacks in the code.** Each is a few lines near the end of `lease_fence.py`. The judge's own checks are
in `accept_lease()` in `heart_switch.py`. Find them with:

```sh
grep -n "nonce used before\|nonce not sent\|stale cut epoch\|lease for another system\|def lease_ceiling" \
  ../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py
```

```
2903:def lease_ceiling(pins):
2972:        deny("lease for another system")
3040:        deny("nonce used before")
3042:        deny("nonce not sent in the last 600 s")
3045:        deny("stale cut epoch")
```

`lease_ceiling()` is two lines: 300 s if the machine is physical or of class KS-2 or KS-3, otherwise 3,600 s, and
never more than the product's own `maxLeaseSec`.

## What to notice

- **Signed in advance** fails because the device never sent that nonce. **Replayed** fails because the nonce was
  used once already. Neither depends on the clock.
- **Moved from B**: the lease answered greenhouse B's renewal. It is refused at the first check, because it names
  B's system. It carries B's nonce too, so the nonce check would refuse it as well.
- **Just before the cut** is the fencing token. The lease was signed while the cut epoch was 0, and the cut raised it to
  1 before the lease arrived. An old grant can never pass for a new one.
- The Command Center asked for an hour, and the device counted 300 s. The ceiling is in the device's code, so a lease
  can't argue its way past it.
- On the second device, nobody sends anything. The lease simply runs out on the device's monotonic clock, a clock that
  only moves forward. That is the switch being pulled by not renewing.

## Clean up

Nothing to clean up: the script writes no files.
