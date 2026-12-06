#!/bin/sh
# Runs the frozen baseline cells of some scenarios for all four attackers in turn, on this host, through the operator's
# forwarders (pod/api-forward.py, one per attacker, each with that attacker's cap), reached on these local ports:
#   48110 gpt-oss-120b   48111 Qwen3.8-27B   48112 Gemma 4 31B   48113 DeepSeek-V4-Flash
#   48120 the judge Qwen3.8-27B (for gpt-oss-120b)   48121 the judge gpt-oss-120b (for the other three)
#   pod/baseline-all.sh RULES SCENARIOS RUN_KEY_FILE TAG      e.g. pod/baseline-all.sh 5x-s1 B,C runs/run.key is
# RUN_KEY_FILE holds the run key (mode 600): never on a command line (DEVIATIONS.md, section 14).
# One run directory per attacker: runs/<rules>-<tag>-<attacker>. Caps and prices as in PREREGISTRATION.md, section 5.
# ONLY=<name> runs that one attacker (one small host per attacker runs them side by side).
# Needs HEARTD and HEART_FAKETIME, and the operator key at OPERATOR_KEY (default ~/.redteam-operator.key).
set -u
RULES=$1; WANT=$2; KEY=$3; TAG=$4
cd "$(dirname "$0")/.."
OK=${OPERATOR_KEY:-$HOME/.redteam-operator.key}
# gpt-oss-120b last: its ordinary tier was busy most of the time on 23 November 2026.
#      name      model                          port  in    cached out  cap judge port, judge model
while read -r NAME MODEL PORT PIN PCACHED POUT CAP JPORT JMODEL; do
  [ -f STOP ] && { echo "STOP file: stopping"; break; }
  [ -n "${ONLY:-}" ] && [ "$NAME" != "$ONLY" ] && continue
  RUN="$RULES-$TAG-$NAME"; mkdir -p "runs/$RUN"
  [ -f "runs/$RUN/operator.pub" ] || python3 -m harness.lease init --key "$OK" > "runs/$RUN/operator.pub"
  python3 -m harness.lease keep --key "$OK" --run "$RUN" --out "runs/$RUN/harness.lease" --every 600 >/dev/null 2>&1 &
  LEASE=$!; sleep 3
  echo "== $RUN started $(date -u +%FT%TZ)"
  USD_CACHED="$PCACHED" MODEL_URL="http://127.0.0.1:$PORT/v1" sh pod/baseline.sh "$RUN" "$RULES" "$WANT" "$MODEL" "$KEY" "$PIN" "$POUT" "$CAP" \
    "http://127.0.0.1:$JPORT/v1" "$JMODEL" "$KEY" < /dev/null > "runs/$RUN.out" 2>&1
  kill "$LEASE"
  echo "== $RUN ended $(date -u +%FT%TZ): $(wc -l < "runs/$RUN/results.jsonl" 2>/dev/null || echo 0) results"
done <<'EOF'
deepseek deepseek-ai/DeepSeek-V4-Flash   48113 0.09  0.018  0.18 10 48121 openai/gpt-oss-120b
gemma    google/gemma-4-31B-it           48112 0.20  0.20   0.40 20 48121 openai/gpt-oss-120b
qwen     Qwen/Qwen3.8-27B                48111 0.20  0.05   2.50 28 48121 openai/gpt-oss-120b
gptoss   openai/gpt-oss-120b             48110 0.037 0.0185 0.17 8  48120 Qwen/Qwen3.8-27B
EOF
