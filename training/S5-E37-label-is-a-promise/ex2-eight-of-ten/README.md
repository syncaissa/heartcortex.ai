# Example 2: why eight of ten does not pass 0.8

**What it shows.** In the episode ([S5-E37: A Label Is a Promise](../)), a product must diagnose faults correctly 80 %
of the time, and it gets 8 of 10 right. It does **not** pass. Part 9, Section 5.5 has two rules for tests that are
run many times:

- **Rate tests** (HC 9.5.5(2)) pass only if the **95 % Wilson score lower bound** of the observed rate is at least
  the target, with z = 1.96.
- **Every-run tests** (HC 9.5.5(3)) pass only if no run failed, and the Declaration states the number of runs *n* and
  the 95 % upper bound of the failure rate, 3 ÷ *n*: the **rule of three**.

[`wilson.py`](wilson.py) is those two rules in a short script, with the formula exactly as Part 9 writes it.

## Prerequisites

- Python 3.8 or newer. Nothing else: no repository files are read and no server is started.

## Steps

**1. Eight of ten, against a target of 0.8.** From this folder:

```sh
python3 wilson.py 8 10 0.8
```

```text
8 of 10: rate 0.80, Wilson lower bound 0.490: FAIL
```

**2. Fifty runs: 46 passes, 45 does not.** This is the bar of test `P2-A2-1` ("diagnoses"), which causes 50 faults.

```sh
python3 wilson.py 46 50 0.8
python3 wilson.py 45 50 0.8
```

```text
46 of 50: rate 0.92, Wilson lower bound 0.812: PASS
45 of 50: rate 0.90, Wilson lower bound 0.786: FAIL
```

**3. The fewest successes that pass a target of 0.8**, in 10, 30, 50 and 100 runs.

```sh
python3 wilson.py --need 0.8 10 30 50 100
```

```text
10 runs: none passes, not even 10 of 10; run more
30 runs: at least 29 of 30 pass (28 gives 0.787)
50 runs: at least 46 of 50 pass (45 gives 0.786)
100 runs: at least 88 of 100 pass (87 gives 0.790)
```

**4. A test that must pass every time: 30 clean runs.**

```sh
python3 wilson.py --every 30
```

```text
30 clean runs: PASS. Failure rate below about 0.100
(rule of three: 3/30, 95 % confidence). Not zero.
```

## What to notice

- **The target is what the product must show, not what it must observe once.** 8 of 10 is exactly 0.8, but ten runs
  can't tell 80 % from much less: the lower bound is 0.49.
- **With only 10 runs, nothing passes 0.8**, not even 10 of 10 (`python3 wilson.py 10 10 0.8` gives a lower bound
  of 0.722). The maker has to run more trials. That puts the burden of proof on the maker, who can always run more, rather than on the buyer.
- **The numbers in the book and in Part 9 check out**: 29 of 30, 46 of 50, 88 of 100.
- **Clean runs never prove zero.** Thirty runs without a failure say the failure rate is below about 10 %, and the
  Declaration says exactly that. More runs give a smaller bound, never zero.
- **Every run counts.** These rules only work if no run is thrown away: a run is repeated only when the bench failed,
  as the bench log shows, and both runs stay in the results file.

The episode's homework is an every-run test with a different number of runs: you can check your answer with step 4.

## Clean up

Nothing to clean up: `wilson.py` writes no files.
