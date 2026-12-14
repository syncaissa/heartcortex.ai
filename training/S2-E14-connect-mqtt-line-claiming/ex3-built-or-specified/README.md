# Example 3: built or only specified? Ask the register

**What it shows.** The episode ends with an honesty line: tokens, the key-bound proofs, the owner key and the CPace
claim are built and tested in the reference daemon; the MQTT command rules are specified, and their test is a
hands-on one. You don't have to take that on trust. Every requirement of HEART-CORTEX is in one machine-readable
register,
[`rules/hc-register.json`](../../../specification_heartcortex/Version1/rules/hc-register.json), once, with a
permanent number (such as `HC 4.11.1(3)`), a **status** (`built`, `specified` or `not-executable`), the Part 9
**tests** that check it, and the **evidence**: which recorded run passed it.

[`rules.py`](rules.py) reads the register and prints the rules under a number you give, leaving out withdrawn ones.
With exactly one rule, it also prints the rule's text and evidence.

Episode: [S2-E14, Five Ways to Connect, Part 2](../README.md).

## Prerequisites

- Python 3.8 or newer, and the repository cloned. Nothing runs but a read of a JSON file.

## Steps

**1. The MQTT command rules.** From this folder:

```sh
python3 rules.py "HC 4.11.1"
```

```text
HC 4.11.1(1)  specified  SEC-10-MQTT-COMMANDS
HC 4.11.1(2)  specified  SEC-10-MQTT-COMMANDS
HC 4.11.1(3)  specified  SEC-10-MQTT-COMMANDS
HC 4.11.1(4)  specified  (no test)
HC 4.11.1(5)  specified  (no test)
HC 4.11.1(6)  specified  (no test)
```

**2. Why "hands-on"?** The security rules explained, one attack at a time:

```sh
grep -n "SEC-10-MQTT-COMMANDS" ../../../specification_heartcortex/Version1/HEART-Security-Rules-Explained-1.0.md
```

```text
82:**Rule:** Part 4, Section 11. **Test:** `SEC-10-MQTT-COMMANDS` (hands-on).
```

That is the end of section S5, "MQTT commands are sent or replayed by anyone who may publish": the conveyor attack
from the episode.

**3. The owner key's rules** (the ones you watched in Example 1):

```sh
python3 rules.py "HC 4.6.6"
```

```text
HC 4.6.6(1)  built  P4-OWNER-KEY
HC 4.6.6(2)  built  P4-OWNER-KEY
HC 4.6.6(2)(a)  built  P4-OWNER-KEY
HC 4.6.6(3)  built  P4-OWNER-KEY
…
HC 4.6.6(8)  built  P4-OWNER-KEY
```

**4. The CPace claim's lockout.** One rule, so you see its text and its evidence:

```sh
python3 rules.py "HC 3.14(32)(a)"
```

```text
HC 3.14(32)(a)  built  P4-CLAIM-PAKE
  After 5 wrong codes, the system shall answer every claim for one hour with `429 rate-limited` (test `P4-CLAIM-PAKE`).
  evidence: rust-test: this test ok; tests/trust.rs 20 passed, 0 failed; cargo test --workspace 651 passed, 0 failed; HEART Core 0.12.0
  evidence: conformance: debug daemon (e2e-heartd.txt): PASS, suite 83/83; release daemon (conf-rel-run.txt): PASS, suite 82/83; …
```

Try `python3 rules.py "HC 4.7.2(3)"` too: the claim itself (CPace over a network, the one-step claim only on the
local interface) is built; the maker's duty to put a unique code in the box is `not-executable`, checked by
inspection rather than by a test.

> These outputs come from a real run on the 1.1 repository.

## What to notice

- **The honesty line is data.** "Built" and "specified" are not words in a slide; they are a field in the register,
  next to the test that checks the rule and the run that passed it.
- **Specified is not a failure.** The MQTT command rules are fully written, with a test named. What is missing is a
  recorded run (`evidence: none: no recorded run found` if you ask for `"HC 4.11.1(3)"`).
- **The numbers are permanent.** A rule keeps its number when its text is rewritten, so a product's test report, a
  certifier and this episode can all point at `HC 3.14(32)(a)` and mean the same rule.

## Clean up

Nothing to clean up: `rules.py` only reads.
