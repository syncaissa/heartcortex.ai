#!/usr/bin/env python3
"""Watch a HEART's public health, and print a line each time it changes.

Usage:  python3 watch.py [seconds] [port]        (defaults: 120 seconds, port 43278)

Every 2 seconds it asks the two public questions anyone may ask, with no key:
  GET /heart/v1/pulse        -> status: healthy, degraded or failing
  GET /heart/v1/arrhythmias  -> the alerts: fault code, severity and status only
and prints the time, the status and the alerts that are not yet resolved, but only when that changes.
Standard library only. Stop it early with Ctrl-C.
"""
import json
import sys
import time
import urllib.request

seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 120
port = int(sys.argv[2]) if len(sys.argv) > 2 else 43278
api = f"http://127.0.0.1:{port}/heart/v1"


def get(path):
    with urllib.request.urlopen(api + path, timeout=5) as r:
        return json.load(r)


last, end = None, time.time() + seconds
try:
    while time.time() < end:
        try:
            status = get("/pulse")["data"]["status"]
            alerts = [f"{a['data']['code']} ({a['data']['severity']}, {a['data']['status']})"
                      for a in get("/arrhythmias")["items"] if a["data"]["status"] != "resolved"]
            now = f"{status:8} {', '.join(alerts) or 'no open alerts'}"
        except OSError:
            now = "no answer (is the simulator running?)"
        if now != last:
            print(time.strftime("%H:%M:%S"), now, flush=True)
            last = now
        time.sleep(2)
except KeyboardInterrupt:
    pass
