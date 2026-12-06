#!/bin/sh
# Sets up one cloud host for round 5x-s2: sh setup-host-5x-s2.sh NAME IP PORT RULES
#   RULES: 5x-s1s2 (main), sannata-1.0-h3 or 5x-s1-h3 (reruns); log runs/round-5x-s2/setup-NAME.log
N=$1; H=$2; P=$3; R=${4:?rule set}
cd "$(dirname "$0")/../../../" || exit 1          # heartpaper/
K=~/.ssh/id_runpod; SSH="ssh -o StrictHostKeyChecking=accept-new -o ConnectTimeout=30 -i $K -p $P root@$H"
L=spec-review-2026-11-12/sannata-5x/red-team/runs/round-5x-s2; mkdir -p $L
{
echo "== $N $H:$P $R $(date -u +%FT%TZ)"
$SSH "mkdir -p /root/rt; apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq rsync >/dev/null" || exit 1
rsync -a --exclude runs/ --exclude results/ --exclude __pycache__/ --exclude fleet/target/ -e "ssh -o StrictHostKeyChecking=accept-new -i $K -p $P" redteam root@$H:/root/rt/ || exit 1
$SSH "sh /root/rt/redteam/pod/setup-sandbox.sh /root/rt $R" || { echo "SETUP FAILED $N"; exit 1; }
$SSH "cd /root/rt/redteam && export HEARTD=/root/rt/heart-core-rs/target/release/heartd HEART_FAKETIME=/usr/lib/x86_64-linux-gnu/faketime/libfaketimeMT.so.1 && REDTEAM_SANDBOX_TESTS=1 python3 -m unittest tests.test_harness.Sandbox 2>&1 | tail -3"
$SSH "mkdir -p /root/rt/redteam/runs/5x-s1s2-u00-none /root/rt/redteam/runs/$R-u00-none"   # copy-back finds a folder (5x-s1 note)
$SSH "nproc; free -g | head -2; python3 /root/rt/redteam/pod/disk-probe.py --seconds 60" | tee -a /dev/stderr | grep '^disk-probe' | sed "s/^/$N setup /" >> $L/disk-probe.txt
echo "== DONE $N $(date -u +%FT%TZ)"
} > $L/setup-$N.log 2>&1
