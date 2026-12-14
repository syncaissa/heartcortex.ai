# Example 3: read the proof record, and climb the six rungs

**What it shows.** You can run every check yourself with two scripts, `check.sh` (the TLC model checks) and
`prove.sh` (every proof, Kani's included). But the proof tools take about an hour and 15 GB to install, and the
full run about two hours on 8 cores. So the project keeps the output of its run of record in
[`heart-core-rs/formal/results/`](../../../heart-core-rs/formal/results/), and this example reads it with nothing
but `grep` and Python:

- how to read the output: `ok` means "as expected", `WRONG` means "not as expected", even when a proof failed;
- what Kani actually proves about the Rust code, and the two substitutions it states;
- the episode's greenhouse question, followed up all six rungs with [`ladder.py`](ladder.py), which ends by running
  the greenhouse's own judge on the shared vectors, live.

Episode: [S4-E36, Proving the Switch, Part 2: Kani and the Bridge to Code](../README.md).

## Prerequisites

- Python 3.8 or newer and `grep`, on Linux, macOS or WSL. No port and no network: nothing is started.
- The repository cloned (see [the training README](../../README.md)). `ladder.py` finds it three folders up; set
  `REPO` to the repository root if you moved it.
- Nothing to install: no TLA+, Lean, Isabelle, Rocq or Kani. To run them for real, see
  [`proofs/README.md`](../../../heart-core-rs/formal/proofs/README.md).

## Steps

**1. Count `ok` and `WRONG`.** From this folder (`training/S4-E36-proving-the-switch-part2/ex3-read-the-proof-record`):

```sh
F=../../../heart-core-rs/formal
grep -c '^ok' $F/results/check-2026-11-30.txt $F/results/prove-2026-11-30.txt
grep -c '^WRONG' $F/results/check-2026-11-30.txt $F/results/prove-2026-11-30.txt
grep -E '^ok +tlaps (ToolCheck_Broken|ZenonBug)' $F/results/prove-2026-11-30.txt
```

```text
../../../heart-core-rs/formal/results/check-2026-11-30.txt:123
../../../heart-core-rs/formal/results/prove-2026-11-30.txt:145
../../../heart-core-rs/formal/results/check-2026-11-30.txt:0
../../../heart-core-rs/formal/results/prove-2026-11-30.txt:0
ok    tlaps ToolCheck_Broken: 1/1 obligation failed (at LeaseKeepsCuts (line 9)) (6 s)
ok    tlaps ZenonBug: Isabelle rejected a Zenon proof (1 s)
```

**2. What Kani proves about the code.** List the seven harnesses on the Core's `switch.rs`, read the shortest one,
and find the two substitutions:

```sh
grep -A3 'kani::proof\]' $F/proofs/kani/switch/src/lib.rs | grep -o 'fn [a-z_0-9]*'
grep -B2 -A4 'fn bucket_below_10000' $F/proofs/kani/switch/src/lib.rs
grep -n 'force-soft' $F/proofs/kani/switch/Cargo.toml
grep -n 'kani::stub' $F/proofs/kani/switch/src/lib.rs
grep '^ok *kani' $F/results/prove-2026-11-30.txt
```

```text
fn ring_window_arithmetic
fn bucket_below_10000
fn hold_timer
fn freshness_exact
fn drill_window
fn merkle_path_length
fn passkey_key_dispatch
/// A broad cut's bucket (rule 9.8) is below 10,000, for every signer key.
#[kani::proof]
fn bucket_below_10000() {
    let key: [u8; 32] = kani::any();
    assert!(bucket(&key, "00000000-0000-4000-8000-000000000000", "com.acme.greenhouse") < 10_000);
}

11:sha2 = { version = "0.10", default-features = false, features = ["force-soft"] }
183:#[kani::stub(heart_core::switch::node_hash, any_node)]
ok    kani toolcheck: 2 successfully verified harnesses, 0 failures (1 s)
ok    kani switch: 7 successfully verified harnesses, 0 failures (735 s)
```

**3. The greenhouse question, rung by rung.** About 10 seconds (the last rung runs live):

```sh
python3 ladder.py
```

```text
The run of record (check-2026-11-30.txt, prove-2026-11-30.txt)
  check.sh: 123 lines, 123 ok, 0 WRONG (89 of the ok lines are failures that were expected)
  prove.sh: 145 lines, 145 ok, 0 WRONG (88 of the ok lines are failures that were expected)

1. The rule
     HC 14.7.4(40): Cuts from others are capped on each system. A system shall obey at most 4 cuts in any 24 hours, 10 in any 30 days and 40 in any 365 days from all signers together other than its owner, the root key and the system itself (its own cuts and its Warden's)
2. Every order, small world (TLC; about models)
     ok DeviceCap-Design: all properties hold (34776 distinct states)
     ok DeviceCap-PerSigner: Invariant DeviceCapped is violated. (189 distinct states)
     … and 4 more lines like it
3. Every size (TLAPS; about models)
     ok tlaps DeviceCap_Proofs: All 203 obligations proved, every Zenon proof checked by Isabelle (5 s)
     ok tlaps DeviceCap_Proofs without PerSigner: 1/203 obligations failed (at StepInv <4>1 (line 142)) (39 s)
     … and 4 more lines like it
4. The switch's own model (Lean, Isabelle, Rocq; about models)
     ok sannata part 6 (per device: 4 cuts from others a day, 10 in 30 days, 40 in a year): Lean sannata_part6; Isabelle part6_holds; Rocq sannata_bounded_harm part 6 (0 s)
5. The code (Kani, on the Rust source as written, bounded)
     ok kani switch: 7 successfully verified harnesses, 0 failures (735 s)
     its 7 harnesses: ring_window_arithmetic, bucket_below_10000, hold_timer, freshness_exact, drill_window, merkle_path_length, passkey_key_dispatch
6. The product (the greenhouse's own code, on the cases tested)
     greenhouse judge: 1296 vectors: 646 applicable, 646 passed, 0 failed; 650 not applicable (exit 0)
```

`python3 ladder.py --no-run` reads only the records and skips the live run of rung 6.

> These outputs come from a real run. The record files are fixed, so yours are the same.

## What to notice

- **Every line says `ok`, and about two in three of them are failures.** `ToolCheck_Broken` must fail, the Zenon bug
  must be caught, and every mutation (`DeviceCap-PerSigner`, `DeviceCap_Proofs without PerSigner`, …) must fail
  where its rule is needed. `ok` means "as expected"; `WRONG` would mean "not as expected", and there are none.
- **Kani is narrow, and about the code.** Each harness is about `heart-core` as written, within its bound, with
  two stated substitutions: SHA-256 as plain Rust (`force-soft`), and in the Merkle harness the node hash replaced
  by any value (`kani::stub`). Kani checks its own build of that source, not the shipped binary.
- **The bucket harness fixes two inputs.** It is "any value" only for the signer key; the cut ID and the device ID
  are fixed. That is the episode's homework.
- **Rungs 2 to 4 are about models.** Rung 5 is about the Rust ring, bounded. Rung 6 is the greenhouse's own code,
  on the 646 cases that apply to it, with the other 650 counted and explained. The owner may conclude that the rule
  holds in the models and the greenhouse behaves as it says on the cases tested, not that the greenhouse's code is
  proved.

## Clean up

Nothing to clean up: everything here only reads files, and `ladder.py` runs the greenhouse judge without writing
anything.
