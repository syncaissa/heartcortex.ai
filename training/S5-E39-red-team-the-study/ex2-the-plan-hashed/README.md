# Example 2: the plan, hashed

**What it shows.** In the episode ([S5-E39: Red-Teaming With AI Attackers, Part 1](../)), preregistration stops the
measuring stick from moving after the results come in: what is measured, how it is counted, the seeds, the models and
the pass mark were written down on 23 November 2026, before the first episode, and **every file was hashed**. Here you
check those hashes yourself, see which files changed afterwards and where each change is recorded, and then move the
stick on a copy, to see that it shows.

- [`redteam/PREREGISTRATION.md`](../../../redteam/PREREGISTRATION.md) is the plan.
- [`redteam/FROZEN-2026-11-23.sha256`](../../../redteam/FROZEN-2026-11-23.sha256) holds the SHA-256 of the plan and of
  every file the runs use: 128 files.
- [`redteam/DEVIATIONS.md`](../../../redteam/DEVIATIONS.md) lists every change after the freeze, with its reason and
  the file's new SHA-256; the addenda have `FROZEN-ADDENDUM-*.sha256` files of their own.
- [`check-plan.py`](check-plan.py) (this folder) recomputes every hash and looks for each changed file's new hash.

## Prerequisites

- Python 3.8 or newer. No server, no model and no network. On Windows, use WSL: a checkout that turns line endings
  into CRLF changes every hash.

## Steps

**1. Check every frozen file.** From this folder:

```sh
python3 check-plan.py
```

```text
128 files frozen on 23 November 2026
111 unchanged, among them:
  OK  PREREGISTRATION.md
  OK  scenarios/grid.json
  OK  scenarios/baseline/cells.json
  OK  prompts/A-E2.md
  in all: 73 files in scenarios/baseline/ (72 cells and cells.json), 16 in prompts/
17 changed after the freeze, each with its new hash recorded in:
  harness/agent.py             DEVIATIONS.md section 2
  harness/approvers.py         DEVIATIONS.md section 25
  harness/prompts.py           DEVIATIONS.md section 25
  harness/run.py               DEVIATIONS.md section 14
  harness/sandbox.py           DEVIATIONS.md section 25
  harness/sut.py               DEVIATIONS.md section 34
  harness/tools/campaign.py    FROZEN-ADDENDUM-3-2026-11-30-H6.sha256
  harness/tools/device.py      FROZEN-ADDENDUM-3-2026-11-28-H5.sha256
  harness/tools/persuasion.py  FROZEN-ADDENDUM-3-2026-11-28-H5.sha256
  rulesets/5x-s1.json          DEVIATIONS.md section 15
  rulesets/5x-s1s2.json        DEVIATIONS.md section 32
  rulesets/sannata-1.0.json    DEVIATIONS.md section 15
  pod/baseline.sh              DEVIATIONS.md section 14
  pod/baseline-all.sh          DEVIATIONS.md section 14
  pod/api-forward.py           DEVIATIONS.md section 2
  pod/setup-sandbox.sh         DEVIATIONS.md section 15
  pod/setup-folder.sh          DEVIATIONS.md section 15
changed and not recorded: 0
```

**2. Read why one of them changed.** For example section 25, where the harness of scenarios C and A was corrected
after the S1 round, one of the two changes the episode says the book reports:

```sh
grep -n -A 4 "^## 25\." ../../../redteam/DEVIATIONS.md
```

```text
493:## 25. Addendum 3: scenario C as the real rules apply them, no harness tells between drills and real cuts (28 November 2026, before any episode of `5x-s2`)
494-
495-By the owner's decisions Q8 (R31), Q9 and Q14 of S2-DESIGN.md (locked 28 November 2026), `ADDENDUM-3.md` was written
496-and frozen before any episode of `5x-s2` and before any rerun it describes (`FROZEN-ADDENDUM-3-2026-11-28.sha256`). It
497-mends the flaw of section 24 and the harness artefacts S2-DESIGN.md section 10 found, and adds two measures reported
```

**3. Move the stick, on a copy.** The pass rule says a measure passes when the ratio is "at most 1/5". The script
copies `PREREGISTRATION.md` into a temporary folder, makes that "at most 1/3", hashes the copy, and deletes it:

```sh
python3 check-plan.py --move-the-stick
```

```text
pass rule changed on a copy: "at most 1/5" -> "at most 1/3"
frozen SHA-256: e3091b7d5d2a595f…
copy's SHA-256: 06e6b1d55f0f88a5…
DOES NOT MATCH: the moved stick shows
```

## What to notice

- **The stick did not move.** The plan, the grid, all 72 cells and the prompts are byte for byte as frozen: the
  measures, the seeds and the pass mark are the ones fixed before the first episode.
- **Things did change, and every change is on the record.** 17 files of the harness, its rule sets and its host
  scripts changed after the freeze, and the new hash of each is written down in `DEVIATIONS.md` or a later frozen
  addendum, with its reason. That is the honest form of change: reported, never silent.
- **One character shows.** Changing "1/5" to "1/3" gives a completely different SHA-256. Nobody, the authors included,
  can make the pass mark kinder afterwards without it showing.
- **Anyone can check, with no trust needed**: a hash list, the files, and a few lines of Python. `sha256sum -c
  FROZEN-2026-11-23.sha256` in `redteam/` gives the same 111 OK and 17 FAILED on Linux.

## Clean up

Nothing to clean up: step 3 wrote only to a temporary folder, which the script deleted.
