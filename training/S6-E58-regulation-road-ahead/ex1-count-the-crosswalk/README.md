# Example 1: count the Crosswalk yourself

**What it shows.** In the episode ([S6-E58: Regulation and the Road Ahead](../)), the Regulatory Crosswalk is a map:
for each clause of a law, standard or framework, it names the HEART rules and Part 9 tests that give evidence toward
it, and one of three words. *Covers*: the whole intent of the clause, for the part of the product HEART governs.
*Supports*: a mechanism or part of the evidence. *Gap*: nothing useful, so the maker meets it elsewhere.

The book's figure of counts (EU AI Act 2 / 21 / 3, IEC 62443-4-2 0 / 29 / 2 and so on) comes from the Crosswalk's
"In one minute" table. [`crosswalk.py`](crosswalk.py) does not trust that table: it reads every row of every
section of
[`HEART-Regulatory-Crosswalk-1.0.md`](../../../specification_heartcortex/Version1/HEART-Regulatory-Crosswalk-1.0.md),
counts the coverage words itself, and compares.

It only reads one file. Nothing runs in the background and no port is used.

## Prerequisites

- Python 3.8 or newer, and a shell (Linux, macOS or WSL). Nothing to install.
- The repository cloned (see [the training README](../../README.md)).

## Steps

**1. Count every section.** From this folder:

```sh
python3 crosswalk.py
```

```text
Section                          covers supports  gap  summary
2. EU AI Act (Regulation (EU) 20      2       21    3  same
3. ISO/IEC 42001:2023, Annex A        0        7    5  same
4. NIST AI Risk Management Frame      1       12    2  same
5. IEC 62443-4-2 (component requ      0       29    2  same
6. ETSI EN 303 645 (cyber securi      3        9    2  same
7. EU Cyber Resilience Act (Regu      0       17    5  same
8. Functional safety: IEC 61508,      0        8    1  same
11. Medical devices                   0       10    3  same
12. Accessibility and children        0        3    0  same
13.1 OWASP Top 10 for Agentic Ap      2        8    0  same
13.2 OWASP Agentic Skills Top 10      3        7    0  same
13.3 NIST AI Agent Standards Ini      2        5    0  same
13.4 Singapore IMDA Model AI Gov      2        7    1  same
13.5 IETF Internet-Drafts on age      0        1    0  same
```

Fourteen framework sections. `same` means the rows add up to what the "In one minute" table says; a mismatch would
print `says c / s / g` instead.

**2. The EU AI Act: what HEART covers, and where it leaves gaps.**

```sh
python3 crosswalk.py rows "EU AI Act" covers
python3 crosswalk.py rows "EU AI Act" gap
```

```text
2. EU AI Act (Regulation (EU) 2024/1689)
  covers    Art. 14(4)(d). Decide not to use the output, or disregard, override or reverse it
  covers    Art. 14(4)(e). Intervene or interrupt through a stop button or a similar procedure that halts in
2. EU AI Act (Regulation (EU) 2024/1689)
  gap       Art. 10. Data and data governance for training, validation and test data
  gap       Art. 17. A quality management system
  gap       Art. 73. Report serious incidents to the market surveillance authorities
```

**3. One row in full**: the stop button, and the tests that give the evidence.

```sh
python3 crosswalk.py row "Art. 14(4)(e)"
```

```text
[2. EU AI Act (Regulation (EU) 2024/1689)]
  Clause:     Art. 14(4)(e). Intervene or interrupt through a stop button or a similar procedure that halts in a safe state
  Rules:      Stop (Part 6, Section 6); cutting the brain (Part 6, Section 6.2, and HEART Kill Switch 1.0); stop requests passed to the safety system (Part 6, Section 9.4)
  Tests:      P6-STOP, P6-STOP-ONE, P2-A3-4, P6-CUT-ANY, P6-STOP-PASS, P6-SAFE-CUT
  Coverage:   covers
  Note:       Stop ends automatic action at once; the machine's safe state is reached by its own controller (Part 6, Section 9). The hardware Warden is specified, not built
```

**4. Industrial cybersecurity: the two gaps, and the sentence to copy.**

```sh
python3 crosswalk.py rows "IEC 62443" gap
grep -o 'HEART has not been assessed[^.]*\.' ../../../specification_heartcortex/Version1/HEART-Regulatory-Crosswalk-1.0.md
```

```text
5. IEC 62443-4-2 (component requirements)
  gap       CR 3.2 Protection from malicious code
  gap       CR 3.14 Integrity of the boot process
HEART has not been assessed against any security level of IEC 62443, and claims none.
```

Try `rows "Cyber Resilience" gap` too: all five gaps are about handling vulnerabilities.

## What to notice

- **Mostly supports.** Of the EU AI Act's 26 rows, 21 are *supports*. HEART governs how an AI, other systems and
  people ask a device to act, and how the device reports on itself, and nothing else. That is the honest result, not
  a defect of the map.
- **Every row names its tests**, so a *covers* or *supports* is only as strong as the results of those tests, and
  the Declaration's trust level. Example 2 runs one of them.
- **A gap has no rules and no tests** (`None`, `None`). Article 10, training data, is one: the maker meets it
  elsewhere.
- **The counts are checkable.** The map's own summary agrees with its rows today. If an edit ever breaks that,
  this script shows it.
- **No row is conformity.** The file begins: *following HEART does not by itself give a presumption of conformity
  with any law.*

## Clean up

Nothing to clean up: the script only reads the Crosswalk.
