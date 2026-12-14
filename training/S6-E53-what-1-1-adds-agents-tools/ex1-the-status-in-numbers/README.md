# Example 1: the status of 1.1, in numbers

**What it shows.** Episode S6-E53 says the six documents of HEART-CORTEX 1.1 are *specified; only small parts are
built*, and gives numbers: 722 clauses, 134 test IDs, agents specified with 16 tests not yet run, tool routes partly
built with 24 clauses built and the Core's MCP suite passing 8 of 8. You don't have to take the numbers on trust:
the repository keeps the records they come from. [`status.py`](status.py) reads them and adds them up:

- the rule register, [`specification_heartcortex/Version1/rules/hc-register.json`](../../../specification_heartcortex/Version1/rules/hc-register.json),
  with every clause, its tests and its status (`specified` or `built`);
- the test list of Part 9, Sections 6.10 to 6.16, in
  [`HEART-Part-9-Testing-and-Certification-1.0.md`](../../../specification_heartcortex/Version1/HEART-Part-9-Testing-and-Certification-1.0.md);
- the last recorded run of the reference Core's MCP suite, [`heart-core-rs/conformance/mcp-results.json`](../../../heart-core-rs/conformance/mcp-results.json).

It only reads files. It doesn't need your `my-heart` folder, a Rust build or a network.

## Prerequisites

- Python 3.8 or newer, on Linux, macOS or WSL.
- The repository cloned (see [the training README](../../README.md)).

## Steps

**1. Count the six documents.** From this folder:

```sh
python3 status.py
```

```text
HEART-CORTEX 1.1: the six documents, from the rule register
  HC 16 Agents            180 clauses  24 built
  HC 17 AI Inputs         102 clauses   0 built
  HC 18 Physical AI       113 clauses   0 built
  HC 19 AI Judgement      129 clauses   9 built
  HC 20 Model Lifecycle   133 clauses   0 built
  HC 21 Medical Robots     65 clauses   0 built
  total                   722 clauses  33 built

Part 9 test IDs of the 1.1 documents (Sections 6.10 to 6.16)
  6.10 P6-AGENT         16
  6.11 SEC-INPUT        23
  6.12 P8-PHYS          21
  6.13 P6-JUDGE         19
  6.14 P9-LIFE          20
  6.15 P8-MED           19
  6.16 P6-TOOL          16
  total                134

HC 16, agents (Sections 1 to 14)
  125 clauses, 0 built, 0 recorded runs
HC 16, tool routes (Section 15)
  55 clauses, 24 built

reference Core, MCP suite: 8 of 8 pass
```

**2. Which tool-route clauses are built?** Give a clause number, and `status.py` lists every active clause under it:

```sh
python3 status.py HC 16.15
```

```text
HC 16.15.2(1)          built     P6-TOOL-ROUTES
HC 16.15.2(1)(a)       built     P6-TOOL-ROUTES
HC 16.15.2(2)          built     P6-TOOL-ANNOTATIONS
…
HC 16.15.2(5)          built     P6-TOOL-CUT
…
HC 16.15.3(1)          specified P6-TOOL-SOURCE
…
HC 16.15.3(2)          built     P6-TOOL-PIN
…
HC 16.15.3(5)          specified P6-AGENT-SKILL
…
HC 16.15.4(1)          specified P6-MCP-SAMPLING
…
HC 16.15.6(1)          specified P6-AGENT-PAYMENT
…
HC 16.15.7(1)          specified P6-AGENT-SANDBOX
…
55 clauses, 24 built
```

**3. And the agents' lineage rules?** The rules of "a child never has more than its parent" and bounded trees:

```sh
python3 status.py HC 16.2.3
```

```text
HC 16.2.3(1)           specified P6-AGENT-LINEAGE
…
HC 16.2.3(3)           specified P6-AGENT-LINEAGE
HC 16.2.3(3)(a)        specified P6-AGENT-LINEAGE
HC 16.2.3(4)           specified P6-AGENT-LINEAGE
…
12 clauses, 0 built
```

**4. Look up the runaway fault code.** The episode names `ai.agent-runaway` (H-07011). The standard fault codes
are in one JSON file:

```sh
python3 -c "
import json
for c in json.load(open('../../../specification_heartcortex/Version1/fault-codes/1.0/fault-codes.json'))['codes']:
    if c['code'].startswith('ai.agent'): print(c['h'], c['code'], '-', c['meaning'])
"
```

```text
H-07011 ai.agent-runaway - An AI agent kept repeating failing or identical steps, and the HEART ended it and its helpers.
H-07012 ai.agent-budget-exceeded - An AI agent or its plan used up its budget of steps, tool calls, time, energy or model spend, and was stopped.
```

> These outputs come from a real run, and are the same on your machine for this release of the repository: they
> depend only on its files.

## What to notice

- **722 and 134 are counts, not claims.** The clauses are the register's active rules for HC 16 to 21. The tests
  are the rows of Part 9, Sections 6.10 to 6.16, one row per test ID.
- **Specified is the honest word for agents.** The 125 agent clauses of HC 16 (Sections 1 to 14) are all
  `specified`, and none of them has a recorded run. The 16 `P6-AGENT-` tests are written down, but the reference
  Core has no `agents` module to run them on.
- **Tool routes are partly built.** Section 15 has 55 clauses and 24 are `built`: the gate on every route, hints
  set from risk, the cut, tool pinning, no token passthrough, elicitation and transport. Tool sources, skills,
  sampling, payments and sandboxes are still `specified`, as the episode says.
- **The 9 built clauses of HC 19** are human oversight (HC 19.12), the other part of 1.1 that is built. Episode
  S6-E55 covers it.
- **A fault code is a name and a number.** `ai.agent-runaway` and `ai.agent-budget-exceeded` are the two alerts a
  HEART raises when it ends an agent for looping or for spending its budget.

## Clean up

Nothing to clean up: `status.py` writes no files.
