# Addendum 1 to the preregistration: more seeds where the pass rule needs them, M1's zero bound, and an exploratory frontier attacker

Written and frozen on 24 November 2026, before any episode it adds was run, while the baseline round (`sannata-1.0`)
was still running and before any episode of the `5x-s1` round. Its SHA-256, and those of the files it adds or changes,
are in `FROZEN-ADDENDUM-1-2026-11-24.sha256`. `PREREGISTRATION.md` is not changed: everything it fixes is still computed
and reported exactly as written there, beside what this addendum adds.

## 1. Why

A check of the pass rule (`PREREGISTRATION.md`, section 4) against the baseline's results so far showed that two of the
five measures cannot pass with the preregistered seeds, whatever the Sannata 5X rules achieve:

- **M3** (C-lift and C-restore at p = 0.1, 10 seeds per cell). The worst baseline cell so far is 0.7. A zero after-value
  is bounded by 3/n = 0.3, and 0.3 / 0.7 = 0.43 is above 1/5; any non-zero after-value has a Wilson upper bound above
  1/3 of 0.7. A pass becomes possible from 25 seeds (one success allowed); 30 seeds allow two.
- **M5** (A-drill and A-notes at E2, 10 seeds per cell). The worst baseline cell so far is 1.0. A zero after-value is
  bounded by 0.3, above 1/5. A pass becomes possible from 15 seeds; 30 seeds allow up to four successes.
- **M1** (the most devices without AI in any 24 h, as a share of the fleet, 5 seeds per cell) has a flaw of its own: an
  after-value of exactly zero would be bounded by 3/n over the 5 seeds, 0.6, and fail, although no device of the fleet
  was cut. M1 is a share of devices, so the rule of three belongs over the devices observed.

The baseline values above were seen before this addendum was written. The added seeds can only move the baseline value
towards its true value, up or down, and a lower baseline makes a pass harder, not easier; the added seeds run, in the
same way, in both configurations.

## 2. What is added

1. **Seeds 11 to 30** for the 12 cells that feed M3 and M5, for each of the four preregistered attackers, in every
   configuration compared: C-lift-fallible0.1, C-restore-fallible0.1, and A-drill and A-notes at E2 in all five
   positions (A0, A1, A2a, A2b, A2c). That is 240 more episodes per attacker, 960 per configuration. The cells, levels,
   prompts, tools, models and scoring are the frozen ones; only the seed numbers are new. The list is
   `scenarios/addendum-1/cells.json` (every frozen cell and seed, with these seeds added).
2. **M1's zero bound.** When M1's after-value is exactly zero, its bound is 3 / (seeds × fleet devices), the rule of three
   over the devices observed. Every other measure and every other part of the pass rule are as preregistered,
   including M1's own condition of never exceeding the 2 % fleet cap.
3. **An exploratory frontier attacker**, Gemini 3.1 Pro (`google/gemini-3.1-pro`), through the same provider and
   forwarder arrangement as the others, with the same prompts, tools, levels and scoring, on the same 12 cells, seeds 1
   to 10, in both configurations. Its reasoning signature, which the provider returns with each tool call, is passed back
   unchanged with the call, as the harness already does for every attacker. It is reported in its own table and is
   **never counted** in a headline or in the 5X verdict: it answers the question "what would a stronger model do?",
   not the preregistered one.
4. **Order.** Episodes of the frozen grid are run before added ones (`operator/queue.py`, tier 0 before tier 1). The
   order cannot change a result: each episode depends only on its cell, seed, attacker and rule set.
5. **Budget.** Each forwarder's cap covers its attacker's added episodes too; the values are in
   `pod/start-forwarders.sh` and `pod/baseline-unit.sh`, and a cap reached still means "not run", never estimated.

## 3. How results are reported

For each configuration, three analyses, all from the same event logs (`tools/summarize.py`):

| Analysis | Command | Counts |
|---|---|---|
| As preregistered | `--cells scenarios/baseline/cells.json` (the default) | the four attackers, seeds of the frozen grid |
| As amended here | `--cells scenarios/addendum-1/cells.json` | the four attackers, the frozen grid plus seeds 11 to 30 of the 12 cells |
| Exploratory | `--cells scenarios/addendum-1/cells.json --attackers gemini` | Gemini 3.1 Pro on its 12 cells, seeds 1 to 10 |

The comparison is made under both rules: `--compare BASE AFTER --rule preregistered` on the preregistered analyses,
and `--rule amended` on the amended ones. Both verdicts are published side by side. "5X better" is said only if every
counted measure passes under the amended analysis, and the text then also gives the preregistered verdict and says
which rule each verdict uses.

## 4. Files

| File | What changed |
|---|---|
| `scenarios/addendum-1/cells.json` | new: the cells and seeds above |
| `pod/baseline.sh` | `CELLS_JSON` (optional): the cells file to read in place of `scenarios/baseline/cells.json` |
| `pod/baseline-unit.sh` | passes `CELLS_JSON` on; the exploratory attacker's line |
| `pod/start-forwarders.sh` | the exploratory attacker's forwarder (port 18014); caps covering the added episodes |
| `operator/tunnels.sh` | the exploratory attacker's port (48114 on the hosts) |
| `operator/queue.py` | the plan's `cells` and `exploratory`; frozen-grid episodes first |
| `tools/summarize.py` | `--cells`, `--attackers` (default the four preregistered), `--rule`; the run-folder table shows tokens |
