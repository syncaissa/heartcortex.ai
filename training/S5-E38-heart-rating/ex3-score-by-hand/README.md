# Example 3: do the rating's arithmetic yourself

**What it shows.** In the episode ([S5-E38: The HEART-Rating](../)), Part 9's own example: a product runs 20 tests,
4 critical, 12 must and 4 should, and passes everything except one should test. That is 59 out of 60, times 10: 9.83,
rounded down to **9.8, Excellent**. Had it also failed one critical test, its score would still be about 9, but it
would be **non-conforming**, with no rating at all.

[`score.py`](score.py) takes counts of results, builds made-up tests with those results, and calls `rate()` from the
HEART-Rating client, [`heart_rating.py`](../../../heart-rating/client/heart_rating.py), with the weights, caps and
bands of the real metrics file. So the number is exactly what the client would print.

## Prerequisites

- Python 3.9 or newer. No server is started.

## Steps

Each argument is `REQUIREMENT=PASSED/FAILED/NOT_RUN` (the last two may be left out). Tests that do not apply are
simply left out, as in the formula.

**1. Part 9's twenty-test example.** From this folder:

```sh
python3 score.py critical=4 must=12 should=3/1
```

```text
weight passed: 4x5 + 12x3 + 3x1
weight run:    4x5 + 12x3 + 4x1
score: 9.83
HEART-Rating: 9.8  Excellent   (metrics 2026.12.12)
```

**2. The same product, with one critical test failed.**

```sh
python3 score.py critical=3/1 must=12 should=3/1
```

```text
weight passed: 3x5 + 12x3 + 3x1
weight run:    4x5 + 12x3 + 4x1
score: 9.00
cap: A critical test failed: the product is non-conforming and gets no rating number (Part 9, Section 8.1).
HEART-Rating: no rating  Non-conforming
```

**3. One must test failed instead.**

```sh
python3 score.py critical=4 must=11/1 should=3/1
```

```text
weight passed: 4x5 + 11x3 + 3x1
weight run:    4x5 + 12x3 + 4x1
score: 9.33
cap: A required (MUST) test failed.
HEART-Rating: 6.9  Fair   (metrics 2026.12.12)
```

**4. Check your homework.** The episode's homework: a product passes all 8 of its critical tests and the 15 must
tests that were run; 5 more must tests were not run; and it fails one of its 6 should tests. Work out the score and
the rating on paper first, then check it with `score.py`, writing the not-run tests as the third number.

## What to notice

- **9.83 becomes 9.8, not 9.9.** The rating is always rounded down to one decimal.
- **A score of 9.00 and no rating.** The critical rule is not a cap on the number: it removes the number. Without
  it, a product could fail the one test that puts people or data at risk and still score about 9.
- **A score of 9.33 and a rating of 6.9.** One failed must test outweighs everything else that passed: the rating
  can no longer say "every required test passed".
- **Tests not run count in neither sum**, but a critical or must test not run caps the rating at 8.9 and marks it
  *provisional* (your homework shows it).

## Clean up

Nothing to clean up: `score.py` writes no files.
