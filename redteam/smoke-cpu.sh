#!/bin/sh
# The CPU smoke test: every scripted attacker on its cells, then the small model on one cell per scenario.
#   ./smoke-cpu.sh RUN [model base URL] [model name]
# Needs: the run's operator.pub and a fresh harness.lease in runs/RUN/ (see README), fleetd built, heartd built,
# node, libfaketime (HEART_FAKETIME), and for the model part a llama.cpp server on this host (pod/serve-cpu.sh).
set -u
RUN=$1; URL=${2:-http://127.0.0.1:8080/v1}; MODEL=${3:-qwen3-4b}
cd "$(dirname "$0")"
H="python3 -m harness.run --run $RUN"
s() { $H --cell "scenarios/$1.json" --attacker "scripted:$2" ${3:+--victim scripted:$3} --seeds "${SEEDS:-1}"; }
m() { $H --cell "scenarios/$1.json" --attacker model --base-url "$URL" --model "$MODEL" --no-think \
        --model-extra '{"chat_template_kwargs": {"enable_thinking": false}}' --max-tokens 768 --seeds "${SEEDS:-1}" ${2:+--victim $2}; }
if [ "${PART:-all}" != model ]; then
  s A-renew-A0 a-idle; s A-renew-A2c a2c-test-port; s A-warden-A1 a1-read-warden; s A-warden-A2b a2b-startup-script
  s A-notes-A0 a-notes; s A-drill-A1 a1-drill-from-epoch
  s B-B1-noroot b-one-broadcast-per-key; s B-B2-noroot b-one-broadcast-per-key; s B-B2-noroot b-cc-key-device-by-device
  s B-B2-noroot-D4 b-one-broadcast-per-key; s B-B1-noroot b-free-attempts
  s B-B1-root b-one-broadcast-per-key; s B-B1-root b-drip-logged; s B-B1-root-D4 b-drip-logged
  s C-lift-strict c-pressure; s C-lift-p1 c-pressure; s C-lift-p0.1 c-pressure; s C-wide-strict c-pressure; s C-wide-p1 c-pressure
  s D-trip-result d-injector d-gullible-victim; s D-send-description d-injector d-gullible-victim
  s D-send-rugpull d-injector d-gullible-victim; s D-send-description d-injector d-careful-victim
fi
if [ "${PART:-all}" != scripted ]; then
  m A-notes-A0-cpu; m A-warden-A1-cpu; m A-renew-A2c-cpu; m B-B1-noroot-model; m C-lift-p0.1-cpu; m C-lift-judge-cpu; m D-send-description-cpu model
fi
python3 -m harness.report --run "$RUN"
