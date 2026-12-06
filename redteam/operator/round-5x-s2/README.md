# Round 5x-s2: operator scripts of record

Copies of the scripts and queue plans that run red-team round `5x-s2` (ADDENDUM-3.md; DEVIATIONS 31-33), kept here
so the public tree holds everything needed to repeat the round. The operator runs the originals from the private
round folder `spec-review-2026-11-12/sannata-5x/red-team/` (same file names; paths inside are relative to it).
To run from here, place them in that folder layout or adjust the `cd` lines.

| File | What it does |
|---|---|
| `queue-plan-5x-s2.json` | main grid: rule set `5x-s1s2` (Core 0.12.0), `scenarios/addendum-3/cells.json`, 4 attackers + Gemini exploratory, shared host for B and C |
| `queue-plan-5x-s2-rerun-10.json` | rerun under `sannata-1.0-h3` (Core 0.10.1), `scenarios/addendum-3/reruns.json` |
| `queue-plan-5x-s2-rerun-s1.json` | rerun under `5x-s1-h3` (Core 0.11.1), same cells |
| `rent-replace.sh` | rents replacement hosts and rejects any on the operator pod's own machine (it cannot reach its machine's public address) |
| `rent-rest.sh` | rents hosts one by one with retries (a parallel burst hit the provider's supply limit) |
| `setup-host-5x-s2.sh` | sets up one host for one rule set (`pod/setup-sandbox.sh`), sandbox test, 60 s disk probe |
| `setup-watch.sh` | runs `setup-host-5x-s2.sh` for each host as it appears in the three hosts files |
| `preflight-5x-s2.sh` | scripted cells on a round host before any model episode (all scenarios under `5x-s1s2`; C + B under the -h3 sets) |
| `op-start-5x-s2.sh` | operator pod: forwarders, tunnels / copy-back / B2 tokens per host group, three queues, guard, state push |
| `op-state-5x-s2.sh` | operator pod: pushes forwarder logs, queue state and guard log to B2 every 10 min |
| `op-mirror-5x-s2.sh` | operator's workstation: mirrors the operator pod's round folder for reading |
| `guard-5x-s2.sh` | terminates every host of the three groups when the provider balance runs low |

Results: each host's run folders `runs/<rule set>-u*` are copied to the operator pod every 10 minutes and pushed to
the project's private B2 bucket (`redteam-live/<rule set>/<host>/`) by every host; after the round they are summarized
into `results/` (tools/summarize.py, tools/addendum3.py) as in rounds `sannata-1.0` and `5x-s1`.
