#!/usr/bin/env python3
"""Set up the smallest conforming device on your computer: a "chip" and its bridge.

Copies two files from the repository's templates into a folder you choose:
  main.py           the MicroPython device template. It also runs under ordinary Python, so it stands in
                    for the microcontroller: it checks its main job and writes HEART Line v1 (JSON lines).
  heart_bridge.py   the HEART Line bridge. It reads those lines and serves HEART Basic on port 43278.
It changes one line in main.py: PULSE_SEC, from 30 to 5 seconds, so you don't wait (set PULSE_SEC=30 to keep it).

Usage:  python3 make-chip.py ~/my-chip
Needs only Python 3.8+.
"""
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
CHIP = os.path.join(REPO, "heart-templates", "templates", "micropython", "main.py")
BRIDGE = os.path.join(REPO, "heart-templates", "templates", "bridge", "heart_bridge.py")

dest = os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else "~/my-chip")
for f in (CHIP, BRIDGE):
    if not os.path.isfile(f):
        sys.exit(f"Template not found: {f} (set REPO to the repository root)")
if os.path.exists(os.path.join(dest, "main.py")):
    sys.exit(f"{dest}/main.py already exists: leaving it as it is. Delete the folder to start again.")
os.makedirs(dest, exist_ok=True)

# The chip: the MicroPython template, with a shorter pulse interval for trying it.
text = open(CHIP).read()
text, n = re.subn(r"^PULSE_SEC = \d+", "PULSE_SEC = " + str(int(os.environ.get("PULSE_SEC", "5"))), text, count=1, flags=re.M)
if n != 1:
    sys.exit("PULSE_SEC line not found in main.py")
with open(os.path.join(dest, "main.py"), "w") as f:
    f.write(text)

# The bridge: copied as it is.
shutil.copy(BRIDGE, os.path.join(dest, "heart_bridge.py"))

print(f"The chip is {dest}/main.py, its bridge is {dest}/heart_bridge.py.")
for line in text.splitlines():
    if re.match(r"^(TEMPLATE|SYSTEM_ID|PULSE_SEC) = ", line):
        print("  " + line)
print(f"Run them:  cd {dest} && python3 main.py | python3 heart_bridge.py --stdin")
