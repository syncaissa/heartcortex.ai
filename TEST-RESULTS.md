# HEART-CORTEX test results

**Latest full run:** 29–30 November 2026 (release round for HEART Core 0.12.0 with templates v1.2611.6; see its section for the reruns). Before that, 26 November 2026 (Core 0.11.1). A fresh 8-core Linux cloud machine (Ubuntu 22.04, x86-64), run as an ordinary user, not root; Rust 1.99.1, Node 26.13, Python 3.10.12, Go 1.27.4, gcc 11.4, libsodium 1.0.18.
**Versions tested:** HEART Core 0.12.0 (`heart-core-rs`, release round below), templates v1.2611.6, standard working draft 1; earlier rounds below tested Core 0.11.1, 0.11.0, 0.10.1, 0.10.0, 0.9.0, 0.8.0, 0.7.0 and 0.6.0.

How to run these tests yourself, step by step: [`TESTING.md`](TESTING.md). The full output of every suite is in [`test-results/logs/`](test-results/logs/).


## Release round for HEART Core 0.12.0 (29–30 November 2026)

Core 0.12.0 adds the Core 0.12 rules (protocol 3): fresh log proofs, logged Lifts, `reach`, approvals signed over the action (Ed25519 and P-256 passkeys), the policy proof, safety cuts, the refund of every drill ended by its salt, the scratch epoch, ten switch messages a minute from one source, the reference relay and named offline envelopes (see `heart-core-rs/CHANGELOG.md`). 1,296 shared vectors. Templates v1.2611.6: the brain's `signal` and `lift` routes take at most 10 requests a minute per client.

Everything was built and run from scratch on a fresh 8-core cloud machine as an ordinary user (29 November 21:30 to 30 November 01:45 UTC). Full output: [`test-results/rel0120-pod/`](test-results/rel0120-pod/) (`V-REPORT.txt` has every result and every rerun). On that machine `/dev/shm` could not run programs, so the suites that run a binary from their temporary folder were run again with it on disk; three timing-sensitive suites were run again too (below).

| Group | Suite | Result |
|---|---|---|
| HEART Core | `cargo fmt --check`, `cargo clippy --workspace --all-targets -- -D warnings` | **Clean, no warnings** |
| | `cargo test --workspace`, every test target | **651 passed, 0 failed** |
| | Builds: heartd, `thumbv7em-none-eabihf` (no_std), WebAssembly with `conformance/wasm.mjs` | **Build, pass** |
| | `cargo test -p heart-core --test vectors` | **1,281 / 1,296**, 0 failed (the 15 `capacity` vectors are not run by design) |
| | `prop_sannata` with 20,000 cases | **2 / 2** |
| End to end | `conformance/run.py` (daemon), Gateway, brain switch, Warden, control authority, hazardous commands, missions, machine modules, profiles, governance, hostile kill-switch suite, Sannata | **83 / 83, 26 / 26, 8 / 8, 14 / 14, 7 / 7, 6 / 6, 6 / 6, 6 / 6, 7 / 7, 8 / 8, 9 / 9, 18 / 18**, against both the debug and the release daemon |
| | Event traces, FROST self-test | **Pass** |
| Formal | `formal/check.sh` (TLC), from scratch | **123 / 123** configurations as expected, 22 models, 0 `WRONG` (`formal/results/check-2026-11-30.txt`) |
| | `formal/prove.sh`, every tool from scratch | **145 / 145** lines `ok`, 0 `WRONG`: TLAPS 5,246 obligations in 22 models and 86 one-rule-off variants failing; Lean 482 theorems, 80 on the three standard axioms, 1,296 / 1,296 vectors; Isabelle 169; Rocq 161; Kani 7 on `switch.rs` (`formal/results/prove-2026-11-30.txt`) |
| Specification | `tools/validate.py`, fuzzing, `trace_matrix.py --check`, recall | **Pass**: 299 rules, 274 with an executable test, 24 not executable, 0 not yet covered |
| | The second kill-switch implementation (`test_vectors.py`, `--selftest`; `vectors.py` regenerates `vectors.json` byte for byte) | **1,296 / 1,296** |
| Website, HEART Hub | site tests, Hub tests, Hub property test, Hub vectors, own Hub server | **27, 254, 2, 14, 9 / 9 passed, 0 failed** |
| Templates | `tools/test_templates.py`, Full starter, template brain | **Pass, 74 / 74, 71 / 71** |
| | Shared vectors: Python template, ESP32, greenhouse | **0 failures**: Python 445 (851 not applicable), ESP32 452 (844), greenhouse 646 (650), of 1,296 |
| Simulators | Birdhouse camera, dog collar, EV charger, online shop, pacemaker, 3D printer, pump station, thermostat, warehouse robot, Mars rover, greenhouse | **22, 33, 10, 51, 8, 9, 9, 31, 114, 78, 71** |
| Rating | `heart-rating` tests | **17 / 17** |

**Reruns and their causes.** (1) Doctest of `heart-core` and the template suites: the machine's `/dev/shm` cannot run programs; with the temporary folder on disk all pass. (2) Thermostat 30 / 31 when run between 23:00 and 23:59 UTC: the test looked for the schedule time `23:00` on the site and found a clock time; it now looks for the schedule as the simulator writes it (`23:00-06:00`), 31 / 31. (3) Greenhouse 67 / 68 on that machine: it waited 20 s for a renewal that came later; it now waits 60 s, 71 / 71. (4) `run.py` 82 / 83 against the release daemon: the test read the Unix socket's answer with one read and could get the head alone; it now reads the whole body, 83 / 83 three times. (5) Machine modules 5 / 6 once under load, 6 / 6 on the rerun. (6) Sannata 15 / 18 against the debug daemon in some runs: the test dated a step proof an hour ahead of the device's clock, which moved the device's trusted time ahead, so a log made "now" sat at the edge of the hour a proof stays fresh; the test now dates the cut's own log before its step proof, and 12 runs (8 debug, 4 release) all pass 18 / 18. (7) `heart-rating` 16 / 17: its metrics lacked 14 new Part 9 tests; added, 17 / 17. No Core code changed after the round; the fixes are in the tests and the rating metrics, and (2), (3), (4), (6) and (7) were rerun after the fixes on a 2-core machine.


## Release round for HEART Core 0.11.1 (26 November 2026)

Core 0.11.1 changes one rule from 0.11.0: the Command Center's pinned cut key is now certified for a `cut` with scope `all`, as API Standard 7.4 rule 16 and Command Center 1.0 §6.2 say (`switch.rs`, the Python reference `heart_switch.py` and the Lean model; 2 new shared vectors, 1,130 in all; 1 new Rust test). Templates stay v1.2611.5.

`./run-all-tests.sh` ran in one pass as an ordinary user on an 8-core cloud machine (26 November 00:43–02:05 UTC). That machine was deleted by the cloud provider before its logs were copied; what was read from it is in `test-results/rel0111-pod/NOTES.txt`. Every suite passed except nine timing suites, which timed out. The cause was the machine, not the code: its disk sometimes took up to 30 seconds to save a file (median 1 ms, local machine 3 ms flat), and `heartd` saves its state to disk on every change, so waits in the tests ran out. The 0.11.0 code failed the same suites in the same way on these machines. Four passed when run again one at a time (missions, governance, ESP32 Full starter, warehouse robot). The other five passed when run with their temporary files in memory (`TMPDIR=/dev/shm`, no code changed) on a 32 GB 8-core machine (`test-results/rel0111c-pod/shm-*.txt`, `run.log`):

| Group | Suite | Result |
|---|---|---|
| HEART Core | `cargo test`, every test target of the workspace | **628 passed, 0 failed** |
| | `cargo clippy --workspace --all-targets -- -D warnings`; heartd and WebAssembly builds | **No warnings; build** |
| | `cargo test -p heart-core --test vectors` | **1,115 / 1,130**, 0 failed (the 15 `capacity` vectors are not run by design) |
| End to end | `conformance/run.py`, Gateway, control authority, hazardous commands, machine modules, profiles, Sannata | **83 / 83, 26 / 26, 7 / 7, 6 / 6, 6 / 6, 7 / 7, 17 / 17** |
| | Missions, governance (rerun one at a time) | **Pass** |
| | Brain switch, Warden, hostile kill-switch suite (temporary files in memory) | **8 / 8, 14 / 14, 9 / 9** |
| | Event traces, FROST self-test | **Pass** |
| Specification | `tools/validate.py`, fuzzing, recall | **Pass** |
| | The second kill-switch implementation | **1,130 / 1,130** |
| Website, HEART Hub | site tests, Hub tests, Hub property test, own Hub server | **27, 224, 2, 9 / 9 passed, 0 failed** |
| Templates | `tools/test_templates.py`, template brain | **Pass, 71 / 71**; ESP32 Full starter passes on the rerun |
| | Shared vectors: Python template, ESP32, greenhouse | **0 failures**: Python 440 (690 not applicable), ESP32 447 (683), greenhouse 645 (485), of 1,130 |
| Simulators | Birdhouse camera, dog collar, EV charger, online shop, pacemaker, 3D printer, pump station, thermostat | **22, 33, 10, 51, 8, 9, 9, 31** |
| | Warehouse robot | **Pass** on the rerun |
| | Greenhouse, Mars rover (temporary files in memory) | **71 / 71** (brain switch 23 / 23), **78 / 78** |
| Rating | `heart-rating` | **17 / 17** |

Machine-checked proofs: `heart-core-rs/formal/prove.sh` in full, every line `ok`, Lean 1130/1130 vectors. `kani switch` was stopped by the machine's 16 GB memory limit and passed when run on its own on a 32 GB machine: 3 harnesses verified, 0 failures, 515 s (`test-results/rel0111c-pod/kani-switch.txt`). The run of record for the other proofs is still `heart-core-rs/formal/results/prove-2026-11-23.txt` (Core 0.11.0, 1128/1128 vectors); the proofs are about models that 0.11.1 changes only in the rule above.

To run the timing suites on a shared cloud machine, set `TMPDIR=/dev/shm` (see `TESTING.md`).

## Release round for HEART Core 0.11.0 (23 November 2026)

Core 0.11.0 and templates v1.2611.5. `./run-all-tests.sh` ran in one pass on a fresh machine as an ordinary user, in 1 h 36 min (`test-results/SUMMARY.txt`, `test-results/run-0.11.0-pod.out`); the long property test, the event traces, the Hub kill-switch file and the Rust vector test were then run on their own (`test-results/extra/`, the machine in `extra/machine.txt`, the times in `extra/timing.txt`).

One suite failed in the round, and the fault was in the test machine's copy, not in the code: the website tests passed 23 of 26. The copy of the repository on the test machine had no paper PDF, and the three tests that need it failed (every link leads somewhere, the paper kept in B2, `--only=paper`; `test-results/logs/site-tests.txt`). After the PDF was copied over, the website tests were run again on their own and passed 26 of 26 (`test-results/logs/site-tests-rerun.txt`). Every other suite passed in the round:

| Group | Suite | Result |
|---|---|---|
| HEART Core | `cargo test`, every test target of the workspace | **627 passed, 0 failed** |
| | `cargo clippy --workspace --all-targets -- -D warnings` | **No warnings** |
| | heartd build, WebAssembly build (`heart-wasm`) | **Build** |
| | `HEART_PROP_CASES=20000 cargo test --release -p heart-core --test prop_sannata` | **2 / 2** (20,000 random cases in 438 s: every key short of the root cannot keep the brain off or do more) |
| | `cargo test -p heart-core --test vectors` | **1,113 / 1,128** shared vectors, 0 failed; the 15 `capacity` vectors are for a smaller store than the Core's and are not run |
| End to end | `conformance/run.py`: the daemon over real sockets | **83 / 83** |
| | Gateway, brain switch, Warden | **26 / 26, 8 / 8, 14 / 14** |
| | Control authority, hazardous commands, missions, machine modules | **7 / 7, 6 / 6, 6 / 6, 6 / 6** |
| | `conformance/profile.py`: product profiles | **7 / 7** |
| | Governance (FROST 5-of-9 root), hostile kill-switch suite | **8 / 8, 9 / 9** (heartbeat: 10 trials of each failure on a debug build, worst 255 ms, within the 300 ms budget) |
| | `conformance/sannata.py`: the Sannata Syndrome, with a shifted clock | **17 / 17** |
| | Event traces (`formal/trace/run.sh`) | **Pass**: the 3 traces written by the Rust tests keep every rule; the broken traces, and 4 made from `pass.json`, are caught |
| | FROST self-test | **Pass**: RFC 9591 vectors; 5-of-9 signatures verify as Ed25519; 4 of 9 cannot sign |
| Specification | `tools/validate.py` (including both profiles) | **All checks passed** |
| | Fuzzing, recall | **Pass** |
| | The second kill-switch implementation | **1,128 / 1,128** shared vectors |
| Website | `node website/build.mjs`, `node --test website/` | **Builds; 23 / 26 in the round, 26 / 26 on the rerun** (see above) |
| HEART Hub | `node --test heart-monitor/test/`, own Hub server | **224 / 224, 9 / 9** (kill-switch file alone: 156 / 156) |
| | `npm run test:prop`: a random many-key attacker against the Command Center and three witnesses | **2 / 2** (1,000 random steps; 60 rounds of broad cuts, 118 steps written, with halts and resumes) |
| Templates | `tools/test_templates.py` | **13 built and tested, all rate 8.9** (`P4-CACHE` only) |
| | ESP32 Full starter, template brain | **74 / 74, 71 / 71** |
| | Shared vectors: Python template, ESP32, greenhouse | **0 failures**: Python 440, ESP32 447 (with AddressSanitizer and UBSan; the round kept only its last lines, so this count is from a run on its own after the round), greenhouse 645: every vector that applies to each, of 1,128 |
| Simulators | Birdhouse camera, dog collar, EV charger, online shop, pacemaker, 3D printer, pump station, thermostat | **22, 33, 10, 51, 8, 9, 9, 31** |
| | Greenhouse | **71 / 71** (brain switch 23 / 23, with the Command Center's protocol 2 rules on) |
| | Warehouse robot (claims `mobile-robot`) | **114 / 114** |
| | Mars rover (claims `space`) | **78 / 78** |
| Rating | `heart-rating` | **17 / 17** |

Model checking (`heart-core-rs/formal/check.sh`, `heart-core-rs/formal/results/check-2026-11-23.txt`): 80 configurations of 14 models give their expected result; the 24 design configurations hold, up to 3,012,418 distinct states, and each of the 56 one-rule-off variants fails. Machine-checked proofs (`heart-core-rs/formal/prove.sh`, full run, `heart-core-rs/formal/results/prove-2026-11-23.txt`, 96 lines, all `ok`, 1 h 29 min): the fourteen TLAPS models proved, 3,250 obligations, with every Zenon proof checked by Isabelle, and each of 55 variants with one rule switched off failing; Lean 393 theorems (no `sorry`, 62 key theorems use only the three standard axioms) and 1,128 / 1,128 vectors; Isabelle 119; Rocq 121 (none admitted); Kani 3 harnesses on `switch.rs`; the fifteen parts of the Sannata bounded-harm theorem proved in Lean, and parts 1 to 12 again in Isabelle and Rocq.

## Release round for HEART Core 0.10.1 (22 November 2026)

Core 0.10.1 and templates v1.2611.5. `./run-all-tests.sh` ran in one pass on a fresh machine as an ordinary user (`test-results/SUMMARY.txt`, `test-results/run-0.10.1-pod.out`); the long property test and the Hub kill-switch file were then run on their own (`test-results/extra/`). Every suite passes:

| Group | Suite | Result |
|---|---|---|
| HEART Core | `cargo test`, every test target of the workspace | **603 passed, 0 failed** |
| | `cargo clippy --workspace --all-targets -- -D warnings` | **No warnings** |
| | heartd build, WebAssembly build (`heart-wasm`) | **Build** |
| | `HEART_PROP_CASES=20000 cargo test --release -p heart-core --test prop_sannata` | **2 / 2** (20,000 random cases: every key short of the root cannot keep the brain off or do more) |
| End to end | `conformance/run.py`: the daemon over real sockets | **83 / 83** |
| | Gateway, brain switch, Warden | **26 / 26, 8 / 8, 14 / 14** |
| | Control authority, hazardous commands, missions, machine modules | **7 / 7, 6 / 6, 6 / 6, 6 / 6** |
| | `conformance/profile.py`: product profiles | **7 / 7** |
| | Governance (FROST 5-of-9 root), hostile kill-switch suite | **8 / 8, 8 / 8** |
| | `conformance/sannata.py`: the Sannata Syndrome, with a shifted clock | **15 / 15** |
| | Event traces (`formal/trace/run.sh`) | **Pass**: every trace keeps every rule, a broken trace is caught |
| | FROST self-test | **Pass**: RFC 9591 vectors; 5-of-9 signatures verify as Ed25519; 4 of 9 cannot sign |
| Specification | `tools/validate.py` (including both profiles) | **All checks passed** |
| | Fuzzing, recall | **Pass** |
| | The second kill-switch implementation | **941 / 941** shared vectors |
| Website | `node website/build.mjs`, `node --test website/` | **Builds; 26 / 26** |
| HEART Hub | `node --test heart-monitor/test/`, own Hub server | **210 / 210, 9 / 9** (kill-switch file alone: 143 / 143) |
| Templates | `tools/test_templates.py` | **13 built and tested, all rate 8.9** (`P4-CACHE` only) |
| | ESP32 Full starter, template brain | **74 / 74, 71 / 71** |
| | Shared vectors: Python template, ESP32, greenhouse | **0 failures**: Python 451, ESP32 459 (with AddressSanitizer and UBSan), greenhouse 458: every vector that applies to each, of 941 |
| Simulators | Birdhouse camera, dog collar, EV charger, online shop, pacemaker, 3D printer, pump station, thermostat | **22, 33, 10, 51, 8, 9, 9, 31** |
| | Greenhouse | **67 / 67** (brain switch 19 / 19) |
| | Warehouse robot (claims `mobile-robot`) | **114 / 114** |
| | Mars rover (claims `space`) | **78 / 78** |
| Rating | `heart-rating` | **17 / 17** |

Machine-checked proofs (`heart-core-rs/formal/prove.sh`, full run, `heart-core-rs/formal/results/prove-2026-11-22.txt`): every TLAPS model proved, with every Zenon proof checked by Isabelle, and each named assumption shown to be needed; Lean 231 theorems (no `sorry`, 42 key theorems use only the three standard axioms) and 941 / 941 vectors; Isabelle 75; Rocq 71 (none admitted); the five parts of the Sannata bounded-harm theorem proved three times, in Lean, Isabelle and Rocq.

## Release round for HEART Core 0.10.0 (21 November 2026)

Pre-approved hazardous mission steps (API rule 26.9): under a profile that allows them (`space`), a hazardous step may sit in a mission; two people approve it on the ground after the twin simulation of exactly what it sends, and on board it fires at its time only if its preconditions still hold. The Mars rover simulator claims `space` and meets it in full. `./run-all-tests.sh` ran in one pass on a larger cloud machine with the same tool versions (`test-results/SUMMARY.txt`, `test-results/run-20261121-pod2.out`). Every suite passes:

| Group | Suite | Result |
|---|---|---|
| HEART Core | `cargo test`, every test target of the workspace | **588 passed, 0 failed** (22 for profiles, 12 for pre-approved steps) |
| | `cargo clippy --workspace --all-targets -- -D warnings` | **No warnings** |
| | heartd build, WebAssembly build (`heart-wasm`, 1.81 MB) | **Build** |
| End to end | `conformance/run.py`: the daemon over real sockets | **83 / 83** |
| | Gateway, brain switch, Warden | **26 / 26, 8 / 8, 14 / 14** |
| | Control authority, hazardous commands, missions, machine modules | **7 / 7, 6 / 6, 6 / 6, 6 / 6** |
| | `conformance/profile.py`: product profiles | **7 / 7** |
| | Governance (FROST 5-of-9 root), hostile kill-switch suite | **8 / 8, 8 / 8** |
| | Event traces (`formal/trace/run.sh`) | **Pass**: every trace keeps every rule, a broken trace is caught |
| | FROST self-test | **Pass**: RFC 9591 vectors; 5-of-9 signatures verify as Ed25519; 4 of 9 cannot sign |
| Specification | `tools/validate.py` (including both profiles) | **All checks passed** |
| | Fuzzing, recall | **Pass** |
| | The second kill-switch implementation | **910 / 910** shared vectors |
| Website | `node website/build.mjs`, `node --test website/` | **Builds; 26 / 26** |
| HEART Hub | `node --test heart-monitor/test/`, own Hub server | **186 / 186, 9 / 9** |
| Templates | `tools/test_templates.py` | **13 built and tested, all rate 8.9** (`P4-CACHE` only) |
| | ESP32 Full starter, template brain | **74 / 74, 71 / 71** |
| | Shared vectors: Python template, ESP32, greenhouse | **0 failures**: Python 442, ESP32 450 (with AddressSanitizer and UBSan), greenhouse 449: every vector that applies to each, of 910 |
| Simulators | Birdhouse camera, dog collar, EV charger, online shop, pacemaker, 3D printer, pump station, thermostat | **22, 33, 10, 51, 8, 9, 9, 31** |
| | Greenhouse | **67 / 67** (brain switch 19 / 19) |
| | Warehouse robot (claims `mobile-robot`) | **114 / 114** |
| | Mars rover (claims `space`) | **78 / 78** |
| Rating | `heart-rating` | **17 / 17** |

## Release round for HEART Core 0.9.0 (21 November 2026)

Product profiles (Part 8): the Core refuses to start with a configuration that breaks a profile it claims, applies the profile's limits, hazardous operations and expiring commands, and `heartd check` reports every problem; the warehouse robot claims `mobile-robot`. `./run-all-tests.sh` ran in two parts on this small disk (`test-results/SUMMARY-part1.txt`, `SUMMARY-part2.txt`): the Rust build filled the disk during the first, so the site, templates, simulators and rating groups, the main end-to-end suite and the event traces were run again after the build files were removed. The template brain suite was run once more on its own after a test server left from the first part was stopped. Every suite passes:

| Group | Suite | Result |
|---|---|---|
| HEART Core | `cargo test`, every test target of the workspace | **576 passed, 0 failed** (22 for profiles) |
| | `cargo clippy --workspace --all-targets -- -D warnings` | **No warnings** |
| | heartd build, WebAssembly build (`heart-wasm`, 1.78 MB) | **Build** |
| End to end | `conformance/run.py`: the daemon over real sockets | **83 / 83** |
| | Gateway, brain switch, Warden | **26 / 26, 8 / 8, 14 / 14** |
| | Control authority, hazardous commands, missions, machine modules | **7 / 7, 6 / 6, 6 / 6, 6 / 6** |
| | `conformance/profile.py`: product profiles | **6 / 6** |
| | Governance (FROST 5-of-9 root), hostile kill-switch suite | **8 / 8, 8 / 8** |
| | Event traces (`formal/trace/run.sh`) | **Pass**: every trace keeps every rule, a broken trace is caught |
| | FROST self-test | **Pass**: RFC 9591 vectors; 5-of-9 signatures verify as Ed25519; 4 of 9 cannot sign |
| Specification | `tools/validate.py` (including both profiles) | **All checks passed** |
| | Fuzzing, recall | **Pass** |
| | The second kill-switch implementation | **910 / 910** shared vectors |
| Website | `node website/build.mjs`, `node --test website/` | **Builds; 25 / 25** |
| HEART Hub | `node --test heart-monitor/test/`, own Hub server | **186 / 186, 9 / 9** |
| Templates | `tools/test_templates.py` | **13 built and tested, all rate 8.9** (`P4-CACHE` only) |
| | ESP32 Full starter, template brain | **74 / 74, 71 / 71** |
| | Shared vectors: Python template, ESP32, greenhouse | **0 failures**: Python 442, ESP32 450 (with AddressSanitizer and UBSan), greenhouse 449: every vector that applies to each, of 910 |
| Simulators | Birdhouse camera, dog collar, EV charger, online shop, pacemaker, 3D printer, pump station, thermostat | **22, 33, 10, 51, 8, 9, 9, 31** |
| | Greenhouse | **67 / 67** (brain switch 19 / 19) |
| | Warehouse robot (claims `mobile-robot`) | **114 / 114** |
| Rating | `heart-rating` | **17 / 17** |

## Release round for HEART Core 0.8.0 and templates v1.2611.4 (20 November 2026)

The kill switch as Lease, Cut and Lift (the Warden, the root, witnesses, the Command Center's rules) and machines D31 to D34. `./run-all-tests.sh` (`test-results/run-20261121.out`, logs in `test-results/logs/`) passes 39 suites in the round, and the Rust tests and clippy pass on a run of their own, target by target (`test-results/logs/rust-by-target.txt`):

| Group | Suite | Result |
|---|---|---|
| HEART Core | `cargo test`, every test target of the workspace, one at a time (unit, behaviour, Warden, brain, property, vector and trace tests, heartd) | **554 passed, 0 failed** (Warden 77, brain 98, library 53, heartd 31) |
| | `cargo clippy --workspace --all-targets -- -D warnings` | **No warnings** |
| | heartd build, WebAssembly build (`heart-wasm`) | **Build** |
| | `prop_switch` in a release build, `PROPTEST_CASES=250000` (`test-results/logs/prop_switch-1e6.txt`) | **7 / 7 properties, 1.75 × 10^6 cases** |
| End to end | `conformance/run.py`: the daemon over real sockets | **83 / 83** |
| | `conformance/gateway.py`: the HEART Gateway | **26 / 26** |
| | `conformance/brain.py`: the brain switch | **8 / 8** |
| | `conformance/warden.py`: the Warden | **14 / 14** |
| | `conformance/authority.py`: control authority | **7 / 7** |
| | `conformance/safety.py`: hazardous commands and stop requests | **6 / 6** |
| | `conformance/mission.py`: missions | **6 / 6** |
| | `conformance/machine.py`: machine modules | **6 / 6** |
| | `conformance/governance.py`: a FROST 5-of-9 root with named key holders | **8 / 8** |
| | `conformance/killswitch.py`: the hostile kill-switch suite | **8 / 8** |
| | The same suite, release build, `--trials 100` (`test-results/logs/heartbeat-100-release.txt`) | **8 / 8**; the gate opens within the 300 ms budget in every trial: worst **253 ms** (SIGSTOP 253, SIGKILL 250, hang 251, store write 107, power write 251; medians 249 and 97 ms) |
| | Event traces (`formal/trace/run.sh`) | **Pass**: every trace keeps every rule, a broken trace is caught |
| | FROST self-test | **Pass**: RFC 9591 vectors; 5-of-9 signatures verify as Ed25519; 4 of 9 cannot sign |
| Formal | TLA+, `formal/check.sh` (`heart-core-rs/formal/results/check-2026-11-20.txt`) | **49 / 49** configurations give their expected result |
| Specification | `tools/validate.py` | **All checks passed** |
| | Fuzzing, recall | **Pass** |
| | The second kill-switch implementation, `tools/killswitch/test_vectors.py` | **910 / 910** shared vectors, run again after the round (902 / 902 in it); Rust `tests/vectors.rs` passes the same 910 |
| Website | `node website/build.mjs`, `node --test website/` | **Builds; 25 / 25** |
| HEART Hub | `node --test heart-monitor/test/` | **186 / 186** |
| | Own Hub server | **9 / 9** |
| Templates | `tools/test_templates.py` | **13 built and tested, all rate 8.9** (`P4-CACHE` only) |
| | ESP32 Full starter | **74 / 74** |
| | Template brain lease (`test_brain.py`) | **71 / 71** |
| | Shared vectors: Python template, ESP32, greenhouse | **0 failures**: Python 440, ESP32 448 (with AddressSanitizer and UBSan), greenhouse 447: every vector that applies to each, of the 902 in the round |
| Simulators | Birdhouse camera, dog collar, EV charger, online shop, pacemaker, 3D printer, pump station, thermostat | **22, 33, 10, 51, 8, 9, 9, 31** |
| | Greenhouse (the judge in process, monitor and brain-switch scenarios) | **67 / 67** (brain switch 19 / 19) |
| | Warehouse robot | **108 / 108** |
| Rating | `heart-rating` | **17 / 17** |

## Round for the kill switch: Lease, Cut and Lift (19 November 2026, Core 0.8.0 in progress)

`./run-all-tests.sh` with every suite passing, five of them on a run of their own (named below): Core 445 tests and clippy; end to end 83/83, Gateway 26/26, brain switch 8/8, Warden 7/7, control authority 7/7, hazardous commands 6/6, missions 6/6, machine modules 6/6, governance 8/8, hostile kill-switch suite 8/8; event traces (3 traces keep every rule, a broken trace is caught); FROST self-test (distributed key generation and RFC 9591 vectors); spec checks (183 operations), fuzzing and recall; the second kill-switch implementation 578/578 vectors; site 25/25; HEART Hub 97/97; own Hub server 9/9; templates 13 built (8.9, `P4-CACHE` only); full starter 48/48; template brain 43/43; simulators birdhouse 22, dog collar 33, EV charger 10, greenhouse 41, online shop 51, pacemaker 8, 3D printer 9, pump station 9, thermostat 31, warehouse robot 108; HEART-Rating 17/17. Run on their own: site tests, own Hub server, templates (with `wabt` installed), full starter and thermostat. TLA+: every configuration of `formal/check.sh` gives its expected result (`heart-core-rs/formal/README.md`).

## Round for machine modules (19 November 2026, Core 0.8.0 in progress)

`./run-all-tests.sh` (`WABT_DIR` set) passed every suite: Core 371 tests and clippy; end to end 83/83, gateway 26/26, brain switch, Warden, safety, missions, machine modules and governance 6/6 each, authority 7/7; FROST self-test; spec checks, fuzzing and recall; site 25/25; Hub 60/60; own Hub server 9/9; templates, full starter 38/38, template brain 31/31; simulators birdhouse 22, dog collar 33, EV charger 10, greenhouse 16, online shop 51, pacemaker 8, 3D printer 9, pump station 9, thermostat 31, warehouse robot 108; rating 17/17.

## Round for missions and expiring commands (19 November 2026, Core 0.8.0 in progress)

Every suite passes in one run (`test-results/SUMMARY.txt`, "ALL SUITES PASSED"): Core 362 tests and clippy; end to end 83/83, Gateway 26/26, brain switch 6/6, Warden 6/6, control authority and expiring commands 7/7, hazardous commands 6/6, **missions 6/6** (including a restart of the daemon in the middle of a mission), governance 6/6; FROST self-test; spec checks (152 operations); site 25/25; HEART Hub 60/60; own Hub server 9/9; all 14 templates (8.9, `P4-CACHE` only; `wabt` 1.0.39 installed); full starter 38/38; template brain 31/31; the ten simulators, including the **warehouse robot 83/83**; HEART-Rating 17/17 (metrics 2026.11.18, 159 tests). Everything a reader needs to repeat these runs is in `REPRODUCE.md` and `TESTING.md`.

## Round for hazardous commands (19 November 2026, Core 0.8.0 in progress)

Every suite passes: Core 355 tests and clippy; end to end 83/83, Gateway 26/26, brain switch 6/6, Warden 6/6, control authority 6/6, **hazardous commands and stop requests 6/6**, governance 6/6; spec checks (146 operations, 768 gate vectors); site 25/25; HEART Hub 60/60; own Hub server 9/9; all 14 templates (8.9, `P4-CACHE` only); full starter 38/38; template brain 31/31; the ten simulators, including the **warehouse robot 61/61**; HEART-Rating 17/17 (metrics 2026.11.17, 155 tests). The main end-to-end suite and the WebAssembly-text template were run again on their own (the first after a fix, the second with `wabt` installed).

## Round for control authority (19 November 2026, Core 0.8.0 in progress)

Every suite passes (`test-results/SUMMARY.txt`): Core 344 tests and clippy; end to end 83/83, Gateway 26/26, brain switch 6/6, Warden 6/6, **control authority 6/6**, governance 6/6; FROST self-test; spec checks (142 operations); site 25/25; HEART Hub 60/60; own Hub server 9/9; all 14 templates (8.9, `P4-CACHE` only; the WebAssembly-text template after installing `wabt`); full starter 38/38; template brain 31/31; the ten simulators, including the **warehouse robot 39/39**; HEART-Rating 17/17 (metrics 2026.11.16, 149 tests). With a 0.5-second control lease, the link-loss policy reached the controller 0.5 to 0.6 seconds after the last renewal.

## Release round for HEART Core 0.7.0 (18 November 2026)

Every suite passes (`test-results/SUMMARY.txt`): Core 330 tests and clippy; end to end 83/83, Gateway 26/26, brain switch 6/6, **Warden 6/6**, **governance 6/6** (a FROST 5-of-9 root); FROST self-test (RFC 9591 vectors); spec checks; site 24/24; HEART Hub 60/60; own Hub server 9/9; all 14 templates (8.9, `P4-CACHE` only); full starter 38/38; template brain 31/31; the nine simulators; HEART-Rating 17/17. The disk filled during the first pass (a 360 MB program update started in the background), so the templates, simulators and rating were run again after freeing space; the core suites had passed before it filled. The TLA+ models (`heart-core-rs/formal/check.sh`) give the expected result for all six configurations. Published: `heart-core-rs-0.7.0.zip`, SHA-256 `465e1ad3919946203545760db42a7bd834496585bbd6109547b3a45ef4d077e0`, the same as in the paper.

## Summary (full round on Core 0.6.0)

**Every suite passes.** Two suites failed on their first run of the round and passed when run again on their own. Both are explained below.

| Group | Suite | Result |
|---|---|---|
| HEART Core | `cargo test --workspace` (unit, behaviour, Trial, presence and property tests) | **317 passed, 0 failed** |
| | `cargo clippy --all-targets -- -D warnings` | **No warnings** |
| | WebAssembly build (`heart-wasm`) | **Builds**, a 1.4 MB module |
| End to end | `conformance/run.py`: the daemon over real sockets | **83 / 83** (on every run since the test ports moved below 32768) |
| | `conformance/gateway.py`: the HEART Gateway | **26 / 26** |
| | `conformance/brain.py`: the brain switch and Command Center | **6 / 6** |
| Specification | `tools/validate.py` | **All checks passed**: 65 schemas, 61 examples, 31 broken messages rejected, 136 operations in OpenAPI and the standard, 16 custom definitions across 13 protocols, 65 fault codes in 11 areas, 44 event types |
| | `tools/recall_check.py` (measurement) | Right target first: **42 / 50 (84%)**; in a shortlist of 8: **47 / 50 (94%)**; unanswerable requests rejected: **2 / 3** |
| Website | `node --test website/` | **24 / 24** |
| HEART Hub | `node --test heart-monitor/test/` | **60 / 60** |
| Templates | `tools/test_templates.py` | **14 built and tested, all rate 8.9 Good (provisional)**; 3 untested (below) |
| | ESP32 Full starter (`test_full_starter.py`, normal and AddressSanitizer) | **38 / 38** (on its own; see note 1) |
| | Template brain lease (`test_brain.py`) | **31 / 31** |
| Simulators | Pacemaker | **8 / 8** |
| | Birdhouse camera | **22 / 22** |
| | Thermostat | **31 / 31** |
| | Greenhouse irrigation (monitor and brain-switch scenarios) | **39 / 39** |
| | Water pump station | **9 / 9** |
| | EV charger | **10 / 10** |
| | 3D printer | **9 / 9** |
| | Online shop server | **51 / 51** |
| | Dog tracking collar | **33 / 33** |
| HEART-Rating | `npm test` (service, metrics and client) | **17 / 17** |

**Templates tested:** Python, JavaScript (Node), Go, Rust, C (POSIX), Java, PHP, Ruby, C bare-metal, MicroPython, WebAssembly text, x86-64 assembly, and the ESP32 Full starter (core on Linux), with the serial-line bridge exercised by the device templates. Each fails one SHOULD test, `P4-CACHE` (no `ETag` on the Card), which is a known gap. **Untested:** Arduino, ARM Cortex-M assembly and RISC-V assembly, because their compilers were not installed on the test machine. They are marked untested, never assumed to pass.

## Measurements (end-to-end suite, debug build)

| Measure | Result |
|---|---|
| `GET /pulse` over TLS, median / 95th percentile | 4.6 ms / 5.8 ms |
| Memory at rest | 22 MB (debug build; release builds are much smaller) |
| Flood test | 129 requests/s sustained, 0 errors |

These come from the debug build the tests use, on a shared machine. The footprint figures in the paper (3.0 MB binary, 5.8 MB at rest) were measured on a release build of Core 0.1.0 and have not yet been repeated on 0.6.0.

## HEART-Rating of the reference daemon

Run with the rating client against `heartd` in the end-to-end test configuration (the simulated pump station), with the tester tokens and `--allow-changes` (log: `test-results/logs/rating-reference-heartd.txt`). That run failed two tests: `P2-AUTONOMY-DECLARED` (MUST, which caps the score at 6.9) and `P4-CACHE` (SHOULD).

**Fixed:** the pump-station and photo-editor example Cards now declare `autonomy.level: 4`, the level `heartd` promises by default (`[core] autonomy_level`). The end-to-end suite passes 83 of 83 with them. A rerun of the rating client on the pump-station Card, without tester tokens, gives **8.9 / 10, Good (provisional)**: `P2-AUTONOMY-DECLARED` passes and only `P4-CACHE` fails (no `ETag` on the Card, the same known gap as the templates). Tests that need tokens were not run in that rerun.

In the run with tokens, every security test that applies passed, including a token for another system refused, an expired token refused, forged Gateway headers ignored, an AI agent's token unable to approve, approval without proof of presence refused, and a signed Card. The rating stays provisional because hands-on tests must be done by a person.

## Notes on this run

1. **ESP32 Full starter: 37 / 38 on the first run, 38 / 38 alone.** The failing step was `timed out waiting for the restart`, while other suites were still loading the machine. Run on its own, all 38 pass. If it fails twice on an idle machine, treat it as a real failure.
2. **WebAssembly-text template: failed to build on the first run** (`MODULE_NOT_FOUND: wabt`), because the `wabt` package was missing from the machine. With `wabt` 1.0.39 installed and `WABT_DIR` set, it builds and rates 8.9 like the others.
3. **Website: one test failed during the round and passes now.** A reading-track label pointed at a section number that had changed when a section was removed from Part 3. The label is corrected.

## What these results do not show

Every test was written by the author of the standard, except the CPace key exchange, which is also checked against the draft standard's own test vectors and a separate client built on libsodium. Nothing ran on physical hardware, and the language model was a mock. The figures come from one machine and have not been reproduced by anyone else.
