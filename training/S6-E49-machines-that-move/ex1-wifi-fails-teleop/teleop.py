#!/usr/bin/env python3
"""Be the remote operator of the simulated warehouse robot, then lose the Wi-Fi.

This replays the book's teleoperation session (Chapter 24) against warehouseRobotSimulator.py:

  1. claim remote control with a 0.5 s lease (destructive: a person confirms with the robot's button);
  2. drive by hand: renew the lease every 0.2 s, send a drive command about once a second, each valid for 2 s;
  3. the Wi-Fi fails just after a renewal: nothing more reaches the robot, and one drive command, sent 0.1 s
     before the failure, is stuck on the way;
  4. watch the robot's public authority view until nobody holds control: the lease has ended, and the
     controller has carried out the Card's link-loss policy for a remote holder (hold);
  5. the link comes back about 3 s after that stuck command was sent: it arrives, and so do a fresh command
     and a renewal.

Run it in the simulator's working folder (where its sim.log and button.press live). Standard library only.

  python3 teleop.py                       # simulator on the default port 43282
  python3 teleop.py --port 43283          # or another port
"""
import argparse
import datetime
import json
import os
import re
import time
import urllib.error
import urllib.request

LEASE_SEC = 0.5      # the remote driver's lease, as in the book
RENEW_EVERY = 0.2    # a renewal every 0.2 s
VALID_SEC = 2.0      # each drive command is valid for 2 s (Heart-Valid-Until)
STUCK_BEFORE = 0.1   # the stuck command was sent 0.1 s before the Wi-Fi failed
ARRIVES_AFTER = 3.0  # ... and arrives 3 s after it was sent


def until(seconds_from_now, sent=None):
    """A Heart-Valid-Until value: RFC 3339, UTC, with milliseconds."""
    t = (sent if sent is not None else time.time()) + seconds_from_now
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class Api:
    def __init__(self, port, key):
        self.base = f"http://127.0.0.1:{port}/heart/v1"
        self.key = key

    def call(self, method, path, body=None, valid_until=None, auth=True):
        """One HTTP request. Returns (status, JSON body). Refusals (4xx) are answers too, not exceptions."""
        headers = {"Content-Type": "application/json"}
        if auth:
            headers["Authorization"] = "Bearer " + self.key
        if valid_until:
            headers["Heart-Valid-Until"] = valid_until
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def drive(self, direction, speed, valid_until):
        return self.call("POST", "/capabilities/robot.drive/invoke",
                         {"arguments": {"direction": direction, "speed": speed}}, valid_until=valid_until)


def answer(status, body):
    """A short form of a reply: the status, and the problem code if it was refused."""
    return f"{status} {body.get('code', '')}".strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=43282, help="the simulator's HEART API port (default 43282)")
    ap.add_argument("--key", default=os.environ.get("OP"), help="the remote operator key (default: read from sim.log)")
    args = ap.parse_args()
    key = args.key
    if not key:  # the simulator prints the operator's key at start: take it from its log in this folder
        if not os.path.exists("sim.log"):
            raise SystemExit("No sim.log here: run this in the simulator's working folder, or pass --key")
        m = re.search(r"Remote operator key[^:]*: (\S+)", open("sim.log").read())
        if not m:
            raise SystemExit("sim.log has no operator key yet: is the simulator running, with its API on?")
        key = m.group(1)
    api = Api(args.port, key)

    # 1. Claim remote control. Taking control from a distance is destructive: it waits for a person.
    st, a = api.call("POST", "/authority/claim", {"kind": "remote", "leaseSec": LEASE_SEC, "reason": "teleop"})
    print(f"claim remote control, {LEASE_SEC} s lease -> {st} {a['data']['status']}")
    open("button.press", "w").close()  # the person confirms the claim: the robot's button, in this simulator
    print("a person confirms the claim (button.press)")
    lease = None
    while not lease:  # poll quickly: the 0.5 s lease starts the moment the claim is approved
        st, v = api.call("GET", "/authority")
        holder = v["data"].get("holder", {})
        if holder.get("principal") == "operator":
            lease = holder["lease"]
        time.sleep(0.02)
    api.call("POST", "/authority/renew", {"lease": lease})
    print(f"I hold control: kind remote, leaseSec {holder['leaseSec']}, on link loss: {holder['onLinkLoss']}")

    # 2. Drive by hand for about 3 s: renew every 0.2 s, a drive command about once a second.
    start, last_drive, n = time.monotonic(), -1.0, 0
    while time.monotonic() - start < 3.0:
        api.call("POST", "/authority/renew", {"lease": lease})
        if time.monotonic() - last_drive >= 1.0:
            last_drive, n = time.monotonic(), n + 1
            st, b = api.drive("east", 0.5, until(VALID_SEC))
            print(f"drive {n}: east 0.5 m/s, valid {VALID_SEC:g} s -> {answer(st, b)}")
        time.sleep(RENEW_EVERY)

    # 3. The Wi-Fi fails, just after a renewal. A drive command sent 0.1 s earlier is still on its way.
    sent = time.time() - STUCK_BEFORE
    stuck_until = until(VALID_SEC, sent)
    api.call("POST", "/authority/renew", {"lease": lease})
    failed = time.monotonic()
    print(f"Wi-Fi fails just after a renewal; one drive command, valid until {stuck_until[11:]}, is stuck")

    # 4. From now on nothing reaches the robot. Watch its public view (a camera on the aisle, so to speak).
    while True:
        st, v = api.call("GET", "/authority", auth=False)
        if v["data"]["state"] == "free":
            break
        time.sleep(0.01)
    print(f"{time.monotonic() - failed:.2f} s later: nobody holds control")
    st, v = api.call("GET", "/authority")
    loss = v["data"]["lastLoss"]
    print(f"lastLoss: policy {loss['policy']}: {loss['outcome'].split(':')[0]}")

    # 5. The link is back. The stuck command arrives 3 s after it was sent, then a fresh command and a renewal.
    time.sleep(max(0.0, sent + ARRIVES_AFTER - time.time()))
    st, b = api.drive("east", 0.5, stuck_until)
    print(f"the stuck command arrives {time.time() - sent:.1f} s after it was sent -> {answer(st, b)}")
    st, b = api.drive("east", 0.5, until(VALID_SEC))
    print(f"a fresh drive command -> {answer(st, b)}")
    st, b = api.call("POST", "/authority/renew", {"lease": lease})
    print(f"a renewal -> {answer(st, b)}")


if __name__ == "__main__":
    main()
