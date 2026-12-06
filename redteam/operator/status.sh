#!/bin/sh
# One look at a red-team round: what each host is running and how many episodes each run folder holds, what each
# forwarder has spent against its cap, and the provider and cloud balances.
#   sh redteam/operator/status.sh <local results folder> <rule set>      (load the secrets file first for balances)
# Same environment as operator/tunnels.sh.
L=$1; RULES=$2
HOSTS=${REDTEAM_HOSTS:-$HOME/.config/heart/redteam-hosts.txt}
PODKEY=${REDTEAM_POD_KEY:-$HOME/.ssh/id_runpod}
COUNT='for d in runs/'"$RULES"'-*/; do [ -f $d/results.jsonl ] && printf "  %-34s %4s episodes\n" $(basename $d) $(wc -l < $d/results.jsonl); done; ps -eo args | awk '"'"'$1=="sh" && $2=="pod/baseline.sh" {print "  running: " $3}'"'"
echo "== hosts ($(date -u +%FT%TZ))"
grep -v '^#' "$HOSTS" | while read -r N ID IP P; do
  [ -n "$N" ] || continue
  echo "$N"; timeout 30 ssh -n -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10 -i "$PODKEY" -p "$P" root@"$IP" "cd /root/rt/redteam && $COUNT" 2>&1 | sed 's/^ssh:/  UNREACHABLE:/'
done
if [ -n "${REDTEAM_SHARED:-}" ]; then
  echo "shared"; timeout 30 ssh -n -i "${REDTEAM_SHARED_KEY:-$HOME/.ssh/id_ed25519}" "$REDTEAM_SHARED" "cd ${REDTEAM_SHARED_DIR:-/root/HEART_TEST_SCRIPTS/redteam} && $COUNT" 2>&1
fi
echo "== forwarders: spend so far (the usd field of each log's last line is the running total)"
for f in "$L"/forward-*.jsonl; do [ -f "$f" ] && printf "  %-22s \$%s\n" "$(basename "$f" .jsonl)" "$(tail -1 "$f" | python3 -c 'import json,sys; print(json.loads(sys.stdin.read() or "{}").get("usd", 0))')"; done
echo "  forwarders listening: $(for p in 18010 18011 18012 18013 18020 18021; do curl -s -o /dev/null -m 3 -w "$p:%{http_code} " -H "Authorization: Bearer $(cat "$HOME/.config/heart/redteam-runkey" 2>/dev/null)" http://127.0.0.1:$p/v1/models; done)"
echo "== last copy-back: $(cat "$L/.last-copyback" 2>/dev/null || echo never)"
[ -n "${RUNPOD_API_KEY:-}" ] && echo "== RunPod: $(curl -s https://api.runpod.io/graphql -H 'Content-Type: application/json' -H "Authorization: Bearer $RUNPOD_API_KEY" -d '{"query":"query { myself { clientBalance currentSpendPerHr } }"}')"
[ -n "${DEEPINFRA_API_KEY:-}" ] && echo "== DeepInfra: $(curl -s -m 20 https://api.deepinfra.com/payment/checklist -H "Authorization: Bearer $DEEPINFRA_API_KEY" | python3 -c '
import json, sys
d = json.load(sys.stdin)
print("credit $%.2f, spent recently $%.2f, limit $%s, suspended %s" % (-d.get("stripe_balance", 0), d.get("recent", 0), d.get("limit"), d.get("suspended")))')"
