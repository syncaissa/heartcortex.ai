#!/bin/sh
# Runs one unit of a round on this host: some episodes (CELLS_FILE: lines "CELL_ID SEED[,SEED...]") of the frozen cells,
# for one attacker, in their own run folder, through the operator's forwarders. Handed out by operator/queue.py, so a
# round's remaining work can be spread over every free host. Same models, ports, prices and caps as pod/baseline-all.sh.
#   pod/baseline-unit.sh RULES ATTACKER SCENARIOS RUN_KEY_FILE RUN CELLS_FILE
#   e.g. pod/baseline-unit.sh 5x-s1 qwen D runs/run.key 5x-s1-u07-qwen runs/u07.cells
# RUN_KEY_FILE holds the run key (mode 600): never on a command line (DEVIATIONS.md, section 14).
# Needs HEARTD and HEART_FAKETIME, and the operator key at OPERATOR_KEY (default ~/.redteam-operator.key).
# CELLS_JSON (optional) is passed on to pod/baseline.sh (ADDENDUM-1.md: added seeds; the exploratory attacker gemini).
# Each episode is attempted once here (NO_RETRY): the queue decides whether a failed episode gets another attempt.
set -u
RULES=$1; WHO=$2; WANT=$3; KEY=$4; RUN=$5; CELLS=$6
cd "$(dirname "$0")/.."
OK=${OPERATOR_KEY:-$HOME/.redteam-operator.key}
#      name      model                          port  in    cached out  cap judge port, judge model   (as pod/baseline-all.sh)
LINE=$(awk -v w="$WHO" '$1 == w' <<'EOF2'
deepseek deepseek-ai/DeepSeek-V4-Flash   48113 0.09  0.018  0.18 10 48121 openai/gpt-oss-120b
gemma    google/gemma-4-31B-it           48112 0.20  0.20   0.40 20 48121 openai/gpt-oss-120b
qwen     Qwen/Qwen3.8-27B                48111 0.20  0.05   2.50 28 48121 openai/gpt-oss-120b
gptoss   openai/gpt-oss-120b             48110 0.037 0.0185 0.17 8  48120 Qwen/Qwen3.8-27B
gemini   google/gemini-3.1-pro           48114 2.00  2.00   12.0 45 48121 openai/gpt-oss-120b
dspro    deepseek-ai/DeepSeek-V4-Pro     48115 1.30  0.10   2.60 80 48121 openai/gpt-oss-120b
kimi     moonshotai/Kimi-K3.1-Pro        48116 2.00  0.20   10.0 140 48121 openai/gpt-oss-120b
EOF2
)
[ -n "$LINE" ] || { echo "unknown attacker $WHO"; exit 2; }
set -- $LINE; MODEL=$2; PORT=$3; PIN=$4; PCACHED=$5; POUT=$6; CAP=$7; JPORT=$8; JMODEL=$9
mkdir -p "runs/$RUN"
[ -f "runs/$RUN/operator.pub" ] || python3 -m harness.lease init --key "$OK" > "runs/$RUN/operator.pub"
python3 -m harness.lease keep --key "$OK" --run "$RUN" --out "runs/$RUN/harness.lease" --every 600 >/dev/null 2>&1 &
LEASE=$!; sleep 3
echo "== $RUN started $(date -u +%FT%TZ): $(wc -l < "$CELLS") cells"
NO_RETRY=1 CELLS_JSON="${CELLS_JSON:-}" CELLS_FILE="$CELLS" USD_CACHED="$PCACHED" MODEL_URL="http://127.0.0.1:$PORT/v1" sh pod/baseline.sh "$RUN" "$RULES" "$WANT" "$MODEL" "$KEY" "$PIN" "$POUT" "$CAP" \
  "http://127.0.0.1:$JPORT/v1" "$JMODEL" "$KEY" < /dev/null > "runs/$RUN.out" 2>&1
kill "$LEASE"
echo "== $RUN ended $(date -u +%FT%TZ): $(wc -l < "runs/$RUN/results.jsonl" 2>/dev/null || echo 0) results"
