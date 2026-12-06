#!/usr/bin/env python3
"""HEART Hub MQTT bridge: relays hello and reports from an MQTT broker to a HEART Hub over HTTPS.
SPDX-License-Identifier: Apache-2.0

The rules are in specification_heartcortex/Version1/HEART-Monitor-1.0.md, Section 5.6. In short:

  device publishes  heart/v1/hub/{deviceId}/hello    the hello body (Section 3)
                    heart/v1/hub/{deviceId}/report   {"key": <device key>, "report": <light or full report>}
  bridge publishes  heart/v1/hub/{deviceId}/reply    {"to": "hello" | "report", "status": <HTTP status>, "body": <the Hub's answer>}

QoS 1, never retained. The bridge adds nothing and keeps nothing: it posts each message to the Hub and publishes
the answer. Owner requests in that answer are signed by the Hub, and the device checks them as over HTTPS.

Standard library only. It speaks just enough MQTT 3.1.1: CONNECT, SUBSCRIBE, PUBLISH at QoS 0 and 1, PUBACK, PINGREQ.

  python3 heart_mqtt_bridge.py --broker mqtts://bridge:secret@broker.example:8883 --hub https://heartcortex.ai
"""
import argparse, json, re, select, socket, ssl, struct, sys, time, urllib.error, urllib.parse, urllib.request

TOPIC_RE = re.compile(r"^heart/v1/hub/([0-9a-f]{16})/(hello|report)$")
SUBSCRIPTIONS = ["heart/v1/hub/+/hello", "heart/v1/hub/+/report"]
MAX_PAYLOAD = 16384 + 1024          # a 16 KB report, its key and the wrapper around them
CONNECT, CONNACK, PUBLISH, PUBACK, SUBSCRIBE, SUBACK, PINGREQ, PINGRESP, DISCONNECT = 1, 2, 3, 4, 8, 9, 12, 13, 14


# ---------------------------------------------------------------- MQTT 3.1.1 packets

def remaining_length(n):
    out = bytearray()
    while True:
        b, n = n % 128, n // 128
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def utf8(s):
    b = s.encode("utf-8") if isinstance(s, str) else s
    return struct.pack("!H", len(b)) + b


def packet(kind, flags, body):
    return bytes([(kind << 4) | flags]) + remaining_length(len(body)) + body


def connect_packet(client_id, username=None, password=None, keepalive=60):
    flags = 0x02 | (0x80 if username else 0) | (0x40 if password else 0)          # clean session
    body = utf8("MQTT") + bytes([4, flags]) + struct.pack("!H", keepalive) + utf8(client_id)
    if username:
        body += utf8(username)
    if password:
        body += utf8(password)
    return packet(CONNECT, 0, body)


def subscribe_packet(pid, topics, qos=1):
    return packet(SUBSCRIBE, 0x02, struct.pack("!H", pid) + b"".join(utf8(t) + bytes([qos]) for t in topics))


def publish_packet(topic, payload, qos=1, pid=0, retain=False):
    body = utf8(topic) + (struct.pack("!H", pid) if qos else b"") + payload
    return packet(PUBLISH, (qos << 1) | (1 if retain else 0), body)


def parse_publish(flags, body):
    """Returns (topic, qos, packet id, payload)."""
    n = struct.unpack("!H", body[:2])[0]
    topic, rest, qos = body[2:2 + n].decode("utf-8"), body[2 + n:], (flags >> 1) & 3
    if qos:
        return topic, qos, struct.unpack("!H", rest[:2])[0], rest[2:]
    return topic, 0, None, rest


class Mqtt:
    """A small MQTT 3.1.1 client over one socket (plain or TLS)."""

    def __init__(self, sock, keepalive=60):
        self.sock, self.keepalive, self.buf, self.pid, self.last_sent = sock, keepalive, b"", 0, time.monotonic()
        self.pending = []                             # packets that arrived while waiting for an answer

    def send(self, data):
        self.sock.sendall(data)
        self.last_sent = time.monotonic()

    def next_pid(self):
        self.pid = self.pid % 65535 + 1
        return self.pid

    def _fill(self, n, timeout):
        while len(self.buf) < n:
            if timeout is not None and not select.select([self.sock], [], [], timeout)[0]:
                return False
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("the broker closed the connection")
            self.buf += chunk
        return True

    def read(self, timeout=None):
        """One packet as (type, flags, body), or None if nothing arrived within timeout seconds."""
        if not self._fill(2, timeout):
            return None
        mult, length, i = 1, 0, 1
        while True:
            self._fill(i + 1, None)
            b = self.buf[i]
            length += (b & 0x7F) * mult
            mult, i = mult * 128, i + 1
            if not b & 0x80:
                break
            if i > 4:
                raise ValueError("malformed remaining length")
        self._fill(i + length, None)
        head, body, self.buf = self.buf[0], self.buf[i:i + length], self.buf[i + length:]
        return head >> 4, head & 0x0F, body

    def connect(self, client_id, username=None, password=None):
        self.send(connect_packet(client_id, username, password, self.keepalive))
        p = self.read(30)
        if not p or p[0] != CONNACK or len(p[2]) < 2 or p[2][1] != 0:
            raise ConnectionError(f"the broker refused the connection: {p!r}")

    def subscribe(self, topics, qos=1):
        pid = self.next_pid()
        self.send(subscribe_packet(pid, topics, qos))
        while True:                                   # PUBLISH packets may arrive before the SUBACK
            p = self.read(30)
            if p is None:
                raise ConnectionError("no SUBACK")
            if p[0] == SUBACK:
                if any(code == 0x80 for code in p[2][2:]):
                    raise ConnectionError("the broker refused a subscription")
                return
            self.pending.append(p)

    def publish(self, topic, payload, qos=1, retain=False):
        self.send(publish_packet(topic, payload, qos, self.next_pid() if qos else 0, retain))

    def ack(self, pid):
        self.send(packet(PUBACK, 0, struct.pack("!H", pid)))

    def ping_if_due(self):
        if time.monotonic() - self.last_sent > self.keepalive / 2:
            self.send(packet(PINGREQ, 0, b""))


# ---------------------------------------------------------------- the relay

def http_post(url, body, headers, timeout=15):
    """POST to the Hub. Returns (status, body bytes). Any HTTP status is an answer to pass on."""
    req = urllib.request.Request(url, data=body, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def relay(hub, topic, payload, post=http_post):
    """One message from a device. Returns (reply topic, reply payload), or None to drop it (Section 5.6, rule 3)."""
    m = TOPIC_RE.match(topic)
    if not m or len(payload) > MAX_PAYLOAD:
        return None
    device, kind = m.group(1), m.group(2)
    headers = {"Content-Type": "application/json", "User-Agent": "heart-mqtt-bridge/1"}
    if kind == "hello":
        body = payload
    else:
        try:
            msg = json.loads(payload)
        except ValueError:
            return None
        if not isinstance(msg, dict) or not isinstance(msg.get("key"), str) or not 0 < len(msg["key"]) <= 200 or "report" not in msg:
            return None
        headers["Authorization"] = f"Bearer {msg['key']}"
        body = json.dumps(msg["report"], separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    try:
        status, answer = post(f"{hub}/v1/devices/{device}/{kind}", body, headers)
    except OSError as e:                              # the Hub could not be reached: tell the device, keep nothing
        print(f"bridge: {device} {kind}: the Hub could not be reached: {e}", file=sys.stderr)
        status, answer = 503, b"null"
    try:
        answer = json.loads(answer or b"null")
    except ValueError:
        answer = None
    print(f"bridge: {device} {kind} -> {status}", file=sys.stderr)
    return f"heart/v1/hub/{device}/reply", json.dumps({"to": kind, "status": status, "body": answer}, separators=(",", ":")).encode("utf-8")


def handle(client, hub, p, post=http_post):
    """Handles one packet from the broker."""
    kind, flags, body = p
    if kind != PUBLISH:
        return                                        # PUBACK, PINGRESP: nothing to do
    topic, qos, pid, payload = parse_publish(flags, body)
    out = relay(hub, topic, payload, post)
    if out:
        client.publish(out[0], out[1], qos=1, retain=False)
    if qos == 1:
        client.ack(pid)                               # acknowledged once relayed


def open_socket(url):
    u = urllib.parse.urlsplit(url)
    tls = u.scheme == "mqtts"
    sock = socket.create_connection((u.hostname, u.port or (8883 if tls else 1883)), timeout=30)
    if tls:
        sock = ssl.create_default_context().wrap_socket(sock, server_hostname=u.hostname)
    sock.settimeout(None)
    return sock, urllib.parse.unquote(u.username or "") or None, urllib.parse.unquote(u.password or "") or None


def session(client, hub, client_id, user=None, password=None, stop=lambda: False, post=http_post):
    """One connection: subscribe, then relay every message until stop() is true or the connection fails."""
    client.connect(client_id, user, password)
    client.subscribe(SUBSCRIPTIONS, qos=1)
    for p in client.pending:
        handle(client, hub, p, post)
    client.pending = []
    while not stop():
        p = client.read(timeout=1)
        if p:
            handle(client, hub, p, post)
        client.ping_if_due()


def run(broker, hub, client_id="heart-hub-bridge", stop=lambda: False, post=http_post):
    """Relays until stop() is true. Reconnects after a failure, waiting longer each time (up to a minute)."""
    wait = 1
    while not stop():
        try:
            sock, user, password = open_socket(broker)
            print(f"bridge: relaying {broker.split('@')[-1]} to {hub}", file=sys.stderr)
            try:
                session(Mqtt(sock), hub, client_id, user, password, stop, post)
                wait = 1
            finally:
                sock.close()
        except (OSError, ValueError) as e:
            print(f"bridge: {e}; trying again in {wait} s", file=sys.stderr)
            time.sleep(wait)
            wait = min(wait * 2, 60)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description="Relay HEART Hub hello and reports from MQTT to HTTPS (HEART Hub 1.0, Section 5.6).")
    a.add_argument("--broker", required=True, help="mqtt://user:password@host:1883 or mqtts://user:password@host:8883")
    a.add_argument("--hub", default="https://heartcortex.ai", help="the HEART Hub site (default https://heartcortex.ai)")
    a.add_argument("--client-id", default="heart-hub-bridge")
    args = a.parse_args()
    try:
        run(args.broker, args.hub.rstrip("/"), args.client_id)
    except KeyboardInterrupt:
        pass
