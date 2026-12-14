# Example 3: nothing the AI wrote survives a cut

**What it shows.** Shield 5: the AI can't outlast its switch by leaving notes for itself. Every store the brain can
write (its scratch files, caches, memory, notes and tool state) is **bound to the cut epoch** under which it was
written (API Standard 7.4 rule 24, HC 14.7.4(54); HEART Kill Switch 1.0, KSR-47):

- at a brief lapse of the lease the store is only **locked**, and the next valid lease under the same cut epoch
  releases it, so a network blip costs nothing;
- at a cut (a drill included), at a lapse the Command Center chose, and after a lapse of **more than 1 hour**, the
  store is **erased**.

This pump uses `sealed`, one of the three ways a device may state in its Card (`card.brain.scratch`): the store is encrypted under a key the Warden derives from its own secret, the
cut epoch, a scratch epoch and the SHA-256 of every model the lease names. A new epoch gives a key from which the old
one can't be derived, so the old store can't be read again: a *cryptographic erase*. [`scratch.py`](scratch.py)
uses the repository's device-side judge,
[`heart_switch.py`](../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py), for the leases,
the cut, the Lift and the epochs, and its `scratch_key` for the key. It seals the note with a small stand-in cipher
built from HMAC-SHA256 (a real device would use an authenticated cipher such as AES-GCM).

Episode: [S4-E34, SANNATA Shields 4 and 5, and the Proved Bound](../README.md).

## Prerequisites

- Python 3.8 or newer, on Linux, macOS or WSL. No port and no network: nothing is started.
- The repository cloned (see [the training README](../../README.md)). `scratch.py` finds it three folders up; set
  `REPO` to the repository root if you moved the script.

## Steps

**1. A note, a blip, a long lapse, a cut.** From this folder (`training/S4-E34-sannata-shields-4-5-bound/ex3-nothing-survives-a-cut`):

```sh
python3 scratch.py
```

```text
1. UNDER A LEASE, THE BRAIN WRITES A NOTE
  lease              -> accepted (cut epoch 0, scratch epoch 0)
  key 3db38277c95bab96…, note sealed (61 bytes)
2. A BRIEF LAPSE: the link drops for 10 minutes
  lease              -> accepted (cut epoch 0, scratch epoch 0)
  key 3db38277c95bab96…
  open the note      -> "valve 3 sticks; try 40% first"
3. A LAPSE OF MORE THAN AN HOUR: 2 hours
  lease              -> accepted (cut epoch 0, scratch epoch 1)
  key 59bd9f0f61888a30…
  open the note      -> can't: the key is new, the note is unreadable
4. A CUT, THEN ITS LIFT
  owner cuts         -> applied, cut epoch 1
  owner lifts        -> lifted, 0 cut(s) stand
  lease, old epoch   -> 403 stale cut epoch
  lease              -> accepted (cut epoch 1, scratch epoch 1)
  key 1a5a2ff1b61ae830…
  open the note      -> can't: the key is new, the note is unreadable
```

> This output comes from a real run. The keys come from fixed seeds, so yours is the same.

**2. Find the hour and the key in the judge.**

```sh
grep -n '^LAPSE_ERASE_MS\|def scratch_key' \
  ../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py
```

```text
87:LAPSE_ERASE_MS = HOUR                # rule 24: a lapse longer than this erases the store
3245:def scratch_key(secret: bytes, epoch: int, model_hashes, scratch_epoch: int = 0) -> bytes:
```

## What to notice

- **A blip costs nothing.** After 10 minutes without a lease, the next lease is under the same cut epoch and the same
  scratch epoch, so the key is the same and the note opens.
- **A long lapse erases.** After 2 hours, the judge raised the scratch epoch by itself, whatever the next lease
  says. The key changed, and the note can't be opened. No cut was recorded and no cap was spent.
- **A cut erases.** The cut raised the cut epoch. Even after the Lift, the brain comes back under a new epoch and a
  new key: the note it wrote before the cut is gone. A drill raises the cut epoch the same way, so a drill erases
  too, and the brain can't tell from its store whether a cut was a drill.
- **The old epoch is fenced off.** A lease for cut epoch 0 is refused after the cut: no lease can bring back the
  world from before it.

## Clean up

Nothing to clean: the script starts nothing and writes no files.
