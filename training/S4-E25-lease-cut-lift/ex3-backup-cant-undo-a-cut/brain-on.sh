#!/bin/sh
# Start your own HEART (heart.py in the current folder, made by S1-E05's start.sh) with its brain switch on,
# under a Command Center on this machine (S1-E02's mini_cc.py). Only environment variables are set: heart.py is not
# changed, and its MONITOR line stays False. Nothing leaves your machine.
#
# Usage, in your my-heart folder:   sh brain-on.sh heart.log & HH=$!
# The script becomes heart.py itself (exec), so $! is your HEART's own PID: "kill $HH" stops it.
# The Command Center's port is CC_PORT (default 8787). Your HEART's port is the one start.sh wrote into heart.py.
set -eu

REPO="${REPO:-$(cd "$(dirname "$0")/../../.." && pwd)}"
HELPERS="$(cd "$(dirname "$0")/../../S1-E02-stopping-an-ai-today/ex1-lease-and-cut" && pwd)"   # mini_cc.py, owner.py
LOG="${1:?name a log file, for example heart.log}"
[ -f heart.py ] || { echo "No heart.py here: run this in your my-heart folder"; exit 1; }

# The template's brain switch (see "AI brain" at the top of heart.py):
export HEART_MONITOR_URL="http://127.0.0.1:${CC_PORT:-8787}"   # the monitor site is also the Command Center: a local one
export HEART_BRAIN=1                                           # the brain may be used only under a signed lease
export HEART_BRAIN_MODELS="example/my-brain@1"                 # the one model a lease may name (mini_cc.py --model)
export HEART_BRAIN_USES="explain"                              # and the one use (mini_cc.py --uses)
# Pin the public half of your owner cut key (owner.py new makes owner-key.json here once, then reuses it).
export HEART_BRAIN_OWNER_CUT_KEY="$(REPO="$REPO" python3 "$HELPERS/owner.py" new)"
exec python3 heart.py > "$LOG" 2>&1
