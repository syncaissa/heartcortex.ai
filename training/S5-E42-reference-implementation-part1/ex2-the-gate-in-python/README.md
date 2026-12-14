# Example 2: the gate in Python, and the one line taken out

**What it shows.** In the episode ([S5-E42: The Reference Implementation in Rust, Part 1](../)), `gate.rs` is "the
rule from Season 3, written as a pure function of six inputs". A pure function is easy to carry across languages.
[`gate.py`](gate.py) is `gate::decide` line for line in Python, in the same order. It checks itself against the
standard's **768 published gate vectors**, the same file the Rust tests check `gate.rs` against, and it tells you
which line of the real `gate.rs` made each decision. Then you take *the one line* out and see what the vectors
catch.

It reads [`gate.rs`](../../../heart-core-rs/crates/heart-core/src/gate.rs) (to quote its lines) and
[`gate.json`](../../../specification_heartcortex/Version1/core/conformance/gate.json). It changes nothing.

## Prerequisites

- Python 3.8 or newer. No server is started and no Rust toolchain is needed.
- The repository cloned (see [the training README](../../README.md)).

## Steps

Run every command from this folder.

**1. The Python gate against all 768 vectors.**

```sh
python3 gate.py
```

```text
gate.rs: 109 lines · gate.json: 768 vectors
768 of 768 match, 0 differ
```

**2. Your homework, one case at a time.** `ask KIND RISK MODE LEVEL`, with `--allowlisted` and `--physical`.

```sh
python3 gate.py ask ai write act 4 --allowlisted
python3 gate.py ask ai write act 5 --allowlisted
python3 gate.py ask rule hazardous act 5
```

```text
ai · write · not physical · allowlisted · act · A4
decision: approval
gate.rs line 107: _ => Decision::Approval,
ai · write · not physical · allowlisted · act · A5
decision: run
gate.rs line 105: (Risk::Write, Kind::Ai) if allowlisted && level >= 5 => Decision::Run
rule · hazardous · not physical · not allowlisted · act · A5
decision: never
gate.rs line 88: Kind::Rule => Decision::Never
```

**3. The last part of the homework: the same write, but physical.**

```sh
python3 gate.py ask ai write act 5 --allowlisted --physical
```

```text
ai · write · physical · allowlisted · act · A5
decision: approval
gate.rs line 107: _ => Decision::Approval,
```

**4. A risk name the Core doesn't know.**

```sh
python3 gate.py ask ai explode act 5 --allowlisted
```

```text
ai · destructive (parsed from 'explode') · not physical · allowlisted · act · A5
decision: approval
gate.rs line 107: _ => Decision::Approval,
```

**5. Take the one line out.** `--without-the-one-line` runs the same vectors with line 94 skipped.

```sh
python3 gate.py --without-the-one-line
```

```text
gate.rs: 109 lines · gate.json: 768 vectors
the one line taken out (gate.rs line 94)
714 of 768 match, 54 differ
of those, 54 would now RUN with no person asked: 48 read, 6 write (all physical)
for example:
  ai write physical, allowlist ['ai'], act A5: run, expected approval
  ai write physical, allowlist ['rule', 'ai', 'peer'], act A5: run, expected approval
  peer write physical, allowlist ['peer'], act A4: run, expected approval
```

## What to notice

- **The homework, from the code.** (a) At A4, the AI's allowlisted write misses the allowlist arm (`level >= 5`) and
  falls to the last line: a person decides. (b) At A5 the same arm matches: it runs. (c) A rule's hazardous Action
  is refused at the first test, whatever the other inputs: `never`.
- **The one line changes the answer, not the arm.** With `--physical`, step 3 reaches the last line too, because line
  94 turned the write into `destructive` first, and no arm lets an AI run a destructive Action. That holds even at
  A5 with an allowlist entry, which is why no allowlist, setting or level can let a model move a machine by itself.
- **Fail-safe default.** An unknown risk name (step 4) is parsed as `destructive`, never `read`, so it asks a person.
- **The vectors catch the missing line** (step 5): 54 cases would run with no one asked. Every one is physical and
  comes from an AI or a peer. Most are physical *reads*: in the gate, a physical Action from an AI or a peer is
  raised whatever its risk.
- **One pure function, two languages, one set of vectors.** The Rust test `gate_matches_the_published_vectors`
  (recorded as passing in [Example 1](../ex1-read-the-core/)) checks `gate.rs` against the same 768 cases.
- **This is the 1.0 rule.** HEART-CORTEX 1.1 adds a confidence condition to the allowlist arm, and `gate.rs` does
  not check it yet, so neither does this copy.

## Clean up

Nothing to clean up: `gate.py` writes no files.
