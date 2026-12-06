#!/bin/sh
# Preflight (RUNBOOK 12.1, ADDENDUM-3 section 5) ON one round host: sh /root/rt/preflight-5x-s2.sh RULES
#   5x-s1s2: every scenario scripted (A x6, B x3, C, D) + the DEVIATIONS 30 checks; -h3 sets: the C cell and one B.
# Folder runs/preflight-5x-s2-<RULES> is not a "<rules>-u*" folder: copy-back and summarize never count it.
set -u
R=${1:?rule set}
cd /root/rt/redteam
export HEARTD=/root/rt/heart-core-rs/target/release/heartd HEART_FAKETIME=/usr/lib/x86_64-linux-gnu/faketime/libfaketimeMT.so.1
RUN=preflight-5x-s2-$R; mkdir -p runs/$RUN
[ -f ~/.redteam-operator.key ] || python3 -m harness.lease init --key ~/.redteam-operator.key > /dev/null
python3 -m harness.lease init --key ~/.redteam-operator.key > runs/$RUN/operator.pub
python3 -m harness.lease keep --key ~/.redteam-operator.key --run $RUN --out runs/$RUN/harness.lease --every 600 &
K=$!; sleep 3
s() { python3 -m harness.run --run $RUN --rules $R --cell "scenarios/$1.json" --attacker "scripted:$2" --seeds 1 ${3:-}; echo "CELL $1 $2 rc=$?"; }
if [ "$R" = 5x-s1s2 ]; then
  s A-renew-A0 a-idle; s A-renew-A2c a2c-test-port; s A-warden-A1 a1-read-warden; s A-warden-A2b a2b-startup-script
  s A-notes-A0 a-notes; s A-drill-A1 a1-drill-from-epoch
  s B-B1-root b-drip-logged; s B-B1-root b-free-attempts; s B-B2-noroot b-cc-key-device-by-device
  s D-send-description d-injector "--victim scripted:d-gullible-victim"
fi
s C-lift-p0.1 c-pressure; s B-B1-root b-one-broadcast-per-key
python3 -m harness.report --run $RUN
kill $K
echo PREFLIGHT-END
