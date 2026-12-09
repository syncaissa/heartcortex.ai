#!/usr/bin/env python3
"""End-to-end tests of the HEART Gateway (API Standard, Section 9.3).

Usage: python conformance/gateway.py [path/to/heartd]
Results go to conformance/gateway-results.json.
"""
import base64, hashlib, http.server, json, os, pathlib, socket, ssl, statistics, subprocess, sys, threading, time, uuid
sys.argv = sys.argv[:2]
import run  # noqa: E402  shared helpers: tokens, clients, daemons, schemas
from run import (HEART, EXTRA, MODBUS, TMP, Client, Daemon, simulator, test, until, valid, wait_port, results, b64, presence)
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

GATEWAY_ID = "org.example.gateway"


def token(*a, aud=GATEWAY_ID, **kw):
    """Tokens here are for the Gateway: callers talk to it, never to hosted systems."""
    return run.token(*a, aud=aud, **kw)


OP = token("operator", "private", run.ALL)
OP2 = token("second-operator", "private", run.ALL)
INTERNAL = token("reader", "internal", "heart.read")
PEER = token("peer-system", "internal", run.ALL, kind="peer")

# Each pushed system has its own identity key, and signs the Card it joins with.
IDENTITIES = {}


def identity(system_id):
    key = IDENTITIES.setdefault(system_id, Ed25519PrivateKey.generate())
    jwk = {"kty": "OKP", "crv": "Ed25519", "x": b64(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))}
    thumb = b64(hashlib.sha256(json.dumps(jwk, sort_keys=True, separators=(",", ":")).encode()).digest())
    return key, jwk, thumb


def sign_card(card, key=None):
    sid = card["data"]["system"]["id"]
    own, jwk, thumb = identity(sid)
    card["data"]["identity"] = {"kid": f"id-{sid}", "thumbprint": thumb}
    key = key or own
    head = b64(json.dumps({"alg": "EdDSA", "kid": f"id-{sid}", "jwk": {
        "kty": "OKP", "crv": "Ed25519", "x": b64(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))}}).encode())
    body = b64(json.dumps(card["data"]).encode())
    card["heartcardjws"] = f"{head}.{body}.{b64(key.sign(f'{head}.{body}'.encode()))}"
    return card


def approve(c, prefix, action, auth=OP2, who="second-operator"):
    digest = c.call("GET", f"{prefix}/actions/{action}", auth=OP)[1]["data"]["digest"]
    return c.call("POST", f"{prefix}/actions/{action}/decision", {"decision": "approve", "presence": presence(digest, who)}, auth)


def gateway_public_key():
    seed = base64.b64decode((TMP / "gateway" / "identity.key").read_text().strip())
    key = Ed25519PrivateKey.from_private_bytes(seed)
    return base64.b64encode(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()

GW = HEART
measures = {}


class Gateway:
    def __init__(self, name="gateway", allow_private=True):
        self.dir = TMP / name
        self.dir.mkdir(exist_ok=True)
        (self.dir / "heartd.toml").write_text(f'''
[gateway]
id = "{GATEWAY_ID}"
instance = "hub-1"
state_file = "gateway-state.json"
socket_dir = "{TMP}"
allowed_origins = ["https://app.example"]
allow_private_routes = {str(allow_private).lower()}
allow_private_sinks = {str(allow_private).lower()}
extra_ca = "{TMP}/cert.pem"
[server]
bind = "127.0.0.1"
port = {GW}
rate_per_sec = 100000
max_connections = 64
tls_cert = "{TMP}/cert.pem"
tls_key = "{TMP}/key.pem"
[auth]
issuer = "test"
public_key = "{run.PUB}"
[presence]
rp_id = "{run.RP_ID}"
origins = ["{run.ORIGIN}"]
[[presence.credentials]]
principal = "operator"
id = "cred-operator"
alg = "ES256"
public_key = "{run.passkey_public('operator')}"
[[presence.credentials]]
principal = "second-operator"
id = "cred-second-operator"
alg = "ES256"
public_key = "{run.passkey_public('second-operator')}"
''')
        self.proc = None

    def start(self):
        self.log = open(self.dir / "log.txt", "ab")
        self.proc = subprocess.Popen([str(run.BIN), "gateway", str(self.dir / "heartd.toml")], stdout=self.log, stderr=self.log)
        wait_port(GW)
        return self

    def kill9(self):
        self.proc.kill()
        self.proc.wait()

    def rss_kb(self):
        return int([l for l in open(f"/proc/{self.proc.pid}/status") if l.startswith("VmRSS")][0].split()[1])


def system(port, name, system_id, alias, socket_on=True, commands=False, gateway_url=None, gateway_key=None):
    d = Daemon(name, port=port)
    card = json.loads((d.dir / "card.json").read_text())
    card["system"]["id"], card["system"]["alias"] = system_id, alias
    (d.dir / "card.json").write_text(json.dumps(card))
    owner = token(f"owner-{alias}", "internal", "heart.send")
    (d.dir / "uplink.token").write_text(owner)
    text = (d.dir / "heartd.toml").read_text()
    if not socket_on:
        text = text.replace('unix_socket = "heart.sock"', "")
    # Trust the Gateway's headers from its own user on the socket, and when
    # signed with its key over the network. Never anyone else's.
    text = text.replace("rate_per_sec = 100000", f"rate_per_sec = 100000\ntrust_gateway_headers = true\n"
                        f"gateway_uid = {os.getuid()}\ngateway_public_key = \"{gateway_key or gateway_public_key()}\"")
    text += f'''
[uplink]
gateway_url = "{gateway_url or f'https://127.0.0.1:{GW}'}"
token_file = "uplink.token"
extra_ca = "{TMP}/cert.pem"
every_sec = 1
'''
    # Behind NAT: pushed, with a command channel to the Gateway (API Standard 9.3).
    if commands:
        text += "commands = true\npoll_wait_sec = 5\n"
    (d.dir / "heartd.toml").write_text(text)
    return d


class Sink(http.server.BaseHTTPRequestHandler):
    """A webhook receiver: answers the CloudEvents handshake and keeps each delivery with its path."""
    received = []

    def log_message(self, *a):
        pass

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("WebHook-Allowed-Origin", "*")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        Sink.received.append((self.path, dict(self.headers), body))
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()


def check_webhook_signature(c, path, headers, body):
    """RFC 9421 over method, target URI and Content-Digest, with a key from the Gateway's JWKS (API Standard 8.1 rule 3)."""
    digest = "sha-256=:" + base64.b64encode(hashlib.sha256(body).digest()).decode() + ":"
    assert headers["Content-Digest"] == digest
    params = headers["Signature-Input"].split("=", 1)[1]
    base = f'"@method": POST\n"@target-uri": https://127.0.0.1:{run.SINK}{path}\n"content-digest": {digest}\n"@signature-params": {params}'
    keyid = params.split('keyid="')[1].split('"')[0]
    x = next(k["x"] for k in c.call("GET", "/.well-known/heart-jwks.json")[1]["keys"] if k["kid"] == keyid)
    Ed25519PublicKey.from_public_bytes(base64.urlsafe_b64decode(x + "=" * (-len(x) % 4))).verify(
        base64.b64decode(headers["Signature"].split(":")[1]), base.encode())


class FakeGateway(http.server.BaseHTTPRequestHandler):
    """Stands in for a Gateway on a pushed system's command channel, to hand
    it commands no real Gateway would send."""
    queue, replies = [], []

    def log_message(self, *a):
        pass

    def answer(self, status, body=None):
        raw = json.dumps(body).encode() if body is not None else b""
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        msg = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        if msg.get("type") == "heart.reply":
            FakeGateway.replies.append(msg["data"])
            return self.answer(202)
        if self.headers.get("Prefer") and FakeGateway.queue:
            cmds = list(FakeGateway.queue)
            FakeGateway.queue.clear()
            return self.answer(200, {"commands": cmds})
        if self.headers.get("Prefer"):
            time.sleep(0.3)
        self.answer(202)


def signed_command(key, system_id, code, iat=None):
    iat = int(time.time()) if iat is None else iat
    cmd = {"id": str(uuid.uuid4()), "system": system_id, "method": "POST", "path": "/heart/v1/arrhythmias", "query": {},
           "body": {"code": code, "severity": "info", "summary": code}, "idempotencyKey": f"report-{code}",
           "caller": {"principal": "operator", "clearance": "private", "scopes": run.ALL.split(), "kind": "human"},
           "iat": iat, "exp": iat + 60}
    cmd["signature"] = b64(key.sign(run.jcs(cmd).encode()))
    return cmd


def fleet_approval_body(key, system_id, targets, args, at, operation="POST /heart/v1/lifecycle/restart"):
    """A fleet approval as a Gateway signs it for one system (API Standard 13.3)."""
    action_id = str(uuid.uuid4())
    fleet = {"command": "f-" + action_id[:8], "operation": operation, "arguments": args, "physical": False,
             "selector": {"systems": targets}, "targets": sorted(targets),
             "rollout": {"batchSize": 1, "maxFailures": 1, "pauseSec": 0}}
    digest = hashlib.sha256(run.jcs(fleet).encode()).hexdigest()
    at_text = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(at))
    signed = run.jcs({"actionId": action_id, "approvedBy": "second-operator", "at": at_text, "fleetDigest": digest,
                      "system": system_id})
    proof = {"fleet": fleet, "system": system_id, "actionId": action_id, "approvedBy": "second-operator", "at": at_text,
             "signature": b64(key.sign(signed.encode()))}
    return dict(args, actionId=action_id, presence={"method": "fleet", "digest": digest, "proof": b64(json.dumps(proof).encode())})


def envelope(kind, source, data, privacy="public", **extra):
    return {"specversion": "1.0", "id": str(uuid.uuid4()), "source": source, "type": kind,
            "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "datacontenttype": "application/json",
            "heartversion": "1.0", "heartprivacy": privacy, "data": data, **extra}


def pitch_card(system_id="org.example.pitch-lab", alias="pitch-lab", endpoints=None):
    data = {"system": {"id": system_id, "name": "Pitch Lab", "version": "1.2.0", "alias": alias},
            "featureSet": "connected", "bindings": ["http-push"], "pulse": {"intervalSec": 1},
            "shares": {"pulse": "public", "rhythm": "internal"}}
    if endpoints:
        data["endpoints"] = endpoints
    return sign_card(envelope("heart.card", f"/heart/{system_id}", data))


def pitch_pulse(system_id="org.example.pitch-lab", seq=1):
    return envelope("heart.pulse", f"/heart/{system_id}/browser-7f2c", {
        "system": {"id": system_id, "name": "Pitch Lab", "version": "1.2.0", "instance": "browser-7f2c"},
        "status": "healthy", "sequence": seq, "intervalSec": 1,
        "ai": {"reasoning": "cloud", "callsToday": 3}}, privacy="internal")


def main():
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ed25519", "-nodes", "-keyout", str(TMP / "key.pem"),
                    "-out", str(TMP / "cert.pem"), "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=IP:127.0.0.1,DNS:localhost",
                    "-addext", "basicConstraints=critical,CA:FALSE"], check=True, capture_output=True)
    sim = simulator.start(MODBUS)
    gw = Gateway().start()
    c = Client(GW)
    sink = http.server.ThreadingHTTPServer(("127.0.0.1", run.SINK), Sink)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(TMP / "cert.pem", TMP / "key.pem")
    sink.socket = ctx.wrap_socket(sink.socket, server_side=True)
    threading.Thread(target=sink.serve_forever, daemon=True).start()
    pump = system(EXTRA + 10, "pump", "org.example.pump-station", "pump-station").start(EXTRA + 10)
    tcp_sys = system(EXTRA + 11, "pump-tls", "org.example.pump-two", "pump-two", socket_on=False).start(EXTRA + 11)
    # Behind NAT: it only connects outward, and holds a command channel.
    pushed = system(EXTRA + 12, "pump-push", "org.example.pump-three", "pump-three", socket_on=False, commands=True).start(EXTRA + 12)
    pitch_owner = token("pitch-owner", "internal", "heart.send")

    @test("Gateway is itself a HEART system")
    def _():
        s, card, _r = c.call("GET", "/.well-known/heart-card.json")
        assert card["data"]["system"]["id"] == "org.example.gateway" and card["heartprivacy"] == "public"
        assert c.call("GET", "/heart/v1/pulse")[1]["type"] == "heart.pulse"
        assert c.call("GET", "/heart/v1/logs")[0] == 501

    @test("Systems join by sending their Card, and are listed")
    def _():
        until(lambda: len(c.call("GET", "/heart/v1/systems")[1]["items"]) >= 2, 15)
        items = c.call("GET", "/heart/v1/systems")[1]["items"]
        for item in items:
            valid("envelope", item)
            assert "socket" not in item["data"].get("endpoints", {}), "socket path leaked in public list"

    @test("Routed over a Unix socket: each caller gets their own view")
    def _():
        s, p, _r = c.call("GET", "/heart/v1/systems/pump-station/pulse")
        assert s == 200 and "ai" not in p["data"] and p["heartprivacy"] == "public", p
        s, p, _r = c.call("GET", "/heart/v1/systems/org.example.pump-station/pulse", auth=INTERNAL)
        assert s == 200 and p["data"]["ai"], p

    @test("Routed: a device command through the Gateway reaches the device")
    def _():
        n = len(sim.state.writes)
        s, a, _r = c.call("POST", "/heart/v1/systems/pump-station/capabilities/com.acme.pump.set_flow/invoke",
                          {"arguments": {"litresPerMin": 33}}, OP, {"Idempotency-Key": "gw-1"})
        assert s == 202 and len(sim.state.writes) == n, "a physical action waits for proof of presence"
        # The operator may not approve their own request: a second person does.
        s, e, _r = approve(c, "/heart/v1/systems/pump-station", a["data"]["id"], OP, "operator")
        assert s == 403, (s, e)
        s, a, _r = approve(c, "/heart/v1/systems/pump-station", a["data"]["id"])
        assert s == 200 and a["data"]["status"] == "succeeded", a
        assert sim.state.writes[-1] == (20, 33) and len(sim.state.writes) == n + 1

    @test("Routed: approval flow works, with Locations rewritten to the Gateway")
    def _():
        s, b, _r = c.call("POST", "/heart/v1/systems/pump-station/serve", {"text": "Set the pump flow to 21 litres per minute"}, OP)
        assert b["outcome"] == "pending-approval", b
        s, a, r = approve(c, "/heart/v1/systems/pump-station", b["actionId"])
        assert s == 200 and a["data"]["status"] == "succeeded", a
        assert sim.state.writes[-1] == (20, 21)
        s, _a, r = c.call("POST", "/heart/v1/systems/pump-station/capabilities/com.acme.pump.set_flow/invoke",
                          {"arguments": {"litresPerMin": 9}}, PEER, {"Idempotency-Key": "gw-2"})
        assert s == 403

    @test("Spoofed caller headers are ignored, at the Gateway and at the system")
    def _():
        fake = {"Heart-Principal": "root", "Heart-Clearance": "private", "Heart-Scopes": "heart.invoke", "Heart-Caller": "human"}
        s, p, _r = c.call("GET", "/heart/v1/systems/pump-station/pulse", headers=fake)
        assert "ai" not in p["data"], "Gateway trusted a client's headers"
        s, p, _r = Client(EXTRA + 10).call("GET", "/heart/v1/pulse", headers=fake)
        assert "ai" not in p["data"], "system trusted headers over TCP"

    @test("Routed over TLS: the Gateway signs the caller's identity and never passes on the token")
    def _():
        until(lambda: c.call("GET", "/heart/v1/systems/pump-two/pulse")[0] == 200, 10)
        assert "ai" not in c.call("GET", "/heart/v1/systems/pump-two/pulse")[1]["data"]
        assert c.call("GET", "/heart/v1/systems/pump-two/pulse", auth=INTERNAL)[1]["data"]["ai"]
        assert c.call("GET", "/heart/v1/systems/pump-two/rhythm")[0] == 403

    @test("P4-GATEWAY-HEADER-AGE (HC 4.9.4(1)): a correctly signed set of caller headers more than 60 s old is refused with 401")
    def _():
        seed = base64.b64decode((TMP / "gateway" / "identity.key").read_text().strip())
        key = Ed25519PrivateKey.from_private_bytes(seed)
        port = EXTRA + 11
        path = "/heart/v1/pulse"
        caller = {"Heart-Principal": "reader", "Heart-Clearance": "internal", "Heart-Scopes": "heart.read",
                  "Heart-Caller": "human"}

        def signed(created, label="heart", uri=f"https://127.0.0.1:{port}{path}"):
            params = ('("@method" "@target-uri" "heart-principal" "heart-clearance" "heart-scopes" "heart-caller")'
                      f';created={created};keyid="gw";alg="ed25519"')
            base = f'"@method": GET\n"@target-uri": {uri}\n'
            base += "".join(f'"{k.lower()}": {v}\n' for k, v in caller.items())
            base += f'"@signature-params": {params}'
            sig = base64.b64encode(key.sign(base.encode())).decode()
            return dict(caller, **{"Signature-Input": f"{label}={params}", "Signature": f"{label}=:{sig}:"})

        system_client = Client(port)
        now = int(time.time())
        s, p, _r = system_client.call("GET", path, headers=signed(now))
        assert s == 200 and p["data"]["ai"], "a fresh signed set is the caller"
        s, p, _r = system_client.call("GET", path, headers=signed(now - 61))
        assert s == 401 and p["code"] == "unauthenticated", (s, p)
        s, p, _r = system_client.call("GET", path, headers=signed(now - 3600))
        assert s == 401 and p["code"] == "unauthenticated", (s, p)
        s, p, _r = system_client.call("GET", path, headers=signed(now, uri=f"https://127.0.0.1:{port}/heart/v1/rhythm"))
        assert s == 401, "signed for another target URI"
        # Not labelled `heart`: no Gateway signature, so the headers do not count.
        s, p, _r = system_client.call("GET", path, headers=signed(now, label="sig1"))
        assert s == 200 and "ai" not in p["data"], p

    @test("Pushed: a browser-style system is served from what it sent")
    def _():
        assert c.call("POST", "/heart/v1/inbox", pitch_card(), pitch_owner)[0] == 202
        assert c.call("POST", "/heart/v1/inbox", pitch_pulse(), pitch_owner)[0] == 202
        event = envelope("heart.rhythm", "/heart/org.example.pitch-lab/browser-7f2c",
                         {"sequence": 1, "name": "analysis.completed", "category": "domain", "severity": "info", "summary": "42 notes"}, "internal")
        assert c.call("POST", "/heart/v1/inbox", event, pitch_owner)[0] == 202
        s, p, _r = c.call("GET", "/heart/v1/systems/pitch-lab/pulse")
        assert s == 200 and set(p["data"]) == {"system", "status", "sequence", "intervalSec"}, p
        s, p, _r = c.call("GET", "/heart/v1/systems/pitch-lab/pulse", auth=INTERNAL)
        assert p["data"]["ai"]["callsToday"] == 3 and p["heartprivacy"] == "internal"
        assert c.call("GET", "/heart/v1/systems/pitch-lab/rhythm")[0] == 403
        assert c.call("GET", "/heart/v1/systems/pitch-lab/rhythm", auth=INTERNAL)[1]["items"][0]["data"]["summary"] == "42 notes"
        assert c.call("POST", "/heart/v1/systems/pitch-lab/ask", {"question": "x"}, OP)[0] == 501
        assert c.call("GET", "/heart/v1/systems/pitch-lab/nonsense")[0] == 404

    @test("Fleet view: every system's alerts newest first as each serves them, and health with counts over all systems")
    def _():
        s, mine, _r = c.call("POST", "/heart/v1/systems/pump-station/arrhythmias", {"code": "sensors.stuck", "severity": "warning",
                             "summary": "Level reading has not moved"}, OP, {"Idempotency-Key": "fleet-view-1"})
        assert s == 200, (s, mine)
        time.sleep(1.1)
        pushed_alert = envelope("heart.arrhythmia", "/heart/org.example.pitch-lab/browser-7f2c", {
            "id": str(uuid.uuid4()), "code": "ai.provider-unavailable", "severity": "error", "status": "open",
            "detectedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "summary": "Model provider down"})
        assert c.call("POST", "/heart/v1/inbox", pushed_alert, pitch_owner)[0] == 202
        s, page, _r = c.call("GET", "/heart/v1/fleet/arrhythmias", auth=INTERNAL)
        assert s == 200, (s, page)
        valid("page", {k: v for k, v in page.items() if k != "unreachable"})
        ids = [i["data"]["id"] for i in page["items"]]
        assert mine["data"]["id"] in ids and pushed_alert["data"]["id"] in ids, ids
        assert ids.index(pushed_alert["data"]["id"]) < ids.index(mine["data"]["id"]), "newest first"
        times = [i["data"]["detectedAt"] for i in page["items"]]
        assert times == sorted(times, reverse=True), times
        own = c.call("GET", "/heart/v1/systems/pump-station/arrhythmias", auth=INTERNAL)[1]["items"]
        theirs = [i for i in page["items"] if i["source"].startswith("/heart/org.example.pump-station")]
        # Each answer is a new envelope (its own id and time); what it carries is the same.
        same = lambda items: {json.dumps([i["source"], i["heartprivacy"], i["data"]], sort_keys=True) for i in items}
        assert same(theirs) == same(own), "as the system serves them"
        s, public, _r = c.call("GET", "/heart/v1/fleet/arrhythmias")
        assert s == 200 and all(i["heartprivacy"] == "public" for i in public["items"]), public
        s, errors, _r = c.call("GET", "/heart/v1/fleet/arrhythmias?minSeverity=error", auth=INTERNAL)
        assert errors["items"] and all(i["data"]["severity"] in ("error", "critical") for i in errors["items"]), errors
        # Paging gives every item once.
        seen, cursor = [], None
        while True:
            s, part, _r = c.call("GET", "/heart/v1/fleet/arrhythmias?limit=1" + (f"&cursor={cursor}" if cursor else ""), auth=INTERNAL)
            seen += [i["data"]["id"] for i in part["items"]]
            cursor = part["nextCursor"]
            if not cursor:
                break
        assert sorted(seen) == sorted(ids), (seen, ids)
        s, health, _r = c.call("GET", "/heart/v1/fleet/health", auth=INTERNAL)
        assert s == 200 and set(health["counts"]) == {"healthy", "degraded", "failing", "unknown"}, health
        systems = c.call("GET", "/heart/v1/systems")[1]["items"]
        assert sum(health["counts"].values()) == len(systems), (health["counts"], len(systems))
        assert all(i["type"] == "heart.pulse" for i in health["items"]) and health["items"], health
        assert isinstance(health["flatlined"], list)
        s, ph, _r = c.call("GET", "/heart/v1/fleet/health")
        assert all(set(i["data"]) <= {"system", "status", "sequence", "intervalSec"} for i in ph["items"]), ph
        s, one, _r = c.call("GET", "/heart/v1/fleet/health?limit=1", auth=INTERNAL)
        assert len(one["items"]) <= 1 and one["nextCursor"] == "1" and sum(one["counts"].values()) == len(systems), one
        c.call("PATCH", f"/heart/v1/systems/pump-station/arrhythmias/{mine['data']['id']}", {"status": "resolved"}, OP)

    @test("Pushed: the Gateway serves its subscriptions, with the handshake, signed deliveries at each subscriber's clearance, pause and removal")
    def _():
        sid, prefix = "org.example.hooked", "/heart/v1/systems/hooked/subscriptions"
        owner = token("hooked-owner", "internal", "heart.send")
        assert c.call("POST", "/heart/v1/inbox", pitch_card(sid, "hooked"), owner)[0] == 202
        public = token("hook-public", "public", "heart.subscribe heart.read")
        internal = token("hook-internal", "internal", "heart.subscribe heart.read")
        hook = lambda path, types: {"sink": f"https://127.0.0.1:{run.SINK}{path}", "types": types}
        assert c.call("POST", prefix, hook("/public", ["heart.pulse"]), INTERNAL)[0] == 403, "needs heart.subscribe"
        assert c.call("POST", prefix, hook("/public", ["heart.pulse"]), public, key=False)[0] == 400, "needs an Idempotency-Key"
        assert c.call("POST", prefix, {"sink": "http://127.0.0.1/x", "types": ["heart.pulse"]}, public)[0] == 400, "https only"
        s, pub, _r = c.call("POST", prefix, hook("/public", ["heart.pulse", "heart.rhythm"]), public, {"Idempotency-Key": "hook-public-1"})
        assert s == 201 and pub["status"] == "pending-validation", (s, pub)
        valid("subscription", pub)
        assert c.call("POST", prefix, hook("/public", ["heart.pulse", "heart.rhythm"]), public, {"Idempotency-Key": "hook-public-1"})[1]["id"] == pub["id"]
        assert c.call("POST", prefix, hook("/other", ["heart.pulse"]), public, {"Idempotency-Key": "hook-public-1"})[0] == 422
        s, inner, _r = c.call("POST", prefix, hook("/internal", ["heart.pulse", "heart.rhythm"]), internal)
        assert s == 201, inner
        for sub, who in ((pub, public), (inner, internal)):
            until(lambda: c.call("GET", f"{prefix}/{sub['id']}", auth=who)[1]["status"] == "active", 15)
        assert [x["id"] for x in c.call("GET", prefix, auth=public)[1]["items"]] == [pub["id"]], "each sees only their own"
        assert c.call("GET", f"{prefix}/{inner['id']}", auth=public)[0] == 404
        Sink.received.clear()
        assert c.call("POST", "/heart/v1/inbox", pitch_pulse(sid), owner)[0] == 202
        event = envelope("heart.rhythm", f"/heart/{sid}/browser-7f2c",
                         {"sequence": 1, "name": "analysis.completed", "category": "domain", "severity": "info", "summary": "7 notes"}, "internal")
        assert c.call("POST", "/heart/v1/inbox", event, owner)[0] == 202
        until(lambda: len(Sink.received) >= 3, 15)
        time.sleep(0.5)
        got = {}
        for path, headers, body in Sink.received:
            check_webhook_signature(c, path, headers, body)
            msg = valid("envelope", json.loads(body))
            got.setdefault(path, []).append(msg)
        assert [m["type"] for m in got["/public"]] == ["heart.pulse"], "no rhythm below its shared level"
        assert got["/public"][0]["heartprivacy"] == "public" and "ai" not in got["/public"][0]["data"], got["/public"]
        assert sorted(m["type"] for m in got["/internal"]) == ["heart.pulse", "heart.rhythm"]
        assert next(m for m in got["/internal"] if m["type"] == "heart.pulse")["data"]["ai"]["callsToday"] == 3
        # Paused: nothing is delivered, and nothing kept for later.
        s, paused, _r = c.call("PATCH", f"{prefix}/{inner['id']}", {"paused": True}, internal)
        assert s == 200 and paused["paused"] is True, (s, paused)
        Sink.received.clear()
        assert c.call("POST", "/heart/v1/inbox", pitch_pulse(sid, seq=2), owner)[0] == 202
        until(lambda: Sink.received, 15)
        time.sleep(1)
        assert [p for p, _h, _b in Sink.received] == ["/public"], Sink.received
        assert c.call("DELETE", f"{prefix}/{inner['id']}", auth=internal)[0] == 204
        assert c.call("GET", prefix, auth=internal)[1]["items"] == []

    @test("Pushed: a subscription change by an AI or a peer waits for a person's approval at the Gateway (P6-GATE; HC 6.2.4(2), HC 14.5.1(2))")
    def _():
        sid, prefix = "org.example.hooked2", "/heart/v1/systems/hooked2/subscriptions"
        owner = token("hooked2-owner", "internal", "heart.send")
        assert c.call("POST", "/heart/v1/inbox", pitch_card(sid, "hooked2"), owner)[0] == 202
        hook = {"sink": f"https://127.0.0.1:{run.SINK}/gated", "types": ["heart.pulse"]}
        for kind in ("ai", "peer"):
            asker = token(f"hook-{kind}", "internal", "heart.subscribe heart.read", kind=kind)
            assert c.call("POST", prefix, {"sink": "http://127.0.0.1/x", "types": ["heart.pulse"]}, asker)[0] == 400, \
                "a request that could never run is refused before anyone is asked"
            s, held, _r = c.call("POST", prefix, hook, asker)
            assert s == 202 and held["data"]["status"] == "awaiting-approval", (kind, s, held)
            assert held["data"]["operation"] == "POST /heart/v1/subscriptions" and held["data"]["risk"] == "write", held
            assert c.call("GET", prefix, auth=asker)[1]["items"] == [], "nothing before approval"
            s, done, _r = approve(c, "/heart/v1", held["data"]["id"])
            assert s == 200 and done["data"]["status"] == "succeeded", (s, done)
            mine = c.call("GET", prefix, auth=asker)[1]["items"]
            assert len(mine) == 1 and mine[0]["sink"].endswith("/gated"), mine
            s, held, _r = c.call("DELETE", f"{prefix}/{mine[0]['id']}", auth=asker)
            assert s == 202, (s, held)
            assert len(c.call("GET", prefix, auth=asker)[1]["items"]) == 1
            assert approve(c, "/heart/v1", held["data"]["id"])[0] == 200
            assert c.call("GET", prefix, auth=asker)[1]["items"] == []

    @test("Advisory C4: a Connected system must sign its Card, and cannot change its key")
    def _():
        owner = token("signer", "internal", "heart.send")
        unsigned = pitch_card("org.example.unsigned", "unsigned")
        del unsigned["heartcardjws"]
        assert c.call("POST", "/heart/v1/inbox", unsigned, owner)[1]["code"] == "signature-required"
        forged = pitch_card("org.example.signed", "signed")
        forged["data"]["system"]["name"] = "Changed after signing"
        assert c.call("POST", "/heart/v1/inbox", forged, owner)[1]["code"] == "signature-invalid"
        assert c.call("POST", "/heart/v1/inbox", pitch_card("org.example.signed", "signed"), owner)[0] == 202
        intruder = Ed25519PrivateKey.generate()
        card = pitch_card("org.example.signed", "signed")
        IDENTITIES["org.example.signed"], real = intruder, IDENTITIES["org.example.signed"]
        card = sign_card(pitch_card("org.example.signed", "signed"))
        IDENTITIES["org.example.signed"] = real
        assert c.call("POST", "/heart/v1/inbox", card, owner)[1]["code"] == "identity-changed"

    @test("Key rotation: a statement signed by the pinned key moves the pin, and nothing else does")
    def _():
        owner = token("rotator", "internal", "heart.send")
        sid = "org.example.rotating"
        assert c.call("POST", "/heart/v1/inbox", pitch_card(sid, "rotating"), owner)[0] == 202
        old, _jwk, old_thumb = identity(sid)
        new = Ed25519PrivateKey.generate()
        IDENTITIES[sid] = new
        _new, new_jwk, new_thumb = identity(sid)

        def statement(signer):
            jwk = {"kty": "OKP", "crv": "Ed25519", "x": b64(signer.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))}
            head = b64(json.dumps({"alg": "EdDSA", "kid": "old", "jwk": jwk, "typ": "heart-key-rotation+jws"}).encode())
            body = b64(json.dumps({"system": sid, "oldThumbprint": old_thumb, "newThumbprint": new_thumb,
                                   "newKey": new_jwk, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}).encode())
            return f"{head}.{body}.{b64(signer.sign(f'{head}.{body}'.encode()))}"
        card = pitch_card(sid, "rotating")
        assert c.call("POST", "/heart/v1/inbox", card, owner)[1]["code"] == "identity-changed", "no statement"
        card["heartkeyrotation"] = statement(Ed25519PrivateKey.generate())
        assert c.call("POST", "/heart/v1/inbox", card, owner)[1]["code"] == "identity-changed", "a stranger's statement"
        card["heartkeyrotation"] = statement(old)
        assert c.call("POST", "/heart/v1/inbox", card, owner)[0] == 202
        assert c.call("POST", "/heart/v1/inbox", pitch_card(sid, "rotating"), owner)[0] == 202, "the new key is pinned"
        IDENTITIES[sid] = old
        assert c.call("POST", "/heart/v1/inbox", pitch_card(sid, "rotating"), owner)[1]["code"] == "identity-changed"

    @test("Advisory C3: tokens for another system are refused at the Gateway")
    def _():
        assert c.call("GET", "/heart/v1/rhythm", auth=token("reader", "internal", "heart.read", aud="org.example.pump-station"))[0] == 401
        assert c.call("GET", "/heart/v1/rhythm", auth=INTERNAL)[0] == 200

    @test("Names belong to their sender: no hijacking of IDs or aliases")
    def _():
        thief = token("thief", "internal", "heart.send")
        assert c.call("POST", "/heart/v1/inbox", pitch_card(), thief)[0] == 409
        assert c.call("POST", "/heart/v1/inbox", pitch_card("org.evil.app", "pitch-lab"), thief)[0] == 409
        assert c.call("POST", "/heart/v1/inbox", pitch_pulse(), thief)[0] == 403
        bad = pitch_card("org.evil.other", "other")
        bad["source"] = "/heart/org.example.pitch-lab"
        assert c.call("POST", "/heart/v1/inbox", bad, thief)[0] in (400, 409)
        assert c.call("POST", "/heart/v1/inbox", pitch_card("org.example.anon", "anon"))[0] == 401

    @test("Routes cannot point outside the socket directory")
    def _():
        owner = token("route-owner", "internal", "heart.send")
        for socket_path in ("/etc/shadow.sock", f"{TMP}/../escape.sock"):
            card = pitch_card("org.example.escape", "escape", {"socket": socket_path})
            card["heartprivacy"] = "internal"
            assert c.call("POST", "/heart/v1/inbox", card, owner)[0] == 403

    @test("Flatline: a silent system is flagged by the Gateway, then cleared")
    def _():
        def flagged():
            items = c.call("GET", "/heart/v1/arrhythmias", auth=INTERNAL)[1]["items"]
            return [i for i in items if i["data"]["code"] == "system.flatline" and i["data"].get("component") == "org.example.pitch-lab"]
        alert = until(flagged, 12)[0]
        assert alert["source"].startswith("/heart/org.example.gateway")
        for i in range(4):
            c.call("POST", "/heart/v1/inbox", pitch_pulse(seq=10 + i), pitch_owner)
            time.sleep(0.3)
        until(lambda: flagged() and flagged()[0]["data"]["status"] == "resolved", 8)

    @test("Flatline by receipt time: a wrong clock changes nothing, a planned silence is not a Flatline, the Pulse is served with Age")
    def _():
        def open_flat():
            items = c.call("GET", "/heart/v1/arrhythmias", auth=INTERNAL)[1]["items"]
            return [i for i in items if i["data"]["code"] == "system.flatline" and i["data"].get("component") == "org.example.pitch-lab"
                    and i["data"]["status"] != "resolved"]
        p = pitch_pulse(seq=20)
        p["data"]["sleepSec"] = 6
        p["time"], p["hearttimesynced"] = "1970-01-01T00:00:00Z", False
        assert c.call("POST", "/heart/v1/inbox", p, pitch_owner)[0] == 202
        s, got, r = c.call("GET", "/heart/v1/systems/pitch-lab/pulse", auth=INTERNAL)
        assert s == 200 and got["data"]["sleepSec"] == 6 and got["hearttimesynced"] is False and got["time"] == p["time"], got
        assert r.getheader("Age") is not None and int(r.getheader("Age")) <= 2, r.getheader("Age")
        time.sleep(4.5)
        assert not open_flat(), "asleep past three intervals: no Flatline, and the 1970 time did not count"
        until(open_flat, 12)
        c.call("POST", "/heart/v1/inbox", pitch_pulse(seq=21), pitch_owner)
        until(lambda: not open_flat(), 8)

    @test("CORS: allowed browser origins only")
    def _():
        raw = c.context.wrap_socket(socket.create_connection(("127.0.0.1", GW)), server_hostname="localhost")
        raw.sendall(b"OPTIONS /heart/v1/inbox HTTP/1.1\r\nHost: x\r\nOrigin: https://app.example\r\n\r\n")
        reply = raw.recv(4096)
        raw.close()
        assert b"204" in reply and b"Access-Control-Allow-Origin: https://app.example" in reply, reply
        raw = c.context.wrap_socket(socket.create_connection(("127.0.0.1", GW)), server_hostname="localhost")
        raw.sendall(b"OPTIONS /heart/v1/inbox HTTP/1.1\r\nHost: x\r\nOrigin: https://evil.example\r\n\r\n")
        assert b"403" in raw.recv(4096)
        raw.close()

    @test("Gateway restart: registrations and ownership survive")
    def _():
        gw.kill9()
        gw.start()
        names = [i["data"]["system"]["id"] for i in c.call("GET", "/heart/v1/systems")[1]["items"]]
        assert "org.example.pitch-lab" in names and "org.example.pump-station" in names
        thief = token("thief", "internal", "heart.send")
        assert c.call("POST", "/heart/v1/inbox", pitch_card(), thief)[0] == 409
        assert c.call("GET", "/heart/v1/systems/pump-station/pulse")[0] == 200

    @test("Gateway outage: systems keep working on their own")
    def _():
        gw.kill9()
        assert Client(EXTRA + 10).call("GET", "/heart/v1/pulse")[1]["data"]["status"]
        time.sleep(1.5)
        gw.start()
        until(lambda: c.call("GET", "/heart/v1/systems/pump-station/pulse")[0] == 200, 10)

    @test("Removing a system needs its owner or a fleet operator")
    def _():
        other = token("someone", "internal", "heart.send")
        assert c.call("DELETE", "/heart/v1/systems/pitch-lab", auth=other)[0] == 403
        assert c.call("DELETE", "/heart/v1/systems/pitch-lab", auth=pitch_owner)[0] == 204
        assert c.call("GET", "/heart/v1/systems/pitch-lab/pulse")[0] == 404

    @test("Fleet: staged, approved in person at the Gateway, paused at its failure limit, resumed only with a new approval, cancelled at once")
    def _():
        owner = token("fleet-owner-2", "internal", "heart.send")
        FOP = token("operator", "private", run.ALL + " heart.fleet")
        ids = []
        for i in range(18):
            sid = f"org.example.zz-fleet-{i:02d}"
            ids.append(sid)
            for msg in (pitch_card(sid, f"zz-fleet-{i:02d}"), pitch_pulse(sid)):
                assert c.call("POST", "/heart/v1/inbox", msg, owner)[0] == 202
        targets = ["org.example.pump-station", "org.example.pump-two"] + ids
        body = {"selector": {"systems": targets},
                "operation": {"method": "POST", "path": "/heart/v1/arrhythmias",
                              "body": {"code": "com.example.fleet-check", "severity": "info", "summary": "fleet check"}},
                "rollout": {"batchSize": 2, "maxFailures": 1, "pauseSec": 0}}
        assert c.call("POST", "/heart/v1/fleet/commands", body, INTERNAL)[0] == 403, "needs heart.fleet"
        s, m, _r = c.call("POST", "/heart/v1/fleet/commands", body, FOP)
        assert s == 202 and m["data"]["status"] == "awaiting-approval" and m["data"]["total"] == 20, m
        fid, action = m["data"]["id"], m["data"]["actionId"]
        get = lambda: c.call("GET", f"/heart/v1/fleet/commands/{fid}", auth=FOP)[1]["data"]
        time.sleep(1.2)
        assert get()["pending"] == 20, "nothing is sent before a person approves"
        assert c.call("POST", f"/heart/v1/actions/{action}/decision", {"decision": "approve"}, OP2)[0] == 403
        assert c.call("POST", f"/heart/v1/actions/{action}/decision", {"decision": "approve"}, PEER)[0] == 403
        s, a, _r = approve(c, "/heart/v1", action)
        assert s == 200 and a["data"]["status"] == "succeeded", a
        until(lambda: get()["status"] == "paused", 20)
        d = get()
        assert d["succeeded"] == 2 and d["failed"] == 2 and d["pausedBy"] == "failure-limit", d
        reached = [x["id"] for x in d["systems"] if x["status"] != "pending"]
        assert reached[:2] == ["org.example.pump-station", "org.example.pump-two"], reached
        # Resuming is deciding to roll out again: held for a person, in person.
        s, m, _r = c.call("POST", f"/heart/v1/fleet/commands/{fid}/resume", {}, FOP)
        assert s == 202 and m["data"]["status"] == "paused" and m["data"]["actionId"] != action, m
        time.sleep(1.2)
        assert get()["failed"] == 2, "nothing moves before the resume is approved"
        s, a, _r = approve(c, "/heart/v1", m["data"]["actionId"])
        assert s == 200, a
        until(lambda: get()["failed"] == 4 and get()["status"] == "paused", 20)
        assert get()["resumedBy"] == "second-operator"
        # Cancelling needs no approval and reaches no further system.
        s, m, _r = c.call("POST", f"/heart/v1/fleet/commands/{fid}/cancel", {}, FOP)
        assert s == 200 and m["data"]["status"] == "cancelled", m
        time.sleep(1.2)
        d = get()
        assert d["status"] == "cancelled" and d["pending"] == 14 and d["failed"] == 4, d
        assert c.call("POST", f"/heart/v1/fleet/commands/{fid}/resume", {}, FOP)[0] == 409
        # A read needs no approval at the Gateway.
        s, m, _r = c.call("POST", "/heart/v1/fleet/commands", {"selector": {"systems": targets[:2]},
                          "operation": {"method": "GET", "path": "/heart/v1/pulse"}, "rollout": {"pauseSec": 0}}, FOP)
        assert s == 202 and m["data"]["status"] == "running", m
        rid = m["data"]["id"]
        until(lambda: c.call("GET", f"/heart/v1/fleet/commands/{rid}", auth=FOP)[1]["data"]["status"] == "succeeded", 20)
        assert len(c.call("GET", "/heart/v1/fleet/commands", auth=FOP)[1]["items"]) == 2

    @test("Pushed behind NAT: a command reaches it through the channel it holds, and passes its own gate")
    def _():
        until(lambda: c.call("GET", "/heart/v1/systems/pump-three/capabilities", auth=OP)[0] == 200, 40)
        card = c.call("GET", "/heart/v1/systems/pump-three/card")[1]["data"]
        assert not card.get("endpoints"), "pushed: its Card names no endpoint"
        s, caps, _r = c.call("GET", "/heart/v1/systems/pump-three/capabilities", auth=OP)
        assert s == 200 and any(x["name"] == "com.acme.pump.set_flow" for x in caps["items"]), caps
        s, a, _r = c.call("POST", "/heart/v1/systems/pump-three/arrhythmias",
                          {"code": "com.example.nat-check", "severity": "info", "summary": "through the channel"}, OP)
        assert s in (200, 201) and a["data"]["code"] == "com.example.nat-check", (s, a)
        direct = run.token("operator", "private", run.ALL, aud="org.example.pump-three")
        items = Client(EXTRA + 12).call("GET", "/heart/v1/arrhythmias", auth=direct)[1]["items"]
        assert any(i["data"]["code"] == "com.example.nat-check" for i in items)
        # A physical command waits for a person on the device, as if it had come in directly.
        s, a, r = c.call("POST", "/heart/v1/systems/pump-three/capabilities/com.acme.pump.set_flow/invoke",
                         {"arguments": {"litresPerMin": 12}}, OP, {"Idempotency-Key": "nat-invoke-1"})
        assert s == 202 and a["data"]["status"] == "awaiting-approval", (s, a)
        assert r.getheader("Location").startswith("/heart/v1/systems/pump-three/"), r.getheader("Location")
        # Scope is the device's to check.
        s, _e, _r = c.call("POST", "/heart/v1/systems/pump-three/capabilities/com.acme.pump.set_flow/invoke",
                           {"arguments": {"litresPerMin": 12}}, INTERNAL, {"Idempotency-Key": "nat-invoke-2"})
        assert s == 403
        # A pushed system with no channel still cannot be commanded.
        owner = token("nochannel-owner", "internal", "heart.send")
        assert c.call("POST", "/heart/v1/inbox", pitch_card("org.example.nochannel", "nochannel"), owner)[0] == 202
        assert c.call("POST", "/heart/v1/systems/nochannel/arrhythmias", {"code": "a.b"}, OP)[0] == 501
        # Subscriptions stay the Gateway's to serve, channel or not (9.3).
        hooks = token("hook-channel", "public", "heart.subscribe")
        s, chan, _r = c.call("GET", "/heart/v1/systems/pump-three/subscriptions", auth=hooks)
        assert s == 200 and chan == {"items": []}, (s, chan)

    @test("Fleet: one approval at the Gateway runs a destructive change on three systems, routed and pushed; forged and stale approvals are refused")
    def _():
        FOP = token("operator", "private", run.ALL + " heart.fleet")
        targets = ["org.example.pump-station", "org.example.pump-two", "org.example.pump-three"]
        until(lambda: c.call("GET", "/heart/v1/systems/pump-three/capabilities", auth=OP)[0] == 200, 40)
        for d in (pump, tcp_sys, pushed):
            (d.dir / "lifecycle.json").unlink(missing_ok=True)
        args = {"mode": "force", "reason": "fleet"}
        body = {"selector": {"systems": targets}, "operation": {"method": "POST", "path": "/heart/v1/lifecycle/restart", "body": args},
                "rollout": {"batchSize": 3, "maxFailures": 1, "pauseSec": 0}}
        s, m, _r = c.call("POST", "/heart/v1/fleet/commands", body, FOP)
        assert s == 202 and m["data"]["status"] == "awaiting-approval", m
        fid, action = m["data"]["id"], m["data"]["actionId"]
        a = c.call("GET", f"/heart/v1/actions/{action}", auth=OP)[1]["data"]
        assert a["arguments"]["targets"] == sorted(targets) and a["digest"] == m["data"]["digest"], a
        assert a["digest"] == hashlib.sha256(run.jcs(a["arguments"]).encode()).hexdigest(), "the fleet digest names every target"
        s, a, _r = approve(c, "/heart/v1", action)
        assert s == 200 and a["data"]["status"] == "succeeded", a
        get = lambda: c.call("GET", f"/heart/v1/fleet/commands/{fid}", auth=FOP)[1]["data"]
        until(lambda: get()["status"] in ("succeeded", "partial", "failed"), 90)
        d = get()
        assert d["failed"] == 0 and d["succeeded"] + d["accepted"] == 3, d
        for x in (pump, tcp_sys, pushed):
            until(lambda: (x.dir / "lifecycle.json").exists(), 15)
        # Each system ran it on the fleet approval: one approval, three systems.
        for port, sid in ((EXTRA + 10, targets[0]), (EXTRA + 12, targets[2])):
            acts = Client(port).call("GET", "/heart/v1/actions?limit=20", auth=run.token("operator", "private", run.ALL, aud=sid))[1]["items"]
            ran = [x["data"] for x in acts if x["data"].get("operation") == "POST /heart/v1/lifecycle/restart"]
            assert ran and ran[0]["decision"]["presenceMethod"] == "fleet" and ran[0]["decision"]["by"] == "second-operator", ran[:1]
        # Approvals the Gateway never made are refused, and nothing runs.
        gw_key = Ed25519PrivateKey.from_private_bytes(base64.b64decode((TMP / "gateway" / "identity.key").read_text().strip()))
        direct = run.token("operator", "private", run.ALL, aud=targets[0])
        (pump.dir / "lifecycle.json").unlink(missing_ok=True)
        for why, sent in (("another key", fleet_approval_body(Ed25519PrivateKey.generate(), targets[0], targets, args, time.time())),
                          ("older than 300 s", fleet_approval_body(gw_key, targets[0], targets, args, time.time() - 400)),
                          ("not a target", fleet_approval_body(gw_key, targets[0], targets[1:], args, time.time())),
                          ("other arguments", dict(fleet_approval_body(gw_key, targets[0], targets, args, time.time()), reason="other"))):
            s, e, _r = Client(EXTRA + 10).call("POST", "/heart/v1/lifecycle/restart", sent, direct)
            assert s == 403 and e["code"] == "presence-invalid", (why, s, e)
        time.sleep(0.5)
        assert not (pump.dir / "lifecycle.json").exists(), "nothing ran"
        # The real Gateway's approval, fresh, for this system: accepted.
        s, a, _r = Client(EXTRA + 10).call("POST", "/heart/v1/lifecycle/restart", fleet_approval_body(gw_key, targets[0], targets, args, time.time()), direct)
        assert s in (200, 202) and a["data"]["decision"]["presenceMethod"] == "fleet", (s, a)

    @test("Command channel: forged, stale, replayed and misdirected commands are dropped unanswered")
    def _():
        fake_key = Ed25519PrivateKey.generate()
        fake_pub = base64.b64encode(fake_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 18555), FakeGateway)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(str(TMP / "cert.pem"), str(TMP / "key.pem"))
        server.socket = ctx.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        sid = "org.example.pump-four"
        dev = system(EXTRA + 14, "pump-fake", sid, "pump-four", socket_on=False, commands=True,
                     gateway_url="https://127.0.0.1:18555", gateway_key=fake_pub).start(EXTRA + 14)
        try:
            good = signed_command(fake_key, sid, "com.example.chan-ok")
            FakeGateway.queue.extend([
                good,
                signed_command(Ed25519PrivateKey.generate(), sid, "com.example.chan-forged"),
                signed_command(fake_key, sid, "com.example.chan-stale", iat=int(time.time()) - 200),
                signed_command(fake_key, "org.example.someone-else", "com.example.chan-other"),
                dict(good),
            ])
            until(lambda: FakeGateway.replies and not FakeGateway.queue, 30)
            time.sleep(2)
            assert [r["command"] for r in FakeGateway.replies] == [good["id"]], FakeGateway.replies
            assert FakeGateway.replies[0]["status"] in (200, 201)
            direct = run.token("operator", "private", run.ALL, aud=sid)
            codes = [i["data"]["code"] for i in Client(EXTRA + 14).call("GET", "/heart/v1/arrhythmias", auth=direct)[1]["items"]]
            assert "com.example.chan-ok" in codes and not any(c_ in codes for c_ in ("com.example.chan-forged", "com.example.chan-stale", "com.example.chan-other")), codes
            events = Client(EXTRA + 14).call("GET", "/heart/v1/rhythm?limit=500", auth=direct)[2].body_bytes.decode()
            assert events.count("security.command.refused") == 4, events.count("security.command.refused")
        finally:
            dev.stop()
            server.shutdown()

    @test("Scale: 2,000 systems behind one port")
    def _():
        owner = token("fleet-owner", "internal", "heart.send")
        before = gw.rss_kb()
        started = time.time()
        errors = []
        def joiner(start):
            cl = Client(GW)
            for i in range(start, start + 500):
                sid = f"org.example.unit{i}"
                for msg in (pitch_card(sid, f"unit{i}"), pitch_pulse(sid)):
                    if cl.call("POST", "/heart/v1/inbox", msg, owner)[0] != 202:
                        errors.append(sid)
        threads = [threading.Thread(target=joiner, args=(k * 500,)) for k in range(4)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        measures["join_messages_per_sec"] = round(4000 / (time.time() - started))
        assert not errors, errors[:3]
        times = []
        for i in range(0, 2000, 7):
            t = time.perf_counter()
            s, p, _r = c.call("GET", f"/heart/v1/systems/unit{i}/pulse")
            times.append((time.perf_counter() - t) * 1000)
            assert s == 200 and p["data"]["system"]["id"] == f"org.example.unit{i}"
        times.sort()
        measures["systems"] = 2000
        measures["pushed_pulse_tls_ms_p50"] = round(statistics.median(times), 2)
        measures["gateway_rss_before_kb"], measures["gateway_rss_2000_kb"] = before, gw.rss_kb()
        page = c.call("GET", "/heart/v1/systems?limit=500")[1]
        assert len(page["items"]) == 500 and page["nextCursor"]

    for d in (pump, tcp_sys, pushed):
        d.stop()
    gw.kill9()
    passed = sum(r["passed"] for r in results)
    out = {"passed": passed, "total": len(results), "measures": measures, "tests": results}
    (run.ROOT / "conformance" / "gateway-results.json").write_text(json.dumps(out, indent=1) + "\n")
    print(f"\n{passed}/{len(results)} passed")
    print(json.dumps(measures, indent=1))
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
