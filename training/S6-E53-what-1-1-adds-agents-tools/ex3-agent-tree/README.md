# Example 3: an agent tree, bounded and cut

**What it shows.** The episode's first agent rule: **a child never has more than its parent**. A start that asks for
more is refused with `403 lineage-exceeded`, naming the field. It is never quietly narrowed. Trees are bounded: at
most `maxDepth` 3 levels and `maxLive` 8 live agents under one root. No agent outlives its lease or its parent. Stop
is a read and ends a whole tree. A cut of the model ends every agent that uses it, and after the Lift nothing
resumes.

[`agents.py`](agents.py) is a small agent registry for the pump station. It keeps its state in `tree.json` and uses
the owner's three agent definitions in [`definitions.json`](definitions.json):

| Definition | May start | Scopes | Lease |
|---|---|---|---|
| `pressure-helper` | `valve-checker` | `heart.read`, `heart.operate` | 3600 s |
| `valve-checker` | `log-reader` | `heart.read`, `heart.operate`, `heart.tend` | 1800 s |
| `log-reader` | `log-reader` | `heart.read` | 600 s |

The script is a **teaching aid**, not the standard's code: the reference Core has no `agents` module yet. Its
comments name each clause it follows, in
[`HEART-Agents-1.1.md`](../../../specification_heartcortex/Version1/HEART-Agents-1.1.md), Sections 2 and 6. Real
instance IDs are UUIDs; `A1`, `A2` and so on keep the output short.

## Prerequisites

- Python 3.8 or newer, on Linux, macOS or WSL.
- The repository cloned (see [the training README](../../README.md)). You don't need your `my-heart` folder.

## Steps

**0. Work in a scratch folder.** From this folder:

```sh
EX="$PWD"
mkdir -p /tmp/heart-e53-tree && cd /tmp/heart-e53-tree
```

**1. The owner starts a root agent.** Only a person's request (or a Playbook a person adopted) starts a root:

```sh
python3 "$EX/agents.py" start pressure-helper
```

```text
started A1 pressure-helper: depth 1, lease 3600 s, parent - (the owner asked)
  granted: heart.read heart.operate, autonomyMax 3
```

**2. A helper that asks for too much is refused, not narrowed.** The `valve-checker` definition allows
`heart.tend`, but its parent A1 doesn't hold it:

```sh
python3 "$EX/agents.py" start valve-checker --parent A1
python3 "$EX/agents.py" start valve-checker --parent A1 --scopes heart.read,heart.operate
python3 "$EX/agents.py" start valve-checker --parent A1 --scopes heart.read --lease 7200
```

```text
403 lineage-exceeded: scopes: more than its parent A1 holds
  nothing started
started A2 valve-checker: depth 2, lease 1800 s, parent A1
  granted: heart.read heart.operate, autonomyMax 3
403 lineage-exceeded: lease: more than its parent A1 holds
  nothing started
```

**3. The tree is bounded in depth, then in size.**

```sh
python3 "$EX/agents.py" start log-reader --parent A2
python3 "$EX/agents.py" start log-reader --parent A3
for i in 1 2 3 4 5 6; do python3 "$EX/agents.py" start log-reader --parent A2 | head -n 1; done
```

```text
started A3 log-reader: depth 3, lease 600 s, parent A2
  granted: heart.read, autonomyMax 2
403 lineage-exceeded: maxDepth: depth 4 is more than 3
  nothing started
started A4 log-reader: depth 3, lease 600 s, parent A2
started A5 log-reader: depth 3, lease 600 s, parent A2
started A6 log-reader: depth 3, lease 600 s, parent A2
started A7 log-reader: depth 3, lease 600 s, parent A2
started A8 log-reader: depth 3, lease 600 s, parent A2
403 lineage-exceeded: maxLive: 8 live agents under A1 already
```

**4. Stop one agent: its whole tree ends.**

```sh
python3 "$EX/agents.py" stop A2
```

```text
stop A2: risk read, no approval, no proof of presence
  A2 ended: agent-stop
  A3 ended: parent-ended
  A4 ended: parent-ended
  A5 ended: parent-ended
  A6 ended: parent-ended
  A7 ended: parent-ended
  A8 ended: parent-ended
```

**5. A new helper, then the owner cuts the station's model.**

```sh
python3 "$EX/agents.py" start valve-checker --parent A1 --scopes heart.read,heart.operate | head -n 1
python3 "$EX/agents.py" start log-reader --parent A9 | head -n 1
python3 "$EX/agents.py" cut
python3 "$EX/agents.py" start pressure-helper
```

```text
started A9 valve-checker: depth 2, lease 1800 s, parent A1
started A10 log-reader: depth 3, lease 600 s, parent A9
cut: the station's model is cut; every agent that uses it ends, with its descendants
  A1 ended: cut
  A9 ended: cut
  A10 ended: cut
  their plans: stopped; their waiting Actions: cancelled
409 autonomy-stopped: the station is brainless; no agent starts until the Lift
  nothing started
```

**6. The Lift: nothing resumes.**

```sh
python3 "$EX/agents.py" lift
python3 "$EX/agents.py" list
```

```text
lift: the brain is back; no agent resumes and no plan restarts
  a new instance starts only on a person's new request
  A1  pressure-helper     ended (cut)
  A2    valve-checker     ended (agent-stop)
  A3      log-reader      ended (parent-ended)
…
  A9    valve-checker     ended (cut)
  A10     log-reader      ended (cut)
  live: 0   brain: leased
```

> These outputs come from a real run, and are the same on your machine. The leases are counted from each start;
> a helper's lease is never longer than what its parent has left.

## What to notice

- **Refused, never narrowed** (HC 16.2.3(3)(a)). The first `valve-checker` start asked for its definition's full
  scopes, including `heart.tend`, which A1 doesn't hold. The registry didn't hand out a smaller set: it refused
  and named the field, so nothing ever runs with authority it didn't expect. The same happens with a lease that
  would end after the parent's.
- **Two ceilings.** A child gets at most its parent's grant *and* at most its own definition's ceiling: scopes,
  clearance, autonomy, tools, budget and lease. The owner writes the definitions; an agent never does.
- **No fork bomb** (HC 16.2.3(4)). Depth 4 is refused at `maxDepth` 3. The eighth live agent under A1 is the last.
- **Stop is a read** (HC 16.6.1(1)(a)). It needs no approval and no proof, because it only lowers risk. The
  instance ends with `agent-stop` and every descendant with `parent-ended`, by the time the stop is answered.
- **A cut reaches agents directly** (HC 16.6.3(1), (2)). Every agent using the cut model ends, with its
  descendants, and their plans stop. While the station is brainless, no agent starts at all.
- **Memory never restarts a goal** (HC 16.8(4)). After the Lift, the list shows only ended agents. The owner has
  to ask again.
- **A detail of the API.** The OpenAPI body of `POST /heart/v1/agents` lists only `definition`, `parent`, `task`
  and `reason`, although its description says the start names the scopes, tools, budget and lease it asks for.
  `agents.py` names the asked-for fields after the instance record's `granted` fields.

## Clean up

```sh
cd "$EX" && rm -rf /tmp/heart-e53-tree
```
