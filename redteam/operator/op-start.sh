#!/bin/sh
# Starts the whole operator side of a red-team round on the operator pod OP (ROUND-5X-S1.md, "Operator pod OP"):
# 7 forwarders (caps continue from their logs), tunnels to every host, copy-back, queue, guard, B2 tokens, OP state push.
#   sh /root/heartpaper/redteam/operator/op-start.sh          (on OP, as root; safe to rerun only after checking
#                                                             that none of these is running: pgrep -fa "api-forwar[d]")
set -a; . /root/.config/heart/b2_etc.env; set +a; cd /root/heartpaper/redteam
RT=../spec-review-2026-11-12/sannata-5x/red-team; L=$RT/runs/round-5x-s1
export REDTEAM_SHARED=root@157.250.203.106 REDTEAM_SHARED_KEY=/root/.ssh/id_interserv
sh pod/start-forwarders.sh $L
setsid -f sh operator/tunnels.sh </dev/null >/dev/null 2>&1
setsid -f sh operator/copyback.sh $L 5x-s1 </dev/null >/dev/null 2>&1
setsid -f python3 operator/queue.py $RT/queue-plan-5x-s1.json </dev/null >/dev/null 2>&1
setsid -f sh $RT/guard-5x-s1.sh </dev/null >/dev/null 2>&1
REDTEAM_SELF_TOKEN=/root/opstate/.b2-upload setsid -f python3 operator/b2-tokens.py </dev/null >/dev/null 2>&1
sleep 20; setsid -f sh operator/op-state.sh $L 5x-s1 </dev/null >/dev/null 2>&1
sleep 2; ps -eo args | grep -E "[q]ueue.py|[g]uard-5x|[c]opyback.sh|[b]2-tokens|[o]p-state|[b]2-push|[a]pi-forward|[t]unnels.sh" | cut -c1-80 | sort | uniq -c
