#!/usr/bin/env python3
"""End-to-end test of the brain switch (API Standard 7.4; HEART Command Center 1.0; Lease / Cut / Lift).

The real heartd gets its brain from the real Command Center code (heart-monitor, run locally on Node with an
in-memory database, `node heart-monitor/test/serve.mjs <port>`), which asks a mock model provider. heartd's
renewals pass through a small recording proxy, so the tests can read what was said. The pump station is registered
on the Command Center like any monitored device; its `[brain.keys]` (lease, cut, lift, answer, decision) are the
keys of the Command Center's hello reply. Its owner gives it a brain, enrols a passkey, and then:
  1. heartd renews a lease that echoes its fresh nonce and cut epoch, signed with the pinned lease key;
  2. a question is answered with the Command Center's signed answer (the answer key); no model key on the device;
  3. the owner cuts on the Command Center: heartd hears the Cut at its next renewal, reports it back in every renewal,
     and gets no lease and no answer while it stands;
  4. the owner lifts it there with a passkey: the Lift arrives in the renewal reply and waits (pendingLifts), since
     the pump station is physical; the owner approves POST /heart/v1/brain/lift with a passkey, and the lease is back;
  5. a Lift signed with another key, or a Lift used before, is refused by the device; without a root the Command
     Center's second cut within 30 days is refused by the device (409), and the Command Center keeps it brainless by
     withholding leases until the owner lifts it there;
  6. a cut the device heard by itself (POST /brain/signal, from a cut authority it pinned) is reported, and the
     Command Center sends no lease under it;
  7. moving to a second real Command Center is the owner's, in person: brainless (moving) until the new one's Lift,
     approved by the owner; the old pin stays until the new Command Center's first lease;
  8. with every Command Center gone, heartd is brainless by itself when the lease runs out.

Usage: python conformance/brain.py [path/to/heartd]
Needs: node, and the heartpaper folder beside heart-core-rs (for heart-monitor).
"""
import base64, hashlib, http.server, json, os, re, secrets, subprocess, sys, threading, time, urllib.parse, urllib.request, uuid
sys.argv = sys.argv[:2]
import run  # noqa: E402  shared helpers: tokens, clients, daemons, schemas
from run import EXTRA, TMP, Client, Daemon, test, until, valid, wait_port, results, confirm  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey  # noqa: E402
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat  # noqa: E402

MONITOR = run.ROOT.parent / "heart-monitor"
CC_PORT, PROVIDER_PORT, PROXY_PORT, CC2_PORT, PORT = 18790, 18791, 18796, 18797, EXTRA + 30
MODEL = {"id": "example/large", "version": "2026-10-01"}
OP = run.OP
# Lifts wait out the cooling-off of API Standard 7.4 rule 13.1: heartd runs under libfaketime, its clocks moved on.
run.STEP_CLOCKS[0] = True
LEASE_SEC = 30
JOBS = ("lease", "cut", "lift", "answer", "decision")
# The Command Center's people (Section 6.4): the first operator enrols with the deployment's setup code, the others
# with an invite from that operator.
OPERATORS, HOLDERS = ["op@example.com"], []
SETUP_CODE = "conformance-setup-code-" + secrets.token_urlsafe(16)
OPERATOR_SITES = {}


def b64d(s):
    return __import__("base64").urlsafe_b64decode(s + "=" * (-len(s) % 4))


def signed(kind, obj):
    """Wire contract Section 1: "HEART-v1/<type>", a zero byte, RFC 8785 JSON."""
    return b"HEART-v1/" + kind.encode() + b"\0" + run.jcs(obj).encode()


def verifies(kind, obj, sig, key):
    try:
        Ed25519PublicKey.from_public_bytes(b64d(key)).verify(b64d(sig), signed(kind, obj))
        return True
    except Exception:
        return False


def pub_of(k):
    return run.b64(k.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))


def iso(t=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() if t is None else t))


class Provider(http.server.BaseHTTPRequestHandler):
    """The upstream Reasoning Gateway: it holds the model keys, never the device."""
    calls = []

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Provider.calls.append(req)
        out = json.dumps({"id": "5f0c5f0e-8d1a-4a43-9a43-0d3c1e6f2a10", "status": "completed",
                          "text": "The pump is running normally; the pressure is steady.",
                          "model": {"reasoning": "cloud", "provider": "mock", "model": MODEL["id"]},
                          "usage": {"inputTokens": 10, "outputTokens": 9}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


def cbor(v):
    """The little CBOR (RFC 8949) a WebAuthn authenticator writes."""
    def head(mt, n):
        if n < 24:
            return bytes([(mt << 5) | n])
        for ai, size in ((24, 1), (25, 2), (26, 4)):
            if n < 256 ** size:
                return bytes([(mt << 5) | ai]) + n.to_bytes(size, "big")
        raise ValueError(n)
    if isinstance(v, int):
        return head(0, v) if v >= 0 else head(1, -1 - v)
    if isinstance(v, str):
        return head(3, len(v.encode())) + v.encode()
    if isinstance(v, bytes):
        return head(2, len(v)) + v
    if isinstance(v, list):
        return head(4, len(v)) + b"".join(cbor(x) for x in v)
    if isinstance(v, dict):
        return head(5, len(v)) + b"".join(cbor(k) + cbor(x) for k, x in v.items())
    raise TypeError(v)


def attestation_ca():
    """A hardware-key maker for the tests: a P-256 root CA and an attestation leaf under it (WebAuthn Level 3,
    Section 8.2.1: version 3, OU "Authenticator Attestation", not a CA, the AAGUID extension). Returns
    (root DER, leaf DER, leaf key, AAGUID)."""
    import datetime
    from cryptography import x509
    from cryptography.x509.oid import NameOID
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    now = datetime.datetime.now(datetime.timezone.utc)
    root_key, leaf_key, aaguid = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1()), secrets.token_bytes(16)
    root_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Conformance Key Maker Root CA"), x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Example Keys")])
    root = (x509.CertificateBuilder().subject_name(root_name).issuer_name(root_name).public_key(root_key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(root_key, hashes.SHA256()))
    leaf_name = x509.Name([x509.NameAttribute(NameOID.COUNTRY_NAME, "US"), x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Example Keys"),
                           x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, "Authenticator Attestation"),
                           x509.NameAttribute(NameOID.COMMON_NAME, "Example Key Attestation")])
    leaf = (x509.CertificateBuilder().subject_name(leaf_name).issuer_name(root_name).public_key(leaf_key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.UnrecognizedExtension(x509.ObjectIdentifier("1.3.6.1.4.1.45724.1.1.4"), b"\x04\x10" + aaguid), critical=False)
            .sign(root_key, hashes.SHA256()))
    return root.public_bytes(Encoding.DER), leaf.public_bytes(Encoding.DER), leaf_key, aaguid


ATT_ROOT, ATT_LEAF, ATT_KEY, ATT_AAGUID = attestation_ca()


class Passkey:
    """A software passkey (EdDSA) with user verification, for the Command Center's approvals (Section 6.4)."""

    def __init__(self, base):
        self.key, self.cred, self.counter = Ed25519PrivateKey.generate(), secrets.token_bytes(16), 0
        u = urllib.parse.urlparse(base)
        self.origin, self.rp = f"{u.scheme}://{u.netloc}", hashlib.sha256(u.hostname.encode()).digest()

    def _client(self, kind, challenge):
        return json.dumps({"type": kind, "challenge": challenge, "origin": self.origin, "crossOrigin": False}).encode()

    def create(self, options):
        """A registration with a packed attestation by the test key maker (an attested hardware key)."""
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        cose = cbor({1: 1, 3: -8, -1: 6, -2: self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)})
        ad = self.rp + bytes([0x45]) + bytes(4) + ATT_AAGUID + len(self.cred).to_bytes(2, "big") + self.cred + cose
        cd = self._client("webauthn.create", options["publicKey"]["challenge"])
        sig = ATT_KEY.sign(ad + hashlib.sha256(cd).digest(), ec.ECDSA(hashes.SHA256()))
        att = cbor({"fmt": "packed", "attStmt": {"alg": -7, "sig": sig, "x5c": [ATT_LEAF]}, "authData": ad})
        return {"id": run.b64(self.cred), "response": {"clientDataJSON": run.b64(cd), "attestationObject": run.b64(att)}}

    def get(self, options):
        self.counter += 1
        ad = self.rp + bytes([0x05]) + self.counter.to_bytes(4, "big")
        cd = self._client("webauthn.get", options["publicKey"]["challenge"])
        return {"id": run.b64(self.cred), "response": {"clientDataJSON": run.b64(cd), "authenticatorData": run.b64(ad),
                                                       "signature": run.b64(self.key.sign(ad + hashlib.sha256(cd).digest()))}}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class Site:
    """A person's browser on a Command Center: forms from the same site, a session cookie, a passkey."""

    def __init__(self, base):
        self.base, self.cookie, self.passkey = base, None, None

    def post(self, path, form=None, body=None, headers=None):
        h = {"Origin": self.base, **(headers or {})}
        if self.cookie:
            h["Cookie"] = self.cookie
        if body is not None:
            data, h["Content-Type"] = json.dumps(body).encode(), "application/json"
        else:
            data, h["Content-Type"] = urllib.parse.urlencode(form or {}, doseq=True).encode(), "application/x-www-form-urlencoded"
        return self._open(urllib.request.Request(self.base + path, data=data, method="POST", headers=h))

    def get(self, path):
        return self._open(urllib.request.Request(self.base + path, headers={"Cookie": self.cookie} if self.cookie else {}))

    @staticmethod
    def _open(req):
        try:
            with urllib.request.build_opener(NoRedirect).open(req, timeout=15) as r:
                return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read().decode()

    def jpost(self, path, body):
        s, _h, text = self.post(path, body=body)
        try:
            return s, json.loads(text)
        except ValueError:
            return s, {"text": text}

    def code(self, email):
        with urllib.request.urlopen(self.base + "/__test/outbox", timeout=5) as r:
            mails = [m for m in json.loads(r.read()) if m["to"] == email]
        return re.search(r"^ {4}(\d{6})$", mails[-1]["body"], re.M).group(1)

    def login(self, email, passkey=True, device=None):
        """Signs in with an emailed code, then enrols a first passkey (Command Center 1.0, Section 6.4 rule 4): an
        owner with the claim code of a device it claims here (`device`, or a spare one), the first operator with
        the setup code, a later operator or key holder with an invite from the first operator."""
        self.email = email
        self.post("/login", {"email": email})
        s, h, _ = self.post("/login/verify", {"email": email, "code": self.code(email)})
        assert s == 303, s
        self.cookie = h["set-cookie"].split(";")[0]
        if passkey:
            self.enrol(device)
        return self

    def enrol(self, device=None):
        if self.email in OPERATORS + HOLDERS:
            first = OPERATOR_SITES.get(self.base)
            body = {"invite": first.invite(self.email)} if first else {"setupCode": SETUP_CODE}
        else:
            device = device or Device()
            device.claim(self)
            body = {"device": device.id, "code": device.claim_code}
        self.passkey = Passkey(self.base)
        s, o = self.jpost("/commandcenter/passkeys/options", body)
        assert s == 200, o
        s, r = self.jpost("/commandcenter/passkeys", self.passkey.create(o))
        assert s == 201, r
        if self.email in OPERATORS:
            OPERATOR_SITES.setdefault(self.base, self)

    def invite(self, email):
        """An operator's invite for another operator or key holder, confirmed with the operator's passkey."""
        s, first = self.jpost("/commandcenter/invites", {"email": email})
        assert s == 200 and "publicKey" in first, (s, first)
        s, r = self.jpost("/commandcenter/invites", {"email": email, "assertion": self.passkey.get(first)})
        assert s == 201 and r["invite"], (s, r)
        return r["invite"]

    def approve(self, path, body=None):
        """One person's approval: ask (get the challenge), then answer it with the passkey."""
        s, first = self.jpost(path, body or {})
        if s != 200 or "publicKey" not in first:
            return s, first
        return self.jpost(path, {"request": first["request"], "assertion": self.passkey.get(first)})


class Proxy:
    """Forwards heartd's calls to a Command Center and keeps each renewal and its reply."""

    def __init__(self, port, target):
        self.target, self.renewals, self.port = target, [], port
        self.block, self.rewrite = False, None   # block: renewals get 503; rewrite(body, reply) -> reply
        self.rewrite_body = None                 # rewrite_body(body) -> the body sent on, as a host could change it
        self.cut_link = None                     # cut_link(path) -> True: the call is dropped unanswered (link lost)
        self.audits, self.refuse_audits = [], False   # offline audits posted; refuse_audits: answered 403, not sent on
        proxy = self

        class H(http.server.BaseHTTPRequestHandler):
            def _go(self):
                n = int(self.headers.get("Content-Length", 0) or 0)
                data = self.rfile.read(n) if n else None
                if proxy.cut_link and proxy.cut_link(self.path):
                    self.close_connection = True
                    return
                if self.path.endswith("/offline-log") and data:
                    proxy.audits.append({"path": self.path, "body": json.loads(data), "refused": proxy.refuse_audits})
                    if proxy.refuse_audits:
                        out = b'{"title":"refused"}'
                        self.send_response(403)
                        self.send_header("Content-Type", "application/json")
                        self.send_header("Content-Length", str(len(out)))
                        self.end_headers()
                        self.wfile.write(out)
                        return
                h = {k: v for k, v in self.headers.items() if k.lower() in ("authorization", "content-type", "accept")}
                lease = self.path.endswith("/lease") and data
                if lease and proxy.rewrite_body:
                    data = json.dumps(proxy.rewrite_body(json.loads(data))).encode()
                req = urllib.request.Request(proxy.target + self.path, data=data, method=self.command, headers=h)
                try:
                    if lease and proxy.block:
                        raise OSError("blocked")
                    with urllib.request.urlopen(req, timeout=20) as r:
                        status, out = r.status, r.read()
                except urllib.error.HTTPError as e:
                    status, out = e.code, e.read()
                except OSError:
                    status, out = 502, b'{"title":"Command Center gone"}'
                if lease:
                    try:
                        reply = json.loads(out)
                    except ValueError:
                        reply = None
                    if proxy.rewrite and status == 200:
                        reply = proxy.rewrite(json.loads(data), reply)
                        out = json.dumps(reply).encode()
                    proxy.renewals.append({"body": json.loads(data), "status": status, "reply": reply})
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)
            do_GET = do_POST = _go

            def log_message(self, *a):
                pass
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{port}"

    def last(self, pred=lambda r: True):
        return next((r for r in reversed(self.renewals) if pred(r)), None)


def start_cc(port, log_name, extra_env=None):
    """The real Command Center on Node, with its own key per job (HEART_TEST_CC_KEY_*). Returns (process, seeds)."""
    seeds = {j: secrets.token_bytes(32) for j in JOBS}
    env = dict(os.environ, HEART_TEST_CC="1", HEART_TEST_CC_PROVIDER=f"http://127.0.0.1:{PROVIDER_PORT}",
               HEART_TEST_SITE_KEY=run.b64(secrets.token_bytes(32)), HEART_TEST_CC_OPERATORS=",".join(OPERATORS), HEART_TEST_CC_HOLDERS=",".join(HOLDERS), HEART_TEST_CC_SETUP_CODE=SETUP_CODE,
               HEART_TEST_CC_MODELS=json.dumps([{**MODEL, "uses": ["explain", "serve"]}]),
               HEART_TEST_CC_ATTESTATION_ROOTS=json.dumps([{"id": "test", "cert": base64.b64encode(ATT_ROOT).decode()}]),
               **{f"HEART_TEST_CC_KEY_{j.upper()}": run.b64(s) for j, s in seeds.items()})
    env.update(extra_env or {})
    log = open(TMP / log_name, "w")
    p = subprocess.Popen(["node", str(MONITOR / "test" / "serve.mjs"), str(port)], env=env, stdout=log, stderr=log)
    wait_port(port, 20)
    return p, {j: Ed25519PrivateKey.from_private_bytes(s) for j, s in seeds.items()}


def prepare():
    """Once per suite: a TLS certificate for the daemon helpers, the Worker bundle, the mock provider."""
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ed25519", "-nodes", "-keyout", str(TMP / "key.pem"),
                    "-out", str(TMP / "cert.pem"), "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=IP:127.0.0.1,DNS:localhost"], check=True, capture_output=True)
    subprocess.run(["node", str(MONITOR / "tools" / "build-worker.mjs")], check=True, capture_output=True)
    provider = http.server.ThreadingHTTPServer(("127.0.0.1", PROVIDER_PORT), Provider)
    threading.Thread(target=provider.serve_forever, daemon=True).start()
    return provider


class Device:
    """The pump station as a device of a Command Center: an ID, a claim code and a key, made once."""

    def __init__(self, ks_class="KS-0"):
        self.id, self.key, self.ks_class, self.hellos = secrets.token_hex(8), secrets.token_urlsafe(32), ks_class, {}
        # The device's identity key, made here so the hello can name it (identityKey): the Command Center checks the
        # Card and the move record the device signs with it. heartd reads it from identity.key beside its state.
        self.identity_seed = secrets.token_bytes(32)
        self.identity = run.b64(Ed25519PrivateKey.from_private_bytes(self.identity_seed).public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))
        self.claim_code = "".join(secrets.choice("0123456789ABCDEFGHJKMNPQRSTVWXYZ") for _ in range(20))

    def claim(self, owner):
        """hello (which gives the Command Center's keys and states the kill switch class), then registration by its
        owner with the claim code; once per Command Center. Returns the hello reply."""
        if owner.base in self.hellos:
            return self.hellos[owner.base]
        s, _h, body = owner.post(f"/v1/devices/{self.id}/hello", body={
            "claimHash": hashlib.sha256(f"heart-claim:{self.claim_code}".encode()).hexdigest(),
            "keyHash": hashlib.sha256(self.key.encode()).hexdigest(), "template": "heart/embeddedstandard/rust/v1.2611",
            "class": self.ks_class, "identityKey": self.identity})
        assert s in (200, 201), body
        hello = json.loads(body)
        s, _h, body = owner.post("/register", {"id": self.id, "code": self.claim_code, "name": "Pump station"})
        assert s == 303, body[:300]
        self.hellos[owner.base] = hello
        return hello

    def join(self, owner, lease_sec=LEASE_SEC):
        """Claimed by its owner (if not yet), and given a brain."""
        hello = self.claim(owner)
        s, _h, body = owner.post(f"/commandcenter/device/{self.id}/brain",
                                 {"on": "1", "model": f"{MODEL['id']}@{MODEL['version']}", "use": ["explain"], "lease_sec": str(lease_sec)})
        assert s == 200 and "Saved" in body, body[:400]
        return hello


def brain_toml(d, url, dev, keys, extra=""):
    (d.dir / "device.key").write_text(dev.key)
    ident = d.dir / "identity.key"
    if not ident.exists():
        ident.write_text(base64.b64encode(dev.identity_seed).decode())
        ident.chmod(0o600)
    return f'''
[brain]
command_center = "{url}"
device_id = "{dev.id}"
device_key_file = "{d.dir / 'device.key'}"
allow_loopback_http = true
models = [{{id = "{MODEL['id']}"}}]
uses = ["explain", "serve"]
{extra}
[brain.keys]
''' + "".join(f'{j} = "{keys[j]}"\n' for j in JOBS if j in keys)


def brain(c):
    s, m, _r = c.call("GET", "/heart/v1/brain", auth=OP)
    assert s == 200, (s, m)
    valid("brain", m["data"])
    return m["data"]


def owner_lift(c, owner, dev_id, cut_id, wait=LEASE_SEC + 10):
    """The owner's part (7.4 rule 13): the Lift waits at the device; the owner approves it there with a passkey. A
    complete Lift is then held an hour on the device's monotonic clock (rule 13.1): heartd's clocks move an hour on."""
    until(lambda: any(p["cut"] == cut_id for p in brain(c).get("pendingLifts", [])), wait)
    s, _h, body = owner.get(f"/commandcenter/device/{dev_id}/lifts")
    assert s == 200, body[:300]
    wrapper = next(w for w in json.loads(body)["lifts"] if w["lift"]["cut"] == cut_id)
    s, m, _r = confirm(c, c.call("POST", "/heart/v1/brain/lift", wrapper, OP))
    assert s == 200, (s, m)
    if (m["data"].get("result") or {}).get("coolingSec"):
        run.DAEMONS[c.port].skip(3600)
        until(lambda: cut_id not in {x["id"] for x in brain(c)["cuts"]}, 30)
    return wrapper


def main():
    provider = prepare()
    cc, ccseeds = start_cc(CC_PORT, "cc.log")
    CC = f"http://127.0.0.1:{CC_PORT}"
    proxy = Proxy(PROXY_PORT, CC)
    cc2 = d = None
    try:
        dev = Device()
        owner = Site(CC).login("owner@example.com", device=dev)
        hello = dev.join(owner)
        with urllib.request.urlopen(CC + "/cc/v1/keys", timeout=5) as r:
            keys = json.loads(r.read())
        d = Daemon("brain", port=PORT, tls=False)
        (d.dir / "heartd.toml").write_text((d.dir / "heartd.toml").read_text() + brain_toml(d, proxy.url, dev, hello["keys"]))
        # A cut authority pinned on the device for this system only (a radio receiver's key), not the Command Center's.
        radio = Ed25519PrivateKey.generate()
        card_file = d.dir / "card.json"
        card0 = json.loads(card_file.read_text())
        card0.setdefault("brain", {})["cutAuthorities"] = [{"id": "radio", "key": pub_of(radio), "by": "cut-authority"}]
        card_file.write_text(json.dumps(card0))
        d.start(PORT)
        c = Client(PORT, tls=False)
        state = {}

        # Rules: CC-3.2, CC-6.3.1, CC-6.3.2
        @test("Brain: heartd renews a lease that echoes its fresh nonce and cut epoch, signed with the lease key it pinned from the hello reply")
        def _():
            assert hello["keys"] == keys and hello["commandCenter"] == {"url": CC, "keys": keys}, "the hello reply gives GET /cc/v1/keys"
            assert len(set(keys.values())) == 5 and all(pub_of(ccseeds[j]) == keys[j] for j in JOBS), "one key per job"
            b = until(lambda: (lambda x: x if x["state"] == "leased" else None)(brain(c)), 20)
            assert b["lease"]["models"] == [MODEL] and b["lease"]["uses"] == ["explain"], b
            assert b["commandCenter"] == {"url": proxy.url, "keys": hello["keys"]}, b["commandCenter"]
            r = proxy.last(lambda x: x["reply"] and x["reply"].get("lease"))
            lease = r["reply"]["lease"]
            assert lease["lease"]["nonce"] == r["body"]["nonce"] and lease["lease"]["cutEpoch"] == r["body"]["cutEpoch"] == 0, r
            assert verifies("lease", lease["lease"], lease["signature"], keys["lease"]), "typed lease signature"
            assert not verifies("lease", lease["lease"], lease["signature"], keys["cut"]) and not verifies("cut", lease["lease"], lease["signature"], keys["lease"])
            assert len({x["body"]["nonce"] for x in proxy.renewals}) == len(proxy.renewals), "a new nonce for every renewal"
            s, card, _r = c.call("GET", "/heart/v1/card", auth=OP)
            assert "brain" in card["data"]["modules"] and card["data"]["brain"]["commandCenter"]["keys"] == keys
            s, pub, _r = c.call("GET", "/heart/v1/brain")
            assert set(pub["data"]) <= {"state", "why", "cuts"}, "the public view shows only the state"

        @test("Brain: a question is answered with the Command Center's signed answer (the answer key), and no model key is on the device")
        def _():
            s, m, _r = c.call("POST", "/heart/v1/ask", {"question": "Is the pump all right?"}, OP)
            assert s == 200, (s, m)
            assert "pressure is steady" in json.dumps(m), m
            assert Provider.calls, "the provider was asked, by the Command Center"
            assert "[model]" not in (d.dir / "heartd.toml").read_text()
            assert brain(c)["rejectedAnswers"] == 0

        # Rules: CC-3.3
        @test("Brain: the owner cuts on the Command Center; heartd hears the Cut at its next renewal, reports it in every renewal, and gets no lease or answer under it")
        def _():
            s, _h, body = owner.post(f"/commandcenter/device/{dev.id}/cut")
            assert s == 200 and "Cut." in body, body[:300]
            b = until(lambda: (lambda x: x if x["state"] == "brainless" else None)(brain(c)), LEASE_SEC)
            assert b["why"] == "brain-off" and b["cutEpoch"] == 1 and len(b["cuts"]) == 1, b
            cut = b["cuts"][0]
            assert cut["by"] == "command-center" and cut["scope"] == "device:org.example.pump-station", cut
            state["cut"] = cut["id"]
            got = proxy.last(lambda x: x["reply"] and x["reply"].get("cuts"))["reply"]["cuts"][0]
            assert verifies("cut", got["signal"], got["signature"], keys["cut"]) and got["signal"]["type"] == "cut"
            n = len(proxy.renewals)
            until(lambda: len(proxy.renewals) >= n + 2, 20)
            for r in proxy.renewals[n:]:
                assert [x["id"] for x in r["body"]["cuts"]] == [cut["id"]] and r["body"]["cutEpoch"] == 1, r["body"]
                assert "lease" not in r["reply"], "no lease while the cut stands"
            s, p, _r = c.call("GET", "/heart/v1/pulse", auth=OP)
            assert p["data"]["autonomy"].get("limitedBy") in (None, "brain-cut"), p["data"]["autonomy"]
            s, m, _r = c.call("POST", "/heart/v1/ask", {"question": "Is the pump all right?"}, OP)
            assert "pressure is steady" not in json.dumps(m), "no brain answer after the cut"
            # A Lift signed with another key (the cut key), or with an untyped signature, is refused.
            forged = {"type": "lift", "id": str(uuid.uuid4()), "cut": cut["id"], "scope": "device:org.example.pump-station", "epoch": 0,
                      "by": "command-center", "at": iso(), "system": "org.example.pump-station"}
            s, e, _r = c.call("POST", "/heart/v1/brain/lift", {"lift": forged, "signature": run.b64(ccseeds["cut"].sign(signed("lift", forged)))}, OP)
            assert s == 403, (s, e)
            s, e, _r = c.call("POST", "/heart/v1/brain/lift", {"lift": forged, "signature": run.b64(ccseeds["lift"].sign(run.jcs(forged).encode()))}, OP)
            assert s == 403, ("an untyped signature", s, e)
            assert brain(c)["state"] == "brainless"

        @test("Brain: the owner lifts it on the Command Center with a passkey; the Lift arrives at renewal and waits (physical system) until the owner approves POST /brain/lift with a passkey")
        def _():
            s, r = owner.approve(f"/commandcenter/device/{dev.id}/lift", {"cut": state["cut"]})
            assert s == 200 and r["status"] == "done", (s, r)
            until(lambda: brain(c).get("pendingLifts"), LEASE_SEC)
            b = brain(c)
            assert b["state"] == "brainless" and b["pendingLifts"][0]["cut"] == state["cut"], b
            lift = proxy.last(lambda x: x["reply"] and x["reply"].get("lifts"))["reply"]["lifts"][0]
            assert lift["lift"]["by"] == "command-center" and verifies("lift", lift["lift"], lift["signature"], keys["lift"]), lift
            agent = run.token("assistant", "private", run.ALL, kind="ai")
            s, e, _r = c.call("POST", "/heart/v1/brain/lift", lift, agent)
            assert s == 403, ("only a person approves the owner's part", s, e)
            state["lift"] = owner_lift(c, owner, dev.id, state["cut"])
            b = until(lambda: (lambda x: x if x["state"] == "leased" else None)(brain(c)), LEASE_SEC)
            assert b["cuts"] == [] and not b.get("pendingLifts") and b["cutEpoch"] == 1, b

        @test("Brain: a Lift used before is refused; without a root the Command Center's second cut within 30 days is refused by the device (409), and the Command Center keeps it brainless by withholding leases until the owner lifts it")
        def _():
            s, e, _r = c.call("POST", "/heart/v1/brain/lift", dict(state["lift"]), OP)
            assert s in (404, 409), ("a Lift for a cut not in force, or used before", s, e)
            n = len(proxy.renewals)
            s, _h, body = owner.post(f"/commandcenter/device/{dev.id}/cut")
            assert s == 200, body[:300]
            sent = until(lambda: next((w for x in proxy.renewals[n:] if x["reply"] for w in x["reply"].get("cuts", [])), None), LEASE_SEC + 10)
            s, e, _r = c.call("POST", "/heart/v1/brain/signal", sent)
            assert s in (200, 409), (s, e)
            b = until(lambda: (lambda x: x if x["state"] == "brainless" else None)(brain(c)), LEASE_SEC + 10)
            assert b["cuts"] == [], ("the device holds no second cut from the same key within 30 days", b)
            m = len(proxy.renewals)
            until(lambda: len(proxy.renewals) >= m + 2, LEASE_SEC + 10)
            assert all("lease" not in r["reply"] for r in proxy.renewals[m:]), "no lease while the Command Center's cut stands"
            s, r = owner.approve(f"/commandcenter/device/{dev.id}/lift", {"cut": sent["signal"]["id"]})
            assert s == 200 and r["status"] == "done", (s, r)
            until(lambda: brain(c)["state"] == "leased", 2 * LEASE_SEC)

        # Rules: CC-3.3, CC-3.4
        @test("Brain: a cut the device heard by itself is reported at renewal, and the Command Center sends no lease while it stands")
        def _():
            # Signed by the radio's cut authority, pinned on the device (the Command Center's key used its one cut).
            sig = {"type": "cut", "id": str(uuid.uuid4()), "kind": "brain-off", "scope": "device:org.example.pump-station",
                   "system": "org.example.pump-station", "at": iso(), "by": "cut-authority", "reason": "Heard over the radio"}
            s, m, _r = c.call("POST", "/heart/v1/brain/signal", {"signal": sig, "signature": run.b64(radio.sign(signed("cut", sig)))})
            assert s == 200 and brain(c)["state"] == "brainless", (s, m)
            n = len(proxy.renewals)
            until(lambda: len(proxy.renewals) >= n + 2, LEASE_SEC + 10)
            r = proxy.renewals[-1]
            assert sig["id"] in [x["id"] for x in r["body"]["cuts"]] and "lease" not in r["reply"], r
            s, _h, page = owner.get(f"/commandcenter/device/{dev.id}")
            assert sig["id"] in page, "the owner's page shows the cut the device reported"
            # The Command Center did not make it: a cut authority's cut is lifted by that authority's own retraction.
            l = {"type": "lift", "id": str(uuid.uuid4()), "cut": sig["id"], "scope": "device:org.example.pump-station", "epoch": 0,
                 "by": "cut-authority", "at": iso(), "system": "org.example.pump-station"}
            # Its retraction needs the owner's part too, and waits an hour (rule 13.1).
            s, a, _r = c.call("POST", "/heart/v1/brain/lift", {"lift": l, "signature": run.b64(radio.sign(signed("lift", l)))}, OP)
            s, m, _r = confirm(c, (s, a, _r))
            assert s == 200 and m["data"]["result"] == {"coolingSec": 3600}, (s, m)
            d.skip(3600)
            until(lambda: brain(c)["cuts"] == [], 30)
            until(lambda: brain(c)["state"] == "leased", 2 * LEASE_SEC)

        @test("Brain: moving to a second Command Center is the owner's, in person; brainless until its Lift, approved by the owner; the old pin stays until its first lease")
        def _():
            nonlocal cc2
            cc2, _seeds2 = start_cc(CC2_PORT, "cc2.log")
            CC2 = f"http://127.0.0.1:{CC2_PORT}"
            owner2 = Site(CC2).login("owner@example.com", device=dev)
            hello2 = dev.join(owner2)
            body = {"url": CC2, "keys": hello2["keys"], "reason": "Our own Command Center"}
            agent = run.token("assistant", "private", run.ALL, kind="ai")
            assert c.call("PUT", "/heart/v1/brain/command-center", body, agent)[0] == 403
            assert c.call("PUT", "/heart/v1/brain/command-center", {**body, "keys": keys}, OP)[0] == 409, "the keys already pinned"
            s, a, _r = confirm(c, c.call("PUT", "/heart/v1/brain/command-center", body, OP))
            assert s == 200, (s, a)
            b = brain(c)
            assert b["state"] == "brainless" and b["why"] == "moving" and b["commandCenterNext"]["keys"] == hello2["keys"], b
            assert b["commandCenter"]["keys"] == keys, "the old pin stays until the new Command Center leases"
            move = next(x["id"] for x in b["cuts"] if x["by"] == "self" and x["why"] == "moving")
            # The new Command Center hears of the move's cut at the device's first renewal there, and lifts it only
            # with the owner (Command Center 1.0, Section 4.4 rule 7); the Lift then needs the owner at the device too.
            until(lambda: move in owner2.get(f"/commandcenter/device/{dev.id}")[2] or time.sleep(1), LEASE_SEC + 10)
            s, r = owner2.approve(f"/commandcenter/device/{dev.id}/lift", {"cut": move})
            assert s == 200 and r["status"] == "done", (s, r)
            owner_lift(c, owner2, dev.id, move)
            b = until(lambda: (lambda x: x if x["state"] == "leased" else None)(brain(c)), LEASE_SEC + 10)
            assert b["commandCenter"]["keys"] == hello2["keys"] and b["commandCenter"]["url"] == CC2 and "commandCenterNext" not in b, b
            s, card, _r = c.call("GET", "/heart/v1/card", auth=OP)
            assert card["data"]["brain"]["commandCenter"]["keys"] == hello2["keys"]

        # Rules: API-7.4.21, Part6-6.2.6, CC-4.6.8
        @test("Brain: with every Command Center gone, heartd is brainless by itself when the lease runs out")
        def _():
            for p in (cc, cc2):
                if p:
                    p.kill()
                    p.wait()
            b = until(lambda: (lambda x: x if x["state"] == "brainless" else None)(brain(c)), LEASE_SEC + 15)
            assert b["why"] == "lease-expired", b
            s, alerts, _r = c.call("GET", "/heart/v1/arrhythmias", auth=OP)
            assert "ai.lease-expired" in json.dumps(alerts)
    finally:
        if d:
            d.stop()
        for p in (cc, cc2):
            if p and p.poll() is None:
                p.kill()
        provider.shutdown()
        proxy.server.shutdown()
    passed = sum(r["passed"] for r in results)
    (run.ROOT / "conformance" / "brain-results.json").write_text(json.dumps({"passed": passed, "total": len(results), "tests": results}, indent=1) + "\n")
    print(f"\n{passed}/{len(results)} passed")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
