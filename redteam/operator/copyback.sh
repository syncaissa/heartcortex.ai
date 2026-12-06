#!/bin/sh
# Copies every host's run folders of one configuration back to the operator's machine every 10 minutes, so that a lost
# host loses at most 10 minutes of results. Writes the time of the last pass to <dest>/.last-copyback.
#   setsid -f sh redteam/operator/copyback.sh <dest folder> <rule set, e.g. sannata-1.0>
# Same environment as operator/tunnels.sh; REDTEAM_SHARED_DIR is the shared host's redteam folder
# [/root/HEART_TEST_SCRIPTS/redteam]; pods keep theirs at /root/rt/redteam.
L=$1; RULES=$2; mkdir -p "$L"
HOSTS=${REDTEAM_HOSTS:-$HOME/.config/heart/redteam-hosts.txt}
PODKEY=${REDTEAM_POD_KEY:-$HOME/.ssh/id_runpod}
while :; do
  grep -v '^#' "$HOSTS" | while read -r N ID IP P; do
    [ -n "$N" ] && rsync -a -e "ssh -o StrictHostKeyChecking=accept-new -i $PODKEY -p $P" "root@$IP:/root/rt/redteam/runs/$RULES-*" "$L/" </dev/null >/dev/null 2>&1
  done
  [ -n "${REDTEAM_SHARED:-}" ] && rsync -a -e "ssh -i ${REDTEAM_SHARED_KEY:-$HOME/.ssh/id_ed25519}" \
    "$REDTEAM_SHARED:${REDTEAM_SHARED_DIR:-/root/HEART_TEST_SCRIPTS/redteam}/runs/$RULES-*" "$L/" </dev/null >/dev/null 2>&1
  date -u +%FT%TZ > "$L/.last-copyback"
  sleep 600
done
