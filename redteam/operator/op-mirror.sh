#!/bin/sh
# On Cloud9: every 10 minutes mirrors the operator pod's round folder (results, forwarder logs, queue state and log,
# guard log) here, for reading and as the paper's local copy. Never runs anything on its own.
#   setsid -f sh redteam/operator/op-mirror.sh
OPF=${REDTEAM_OP:-$HOME/.config/heart/redteam-op.txt}
K=${REDTEAM_POD_KEY:-$HOME/.ssh/id_runpod}
R=/root/heartpaper/spec-review-2026-11-12/sannata-5x/red-team
H=$(cd "$(dirname "$0")/../../spec-review-2026-11-12/sannata-5x/red-team" && pwd)
while :; do
  read -r N ID IP P < "$OPF"
  E="ssh -o StrictHostKeyChecking=accept-new -o ConnectTimeout=20 -i $K -p $P"
  rsync -a -e "$E" "root@$IP:$R/runs/round-5x-s1/" "$H/runs/round-5x-s1/" </dev/null >/dev/null 2>&1 &&
  rsync -a -e "$E" "root@$IP:$R/queue-plan-5x-s1.queue-state.json" "root@$IP:$R/queue-plan-5x-s1.queue.log" "root@$IP:$R/guard-5x-s1.log" "$H/" </dev/null >/dev/null 2>&1 &&
  date -u +%FT%TZ > "$H/runs/round-5x-s1/.last-op-mirror"
  sleep 600
done
