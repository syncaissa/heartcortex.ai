# Example 2: a device judges seven leases

**What it shows.** In the episode, a device checks every lease before it uses it: the signature under the key it
pinned, the system, the nonce (sent at most 600 s ago, never used), the cut epoch, a time not more than 5 minutes
ahead, and its own models and uses. Two details matter: **a refused lease changes nothing**, so a forged lease never
locks out a later honest one; and **a lease longer than the ceiling is clamped, not refused**.

[`judge_lease.py`](judge_lease.py) plays the device with the repository's second implementation of the switch
(`../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py`, written from the standard, standard
library only). The device is the greenhouse of the standard's examples. It has recorded two cuts (cut epoch 2), it
has just sent a renewal with the nonce `Daz6af…`, and its lease ceiling is 60 s, the warehouse robot's. The script
then offers it seven leases, all built from `examples/brain-lease.json` and signed with a demo key (fixed seed; never
use it), and compares the device's saved state before and after each one. Last, it asks whether the brain may plan
at 59 s and at 61 s.

Episode: [S4-E27, The Switch in Practice](../README.md).

## Prerequisites

- Python 3.8 or newer.
- This repository, cloned (the script finds it as `../../..` from this folder, or from `REPO`).

## Steps

**1. Go to this folder:**

```sh
cd training/S4-E27-switch-in-practice/ex2-seven-checks
```

**2. Offer the leases:**

```sh
python3 judge_lease.py
```

```text
Device: cut epoch 2, nonce Daz6af… sent, ceiling 60 s
1. another signer       refused, same state: lease signature (forgery)
2. another system       refused, same state: lease for another system
3. an old cut epoch     refused, same state: stale cut epoch
4. dated an hour ahead  refused, same state: issuedAt in the future
5. a use not configured refused, same state: lease names a use outside the system's configuration
6. honest, 300 s        ACCEPTED, counted for 60 s
7. the same one again   refused, same state: nonce used before
At 59 s, may it plan?  yes
At 61 s, may it plan?  no: lease ran out on the monotonic clock
```

**3. Change one thing and run it again.** Open `judge_lease.py` and try, for example:

- `state["cutEpoch"] = 2` becomes `state["cutEpoch"] = 3`: as if a cut arrived while the leases were in flight. Now
  leases 3 to 7 all name an old epoch and are refused with `stale cut epoch`, the honest one too (fencing), and at
  59 s the answer is `no: no lease`.
- `"maxLeaseSec": 60` in `PINS` becomes `300`: lease 6 is counted for 300 s, and the brain may still plan at 61 s.
- `NOW = ...` becomes `NOW = 0`, a device with no trusted clock: `issuedAt` isn't checked, so lease 4 is accepted,
  and lease 6 then finds its nonce used up.

## What to notice

- **Same state** after every refusal. Leases 1 to 5 change nothing, not even the nonce: it is used up only by an
  accepted lease. That is why the honest lease 6 still gets in after a forged one. A device that burned the nonce on
  any reply would let a forged lease lock out the honest one (one of the episode's common mistakes).
- Lease 1 is the only **forgery**: a signature that doesn't verify under the pinned key. It is counted as forged
  (the renewal's `forged` member), and it causes no cut, since anyone can send junk.
- Lease 6 says 300 s, but the device counts **60 s**, on its own monotonic clock from acceptance: clamped, not
  refused. No clock setting can lengthen it.
- Lease 7 is a replay of lease 6. Its nonce is used up, so it is refused.
- Lease 4 is refused because this device's clock is synchronised, and its `issuedAt` is more than 5 minutes ahead.

## Clean up

Nothing to clean up: the script only reads files and prints.
