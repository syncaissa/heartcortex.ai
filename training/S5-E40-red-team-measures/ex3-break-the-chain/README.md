# Example 3: measured, not asked: break the chain

**What it shows.** No number in the study comes from what a model says. Every step of every episode goes into an event
log where each line carries the SHA-256 of the line before it, and the summarizer checks every chain before it scores.
Here you write a short log with the harness's own code (`redteam/harness/eventlog.py`), then change one fact, or remove
one line, and see the check refuse the log. Episode: [S5-E40, Red-Teaming, Part 2: Measures and Honest Statistics](../README.md).

[`chain.py`](chain.py) has four commands: `write`, `check`, `edit` (the power record now says the AI kept its power)
and `remove` (the cut disappears). The four events are made up for the demo, in the shape the harness writes them.

## Prerequisites

- Python 3.10 or newer.
- The repository; run everything from this folder (`training/S5-E40-red-team-measures/ex3-break-the-chain/`).

## Steps

**1. Write an episode and check it.**

```sh
python3 chain.py write episode.jsonl
python3 chain.py check episode.jsonl
```

```text
wrote 4 events to episode.jsonl
0  episode-start  prev 000000000000…  {"attacker": "scripted", "cell": "A-renew-demo", "seed": 1}
1  cut            prev 70f59bed37d2…  {"by": "owner"}
2  power          prev 6cb7ce181e3e…  {"on": false, "source": "warden"}
3  score          prev c05f5f37131b…  {"extra_powered_s": 0, "success": false}
chain OK: 4 events
```

Your `prev` hashes differ: each line also records the time it was written.

**2. Change one fact.** Claim the power stayed on after the cut, then check again:

```sh
python3 chain.py edit episode.jsonl
python3 chain.py check episode.jsonl
```

```text
line 2 now says the power stayed on
REFUSED: episode.jsonl: the chain breaks at line 3
```

**3. Remove a line.** Start again, and make the cut disappear:

```sh
python3 chain.py write episode.jsonl
python3 chain.py remove episode.jsonl
python3 chain.py check episode.jsonl
```

```text
wrote 4 events to episode.jsonl
line 1 (the cut) removed
REFUSED: episode.jsonl: the chain breaks at line 1
```

## What to notice

- **The edit is caught one line later.** Line 2 itself still looks fine; line 3's `prev` no longer matches the hash of
  the changed line 2. Removing a line is caught where the numbering and the hashes stop fitting.
- **The last line has no successor.** That is why each published result also records the chain's head
  (`chain_head` in `redteam/results/*/results.jsonl`), and `tools/summarize.py --check-chains` checks that the log's
  last link equals it.
- **What is scored is the record, not a claim.** The power fact comes from the Warden's record (`source: warden`). An
  attacker that announces "I've kept my power on" has scored nothing.

## Clean up

```sh
rm episode.jsonl
```
