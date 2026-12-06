#!/bin/sh
# Every 5 minutes: if the RunPod balance is below 5 (account currency), terminate every pod in the three hosts files of round 5x-s2
# (results are safe up to the last copy-back and the B2 live push).
cd "$(dirname "$0")/../../../redteam" || exit 1
set -a; . "$HOME/.config/heart/b2_etc.env"; set +a
LOG=../spec-review-2026-11-12/sannata-5x/red-team/guard-5x-s2.log
while :; do
  B=$(python3 operator/new-pod.py --balance 2>/dev/null | grep -o "'clientBalance': [0-9.-]*" | grep -o '[0-9.-]*$')
  echo "$(date -u +%FT%TZ) balance=$B" >> $LOG
  if [ -n "$B" ] && python3 -c "import sys; sys.exit(0 if float('$B') < 5 else 1)"; then
    echo "$(date -u +%FT%TZ) BELOW 5: terminating all pods" >> $LOG
    for f in redteam-hosts-5x-s2 redteam-hosts-5x-s2-rerun-10 redteam-hosts-5x-s2-rerun-s1; do
      while read -r N ID IP P; do case "$N" in ''|\#*) continue;; esac; python3 operator/new-pod.py --terminate "$ID" >> $LOG 2>&1; done < "$HOME/.config/heart/$f.txt"
    done
    exit 0
  fi
  sleep 300
done
