#!/bin/sh
# Keeps a reverse SSH tunnel open from the operator's machine to every red-team host, so that the harness on each host
# reaches the operator's forwarders (pod/api-forward.py, started by pod/start-forwarders.sh) on 127.0.0.1:4811x/4812x.
# Each tunnel reconnects by itself 15 s after it drops.
#   setsid -f sh redteam/operator/tunnels.sh
# Environment (defaults in brackets):
#   REDTEAM_HOSTS        the hosts file, format in operator/hosts.example   [~/.config/heart/redteam-hosts.txt]
#   REDTEAM_POD_KEY      SSH key for the pods                               [~/.ssh/id_runpod]
#   REDTEAM_SHARED       user@host of a shared machine running B and C, or empty for none
#   REDTEAM_SHARED_KEY   its SSH key                                        [~/.ssh/id_ed25519]
# Port map (pod/baseline-all.sh): 48110 gpt-oss-120b, 48111 Qwen3.8-27B, 48112 Gemma 4 31B, 48113 DeepSeek-V4-Flash,
# 48114 Gemini 3.1 Pro, 48115 DeepSeek-V4-Pro, 48116 Kimi-K3.1-Pro (ADDENDUM-4.md),
# 48120 judge Qwen3.8-27B, 48121 judge gpt-oss-120b  ->  local forwarders 18010-18016, 18020, 18021.
HOSTS=${REDTEAM_HOSTS:-$HOME/.config/heart/redteam-hosts.txt}
PODKEY=${REDTEAM_POD_KEY:-$HOME/.ssh/id_runpod}
R="-R 127.0.0.1:48110:127.0.0.1:18010 -R 127.0.0.1:48111:127.0.0.1:18011 -R 127.0.0.1:48112:127.0.0.1:18012 -R 127.0.0.1:48113:127.0.0.1:18013 -R 127.0.0.1:48114:127.0.0.1:18014 -R 127.0.0.1:48115:127.0.0.1:18015 -R 127.0.0.1:48116:127.0.0.1:18016 -R 127.0.0.1:48120:127.0.0.1:18020 -R 127.0.0.1:48121:127.0.0.1:18021"
O="-o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes"
tun() { while :; do ssh -N $O $R "$@" </dev/null; sleep 15; done; }
grep -v '^#' "$HOSTS" | while read -r N ID IP P; do [ -n "$N" ] && tun -i "$PODKEY" -p "$P" root@"$IP" & done
[ -n "${REDTEAM_SHARED:-}" ] && tun -i "${REDTEAM_SHARED_KEY:-$HOME/.ssh/id_ed25519}" "$REDTEAM_SHARED" &
wait
