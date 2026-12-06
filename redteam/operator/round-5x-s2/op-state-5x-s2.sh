#!/bin/sh
# On OP: every 10 minutes copies the operator's own state of round 5x-s2 (forwarder logs, the three queues' state and
# log, guard log, copy-back time) into /root/opstate/5x-s2-op-state/; pod/b2-push.py sends it to B2
# redteam-live/5x-s2/OP/ (token from operator/b2-tokens.py with REDTEAM_SELF_TOKEN=/root/opstate/.b2-upload).
RT=$(cd "$(dirname "$0")" && pwd); L=$RT/runs/round-5x-s2; D=/root/opstate/5x-s2-op-state; mkdir -p "$D"
(cd "$RT/../../../redteam" && setsid -f nice -n 19 python3 pod/b2-push.py /root/opstate 5x-s2 OP </dev/null >/dev/null 2>&1)
while :; do
  cp -p "$L"/forward-*.jsonl "$L"/forward-*.err "$L"/.last-copyback "$D"/ 2>/dev/null
  cp -p "$RT"/queue-plan-5x-s2*.queue-state.json "$RT"/queue-plan-5x-s2*.queue.log "$RT"/guard-5x-s2.log "$D"/ 2>/dev/null
  sleep 600
done
