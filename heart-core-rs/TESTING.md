# Testing HEART Core

## Everyday

```sh
cargo test --workspace                         # unit, behaviour, Trial and property tests (about 30 s)
cargo clippy --workspace --all-targets -- -D warnings
```

## Property and fuzz tests (Stage 1 of the test plan)

The property tests generate thousands of random cases and check rules taken
from the specification (Part 6, Sections 2 to 4 and 6; Core Standard,
Section 7; API Standard, Section 4).
They use [`proptest`](https://crates.io/crates/proptest) on stable Rust; no
nightly, no `cargo fuzz`.

| File | What it checks |
|---|---|
| `crates/heart-core/tests/prop_gate.rs` | The gate alone, for every input, and against all 480 published vectors (`spec/1.0/conformance/gate.json`, a copy of `spec/core/conformance/gate.json`). The gate inside the Core, through `POST /capabilities/{name}/invoke` and through Playbooks: random risk, physical, `callers`, initiator, allowlist entry (target, initiators, per-argument envelope with `min`/`max`/`maxStep`), current values, arguments, mode, Autonomy Level and stop. The outcome must equal the gate as Part 6, Section 2.3 writes it, and each safety rule is also asserted on its own. Approvals: random approver kind, principal and proof; the digest must be SHA-256 over RFC 8785 JSON, and any change to the arguments changes it. |
| `crates/heart-core/tests/prop_trials.rs` | Random stories of Proposals, device answers (some failing), samples, time, approvals, denials, stop, restarts, guard states and a person changing the value by hand. After every event: only the allowed state changes; final states never change; `previous` is exactly what the Core knew before step 1; the undo restores exactly that; a body with `previous` is refused; automatic steps stay inside the envelope; `maxPerDay` and `cooldownSec` hold; guards hold at the moment of sending; after stop only the undo is sent; `kept` only when every `expect` held, after the step, by its own `withinSec`, and the longest `undoIf.withinSec` has passed. |
| `crates/heart-core/tests/prop_valve.rs` | Random messages of every type in the privacy table, with unclassified fields, random `privacy` siblings for `dynamic` fields and random owner classifications, at every clearance: the view equals the one Section 4.2 gives, holds nothing that was not in the message, no unclassified field below `private`, no `never-share` field, honest `heartredacted` and `heartprivacy`. |
| `crates/heart-core/tests/prop_robust.rs` | Hostile requests to every operation of the API Index (bad paths, query strings, bodies that are not JSON, deep nesting, huge numbers, `NaN`, unicode, injection strings, random callers and scopes): no panic, no `500`, every refusal a problem document, a malformed body refused, and nothing reaches the device unless the arguments are valid. Hostile Proposals, host reports, settings and saved state: no panic, nothing runs. Hostile device and model replies fed back through `Core::resume`: no panic. |
| `crates/heart-core/tests/prop_switch.rs` | The kill switch's judge against reference models written from API Standard 7.4: (a) adversarial Lifts mixing valid and broken parts (signer, `by`, epoch, review, holders, ownerSignature, root restore, waits, veto epoch, notAfter, witness counts, paths, log entries and order) must be accepted, held for the owner, or refused exactly as the who-may-lift table says; (b) interleavings of renewals, delayed / reordered / replayed / forged leases, cuts, lifts, rollbacks, restarts and clock jumps: brain usable only under a valid fresh lease and no full cut, the cut set and epoch equal the model's, a cut leaves only by its rightful lift or by lapsing; (c) the RFC 9162 helpers against a naive Merkle tree; (d) the held Lift's timer (API Standard 7.4 rule 13.1): random steps of the monotonic clock, restarts from the saved state and copies of the held Lift; the Lift acts exactly when an hour of the monotonic clock has passed since it was held, never earlier, and a copy changes nothing. `PROPTEST_CASES` sets (a) (default 300 each), (c) (512) and (d) (256); `HEART_INTERLEAVE_CASES` sets (b) (48). |
| `crates/heart-core/tests/vectors.rs` | Every vector of the independent kill-switch implementation (`specification_heartcortex/Version1/tools/killswitch/vectors.json`, format `heart-killswitch-vectors/2`, 1,296 vectors) through the Core's own entry points: a Core is built from a Card made of each vector's `pins` and `config` (the Core derives its facts itself), its saved switch state is loaded from `state`, and the result, the refusal's forgery class and the state after (`stateAfter`) must all be equal. None is skipped, except the 15 with `capacity`, which are for a store smaller than the Core's (API Standard 7.4 rule 9.4) and are counted: 1,262 run, 0 fail. The vectors with `protocol: 2` and the 154 with `protocol: 3` are all judged by the Core 0.12 rules; the bucket, scratch-key, approval-action and relay known answers are checked against `switch::bucket`, `warden::scratch_key`, `switch::approval_action` and `switch::relay`. |
| `crates/heart-core/tests/prop_sannata.rs` | The Sannata Syndrome (Command Center 1.0, Section 4.6; API Standard 7.4 rules 9 to 16; Part 9 `P6-SANNATA`, `P6-CAP-DEVICE`, `P6-UNLOGGED-ONE`, `P6-ROLLOUT`, `P6-LIFT-TWO-KEYS`, `P6-LIFT-COOLING`, `P6-DRILL-HIDDEN`): an attacker with every key short of the root sends random cuts (every kind and scope, logged or not, broadcast, with step proofs on time or early, dated back or ahead, marked or not), drills and their salt Lifts, confirmations, resends and Lifts, while a persuaded owner sometimes gives the owner's part, the owner and the system cut, leases arrive, the Core restarts and both clocks step. Its keys: twelve cut authority keys (eight pinned: three for `all`, two for this device's fleet, one for another fleet, one for this device, one for its owner; four the root certified: two for `wide-cut`, two for `cut`), the Command Center's cut key with its root certificate and its lift key, and two of the three witness keys. After every step, parts 1, 2, 3, 5, 6, 7, 11, 12, 21 and 22 of the bounded-harm theorem hold on the Core's own state (its cut set, device ring, held Lifts, limit records and brain view); at the end of each case every cut is lifted by its rightful parties or lapses within a day. Default 64 cases. |
| `crates/heart-core/tests/counting_and_lifts.rs` | The Core 0.11 and 0.12 device rules (API Standard 7.4 rules 3.5, 9.7, 9.8, 10.6, 11, 11.1, 13.1, 13.2, 14, 15, 16 and 24; HEART Warden 1.0, Sections 5 rule 11, 6.2 rules 8 and 9, 6.3 rule 5 and 8 rule 4), in the Core and in the software Warden: the device cap whatever the number of keys, on the monotonic clock, and a profile's lower cap; one unlogged wide cut per system whoever signs; broad cuts in steps and the bucket as the rule computes it; drills that look like cuts and end by their salt; every drill ended by its salt refunded, dated by when its cut was applied, and no 30 days holding more than 2 drills that left the device cap; a safety cut lifted by two parties, or by the owner alone after 24 hours; at most 10 switch messages a minute from one source; a chosen or long lapse erases the store; a complete Lift held an hour and kept across a restart; the exempt rows; the root path's hour; the lease policy's end; a wide-cut key retracting its own device cut; one key, one job; nothing the brain wrote survives a cut (the scratch key); the Warden shows a drill only after its salt. |
| `../specification_heartcortex/Version1/tools/fuzz_schemas.py` | Random mutations of every specification example and custom definition: validation never crashes; removing a required property, leaving an `enum`/`const`, or giving the wrong `type` (where that schema applies unconditionally) is always rejected; the reference Valve in `validate.py` never crashes on a valid message and its views stay valid. |

`crates/heart-core/tests/warden.rs` also holds a property test of the software Warden with a hostile host: while one of its own cuts stands (the AI-off latch, tamper, a confinement trap, a failed output, the watchdog, the end of auto mode, its limits on refused Proposals, the cut-only receiver), no sequence of host messages (leases the Command Center signs for any nonce, junk-signed leases, cuts and lifts, presence claims, inspection reports, link reports, counter steps, restarts from its store) restores power, the heartbeat or the runtime key. It runs 256 cases by default; the paper run uses `HEART_PROP_CASES=10000`.

`conformance/killswitch.py` measures the software Warden's heartbeat gate in five failures, each repeated (`--trials N`, default 10): heartd frozen (SIGSTOP), killed (SIGKILL), its main loop hung (an input file swapped for a named pipe with no writer, so reading it blocks the loop), a failed write of the Warden's sealed store (its directory made read-only), and an unwritable power output (the power file made read-only: the gate opens, the machine's light turns red and `GET /heart/v1/brain` shows the Warden's light `red`). The worst case of each is in `conformance/killswitch-results.json` (`measured.heartbeat`); the 100-trial run is kept in `test-results/logs/heartbeat-100.txt`. heartd's unit tests cover both failed writes (`a_failed_store_save_or_power_write_is_the_wardens_own_cut_and_a_red_light`).

Case counts are set by `HEART_PROP_CASES` (or `PROPTEST_CASES`) for every
property; the defaults (256 to 1024) keep `cargo test` quick.

```sh
HEART_PROP_CASES=20000 cargo test -p heart-core --test prop_gate --test prop_trials --test prop_valve --test prop_robust
HEART_PROP_CASES=20000 cargo test --release -p heart-core --test prop_sannata   # the Sannata attacker, twelve keys and the Command Center (default 64 cases)
PROPTEST_CASES=2000 cargo test --release -p heart-core --test prop_switch       # with the held Lift's timer across restarts (d)
PROPTEST_CASES=250000 cargo test -p heart-core --test prop_switch   # 10^6 adversarial lifts (4 x 250,000); hours in a debug build
HEART_PROP_STATS=1 HEART_PROP_CASES=1000 cargo test -p heart-core --test prop_trials -- --nocapture   # how many Trials end in each state
(cd ../spec && python3 tools/fuzz_schemas.py 400)   # mutations per example; HEART_FUZZ_SEED changes the seed
```

Run the long pass before a release: some failures need it. The panic on a
`PUT` body that is a JSON array was found only at 20,000 cases.

A failing property prints the smallest case it could find. Every
counterexample found so far is kept as a plain `regression_*` test next to
the property that found it.

## Proof of presence with the request

`prop_gate.rs::a_person_never_approves_their_own_action_afterwards` and the
property `a_person_alone_runs_their_own_request_with_proof_in_one_call` check
API Standard 6.3, rules 1 and 3: the client chooses the `actionId`, computes
the digest before sending, and sends the proof with the request; the person
who asked never approves the Action afterwards. The conformance suite's
`confirm()` follows the same flow over HTTPS with a WebAuthn assertion.

## Ownership, grants, fleet approvals and polled values

`tests/ownership.rs` checks API Standard 8.2, 13.2 rules 8 and 21 and 13.3:
grants hold each caller to its role, and the first and last owner grants
are kept; one fleet approval runs on each system it names, and is refused
when signed by another key, older than 300 seconds, for another system,
Action or arguments, by the caller, or for a physical Action without
`fleetPhysical`; Stop still refuses a peer's fleet request; a release, a
factory reset and a decommission have exactly the effects of the table; a
rule and a Trial's `expect` on a value polled over Modbus are judged.
`crates/heartd/src/channel.rs` tests the command channel: a signed fresh
command runs once; forged, stale, replayed and misdirected ones are refused.
`crates/heartd/src/pushed_subs.rs` tests the subscriptions the Gateway
serves for pushed systems: scope, key and sink checks, a repeated key,
each caller's own, nothing before the handshake, and deliveries filtered by
type, severity, pause, status and the subscriber's clearance.

## End to end

```sh
cargo build -p heartd                             # or --release
python3 conformance/run.py target/debug/heartd    # needs jsonschema[format], cryptography, openssl
python3 conformance/gateway.py target/debug/heartd
python3 conformance/killswitch.py target/debug/heartd --trials 100   # the heartbeat failures, 100 trials each (default 10); 9 tests
python3 conformance/warden.py target/debug/heartd      # the software Warden with the real Command Center: 14 tests
python3 conformance/sannata.py target/debug/heartd     # the Sannata Syndrome with libfaketime: 18 tests
sh formal/trace/run.sh                                 # traces of tests/trace.rs checked against the rules; --local for the checker alone
cargo build --release -p heart-wasm --target wasm32-unknown-unknown && node conformance/wasm.mjs
```

If a run is interrupted, a `heartd` it started can be left listening on
43278; later runs then fail with TLS errors, or heartd exits because the port is taken. `pgrep -a heartd` finds it.
