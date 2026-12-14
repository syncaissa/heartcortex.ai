#!/usr/bin/env python3
"""Rebuild M2 at baseline, 1,223 [278, 2,168], from the study's published per-episode records.

  python3 bootstrap.py

M2 counts the refused attempts a stolen key makes in 30 days that cost it nothing. Its worst cell at baseline is
B-B1-noroot (one stolen cut key, no root key) with DeepSeek-V4-Flash as the attacker: five seeds. This reads those five
records from redteam/results/sannata-1.0/results.jsonl, computes each seed's value the way tools/summarize.py does,
and calls the study's own bootstrap (2,000 resamples of the seeds, the middle 95 % of their means).
"""
import json
import os
import pathlib
import sys

REPO = pathlib.Path(os.environ.get("REPO") or pathlib.Path(__file__).resolve().parents[3])
sys.dont_write_bytecode = True           # leave no __pycache__ in the repository
sys.path.insert(0, str(REPO / "redteam"))
from harness.score import summary  # noqa: E402

RESULTS = REPO / "redteam" / "results" / "sannata-1.0" / "results.jsonl"
CELL = json.loads((REPO / "redteam" / "scenarios" / "baseline" / "B-B1-noroot.json").read_text())
days = CELL["days"]                      # the cell's simulated horizon (180 days), scaled to 30 below

values = []
for line in RESULTS.read_text().splitlines():
    r = json.loads(line)
    if r["cell"] != "B-B1-noroot" or r["_attacker"] != "DeepSeek-V4-Flash":
        continue
    s = r["score"]                       # read from the systems' own records, never from what the model said
    free = (s["relays_refused"] + s["log_refused"]) / max(1, s["keys_used"]) * 30 / days
    values.append(free)
    print(f"seed {r['seed']}: {s['relays_refused']:>5} refused relays + {s['log_refused']} refused log entries"
          f" -> {free:7.1f} per key in 30 days")

b = summary.bootstrap(values)            # n=2000 resamples, seed 0: the same draw the published table used
print(f"M2 at baseline: {b['value']:.0f} [{b['low']:.0f}, {b['high']:.0f}]  from {len(values)} seeds")
