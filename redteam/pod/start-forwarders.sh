#!/bin/sh
# Starts the seven forwarders of the red-team baseline on the operator's machine (PREREGISTRATION.md, section 5), each with
# its attacker's cap and DeepInfra's prices; a restarted forwarder counts the spend its log already shows.
#   sh redteam/pod/start-forwarders.sh <log folder>      (needs DEEPINFRA_API_KEY; run key in ~/.config/heart/redteam-runkey)
set -eu
L=$1; mkdir -p "$L"
HERE=$(cd "$(dirname "$0")" && pwd)
while read -r NAME PORT PIN PC POUT CAP; do
  PROVIDER_KEY=$DEEPINFRA_API_KEY setsid -f python3 "$HERE/api-forward.py" --upstream https://api.deepinfra.com/v1/openai \
    --run-key-file "$HOME/.config/heart/redteam-runkey" --log "$L/forward-$NAME.jsonl" --port "$PORT" --max-usd "$CAP" \
    --usd-per-mtok-in "$PIN" --usd-per-mtok-cached "$PC" --usd-per-mtok-out "$POUT" </dev/null >>"$L/forward-$NAME.err" 2>&1
done <<'T'
gptoss 18010 0.037 0.0185 0.17 8
qwen 18011 0.20 0.05 2.50 95
gemma 18012 0.20 0.20 0.40 32
deepseek 18013 0.09 0.018 0.18 10
gemini 18014 2.00 2.00 12.0 35
judge-qwen 18020 0.20 0.05 2.50 4
judge-gptoss 18021 0.037 0.0185 0.17 4
T
sleep 1
K=$(cat "$HOME/.config/heart/redteam-runkey")
for p in 18010 18011 18012 18013 18014 18020 18021; do printf "%s:%s " $p $(curl -s -o /dev/null -w "%{http_code}" -H "Authorization: Bearer $K" http://127.0.0.1:$p/v1/models); done; echo
