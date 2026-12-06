#!/usr/bin/env python3
"""HEART bridge for small devices. Template: heart/embeddedstandard/bridge/v1.2611.6
SPDX-License-Identifier: Apache-2.0

A microcontroller is too small to serve HTTP. It sends short lines instead
("HEART Line v1", see the templates README), and this bridge turns them into
standard HEART messages. It serves them as HEART Basic on port 43278, and can
also push them to a HEART Gateway. This is the standard's delegation pattern
(HEART Core Standard, Section 8: a Core-S device keeps its reflexes on board,
and a bridge or Gateway serves requests for it).

Usage:
  heart_bridge.py --stdin                      read lines from standard input
  heart_bridge.py --serial /dev/ttyUSB0        read lines from a serial port (set its speed first:
                                               stty -F /dev/ttyUSB0 115200 raw)
  add --gateway https://hub:43278 --token-file owner.token  to push to a HEART Gateway too
Needs only Python 3.8+.
"""
import argparse, json, sys, threading, time, urllib.request, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BRIDGE = "heart/embeddedstandard/bridge/v1.2611.6"
API_ROOTS = set("actions ai arrhythmias artifacts ask audit batch capabilities card components config consents core custom data "
                "dependencies diagnostics evolution feedback fleet inbox lifecycle logs memory metrics native peers platform "
                "properties provisioning pulse reason receipts rhythm schedules security serve software subscriptions systems "
                "tending valve".split())

device = {"card": None, "sequence": 0, "status": "unknown", "alerts": [], "last": 0.0}
lock = threading.Lock()
push = None


PORT = 43278  # set from --port


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def envelope(kind, data):
    c = device["card"] or {}
    return {"specversion": "1.0", "id": str(uuid.uuid4()), "source": f"/heart/{c.get('id', 'unknown')}/{c.get('instance', 'device')}",
            "type": kind, "time": now(), "datacontenttype": "application/json", "heartversion": "1.0", "heartprivacy": "public",
            "data": data}


def card_data(port):
    c = device["card"]
    return {"system": {"id": c["id"], "name": c["name"], "version": c["version"]}, "featureSet": "basic", "bindings": ["http-server"],
            "endpoints": {"api": f"http://127.0.0.1:{port}/heart/v1"}, "pulse": {"intervalSec": c.get("interval", 30)},
            "modules": [], "shares": {"pulse": "public"}, "autonomy": {"level": 1}, "template": c["template"]}


def pulse_data():
    c = device["card"]
    status = device["status"]
    # Flatline: a device that has gone quiet for three intervals is unknown (API Standard 5.3).
    if device["last"] and time.time() - device["last"] > 3 * c.get("interval", 30):
        status = "unknown"
    return {"system": {"id": c["id"], "name": c["name"], "version": c["version"], "instance": c.get("instance", "device")},
            "status": status, "sequence": device["sequence"], "intervalSec": c.get("interval", 30)}


def public_alert(a):
    return {k: a[k] for k in ("id", "code", "severity", "status", "detectedAt", "resolvedAt") if k in a}


def take(line):
    """Applies one HEART Line v1 record from the device."""
    try:
        rec = json.loads(line)
    except ValueError:
        return
    kind = rec.get("t")
    with lock:
        device["last"] = time.time()
        if kind == "card" and all(isinstance(rec.get(k), str) for k in ("id", "name", "version", "template")):
            device["card"] = rec
        elif device["card"] is None:
            return  # Nothing is served until the device has said who it is.
        elif kind == "pulse":
            device["sequence"] = int(rec.get("seq", device["sequence"] + 1))
            device["status"] = rec.get("status") if rec.get("status") in ("healthy", "degraded", "failing") else "unknown"
        elif kind == "alert" and not any(a["status"] != "resolved" and a["code"] == rec.get("code") for a in device["alerts"]):
            code = str(rec.get("code", "system.main-function-lost"))
            alert = {"id": str(uuid.uuid4()), "code": code,
                     "severity": rec.get("severity", "error"), "status": "escalated", "detectedAt": now()}
            device["alerts"] = (device["alerts"] + [alert])[-100:]
            print(f"HEART escalate: {code} on {device['card']['id']}", file=sys.stderr)
        elif kind == "resolved":
            for a in device["alerts"]:
                if a["status"] != "resolved" and a["code"] == rec.get("code"):
                    a.update(status="resolved", resolvedAt=now())
        else:
            return
        message = None
        if push and kind in ("card", "pulse", "alert", "resolved"):
            message = envelope({"card": "heart.card", "pulse": "heart.pulse"}.get(kind, "heart.arrhythmia"),
                               card_data(PORT) if kind == "card" else pulse_data() if kind == "pulse" else public_alert(device["alerts"][-1]))
    if message:
        push(message)


def reader(stream):
    for raw in stream:
        line = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
        if len(line) <= 1024:
            take(line.strip())


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body, ctype="application/cloudevents+json"):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Heart-Version", "1.0")
        self.end_headers()
        self.wfile.write(raw)

    def problem(self, status, code, detail):
        self.reply(status, {"type": f"https://heartcortex.ai/problems/{code}", "title": code.replace("-", " "),
                            "status": status, "detail": detail, "code": code}, "application/problem+json")

    def do_GET(self):
        path = self.path.split("?")[0].rstrip("/")
        with lock:
            if device["card"] is None:
                return self.problem(503, "system-unreachable", "The device has not announced itself yet")
            if path == "/.well-known/heart-card.json":
                return self.reply(200, envelope("heart.card", card_data(self.server.server_port)))
            if path == "/heart/v1/pulse":
                return self.reply(200, envelope("heart.pulse", pulse_data()))
            if path == "/heart/v1/arrhythmias":
                items = [envelope("heart.arrhythmia", public_alert(a)) for a in reversed(device["alerts"])]
                return self.reply(200, {"items": items, "nextCursor": None}, "application/json")
            if path.startswith("/heart/v1/arrhythmias/"):
                found = next((a for a in device["alerts"] if a["id"] == path.rsplit("/", 1)[1]), None)
                if found:
                    return self.reply(200, envelope("heart.arrhythmia", public_alert(found)))
                return self.problem(404, "not-found", "No such alert")
        self.not_offered(path)

    def do_POST(self):
        self.not_offered(self.path.split("?")[0])

    do_PUT = do_PATCH = do_DELETE = do_POST

    def not_offered(self, path):
        parts = path.split("/")
        if len(parts) > 3 and parts[1:3] == ["heart", "v1"] and parts[3] in API_ROOTS:
            return self.problem(501, "not-implemented", "Not offered by this system")
        self.problem(404, "not-found", "No such operation")

    def log_message(self, *args):
        pass


def main():
    global push, PORT
    p = argparse.ArgumentParser(description="Serve a small device's HEART Line v1 output as HEART Basic.")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--stdin", action="store_true")
    src.add_argument("--serial")
    p.add_argument("--gateway")
    p.add_argument("--token-file")
    p.add_argument("--bind", default="127.0.0.1")
    p.add_argument("--port", type=int, default=43278, help="only if 43278 is taken: the Card then gives the real port")
    a = p.parse_args()
    PORT = a.port
    if a.gateway:
        token = open(a.token_file).read().strip() if a.token_file else ""
        url = a.gateway.rstrip("/") + "/heart/v1/inbox"

        def push(message):  # noqa: F811
            req = urllib.request.Request(url, json.dumps(message).encode(), method="POST",
                                         headers={"Content-Type": "application/cloudevents+json", "Authorization": f"Bearer {token}"})
            try:
                urllib.request.urlopen(req, timeout=5).close()
            except OSError as e:
                print(f"HEART bridge: Gateway did not accept a message: {e}", file=sys.stderr)
    stream = sys.stdin.buffer if a.stdin else open(a.serial, "rb", buffering=0)
    threading.Thread(target=reader, args=(stream,), daemon=True).start()
    try:
        server = ThreadingHTTPServer((a.bind, a.port), Handler)
    except OSError as e:
        sys.exit(f"HEART bridge: cannot bind {a.port}: {e}. Free it, or pass --port: the Card then gives the real port")
    print(json.dumps({"heart": BRIDGE, "listening": f"{a.bind}:{server.server_port}"}), file=sys.stderr)
    server.serve_forever()


if __name__ == "__main__":
    main()
