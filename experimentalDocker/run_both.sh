#!/bin/bash
# Runs both ways of adding the HEART to Docker, N times each, with the binaries built on the pod. EXPERIMENTAL.
# SPDX-License-Identifier: Apache-2.0
# Usage (as root): run_both.sh <dir with dockerd-heart, heart-docker-sidecar and docker/ (Docker's static release)> <results dir> <label> [runs]
# The test daemons keep everything under $HEART_TEST_BASE (default /var/tmp), with no bridge network and no firewall changes.
set -u
BIN=$1; OUT=$2; LABEL=$3; N=${4:-3}
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(dirname "$HERE")
PY=${PYTHON:-python3}
for mode in builtin sidecar; do
  for i in $(seq 1 "$N"); do
    R="$OUT/final-$LABEL-$mode-run$i"; mkdir -p "$R"
    rm -rf "${HEART_TEST_BASE:-/var/tmp}"/hd-*
    if [ "$mode" = builtin ]; then extra=(--heart "$BIN/dockerd-heart"); else extra=(--sidecar "$BIN/heart-docker-sidecar"); fi
    "$PY" "$HERE/test_heart_docker.py" --mode "$mode" "${extra[@]}" --stock "$BIN/docker/dockerd" --bin "$BIN/docker" \
      --schemas "$ROOT/spec/schemas/1.0" --rating "$ROOT/heart-rating/client/heart_rating.py" --metrics "$ROOT/heart-rating/metrics/heart-metrics.json" \
      --out "$R" > "$R/e2e.txt" 2>&1
    echo "$LABEL $mode run $i: $(grep -E 'passed$' "$R/e2e.txt") $(grep -c '^FAIL' "$R/e2e.txt") failures"
  done
done
