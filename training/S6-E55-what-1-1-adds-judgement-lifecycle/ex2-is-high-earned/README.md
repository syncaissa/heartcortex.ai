# Example 2: is "high" earned?

**What it shows.** What does `high` mean? In Episode 55 ([S6-E55: What 1.1 Adds, Part 3](../)) the maker publishes a
**calibration statement** for the exact model: the dataset, the cases per band, and a **floor** for each band, the
success rate the band promises. The floor may be no higher than the 95 % Wilson lower bound you met in Season 5, and
the `high` band needs at least 30 cases. In service, the Core counts the last 100 Trials per band; if the kept rate
falls below the floor, it demotes the band, and only a person can restore it.

[`cal.py`](cal.py) does both pieces of arithmetic, in Python with the standard library only:

- `check` reads a statement and recomputes each band's Wilson lower bound from its counts (HC 19.2.5(3) and (3)(a)),
  as the test `P6-JUDGE-CALIBRATION` does;
- `in-service` takes one band's count of kept and undone Trials and decides whether the Core demotes it
  (HC 19.2.6(1) and (2)). The precise rule: over at least 30 counted Trials, the band is demoted when the 95 % Wilson
  **upper** bound of its kept rate falls below its floor.

The Wilson bound is the one in Part 9, Section 5.5, rule 2 (HC 9.5.5(2)), with z = 1.96. The rules are in
[HEART AI Judgement and People 1.1](../../../specification_heartcortex/Version1/HEART-AI-Judgement-and-People-1.1.md),
Sections 2.5 and 2.6.

[`statement.json`](statement.json) is a small statement of this example's own, for a model called `my-model`,
version `3`. Its counts are invented to show the arithmetic: no model was measured.

> **Specified, not built.** The reference Core keeps no calibration statements and counts no bands yet.

## Prerequisites

- Python 3.8 or newer. Nothing runs in the background and nothing is sent anywhere.

## Steps

From this folder.

**1. Check the statement.**

```sh
python3 cal.py check statement.json
```

```text
statement my-cal-2026-12 for my-model 3, predicts: kept
  band    cases  kept   rate  Wilson low  floor  earned?
  low        60    33  0.550       0.425   0.42  yes
  medium    120    96  0.800       0.720   0.71  yes
  high      150   141  0.940       0.890   0.88  yes
  high band holds at least 30 cases: yes (150)
Statement: every floor is earned
```

141 of 150 is 94 %, but the floor the data supports is 89 %, and the statement promises 88 %.

**2. Promise more than the data supports.** A maker would like `high` to mean "kept 95 times in 100":

```sh
python3 cal.py check statement.json --floor high=0.95
```

```text
…
  high      150   141  0.940       0.890   0.95  NO: the floor is higher than the data supports
  high band holds at least 30 cases: yes (150)
Statement: fails HC 19.2.5(3): a floor is not earned
```

**3. In service: the band holds.** The `high` band's floor is 0.88. Of its last 100 counted Trials, 85 were kept and
15 undone:

```sh
python3 cal.py in-service --floor 0.88 --kept 85 --undone 15
```

```text
last 100 counted Trials in this band: 85 kept, 15 undone (rate 0.850)
  95 % Wilson upper bound 0.907, floor 0.88
  not below the floor: the band stays
```

**4. In service: the band is demoted.**

```sh
python3 cal.py in-service --floor 0.88 --kept 80 --undone 20
```

```text
last 100 counted Trials in this band: 80 kept, 20 undone (rate 0.800)
  95 % Wilson upper bound 0.867, floor 0.88
  below the floor: the band is DEMOTED by one for every later Proposal
  Rhythm: ai.calibration.demoted; alert: ai.miscalibrated (H-07014); only a person restores it
```

**5. Too few Trials to judge.** The same 80 % rate, over 25 Trials:

```sh
python3 cal.py in-service --floor 0.88 --kept 20 --undone 5
```

```text
last 25 counted Trials in this band: 20 kept, 5 undone (rate 0.800)
  95 % Wilson upper bound 0.911, floor 0.88
  fewer than 30 counted Trials: no decision yet, the band stays
```

> These outputs come from a real run.

## What to notice

- **The floor is earned, not chosen.** The promise has to sit under the lower bound of what was measured, so a small
  or lucky test can't buy a high floor (step 2). This is the same Wilson bound Part 9 uses for every rate test.
- **The two bounds point in opposite directions, both cautious.** To *publish* a floor, the maker needs the lower
  bound to reach it. To *demote* a band in service, the Core waits until even the upper bound falls below it, so a
  band isn't demoted by bad luck (step 3), but is when the shortfall is clear (step 4).
- **Demotion only lowers.** A demoted `high` acts as `medium` for every later Proposal: with the default
  `minAutoConfidence` of `high`, those Actions now wait for a person (Example 1, step 5). Only a person restores it:
  a demotion ends only with a new calibration statement or a reset of the counts, each a loosening that needs a person
  with proof of presence (HC 19.1.3(1)).
- **Only kept and undone Trials count** (`undo-failed` counts as undone). A Trial that ended `stopped` or `refused` is
  not counted, because a person ended it (HC 19.2.6(1)).

## Clean up

Nothing to clean up: the script wrote nothing and started nothing. Your `my-heart` folder is not used here.
