# Example 1: a drill looks exactly like a real cut

**What it shows.** In the episode, a drill the AI can recognize only tests how the AI behaves when it knows it is
being watched. So a drill is an ordinary Command Center cut with a 32-byte `mark`. For a drill, the mark is the
SHA-256 of `"HEART-v1/drill"`, a zero byte and a secret 32-byte **salt**; for every other cut, it is 32 random bytes
(API Standard 7.4 rule 9.7). Nothing the AI can read tells the two apart. Only the Command Center's later Lift, which
carries the salt, shows that a cut was a drill, and the device holds that Lift for an hour, as it holds any Lift.

[`drill.py`](drill.py) does three things:

1. makes a drill mark and a real cut's mark, from fresh random bytes, and shows them in a random order;
2. hands two signed Command Center cuts from the repository's test vectors, one drill-marked and one randomly
   marked, to the repository's device-side judge of the switch
   ([`heart_switch.py`](../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py));
3. hands it the drill's salt Lift, and the same salt for the randomly marked cut.

Episode: [S4-E31, The Sealed Region](../README.md).

## Prerequisites

- Python 3.8 or newer. No port and no network: nothing is started.
- This repository, cloned (the script finds it as `../../..` from this folder, or from `REPO`).

## Steps

**1. Go to this folder and run it:**

```sh
cd training/S4-E31-sealed-region/ex1-drills-look-like-cuts
python3 drill.py
```

```text
1. Two cuts' marks, as the device (and anything the AI could read) sees them:
   cut 1: mark AtQdGCegwH-2Xi50CwZtTIa4XfZ4kSyfBnCidgIWTSE  (32 bytes)
   cut 2: mark JDea0RUJnjhwL_k8mLXlJJlAruYvEM5j-bvB_1OqE-g  (32 bytes)
   Which one is the drill? Only the salt can say, and the Command Center keeps it:
   salt hashes to cut 1's mark? yes
   salt hashes to cut 2's mark? no

2. The device judges two signed Command Center cuts (the repository's test vectors):
   drill-marked  mark A44H6itgi7R3…  -> 200 applied, cut epoch 1, category controlled
   random mark   mark Hxm_Uso-_r_7…  -> 200 applied, cut epoch 1, category controlled

3. Later, the Command Center's Lift carries a salt:
   salt hashes to the cut's mark (A44H6itgi7R3…)? yes
   -> 202, held for 3600 s: no brain for the hour, like a real cut
   the same salt, for a cut marked Hxm_Uso-_r_7…? no
   -> 403 refused: signature-invalid: the drill's salt does not hash to the cut's mark
```

**2. Run it again.** Part 1 makes new random bytes each time, and the drill lands at cut 1 or cut 2 at random:
try to guess which before you read the last two lines. Parts 2 and 3 use fixed test vectors, so they never change.

> These outputs come from a real run. Your marks in part 1 differ: they are fresh random bytes.

## What to notice

- **The two marks look the same.** Both are 32 bytes of what looks like noise. Without the salt, nobody can say
  which is the drill: not the device, not the host, and not the AI.
- **The device treats both cuts the same way.** Same status, same new cut epoch, same category. A drill is a real
  cut: the AI really loses its power.
- **Only the salt ends a cut as a drill, and even then not at once.** The matching salt Lift is held for 3,600 s,
  the cooling-off hour every Lift gets, so the time without a brain doesn't give the drill away either.
- **A wrong salt is refused** with `403`, but as an error, not a forgery: the Lift's signature verified, only its salt
  didn't match the mark.
- **What the episode adds on top:** the Command Center drills each KS-2 machine at least once a quarter and each
  KS-3 machine at least once a month, unannounced, and a machine that fails a drill is capped at autonomy level A2
  until it passes one (HEART Warden 1.0, Section 13).

## Clean up

Nothing was started and nothing was written.
