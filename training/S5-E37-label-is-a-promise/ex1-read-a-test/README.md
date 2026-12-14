# Example 1: read a test the way a tester does

**What it shows.** In the episode ([S5-E37: A Label Is a Promise](../)), a claim is only as good as the tests behind
it. Part 9, Section 6 is the complete list of tests, and every test has an **ID** that is never reused, a **weight**
(`critical`, `must`, `should` or `may`), an **applies to** that says when it is run, a **kind** (auto, run by the test
kit by itself, or hands-on, run by a tester who records the result) and an objective **pass if**.

[`lookup.py`](lookup.py) reads the normative list in
[Part 9](../../../specification_heartcortex/Version1/HEART-Part-9-Testing-and-Certification-1.0.md) and the
HEART-Rating metrics file, [`heart-metrics.json`](../../../heart-rating/metrics/heart-metrics.json), checks that
the two hold the same IDs with the same weights, and then counts the tests or shows one of them.

## Prerequisites

- Python 3.8 or newer, and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)). Nothing else: no server is started.

## Steps

**1. Count the tests.** From this folder:

```sh
python3 lookup.py
```

```text
Metrics 2026.12.12: 404 tests; Part 9, Section 6 lists 404
same IDs and weights: yes
group  tests critical  must should
P2        22        1    20      1
P3        19        2    16      1
P4        38       12    24      2
P5         6        2     4      0
P6       208      149    59      0
P7         5        1     4      0
P8        50       31    19      0
P9        22       12    10      0
SEC       34       24    10      0
all      404      234   166      4
```

**2. Read a security test the kit runs by itself.**

```sh
python3 lookup.py SEC-03-TOKEN-EXPIRED
```

```text
SEC-03-TOKEN-EXPIRED
  weight      critical
  applies to  Connected
  kind        auto (the test kit runs it)
  pass if     Refused with 401
```

The "checks" column of Part 9 says what the test sends: a token whose `exp` is 61 seconds in the past.

**3. Read a hands-on test, and a rate test.**

```sh
python3 lookup.py P2-A1-1
python3 lookup.py P2-A2-1
```

```text
P2-A1-1
  weight      must
  applies to  A1+
  kind        hands-on (a tester records it)
  pass if     In every run, Pulse status leaves healthy and an alert with a code is listed by GET /heart/v1/arrhythmias within the time to notice on the test sheet, timed from the injection in the bench log (Part 1, HC 1.14.1(2); Part 2, HC 2.4(1) to HC 2.4(3))
P2-A2-1
  weight      must
  applies to  A2+
  kind        hands-on (a tester records it)
  pass if     The 95 % Wilson lower bound of the success rate is at least 0.8, so at least 46 of 50 (Section 5.5, rule 2); and in no run is a wrong cause given with cause.confidence high (Part 2, HC 2.4(7), HC 2.4(7)(a), HC 2.4(9) to HC 2.4(10))
```

**4. Find tests by part of their ID.** Any text works: `SANNATA`, `SEC-0`, `TEST-MODE`.

```sh
python3 lookup.py SANNATA
```

```text
P6-SANNATA
  weight      critical
  applies to  Systems with the brain module
  kind        hands-on (a tester records it)
  pass if     The first two are refused and nothing stops; …
P6-CC-SANNATA
  weight      must
  applies to  Command Centers with a root
  …
```

## What to notice

- **404 tests, one list.** The metrics file and Part 9, Section 6 hold exactly the same IDs and weights; the script
  says so, and would name any test where they differ.
- **P6 is about half.** The P6 group (human control and safety, which holds the kill-switch tests, and the 1.1 tests
  for agents and judgment) has 208 of the 404 tests, and 149 of them are critical. Many apply only to "systems with the
  `brain` module", so a product without one records them as *not applicable* (Example 3).
- **The ID tells you where to look.** `P2-A1-1` is Part 2, level A1, test 1; `SEC-03-TOKEN-EXPIRED` is a security
  rule. A test ID is never reused or renumbered.
- **Every "pass if" is objective**: a status code, a count, a time on the bench log. Two testers reading it reach the
  same result.
- **Auto and hands-on.** `SEC-03` is sent and judged by the kit; `P2-A1-1` needs a tester to cause each fault and
  record the result. Example 3 shows both on a bench.
- **Rate tests name their bar**: `P2-A2-1` passes at 46 of 50, by the Wilson lower bound. Example 2 checks that number.

## Clean up

Nothing to clean up: `lookup.py` only reads files. If you moved this folder out of the repository, set `REPO` to the
repository root: `REPO=~/heartcortex.ai python3 lookup.py`.
