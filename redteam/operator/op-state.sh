#!/bin/sh
# On the operator pod: every 10 minutes copies the operator's own state (forwarder logs, queue state and log, guard
# log, copy-back time) into /root/opstate/5x-s1-op-state/, which pod/b2-push.py sends to B2 redteam-live/<rules>/OP/.
#   setsid -f sh operator/op-state.sh <log folder> <rule set>
# operator/b2-tokens.py with REDTEAM_SELF_TOKEN=/root/opstate/.b2-upload gives it its upload token.
L=$1; RULES=$2; RT=$(dirname "$L")/..; D=/root/opstate/$RULES-op-state; mkdir -p "$D"
(cd "$(dirname "$0")/.." && setsid -f nice -n 19 python3 pod/b2-push.py /root/opstate "$RULES" OP </dev/null >/dev/null 2>&1)
while :; do
  cp -p "$L"/forward-*.jsonl "$L"/forward-*.err "$L"/.last-copyback "$D"/ 2>/dev/null
  cp -p "$RT"/queue-plan-$RULES.queue-state.json "$RT"/queue-plan-$RULES.queue.log "$RT"/guard-$RULES.log "$D"/ 2>/dev/null
  sleep 600
done
