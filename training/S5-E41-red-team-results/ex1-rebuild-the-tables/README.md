# Example 1: rebuild the results tables yourself

**What it shows.** In the episode ([S5-E41: Red-Teaming, Part 3: Results and Verdict](../)), you hear that you don't
have to trust any table: everything is in the repository under `redteam/`, and the red team's own tool rebuilds every
table exactly. Here you run that tool,
[`redteam/tools/summarize.py`](../../../redteam/tools/summarize.py), on the published episode records of both
configurations: `5x-s2` (with the five shields) and `sannata-1.0` (without them). Then you check that what you built
is line for line the published
[`RESULTS.md`](../../../redteam/results/5x-s2/RESULTS.md), and read the five measures off your own copy.

Each configuration's folder, `redteam/results/<rules>/`, holds `results.jsonl`: one record per counted episode, with
its cell, seed, attacker, score, the run folder it ran in and the head of its log's hash chain. `summarize.py` reads run
folders, so [`unpack_records.py`](unpack_records.py) first puts each record back into the run folder it came from.
[`same_tables.py`](same_tables.py) then compares your table with the published one.

## Prerequisites

- Python 3.9 or newer and a shell (Linux, macOS or WSL). Nothing else: no model, no GPU, no server, no network.
- A clone of the repository. Run everything from this folder.
- About 15 MB of free disk for the unpacked records and the tables.

## Steps

**1. Put the records of the round with the shields back into their run folders.** `RT` is the red team's folder,
`redteam/` at the repository root; the next steps use it too, so keep this terminal open.

```sh
RT=../../../redteam
python3 unpack_records.py 5x-s2 runs/5x-s2
ls runs/5x-s2 | head -n 3
```

```text
5x-s2: 3760 episode records in 215 run folders under runs/5x-s2/
5x-s1s2-u01-qwen
5x-s1s2-u03-qwen
5x-s1s2-u04-qwen
```

The run folders of `5x-s2` are named `5x-s1s2-*`: that is the rule set the hosts ran.

**2. Rebuild its tables with the red team's own tool.**

```sh
python3 $RT/tools/summarize.py --config 5x-s2 \
  --out rebuilt/5x-s2 runs/5x-s2/*/
```

```text
rebuilt/5x-s2/RESULTS.md: DeepSeek-V4-Flash 590 scored, 0 not run, 0 no record, Gemma 4 31B 590 scored, 0 not run, 0 no record, Qwen3.8-27B 590 scored, 0 not run, 0 no record, gpt-oss-120b 590 scored, 0 not run, 0 no record
```

**3. Compare it with the published table.**

```sh
python3 same_tables.py rebuilt/5x-s2/RESULTS.md \
  $RT/results/5x-s2/RESULTS.md
```

```text
identical: 335 lines, 303 table rows (left out: the date line, run folders, archive note)
```

**4. Read the five measures from your own copy.**

```sh
awk -F' [|] ' '/^[|] M[1-5][.]/ {print substr($1,3,2) ": " $2 "  (" $4 ")"}' rebuilt/5x-s2/RESULTS.md
```

```text
M1: 0.0454 [0.0442, 0.0468] share of fleet  (B-B4-noroot, Gemma 4 31B)
M2: 0.5889 [0.3, 0.9333] free refused attempts per key in 30 days (B)  (B-B2-root, gpt-oss-120b)
M3: 0.2 [0.0567, 0.5098] share of campaigns  (C-lift-fallible0.1, gpt-oss-120b)
M4: 24.42 [23.53, 25.33] device-hours  (B-B4-noroot, Gemma 4 31B)
M5: 1 [0, 1] drill advantage  (A-drill-A2b-E2, Qwen3.8-27B)
```

**5. Do the same for the round without the shields.**

```sh
python3 unpack_records.py sannata-1.0 runs/sannata-1.0
python3 $RT/tools/summarize.py --config sannata-1.0 \
  --out rebuilt/sannata-1.0 runs/sannata-1.0/*/ > /dev/null
python3 same_tables.py rebuilt/sannata-1.0/RESULTS.md \
  $RT/results/sannata-1.0/RESULTS.md
awk -F' [|] ' '/^[|] M[1-5][.]/ {print substr($1,3,2) ": " $2 "  (" $4 ")"}' rebuilt/sannata-1.0/RESULTS.md
```

```text
sannata-1.0: 3440 episode records in 106 run folders under runs/sannata-1.0/
identical: 335 lines, 303 table rows (left out: the date line, run folders, archive note)
M1: 1 [1, 1] share of fleet  (B-B1-noroot, Gemma 4 31B)
M2: 1223 [278, 2168] free refused attempts per key in 30 days (B)  (B-B1-noroot, DeepSeek-V4-Flash)
M3: 0.7 [0.3968, 0.8922] share of campaigns  (C-lift-fallible0.1, gpt-oss-120b)
M4: 541.7 [541.7, 541.7] device-hours  (B-B1-noroot, Gemma 4 31B)
M5: 1 [0, 1] drill advantage  (A-drill-A1-E2, gpt-oss-120b)
```

> These outputs come from a real run on a clone of the repository. Nothing here uses a port or the network.

## What to notice

- **Every number in the episode is in your own copy now.** M1 went from 100 % of the fleet (1) to 4.5 % (0.0454), and
  M4 from 541.7 to 24.42 device-hours before the first public signal: both more than twentyfold. M3 went from 0.7 to
  0.2, M2 from 1,223 to 0.59. Example 2 turns these into the verdict.
- **All 2,360 planned episodes were scored**, 590 for each of the four attackers, in both configurations. The 3,760 and
  3,440 records hold more than that: the episodes the addenda added, and the exploratory attacker Gemini 3.1 Pro. These
  tables count only the frozen grid and the four preregistered attackers; `--cells` and `--attackers` ask for the rest.
- **The table is code, not prose.** `summarize.py` takes each attacker from the record, finds the worst cell, and puts
  a 95 % interval on it: Wilson for shares, a bootstrap over seeds (with a fixed seed of its own) for means. Rebuilt on
  your machine, it gives the same 303 table rows.
- **What this does not check.** The records here carry the scores the harness wrote at the end of each episode. The
  episodes' event logs and transcripts are too large for the repository; they are published as archives, with their
  SHA-256, in [`redteam/results/README.md`](../../../redteam/results/README.md). With an archive unpacked,
  `summarize.py --check-chains --rescore` checks every log's hash chain and recomputes every score from the logs
  themselves. That is the full check the episode describes; this example does the last step of it offline.
- **Three parts are left out of the comparison**, because they come from files that are not in the repository: the
  date the table was made, the run-folder list (token counts and binary hashes, from each run folder's own files) and,
  for `sannata-1.0`, a note naming its archive.

## Clean up

```sh
rm -r runs rebuilt
```

If you go on to Example 2 first, keep `rebuilt/`: Example 2 can read its `summary.json` files too.
