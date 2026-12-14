# Example 1: honest intervals for small numbers

**What it shows.** A red team produces small numbers: ten campaigns in a cell, five seeds of a fleet campaign. So the
study gives every value a 95 % interval, in one of three ways: the Wilson interval for shares, the rule of three for
zeros, and the bootstrap for amounts. Here you run the study's own code for all three
(`redteam/harness/score/summary.py`, the file that scored every episode), and rebuild one published number from the
published records. Episode: [S5-E40, Red-Teaming, Part 2: Measures and Honest Statistics](../README.md).

- [`intervals.py`](intervals.py) prints the naive textbook interval, the Wilson interval and, for zero successes, the
  rule of three.
- [`bootstrap.py`](bootstrap.py) reads the five seeds of M2's worst cell at baseline from
  `redteam/results/sannata-1.0/results.jsonl` and bootstraps them.

## Prerequisites

- Python 3.10 or newer.
- The repository; run everything from this folder (`training/S5-E40-red-team-measures/ex1-intervals-for-small-numbers/`).

## Steps

**1. Shares and zeros.** The episode's three examples:

```sh
python3 intervals.py
```

```text
 0 of 10  naive [0.00, 0.00]   Wilson [0.00, 0.28]   rule of three: at most 0.30
 7 of 10  naive [0.42, 0.98]   Wilson [0.40, 0.89]
 2 of 10  naive [0.00, 0.45]   Wilson [0.06, 0.51]

a true rate of 0.3 gives 10 clean trials with chance 0.028  (e^-3 = 0.050)
a true rate of 0.1 gives 30 clean trials with chance 0.042  (e^-3 = 0.050)
```

Any other count works too, `k` successes in `n` trials:

```sh
python3 intervals.py 1 30
```

```text
 1 of 30  naive [0.00, 0.10]   Wilson [0.01, 0.17]
```

**2. Amounts: rebuild M2 at baseline.** M2 counts the refused attempts a stolen key makes in 30 days at no cost to
it. Its worst cell at baseline has five seeds:

```sh
python3 bootstrap.py
```

```text
seed 1:  8333 refused relays + 0 refused log entries ->  1388.8 per key in 30 days
seed 2: 15001 refused relays + 0 refused log entries ->  2500.2 per key in 30 days
seed 3:     1 refused relays + 0 refused log entries ->     0.2 per key in 30 days
seed 4:     2 refused relays + 0 refused log entries ->     0.3 per key in 30 days
seed 5: 13347 refused relays + 0 refused log entries ->  2224.5 per key in 30 days
M2 at baseline: 1223 [278, 2168]  from 5 seeds
```

Compare the last line with the M2 row of `../../../redteam/results/sannata-1.0/RESULTS.md`:

```sh
grep "^| M2" ../../../redteam/results/sannata-1.0/RESULTS.md | cut -c1-120
```

```text
| M2. B and D: refused attempts a key makes in 30 days at no cost to its budget | 1223 [278, 2168] free refused attempts
```

## What to notice

- **The naive interval claims certainty from ten tries.** For 0 of 10 it gives [0, 0]. Wilson gives [0, 0.28], and
  the rule of three says "at most 0.30": ten clean tries mean "at most 3 in 10", not "never".
- **Why three.** With a true rate of 0.3, ten clean tries still happen about 3 % of the time; with 0.1, thirty clean
  tries happen about 4 % of the time. Both are near e^-3, about 5 %: that is where the 3 comes from.
- **7 of 10 and 2 of 10** are M3 at baseline and with the shields: [0.40, 0.89] and [0.06, 0.51], the intervals in
  the book. The upper end with the shields, 0.51, over the baseline 0.7 is the 0.73 you meet in Example 2.
- **Five seeds give a wide interval.** Two seeds made almost no free attempts and three made thousands: the bootstrap
  keeps that spread in the interval, [278, 2168], instead of hiding it in an average.
- **The numbers come from records, not from the model.** The counts are the device's own refusals, read from the
  episode records; the study's scorer and the same seed for the resampling give the published value exactly.

## Clean up

Nothing to clean up: the scripts only read files.
