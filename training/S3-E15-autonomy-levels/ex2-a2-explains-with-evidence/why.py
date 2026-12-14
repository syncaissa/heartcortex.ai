#!/usr/bin/env python3
"""Show what an A2 HEART adds to each alert: a likely cause, a confidence, and the evidence behind it.

Usage:  KEY=<owner key> python3 why.py [port]

It reads two things from the thermostat simulator's local HEART API (127.0.0.1, default port 43278), both with the
owner key, because causes and the Rhythm are not public:
  GET /heart/v1/arrhythmias   the alerts; the owner's view carries cause, confidence and evidence
  GET /heart/v1/rhythm        the events; each alert's evidence names events here by their sequence number
For every alert it prints the cause and its confidence, then looks up each evidence event, so you can check the
conclusion against the readings yourself. Standard library only.
"""
import json
import os
import sys
import urllib.request

port = sys.argv[1] if len(sys.argv) > 1 else "43278"
key = os.environ.get("KEY")
if not key:
    sys.exit("Set KEY to the owner key the simulator printed:  KEY=... python3 why.py")


def get(path):
    """GET one path of the local HEART API with the owner key, and return the parsed JSON."""
    req = urllib.request.Request(f"http://127.0.0.1:{port}/heart/v1/{path}",
                                 headers={"Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.load(r)


alerts = [m["data"] for m in get("arrhythmias")["items"]]       # each item is a HEART message; the alert is its data
events = {m["data"]["sequence"]: m["data"] for m in get("rhythm")["items"]}

if not alerts:
    print("no alerts yet: wait a little and run it again")
for a in alerts:
    print(f"{a['code']}  ({a['severity']}, {a['status']})")
    print(f"  what:       {a['summary']}")
    cause = a.get("cause")
    if cause:
        print(f"  cause:      {cause['text']}")
        print(f"  confidence: {cause['confidence']}")
    else:
        print("  cause:      none given (an honest 'cause unknown' is allowed at A2)")
    for seq in a.get("evidence", []):
        e = events.get(seq)
        if e is None:                       # the Rhythm keeps the last events only
            print(f"  evidence:   Rhythm event {seq} (no longer kept)")
            continue
        print(f"  evidence:   Rhythm event {seq}, {e['name']}: {e['summary']}")
        for k, v in (e.get("attributes") or {}).items():
            print(f"{'':14}{k} = {json.dumps(v)}")
