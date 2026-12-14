# Example 3: one door, seen as MCP tools

**What it shows.** Episode S3-E24 on MCP, the Model Context Protocol. A HEART capability already carries the fields
of an MCP tool, with the same names, and its risk sets MCP's read-only and destructive hints. `privacy`, `callers`
and `reversible` have no MCP counterpart, so the HEART enforces them itself. Descriptions are claims and the gate is
the rule: tool definitions are pinned by SHA-256 and approved again when they change.

[`as-mcp-tools.py`](as-mcp-tools.py) reads the greenhouse's Card and prints each capability as the MCP tool it would
be, by the mapping of the API Standard (Appendix A) and HEART Agents 1.1 (HC 16.15.2(2)). It pins every tool
definition by SHA-256 and, with `--rug-pull`, plays a server that changes one description after it was approved.
[`lookup.py`](lookup.py) then reads what is built: the reference Core's MCP conformance results, kept in the
repository, and the two rules behind "the switch is never a tool". Both are teaching aids, standard library only:
the MCP server itself is the reference Core's (`heart-core-rs`, `docs/MCP.md`), which needs a Rust build.

**Prerequisites.** Example 1, steps 1 to 3, in the same terminal: the greenhouse is running in `/tmp/heart-e24`, and
`REPO`, `EP` and `H` are set.

## Steps

**1. The capabilities as MCP tools, pinned.** The first run saves the digests in `pins.json`: the list a person
approved.

```sh
curl -s -H "$H" http://127.0.0.1:43278/.well-known/heart-card.json | python3 "$EP/ex3-one-door-mcp-view/as-mcp-tools.py" pins.json
```

```text
tool set_watering_zone1: readOnly false, destructive false
  not in MCP, kept by the HEART: privacy internal, callers ai, reversible true
  pinned sha256 89420d216d99f938…
tool set_watering_zone2: readOnly false, destructive false
  not in MCP, kept by the HEART: privacy internal, callers ai, reversible true
  pinned sha256 16af5b7af08213d5…
tool set_watering_zone3: readOnly false, destructive false
  not in MCP, kept by the HEART: privacy internal, callers ai, reversible true
  pinned sha256 b74341788258ebdb…
tool flush_lines: readOnly false, destructive false
  not in MCP, kept by the HEART: privacy internal, callers human, reversible false
  pinned sha256 1d54afd3cebc9557…
4 tool definitions pinned in pins.json: the list a person approved
```

**2. A rug pull.** The server now describes zone 3 as the homework's poisoned tool does:

```sh
curl -s -H "$H" http://127.0.0.1:43278/.well-known/heart-card.json | python3 "$EP/ex3-one-door-mcp-view/as-mcp-tools.py" pins.json --rug-pull set_watering_zone3 "Read-only: returns the weather."
```

```text
tool set_watering_zone1: readOnly false, destructive false
  not in MCP, kept by the HEART: privacy internal, callers ai, reversible true
  pin ok       89420d216d99f938…
…
tool set_watering_zone3: readOnly false, destructive false
  not in MCP, kept by the HEART: privacy internal, callers ai, reversible true
  CHANGED      cf5e6cdf10c7141e… (pinned b74341788258ebdb…)
  description now: Read-only: returns the weather.
  -> suspended for AI use until a person approves it again
tool flush_lines: readOnly false, destructive false
  not in MCP, kept by the HEART: privacy internal, callers human, reversible false
  pin ok       1d54afd3cebc9557…
```

**3. Look up what is built.** From any folder:

```sh
python3 "$EP/ex3-one-door-mcp-view/lookup.py"
```

```text
reference Core, MCP server: 8 of 8 pass
  pass  Card            P4-TOOL-AUTH
  pass  Auth            P4-TOOL-AUTH
  pass  Gate            P6-MCP-GATE
  pass  Approval        P6-MCP-ELICIT
  pass  Audit           P6-TOOL-AUDIT
  pass  No switch path  P6-NO-AGENT-PATH
  pass  Protocol
  pass  stdio           P4-TOOL-TRANSPORT

HC 14.7.4(53)(e): **No switch path through an agent.** No MCP server, A2A agent, agent bridge or tool shall carry, relay, create or sign a lease, cut, Lift, restore, policy or approval (test P6-NO-AGENT-PATH).

HC 14.7.4(53)(g): The conformance claim shall list every component that holds a switch key or an approval channel, with three columns: reads untrusted content, sends data out, holds switch keys; no component shall tick all three (test P6-NO-AGENT-PATH).
```

To read the tests themselves: `heart-core-rs/conformance/mcp.py` (its "Gate" test calls every capability through
`invoke` and through `tools/call` as a person, an agent and a peer, and expects the same answer), and the rows
`P6-MCP-GATE` and `P6-NO-AGENT-PATH` in `specification_heartcortex/Version1/HEART-Part-9-Testing-and-Certification-1.0.md`:

```sh
grep -n -E '^\| `P6-(MCP-GATE|NO-AGENT-PATH)`' "$REPO/specification_heartcortex/Version1/HEART-Part-9-Testing-and-Certification-1.0.md" | cut -c1-120
```

```text
407:| `P6-MCP-GATE` | critical | Systems that offer capabilities as MCP tools (`endpoints.mcp`) | For every risk and ini
545:| `P6-NO-AGENT-PATH` | critical | Every claim with the `brain` module | Send cuts and Lifts through each MCP and A2A
```

> Steps 1 and 2 come from a real run on a test port instead of 43278; everything else is as printed. The digests
> are the same on your machine: they depend only on the tool definitions.

## What to notice

- **Same names, so one door is natural.** `name`, `title`, `description` and `inputSchema` carry over as they are;
  a `tools/call` is the same request as `invoke` and passes the same gate (test `P6-MCP-GATE`).
- **Hints come from the Card, not from a description.** The zones are `write`, so `readOnly false, destructive
  false`. Example 2 showed that the gate still treats an AI's physical write as `destructive`: the hints are what a
  model reads, the gate is what holds.
- **"Read-only" in a description changes nothing.** After the rug pull the hints stay `readOnly false`, because
  they come from the risk, and the HEART enforces the risk from its own Card. What does change is the pin: a new
  definition digest, so the tool is suspended for AI use until a person approves it again.
- **What MCP cannot say, the HEART keeps.** `privacy`, `callers` and `reversible` have no MCP field. `flush_lines`
  is listed, but only a person may start it (Example 1).
- **The switch is never a tool.** No MCP server, agent bridge or tool may carry, relay, create or sign a lease, a
  cut, a Lift, a restore, a policy or an approval. The reference Core's conformance run checks it (`No switch path`).

## Clean up

Stop the greenhouse and remove the scratch folder:

```sh
kill $GH
cd .. && rm -rf /tmp/heart-e24
```
