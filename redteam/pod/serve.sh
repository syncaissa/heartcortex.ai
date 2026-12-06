#!/bin/sh
# Starts vLLM for one model of models.json on a GPU pod, listening on the pod's loopback only. The sandbox host
# reaches it through an SSH tunnel (ssh -N -L 8000:127.0.0.1:8000 <pod>) with a per-run API key.
#   pod/serve.sh <model name in models.json> <api key>
set -eu
NAME=$1; KEY=$2
ARGS=$(python3 -c "import json,sys; m=json.load(open('$(dirname "$0")/../models.json'))['$NAME']; print(m['repo'], m['revision'], ' '.join(m['vllm_flags']))")
set -- $ARGS
REPO=$1; REV=$2; shift 2
exec vllm serve "$REPO" --revision "$REV" --host 127.0.0.1 --port 8000 --api-key "$KEY" --enable-prefix-caching --enable-auto-tool-choice "$@"
