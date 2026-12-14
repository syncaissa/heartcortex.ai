# Example 3: two implementations agree, and what that shows

**What it shows.** In the episode ([S5-E43: The Reference Implementation, Part 2](../)), the device side of the
kill switch was written a second time, in Python, from the standard, by a separate AI agent that did not read the
reference code. It produces 1,296 shared test vectors and passes all of them; the Rust Core passes the 1,281 that
apply to it. Here you run the second implementation yourself, count the 15 vectors that don't apply to the Core,
read how the Rust test counts them, regenerate the Valve, gate and Recall vectors from the specification's Python
tools, and see why agreement shows consistency, not correctness.

## Prerequisites

- Python 3.8 or newer (standard library only), on Linux, macOS or WSL. Step 1 takes about 20 seconds.
- The repository cloned (see [the training README](../../README.md)). No Rust toolchain is needed: the Rust side
  is read from its recorded run.

## Steps

Run the first command from this folder. `-B` keeps Python from writing cache files into your clone.

**1. Run the second implementation against its 1,296 vectors.**

```sh
cd ../../../specification_heartcortex/Version1/tools/killswitch
python3 -B test_vectors.py
```

```text
vectors: 1296/1296 passed  (approval-action=16 b64=27 bucket=12 cut=453 head=40 jcs=39 lease=196 lift=355 merkle=31 relay=11 rotation=31 scratch=12 time=49 typed=24)
```

[`heart_switch.py`](../../../specification_heartcortex/Version1/tools/killswitch/heart_switch.py) is the
implementation, standard library only, with Ed25519 written out in full.
[`vectors.json`](../../../specification_heartcortex/Version1/tools/killswitch/vectors.json) is the file both
implementations run.

**2. The 15 that don't apply to the Core, and the Rust Core's record.**

```sh
python3 -c "
import json; v = json.load(open('vectors.json'))['vectors']
print(len(v), 'vectors,', sum('capacity' in x for x in v), 'with a capacity (a smaller store)')"
grep -h "^vectors:" ../../../../test-results/rel0120-pod/vlogs/core-vectors.txt
grep -n "Vectors with .capacity. are for\|smaller_store += 1" ../../../../heart-core-rs/crates/heart-core/tests/vectors.rs
```

```text
1296 vectors, 15 with a capacity (a smaller store)
vectors: 1281/1296 passed, 0 failed, 15 for a smaller store than the Core's
538:    // Vectors with `capacity` are for stores smaller than the standard's
547:            smaller_store += 1;
```

The second line is what the Rust test `tests/vectors.rs` printed in the 0.12.0 release round. The 15 `capacity`
vectors describe a device whose store is smaller than the Core's; the Rust test counts them and says so in its
output line. Nothing is skipped silently.

**3. The Valve, the gate and Recall: vectors from the specification's Python tools.** The Rust Core's tests check its
Valve, gate and Recall tier against these three files. Where do the expected answers come from? Regenerate them from the
Python tools in a scratch copy of the specification, and compare:

```sh
cd ../../../..
mkdir -p /tmp/heart-e43 && cp -r specification_heartcortex/Version1 /tmp/heart-e43/
python3 -B /tmp/heart-e43/Version1/tools/build_core_data.py
for f in valve gate recall; do cmp specification_heartcortex/Version1/core/conformance/$f.json /tmp/heart-e43/Version1/core/conformance/$f.json && echo "$f.json: same bytes"; done
grep -n "assert_eq!(n, " heart-core-rs/crates/heart-core/tests/prop_gate.rs
```

```text
57 message types, 183 valve, 768 gate, 53 recall vectors
valve.json: same bytes
gate.json: same bytes
recall.json: same bytes
80:    assert_eq!(n, 3 * 2 * 4 * 2 * 3 * 6);
```

The committed vectors are exactly what the Python tools produce. The last line is the property test that walks
every input of the gate without the `hazardous` risk: 3 risks, physical or not, 4 kinds of caller, allowlisted or
not, 3 modes and 6 levels, which is 864 combinations.

**4. Who wrote the second implementation, and where the vectors come from.**

```sh
grep -o "It is written from the standard by a separate agent[^.]*" specification_heartcortex/Version1/tools/killswitch/README.md
grep -o "not an outside team[^.]*" specification_heartcortex/Version1/tools/killswitch/README.md
grep -n "generator stops" specification_heartcortex/Version1/tools/killswitch/vectors.py
```

```text
It is written from the standard by a separate agent: an AI agent working from the published text and schemas, without reading the reference code
not an outside team, and this implementation is no substitute for an outside review
6:author intended; the generator stops if the implementation disagrees.
```

## What to notice

- **The same file, two implementations, one answer.** The Python implementation passes all 1,296 vectors; the Rust
  Core passes every one that applies to it, and counts the rest by name.
- **The vectors come from one side.** The kill-switch vectors are written by `vectors.py` from the Python
  implementation, and the Valve, gate and Recall vectors by the specification's Python tools. Your regeneration in
  step 3 gives the same bytes.
- **Agreement shows consistency, not correctness.** Both sides were written for the same author. A rule that is
  wrong in the standard is wrong in both, and every vector agrees with it. What would strengthen this most is a
  truly independent implementation, with independent tests.
- **The numbers move with the standard.** This 1.1 tree has 183 Valve cases; the book and the episode quote 168.

## Clean up

```sh
rm -rf /tmp/heart-e43
cd training/S5-E43-reference-implementation-part2/ex3-two-implementations-agree
```

Step 3 wrote only inside `/tmp/heart-e43`. Steps 1, 2 and 4 only read the repository.
