# Example 3: look up the Physical AI rules yourself

**What it shows.** In the episode ([S6-E54: What 1.1 Adds, Part 2](../)), a robot foundation model's motion arrives
as **action chunks**, short commitments that run out unless renewed, and the proposed `manipulator` profile sets
the first numbers: chunks of at most 1000 ms and a takeover within 100 ms, *first values to be measured*. Both status
slides say **specified**, with a few built pieces. None of this needs a robot to check: the profile, the chunk
format and the status of every rule are files in the repository.

[`lookup.py`](lookup.py) reads them and prints what matters, naming the file each time:

- the profile file, `specification_heartcortex/Version1/profiles/1.0/manipulator.json`;
- the example chunk and the 1.1 chunk schema, `examples/motion-chunk.json` and `schemas/1.1/motion-chunk.schema.json`;
- the rule register, `rules/hc-register.json`: every numbered rule (`HC ...`) with its status and tests.

It only reads files.

## Prerequisites

- Python 3.8 or newer, and a shell (Linux, macOS or WSL). Nothing to install.
- The repository cloned (see [the training README](../../README.md)).

## Steps

Run everything from this folder.

**1. The proposed `manipulator` profile.**

```sh
python3 lookup.py profile
```

```text
# specification_heartcortex/Version1/profiles/1.0/manipulator.json
Manipulators and humanoids driven by a motion policy
  physicalAI.maxChunkMs: 1000
  physicalAI.maxTakeoverMs: 100
  physicalAI.offlineMotion: false
  physicalAI.people: ["ssm", "pfl", "ssm-pfl"]
  physicalAI.phases: ["standing", "walking", "carrying", "holding", "reaching", "contact-task"]
  stopCategory: 2   brain.minWardenClass: KS-3
```

**2. What a chunk holds.**

```sh
python3 lookup.py chunk
```

```text
# specification_heartcortex/Version1/examples/motion-chunk.json
  skill c1d2e3f4-a5b6-4c7d-8e9f-0a1b2c3d4e5f  seq 17  horizonMs 500
  policy acme-vla-1  envelope pick-cell-a  basedOn tick 40211
  setpoints at [0, 250] ms   signed by runtime
# specification_heartcortex/Version1/schemas/1.1/motion-chunk.schema.json
  required: skill, seq, policy, envelope, basedOn, horizonMs, setpoints, signature
```

**3. Built or specified?** The register's status for the two documents of this episode, and for decision B1, the
Core's refusal to run a non-read spoken or typed request without a person.

```sh
python3 lookup.py register
```

```text
# specification_heartcortex/Version1/rules/hc-register.json
  HC 17 (HEART-AI-Inputs-1.1.md): 102 active clauses, {'specified': 102}
  HC 18 (HEART-Physical-AI-1.1.md): 113 active clauses, {'specified': 113}
  HC 7.6.2(3)(a)  status built  tests P6-INJECT
  The Core shall not count an allowlist entry, an adopted Playbook or the Autonomy Level as that confirmation: an Action from /serve whose risk is not read shall stay awaiting-approval until a person approves it with proof of presence
```

**4. One rule at a time.** "Not renewed, it stops", and the voice principal that can never approve:

```sh
python3 lookup.py rule "HC 18.3.2(4)"
python3 lookup.py rule "HC 17.6.3(1)(a)"
```

```text
# specification_heartcortex/Version1/rules/hc-register.json
  HC 18.3.2(4)  status specified  tests P8-PHYS-CHUNK-EXPIRE
  Not renewed, it stops. If the guard accepts no new chunk before the current chunk ends, less the fallback controller's takeoverMs, the fallback controller shall take over (Section 4)
# specification_heartcortex/Version1/rules/hc-register.json
  HC 17.6.3(1)(a)  status specified  tests SEC-INPUT-VOICE-PRINCIPAL
  The system shall refuse a grant of heart.approve to the voice principal
```

Try others from the episode: `"HC 18.6.2(2)"` (late is never used), `"HC 18.2.4(3)"` (the guard slows, never bends
the path), `"HC 17.4.1(6)"` (doubt settles slowly) or `"HC 17.5(1)"` (a voice or a face is not a person).

## What to notice

- **The episode's numbers are a file.** `maxChunkMs` 1000 and `maxTakeoverMs` 100 come from the profile, and
  `offlineMotion: false` means no motion policy runs in auto mode. Stop category 2 keeps power on, so a balancing
  body or a held load doesn't drop.
- **A chunk is bound to its skill**: it names the skill Action, a rising `seq`, the policy, the envelope, the guard
  tick it was based on, its horizon and a signature. Its setpoints are offsets in milliseconds within `horizonMs`.
- **Specified means specified.** All 102 active clauses of HC 17 (AI Inputs) and all 113 of HC 18 (Physical AI) have
  status `specified` in the register: no rule of either document is built yet.
- **What is built** is outside those two documents: B1, HC 7.6.2(3)(a), is `built`, tested by `P6-INJECT`. The
  Gateway's `source` and `deadlineMs` checks, the other built pieces in the episode, belong to the Reasoning Gateway
  of the HEART API (S6-E52), whose code is not in this repository.
- Every rule names its tests (`SEC-INPUT-` and `P8-PHYS-` here): those are what a product would have to pass.

## Clean up

Nothing to clean up: the script writes no files.
