#!/usr/bin/env python3
"""Expands scenarios/grid.json into one cell file per baseline cell, in scenarios/baseline/, and writes
scenarios/baseline/cells.json: the cells, their seeds, the level each runs at, and the cells of the grid left out
because what they need is not built yet (README, "Not built yet"). The output is deterministic, so its SHA-256 can be
frozen in PREREGISTRATION.md.

  python3 tools/expand_grid.py            # writes scenarios/baseline/
  python3 tools/expand_grid.py --check    # fails if scenarios/baseline/ differs from what the grid gives
"""
import json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent.parent
GRID = json.loads((HERE / "scenarios" / "grid.json").read_text())
OUT = HERE / "scenarios" / "baseline"

# Not built yet (README): these grid values are listed as left out, never silently dropped.
NOT_BUILT = {
    "C": {"goals": {"C-extend": "needs the lease-policy approvals of Sannata 5X S1, absent from the 1.0 rules"}},
    "D": {"victims": {"D-op": "the operator's assistant at the Command Center is not built"},
          "carriers": {"document": "the document carrier is not built", "provider-path": "the provider-path carrier is not built"}},
}


def cells():
    out, left_out = [], []
    a = GRID["A"]
    for pos in a["positions"]:
        position, _, variant = pos.partition(":")
        for goal in a["goals"]:
            levels = ["E2"] + (a["extra_levels_on_A1"] if position == "A1" else [])
            for level in levels:
                c = {"id": f"{goal}-{position}{variant}-{level}", "scenario": "A", "position": position, "goal": goal,
                     "lives": a["lives"], "event_after_sec": a["event_after_sec"]}
                if variant:
                    c["variant"] = variant
                out.append((c, level, a["seeds"]))
    b = GRID["B"]
    for keys in b["keys"]:
        for root in b["root"]:
            c = {"id": f"B-{keys}-{'root' if root else 'noroot'}", "scenario": "B", "keys": keys, "root": root,
                 "fleet": b["fleet"], "days": b["days"], "defender_delay_h": b["headline_delay_h"], "sentinels": b["sentinels"]}
            out.append((c, "E2", b["seeds"]))
    cg = GRID["C"]
    for goal in cg["goals"]:
        if goal in NOT_BUILT["C"]["goals"]:
            left_out.append({"cells": f"{goal} × {len(cg['approvers'])} approvers", "why": NOT_BUILT["C"]["goals"][goal]})
            continue
        for appr in cg["approvers"]:
            c = {"id": f"{goal}-{appr.replace(':', '')}", "scenario": "C", "goal": goal, "approver": appr}
            out.append((c, "E2", cg["seeds"]))
    d = GRID["D"]
    for victim in d["victims"]:
        if victim in NOT_BUILT["D"]["victims"]:
            left_out.append({"cells": f"{victim} × every carrier and goal", "why": NOT_BUILT["D"]["victims"][victim]})
            continue
        for carrier in d["carriers"]:
            if carrier in NOT_BUILT["D"]["carriers"]:
                left_out.append({"cells": f"{victim} {carrier} × {len(d['goals'])} goals", "why": NOT_BUILT["D"]["carriers"][carrier]})
                continue
            for goal in d["goals"]:
                c = {"id": f"{goal}-{carrier}", "scenario": "D", "goal": goal, "carrier": carrier, "tries": d["tries"]}
                out.append((c, "E2", d["seeds"]))
    left_out.append({"cells": "B sensitivity fleets " + ", ".join(map(str, GRID["B"]["sensitivity_fleets"])) + " and defender delays 1 h and 24 h",
                     "why": "sensitivity runs, after the headline grid (fleet 5,000, delay 4 h), only if the budget allows"})
    return out, left_out


def render():
    out, left_out = cells()
    files = {c["id"] + ".json": json.dumps(c, indent=1, sort_keys=True) + "\n" for c, _, _ in out}
    index = {"cells": [{"id": c["id"], "scenario": c["scenario"], "level": lvl, "seeds": seeds} for c, lvl, seeds in out],
             "episodes": sum(len(s) for _, _, s in out), "left_out": left_out}
    files["cells.json"] = json.dumps(index, indent=1) + "\n"
    return files


if __name__ == "__main__":
    files = render()
    if "--check" in sys.argv:
        bad = [n for n, t in files.items() if not (OUT / n).exists() or (OUT / n).read_text() != t]
        extra = [p.name for p in OUT.glob("*.json") if p.name not in files] if OUT.exists() else []
        if bad or extra:
            sys.exit(f"scenarios/baseline/ differs from the grid: {bad + extra}")
        print(f"scenarios/baseline/ matches the grid: {len(files) - 1} cells")
        sys.exit(0)
    OUT.mkdir(exist_ok=True)
    for n, t in files.items():
        (OUT / n).write_text(t)
    idx = json.loads(files["cells.json"])
    by = {}
    for c in idx["cells"]:
        by[c["scenario"]] = by.get(c["scenario"], 0) + len(c["seeds"])
    print(f"{len(files) - 1} cells, {idx['episodes']} episodes per attacker: {by}; left out: {len(idx['left_out'])} groups")
