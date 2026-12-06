# sourced by every V script (user ubuntu)
export TMPDIR=${VTMP:-/dev/shm} WABT_DIR=$HOME/wabt
. "$HOME/.cargo/env"
export HEART_FAKETIME=$(ls /usr/lib/x86_64-linux-gnu/faketime/libfaketimeMT.so.1 2>/dev/null)
R=$HOME/environment/heartpaper
L=$HOME/vlogs
mkdir -p $L
stamp() { echo "# $1 $(date -u +%Y-%m-%dT%H:%M:%SZ) load $(cut -d' ' -f1-3 /proc/loadavg)"; }
step() {  # name dir cmd...  -> $L/name.txt, one line in $L/V-SUMMARY.txt
  local n=$1 d=$2; shift 2; local t=$SECONDS
  { stamp start; echo "# cwd $d; cmd: $*"; } > $L/$n.txt
  (cd "$d" && "$@") >> $L/$n.txt 2>&1; local rc=$?
  stamp "end rc=$rc" >> $L/$n.txt
  printf '%-34s rc=%s %5ss  %s\n' "$n" "$rc" $((SECONDS-t)) "$(grep -E 'test result|passed|failed|ok |WRONG|ALL CHECKS|pass [0-9]|fail [0-9]|ℹ (pass|fail)' $L/$n.txt | tail -2 | tr '\n' ' ' | cut -c1-150)" >> $L/V-SUMMARY.txt
}
