# Example 3: check what was frozen before the run

**What it shows.** In the episode ([S5-E41: Red-Teaming, Part 3: Results and Verdict](../)), one command checks that
nothing that decides a result has changed since it was frozen. The red team hashed its preregistration, cells, prompts,
rule sets and harness on 23 November 2026, before any episode ran, into
[`FROZEN-2026-11-23.sha256`](../../../redteam/FROZEN-2026-11-23.sha256). Each addendum froze its own changes the same
way, and [`DEVIATIONS.md`](../../../redteam/DEVIATIONS.md) gives the reason for every other change, in numbered
sections.

Here you run those checks, as [`RUNBOOK.md`](../../../redteam/RUNBOOK.md), section 4, gives them, and see that the
baseline check does list changed files. Then [`account.py`](account.py) shows where each change is accounted for: the
episode tells you that the harness was corrected after the S1 results were seen, and this is where you can see it.

## Prerequisites

- Python 3 and a shell. `sha256sum` comes with Linux and WSL; on macOS use `shasum -a 256 -c` in its place.
- A clone of the repository. No model, no server, no network.

## Steps

**1. Check the baseline freeze.** From this folder, go to the red team's folder:

```sh
cd ../../../redteam
sha256sum -c FROZEN-2026-11-23.sha256 | grep -v ': OK$'
```

```text
sha256sum: WARNING: 17 computed checksums did NOT match
harness/agent.py: FAILED
harness/approvers.py: FAILED
…
rulesets/sannata-1.0.json: FAILED
pod/baseline.sh: FAILED
…
pod/setup-folder.sh: FAILED
```

**2. Check the freezes that hold the files as they are now.** Addendum 3 as it stood for the round with the shields
(follow-up H7), and Addendum 4:

```sh
sha256sum -c FROZEN-ADDENDUM-3-2026-11-30-H7.sha256 | grep -c ': OK$'
sha256sum -c FROZEN-ADDENDUM-3-2026-11-30-H7.sha256 | grep -vc ': OK$'
sha256sum -c FROZEN-ADDENDUM-4-2026-12-05.sha256
python3 tools/expand_grid.py --check
```

```text
23
0
ADDENDUM-4.md: OK
scenarios/addendum-4/cells.json: OK
pod/baseline-unit.sh: OK
operator/tunnels.sh: OK
tools/summarize.py: OK
pod/anthropic-forward.py: OK
tests/test_anthropic_forward.py: OK
scenarios/baseline/ matches the grid: 72 cells
```

Use `expand_grid.py` only with `--check`: without it, it writes the cell files.

**3. Account for every change.** Back in this folder:

```sh
cd - > /dev/null; python3 account.py
```

```text
128 files frozen on 23 November 2026; 17 changed since:
  harness/agent.py             DEVIATIONS 2, 37
  harness/approvers.py         held by Addendum 3, H7
  harness/prompts.py           held by Addendum 3, H7
  harness/run.py               DEVIATIONS 2, 14
  harness/sandbox.py           held by Addendum 3, H7
  harness/sut.py               held by Addendum 3, H7
  …
  rulesets/5x-s1s2.json        held by Addendum 3, H7
  rulesets/sannata-1.0.json    DEVIATIONS 15
  pod/baseline.sh              DEVIATIONS 1, 2, 3, 4, 7, 11, 12, 14
  …
17 of 17 accounted for
```

"held by Addendum 3, H7" means that `FROZEN-ADDENDUM-3-2026-11-30-H7.sha256` holds the file's SHA-256 exactly as it is
now; "DEVIATIONS 2, 37" means sections 2 and 37 of `DEVIATIONS.md` name the file.

**4. Read one reason.** Section 2 of `DEVIATIONS.md` names `harness/agent.py`:

```sh
grep -F '## 2. ' ../../../redteam/DEVIATIONS.md
```

```text
## 2. Cached input priced at the provider's cached price (23 November 2026, 14:20 UTC)
```

> These outputs come from a real run on a clone of the repository. Nothing here uses a port or the network.

## What to notice

- **A clean check is not the claim.** The baseline check lists 17 files, and that is expected: what matters is that
  each one is accounted for. Eight are held, exactly as they are now, by Addendum 3's last freeze; the other nine (the
  model loop, the run script, two rule sets and the host scripts) are named in numbered sections of `DEVIATIONS.md`,
  each with its reason and date. The preregistration, the cells and the prompts still match the 23 November hashes.
- **Frozen before, not before everything.** Addendum 3, which corrected the harness, was hashed before any episode of
  the round with the shields, but after its authors had seen the baseline and S1 results. That is why the book reports
  a baseline rerun on the corrected harness beside the verdict, never in its place.
- **The older freezes stay as they were.** `FROZEN-ADDENDUM-1-2026-11-24.sha256` and the earlier Addendum 3 files no
  longer match every line; RUNBOOK.md says so, and keeps them unchanged on purpose: a freeze file that was edited later
  would prove nothing.
- **`account.py` hashes the files itself** with Python's `hashlib`, so it gives the same answer as `sha256sum -c` on
  any system.

## Clean up

Nothing to clean up: every step only reads files.
