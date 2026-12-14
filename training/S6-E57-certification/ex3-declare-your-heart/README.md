# Example 3: declare your own HEART, honestly

**What it shows.** In the episode ([S6-E57: Certification: A Claim Anyone Can Check](../)), a maker tests, then
publishes a short Declaration: the claim, the trust level, the counts, how many results were *measured* by the test
kit and how many *attested* by hand, the rating with its metrics version, the known gaps, and the SHA-256 of the full
results file, so a changed file shows. And one rule sits behind all of it: **you may claim only what you have passed.**

Here you rate a fresh `my-heart` with the HEART-Rating client,
[`heart_rating.py`](../../../heart-rating/client/heart_rating.py), and [`declare.py`](declare.py) turns its report
into a draft Declaration in the shape of
[Part 9, Section 7.2](../../../specification_heartcortex/Version1/HEART-Part-9-Testing-and-Certification-1.0.md),
says whether the claim may be made yet, and checks a Declaration against its results file.

`declare.py` is a teaching sketch, not the official test kit, and it does not sign: a real Declaration is signed with
the identity key of the unit tested, as a detached JWS, which needs a cryptography library.

## Prerequisites

- Python 3.9 or newer (the client needs it), and a shell (Linux, macOS or WSL).
- A fresh `my-heart` folder from
  [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/). From this folder:

  ```sh
  sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
  ```

  `start.sh` never overwrites an existing `heart.py`. If your `my-heart` has changed in earlier episodes, your
  numbers differ from the ones below, and your Declaration should say so.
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

**2. Test it.** In a second terminal, from this folder. The full report, as JSON, is your results file:

```sh
python3 ../../../heart-rating/client/heart_rating.py http://127.0.0.1:43278 \
  --metrics ../../../heart-rating/metrics/heart-metrics.json --json report.json > rating.txt
grep 'HEART-Rating:' rating.txt
```

```text
  HEART-Rating: 8.9 / 10  Good (provisional)
```

**3. Write the draft Declaration.** Leave your program running: `declare.py` reads its public Card for the product and
the claim.

```sh
python3 declare.py report.json > declaration.txt
cat declaration.txt
```

```text
HEART DECLARATION (draft, not signed)

Product:       My HEART 0.1.0
System ID:     org.example.my-heart
Claim:         HEART Basic · A1
Trust level:   Self-tested
Date:          2026-12-14
Metrics:       2026.12.12 (404 tests)
Results:       11 passed, 1 failed, 173 not applicable, 219 not tested
               Measured by the test kit: 12 (11 passed, 1 failed)
               Attested by hand: 0 (0 passed, 0 failed)
HEART-Rating:  8.9 Good (provisional) (metrics 2026.12.12; 12 measured, 0 attested)
Known gaps:    P4-CACHE: The Card carries an ETag (should)
Full results:  report.json
Results hash:  SHA-256:ce36623e34d9a7a90b9e51eea750f7b32bf086d9afecf64ec7fb83a2635f2c8d

May the claim "HEART Basic · A1" be made?  Not yet:
  - 218 critical or must tests that apply are not tested (HC 9.8(1))
```

Your date and your hash differ: the report records the time of the test, so every run gives a new results file.

**4. Check it, then change one result and check again.** A buyer recomputes the hash of the published results file:

```sh
python3 declare.py --check declaration.txt report.json
sed 's/"fail"/"pass"/' report.json > edited.json
python3 declare.py --check declaration.txt edited.json
```

```text
stated  SHA-256:ce36623e34d9a7a90b9e51eea750f7b32bf086d9afecf64ec7fb83a2635f2c8d
actual  SHA-256:ce36623e34d9a7a90b9e51eea750f7b32bf086d9afecf64ec7fb83a2635f2c8d
match: this is the results file the Declaration was made from
stated  SHA-256:ce36623e34d9a7a90b9e51eea750f7b32bf086d9afecf64ec7fb83a2635f2c8d
actual  SHA-256:2702fa7cb9a8e72f9c978f5b32fb072c6431a20a3c9ee4ce790873d686de8f84
MISMATCH: not the results file the Declaration names
```

> These outputs come from a real run. That run used a test port, so its `listening` line showed that port, and its
> hashes are of a report that names that port; on the default you see 43278, and hashes of your own.

## What to notice

- **The Declaration has the shape of the standard's example**: claim, trust level, counts, measured and attested,
  the rating quoted with its metrics version and both counts, known gaps, and the results hash. Compare it with the
  CoolAir Declaration in Part 9, Section 7.2.
- **The one failure is a known gap.** `P4-CACHE` is a `should` test, so it does not block the claim: it goes under
  *Known gaps*, as the CoolAir Declaration lists the same test.
- **But the claim may not be made yet.** 218 critical or must tests that apply were not run: they are the hands-on
  tests, which a person records with evidence. A piece of a claim with such a test *not tested* may not be claimed
  (HC 9.8(1)), and the rating stays at 8.9, *provisional*. You may claim only what you have passed.
- **Turning the fail into a pass shows.** The edited file no longer matches the hash the Declaration states, so
  nobody can quietly improve a result after publishing. A real Declaration is also signed, so changing the hash line
  shows too; and it is never edited: a correction is a new Declaration, with the old one marked *superseded*.

## Stop and clean up

Press Ctrl+C in the first terminal (Python prints a `KeyboardInterrupt` traceback: that is normal). Then, in this
folder:

```sh
rm rating.txt report.json declaration.txt edited.json
```

**Keep `~/my-heart`**: later episodes build on it.
