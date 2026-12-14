#!/bin/sh
# Start the greenhouse simulator in the background, in a scratch folder ($WORK).
# The simulator reads the owner's "app" (app.approve) and the button (button.press,
# button.hold) as files in the folder it runs in, so it runs inside $WORK.
# --no-monitor: nothing is sent to heartcortex.ai. --seed 4: the same weather each run.
# --speed 10: ten simulated seconds per real second. --duration 300: it stops by itself
# after five minutes. Extra options are passed on (for example --port 43300).
REPO="${REPO:-$(cd "$(dirname "$0")/../../.." && pwd)}"
WORK="${WORK:-/tmp/hc-greenhouse}"
mkdir -p "$WORK" && cd "$WORK" || exit 1
rm -f app.approve button.press button.hold greenhouse.log
nohup python3 "$REPO/greenhouseSimulator/greenhouseSimulator.py" \
  --no-monitor --seed 4 --speed 10 --duration 300 "$@" > greenhouse.log 2>&1 &
echo $! > sim.pid
sleep 3
# Show the log from the moment the HEART API is up.
sed -n '/HEART API on/,$p' greenhouse.log
