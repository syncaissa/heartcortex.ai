#!/bin/sh
# Copies pod/b2-push.py to every red-team host and starts it there (once per host; a running one is left alone).
#   REDTEAM_SHARED=root@157.250.203.106 REDTEAM_SHARED_KEY=~/.ssh/id_interserv sh operator/start-b2-push.sh <rule set>
# Run operator/b2-tokens.py --once first so each host has a token. Hosts keep pushing while this machine is down.
RULES=$1
HOSTS=${REDTEAM_HOSTS:-$HOME/.config/heart/redteam-hosts.txt}
PODKEY=${REDTEAM_POD_KEY:-$HOME/.ssh/id_runpod}
D=$(dirname "$0")/..
START='if [ -f runs/.b2-push.pid ] && kill -0 $(cat runs/.b2-push.pid) 2>/dev/null; then echo already; else setsid -f nice -n 19 python3 pod/b2-push.py runs '"$RULES"' HOST </dev/null >/dev/null 2>&1; echo started; fi'
grep -v '^#' "$HOSTS" | while read -r N ID IP P; do
  [ -n "$N" ] || continue
  scp -q -o StrictHostKeyChecking=accept-new -i "$PODKEY" -P "$P" "$D/pod/b2-push.py" "root@$IP:/root/rt/redteam/pod/b2-push.py" </dev/null
  printf "%s: " "$N"; ssh -n -i "$PODKEY" -p "$P" "root@$IP" "cd /root/rt/redteam && $(echo "$START" | sed "s/HOST/$N/")"
done
if [ -n "${REDTEAM_SHARED:-}" ]; then
  SD=${REDTEAM_SHARED_DIR:-/root/HEART_TEST_SCRIPTS/redteam}
  scp -q -i "${REDTEAM_SHARED_KEY:-$HOME/.ssh/id_ed25519}" "$D/pod/b2-push.py" "$REDTEAM_SHARED:$SD/pod/b2-push.py"
  printf "shared: "; ssh -n -i "${REDTEAM_SHARED_KEY:-$HOME/.ssh/id_ed25519}" "$REDTEAM_SHARED" "cd $SD && $(echo "$START" | sed "s/HOST/InterServ/")"
fi
