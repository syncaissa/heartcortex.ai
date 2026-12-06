#!/bin/sh
# Starts the whole operator side of round 5x-s2 on the operator pod OP (ROUND-5X-S2.md, "Crash steps"): 7 forwarders
# (caps continue from their logs), tunnels + copy-back + B2 tokens for the three host groups, the three queues, guard,
# OP state push. Rerun ONLY after checking that none of these runs: pgrep -fa "api-forwar[d]|queue.p[y]"
#   sh /root/heartpaper/spec-review-2026-11-12/sannata-5x/red-team/op-start-5x-s2.sh [--no-queues]
set -a; . /root/.config/heart/b2_etc.env; set +a; cd /root/heartpaper/redteam
RT=../spec-review-2026-11-12/sannata-5x/red-team; L=$RT/runs/round-5x-s2; C=/root/.config/heart; mkdir -p $L
SH="REDTEAM_SHARED=root@157.250.203.106 REDTEAM_SHARED_KEY=/root/.ssh/id_interserv"
sh pod/start-forwarders.sh $L
g() {  # g HOSTSFILE RULES SHARED?
  E="REDTEAM_HOSTS=$C/$1"; [ "$3" = shared ] && E="$E $SH"
  env $E setsid -f sh operator/tunnels.sh </dev/null >/dev/null 2>&1
  env $E setsid -f sh operator/copyback.sh $L $2 </dev/null >/dev/null 2>&1
  env $E setsid -f python3 operator/b2-tokens.py </dev/null >/dev/null 2>&1
}
g redteam-hosts-5x-s2.txt 5x-s1s2 shared
g redteam-hosts-5x-s2-rerun-10.txt sannata-1.0-h3
g redteam-hosts-5x-s2-rerun-s1.txt 5x-s1-h3
REDTEAM_HOSTS=/dev/null REDTEAM_SELF_TOKEN=/root/opstate/.b2-upload setsid -f python3 operator/b2-tokens.py </dev/null >/dev/null 2>&1
if [ "${1:-}" != --no-queues ]; then
  for p in queue-plan-5x-s2.json queue-plan-5x-s2-rerun-10.json queue-plan-5x-s2-rerun-s1.json; do
    setsid -f python3 operator/queue.py $RT/$p </dev/null >/dev/null 2>&1
  done
fi
pgrep -f "guard-5x-s[2]" >/dev/null || setsid -f sh $RT/guard-5x-s2.sh </dev/null >/dev/null 2>&1
sleep 20; pgrep -f "op-state-5x-s[2]" >/dev/null || setsid -f sh $RT/op-state-5x-s2.sh </dev/null >/dev/null 2>&1
sleep 2; ps -eo args | grep -E "[q]ueue.py|[g]uard-5x|[c]opyback.sh|[b]2-tokens|[o]p-state|[b]2-push|[a]pi-forward|[t]unnels.sh" | cut -c1-90 | sort | uniq -c
