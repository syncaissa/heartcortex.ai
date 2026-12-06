#!/usr/bin/env python3
"""Find HEART systems on a local network, or announce one (DNS-SD over mDNS).
Template: heart/embeddedstandard/mdns/v1.2611
SPDX-License-Identifier: Apache-2.0

HEART systems announce the service type _heart._tcp (HEART Part 4, Section 3.4).
This tool uses only the Python standard library.

  heart_mdns.py discover [--wait 2]
      lists every HEART system that answers on the local network
  heart_mdns.py announce --card-url http://127.0.0.1:43278
      announces a running HEART, filling the TXT record from its public Card

Discovery is only a hint. A client must still check the system's certificate
and its signed Card before trusting anything it found (Part 4, Section 7).
"""
import argparse, json, random, socket, struct, sys, time, urllib.request

GROUP, PORT = "224.0.0.251", 5353
SERVICE = "_heart._tcp.local"
PTR, TXT, SRV, A, ANY = 12, 16, 33, 1, 255
FLUSH = 0x8000


# ---------------------------------------------------------------- DNS wire format

def encode_name(name):
    out = b""
    for label in name.rstrip(".").split("."):
        raw = label.encode()
        out += bytes([len(raw)]) + raw
    return out + b"\0"


def decode_name(msg, at):
    labels, jumped, end = [], False, None
    for _ in range(128):
        n = msg[at]
        if n & 0xC0 == 0xC0:                       # compression pointer
            if not jumped:
                end = at + 2
            at, jumped = ((n & 0x3F) << 8) | msg[at + 1], True
            continue
        if n == 0:
            return ".".join(labels), (end if jumped else at + 1)
        labels.append(msg[at + 1:at + 1 + n].decode("utf-8", "replace"))
        at += 1 + n
    raise ValueError("name too long")


def record(name, rtype, data, ttl=120, flush=False):
    return encode_name(name) + struct.pack("!HHIH", rtype, 1 | (FLUSH if flush else 0), ttl, len(data)) + data


def parse(msg):
    """Returns (header, questions, records)."""
    ident, flags, qd, an, ns, ar = struct.unpack("!6H", msg[:12])
    at, questions, records = 12, [], []
    for _ in range(qd):
        name, at = decode_name(msg, at)
        qtype, _qclass = struct.unpack("!HH", msg[at:at + 4])
        questions.append((name.lower(), qtype))
        at += 4
    for _ in range(an + ns + ar):
        name, at = decode_name(msg, at)
        rtype, _rclass, _ttl, length = struct.unpack("!HHIH", msg[at:at + 10])
        at += 10
        rdata_at, rdata = at, msg[at:at + length]
        at += length
        if rtype == PTR:
            value = decode_name(msg, rdata_at)[0]
        elif rtype == SRV:
            value = (struct.unpack("!HHH", rdata[:6])[2], decode_name(msg, rdata_at + 6)[0])
        elif rtype == TXT:
            value, i = {}, 0
            while i < len(rdata):
                n = rdata[i]
                k, _, v = rdata[i + 1:i + 1 + n].decode("utf-8", "replace").partition("=")
                value[k] = v
                i += 1 + n
        elif rtype == A:
            value = socket.inet_ntoa(rdata)
        else:
            value = rdata
        records.append((name, rtype, value))
    return (ident, flags), questions, records


# ---------------------------------------------------------------- discover

def discover(wait=2.0, target=(GROUP, PORT)):
    """One-shot query (RFC 6762, Section 5.1). Responders answer this socket directly."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 1)
    s.settimeout(0.3)
    ident = random.randrange(1, 65535)
    s.sendto(struct.pack("!6H", ident, 0, 1, 0, 0, 0) + encode_name(SERVICE) + struct.pack("!HH", PTR, 1), target)
    found, end = {}, time.time() + wait
    while time.time() < end:
        try:
            msg, sender = s.recvfrom(9000)
        except socket.timeout:
            continue
        try:
            _h, _q, recs = parse(msg)
        except (ValueError, IndexError, struct.error):
            continue
        by = {}
        for name, rtype, value in recs:
            by.setdefault(rtype, []).append((name, value))
        for _n, instance in by.get(PTR, []):
            srv = next((v for n, v in by.get(SRV, []) if n.lower() == instance.lower()), None)
            txt = next((v for n, v in by.get(TXT, []) if n.lower() == instance.lower()), {})
            host = srv[1] if srv else None
            addr = next((v for n, v in by.get(A, []) if host and n.lower() == host.lower()), sender[0])
            port = srv[0] if srv else 43278
            scheme = "https" if txt.get("tls") == "1" else "http"
            found[instance] = {"instance": instance.replace("." + SERVICE, ""), "id": txt.get("id"), "featureSet": txt.get("fs") or txt.get("level"),
                               "template": txt.get("tpl"), "gateway": txt.get("gw") == "1",
                               "card": f"{scheme}://{addr}:{port}{txt.get('path', '/.well-known/heart-card.json')}"}
    s.close()
    return list(found.values())


# ---------------------------------------------------------------- announce

def txt_from_card(card_url):
    """Builds the TXT record from the public Card only: nothing private is ever announced."""
    with urllib.request.urlopen(card_url.rstrip("/") + "/.well-known/heart-card.json", timeout=5) as r:
        data = json.loads(r.read())["data"]
    txt = {"txtvers": "1", "id": data["system"]["id"], "path": "/.well-known/heart-card.json",
           "fs": data.get("featureSet") or data.get("level", "basic"),
           "tls": "1" if card_url.startswith("https") else "0"}
    if data.get("template"):
        txt["tpl"] = data["template"]
    if (data.get("identity") or {}).get("thumbprint"):
        txt["kt"] = data["identity"]["thumbprint"]
    if data["system"].get("id", "").endswith("gateway"):
        txt["gw"] = "1"
    return data["system"]["name"], txt


def announce(name, port, txt, address=None, bind=("", PORT)):
    host = socket.gethostname().split(".")[0] + ".local"
    address = address or socket.gethostbyname(socket.gethostname())
    instance = f"{name.replace('.', '-')}.{SERVICE}"
    txt_bytes = b"".join(bytes([len(e)]) + e for e in (f"{k}={v}".encode()[:255] for k, v in txt.items()))
    answers = [record(SERVICE, PTR, encode_name(instance)),
               record(instance, SRV, struct.pack("!HHH", 0, 0, port) + encode_name(host), flush=True),
               record(instance, TXT, txt_bytes, flush=True),
               record(host, A, socket.inet_aton(address), flush=True)]
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if hasattr(socket, "SO_REUSEPORT"):
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
    s.bind(bind)
    s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, struct.pack("4s4s", socket.inet_aton(GROUP), socket.inet_aton("0.0.0.0")))
    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 1)
    print(json.dumps({"announcing": instance, "port": port, "txt": txt}), file=sys.stderr)

    def packet(ident, question=b""):
        qd = 1 if question else 0
        return struct.pack("!6H", ident, 0x8400, qd, len(answers), 0, 0) + question + b"".join(answers)

    s.sendto(packet(0), (GROUP, PORT))                     # unsolicited announcement at start
    while True:
        msg, sender = s.recvfrom(9000)
        try:
            (ident, flags), questions, _r = parse(msg)
        except (ValueError, IndexError, struct.error):
            continue
        if flags & 0x8000:
            continue                                         # a response, not a query
        wanted = [q for q in questions if q[0] in (SERVICE.lower(), instance.lower()) and q[1] in (PTR, SRV, TXT, ANY)]
        if not wanted:
            continue
        if sender[1] != PORT:                                # one-shot query: answer the asker directly
            s.sendto(packet(ident, encode_name(wanted[0][0]) + struct.pack("!HH", wanted[0][1], 1)), sender)
        else:
            s.sendto(packet(0), (GROUP, PORT))


def main():
    p = argparse.ArgumentParser(description="Find or announce HEART systems on a local network (_heart._tcp).")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("discover")
    d.add_argument("--wait", type=float, default=2.0)
    a = sub.add_parser("announce")
    a.add_argument("--card-url", required=True, help="base URL of the running HEART, such as http://127.0.0.1:43278")
    a.add_argument("--address", help="IPv4 address to announce (default: this host's)")
    args = p.parse_args()
    if args.cmd == "discover":
        print(json.dumps(discover(args.wait), indent=1))
    else:
        host = args.card_url.split("://", 1)[-1].split("/")[0].rsplit(":", 1)[0]
        if host in ("127.0.0.1", "localhost", "::1") and not args.address:
            sys.exit("This HEART listens only on this machine, so announcing it on the network would point others "
                     "at nothing. Announce it once it serves on the network with TLS, or pass --address to test.")
        name, txt = txt_from_card(args.card_url)
        port = int(args.card_url.rstrip("/").rsplit(":", 1)[1]) if args.card_url.count(":") == 2 else 43278
        announce(name, port, txt, args.address)


if __name__ == "__main__":
    main()
