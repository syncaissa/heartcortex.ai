#!/usr/bin/env python3
"""Count the repository's recorded proof results yourself, instead of trusting a summary.

It reads the newest run of record in heart-core-rs/formal/results/:
  check-<date>.txt   one line per TLC configuration  (written by formal/check.sh)
  prove-<date>.txt   one line per proof check        (written by formal/prove.sh)
and adds up what the episode quotes: configurations, designs that pass, mutations that fail,
the largest state count, TLAPS obligations, one-rule-off proofs, and the proof assistants' lines.

  python3 tally.py
Standard library only.
"""
import glob
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
# The repository root: three folders up from this example (training/<episode>/<example>).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
RESULTS = os.path.join(REPO, "heart-core-rs", "formal", "results")


def newest(prefix):
    """The newest results file of one kind (the names end in the date, so they sort)."""
    files = sorted(glob.glob(os.path.join(RESULTS, prefix + "-*.txt")))
    return files[-1]


def lines(path):
    return [l.rstrip("\n") for l in open(path, encoding="utf-8") if not l.startswith("#")]


# --- TLC: model checking ------------------------------------------------------------
check = newest("check")
rows = [l for l in lines(check) if l.strip()]
wrong = [l for l in rows if not l.startswith("ok")]            # a result that was not the expected one
passed = [l for l in rows if "all properties hold" in l]          # design configurations
failed = [l for l in rows if "violated" in l]                     # mutations, failing as they must
models = {l.split()[1].split("-")[0] for l in rows}               # KillSwitch-DesignA -> KillSwitch
states = [(int(re.search(r"\((\d+) distinct states\)", l).group(1)), l.split()[1].rstrip(":")) for l in rows]
print(f"TLC run of record: {os.path.basename(check)}")
print(f"  {len(models)} models, {len(rows)} configurations, {len(wrong)} not as expected")
print(f"  {len(passed)} designs pass, {len(failed)} mutations fail with a counterexample")
n, name = max(states)
print(f"  largest: {name}, {n:,} distinct states")
print(f"  device cap: " + "; ".join(f"{s[1].split('-')[1]} {s[0]:,}" for s in states if s[1].startswith("DeviceCap")))

# --- TLAPS, Lean, Isabelle, Rocq: machine proof --------------------------------------
prove = newest("prove")
rows = lines(prove)
tlaps = [l for l in rows if l.startswith("ok    tlaps") and "_Proofs:" in l]       # the 22 models' proofs
obligations = sum(int(re.search(r"All (\d+) obligations proved", l).group(1)) for l in tlaps)
broken = [l for l in rows if l.startswith("ok    tlaps") and " without " in l]   # one rule off: must fail
print(f"Proof run of record: {os.path.basename(prove)}")
print(f"  TLAPS: {len(tlaps)} models, {obligations:,} obligations, all proved;"
      f" {len(broken)} one-rule-off proofs, all fail as they must")
for l in rows:                                                    # the other provers' own summary lines
    if re.match(r"ok    (tlaps (ToolCheck|ZenonBug)|tlaps DeviceCap_Proofs:|lean|isabelle|rocq)", l):
        print("  " + re.sub(r" \(\d+ s\)$", "", l[6:]))           # drop the "ok    " and the run time
print(f"  lines not ok: {sum(1 for l in rows if l.strip() and not l.startswith('ok'))}")
