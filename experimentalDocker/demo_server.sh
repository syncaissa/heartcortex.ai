#!/bin/bash
# Runs the live HEART Monitor demo: Docker with the HEART built in, reporting to a monitor site, with one demo
# container whose CPU and memory its owner may change from the site. EXPERIMENTAL. SPDX-License-Identifier: Apache-2.0
#   demo_server.sh start <dir with dockerd-heart and docker/> [monitor URL]    start (prints where the claim code is)
#   demo_server.sh status | claim | stop
# Everything stays under $DEMO (default: ./demo): data, sockets, logs. No bridge network, no firewall changes; the
# demo container has no network. The HEART listens on 127.0.0.1 only.
set -u
DEMO=$(mkdir -p "${DEMO:-$(pwd)/demo}" && cd "${DEMO:-$(pwd)/demo}" && pwd)
SOCK="$DEMO/docker.sock"
cmd=${1:-status}
docker_() { "$BIN/docker/docker" -H "unix://$SOCK" "$@"; }
case "$cmd" in
start)
  BIN=$(cd "$2" && pwd); URL=${3:-https://heartcortex.ai}
  mkdir -p "$DEMO/root" "$DEMO/exec"
  echo "$BIN" > "$DEMO/bin.path"
  HEARTENV=(HEART_ADDR=127.0.0.1:43278 HEART_MONITOR_URL="$URL" HEART_MONITOR_FIGURES=1 HEART_MONITOR_SETTINGS=1 HEART_PULSE_SEC=${HEART_PULSE_SEC:-30} HEART_POLL=10s
            HEART_MONITOR_MAX_WAIT_SEC=${HEART_MONITOR_MAX_WAIT_SEC:-0})
  # MODE=sidecar: Docker's unchanged dockerd, with heart-docker-sidecar beside it. Default: the HEART built into dockerd.
  if [ "${MODE:-builtin}" = sidecar ]; then DAEMON="$BIN/docker/dockerd"; else DAEMON="$BIN/dockerd-heart"; fi
  env PATH="$BIN/docker:$PATH" "${HEARTENV[@]}" \
    nohup "$DAEMON" --data-root "$DEMO/root" --exec-root "$DEMO/exec" -H "unix://$SOCK" --pidfile "$DEMO/docker.pid" \
      --bridge=none --iptables=false --ip6tables=false >> "$DEMO/dockerd.log" 2>&1 &
  for i in $(seq 1 60); do [ -S "$SOCK" ] && docker_ info >/dev/null 2>&1 && break; sleep 1; done
  if [ "${MODE:-builtin}" = sidecar ]; then
    env "${HEARTENV[@]}" nohup "$BIN/heart-docker-sidecar" -engine "unix://$SOCK" -root "$DEMO/root" -state "$DEMO/root/heart" >> "$DEMO/dockerd.log" 2>&1 &
    echo $! > "$DEMO/sidecar.pid"
  fi
  docker_ pull -q busybox:1.37 >/dev/null
  # The demo container "web": two busy loops (they use whatever CPU it is given, up to 2), and about 100 MB held
  # in its /dev/shm (counted as its memory), under deliberately tight limits: 0.5 CPU and 128 MB.
  docker_ rm -f web >/dev/null 2>&1
  docker_ run -d --name web --network none --restart unless-stopped --cpus 0.5 --memory 128m --memory-swap 128m --shm-size 256m \
    --label org.heartaispec.alias=web --label org.heartaispec.cpus.max=4 --label org.heartaispec.memory.max=1024 \
    busybox:1.37 sh -c 'dd if=/dev/zero of=/dev/shm/held bs=1M count=100 2>/dev/null; yes > /dev/null & yes > /dev/null & wait' >/dev/null
  echo "started; logs in $DEMO/dockerd.log"
  "$0" claim ;;
claim)
  grep -o 'register this device at .*' "$DEMO/dockerd.log" | tail -1 ;;
status)
  BIN=$(cat "$DEMO/bin.path")
  docker_ inspect -f '{{.Name}}: {{.State.Status}}, cpus {{.HostConfig.NanoCpus}}, memory {{.HostConfig.Memory}}' web
  docker_ stats --no-stream --format '{{.Name}}: CPU {{.CPUPerc}}, memory {{.MemUsage}}' web
  curl -s 127.0.0.1:43278/heart/v1/pulse; echo
  grep 'HEART' "$DEMO/dockerd.log" | tail -5 ;;
stop)
  BIN=$(cat "$DEMO/bin.path")
  docker_ rm -f web >/dev/null 2>&1
  [ -f "$DEMO/sidecar.pid" ] && kill "$(cat "$DEMO/sidecar.pid")" 2>/dev/null && rm -f "$DEMO/sidecar.pid"
  kill "$(cat "$DEMO/docker.pid")" 2>/dev/null
  for i in $(seq 1 30); do [ -e "$DEMO/docker.pid" ] || break; sleep 1; done
  umount -R "$DEMO/exec" "$DEMO/root" 2>/dev/null
  echo "stopped; the device's ID and key stay in $DEMO/root/heart/monitor.json, so it keeps its page" ;;
esac
