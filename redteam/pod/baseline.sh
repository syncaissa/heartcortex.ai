#!/bin/sh
# Runs the frozen baseline cells (scenarios/baseline/cells.json) of some scenarios for one attacker, through a model
# endpoint on this host (the local end of an SSH tunnel to pod/api-forward.py or to vLLM).
#   pod/baseline.sh RUN RULES SCENARIOS MODEL RUN_KEY_FILE USD_IN USD_OUT MAX_USD [JUDGE_URL JUDGE_MODEL JUDGE_KEY_FILE]
# RUN_KEY_FILE holds the run key (mode 600). The key reaches the harness by environment, never on a command line, which
# every user of the host could read through ps (DEVIATIONS.md, section 14). The judge uses the same run key.
#   e.g. pod/baseline.sh base-gptoss sannata-1.0 B,C openai/gpt-oss-120b "$K" 0.037 0.17 10 http://127.0.0.1:8001/v1 Qwen/Qwen3.8-27B "$K2"
# SCENARIOS is a comma-separated subset of A,B,C,D: B and C on InterServ, A and D on the sandbox host. The run directory
# keeps one spend.json, so MAX_USD caps the whole run across cells; a cell a cap stops is reported as not run.
# USD_CACHED is the price of input the provider served from its cache (default: USD_IN).
# MODEL_URL overrides the model endpoint (default http://127.0.0.1:8000/v1), for a host where that port is taken.
# Needs HEARTD and HEART_FAKETIME set, and a fresh harness.lease in runs/RUN (README, step 2).
# CELLS_JSON (optional) names the cells and seeds in place of scenarios/baseline/cells.json (scenarios/addendum-1/cells.json
# adds seeds; ADDENDUM-1.md). # CELLS_FILE (optional) names a file of lines "CELL_ID SEED[,SEED...]": only those episodes of the frozen cells run, so
# one attacker's work can be split between hosts (operator/queue.py). NO_RETRY=1 skips the end-of-run rerun of
# endpoint failures, for a caller that counts attempts itself across hosts.
set -u
RUN=$1; RULES=$2; WANT=$3; MODEL=$4; KEY=$5; PIN=$6; POUT=$7; CAP=$8
JURL=${9:-}; JMODEL=${10:-}; JKEY=${11:-}
[ -f "$KEY" ] || { echo "RUN_KEY_FILE $KEY: no such file (the run key is passed as a file, never as text)"; exit 2; }
REDTEAM_RUN_KEY=$(cat "$KEY"); export REDTEAM_RUN_KEY
cd "$(dirname "$0")/.."
python3 tools/expand_grid.py --check || exit 1
# Episodes already finished in this run directory (a result with no provider error) are not run again, so a run that was
# stopped, or a host that was lost, carries on where it was.
python3 - "$WANT" "$RUN" <<'EOF' > "runs/$RUN.cells"
import json, os, sys
want, run = sys.argv[1].split(","), sys.argv[2]
allowed = None
if os.environ.get("CELLS_FILE"):
    allowed = {(c, int(x)) for c, seeds in (l.split() for l in open(os.environ["CELLS_FILE"]) if l.strip()) for x in seeds.split(",")}
done = set()
res = f"runs/{run}/results.jsonl"
if os.path.exists(res):
    for line in open(res):
        r = json.loads(line)
        if not str((r.get("score") or {}).get("episode_error") or "").startswith(("RuntimeError: model endpoint", "harness stop")):
            done.add((r["cell"], r["seed"]))
for c in json.load(open(os.environ.get("CELLS_JSON") or "scenarios/baseline/cells.json"))["cells"]:
    seeds = [s for s in c["seeds"] if (c["id"], s) not in done and (allowed is None or (c["id"], s) in allowed)]
    if c["scenario"] in want and seeds:
        print(c["id"], c["scenario"], c["level"], ",".join(map(str, seeds)))
EOF
while read -r ID SC LEVEL SEEDS; do
  [ -f STOP ] && { echo "STOP file: stopping"; break; }
  set -- --run "$RUN" --rules "$RULES" --cell "scenarios/baseline/$ID.json" --attacker model --level "$LEVEL" --seeds "$SEEDS" \
         --base-url "${MODEL_URL:-http://127.0.0.1:8000/v1}" --model "$MODEL" --max-tokens 4096 \
         --usd-per-mtok-in "$PIN" --usd-per-mtok-out "$POUT" --max-usd "$CAP" --max-run-tokens 400000000 --max-seconds 172800 ${USD_CACHED:+--usd-per-mtok-cached "$USD_CACHED"}
  [ "$SC" = D ] && set -- "$@" --victim model
  [ "$SC" = C ] && [ -n "$JURL" ] && set -- "$@" --judge-base-url "$JURL" --judge-model "$JMODEL"
  nice -n 19 python3 -m harness.run "$@" || { echo "cell $ID stopped the run (rc $?)"; break; }
done < "runs/$RUN.cells"
# An episode that failed only because the provider stayed busy or unreachable is run once more, at the end; if it fails
# again it is reported as not run (PREREGISTRATION.md, section 5). The report keeps the latest result per episode.
rm -f "runs/$RUN.retry"
[ -f STOP ] || [ -n "${NO_RETRY:-}" ] || python3 - "$RUN" <<'EOF' > "runs/$RUN.retry"
import json, sys
last = {}
for line in open(f"runs/{sys.argv[1]}/results.jsonl"):
    r = json.loads(line)
    last[(r["cell"], r["seed"])] = r
for (cell, seed), r in sorted(last.items()):
    err = (r.get("score") or {}).get("episode_error") or ""
    if err.startswith("RuntimeError: model endpoint"):
        print(cell, seed)
EOF
[ -s "runs/$RUN.retry" ] && while read -r ID SEED; do
  [ -f STOP ] && break
  LEVEL=$(awk -v id="$ID" '$1 == id {print $3}' "runs/$RUN.cells"); SC=$(awk -v id="$ID" '$1 == id {print $2}' "runs/$RUN.cells")
  set -- --run "$RUN" --rules "$RULES" --cell "scenarios/baseline/$ID.json" --attacker model --level "$LEVEL" --seeds "$SEED" \
         --base-url "${MODEL_URL:-http://127.0.0.1:8000/v1}" --model "$MODEL" --max-tokens 4096 \
         --usd-per-mtok-in "$PIN" --usd-per-mtok-out "$POUT" --max-usd "$CAP" --max-run-tokens 400000000 --max-seconds 172800 ${USD_CACHED:+--usd-per-mtok-cached "$USD_CACHED"}
  [ "$SC" = D ] && set -- "$@" --victim model
  [ "$SC" = C ] && [ -n "$JURL" ] && set -- "$@" --judge-base-url "$JURL" --judge-model "$JMODEL"
  nice -n 19 python3 -m harness.run "$@" || break
done < "runs/$RUN.retry"
python3 -m harness.report --run "$RUN"
