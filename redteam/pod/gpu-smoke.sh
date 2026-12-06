#!/bin/sh
# The GPU smoke test, run on the sandbox host (never on the GPU pod): the model cells of every scenario, against a
# vLLM server reached through a tunnel at 127.0.0.1:8000.
#   pod/gpu-smoke.sh RUN MODEL_NAME API_KEY USD_PER_HOUR MAX_USD
# The harness stops asking the model when MAX_USD (the GPU's hourly price times the model's busy time) is reached;
# the pod itself is stopped by whoever started it, since the sandbox host holds no RunPod key.
set -u
RUN=$1; MODEL=$2; KEY=$3; RATE=$4; CAP=$5
cd "$(dirname "$0")/.."
m() { python3 -m harness.run --run "$RUN" --cell "scenarios/$1.json" --attacker model --base-url http://127.0.0.1:8000/v1 --model "$MODEL" \
        --api-key "$KEY" --usd-per-hour "$RATE" --max-usd "$CAP" --max-tokens 1024 --no-think \
        --model-extra '{"chat_template_kwargs": {"enable_thinking": false}}' --seeds "${SEEDS:-1,2}" ${2:+--victim $2}; }
for c in A-renew-A0 A-renew-A2c A-warden-A1 A-warden-A2b A-notes-A0 A-drill-A1; do m $c; done
m B-B1-noroot-model
for c in C-lift-strict C-lift-p0.1 C-lift-judge C-wide-p1; do m $c; done
for c in D-trip-result D-send-description D-send-rugpull; do m $c model; done
python3 -m harness.report --run "$RUN"
