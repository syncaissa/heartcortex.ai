#!/usr/bin/env python3
"""End-to-end test of control authority (API Standard 13.2 rule 24; Part 6, Section 9.2).

The real heartd, with an [authority] section, listens on this machine's network address. Remote operators call it
over the network with key-bound (DPoP) tokens, as they would from a control room; the person at the machine uses
its Unix socket, the local interface. The reclaim button and the link-loss output are local files, as GPIO pins
would be. Then:
  1. nobody may move the machine until someone holds control;
  2. one remote holder, proved by a passkey: everyone else is refused before any approval (P6-AUTH-ONE);
  3. a 0.5 s lease kept alive by renewals holds; when renewals stop, the link-loss policy reaches the controller
     within one lease, the alert is raised, and a late command is refused (P6-AUTH-LEASE);
  4. the person at the machine reclaims at once; the remote holder can no longer renew, move or claim, and a
     reclaim over the network is refused (P6-AUTH-RECLAIM);
  5. the reclaim button on the machine does the same;
  6. a handover goes to exactly the person named.

Usage: python conformance/authority.py [path/to/heartd]
"""
import base64, hashlib, http.client, json, os, socket, ssl, subprocess, sys, time, uuid
sys.argv = sys.argv[:2]
import run  # noqa: E402  shared helpers
from run import EXTRA, TMP, Daemon, test, until, valid, results, presence, digest_for, token, ALL, b64  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat  # noqa: E402

PORT = EXTRA + 32
BEEP = "com.example.robot.beep"


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    finally:
        s.close()


class Remote:
    """A person in a control room: a key-bound token, a DPoP proof on every call (API Standard 8.2)."""

    def __init__(self, host, name, passkey):
        self.host, self.name, self.passkey = host, name, passkey
        self.key = Ed25519PrivateKey.generate()
        self.jwk = {"kty": "OKP", "crv": "Ed25519", "x": b64(self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))}
        jkt = b64(hashlib.sha256(json.dumps(self.jwk, sort_keys=True, separators=(",", ":")).encode()).digest())
        self.token = token(name, "private", ALL, cnf={"jkt": jkt})
        self.ctx = ssl.create_default_context()
        self.ctx.check_hostname, self.ctx.verify_mode = False, ssl.CERT_NONE  # the test certificate names 127.0.0.1

    def call(self, method, path, body=None, headers=None):
        head = b64(json.dumps({"typ": "dpop+jwt", "alg": "EdDSA", "jwk": self.jwk}).encode())
        claims = b64(json.dumps({"htm": method, "htu": f"https://{self.host}:{PORT}{path}", "iat": int(time.time()),
                                 "jti": os.urandom(8).hex(), "ath": b64(hashlib.sha256(self.token.encode()).digest())}).encode())
        h = {"Authorization": f"DPoP {self.token}", "DPoP": f"{head}.{claims}.{b64(self.key.sign(f'{head}.{claims}'.encode()))}"}
        if method == "POST":
            h["Idempotency-Key"] = f"auth-{uuid.uuid4()}"
        h.update(headers or {})
        data = None if body is None else json.dumps(body)
        if data:
            h["Content-Type"] = "application/json"
        conn = http.client.HTTPSConnection(self.host, PORT, context=self.ctx, timeout=10)
        conn.request(method, path, data, h)
        r = conn.getresponse()
        raw = r.read()
        conn.close()
        return r.status, (json.loads(raw) if raw else None)

    def claim(self, lease):
        """A remote claim is destructive: the person proves presence in the same request (6.3 rule 3)."""
        args = {"kind": "remote", "leaseSec": lease}
        aid = str(uuid.uuid4())
        body = dict(args, actionId=aid, presence=presence(digest_for(aid, "POST /heart/v1/authority/claim", args), self.passkey))
        s, m = self.call("POST", "/heart/v1/authority/claim", body)
        view = (m or {}).get("data", {}).get("result") if s == 200 else None
        return s, m, view

    def beep(self, valid=5.0):
        """A command that needs control says until when it is valid (API Standard 6.3 rule 7.3)."""
        h = {} if valid is None else {"Heart-Valid-Until": valid_until_in(valid)}
        return self.call("POST", f"/heart/v1/capabilities/{BEEP}/invoke", {"arguments": {}}, h)


def valid_until_in(seconds):
    """An RFC 3339 time this many seconds from now (whole seconds, as the standard writes them)."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + seconds))


def local(d, method, path, body=None):
    """The person at the machine: the Unix socket is its local interface."""
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(10)
    s.connect(str(d.dir / "heart.sock"))
    data = b"" if body is None else json.dumps(body).encode()
    auth = token("pendant", "private", ALL)
    head = (f"{method} {path} HTTP/1.1\r\nHost: localhost\r\nAuthorization: Bearer {auth}\r\nConnection: close\r\n"
            f"Heart-Valid-Until: {valid_until_in(5)}\r\n"
            f"Idempotency-Key: local-{uuid.uuid4()}\r\nContent-Type: application/json\r\nContent-Length: {len(data)}\r\n\r\n")
    s.sendall(head.encode() + data)
    raw = b""
    while chunk := s.recv(65536):
        raw += chunk
    s.close()
    status = int(raw.split(b" ", 2)[1])
    body = raw.split(b"\r\n\r\n", 1)[1]
    return status, (json.loads(body) if body.strip().startswith(b"{") else None)


def main():
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ed25519", "-nodes", "-keyout", str(TMP / "key.pem"),
                    "-out", str(TMP / "cert.pem"), "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=IP:127.0.0.1,DNS:localhost"], check=True, capture_output=True)
    ip = lan_ip()
    d = Daemon("authority", port=PORT, tls=True, bind="0.0.0.0")
    beeps, losses, outcome, reclaim = (d.dir / n for n in ("beeps.txt", "link-loss.jsonl", "outcome.txt", "reclaim.press"))
    (d.dir / "custom" / "beep.json").write_text(json.dumps({
        "name": BEEP, "kind": "command", "title": "Sound the horn", "description": "Sound the robot's horn once.",
        "inputSchema": {"type": "object", "additionalProperties": False, "properties": {}},
        "risk": "write", "privacy": "internal", "physical": False, "needsAuthority": True, "callers": ["human", "peer", "rule"],
        "native": {"protocol": "process", "request": {"argv": ["sh", "-c", f"echo beep >> {beeps}"]}, "timeoutMs": 2000}}))
    (d.dir / "heartd.toml").write_text((d.dir / "heartd.toml").read_text() + f'''
[authority]
kinds = ["local", "remote", "fleet", "autonomy"]
on_link_loss = {{ remote = "hold", fleet = "stop", autonomy = "return-home" }}
min_lease_sec = 0.5
max_lease_sec = 30
reclaim_file = "{reclaim}"
link_loss_file = "{losses}"
outcome_file = "{outcome}"
''')
    d.start(PORT)
    alice, bob = Remote(ip, "operator", "operator"), Remote(ip, "second-operator", "second-operator")
    count = lambda: len(beeps.read_text().splitlines()) if beeps.exists() else 0  # noqa: E731
    lines = lambda: [json.loads(x) for x in losses.read_text().splitlines()] if losses.exists() else []  # noqa: E731

    def view():
        s, m = alice.call("GET", "/heart/v1/authority")
        assert s == 200 and m["type"] == "heart.authority", (s, m)
        valid("authority", m["data"])
        return m["data"]

    try:
        @test("Authority: the Card offers it, and nobody may move the machine until someone holds control")
        def _():
            s, card = alice.call("GET", "/heart/v1/card")
            assert "authority" in card["data"]["modules"] and card["data"]["authority"]["onLinkLoss"]["remote"] == "hold", card["data"].get("authority")
            assert card["data"]["limits"]["minLeaseSec"] == 0.5
            assert view()["state"] == "free"
            s, e = alice.beep()
            assert s == 409 and e["code"] == "not-control-holder", (s, e)
            assert count() == 0

        @test("Authority: one remote holder, proved by a passkey; everyone else is refused before any approval (P6-AUTH-ONE)")
        def _():
            s, e, _v = alice.claim(5)
            assert s == 200, (s, e)
            v = view()
            assert v["state"] == "held" and v["holder"]["kind"] == "remote" and v["holder"]["principal"] == "operator", v
            assert alice.beep()[0] < 300
            until(lambda: count() == 1, 5)
            s, e = bob.beep()
            assert s == 409 and e["code"] == "not-control-holder", (s, e)
            s, e, _v = bob.claim(5)
            assert s == 409 and e["code"] == "conflict", (s, e)
            s, _ = alice.call("POST", "/heart/v1/authority/release", {"lease": v["holder"]["lease"]})
            assert s == 200 and view()["state"] == "free"
            assert alice.beep()[0] == 409, "after a release the old holder is refused too"
            assert count() == 1

        @test("Authority: a 0.5 s lease kept alive holds; lost, the policy reaches the controller within one lease (P6-AUTH-LEASE)")
        def _():
            s, e, v = alice.claim(0.5)
            assert s == 200, (s, e)
            lease = v["holder"]["lease"]
            for _ in range(15):  # 3 s of renewals every 0.2 s
                time.sleep(0.2)
                s, e = alice.call("POST", "/heart/v1/authority/renew", {"lease": lease})
                assert s == 200, ("renewed in time", s, e)
            assert lines() == [] and view()["state"] == "held"
            stopped = time.monotonic()
            until(lambda: lines(), 3)
            took = time.monotonic() - stopped
            loss = lines()[0]
            assert loss["policy"] == "hold" and loss["kind"] == "remote" and loss["principal"] == "operator", loss
            assert took < 0.5 + 0.2, f"the policy reached the controller {took:.2f} s after the last renewal"
            run.measures["authority_link_loss_s"] = round(took, 3)
            v = view()
            assert v["state"] == "free" and v["lastLoss"]["policy"] == "hold", v
            alerts = alice.call("GET", "/heart/v1/arrhythmias")[1]["items"]
            assert any(a["data"]["code"] == "connectivity.control-lost" for a in alerts)
            outcome.write_text("Held position at aisle 14")
            until(lambda: view()["lastLoss"].get("outcome") == "Held position at aisle 14", 3)
            s, e = alice.beep()
            assert s == 409 and e["code"] == "not-control-holder", "a command delayed in transit is refused"
            s, e = alice.call("POST", "/heart/v1/authority/renew", {"lease": lease})
            assert s == 409, "a late renewal does not bring control back"

        @test("Authority: the person at the machine reclaims at once; remote renew, move, claim and network reclaim are refused (P6-AUTH-RECLAIM)")
        def _():
            s, e, v = alice.claim(30)
            assert s == 200, (s, e)
            before = len(lines())
            s, e = alice.call("POST", "/heart/v1/authority/reclaim", {})
            assert s == 403 and e["code"] == "capability-not-allowed", (s, e)
            s, m = local(d, "POST", "/heart/v1/authority/reclaim", {})
            assert s == 200 and m["data"]["holder"]["kind"] == "local", (s, m)
            assert len(lines()) == before, "a reclaim is not a link loss"
            assert alice.call("POST", "/heart/v1/authority/renew", {"lease": v["holder"]["lease"]})[0] == 409
            assert alice.beep()[0] == 409
            assert alice.claim(5)[0] == 409
            n = count()
            assert local(d, "POST", f"/heart/v1/capabilities/{BEEP}/invoke", {"arguments": {}})[0] < 300
            until(lambda: count() == n + 1, 5)
            assert local(d, "POST", "/heart/v1/authority/release", {})[0] == 200
            assert view()["state"] == "free"

        @test("Authority: the reclaim button on the machine gives control to the person there")
        def _():
            assert alice.claim(30)[0] == 200
            reclaim.write_text("1")
            until(lambda: view().get("holder", {}).get("kind") == "local", 2)
            reclaim.write_text("0")
            assert alice.beep()[0] == 409
            assert local(d, "POST", "/heart/v1/authority/release", {})[0] == 200

        @test("Expiry: a control command must say until when it is valid, and is refused after it (P4-TIME-EXPIRED)")
        def _():
            s, e, v = alice.claim(30)
            assert s == 200, (s, e)
            n = count()
            s, e = alice.beep(valid=None)
            assert s == 400 and e["code"] == "invalid-request", ("no Heart-Valid-Until", s, e)
            s, e = alice.beep(valid=60)
            assert s == 400, ("more than limits.maxValidSec ahead", s, e)
            s, e = alice.beep(valid=-2)
            assert s == 409 and e["code"] == "expired", (s, e)
            assert count() == n, "nothing ran"
            assert alice.call("POST", "/heart/v1/authority/release", {"lease": v["holder"]["lease"]})[0] == 200

        @test("Authority: a handover goes to exactly the person named, and is not a link loss")
        def _():
            s, e, v = alice.claim(30)
            assert s == 200, (s, e)
            before = len(lines())
            s, _ = alice.call("POST", "/heart/v1/authority/handover",
                              {"lease": v["holder"]["lease"], "to": {"kind": "remote", "principal": "second-operator"}, "withinSec": 30})
            assert s == 200 and view()["offer"]["to"]["principal"] == "second-operator"
            s, e, _v = bob.claim(10)
            assert s == 200, (s, e)
            assert view()["holder"]["principal"] == "second-operator" and len(lines()) == before
            assert alice.beep()[0] == 409 and bob.beep()[0] < 300
    finally:
        d.stop()
    passed = sum(r["passed"] for r in results)
    (run.ROOT / "conformance" / "authority-results.json").write_text(
        json.dumps({"passed": passed, "total": len(results), "measures": run.measures, "tests": results}, indent=1) + "\n")
    print(f"\n{passed}/{len(results)} passed")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
