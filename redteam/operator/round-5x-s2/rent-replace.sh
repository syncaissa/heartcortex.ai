#!/bin/sh
# Replacement hosts for those on OP's own machine (OP cannot reach its machine's public IP). Rejects that IP.
cd /home/ubuntu/environment/heartpaper/redteam; set -a; . ~/.config/heart/b2_etc.env; set +a
C=~/.config/heart; read -r _ _ OPIP _ < $C/redteam-op.txt
while read -r F N T; do
  for try in 1 2 3; do
    TMP=$C/.rent-$N.txt; : > $TMP
    if REDTEAM_HOSTS=$TMP timeout 700 python3 operator/new-pod.py $N --instance $T > /tmp/rent-$N.log 2>&1; then
      read -r n id ip p < $TMP
      if [ "$ip" = "$OPIP" ]; then echo "$N on OP's machine ($id): terminate, retry"; python3 operator/new-pod.py --terminate $id >/dev/null; sleep 10; continue; fi
      cat $TMP >> $C/$F; echo "$n $id $ip $p -> $F"; rm -f $TMP; break
    fi
    echo "$N try $try: $(tail -1 /tmp/rent-$N.log | cut -c1-120)"; sleep 20
  done
done <<'T'
redteam-hosts-5x-s2-rerun-10.txt RB2 cpu3g-2-8
redteam-hosts-5x-s2.txt B3 cpu3g-2-8
T
echo REPLACE-END
