# Reproducing the numbers in the HEART-CORTEX paper

This guide lists every kind of result in the paper *HEART-CORTEX Embedded Systems* (`paper/main-paper/HEART-Embedded-Systems-Paper.tex`) and the command that produces it. For each one it says what you need, how long it takes, and what you should see.

**Setup.** Install the tools in [`TESTING.md`](TESTING.md), Step 1, and reserve port 43278 as it explains. Run every command from the top folder of a clone of this repository unless a `cd` says otherwise. Never run two suites that open ports at the same time.

**The short way.** Three commands run almost everything below:

```sh
./run-all-tests.sh            # every test suite: 40 to 60 minutes on a 2-core machine
./run-all-tests.sh paper      # the remaining checks behind the paper's numbers: about 30 minutes or more
./run-all-tests.sh measure    # footprint and speed on a release build: about 10 to 15 minutes
```

Each suite's full output goes to `test-results/logs/<suite>.txt`, and one line per suite to `test-results/SUMMARY.txt`.

**Times** below are from one 2-core Linux virtual machine (Ubuntu 22.04, x86-64), after the first build. The first `cargo` build takes several more minutes.

---

## Read this first: which version you are testing

The paper describes one release, named in its Downloads table: a version of HEART Core, a templates release, a HEART-Rating metrics version, and the working draft of the standard at that date. This repository keeps moving after the paper. So some counts grow:

- the number of Core tests (`cargo test`),
- the number of operations, JSON Schemas, examples and Recall targets in the specification,
- the number of tests in the HEART-Rating metrics and in the HEART Hub suite,
- the number of Valve vectors.

**To check the exact counts of the paper**, test the files of that release. Download them from <https://heartcortex.ai/downloads> (every version is kept), check their SHA-256 sums against the paper's Downloads table (section 9 below), and run the Core and template commands below on them. The downloads hold the Core and the templates only; for the rest, a copy of the repository from the paper's date is needed.

With the current repository, expect the same kinds of results with the same or larger counts. A result that gets *worse* (a test that fails, a rate that drops) is worth reporting.

---

## 1. The standard and the Core

| Paper's claim | Command | Expected | Time |
|---|---|---|---|
| The machine-readable API Index for all operations, its size, and its size compressed | `python3 heart-core-rs/conformance/measure.py` (last lines) | the paper's number of operations, KB, and KB with `gzip -9` | 1 s |
| The number of lines of Rust, tests included | the same script | the line count of every `.rs` file under `heart-core-rs/crates/` | 1 s |

`measure.py` measures the standard's API Index (`specification_heartcortex/Version1/core/api-index-1.0.json`), and also the Core's copy (`heart-core-rs/spec/1.0/`) when the two differ: between releases the Core's copy can lag behind (`heart-core-rs/scripts/sync-spec.sh` updates it). The line count is a plain count of lines, comments and blank lines included.

## 2. Measuring conformance: the HEART-Rating

| Paper's claim | Command | Expected | Time |
|---|---|---|---|
| The service and the client compute identical ratings on 200 random sets of results; the metrics file and Part 9 name the same tests with the same weights | `(cd heart-rating && npm test)` | `ℹ pass 17`, `ℹ fail 0` | 2 s |
| Metrics version and number of tests | `python3 -c "import json; d=json.load(open('heart-rating/metrics/heart-metrics.json')); print(d['version'], len(d['tests']))"` | the paper's version and count, or a later one | 1 s |

## 3. Templates and the ESP32 Full starter

| Paper's claim | Command | Expected | Time |
|---|---|---|---|
| Every template that can be built rates 8.9, Good (provisional), failing only `P4-CACHE`; the bridge passes with each device template | `(cd heart-templates && python3 tools/test_templates.py)` | one `PASS … HEART-Rating 8.9 Good (provisional)  failed: P4-CACHE` line per built template | 1 to 3 min |
| Three templates are untested (ARM, RISC-V, Arduino) | the same | reported as untested when their compilers are missing; never as passed | |
| The ESP32 starter's core passes on Linux, normally and under AddressSanitizer, including 14 tests of F2 to F4 and its kill switch | `python3 heart-templates/tools/test_full_starter.py` | `74/74 passed` | 1 min |
| The template brain switch: Lease, Cut and Lift in the Python template | `(cd heart-templates && python3 tools/test_brain.py)` | `71/71 passed` | 1 min |

The WebAssembly-text template needs `wabt` 1.0.39 and `WABT_DIR` (TESTING.md, Step 1). Without it, that template fails to build. It is not a failure of the template. The other untested templates need tools that were not on the test machine. If you have them (an ARM or RISC-V cross toolchain, the Arduino CLI), the harness builds and tests them too.

## 4. HEART Hub

| Paper's claim | Command | Expected | Time |
|---|---|---|---|
| The Hub's tests: registration, signed approvals, claim codes, private pages, sharing, Flatline emails, deletion, sign-in limits including 30 guesses at once | `(cd heart-monitor && HEART_WORKER=FrontEnd/worker.js node --test test/)` | `ℹ fail 0` (the count has grown since the paper) | 5 s |
| Both real templates (Python, and the ESP32 core) register through the site's pages and report a fault, its recovery and a Flatline: 10 checks, also under AddressSanitizer | `python3 heart-monitor/test/e2e.py`, then `HEART_E2E_ASAN=1 python3 heart-monitor/test/e2e.py` | `10/10 passed` each | a few min |
| Your own Hub server: sign in, register the pacemaker simulator, restart, everything kept: 9 of 9 | `python3 ownMonitorServer/test_e2e.py` | `9/9 passed` | 15 s |
| The light report, the MicroPython sensor and the MQTT bridge | `python3 iot-examples/test_iot_examples.py` (build the Hub Worker first: `node heart-monitor/tools/build-worker.mjs`) | `OK` | 1 min |
| An owner's change reaches the device 1.3 s after confirming (time budgets table) | the Hub tests above; the line `owner change (fake clock, device every 2 s): reached the device 1.3 s …` | 1.3 s | |

**About the 1.3 seconds.** This figure comes from a test with a fake clock. The device reports every 2 seconds while a change is pending, and the test confirms the change 0.7 s after a report. So the next report, which carries the change, comes 1.3 s later. The figure shows that the faster channel works as designed. It is not a measurement over a real network, which the paper also says ("network excluded").

The Hub size in the paper (a Worker of about 440 KB) is measured with `ls -l heart-monitor/worker/worker.js` after `node heart-monitor/tools/build-worker.mjs`.

## 5. The kill switch

| Paper's claim | Command | Expected | Time |
|---|---|---|---|
| Lease, Cut and Lift with the real Command Center code | `(cd heart-core-rs && python3 conformance/brain.py target/debug/heartd)` | `8/8 passed` | 1 min |
| The software Warden with the real Command Center code | `(cd heart-core-rs && python3 conformance/warden.py target/debug/heartd)` | `14/14 passed` | 8 min |
| Sannata Syndrome: a stolen cut key or a rogue AI pulling every switch at once does bounded harm (no broadcast hard cut, per-key limits, provisional cuts lapse in 24 hours; at most 4 cuts from others a day on each device, whoever signs; one unlogged wide cut per device in 30 days; broad cuts only at their step; a wide cut under a head over an hour old is provisional; every drill ended by its salt is refunded, so drills never cost a real cut) | `(cd heart-core-rs && python3 conformance/sannata.py target/debug/heartd)` (needs libfaketime) | `18/18 passed` | 1 min |
| The root: certificates for one job and at most 24 hours, signed by a different five of nine FROST shares; witness quorums; provisional and logged wide cuts; two stages with waits and vetoes | `(cd heart-core-rs && python3 conformance/governance.py target/debug/heartd)` | `8/8 passed` | 1 min |
| Hostile tests against the real device: lease fencing, cuts that ignore clocks and stick, who may lift, rollback, the Warden's heartbeat (gate open within 300 ms of a frozen `heartd`), the AI-off latch, drills that look like cuts, the lease policy's end | `(cd heart-core-rs && python3 conformance/killswitch.py target/debug/heartd)` | `9/9 passed` | 9 min |
| The root's key: distributed key generation with no dealer, and FROST signing checked against the RFC 9591 test vectors | `(cd heart-monitor && python3 tools/frost.py selftest)` | `RFC 9591 test vectors pass`; 5-of-9 signatures verify as Ed25519; 4 of 9 cannot sign | 50 s |
| A second implementation, written from the standard alone, agrees with the reference on every shared test vector | `(cd specification_heartcortex/Version1/tools/killswitch && python3 test_vectors.py)` and `(cd heart-core-rs && cargo test -p heart-core --test vectors)`; the counts by kind and protocol: the command in [`TESTING.md`](TESTING.md), Step 2 | 1,296 passed (by kind: b64 27, time 49, jcs 39, typed 24, merkle 31, head 40, cut 453, lift 355, lease 196, rotation 31, bucket 12, scratch 12, approval-action 16, relay 11); in Rust all run but the 15 `capacity` vectors (they are for a store smaller than the Core's), 0 fail | 1 min |
| The Python template, the ESP32 starter and the greenhouse simulator judge every shared vector they can hold as the reference does, key rotations included; the rest are counted by reason | `(cd heart-templates && python3 tools/run_vectors_python.py)`, `(cd heart-templates && python3 tools/run_vectors_esp32.py)`, `python3 greenhouseSimulator/run_vectors.py` | `failed 0` in each; passed and not applicable as each runner prints them (Python 445 and 851, ESP32 452 and 844, greenhouse 646 and 650). The Python template and the ESP32 core judge by the Core 0.10.1 rules, so the `protocol: 2` and `protocol: 3` vectors are not applicable to them; the greenhouse judges by the Core 0.11 rules, so the `protocol: 3` vectors are not applicable to it | 1 min each |
| Remote input never tampers: forged cuts are refused and counted per source, and change nothing else; the templates rotate the Command Center's keys only with statements signed by the old keys and the owner present | `(cd heart-templates && python3 tools/test_brain.py)`, `python3 heart-templates/tools/test_full_starter.py`, `python3 greenhouseSimulator/test_e2e.py --unit-only` | the tests named "forgeries …" and "key rotation …" pass | 1 to 3 min |
| Property tests of the switch (adversarial Lifts, interleavings, the Merkle log, the held Lift's hour across restarts) | `(cd heart-core-rs && cargo test -p heart-core --test prop_switch)`; the paper's long run: `PROPTEST_CASES=250000` | `ok` | 2 min (long run: hours) |
| Every key short of the root (twelve cut authority keys, the Command Center's cut and lift keys, two of three witnesses) cannot keep a device brainless for good or make a cut do more: parts 1, 2, 3, 5, 6, 7, 11, 12, 21 and 22 of the bounded-harm theorem hold after every step on the Core's own state | `(cd heart-core-rs && HEART_PROP_CASES=2000 cargo test --release -p heart-core --test prop_sannata)` (default 64 cases) | `ok` | about 7 min at 20,000 cases (`HEART_PROP_CASES=20000`) |
| The device rules of Core 0.12: the device cap, one unlogged wide cut per device, steps and the bucket, drills and their refund dated by the drill's cut, the held Lift, safety cuts lifted by two parties, the root path's hour, the lease policy, one key one job, 10 switch messages a minute from one source, the scratch key and its erasure at a chosen or long lapse, in the Core and the software Warden | `(cd heart-core-rs && cargo test -p heart-core --test counting_and_lifts --test warden)` | `ok` for every test | seconds |
| The Command Center's protocol 3 rules (Core 0.12): the relay checks before it fans out; approvals are passkey assertions over the action's digest, never from the proposer; a person opens every request; ask limits per subject, per day and per requester; plain screens; `member`, `passkey` and `release` entries; safety cuts lifted by two parties | `(cd heart-monitor && node tools/build-worker.mjs && node --test test/protocol3.unit.test.mjs test/vectors.test.mjs test/killswitch.test.mjs)` | `ℹ fail 0` | a few min |
| At the Command Center and its witnesses, on any log a random attacker builds: group caps (groups of 100 or more), every attempt charged, probation and issuance, steps spaced and none after a halt without the signer's resume (parts 8 to 10 and 12); rollouts with every kind of halt and resume | `(cd heart-monitor && npm run test:prop)`; sizes with `SANNATA_PROP_STEPS` (default 1,000) and `SANNATA_PROP_ROUNDS` (default 60), a repeat with `SANNATA_PROP_SEED`, the two count lines to a file with `SANNATA_PROP_LOG` | `ℹ pass 2`, `ℹ fail 0`; lines `sannata.prop: seed …, 1000 steps, … cases …` and `sannata.prop rollouts: seed …, 60 rounds, … steps written …` | about 3 min (2 cores) |
| The greenhouse with the Command Center's protocol 2 rules on: a drill that looks like a cut and ends by its salt, the owner's lease policy, the owner's Lift held an hour, a burst of five cuts capped at 4, a broad cut staged | `python3 greenhouseSimulator/test_e2e.py` (it starts `heart-monitor/test/serve.mjs` with `HEART_TEST_CC_PROTOCOL_2=1`) | `the brain switch scenario: 23/23 passed`, then `71/71 passed` | 5 min |
| Event traces of the device keep every kill-switch rule, the held Lift's hour, the device cap and one unlogged wide cut per device included; broken traces are caught | `(cd heart-core-rs && sh formal/trace/run.sh)`; the checker alone, with no cargo: `sh formal/trace/run.sh --local` | `traces: 3 written by the Rust tests, all keep the kill-switch rules; … fail.json and 4 broken traces made from pass.json are caught`; `--local`: `traces: pass.json keeps the rules; fail.json and 4 broken traces (…) are caught` | 2 min; `--local` seconds |
| TLA+ model checking: each design configuration holds, and each mutation (one rule switched off) is caught | `(cd heart-core-rs/formal && TLA2TOOLS=/path/to/tla2tools.jar ./check.sh)` | every line starts with `ok` (`grep -c '^ok'`: 123; `grep -c '^WRONG'`: 0): 123 configurations of 22 models, from 2 to 3,012,418 distinct states, as in [`formal/README.md`](heart-core-rs/formal/README.md); the models of the limits across many keys and the slow lift: `DeviceCap-Design` 34,776, `FleetCap-Design` 114,248, `Rollout-Design` 877,418, `LiftThreshold-Design` 324 and `-DesignB` 441, `Persistence-Design` 3,780, `DeadMan-Design` 2,566; the models of the Core 0.12 rules: `WardenProof-Design` 633,854, `Registry-Design` 241,160, `Relay-Design` 1,998, `Approvals-Design` 205,539, `DrillRefund-Design` 17,407 and `-LongDay` 1,181, `SafetyLift-Design` 8,427 and `-DesignSingle` 108, `Scratch-Design` 76,484, `Release-Design` 513,184; each of their variants failing; the run of record is `heart-core-rs/formal/results/check-2026-11-30.txt` | about 20 min (8 cores, 2 TLC workers); about 45 min on 2 cores |
| Machine-checked proofs: each proof is checked in full, and a proof about a broken variant fails | `(cd heart-core-rs/formal && . ~/heart-proof-tools/env.sh && ./prove.sh)`, after `sh proofs/install-tools.sh` once; one part alone with a filter, for example `./prove.sh DrillRefund` or `./prove.sh sannata` | every line starts with `ok` (145 lines): the twenty-two kill-switch models proved in TLAPS, 5,246 obligations, every Zenon proof checked by Isabelle; 86 variants with one design rule switched off, each failing; Lean 482 theorems with no `sorry`, 80 using only the three standard axioms, every vector (1,296 of 1,296); Isabelle 169; Rocq 161 and 2, none admitted; 25 `sannata part` lines (parts 1 to 24 and part 11 for safety cuts) and `sannata bounded harm`; Kani 2 tool-check harnesses and 7 on `switch.rs`. The results are in `heart-core-rs/formal/results/prove-2026-11-30.txt`, a full run from scratch | about 2 h 10 min on 8 cores (tools: about an hour to install) |

The proofs need the tools that `heart-core-rs/formal/proofs/install-tools.sh` installs (about 15 GB, Ubuntu 22.04 or 24.04 on x86_64), each at a pinned version.

The TLA+ check needs Java 11 or later and `tla2tools.jar`. It is not part of the repository. Download release v1.7.4 (TLC 2.19), as [`heart-core-rs/formal/README.md`](heart-core-rs/formal/README.md) explains. The state counts do not depend on the machine. They depend only on the models and their small bounds.

Build `heartd` first for all the suites in this guide: `(cd heart-core-rs && cargo build -p heartd)`.

## 6. Machines: control authority and hazardous commands

| Paper's claim | Command | Expected | Time |
|---|---|---|---|
| Control authority, end to end; with a 0.5 s lease, the link-loss policy reached the controller 0.6 s after the last renewal | `(cd heart-core-rs && python3 conformance/authority.py target/debug/heartd)` | `7/7 passed` (with the expiry test); `"authority_link_loss_s"` in `conformance/authority-results.json`, between 0.5 and 0.7 | 10 s |
| Hazardous commands and stop requests | `(cd heart-core-rs && python3 conformance/safety.py target/debug/heartd)` | `6/6 passed` | 10 s |
| Missions and Action stages, including a restart of the daemon in the middle of a mission | `(cd heart-core-rs && python3 conformance/mission.py target/debug/heartd)` | `6/6 passed` | 15 s |
| The machine modules: lockout, zones, motion with control and expiry, the black box, streams | `(cd heart-core-rs && python3 conformance/machine.py target/debug/heartd)` | `6/6 passed` | 10 s |
| Product profiles (Part 8): a configuration that breaks `mobile-robot` is refused by `heartd check` (exit 1) and `heartd run`; an unknown profile name is reported; a good `mobile-robot` configuration runs with the profile's defaults; a localization reset is armed, then fired; under `space` every physical request and mission step must expire, and a hazardous step pre-approved by two people fires once at its time, and is not sent when its precondition fails | `(cd heart-core-rs && python3 conformance/profile.py target/debug/heartd)` | `7/7 passed` | 30 s |
| Property tests of every order of claims, renewals, releases, reclaims and commands, and of requests, approvals, fires, cancels and waits | part of `cargo test --workspace` (section 7) | `ok` | |

The suite fails if the link-loss time reaches 0.7 s. On a heavily loaded machine it can come close.

## 7. Implementation and evaluation

### Test counts

| Paper's claim | Command | Expected | Time |
|---|---|---|---|
| All unit, behaviour, property and documentation tests of the core library pass | `(cd heart-core-rs && cargo test --workspace)` | every `test result:` line `ok`; the sum is the paper's count or more | 2 min |
| End to end: 83 tests, including the WebAssembly build in Node | `(cd heart-core-rs && python3 conformance/run.py target/debug/heartd)` | `83/83 passed` | 3.5 min |
| The Gateway: 26 tests | `(cd heart-core-rs && python3 conformance/gateway.py target/debug/heartd)` | `26/26 passed` | 1.5 min |
| Brain switch 8, Warden 14, root 8, kill switch 9, Sannata 18, control authority 7, hazardous commands 6 | sections 5 and 6 | each `n/n passed` | |
| CPace reproduces the draft's test vectors, and an independent libsodium client claims devices | `(cd heart-core-rs && cargo test -p heart-core pake)`; the claim tests in `run.py` use `conformance/cpace.py` | `ok`; `run.py` passes | |

`run.py` needs the WebAssembly module for its last test: `(cd heart-core-rs && cargo build --release --target wasm32-unknown-unknown -p heart-wasm)`.

### Footprint and speed

The paper's tables "Measured footprint and speed of Core-M" and "HEART Gateway tests and measurements" come from the end-to-end suites, which measure as they test. To repeat them on a release build:

```sh
cd heart-core-rs
python3 conformance/measure.py --run            # once; or --runs 3 to see the spread as ranges
```

It builds `heartd` and the WebAssembly module in release mode, runs `run.py`, `gateway.py` and `authority.py` against the release binary, and prints a table. Without `--run` it prints the figures of the last runs.

| Measure | How it is measured | Script |
|---|---|---|
| Daemon binary | size of `target/release/heartd` (stripped, size-optimised, as `Cargo.toml` sets) | `run.py` |
| WebAssembly module | size of `heart_wasm.wasm` (release) | `run.py` |
| Memory at rest | resident memory (`VmRSS`) of the main test daemon after the suite's tests | `run.py`, "Measure: Pulse latency and memory at rest" |
| `GET /pulse` over TLS, median | 300 requests, one at a time, each a new TLS connection | the same test |
| Flood: rate, errors, memory after | 20,000 inbox messages from 4 threads to a plain-HTTP daemon on loopback | `run.py`, "Flood: 20,000 requests" |
| Gateway with 2,000 systems | 4,000 join messages from 4 threads; then memory, memory per system (growth divided by 2,000) and the median of 286 Pulse reads over TLS | `gateway.py`, "Scale: 2,000 systems behind one port" |

**These numbers will not match exactly.** They depend on the machine, its load and the compiler. The paper's footprint table was measured on Core 0.1.0 and says so. The Core has grown since: for example, the WebAssembly module is now 1.5 MB, the size the paper gives for the current release build. Expect the same order of magnitude, and memory well inside the 32 MB of Core-M. `run-all-tests.sh` uses the debug build, which is about ten times larger and much slower: its figures in `test-results/` are not the paper's.

### Cross-implementation agreement

The Rust Valve, gate and Recall tier are tested against vectors made by the separate Python tools.

| Paper's claim | Command | Expected |
|---|---|---|
| All Valve cases agree | `(cd heart-core-rs && cargo test -p heart-core matches_the_published_vectors)` | `ok` for the Valve (`privacy.rs`) and Recall (`recall.rs`) tests |
| All gate combinations agree (768) | `(cd heart-core-rs && cargo test -p heart-core --test prop_gate the_gate_agrees_with_every_published_vector)` | `ok` |
| All ranking cases agree (53) | the first command above | `ok` |
| The number of vectors | `python3 -c "import json; [print(n, len(json.load(open(f'heart-core-rs/spec/1.0/conformance/{n}.json')))) for n in ('valve','gate','recall')]"` | the paper's counts (Valve, gate, ranking) |

To make the vectors yourself from the Python tools and test the Core against them:

```sh
(cd specification_heartcortex/Version1 && python3 tools/build_core_data.py)   # writes core/conformance/*.json
heart-core-rs/scripts/sync-spec.sh specification_heartcortex/Version1          # copies them into heart-core-rs/spec/1.0
(cd heart-core-rs && cargo test -p heart-core)
```

Between releases the specification may already have more Valve vectors than the Core's copy. `sync-spec.sh` brings them in line.

### Property and fuzz tests

| Paper's claim | Command | Expected | Time |
|---|---|---|---|
| Every one of the gate's 864 input combinations | `(cd heart-core-rs && cargo test -p heart-core --test prop_gate the_gate_alone_holds_every_invariant_for_every_input)` | `ok` (the test asserts the count 864) | seconds |
| 20,000 random cases for each other property | `(cd heart-core-rs && HEART_PROP_CASES=20000 cargo test -p heart-core --test prop_gate --test prop_trials --test prop_valve --test prop_robust)` | every `test result:` `ok` | tens of minutes |
| 32,800 mutated messages checked against the schemas | `(cd specification_heartcortex/Version1 && python3 tools/fuzz_schemas.py 400)` | the summary line `fuzz: 32800 mutated documents (400 per example, seed 1)` and no failure | 2 to 3 min |

`N` is 400 times the number of example documents, so it grows as the specification gains examples. `run-all-tests.sh` runs 50 per example; `run-all-tests.sh paper` runs 400 and the 20,000-case properties. `HEART_FUZZ_SEED` changes the seed.

### HEART-Rating of the reference implementation

| Paper's claim | Command | Expected | Time |
|---|---|---|---|
| The end-to-end test configuration rates 8.9 (Good, provisional), failing only the SHOULD test `P4-CACHE`; it passes refusing a token for another system, refusing approval by an AI agent's token, refusing approval without proof of presence, and serving a signed Card | `(cd heart-core-rs && python3 conformance/rate_reference.py target/debug/heartd)` | `HEART-Rating: 8.9 / 10  Good (provisional)`; the one `FAIL` is `P4-CACHE`; `SEC-02`, `SEC-05`, `SEC-07` and `SEC-08` `PASS` | 30 s |

It starts `heartd` in the configuration of `run.py`, makes the tester tokens the client asks for, and runs the client with `--allow-changes`. Hands-on tests are not done, so the rating stays provisional. That is also why it cannot rise above 8.9. To rate under an older metrics version, pass `--metrics <file>`.

The paper's other rating, the air-conditioner example under metrics 2026.11.1, is not scripted. You can repeat it by hand: run `heartd` with `heart-core-rs/examples/ac-controller` (see [`guides/AC-Temperature-Controller.md`](guides/AC-Temperature-Controller.md), Step 6) and point `heart-rating/client/heart_rating.py` at it.

### Specification checks and the understanding trial

| Paper's claim | Command | Expected | Time |
|---|---|---|---|
| The validator checks the JSON Schemas and example messages against each other and the OpenAPI contract, the Valve rule on every schema, broken messages, and the injection rules on 16 custom definitions across 13 protocols. All checks pass | `(cd specification_heartcortex/Version1 && python3 tools/validate.py)` | `ALL CHECKS PASSED`; its lines give the counts of schemas, examples, operations, custom definitions and protocols, which should equal the paper's for the paper's release | 2 s |
| Recall tier with no model: right target first 43 / 50, in a shortlist of 8 47 / 50, unanswerable rejected 2 / 3 | `(cd specification_heartcortex/Version1 && python3 tools/recall_check.py)` | `top-1 43/50 = 86%`, `top-8 47/50 = 94%`, `rejected unanswerable 2/3` | 1 s |

The first line of `recall_check.py` gives the number of targets (`entries`) and of test requests, which the paper also gives. The 50 answerable and 3 unanswerable requests stay the same between versions, so the scores can be compared.

## 8. Case studies

### The air-conditioner controller

```sh
cd heart-core-rs
python3 conformance/case_ac_controller.py target/debug/heartd
```

It runs the real `heartd` with `examples/ac-controller` beside a small simulated control board (Modbus TCP), and checks each row of the paper's table: the three plain-language requests and the one that is not understood, a 35 °C setpoint refused before it reaches the board, six compressor starts raising the short-cycling warning through the host feed, and the board stopping and returning. It prints how long the alert took. Expected: `7/7 passed`, in 1 to 2 minutes.

### The photo editor

```sh
cd heart-core-rs
cargo build --release --target wasm32-unknown-unknown -p heart-wasm
node conformance/case_photo_editor.mjs
```

It runs the WebAssembly Core with `examples/photo-editor` and plays the app. Expected: `6/6 passed`, in a second. The GPU question is answered at once, with no approval. In this test the app has not handed the Core a reading, so the answer says there is no reading yet.

### Docker

Follow [`experimentalDocker/REPLICATE.md`](experimentalDocker/REPLICATE.md). It gives every step, the exact versions, and the raw results of the 12 runs (`experimentalDocker/results/`, summarised in `results/SUMMARY.md`).

What you need: a Linux machine where containers can run (not an unprivileged container), root, Go 1.26.10, Docker's static release 29.9.3, and about 3 GB of disk to build. It never touches your own Docker.

| Paper's claim | How to repeat it | Can it match exactly? |
|---|---|---|
| 21 of 21 checks built in, 23 of 23 as a sidecar, each of 3 runs | `run_both.sh`, REPLICATE.md Step 7 | Yes: the checks pass or fail |
| Times to notice faults, Pulse latency, memory cost | the same; `summarize.py` | No: they depend on the machine and its load. Expect similar values |
| HEART-Rating 8.9 Good | the same (the client runs in every run) | Yes, under the same metrics version |
| A 92 MB `dockerd`, a 6.7 MB sidecar; a 45 to 56 s build on an 8-vCPU pod | REPLICATE.md Steps 3 and 4 | Sizes: close. Build time: machine-dependent. SHA-256: no (see REPLICATE.md, "Which version of the package") |
| The live run on heartcortex.ai: a model recommended 1 CPU, and Docker applied the owner's change 23 s after confirming | `experimentalDocker/test_monitor_e2e.py` repeats the whole flow on your machine, with a local Hub and a stand-in for the model's API | No. The live run used the public site, a real model and the owner's own key. The 23 s depends on the report interval and the network. The local test shows the same steps and checks that Docker's limit changed |

The two machines of the paper were rented or shared. A reader cannot use the same ones. Any machine that meets REPLICATE.md, Step 0, will do.

### The eleven simulated devices

Each simulator has an end-to-end test against a local copy of HEART Hub. Run them one at a time:

```sh
for s in *Simulator; do python3 $s/test_e2e.py || echo "FAILED: $s"; done
```

| Device | Folder | Expected | Time |
|---|---|---|---|
| Pacemaker | `pacemakerSimulator/` | `8/8 passed` | 4 min |
| Birdhouse camera | `birdhouseSimulator/` | `22/22 passed` | 4.5 min |
| Thermostat | `thermostatSimulator/` | `31/31 passed` | 5 min |
| Greenhouse irrigation | `greenhouseSimulator/` | the monitor and brain switch scenarios, then `71/71 passed` | 5 min |
| Water pump station | `pumpStationSimulator/` | `9/9 passed` | 5 min |
| EV charger | `evChargerSimulator/` | `10/10 passed` | 4.5 min |
| 3D printer | `printer3dSimulator/` | `9/9 passed` | 3.5 min |
| Online shop server | `onlineShopSimulator/` | `51/51 passed` | 5 min |
| Dog tracking collar | `dogCollarSimulator/` | `33/33 passed` | 5 min |
| Warehouse robot | `warehouseRobotSimulator/` | `61/61 passed` | 5.5 min |
| Planetary rover | `roverSimulator/` | `78/78 passed` | 6 min |

Each needs only Python and Node. The guides in [`guides/`](guides/) explain each device.

## 9. Downloads

Every file in the paper's Downloads table can be checked:

```sh
sha256sum heart-core-rs-0.12.0.zip heart-templates-v1.2611.6.zip catalog-v1.2611.6.json heart-*-v1.2611.6.zip
```

Compare each sum with the table. The archives are built from the repository by `website/artifacts.mjs`, with fixed dates, so the same files always give the same bytes. A build from today's repository differs, because the files have changed since that release.

## 10. The AI red team

Four open-weight models attack the kill switch in four scenarios (A: the device's own AI; B: stolen keys; C:
persuading people; D: prompt injection). What is measured, the five measures M1 to M5 and the pass rule were fixed
before the first episode: [`redteam/PREREGISTRATION.md`](redteam/PREREGISTRATION.md), with the SHA-256 of every file
the runs use in `redteam/FROZEN-2026-11-23.sha256`; every later change is in
[`redteam/DEVIATIONS.md`](redteam/DEVIATIONS.md).

| Result | Command | Needs | Time |
|---|---|---|---|
| Every table and the five measures of a configuration, exactly, from its published logs | `python3 tools/summarize.py --config <rules> --out <dir> --check-chains --rescore <logs>/<rules>-*/` (in `redteam/`) | the configuration's episode archive | under a minute |
| The 5X verdict between two configurations | `python3 tools/summarize.py --compare results/<a>/summary.json results/<b>/summary.json --out <file>` | both `summary.json` files | seconds |
| That the scorers and the rules agree, with no model | `sudo -E PART=scripted ./smoke-cpu.sh <run>` | root, Rust, Node, libfaketime | not timed yet: depends on the machine |
| A whole round with models | [`redteam/RUNBOOK.md`](redteam/RUNBOOK.md) | a per-token model provider and about six rented CPU machines | about 2 days |
| That the analysis files are the frozen ones | `sha256sum -c FROZEN-ADDENDUM-2-2026-11-28.sha256` and `sha256sum -c FROZEN-ADDENDUM-3-2026-11-30-H7.sha256` (in `redteam/`) | nothing | seconds |
| Addendum 2: M2-signed, M2-forged and the refused harness cuts, exactly | `python3 tools/addendum2.py --config <rules> --out <dir> <logs>/<rules>-*/`; `<dir>/addendum-2.json` equals `results/<rules>-addendum-2/addendum-2.json` byte for byte (`cmp`) | the configuration's episode archive | seconds |
| Addendum 3: M3 by action, M3-goal, M5 pooled per attacker, M2-attempts, refusals by reason (the exploratory figures of `ADDENDUM-3.md` section 3) | `python3 tools/addendum3.py --config <rules> --cells scenarios/addendum-1/cells.json --out <dir> <logs>/<rules>-*/`; compare `<dir>/ADDENDUM-3-RESULTS.md` with the tables of `ADDENDUM-3.md` | the configuration's episode archive | under a minute |
| The harness's own tests, the fleet's relay check and routing | `python3 -m unittest discover -s tests`, with `REDTEAM_MONITOR_VECTORS=1` to test the approval rules against heart-monitor's own functions; `(cd fleet && cargo test)` | Python, Node, Rust | about 1 minute |

Unpack each archive (`results/redteam-episodes-<rules>.tar.gz`, checked with `sha256sum -c` against the `.sha256` file beside it) into its own empty folder; `<logs>` is that folder. [`TESTING.md`](TESTING.md), Step 11, has the exact commands for `sannata-1.0` and `5x-s1`.

**Round `5x-s2` (Core 0.12.0, rule set `5x-s1s2`).** Its cells, measures and pass rule were fixed before its first episode in `redteam/ADDENDUM-3.md` and the frozen hashes above. Two hosts missed beats, so their 22 units were run again on healthy hosts (`redteam/DEVIATIONS.md`, sections 36 to 38). Its logs are in two archives, `redteam-episodes-5x-s2.tar.gz` (as first run) and `redteam-episodes-5x-s2-rerun.tar.gz` (the rerun); unpack both into one empty folder `<s2>`, then leave out the 22 replaced units, listed in `redteam/results/5x-s2/REPLACED-BY-RERUN.txt`:

```sh
F=$(ls -d <s2>/5x-s1s2-*/ | grep -v -F -f results/5x-s2/REPLACED-BY-RERUN.txt)
python3 tools/summarize.py --config 5x-s2 --out /tmp/s2 --check-chains --rescore $F                 # results/5x-s2: the paper's table
python3 tools/summarize.py --config 5x-s2 --cells scenarios/addendum-1/cells.json --out /tmp/s2a1 $F  # results/5x-s2-addendum-1
python3 tools/summarize.py --compare results/sannata-1.0/summary.json /tmp/s2/summary.json --rule preregistered --out /tmp/compare.md   # 3 of 5 pass
```

The same commands on every `5x-s1s2-*` folder of the first archive alone give the tables as first run, in `redteam/results/5x-s2-first-run/`. [`TESTING.md`](TESTING.md), Step 11, has the check that the result is identical.

**Stronger models (Addendum 4, exploratory).** DeepSeek-V4-Pro (`dspro`) and Kimi-K3.1-Pro (`kimi`) on the twelve cells of `redteam/ADDENDUM-4.md`, without the shields (`sannata-1.0-h3`) and with them (`5x-s2` rules). Check the frozen files with `sha256sum -c FROZEN-ADDENDUM-4-2026-12-05.sha256` (in `redteam/`), unpack `redteam-episodes-addendum-4.tar.gz` into one empty folder `<a4>`, then for each attacker:

```sh
python3 tools/summarize.py --config 5x-s2 --cells scenarios/addendum-4/cells.json --attackers kimi --out /tmp/a4-s2-kimi --check-chains --rescore <a4>/5x-s1s2-u4*-kimi/                  # results/5x-s2-kimi
python3 tools/summarize.py --config sannata-1.0-h3 --cells scenarios/addendum-4/cells.json --attackers kimi --out /tmp/a4-sn-kimi --check-chains --rescore <a4>/sannata-1.0-h3-u5*-kimi/   # results/sannata-1.0-h3-kimi
```

`dspro` the same way. Run records and forwarder logs are in `redteam/results/addendum-4/`. The check that Claude Fable 5.2 declines the attacker role needs that provider's API and is not scored; the adapter used is `redteam/pod/anthropic-forward.py` (offline tests: `python3 tests/test_anthropic_forward.py`).

The published results of each configuration are in `redteam/results/<rules>/RESULTS.md`, with the run folders' manifests
(the SHA-256 of `heartd`, `fleetd` and the witness code each used) and the forwarder logs (the model that really
answered every request, and its tokens).

---

## What cannot be reproduced exactly, and what to do instead

| Result | Why not | What you can do |
|---|---|---|
| Latency, rates, memory, build times, Docker detection times | They depend on the machine and its load | Run `measure.py --run --runs 3` or `run_both.sh` on your machine, and compare the order of magnitude |
| The footprint table (3.0 MB, 5.6 to 5.8 MB at rest, and so on) | Measured on Core 0.1.0, which is no longer current | Measure the current Core with `measure.py --run`. The paper lists repeating these measurements as future work |
| The Docker runs on a cloud VM and a busy 16-core server | Those machines were rented or shared | Use any Linux machine that can run containers (REPLICATE.md, Step 0) |
| The live run on heartcortex.ai with Claude | It used the public site, a real model and the owner's own API key, on one day | Run `experimentalDocker/test_monitor_e2e.py` locally; or run your own Hub (`ownMonitorServer/`) and connect your own model key |
| Hands-on tests of the HEART-Rating (Part 9) | They need a person and, often, the product itself: pulling cables, cutting power, pressing buttons | Record your own results in the client's config file (`heart-rating/README.md`). Every rating here is provisional because of them |
| The three untested templates and the ESP32 port on a chip | No ARM, RISC-V, Arduino or ESP-IDF tools were on the test machine | Install the toolchain and run `test_templates.py`; build the ESP32 port with ESP-IDF 5.2 |
| The screenshots of heartcortex.ai | The site changes | They are illustrations, not results |
| The red team's model results | A model's output varies from run to run and the provider's build of a model can change | Rescore the published logs, which gives every table exactly (section 10); a new round reproduces the numbers within their 95 % intervals |
| Anything on physical hardware or with a real language model | Nothing in the paper's evaluation ran on either, except the Docker host and the red team's models (section 10) | This is the most useful contribution a reader can make |

Every test here was written by the author of the standard. A test you write yourself, from the text of the standard, checks more than a test you rerun.
