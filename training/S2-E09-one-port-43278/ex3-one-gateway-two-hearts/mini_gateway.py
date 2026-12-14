#!/usr/bin/env python3
"""A TEACHING TOY of a HEART Gateway: one port in front of several HEARTs on the same machine.

It shows four ideas from Part 4, Section 9 of the standard, and nothing more:
  1. Joining:    a system joins by POSTing its own Card (a heart.card message) to POST /heart/v1/inbox.
  2. Addressing: each joined system is served under /heart/v1/systems/{system ID}/...
  3. Discovery:  GET /heart/v1/systems lists every joined system's Card.
  4. Forwarding: requests go on to the system, which applies its own Valve. The Gateway first STRIPS the
                 four caller headers (Heart-Principal, Heart-Clearance, Heart-Scopes, Heart-Caller) and never
                 forwards the caller's token (the Authorization header).

What it does NOT do, and the reference Gateway (heart-core-rs, `heartd gateway`) does: TLS, logging callers in,
rate limits, setting and signing the caller headers, token exchange, checking signed Cards and pinning keys, tying
each system ID to the sender that first joined with it, Unix sockets, aliases, pushed systems and the command
channel, its own Card and Pulse. A real Gateway also refuses routes to loopback or private addresses unless the
owner allows them; this toy is for one machine, so it only ever routes to 127.0.0.1. Never use it for real.

Usage:  python3 mini_gateway.py [PORT]        (default 43278, the one HEART port)
Standard library only.
"""
import json, sys, urllib.error, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 43278
CALLER_HEADERS = ("Heart-Principal", "Heart-Clearance", "Heart-Scopes", "Heart-Caller")
SYSTEMS = {}   # system ID -> its API base, from endpoints.api in the Card it joined with


def log(msg):
    print("gateway: " + msg, file=sys.stderr, flush=True)


class Gateway(BaseHTTPRequestHandler):
    def log_message(self, *args):     # quiet: the gateway prints its own lines
        pass

    def send(self, status, body=b"", ctype="application/json"):
        self.send_response(status)
        if body:
            self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def problem(self, status, code, detail):
        body = {"type": f"https://heartcortex.ai/problems/{code}", "title": code.replace("-", " "),
                "status": status, "detail": detail, "code": code}
        self.send(status, json.dumps(body).encode(), "application/problem+json")

    def forward(self, url, method="GET", body=None):
        """Send the request on to a system, with none of the caller's own headers.
        Returns (status, content type, body)."""
        req = urllib.request.Request(url, data=body, method=method)   # a fresh request: nothing copied over
        if body is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=3) as r:        # 3 s, the standard's connect timeout
                return r.status, r.headers.get("Content-Type", "application/json"), r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("Content-Type", "application/json"), e.read()
        except OSError:
            return None, None, None

    def strip_caller(self):
        """Rule 1 and rule 3 of Section 9.4: a caller can't set these, and its token goes no further."""
        for h in CALLER_HEADERS:
            if h in self.headers:
                log(f"stripped {h}: {self.headers[h]} (a caller can't set it)")
        if "Authorization" in self.headers:
            log("did not forward the caller's token")

    def route(self, method):
        self.strip_caller()
        path = urllib.parse.urlsplit(self.path).path.rstrip("/")
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None

        if method == "POST" and path == "/heart/v1/inbox":            # 1. joining
            return self.join(body)
        if method == "GET" and path == "/heart/v1/systems":          # 3. discovery
            items = []
            for sid, api in SYSTEMS.items():
                status, _, card = self.forward(card_url(api))       # the system's own (public) Card
                if status == 200:
                    items.append(json.loads(card))
            return self.send(200, json.dumps({"items": items, "nextCursor": None}).encode())
        if path.startswith("/heart/v1/systems/"):                  # 2. addressing, 4. forwarding
            ref, _, rest = path[len("/heart/v1/systems/"):].partition("/")
            api = SYSTEMS.get(ref)
            if not api:
                return self.problem(404, "not-found", "No such system at this Gateway")
            url = card_url(api) if rest in ("", "card") else f"{api}/{rest}"
            query = urllib.parse.urlsplit(self.path).query
            status, ctype, reply = self.forward(url + (f"?{query}" if query else ""), method, body)
            if status is None:
                log(f"{ref} did not answer")
                return self.problem(502, "system-unreachable", f"{ref} did not answer")
            log(f"{method} {ref} /{rest or 'card'} -> {status}")
            return self.send(status, reply, ctype)
        return self.problem(404, "not-found", "No such operation")

    def join(self, body):
        try:
            card = json.loads(body or b"{}")
            sid = card["data"]["system"]["id"]
        except (ValueError, KeyError, TypeError):
            return self.problem(400, "invalid-request", "Send a heart.card message")
        if card.get("type") != "heart.card":
            return self.problem(400, "invalid-request", "Send a heart.card message")
        api = (card["data"].get("endpoints") or {}).get("api")
        if not api:     # no endpoints.api: a pushed system, which this toy does not serve
            return self.problem(501, "not-implemented", "This toy serves routed systems only (endpoints.api)")
        if urllib.parse.urlsplit(api).hostname != "127.0.0.1":
            return self.problem(403, "forbidden", "This toy routes only to 127.0.0.1")
        SYSTEMS[sid] = api.rstrip("/")
        log(f"joined {sid}, routed to {SYSTEMS[sid]}")
        return self.send(202)

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")


def card_url(api):
    """http://127.0.0.1:43279/heart/v1 -> http://127.0.0.1:43279/.well-known/heart-card.json"""
    u = urllib.parse.urlsplit(api)
    return f"{u.scheme}://{u.netloc}/.well-known/heart-card.json"


if __name__ == "__main__":
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Gateway)
    except OSError as e:     # no fallback port: stop with an error that names the port
        sys.exit(f"gateway: cannot bind {PORT}: {e}")
    log(f"one port for every system: http://127.0.0.1:{PORT}  (a teaching toy, not the reference Gateway)")
    server.serve_forever()
