#!/usr/bin/env python3
"""List the thermostat HEART's Actions (every change asked for), one line each, newest first.

Usage:  KEY=<owner key> python3 actions.py [port]

It only reads GET /heart/v1/actions from the simulator's local HEART API (127.0.0.1, default port 43278)
and prints who asked (a human or the AI), what for, where it stands, and how it was approved.
Standard library only.
"""
import json
import os
import sys
import urllib.request

port = sys.argv[1] if len(sys.argv) > 1 else "43278"
key = os.environ.get("KEY")
if not key:
    sys.exit("Set KEY to the owner key the simulator printed:  KEY=... python3 actions.py")

req = urllib.request.Request(f"http://127.0.0.1:{port}/heart/v1/actions",
                             headers={"Authorization": f"Bearer {key}"})
with urllib.request.urlopen(req, timeout=5) as r:
    items = json.load(r)["items"]

if not items:
    print("no actions yet")
for item in items:
    a = item["data"]                                   # each item is a HEART message; the Action is its data
    who = f"{a['initiator']['kind']}/{a['initiator']['id']}"
    args = a["arguments"]
    what = (f"{args['name'].rsplit('.', 1)[-1]} -> {args['value']}" if "name" in args
            else ", ".join(f"{k} -> {v}" for k, v in args.items()))
    how = (a.get("decision") or {}).get("presenceMethod")
    print(f"{a['status']:17}  by {who:12}  {what:20}  {'approved via ' + how if how else ''}".rstrip())
    print(f"{'':19}id {a['id']}")
    if a["status"] == "awaiting-approval":
        print(f"{'':19}digest {a['digest']}")
