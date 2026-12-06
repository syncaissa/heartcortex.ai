#!/usr/bin/env python3
"""A software passkey (a WebAuthn authenticator with user verification, EdDSA), for tests against the real Command
Center (heart-monitor, HEART_TEST_CC=1), where every lift is approved by a person with a passkey.
Template: heart/embeddedstandard/test-full/v1.2611
SPDX-License-Identifier: Apache-2.0

    pk = Passkey(site_url)
    pk.enroll(cookie, device_id, claim_code)      # an owner's first passkey: presence at a device the person registered
    op.enroll(cookie, setup_code=setup_code())    # the first operator: the setup code (HEART_TEST_CC_SETUP_CODE), once
    code = op.invite(cookie, "kh@example.com")    # later operators and key holders: an invite from an operator...
    kh.enroll(kh_cookie, invite=code)             # ...used once by the invitee
    status, out = pk.approve(cookie, "/commandcenter/device/<id>/lift", {"cut": cut_id})

Operators and key holders must use a hardware key whose attestation chains to a maker's root the Command Center
accepts (CC_ATTESTATION_ROOTS). This module makes a test maker at import (TEST_MAKER: a P-256 root and an
authenticator model's attestation certificate with its AAGUID): start the Command Center with
HEART_TEST_CC_ATTESTATION_ROOTS=attestation_roots(), and an operator's or key holder's enrol() attests with fmt
"packed" (x5c). An owner's passkey stays unattested (fmt "none").

`site(method, path, json_body, cookie)` is any function that POSTs JSON with an Origin header and returns
(status, parsed JSON). Mirrors heart-monitor/test/cc-helpers.mjs (passkey()). Needs the `cryptography` package.
"""
import base64, datetime, hashlib, json, os, urllib.error, urllib.parse, urllib.request

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from cryptography.x509.oid import NameOID


def _attestation_ca(name="Test Keys Inc"):
    """A maker's attestation PKI for tests (WebAuthn Level 3, Section 8.2.1): a P-256 root, and an authenticator model's
    attestation certificate (OU "Authenticator Attestation", not a CA, with its AAGUID in 1.3.6.1.4.1.45724.1.1.4)."""
    now = datetime.datetime.now(datetime.timezone.utc)
    root_key, leaf_key, aaguid = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1()), os.urandom(16)
    root_name = x509.Name([x509.NameAttribute(NameOID.COUNTRY_NAME, "SE"), x509.NameAttribute(NameOID.ORGANIZATION_NAME, name),
                           x509.NameAttribute(NameOID.COMMON_NAME, f"{name} Attestation CA 1")])
    root = (x509.CertificateBuilder().subject_name(root_name).issuer_name(root_name).public_key(root_key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), critical=True)
            .sign(root_key, hashes.SHA256()))
    leaf_name = x509.Name([x509.NameAttribute(NameOID.COUNTRY_NAME, "SE"), x509.NameAttribute(NameOID.ORGANIZATION_NAME, name),
                           x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, "Authenticator Attestation"),
                           x509.NameAttribute(NameOID.COMMON_NAME, f"{name} Key Model 5")])
    leaf = (x509.CertificateBuilder().subject_name(leaf_name).issuer_name(root_name).public_key(leaf_key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.UnrecognizedExtension(x509.ObjectIdentifier("1.3.6.1.4.1.45724.1.1.4"), b"\x04\x10" + aaguid),
                           critical=False)
            .sign(root_key, hashes.SHA256()))
    return {"root": root.public_bytes(Encoding.DER), "leaf": leaf.public_bytes(Encoding.DER), "leaf_key": leaf_key, "aaguid": aaguid}


TEST_MAKER = _attestation_ca()


def attestation_roots():
    """CC_ATTESTATION_ROOTS for the test Command Center: TEST_MAKER's root (pass as HEART_TEST_CC_ATTESTATION_ROOTS)."""
    return json.dumps([{"id": "test", "cert": base64.b64encode(TEST_MAKER["root"]).decode()}])


def _b64u(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _cbor(v):
    def head(mt, n):
        if n < 24:
            return bytes([(mt << 5) | n])
        if n < 256:
            return bytes([(mt << 5) | 24, n])
        if n < 65536:
            return bytes([(mt << 5) | 25]) + n.to_bytes(2, "big")
        return bytes([(mt << 5) | 26]) + n.to_bytes(4, "big")
    if isinstance(v, int):
        return head(0, v) if v >= 0 else head(1, -1 - v)
    if isinstance(v, str):
        b = v.encode()
        return head(3, len(b)) + b
    if isinstance(v, (bytes, bytearray)):
        return head(2, len(v)) + bytes(v)
    if isinstance(v, list):
        return head(4, len(v)) + b"".join(_cbor(x) for x in v)
    if isinstance(v, dict):
        return head(5, len(v)) + b"".join(_cbor(k) + _cbor(x) for k, x in v.items())
    raise TypeError(type(v).__name__)


def json_post(site_url):
    """A JSON POST to the site, sent as a browser on that site would (Origin header, session cookie)."""
    def post(path, body, cookie):
        req = urllib.request.Request(site_url + path, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "Origin": site_url, "Cookie": cookie})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw or b"{}")
            except ValueError:
                return e.code, {"detail": raw.decode(errors="replace")[:300]}
    return post


def setup_code():
    """The Command Center's one-time setup code for the first operator (CC_SETUP_CODE, at least 16 characters), from
    HEART_TEST_CC_SETUP_CODE: the test server passes it on as CC_SETUP_CODE."""
    code = os.environ.get("HEART_TEST_CC_SETUP_CODE", "")
    if len(code) < 16:
        raise SystemExit("HEART_TEST_CC_SETUP_CODE must be set, at least 16 characters, to enrol the first operator")
    return code


class Passkey:
    def __init__(self, site_url):
        self.origin = site_url.rstrip("/")
        self.rp_id = urllib.parse.urlsplit(self.origin).hostname
        self.key = Ed25519PrivateKey.generate()
        self.cred = os.urandom(16)
        self.id = _b64u(self.cred)
        self.counter = 0
        self.post = json_post(self.origin)

    def _client(self, kind, challenge):
        return json.dumps({"type": kind, "challenge": challenge, "origin": self.origin, "crossOrigin": False}).encode()

    def create(self, options, attest=False):
        """A new credential. attest: a hardware key's "packed" attestation by TEST_MAKER (operators and key holders);
        otherwise fmt "none" (an owner)."""
        pub = self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        cose = {1: 1, 3: -8, -1: 6, -2: pub}
        ad = (hashlib.sha256(self.rp_id.encode()).digest() + bytes([0x01 | 0x04 | 0x40]) + (0).to_bytes(4, "big")
              + (TEST_MAKER["aaguid"] if attest else bytes(16)) + len(self.cred).to_bytes(2, "big") + self.cred + _cbor(cose))
        cd = self._client("webauthn.create", options["publicKey"]["challenge"])
        if attest:
            sig = TEST_MAKER["leaf_key"].sign(ad + hashlib.sha256(cd).digest(), ec.ECDSA(hashes.SHA256()))
            att = _cbor({"fmt": "packed", "attStmt": {"alg": -7, "sig": sig, "x5c": [TEST_MAKER["leaf"]]}, "authData": ad})
        else:
            att = _cbor({"fmt": "none", "attStmt": {}, "authData": ad})
        return {"id": self.id, "response": {"clientDataJSON": _b64u(cd), "attestationObject": _b64u(att)}}

    def get(self, options):
        self.counter += 1
        ad = hashlib.sha256(self.rp_id.encode()).digest() + bytes([0x01 | 0x04]) + self.counter.to_bytes(4, "big")
        cd = self._client("webauthn.get", options["publicKey"]["challenge"])
        sig = self.key.sign(ad + hashlib.sha256(cd).digest())
        return {"id": self.id, "response": {"clientDataJSON": _b64u(cd), "authenticatorData": _b64u(ad), "signature": _b64u(sig)}}

    def enroll(self, cookie, device=None, code=None, setup_code=None, invite=None):
        """Registers this passkey to the signed-in person's account, as its first passkey. An owner: presence at a device,
        the ID and claim code of a device that person registered. The first operator: `setup_code`. A later operator or
        a key holder: `invite`, made by an operator (invite()). Operators and key holders never use a claim code."""
        body = {"device": device, "code": code} if device else {"setupCode": setup_code} if setup_code else \
            {"invite": invite} if invite else {}
        s, options = self.post("/commandcenter/passkeys/options", body, cookie)
        assert s == 200, (s, options)
        s, out = self.post("/commandcenter/passkeys", self.create(options, attest=bool(setup_code or invite)), cookie)
        assert s == 201, (s, out)
        self.enrolled = True
        return self

    def invite(self, cookie, email):
        """An operator with this passkey invites an operator or key holder listed at the Command Center. Returns the
        invite code, shown once, to hand over outside email."""
        s, first = self.post("/commandcenter/invites", {"email": email}, cookie)
        assert s == 200 and "publicKey" in first, (s, first)
        s, out = self.post("/commandcenter/invites", {"email": email, "assertion": self.get(first)}, cookie)
        assert s == 201 and out.get("invite"), (s, out)
        return out["invite"]

    def approve(self, cookie, path, body=None):
        """Asks (gets the challenge), then answers with this passkey. Returns (status, JSON) of the last step."""
        s, first = self.post(path, body or {}, cookie)
        if s != 200 or "publicKey" not in first:
            return s, first
        return self.post(path, {"request": first["request"], "assertion": self.get(first)}, cookie)
