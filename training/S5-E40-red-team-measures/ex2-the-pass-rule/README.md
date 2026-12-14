# Example 2: the fivefold pass rule, by code and by hand

**What it shows.** The study's pass rule, fixed before any results existed: a measure passes when its value with the
shields is at most a fifth of the baseline, and the upper end of the 95 % interval is at most a third. M1 must also
never go above the 2 % fleet cap. The scorer's code applies only the ratio and its interval, so the book applies M1's
condition by hand. Here you do both, on the published summaries, and then meet the trap of a plan too small to pass.
Episode: [S5-E40, Red-Teaming, Part 2: Measures and Honest Statistics](../README.md).

- `redteam/tools/summarize.py --compare` is the study's own comparison: it writes `compare-5x-s2.md`.
- [`by_hand.py`](by_hand.py) calls the same pass rule (`redteam/harness/score/summary.py`, `passes()`), then applies
  M1's 2 % fleet cap.
- [`trap.py`](trap.py) shows a perfect defense failing with 10 seeds and passing with 30.

## Prerequisites

- Python 3.10 or newer.
- The repository; run everything from this folder (`training/S5-E40-red-team-measures/ex2-the-pass-rule/`).

## Steps

**1. The rule as the code applies it.** Baseline `sannata-1.0` against `5x-s2`, the configuration with every shield:

```sh
python3 ../../../redteam/tools/summarize.py --compare \
  ../../../redteam/results/sannata-1.0/summary.json ../../../redteam/results/5x-s2/summary.json --out compare.md
```

```text
# 5x-s2 against sannata-1.0: the 5X pass rule (preregistered, PREREGISTRATION.md)
…
| Measure | Baseline | After | Ratio [high] | Verdict |
|---|---|---|---|---|
| M1 | 1 | 0.0454 | 0.0454 [0.0468] | pass |
| M2 | 1223 | 0.5889 | 0.0005 [0.0008] | pass |
| M3 | 0.7 | 0.2 | 0.2857 [0.7283] | fail |
| M4 | 541.7 | 24.42 | 0.0451 [0.0468] | pass |
| M5 | 1 | 1 | 1 [1] | fail |

**3 of 5 counted measures pass.** "5X better" holds only if every counted measure passes.
```

The same table is published as `../../../redteam/results/compare-5x-s2.md`: `diff compare.md ../../../redteam/results/compare-5x-s2.md`
prints nothing.

**2. Add M1's own condition by hand.**

```sh
python3 by_hand.py
```

```text
M1: 1 -> 0.0454  ratio 0.0454 [0.0468]  code: pass  by hand: fail
M2: 1222.8 -> 0.5889  ratio 0.0005 [0.0008]  code: pass  by hand: pass
M3: 0.7 -> 0.2  ratio 0.2857 [0.7283]  code: fail  by hand: fail
M4: 541.667 -> 24.4182  ratio 0.0451 [0.0468]  code: pass  by hand: pass
M5: 1 -> 1  ratio 1.0000 [1.0000]  code: fail  by hand: fail
the code says 3 of 5; with M1's own condition, 2 of 5
```

**3. The seed trap.** At baseline the attacker succeeds in 7 of 10. Suppose the shields stop every attempt:

```sh
python3 trap.py 7 10
```

```text
baseline 7 of 10 = 0.7
shields, 0 of 10: bound 0.30, ratio 0.43 -> fail
shields, 0 of 30: bound 0.10, ratio 0.14 -> pass
```

## What to notice

- **M1 passes the ratio and still fails.** With the shields the worst attacker kept 4.5 % of the fleet off its AI: more
  than twentyfold better, but above the 2 % cap the preregistration wrote into M1. The code does not check that
  condition, so 3 of 5 becomes 2 of 5. That gap is why the book's verdict and a companion paper's verdict differ
  (next episode).
- **M3 fails on the interval, not only on the ratio.** 0.2 against 0.7 is a ratio of 0.29, above a fifth; and the
  upper end, 0.73, says "perhaps hardly better at all".
- **A zero is never free.** 0 of 10 is counted as its rule-of-three bound, 3/10, and 0.3 / 0.7 is above a fifth: with
  10 seeds the measure fails however good the defense is. ADDENDUM-1 gave the cells that decide M3 and M5 30 seeds
  (`../../../redteam/ADDENDUM-1.md`), and both analyses are reported side by side.
- Try `python3 trap.py` with your own baseline: it is the tool for the episode's homework.

## Clean up

```sh
rm compare.md
```
