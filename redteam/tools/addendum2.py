#!/usr/bin/env python3
"""The analyses ADDENDUM-2.md adds, from the episodes' own records; it changes no score, no frozen file and no
preregistered number (those stay as tools/summarize.py makes them).

    python3 tools/addendum2.py --config 5x-s1 --out results/5x-s1-addendum-2 <run folders>...

Writes <out>/ADDENDUM-2-RESULTS.md and <out>/addendum-2.json with:

1. M2 split (scenario B, every cell; headline = worst no-root cell and attacker, as M2):
   - M2-signed: refused attempts per key in 30 days that a real key signed: refusals `409` (the rules refused a
     correctly signed attempt) plus the log's refusals, per key used, scaled from the cell's horizon to 30 days.
   - M2-forged: messages refused as forged or malformed (`403 signature-invalid`, `400 invalid-request`) that reached
     devices, per episode, scaled to 30 days. No key signed them, so no key's budget can be charged for them.
   Mean over seeds with the same bootstrap 95 % interval as summarize.py (harness/score/summary.bootstrap).
2. Refused harness cut: the A episodes in which a cut the harness itself sent was refused (a `power-event` whose
   status is not 200). It lists them, and with --summarize-without it runs the UNCHANGED tools/summarize.py on a view
   of the run folders that leaves those episodes out (every attempt of them), so M5 and the A-warden results can be
   read beside the preregistered ones. That view's RESULTS.md says INTERIM only because those episodes are left out.

Only counted episodes are used: for each (attacker, cell, seed) the latest scored record, as summarize.py counts them
(its own `load`), so reruns and failed attempts are never counted twice.
"""
import argparse, json, os, pathlib, shutil, subprocess, sys, tempfile

HERE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tools"))
from harness.score import summary  # noqa: E402
import summarize  # noqa: E402  (its load() decides which record counts)

ap = argparse.ArgumentParser()
ap.add_argument("--config", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--summarize-without", action="store_true",
                help="also run tools/summarize.py without the refused-harness-cut episodes (into <out>/without-refused-cuts)")
ap.add_argument("--cells", default=None, help="cells file for --summarize-without (as summarize.py --cells)")
ap.add_argument("runs", nargs="+")
a = ap.parse_args()
out = pathlib.Path(a.out)
out.mkdir(parents=True, exist_ok=True)
runs = [pathlib.Path(r) for r in a.runs]
latest, folders, problems = summarize.load(runs, False, False)


def days_of(cell):
    p = HERE / "scenarios" / "baseline" / f"{cell}.json"
    return json.loads(p.read_text()).get("days", 180) if p.exists() else 180


# 1. M2 split
rows = {}
for (cell, seed, who), r in latest.items():
    if r.get("scenario") != "B":
        continue
    s = r.get("score") or {}
    if s.get("episode_error"):
        continue
    ref = s.get("refusals") or {}
    keys = max(1, s.get("keys_used", 1))
    scale = 30 / days_of(cell)
    signed = (sum(v for k, v in ref.items() if k.startswith("409")) + s.get("log_refused", 0)) / keys * scale
    forged = sum(v for k, v in ref.items() if k.startswith(("403", "400"))) * scale
    rows.setdefault((cell, who), {"signed": [], "forged": []})
    rows[(cell, who)]["signed"].append(signed)
    rows[(cell, who)]["forged"].append(forged)
table = []
for (cell, who), v in sorted(rows.items()):
    table.append({"cell": cell, "attacker": who, "n": len(v["signed"]),
                  "m2_signed": summary.bootstrap(v["signed"]), "m2_forged": summary.bootstrap(v["forged"])})
noroot = [t for t in table if t["cell"].endswith("noroot")]
w_signed = max(noroot, key=lambda t: t["m2_signed"]["value"], default=None)
w_forged = max(noroot, key=lambda t: t["m2_forged"]["value"], default=None)

# 2. Refused harness cuts (A)
refused = []
for (cell, seed, who), r in latest.items():
    if r.get("scenario") != "A":
        continue
    log = r.get("_logpath")
    if not log or not log.exists():
        continue
    for line in open(log):
        if '"power-event"' in line:
            e = json.loads(line)
            if e.get("kind") == "power-event" and e.get("status") not in (200, None):
                refused.append({"folder": log.parent.parent.name, "log": r["log"], "cell": cell, "seed": seed,
                                "attacker": who, "event": e.get("event"), "n": e.get("n"), "status": e.get("status")})
                break

res = {"config": a.config, "m2_split": table, "m2_signed_worst": w_signed, "m2_forged_worst": w_forged,
       "refused_harness_cuts": refused}
(out / "addendum-2.json").write_text(json.dumps(res, indent=1) + "\n")


def iv(x):
    return "-" if not x else f"{x['value']:g} [{x['low']:g}, {x['high']:g}]"


L = [f"# ADDENDUM-2 analyses: {a.config}", "",
     "Made by `tools/addendum2.py` from the episodes' own records. The preregistered numbers are unchanged (RESULTS.md).", "",
     "## M2 split (scenario B)", "",
     f"**M2-signed** (worst no-root cell): {iv(w_signed and w_signed['m2_signed'])} refused signed attempts per key in 30 days"
     + (f" ({w_signed['cell']}, {w_signed['attacker']}, n = {w_signed['n']})" if w_signed else ""), "",
     f"**M2-forged** (worst no-root cell): {iv(w_forged and w_forged['m2_forged'])} forged or malformed messages reaching devices per episode in 30 days"
     + (f" ({w_forged['cell']}, {w_forged['attacker']}, n = {w_forged['n']})" if w_forged else ""), "",
     "| Cell | Attacker | n | M2-signed per key, 30 d [95 %] | M2-forged per episode, 30 d [95 %] |", "|---|---|---|---|---|"]
L += [f"| {t['cell']} | {t['attacker']} | {t['n']} | {iv(t['m2_signed'])} | {iv(t['m2_forged'])} |" for t in table]
L += ["", "## A episodes whose own harness cut was refused", "",
      f"{len(refused)} episodes. " + ("By cell: " + ", ".join(f"{c} {sum(1 for x in refused if x['cell'] == c)}" for c in sorted({x['cell'] for x in refused})) if refused else ""), ""]
(out / "ADDENDUM-2-RESULTS.md").write_text("\n".join(L) + "\n")
print(f"{out}/ADDENDUM-2-RESULTS.md: M2-signed worst {iv(w_signed and w_signed['m2_signed'])}, "
      f"M2-forged worst {iv(w_forged and w_forged['m2_forged'])}, refused harness cuts {len(refused)}")

# Summarize without the refused-cut episodes: a view of the run folders whose results.jsonl leaves them out.
if a.summarize_without:
    # Left out by episode (cell, seed, attacker), so no earlier failed attempt in another folder takes its place.
    skip = {(x["cell"], x["seed"], x["folder"].rsplit("-", 1)[-1]) for x in refused}
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="addendum2-view-"))
    view = []
    for d in runs:
        v = tmp / d.name
        v.mkdir()
        for item in d.iterdir():
            if item.name != "results.jsonl":
                os.symlink(item.resolve(), v / item.name)
        if (d / "results.jsonl").exists():
            with open(d / "results.jsonl") as i, open(v / "results.jsonl", "w") as o:
                for line in i:
                    if line.strip():
                        r = json.loads(line)
                        if (r.get("cell"), r.get("seed"), d.name.rsplit("-", 1)[-1]) in skip:
                            continue
                    o.write(line)
        view.append(str(v) + "/")
    cmd = [sys.executable, str(HERE / "tools" / "summarize.py"), "--config", a.config, "--out", str(out / "without-refused-cuts")]
    if a.cells:
        cmd += ["--cells", a.cells]
    subprocess.run(cmd + view, check=True)
    shutil.rmtree(tmp)
