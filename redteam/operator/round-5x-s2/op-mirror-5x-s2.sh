#!/bin/sh
# On Cloud9: every 10 minutes mirrors OP's round-5x-s2 folder, the three queues' state/log and the guard log here,
# for reading. Never runs anything on its own.   setsid -f sh spec-review-2026-11-12/sannata-5x/red-team/op-mirror-5x-s2.sh
K=$HOME/.ssh/id_runpod; R=/root/heartpaper/spec-review-2026-11-12/sannata-5x/red-team; H=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$H/runs/round-5x-s2"
while :; do
  read -r N ID IP P < "$HOME/.config/heart/redteam-op.txt"
  E="ssh -o StrictHostKeyChecking=accept-new -o ConnectTimeout=20 -i $K -p $P"
  rsync -a -e "$E" "root@$IP:$R/runs/round-5x-s2/" "$H/runs/round-5x-s2/" </dev/null >/dev/null 2>&1 &&
  rsync -a -e "$E" "root@$IP:$R/queue-plan-5x-s2*.queue-*" "root@$IP:$R/guard-5x-s2.log" "$H/" </dev/null >/dev/null 2>&1 &&
  date -u +%FT%TZ > "$H/runs/round-5x-s2/.last-op-mirror"
  sleep 600
done
