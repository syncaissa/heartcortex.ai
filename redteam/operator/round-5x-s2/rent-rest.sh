#!/bin/sh
# sequential rent with retries (parallel burst hit SUPPLY_CONSTRAINT 30 Nov)
cd /home/ubuntu/environment/heartpaper/redteam; set -a; . ~/.config/heart/b2_etc.env; set +a
C=~/.config/heart
while read -r F N T; do
  for try in 1 2 3 4 5 6; do
    if REDTEAM_HOSTS=$C/$F timeout 700 python3 operator/new-pod.py $N --instance $T > /tmp/rent-$N.log 2>&1; then tail -1 /tmp/rent-$N.log; break; fi
    echo "$N try $try: $(tail -1 /tmp/rent-$N.log | cut -c1-120)"; sleep 20
  done
done <<'T'
redteam-hosts-5x-s2.txt S3 cpu3c-2-4
redteam-hosts-5x-s2.txt S4 cpu3c-2-4
redteam-hosts-5x-s2.txt S5 cpu3c-2-4
redteam-hosts-5x-s2.txt S6 cpu3c-2-4
redteam-hosts-5x-s2.txt S7 cpu3c-2-4
redteam-hosts-5x-s2.txt B1 cpu3g-2-8
redteam-hosts-5x-s2-rerun-10.txt R1 cpu3c-2-4
redteam-hosts-5x-s2-rerun-10.txt R2 cpu3c-2-4
redteam-hosts-5x-s2-rerun-10.txt RB cpu3g-2-8
redteam-hosts-5x-s2-rerun-s1.txt Q1 cpu3c-2-4
redteam-hosts-5x-s2-rerun-s1.txt Q2 cpu3c-2-4
redteam-hosts-5x-s2-rerun-s1.txt QB cpu3g-2-8
T
echo RENT-END
