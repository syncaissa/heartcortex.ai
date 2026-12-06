#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The root ceremony: FROST(Ed25519, SHA-512), RFC 9591, for the root of authority of a Command Center
(HEART Command Center 1.0, Section 4.2).

Any t of n key holders (default 5 of 9) sign together, in two rounds, and the result is one ordinary Ed25519
signature (RFC 8032) by the group's public key. Fewer than t holders learn nothing about the key and can sign
nothing. The key is made with no dealer: a Pedersen distributed key generation with proofs of knowledge
(Komlo and Goldberg, "FROST", 2020, Figure 1 "KeyGen"). The whole group secret never exists anywhere.

Python standard library only, so that it runs on an offline ceremony machine with nothing installed.

KEY GENERATION (each holder i runs these on their own machine; DIR is the shared folder for public files)
    frost.py dkg round1 --id I [--t 5 --n 9] --ceremony CID --dir DIR --state state-I.enc
        Needs DIR/holders.json, {"type": "frost-holders", "notAfter", "holders": {"1": {"organisation", "jurisdiction",
        "name"}, ...}}, notAfter the root's yearly renewal (at most a year ahead), and one entry per holder: at least three organisations, at least two jurisdictions, no organisation with more than
        3 shares (HEART Command Center 1.0, Section 4.2 rule 2); it is refused otherwise, and the list goes into the
        transcript. Writes DIR/round1-I.json: commitments to a random polynomial of degree t-1, a Schnorr proof of
        knowledge of its constant term, and a one-ceremony Diffie-Hellman key. Secret state is encrypted.
    frost.py dkg round2 --state state-I.enc --dir DIR
        Checks every round-1 package (proof of knowledge; abort naming the participant), then writes
        DIR/round2-I.json: the share f_I(j) for every other holder j, encrypted to j.
    frost.py dkg finalize --state state-I.enc --dir DIR --share-out share-I.enc
        Decrypts the shares sent to I and checks each against its sender's commitments (VSS). On a bad
        share it aborts, names the sender, and writes DIR/complaint-I-against-J.json, which anyone can check.
        Otherwise it writes the encrypted signing share, DIR/group.json and DIR/transcript.json (refusing to
        overwrite a different one), prints the group key and the transcript SHA-256, and erases the state. The share
        and the group expire at holders.json's notAfter, the root's yearly renewal: an expired share signs nothing,
        and a new key generation replaces it (Section 4.5 rule 4).
        All holders must read out the same transcript SHA-256 before the key is used.
    frost.py dkg transcript --dir DIR             rebuild and check the transcript from public files only
    frost.py dkg check-complaint --dir DIR --complaint FILE    who cheated: the accused or the accuser
    frost.py verify-share --share share-I.enc --group DIR/transcript.json (or group.json)
        A holder checks their share against the published commitments.

SIGNING (the root signs objects of type restore, certificate, revoke, key-holder and ceremony)
    frost.py show M.json        the object in plain words (type, scope, cut ID, waiting period, notBefore,
                                notAfter, review digest, every other field) and the SHA-256 of its signed bytes;
                                every date also against this machine's clock ("4 days ago", "in 24 hours"), and
                                for a restore the earliest time its lift can follow
    frost.py message M.json     the signed bytes to stdout: "HEART-v1/<type>", a zero byte, RFC 8785 JCS
    frost.py commit --share share-I.enc --out nonce-I.enc
        Round one: takes the next nonce counter from the share file, writes the secret nonces encrypted,
        and prints the public commitment {"I": {"hiding", "binding", "counter"}}.
    frost.py sign --share share-I.enc --nonce nonce-I.enc --commitments C.json --message M.json --confirm SHA256
        Round two: refuses unless SHA256 is the digest `show` printed, the nonce counter is outstanding in the
        share file and its commitment is the one in C.json; marks the counter used, erases the nonce file,
        prints {"I": z}. A copied nonce file is refused (its counter is no longer outstanding). A restore is
        refused when its `at` is more than 10 minutes from this machine's clock, either way, or when it has a
        wait and its notBefore has already passed: a restore dated back gains nothing on a device, and a holder
        signs only real dates (API Standard 7.4 rule 14).
    A key-holder change ({type: "key-holder", id, action: add or remove, holder: {organisation, jurisdiction, name},
    at, notBefore}) is refused unless notBefore is at least 72 hours after at, and at within 10 minutes of this machine's
    clock (Section 4.5 rule 3).
    frost.py ceremony --kind KIND --transcript FILE --out M.json
        The record of a ceremony, for the log (Section 4.2 rule 8): {type: "ceremony", id, kind, transcript, at}, KIND
        one of key-generation, signing, key-holder-change and test (the yearly test certificate: the key holders' fire
        drill), transcript the SHA-256 of FILE (of a DKG transcript.json, its own sha256). Signed like any root object,
        then posted to POST /cc/v1/root/ceremony.
    Message files are strict JSON (no duplicate keys, no fractions or exponents, no lone surrogates) with strict
    RFC 3339 UTC times.
    frost.py aggregate --group group.json --commitments C.json --shares S.json --message M.json
        Checks every signature share against its signer's public share (aborts naming each bad signer),
        aggregates, checks the result as Ed25519, prints it in base64url.
    C.json is {"<id>": {"hiding": hex, "binding": hex}, ...} for the signers; S.json is {"<id>": hex, ...}.

BATCH: THE NEXT DAY'S CERTIFICATES IN ONE SESSION (the routine root signing session, at least daily)
    A Command Center's signer certificates last 24 hours at most (API Standard 7.4 rule 16), so the holders renew them
    every day. One session signs all of the next day's certificates: each holder commits once, reads one digest, and
    signs once. If no new certificate arrives, devices go brainless when the last one ends: the safe side.
    frost.py batch make --keys K.json --root ROOTKEY [--day YYYY-MM-DD] [--holder NAME] --out B.json
        K.json is {"<job>": "<key>"} or {"<job>": {"key", "scopes"}} for the jobs lease, cut, lift, answer and decision
        (scopes default ["all"]). B.json gets two certificates per job, each of 24 hours, from 00:00 and from 12:00 UTC
        of the day (default: tomorrow on this machine's clock), so that every lease of up to 12 hours fits inside one.
        A day that has already begun is refused.
    frost.py batch show B.json      every certificate in plain words, and the SHA-256 of the whole batch
    frost.py batch commit --share S --batch B.json --out N.enc
        One nonce pair per certificate, each with its own counter from the share file; the nonce file is bound to
        this batch. Prints {"I": [{"hiding", "binding", "counter"}, ...]}, one per certificate, in order.
    frost.py batch sign --share S --nonce N.enc --commitments C.json --batch B.json --confirm SHA256
        C.json is {"<id>": [{"hiding", "binding"}, ...]}. Checks every certificate again (one job, at most 24 hours,
        this group's root, not yet begun), refuses unless SHA256 is the batch digest `batch show` printed and the
        nonces were made for this very batch, signs each certificate with its own nonce, marks every counter used,
        erases the nonce file and prints {"I": ["<z>", ...]}.
    frost.py batch aggregate --group G --commitments C.json --shares S.json --batch B.json --out OUT.json
        S.json is {"<id>": ["<z>", ...]}. Checks every share (naming each bad signer), checks every result as
        Ed25519 and writes OUT.json: [{"certificate", "signature"}, ...], each for POST /cc/v1/root/certificate.

TESTS ONLY
    frost.py deal --insecure-test-only [--t 5 --n 9] --out DIR     trusted dealer (refused without the flag)
    frost.py selftest                                              see selftest() below; about 50 s

PASSPHRASES. Every secret file (state, share, nonce) is encrypted: scrypt (N=2^15, r=8, p=1, from hashlib)
derives 64 bytes, then a SHA-512 counter-mode stream cipher with HMAC-SHA256 over it (encrypt-then-MAC).
The passphrase is read from --passphrase-fd N, or from the environment variable named by --passphrase-env
(tests), or else from the terminal. It is never a command-line argument.

ENCRYPTION OF ROUND-2 SHARES. X25519 is not in the standard library, so the shares travel under a static
Diffie-Hellman on edwards25519 itself: each holder publishes D_i = d_i*B in round 1; holder i and holder j both
compute S = d_i*D_j = d_j*D_i; SHA-512 over the ceremony ID, the direction (i, j), both keys and S gives the
64-byte key of the same encrypt-then-MAC construction, with a fresh 16-byte nonce. Only i and j can read or
make that ciphertext (so each holder reads out the SHA-256 of their round files, which the recorder checks:
a file changed in transit would otherwise blame its sender). A complaint reveals S with a Chaum-Pedersen proof that it is right, so anyone can
decrypt that one share and see who lied, without learning anything else.

PRODUCTION. Shares belong on hardware tokens (the share, its nonce counter and the display of the message on
the token); these files are for an offline, air-gapped ceremony machine and for tests. The arithmetic is not
constant-time and Python cannot erase memory: use this tool offline only. Erasing a file overwrites it and
unlinks it, which is best effort on SSDs and journalling file systems. Record the ceremony, publish the
transcript SHA-256 in the log (a "ceremony" entry), and have every holder confirm it.
"""
import argparse, base64, datetime, getpass, hashlib, hmac, json, os, secrets, shutil, sys, tempfile, uuid

# ---------------------------------------------------------------- edwards25519 (RFC 8032)
P = 2**255 - 19
L = 2**252 + 27742317777372353535851937790883648493
D = (-121665 * pow(121666, P - 2, P)) % P
SQRT_M1 = pow(2, (P - 1) // 4, P)
CONTEXT = b"FROST-ED25519-SHA512-v1"
DKG_CONTEXT = b"HEART-FROST-DKG-v1"
ROOT_TYPES = ("restore", "certificate", "revoke", "key-holder", "ceremony")
RESTORE_SKEW = 600  # seconds: a restore's at is within 10 minutes of the holder's clock
_CLOCK = None  # the selftest sets a fixed clock; otherwise the machine's own
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**15, 8, 1
MAX_OUTSTANDING = 16
SHARE_LIFE = datetime.timedelta(days=365)  # a share expires with the root's yearly renewal (Section 4.5 rule 4)
KEY_HOLDER_WAIT = datetime.timedelta(hours=72)  # adding or removing a key holder (Section 4.5 rule 3)
CEREMONY_KINDS = ("key-generation", "signing", "key-holder-change", "test")


def _inv(x):
    return pow(x, P - 2, P)


def _add(a, b):
    x1, y1, z1, t1 = a
    x2, y2, z2, t2 = b
    A = (y1 - x1) * (y2 - x2) % P
    B = (y1 + x1) * (y2 + x2) % P
    C = 2 * D * t1 * t2 % P
    Dd = 2 * z1 * z2 % P
    E, F, G, H = B - A, Dd - C, Dd + C, B + A
    return (E * F % P, G * H % P, F * G % P, E * H % P)


IDENTITY = (0, 1, 1, 0)


def _mul(s, pt):
    q = IDENTITY
    while s > 0:
        if s & 1:
            q = _add(q, pt)
        pt = _add(pt, pt)
        s >>= 1
    return q


def _neg(pt):
    return ((-pt[0]) % P, pt[1], pt[2], (-pt[3]) % P)


def _recover_x(y, sign):
    xx = (y * y - 1) * _inv(D * y * y + 1) % P
    x = pow(xx, (P + 3) // 8, P)
    if (x * x - xx) % P != 0:
        x = x * SQRT_M1 % P
    if (x * x - xx) % P != 0:
        raise ValueError("not a point")
    if x == 0 and sign:
        raise ValueError("not a point")
    if x & 1 != sign:
        x = P - x
    return x


_GY = 4 * _inv(5) % P
BASE = (_recover_x(_GY, 0), _GY, 1, _recover_x(_GY, 0) * _GY % P)

# Fixed-base table: BASE * 2^k, so that s*B costs only additions.
_BASE_POW = [BASE]
for _ in range(255):
    _BASE_POW.append(_add(_BASE_POW[-1], _BASE_POW[-1]))


def _mulb(s):
    s %= L
    q, k = IDENTITY, 0
    while s:
        if s & 1:
            q = _add(q, _BASE_POW[k])
        s >>= 1
        k += 1
    return q


def _same(a, b):
    return (a[0] * b[2] - b[0] * a[2]) % P == 0 and (a[1] * b[2] - b[1] * a[2]) % P == 0


def encode_point(pt):
    if _same(pt, IDENTITY):
        raise ValueError("the identity is not a valid element")
    zi = _inv(pt[2])
    x, y = pt[0] * zi % P, pt[1] * zi % P
    return (y | ((x & 1) << 255)).to_bytes(32, "little")


_DECODED = {}


def decode_point(b):
    """A canonical, non-identity element of the prime-order subgroup, or ValueError."""
    b = bytes(b)
    if b in _DECODED:
        return _DECODED[b]
    if len(b) != 32:
        raise ValueError("an element is 32 bytes")
    n = int.from_bytes(b, "little")
    y, sign = n & ((1 << 255) - 1), n >> 255
    if y >= P:
        raise ValueError("not canonical")
    x = _recover_x(y, sign)
    pt = (x, y, 1, x * y % P)
    if _same(pt, IDENTITY) or not _same(_mul(L, pt), IDENTITY):
        raise ValueError("not a valid element of the prime-order group")
    _DECODED[b] = pt
    return pt


def enc_scalar(s):
    return (s % L).to_bytes(32, "little")


def dec_scalar(b):
    s = int.from_bytes(b, "little")
    if len(b) != 32 or s >= L:
        raise ValueError("not a scalar")
    return s


def _h(*parts):
    return hashlib.sha512(b"".join(parts)).digest()


def H1(m):
    return int.from_bytes(_h(CONTEXT, b"rho", m), "little") % L


def H2(m):
    return int.from_bytes(_h(m), "little") % L


def H3(m):
    return int.from_bytes(_h(CONTEXT, b"nonce", m), "little") % L


def H4(m):
    return _h(CONTEXT, b"msg", m)


def H5(m):
    return _h(CONTEXT, b"com", m)


def _lp(b):
    """Length-prefixed bytes, for unambiguous hash inputs."""
    return len(b).to_bytes(4, "big") + b


def _rand_scalar():
    return secrets.randbelow(L - 1) + 1


# ---------------------------------------------------------------- FROST (RFC 9591, Sections 4 and 5)
def nonce_generate(secret, random_bytes=None):
    return H3((random_bytes if random_bytes is not None else secrets.token_bytes(32)) + enc_scalar(secret))


def commit(share, hiding_random=None, binding_random=None):
    """Round one. Returns the secret nonces and the public commitments."""
    hn, bn = nonce_generate(share, hiding_random), nonce_generate(share, binding_random)
    return (hn, bn), (encode_point(_mulb(hn)), encode_point(_mulb(bn)))


def _commitment_list(commitments):
    return b"".join(enc_scalar(i) + c[0] + c[1] for i, c in sorted(commitments.items()))


def binding_factors(group_key, commitments, msg):
    prefix = group_key + H4(msg) + H5(_commitment_list(commitments))
    return {i: H1(prefix + enc_scalar(i)) for i in commitments}


def _group_commitment(commitments, factors):
    r = IDENTITY
    for i, (hid, bind) in commitments.items():
        r = _add(r, _add(decode_point(hid), _mul(factors[i], decode_point(bind))))
    return r


def lagrange(i, ids):
    num, den = 1, 1
    for j in ids:
        if j != i:
            num = num * j % L
            den = den * (j - i) % L
    return num * pow(den, L - 2, L) % L


def _challenge(commitments, group_key, msg):
    factors = binding_factors(group_key, commitments, msg)
    r = _group_commitment(commitments, factors)
    return factors, r, H2(encode_point(r) + group_key + msg)


def sign_share(i, share, nonces, commitments, group_key, msg):
    """Round two: this holder's signature share."""
    if i not in commitments:
        raise ValueError("this holder is not among the signers")
    factors, _, c = _challenge(commitments, group_key, msg)
    return (nonces[0] + nonces[1] * factors[i] + lagrange(i, list(commitments)) * share * c) % L


class BadSigners(ValueError):
    """Identifiable abort: the ids whose signature shares are wrong."""
    def __init__(self, ids):
        self.ids = sorted(ids)
        super().__init__("bad signature share from holder(s) " + ", ".join(map(str, self.ids)))


def verify_signature_shares(commitments, shares, public_shares, group_key, msg):
    """RFC 9591 Section 5.4: z_i*B == D_i + rho_i*E_i + c*lambda_i*Y_i for each signer. Returns the bad ids."""
    factors, _, c = _challenge(commitments, group_key, msg)
    ids = list(commitments)
    bad = []
    for i in ids:
        if i not in shares or i not in public_shares:
            bad.append(i)
            continue
        hid, bind = decode_point(commitments[i][0]), decode_point(commitments[i][1])
        right = _add(_add(hid, _mul(factors[i], bind)), _mul(c * lagrange(i, ids) % L, decode_point(public_shares[i])))
        if not _same(_mulb(shares[i]), right):
            bad.append(i)
    return bad


def aggregate(commitments, shares, group_key, msg, public_shares=None):
    """The group signature. With public_shares, each signature share is checked first (identifiable abort)."""
    if set(shares) != set(commitments):
        raise ValueError("signature shares and commitments are from different signers")
    if public_shares is not None:
        bad = verify_signature_shares(commitments, shares, public_shares, group_key, msg)
        if bad:
            raise BadSigners(bad)
    _, r, _ = _challenge(commitments, group_key, msg)
    z = sum(shares.values()) % L
    return encode_point(r) + enc_scalar(z)


def verify(public, msg, sig):
    """Ed25519 verification (RFC 8032, Section 5.1.7), with the cofactored equation RFC 9591 asks for."""
    try:
        a, r = decode_point(public), decode_point(sig[:32])
        s = dec_scalar(sig[32:])
    except ValueError:
        return False
    c = H2(sig[:32] + public + msg)
    left = _mul(8, _mulb(s))
    right = _mul(8, _add(r, _mul(c, a)))
    return _same(left, right)


def deal(k, n, secret=None, coefficients=None):
    """INSECURE, tests only. Trusted dealer (RFC 9591, Appendix C): shares f(1) .. f(n) of a random polynomial
    of degree k - 1. Returns (group key, {id: share}, [commitment hex]). The CLI refuses it without
    --insecure-test-only; the RFC vectors and the conformance tests use it as a library function."""
    s = secret if secret is not None else _rand_scalar()
    coeffs = [s] + (coefficients if coefficients is not None else [secrets.randbelow(L) for _ in range(k - 1)])
    shares = {i: _poly(coeffs, i) for i in range(1, n + 1)}
    commitments = [encode_point(_mulb(a)).hex() for a in coeffs]
    return encode_point(_mulb(s)), shares, commitments


def _poly(coeffs, x):
    return sum(a * pow(x, e, L) for e, a in enumerate(coeffs)) % L


def _poly_commit_eval(comm_points, x):
    """sum_k x^k * C_k, the public image of f(x)."""
    r = IDENTITY
    for k, c in enumerate(comm_points):
        r = _add(r, _mul(pow(x, k, L), c))
    return r


# ---------------------------------------------------------------- authenticated encryption (stdlib only)
def _stream(key, nonce, n):
    out = bytearray()
    ctr = 0
    while len(out) < n:
        out += hashlib.sha512(b"HEART-FROST-stream-v1" + key + nonce + ctr.to_bytes(8, "big")).digest()
        ctr += 1
    return bytes(out[:n])


def seal(key64, aad, plaintext, nonce=None):
    """Encrypt-then-MAC: SHA-512 counter-mode keystream (key64[:32]), HMAC-SHA256 (key64[32:]) over
    a domain tag, the length-prefixed AAD, the nonce and the ciphertext."""
    nonce = nonce if nonce is not None else secrets.token_bytes(16)
    ct = bytes(a ^ b for a, b in zip(plaintext, _stream(key64[:32], nonce, len(plaintext))))
    tag = hmac.new(key64[32:], b"HEART-FROST-aead-v1" + _lp(aad) + nonce + ct, hashlib.sha256).digest()
    return {"nonce": nonce.hex(), "ct": ct.hex(), "tag": tag.hex()}


def open_sealed(key64, aad, box):
    nonce, ct, tag = bytes.fromhex(box["nonce"]), bytes.fromhex(box["ct"]), bytes.fromhex(box["tag"])
    want = hmac.new(key64[32:], b"HEART-FROST-aead-v1" + _lp(aad) + nonce + ct, hashlib.sha256).digest()
    if not hmac.compare_digest(want, tag):
        raise ValueError("authentication failed")
    return bytes(a ^ b for a, b in zip(ct, _stream(key64[:32], nonce, len(ct))))


def _scrypt(passphrase, salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P):
    return hashlib.scrypt(passphrase, salt=salt, n=n, r=r, p=p, dklen=64, maxmem=256 * 1024 * 1024)


class Vault:
    """A passphrase-encrypted JSON file (state, share or nonce). The kdf parameters and the file kind are
    public (and authenticated as AAD); the content is not."""
    FORMAT = "heart-frost-secret-v1"

    def __init__(self, passphrase, salt=None):
        if isinstance(passphrase, str):
            passphrase = passphrase.encode()
        if not passphrase:
            raise ValueError("an empty passphrase")
        self.salt = salt or secrets.token_bytes(16)
        self.key = _scrypt(passphrase, self.salt)

    def _aad(self, kind, public):
        return (self.FORMAT + "\0" + kind + "\0" + jcs(public)).encode()

    def dump(self, kind, obj, public=None):
        public = public or {}
        return {"format": self.FORMAT, "kind": kind, "public": public,
                "kdf": {"name": "scrypt", "N": SCRYPT_N, "r": SCRYPT_R, "p": SCRYPT_P, "salt": self.salt.hex()},
                "box": seal(self.key, self._aad(kind, public), json.dumps(obj).encode())}

    @classmethod
    def load(cls, passphrase, doc, kind):
        if doc.get("format") != cls.FORMAT or doc.get("kind") != kind:
            raise ValueError(f"not an encrypted {kind} file")
        k = doc["kdf"]
        if k.get("name") != "scrypt" or k["N"] < SCRYPT_N or k["r"] < 8:
            raise ValueError("unsupported or weak key derivation")
        v = cls.__new__(cls)
        if isinstance(passphrase, str):
            passphrase = passphrase.encode()
        v.salt = bytes.fromhex(k["salt"])
        v.key = _scrypt(passphrase, v.salt, k["N"], k["r"], k["p"])
        try:
            obj = json.loads(open_sealed(v.key, v._aad(kind, doc.get("public", {})), doc["box"]))
        except ValueError:
            raise ValueError("wrong passphrase, or the file was changed") from None
        return v, obj


# ---------------------------------------------------------------- helpers
def b64u(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def jcs(v):
    """RFC 8785 JSON for the plain values certificates and restores hold (keys sorted by UTF-16 code units)."""
    if isinstance(v, dict):
        return "{" + ",".join(json.dumps(k, ensure_ascii=False) + ":" + jcs(v[k])
                              for k in sorted(v, key=lambda s: s.encode("utf-16-be"))) + "}"
    if isinstance(v, list):
        return "[" + ",".join(jcs(x) for x in v) + "]"
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def _check_plain(v):
    """API Standard 7.4 rule 17: numbers in signed objects are integers with |n| < 2^53."""
    if isinstance(v, float):
        raise ValueError("a signed object holds integers only, not floats")
    if isinstance(v, int) and not isinstance(v, bool) and abs(v) >= 2**53:
        raise ValueError("an integer in a signed object must be below 2^53")
    if isinstance(v, dict):
        for x in v.values():
            _check_plain(x)
    if isinstance(v, list):
        for x in v:
            _check_plain(x)


def signed_bytes(obj):
    """API Standard 7.4 rule 17: ASCII "HEART-v1/<type>", a zero byte, then RFC 8785 JCS of the object.
    The root signs only restore, certificate, key-holder and ceremony objects."""
    if not isinstance(obj, dict) or "type" not in obj:
        raise ValueError('the object has no "type"')
    if obj["type"] not in ROOT_TYPES:
        raise ValueError(f'the root does not sign objects of type {obj["type"]!r} (only {", ".join(ROOT_TYPES)})')
    _check_plain(obj)
    return b"HEART-v1/" + obj["type"].encode() + b"\0" + jcs(obj).encode()


_TIME_RE = None


def _parse_time(s):
    """Strict RFC 3339 UTC (API Standard 7.4 rule 17): YYYY-MM-DDTHH:MM:SS, optionally . and 1 to 9 digits, then Z,
    ASCII digits, a real date, no second 60, not before 1970-01-01T00:00:00Z. Returns an aware datetime
    (microseconds), or None."""
    import re
    global _TIME_RE
    _TIME_RE = _TIME_RE or re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]{1,9}))?Z")
    m = _TIME_RE.fullmatch(s) if isinstance(s, str) else None
    if not m:
        return None
    y, mo, d, h, mi, se = (int(x) for x in m.groups()[:6])
    if y < 1970:
        return None
    try:
        t = datetime.datetime(y, mo, d, h, mi, se, tzinfo=datetime.timezone.utc)
    except ValueError:
        return None
    return t + datetime.timedelta(microseconds=int((m.group(7) or "0").ljust(9, "0")[:6]))


def _now():
    return _CLOCK or datetime.datetime.now(datetime.timezone.utc)


def _relative(t, now):
    """A time against the holder's clock, in plain words: "in 3 hours", "4 days ago"."""
    secs = (t - now).total_seconds()
    a = abs(secs)
    if a < 60:
        return "now (within a minute of this machine's clock)"
    for unit, n in (("day", 86400), ("hour", 3600), ("minute", 60)):
        if a >= n:
            k = round(a / n, 1)
            k = int(k) if k == int(k) else k
            words = f"{k} {unit}{'' if k == 1 else 's'}"
            return f"in {words}" if secs > 0 else f"{words} ago"


def _strict_pairs(pairs):
    seen = {}
    for k, v in pairs:
        if k in seen:
            raise ValueError(f"the key {k!r} appears twice")
        seen[k] = v
    return seen


def _no_surrogates(v):
    if isinstance(v, str):
        if any(0xD800 <= ord(c) <= 0xDFFF for c in v):
            raise ValueError("a lone surrogate")
    elif isinstance(v, dict):
        for k, x in v.items():
            _no_surrogates(k)
            _no_surrogates(x)
    elif isinstance(v, list):
        for x in v:
            _no_surrogates(x)


def loads_strict(text):
    """Strict JSON for signed objects (API Standard 7.4 rule 17): no duplicate keys, no fractions or exponents,
    no NaN or Infinity, no -0, no lone surrogates, integers below 2^53."""
    def no_float(x):
        raise ValueError(f"a number in a signed object is an integer, not {x}")

    def no_const(x):
        raise ValueError(f"{x} is not JSON")

    def int_only(x):
        if x == "-0":
            raise ValueError("-0 is not allowed")
        return int(x)
    v = json.loads(text, object_pairs_hook=_strict_pairs, parse_float=no_float, parse_constant=no_const, parse_int=int_only)
    _no_surrogates(v)
    _check_plain(v)
    return v


def check_restore_dates(obj, now=None):
    """API Standard 7.4 rule 14, for the holder: the restore's at is within 10 minutes of this machine's clock, and,
    when it has a wait, its notBefore is not already past. Raises ValueError otherwise."""
    now = now or _now()
    a, nb, na = (_parse_time(obj.get(k)) for k in ("at", "notBefore", "notAfter"))
    if a is None or nb is None or na is None:
        raise ValueError("a restore's at, notBefore and notAfter are strict RFC 3339 UTC times")
    if not a <= nb <= na:
        raise ValueError("a restore needs at <= notBefore <= notAfter")
    if abs((a - now).total_seconds()) > RESTORE_SKEW:
        raise ValueError(f"the restore is dated {obj['at']}, {_relative(a, now)}: more than 10 minutes from this "
                         "machine's clock. Check the clock, and sign only a restore made now")
    if nb > a and nb < now:
        raise ValueError(f"the restore's notBefore {obj['notBefore']} has already passed ({_relative(nb, now)}): "
                         "a restore dated back gains nothing, make a new one")


def holders_check(doc, n, now=None):
    """HEART Command Center 1.0, Section 4.2 rule 2: the n holders, each named by organisation, jurisdiction and name,
    are in at least three organisations and two jurisdictions, and no organisation holds more than 3 shares. And
    Section 4.5 rule 4: notAfter, the root's yearly renewal, when every share expires, at most a year ahead.
    Returns {"holders", "notAfter"}, which goes into the transcript."""
    if not isinstance(doc, dict) or doc.get("type") != "frost-holders" or not isinstance(doc.get("holders"), dict):
        raise ValueError('holders.json is {"type": "frost-holders", "notAfter", "holders": {"1": {"organisation", "jurisdiction", "name"}, ...}}')
    now = now or _now()
    na = _parse_time(doc.get("notAfter"))
    if na is None or not now < na <= now + SHARE_LIFE + datetime.timedelta(days=1):
        raise ValueError("holders.json's notAfter is the root's yearly renewal: a strict UTC time in the future, at most a year ahead")
    h = doc["holders"]
    if sorted(h) != sorted(str(i) for i in range(1, n + 1)):
        raise ValueError(f"holders.json names holders 1..{n}, one entry each")
    word = lambda v: v.strip().lower() if isinstance(v, str) and v.strip() else None  # noqa: E731
    for i, x in h.items():
        if not isinstance(x, dict) or not all(word(x.get(k)) for k in ("organisation", "jurisdiction", "name")):
            raise ValueError(f"holder {i} needs an organisation, a jurisdiction and a name")
    orgs = {}
    for x in h.values():
        orgs[word(x["organisation"])] = orgs.get(word(x["organisation"]), 0) + 1
    if len(orgs) < 3:
        raise ValueError("the shares must be held in at least three organisations")
    if max(orgs.values()) > 3:
        big = [o for o, k in orgs.items() if k > 3]
        raise ValueError(f"no organisation may hold more than 3 shares ({', '.join(big)} would hold {max(orgs.values())})")
    if len({word(x["jurisdiction"]) for x in h.values()}) < 2:
        raise ValueError("the shares must be held in at least two jurisdictions")
    return {"holders": h, "notAfter": doc["notAfter"]}


def check_share_fresh(sh, now=None):
    """Section 4.5 rule 4: a share expires with the root's yearly renewal; an expired one signs nothing."""
    now = now or _now()
    na = _parse_time(sh.get("notAfter"))
    if na is None:
        raise ValueError("this share has no expiry (notAfter): make it with `dkg finalize`")
    if now > na:
        raise ValueError(f"this share expired {_relative(na, now)}, with the root's yearly renewal: a new key generation replaces it")


def check_key_holder(obj, now=None):
    """Section 4.5 rule 3: a key-holder change waits at least 72 hours (at to notBefore), and is made now."""
    now = now or _now()
    h = obj.get("holder")
    if obj.get("action") not in ("add", "remove") or not isinstance(h, dict) or sorted(h) != ["jurisdiction", "name", "organisation"]:
        raise ValueError("a key-holder change is {type, id, action: add or remove, holder: {organisation, jurisdiction, name}, at, notBefore}")
    a, nb = _parse_time(obj.get("at")), _parse_time(obj.get("notBefore"))
    if a is None or nb is None:
        raise ValueError("a key-holder change's at and notBefore are strict RFC 3339 UTC times")
    if nb - a < KEY_HOLDER_WAIT:
        raise ValueError(f"a key-holder change waits at least 72 hours: this one waits {(nb - a).total_seconds() / 3600:g} hours")
    if abs((a - now).total_seconds()) > RESTORE_SKEW:
        raise ValueError(f"the change is dated {obj['at']}, {_relative(a, now)}: more than 10 minutes from this machine's clock")


def check_ceremony(obj):
    """Section 4.2 rule 8: the record of a ceremony names its kind and the SHA-256 of its transcript."""
    if obj.get("kind") not in CEREMONY_KINDS:
        raise ValueError(f"a ceremony's kind is one of {', '.join(CEREMONY_KINDS)}")
    tr = obj.get("transcript")
    if not isinstance(tr, str) or len(tr) != 64 or any(ch not in "0123456789abcdef" for ch in tr):
        raise ValueError("a ceremony's transcript is the SHA-256 of its transcript, 64 lower-case hex digits")
    if _parse_time(obj.get("at")) is None or not isinstance(obj.get("id"), str):
        raise ValueError("a ceremony record is {type: \"ceremony\", id, kind, transcript, at}")


def ceremony_record(kind, transcript_path, now=None):
    """The record of a ceremony for the log: the SHA-256 of its transcript (a DKG transcript.json: its own sha256)."""
    with open(transcript_path, "rb") as f:
        raw = f.read()
    try:
        doc = json.loads(raw)
        digest = doc["sha256"] if isinstance(doc, dict) and isinstance(doc.get("sha256"), str) and "transcript" in doc else None
    except ValueError:
        digest = None
    obj = {"type": "ceremony", "id": str(uuid.uuid4()), "kind": kind, "transcript": digest or hashlib.sha256(raw).hexdigest(),
           "at": (now or _now()).strftime("%Y-%m-%dT%H:%M:%SZ")}
    check_ceremony(obj)
    return obj


def check_revoke(obj, now=None):
    """API Standard 7.4 rule 16: a revocation is {type: "revoke", serial, at, notAfter}, notAfter being the revoked
    certificate's own, so a system keeps the serial until then and drops it after."""
    if sorted(obj) != ["at", "notAfter", "serial", "type"]:
        raise ValueError('a revocation is {type: "revoke", serial, at, notAfter}, notAfter the revoked certificate\'s own')
    try:
        ok = isinstance(obj["serial"], str) and str(uuid.UUID(obj["serial"])) == obj["serial"]
    except ValueError:
        ok = False
    if not ok:
        raise ValueError("a revocation's serial is the certificate's UUID, lower case")
    if _parse_time(obj["at"]) is None or _parse_time(obj["notAfter"]) is None:
        raise ValueError("a revocation's at and notAfter are strict RFC 3339 UTC times")


CHECKS = {"key-holder": check_key_holder, "ceremony": lambda obj, now=None: check_ceremony(obj), "revoke": check_revoke}


def describe(obj):
    """The object in plain words, for a holder to read before signing, and the SHA-256 they must confirm."""
    msg = signed_bytes(obj)
    digest = hashlib.sha256(msg).hexdigest()
    labels = [("type", "What"), ("id", "Its ID"), ("scope", "Scope (what it covers)"), ("cut", "Cut ID"),
              ("epoch", "Veto epoch"), ("at", "Made at"), ("notBefore", "Not before"), ("notAfter", "Not after"),
              ("review", "Review digest"), ("for", "Purposes"), ("key", "Key"), ("serial", "Serial"),
              ("action", "Action"), ("holder", "Key holder"), ("kind", "Ceremony"), ("transcript", "Transcript SHA-256")]
    what = {"restore": "RESTORE the brain after a cut", "certificate": "CERTIFY a signer key", "revoke": "REVOKE a signer certificate",
            "key-holder": "CHANGE a root key holder", "ceremony": "RECORD a root ceremony"}
    now = _now()
    lines = [f"You are asked to sign, as one of the root key holders: {what[obj['type']]}.",
             f"  {'Clock of this machine':24} {now.strftime('%Y-%m-%dT%H:%M:%SZ')}"]
    for k, label in labels:
        if k in obj:
            line = f"  {label:24} {json.dumps(obj[k], ensure_ascii=False)}"
            t = _parse_time(obj[k]) if k in ("at", "notBefore", "notAfter") else None
            if k in ("at", "notBefore", "notAfter"):
                line += f" UTC, {_relative(t, now)}" if t else "  NOT A STRICT RFC 3339 UTC TIME"
            lines.append(line)
    if obj["type"] == "restore":
        a, nb = _parse_time(obj.get("at")), _parse_time(obj.get("notBefore"))
        wait = f"{(nb - a).total_seconds() / 3600:g} hours" if a and nb else "UNKNOWN (at or notBefore missing)"
        lines.append(f"  {'Waiting period':24} {wait} (from 'at' to 'notBefore')")
        lines.append(f"  {'Earliest lift':24} the later of notBefore and {wait} after the restore is first witnessed in the log")
        try:
            check_restore_dates(obj, now)
        except ValueError as e:
            lines.append(f"  REFUSED TO SIGN: {e}")
        if "review" not in obj:
            lines.append("  WARNING: no review digest")
    if obj["type"] == "revoke":
        lines.append(f"  {'Kept until':24} the revoked certificate's notAfter: it must be that certificate's own")
    if obj["type"] == "key-holder":
        a, nb = _parse_time(obj.get("at")), _parse_time(obj.get("notBefore"))
        lines.append(f"  {'Waiting period':24} {f'{(nb - a).total_seconds() / 3600:g} hours' if a and nb else 'UNKNOWN'} (at least 72 hours, in the public log)")
    if obj["type"] in CHECKS:
        try:
            CHECKS[obj["type"]](obj, now)
        except ValueError as e:
            lines.append(f"  REFUSED TO SIGN: {e}")
    other = [k for k in sorted(obj) if k not in dict(labels)]
    for k in other:
        lines.append(f"  {k:24} {json.dumps(obj[k], ensure_ascii=False)}")
    lines.append(f"Signed bytes: HEART-v1/{obj['type']} + zero byte + RFC 8785 JSON, {len(msg)} bytes")
    lines.append(f"SHA-256 of the signed bytes (give it to sign --confirm): {digest}")
    return "\n".join(lines), digest, msg


def group_public(group):
    return b64u(bytes.fromhex(group["key"]))


def ceremony(shares_by_id, group_key, msg):
    """All rounds at once, for tests and for a ceremony machine that holds the signers' shares one at a time.
    Each signature share is checked against its holder's public share before aggregation."""
    noncepairs, commitments = {}, {}
    for i, sh in shares_by_id.items():
        noncepairs[i], commitments[i] = commit(sh)
    sig_shares = {i: sign_share(i, sh, noncepairs[i], commitments, group_key, msg) for i, sh in shares_by_id.items()}
    public = {i: encode_point(_mulb(sh)) for i, sh in shares_by_id.items()}
    sig = aggregate(commitments, sig_shares, group_key, msg, public)
    if not verify(group_key, msg, sig):
        raise ValueError("the aggregate signature does not verify")
    return sig


# ---------------------------------------------------------------- distributed key generation
def _pok_challenge(cid, i, c0, r):
    return int.from_bytes(_h(DKG_CONTEXT, b"pok", _lp(cid.encode()), i.to_bytes(2, "big"), c0, r), "little") % L


def _pair_key(cid, sender, recipient, d_s, d_r, s_point):
    return _h(DKG_CONTEXT, b"pair", _lp(cid.encode()), sender.to_bytes(2, "big"), recipient.to_bytes(2, "big"),
              d_s, d_r, s_point)


def _share_aad(cid, sender, recipient):
    return f"{DKG_CONTEXT.decode()}/share\0{cid}\0{sender}\0{recipient}".encode()


def dkg_round1(i, t, n, cid):
    """Komlo-Goldberg KeyGen round 1. Returns (secret state, public package)."""
    if not 2 <= t <= n <= 255 or not 1 <= i <= n:
        raise ValueError("need 2 <= t <= n <= 255 and 1 <= id <= n")
    coeffs = [_rand_scalar()] + [secrets.randbelow(L) for _ in range(t - 1)]
    comms = [encode_point(_mulb(a)) for a in coeffs]
    k = _rand_scalar()
    r = encode_point(_mulb(k))
    mu = (k + coeffs[0] * _pok_challenge(cid, i, comms[0], r)) % L
    dh = _rand_scalar()
    pkg = {"type": "frost-dkg-round1", "ceremony": cid, "id": i, "t": t, "n": n,
           "commitments": [c.hex() for c in comms], "proof": {"R": r.hex(), "mu": enc_scalar(mu).hex()},
           "dhKey": encode_point(_mulb(dh)).hex()}
    state = {"id": i, "t": t, "n": n, "ceremony": cid, "coefficients": [enc_scalar(a).hex() for a in coeffs],
             "dh": enc_scalar(dh).hex(), "round1": pkg}
    return state, pkg


def check_round1(pkgs, t, n, cid):
    """Every package present, well formed, with a valid proof of knowledge. Raises naming the participant."""
    if sorted(pkgs) != list(range(1, n + 1)):
        raise ValueError(f"round 1: need packages from holders 1..{n}, have {sorted(pkgs)}")
    for i, p in sorted(pkgs.items()):
        try:
            if (p.get("type"), p.get("ceremony"), p.get("id"), p.get("t"), p.get("n")) != ("frost-dkg-round1", cid, i, t, n):
                raise ValueError("wrong ceremony, id, t or n")
            if len(p["commitments"]) != t:
                raise ValueError("wrong number of commitments")
            comms = [decode_point(bytes.fromhex(c)) for c in p["commitments"]]
            decode_point(bytes.fromhex(p["dhKey"]))
            r = bytes.fromhex(p["proof"]["R"])
            mu = dec_scalar(bytes.fromhex(p["proof"]["mu"]))
            c = _pok_challenge(cid, i, bytes.fromhex(p["commitments"][0]), r)
            if not _same(_add(_mulb(mu), _neg(_mul(c, comms[0]))), decode_point(r)):
                raise ValueError("the proof of knowledge does not verify")
        except (ValueError, KeyError, TypeError) as e:
            raise DkgCheater(i, f"round-1 package of holder {i} is invalid: {e}") from None


class DkgCheater(ValueError):
    def __init__(self, who, text, complaint=None):
        self.who, self.complaint = who, complaint
        super().__init__(text)


def dkg_round2(state, pkgs, tamper=None):
    """Round 2: f_i(j) for every other j, encrypted to j. `tamper` (tests only) changes the share sent to j."""
    i, t, n, cid = state["id"], state["t"], state["n"], state["ceremony"]
    check_round1(pkgs, t, n, cid)
    if pkgs[i] != state["round1"]:
        raise ValueError("the round-1 package in the folder under my id is not the one I made")
    coeffs = [dec_scalar(bytes.fromhex(a)) for a in state["coefficients"]]
    dh = dec_scalar(bytes.fromhex(state["dh"]))
    d_i = bytes.fromhex(pkgs[i]["dhKey"])
    out = {}
    for j in range(1, n + 1):
        if j == i:
            continue
        share = _poly(coeffs, j)
        if tamper and j in tamper:
            share = (share + tamper[j]) % L
        d_j = bytes.fromhex(pkgs[j]["dhKey"])
        key = _pair_key(cid, i, j, d_i, d_j, encode_point(_mul(dh, decode_point(d_j))))
        out[str(j)] = seal(key, _share_aad(cid, i, j), enc_scalar(share))
    return {"type": "frost-dkg-round2", "ceremony": cid, "id": i, "shares": out}


def _dleq_prove(x, base2, cid):
    """Chaum-Pedersen: X = x*B and S = x*base2 have the same discrete log."""
    X, S = _mulb(x), _mul(x, base2)
    k = _rand_scalar()
    a1, a2 = _mulb(k), _mul(k, base2)
    c = int.from_bytes(_h(DKG_CONTEXT, b"dleq", _lp(cid.encode()), *(encode_point(p) for p in (X, base2, S, a1, a2))), "little") % L
    return encode_point(S), {"A1": encode_point(a1).hex(), "A2": encode_point(a2).hex(), "z": enc_scalar((k + c * x) % L).hex()}


def _dleq_verify(X, base2, S, proof, cid):
    a1, a2 = decode_point(bytes.fromhex(proof["A1"])), decode_point(bytes.fromhex(proof["A2"]))
    z = dec_scalar(bytes.fromhex(proof["z"]))
    c = int.from_bytes(_h(DKG_CONTEXT, b"dleq", _lp(cid.encode()), *(encode_point(p) for p in (X, base2, S, a1, a2))), "little") % L
    return _same(_mulb(z), _add(a1, _mul(c, X))) and _same(_mul(z, base2), _add(a2, _mul(c, S)))


def _open_share(cid, sender, recipient, pkgs, box, s_point):
    key = _pair_key(cid, sender, recipient, bytes.fromhex(pkgs[sender]["dhKey"]), bytes.fromhex(pkgs[recipient]["dhKey"]), s_point)
    try:
        share = dec_scalar(open_sealed(key, _share_aad(cid, sender, recipient), box))
    except ValueError:
        return None, "the encrypted share does not authenticate"
    want = _poly_commit_eval([decode_point(bytes.fromhex(c)) for c in pkgs[sender]["commitments"]], recipient)
    if not _same(_mulb(share), want):
        return None, "the share does not match the sender's commitments (VSS)"
    return share, None


def group_from_commitments(pkgs, t, n):
    """The group key, the summed commitments A_k and every holder's public share Y_j = sum_k j^k A_k."""
    summed = []
    for k in range(t):
        a = IDENTITY
        for p in pkgs.values():
            a = _add(a, decode_point(bytes.fromhex(p["commitments"][k])))
        summed.append(a)
    public = {j: encode_point(_poly_commit_eval(summed, j)) for j in range(1, n + 1)}
    return encode_point(summed[0]), [encode_point(a).hex() for a in summed], public


def build_transcript(pkgs1, pkgs2, t, n, cid, holders=None):
    """Every round's public data, the named holders (if given) and the group key; checked as it is built.
    Returns (doc, sha256 hex)."""
    check_round1(pkgs1, t, n, cid)
    if sorted(pkgs2) != list(range(1, n + 1)):
        raise ValueError(f"round 2: need packages from holders 1..{n}, have {sorted(pkgs2)}")
    for i, p in pkgs2.items():
        if (p.get("type"), p.get("ceremony"), p.get("id")) != ("frost-dkg-round2", cid, i) or \
                sorted(p["shares"]) != sorted(str(j) for j in range(1, n + 1) if j != i):
            raise DkgCheater(i, f"round-2 package of holder {i} is malformed")
    key, summed, public = group_from_commitments(pkgs1, t, n)
    body = {"type": "frost-dkg-transcript", "version": 1, "suite": "FROST(Ed25519, SHA-512) RFC 9591; "
            "Pedersen DKG with proofs of knowledge (Komlo-Goldberg 2020, Fig. 1)", "ceremony": cid, "t": t, "n": n,
            "round1": {str(i): pkgs1[i] for i in sorted(pkgs1)}, "round2": {str(i): pkgs2[i] for i in sorted(pkgs2)},
            "groupKey": key.hex(), "groupKeyBase64url": b64u(key), "commitments": summed,
            "publicShares": {str(j): v.hex() for j, v in public.items()}}
    if holders is not None:
        body["holders"] = holders
    digest = hashlib.sha256(jcs(body).encode()).hexdigest()
    return {"transcript": body, "sha256": digest}, digest


def dkg_finalize(state, pkgs1, pkgs2, holders=None):
    """Decrypt and check every share sent to me; my signing share, the group and the transcript."""
    i, t, n, cid = state["id"], state["t"], state["n"], state["ceremony"]
    check_round1(pkgs1, t, n, cid)
    if pkgs1[i] != state["round1"]:
        raise ValueError("the round-1 package in the folder under my id is not the one I made")
    dh = dec_scalar(bytes.fromhex(state["dh"]))
    coeffs = [dec_scalar(bytes.fromhex(a)) for a in state["coefficients"]]
    total = _poly(coeffs, i)
    for j in sorted(pkgs2):
        if j == i:
            continue
        p = pkgs2[j]
        if (p.get("ceremony"), p.get("id")) != (cid, j) or str(i) not in p.get("shares", {}):
            raise DkgCheater(j, f"holder {j} sent no share to holder {i}")
        s_point, proof = _dleq_prove(dh, decode_point(bytes.fromhex(pkgs1[j]["dhKey"])), cid)
        share, why = _open_share(cid, j, i, pkgs1, p["shares"][str(i)], s_point)
        if why:
            complaint = {"type": "frost-dkg-complaint", "ceremony": cid, "accuser": i, "accused": j, "reason": why,
                         "pairPoint": s_point.hex(), "proof": proof}
            raise DkgCheater(j, f"ABORT: holder {j} cheated: {why} (share for holder {i})", complaint)
        total = (total + share) % L
    if sorted(pkgs2) != list(range(1, n + 1)):
        raise ValueError(f"round 2: need packages from holders 1..{n}, have {sorted(pkgs2)}")
    doc, digest = build_transcript(pkgs1, pkgs2, t, n, cid, holders)
    tr = doc["transcript"]
    if encode_point(_mulb(total)).hex() != tr["publicShares"][str(i)]:
        raise ValueError("my signing share does not match my public share")
    group = {"type": "frost-group", "ceremony": cid, "t": t, "n": n, "key": tr["groupKey"], "keyBase64url": tr["groupKeyBase64url"],
             "commitments": tr["commitments"], "publicShares": tr["publicShares"], "transcriptSha256": digest}
    share = {"id": i, "share": enc_scalar(total).hex(), "group": tr["groupKey"], "t": t, "n": n, "ceremony": cid,
             "transcriptSha256": digest, "nextCounter": 0, "outstanding": {}}
    return share, group, doc


def check_complaint(complaint, pkgs1, pkgs2):
    """Returns ("accused", why) if the accused sent a bad share, ("accuser", why) if the complaint is false."""
    cid, i, j = complaint["ceremony"], complaint["accuser"], complaint["accused"]
    x_pt, base2 = decode_point(bytes.fromhex(pkgs1[i]["dhKey"])), decode_point(bytes.fromhex(pkgs1[j]["dhKey"]))
    s_point = bytes.fromhex(complaint["pairPoint"])
    if not _dleq_verify(x_pt, base2, decode_point(s_point), complaint["proof"], cid):
        return "accuser", "the complaint's key proof does not verify"
    box = pkgs2.get(j, {}).get("shares", {}).get(str(i))
    if box is None:
        return "accused", "no share was sent"
    _, why = _open_share(cid, j, i, pkgs1, box, s_point)
    return ("accused", why) if why else ("accuser", "the share is valid: the complaint is false")


def share_public_check(share_obj, group_doc):
    """verify-share: s_i*B against the public share computed from the published commitments."""
    if group_doc.get("type") == "frost-group":
        summed = [decode_point(bytes.fromhex(c)) for c in group_doc["commitments"]]
        key = group_doc["key"]
    else:
        tr = group_doc.get("transcript", group_doc)
        if hashlib.sha256(jcs(tr).encode()).hexdigest() != share_obj.get("transcriptSha256", ""):
            raise ValueError("this transcript is not the one this share was made in")
        pk1 = {int(k): v for k, v in tr["round1"].items()}
        check_round1(pk1, tr["t"], tr["n"], tr["ceremony"])
        k0, summed_hex, _ = group_from_commitments(pk1, tr["t"], tr["n"])
        summed, key = [decode_point(bytes.fromhex(c)) for c in summed_hex], k0.hex()
    if key != share_obj["group"]:
        raise ValueError("the share is for a different group key")
    if not _same(_mulb(dec_scalar(bytes.fromhex(share_obj["share"]))), _poly_commit_eval(summed, share_obj["id"])):
        raise ValueError(f"share {share_obj['id']} does NOT match the published commitments")
    return key


def public_shares_of(group):
    summed = [decode_point(bytes.fromhex(c)) for c in group["commitments"]]
    if encode_point(summed[0]).hex() != group["key"]:
        raise ValueError("the group file's commitments do not give its key")
    return {j: encode_point(_poly_commit_eval(summed, j)) for j in range(1, group["n"] + 1)}


# ---------------------------------------------------------------- files
def _read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _write_new(path, obj, mode=0o600):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1)
        f.flush()
        os.fsync(f.fileno())


def _write_replace(path, obj):
    d = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".frost-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _write_public(path, obj):
    """Write a public file; if one is there it must be identical (everyone's view of the ceremony agrees)."""
    if os.path.exists(path):
        if jcs(_read(path)) != jcs(obj):
            raise ValueError(f"{path} exists and differs from my view of the ceremony: STOP and compare")
        return
    _write_new(path, obj, 0o644)


def erase(path):
    """Best effort: overwrite with zeros, sync, unlink (not reliable on SSDs or journalling file systems)."""
    try:
        size = os.path.getsize(path)
        with open(path, "r+b") as f:
            f.write(b"\0" * size)
            f.flush()
            os.fsync(f.fileno())
    finally:
        os.remove(path)


def _passphrase(args):
    if getattr(args, "passphrase_fd", None) is not None:
        with os.fdopen(args.passphrase_fd, "rb", closefd=False) as f:
            p = f.readline().rstrip(b"\r\n")
    elif getattr(args, "passphrase_env", None):
        if args.passphrase_env not in os.environ:
            sys.exit(f"the environment variable {args.passphrase_env} is not set")
        p = os.environ[args.passphrase_env].encode()
    else:
        p = getpass.getpass("Passphrase: ").encode()
    if not p:
        sys.exit("an empty passphrase")
    return p


def _load_secret(args, path, kind):
    try:
        return Vault.load(_passphrase(args), _read(path), kind)
    except ValueError as e:
        sys.exit(f"{path}: {e}")


def _folder(d, prefix):
    out = {}
    for name in sorted(os.listdir(d)):
        if name.startswith(prefix + "-") and name.endswith(".json"):
            p = _read(os.path.join(d, name))
            if name != f"{prefix}-{p.get('id')}.json":
                sys.exit(f"{name} holds the package of holder {p.get('id')}")
            out[p["id"]] = p
    return out


def _comms_file(path):
    return {int(i): (bytes.fromhex(v["hiding"]), bytes.fromhex(v["binding"])) for i, v in _read(path).items()}


def _commit_hash(hid, bind):
    return hashlib.sha256(hid + bind).hexdigest()


# ---------------------------------------------------------------- batch: the next day's certificates
BATCH_JOBS = ("lease", "cut", "lift", "answer", "decision")
CERT_MAX = datetime.timedelta(hours=24)


def _iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def batch_make(keys, root, day, holder=None, starts=(0, 12)):
    """The next day's certificates: for each job, one of 24 hours from each start hour (UTC) of `day`."""
    items = []
    for job in sorted(keys):
        if job not in BATCH_JOBS:
            raise ValueError(f"a certificate for {job!r}: the jobs are {', '.join(BATCH_JOBS)} (a witness's yearly certificate is signed on its own)")
        k = keys[job]
        key, scopes = (k, ["all"]) if isinstance(k, str) else (k.get("key"), k.get("scopes", ["all"]))
        for h in starts:
            nb = datetime.datetime(day.year, day.month, day.day, h, tzinfo=datetime.timezone.utc)
            c = {"type": "certificate", "serial": str(uuid.uuid4()), "key": key, "root": root, "for": [job], "scopes": scopes,
                 "notBefore": _iso(nb), "notAfter": _iso(nb + CERT_MAX)}
            if holder:
                c["holder"] = holder
            items.append(c)
    doc = {"type": "certificate-batch", "day": day.isoformat(), "items": items}
    batch_check(doc, root)
    return doc


def batch_check(doc, root, now=None):
    """Each certificate is for one job of this Command Center, at most 24 hours, under this root, and not yet begun."""
    now = now or _now()
    items = doc.get("items") if isinstance(doc, dict) and doc.get("type") == "certificate-batch" else None
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_OUTSTANDING:
        raise ValueError(f"a batch is {{\"type\": \"certificate-batch\", \"items\": [1 to {MAX_OUTSTANDING} certificates]}}")
    serials = set()
    for c in items:
        if not isinstance(c, dict) or c.get("type") != "certificate":
            raise ValueError("every item of a batch is a certificate")
        signed_bytes(c)
        if not isinstance(c.get("for"), list) or len(c["for"]) != 1 or c["for"][0] not in BATCH_JOBS:
            raise ValueError(f"certificate {c.get('serial')}: for exactly one job of {', '.join(BATCH_JOBS)}")
        if c.get("root") != root:
            raise ValueError(f"certificate {c.get('serial')}: names another root than this group's key")
        nb, na = _parse_time(c.get("notBefore")), _parse_time(c.get("notAfter"))
        if nb is None or na is None or not nb < na or na - nb > CERT_MAX:
            raise ValueError(f"certificate {c.get('serial')}: notBefore < notAfter, at most 24 hours apart, strict times")
        if nb < now:
            raise ValueError(f"certificate {c.get('serial')}: its notBefore {c['notBefore']} has already passed ({_relative(nb, now)}): "
                             "a batch is for the days ahead")
        if not isinstance(c.get("scopes"), list) or not c["scopes"] or not all(isinstance(x, str) and x for x in c["scopes"]):
            raise ValueError(f"certificate {c.get('serial')}: scopes is a list of scopes")
        if not isinstance(c.get("key"), str) or len(c["key"]) != 43 or c.get("serial") in serials:
            raise ValueError("every certificate names a key (43 characters of base64url) and its own serial")
        serials.add(c["serial"])
    return items


def batch_digest(items):
    """The SHA-256 a holder confirms: over the SHA-256 of each certificate's signed bytes, in order."""
    return hashlib.sha256(b"".join(hashlib.sha256(signed_bytes(c)).digest() for c in items)).hexdigest()


def batch_describe(doc):
    items = doc["items"]
    lines = [f"You are asked to sign {len(items)} signer certificates in one session, for {doc.get('day')}:"]
    for n, c in enumerate(items, 1):
        lines.append(f"  {n:2}. {c['for'][0]:9} key {c['key']}  scopes {json.dumps(c['scopes'])}  {c['notBefore']} to {c['notAfter']}")
    digest = batch_digest(items)
    lines.append(f"SHA-256 of the batch (give it to batch sign --confirm): {digest}")
    return "\n".join(lines), digest


def _batch_comms(path, n):
    raw = _read(path)
    out = [dict() for _ in range(n)]
    for i, lst in raw.items():
        if not isinstance(lst, list) or len(lst) != n:
            raise ValueError(f"the commitments of holder {i} are not one per certificate")
        for k, v in enumerate(lst):
            out[k][int(i)] = (bytes.fromhex(v["hiding"]), bytes.fromhex(v["binding"]))
    return out


def _run_batch(args):
    if args.step == "make":
        keys = _read_strict(args.keys)
        day = datetime.date.fromisoformat(args.day) if args.day else (_now() + datetime.timedelta(days=1)).date()
        doc = batch_make(keys, args.root, day, args.holder)
        _write_new(args.out, doc, 0o644)
        print(batch_describe(doc)[0])
        return
    doc = _read_strict(args.batch if args.step != "show" else args.file)
    if args.step == "show":
        print(batch_describe(doc)[0])
        return
    if args.step == "commit":
        v, sh = _load_secret(args, args.share, "share")
        check_share_fresh(sh)
        items = batch_check(doc, b64u(bytes.fromhex(sh["group"])))
        if len(sh["outstanding"]) + len(items) > MAX_OUTSTANDING:
            sys.exit(f"refused: at most {MAX_OUTSTANDING} nonces may be outstanding; sign or discard first")
        if os.path.exists(args.out):
            sys.exit(f"refused: {args.out} exists")
        nonces, pub = [], []
        for _ in items:
            nn, comm = commit(dec_scalar(bytes.fromhex(sh["share"])))
            ctr = sh["nextCounter"]
            sh["nextCounter"] = ctr + 1
            sh["outstanding"][str(ctr)] = _commit_hash(*comm)
            nonces.append({"counter": ctr, "hiding": enc_scalar(nn[0]).hex(), "binding": enc_scalar(nn[1]).hex(),
                           "hidingCommitment": comm[0].hex(), "bindingCommitment": comm[1].hex()})
            pub.append({"hiding": comm[0].hex(), "binding": comm[1].hex(), "counter": ctr})
        _write_replace(args.share, v.dump("share", sh, {"id": sh["id"]}))  # the counters move before the nonces exist
        _write_new(args.out, v.dump("nonce-batch", {"id": sh["id"], "batch": batch_digest(items), "nonces": nonces},
                                    {"id": sh["id"], "counters": [x["counter"] for x in nonces]}))
        print(json.dumps({str(sh["id"]): pub}))
        return
    if args.step == "sign":
        text, digest = batch_describe(doc)
        print(text, file=sys.stderr)
        pw = _passphrase(args)
        try:
            v, sh = Vault.load(pw, _read(args.share), "share")
            _, nb = Vault.load(pw, _read(args.nonce), "nonce-batch")
        except ValueError as e:
            sys.exit(f"refused: {e}")
        check_share_fresh(sh)
        group = bytes.fromhex(sh["group"])
        items = batch_check(doc, b64u(group))
        if args.confirm.lower() != digest:
            sys.exit("refused: --confirm does not match the SHA-256 of this batch (run `batch show` and read it)")
        i = sh["id"]
        if nb["id"] != i:
            sys.exit("refused: the nonce file is another holder's")
        if nb["batch"] != digest or len(nb["nonces"]) != len(items):
            sys.exit("refused: these nonces were made for another batch")
        comms = _batch_comms(args.commitments, len(items))
        for n in nb["nonces"]:
            mine = (bytes.fromhex(n["hidingCommitment"]), bytes.fromhex(n["bindingCommitment"]))
            if sh["outstanding"].get(str(n["counter"])) != _commit_hash(*mine):
                sys.exit(f"refused: nonce counter {n['counter']} was already used or never issued (a reused nonce leaks the share)")
        zs = []
        for k, (c, n) in enumerate(zip(items, nb["nonces"])):
            mine = (bytes.fromhex(n["hidingCommitment"]), bytes.fromhex(n["bindingCommitment"]))
            if comms[k].get(i) != mine:
                sys.exit(f"refused: the commitment listed for me for certificate {k + 1} is not this nonce's")
            if len(comms[k]) < sh["t"]:
                sys.exit(f"refused: need at least {sh['t']} signers")
            zs.append(enc_scalar(sign_share(i, dec_scalar(bytes.fromhex(sh["share"])), (dec_scalar(bytes.fromhex(n["hiding"])),
                      dec_scalar(bytes.fromhex(n["binding"]))), comms[k], group, signed_bytes(c))).hex())
        for n in nb["nonces"]:
            del sh["outstanding"][str(n["counter"])]
        _write_replace(args.share, v.dump("share", sh, {"id": i}))
        erase(args.nonce)
        print(json.dumps({str(i): zs}))
        return
    if args.step == "aggregate":
        group = _read(args.group)
        if group.get("type") != "frost-group":
            t = group["transcript"]
            group = {"key": t["groupKey"], "t": t["t"], "n": t["n"], "commitments": t["commitments"]}
        pk = bytes.fromhex(group["key"])
        items = doc.get("items") or []
        comms = _batch_comms(args.commitments, len(items))
        raw = _read(args.shares)
        out = []
        for k, c in enumerate(items):
            zs = {int(i): dec_scalar(bytes.fromhex(v[k])) for i, v in raw.items()}
            if len(zs) < group["t"]:
                sys.exit(f"refused: need {group['t']} signature shares")
            msg = signed_bytes(c)
            try:
                sig = aggregate(comms[k], zs, pk, msg, public_shares_of(group))
            except BadSigners as e:
                sys.exit(f"ABORT at certificate {k + 1}: {e}")
            if not verify(pk, msg, sig):
                sys.exit(f"certificate {k + 1}: the signature does not verify")
            out.append({"certificate": c, "signature": b64u(sig)})
        _write_new(args.out, out, 0o644)
        print(f"{len(out)} certificates signed: {args.out}")


# ---------------------------------------------------------------- command line
def _add_pass(p):
    p.add_argument("--passphrase-fd", type=int, help="read the passphrase (one line) from this file descriptor")
    p.add_argument("--passphrase-env", metavar="NAME", help="read the passphrase from this environment variable (tests)")


def main(argv):
    ap = argparse.ArgumentParser(prog="frost.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("selftest")
    dk = sub.add_parser("dkg", help="distributed key generation, no dealer")
    dsub = dk.add_subparsers(dest="step", required=True)
    r1 = dsub.add_parser("round1")
    r1.add_argument("--id", type=int, required=True)
    r1.add_argument("--t", type=int, default=5)
    r1.add_argument("--n", type=int, default=9)
    r1.add_argument("--ceremony", required=True, help="the ceremony ID every holder uses")
    r1.add_argument("--dir", required=True)
    r1.add_argument("--state", required=True)
    _add_pass(r1)
    r2 = dsub.add_parser("round2")
    r2.add_argument("--state", required=True)
    r2.add_argument("--dir", required=True)
    _add_pass(r2)
    fi = dsub.add_parser("finalize")
    fi.add_argument("--state", required=True)
    fi.add_argument("--dir", required=True)
    fi.add_argument("--share-out", required=True)
    _add_pass(fi)
    tr = dsub.add_parser("transcript")
    tr.add_argument("--dir", required=True)
    cc = dsub.add_parser("check-complaint")
    cc.add_argument("--dir", required=True)
    cc.add_argument("--complaint", required=True)
    vs = sub.add_parser("verify-share")
    vs.add_argument("--share", required=True)
    vs.add_argument("--group", required=True, help="transcript.json (full check) or group.json")
    _add_pass(vs)
    d = sub.add_parser("deal", help="INSECURE trusted dealer, tests only")
    d.add_argument("--insecure-test-only", action="store_true")
    d.add_argument("--t", "--k", dest="t", type=int, default=5)
    d.add_argument("--n", type=int, default=9)
    d.add_argument("--out", required=True)
    _add_pass(d)
    for name in ("message", "show"):
        sub.add_parser(name).add_argument("file")
    cr = sub.add_parser("ceremony", help="the record of a ceremony, for the log")
    cr.add_argument("--kind", required=True, choices=CEREMONY_KINDS)
    cr.add_argument("--transcript", required=True)
    cr.add_argument("--out", required=True)
    c = sub.add_parser("commit")
    c.add_argument("--share", required=True)
    c.add_argument("--out", required=True)
    _add_pass(c)
    s = sub.add_parser("sign")
    for a in ("--share", "--nonce", "--commitments", "--message", "--confirm"):
        s.add_argument(a, required=True)
    _add_pass(s)
    g = sub.add_parser("aggregate")
    for a in ("--group", "--commitments", "--shares", "--message"):
        g.add_argument(a, required=True)
    bt = sub.add_parser("batch", help="the next day's certificates in one session")
    bsub = bt.add_subparsers(dest="step", required=True)
    bm = bsub.add_parser("make")
    bm.add_argument("--keys", required=True)
    bm.add_argument("--root", required=True, help="the root group key, base64url")
    bm.add_argument("--day", help="YYYY-MM-DD (default: tomorrow, UTC)")
    bm.add_argument("--holder", help="the name the certificates give the key holder")
    bm.add_argument("--out", required=True)
    bsub.add_parser("show").add_argument("file")
    bc = bsub.add_parser("commit")
    for a in ("--share", "--batch", "--out"):
        bc.add_argument(a, required=True)
    _add_pass(bc)
    bs = bsub.add_parser("sign")
    for a in ("--share", "--nonce", "--commitments", "--batch", "--confirm"):
        bs.add_argument(a, required=True)
    _add_pass(bs)
    ba = bsub.add_parser("aggregate")
    for a in ("--group", "--commitments", "--shares", "--batch", "--out"):
        ba.add_argument(a, required=True)
    args = ap.parse_args(argv)
    try:
        return _run(args)
    except DkgCheater as e:
        sys.exit(str(e))
    except ValueError as e:
        sys.exit(f"refused: {e}")


def _read_strict(path):
    with open(path, encoding="utf-8") as f:
        return loads_strict(f.read())


def _message_obj(path):
    obj = _read_strict(path)
    signed_bytes(obj)
    return obj


def _run(args):
    if args.cmd == "selftest":
        return selftest()
    if args.cmd == "dkg":
        return _run_dkg(args)
    if args.cmd == "batch":
        return _run_batch(args)
    if args.cmd == "deal":
        if not args.insecure_test_only:
            sys.exit("refused: a trusted dealer holds the whole root key. Use `frost.py dkg`. "
                     "For tests only: deal --insecure-test-only")
        if not 2 <= args.t <= args.n <= 255:
            sys.exit("need 2 <= t <= n <= 255")
        pw = _passphrase(args)
        os.makedirs(args.out, exist_ok=True)
        pk, shares, comms = deal(args.t, args.n)
        v = Vault(pw)
        pub = {j: encode_point(_mulb(sh)).hex() for j, sh in shares.items()}
        group = {"type": "frost-group", "ceremony": "insecure-dealer", "t": args.t, "n": args.n, "key": pk.hex(),
                 "keyBase64url": b64u(pk), "commitments": comms, "publicShares": {str(j): x for j, x in pub.items()},
                 "transcriptSha256": ""}
        _write_public(os.path.join(args.out, "group.json"), group)
        expires = (_now() + SHARE_LIFE).strftime("%Y-%m-%dT%H:%M:%SZ")
        for i, sh in shares.items():
            obj = {"id": i, "share": enc_scalar(sh).hex(), "group": pk.hex(), "t": args.t, "n": args.n,
                   "ceremony": "insecure-dealer", "transcriptSha256": "", "nextCounter": 0, "outstanding": {}, "notAfter": expires}
            _write_new(os.path.join(args.out, f"share-{i}.enc"), v.dump("share", obj, {"id": i}))
        print(f"INSECURE test group key: {b64u(pk)}")
    elif args.cmd == "verify-share":
        _, sh = _load_secret(args, args.share, "share")
        key = share_public_check(sh, _read(args.group))
        print(f"share {sh['id']} matches the published commitments of group key {b64u(bytes.fromhex(key))}")
    elif args.cmd == "message":
        sys.stdout.buffer.write(signed_bytes(_read_strict(args.file)))
    elif args.cmd == "show":
        print(describe(_read_strict(args.file))[0])
    elif args.cmd == "ceremony":
        obj = ceremony_record(args.kind, args.transcript)
        _write_new(args.out, obj, 0o644)
        print(describe(obj)[0])
    elif args.cmd == "commit":
        v, sh = _load_secret(args, args.share, "share")
        check_share_fresh(sh)
        if len(sh["outstanding"]) >= MAX_OUTSTANDING:
            sys.exit(f"refused: {MAX_OUTSTANDING} nonces are outstanding; sign or discard first")
        if os.path.exists(args.out):
            sys.exit(f"refused: {args.out} exists")
        nonces, comm = commit(dec_scalar(bytes.fromhex(sh["share"])))
        ctr = sh["nextCounter"]
        sh["nextCounter"] = ctr + 1
        sh["outstanding"][str(ctr)] = _commit_hash(*comm)
        _write_replace(args.share, v.dump("share", sh, {"id": sh["id"]}))  # the counter moves before the nonce exists
        _write_new(args.out, v.dump("nonce", {"id": sh["id"], "counter": ctr, "hiding": enc_scalar(nonces[0]).hex(),
                                              "binding": enc_scalar(nonces[1]).hex(), "hidingCommitment": comm[0].hex(),
                                              "bindingCommitment": comm[1].hex()}, {"id": sh["id"], "counter": ctr}))
        print(json.dumps({str(sh["id"]): {"hiding": comm[0].hex(), "binding": comm[1].hex(), "counter": ctr}}))
    elif args.cmd == "sign":
        obj = _message_obj(args.message)
        text, digest, msg = describe(obj)
        print(text, file=sys.stderr)
        if obj["type"] == "restore":
            check_restore_dates(obj)
        if obj["type"] in CHECKS:
            CHECKS[obj["type"]](obj)
        if args.confirm.lower() != digest:
            sys.exit("refused: --confirm does not match the SHA-256 of this message (run `show` and read it)")
        pw = _passphrase(args)
        try:
            v, sh = Vault.load(pw, _read(args.share), "share")
            _, nn = Vault.load(pw, _read(args.nonce), "nonce")
        except ValueError as e:
            sys.exit(f"refused: {e}")
        check_share_fresh(sh)
        i = sh["id"]
        comms = _comms_file(args.commitments)
        if nn["id"] != i:
            sys.exit("refused: the nonce file is another holder's")
        mine = (bytes.fromhex(nn["hidingCommitment"]), bytes.fromhex(nn["bindingCommitment"]))
        if sh["outstanding"].get(str(nn["counter"])) != _commit_hash(*mine):
            sys.exit(f"refused: nonce counter {nn['counter']} was already used or never issued (a reused nonce leaks the share)")
        if comms.get(i) != mine:
            sys.exit("refused: the commitment listed for me in the commitments file is not this nonce's")
        if len(comms) < sh["t"]:
            sys.exit(f"refused: need at least {sh['t']} signers")
        z = sign_share(i, dec_scalar(bytes.fromhex(sh["share"])), (dec_scalar(bytes.fromhex(nn["hiding"])),
                       dec_scalar(bytes.fromhex(nn["binding"]))), comms, bytes.fromhex(sh["group"]), msg)
        del sh["outstanding"][str(nn["counter"])]
        _write_replace(args.share, v.dump("share", sh, {"id": i}))
        erase(args.nonce)
        print(json.dumps({str(i): enc_scalar(z).hex()}))
    elif args.cmd == "aggregate":
        group = _read(args.group)
        if group.get("type") != "frost-group":
            group = _read(args.group)["transcript"]
            group = {"key": group["groupKey"], "t": group["t"], "n": group["n"], "commitments": group["commitments"]}
        comms = _comms_file(args.commitments)
        zs = {int(i): dec_scalar(bytes.fromhex(v)) for i, v in _read(args.shares).items()}
        if len(zs) < group["t"]:
            sys.exit(f"refused: need {group['t']} signature shares")
        msg = signed_bytes(_read_strict(args.message))
        pk = bytes.fromhex(group["key"])
        try:
            sig = aggregate(comms, zs, pk, msg, public_shares_of(group))
        except BadSigners as e:
            sys.exit(f"ABORT: {e}")
        if not verify(pk, msg, sig):
            sys.exit("the signature does not verify: a share or a commitment is wrong")
        print(b64u(sig))


def _run_dkg(args):
    if args.step == "round1":
        hp = os.path.join(args.dir, "holders.json")
        if not os.path.exists(hp):
            sys.exit(f"refused: name the {args.n} key holders first, in {hp} (organisation, jurisdiction, name each)")
        holders_check(_read_strict(hp), args.n)
        pw = _passphrase(args)
        os.makedirs(args.dir, exist_ok=True)
        state, pkg = dkg_round1(args.id, args.t, args.n, args.ceremony)
        _write_new(args.state, Vault(pw).dump("dkg-state", state, {"id": args.id, "ceremony": args.ceremony}))
        _write_public(os.path.join(args.dir, f"round1-{args.id}.json"), pkg)
        print(f"round1-{args.id}.json SHA-256 {hashlib.sha256(jcs(pkg).encode()).hexdigest()} (read it out to the recorder)")
    elif args.step == "round2":
        _, st = _load_secret(args, args.state, "dkg-state")
        pkg = dkg_round2(st, _folder(args.dir, "round1"))
        _write_public(os.path.join(args.dir, f"round2-{st['id']}.json"), pkg)
        print(f"round2-{st['id']}.json SHA-256 {hashlib.sha256(jcs(pkg).encode()).hexdigest()} (read it out to the recorder): "
              f"shares for {len(pkg['shares'])} holders, encrypted to each")
    elif args.step == "finalize":
        pw = _passphrase(args)
        try:
            _, st = Vault.load(pw, _read(args.state), "dkg-state")
        except ValueError as e:
            sys.exit(f"{args.state}: {e}")
        holders = holders_check(_read_strict(os.path.join(args.dir, "holders.json")), st["n"])
        try:
            share, group, doc = dkg_finalize(st, _folder(args.dir, "round1"), _folder(args.dir, "round2"), holders)
        except DkgCheater as e:
            if e.complaint:
                path = os.path.join(args.dir, f"complaint-{st['id']}-against-{e.who}.json")
                _write_public(path, e.complaint)
                sys.exit(f"{e}\nComplaint written: {path} (anyone can check it with `dkg check-complaint`)")
            raise
        expires = holders["notAfter"]          # the same for every holder: it is in the transcript
        share["notAfter"] = group["notAfter"] = expires
        _write_public(os.path.join(args.dir, "transcript.json"), doc)
        _write_public(os.path.join(args.dir, "group.json"), group)
        _write_new(args.share_out, Vault(pw).dump("share", share, {"id": share["id"]}))
        erase(args.state)
        print(f"Holder {share['id']}: share verified against every sender's commitments and stored encrypted.")
        print(f"Group key (pin as card.brain.root.key and CC_ROOT key): {group['keyBase64url']}")
        print(f"Transcript SHA-256 (every holder must read out the same): {doc['sha256']}")
        print(f"The share expires at {expires}, with the root's yearly renewal.")
    elif args.step == "transcript":
        doc = _read(os.path.join(args.dir, "transcript.json")) if os.path.exists(os.path.join(args.dir, "transcript.json")) else None
        p1, p2 = _folder(args.dir, "round1"), _folder(args.dir, "round2")
        any1 = next(iter(p1.values()))
        hp = os.path.join(args.dir, "holders.json")
        holders = holders_check(_read_strict(hp), any1["n"]) if os.path.exists(hp) else None
        rebuilt, digest = build_transcript(p1, p2, any1["t"], any1["n"], any1["ceremony"], holders)
        if doc is not None and (doc.get("sha256") != digest or jcs(doc["transcript"]) != jcs(rebuilt["transcript"])):
            sys.exit("transcript.json does NOT match the round files")
        if doc is None:
            _write_public(os.path.join(args.dir, "transcript.json"), rebuilt)
        print(f"transcript checked: group key {rebuilt['transcript']['groupKeyBase64url']}, SHA-256 {digest}")
    elif args.step == "check-complaint":
        cp = _read(args.complaint)
        who, why = check_complaint(cp, _folder(args.dir, "round1"), _folder(args.dir, "round2"))
        guilty = cp["accused"] if who == "accused" else cp["accuser"]
        print(f"holder {guilty} cheated: {why}")


# ---------------------------------------------------------------- self-test
def _rfc_vectors():
    hx = bytes.fromhex
    sk = int.from_bytes(hx("7b1c33d3f5291d85de664833beb1ad469f7fb6025a0ec78b3a790c6e13a98304"), "little")
    a1 = int.from_bytes(hx("178199860edd8c62f5212ee91eff1295d0d670ab4ed4506866bae57e7030b204"), "little")
    pk, shares, _ = deal(2, 3, sk, [a1])
    assert pk.hex() == "15d21ccd7ee42959562fc8aa63224c8851fb3ec85a3faf66040d380fb9738673", "group public key"
    want = {1: "929dcc590407aae7d388761cddb0c0db6f5627aea8e217f4a033f2ec83d93509",
            2: "a91e66e012e4364ac9aaa405fcafd370402d9859f7b6685c07eed76bf409e80d",
            3: "d3cb090a075eb154e82fdb4b3cb507f110040905468bb9c46da8bdea643a9a02"}
    for i, w in want.items():
        assert enc_scalar(shares[i]).hex() == w, f"share {i}"
    msg = hx("74657374")
    rnd = {1: ("0fd2e39e111cdc266f6c0f4d0fd45c947761f1f5d3cb583dfcb9bbaf8d4c9fec", "69cd85f631d5f7f2721ed5e40519b1366f340a87c2f6856363dbdcda348a7501"),
           3: ("86d64a260059e495d0fb4fcc17ea3da7452391baa494d4b00321098ed2a0062f", "13e6b25afb2eba51716a9a7d44130c0dbae0004a9ef8d7b5550c8a0e07c61775")}
    nonces, comms = {}, {}
    for i, (h, b) in rnd.items():
        nonces[i], comms[i] = commit(shares[i], hx(h), hx(b))
    assert enc_scalar(nonces[1][0]).hex() == "812d6104142944d5a55924de6d49940956206909f2acaeedecda2b726e630407", "P1 hiding nonce"
    assert enc_scalar(nonces[1][1]).hex() == "b1110165fc2334149750b28dd813a39244f315cff14d4e89e6142f262ed83301", "P1 binding nonce"
    assert enc_scalar(nonces[3][0]).hex() == "c256de65476204095ebdc01bd11dc10e57b36bc96284595b8215222374f99c0e", "P3 hiding nonce"
    assert enc_scalar(nonces[3][1]).hex() == "243d71944d929063bc51205714ae3c2218bd3451d0214dfb5aeec2a90c35180d", "P3 binding nonce"
    assert comms[1][0].hex() == "b5aa8ab305882a6fc69cbee9327e5a45e54c08af61ae77cb8207be3d2ce13de3", "P1 hiding commitment"
    assert comms[1][1].hex() == "67e98ab55aa310c3120418e5050c9cf76cf387cb20ac9e4b6fdb6f82a469f932", "P1 binding commitment"
    assert comms[3][0].hex() == "cfbdb165bd8aad6eb79deb8d287bcc0ab6658ae57fdcc98ed12c0669e90aec91", "P3 hiding commitment"
    assert comms[3][1].hex() == "7487bc41a6e712eea2f2af24681b58b1cf1da278ea11fe4e8b78398965f13552", "P3 binding commitment"
    bfi = ("15d21ccd7ee42959562fc8aa63224c8851fb3ec85a3faf66040d380fb9738673504df914fa965023fb75c25ded4bb260f417de6d32e5c442c"
           "6ba313791cc9a4948d6273e8d3511f93348ea7a708a9b862bc73ba2a79cfdfe07729a193751cbc973af46d8ac3440e518d4ce440a0e7d4ad5f62ca8940f32de6d8dc00fc12"
           "c660b817d587d82f856d277ce6473cae6d2f5763f7da2e8b4d799a3f3e725d4522ec7")
    prefix = pk + H4(msg) + H5(_commitment_list(comms))
    assert (prefix + enc_scalar(1)).hex() == bfi + "01" + "00" * 31, "P1 binding factor input"
    assert (prefix + enc_scalar(3)).hex() == bfi + "03" + "00" * 31, "P3 binding factor input"
    f = binding_factors(pk, comms, msg)
    assert enc_scalar(f[1]).hex() == "f2cb9d7dd9beff688da6fcc83fa89046b3479417f47f55600b106760eb3b5603", "P1 binding factor"
    assert enc_scalar(f[3]).hex() == "b087686bf35a13f3dc78e780a34b0fe8a77fef1b9938c563f5573d71d8d7890f", "P3 binding factor"
    z = {i: sign_share(i, shares[i], nonces[i], comms, pk, msg) for i in rnd}
    assert enc_scalar(z[1]).hex() == "001719ab5a53ee1a12095cd088fd149702c0720ce5fd2f29dbecf24b7281b603", "P1 signature share"
    assert enc_scalar(z[3]).hex() == "bd86125de990acc5e1f13781d8e32c03a9bbd4c53539bbc106058bfd14326007", "P3 signature share"
    pub = {i: encode_point(_mulb(shares[i])) for i in rnd}
    sig = aggregate(comms, z, pk, msg, pub)
    assert sig.hex() == ("36282629c383bb820a88b71cae937d41f2f2adfcc3d02e55507e2fb9e2dd3cbe"
                         "bd9d2b0844e49ae0f3fa935161e1419aab7b47d21a37ebeae1f17d4987b3160b"), "final signature"
    assert verify(pk, msg, sig)


def _external_verify(pk, msg, sig):
    """Check with the `cryptography` package (OpenSSL) if it is installed; None if it is not."""
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        from cryptography.exceptions import InvalidSignature
    except ImportError:
        return None
    try:
        Ed25519PublicKey.from_public_bytes(pk).verify(sig, msg)
        return True
    except InvalidSignature:
        return False


def _expect_exit(fn, needle):
    try:
        fn()
    except SystemExit as e:
        assert needle in str(e.code), f"expected {needle!r}, got {e.code!r}"
        return str(e.code)
    raise AssertionError(f"expected a refusal containing {needle!r}")


def _quiet(fn, *a):
    import contextlib, io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
        r = fn(*a)
    return r, buf.getvalue()


def selftest():
    """RFC 9591 Appendix E.1 (every vector); the DKG 5 of 9 through the command line with encrypted files;
    three signer sets give plain Ed25519 signatures (own verify, and OpenSSL via `cryptography` if present);
    4 of 9 cannot sign; a share that does not match its commitments is rejected and its sender named (and the
    complaint is checkable by anyone, and a false complaint names the accuser); a bad round-1 proof names its
    sender; a bad signature share names its signer; a reused nonce (copied nonce file) is refused; a wrong
    passphrase fails; a changed message fails; a wrong --confirm, a missing or foreign "type", and the dealer
    without its flag are refused; holders not spread over three organisations and two jurisdictions are refused; a
    key-holder change waits 72 hours; a ceremony record is signed; an expired share signs nothing. Constant-time is
    NOT claimed: offline use only."""
    import time
    global _CLOCK
    t0 = time.time()
    _CLOCK = datetime.datetime(2026, 11, 19, 10, 1, tzinfo=datetime.timezone.utc)  # the holder's clock in these tests
    try:
        _selftest_all()
    finally:
        _CLOCK = None
    print(f"({time.time() - t0:.1f} s)")


def _selftest_all():
    _rfc_vectors()
    checked_ext = []
    # ---- CC-4.2.1: 5 of 9 from the dealer, through the library (what governance.py uses); 4 of 9 sign nothing.
    pk9, sh9, _ = deal(5, 9)
    m = signed_bytes({"type": "restore", "id": "r1", "cut": "test", "scope": "all"})
    assert verify(pk9, m, ceremony({i: sh9[i] for i in [1, 2, 3, 4, 5]}, pk9, m))
    try:
        ceremony({i: sh9[i] for i in [1, 2, 3, 4]}, pk9, m)
        raise AssertionError("4 of 9 must not produce a valid signature")
    except ValueError:
        pass

    tmp = tempfile.mkdtemp(prefix="frost-selftest-")
    try:
        _selftest_files(tmp, checked_ext)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ext = {True: "; also verified by OpenSSL (cryptography)", None: "; `cryptography` not installed, own verify only"}[
        None if not checked_ext else True]
    print("FROST(Ed25519, SHA-512): RFC 9591 test vectors pass; 5-of-9 signatures verify as Ed25519; 4 of 9 cannot sign; "
          "DKG 5 of 9 with no dealer, 3 signer sets" + ext + "; a bad DKG share names its sender; a bad "
          "signature share names its signer; a reused nonce is refused; a wrong passphrase fails; a changed "
          "message fails; refuses a restore dated 4 days ago, or whose notBefore has passed; message files are "
          "strict JSON with strict times; a batch signs the next day's 10 certificates in one session and refuses a "
          "day already begun, a wrong digest, a changed batch, a certificate over 24 hours and a reused nonce; "
          "the key generation is refused unless the 9 holders are in three organisations and two jurisdictions, none "
          "with more than 3; a key-holder change waits 72 hours; a revocation carries its certificate's notAfter; ceremony records are signed for the log; an expired "
          "share signs nothing. Not constant-time: offline use only.")


def _selftest_files(tmp, checked_ext):
    n, t, cid = 9, 5, "selftest-ceremony"
    pub = os.path.join(tmp, "public")
    env = {i: f"FROST_SELFTEST_PW_{i}" for i in range(1, n + 1)}
    for i, name in env.items():
        os.environ[name] = f"holder {i} passphrase"
    pw = lambda i: ["--passphrase-env", env[i]]  # noqa: E731
    st = lambda i: os.path.join(tmp, f"state-{i}.enc")  # noqa: E731
    shf = lambda i: os.path.join(tmp, f"share-{i}.enc")  # noqa: E731
    nf = lambda tag, i: os.path.join(tmp, f"nonce-{tag}-{i}.enc")  # noqa: E731

    def cli(*argv):
        return _quiet(main, list(argv))[1]

    def refused(needle, *argv):
        return _expect_exit(lambda: _quiet(main, list(argv)), needle)

    def put(name, obj):
        path = os.path.join(tmp, name)
        with open(path, "w") as f:
            json.dump(obj, f)
        return path

    try:
        # ---- A cheating DKG, through the library: holder 4 sends holder 7 a share off its commitments.
        # CC-4.2.3: each holder checks the shares sent to it against the senders' published commitments.
        bad = os.path.join(tmp, "bad")
        os.makedirs(bad)
        states = {}
        for i in range(1, n + 1):
            states[i], pkg = dkg_round1(i, t, n, cid)
            _write_public(os.path.join(bad, f"round1-{i}.json"), pkg)
        r1 = _folder(bad, "round1")
        for i in range(1, n + 1):
            _write_public(os.path.join(bad, f"round2-{i}.json"), dkg_round2(states[i], r1, tamper={7: 1} if i == 4 else None))
        r2 = _folder(bad, "round2")
        try:
            dkg_finalize(states[7], r1, r2)
            raise AssertionError("a share off its commitments must be rejected")
        except DkgCheater as e:
            assert e.who == 4 and "holder 4 cheated" in str(e), str(e)
            assert check_complaint(e.complaint, r1, r2)[0] == "accused", "the complaint convicts the sender"
        dkg_finalize(states[6], r1, r2)  # holder 6 got only honest shares
        # A false complaint (holder 7 accuses honest holder 5) names the accuser.
        s_point, proof = _dleq_prove(dec_scalar(bytes.fromhex(states[7]["dh"])), decode_point(bytes.fromhex(r1[5]["dhKey"])), cid)
        false = {"type": "frost-dkg-complaint", "ceremony": cid, "accuser": 7, "accused": 5, "reason": "lie",
                 "pairPoint": s_point.hex(), "proof": proof}
        assert check_complaint(false, r1, r2)[0] == "accuser", "a false complaint convicts the accuser"
        # A forged proof of knowledge names its sender.
        r1x = dict(r1)
        r1x[3] = dict(r1[3], proof={"R": r1[3]["proof"]["R"], "mu": enc_scalar(5).hex()})
        try:
            check_round1(r1x, t, n, cid)
            raise AssertionError("a bad proof of knowledge must be rejected")
        except DkgCheater as e:
            assert e.who == 3

        # ---- The holders first: CC-4.2.2, at least three organisations and two jurisdictions, none with more than 3.
        os.makedirs(pub)
        hpath = os.path.join(pub, "holders.json")
        orgs = [("Org A", "CH"), ("Org A", "CH"), ("Org A", "CH"), ("Org B", "DE"), ("Org B", "DE"), ("Org B", "DE"),
                ("Org C", "US"), ("Org C", "US"), ("Org C", "US")]
        holders = {"type": "frost-holders", "notAfter": "2027-11-19T00:00:00Z",
                   "holders": {str(i + 1): {"organisation": o, "jurisdiction": j, "name": f"Holder {i + 1}"} for i, (o, j) in enumerate(orgs)}}
        refused("name the 9 key holders first", "dkg", "round1", "--id", "1", "--ceremony", cid, "--dir", pub, "--state", st(1), *pw(1))
        bad_spreads = (
            ("at least three organisations", lambda h: [x.update(organisation="Org A") for k, x in h.items() if int(k) > 6]),
            ("more than 3 shares", lambda h: h["4"].update(organisation="Org A")),
            ("two jurisdictions", lambda h: [x.update(jurisdiction="CH") for x in h.values()]),
            ("an organisation, a jurisdiction and a name", lambda h: h["9"].pop("jurisdiction")),
        )
        for needle, spoil in bad_spreads:
            spoilt = json.loads(json.dumps(holders))
            spoil(spoilt["holders"])
            with open(hpath, "w") as f:
                json.dump(spoilt, f)
            refused(needle, "dkg", "round1", "--id", "1", "--ceremony", cid, "--dir", pub, "--state", st(1), *pw(1))
        for na in ("2028-11-25T00:00:00Z", "2026-11-18T00:00:00Z"):
            with open(hpath, "w") as f:
                json.dump(dict(holders, notAfter=na), f)
            refused("yearly renewal", "dkg", "round1", "--id", "1", "--ceremony", cid, "--dir", pub, "--state", st(1), *pw(1))
        assert not os.path.exists(st(1)), "nothing is made for a refused spread"
        with open(hpath, "w") as f:
            json.dump(holders, f)

        # ---- The honest DKG, 5 of 9, every step through the command line, every secret file encrypted.
        # CC-4.2.3: no dealer, no party ever holds the whole key; each holder checks its share (verify-share).
        # CC-4.2.4: every share is stored only encrypted, and a wrong passphrase does not open it.
        for i in range(1, n + 1):
            cli("dkg", "round1", "--id", str(i), "--ceremony", cid, "--dir", pub, "--state", st(i), *pw(i))
        for i in range(1, n + 1):
            cli("dkg", "round2", "--state", st(i), "--dir", pub, *pw(i))
        digests = set()
        for i in range(1, n + 1):
            out = cli("dkg", "finalize", "--state", st(i), "--dir", pub, "--share-out", shf(i), *pw(i))
            digests.add(next(ln for ln in out.splitlines() if ln.startswith("Transcript SHA-256")).split()[-1])
            assert not os.path.exists(st(i)), "the state file is erased"
        assert len(digests) == 1, "every holder sees the same transcript"
        for i in range(1, n + 1):
            raw = open(shf(i)).read()
            secret_hex = Vault.load(os.environ[env[i]], json.loads(raw), "share")[1]["share"]
            assert secret_hex not in raw and "box" in json.loads(raw), "no share in the clear"
        cli("dkg", "transcript", "--dir", pub)
        tpath, group_path = os.path.join(pub, "transcript.json"), os.path.join(pub, "group.json")
        doc = _read(tpath)
        assert hashlib.sha256(jcs(doc["transcript"]).encode()).hexdigest() == doc["sha256"] == digests.pop()
        assert doc["transcript"]["holders"]["holders"] == holders["holders"], "the named holders are in the transcript"
        assert _read(group_path_ := os.path.join(pub, "group.json"))["notAfter"] == holders["notAfter"], group_path_
        group = _read(group_path)
        pk = bytes.fromhex(group["key"])
        for i in range(1, n + 1):
            cli("verify-share", "--share", shf(i), "--group", tpath, *pw(i))
        cli("verify-share", "--share", shf(1), "--group", group_path, *pw(1))
        refused("wrong passphrase", "verify-share", "--share", shf(1), "--group", group_path, *pw(2))
        # A share that does not match the published commitments is rejected by its holder.
        _, s1 = Vault.load(os.environ[env[1]], _read(shf(1)), "share")
        try:
            share_public_check(dict(s1, share=enc_scalar(dec_scalar(bytes.fromhex(s1["share"])) + 1).hex()), doc)
            raise AssertionError("a changed share must not verify")
        except ValueError:
            pass

        # ---- Signing a restore.
        # CC-4.2.5: the tool shows the message in plain words, every date against the holder's clock, and the earliest lift.
        restore = {"type": "restore", "id": "rst-1", "cut": "cut-42", "scope": "all", "at": "2026-11-19T10:00:00Z",
                   "notBefore": "2026-11-22T10:00:00Z", "notAfter": "2026-11-29T10:00:00Z", "epoch": 1,
                   "review": "sha256:" + "ab" * 32}
        mpath = put("restore.json", restore)
        text, digest, msg = describe(restore)
        assert "72 hours" in text and "cut-42" in text and msg.startswith(b"HEART-v1/restore\0{")
        assert digest in cli("show", mpath)
        # Every date against the holder's clock, and the earliest lift (API Standard 7.4 rule 14).
        assert "1 minute ago" in text and "in 3 days" in text and "Earliest lift" in text and "first witnessed" in text, text
        assert "REFUSED" not in text

        # ---- refuses a restore dated 4 days ago, or whose notBefore has passed, or with lenient times or JSON.
        # CC-4.2.5: it refuses to sign a restore dated more than 10 minutes from the holder's clock.
        old = put("old.json", dict(restore, at="2026-11-15T10:00:00Z", notBefore="2026-11-18T10:00:00Z"))
        why = refused("more than 10 minutes", "sign", "--share", shf(1), "--nonce", nf("x", 1), "--commitments", mpath,
                      "--message", old, "--confirm", describe(_read(old))[1], *pw(1))
        assert "4 days ago" in why, why
        assert "REFUSED TO SIGN" in cli("show", old) and "4 days ago" in cli("show", old)
        ahead = put("ahead.json", dict(restore, at="2026-11-19T10:12:00Z"))
        refused("more than 10 minutes", "sign", "--share", shf(1), "--nonce", nf("x", 1), "--commitments", mpath,
                "--message", ahead, "--confirm", describe(_read(ahead))[1], *pw(1))
        passed = put("passed.json", dict(restore, at="2026-11-19T09:55:00Z", notBefore="2026-11-19T09:58:00Z"))
        refused("already passed", "sign", "--share", shf(1), "--nonce", nf("x", 1), "--commitments", mpath,
                "--message", passed, "--confirm", describe(_read(passed))[1], *pw(1))
        check_restore_dates(dict(restore, at="2026-11-19T09:51:00Z"))  # exactly 10 minutes back: fine
        for good_time in ("1970-01-01T00:00:00Z", "9999-12-31T23:59:59.999999999Z"):
            assert _parse_time(good_time) is not None, good_time
        for bad_time in ("2026-11-19T10:00:00+00:00", "2026-02-30T10:00:00Z", "2026-11-19 10:00:00Z", "2026-11-19T10:00:00.1234567890Z",
                         "1969-12-31T23:59:59Z", "0000-01-01T00:00:00Z", "0001-01-01T00:00:00Z"):
            assert _parse_time(bad_time) is None, bad_time
            try:
                check_restore_dates(dict(restore, at=bad_time))
                raise AssertionError("a lenient time must be refused")
            except ValueError:
                pass
        dup = os.path.join(tmp, "dup.json")
        with open(dup, "w") as f:
            f.write(json.dumps(restore)[:-1] + ', "scope": "device:x.y"}')
        refused("appears twice", "show", dup)
        for text_ in ('{"type": "restore", "epoch": 1.0}', '{"type": "restore", "epoch": 1e2}', '{"type": "restore", "id": "\\ud800"}', '{"type": "restore", "epoch": -0}'):
            try:
                loads_strict(text_)
                raise AssertionError(f"must refuse {text_}")
            except ValueError:
                pass
        rv = {"type": "revoke", "serial": "00000000-0000-4000-8000-000000000001", "at": "2026-11-19T10:00:00Z",
              "notAfter": "2026-11-20T10:00:00Z"}
        shown = describe(rv)[0]
        assert signed_bytes(rv).startswith(b"HEART-v1/revoke\0{") and b'"notAfter":"2026-11-20T10:00:00Z"' in signed_bytes(rv)
        assert "REVOKE" in shown and "2026-11-20T10:00:00Z" in shown and "REFUSED" not in shown, shown
        # A revocation without notAfter, or with another member, is refused.
        for bad_ in ({k: v for k, v in rv.items() if k != "notAfter"}, dict(rv, notAfter="tomorrow"), dict(rv, extra=1)):
            assert "REFUSED TO SIGN" in describe(bad_)[0], bad_
            try:
                check_revoke(bad_)
                raise AssertionError(f"must refuse {bad_}")
            except ValueError:
                pass

        def commits(signers, tag):
            comms = {}
            for i in signers:
                comms.update(json.loads(cli("commit", "--share", shf(i), "--out", nf(tag, i), *pw(i))))
            return put(f"C-{tag}.json", comms)

        def signs(signers, tag, cpath):
            zs = {}
            for i in signers:
                zs.update(json.loads(cli("sign", "--share", shf(i), "--nonce", nf(tag, i), "--commitments", cpath,
                                         "--message", mpath, "--confirm", digest, *pw(i))))
                assert not os.path.exists(nf(tag, i)), "the nonce file is erased"
            return zs

        for k, signers in enumerate(([1, 2, 3, 4, 5], [2, 4, 6, 8, 9], [5, 6, 7, 8, 9])):
            cpath = commits(signers, f"ok{k}")
            spath = put(f"S-ok{k}.json", signs(signers, f"ok{k}", cpath))
            out = cli("aggregate", "--group", group_path, "--commitments", cpath, "--shares", spath, "--message", mpath)
            sig = base64.urlsafe_b64decode(out.strip() + "==")
            assert verify(pk, msg, sig), signers
            ext = _external_verify(pk, msg, sig)
            assert ext is not False, "OpenSSL rejects the signature"
            if ext:
                checked_ext.append(signers)
            assert not verify(pk, msg + b"x", sig), "a changed message"
            assert not verify(pk, signed_bytes(dict(restore, scope="system:x")), sig), "a changed message"
            assert _external_verify(pk, signed_bytes(dict(restore, notBefore="2026-11-19T10:00:00Z")), sig) in (False, None)

        # ---- Batch: the next day's certificates for five jobs in one session (commit once, confirm once, sign once).
        rootkey = b64u(pk)
        jobkeys = {j: b64u(hashlib.sha256(j.encode()).digest()) for j in BATCH_JOBS}
        kpath = put("jobkeys.json", jobkeys)
        bpath = os.path.join(tmp, "batch.json")
        refused("already passed", "batch", "make", "--keys", kpath, "--root", rootkey, "--day", "2026-11-19", "--out", bpath)
        refused("the jobs are", "batch", "make", "--keys", put("jobw.json", {"witness": jobkeys["cut"]}), "--root", rootkey, "--out", bpath)
        cli("batch", "make", "--keys", kpath, "--root", rootkey, "--holder", "cc.example", "--out", bpath)  # tomorrow
        bdoc = _read(bpath)
        assert len(bdoc["items"]) == 10 and bdoc["day"] == "2026-11-20", bdoc["day"]
        starts = sorted({c["notBefore"] for c in bdoc["items"]})
        assert starts == ["2026-11-20T00:00:00Z", "2026-11-20T12:00:00Z"], starts
        assert all(_parse_time(c["notAfter"]) - _parse_time(c["notBefore"]) == CERT_MAX for c in bdoc["items"])
        bdigest = batch_describe(bdoc)[1]
        assert bdigest in cli("batch", "show", bpath)
        bsigners = [2, 3, 5, 7, 8]
        bn = lambda i: os.path.join(tmp, f"bnonce-{i}.enc")  # noqa: E731
        bcomms = {}
        for i in bsigners:
            bcomms.update(json.loads(cli("batch", "commit", "--share", shf(i), "--batch", bpath, "--out", bn(i), *pw(i))))
        bcpath = put("BC.json", bcomms)
        shutil.copy(bn(2), os.path.join(tmp, "bnonce-copy-2.enc"))
        refused("--confirm", "batch", "sign", "--share", shf(2), "--nonce", bn(2), "--commitments", bcpath, "--batch", bpath, "--confirm", "00" * 32, *pw(2))
        changed = dict(bdoc, items=[dict(bdoc["items"][0], scopes=["device:org.example.x"])] + bdoc["items"][1:])
        chpath = put("batch-changed.json", changed)
        refused("another batch", "batch", "sign", "--share", shf(2), "--nonce", bn(2), "--commitments", bcpath, "--batch", chpath,
                "--confirm", batch_describe(changed)[1], *pw(2))
        long_ = dict(bdoc, items=[dict(bdoc["items"][0], notAfter="2026-11-21T00:00:01Z")] + bdoc["items"][1:])
        refused("at most 24 hours", "batch", "sign", "--share", shf(2), "--nonce", bn(2), "--commitments", bcpath, "--batch", put("batch-long.json", long_),
                "--confirm", "00" * 32, *pw(2))
        bzs = {}
        for i in bsigners:
            bzs.update(json.loads(cli("batch", "sign", "--share", shf(i), "--nonce", bn(i), "--commitments", bcpath, "--batch", bpath, "--confirm", bdigest, *pw(i))))
            assert not os.path.exists(bn(i)), "the nonce file is erased"
        refused("already used", "batch", "sign", "--share", shf(2), "--nonce", os.path.join(tmp, "bnonce-copy-2.enc"), "--commitments", bcpath,
                "--batch", bpath, "--confirm", bdigest, *pw(2))
        outpath = os.path.join(tmp, "certs.json")
        cli("batch", "aggregate", "--group", group_path, "--commitments", bcpath, "--shares", put("BS.json", bzs), "--batch", bpath, "--out", outpath)
        certs = _read(outpath)
        assert len(certs) == 10
        for item in certs:
            c, sig = item["certificate"], base64.urlsafe_b64decode(item["signature"] + "==")
            assert verify(pk, signed_bytes(c), sig) and _external_verify(pk, signed_bytes(c), sig) is not False, c["serial"]
            assert c["root"] == rootkey and len(c["for"]) == 1 and c["holder"] == "cc.example"
        bad = dict(bzs)
        bad["5"] = list(bad["5"])
        bad["5"][3] = enc_scalar(dec_scalar(bytes.fromhex(bad["5"][3])) + 1).hex()
        why = refused("holder(s) 5", "batch", "aggregate", "--group", group_path, "--commitments", bcpath, "--shares", put("BS-bad.json", bad),
                      "--batch", bpath, "--out", os.path.join(tmp, "certs-bad.json"))
        assert "certificate 4" in why, why

        # ---- 4 of 9 cannot sign: the tool refuses, and 4 honest shares do not make a valid signature.
        # CC-4.2.1: any 5 of the 9 sign; fewer than 5 sign nothing.
        cpath = commits([1, 3, 5, 7], "four")
        refused("need at least 5 signers", "sign", "--share", shf(1), "--nonce", nf("four", 1), "--commitments", cpath,
                "--message", mpath, "--confirm", digest, *pw(1))
        refused("need 5 signature shares", "aggregate", "--group", group_path, "--commitments", cpath,
                "--shares", put("S-four.json", {"1": "00" * 32, "3": "00" * 32, "5": "00" * 32, "7": "00" * 32}), "--message", mpath)
        four = {i: dec_scalar(bytes.fromhex(Vault.load(os.environ[env[i]], _read(shf(i)), "share")[1]["share"])) for i in (1, 3, 5, 7)}
        try:
            ceremony(four, pk, msg)
            raise AssertionError("4 of 9 must not sign")
        except ValueError:
            pass

        # ---- CC-4.2.10: after key generation the holders prove the threshold: the transcript shows commitments of
        # degree 4 (5 coefficients from each holder, 5 summed), so no 4 can sign, and 5 holders sign a test message
        # that verifies under the group key. (Resharing, the second implementation and the film are the ceremony's.)
        tr = doc["transcript"]
        assert tr["t"] == 5 and len(tr["commitments"]) == 5, "degree 4: five summed commitments"
        assert all(len(p["commitments"]) == 5 for p in tr["round1"].values()), "degree 4 from every holder"
        five = {i: dec_scalar(bytes.fromhex(Vault.load(os.environ[env[i]], _read(shf(i)), "share")[1]["share"])) for i in (2, 4, 6, 8, 9)}
        test_msg = b"HEART-CORTEX threshold test, ceremony " + tr["ceremony"].encode()
        assert verify(pk, test_msg, ceremony(five, pk, test_msg)), "5 holders sign the test message"
        assert not verify(pk, test_msg + b".", ceremony(five, pk, test_msg)), "and only that message"

        # ---- A bad signature share identifies its signer; a reused nonce is refused; a wrong --confirm is refused.
        # CC-4.2.5: every signature share is checked on its own (identifiable abort), and a nonce is never reused.
        signers = [1, 3, 5, 7, 9]
        cpath = commits(signers, "bad")
        shutil.copy(nf("bad", 3), os.path.join(tmp, "nonce-copy-3.enc"))
        refused("--confirm", "sign", "--share", shf(1), "--nonce", nf("bad", 1), "--commitments", cpath,
                "--message", mpath, "--confirm", "00" * 32, *pw(1))
        zs = signs(signers, "bad", cpath)
        zs["7"] = enc_scalar(dec_scalar(bytes.fromhex(zs["7"])) + 1).hex()
        why = refused("holder(s) 7", "aggregate", "--group", group_path, "--commitments", cpath,
                      "--shares", put("S-bad.json", zs), "--message", mpath)
        assert why.rstrip().endswith("holder(s) 7"), why
        other = put("other.json", dict(restore, scope="system:org.example.pump"))
        refused("already used", "sign", "--share", shf(3), "--nonce", os.path.join(tmp, "nonce-copy-3.enc"),
                "--commitments", cpath, "--message", other, "--confirm", describe(_read(other))[1], *pw(3))
        # ---- CC-4.5.3: adding or removing a key holder is a 5-of-9 signature with a wait of at least 72 hours.
        change = {"type": "key-holder", "id": "00000000-0000-4000-8000-0000000000c1", "action": "add",
                  "holder": {"organisation": "Org D", "jurisdiction": "JP", "name": "Holder 10"},
                  "at": "2026-11-19T10:00:00Z", "notBefore": "2026-11-22T10:00:00Z"}
        assert "72 hours" in describe(change)[0] and "REFUSED" not in describe(change)[0]
        short = put("kh-short.json", dict(change, notBefore="2026-11-22T09:59:59Z"))
        assert "REFUSED TO SIGN" in cli("show", short)
        cpath = commits([2, 4, 6, 8, 9], "kh")
        refused("at least 72 hours", "sign", "--share", shf(2), "--nonce", nf("kh", 2), "--commitments", cpath,
                "--message", short, "--confirm", describe(_read(short))[1], *pw(2))
        refused("more than 10 minutes", "sign", "--share", shf(2), "--nonce", nf("kh", 2), "--commitments", cpath,
                "--message", put("kh-old.json", dict(change, at="2026-11-18T10:00:00Z", notBefore="2026-11-21T10:00:00Z")),
                "--confirm", describe(dict(change, at="2026-11-18T10:00:00Z", notBefore="2026-11-21T10:00:00Z"))[1], *pw(2))
        mpath, (_, digest, msg) = put("kh.json", change), describe(change)
        spath = put("S-kh.json", signs([2, 4, 6, 8, 9], "kh", cpath))
        sig = base64.urlsafe_b64decode(cli("aggregate", "--group", group_path, "--commitments", cpath, "--shares", spath, "--message", mpath).strip() + "==")
        assert verify(pk, signed_bytes(change), sig), "a 5-of-9 key-holder change"

        # ---- CC-4.2.8 and CC-12.4: each ceremony's record (its transcript's SHA-256) is signed for the log, and so is
        # the yearly test, the key holders' fire drill.
        rec_path = os.path.join(tmp, "ceremony-dkg.json")
        cli("ceremony", "--kind", "key-generation", "--transcript", tpath, "--out", rec_path)
        rec = _read(rec_path)
        assert rec["type"] == "ceremony" and rec["transcript"] == doc["sha256"] and rec["at"] == "2026-11-19T10:01:00Z", rec
        test_path = os.path.join(tmp, "ceremony-test.json")
        cli("ceremony", "--kind", "test", "--transcript", outpath, "--out", test_path)
        assert _read(test_path)["transcript"] == hashlib.sha256(open(outpath, "rb").read()).hexdigest()
        for bad_rec in (dict(rec, kind="party"), dict(rec, transcript="ab" * 31)):
            assert "REFUSED TO SIGN" in describe(bad_rec)[0], bad_rec
        mpath, (_, digest, msg) = rec_path, describe(rec)
        cpath = commits([1, 3, 5, 7, 9], "rec")
        spath = put("S-rec.json", signs([1, 3, 5, 7, 9], "rec", cpath))
        sig = base64.urlsafe_b64decode(cli("aggregate", "--group", group_path, "--commitments", cpath, "--shares", spath, "--message", mpath).strip() + "==")
        assert verify(pk, signed_bytes(rec), sig), "a 5-of-9 ceremony record"

        # ---- CC-4.5.4: a share expires with the root's yearly renewal (holders.json's notAfter) and then signs nothing.
        global _CLOCK
        held = _CLOCK
        try:
            _CLOCK = datetime.datetime(2027, 11, 19, 0, 0, 1, tzinfo=datetime.timezone.utc)
            refused("expired", "commit", "--share", shf(4), "--out", os.path.join(tmp, "n-late.enc"), *pw(4))
            refused("expired", "batch", "commit", "--share", shf(4), "--batch", bpath, "--out", os.path.join(tmp, "bn-late.enc"), *pw(4))
            assert not os.path.exists(os.path.join(tmp, "n-late.enc"))
        finally:
            _CLOCK = held
        cli("commit", "--share", shf(4), "--out", os.path.join(tmp, "n-ok.enc"), *pw(4))  # before notAfter: fine

        # ---- A wrong passphrase fails; objects without a root type are refused; the dealer needs its flag.
        refused("wrong passphrase", "commit", "--share", shf(2), "--out", os.path.join(tmp, "n.enc"), *pw(3))
        for bad_obj in ({"scope": "all"}, {"type": "lease"}, {"type": "restore", "x": 1.5}):
            try:
                signed_bytes(bad_obj)
                raise AssertionError("must refuse")
            except ValueError:
                pass
        refused("no \"type\"", "show", put("notype.json", {"scope": "all"}))
        refused("insecure-test-only", "deal", "--out", os.path.join(tmp, "dealer"), *pw(1))
        cli("deal", "--insecure-test-only", "--out", os.path.join(tmp, "dealer"), *pw(1))
        cli("verify-share", "--share", os.path.join(tmp, "dealer", "share-4.enc"), "--group",
            os.path.join(tmp, "dealer", "group.json"), *pw(1))
    finally:
        for name in env.values():
            os.environ.pop(name, None)


if __name__ == "__main__":
    main(sys.argv[1:])
