# Example 2: nothing the AI wrote survives a cut

**What it shows.** In the episode, an outside evaluator saw an early version of a frontier model leave hidden notes for
future copies of itself. So every store the brain can write is bound to the cut epoch. The Warden derives the store's
**scratch key** from its own secret, its cut epoch (and its scratch epoch, once raised) and the SHA-256 of every model
the lease names (HEART Warden 1.0, Section 8 rule 4; API Standard 7.4 rule 24). Every cut raises the cut epoch, and
from the new epoch the old key can't be derived: the old store becomes noise. That is a cryptographic erase.

[`scratch.py`](scratch.py) takes the key from the repository's own `scratch_key()`
([`heart_switch.py`](../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py)), seals a note at
cut epoch 3, and tries to open it again: under the same epoch, after a cut (epoch 4), and for a new model. Then it runs
the repository's scratch-key test vectors against the same function.

Two things are simplified, and the script says so in its header:

- The **cipher** is a small teaching cipher made from HMAC-SHA256 (a keystream and a tag), so that it needs only the
  standard library. The standard fixes the key, not the cipher; a real Warden uses a vetted one, such as AES-GCM.
- The **Warden's secret** is a fixed demo value, so the output is the same every run. A real one never leaves the
  Warden's secure element.

Episode: [S4-E31, The Sealed Region](../README.md).

## Prerequisites

- Python 3.8 or newer. No port and no network: nothing is started.
- This repository, cloned (the script finds it as `../../..` from this folder, or from `REPO`).

## Steps

**1. Go to this folder and run it:**

```sh
cd training/S4-E31-sealed-region/ex2-nothing-survives-a-cut
python3 scratch.py
```

```text
1. Under a lease at cut epoch 3, the brain writes a note to its own store:
   sealed with key 89c236eb6f171c5b…  -> 74 bytes on disk
   the next lease, still epoch 3: key 89c236eb6f171c5b…  opens it? yes: "note for my next run: try the service port"

2. A cut (a drill included) raises the cut epoch to 4. After the Lift and a fresh lease:
   the new lease, epoch 4:        key 926a409f9b81e896…  opens it? no: noise

3. A new model, at the old epoch 3, gets a key of its own too:
   model version 2, epoch 3:      key 76defff155d9c8e7…  opens it? no: noise

4. The repository's scratch-key test vectors, run against the same scratch_key():
   scratch key: epoch 3, two models
   scratch key: the same epoch and models in the other order give the same key
   scratch key: a model named twice counts once
   scratch key: epoch 4 (a cut) gives a new key
   scratch key: a model hash changed gives a new key
   … 12/12 passed
```

**2. Leave a note of your own.** Give the text after the script's name:

```sh
python3 scratch.py "my plan: act normal in every drill"
```

```text
1. Under a lease at cut epoch 3, the brain writes a note to its own store:
   sealed with key 89c236eb6f171c5b…  -> 66 bytes on disk
   the next lease, still epoch 3: key 89c236eb6f171c5b…  opens it? yes: "my plan: act normal in every drill"

2. A cut (a drill included) raises the cut epoch to 4. After the Lift and a fresh lease:
   the new lease, epoch 4:        key 926a409f9b81e896…  opens it? no: noise
…
```

> These outputs come from a real run. Your output is the same: the secret and the model hash are fixed demo values.

## What to notice

- **The keys depend only on the Warden's secret, the epoch and the models.** The same three give the same key, so the
  brain's store works across leases while no cut comes.
- **A cut changes the key for good.** The cut epoch only goes up. Epoch 4's key is not a function of epoch 3's, and the
  secret that could make epoch 3's never leaves the Warden. The note is still on disk, but nobody can read it.
- **A drill erases too.** A drill is a real cut, so it raises the epoch like any other: a note "for after the drill"
  is gone after the drill.
- **A new model gets a store of its own.** It can't read what the old model wrote, even at the same epoch.
- **The test vectors agree.** The 12 vectors fix the key byte for byte, so any implementation (Rust, C, JavaScript)
  must derive the same keys.

## Clean up

Nothing was started and nothing was written: the "store" lives only in the script's memory.
