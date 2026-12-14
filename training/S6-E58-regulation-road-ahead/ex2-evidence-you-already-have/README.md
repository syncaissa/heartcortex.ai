# Example 2: evidence you already have, and a gap you don't fill

**What it shows.** In the episode ([S6-E58: Regulation and the Road Ahead](../)), the thermostat maker first
*reuses the evidence* HEART gives, then *fills the gaps* HEART leaves. Here you do both for your own program, on one
law: the EU AI Act.

The Crosswalk row for Article 13, transparency, says HEART *supports* it through the Card, the Autonomy Level and the
Declaration, and names three tests. You look one of them up in Part 9, run it on your own `my-heart` Card with
[`card_check.py`](card_check.py), and then read the row for Article 10, training data, where there is nothing to run.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- A fresh `my-heart` folder from
  [S1-E05 Example 1](../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/). From this folder:

  ```sh
  sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
  ```

- Port 43278 free.
- [`crosswalk.py`](../ex1-count-the-crosswalk/crosswalk.py) from Example 1 (it is in the repository; no need to
  run Example 1 first).

## Steps

**1. Read the row.** From this folder, keep the path to `crosswalk.py` in a variable, then ask for the row:

```sh
CW=../ex1-count-the-crosswalk/crosswalk.py
python3 $CW row "Art. 13."
```

```text
[2. EU AI Act (Regulation (EU) 2024/1689)]
  Clause:     Art. 13. Transparency to deployers: characteristics, capabilities, limitations and accuracy, in instructions for use
  Rules:      Card (Part 3, Section 3.1); Autonomy Level and areas (Part 2); Declaration with known gaps and the measured and attested split (Part 9, Section 7)
  Tests:      P3-CARD, P2-AUTONOMY-DECLARED, P9-DECLARATION
  Coverage:   supports
  Note:       The Declaration can be part of the instructions for use; it does not replace them
```

**2. Look the test up in Part 9.**

```sh
grep -F '| `P2-AUTONOMY-DECLARED`' ../../../specification_heartcortex/Version1/HEART-Part-9-Testing-and-Certification-1.0.md
```

```text
| `P2-AUTONOMY-DECLARED` | must | All | Auto. The public Card | `autonomy.level` is an integer from 1 to 5 (Part 2, HC 2.5(18), HC 2.5(19); Part 9, HC 9.2(3)) |
```

A `must` test, for every product, checked automatically on the public Card.

**3. Start your HEART.** In a second terminal:

```sh
cd ~/my-heart
python3 heart.py
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

Leave it running.

**4. Run the test on your own Card.** Back in the first terminal:

```sh
python3 card_check.py
```

```text
P2-AUTONOMY-DECLARED  autonomy.level = 1  pass
P3-CARD (by hand)     featureSet = 'basic', modules = [], autonomy.level = 1
                      the Card says: HEART Basic · A1 (not yet a claim)
```

**5. Now the gap.**

```sh
python3 $CW row "Art. 10."
```

```text
[2. EU AI Act (Regulation (EU) 2024/1689)]
  Clause:     Art. 10. Data and data governance for training, validation and test data
  Rules:      None
  Tests:      None
  Coverage:   gap
  Note:       The Valve (Part 5) governs data sent at run time, not training data. An AI bill of materials gives a summary of training data sources (HEART Model Lifecycle 1.1, Section 7.1); that is documentation, not data governance
```

> Recorded on a test port: `card_check.py http://127.0.0.1:<port>` and the `listening` line showed that port. With
> the default you see 43278, as above; everything else is the same.

## What to notice

- **From a law to a test to your product, in three commands.** The row names the test; Part 9 says what it checks;
  your own HEART passes it. That is what *reuse the evidence* means.
- **`supports`, not `covers`.** The Card is part of what Article 13 asks for. The instructions for use, and the
  accuracy of your product's AI, are still yours to write.
- **`P3-CARD` is a test by hand.** The script prints what your Card states; whether that matches what your program
  really does is for a person to judge, and a Declaration records it as *attested*, not *measured*.
- **The Card is not a claim.** A claim needs a result for every test of each piece it names, and a Declaration.
  Only then may it say, for example, "HEART Basic · A1 · self-tested".
- **The gap has nothing to run.** No HEART rule, no test: training data is met with your own data governance.
  Never write that HEART conformance means conformity with the AI Act.

## Stop and clean up

Press Ctrl+C in the second terminal (a `KeyboardInterrupt` traceback is normal). Keep `~/my-heart`: Example 3
uses it.
