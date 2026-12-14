# Example 1: read the Core yourself, and its recorded tests

**What it shows.** In the episode ([S5-E42: The Reference Implementation in Rust, Part 1](../)), we open the
reference HEART Core, [`heart-core-rs`](../../../heart-core-rs/). You don't need Rust to check what the episode
says about it: every claim is a line you can find. Here you find, with `grep` and one-line Python:

- the approval gate, [`gate.rs`](../../../heart-core-rs/crates/heart-core/src/gate.rs): 109 lines, and *the one line*;
- `Risk::parse`, where an unknown risk name becomes the highest risk;
- the crate root, [`lib.rs`](../../../heart-core-rs/crates/heart-core/src/lib.rs): no standard library, unsafe code
  forbidden, the published API Index compiled in;
- the `Step` every call returns, and the daemon's loop that drives it;
- the recorded test results that check the gate and the claim by key exchange.

Nothing is built and nothing is changed.

## Prerequisites

- A shell with `grep`, `wc` and `awk` (Linux, macOS or WSL), and Python 3.8 or newer.
- The repository cloned (see [the training README](../../README.md)). No Rust toolchain is needed.

## Steps

Run the first command from this folder; every other command runs in `heart-core-rs/`.

**1. The gate: 109 lines, and the one line.**

```sh
cd ../../../heart-core-rs
wc -l crates/heart-core/src/gate.rs
grep -n "pub fn decide" crates/heart-core/src/gate.rs
grep -n "physical && matches" crates/heart-core/src/gate.rs
grep -n "_ => Decision::Approval" crates/heart-core/src/gate.rs
```

```text
109 crates/heart-core/src/gate.rs
83:pub fn decide(risk: Risk, physical: bool, kind: Kind, allowlisted: bool, mode: &str, level: u8) -> Decision {
94:    let risk = if physical && matches!(kind, Kind::Ai | Kind::Peer) { Risk::Destructive } else { risk };
91:            _ => Decision::Approval,
107:        _ => Decision::Approval,
```

Six inputs on line 83. Line 94 is the one line. Lines 91 and 107 are the two "ask a person" defaults: one for a
hazardous Action from an AI or a peer, one at the very end, for anything not matched.

**2. `Risk::parse`: unknown means the highest risk.**

```sh
grep -n -B1 -A7 "pub fn parse" crates/heart-core/src/gate.rs
```

```text
59-    /// Parses a risk name. Anything unknown is treated as the highest risk.
60:    pub fn parse(s: &str) -> Risk {
61-        match s {
62-            "read" | "none" => Risk::Read,
63-            "write" => Risk::Write,
64-            "hazardous" => Risk::Hazardous,
65-            _ => Risk::Destructive,
66-        }
67-    }
```

**3. The crate root: no `std`, no `unsafe`, the API Index compiled in.**

```sh
grep -n "no_std\|forbid(unsafe_code)\|include_str" crates/heart-core/src/lib.rs
python3 -c "import json; print(len(json.load(open('spec/1.0/api-index-1.0.json'))['operations']), 'operations in the compiled-in index')"
```

```text
17:#![cfg_attr(not(test), no_std)]
18:#![forbid(unsafe_code)]
70:pub const API_INDEX: &str = include_str!("../../../spec/1.0/api-index-1.0.json");
72:pub const PRIVACY_TABLE: &str = include_str!("../../../spec/1.0/privacy-table-1.0.json");
204 operations in the compiled-in index
```

204 is the 1.1 index: the 183 operations of the 1.0 API, which the Core answers, plus the 21 that 1.1 adds, which
answer `501`.

**4. The `Step`, and the daemon's loop.**

```sh
grep -n -A10 "^pub enum Step" crates/heart-core/src/core_impl.rs
grep -n "fn drive\|self.perform(&effect)\|core.resume(token" crates/heartd/src/runtime.rs
```

```text
361:pub enum Step {
362-    /// Finished.
363-    Done(Response),
364-    /// The host must perform `effect` and pass the result to [`Core::resume`].
365-    Effect {
366-        /// Identifies this effect.
367-        token: u64,
368-        /// What to do.
369-        effect: Effect,
370-    },
371-}
248:    fn drive(&self, mut step: Step, slot: Option<&Arc<Mutex<Option<String>>>>) -> Response {
260:                    let result = self.perform(&effect);
262:                    step = core.resume(token, result, now_ms());
1031:                let _ = core.resume(token, Err("busy".to_string()), now_ms());
```

Line 260 performs the effect; line 262 hands the result back with the token and the time, which the host supplies.

**5. The recorded test results.** The repository keeps the full output of its test runs. Read the workspace run of
release 0.13.0, and the end-to-end results:

```sh
grep "^test result" ../test-results/logs/final-check-core-2026-12-09.txt | awk '{p += $4; f += $6} END {print p, "passed,", f, "failed"}'
grep -E "test (gate_matches|the_gate_agrees|pake::tests::(ristretto|hmac)|a_claim_by_key)" ../test-results/logs/final-check-core-2026-12-09.txt
python3 -c "import json; r = json.load(open('conformance/results.json')); print(r['passed'], 'of', r['total'], 'end to end'); [print(t['passed'], t['name']) for t in r['tests'] if 'CPace' in t['name']]"
```

```text
709 passed, 0 failed
test pake::tests::hmac_sha512_rfc4231 ... ok
test pake::tests::ristretto255_vectors ... ok
test gate_matches_the_published_vectors ... ok
test the_gate_agrees_with_every_published_vector ... ok
test a_claim_by_key_exchange_never_sends_the_code ... ok
84 of 84 end to end
True Provisioning: claim by CPace key exchange, the code never travels; wrong tags count as wrong codes
```

**6. (Optional, needs libsodium.) The separate CPace client checks itself.** The end-to-end suite claims devices
with [`conformance/cpace.py`](../../../heart-core-rs/conformance/cpace.py), written from the draft in Python on
libsodium, sharing no code with the Rust Core. Run on its own, it checks itself against the draft's test vectors:

```sh
python3 conformance/cpace.py
```

```text
CPace test vectors: ok
```

If libsodium is not installed, this step stops with an error that it cannot load the library; skip it (on Debian
or Ubuntu the package is `libsodium23`).

## What to notice

- **The claims in the episode are lines of code.** 109 lines; six inputs; one line for physical Actions from an AI
  or a peer; a default that asks a person; unknown risk names parsed as `destructive`, never `read`.
- **The Core cannot drift from the standard's list of operations**: the index is compiled in with `include_str!`
  and used as the router, so a request the index does not list has no route.
- **`Step` is plain data.** The Core hands an effect out and waits; the host performs it and calls `resume`. The
  Core itself has no socket, no file and no clock.
- **Tests are records you can read**, not just a summary. The 0.13.0 workspace run lists 709 tests passed, 0
  failed; the book describes the 0.12.0 round, with 651
  ([`TEST-RESULTS.md`](../../../TEST-RESULTS.md)). Both include the gate's 768 published vectors and the CPace
  tests.
- **Same author.** The vectors, the Rust code and the Python CPace client were all written by one author. They
  check each other's logic; they are not an independent test.

## Clean up

Nothing to clean up: every command only reads the repository. `cd -` takes you back to this folder.
