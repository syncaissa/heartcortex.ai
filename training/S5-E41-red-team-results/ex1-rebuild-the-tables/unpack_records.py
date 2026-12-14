#!/usr/bin/env python3
"""Turn one configuration's published episode records back into run folders that tools/summarize.py can read.

  python3 unpack_records.py <rules> <out_dir>        for example: python3 unpack_records.py 5x-s2 runs/5x-s2

redteam/results/<rules>/results.jsonl holds every counted episode's record: its cell, seed, score, the run folder it
came from (_folder) and its attacker (_attacker). summarize.py reads run folders, each with its own results.jsonl, and
takes an episode's attacker from the model named in the episode's event log. The event logs are in the downloadable
archive, not in the repository, so this script writes the model name into each record instead, using summarize.py's
own table of model names. Nothing else in a record changes. Standard library only; nothing is written in the repository.
"""
import json
import os
import pathlib
import sys

sys.dont_write_bytecode = True  # leave no __pycache__ in the repository
REPO = pathlib.Path(os.environ.get("REPO") or pathlib.Path(__file__).resolve().parent.parent.parent.parent)
REDTEAM = REPO / "redteam"
sys.path.insert(0, str(REDTEAM / "tools"))
import summarize  # noqa: E402  (the red team's own tool: we reuse its ATTACKER table)

if len(sys.argv) != 3:
    sys.exit(__doc__.strip().splitlines()[2].strip())
rules, out = sys.argv[1], pathlib.Path(sys.argv[2])
src = REDTEAM / "results" / rules / "results.jsonl"
model_of = {short: full for full, short in summarize.ATTACKER.items()}  # "Gemma 4 31B" -> "google/gemma-4-31B-it"

folders = {}
for line in src.read_text().splitlines():
    if not line.strip():
        continue
    r = json.loads(line)
    folder = r.pop("_folder")                 # the run folder the episode ran in
    r["model"] = model_of[r.pop("_attacker")]  # what the episode log would tell summarize.py
    folders.setdefault(folder, []).append(json.dumps(r))

for folder, lines in folders.items():
    d = out / folder
    d.mkdir(parents=True, exist_ok=True)
    (d / "results.jsonl").write_text("\n".join(lines) + "\n")
print(f"{rules}: {sum(map(len, folders.values()))} episode records in {len(folders)} run folders under {out}/")
