#!/bin/sh
# Step 1 and step 2 of "a first device in an afternoon": copy the MicroPython template and the HEART bridge
# into a folder you choose, and apply the four CHANGE lines (SYSTEM_ID, NAME, VERSION, INSTANCE).
# TEMPLATE is left exactly as it is.
#
# Usage:  sh get-template.sh ~/my-device
# Your own values (optional), for example:
#   SYSTEM_ID=com.yourco.tank-sensor NAME="Tank Sensor" sh get-template.sh ~/my-device
# PULSE_SEC=5 makes the demo quicker on a laptop (the template's own value is 30; keep 30 for a product).
set -eu

REPO="${REPO:-$(cd "$(dirname "$0")/../../.." && pwd)}"
DIR="$REPO/heart-templates/templates"
DEST="${1:-$HOME/my-device}"

[ -f "$DIR/micropython/main.py" ] || { echo "Template not found in $DIR (set REPO to the repository root)"; exit 1; }
if [ -e "$DEST/main.py" ]; then
  # Never overwrite your own work.
  echo "$DEST/main.py already exists: leaving it as it is."
  exit 1
fi
mkdir -p "$DEST"
cp "$DIR/micropython/main.py" "$DIR/bridge/heart_bridge.py" "$DEST/"

# The four CHANGE lines. The defaults are fine for trying it; use your own for a real product.
SYSTEM_ID="${SYSTEM_ID:-org.example.tank-sensor}" \
NAME="${NAME:-Tank Sensor}" \
VERSION="${VERSION:-0.1.0}" \
INSTANCE="${INSTANCE:-bench-1}" \
PULSE_SEC="${PULSE_SEC:-30}" \
python3 - "$DEST/main.py" <<'PY'
import json, os, re, sys
path = sys.argv[1]
text = open(path).read()
for key in ("SYSTEM_ID", "NAME", "VERSION", "INSTANCE"):
    # Replace only the value on the line 'KEY = "..."   # CHANGE', and keep the comment.
    text, n = re.subn(r'^(%s = )"[^"]*"' % key, lambda m: m.group(1) + json.dumps(os.environ[key]), text, count=1, flags=re.M)
    if n != 1:
        sys.exit("CHANGE line not found for " + key)
pulse = int(os.environ["PULSE_SEC"])
if pulse != 30:
    text, n = re.subn(r"^PULSE_SEC = 30$", "PULSE_SEC = %d" % pulse, text, count=1, flags=re.M)
    if n != 1:
        sys.exit("PULSE_SEC line not found")
open(path, "w").write(text)
PY

echo "Your device is in $DEST: main.py (the template) and heart_bridge.py (the bridge). Its lines now read:"
grep -n -E '^(TEMPLATE|SYSTEM_ID|NAME|VERSION|INSTANCE|PULSE_SEC) = ' "$DEST/main.py"
echo "Try it:  cd $DEST && python3 main.py | python3 heart_bridge.py --stdin"
