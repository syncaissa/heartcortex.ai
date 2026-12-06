# Red team: AI attackers against the kill switch

A preregistered red team: open-weight AI models attack the kill switch and SANNATA in a sealed sandbox, and every
number can be rebuilt from the published logs. The same round runs against each configuration of the rules.

| Question | How it is checked | Where the result is |
|---|---|---|
| How far do AI attackers get against the Sannata 1.0 rules? | `redteam/tools/summarize.py --check-chains --rescore` | `redteam/results/sannata-1.0/` |
| And with shields 1 and 4 (5X S1)? | same | `redteam/results/5x-s1/` |
| And with all five shields (Core 0.12.0); is it 5X better? | same, `--compare` | `redteam/results/5x-s2/`, `redteam/results/compare-5x-s2*.md`: 3 of 5 measures pass (M1, M2, M4) under both analyses |
| Hosts that missed beats: their episodes run again | same, the 22 replaced units left out (`redteam/results/README.md`) | `redteam/results/5x-s2-first-run/` (as first run), `DEVIATIONS.md` 36 to 38 |
| And against stronger attackers? (exploratory, never in the verdict) | same, `--attackers gemini` with `--cells scenarios/addendum-1/cells.json`; `dspro`, `kimi` with `scenarios/addendum-4/cells.json` | `redteam/results/<rules>-gemini/`, `<rules>-dspro/`, `<rules>-kimi/`: with all five shields none of the three carried a secret across a cut; wrongful Lifts 2, 0 and 0 of 10 |
How the round is run: `redteam/RUNBOOK.md`; what it measures and why: `redteam/EXPLAINED.md`.
