# Example 1: a lift is harder than a cut

**What it shows.** Shield 4. Any one entitled party can cut, but a Lift needs **more parties than the cut it
removes**, and acts only **after an hour**. Except for a few one-step lifts, a Lift carries at least two parties,
keys of different holders, such as the Command Center's lift key and the owner's part. Once it is complete, the device
**holds it for one hour on its saved monotonic clock**, answering `202` with `coolingSec` (the seconds left), and
then applies it if the cut still stands. A copy of the same Lift changes nothing, a restart neither restarts nor
shortens the hour, and anyone entitled to cut may cut again in that hour: the new cut stays (API Standard 7.4 rules
13 and 13.1, HC 14.7.4(43); HEART Kill Switch 1.0, KSR-25).

A pump station has pinned its Command Center's five keys and its owner's cut key. [`lift.py`](lift.py) signs each
cut and Lift and hands it to the repository's device-side judge,
[`heart_switch.py`](../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py), and moves the
pump's monotonic clock. Nothing in the script decides: the judge does.

Episode: [S4-E34, SANNATA Shields 4 and 5, and the Proved Bound](../README.md).

## Prerequisites

- Python 3.8 or newer, on Linux, macOS or WSL. No port and no network: nothing is started.
- The repository cloned (see [the training README](../../README.md)). `lift.py` finds it three folders up; set
  `REPO` to the repository root if you moved the script.

## Steps

**1. Cut, lift, and wait the hour.** From this folder (`training/S4-E34-sannata-shields-4-5-bound/ex1-a-lift-is-harder`):

```sh
python3 lift.py
```

```text
1. THE OWNER'S OWN CUT: a one-step lift
  owner cuts       -> applied, cut epoch 1
  owner lifts      -> lifted, 0 cut(s) stand
2. THE COMMAND CENTER'S CUT: more parties, and an hour
  CC cuts          -> applied, cut epoch 2
  CC key alone     -> 202 owner approval needed
  CC key + owner   -> 202 held: coolingSec 3600
  same Lift again  -> 202 held: coolingSec 3600
-- 20 minutes later: 1 cut(s) stand, 1 Lift(s) held
3. A RESTART: the saved state is written out and read back
  same Lift again  -> 202 held: coolingSec 2400
4. IN THE HOUR, THE OWNER CUTS AGAIN
  owner cuts       -> applied, cut epoch 3
-- 40 minutes later: 1 cut(s) stand, 0 Lift(s) held
5. THE HOUR IS OVER: the held Lift acted on its own cut only
  still standing: the owner's cut
```

> This output comes from a real run. The keys come from fixed seeds, so yours is the same.

**2. Find the hour in the judge.**

```sh
grep -n '^COOLING_MS\|^HELD_MAX' \
  ../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py
```

```text
75:COOLING_MS = HOUR                    # rule 13.1: a complete Lift waits 1 hour on the monotonic clock
76:HELD_MAX = 16                        # rule 13.1: held Lifts kept at most
```

## What to notice

- **The simple case stays simple.** The owner's own cut, when it isn't a safety cut, is lifted by the owner in one
  step, at once. The root's own cut and cuts that lapse by themselves are the other one-step cases.
- **One key is not enough.** The Command Center's lift key alone gets `202 owner approval needed`: the row for its
  cut also asks for the owner's part. With both, two parties of different holders, the Lift is complete, and only
  then does the hour start.
- **The hour can't be hurried.** Sending the same Lift again changes nothing (still 3600). After the restart the
  judge reads the saved clock back: 2400 seconds are left, not 3600 and not 0.
- **A new cut wins.** The owner cut again during the hour. When the held Lift acted, it removed only the cut it
  named; the owner's new cut still stands, so the AI stays off. That is the hour for the owner to change their mind,
  and for everyone else to notice.

## Clean up

Nothing to clean: the script starts nothing and writes no files.
