# Example 1: rate your own HEART

**What it shows.** In the episode ([S5-E38: The HEART-Rating](../)), a Declaration's long list of results becomes one
number from 0 to 10. Each test has a weight (critical 5, must 3, should 1, may 0.5); the **score** is 10 × the weight of
the tests passed ÷ the weight of the tests run; then a rule and two caps apply, and the result is rounded down. And a
rating is **never quoted alone**: it names its metrics version and how many results were *measured* (decided by the
test kit) and how many *attested* (recorded by a person).

Here you rate your own `my-heart` with the HEART-Rating client,
[`heart_rating.py`](../../../heart-rating/client/heart_rating.py), and then [`quote.py`](quote.py) reads the client's
report and shows how the number was made, and how to quote it.

## Prerequisites

- Python 3.9 or newer (the client needs it), and a shell (Linux, macOS or WSL).
- A fresh `my-heart` folder from
  [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/). From this folder:

  ```sh
  sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
  ```

  `start.sh` never overwrites an existing `heart.py`. If you already have a `my-heart` from earlier episodes, you can
  rate that one instead: your numbers then differ from the ones below, and that is the point of a rating.
- Port 43278 free.

## Steps

**1. Start your program.** In one terminal:

```sh
cd ~/my-heart
python3 heart.py
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

**2. Rate it.** In a second terminal, from this folder. The report has a line for each of the 404 tests, so it goes
into `rating.txt`; the full report, as JSON, goes into `report.json`.

```sh
python3 ../../../heart-rating/client/heart_rating.py http://127.0.0.1:43278 \
  --metrics ../../../heart-rating/metrics/heart-metrics.json --json report.json > rating.txt
grep -A1 '^  FAIL' rating.txt
tail -n 6 rating.txt
```

```text
  FAIL  should   P4-CACHE                   The Card carries an ETag
                                            -> header etag missing
  11 passed, 1 failed, 219 not tested, 173 not applicable
  required tests run: 4%
  cap: Some required tests were not run, so the rating is provisional.

  HEART-Rating: 8.9 / 10  Good (provisional)
```

**3. See how the number was made, and quote it.**

```sh
python3 quote.py report.json
```

```text
requirement  weight  passed  failed
critical          5       0       0
must              3      10       0
should            1       1       1
may             0.5       0       0
weight passed 31, weight run 32
score = 10 x 31 / 32 = 9.69
cap: Some required tests were not run, so the rating is provisional.
rating: 8.9, Good, provisional

Quote it as:
  HEART-Rating 8.9, Good, provisional (metrics 2026.12.12; 12 measured, 0 attested)
```

> These outputs come from a real run. That run used a test port, so its `listening` line showed that port; on the
> default you see 43278, as above.

## What to notice

- **The score is 9.69, but the rating is 8.9.** Only the 12 tests that were run count: 10 must tests passed (30) and
  one should test passed (1), out of 32. The 219 tests not run and the 173 that do not apply are left out of both sums.
  Then the cap applies: critical and must tests were **not run** (the hands-on ones), so the rating can be at most 8.9,
  and it is marked *provisional*.
- **Rounded down.** The client never rounds up: a score just under a band stays below it.
- **Good means "every required test that was run passed".** The one failure is a `should` test, `P4-CACHE` (the
  Card has no ETag). A should failure blocks nothing; in a Declaration it goes under *Known gaps*. The reference
  daemon and the starter templates in the episode failed the same test.
- **All 12 results are measured.** The test kit decided every one of them with no person's judgement (tests of kind
  `http` and `builtin`). No person recorded anything yet, so 0 are attested. `quote.py` counts the results a rating is
  built from, pass and fail, and marks each by its kind in the metrics file, as Part 9, Section 16 defines the two
  words.
- **The quote names the metrics version and both counts** (Part 9, HC 9.8.1(2)). A rating of 8.9 from other metrics,
  or built mostly from attested results, is a different statement.

## Stop and clean up

Press Ctrl+C in the first terminal (Python prints a `KeyboardInterrupt` traceback: that is normal). Then, in this
folder:

```sh
rm rating.txt report.json
```

**Keep `~/my-heart`**: Example 2 and later episodes build on it.
