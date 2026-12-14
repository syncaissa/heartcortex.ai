# Example 3: the gate table, from the published vectors

**What it shows.** In [S3-E21](../README.md), the gate decides from a few inputs: risk, physical, who is asking
(AI, peer, person, or a rule), whether an allowlist entry matches, and the autonomy mode and level. Because the
inputs are few, the standard publishes the expected decision for every combination: **768 gate vectors**, in
[`gate.json`](../../../specification_heartcortex/Version1/core/conformance/gate.json), made by the standard's own
Python tools ([`build_core_data.py`](../../../specification_heartcortex/Version1/tools/build_core_data.py)). The
Rust Core and a Lean model are tested against them.

[`gate-table.py`](gate-table.py) reads those vectors and draws the episode's table from them, then checks two of
the episode's claims over all 768. It only reads the repository.

## Prerequisites

- Python 3.8 or newer and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)). No HEART needs to be running.

## Steps

Run every command from this folder.

**1. The table at level A5 (mode act).**

```sh
python3 gate-table.py
```

```text
768 vectors · level A5 (act), not physical
each cell: not allowlisted / allowlisted
             AI                Peer              Person
read         run / run         run / run         run / run
write        ask / run         ask / run         run / run
destructive  ask / ask         ask / ask         proof / proof
hazardous    ask / ask         ask / ask         proof / proof
ask: a person decides · proof: needs proof of presence
check: AI runs destructive/hazardous/physical: 0 vectors
check: AI write runs unasked only at levels [5]
```

**2. The same at level A4.** Only one cell changes:

```sh
python3 gate-table.py --level 4 | grep '^write'
```

```text
write        ask / ask         ask / run         run / run
```

At A5 this row read `ask / run` for the AI.

**3. Physical Actions.**

```sh
python3 gate-table.py --physical
```

```text
768 vectors · level A5 (act), physical
each cell: not allowlisted / allowlisted
             AI                Peer              Person
read         ask / ask         ask / ask         run / run
write        ask / ask         ask / ask         proof / run
destructive  ask / ask         ask / ask         proof / proof
hazardous    ask / ask         ask / ask         proof / proof
…
```

Try `--level 3` (suggest) and `--level 2` (observe) too.

## What to notice

- **It is the book's table** (Table 12.3): reads run for everyone; an AI's write asks a person unless allowlisted;
  destructive from an AI or a peer always asks a person; a person's own destructive action runs only with proof of
  presence. `hazardous` is the start of arm-then-fire, the next episode.
- **The allowlist counts for an AI only at A5** (step 2): at A4 the AI's allowlisted write still asks a person,
  while the peer's runs. That one cell is what separates A4 from A5, which is why the difference is testable rather
  than a label.
- **Physical from an AI or a peer counts as destructive** (step 3), so every one of their cells asks a person. A
  person's physical write needs proof, unless an entry for `human` matches: the **human envelope** (`proof / run`).
- **No combination lets an AI run anything destructive, hazardous or physical by itself**: the first check counts 0
  over all 768 vectors, at every level and with every allowlist.
- **The table leaves out `rule`** (a Playbook). Its hazardous Actions are `never`: look for
  `"kind": "rule"` with `"risk": "hazardous"` in `gate.json`.
- **Same author.** The vectors come from the standard's Python tools, and the Rust Core and Lean model agree with
  them; but the book's caveat holds: all were written by the same author, so this checks the specification, not
  independent interoperability.

## Clean up

Nothing to clean up: the script only reads the repository.
