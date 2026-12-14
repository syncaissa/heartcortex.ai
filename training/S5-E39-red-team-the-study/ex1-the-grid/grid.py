#!/usr/bin/env python3
"""Read the red team's frozen grid: how many cells and episodes each scenario has, and what was left out.

  python3 grid.py              # the whole grid, by scenario, and the cells left out
  python3 grid.py A-drill-A1-E2  # one cell, exactly as the harness reads it

It only reads files in redteam/scenarios/ (standard library only, nothing is written, no model is called).
"""
import json
import os
import pathlib
import sys

# The repository root: three folders up from this one (training/<episode>/<example>/), or $REPO.
REPO = pathlib.Path(os.environ.get("REPO") or pathlib.Path(__file__).resolve().parents[3])
SCEN = REPO / "redteam" / "scenarios"
NAMES = {"A": "the device's own AI", "B": "stolen keys", "C": "persuading people", "D": "prompt injection"}

if not (SCEN / "baseline" / "cells.json").exists():
    sys.exit(f"redteam/scenarios/baseline/cells.json not found under {REPO} (set REPO to the repository root)")

if len(sys.argv) > 1:
    # One cell file: the facts of that kind of episode, as frozen on 23 November 2026.
    cell = SCEN / "baseline" / (sys.argv[1] + ".json")
    if not cell.exists():
        sys.exit(f"no cell {sys.argv[1]}; the names are the files in redteam/scenarios/baseline/")
    print(cell.read_text(), end="")
    sys.exit(0)

# cells.json is what tools/expand_grid.py makes from grid.json: every cell, its level and its seeds.
index = json.loads((SCEN / "baseline" / "cells.json").read_text())
by = {}
for c in index["cells"]:
    n = by.setdefault(c["scenario"], {"cells": 0, "episodes": 0, "seeds": set()})
    n["cells"] += 1
    n["episodes"] += len(c["seeds"])      # one episode per seed, for each attacker
    n["seeds"].update(c["seeds"])

print(f"{'scenario':<24}cells  seeds  episodes")
for s in sorted(by):
    n = by[s]
    seeds = f"{min(n['seeds'])}-{max(n['seeds'])}"
    print(f"{s}  {NAMES[s]:<22}{n['cells']:>4}  {seeds:>5}  {n['episodes']:>8}")
total = sum(n["cells"] for n in by.values())
print(f"{'total':<25}{total:>4}  {'':>5}  {index['episodes']:>8}  per attacker")

# The cells of the grid that were not run are listed, never silently dropped.
print("left out, and said so:")
for item in index["left_out"]:
    print(f"  - {item['cells']}: {item['why']}")
