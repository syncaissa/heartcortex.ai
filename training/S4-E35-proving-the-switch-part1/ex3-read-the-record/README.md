# Example 3: read the proof record yourself

**What it shows.** The episode quotes numbers: 123 configurations, 5,246 obligations, 482 theorems. You don't have to
take them on trust, and you don't need the proof tools to check what was recorded. Every full run writes one line
per check into [`heart-core-rs/formal/results/`](../../../heart-core-rs/formal/results/): `check-<date>.txt` from
TLC (`check.sh`) and `prove-<date>.txt` from TLAPS, Lean, Isabelle, Rocq and Kani (`prove.sh`).
[`tally.py`](tally.py) reads the newest of each and adds them up. Then you search the proof files for unfinished
proofs.

Episode: [S4-E35, Proving the Switch, Part 1](../README.md).

## Prerequisites

- Python 3.8 or newer, `grep` and `wc`.
- The repository cloned; you run everything from this folder.

## Steps

**1. Count the run of record.**

```sh
python3 tally.py
```

```text
TLC run of record: check-2026-11-30.txt
  22 models, 123 configurations, 0 not as expected
  34 designs pass, 89 mutations fail with a counterexample
  largest: Lift-Quorum, 3,012,418 distinct states
  device cap: Design 34,776; PerSigner 189; RingInRAM 276; WallClock 486; CountsOwner 264; UnloggedPerSigner 68
Proof run of record: prove-2026-11-30.txt
  TLAPS: 22 models, 5,246 obligations, all proved; 86 one-rule-off proofs, all fail as they must
  tlaps ToolCheck: All 7 obligations proved, every Zenon proof checked by Isabelle
  …
  tlaps DeviceCap_Proofs: All 203 obligations proved, every Zenon proof checked by Isabelle
  lean HeartProofs: 482 theorems checked, no sorry
  lean axioms: 80 theorems use only propext, Classical.choice, Quot.sound
  lean vectors: 1296/1296 passed, kill-switch vectors
  isabelle HEART_Proofs: 169 lemmas and theorems checked
  rocq Sannata: 161 theorems checked, none admitted, closed under the global context
  rocq ToolCheck: 2 theorems checked, none admitted
  lines not ok: 0
```

**2. Measure the three readings of the main result.** The same result, proved again in Isabelle and in Rocq, each
from its own model:

```sh
wc -l ../../../heart-core-rs/formal/proofs/isabelle/Sannata.thy ../../../heart-core-rs/formal/proofs/rocq/Sannata.v
```

```text
  3788 ../../../heart-core-rs/formal/proofs/isabelle/Sannata.thy
  3977 ../../../heart-core-rs/formal/proofs/rocq/Sannata.v
  7765 total
```

**3. Look for unfinished proofs.** Each proof assistant has a word that skips a proof: `sorry` in Lean and Isabelle,
`Admitted` or `admit` in Rocq, `oops` in Isabelle. And a new `axiom` in Lean would be assumed, not proved. Count
them:

```sh
grep -rw sorry ../../../heart-core-rs/formal/proofs/lean --include=*.lean | wc -l
grep -rwE "^\s*axiom" ../../../heart-core-rs/formal/proofs/lean --include=*.lean | wc -l
grep -rwE "Admitted|admit" ../../../heart-core-rs/formal/proofs/rocq | wc -l
grep -rwE "sorry|oops" ../../../heart-core-rs/formal/proofs/isabelle | wc -l
```

```text
0
0
0
0
```

## What to notice

- **Designs pass, mutations fail, and nothing else.** 34 + 89 = 123, and `0 not as expected`. A mutation that
  passed would be reported as `WRONG`.
- **"Proved" has a scope.** The 5,246 TLAPS obligations are safety, for any size the model allows. Liveness is
  checked by TLC only, in its small worlds.
- **Trust the kernel, the statement and the model.** The Lean line says which axioms the 80 main results rest on:
  only Lean's three standard ones, and no axiom specific to HEART. A search finds no skipped proof in any of the
  three proof assistants.
- **The Lean model runs.** Because it is executable, it is tested like any implementation: 1,296 of 1,296 shared
  kill-switch vectors.
- **Separate readings, not independent teams.** Three proof assistants, each with its own model, all written
  within this project: a misreading their authors shared would pass all three.
- The search in step 3 only counts words. The proof tools themselves are what check every step; rerunning them
  needs the tools in [`proofs/install-tools.sh`](../../../heart-core-rs/formal/proofs/install-tools.sh), a large
  install.

## Clean up

Nothing to clean up: this example only reads files.
