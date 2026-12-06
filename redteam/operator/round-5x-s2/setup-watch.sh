#!/bin/sh
# Starts setup-host-5x-s2.sh once for every host that appears in the three hosts files (until all 15 pods are set up).
cd /home/ubuntu/environment/heartpaper/spec-review-2026-11-12/sannata-5x/red-team
for i in $(seq 1 120); do
  for f in 5x-s2:5x-s1s2 5x-s2-rerun-10:sannata-1.0-h3 5x-s2-rerun-s1:5x-s1-h3; do
    F=${f%%:*}; R=${f#*:}
    grep -v '^#' ~/.config/heart/redteam-hosts-$F.txt | while read -r N ID IP P; do
      [ -n "$N" ] && [ ! -f runs/round-5x-s2/setup-$N.log ] && { sleep 60; setsid -f sh setup-host-5x-s2.sh $N $IP $P $R </dev/null >/dev/null 2>&1; echo "$(date -u +%T) setup $N $R"; }
    done
  done
  [ $(ls runs/round-5x-s2/setup-*.log | wc -l) -ge 15 ] && break
  sleep 30
done; echo WATCH-END
