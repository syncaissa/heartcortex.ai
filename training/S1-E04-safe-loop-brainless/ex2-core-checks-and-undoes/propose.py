#!/usr/bin/env python3
"""Play a brain: send the greenhouse one Proposal and print how the Core answers.

Usage: python3 propose.py TARGET [MINUTES ...] [--no-undo]
  TARGET    a capability, for example set_watering_zone3 or flush_lines
  MINUTES   the steps, in minutes of watering per day (default: 27)
  --no-undo leave out the "undoIf" (when to undo), which every Proposal must have

It reads the brain key (scope heart.propose only, never the owner's key) and the API
port from $WORK/greenhouse.log, POSTs to /heart/v1/tending/proposals on 127.0.0.1,
and prints the HTTP status, the problem code and the reason. Standard library only.
"""
import json, os, re, sys, urllib.error, urllib.request, uuid
from datetime import datetime, timezone

WORK = os.environ.get("WORK", "/tmp/hc-greenhouse")
log = open(os.path.join(WORK, "greenhouse.log"), encoding="utf-8").read()
port = re.search(r"HEART API on http://127\.0\.0\.1:(\d+)", log).group(1)
brain_key = re.search(r"Brain key for POST \S+ \(scope heart\.propose only\): ([A-Za-z0-9_-]+)", log).group(1)

args = [a for a in sys.argv[1:] if a != "--no-undo"]
if not args:
    sys.exit(__doc__)
target, steps = args[0], [int(m) for m in args[1:]] or [27]
zone = target[-1] if target[-1] in "123" else "1"        # which soil probe to watch
soil = f"soil_moisture_zone{zone}"

proposal = {
    "id": str(uuid.uuid4()),
    "target": target,
    "arguments": {"minutes_per_day": steps[-1]},
    "steps": [{"arguments": {"minutes_per_day": m}, "waitSec": 120} for m in steps[:-1]]
             + [{"arguments": {"minutes_per_day": steps[-1]}}],
    "basis": "A test Proposal from the training example.",
    "createdAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    # What the brain expects to happen, and when the Core must undo. Note what is missing:
    # the value to restore. The Core reads that itself.
    "expect": [{"signal": soil, "feature": "mean", "op": "<=", "value": 45, "windowSec": 240, "withinSec": 360}],
    "undoIf": {"any": [{"signal": soil, "op": "<", "value": 30, "withinSec": 360}]},
}
if "--no-undo" in sys.argv:
    del proposal["undoIf"]

req = urllib.request.Request(f"http://127.0.0.1:{port}/heart/v1/tending/proposals",
                             data=json.dumps({"proposal": proposal}).encode(), method="POST",
                             headers={"Authorization": f"Bearer {brain_key}", "Content-Type": "application/json"})
try:
    with urllib.request.urlopen(req) as r:
        status, body = r.status, json.load(r)
except urllib.error.HTTPError as e:
    status, body = e.code, json.load(e)

print("proposal:", target, " -> ".join(map(str, steps)), "min/day" + ("  (no undoIf)" if "undoIf" not in proposal else ""))
if status == 202:
    a = body.get("data", body)
    print(status, "passed the checks; the Action is", a.get("status"), "(physical:", str(a.get("physical")).lower() + ")")
else:
    print(status, body.get("code"), "-", body.get("detail"))
