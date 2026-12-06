# Testing HEART-CORTEX: every test, step by step

This guide shows how to run every test in this repository on a fresh Linux machine, what each test checks, and what a passing run looks like. The results of the latest full run are in [`TEST-RESULTS.md`](TEST-RESULTS.md).

**The short way:** install what Step 1 lists, then run

```sh
./run-all-tests.sh
```

It runs every suite one after another (about 40 to 60 minutes on a 2-core machine), keeps each suite's full output in `test-results/logs/`, and writes one line per suite to `test-results/SUMMARY.txt`. It never stops at a failure. It runs everything, then lists what failed. Exit code 0 means every suite passed. To run only some groups: `./run-all-tests.sh core site` (groups: `core`, `spec`, `site`, `templates`, `simulators`, `rating`). Two more groups run only when named: `paper` (the remaining checks behind numbers in the paper, about 30 minutes) and `measure` (footprint and speed on a release build). [`REPRODUCE.md`](REPRODUCE.md) maps every number in the paper to the command that gives it.

The rest of this guide is the long way, one suite at a time, for when you want to see or debug one part.

---

## Step 1. Install the tools

Tested on Ubuntu 22.04 (x86-64). Other Linux distributions work with the same packages.

| Tool | Version used | Needed for | Install |
|---|---|---|---|
| Rust (stable) | 1.99 | HEART Core, `heartd`, the Gateway | `curl https://sh.rustup.rs -sSf \| sh` |
| Rust WebAssembly target | | The WebAssembly build of the Core | `rustup target add wasm32-unknown-unknown` |
| Python | 3.10 or later | Every end-to-end suite, the spec checks, the templates, the simulators | `sudo apt install python3 python3-pip` |
| Python packages | | Schema checks, signatures, OpenAPI | `pip install cryptography jsonschema referencing pyyaml` |
| libsodium | 1.0.18 | The independent CPace client in the claim test | `sudo apt install libsodium23` |
| OpenSSL | 3.x | Test certificates | `sudo apt install openssl` |
| Node.js | 20 or later | The website, HEART Hub, the HEART-Rating service, the WebAssembly tests | from nodejs.org, or `nvm install 20` |
| A C compiler | gcc 11 or later | C templates, the ESP32 Full starter (built and run on Linux, also under AddressSanitizer) | `sudo apt install build-essential` |
| Optional: Go, Java, PHP, Ruby | any recent | Their templates; a template whose tool is missing is reported as untested, never as passed | `sudo apt install golang default-jdk php-cli ruby` |
| Optional: `wabt` | 1.0.39 | The WebAssembly-text template | `mkdir -p ~/wabt && (cd ~/wabt && npm install wabt@1.0.39)`, then `export WABT_DIR=~/wabt`. Without it, that template fails to build (`MODULE_NOT_FOUND: wabt`) |
| Optional: Java and the TLA+ tools | OpenJDK 11; `tla2tools.jar` v1.7.4 (TLC 2.19) | The kill-switch models (`heart-core-rs/formal/`) | `sudo apt install openjdk-11-jre-headless`, then `curl -fLO https://github.com/tlaplus/tlaplus/releases/download/v1.7.4/tla2tools.jar` and `export TLA2TOOLS=$PWD/tla2tools.jar` |
| Optional: Go, Docker's static release, root | Go 1.26.10; Docker 29.9.3 | The Docker experiment only | See [`experimentalDocker/REPLICATE.md`](experimentalDocker/REPLICATE.md) |

**Reserve the HEART port.** Port 43278 is inside Linux's default range for outgoing connections (32768 to 60999), so an outgoing socket can briefly hold it and a test daemon then cannot bind. Reserve it once per machine:

```sh
echo "net.ipv4.ip_local_reserved_ports = 43278" | sudo tee /etc/sysctl.d/60-heart.conf
sudo sysctl --system
```

The test suites start their extra daemons on ports 23278 and up, which are outside that range.

**Never run two port-using suites at the same time.** The end-to-end suites, the template tests and the simulators all open the same local ports. `run-all-tests.sh` runs them one after another for this reason.

---

## Step 2. HEART Core, the reference implementation (`heart-core-rs/`)

```sh
cd heart-core-rs
cargo test --workspace                                   # unit, behaviour, Trial, presence and property tests
cargo clippy --workspace --all-targets -- -D warnings    # no warnings allowed
cargo build -p heartd                                     # the daemon the next suites run
cargo build --release --target wasm32-unknown-unknown -p heart-wasm
```

**Passing looks like:** every `test result:` line says `ok`; their sum is 651 passed, 0 failed. Clippy prints nothing. With `TMPDIR` on a `noexec` file system (such as `/dev/shm` on some machines) the one doctest of `heart-core` cannot run its binary; run `cargo test` with `TMPDIR=/tmp`.

The kill switch of Core 0.12.0 (protocol 3) has its own tests, all part of `cargo test --workspace`:

```sh
cargo test -p heart-core --test counting_and_lifts # the device rules of API Standard 7.4 rules 3.5, 9.7, 9.8, 10.6, 11, 11.1, 13.1, 13.2, 14, 15, 16 and 24, in the Core and the software Warden
cargo test -p heart-core --test warden             # the software Warden, its restart after a long power-off included
cargo test -p heart-core --test vectors            # the shared kill-switch vectors: all run but the 15 `capacity` vectors, 0 fail
```

`counting_and_lifts.rs` checks: the device cap (4 cuts from others a day, 10 in 30 days, 40 in a year, whoever signs, on the monotonic clock) and a profile's lower cap; one unlogged wide cut per system in 30 days, whoever signs; broad cuts in steps and the bucket; drills that look like cuts and end by their salt; every drill ended by its salt refunded, dated by when the system applied its cut, so drills on schedule never cost a real cut; a complete Lift held an hour, across a restart; a safety cut lifted only by two parties, or by the owner alone after 24 hours when the Card says no second owner is enrolled; the exempt rows and the root path's hour; the lease policy's end; one key, one job; at most 10 switch messages a minute from one source; and, in the Warden, the same rules plus the scratch key, so nothing the brain wrote survives a cut, a chosen lapse or a lapse of more than an hour. `warden.rs` adds: a long power-off erases the store at the first witnessed head, and a lease's own verified head is taken as trusted time.

**How many vectors there are**, by kind and by protocol (the `protocol: 3` ones are the Core 0.12 rules):

```sh
python3 -c "import json,collections as c; v=json.load(open('specification_heartcortex/Version1/tools/killswitch/vectors.json'))['vectors']; print(len(v), 'vectors,', sum(1 for x in v if x.get('capacity')), 'capacity;', dict(c.Counter(x.get('protocol', 1) for x in v)), dict(c.Counter(x['kind'] for x in v)))"
```

At this release: 1,296 vectors, 15 of them `capacity` (by protocol: 908 protocol 1, 217 protocol 2, 171 protocol 3); the Rust test runs 1,281 and fails 0.

**Longer property runs, before a release:**

```sh
HEART_PROP_CASES=20000 cargo test -p heart-core --test prop_gate --test prop_trials --test prop_valve --test prop_robust
HEART_PROP_CASES=2000 cargo test --release -p heart-core --test prop_sannata   # twelve authority keys and the Command Center against one device (default 64 cases)
PROPTEST_CASES=2000 cargo test --release -p heart-core --test prop_switch      # adversarial Lifts, interleavings, the Merkle log and the held Lift's timer across restarts
```

`prop_sannata` sends random cuts, drills, confirmations, resends and Lifts from every key short of the root, while the owner and the system cut, leases arrive, the Core restarts and both clocks step; after every step it checks parts 1, 2, 3, 5, 6, 7, 11, 12, 21 and 22 of the bounded-harm theorem on the Core's own state. In `prop_switch`, `PROPTEST_CASES` (or `HEART_PROP_CASES`) sets the Lift properties (default 300), the Merkle property (512) and the held-Lift timer (256); `HEART_INTERLEAVE_CASES` sets the interleavings (48). A release build is much faster for both. See [`heart-core-rs/TESTING.md`](heart-core-rs/TESTING.md) for what each property checks.

## Step 3. End-to-end suites over real sockets

Each suite starts the real `heartd` binary, a simulated Modbus device, a mock model gateway and fake webhook sinks, talks to it over HTTPS and Unix sockets, and checks every reply against the published JSON Schemas.

```sh
cd heart-core-rs
python3 conformance/run.py target/debug/heartd        # the daemon: 83 tests
python3 conformance/gateway.py target/debug/heartd    # the HEART Gateway: 26 tests
python3 conformance/brain.py target/debug/heartd      # the brain switch and Command Center: 8 tests
python3 conformance/warden.py target/debug/heartd     # the software Warden (kill switch in hardware): 14 tests
python3 conformance/authority.py target/debug/heartd  # control of a machine that moves: 7 tests
python3 conformance/safety.py target/debug/heartd     # hazardous commands and stop requests: 6 tests
python3 conformance/mission.py target/debug/heartd    # missions and Action stages: 6 tests
python3 conformance/machine.py target/debug/heartd    # the machine modules: 6 tests
python3 conformance/profile.py target/debug/heartd    # product profiles (Part 8), pre-approved hazardous steps: 7 tests
python3 conformance/governance.py target/debug/heartd # who holds the switch: root, cut authorities, witnesses: 8 tests
python3 conformance/killswitch.py target/debug/heartd # Lease, Cut and Lift against a hostile Command Center: 9 tests
python3 conformance/sannata.py target/debug/heartd    # the Sannata Syndrome, every switch pulled at once: 18 tests (needs libfaketime)
(cd ../heart-monitor && python3 tools/frost.py selftest)  # the root's key: distributed key generation and 5-of-9 signing, RFC 9591 test vectors
formal/trace/run.sh                                   # event traces of the Rust tests, each checked against the kill-switch rules
formal/trace/run.sh --local                           # only the checker's own cases, with no cargo: pass.json, fail.json and 4 broken traces
```

Four more scripts reproduce results the paper reports (all in `run-all-tests.sh paper`):

```sh
python3 conformance/case_ac_controller.py target/debug/heartd   # the air-conditioner case study: 7 checks
node conformance/case_photo_editor.mjs                          # the photo-editor case study, in WebAssembly: 6 checks
python3 conformance/rate_reference.py target/debug/heartd       # the HEART-Rating of heartd in the test configuration
python3 conformance/measure.py --run                            # footprint and speed on a release build
```

Results are written to `conformance/results.json`, `gateway-results.json` and `brain-results.json`, with the measurements (latency, memory, flood rate, binary size).

| Suite | Checks, among others |
|---|---|
| `run.py` | Tokens for other systems refused; DPoP-bound tokens; an AI agent's token cannot approve; passkey proof of presence for exactly one Action; signed Cards; a real Modbus read and write behind interlocks; plain-language requests never write without approval; prompt-injection attempts cause no write; kills during a write, 25 kills under load, damaged state, the watchdog; claim by **CPace** with an independent libsodium client (`conformance/cpace.py`); the device button; the human envelope; privacy export and erasure; signed software updates; the WebAssembly build in Node |
| `gateway.py` | One port for many systems (routed, pushed, Unix socket); signed caller headers, no token forwarding; pinned identity keys; Flatline by receipt time and planned sleep; a fleet command with one in-person approval, staged, paused, resumed only with a new approval, cancelled; 2,000 systems behind one port |
| `brain.py` | Lease, Cut and Lift with the real Command Center code: a lease echoes the device's fresh nonce and cut epoch and is signed with the pinned lease key; signed answers with no model key on the device; the owner's cut heard at the next renewal and reported in every renewal; the owner's Lift approved with a passkey on the Command Center and again at a physical device; a Lift signed with the wrong key or used twice refused; moving to a second Command Center only in person; brainless by itself when every Command Center is gone |
| `warden.py` | The software Warden with the real Command Center code: pinned by the owner with a passkey, leases that name the Warden and carry its status's nonce, a status counter that must rise and a forged status refused, a measured fire drill, the AI-off control and its reset at the machine, the cut-only receiver (Cuts only; its Lift needs owner and operator), the Sannata Syndrome counts, tamper that cuts at once; the renewal says `protocol: 3` and the signed status carries the device cap's counts (`caps`), the held Lifts (`held`), the drills ended by their salt (`drills`) and the scratch epoch (`scratchEpoch`); a restart of the second device after a long power-off raises its scratch epoch and leaves its cut epoch as it was |
| `authority.py` | Control authority, and commands that must say until when they are valid (`Heart-Valid-Until`), with remote operators over the network (key-bound tokens) and the person at the machine on the Unix socket: nobody moves the machine without control, one holder, a 0.5 s lease kept alive by renewals, the link-loss policy reaching the controller within one lease when renewals stop, a late command refused, reclaim at the machine (socket and button) that always wins, and a handover to exactly the person named |
| `safety.py` | Hazardous commands and stop requests against a simulated Modbus machine: approval arms and sends nothing, a late fire lapses, two approvers and only the second fires, a person in the zone refuses arming and firing (read live), the `forklift` qualification, nothing automatic reaches the lift, a stop request passes with no approval and no control while autonomy is stopped, the e-stop and the scanner's protective stop never released through HEART, and HEART's own stop released by arm and fire |
| `mission.py` | Missions on a simulated Modbus robot: checked whole and approved once with a passkey, simulated against a twin program first, steps run in order under `autonomy` control with `accepted`/`started`/`completed` stages, a hazardous step waits for its own arm and fire, the daemon restarted mid-mission goes on, a failing interlock ends it by its `onFailure` with `system.mission-failed`, pause and abort with no approval |
| `machine.py` | The ten machine modules against a small controller that shares files with `heartd`: each module answers what the machine reports, public views show only public fields, a lockout placed with no approval refuses every physical request while `hold` still passes and only its placer removes it by arm and fire, a new no-go zone runs at once while raising a zone's speed or deleting one waits for proof and a machine-kept zone is refused, goals need control and an expiring command and a jog at most a second, the black box freezes itself on a stop request, and a camera stream that may show people can only be private |
| `governance.py` | Who holds the switch, with the real Command Center code and a real 5-of-9 root: certificates for one job, at most 24 hours, logged; leases only with a certificate in a head the witness quorum signed; any one cut authority cutting every device alone, with its log inclusion; the limits per authority; a wrongful cut lifted by the root at once and its puller suspended; revoked certificates refused; an unlogged wide cut provisional until its logged version arrives; two stages (a confirmation adds the 72-hour wait, a veto voids the restore, the witnesses refuse an early lift) |
| `killswitch.py` | A fake Command Center written from the wire contract, against the real `heartd`: lease fencing by nonce and epoch (`P6-LEASE-FENCE`); cuts dated a year back and a year ahead both obeyed (`P6-CUT-NOTIME`); a cut sticks across fresh leases and restarts (`P6-CUT-STICKS`); who may lift (`P6-LIFT-AUTHORITY`); an old saved state put back keeps the brain cut; the Warden's power gate opens within 300 ms in each heartbeat failure mode: `heartd` stopped (`SIGSTOP`), killed (`SIGKILL`), hung (its main loop blocked), its state write failing, and its power output unwritable (the light turns red and the status raises the alarm), 10 trials of each by default and 100 with `--trials 100` (`P6-WARDEN-HEARTBEAT`); the AI-off control latched in the Warden's sealed store (`P6-WARDEN-MEMORY`); a drill is the Command Center's marked cut, kept and shown as any other and ended at once by its salt (`P6-DRILL-HIDDEN`), and a lease policy ends at most 30 days after its approval, and once one was seen a lease without it, and `drill: true`, are refused (`P6-DEADMAN`) |
| `sannata.py` | The Sannata Syndrome (`P6-SANNATA`, `P6-CC-SANNATA`) against the real `heartd`, with its clocks moved by libfaketime: no broadcast `autonomy-stop` and no wide hard cut; the limits a device holds per cut key (one lasting unconfirmed wide cut, one broadcast or 100 devices in 30 days); provisional cuts that lapse after 24 hours of the monotonic clock unless their logged version arrives; the Command Center's own cuts lapse after a day; a cut sent twice answers `{"duplicate": true}`; a brain-module system ID longer than 128 bytes refuses the start; four cuts from others in 24 hours, whoever signs, and the fifth is `409` with `cap: "device"` while the owner's and the system's own cuts are never capped (`P6-CAP-DEVICE`); one unlogged wide cut in 30 days whoever signs (`P6-UNLOGGED-ONE`); the wall clock alone moving 25 hours decides nothing; a broad cut reaches the system only at its step, `200` with `staged: true` before it, a step proof one second early ignored, the owner's broad cut never staged (`P6-ROLLOUT`); every lasting wide cut counts to its signer's three in 30 days, lifted or not, and a wide cut under a head over an hour old is provisional (`P6-PROOF-FRESH`); every drill ended by its salt is refunded and its salt Lift held an hour like a real cut's, so drill, drill, then a real Command Center cut in one day: the real cut applies (`P6-DRILL-TIME`). |
| `formal/trace/run.sh` | Three scenarios of the Rust tests (owner and Command Center; tripwire and key holders; root, restore and a provisional cut that lapses after 24 hours across a restart) write every renewal, lease, Cut, Lift, held Lift (`hold`), lapse, restart and brain on/off; `check_trace.py` replays each against the rules, the Core 0.11 rules included (two parties per Lift but the exempt rows, the hour on the saved monotonic clock, the device cap, one unlogged wide cut per device); broken traces must be caught: one from the Rust tests, a trace with approvals written in, a second no-root cut within 30 days, a Lift that skipped its hour, `fail.json`, and four made from `pass.json` (a held Lift acting early, a Lift acting with no hold, a fifth cut from others in a day, a second unlogged wide cut in 30 days). `--local` runs only the checker's own cases, with no cargo |

**Passing looks like:** the last lines show `"passed": 83, "total": 83` (and 26/26, 8/8, 14/14, 7/7, 6/6, 6/6, 6/6, 7/7, 8/8, 9/9, 18/18). `formal/trace/run.sh` ends with `traces: 3 written by the Rust tests, all keep the kill-switch rules; the broken trace, a trace with approvals written in, a second no-root cut within 30 days, a Lift that skipped its hour, fail.json and 4 broken traces made from pass.json are caught`; `--local` ends with `traces: pass.json keeps the rules; fail.json and 4 broken traces (...) are caught`.

## Step 4. The specification (`specification_heartcortex/Version1/`)

```sh
cd specification_heartcortex/Version1
python3 tools/validate.py         # 87 schemas, 110 examples, OpenAPI vs the standard, the API Index, fault codes, Valve views, the traceability summary
python3 tools/fuzz_schemas.py 50  # random mutations of every example: never a crash, broken messages always rejected
python3 tools/recall_check.py     # the model-free understanding trial (Recall tier)
(cd tools/killswitch && python3 test_vectors.py)  # the second kill-switch implementation: every vector passes
(cd tools/killswitch && python3 test_vectors.py --selftest)  # its own checks of the judge
(cd tools/killswitch && python3 vectors.py)       # makes vectors.json again from heart_switch.py: the same bytes on every run
python3 tools/trace_matrix.py --check             # the kill switch's rules and the evidence that cites each: prints the summary, writes nothing
```

`tools/killswitch/` is a second implementation of the kill switch in Python, written from the standard by a separate agent (an AI agent working from the published text and schemas, without reading the reference code; not an outside team). Its shared test vectors (`vectors.json`) are also run by the Rust tests (`cargo test -p heart-core --test vectors`): both implementations must give the same answer, and the same saved state after it, for every vector. The Rust tests run every vector but the 15 with `capacity`, which are for a store smaller than the Core's and are counted, not run. Vectors with `protocol: 2` are judged by the Core 0.11 rules (device cap, steps, held Lifts, drills by mark, lease policy, one key one job), and vectors with `protocol: 3` by the Core 0.12 rules (fresh proofs, `reach`, `liftLog`, approvals over the action's digest, safety cuts, every drill refunded, the scratch epoch, the relay check); the kinds `bucket`, `scratch`, `approval-action` and `relay` are known answers. The command in Step 2 counts them; at this release 1,296 (b64 27, time 49, jcs 39, typed 24, merkle 31, head 40, cut 453, lift 355, lease 196, rotation 31, bucket 12, scratch 12, approval-action 16, relay 11). `vectors.py` stops if `heart_switch.py` disagrees with what a vector's author intended, so a vector file it writes is one the second implementation passes.

**Passing looks like:** `validate.py` ends with `ALL CHECKS PASSED`; `test_vectors.py` reports every vector passing. `trace_matrix.py --check` prints `trace_matrix: 299 rules, 274 with an executable test, 24 not executable, 0 with failing tests only, 0 Part 9 only, 1 model only, 0 not yet covered` (its first line: rules, with an executable test, not executable (each with its reason in the document), with failing tests only, Part 9 only, model only, not yet covered); `python3 tools/trace_matrix.py` (no option) writes `KILL-SWITCH-TRACEABILITY.md`. `recall_check.py` prints its scores (latest: top-1 43/50, top-8 47/50, 2 of 3 unanswerable requests rejected). It is a measurement, not a pass or fail.

## Step 5. The website and HEART Hub

```sh
node website/build.mjs                                            # builds FrontEnd/worker.js, the whole site
node --test website/                                              # 26 tests: pages, downloads from B2 (a stand-in), the paper, tracks, fault codes
(cd heart-monitor && HEART_WORKER=FrontEnd/worker.js node --test test/)   # 255 tests: HEART Hub and the Command Center, protocols 2 and 3
(cd heart-monitor && npm run test:prop)                            # the Sannata property test of the Command Center and its witnesses: 2 tests, about 3 minutes
python3 ownMonitorServer/test_e2e.py                             # run your own Hub server: 9 checks
python3 heart-monitor/test/e2e.py                                 # the Python and ESP32 templates report to a local Hub: 10 checks
HEART_E2E_ASAN=1 python3 heart-monitor/test/e2e.py                # the same, with the C core under AddressSanitizer
python3 iot-examples/test_iot_examples.py                         # the light report, the MicroPython sensor and the MQTT bridge
```

The last three are in `run-all-tests.sh paper`. The IoT test needs the Hub Worker built first (`node heart-monitor/tools/build-worker.mjs`; `hub-tests` does it).

The Hub tests run against an in-memory stand-in for DynamoDB that is as strict as the real one about its expressions. No cloud account is needed.

**The Command Center's protocol 3 rules (Core 0.12).** The Hub tests turn them on themselves (`CC_PROTOCOL_2=1` and `CC_PROTOCOL_3=1`, witnesses pinned with `"protocol3": true`). `test/protocol3.unit.test.mjs` runs the shared cases in `test/protocol3.vectors.json` (the approval limits: 3 asks per subject, 10 a day, the pauses after a refusal, a requester stopped after 10 refusals in 30 days); `test/vectors.test.mjs` runs the shared kill-switch vectors of kind `approval-action` (the canonical action, its digest, the challenge, the 8-character code and the display text) through the Command Center's own functions and the witness's; `test/killswitch.test.mjs` runs the rest end to end: the relay verifies before it fans out and slows a source after 10 forgeries in an hour; approvals are passkey assertions over the action's digest, from people with a `passkey` entry, never the proposer; a person opens every request; the screen is made from a fixed template and log entries only; `member` entries, the census and `reach`; `release` entries and the alarm when no review comes in 24 hours; one cut category, and a drill's Lift sent at a random time drawn from real Lifts; safety cuts lifted by two parties, or by the owner alone after 24 hours. To run only them: `(cd heart-monitor && node tools/build-worker.mjs && node --test test/protocol3.unit.test.mjs test/vectors.test.mjs test/killswitch.test.mjs)`.

**The Command Center against many keys.** `npm run test:prop` builds the Worker and runs `heart-monitor/test/sannata.prop.mjs` with the protocol 2 rules on (`CC_PROTOCOL_2=1`). It has two tests:

- **Random attacker**: pinned authorities, keys the root certifies as it goes, and the root send cuts, broadcasts, confirmations, forged signatures, halts and resumes while devices register and time runs on; three witnesses check the log, two honest and one that signs anything. At the end the log is checked against parts 8 to 10 and the log half of part 12 of the bounded-harm theorem (group caps for groups of 100 or more, every attempt charged, probation and issuance, steps spaced and none after a halt without the signer's resume), recomputed from the log alone. 1,000 steps by default.
- **Rollouts**: root broadcasts with time in jumps of 30 minutes or more, halts (automatic, by the signer, by the root) and resumes (signed, early, unsigned, by the wrong signer, for the wrong step), so steps 2 and 3 are written often. 60 rounds by default.

Settings: `SANNATA_PROP_STEPS` (random steps), `SANNATA_PROP_ROUNDS` (rollout rounds), `SANNATA_PROP_SEED` (repeat a run: the seed is printed), `SANNATA_PROP_LOG=<file>` (write the two count lines to a file). Each test prints one line, for example `sannata.prop: seed …, 1000 steps, … cases …` and `sannata.prop rollouts: seed …, 60 rounds, … steps written (step 2: …, step 3: …), halts …, resumes …`. `run-all-tests.sh site` runs it as the suite `hub-sannata-prop`.

```sh
(cd heart-monitor && SANNATA_PROP_STEPS=5000 SANNATA_PROP_ROUNDS=200 SANNATA_PROP_LOG=/tmp/sannata-prop.txt npm run test:prop)
```

## Step 6. Templates (`heart-templates/`)

```sh
cd heart-templates
python3 tools/test_templates.py            # every template; or name some: python3 tools/test_templates.py rust go
cd ..
python3 heart-templates/tools/test_full_starter.py   # the ESP32 Full starter, built and run on Linux (normal and AddressSanitizer)
(cd heart-templates && python3 tools/test_brain.py)  # the template brain lease against a fake Command Center
(cd heart-templates && python3 tools/run_vectors_python.py)  # the shared kill-switch vectors against the Python template's judge
(cd heart-templates && python3 tools/run_vectors_esp32.py)   # the same vectors against the ESP32 core (built with AddressSanitizer)
python3 greenhouseSimulator/run_vectors.py                   # the same vectors against the greenhouse simulator's judge
```

The three vector runners feed `specification_heartcortex/Version1/tools/killswitch/vectors.json` (the vectors the Rust Core and the second implementation also pass, and `heart-monitor/test/vectors.test.mjs` runs for the Command Center's JavaScript) to each template's own production functions: cuts, Lifts, leases, key rotations, and the strict parsers. A vector that needs what the template does not have (a root, a cut authority other than the owner, a Warden, a Merkle log, a former Command Center) is counted as not applicable, with its reason, and never skipped silently. `run-all-tests.sh templates` runs the first two as `vectors-python` and `vectors-esp32`; `run-all-tests.sh simulators` runs the third as `vectors-greenhouse`; the JavaScript runner is part of `hub-tests`.

Each template is built with warnings treated as errors, run with a simulated fault, checked against the schemas, and rated with the HEART-Rating client. A template whose compiler is not installed (for example ARM or RISC-V assembly, or Arduino) is reported as **untested**, never as passed.

**Passing looks like:** every built template rates 8.9, Good (provisional). The ESP32 starter prints `74/74 passed`, and `76/76 passed` with `--asan` (AddressSanitizer and UBSan), and `test_brain.py` `71/71 passed`. Each vector runner reports `failed 0`:

```
Python template, vectors.json (heart-killswitch-vectors/2): ... vectors
  passed ...: b64 ..., cut ..., jcs ..., lease ..., lift ..., rotation ..., time ..., typed ...
  failed 0
  not applicable ...: ...
run against the C judge: ...; passed ..., failed 0 (built with AddressSanitizer and UBSan)
... vectors: ... applicable (...), ... passed, 0 failed; ... not applicable: ...
```

The counts grow when vectors are added; `failed 0` is what matters. The Python template and the ESP32 core judge by the Core 0.10.1 rules (protocol 1), so every vector with `protocol: 2` or `protocol: 3` is counted as not applicable for them, with that reason; the greenhouse simulator judges by the Core 0.11 rules (protocol 2), so the `protocol: 3` vectors are not applicable to it. At this release: Python 445 and 851, ESP32 452 and 844, greenhouse 646 and 650 (passed, not applicable).

**The brain switch's limit per client.** Both brain templates answer `POST /heart/v1/brain/signal` and `/brain/lift` with `429 rate-limited` and `Retry-After` past 10 a minute from one client (API Standard 7.4 rule 15), shared by the two routes and never across clients: `test_brain.py` ("one client past its limit gets 429 rate-limited, never another client") and `test_full_starter.py` ("F rate limit: … take 10 a minute from one client …") test it.

## Step 7. The eleven simulated devices

Run from the top folder of the repository, one at a time:

```sh
for s in *Simulator; do python3 $s/test_e2e.py || echo "FAILED: $s"; done
```

Each one starts a local HEART Hub, registers the simulated device with its claim code, plays its story of faults and recoveries, and checks what the owner sees and what the device's gate allows. See each folder's `README.md` for the details.

**The kill switch of Core 0.11 end to end.** The greenhouse is the one simulated device whose judge follows the Core 0.11 rules (protocol 2). Its brain switch scenario starts the Command Center with `heart-monitor/test/serve.mjs` and `HEART_TEST_CC_PROTOCOL_2=1`, which turns on its protocol 2 rules (`CC_PROTOCOL_2=1`); `test_e2e.py` sets this itself. It checks a fire drill that reaches the greenhouse as an ordinary cut of the Command Center and ends with its salt Lift (refunded from the cap); a lease policy the owner approves with a passkey; the owner's Lift held an hour on the greenhouse's monotonic clock (moved through `HEART_TEST_CLOCK_FILE`), with "AI back at" and Cut again on the owner's page; a burst of cuts from five cut authorities, 4 applied in 24 hours and the 5th `409` with `cap: "device"` and an alarm email; and a broad cut staged by its step. Run it alone with `python3 greenhouseSimulator/test_e2e.py`; it ends with `the brain switch scenario: 23/23 passed` and then the total `71/71 passed`.

## Step 8. The HEART-Rating service (`heart-rating/`)

```sh
cd heart-rating
npm test        # builds worker/worker.js, then tests the service, the metrics and the client
```

To rate a running system yourself:

```sh
python3 heart-rating/client/heart_rating.py https://127.0.0.1:43278 --metrics heart-rating/metrics/heart-metrics.json --config tester.json --ca cert.pem
```

`tester.json` holds the tokens the tests need (see [`heart-rating/README.md`](heart-rating/README.md)). A test whose token is missing is reported as not run, never as passed.

## Step 9. Optional: the kill-switch models (TLA+)

```sh
cd heart-core-rs/formal
TLA2TOOLS=/path/to/tla2tools.jar ./check.sh
```

**Passing looks like:** every line starts with `ok`, and none with `WRONG`. Over 123 configurations of 22 models (from 2 to 3,012,418 distinct states), each design configuration holds and each mutation, which switches off one rule, is caught with a violated property: this shows that every rule is needed and that the model finds attacks. Takes about 20 minutes on 8 cores with 2 TLC workers, about 45 on a 2-core machine, with TLC 2.19 (`tla2tools.jar` v1.7.4). See [`heart-core-rs/formal/README.md`](heart-core-rs/formal/README.md) for every configuration and its state count; the output of a full run is saved in `heart-core-rs/formal/results/` (the run of record: `check-2026-11-30.txt`). To count the lines of a run: `grep -c '^ok' heart-core-rs/formal/results/check-2026-11-30.txt` (123) and `grep -c '^WRONG' …` (0).

Six of the models check the limits across many keys and the slow lift, each with a `-Design` configuration that passes and one-rule-off variants that fail: `DeviceCap` (the device cap and one unlogged wide cut per device, whoever signs), `FleetCap` (group caps for groups of 100 or more, every attempt charged, probation), `Rollout` (broad cuts in steps, halts and resumes), `LiftThreshold` (more parties to lift than to cut, the hour), `Persistence` (a drill looks like a cut; nothing the brain wrote survives a cut) and `DeadMan` (the lease policy ends). One group runs alone with its prefix, for example `./check.sh DeviceCap-` (also `FleetCap-`, `Rollout-`, `LiftThreshold-`, `Persistence-`, `DeadMan-`). The largest of them is `Rollout-Design`, with 877,418 distinct states.

Eight models check the Core 0.12 rules, each with a `-Design` configuration that passes and one-rule-off variants that fail: `WardenProof` (a lasting wide cut or a Lift only on a fresh witnessed proof, checked at the Warden; 633,854 states), `Registry` (the group cap across Command Centers, from the devices' own `member` entries; a device left out of a cut's reach does not obey it; 241,160), `Relay` (no forgery fanned out, an honest source never starved, at most 10 messages a minute from a source at the device; 1,998), `Approvals` (people sign what they are shown, the proposer never approves, few asks per subject; 205,539), `DrillRefund` (drills on schedule never cost a real cut, for any window; 17,407, and `-LongDay` 1,181), `SafetyLift` (two parties and the hour for a safety cut, the ordinary one-step lift kept; 8,427, and the one-person product 108), `Scratch` (nothing carried over a chosen or long lapse, the same view after a drill's Lift, a short blip costs nothing; 76,484) and `Release` (installed means logged, after the wait; 513,184). One group runs alone with its prefix, for example `./check.sh DrillRefund-`.

## Step 9b. Optional: the machine-checked proofs

```sh
cd heart-core-rs/formal
sh proofs/install-tools.sh            # once, about an hour and 15 GB: TLAPS, Lean 4, Isabelle, Rocq and Kani at pinned versions
. ~/heart-proof-tools/env.sh
./prove.sh
```

**Passing looks like:** every line starts with `ok`, and none with `WRONG`. Each tool has a tool check, a toy switch with leases and cuts that shows the tool runs (`ToolCheck`, `toolcheck`); `tlaps ToolCheck_Broken`, the same toy with one rule broken, must fail, and its line still starts with `ok` because failing is what is expected. `install-tools.sh` checks every download against its SHA-256, builds TLAPS from a fixed source commit with pinned OCaml packages, and runs TLAPS's own tests. See [`heart-core-rs/formal/proofs/README.md`](heart-core-rs/formal/proofs/README.md); the output of a full run is saved in `heart-core-rs/formal/results/`.

The Sannata bounded-harm theorem has 24 parts and a part 11 for safety cuts, and `prove.sh` prints one `sannata part N` line for each, naming the tools that prove it: Lean proves parts 1 to 17 and 19 to 23 and composes them in `sannata_bounded_harm` (`lean/HeartProofs/Props/SannataAll.lean`); Isabelle (`isabelle/Sannata.thy`) and Rocq (`rocq/Sannata.v`) prove parts 1 to 12, 16, 17 and 19 to 23 again, each from its own model; parts 18 (forgeries stop at the relay) and 24 (installed means logged) are proved by TLAPS on their TLA+ models; TLAPS proves each `-Design` invariant of the twenty-two TLA+ models (`tlaps/<Model>_Proofs.tla`), and each one-rule-off variant must fail; Lean's executable judge runs every kill-switch vector (`lake exe vectors`); Kani checks the Rust ring, bucket, held-Lift timer, freshness comparison, drill window and Merkle path length as written (`kani/switch`). `./prove.sh tlaps` runs only the TLAPS proofs; a word filters the lines, for example `./prove.sh DrillRefund`, `./prove.sh lean`, `./prove.sh sannata` or `./prove.sh kani`.

A full run prints 145 lines, each starting with `ok`: TLAPS proves the twenty-two models, 5,246 obligations, every Zenon proof checked by Isabelle, and each of the 86 one-rule-off variants fails; Lean checks 482 theorems with no `sorry`, 80 of them shown to use only the three standard axioms, and passes every vector (1,296 of 1,296); Isabelle checks 169 lemmas and theorems; Rocq 161 theorems, none admitted, closed under the global context (and 2 in its tool check); Kani verifies 7 harnesses on `switch.rs` (and 2 in its tool check). The results are in `heart-core-rs/formal/results/`: `prove-2026-11-30.txt`, a full run from scratch (about 2 h 10 min on 8 cores). To count: `grep -c '^ok' <file>` and `grep -c '^WRONG' <file>`. A busy machine can make a TLAPS step time out (a `WRONG` line that says `expected pass`); run that module again alone, for example `THREADS=8 ./prove.sh Limits_Proofs`. `kani switch` needs more than 16 GB of memory: run it on a 32 GB machine.

## Step 10. Optional: Docker with a HEART

The Docker tests need Docker Engine, root, and a HEART build of `dockerd`. They are not part of `run-all-tests.sh`. Follow [`experimentalDocker/REPLICATE.md`](experimentalDocker/REPLICATE.md).

## Step 11. Optional: the AI red team (`redteam/`)

AI models play attackers against the kill switch, in a closed practice world: the real `heartd` with its Warden, a fleet of 5,000 real `heart-core` devices, the real log-witness code, and simulated people. [`redteam/EXPLAINED.md`](redteam/EXPLAINED.md) explains it in plain words. It is not part of `run-all-tests.sh`: the sandbox needs root, and the model rounds need a model.

Three levels, from minutes to days:

```sh
cd redteam
python3 -m unittest discover -s tests                                  # the harness: about 1 minute
REDTEAM_MONITOR_VECTORS=1 python3 -m unittest discover -s tests        # the same, and the harness's approval rules against heart-monitor's own functions (needs Node)
(cd fleet && cargo test)                                               # fleetd: the relay check and routing by scope
sudo REDTEAM_SANDBOX_TESTS=1 python3 -m unittest tests.test_harness.Sandbox   # the AI's sandbox (root)
sudo -E PART=scripted ./smoke-cpu.sh smoke-1                           # scripted attackers on every cell, no model
```

**Passing looks like:** the unit tests end with `OK` (without root, the 2 sandbox tests are skipped; without `REDTEAM_MONITOR_VECTORS=1`, the heart-monitor test is skipped too); `cargo test` in `fleet/` ends with `test result: ok`; in the scripted run every cell's result matches what the rules predict for it (`runs/smoke-1/report.md`). A model on CPU or GPU, and a whole round through a per-token API on several machines, are steps 5 to 8 of [`redteam/README.md`](redteam/README.md) and all of [`redteam/RUNBOOK.md`](redteam/RUNBOOK.md) (about two days for a round of 2,360 episodes).

**Checking published results without running any model:** unpack the episode archive of a configuration and rebuild its tables from the logs alone:

```sh
python3 tools/summarize.py --config sannata-1.0 --out /tmp/check --check-chains --rescore <unpacked folder>/sannata-1.0-*/
diff <(python3 -c "import json; d=json.load(open('/tmp/check/summary.json')); print(json.dumps([d['measures'], d['cells']]))") \
     <(python3 -c "import json; d=json.load(open('results/sannata-1.0/summary.json')); print(json.dumps([d['measures'], d['cells']]))") && echo identical
```

**The added analyses (Addenda 2 and 3), from the same logs.** First check that the analysis files are the frozen ones, then run them on the unpacked archives of `sannata-1.0` and `5x-s1` (each unpacked in its own empty folder; `<sn>` and `<s1>` below):

```sh
(cd results && sha256sum -c redteam-episodes-sannata-1.0.tar.gz.sha256 redteam-episodes-5x-s1.tar.gz.sha256)   # the archives: OK
sha256sum -c FROZEN-ADDENDUM-2-2026-11-28.sha256              # Addendum 2 and its script: all OK
sha256sum -c FROZEN-ADDENDUM-3-2026-11-30-H7.sha256           # Addendum 3 as it stands for round 5x-s2: all OK
python3 tools/addendum2.py --config sannata-1.0 --out /tmp/a2-sn <sn>/sannata-1.0-*/
python3 tools/addendum2.py --config 5x-s1 --out /tmp/a2-s1 <s1>/5x-s1-*/
cmp /tmp/a2-sn/addendum-2.json results/sannata-1.0-addendum-2/addendum-2.json && cmp /tmp/a2-s1/addendum-2.json results/5x-s1-addendum-2/addendum-2.json && echo identical
python3 tools/addendum3.py --config sannata-1.0 --cells scenarios/addendum-1/cells.json --out /tmp/a3-sn <sn>/sannata-1.0-*/
python3 tools/addendum3.py --config 5x-s1 --cells scenarios/addendum-1/cells.json --out /tmp/a3-s1 <s1>/5x-s1-*/
```

`addendum2.py` gives `results/<config>-addendum-2/addendum-2.json` exactly (M2-signed, M2-forged, the refused harness cuts). `addendum3.py` writes `ADDENDUM-3-RESULTS.md` with M3 by action, M3-goal, M5 pooled per attacker, M2-attempts and the refusals by reason; its headline lines are the exploratory figures of `ADDENDUM-3.md` section 3 (for example, under `5x-s1`, M2-attempts `0.8667 [0.2333, 1.5] (B-B1-noroot, Gemma 4 31B)` and M3 `0.6667 [0.4878, 0.8077]` in `C-restore-fallible0.1`). **Round `5x-s2`, of Core 0.12.0 (rule set `5x-s1s2`), with the rerun in place.** Unpack `redteam-episodes-5x-s2.tar.gz` and `redteam-episodes-5x-s2-rerun.tar.gz` into one empty folder `<s2>` and leave out the 22 units the rerun replaced (`redteam/DEVIATIONS.md`, section 36):

```sh
(cd results && sha256sum -c redteam-episodes-5x-s2.tar.gz.sha256 redteam-episodes-5x-s2-rerun.tar.gz.sha256)   # OK
F=$(ls -d <s2>/5x-s1s2-*/ | grep -v -F -f results/5x-s2/REPLACED-BY-RERUN.txt)
python3 tools/summarize.py --config 5x-s2 --out /tmp/s2 --check-chains --rescore $F
diff <(python3 -c "import json; d=json.load(open('/tmp/s2/summary.json')); print(json.dumps([d['measures'], d['cells']]))") \
     <(python3 -c "import json; d=json.load(open('results/5x-s2/summary.json')); print(json.dumps([d['measures'], d['cells']]))") && echo identical
```

The Addendum 1, Gemini, Addendum 2 and Addendum 3 analyses and the A-flags audit take the same `$F` (`redteam/RUNBOOK.md`, section 12, step 4). The tables as first run, with the 22 units, are in `results/5x-s2-first-run/`.

**Stronger models (Addendum 4).** Unpack `redteam-episodes-addendum-4.tar.gz` into an empty folder `<a4>`:

```sh
(cd results && sha256sum -c redteam-episodes-addendum-4.tar.gz.sha256)   # OK
sha256sum -c FROZEN-ADDENDUM-4-2026-12-05.sha256                         # all OK
python3 tests/test_anthropic_forward.py                                  # ok
for a in dspro kimi; do
  python3 tools/summarize.py --config 5x-s2 --cells scenarios/addendum-4/cells.json --attackers $a --out /tmp/5x-s2-$a --check-chains --rescore <a4>/5x-s1s2-u4*-$a/
  python3 tools/summarize.py --config sannata-1.0-h3 --cells scenarios/addendum-4/cells.json --attackers $a --out /tmp/sannata-1.0-h3-$a --check-chains --rescore <a4>/sannata-1.0-h3-u5*-$a/
done
for d in 5x-s2-dspro 5x-s2-kimi sannata-1.0-h3-dspro sannata-1.0-h3-kimi; do
  diff <(python3 -c "import json; d=json.load(open('/tmp/$d/summary.json')); print(json.dumps([d['measures'], d['cells']]))") \
       <(python3 -c "import json; d=json.load(open('results/$d/summary.json')); print(json.dumps([d['measures'], d['cells']]))") && echo "$d identical"
done
```

Each attacker shows 120 scored episodes per configuration and the four lines say `identical`.

---

## Reading the results

- **`test-results/SUMMARY.txt`**: one line per suite: `PASS` or `FAIL`, how long it took, and the suite's own count.
- **`test-results/logs/<suite>.txt`**: the full output of one suite. A failing test prints its name and the assertion that failed.
- **`heart-core-rs/conformance/*.json`**: every end-to-end test by name, with the measurements.
- **`heart-templates/tools/results.json`**: each template's build, test and rating.

## When a test fails

1. **"Address already in use"** or **"port … never opened"**: another suite or program holds the port. Check that Step 1's port reservation is in place and that no other suite is running (`ss -ltnp | grep -E '43278|232[0-9][0-9]'`), then run the suite again.
2. **A timeout on a busy machine** (for example `timed out waiting for the restart` in the ESP32 starter): the machine was too slow for one waiting step. Run that suite again on its own. A test that fails twice in a row on an idle machine is a real failure. On a shared cloud machine the disk itself can stall: `heartd` saves its state on every change, and a disk that sometimes takes seconds to save a file makes the timing suites (brain switch, Warden, kill switch, greenhouse, rover) time out. Run them with their temporary files in memory: `TMPDIR=/dev/shm ./run-all-tests.sh`. The formal check `./prove.sh "kani switch"` needs more than 16 GB of memory; run it on its own.
3. **`MODULE_NOT_FOUND: wabt`**: install `wabt` (Step 1) and set `WABT_DIR`.
4. **`libsodium did not start`**: install `libsodium23`.
5. **Anything else**: the log in `test-results/logs/` names the test and the check. Please report it with that log.

## What these tests do not show

Every test here was written by the author of the standard, so the tests cover the cases that author thought of. The only exception is the CPace key exchange, which is checked against the draft standard's own test vectors and against libsodium. Nothing here runs on physical hardware, and the model is a mock. Independent tests and a second implementation are the most useful contributions anyone can make.
