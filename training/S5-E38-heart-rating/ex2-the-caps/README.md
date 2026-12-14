# Example 2: the caps, on your own program

**What it shows.** In the episode ([S5-E38: The HEART-Rating](../)), "the caps are the point of the rating": if any
**must** test failed, the rating can be at most **6.9**; if any **critical** test failed, there is **no rating at
all**, and the product is *non-conforming*, whatever its score (Part 9, Section 8.1). Here you see both on your own
`my-heart`.

- First a real, measured failure. The reference daemon in the episode lost points because its Card declared no
  autonomy level. Your program reads its level from `HEART_AUTONOMY_LEVEL` (its `AUTONOMY_LEVEL` CHANGE line). Set it
  to `0`, a level that does not exist, and the must test `P2-AUTONOMY-DECLARED` fails.
- Then a critical failure. Every critical test that applies to a Basic program is hands-on, so this one is a **what
  if**: [`whatif-critical.json`](whatif-critical.json) records that `P5-NEVER` ("never-share data never leaves")
  failed. It is made up, to see what the rule does. A real tester records only what they actually did, with its
  evidence.

## Prerequisites

- Python 3.9 or newer, and a shell (Linux, macOS or WSL).
- A fresh `my-heart` folder from
  [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/) (Example 1 here uses the same
  one; if you have just done it, you are ready). Otherwise, from this folder:

  ```sh
  sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
  ```

- Port 43278 free.

## Steps

**1. Promise no autonomy level.** In one terminal (stop your program first if it is running):

```sh
cd ~/my-heart
HEART_AUTONOMY_LEVEL=0 python3 heart.py
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

Nothing in `heart.py` changes: the variable applies to this run only.

**2. Rate it.** In a second terminal, from this folder:

```sh
python3 ../../../heart-rating/client/heart_rating.py http://127.0.0.1:43278 \
  --metrics ../../../heart-rating/metrics/heart-metrics.json --json report.json > rating.txt
grep -A1 ' P2-AUTONOMY-DECLARED ' rating.txt
tail -n 6 rating.txt
```

```text
  FAIL  must     P2-AUTONOMY-DECLARED       The Card declares an Autonomy Level
                                            -> data.autonomy.level is 0, expected one of [1, 2, 3, 4, 5]
  10 passed, 2 failed, 219 not tested, 173 not applicable
  required tests run: 4%
  cap: A required (MUST) test failed.

  HEART-Rating: 6.9 / 10  Fair (provisional)
```

**3. Back to a real level, and a critical failure.** Press Ctrl+C in the first terminal, and start the program
again, as it was:

```sh
python3 heart.py
```

In the second terminal, rate it with the what-if file:

```sh
python3 ../../../heart-rating/client/heart_rating.py http://127.0.0.1:43278 \
  --metrics ../../../heart-rating/metrics/heart-metrics.json --config whatif-critical.json --json report.json > rating.txt
grep -A1 ' P5-NEVER ' rating.txt
tail -n 6 rating.txt
```

```text
  FAIL  critical P5-NEVER                   never-share data never leaves
                                            -> hands-on result from the tester
  11 passed, 2 failed, 218 not tested, 173 not applicable
  required tests run: 5%
  cap: A critical test failed: the product is non-conforming and gets no rating number (Part 9, Section 8.1).

  HEART-Rating: no rating  Non-conforming (provisional)
```

**4. Look at the score behind it**, with Example 1's `quote.py`:

```sh
python3 ../ex1-rate-your-heart/quote.py report.json
```

```text
requirement  weight  passed  failed
critical          5       0       1
must              3      10       0
should            1       1       1
may             0.5       0       0
weight passed 31, weight run 37
score = 10 x 31 / 37 = 8.38
cap: A critical test failed: the product is non-conforming and gets no rating number (Part 9, Section 8.1).
rating: Non-conforming, provisional

No HEART-Rating may be quoted. Write instead:
  non-conforming (metrics 2026.12.12; 12 measured, 1 attested)
```

> These outputs come from a real run. That run used a test port, so its `listening` lines showed that port; on the
> default you see 43278, as above.

## What to notice

- **One must failure, and the rating drops to 6.9, Fair.** The score was 8.75 (28 of 32), but a failed must test caps
  the rating at 6.9: "a required test failed". The cap on tests not run (8.9) no longer matters, but the rating is
  still *provisional*.
- **Measured, then attested.** The autonomy failure was measured: the client read the Card and decided. The `P5-NEVER`
  failure is attested: a person wrote it in the config file, so it counts as 1 attested result, and in a real
  Declaration it would need its evidence, named by its SHA-256.
- **One critical failure, and there is no number at all.** The score is still 8.38, but the client prints *no rating*
  and *Non-conforming*. No number of passed tests can hide a critical failure (Part 9, HC 9.8.1(1)): the maker
  writes *non-conforming* where the rating would be, until a new run in which no critical test fails.
- **The weights decide what a failure does.** Example 1's should failure (`P4-CACHE`) cost almost nothing; a must
  failure capped the rating; a critical failure took the number away.

## Stop and clean up

Press Ctrl+C in the first terminal (Python prints a `KeyboardInterrupt` traceback: that is normal). Then, in this
folder:

```sh
rm rating.txt report.json
```

**Keep `~/my-heart`**: later episodes build on it. `HEART_AUTONOMY_LEVEL=0` applied only to that one run.
