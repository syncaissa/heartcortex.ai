# Example 2: the evidence in layers, from the recorded round

**What it shows.** In the episode ([S5-E43: The Reference Implementation, Part 2](../)), the evidence for the
reference Core is arranged in five layers, from the cheapest to the strongest: 651 workspace tests, 1,281 of 1,296
shared vectors, 83 + 26 + 89 end-to-end tests, model checking and proofs, and the AI red team. These numbers come
from the release round of Core 0.12.0, and the repository keeps the full output of that round.

[`layers.py`](layers.py) reads those logs and adds up each layer itself, so you can see where every number comes
from. With `--first` it also shows what did not pass on the first try, because the records keep that too.

## Prerequisites

- Python 3.8 or newer (standard library only), on Linux, macOS or WSL.
- The repository cloned (see [the training README](../../README.md)). No Rust toolchain is needed: the script only
  reads files in [`test-results/rel0120-pod/`](../../../test-results/rel0120-pod/) and
  [`heart-core-rs/formal/results/`](../../../heart-core-rs/formal/results/).

## Steps

Run every command from this folder.

**1. The five layers.**

```sh
python3 layers.py
```

```text
HEART Core 0.12.0, release round of 29-30 November 2026 (test-results/rel0120-pod/)

1  workspace tests    651 passed, 0 failed
2  shared vectors     1281/1296 passed, 0 failed, 15 for a smaller store than the Core's
3  end to end         suite                 debug   release
                     run.py (the daemon)   83/83   82/83
                     gateway.py            26/26   26/26
                     brain.py              8/8     8/8
                     warden.py             14/14   14/14
                     governance.py         8/8     8/8
                     killswitch.py         9/9     9/9
                     sannata.py            15/18   18/18
                     authority.py          7/7     7/7
                     safety.py             6/6     6/6
                     mission.py            6/6     6/6
                     machine.py            6/6     5/6, rerun 6/6
                     profile.py            7/7     7/7
                     best of each: 83 + 26 + 89
4  model checking     check.sh  123 ok, 0 WRONG
   and proofs         prove.sh  145 ok, 0 WRONG
5  AI red team        21 result folders in redteam/results/ (Episodes 39 to 41)
```

Layer 1 adds up every `test result` line of the round's `cargo test --workspace`. Layer 2 is the line the Rust
vector test printed. Layer 3 reads the last `N/M passed` line of every suite, once against the debug daemon and once
against the release daemon. The 89 is the ten suites after the daemon and the Gateway: 8 + 14 + 8 + 9 + 18 + 7 + 6 +
6 + 6 + 7.

**2. What did not pass on the first try.**

```sh
python3 layers.py --first
```

```text
…
Not passing on the first try (run-all/SUMMARY.txt, Core group):
  cargo-test  FAIL  (264s, exit 101)  650 passed, 1 failed
  e2e-sannata  FAIL  (41s, exit 1)  15/18 passed
The causes, and every rerun, are in TEST-RESULTS.md ("Reruns and their causes")
and in test-results/rel0120-pod/V-REPORT.txt ("FAILURES AND CAUSES").
```

**3. Read the causes.** The round's own report names each one:

```sh
grep -n "^  [0-9]\. " ../../../test-results/rel0120-pod/V-REPORT.txt | cut -c1-110
```

```text
38:  1. cargo-test (run-all) 650 passed, 1 failed: doctest crates/heart-core/src/lib.rs (line 9) "Couldn't run
41:  2. templates, full-starter, template-brain, vectors-esp32 (run-all): PermissionError running ./heart from
43:  3. sim-thermostatSimulator 30/31 (run-all): "no temperature, occupancy or schedule reaches the site: foun
47:  4. rating 16/17 (run-all and rerun; also fails on Cloud9): heart-rating/test/part9.test.mjs "metrics and
53:  5. sim-greenhouseSimulator 67/68 (run-all and rerun, both on the pod; 71/71 on Cloud9): "brain: the scena
58:  6. conf-rel-run 82/83 (release heartd, twice; debug heartd 83/83): "Unix socket serves the same API" (con
62:  7. conf-rel-machine 5/6 once (P4-RECORDER-FREEZE: only 1 freeze record seen, expected >= 2); rerun 6/6, d
64:  8. e2e-sannata vs DEBUG heartd on the pod: 15/18 in 8 of 12 runs (run-all 22:09, 23:16, 23:19, 23:21, 01:
```

Open [`V-REPORT.txt`](../../../test-results/rel0120-pod/V-REPORT.txt) and read items 1, 6, 7 and 8 in full, then
"Reruns and their causes" in [`TEST-RESULTS.md`](../../../TEST-RESULTS.md): the doctest could not run on that
machine; the release `run.py` failure was a test that read a Unix socket's reply with one read; for the Sannata
failure, which the report on the day could not yet explain, `TEST-RESULTS.md` gives the cause found afterwards: the
test dated a step proof an hour ahead of the device's clock. Each was rerun, after a fix to the test where one was needed, and no Core code changed
after the round.

## What to notice

- **Each layer is a file you can count.** No number on the slide is a summary you have to trust: the script
  recomputes all of them from the raw logs.
- **Lower layers are fewer, costlier and stronger.** Hundreds of quick unit tests at the top; a few hundred
  end-to-end tests that start the real binary; proofs about models of the design; and a red team of real models
  against the real code.
- **"All pass" has a history.** The round kept its failures: a doctest that could not run, a test bug, a timing
  margin. The 83 + 26 + 89 are each suite's best result in that round, debug or release, and the report says why
  each other one failed. A record that hides its reruns would be worth less.
- **The conditions matter.** One 8-core Linux cloud machine, a simulated Modbus device and a mock Reasoning
  Gateway. None of this ran on physical hardware.

## Clean up

Nothing to clean up: the script only reads the repository.
