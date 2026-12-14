#!/usr/bin/env python3
"""Be the warehouse robot's remote operator: take control of the simulated robot, and keep it.

    python3 hold-control.py sim.log

Only the control holder may ask the robot to move or lift, so the hazardous lift in this example needs one.
The script reads the operator's key from the simulator's log, claims remote control with a 1-second lease (a
destructive request: it confirms it for you, as a person at the robot would, with `touch button.press`), then
renews the lease every 0.3 s. Stop it with `kill` (or Ctrl-C): it gives control back, and the robot holds.

Run it in the simulator's own folder (where sim.log, button.press and the other files live).
Environment: API, the HEART API (default http://127.0.0.1:43282/heart/v1). Standard library only.
"""
import json, os, re, signal, sys, time, urllib.error, urllib.request

API = os.environ.get("API", "http://127.0.0.1:43282/heart/v1")
LOG = sys.argv[1] if len(sys.argv) > 1 else "sim.log"

# The simulator prints one key per person at start; the remote operator's is the one we need.
m = re.search(r"Remote operator key [^:]*: (\S+)", open(LOG).read())
if not m:
    sys.exit(f"No operator key in {LOG}: start the simulator first, with its output in {LOG}")
OP = m.group(1)


def call(method, path, body=None):
    """One HEART API call with the operator's key. Returns (HTTP status, parsed JSON reply)."""
    req = urllib.request.Request(API + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + OP, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


# 1. Ask for remote control. Taking control is destructive, so it waits for a person (202).
st, out = call("POST", "/authority/claim", {"kind": "remote", "leaseSec": 1, "reason": "lift a pallet"})
if st != 202:
    sys.exit(f"claim: {st} {out.get('code', '')}: {out.get('detail', '')}")
print(f"operator: claim -> 202, {out['data']['risk']}, waiting for a person", flush=True)

# 2. The operator is a person at work, so their own claim may be confirmed with the button.
open("button.press", "w").close()
lease = None
for _ in range(50):                                   # wait up to 5 s for the claim to succeed
    time.sleep(0.1)
    st, view = call("GET", "/authority")
    holder = view.get("data", {}).get("holder") or {}
    if holder.get("kind") == "remote" and holder.get("lease"):
        lease = holder["lease"]
        break
if not lease:
    sys.exit("operator: the claim was not confirmed (is another holder in control?)")
print(f"operator: I hold remote control, lease {lease[:8]}…, renewing every 0.3 s", flush=True)


def release(*_):
    """Give control back when stopped, so the robot is free again."""
    call("POST", "/authority/release", {"lease": lease})
    print("operator: control released", flush=True)
    sys.exit(0)


signal.signal(signal.SIGTERM, release)
signal.signal(signal.SIGINT, release)

# 3. Keep the lease alive. Miss one renewal and, within 1 s, the robot holds position and nobody is in control.
while True:
    st, out = call("POST", "/authority/renew", {"lease": lease})
    if st != 200:
        print(f"operator: renew -> {st} {out.get('code', '')}: control lost", flush=True)
        sys.exit(1)
    time.sleep(0.3)
