#!/usr/bin/env python3
"""Translate a heart:// address into the HTTPS address it stands for, and optionally fetch it.

HEART Part 4, Section 3.3: heart:// is not a new protocol. It always means HTTPS. The rule: add /heart/v1 before
the path, and use port 43278 if none is given. An address ending at a system name means that system's Card, and
an empty path means the public Card at the well-known address.

  python3 heart_url.py heart://plant-server/systems/pump-station/pulse
  python3 heart_url.py heart://127.0.0.1/pulse --get

With --get it sends one GET and prints the status, the headers every HEART sends, and a short view of the body.
TLS is required on every link except one that never leaves the machine (Part 4, Section 7.1): so to loopback
(127.0.0.0/8, ::1) this tool uses plain HTTP, as the Python template serves it, and to any other host HTTPS.
Standard library only.
"""
import ipaddress, json, sys, urllib.error, urllib.parse, urllib.request

HEART_PORT = 43278          # H-E-A-R-T on a phone keypad
CONNECT_TIMEOUT = 3         # seconds: the connect timeout Part 4 recommends


def translate(address):
    """heart://host[:port]/path  ->  https://host:port/heart/v1/path (or the well-known Card)."""
    u = urllib.parse.urlsplit(address)
    if u.scheme != "heart" or not u.hostname:
        sys.exit("Give a heart:// address, for example heart://plant-server/systems/pump-station/pulse")
    host = f"[{u.hostname}]" if ":" in u.hostname else u.hostname
    port = u.port or HEART_PORT                       # the port in the address, otherwise 43278
    path = u.path.rstrip("/")
    if not path:                                      # empty path: the public Card, no login needed
        path = "/.well-known/heart-card.json"
    else:
        parts = path.strip("/").split("/")
        if len(parts) == 2 and parts[0] == "systems":  # ends at a system name: that system's Card
            path += "/card"
        path = "/heart/v1" + path                     # /heart/v1 goes in front of the path
    return host, port, path, u.hostname


def is_loopback(name):
    if name == "localhost":
        return True
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False


def fetch(url):
    """One GET. Prints the HTTP status, Heart-Version and Content-Type, then the envelope type or the problem."""
    try:
        with urllib.request.urlopen(url, timeout=CONNECT_TIMEOUT) as r:
            status, headers, raw = r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:              # 4xx and 5xx still carry a HEART body
        status, headers, raw = e.code, e.headers, e.read()
    except OSError as e:
        sys.exit(f"Cannot connect: {e}")
    print(f"HTTP {status} · Heart-Version {headers.get('Heart-Version')} · {headers.get('Content-Type')}")
    body = json.loads(raw)
    if "problem" in (headers.get("Content-Type") or ""):     # RFC 9457 problem details: one format for every error
        print(f"problem {body.get('code')}: {body.get('detail')}")
    elif isinstance(body.get("data"), dict):                 # a CloudEvents envelope
        d = body["data"]
        facts = ", ".join(f"{k} {d[k]}" for k in ("status", "sequence") if k in d)
        if "bindings" in d:                                  # a Card: which connections the system offers
            facts = f"bindings {', '.join(d['bindings'])}"
        print(f"{body.get('type')} ({body.get('heartprivacy')})" + (f": {facts}" if facts else ""))


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    host, port, path, name = translate(sys.argv[1])
    print(f"https://{host}:{port}{path}")
    if "--get" in sys.argv[2:]:
        if is_loopback(name):
            # The one exception to TLS: a link that never leaves this machine.
            print("loopback: plain HTTP allowed, fetching with http://")
            fetch(f"http://{host}:{port}{path}")
        else:
            fetch(f"https://{host}:{port}{path}")


if __name__ == "__main__":
    main()
