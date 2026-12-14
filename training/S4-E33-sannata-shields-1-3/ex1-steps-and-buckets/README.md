# Example 1: each station works out its own step

**What it shows.** In the episode, a broad cut from anyone but the owner arrives in three steps: about 1 %, then
about 10 %, then all. No server decides which devices go first. Each device computes its own **bucket** for the cut,
a number from 0 to 9,999: the first four bytes of a SHA-256 over `"HEART-v1/bucket"`, a zero byte, the signer's
32-byte key, the cut's ID, a zero byte and the device's own ID, modulo 10,000 (API Standard 7.4 rule 9.8). It obeys
step 1 if its bucket is below 100, step 2 if below 1,000, and step 3 always, and a later step only with a witnessed
proof that it was written 30 (step 2) or 60 (step 3) minutes after the cut.

[`steps.py`](steps.py) does four things with the repository's device-side judge
([`heart_switch.py`](../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py)):

1. checks the judge's bucket function against the repository's own test vector;
2. computes the buckets of 10,000 pump stations for one regulator's broadcast, and for a fleet authority's broadcast
   with the same ID;
3. hands the signed broadcast to a station inside step 1 and to one outside it, and the owner's broad cut to the
   second one;
4. plays an attacker who holds the regulator's key and wants one chosen station in step 1: it tries cut IDs offline.

Episode: [S4-E33, SANNATA Shields 1 to 3](../README.md).

## Prerequisites

- Python 3.8 or newer. No port and no network: nothing is started.
- This repository, cloned (the script finds it as `../../..` from this folder, or from `REPO`).

## Steps

**1. Go to this folder and run it:**

```sh
cd training/S4-E33-sannata-shields-1-3/ex1-steps-and-buckets
python3 steps.py
```

```text
0. The repository's bucket, on its own test vector: 8628 (expected 8628)

1. A regulator's broadcast 00000000..., as 10,000 stations see it:
   org.example.pump-0001  bucket 5584  -> step 3
   org.example.pump-0002  bucket 9646  -> step 3
   org.example.pump-0003  bucket 9583  -> step 3
   reached by step 1:    98 stations (1.0 %)
   reached by step 2:  1020 stations (10.2 %)
   reached by step 3: 10000 stations (100.0 %)

2. Step 1 of the regulator's cut: 98 stations; of a fleet authority's, same ID: 115; in both: 0

3. The repository's judge decides on each station (no root here, so step 1 only):
   org.example.pump-0188  bucket   70  regulator's cut -> applied
   org.example.pump-0001  bucket 5584  regulator's cut -> staged
   org.example.pump-0001  bucket 8524  owner's cut     -> applied  (the owner's broad cut is never staged)

4. An attacker with the regulator's key wants org.example.pump-0042 in step 1.
   It tries cut IDs offline: try 26 gives bucket 68.
   That cut on org.example.pump-0042 -> applied
   But its step 1 is still about 1 %: 101 of 10,000 stations.
```

The keys come from fixed seeds, so your output is the same.

**2. Change the station and try again.** Open `steps.py`, set `target` in part 4 to another station, for example
`"org.example.pump-7777"`, and run it again. The attacker needs a different number of tries (10 for that one), but
its slice is still about 100 stations (94).

## What to notice

- **About 1 %, then about 10 %.** Nobody chose the 98 stations of step 1: each station's own hash put it there.
  The shares are close to 1 % and 10 % because a hash spreads the buckets evenly.
- **A different signer picks a different slice.** The signer's key is in the hash, so the fleet authority's
  broadcast with the very same ID reaches another 1 %: here no station is in both.
- **The device decides, not a server.** The same signed broadcast is `applied` on the station with bucket 70 and
  `staged` (nothing recorded, the brain kept) on the station with bucket 5584. There is no root in this example, so
  no step proof can exist and step 1 is all a cut authority's broadcast ever reaches. The owner's own broad cut is
  never staged.
- **The honest limit.** The signer chooses the cut's ID, so an attacker who knows a target's ID needs only about a
  hundred offline tries on average (here 26) to put that target in step 1. What still holds: the slice it gets is still about 1 % of the
  stations, and the steps and the group cap bound what follows (Example 2).

## Clean up

Nothing was started and nothing was written. If you changed `target`, put it back to `"org.example.pump-0042"`.
