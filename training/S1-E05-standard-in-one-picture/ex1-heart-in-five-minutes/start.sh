#!/bin/sh
# Give your own program a HEART: copy the Python template into a folder you choose,
# and apply the four CHANGE lines (SYSTEM_ID, NAME, VERSION, INSTANCE).
#
# Usage:  sh start.sh ~/my-heart
# Your own values (optional), for example:
#   SYSTEM_ID=org.example.plant-watcher NAME="Plant Watcher" sh start.sh ~/my-heart
# If port 43278 is taken on your machine, add PORT=43279 (the Card then gives the real port).
set -eu

REPO="${REPO:-$(cd "$(dirname "$0")/../../.." && pwd)}"
TEMPLATE="$REPO/heart-templates/templates/python/heart.py"
DEST="${1:-$HOME/my-heart}"

[ -f "$TEMPLATE" ] || { echo "Template not found: $TEMPLATE (set REPO to the repository root)"; exit 1; }
if [ -e "$DEST/heart.py" ]; then
  # Never overwrite: later episodes build on this file.
  echo "$DEST/heart.py already exists: leaving it as it is."
  exit 1
fi
mkdir -p "$DEST"
cp "$TEMPLATE" "$DEST/heart.py"

# The four CHANGE lines. Defaults are fine for trying it; use your own for a real product.
SYSTEM_ID="${SYSTEM_ID:-org.example.my-heart}" \
NAME="${NAME:-My HEART}" \
VERSION="${VERSION:-0.1.0}" \
INSTANCE="${INSTANCE:-laptop-1}" \
PORT="${PORT:-43278}" \
python3 - "$DEST/heart.py" <<'PY'
import json, os, re, sys
path = sys.argv[1]
text = open(path).read()
for key in ("SYSTEM_ID", "NAME", "VERSION", "INSTANCE"):
    # Replace only the value on the line "KEY = "..."   # CHANGE", keep the comment.
    text, n = re.subn(r'^(%s = )"[^"]*"' % key, lambda m: m.group(1) + json.dumps(os.environ[key]), text, count=1, flags=re.M)
    if n != 1:
        sys.exit("CHANGE line not found for " + key)
port = int(os.environ["PORT"])
if port != 43278:
    text, n = re.subn(r'^(BIND, PORT = "127\.0\.0\.1", )43278', lambda m: m.group(1) + str(port), text, count=1, flags=re.M)
    if n != 1:
        sys.exit("PORT line not found")
open(path, "w").write(text)
PY

echo "Your HEART is in $DEST/heart.py. Its CHANGE lines now read:"
grep -n -E '^(SYSTEM_ID|NAME|VERSION|INSTANCE) = ' "$DEST/heart.py"
echo "Run it:  cd $DEST && python3 heart.py"
