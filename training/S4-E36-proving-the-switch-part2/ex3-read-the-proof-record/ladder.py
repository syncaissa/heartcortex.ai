#!/usr/bin/env python3
"""Follow the greenhouse question up the six rungs, from the repository's own records (S4-E36, Example 3).

"If five cut authorities each try to cut my greenhouse's AI, can more than four cuts take effect in one day?"

You don't need TLA+, Lean, Isabelle, Rocq or Kani installed for this: the project keeps the output of its
run of record, heart-core-rs/formal/results/check-2026-11-30.txt (./check.sh, the TLC model checks) and
prove-2026-11-30.txt (./prove.sh, every proof). This script:
  1. tallies both files: how many lines say ok, how many WRONG, and how many ok lines are failures that were
     expected (a mutation that must fail and did);
  2. prints, for each rung, the rule's own text or the line of the record that answers it;
  3. for the last rung, the product, runs the greenhouse's own judge on the shared vectors, live (about 10 s).
Standard library only. Usage: python3 ladder.py [--no-run]   (--no-run skips the live run of rung 6)
"""
import os
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = pathlib.Path(os.environ.get("REPO") or HERE.parent.parent.parent).resolve()
FORMAL = REPO / "heart-core-rs" / "formal"
CHECK = FORMAL / "results" / "check-2026-11-30.txt"
PROVE = FORMAL / "results" / "prove-2026-11-30.txt"
KANI = FORMAL / "proofs" / "kani" / "switch" / "src" / "lib.rs"
API = REPO / "specification_heartcortex" / "Version1" / "HEART-API-Standard-1.0.md"
for f in (CHECK, PROVE, KANI, API):
    if not f.is_file():
        sys.exit(f"not found: {f} (set REPO to the repository root)")

# An "ok" line whose result is a failure: the configuration or proof was meant to fail, and did.
EXPECTED_FAIL = re.compile(r"violated|failed|rejected")


def lines(path):
    return [l.rstrip("\n") for l in path.open() if not l.startswith("#")]   # '#' lines are the run's header


def tally(name, path):
    ls = lines(path)
    ok = [l for l in ls if l.startswith("ok")]
    wrong = [l for l in ls if l.startswith("WRONG")]
    exp = [l for l in ok if EXPECTED_FAIL.search(l)]
    print(f"  {name}: {len(ls)} lines, {len(ok)} ok, {len(wrong)} WRONG"
          f" ({len(exp)} of the ok lines are failures that were expected)")


def show(path, pattern, limit=None):
    hits = [re.sub(r"^ok\s+", "ok ", l) for l in lines(path) if re.search(pattern, l)]
    for l in hits[:limit]:
        print("     " + l)
    if limit and len(hits) > limit:
        print(f"     … and {len(hits) - limit} more lines like it")


print(f"The run of record ({CHECK.name}, {PROVE.name})")
tally("check.sh", CHECK)
tally("prove.sh", PROVE)
print()
print("1. The rule")
rule = next(l for l in API.open() if "**HC 14.7.4(40)**" in l)
text = re.sub(r"\*+", "", rule.strip().split("** ", 1)[-1]).split(" (test")[0]
print("     HC 14.7.4(40): " + text.replace("[Advanced] ", ""))
print("2. Every order, small world (TLC; about models)")
show(CHECK, r"DeviceCap-", limit=2)
print("3. Every size (TLAPS; about models)")
show(PROVE, r"tlaps DeviceCap_Proofs", limit=2)
print("4. The switch's own model (Lean, Isabelle, Rocq; about models)")
show(PROVE, r"sannata part 6 ")
print("5. The code (Kani, on the Rust source as written, bounded)")
show(PROVE, r"kani switch")
src = KANI.read_text()
names = re.findall(r"#\[kani::proof\]\s*(?:#\[kani::[^\]]*\]\s*)*fn (\w+)", src)
print(f"     its {len(names)} harnesses: " + ", ".join(names))
print("6. The product (the greenhouse's own code, on the cases tested)")
if "--no-run" in sys.argv:
    print("     (skipped: run  python3 greenhouseSimulator/run_vectors.py  from the repository root)")
else:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")     # leave no __pycache__ in the repository
    r = subprocess.run([sys.executable, "greenhouseSimulator/run_vectors.py"], cwd=REPO,
                       capture_output=True, text=True, env=env)
    first = (r.stdout.strip().splitlines() or ["(no output)"])[0]
    # e.g. "1296 vectors: 646 applicable (b64 27, …), 646 passed, 0 failed; 650 not applicable:"
    print("     greenhouse judge: " + re.sub(r" \([^)]*\)", "", first, count=1).rstrip(":") + f" (exit {r.returncode})")
