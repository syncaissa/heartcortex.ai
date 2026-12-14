# S6-E53: What 1.1 Adds, Part 1: Agents and Tool Routes

**Try it yourself:** check the status of HEART-CORTEX 1.1 in the repository's own records, then try the episode's
two agent rules on the pump station. First, its plans are walked as a whole: an invariant refuses the burst pipe,
a cumulative limit adds up the small steps, and one changed value voids an approval. Second, its helper agents form
a bounded tree that never gets more than its parent, ends with a stop, and stays ended after a cut and its Lift.

| Example | What you do | Idea from the episode |
|---|---|---|
| [ex1-the-status-in-numbers](ex1-the-status-in-numbers/) | Run `status.py`: it counts the six documents' 722 clauses and 134 test IDs from the rule register and Part 9, shows that no agent clause is built and 24 tool-route clauses are, and reads the MCP suite's 8 of 8; then look up `ai.agent-runaway` | Specified; only small parts built. Tool routes are partly built |
| [ex2-plan-walk-pump-station](ex2-plan-walk-pump-station/) | Run `plan_walk.py` on the episode's two plans: the first is refused at step 3 by the invariant; the second passes, fits 7 of 15 points, waits for a passkey, and a one-value change makes a new version whose approval starts from nothing | Plans, checks on the whole sequence, and what a plan approval covers |
| [ex3-agent-tree](ex3-agent-tree/) | Run `agents.py`: start a root and helpers, see asks for more refused with `403 lineage-exceeded`, hit `maxDepth` 3 and `maxLive` 8, stop a subtree, then cut the model and lift the cut | A child never has more than its parent; bounded trees; stopping agents |

Examples 2 and 3 are **teaching aids**. HEART Agents 1.1 is specified, but the reference Core has no `agents`
module yet, so these small scripts follow the clauses of
[`HEART-Agents-1.1.md`](../../specification_heartcortex/Version1/HEART-Agents-1.1.md) and name them in their
comments. For the tool-route half, which the Core does build, see also
[S3-E24, Example 3](../S3-E24-confused-deputy-prompt-injection/ex3-one-door-mcp-view/): capabilities as MCP
tools, pinned by SHA-256, and a rug pull.

You need Python 3.8 or newer, on Linux, macOS or WSL. Each example only reads the repository; examples 2 and 3
write one small file in a scratch folder in `/tmp`, which you remove at the end. Nothing here starts a server,
contacts the internet or uses an AI model, and none of it changes your `my-heart` folder.

Episode: S6-E53, *What 1.1 Adds, Part 1: Agents and Tool Routes* (HEART-CORTEX training series). Source: the
book's chapter "What HEART-CORTEX 1.1 Adds", sections "Six gaps and one rule", "Agents under the gate" and "Tool
routes: MCP and the others".
