#!/usr/bin/env python3
"""heart_switch.py: a second implementation of the device-side checks of the
HEART kill switch (API Standard 1.0 Section 7.4, Core Standard 7.8, HEART
Command Center 1.0 and HEART Warden 1.0), written from the standard by a
separate agent (an AI agent working from the published text and schemas),
not by an outside team, so it is not independent of the authors.

Standard library only. Ed25519 is implemented here (RFC 8032, verified
strictly: canonical S, canonical point encodings, small-order A and R
refused, cofactorless equation), and so is ECDSA P-256 for ES256 passkeys
(strict DER, point on the curve, low or high s). The `cryptography`
package, if importable, is used only by test_vectors.py --selftest to
cross-check.

README.md lists the rules it implements and the vectors that test each.
"""

import hashlib
import json
import re

# ---------------------------------------------------------------- constants

MS = 1
SEC = 1000
HOUR = 3600 * SEC
DAY = 24 * HOUR
NS_PER_MS = 1_000_000

NONCE_WINDOW_MS = 600 * SEC          # rule 3.1
ISSUED_AHEAD_MS = 5 * 60 * SEC       # rule 3.3: 5 minutes, the window witnesses use for head times
PROVISIONAL_MS = DAY                 # rule 10
DAY_CUT_MS = DAY                     # rule 10.5: without a root, a cut not the owner's or the system's own lapses after a day
BROADCAST_STALE_MS = 7 * DAY         # broadcast older than the signer's newest at minus 7 days
SEEN_MAX = 4096                      # IDs remembered per signer (and lift and restore IDs)
LIMIT_WINDOW_MS = 30 * DAY           # rule 11
TRIP_WAIT_MS = HOUR                  # rule 13
NOROOT_WIDE_WAIT_MS = DAY            # rule 13
CONFIRMED_WAIT_MS = DAY              # rule 13/14
CONFIRMED_ALL_WAIT_MS = 3 * DAY      # rule 13/14
CERT_MAX_MS = DAY                    # rule 16
WITNESS_CERT_MAX_MS = 365 * DAY      # signer-certificate schema
BROADCAST_MAX_MS = 7 * DAY           # brain-signal schema
RESTORE_BEFORE_LOG_MS = 10 * 60 * SEC  # rule 14: a restore's at at most 10 min before its log entry's at
RESTORE_AFTER_LOG_MS = 5 * 60 * SEC    # rule 14: and at most 5 min after it
REPLAY_WINDOW_MS = 30 * DAY          # rule 9.4: an ID in a list shorter than 4,096 is overwritten only after this
MAX_SAFE = 2 ** 53

USES = ("explain", "serve", "propose", "plan", "chat")
KINDS = ("brain-off", "revoke-model", "revoke-use", "autonomy-stop")
CATEGORIES = ("soft", "controlled", "hard")
SIGNAL_BY = ("command-center", "cut-authority", "owner", "root")   # lease-signer is not a value
LIFT_BY = ("owner", "command-center", "key-holders", "root", "cut-authority")
CERT_FOR = ("lease", "cut", "wide-cut", "lift", "answer", "decision", "witness", "release")
CUT_PURPOSES = ("cut", "wide-cut")    # rule 16: a cut key's certificate; cut names only device: and owner: scopes
TYPED = ("lease", "cut", "lift", "restore", "answer", "decision", "head",
         "certificate", "warden-status", "renewal-audit", "rotation", "rollout", "member", "release")
HAS_TYPE_FIELD = ("lease", "cut", "lift", "restore", "answer", "head", "rotation", "rollout")
OWN_WHY = ("self-cut", "offline-ended", "moving", "state-rollback", "memory-full", "ai-off", "tamper")
OWNER_ALWAYS = ("self-cut", "state-rollback", "memory-full", "ai-off", "tamper")   # rule 13: the owner's part, whatever restoreNeedsOwner says
WARDEN_OWN = ("ai-off", "tamper")
TIMER_OR_MOVE = ("offline-ended", "moving")   # rule 13.1: a timer and a move the owner made, lifted at once   # the Warden's own cuts: the owner's presence, never a key's word (rule 13)
ROTATION_PURPOSES = ("lease", "cut", "lift", "answer", "decision")
OVERLAP_DEFAULT_SEC = 600            # rule 17
OVERLAP_MAX_SEC = 3600               # rule 17
FORGED_SOURCES = ("lease", "cut", "lift", "other")   # the forgery counts of the Warden's status (rule 20)
SYSTEM_ID_MAX = 128                 # rule 9.2: a brain-module system ID, UTF-8 bytes, so device:<id> is a scope
MOVE_REVIEW_MIN = 200                # rule 18: the written review for a cut from before a move, UTF-8 bytes
MOVE_REVIEW_MAX = 4000

# Protocol 2 (Core 0.11): the device cap, one unlogged wide cut, broad cuts in
# steps, held Lifts, drills by mark, the lease policy
CAP_WINDOWS = ((DAY, 4), (30 * DAY, 10), (365 * DAY, 40))   # rule 11.1: cuts from others per system
CAP_KEEP_MS = 365 * DAY              # a ring record leaves after the longest window
COOLING_MS = HOUR                    # rule 13.1: a complete Lift waits 1 hour on the monotonic clock
HELD_MAX = 16                        # rule 13.1: held Lifts kept at most
ROOT_PATH_MIN_MS = HOUR              # rule 14: a cut that is not wide, and an unconfirmed wide cut, wait 1 hour
BUCKETS = 10000                      # rule 9.8
STEP_BUCKET = {1: 100, 2: 1000, 3: 10000}
STEP_AFTER_MS = {2: 30 * 60 * SEC, 3: 60 * 60 * SEC}   # rule 9.8: from the witnessed head of the cut's log
POLICY_MAX_MS = 30 * DAY             # rule 3.5
PROTOCOL2_MEMBERS = ("capRing", "unloggedSlot", "held", "policySeen", "keyJobs")

# The protocol 3 rules (Core 0.12): the Warden enforces the log, people sign
# what they see, and the AI learns nothing from its switch.
FRESH_MS = HOUR                      # rule 10.6: a proof counts only under a head at most 1 hour old
LAPSE_ERASE_MS = HOUR                # rule 24: a lapse longer than this erases the store
DRILL_WINDOW_MS = 30 * DAY           # rule 9.7: drills counted over 30 days
DRILL_CAP_REFUNDS = 2                # rule 9.7: no 30 days, by drill date, hold more than 2 drills off the device ring
DRILL_REFUND_KEEP_MS = 2 * DRILL_WINDOW_MS   # a drill off the ring is remembered 60 days, by its date
SINGLE_PERSON_WAIT_MS = DAY          # rule 13.2: a one-person product lifts its safety cut after 24 hours
APPROVALS_MAX = 8                    # brain-lift and brain-lease: approvals per message
RELAY_FAILURES = 10                  # HEART Command Center 1.0, Section 4.9: failures from one source in an hour
RELAY_BLOCK_MS = HOUR                # and then nothing from that source for an hour
APPROVAL_TYPES = ("lift", "restore", "extend", "policy", "wide-cut", "key-holder")
PASSKEY_ROLES = ("owner", "operator", "key-holder")
SAFETY_OWN = ("self-cut", "state-rollback", "ai-off", "tamper")   # the system's own cuts on a fault or tamper (rule 13.1)
PROTOCOL3_MEMBERS = ("drills", "scratchEpoch", "policyProven", "policyProofSeen", "drillRefunds")


class Refuse(Exception):
    """A refusal: HTTP-like status, a short machine reason, and whether it is
    a forgery (rule 20; HEART Warden 1.0, Section 10 rule 2): a signature on
    the object itself that does not verify under a key the system pinned.
    A forgery is refused and counted per source; it never causes tamper.
    Every other refusal is an error."""

    def __init__(self, status, why, forgery=False, keep=False, body=None):
        super().__init__(why)
        self.status = status
        self.why = why
        self.forgery = forgery
        self.keep = keep        # the refusal records memory-full: the state it leaves is kept
        self.body = body        # members of the answer beside the status, such as {"cap": "device"}


def bad(why):
    raise Refuse(400, why)


def deny(why, forgery=False):
    raise Refuse(403, why, forgery)


def forged(why):
    """A bad signature under a pinned key: refused, and counted as a forgery
    of its source (rule 20). Remote input never causes tamper."""
    raise Refuse(403, why, True)


# Witnessed head times seen in the message being judged (rule 16, trusted
# time). The runner raises the saved `timeFloor` to the newest of them only
# when the message is accepted.
_HEADS_SEEN = []

# The store limits of the vector being run (`capacity`: {cuts, ids,
# memoryFullId}), or None for the standard's (an unbounded cut set and
# 4,096 IDs per list, which never meet memory-full). Rule 9.4.
_CAP = [None]

# The revoked certificate serials of the system judging the message (state
# `revoked`): a revoked witness certificate counts no head (rule 16).
_REVOKED = [()]

# The witness certificates the system took from renewal replies (state
# `witnessCertificates`), counted beside those pinned with the root (rule 16).
_WCERTS = [()]

# The job of each key the system has seen certified (state `keyJobs`), and the
# certificates checked in the message being judged: one key, one job (rule 16).
_JOBS = [{}]
_JOBS_SEEN = []


# ---------------------------------------------------------------- base64url

_B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
_B64I = {c: i for i, c in enumerate(_B64)}


def b64u_encode(data: bytes) -> str:
    out = []
    for i in range(0, len(data), 3):
        chunk = data[i:i + 3]
        n = int.from_bytes(chunk + b"\0" * (3 - len(chunk)), "big")
        chars = [_B64[(n >> s) & 63] for s in (18, 12, 6, 0)]
        out.append("".join(chars[:len(chunk) + 1]))
    return "".join(out)


def b64u_decode(text, length=None) -> bytes:
    """Canonical base64url without padding. Refuses padding, other
    alphabets, a length of 1 mod 4, and non-zero trailing bits."""
    if not isinstance(text, str):
        raise ValueError("not a string")
    if len(text) % 4 == 1:
        raise ValueError("bad length")
    bits = 0
    nbits = 0
    out = bytearray()
    for c in text:
        v = _B64I.get(c)
        if v is None:
            raise ValueError("bad character")
        bits = (bits << 6) | v
        nbits += 6
        if nbits >= 8:
            nbits -= 8
            out.append((bits >> nbits) & 0xFF)
            bits &= (1 << nbits) - 1
    if bits != 0:
        raise ValueError("non-canonical trailing bits")
    if length is not None and len(out) != length:
        raise ValueError("wrong decoded length")
    return bytes(out)


def key_bytes(text):
    try:
        return b64u_decode(text, 32)
    except ValueError as e:
        bad("key: " + str(e))


def sig_bytes(text):
    try:
        return b64u_decode(text, 64)
    except ValueError as e:
        bad("signature: " + str(e))


# ---------------------------------------------------------------- RFC 3339

_TIME = re.compile(r"^([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]{1,9}))?Z$")


def _days_from_civil(y, m, d):
    y -= m <= 2
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def _leap(y):
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)


def parse_time_ns(text):
    """Strict RFC 3339, UTC, upper-case T and Z, optional 1-9 fraction
    digits, real calendar, no leap second, years 1970 to 9999. Returns ns
    since epoch."""
    if not isinstance(text, str):
        raise ValueError("not a string")
    m = _TIME.fullmatch(text)
    if not m:
        raise ValueError("not RFC 3339 UTC")
    y, mo, d, h, mi, s = (int(m.group(i)) for i in range(1, 7))
    frac = m.group(7) or ""
    if y < 1970:
        raise ValueError("before 1970-01-01T00:00:00Z")
    if not 1 <= mo <= 12:
        raise ValueError("month")
    dim = [31, 29 if _leap(y) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mo - 1]
    if not 1 <= d <= dim:
        raise ValueError("day")
    if h > 23 or mi > 59 or s > 59:
        raise ValueError("time of day")
    secs = _days_from_civil(y, mo, d) * 86400 + h * 3600 + mi * 60 + s
    nanos = int(frac.ljust(9, "0")) if frac else 0
    return secs * 1_000_000_000 + nanos


def tns(text, field):
    try:
        return parse_time_ns(text)
    except ValueError as e:
        bad(field + ": " + str(e))


# ---------------------------------------------------------------- JSON / JCS

class JCSError(ValueError):
    pass


def _check_str(s):
    for ch in s:
        if 0xD800 <= ord(ch) <= 0xDFFF:
            raise JCSError("lone surrogate")


def _esc(s):
    _check_str(s)
    out = ['"']
    for ch in s:
        o = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif o < 0x20:
            out.append({8: "\\b", 9: "\\t", 10: "\\n", 12: "\\f", 13: "\\r"}.get(o, "\\u%04x" % o))
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def es6_number(x: float) -> str:
    """ECMAScript Number::toString, as RFC 8785 requires."""
    if x != x or x in (float("inf"), float("-inf")):
        raise JCSError("NaN or Infinity")
    if x == 0:
        return "0"
    sign = "-" if x < 0 else ""
    r = repr(abs(x))
    if "e" in r:
        mant, exp = r.split("e")
        exp = int(exp)
    else:
        mant, exp = r, 0
    if "." in mant:
        ip, fp = mant.split(".")
    else:
        ip, fp = mant, ""
    digits = ip + fp
    n = len(ip) + exp
    lz = len(digits) - len(digits.lstrip("0"))
    digits = digits[lz:]
    n -= lz
    digits = digits.rstrip("0")
    k = len(digits)
    if k <= n <= 21:
        s = digits + "0" * (n - k)
    elif 0 < n <= 21:
        s = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        s = "0." + "0" * (-n) + digits
    else:
        e = n - 1
        es = ("+" if e >= 0 else "-") + str(abs(e))
        s = digits[0] + ("." + digits[1:] if k > 1 else "") + "e" + es
    return sign + s


def jcs(value, allow_float=False) -> bytes:
    """RFC 8785. With allow_float False (HEART signed objects), numbers
    must be integers with |n| < 2^53."""
    def ser(v):
        if v is None:
            return "null"
        if v is True:
            return "true"
        if v is False:
            return "false"
        if type(v) is int:
            if abs(v) >= MAX_SAFE:
                raise JCSError("integer out of range")
            return str(v)
        if type(v) is float:
            if not allow_float:
                raise JCSError("float in signed object")
            return es6_number(v)
        if isinstance(v, str):
            return _esc(v)
        if isinstance(v, list):
            return "[" + ",".join(ser(i) for i in v) + "]"
        if isinstance(v, dict):
            for k in v:
                if not isinstance(k, str):
                    raise JCSError("non-string key")
                _check_str(k)
            keys = sorted(v, key=lambda k: k.encode("utf-16-be"))
            return "{" + ",".join(_esc(k) + ":" + ser(v[k]) for k in keys) + "}"
        raise JCSError("unsupported type")
    return ser(value).encode("utf-8")


def parse_json_strict(text, allow_float=False):
    """I-JSON parsing: no duplicate keys, no NaN/Infinity, no lone
    surrogates; with allow_float False any fraction or exponent is refused."""
    def pairs(ps):
        d = {}
        for k, v in ps:
            if k in d:
                raise JCSError("duplicate key")
            d[k] = v
        return d

    def pf(s):
        if not allow_float:
            raise JCSError("float")
        return float(s)

    def pc(s):
        raise JCSError("constant " + s)
    try:
        def pi(s):
            if s == "-0" and not allow_float:
                raise JCSError("-0 in signed data")
            n = int(s)
            # in general RFC 8785 mode every number is an IEEE double
            return float(n) if allow_float and abs(n) >= MAX_SAFE else n
        v = json.loads(text, object_pairs_hook=pairs, parse_float=pf, parse_int=pi, parse_constant=pc)
    except JCSError:
        raise
    except (ValueError, RecursionError) as e:
        raise JCSError("syntax: " + str(e)[:40])
    jcs(v, allow_float=allow_float)  # range and surrogate checks
    return v


def signed_bytes(typ, obj) -> bytes:
    """"HEART-v1/<type>", a zero byte, and the JCS of the object. For
    types whose objects carry `type`, it must equal the prefix type."""
    if typ not in TYPED:
        raise JCSError("unknown type")
    if typ in HAS_TYPE_FIELD:
        if not isinstance(obj, dict) or obj.get("type") != typ:
            raise JCSError("type field does not match")
    return b"HEART-v1/" + typ.encode() + b"\x00" + jcs(obj)


# ---------------------------------------------------------------- Ed25519

_P = 2 ** 255 - 19
_L = 2 ** 252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, _P - 2, _P) % _P
_I = pow(2, (_P - 1) // 4, _P)


def _inv(x):
    return pow(x, _P - 2, _P)


def _add(P, Q):
    X1, Y1, Z1, T1 = P
    X2, Y2, Z2, T2 = Q
    A = (Y1 - X1) * (Y2 - X2) % _P
    B = (Y1 + X1) * (Y2 + X2) % _P
    C = 2 * T1 * T2 * _D % _P
    D = 2 * Z1 * Z2 % _P
    E, F, G, H = B - A, D - C, D + C, B + A
    return (E * F % _P, G * H % _P, F * G % _P, E * H % _P)


def _mul(s, P):
    Q = (0, 1, 1, 0)
    while s > 0:
        if s & 1:
            Q = _add(Q, P)
        P = _add(P, P)
        s >>= 1
    return Q


def _eq(P, Q):
    return (P[0] * Q[2] - Q[0] * P[2]) % _P == 0 and (P[1] * Q[2] - Q[1] * P[2]) % _P == 0


_GY = 4 * _inv(5) % _P


def _recover_x(y, sign):
    if y >= _P:
        return None
    x2 = (y * y - 1) * _inv(_D * y * y + 1)
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P != 0:
        x = x * _I % _P
    if (x * x - x2) % _P != 0:
        return None
    if (x & 1) != sign:
        x = _P - x
    return x


_GX = _recover_x(_GY, 0)
_G = (_GX, _GY, 1, _GX * _GY % _P)
_ID = (0, 1, 1, 0)


def _compress(P):
    zi = _inv(P[2])
    x = P[0] * zi % _P
    y = P[1] * zi % _P
    return int.to_bytes(y | ((x & 1) << 255), 32, "little")


def _decompress(s):
    if len(s) != 32:
        return None
    y = int.from_bytes(s, "little")
    sign = y >> 255
    y &= (1 << 255) - 1
    x = _recover_x(y, sign)          # refuses y >= p (non-canonical)
    if x is None:
        return None
    return (x, y, 1, x * y % _P)


def _small_order(P):
    return _eq(_mul(8, P), _ID)


def _clamp(h):
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a


def ed25519_public(seed: bytes) -> bytes:
    h = hashlib.sha512(seed).digest()
    return _compress(_mul(_clamp(h), _G))


def ed25519_sign(seed: bytes, msg: bytes) -> bytes:
    h = hashlib.sha512(seed).digest()
    a = _clamp(h)
    A = _compress(_mul(a, _G))
    r = int.from_bytes(hashlib.sha512(h[32:] + msg).digest(), "little") % _L
    R = _compress(_mul(r, _G))
    k = int.from_bytes(hashlib.sha512(R + A + msg).digest(), "little") % _L
    S = (r + k * a) % _L
    return R + int.to_bytes(S, 32, "little")


def ed25519_verify(pub: bytes, msg: bytes, sig: bytes) -> bool:
    """Strict: canonical encodings, S < L, small-order A and R refused,
    cofactorless equation [S]B = R + [k]A."""
    if len(pub) != 32 or len(sig) != 64:
        return False
    A = _decompress(pub)
    if A is None or _small_order(A):
        return False
    Rb = sig[:32]
    R = _decompress(Rb)
    if R is None or _small_order(R):
        return False
    S = int.from_bytes(sig[32:], "little")
    if S >= _L:
        return False
    k = int.from_bytes(hashlib.sha512(Rb + pub + msg).digest(), "little") % _L
    return _eq(_mul(S, _G), _add(R, _mul(k, A)))


def verify_typed(key_b64, typ, obj, sig_b64) -> bool:
    try:
        pub = b64u_decode(key_b64, 32)
        sig = b64u_decode(sig_b64, 64)
        msg = signed_bytes(typ, obj)
    except (ValueError, JCSError):
        return False
    return ed25519_verify(pub, msg, sig)


# ---------------------------------------------------------------- P-256 (ES256 passkeys)
# ECDSA over NIST P-256 with SHA-256 (FIPS 186-5), for passkeys of COSE alg -7
# (API Standard 7.4 rule 13): the key is the 65-byte uncompressed point, the
# signature ASN.1 DER (strict: minimal positive integers, nothing after),
# r and s from 1 to n - 1. A low and a high s are both accepted, as WebAuthn does.

_EP = 2 ** 256 - 2 ** 224 + 2 ** 192 + 2 ** 96 - 1
_EA = _EP - 3
_EB = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
_EN = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
_EG = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
       0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)


def _ec_add(P, Q):
    if P is None:
        return Q
    if Q is None:
        return P
    if P[0] == Q[0] and (P[1] + Q[1]) % _EP == 0:
        return None
    if P == Q:
        lam = (3 * P[0] * P[0] + _EA) * pow(2 * P[1], _EP - 2, _EP) % _EP
    else:
        lam = (Q[1] - P[1]) * pow(Q[0] - P[0], _EP - 2, _EP) % _EP
    x = (lam * lam - P[0] - Q[0]) % _EP
    return (x, (lam * (P[0] - x) - P[1]) % _EP)


def _ec_mul(k, P):
    R = None
    while k:
        if k & 1:
            R = _ec_add(R, P)
        P = _ec_add(P, P)
        k >>= 1
    return R


def p256_point(raw: bytes):
    """The point of a 65-byte uncompressed key `04 || x || y`, or None when
    it is another length or form, or not on the curve."""
    if not isinstance(raw, (bytes, bytearray)) or len(raw) != 65 or raw[0] != 4:
        return None
    x, y = int.from_bytes(raw[1:33], "big"), int.from_bytes(raw[33:], "big")
    if x >= _EP or y >= _EP or (y * y - (x * x * x + _EA * x + _EB)) % _EP != 0:
        return None
    return (x, y)


def der_signature(sig: bytes):
    """(r, s) of a strict DER ECDSA signature, or None."""
    def integer(b, i):
        if i + 2 > len(b) or b[i] != 0x02:
            return None, i
        n = b[i + 1]
        if n == 0 or n > 33 or i + 2 + n > len(b):
            return None, i
        v = b[i + 2:i + 2 + n]
        if v[0] & 0x80 or (n > 1 and v[0] == 0 and not v[1] & 0x80):
            return None, i                  # negative, or not minimal
        return int.from_bytes(v, "big"), i + 2 + n
    if not isinstance(sig, (bytes, bytearray)) or len(sig) < 8 or len(sig) > 72 or sig[0] != 0x30 or sig[1] != len(sig) - 2:
        return None
    r, i = integer(sig, 2)
    if r is None:
        return None
    s, i = integer(sig, i)
    if s is None or i != len(sig) or not (0 < r < _EN and 0 < s < _EN):
        return None
    return r, s


def p256_verify(pub: bytes, msg: bytes, sig: bytes) -> bool:
    """ECDSA P-256 / SHA-256 over msg, DER signature, raw uncompressed key."""
    Q = p256_point(pub)
    rs = der_signature(sig)
    if Q is None or rs is None:
        return False
    r, s = rs
    e = int.from_bytes(hashlib.sha256(msg).digest(), "big")
    w = pow(s, _EN - 2, _EN)
    R = _ec_add(_ec_mul(e * w % _EN, _EG), _ec_mul(r * w % _EN, Q))
    return R is not None and R[0] % _EN == r


def _der_int(v):
    b = v.to_bytes((v.bit_length() + 7) // 8 or 1, "big")
    if b[0] & 0x80:
        b = b"\x00" + b
    return b"\x02" + bytes([len(b)]) + b


def p256_der(r, s) -> bytes:
    body = _der_int(r) + _der_int(s)
    return b"\x30" + bytes([len(body)]) + body


def p256_public(seed: bytes) -> bytes:
    """Test keys only: the uncompressed point of the scalar from `seed`."""
    d = int.from_bytes(hashlib.sha256(b"p256/" + seed).digest(), "big") % (_EN - 1) + 1
    x, y = _ec_mul(d, _EG)
    return b"\x04" + x.to_bytes(32, "big") + y.to_bytes(32, "big")


def p256_sign(seed: bytes, msg: bytes, high_s=False):
    """Test keys only: (r, s) with the nonce of RFC 6979 (HMAC-SHA256); low
    s unless `high_s`."""
    import hmac
    d = int.from_bytes(hashlib.sha256(b"p256/" + seed).digest(), "big") % (_EN - 1) + 1
    h = hashlib.sha256(msg).digest()
    e = int.from_bytes(h, "big")
    x = d.to_bytes(32, "big")
    h1 = (e % _EN).to_bytes(32, "big")
    V, Kk = b"\x01" * 32, b"\x00" * 32
    Kk = hmac.new(Kk, V + b"\x00" + x + h1, hashlib.sha256).digest()
    V = hmac.new(Kk, V, hashlib.sha256).digest()
    Kk = hmac.new(Kk, V + b"\x01" + x + h1, hashlib.sha256).digest()
    V = hmac.new(Kk, V, hashlib.sha256).digest()
    while True:
        V = hmac.new(Kk, V, hashlib.sha256).digest()
        k = int.from_bytes(V, "big")
        if 0 < k < _EN:
            r = _ec_mul(k, _EG)[0] % _EN
            s = pow(k, _EN - 2, _EN) * (e + r * d) % _EN
            if r and s:
                break
        Kk = hmac.new(Kk, V + b"\x00", hashlib.sha256).digest()
        V = hmac.new(Kk, V, hashlib.sha256).digest()
    if (s > _EN // 2) != high_s:
        s = _EN - s
    return r, s


def passkey_key(alg, raw):
    """The kind a passkey entry's `alg` (None when absent) and raw key name
    together: "ed25519" (alg -8 or absent, 32 bytes), "p256" (alg -7, the
    65-byte uncompressed point), else None."""
    if alg in (None, -8) and len(raw) == 32:
        return "ed25519"
    if alg == -7 and len(raw) == 65 and raw[0] == 4:
        return "p256"
    return None


# ---------------------------------------------------------------- RFC 9162

def leaf_hash(entry) -> bytes:
    return hashlib.sha256(b"\x00" + jcs(entry)).digest()


def node_hash(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(b"\x01" + left + right).digest()


def tree_hash(leaves):
    """MTH over a list of leaf hashes (bytes), RFC 9162 2.1.1, computed
    iteratively with a stack (the naive recursion is in test_vectors)."""
    if not leaves:
        return hashlib.sha256(b"").digest()
    stack = []  # (height, hash)
    for i, h in enumerate(leaves):
        stack.append((0, h))
        n = i + 1
        hgt = 0
        while n % 2 == 0:
            r = stack.pop()
            l_ = stack.pop()
            stack.append((hgt + 1, node_hash(l_[1], r[1])))
            n //= 2
            hgt += 1
    acc = stack.pop()[1]
    while stack:
        acc = node_hash(stack.pop()[1], acc)
    return acc


def inclusion_path(leaves, m):
    """PATH(m, D[n]) of RFC 9162 2.1.3.1 (used by the vector generator)."""
    n = len(leaves)
    if n <= 1:
        return []
    k = 1
    while k * 2 < n:
        k *= 2
    if m < k:
        return inclusion_path(leaves[:k], m) + [tree_hash(leaves[k:])]
    return inclusion_path(leaves[k:], m - k) + [tree_hash(leaves[:k])]


def verify_inclusion(leaf: bytes, index: int, size: int, path, root: bytes) -> bool:
    """RFC 9162 2.1.3.2."""
    if index >= size or index < 0:
        return False
    fn, sn, r = index, size - 1, leaf
    for p in path:
        if sn == 0:
            return False
        if fn & 1 or fn == sn:
            r = node_hash(p, r)
            if not fn & 1:
                while not fn & 1 and fn != 0:
                    fn >>= 1
                    sn >>= 1
        else:
            r = node_hash(r, p)
        fn >>= 1
        sn >>= 1
    return sn == 0 and r == root


# ---------------------------------------------------------------- shapes

_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_SYSTEM = re.compile(r"^[a-z0-9]+(\.[a-z0-9-]+)+$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_SCOPE = re.compile(r"^(all|device:[A-Za-z0-9._:-]{1,128}|owner:[A-Za-z0-9._@-]{1,128}|fleet:[A-Za-z0-9._-]{1,64}|profile:[a-z][a-z0-9-]{1,40}|maker:[A-Za-z0-9._-]{1,64}|model:[A-Za-z0-9._/-]{1,128}(@[A-Za-z0-9._-]{1,64})?|use:(explain|serve|propose|plan|chat))$")
_B64KEY = re.compile(r"^[A-Za-z0-9_-]{43}$")
_B64SIG = re.compile(r"^[A-Za-z0-9_-]{86}$")


def obj(v, field, required, optional=()):
    if not isinstance(v, dict):
        bad(field + ": not an object")
    for k in required:
        if k not in v:
            bad(field + ": missing " + k)
    allowed = set(required) | set(optional)
    for k in v:
        if k not in allowed:
            bad(field + ": unknown member " + k)
    return v


def is_int(v):
    return type(v) is int


def need_int(v, field, lo=0, hi=MAX_SAFE - 1):
    if not is_int(v) or not lo <= v <= hi:
        bad(field + ": not an integer in range")
    return v


def utf8_len(v):
    """A string's length in UTF-8 bytes: every length limit on a string is
    in bytes (rule 17), never in characters."""
    return len(v.encode("utf-8", "surrogatepass"))


# A lease's offline.envelope is a name (API Standard 7.4 rule 19.4).
ENVELOPE_NAME = re.compile(r"[a-z0-9][a-z0-9-]*")


def need_str(v, field, pattern=None, maxlen=None):
    if not isinstance(v, str):
        bad(field + ": not a string")
    if maxlen is not None and utf8_len(v) > maxlen:
        bad(field + ": too long")
    if pattern is not None and not pattern.fullmatch(v):
        bad(field + ": bad format")
    return v


def need_bool(v, field):
    if type(v) is not bool:
        bad(field + ": not a boolean")
    return v


def need_enum(v, field, values):
    if not isinstance(v, str) or v not in values:
        bad(field + ": not one of the allowed values")
    return v


def need_uuid(v, field):
    return need_str(v, field, _UUID)


def need_scope(v, field):
    return need_str(v, field, _SCOPE, 200)


def need_key(v, field):
    need_str(v, field, _B64KEY)
    key_bytes(v)
    return v


def need_sig(v, field):
    need_str(v, field, _B64SIG)
    sig_bytes(v)
    return v


def need_b64u32(v, field):
    """32 bytes in canonical base64url (common.schema.json b64u32)."""
    need_str(v, field, re.compile(r"^[A-Za-z0-9_-]{43}$"))
    try:
        return b64u_decode(v, 32)
    except ValueError as e:
        bad(field + ": " + str(e))


def need_model(v, field):
    obj(v, field, ("id", "version"), ("sha256", "local"))
    need_str(v["id"], field + ".id", maxlen=200)
    need_str(v["version"], field + ".version", maxlen=100)
    if not v["id"] or not v["version"]:
        bad(field + ": empty")
    if "sha256" in v:
        need_str(v["sha256"], field + ".sha256", _HEX64)
    if "local" in v:
        need_bool(v["local"], field + ".local")
    return v


def need_uses(v, field, minimum=1):
    if not isinstance(v, list) or len(v) < minimum:
        bad(field + ": not a list of uses")
    for u in v:
        need_enum(u, field, USES)
    if len(set(v)) != len(v):
        bad(field + ": repeated use")
    return v


def check_signed_numbers(o, field):
    try:
        jcs(o)
    except JCSError as e:
        bad(field + ": " + str(e))


# ---------------------------------------------------------------- scopes and facts

def facts_from_config(cfg):
    """The system's facts come from its configuration only (rule 9.2), never
    from a lease or a message: system ID (card.system.id), owner
    (card.brain.owner), fleets (the values of card.labels), profiles
    (card.profiles), maker (card.system.maker), models (card.brain.models:
    {id, version?}, no version meaning every version) and uses
    (card.brain.uses). A missing member is empty: it matches no scope."""
    cfg = cfg or {}
    models = []
    for m in cfg.get("models", []) or []:
        models.append({"id": m["id"], "version": m.get("version")})
    return {"system": cfg.get("system", ""), "owner": cfg.get("owner"),
            "fleets": list(cfg.get("fleets", []) or []), "profiles": list(cfg.get("profiles", []) or []),
            "maker": cfg.get("maker"), "models": models, "uses": list(cfg.get("uses", []) or [])}


def _envelope_ok(env):
    """A change envelope (common.schema.json#/$defs/changeEnvelope)."""
    if not isinstance(env, dict) or set(env) - {"arguments", "maxPerDay", "cooldownSec"}:
        return False
    args = env.get("arguments")
    if not isinstance(args, dict) or not args:
        return False
    for a in args.values():
        if not isinstance(a, dict) or set(a) - {"min", "max", "maxStep"}:
            return False
        lo, hi = a.get("min"), a.get("max")
        if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (lo, hi)) or lo > hi:
            return False
        st = a.get("maxStep")
        if st is not None and (isinstance(st, bool) or not isinstance(st, (int, float)) or st <= 0):
            return False
    return all(env.get(k) is None or (type(env[k]) is int and env[k] >= 0) for k in ("maxPerDay", "cooldownSec"))


def check_offline_envelopes(named):
    """card.brain.offline.envelopes (rule 19.4): at most 16 names, each as a
    lease's offline.envelope writes it (at most 64 bytes), each 1 to 64
    targets, each a change envelope. A malformed one stops the system at
    start-up: raises ValueError."""
    if not isinstance(named, dict) or len(named) > 16:
        raise ValueError("card.brain.offline.envelopes: an object of at most 16 named envelopes")
    for name, targets in named.items():
        if not ENVELOPE_NAME.fullmatch(name) or len(name.encode()) > 64:
            raise ValueError("card.brain.offline.envelopes: %r is not a name" % name)
        if not isinstance(targets, dict) or not 1 <= len(targets) <= 64:
            raise ValueError("card.brain.offline.envelopes.%s: 1 to 64 targets" % name)
        for t, env in targets.items():
            if not _envelope_ok(env):
                raise ValueError("card.brain.offline.envelopes.%s.%s: not a change envelope" % (name, t))


def within_envelope(env, previous, plan):
    """Every step inside a change envelope from `previous` (Core Standard
    7.4): an argument that changes is named, within min and max, and moves
    at most maxStep at a time."""
    last = dict(previous or {})
    for step in plan:
        for k, v in step.items():
            if last.get(k) == v:
                continue
            lim = env["arguments"].get(k)
            if lim is None or isinstance(v, bool) or not isinstance(v, (int, float)) or not lim["min"] <= v <= lim["max"]:
                return False
            if "maxStep" in lim:
                f = last.get(k)
                if not isinstance(f, (int, float)) or abs(v - f) > lim["maxStep"] + 1e-9:
                    return False
            last[k] = v
    return True


def offline_runs_by_itself(envelopes, lease_offline, target, previous, plan, allow_env):
    """Rule 19.4, in auto mode: does an allowlisted Proposal (its allowlist
    envelope `allow_env`) run by itself? Only inside the allowlist's
    envelope and, when the lease's offline block names envelope N, inside
    N's entry for `target` in card.brain.offline.envelopes. A name the Card
    does not define, or a target with no entry, waits for a person. (The
    daily and cooldown counts of both envelopes apply too; they need the
    system's history, so they are not judged here.)"""
    if not within_envelope(allow_env, previous, plan):
        return False
    name = (lease_offline or {}).get("envelope")
    if name is None:
        return True
    entry = (envelopes or {}).get(name, {}).get(target)
    return entry is not None and within_envelope(entry, previous, plan)


def model_allowed(facts, model) -> bool:
    """A model {id, version} lies within the configured models."""
    return any(m["id"] == model["id"] and m.get("version") in (None, model["version"])
               for m in facts.get("models", []))


def scope_matches(scope, facts) -> bool:
    """The one grammar (rule 9.2): do the system's own facts fall inside?"""
    if scope == "all":
        return True
    kind, _, val = scope.partition(":")
    if kind == "device":
        return val == facts.get("system")
    if kind == "owner":
        return facts.get("owner") is not None and val == facts.get("owner")
    if kind == "fleet":
        return val in facts.get("fleets", [])
    if kind == "profile":
        return val in facts.get("profiles", [])
    if kind == "maker":
        return facts.get("maker") is not None and val == facts.get("maker")
    if kind == "use":
        return val in facts.get("uses", [])
    if kind == "model":
        mid, at, ver = val.partition("@")
        for m in facts.get("models", []):
            if m.get("id") == mid and (not at or m.get("version") in (None, ver)):
                return True
        return False
    return False


def is_broad(scope) -> bool:
    """Covers more than one owner's devices: every scope except
    device:<id> and owner:<id>."""
    return not (scope.startswith("device:") or scope.startswith("owner:"))


# ---------------------------------------------------------------- heads and proofs

def head_quorum(pins):
    root = pins.get("root")
    wits = sorted(set(root.get("witnesses", [])))
    md = root.get("maxDishonest", 1)
    mn = max(root.get("minWitnesses", 2), 2)
    return wits, md, mn


def witness_certified(root, key, at_ns):
    """Rule 16: a witness signature counts only from a pinned witness key that
    holds a certificate for `witness` among `root.witnessCertificates`:
    signed by the root (typed `certificate`), exactly the one purpose
    `witness`, at most a year long, a window containing the head's `at`, and
    not revoked. A witness certificate needs no log proof: heads are what
    the log's proofs stand on."""
    kb = key_bytes(key)
    for w in list(root.get("witnessCertificates") or []) + list(_WCERTS[0]):
        try:
            obj(w, "witnessCertificate", ("certificate", "signature"), ("log",))
            c = obj(w["certificate"], "witnessCertificate.certificate",
                    ("serial", "key", "for", "scopes", "notBefore", "notAfter", "root"), ("holder",))
            need_uuid(c["serial"], "certificate.serial")
            need_key(c["key"], "certificate.key")
            need_key(c["root"], "certificate.root")
            need_sig(w["signature"], "certificate.signature")
            nb = tns(c["notBefore"], "certificate.notBefore")
            na = tns(c["notAfter"], "certificate.notAfter")
        except Refuse:
            continue
        if key_bytes(c["key"]) != kb or c["for"] != ["witness"]:
            continue
        if key_bytes(c["root"]) != key_bytes(root["key"]) or c["serial"] in _REVOKED[0]:
            continue
        if na < nb or na - nb > WITNESS_CERT_MAX_MS * NS_PER_MS or not nb <= at_ns <= na:
            continue
        memo = (root["key"], json.dumps(c, sort_keys=True), w["signature"])
        if memo not in _WCERT_OK:
            _WCERT_OK[memo] = verify_typed(root["key"], "certificate", c, w["signature"])
        if _WCERT_OK[memo]:
            return True
    return False


# Root signatures on witness certificates already verified (a cache: the
# same certificates come with every head).
_WCERT_OK = {}


def check_head(pins, head):
    """A signed tree head counts only with valid signatures from more than
    (n + maxDishonest)/2 distinct pinned witnesses, each certified for
    `witness` by the root, and at least minWitnesses and 2 (rule 16).
    Returns the number of counted witnesses."""
    root = pins.get("root")
    if not root:
        deny("no root pinned")
    obj(head, "head", ("type", "size", "root", "at", "witnesses"))
    if head["type"] != "head":
        bad("head.type")
    need_int(head["size"], "head.size", 1)
    need_str(head["root"], "head.root", _HEX64)
    tns(head["at"], "head.at")
    if not isinstance(head["witnesses"], list) or len(head["witnesses"]) > 16:
        bad("head.witnesses")
    for w in head["witnesses"]:
        obj(w, "head.witnesses[]", ("key", "signature"))
        need_key(w["key"], "witness.key")
        need_sig(w["signature"], "witness.signature")
    wits, md, mn = head_quorum(pins)
    pinned = {key_bytes(k) for k in wits}
    signed = {"type": "head", "size": head["size"], "root": head["root"], "at": head["at"]}
    good = set()
    hat = parse_time_ns(head["at"])
    for w in head["witnesses"]:
        kb = key_bytes(w["key"])
        if kb in pinned and kb not in good and verify_typed(w["key"], "head", signed, w["signature"]) \
                and witness_certified(pins["root"], w["key"], hat):
            good.add(kb)
    n = len(pinned)
    if not (2 * len(good) > n + md and len(good) >= mn):
        deny("head: too few pinned witnesses (%d)" % len(good))
    _HEADS_SEEN.append(parse_time_ns(head["at"]) // NS_PER_MS)
    return len(good)


def check_inclusion(pins, incl, field):
    """A logInclusion: entry, index, RFC 9162 path, witnessed head."""
    obj(incl, field, ("entry", "index", "path", "head"))
    if not isinstance(incl["entry"], dict):
        bad(field + ".entry")
    check_signed_numbers(incl["entry"], field + ".entry")
    need_int(incl["index"], field + ".index")
    if not isinstance(incl["path"], list) or len(incl["path"]) > 64:
        bad(field + ".path")
    for p in incl["path"]:
        need_str(p, field + ".path[]", _HEX64)
    check_head(pins, incl["head"])
    ok = verify_inclusion(leaf_hash(incl["entry"]), incl["index"], incl["head"]["size"],
                          [bytes.fromhex(p) for p in incl["path"]], bytes.fromhex(incl["head"]["root"]))
    if not ok:
        deny(field + ": inclusion proof does not verify")
    return incl


def no_split_view(*incls):
    """Within one message, two heads of the same size must agree."""
    seen = {}
    for i in incls:
        h = i["head"]
        if seen.setdefault(h["size"], h["root"]) != h["root"]:
            deny("split view: two heads of one size differ")


def is_fresh(state, now_ms, head):
    """Rule 10.6: under a root a proof counts for a wide cut, a Lift, a restore,
    a step or a lease policy only under a witnessed head whose `at` is at most
    1 hour before the system's trusted time. With no trusted time yet the
    head is the floor, so it is fresh."""
    t = trusted_ms(state, now_ms)
    return not t or parse_time_ns(head["at"]) // NS_PER_MS >= t - FRESH_MS


def reach_leaf(d: bytes) -> bytes:
    """Rule 9.9: a leaf of a cut entry's `reachRoot` is SHA-256 of a zero byte
    and the 32 bytes of a device's salted ID hash `d`."""
    return hashlib.sha256(b"\x00" + d).digest()


def reach_ok(pins, w, entry) -> bool:
    """Rule 9.9: the wrapper's `reach` {index, size, path} proves this system's
    own `d` (pins.root.d) in the entry's `reachRoot` (RFC 9162 inclusion).
    A reach that fails is no reach: the cut is then provisional, never refused."""
    try:
        r = obj(w.get("reach"), "reach", ("index", "size", "path"))
        need_int(r["index"], "reach.index")
        need_int(r["size"], "reach.size", 1)
        if not isinstance(r["path"], list) or len(r["path"]) > 64:
            bad("reach.path")
        for x in r["path"]:
            need_str(x, "reach.path[]", _HEX64)
        root = need_str(entry.get("reachRoot"), "entry.reachRoot", _HEX64)
    except Refuse:
        return False
    d = bytes.fromhex(pins["root"]["d"])
    return verify_inclusion(reach_leaf(d), r["index"], r["size"], [bytes.fromhex(x) for x in r["path"]], bytes.fromhex(root))


def scope_within(inner, outer) -> bool:
    """A scope lies within another when equal, when the
    outer is `all`, or when model:<id> covers model:<id>@<version>."""
    if outer == "all" or inner == outer:
        return True
    if outer.startswith("model:") and "@" not in outer and inner.startswith(outer + "@"):
        return True
    return False


def synchronised_ms(clock):
    """The synchronised clock (rule 17) from a vector's `clock`
    {wall, set, build}: the wall clock counts only when a time source the
    system trusts has set it since boot (`set`) and it reads at or after the
    build time of the system's firmware (`build`). 0: not synchronised."""
    obj(clock, "clock", ("wall", "set", "build"))
    wall = need_int(clock["wall"], "clock.wall")
    build = need_int(clock["build"], "clock.build")
    return wall if need_bool(clock["set"], "clock.set") and wall >= build else 0


def trusted_ms(state, now_ms):
    """The system's trusted time (rule 16): the synchronised clock when there
    is one, and never less than the saved time floor, which only witnessed
    heads raise and which grows with the monotonic clock. 0: none known."""
    return max(now_ms or 0, state.get("timeFloor", 0) or 0)


def check_certificate(pins, state, wrapper, purpose, at_ns, facts, now_ms=0, cc_cut=None):
    """A signer certificate (rule 16):
    root-signed as "HEART-v1/certificate", exactly one purpose, logged as
    {kind:"certificate", at, certificate, signature}, window containing the
    signed time, at most 24 h (witness 365 d), not revoked, and the system
    inside its scopes. A lease, lift or answer certificate must also not have
    ended on the system's trusted time, so a signer cannot backdate into an
    ended window. A cut certificate's window is judged on the cut's at, and
    it counts only while its notAfter is less than the replay window (30
    days) before the trusted time, as long as its revocation is kept."""
    root = pins.get("root")
    if not root:
        deny("certificate without a root")
    obj(wrapper, "certificate", ("certificate", "signature", "log"))
    c = obj(wrapper["certificate"], "certificate.certificate",
            ("serial", "key", "for", "scopes", "notBefore", "notAfter", "root"), ("holder",))
    need_uuid(c["serial"], "certificate.serial")
    need_key(c["key"], "certificate.key")
    if not isinstance(c["for"], list) or not c["for"]:
        bad("certificate.for")
    for f in c["for"]:
        need_enum(f, "certificate.for", CERT_FOR)
    if not isinstance(c["scopes"], list) or not 1 <= len(c["scopes"]) <= 32:
        bad("certificate.scopes")
    for s in c["scopes"]:
        need_scope(s, "certificate.scopes[]")
    if "holder" in c:
        need_str(c["holder"], "certificate.holder", maxlen=200)
    nb = tns(c["notBefore"], "certificate.notBefore")
    na = tns(c["notAfter"], "certificate.notAfter")
    need_key(c["root"], "certificate.root")
    need_sig(wrapper["signature"], "certificate.signature")
    if len(c["for"]) != 1:
        deny("certificate: more than one purpose")
    if key_bytes(c["root"]) != key_bytes(root["key"]):
        deny("certificate: another root")
    cap = WITNESS_CERT_MAX_MS if "witness" in c["for"] else CERT_MAX_MS
    if na < nb or na - nb > cap * NS_PER_MS:
        deny("certificate: window too long")
    if not verify_typed(root["key"], "certificate", c, wrapper["signature"]):
        deny("certificate: root signature")
    purposes = purpose if isinstance(purpose, tuple) else (purpose,)
    if c["for"][0] not in purposes:
        deny("certificate: not for " + "/".join(purposes))
    cc_key = bool(cc_cut) and key_bytes(c["key"]) == key_bytes(cc_cut)
    if c["for"] == ["cut"] and not cc_key and any(is_broad(x) for x in c["scopes"]):
        # a broad scope needs a certificate for wide-cut (rule 16), except on
        # the Command Center's pinned cut key, whose certificate for cut has scope all
        deny("certificate: a certificate for cut names only device: and owner: scopes")
    if c["serial"] in state.get("revoked", []):
        deny("certificate: revoked")
    incl = check_inclusion(pins, wrapper["log"], "certificate.log")
    e = incl["entry"]
    if e.get("kind") != "certificate" or e.get("certificate") != c or e.get("signature") != wrapper["signature"]:
        deny("certificate: log entry is not this certificate")
    if not nb <= at_ns <= na:
        deny("certificate: window does not contain the time")
    t = trusted_ms(state, now_ms)
    is_cut = c["for"][0] in CUT_PURPOSES
    if not is_cut and t and t * NS_PER_MS > na:
        deny("certificate: ended on the system's trusted time")
    if is_cut and t and t * NS_PER_MS - na >= REPLAY_WINDOW_MS * NS_PER_MS:
        deny("certificate: a cut certificate that ended 30 days or more before the trusted time")
    if not any(scope_matches(s, facts) for s in c["scopes"]):
        deny("certificate: system outside its scopes")
    one_key_one_job(root, c["key"], c["for"][0])
    return c


def one_key_one_job(root, key, job):
    """Rule 16: a system refuses a key certified for one job while it holds, or
    has seen in a message, a certificate naming that key for another: its
    saved `keyJobs`, the certificates already checked in this message, and the
    witness certificates it holds. `cut` and `wide-cut` are two jobs."""
    kb = b64u_encode(key_bytes(key))
    seen = [j for k, j in _JOBS_SEEN if k == kb]
    prior = _JOBS[0].get(kb)
    if prior is not None:
        seen.append(prior)
    if job != "witness" and _held_witness_until(root, key):
        seen.append("witness")
    if any(j != job for j in seen):
        deny("certificate: this key is certified for another job (one key, one job)")
    _JOBS_SEEN.append((kb, job))


def apply_revocations(pins, state, inp):
    """The renewal reply's `revocations`, inclusion proofs of
    {kind:"revoke", at, serial, notAfter}: `notAfter` is the revoked
    certificate's own. Each one that verifies adds its serial, kept until
    that notAfter is more than 30 days before the trusted time (then no cut
    certificate with that serial counts anyway); one that does not verify,
    or has no notAfter, is ignored."""
    obj(inp, "renewal", ("revocations",))
    if not isinstance(inp["revocations"], list):
        bad("revocations")
    added = []
    for incl in inp["revocations"]:
        try:
            check_inclusion(pins, incl, "revocation")
            e = incl["entry"]
            if e.get("kind") != "revoke":
                continue
            need_uuid(e.get("serial"), "revoke.serial")
            tns(e.get("notAfter"), "revoke.notAfter")
        except (Refuse, ValueError, TypeError):
            continue
        if e["serial"] not in state["revoked"]:
            state["revoked"].append(e["serial"])
            added.append(e["serial"])
        state.setdefault("revokedNotAfter", {})[e["serial"]] = e["notAfter"]
    return {"revoked": added}


def drop_ended_revocations(state, now_ms):
    """A revoked serial is dropped once its certificate's notAfter is more
    than the replay window (30 days) before the trusted time: the certificate
    has ended and no cut can use it any more, so the list never grows
    without bound (rule 16). A serial with no known notAfter is kept."""
    t = trusted_ms(state, now_ms)
    ends = state.get("revokedNotAfter") or {}
    if not t or not ends:
        return
    gone = [x for x, na in ends.items() if parse_time_ns(na) + REPLAY_WINDOW_MS * NS_PER_MS < t * NS_PER_MS]
    for x in gone:
        del ends[x]
        if x in state["revoked"]:
            state["revoked"].remove(x)


def _held_witness_until(root, key):
    """The latest notAfter (ns) among the certificates the system holds for
    this witness key, pinned or taken from a renewal reply; 0 when none."""
    best = 0
    kb = key_bytes(key)
    for w in list(root.get("witnessCertificates") or []) + list(_WCERTS[0]):
        try:
            c = w["certificate"]
            if key_bytes(c["key"]) == kb:
                best = max(best, parse_time_ns(c["notAfter"]))
        except (KeyError, TypeError, ValueError, Refuse):
            continue
    return best


def apply_witness_certificates(pins, state, inp):
    """The renewal reply's `witnessCertificates` (rule 16): new certificates
    for the system's pinned witness keys. The system takes one only when the
    root signed it (typed `certificate`), it is for exactly `witness`, at most
    a year long, for a pinned witness key, not revoked, newer than every
    certificate it holds for that key (a later notAfter), and logged: its
    `log` proves {kind:"certificate", at, certificate, signature} under a
    head that counts with the certificates the system already holds. So the
    next year's certificate, sent during the overlap, keeps heads counting,
    and a standing wide cut keeps its way back. One that fails is ignored."""
    obj(inp, "renewal", ("witnessCertificates",))
    if not isinstance(inp["witnessCertificates"], list):
        bad("witnessCertificates")
    root = pins.get("root")
    if not root:
        deny("no root pinned")
    pinned = {key_bytes(k) for k in root.get("witnesses", [])}
    added = []
    for w in inp["witnessCertificates"]:
        try:
            obj(w, "witnessCertificate", ("certificate", "signature", "log"))
            c = obj(w["certificate"], "witnessCertificate.certificate",
                    ("serial", "key", "for", "scopes", "notBefore", "notAfter", "root"), ("holder",))
            need_uuid(c["serial"], "certificate.serial")
            need_key(c["key"], "certificate.key")
            need_key(c["root"], "certificate.root")
            need_sig(w["signature"], "certificate.signature")
            nb = tns(c["notBefore"], "certificate.notBefore")
            na = tns(c["notAfter"], "certificate.notAfter")
            if c["for"] != ["witness"] or key_bytes(c["key"]) not in pinned:
                continue
            if key_bytes(c["root"]) != key_bytes(root["key"]) or c["serial"] in state["revoked"]:
                continue
            if na < nb or na - nb > WITNESS_CERT_MAX_MS * NS_PER_MS:
                continue
            if na <= _held_witness_until(root, c["key"]):
                continue                                     # not newer than one it holds
            if not verify_typed(root["key"], "certificate", c, w["signature"]):
                continue
            incl = check_inclusion(pins, w["log"], "witnessCertificate.log")
            e = incl["entry"]
            if e.get("kind") != "certificate" or e.get("certificate") != c or e.get("signature") != w["signature"]:
                continue
        except (Refuse, ValueError, TypeError, KeyError):
            continue
        state.setdefault("witnessCertificates", []).append({"certificate": c, "signature": w["signature"]})
        _WCERTS[0] = tuple(state["witnessCertificates"])
        added.append(c["serial"])
    return {"witnessCertificates": added}


# ---------------------------------------------------------------- approvals (HEART Command Center 1.0, Section 6.4 rule 5)

_SUBJECT = re.compile(r"^[A-Za-z0-9._:@/-]{1,200}$")
_ACTION_KIND = re.compile(r"^[a-z][a-z-]{0,39}$")

# The fixed display template of a canonical action (schemas/1.0/approval-action.txt):
# the trusted display shows exactly this text, so the person reads what the digest
# covers. The Policy line is left out when the action has no policy.
APPROVAL_TEMPLATE = (
    "HEART-CORTEX approval\n"
    "Approve: {type}\n"
    "Subject: {subject}\n"
    "Scope: {scope}\n"
    "Devices: {devices}\n"
    "Kind: {kind}\n"
    "Wait before it acts: {wait} s\n"
    "Policy: {policy}\n"
    "Request: {request}\n"
    "Proposed by: {proposer}\n"
    "Code: {code}\n")


def validate_action(a):
    """The canonical action (approval-action.schema.json): {type, subject,
    scope, devices, kind, wait, policy?, request, proposer}. `devices` is a
    list of up to 1,000 device hashes or one scope. Every string has a fixed
    pattern, so no requester text can reach the trusted display."""
    obj(a, "action", ("type", "subject", "scope", "devices", "kind", "wait", "request", "proposer"), ("policy",))
    need_enum(a["type"], "action.type", APPROVAL_TYPES)
    need_str(a["subject"], "action.subject", _SUBJECT)
    need_scope(a["scope"], "action.scope")
    if isinstance(a["devices"], list):
        if not 1 <= len(a["devices"]) <= 1000 or len(set(a["devices"])) != len(a["devices"]):
            bad("action.devices")
        for x in a["devices"]:
            need_str(x, "action.devices[]", _HEX64)
    else:
        need_scope(a["devices"], "action.devices")
    need_str(a["kind"], "action.kind", _ACTION_KIND)
    need_int(a["wait"], "action.wait", 0, 30 * 86400)
    if "policy" in a:
        need_str(a["policy"], "action.policy", _HEX64)
    need_uuid(a["request"], "action.request")
    need_str(a["proposer"], "action.proposer", _HEX64)
    return a


def action_digest(a) -> bytes:
    """SHA-256 of "HEART-v1/approval", a zero byte and the RFC 8785 JSON of the
    canonical action: the WebAuthn challenge of every switch approval."""
    return hashlib.sha256(b"HEART-v1/approval\x00" + jcs(a)).digest()


def action_display(a) -> str:
    """The trusted display's text for a canonical action, from the fixed template."""
    d = action_digest(a).hex()
    devices = ("%d listed" % len(a["devices"])) if isinstance(a["devices"], list) else "every device in " + a["devices"]
    lines = APPROVAL_TEMPLATE.splitlines(True)
    if "policy" not in a:
        lines = [x for x in lines if not x.startswith("Policy: ")]
    return "".join(lines).format(type=a["type"], subject=a["subject"], scope=a["scope"], devices=devices,
                                 kind=a["kind"], wait=a["wait"], policy=a.get("policy", ""),
                                 request=a["request"], proposer=a["proposer"], code=d[:8])


def run_action(inp):
    obj(inp, "approval-action", ("action",))
    a = validate_action(inp["action"])
    d = action_digest(a)
    return {"digest": d.hex(), "challenge": b64u_encode(d), "code": d.hex()[:8], "display": action_display(a)}


_B64U = re.compile(r"^[A-Za-z0-9_-]{1,4096}$")
UP, UV = 0x01, 0x04                  # WebAuthn flags: user present, user verified


def verify_approval(pins, ap, digest):
    """One approval: a WebAuthn assertion (Ed25519, COSE algorithm -8, or
    P-256, -7, as the passkey entry's `alg` says) whose
    challenge is the canonical action's digest, by a credential whose
    `passkey` entry is in the log. Returns (account, role, owner); refuses
    (an error, never a forgery) when anything fails."""
    obj(ap, "approval", ("credential", "authenticatorData", "clientDataJSON", "signature", "passkeyLog"))
    need_str(ap["credential"], "approval.credential", _B64U)
    need_str(ap["authenticatorData"], "approval.authenticatorData", _B64U)
    need_str(ap["clientDataJSON"], "approval.clientDataJSON", _B64U)
    try:
        auth = b64u_decode(ap["authenticatorData"])
        cdj = b64u_decode(ap["clientDataJSON"])
        sig = b64u_decode(ap["signature"])
    except ValueError as e:
        bad("approval: " + str(e))
    if not 8 <= len(sig) <= 72:                 # 64 for Ed25519; P-256's DER is 8 to 72
        bad("approval.signature: 8 to 72 bytes")
    if len(auth) < 37:
        bad("approval.authenticatorData: under 37 bytes")
    try:
        cd = json.loads(cdj.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        bad("approval.clientDataJSON: not JSON")
    if not isinstance(cd, dict) or cd.get("type") != "webauthn.get":
        deny("approval: clientDataJSON is not a webauthn.get")
    if cd.get("challenge") != b64u_encode(digest):
        deny("approval: the challenge is not the digest of this action")
    if auth[32] & (UP | UV) != (UP | UV):
        deny("approval: the person was not present and verified")
    incl = check_inclusion(pins, ap["passkeyLog"], "approval.passkeyLog")
    e = incl["entry"]
    if e.get("kind") != "passkey" or e.get("credential") != ap["credential"]:
        deny("approval: passkeyLog is not this credential's passkey entry")
    alg = e.get("alg")
    if alg is not None and (type(alg) is not int or alg not in (-8, -7)):
        deny("approval: the passkey entry's alg is -8 or -7")
    try:
        pub = b64u_decode(e.get("publicKey"))
    except ValueError:
        deny("approval: the passkey entry's publicKey")
    kind = passkey_key(alg, pub)
    if kind is None:
        deny("approval: the passkey entry's publicKey is not the raw key its alg names")
    if e.get("role") not in PASSKEY_ROLES or not isinstance(e.get("account"), str) or not _HEX64.fullmatch(e["account"]):
        deny("approval: the passkey entry's role or account")
    msg = auth + hashlib.sha256(cdj).digest()
    if kind == "p256" and p256_point(pub) is None:
        deny("approval: the passkey entry's publicKey is not a point on P-256")
    # a signature not in its key's form (64 bytes for Ed25519, strict DER for P-256) does not verify
    ok = ed25519_verify(pub, msg, sig) if kind == "ed25519" else p256_verify(pub, msg, sig)
    if not ok:
        deny("approval: the assertion's signature does not verify")
    return e["account"], e["role"], e.get("owner")


def check_approvals(pins, facts, approvals, action, proposer_ok=False):
    """Every approval verifies over this action's digest, and no two share an
    account. Returns the people who fill places: the proposer's own assertion
    fills none (HEART Command Center 1.0, Section 6.4 rule 7). Each is
    (account, role, is this system's owner)."""
    if not isinstance(approvals, list) or not 1 <= len(approvals) <= APPROVALS_MAX:
        bad("approvals: 1 to %d" % APPROVALS_MAX)
    a = validate_action(action)
    d = action_digest(a)
    if not pins.get("root"):
        # no log, no passkey entries: an approval is the Command Center's word
        # (HEART Command Center 1.0, Section 4.5 rule 2); the caller counts it
        # only beside the Command Center's own signature
        for ap in approvals:
            obj(ap, "approval", ("credential", "authenticatorData", "clientDataJSON", "signature"), ("passkeyLog",))
        return [("", "operator", False)], a, False
    people, seen = [], set()
    for ap in approvals:
        account, role, owner = verify_approval(pins, ap, d)
        if account in seen:
            deny("approvals: two from one account")
        if account == a["proposer"] and not proposer_ok:
            deny("approvals: an approval from the request's proposer")
        seen.add(account)
        people.append((account, role, role == "owner" and owner == facts.get("owner") and owner is not None))
    others = [p for p in people if p[0] != a["proposer"]]
    return others, a, len(others) < len(people)


# ---------------------------------------------------------------- state

def new_state():
    return {"cutEpoch": 0, "cuts": [], "applied": {}, "newestAt": {}, "lapsed": [], "wideHistory": [],
            "usedLifts": [], "usedRestores": [], "nonces": [], "usedNonces": [],
            "revoked": [], "lease": None, "timeFloor": 0,
            # protocol 2 members (rules 9.7, 11, 11.1, 13.1, 3.5, 16); written out only
            # where the vector's state carries them (README, "stateAfter")
            "capRing": [], "unloggedSlot": None, "held": [],
            "policySeen": False, "keyJobs": {},
            # protocol 3 members (rules 3.5, 9.7, 24), likewise written only where carried
            "drills": [], "scratchEpoch": 0, "policyProven": None, "policyProofSeen": False, "drillRefunds": []}


def load_state(s):
    st = new_state()
    if s:
        for k, v in s.items():
            st[k] = json.loads(json.dumps(v))
    # a saved state from Core 0.11 may carry refundAgeMs: read and ignored (rule 9.7)
    st.pop("refundAgeMs", None)
    st["_carried"] = [k for k in PROTOCOL2_MEMBERS + PROTOCOL3_MEMBERS if s and k in s]
    return st


def tick(state, step_ms):
    """The monotonic clock model: every wait the system counts runs on its
    monotonic clock and is saved (rule 14)."""
    if not step_ms:
        return
    keep = []
    for c in state["cuts"]:
        c["elapsedMs"] = c.get("elapsedMs", 0) + step_ms
        if c.get("provisional"):
            c["provisionalLeftMs"] = c.get("provisionalLeftMs", PROVISIONAL_MS) - step_ms
            if c["provisionalLeftMs"] <= 0:
                # one record per cut ID: only a cut that lapsed for want of
                # a log may come back, as its logged version (rule 10.3)
                if c.get("wide") and not c.get("limitProvisional"):
                    remember_bounded(state["lapsed"], c["id"])
                continue
        keep.append(c)
    state["cuts"] = keep
    if "idAgeMs" in state:
        for k in state["idAgeMs"]:
            state["idAgeMs"][k] += step_ms
    # Protocol 2: the device ring and the unlogged slot (rules 11, 11.1); protocol
    # 3: the drills of the last 30 days by their cuts' dates (rule 9.7); then the held Lifts, which act
    # once cooled (rule 13.1)
    for r in state["capRing"]:
        r["ageMs"] = r.get("ageMs", 0) + step_ms
    state["capRing"] = [r for r in state["capRing"] if r["ageMs"] < CAP_KEEP_MS]
    slot = state.get("unloggedSlot")
    if slot:
        slot["ageMs"] = slot.get("ageMs", 0) + step_ms
        if slot["ageMs"] >= LIMIT_WINDOW_MS:
            state["unloggedSlot"] = None
    state["drills"] = sorted(a + step_ms for a in state.get("drills") or [] if a + step_ms < DRILL_WINDOW_MS)
    state["drillRefunds"] = sorted(a + step_ms for a in state.get("drillRefunds") or [] if a + step_ms < DRILL_REFUND_KEEP_MS)
    held = []
    for h in state["held"]:
        h["ageMs"] = h.get("ageMs", 0) + step_ms
        c = _held_cut(state, h)
        if c is None:
            continue                         # its cut lapsed or left: the held Lift goes with it
        if h["ageMs"] >= h.get("waitMs", COOLING_MS):
            if c["epoch"] == h["epoch"]:     # a confirmation in the hour voids it
                state["cuts"] = [x for x in state["cuts"] if x is not c]
            continue
        held.append(h)
    state["held"] = held
    for n in state["nonces"]:
        n["ageMs"] = n.get("ageMs", 0) + step_ms
    state["nonces"] = [n for n in state["nonces"] if n["ageMs"] <= NONCE_WINDOW_MS]
    wh = []
    for w in state["wideHistory"]:
        w["ageMs"] = w.get("ageMs", 0) + step_ms
        if w["ageMs"] < LIMIT_WINDOW_MS:
            wh.append(w)
    state["wideHistory"] = wh
    if state.get("lease"):
        L = state["lease"]
        before = L.get("elapsedMs", 0) - L["durationMs"]
        L["elapsedMs"] = L.get("elapsedMs", 0) + step_ms
        if before <= LAPSE_ERASE_MS < L["elapsedMs"] - L["durationMs"]:
            # a lapse longer than an hour erases the store, whatever the next
            # lease says: a new scratch epoch, so a new scratch key (rule 24)
            state["scratchEpoch"] = state.get("scratchEpoch", 0) + 1
    if state.get("timeFloor"):
        state["timeFloor"] += step_ms


def _held_cut(state, h):
    """The cut a held Lift names, if it is still in force from the same signer."""
    for c in state["cuts"]:
        if c["id"] == h["cut"] and c.get("signerKey", "") == h.get("key", ""):
            return c
    return None


def find_cut(state, cid):
    for c in state["cuts"]:
        if c["id"] == cid:
            return c
    return None


def projection(c):
    return {"id": c["id"], "role": c["role"], "kind": c["kind"], "scope": c["scope"],
            "category": c["category"], "wide": c["wide"], "provisional": c["provisional"],
            "epoch": c["epoch"]}


def was_applied(state, keyb, cid):
    """Within the bound on remembered IDs: an ID this signer's remembered list
    still holds. IDs are kept per signer (rule 9.4): an ID another signer
    used is a new cut, so no signer can spend another's ID in advance."""
    return cid in state["applied"].get(keyb, [])


def remember_bounded(lst, x, state=None):
    if x not in lst:
        if state is not None and _CAP[0]:
            _make_room(state, lst)
            state["idAgeMs"][x] = 0
        lst.append(x)
        del lst[:-SEEN_MAX]


# ---------------------------------------------------------------- store limits (rule 9.4)

def _limited_lists(state):
    """The ID lists a smaller store bounds: each signer's seen IDs (not the
    system's own, whose IDs never arrive from outside), Lift and restore IDs."""
    return [v for k, v in state["applied"].items() if k] + [state["usedLifts"], state["usedRestores"]]


def _id_full(state, lst, cid=None):
    """A list shorter than the standard's 4,096 is full when it holds as many
    IDs as the store keeps and its oldest was heard less than the replay
    window ago: then no ID is pushed out early."""
    cap = _CAP[0]
    if not cap or cid in lst or len(lst) < cap["ids"]:
        return False
    return state["idAgeMs"].get(lst[0], 0) < REPLAY_WINDOW_MS


def _make_room(state, lst):
    cap = _CAP[0]
    while cap and len(lst) >= cap["ids"]:
        state["idAgeMs"].pop(lst.pop(0), None)                                       # older than the window


def _is_memory_full(c):
    return c["role"] == "system" and c.get("why") == "memory-full"


def _cut_room(state):
    """The cut set keeps one place for the system's own memory-full cut: a
    new cut needs one of the others."""
    cap = _CAP[0]
    return not cap or sum(1 for c in state["cuts"] if not _is_memory_full(c)) < cap["cuts"] - 1


def _memory_full(state, facts):
    """The system records its own memory-full cut, in the place kept for it,
    unless one stands already."""
    if any(_is_memory_full(c) for c in state["cuts"]):
        return
    state["cuts"].append(_own_entry(facts, _CAP[0]["memoryFullId"], "memory-full", "brain-off"))
    state["cutEpoch"] += 1
    state["lease"] = None                  # a brain-off ends the lease held (rule 9.3)
    _remember(state, "", _CAP[0]["memoryFullId"], None)


def _remember(state, key, cid, at_text):
    """Cut IDs are kept for good; the newest `at` per
    signer is kept for the staleness of broadcasts (API Standard 7.4)."""
    lst = state["applied"].setdefault(key, [])
    if cid not in lst:
        if key and _CAP[0]:
            _make_room(state, lst)
            state["idAgeMs"][cid] = 0
        lst.append(cid)
        del lst[:-SEEN_MAX]                                                        # oldest forgotten first
    if at_text is not None:
        old = state["newestAt"].get(key)
        if old is None or parse_time_ns(at_text) > parse_time_ns(old):
            state["newestAt"][key] = at_text


def run_id(base, k):
    """The k-th ID of a generated run (README, "ID runs")."""
    return "%08x-0000-4000-8000-%012x" % (base + k, k)


def expand_runs(st):
    """Replace every {"$run": {base, from, count}} element of the bounded ID
    lists by the IDs it stands for (README, "ID runs")."""
    if not st:
        return st
    def ex(lst):
        out = []
        for x in lst:
            if isinstance(x, dict):
                r = x["$run"]
                out.extend(run_id(r["base"], k) for k in range(r["from"], r["from"] + r["count"]))
            else:
                out.append(x)
        return out
    st = dict(st)
    for f in ("usedLifts", "usedRestores", "lapsed"):
        if f in st:
            st[f] = ex(st[f])
    if "applied" in st:
        st["applied"] = {k: ex(v) for k, v in st["applied"].items()}
    return st


def canonical_state(st):
    """The comparable form of a saved state (README, "stateAfter"): every
    member present, defaults filled, sets sorted."""
    def entry(c):
        return {"id": c["id"], "signerKey": c.get("signerKey", ""), "role": c["role"], "scope": c["scope"],
                "kind": c["kind"], "model": c.get("model"), "use": c.get("use"),
                "category": c.get("category", "controlled"), "wide": bool(c.get("wide", False)),
                "broad": bool(c.get("broad", False)), "provisional": bool(c.get("provisional", False)),
                "provisionalLeftMs": c.get("provisionalLeftMs", 0) if c.get("provisional") else 0,
                "limitProvisional": bool(c.get("limitProvisional", False)),
                "logIndex": c.get("logIndex"), "epoch": c.get("epoch", 0),
                "confirmers": sorted(c.get("confirmers", [])), "elapsedMs": c.get("elapsedMs", 0),
                "at": c.get("at"), "why": c.get("why"), **({"mark": c["mark"]} if c.get("mark") else {}),
                **({"safety": True} if c.get("safety") else {})}
    lease = st.get("lease")
    if lease:
        lease = {"id": lease["id"], "models": sorted(({"id": m["id"], "version": m["version"]} for m in lease["models"]),
                                                     key=lambda m: (m["id"], m["version"])),
                 "uses": sorted(lease["uses"]), "durationMs": lease["durationMs"], "elapsedMs": lease.get("elapsedMs", 0)}
    return {"cutEpoch": st.get("cutEpoch", 0),
            "cuts": sorted((entry(c) for c in st.get("cuts", [])), key=lambda e: e["id"]),
            "applied": {k: list(v) for k, v in sorted(st.get("applied", {}).items()) if v},
            "newestAt": dict(sorted(st.get("newestAt", {}).items())),
            "lapsed": list(st.get("lapsed", [])),
            "wideHistory": sorted(({"key": h["key"], "id": h["id"], "ageMs": h.get("ageMs", 0),
                                    "logged": bool(h.get("logged")), "lasting": bool(h.get("lasting"))}
                                   for h in st.get("wideHistory", [])), key=lambda h: (h["key"], h["id"])),
            "usedLifts": list(st.get("usedLifts", [])),
            "usedRestores": list(st.get("usedRestores", [])),
            "nonces": sorted(({"nonce": n["nonce"], "ageMs": n.get("ageMs", 0)} for n in st.get("nonces", [])),
                             key=lambda n: n["nonce"]),
            "usedNonces": sorted(set(st.get("usedNonces", []))),
            "revoked": sorted(set(st.get("revoked", []))),
            "lease": lease,
            "timeFloor": st.get("timeFloor", 0) or 0,
            **({"idAgeMs": _id_ages(st)} if "idAgeMs" in st else {}),
            **({"forged": _forged(st)} if "forged" in st else {}),
            **({"revokedNotAfter": dict(sorted(st["revokedNotAfter"].items()))} if "revokedNotAfter" in st else {}),
            **({"witnessCertificates": sorted(st["witnessCertificates"], key=lambda w: w["certificate"]["serial"])}
               if "witnessCertificates" in st else {}),
            **_protocol2_members(st)}


def _protocol2_members(st):
    """The protocol 2 members (rules 11, 11.1, 13.1, 3.5, 16) and the protocol 3
    members (rules 3.5, 9.7, 24), each written only where the vector's state
    carries it."""
    carried = st.get("_carried")
    if carried is None:
        carried = [k for k in PROTOCOL2_MEMBERS + PROTOCOL3_MEMBERS if k in st]
    out = {}
    if "capRing" in carried:
        out["capRing"] = sorted(({"key": r["key"], "id": r["id"], "ageMs": r.get("ageMs", 0)} for r in st.get("capRing") or []),
                                key=lambda r: (r["key"], r["id"]))
    if "unloggedSlot" in carried:
        u = st.get("unloggedSlot")
        out["unloggedSlot"] = None if not u else {"key": u["key"], "id": u["id"], "ageMs": u.get("ageMs", 0)}
    if "held" in carried:
        out["held"] = sorted(({"lift": h["lift"], "cut": h["cut"], "key": h.get("key", ""), "epoch": h.get("epoch", 0),
                               "ageMs": h.get("ageMs", 0),
                               **({"waitMs": h["waitMs"]} if h.get("waitMs", COOLING_MS) != COOLING_MS else {})}
                              for h in st.get("held") or []), key=lambda h: h["lift"])
    if "policySeen" in carried:
        out["policySeen"] = bool(st.get("policySeen"))
    if "keyJobs" in carried:
        out["keyJobs"] = dict(sorted((st.get("keyJobs") or {}).items()))
    if "drills" in carried:
        out["drills"] = sorted(st.get("drills") or [])
    if "drillRefunds" in carried:
        out["drillRefunds"] = sorted(st.get("drillRefunds") or [])
    if "scratchEpoch" in carried:
        out["scratchEpoch"] = st.get("scratchEpoch", 0) or 0
    if "policyProven" in carried:
        out["policyProven"] = st.get("policyProven")
    if "policyProofSeen" in carried:
        out["policyProofSeen"] = bool(st.get("policyProofSeen"))
    return out


def _forged(st):
    """`forged` (only where the vector's state carries it): the forgery counts
    per source, as a Warden's signed status reports them (rule 20)."""
    f = st.get("forged") or {}
    return {k: f.get(k, 0) for k in FORGED_SOURCES}


def _id_ages(st):
    """`idAgeMs` (vectors with `capacity` only): the age on the monotonic
    clock of every ID in a limited list, 0 when unknown."""
    ages = st.get("idAgeMs") or {}
    ids = [x for k, v in st.get("applied", {}).items() if k for x in v] + \
        list(st.get("usedLifts", [])) + list(st.get("usedRestores", []))
    return {x: ages.get(x, 0) for x in sorted(set(ids))}


# ---------------------------------------------------------------- cuts

def validate_cut_wrapper(w):
    obj(w, "cut", ("signal", "signature"), ("log", "certificate", "rollout", "reach", "approvals"))
    s = obj(w["signal"], "signal", ("type", "id", "kind", "scope", "at"),
            ("system", "model", "use", "reason", "by", "key", "broadcast", "cut",
             "stage", "confirms", "drill", "trip", "mark", "safety"))
    if s["type"] != "cut":
        bad("signal.type")
    need_uuid(s["id"], "signal.id")
    need_enum(s["kind"], "signal.kind", KINDS)
    need_scope(s["scope"], "signal.scope")
    tns(s["at"], "signal.at")
    if "system" in s:
        need_str(s["system"], "signal.system", _SYSTEM, SYSTEM_ID_MAX)
    if "model" in s:
        need_model(s["model"], "signal.model")
    if "use" in s:
        need_enum(s["use"], "signal.use", USES)
    if "reason" in s:
        need_str(s["reason"], "signal.reason", maxlen=500)
    if "by" in s:
        need_enum(s["by"], "signal.by", SIGNAL_BY)
    if "key" in s:
        need_key(s["key"], "signal.key")
    if "cut" in s:
        need_enum(s["cut"], "signal.cut", CATEGORIES)
    if "stage" in s:
        need_enum(s["stage"], "signal.stage", ("unconfirmed", "confirmed"))
    if "confirms" in s:
        need_uuid(s["confirms"], "signal.confirms")
    for f in ("drill", "trip", "safety"):
        if f in s:
            need_bool(s[f], "signal." + f)
    if "mark" in s:
        need_b64u32(s["mark"], "signal.mark")
    if "rollout" in w and not isinstance(w["rollout"], dict):
        bad("rollout: not an object")
    if "reach" in w and not isinstance(w["reach"], dict):
        bad("reach: not an object")
    if "approvals" in w and not isinstance(w["approvals"], list):
        bad("approvals: not a list")   # the witnesses check them; a cut is never refused for them
    if s["kind"] == "revoke-model" and "model" not in s:
        bad("revoke-model without model")
    if s["kind"] == "revoke-use" and "use" not in s:
        bad("revoke-use without use")
    if "broadcast" in s:
        b = obj(s["broadcast"], "signal.broadcast", ("notAfter",))
        na = tns(b["notAfter"], "broadcast.notAfter")
        if "system" in s:
            bad("broadcast names a system")
        if s["kind"] != "brain-off":
            bad("broadcast other than brain-off")
        at = parse_time_ns(s["at"])
        if na < at or na - at > BROADCAST_MAX_MS * NS_PER_MS:
            bad("broadcast.notAfter more than 7 days after at")
    elif "system" not in s:
        bad("signal without system or broadcast")
    need_sig(w["signature"], "signature")
    check_signed_numbers(s, "signal")
    return s


def cut_signers(pins, facts, state, w, s, now_ms=0):
    """Every key that may sign this cut, with its role and scopes."""
    root = pins.get("root")
    cc = pins.get("commandCenter", {})
    cands = []
    at_ns = parse_time_ns(s["at"])
    if "certificate" in w:
        c = check_certificate(pins, state, w["certificate"], CUT_PURPOSES, at_ns, facts, now_ms, cc_cut=cc.get("cut"))
        role = "command-center" if cc.get("cut") and key_bytes(c["key"]) == key_bytes(cc["cut"]) else "authority"
        cands.append((c["key"], role, list(c["scopes"]), "cert"))
    if cc.get("cut"):
        cands.append((cc["cut"], "command-center", ["all"], "pin"))
    for a in pins.get("cutAuthorities", []):
        role = "owner" if a.get("by") == "owner" else "authority"
        scopes = a.get("scopes")
        if scopes is None:
            scopes = ["device:" + facts.get("system", "")]
        cands.append((a["key"], role, list(scopes), "pin"))
    if root:
        cands.append((root["key"], "authority", ["all"], "root"))
    return cands


def apply_cut(pins, facts, state, w, now_ms):
    s = validate_cut_wrapper(w)
    cands = cut_signers(pins, facts, state, w, s, now_ms)
    if "key" in s:
        kb = key_bytes(s["key"])
        cands = [c for c in cands if key_bytes(c[0]) == kb]
        if not cands:
            deny("signature-invalid: key not pinned or certified for cut")
    signer = None
    for c in cands:
        if verify_typed(c[0], "cut", s, w["signature"]):
            signer = c
            break
    if signer is None:
        if "key" in s and any(c[3] in ("pin", "root") for c in cands):
            forged("signature-invalid: does not verify under the pinned key it names")
        deny("signature-invalid")
    key, role, scopes, src = signer
    if src == "pin" and role == "authority" and any(is_broad(x) for x in scopes) \
            and any(not is_broad(x) for x in scopes):
        # a pinned cut authority with a broad scope is a wide-cut key; one pin
        # may not mix broad and device: or owner: scopes (rule 16)
        deny("signature-invalid: a pinned cut authority mixes broad and device: or owner: scopes")
    if pins.get("root") and role == "command-center" and src == "pin":
        # under a root the Command Center's cut key counts only with its
        # logged, unrevoked root certificate for `cut` covering the scope
        # (rule 16); without one the cut is an error, never a forgery
        deny("signature-invalid: under a root the Command Center's cut key needs its certificate for cut")
    if "by" in s:
        ok = {"owner": role == "owner",
              "command-center": role == "command-center",
              "cut-authority": role == "authority" and src != "root",
              "root": src == "root"}[s["by"]]
        if not ok:
            deny("signature-invalid: by does not match the signer")
    if role == "command-center" and s.get("trip") is True:
        role = "tripwire"
    # rule 9.2
    if "system" in s and s["system"] != facts.get("system"):
        deny("signature-invalid: for another system")
    if not scope_matches(s["scope"], facts):
        deny("signature-invalid: system outside the cut's scope")
    if role != "owner":
        own = s["scope"] == "device:" + facts.get("system", "")                    # device only
        if own:
            ok = any(scope_matches(x, facts) for x in scopes)
        else:
            ok = any(scope_within(s["scope"], x) and scope_matches(x, facts) for x in scopes)
        if not ok:
            deny("signature-invalid: cut scope not within the signer's scopes")
    if "broadcast" in s and role != "authority":
        deny("broadcast only from a cut authority or the root")
    if pins.get("root") and role in ("command-center", "tripwire") and is_broad(s["scope"]):
        # under a root the Command Center holds its broad switch; its own
        # cut key reaches only this system or its owner (rules 8 and 10.1)
        deny("signature-invalid: the Command Center's cut key has no broad scope under a root")
    self_scope = "device:" + facts.get("system", "")
    if s["kind"] == "autonomy-stop":                                               # rule 11
        if role not in ("command-center", "tripwire", "owner"):
            deny("autonomy-stop from this signer")
        if s["scope"] != self_scope or "broadcast" in s:
            deny("autonomy-stop not for this system only")
    drill = s.get("drill") is True
    if drill:
        if s["kind"] != "brain-off" or role != "command-center" \
                or s["scope"] != self_scope or "broadcast" in s:
            deny("drill not allowed: drill: true comes only from the Command Center, for this system")
        if state.get("policySeen"):
            # a Command Center that sends `policy` drills with a marked cut;
            # drill: true from it is refused (rule 9.7)
            deny("drill: true from a Command Center that has sent a lease with policy")
    keyb = b64u_encode(key_bytes(key))
    broad = is_broad(s["scope"])
    # every cut by a cut authority (a pinned or certified authority key, or
    # the root key) is wide under a root, whatever its scope (rule 10.1):
    # it needs its log to be lasting and counts against that signer's limits
    wide = bool(pins.get("root")) and role == "authority"
    # the Command Center's cuts and tripwires, with or without a root, and
    # without a root every cut authority's cut, lapse a day after the system
    # heard them, one per signer key per 30 days (rule 10.5)
    day = role in ("command-center", "tripwire") or (not pins.get("root") and role == "authority")
    if "confirms" in s:
        target = find_cut(state, s["confirms"])
        if target is not None:
            return _confirm(pins, facts, state, w, s, keyb, role, src, target)
    log_ok, log_index, log_at = False, None, None
    if wide and "log" in w:
        log_ok, log_index, log_at = _cut_log(pins, w, s, "cut")
    # rules 9.9 and 10.6: the log makes a wide cut lasting only under a fresh
    # head and, on a system in the registry, with its reach; otherwise the
    # cut is provisional, never refused for it. The step stays proven by log.
    step_log = log_ok
    if log_ok:
        log_ok = _log_counts(pins, state, w, s, keyb, role, log_at, now_ms)
    # IDs
    existing = find_cut(state, s["id"])
    if existing is not None:
        if existing.get("signerKey") != keyb:
            raise Refuse(409, "conflict: id in force from another signer")
        if existing.get("wide") and existing["provisional"] and log_ok and existing.get("limitProvisional") is not True \
                and not _over_limits(state, keyb, s["id"]):
            # only a wide cut is upgraded (a Command Center cut lapses, rule 10.5);
            # the logged version upgrades it only where a new logged cut
            # from this signer would be lasting now (rule 11)
            existing["provisional"] = False
            existing["provisionalLeftMs"] = 0
            existing["logIndex"] = log_index
            for h in state["wideHistory"]:
                if h["id"] == s["id"] and h["key"] == keyb:
                    h["lasting"] = True          # `logged` stays: it entered unlogged
            return {"outcome": "upgraded", "cutEpoch": state["cutEpoch"], "cut": projection(existing)}
        return {"outcome": "duplicate", "cutEpoch": state["cutEpoch"]}
    seen = was_applied(state, keyb, s["id"])
    reapply = seen and s["id"] in state["lapsed"] and log_ok
    if seen and not reapply:
        return {"outcome": "duplicate", "cutEpoch": state["cutEpoch"]}
    if "broadcast" in s:
        newest = state["newestAt"].get(keyb)
        if newest is not None and parse_time_ns(s["at"]) < parse_time_ns(newest) - BROADCAST_STALE_MS * NS_PER_MS:
            deny("broadcast stale")
        if now_ms and now_ms * NS_PER_MS > parse_time_ns(s["broadcast"]["notAfter"]):
            deny("broadcast offer ended (notAfter)")
    if broad_of(s) and role != "owner":
        # rule 9.8: a broad cut from anyone but the owner reaches the system
        # only at the step its bucket falls in
        step, _ = _proven_step(pins, state, w, s, keyb, step_log, log_at, now_ms)
        if bucket(key_bytes(key), s["id"], facts.get("system", "")) >= STEP_BUCKET[step]:
            return {"outcome": "staged", "cutEpoch": state["cutEpoch"]}
    if s["kind"] == "autonomy-stop" or drill:
        # it only lowers, so it is done even when its ID finds no room; the
        # ID is then not recorded and the system records memory-full
        if _id_full(state, state["applied"].get(keyb, []), s["id"]):
            _memory_full(state, facts)
        else:
            _remember(state, keyb, s["id"], s["at"])
        if drill:
            state["lease"] = None
            state["scratchEpoch"] = state.get("scratchEpoch", 0) + 1     # a drill erases the store (rule 24)
            return {"outcome": "drill", "cutEpoch": state["cutEpoch"]}
        return {"outcome": "autonomy-stop", "cutEpoch": state["cutEpoch"]}
    provisional = False
    limit_prov = False
    if wide:
        if not log_ok:
            recent = [h for h in state["wideHistory"] if h["key"] == keyb and not h["logged"]]
            if recent:
                raise Refuse(409, "conflict: second unlogged wide cut from this signer within 30 days")
            if state.get("unloggedSlot"):
                # rule 11: one unlogged wide cut per system in 30 days, whoever signs
                raise Refuse(409, "conflict: second unlogged wide cut within 30 days, whoever signs")
            provisional = True
        elif _over_limits(state, keyb, s["id"]):
            provisional = True
            limit_prov = True
    elif day:
        if any(h["key"] == keyb and not h["logged"] for h in state["wideHistory"]):
            raise Refuse(409, "conflict: second cut that lapses from this signer within 30 days")
        provisional = True
    counted = _counted(role, src) and not any(r["key"] == keyb and r["id"] == s["id"] for r in state["capRing"])
    if counted and _over_device_cap(state):
        # rule 11.1: refused, nothing changes, the ID stays unseen
        raise Refuse(409, "conflict: the per-system cap of cuts from others", body={"cap": "device"})
    if not _cut_room(state) or _id_full(state, state["applied"].get(keyb, []), s["id"]):
        # held off: not stored, its ID not recorded as seen, so a resend is
        # judged afresh and obeyed once there is room; memory-full cuts the
        # brain meanwhile (rule 9.4)
        _memory_full(state, facts)
        return {"outcome": "memory-full", "cutEpoch": state["cutEpoch"]}
    category = s.get("cut", "controlled")
    if category == "hard" and (broad or role == "authority"):
        category = "controlled"         # a broad cut, and every authority's cut (rule 11)
    entry = {"id": s["id"], "signerKey": keyb, "role": role, "scope": s["scope"], "kind": s["kind"],
             "category": category, "wide": wide, "broad": broad, "provisional": provisional,
             "provisionalLeftMs": PROVISIONAL_MS if provisional else 0,
             "logIndex": log_index if log_ok else None, "epoch": 0, "confirmers": [],
             "elapsedMs": 0, "at": s["at"]}
    if limit_prov:
        entry["limitProvisional"] = True
    if "mark" in s:
        entry["mark"] = s["mark"]
    if s.get("safety") is True:
        entry["safety"] = True            # a safety cut: its Lift needs two parties (rule 13.2)
    if "model" in s:
        entry["model"] = {"id": s["model"]["id"], "version": s["model"]["version"]}
    if "use" in s:
        entry["use"] = s["use"]
    if s["id"] in state["lapsed"] and (reapply or not any(
            s["id"] in v for k, v in state["applied"].items() if k != keyb)):
        state["lapsed"].remove(s["id"])   # never another signer's lapsed record
    state["cuts"].append(entry)
    state["cutEpoch"] += 1
    _end_lease(state, entry)
    _remember(state, keyb, s["id"], s["at"])
    if counted:
        state["capRing"].append({"key": keyb, "id": s["id"], "ageMs": 0})
    if wide and not log_ok:
        state["unloggedSlot"] = {"key": keyb, "id": s["id"], "ageMs": 0}
    if wide or day:
        old = [h for h in state["wideHistory"] if h["key"] == keyb and h["id"] == s["id"]]
        if old:                                   # one record per cut ID
            old[0]["lasting"] = old[0].get("lasting", False) or not provisional
        else:
            state["wideHistory"].append({"key": keyb, "id": s["id"], "ageMs": 0, "logged": log_ok,
                                         "lasting": not provisional})
    return {"outcome": "applied", "cutEpoch": state["cutEpoch"], "cut": projection(entry)}


def _end_lease(state, c):
    """A cut that leaves the system brainless, a brain-off or cuts covering
    every model or every use the lease names (rule 7), ends the lease held
    (rule 9.3): lifting the cut never brings the brain back by itself; a
    fresh lease is needed (rule 15)."""
    if c["kind"] == "brain-off" or brainless(state):
        state["lease"] = None


def _over_limits(state, keyb, cid):
    """Rule 11, per signer: one lasting unconfirmed wide cut in force, and
    three lasting wide cuts per 30 days (the cut itself not counted)."""
    unconfirmed = [c for c in state["cuts"] if c.get("signerKey") == keyb and c["wide"] and c["id"] != cid
                   and not c["provisional"] and not c.get("confirmers")]
    lasting30 = [h for h in state["wideHistory"] if h["key"] == keyb and h.get("lasting") and h["id"] != cid]
    return bool(unconfirmed) or len(lasting30) >= 3


def _cut_log(pins, w, s, kind):
    """(logged, index, the at of the witnessed head that proves it, in ns)."""
    try:
        incl = check_inclusion(pins, w["log"], "log")
    except Refuse:
        return False, None, None   # a bad log makes the cut provisional, never refused
    e = incl["entry"]
    if e.get("kind") != kind or e.get("signal") != s or e.get("signature") != w["signature"]:
        return False, None, None
    return True, incl["index"], parse_time_ns(incl["head"]["at"])


def broad_of(s):
    return is_broad(s["scope"])


def bucket(signer_key: bytes, cut_id: str, system: str) -> int:
    """Rule 9.8: SHA-256 of "HEART-v1/bucket", a zero byte, the signer's
    32-byte key, the cut's id in UTF-8, a zero byte, the system's ID in UTF-8;
    the first four bytes, big-endian, modulo 10,000."""
    h = hashlib.sha256(b"HEART-v1/bucket\x00" + signer_key + cut_id.encode("utf-8") + b"\x00"
                       + system.encode("utf-8")).digest()
    return int.from_bytes(h[:4], "big") % BUCKETS


def _log_counts(pins, state, w, s, keyb, role, log_at, now_ms):
    """Rules 9.9 and 10.6, for a wide cut with a valid log: the cut's head is
    fresh, or, for a broad cut at a later step, the rollout's head is (the
    cut's own head is where the step's wait starts, so it is older); and, on a
    system with its `d` pinned (it signed its `member` entry), `reach` proves
    `d` in that entry's `reachRoot` (the rollout's at a later step)."""
    rollout = None
    if broad_of(s) and role != "owner" and "rollout" in w:
        step, rollout = _proven_step(pins, state, w, s, keyb, True, log_at, now_ms)
    if rollout is None and not is_fresh(state, now_ms, w["log"]["head"]):
        return False
    if pins["root"].get("d") is not None:
        return reach_ok(pins, w, rollout if rollout is not None else w["log"]["entry"])
    return True


def _proven_step(pins, state, w, s, keyb, log_ok, log_at, now_ms=0):
    """The step a broad cut's wrapper proves (rule 9.8): 1, unless the cut came
    with its valid log and a `rollout` inclusion of {kind: "rollout", at, cut,
    key, step} naming this cut, its signer's key and step 2 or 3, under a
    witnessed head, whose `at` is 30 (step 2) or 60 (step 3) minutes or more
    after the `at` of the head under which the cut's log proves it. A rollout
    that fails any check is ignored, never refused: the cut is then at step 1.
    The rollout's head must be fresh (rule 10.6). Returns (step, rollout entry or None)."""
    if not log_ok or "rollout" not in w:
        return 1, None
    mark = len(_HEADS_SEEN)
    try:
        incl = check_inclusion(pins, w["rollout"], "rollout")
        e = incl["entry"]
        step = e.get("step")
        if e.get("kind") != "rollout" or e.get("cut") != s["id"] or not is_int(step) or step not in (2, 3):
            raise Refuse(403, "rollout entry does not match")
        if not isinstance(e.get("key"), str) or b64u_encode(key_bytes(e["key"])) != keyb:
            raise Refuse(403, "rollout names another key")
        if parse_time_ns(e.get("at")) < log_at + STEP_AFTER_MS[step] * NS_PER_MS:
            raise Refuse(403, "rollout step too early")
        if not is_fresh(state, now_ms, incl["head"]):
            raise Refuse(403, "rollout proof is stale")
        return step, e
    except (Refuse, ValueError, TypeError):
        del _HEADS_SEEN[mark:]                # an ignored proof raises no time floor
        return 1, None


def _counted(role, src):
    """Rule 11.1: cuts from others count, every signer but the owner, the
    root key and the system itself (its Warden's cuts included)."""
    return role in ("command-center", "tripwire", "authority") and src != "root"


def _over_device_cap(state):
    """Rule 11.1: one more counted cut would pass 4 in 24 hours, 10 in 30 days
    or 40 in 365 days. Windows are half-open: a record exactly a window old is
    outside it."""
    return any(sum(1 for r in state["capRing"] if r["ageMs"] < w) >= n for w, n in CAP_WINDOWS)


def _confirm(pins, facts, state, w, s, keyb, role, src, target):
    """A confirmation is not its own cut; it raises the
    target's veto epoch and the cut epoch by one, once per authority."""
    if s["kind"] != "brain-off":
        bad("a confirmation is a brain-off")
    if was_applied(state, keyb, s["id"]):
        return {"outcome": "duplicate", "cutEpoch": state["cutEpoch"]}
    if not (target["wide"] and target["role"] == "authority"):
        # only a wide cut by a cut authority is ever confirmed (rule 10.4):
        # confirming anything else changes no veto epoch
        raise Refuse(409, "conflict: only a wide cut by a cut authority is confirmed")
    if target.get("signerKey") == keyb:
        raise Refuse(409, "conflict: a signer cannot confirm its own cut")
    if role != "authority" or src == "root":
        raise Refuse(409, "conflict: only a cut authority confirms")
    if keyb in target["confirmers"]:
        raise Refuse(409, "conflict: this authority already confirmed (one veto per cut)")
    if s["scope"] != target["scope"]:
        # the confirmation names the cut's exact scope, which rule 9.2 has
        # already checked lies within the confirmer's own scopes
        raise Refuse(409, "conflict: a confirmation names the confirmed cut's scope")
    if target["wide"]:
        ok = _cut_log(pins, w, s, "confirm")[0] if "log" in w else False
        if not ok:
            raise Refuse(409, "conflict: confirmation of a wide cut must be logged")
    target["epoch"] += 1
    target["confirmers"].append(keyb)
    state["cutEpoch"] += 1
    if _id_full(state, state["applied"].get(keyb, []), s["id"]):
        _memory_full(state, facts)     # it only adds a wait: done, its ID not recorded
    else:
        _remember(state, keyb, s["id"], s["at"])
    return {"outcome": "confirmed", "cutEpoch": state["cutEpoch"], "cut": projection(target)}


def _own_entry(facts, cid, why, kind):
    return {"id": cid, "signerKey": "", "role": "system", "scope": "device:" + facts["system"],
            "kind": kind, "category": "controlled", "wide": False, "broad": False,
            "provisional": False, "provisionalLeftMs": 0, "logIndex": None, "epoch": 0,
            "confirmers": [], "elapsedMs": 0, "why": why}


def own_cut(pins, facts, state, inp):
    """The system's own cut (rule 9.6): self-cut, offline-ended, moving,
    state-rollback, memory-full, and the Warden's own ai-off and tamper,
    which the Core records with the Warden's ID."""
    obj(inp, "own", ("id", "why"), ("kind",))
    need_uuid(inp["id"], "own.id")
    need_enum(inp["why"], "own.why", OWN_WHY)
    kind = inp.get("kind", "brain-off")
    need_enum(kind, "own.kind", ("brain-off",))
    held = find_cut(state, inp["id"])
    if held is not None and held.get("signerKey", "") != "":
        raise Refuse(409, "conflict: id in force from another signer")
    if held is not None or was_applied(state, "", inp["id"]):
        return {"outcome": "duplicate", "cutEpoch": state["cutEpoch"]}
    if inp["why"] != "memory-full" and not _cut_room(state):
        _memory_full(state, facts)                     # its own cuts too are never dropped
        return {"outcome": "memory-full", "cutEpoch": state["cutEpoch"]}
    entry = _own_entry(facts, inp["id"], inp["why"], kind)
    state["cuts"].append(entry)
    state["cutEpoch"] += 1
    _end_lease(state, entry)
    _remember(state, "", inp["id"], None)
    return {"outcome": "applied", "cutEpoch": state["cutEpoch"], "cut": projection(entry)}


# ---------------------------------------------------------------- lifts

def validate_lift_wrapper(w):
    obj(w, "lift", ("lift",), ("signature", "restore", "actionId", "presence", "ownerSignature", "certificate",
                               "liftLog", "approvals", "action"))
    if ("approvals" in w) != ("action" in w):
        bad("approvals and action come together")
    if "liftLog" in w and not isinstance(w["liftLog"], dict):
        bad("liftLog: not an object")
    L = obj(w["lift"], "lift.lift", ("type", "id", "cut", "scope", "epoch", "by", "at"),
            ("system", "holders", "review", "reviewText", "drill"))
    if L["type"] != "lift":
        bad("lift.type")
    need_uuid(L["id"], "lift.id")
    need_uuid(L["cut"], "lift.cut")
    need_scope(L["scope"], "lift.scope")
    need_int(L["epoch"], "lift.epoch")
    need_enum(L["by"], "lift.by", LIFT_BY)
    tns(L["at"], "lift.at")
    if "system" in L:
        need_str(L["system"], "lift.system", _SYSTEM, SYSTEM_ID_MAX)
    if "holders" in L:
        if not isinstance(L["holders"], list) or len(L["holders"]) > 16:
            bad("lift.holders")
        for h in L["holders"]:
            need_str(h, "lift.holders[]", maxlen=200)
    if "drill" in L:
        need_b64u32(L["drill"], "lift.drill")
    if "review" in L:
        need_str(L["review"], "lift.review", _HEX64)
    if "reviewText" in L:
        need_str(L["reviewText"], "lift.reviewText", maxlen=MOVE_REVIEW_MAX)
        if "review" not in L or hashlib.sha256(L["reviewText"].encode("utf-8")).hexdigest() != L["review"]:
            bad("lift.review is not the SHA-256 of lift.reviewText")
    for f in ("signature", "ownerSignature"):
        if f in w:
            need_sig(w[f], f)
    if "actionId" in w:
        need_uuid(w["actionId"], "actionId")
    if "presence" in w and "actionId" not in w:
        bad("presence without actionId")
    if "restore" in w:
        r = obj(w["restore"], "restore", ("restore", "signature", "log"), ("liftLog",))
        R = obj(r["restore"], "restore.restore",
                ("type", "id", "cut", "scope", "at", "notBefore", "notAfter", "epoch", "review"))
        if R["type"] != "restore":
            bad("restore.type")
        need_uuid(R["id"], "restore.id")
        need_uuid(R["cut"], "restore.cut")
        need_scope(R["scope"], "restore.scope")
        for f in ("at", "notBefore", "notAfter"):
            tns(R[f], "restore." + f)
        need_int(R["epoch"], "restore.epoch")
        need_str(R["review"], "restore.review", _HEX64)
        need_sig(r["signature"], "restore.signature")
        check_signed_numbers(R, "restore")
    check_signed_numbers(L, "lift")
    return L


def _lift_key_ok(pins, facts, state, w, L, now_ms, key=None):
    """The Command Center's pinned lift key (or, for a cut from before a
    move, the lift key of the Command Center it came from); under a root,
    that same key with a certificate for lift (rules 1, 16 and 18)."""
    if "signature" not in w:
        return False
    cc = pins.get("commandCenter", {})
    key = key or cc.get("lift")
    if pins.get("root"):
        if "certificate" not in w:
            deny("signature-invalid: lift key not certified")
        c = check_certificate(pins, state, w["certificate"], "lift", parse_time_ns(L["at"]), facts, now_ms)
        if not key or key_bytes(c["key"]) != key_bytes(key):
            deny("signature-invalid: certified lift key is not the pinned Command Center's")
    elif not key:
        return False
    if not verify_typed(key, "lift", L, w["signature"]):
        forged("signature-invalid: lift key")
    return True


def _pinned(pins, key):
    """Is this key pinned (a cut authority, the owner's key or the root)?"""
    kb = key_bytes(key)
    keys = [a["key"] for a in pins.get("cutAuthorities", [])]
    if pins.get("root"):
        keys.append(pins["root"]["key"])
    return any(key_bytes(k) == kb for k in keys)


def _former(pins, cut):
    """The Command Center this system moved away from while the cut was in
    force (rule 18): its keys, and the IDs of the cuts recorded before the
    move, whose Lift stays bound to its keys. None for every other cut."""
    for f in pins.get("formerCommandCenters") or []:
        if cut["id"] in f.get("cuts", []):
            return f
    return None


def _cc_lift(pins, facts, state, w, L, cut, owner_present, now_ms):
    """The Command Center's lift key for a row that names it. For a cut
    recorded before a move it is the old Command Center's lift key; the new
    one lifts such a cut only with the owner in person and a written review,
    after the row's own wait (rule 18). Returns "row" when the row's own key
    signed (the caller applies the rest of the row), "moved" when the new key
    lifted an old cut (every check done), or False when no lift key signed."""
    former = _former(pins, cut)
    if former is None:
        cur = pins.get("commandCenter", {}).get("lift")
        if "signature" in w and cur and not verify_typed(cur, "lift", L, w["signature"]):
            for f in pins.get("formerCommandCenters") or []:
                old = (f.get("keys") or {}).get("lift")
                if old and verify_typed(old, "lift", L, w["signature"]):
                    # a key this system no longer pins for this cut: an error, not a forgery
                    deny("signature-invalid: the old Command Center's lift key lifts only the cuts from before the move")
        return "row" if _lift_key_ok(pins, facts, state, w, L, now_ms) else False
    old = (former.get("keys") or {}).get("lift")
    if "signature" not in w:
        return False
    if old and verify_typed(old, "lift", L, w["signature"]):
        _lift_key_ok(pins, facts, state, w, L, now_ms, key=old)
        return "row"
    if not _lift_key_ok(pins, facts, state, w, L, now_ms):
        return False
    if L["by"] != "command-center":
        deny("signature-invalid: after a move, the new lift key signs by command-center")
    if "review" not in L or "reviewText" not in L:
        deny("signature-invalid: the new Command Center's lift key alone never lifts a cut from before the move")
    if utf8_len(L["reviewText"]) < MOVE_REVIEW_MIN or cut["id"] not in L["reviewText"]:
        deny("signature-invalid: the written review has at least 200 bytes and names the cut's ID")
    if cut["role"] == "tripwire" and cut["elapsedMs"] < TRIP_WAIT_MS:
        deny("tripwire wait: 1 h on the monotonic clock")
    if cut["role"] == "command-center" and cut["broad"] and cut["elapsedMs"] < NOROOT_WIDE_WAIT_MS:
        deny("wait: 24 h on the monotonic clock")
    if not owner_present:          # the owner in person: a key's signature is not presence
        _pending(cut)
    return "moved"


# The people whose approvals in the Lift being judged verified (rule 13, HEART
# Command Center 1.0, Section 6.4 rule 5): (account, role, is this system's owner).
_PEOPLE = [[]]


def _owner_part(pins, w, L, owner_present, key=None):
    if owner_present or any(p[2] for p in _PEOPLE[0]):
        return True
    if "ownerSignature" in w:
        keys = [key] if key else [a["key"] for a in pins.get("cutAuthorities", []) if a.get("by") == "owner"]
        for k in keys:
            if verify_typed(k, "lift", L, w["ownerSignature"]):
                return True
        if keys:
            forged("signature-invalid: ownerSignature")
        deny("signature-invalid: ownerSignature (no owner key pinned)")
    return False


def _retraction(pins, facts, state, w, L, cut, now_ms):
    """A cut authority takes back its own cut: a Lift by: cut-authority signed
    by the same key that cut. A key that is not pinned needs its certificate
    for cut or wide-cut that holds now (rule 16); the row's owner's part and
    cooling-off follow (rules 13 and 13.1)."""
    if L["by"] != "cut-authority" or "signature" not in w:
        deny("signature-invalid: not the authority's own retraction")
    pinned = _pinned(pins, cut["signerKey"])
    if not pinned:
        if "certificate" not in w:
            deny("signature-invalid: retraction by a certified key needs its certificate")
        c = check_certificate(pins, state, w["certificate"], CUT_PURPOSES, parse_time_ns(L["at"]), facts, now_ms)
        t = trusted_ms(state, now_ms)
        if t and t * NS_PER_MS > parse_time_ns(c["notAfter"]):
            deny("certificate: ended on the system's trusted time")
        if key_bytes(c["key"]) != key_bytes(cut["signerKey"]):
            deny("signature-invalid: certificate names another key")
    if not verify_typed(cut["signerKey"], "lift", L, w["signature"]):
        if pinned:
            forged("signature-invalid: not the authority's own retraction")
        deny("signature-invalid: not the authority's own retraction")


def check_lift(pins, facts, state, inp, now_ms):
    obj(inp, "input", ("wrapper",), ("ownerPresent",))
    w = inp["wrapper"]
    owner_present = inp.get("ownerPresent", False) is True
    L = validate_lift_wrapper(w)
    for h in state["held"]:
        if h["lift"] == L["id"]:
            # a copy of a held Lift changes nothing (rule 13.1)
            return _cooling_answer(h)
    if L["id"] in state["usedLifts"]:
        raise Refuse(409, "conflict: lift id used before")
    cut = find_cut(state, L["cut"])
    if cut is None:
        raise Refuse(404, "no such cut in force")
    if "system" in L and L["system"] != facts.get("system"):
        deny("signature-invalid: lift for another system")
    if L["scope"] != cut["scope"]:
        deny("signature-invalid: lift scope is not the cut's")
    if L["epoch"] != cut["epoch"]:
        deny("signature-invalid: stale veto epoch")
    if cut["provisional"] and cut["wide"]:
        deny("a provisional wide cut is never lifted by a message")
    if "restore" in w and L["by"] != "root":
        # a restore is judged on the root path only: a Lift that carries one
        # and is not by: root (a retraction among them) lifts nothing (rule 14)
        deny("signature-invalid: a Lift that carries a restore is by: root")
    _PEOPLE[0] = []
    if "approvals" in w:
        # sign what you see: each person signed this Lift's canonical action
        people, a, _ = check_approvals(pins, facts, w["approvals"], w["action"])
        if a["type"] != "lift" or a["subject"] != cut["id"] or a["scope"] != cut["scope"]:
            deny("approvals: the action is not this Lift")
        _PEOPLE[0] = people
    if "drill" in L:
        return _drill_lift(pins, facts, state, w, L, cut, now_ms)
    rno = bool(pins.get("restoreNeedsOwner")) or bool(pins.get("physical"))
    role = cut["role"]
    # rule 13.1: every complete Lift waits out the cooling-off, except the
    # exempt rows; the root path's own wait is its cooling-off (rule 14)
    cool = True
    wait = COOLING_MS
    logged = bool(pins.get("root"))        # rule 10.6: every Lift beyond the owner's own is logged
    if cut["wide"] and (cut["broad"] or L["by"] == "root"):
        _root_path(pins, state, w, L, cut, now_ms)
        cool = False
    elif cut["wide"]:
        # an authority's lasting wide cut whose scope is not broad (device: or
        # owner:): the root path, or, while unconfirmed, that authority's own
        # retraction and the owner's part (rules 13 and 13.1)
        if cut.get("confirmers"):
            deny("signature-invalid: a confirmed cut is lifted only by the root path")
        _retraction(pins, facts, state, w, L, cut, now_ms)
        if not _owner_part(pins, w, L, owner_present):
            return _pending(cut)
    elif role == "authority" and pins.get("root"):
        # under a root, an authority's cut that is not wide (recorded before
        # the root was pinned): the root path, or the authority's own
        # retraction and the owner's part (rule 13)
        if L["by"] == "root":
            _root_path(pins, state, w, L, cut, now_ms)
            cool = False
        else:
            _retraction(pins, facts, state, w, L, cut, now_ms)
            if not _owner_part(pins, w, L, owner_present):
                return _pending(cut)
    elif role == "authority":
        # without a root, the same authority key and the owner's part, or the
        # Command Center's lift key and the owner (rule 13)
        if L["by"] == "cut-authority":
            _retraction(pins, facts, state, w, L, cut, now_ms)
            if not _owner_part(pins, w, L, owner_present):
                return _pending(cut)
        else:
            if L["by"] != "command-center":
                deny("signature-invalid: not the authority's own retraction")
            if _former(pins, cut) is not None:
                # an authority's cut from before a move: only its own
                # retraction (or, under a root, the root's restore); never a
                # Command Center's lift key with the owner (rule 18)
                deny("signature-invalid: an authority's cut from before a move is lifted only by its own retraction")
            how = _cc_lift(pins, facts, state, w, L, cut, owner_present, now_ms)
            if not how:
                deny("signature-invalid: needs the Command Center's lift key")
            if how == "row" and not _owner_part(pins, w, L, owner_present):
                return _pending(cut)
    elif role == "owner" and cut.get("safety"):
        logged = False                     # the owner's own cut
        wait = _safety_lift(pins, facts, state, w, L, cut, owner_present, now_ms)
    elif role == "owner":
        cool = False                       # the owner's own cut, by the owner
        if L["by"] != "owner":
            deny("signature-invalid: an owner's cut is lifted by the owner")
        ok = False
        if "signature" in w:
            if not verify_typed(cut["signerKey"], "lift", L, w["signature"]):
                forged("signature-invalid: not the owner key that cut")
            ok = True
        if not ok and "ownerSignature" in w:
            ok = _owner_part(pins, w, L, False, cut["signerKey"])
        if not ok and any(p[2] for p in _PEOPLE[0]):
            ok = True                      # the owner's approval of this Lift, on their own app
        if pins.get("physical"):
            ok = False         # at a physical system, only the owner in person (rule 13)
        if not ok and not owner_present:
            return _pending(cut)
    elif role in ("system", "command-center", "tripwire"):
        noroot_broad = role == "command-center" and cut["broad"]
        if noroot_broad or cut.get("why") in TIMER_OR_MOVE:
            cool = False                   # its own 24-hour wait; a timer and a move (rule 13.1)
        need_by = "key-holders" if noroot_broad else "command-center"
        if _former(pins, cut) is None and L["by"] != need_by:
            deny("signature-invalid: lift.by must be " + need_by)
        how = _cc_lift(pins, facts, state, w, L, cut, owner_present, now_ms)
        if how == "row" and L["by"] != need_by:
            deny("signature-invalid: lift.by must be " + need_by)
        if not how:
            deny("signature-invalid: needs the Command Center's lift key")
        if how == "moved":
            pass                                     # the owner in person, a written review, the row's wait
        elif cut.get("why") in WARDEN_OWN:
            # the Warden's own cuts (AI-off latch, tamper): the owner's
            # presence, checked by the judge itself; a key's word or a host's
            # flag never counts; a tamper cut also needs its inspection record
            if cut["why"] == "tamper" and "review" not in L:
                deny("signature-invalid: a tamper cut is lifted only with the inspection record (review)")
            if not owner_present:
                return _pending(cut)
        elif role == "tripwire":
            if "review" not in L:
                deny("tripwire lift without review")
            if cut["elapsedMs"] < TRIP_WAIT_MS:
                deny("tripwire wait: 1 h on the monotonic clock")
        if noroot_broad and how == "row":
            hs = L.get("holders", [])
            if len(set(h for h in hs if h)) < 3:
                deny("fewer than 3 key holders")
            if "review" not in L:
                deny("no published review")
            if cut["elapsedMs"] < NOROOT_WIDE_WAIT_MS:
                deny("wait: 24 h on the monotonic clock")
        # the self-cut too needs the owner, whatever restoreNeedsOwner says (rule 13)
        owner_needed = role in ("command-center", "tripwire") and not noroot_broad or \
            (role == "system" and (rno or cut.get("why") in OWNER_ALWAYS)) or (noroot_broad and rno)
        if how == "row" and cut.get("why") not in WARDEN_OWN and owner_needed \
                and not _owner_part(pins, w, L, owner_present):
            return _pending(cut)
    else:
        deny("unknown role")
    if cool and logged:
        _lift_log(pins, state, w, L, cut, now_ms)
    if cool:
        return _hold(state, facts, L, cut, wait)
    # lifted, if its IDs find room (rule 9.4)
    if _id_full(state, state["usedLifts"], L["id"]) or \
            ("restore" in w and _id_full(state, state["usedRestores"], w["restore"]["restore"]["id"])):
        if _is_memory_full(cut) and "restore" not in w:
            # the system's own memory-full cut is lifted without a place in
            # the list: its ID never comes back, so a replay finds no cut
            _remove_cut(state, cut)
            return {"lifted": cut["id"], "cutEpoch": state["cutEpoch"], "cuts": len(state["cuts"])}
        _memory_full(state, facts)
        raise Refuse(409, "conflict: no room to remember the Lift's ID: memory-full", keep=True)
    _remove_cut(state, cut)
    remember_bounded(state["usedLifts"], L["id"], state)
    if "restore" in w:
        remember_bounded(state["usedRestores"], w["restore"]["restore"]["id"], state)
    return {"lifted": cut["id"], "cutEpoch": state["cutEpoch"], "cuts": len(state["cuts"])}


def _remove_cut(state, cut):
    """A cut leaves the cut set; a held Lift for it goes with it."""
    state["cuts"] = [c for c in state["cuts"] if c is not cut]
    state["held"] = [h for h in state["held"] if not (h["cut"] == cut["id"] and h.get("key", "") == cut.get("signerKey", ""))]


def _cooling_answer(h):
    """202 with coolingSec: the whole seconds left, rounded up (rule 13.1)."""
    left = max(h.get("waitMs", COOLING_MS) - h.get("ageMs", 0), 0)
    return {"coolingSec": (left + SEC - 1) // SEC, "_status": 202}


def _single_person(pins):
    """Rule 13.2: the Card's brain block states that no second owner
    credential is enrolled (`secondOwner: false`)."""
    return pins.get("secondOwner") is False


def _safety_lift(pins, facts, state, w, L, cut, owner_present, now_ms):
    """Rule 13.2: an owner's safety cut is lifted by two parties, the owner's
    part and either a second owner credential or a person at the Command
    Center (an approval the Command Center's Lift carries), each signing what
    they see, and held for the cooling-off. On a system whose Card states no
    second owner credential is enrolled, the owner alone, held 24 hours.
    Returns the hold; one party alone waits (202).
    Owner parties count by key (the owner in person is the owner who cut;
    at a physical system only in person) or by the account of an owner's
    approval, never both added together. A Command Center's lift key alone
    is not a person."""
    physical = bool(pins.get("physical"))
    if L["by"] not in ("owner", "command-center"):
        deny("signature-invalid: a safety cut is lifted by the owner, or the Command Center with the owner")
    keys, cc = set(), False
    if L["by"] == "owner" and "signature" in w:
        if not verify_typed(cut["signerKey"], "lift", L, w["signature"]):
            forged("signature-invalid: not the owner key that cut")
        if not physical:
            keys.add(cut["signerKey"])
    elif L["by"] == "command-center":
        if _cc_lift(pins, facts, state, w, L, cut, owner_present, now_ms) != "row":
            deny("signature-invalid: needs the Command Center's lift key")
        # a person at the Command Center is the approval it carries; without
        # a root, on the Command Center's word beside its lift key
        cc = not pins.get("root") and bool(_PEOPLE[0])
    if "ownerSignature" in w:
        k = None
        for a in pins.get("cutAuthorities", []):
            if a.get("by") == "owner" and verify_typed(a["key"], "lift", L, w["ownerSignature"]):
                k = a["key"]
                break
        if k is None:
            forged("signature-invalid: ownerSignature")
        if not physical:
            keys.add(b64u_encode(key_bytes(k)))
    if owner_present:
        keys.add(cut["signerKey"])
    owner_accounts = {p[0] for p in _PEOPLE[0] if p[2]}
    if pins.get("root") and any(p[1] in ("operator", "key-holder") for p in _PEOPLE[0]):
        cc = True
    owners = max(len(keys), len(owner_accounts))
    if owners >= 1 and (owners >= 2 or cc):
        return COOLING_MS
    if owners >= 1 and _single_person(pins):
        return SINGLE_PERSON_WAIT_MS
    return _pending(cut)


def _lift_log(pins, state, w, L, cut, now_ms):
    """Rule 10.6: under a root a Lift beyond the owner's own carries `liftLog`,
    the inclusion of {kind: "lift", at, cut, lift, approvals?} (lift: this Lift
    object) under a fresh head. Without it, or under a stale head, the Lift
    waits (202, proof: "stale") and the cut stays; a proof that
    does not verify, or names another Lift, is refused."""
    if "liftLog" not in w:
        raise Refuse(202, "the Lift waits for its log proof", body={"proof": "stale"})
    incl = check_inclusion(pins, w["liftLog"], "liftLog")
    e = incl["entry"]
    if e.get("kind") != "lift" or e.get("cut") != cut["id"] or e.get("lift") != L:
        deny("signature-invalid: liftLog is not this Lift's entry")
    if not is_fresh(state, now_ms, incl["head"]):
        raise Refuse(202, "the Lift's log proof is stale", body={"proof": "stale"})


def _hold(state, facts, L, cut, wait=COOLING_MS):
    """Rule 13.1: a complete Lift is held for the cooling-off, on the saved
    monotonic clock, then applied by the clock model if its cut is still in
    force with the same veto epoch. One held Lift per cut: another complete
    Lift for that cut answers the time left and changes nothing. At most 16
    held; a 17th is refused with 409. The Lift's ID is used once it is held."""
    for h in state["held"]:
        if h["cut"] == cut["id"] and h.get("key", "") == cut.get("signerKey", ""):
            return _cooling_answer(h)
    if len(state["held"]) >= HELD_MAX:
        raise Refuse(409, "conflict: 16 Lifts already held in their cooling-off")
    if _id_full(state, state["usedLifts"], L["id"]):
        if not _is_memory_full(cut):
            _memory_full(state, facts)
            raise Refuse(409, "conflict: no room to remember the Lift's ID: memory-full", keep=True)
        # the memory-full cut itself is held without a place in the list
    else:
        remember_bounded(state["usedLifts"], L["id"], state)
    h = {"lift": L["id"], "cut": cut["id"], "key": cut.get("signerKey", ""), "epoch": cut["epoch"], "ageMs": 0}
    if wait != COOLING_MS:
        h["waitMs"] = wait
    state["held"].append(h)
    return _cooling_answer(h)


def drill_refund_ok(refunds, age):
    """Rule 9.7: a drill of age `age` (dated by when its cut was applied) may
    leave the device ring only if no 30 days that hold its date already hold
    DRILL_CAP_REFUNDS drills that left it (`refunds`, their ages). So no 30
    days, by drill date, ever hold more than 2. Any 30 days holding the drill
    and some refunds hold no more than the 30 days starting, in age, at the
    youngest of them, so only those starts are checked."""
    for b in list(refunds) + [age]:
        if b <= age < b + DRILL_WINDOW_MS:
            if sum(1 for r in refunds if b <= r < b + DRILL_WINDOW_MS) >= DRILL_CAP_REFUNDS:
                return False
    return True


def _drill_lift(pins, facts, state, w, L, cut, now_ms):
    """Rule 9.7: the Command Center's Lift carrying `drill`, the salt, for its
    own cut whose `mark` is SHA-256("HEART-v1/drill" || 0x00 || salt). It needs
    no owner's part; under a root it carries its liftLog, and it is held for the cooling-off like
    every other Lift (rule 13.1), so a drill keeps the brain off as long as a
    real cut. Once held, the cut leaves the count of rule 10.5, always, and the
    device ring (rule 11.1) only while no 30 days that hold the drill's date
    already hold 2 drills taken off it (`drill_refund_ok`); the drill is
    counted in `drills`, and if taken off in `drillRefunds`, each dated by
    when the system applied its cut (its age), not by its salt Lift. A salt
    that does not match is refused as an error: the signature verified."""
    salt = need_b64u32(L["drill"], "lift.drill")
    if L["by"] != "command-center" or cut["role"] != "command-center" or not cut.get("mark"):
        deny("signature-invalid: a drill's salt ends only a marked Command Center cut")
    how = _cc_lift(pins, facts, state, w, L, cut, False, now_ms)
    if how != "row":
        deny("signature-invalid: a drill's Lift is signed by the Command Center's lift key")
    if hashlib.sha256(b"HEART-v1/drill\x00" + salt).digest() != b64u_decode(cut["mark"], 32):
        deny("signature-invalid: the drill's salt does not hash to the cut's mark")
    if pins.get("root"):
        _lift_log(pins, state, w, L, cut, now_ms)     # logged like every other Lift (rule 10.6)
    key = cut.get("signerKey", "")
    already = any(h["cut"] == cut["id"] and h.get("key", "") == key for h in state["held"])
    answer = _hold(state, facts, L, cut)
    if not already:
        state["wideHistory"] = [h for h in state["wideHistory"] if not (h["key"] == key and h["id"] == cut["id"])]
        age = cut.get("elapsedMs", 0)
        if drill_refund_ok(state.get("drillRefunds") or [], age):
            state["capRing"] = [r for r in state["capRing"] if not (r["key"] == key and r["id"] == cut["id"])]
            state["drillRefunds"] = sorted((state.get("drillRefunds") or []) + [age])
        state["drills"] = sorted((state.get("drills") or []) + [age])
    return answer


def _pending(cut):
    raise Refuse(202, "owner approval needed")


def _root_path(pins, state, w, L, cut, now_ms):
    root = pins.get("root")
    if L["by"] != "root":
        deny("signature-invalid: lift.by must be root")
    if "restore" not in w:
        deny("signature-invalid: no restore")
    r = w["restore"]
    R = r["restore"]
    if "liftLog" not in r:
        deny("signature-invalid: no liftLog")
    if R["id"] in state["usedRestores"]:
        raise Refuse(409, "conflict: restore used before")
    if not verify_typed(root["key"], "restore", R, r["signature"]):
        forged("signature-invalid: root signature")
    if R["cut"] != cut["id"] or L["cut"] != cut["id"]:
        deny("signature-invalid: restore names another cut")
    if R["scope"] != cut["scope"]:
        deny("signature-invalid: restore scope is not the cut's")
    at = parse_time_ns(R["at"])
    nb = parse_time_ns(R["notBefore"])
    na = parse_time_ns(R["notAfter"])
    # the wait of rules 13 and 14: a wide cut another authority confirmed
    # waits 24 hours (72 for all); every other cut on the root path, wide or
    # not, waits 1 hour, its cooling-off, except the root's own cut (rule 13.1)
    confirmed = len(cut.get("confirmers", [])) >= 1 and cut["wide"]
    if confirmed:
        wait = CONFIRMED_ALL_WAIT_MS if cut["scope"] == "all" else CONFIRMED_WAIT_MS
    elif cut.get("signerKey") and key_bytes(cut["signerKey"]) == key_bytes(root["key"]):
        wait = 0
    else:
        wait = ROOT_PATH_MIN_MS
    if nb < at or nb - at < wait * NS_PER_MS:
        deny("signature-invalid: wait shorter than the device's table")
    if na < nb:
        deny("signature-invalid: notAfter before notBefore")
    if R["epoch"] != cut["epoch"]:
        deny("signature-invalid: restore veto epoch is stale")
    t = trusted_ms(state, now_ms)
    if t and t * NS_PER_MS > na:
        deny("signature-invalid: restore expired")
    log = check_inclusion(pins, r["log"], "restore.log")
    ll = check_inclusion(pins, r["liftLog"], "restore.liftLog")
    no_split_view(log, ll)
    e = log["entry"]
    if e.get("kind") != "restore" or e.get("restore") != R or e.get("signature") != r["signature"]:
        deny("signature-invalid: restore log entry is not this restore")
    # the restore's signed at lies within minutes of its log time (rule 14)
    try:
        rat = parse_time_ns(e.get("at"))
    except ValueError:
        deny("signature-invalid: restore log entry time")
    if at < rat - RESTORE_BEFORE_LOG_MS * NS_PER_MS or at > rat + RESTORE_AFTER_LOG_MS * NS_PER_MS:
        deny("signature-invalid: restore dated more than 10 minutes before, or 5 after, its log entry")
    le = ll["entry"]
    if le.get("kind") != "lift" or le.get("cut") != cut["id"] or le.get("restore") != R["id"]:
        deny("signature-invalid: lift log entry does not match")
    try:
        lat = parse_time_ns(le.get("at"))
    except ValueError:
        deny("signature-invalid: lift log entry time")
    if lat < nb:
        deny("signature-invalid: lift logged before notBefore")
    # the wait runs in real time: from the witnessed head that proves the
    # restore is in the log, to the lift entry (rule 14)
    if wait and lat < parse_time_ns(log["head"]["at"]) + wait * NS_PER_MS:
        deny("signature-invalid: lift logged before the wait passed since the restore was witnessed")
    ci = cut.get("logIndex")
    if not (ll["index"] > log["index"] and (ci is None or log["index"] > ci)):
        deny("signature-invalid: log order must be cut < restore < lift")
    # rule 10.6: the lift entry, the newest proof, is under a fresh head; the
    # restore's own head is older by the wait
    if not is_fresh(state, now_ms, ll["head"]):
        raise Refuse(202, "the restore's lift entry is under a stale head", body={"proof": "stale"})


# ---------------------------------------------------------------- leases

def lease_ceiling(pins):
    hard = 300 if pins.get("physical") or pins.get("class") in ("KS-2", "KS-3") else 3600
    return min(pins.get("maxLeaseSec", 300), hard)


def validate_lease_wrapper(w):
    obj(w, "lease", ("lease", "signature"), ("certificate", "answerCertificate", "policyProof"))
    if "answerCertificate" in w and not isinstance(w["answerCertificate"], dict):
        bad("lease.answerCertificate")
    L = obj(w["lease"], "lease.lease",
            ("type", "system", "lease", "nonce", "cutEpoch", "models", "uses", "issuedAt", "expiresAt"),
            ("countersign", "offline", "warden", "scope", "policy", "fresh"))
    if L["type"] != "lease":
        bad("lease.type")
    need_str(L["system"], "lease.system", _SYSTEM, SYSTEM_ID_MAX)
    need_uuid(L["lease"], "lease.lease")
    need_str(L["nonce"], "lease.nonce", re.compile(r"^[A-Za-z0-9_-]{22,86}$"))
    try:
        if len(b64u_decode(L["nonce"])) < 16:
            bad("lease.nonce: under 128 bits")
    except ValueError as e:
        bad("lease.nonce: " + str(e))
    need_int(L["cutEpoch"], "lease.cutEpoch")
    if not isinstance(L["models"], list) or not 1 <= len(L["models"]) <= 16:
        bad("lease.models")
    for m in L["models"]:
        need_model(m, "lease.models[]")
    need_uses(L["uses"], "lease.uses")
    tns(L["issuedAt"], "lease.issuedAt")
    tns(L["expiresAt"], "lease.expiresAt")
    if "countersign" in L:
        if not isinstance(L["countersign"], dict):
            bad("lease.countersign")
        for u, v in L["countersign"].items():
            need_enum(u, "countersign use", USES)
            need_enum(v, "countersign value", ("answer", "lease"))
    if "offline" in L:
        o = obj(L["offline"], "lease.offline", ("maxSec", "uses"), ("stepDown", "envelope"))
        need_int(o["maxSec"], "offline.maxSec", 0, 86400)
        need_uses(o["uses"], "offline.uses", 0)
        if "envelope" in o:
            need_str(o["envelope"], "offline.envelope", ENVELOPE_NAME)
    if "warden" in L:
        need_key(L["warden"], "lease.warden")
    if "scope" in L:
        need_scope(L["scope"], "lease.scope")
    if "policy" in L:
        p = obj(L["policy"], "lease.policy", ("id", "approvedAt", "expiresAt"))
        need_uuid(p["id"], "policy.id")
        tns(p["approvedAt"], "policy.approvedAt")
        tns(p["expiresAt"], "policy.expiresAt")
    if "fresh" in L and L["fresh"] is not True:
        bad("lease.fresh: only true")
    if "policyProof" in w:
        if "policy" not in L:
            bad("policyProof without lease.policy")
        pp = obj(w["policyProof"], "policyProof", ("policy", "approvals", "action"), ("log",))
        if not isinstance(pp["policy"], dict):
            bad("policyProof.policy: not an object")
        if "log" in pp and not isinstance(pp["log"], dict):
            bad("policyProof.log: not an object")
    need_sig(w["signature"], "signature")
    check_signed_numbers(L, "lease")
    return L


def accept_lease(pins, facts, state, w, now_ms):
    L = validate_lease_wrapper(w)
    if L["system"] != facts.get("system"):
        deny("lease for another system")
    if pins.get("class", "KS-0") != "KS-0" or pins.get("warden"):
        if "warden" not in L or not pins.get("warden") or key_bytes(L["warden"]) != key_bytes(pins["warden"]):
            deny("lease for another Warden")
    iat = parse_time_ns(L["issuedAt"])
    exp = parse_time_ns(L["expiresAt"])
    if exp <= iat:
        deny("lease length not positive")
    # only models and uses in the system's configuration (rule 3.4)
    for m in L["models"]:
        if not model_allowed(facts, m):
            deny("lease names a model outside the system's configuration")
    for u in L["uses"]:
        if u not in facts.get("uses", []):
            deny("lease names a use outside the system's configuration")
    if "scope" in L and not scope_matches(L["scope"], facts):
        deny("lease scope does not cover this system")
    # signature and certificate (rules 3.4, 16, 17)
    key = pins.get("commandCenter", {}).get("lease")
    if pins.get("root"):
        if "certificate" not in w:
            deny("lease without certificate under a root")
        if "scope" not in L:
            deny("lease without scope under a root")
        c = check_certificate(pins, state, w["certificate"], "lease", iat, facts, now_ms)
        if not any(scope_within(L["scope"], x) for x in c["scopes"]):            # strict
            deny("lease scope outside the certificate's scopes")
        if not key or key_bytes(c["key"]) != key_bytes(key):
            deny("certified lease key is not the pinned Command Center's")
    elif not key:
        deny("no lease key pinned")
    if not verify_typed(key, "lease", L, w["signature"]):
        for f in pins.get("formerCommandCenters") or []:
            old = (f.get("keys") or {}).get("lease")
            if old and verify_typed(old, "lease", L, w["signature"]):
                # a key this system no longer pins: an error, not a forgery
                deny("lease signed by a Command Center this system moved away from")
        forged("lease signature")
    # under a root, the answer key's certificate travels with the lease (rules 5 and 16)
    if pins.get("root") and "answerCertificate" in w:
        ac = check_certificate(pins, state, w["answerCertificate"], "answer", iat, facts, now_ms)
        akey = pins.get("commandCenter", {}).get("answer")
        if not akey or key_bytes(ac["key"]) != key_bytes(akey):
            deny("certified answer key is not the pinned Command Center's")
        if not any(scope_within(L["scope"], x) for x in ac["scopes"]):
            deny("answer certificate does not cover the lease's scope")
    # rule 3.5: the lease policy a person approved, and its end
    if "policy" in L:
        ap = parse_time_ns(L["policy"]["approvedAt"])
        ex = parse_time_ns(L["policy"]["expiresAt"])
        if ex < ap or ex - ap > POLICY_MAX_MS * NS_PER_MS:
            deny("policy: expiresAt is not within 30 days after approvedAt")
        t = trusted_ms(state, now_ms)
        if t and t * NS_PER_MS > ex:
            deny("policy: ended on the system's trusted time")
    elif state.get("policySeen"):
        deny("a lease without policy after one with it")
    proven = None
    if "policy" in L:
        if "policyProof" in w:
            proven = _policy_proof(pins, facts, state, L, w["policyProof"], now_ms)
        elif L["policy"]["id"] != state.get("policyProven") and state.get("policyProofSeen"):
            # rule 3.5: once a Command Center has sent one proof, every new
            # policy id comes with its own
            deny("policy: a new policy id without policyProof")
    # rule 3.1: the current renewal's nonce, within 600 s, used once
    fresh = [n for n in state["nonces"] if n["nonce"] == L["nonce"] and n.get("ageMs", 0) <= NONCE_WINDOW_MS]
    if L["nonce"] in state["usedNonces"]:
        deny("nonce used before")
    if not fresh:
        deny("nonce not sent in the last 600 s")
    # rule 3.2: fencing
    if L["cutEpoch"] != state["cutEpoch"]:
        deny("stale cut epoch")
    # rule 3.3: issuedAt not ahead of a synchronised clock; with a Warden,
    # which judges on its own trusted time (its time floor), not ahead of
    # that either (rule 20; HEART Warden 1.0, Section 5 rule 6)
    t = trusted_ms(state, now_ms) if pins.get("warden") else now_ms
    if t and iat > (t + ISSUED_AHEAD_MS) * NS_PER_MS:
        deny("issuedAt in the future")
    dur = min((exp - iat) // NS_PER_MS, lease_ceiling(pins) * SEC)
    state["usedNonces"].append(L["nonce"])
    state["nonces"] = [n for n in state["nonces"] if n["nonce"] != L["nonce"]]
    if "policy" in L:
        state["policySeen"] = True            # for good (rule 3.5)
    if proven is not None:
        state["policyProven"] = proven        # only the id is kept (rule 3.5)
        state["policyProofSeen"] = True       # for good
    if L.get("fresh") is True:
        # the lapse before this lease was the Command Center's choice: erase
        # the store (rule 24), with no cut recorded and no cap spent
        state["scratchEpoch"] = state.get("scratchEpoch", 0) + 1
    state["lease"] = {"id": L["lease"], "models": [{"id": m["id"], "version": m["version"]} for m in L["models"]],
                      "uses": list(L["uses"]), "durationMs": dur, "elapsedMs": 0}
    return {"lease": L["lease"], "durationMs": dur, "brainless": brainless(state)}


def _policy_proof(pins, facts, state, L, pp, now_ms):
    """Rule 3.5 under a root: the wrapper of the first lease under a policy id
    carries `policyProof` {policy, log, approvals, action}: the policy itself; the
    inclusion, under a fresh head, of its entry {kind: "policy", at, id,
    policy, approvedAt, expiresAt, ...}, whose `policy` is the lower-case hex
    SHA-256 of the policy's RFC 8785 JSON; and the people's approvals of the
    canonical action {type: "policy", subject: the policy id, policy: that
    digest, ...}, from the system's owner or from two persons of different
    accounts (the proposer may be one).
    Returns the proven policy id; anything that fails refuses the lease."""
    pol = L["policy"]
    digest = hashlib.sha256(jcs(pp["policy"])).hexdigest()
    if not pins.get("root"):
        # no log: the approvals are the Command Center's word (HEART Command
        # Center 1.0, Section 4.5 rule 2); they still name this policy
        _, a, _ = check_approvals(pins, facts, pp["approvals"], pp["action"])
        if a["type"] != "policy" or a["subject"] != pol["id"] or a.get("policy") != digest:
            deny("policyProof: the approvals are for another action")
        return pol["id"]
    if "log" not in pp:
        deny("policyProof: under a root the policy entry's inclusion is required")
    incl = check_inclusion(pins, pp["log"], "policyProof.log")
    e = incl["entry"]
    if e.get("kind") != "policy" or e.get("id") != pol["id"] or e.get("policy") != digest \
            or e.get("approvedAt") != pol["approvedAt"] or e.get("expiresAt") != pol["expiresAt"]:
        deny("policyProof: the log entry is not this policy")
    if not is_fresh(state, now_ms, incl["head"]):
        deny("policyProof: the proof is stale")
    people, a, proposer = check_approvals(pins, facts, pp["approvals"], pp["action"], proposer_ok=True)
    if a["type"] != "policy" or a["subject"] != pol["id"] or a.get("policy") != digest:
        deny("policyProof: the approvals are for another action")
    if any(p[2] for p in people) or (proposer and _proposer_is_owner(facts, pp, a)):
        return pol["id"]                      # the system's owner approved
    if len(people) + (1 if proposer else 0) >= 2:
        return pol["id"]                      # two persons of different accounts
    deny("policyProof: the policy needs the system's owner, or two persons")


def _proposer_is_owner(facts, pp, a):
    """The proposer's own approval is the system's owner's (role owner)."""
    for ap in pp["approvals"]:
        e = ap["passkeyLog"]["entry"]
        if e.get("account") == a["proposer"]:
            return e.get("role") == "owner" and e.get("owner") is not None and e.get("owner") == facts.get("owner")
    return False


def _covers(c, model, use):
    if c["kind"] == "brain-off":
        return True
    if c["kind"] == "revoke-model":
        return model is not None and c["model"]["id"] == model["id"] and c["model"]["version"] == model["version"]
    if c["kind"] == "revoke-use":
        return c["use"] == use
    return False
def brainless(state):
    L = state.get("lease")
    if not L or L.get("elapsedMs", 0) >= L["durationMs"]:
        return True
    for m in L["models"]:
        for u in L["uses"]:
            if not any(_covers(c, m, u) for c in state["cuts"]):
                return False
    return True


def consult(state, inp):
    obj(inp, "consult", ("model", "use"))
    need_model(inp["model"], "consult.model")
    need_enum(inp["use"], "consult.use", USES)
    L = state.get("lease")
    if not L:
        raise Refuse(409, "no lease")
    if L.get("elapsedMs", 0) >= L["durationMs"]:
        raise Refuse(409, "lease ran out on the monotonic clock")
    m = {"id": inp["model"]["id"], "version": inp["model"]["version"]}
    if m not in L["models"]:
        raise Refuse(409, "model not in the lease")
    if inp["use"] not in L["uses"]:
        raise Refuse(409, "use not in the lease")
    for c in state["cuts"]:
        if _covers(c, m, inp["use"]):
            raise Refuse(409, "under cut " + c["id"])
    return {"consult": True, "leftMs": L["durationMs"] - L.get("elapsedMs", 0)}


# ---------------------------------------------------------------- key rotation

def check_rotation(pins, facts, state, inp, now_ms):
    """A key rotation (rule 17; HEART Warden 1.0, Section 3 rule 9): the body
    of `PUT /heart/v1/brain/command-center` with `rotations`, approved by the
    owner in person. Each pinned key that changes has exactly one statement
    {rotation: {type, purpose, old, new, at, overlapSec?}, signature,
    certificate?}, signed (type `rotation`) by the old key the system pinned
    for that job, naming the new key in the body; `at` later than the last
    statement accepted; under a root, with the new key's certificate for that
    job. The body keeps the pinned `url`, so a move carries no rotations.
    Every refusal is an error, never a forgery. No cut is recorded."""
    obj(inp, "rotation input", ("pinnedUrl", "body"), ("lastAt", "ownerPresent"))
    need_str(inp["pinnedUrl"], "pinnedUrl", maxlen=2000)
    last = inp.get("lastAt")
    last_ns = tns(last, "lastAt") if last is not None else None
    body = obj(inp["body"], "body", ("url", "keys", "rotations"))
    need_str(body["url"], "body.url", maxlen=2000)
    cc = pins.get("commandCenter", {})
    keys = obj(body["keys"], "body.keys", ("lease", "cut", "lift", "answer"), ("decision",))
    for p, k in keys.items():
        need_key(k, "body.keys." + p)
    for p in ROTATION_PURPOSES:
        if cc.get(p) and p not in keys:
            bad("body.keys: the full set of keys after the rotation names every pinned key")
    rots = body["rotations"]
    if not isinstance(rots, list) or not 1 <= len(rots) <= len(ROTATION_PURPOSES):
        bad("body.rotations")
    stmts = []
    for st in rots:
        obj(st, "rotations[]", ("rotation", "signature"), ("certificate",))
        R = obj(st["rotation"], "rotation", ("type", "purpose", "old", "new", "at"), ("overlapSec",))
        if R["type"] != "rotation":
            bad("rotation.type")
        need_enum(R["purpose"], "rotation.purpose", ROTATION_PURPOSES)
        need_key(R["old"], "rotation.old")
        need_key(R["new"], "rotation.new")
        at_ns = tns(R["at"], "rotation.at")
        if "overlapSec" in R:
            need_int(R["overlapSec"], "rotation.overlapSec", 0, OVERLAP_MAX_SEC)
        need_sig(st["signature"], "rotation.signature")
        check_signed_numbers(R, "rotation")
        stmts.append((st, R, at_ns))
    if inp.get("ownerPresent") is not True:
        deny("presence-required: the owner approves a rotation in person")
    if body["url"] != inp["pinnedUrl"]:
        deny("a rotation keeps the pinned Command Center's url; a move carries no rotations")
    changed = {p for p in ROTATION_PURPOSES if p in keys and (not cc.get(p) or key_bytes(keys[p]) != key_bytes(cc[p]))}
    seen = set()
    newest = last_ns
    for st, R, at_ns in stmts:
        p = R["purpose"]
        if p in seen:
            deny("two statements for one key")
        seen.add(p)
        if p not in changed:
            deny("a statement for a key that does not change")
        if not cc.get(p) or key_bytes(R["old"]) != key_bytes(cc[p]):
            deny("old is not the key this system pinned for " + p)
        if key_bytes(R["new"]) != key_bytes(keys[p]):
            deny("new is not the key the approved body names")
        if not verify_typed(cc[p], "rotation", R, st["signature"]):
            deny("not signed by the old key of that job")
        if last_ns is not None and at_ns <= last_ns:
            deny("not later than the last rotation accepted")
        if pins.get("root"):
            if "certificate" not in st:
                deny("under a root a rotation carries the new key's certificate")
            c = check_certificate(pins, state, st["certificate"], p, at_ns, facts, now_ms,
                                  cc_cut=R["new"] if p == "cut" else None)
            t = trusted_ms(state, now_ms)
            if t and t * NS_PER_MS > parse_time_ns(c["notAfter"]):
                deny("certificate: ended on the system's trusted time")
            if key_bytes(c["key"]) != key_bytes(R["new"]):
                deny("the certificate names another key than the new one")
        newest = at_ns if newest is None else max(newest, at_ns)
    missing = changed - seen
    if missing:
        deny("a key changes without a statement: " + ", ".join(sorted(missing)))
    overlap = {}
    for st, R, at_ns in stmts:
        if R["purpose"] in ("lease", "cut", "answer"):     # the old lift and decision keys never count again
            overlap[R["purpose"]] = R.get("overlapSec", OVERLAP_DEFAULT_SEC)
    latest = max(stmts, key=lambda x: x[2])[1]["at"]
    return {"keys": {p: keys[p] for p in sorted(keys)}, "overlapSec": dict(sorted(overlap.items())),
            "lastAt": latest}


# ---------------------------------------------------------------- scratch key (rule 24)

def scratch_key(secret: bytes, epoch: int, model_hashes, scratch_epoch: int = 0) -> bytes:
    """API Standard 7.4 rule 24, `sealed`: the key of the brain's own store,
    HMAC-SHA256 under the Warden's 32-byte secret of "HEART-v1/scratch", a zero
    byte, the cut epoch as 8 bytes big-endian, and the SHA-256 of every model
    the lease names, sorted in byte order with repeats removed. A new epoch or
    a new model gives a key from which the old one cannot be derived. A
    scratch epoch above 0 (raised by a lease with `fresh` and by a lapse over
    an hour) follows the cut epoch as 8 more bytes; at 0 it adds nothing, so
    a store sealed before it existed opens the same."""
    import hmac
    se = scratch_epoch.to_bytes(8, "big") if scratch_epoch else b""
    msg = b"HEART-v1/scratch\x00" + epoch.to_bytes(8, "big") + se + b"".join(sorted(set(model_hashes)))
    return hmac.new(secret, msg, hashlib.sha256).digest()


def run_scratch(inp):
    obj(inp, "scratch", ("secret", "epoch", "models"), ("scratchEpoch",))
    need_str(inp["secret"], "scratch.secret", _HEX64)
    need_int(inp["epoch"], "scratch.epoch")
    se = need_int(inp.get("scratchEpoch", 0), "scratch.scratchEpoch")
    if not isinstance(inp["models"], list) or not 1 <= len(inp["models"]) <= 16:
        bad("scratch.models")
    for m in inp["models"]:
        need_str(m, "scratch.models[]", _HEX64)
    return scratch_key(bytes.fromhex(inp["secret"]), inp["epoch"], [bytes.fromhex(m) for m in inp["models"]], se).hex()


def run_bucket(inp):
    obj(inp, "bucket", ("key", "id", "system"))
    if not isinstance(inp["id"], str) or not isinstance(inp["system"], str):
        bad("bucket: id and system are strings")
    return bucket(key_bytes(need_key(inp["key"], "bucket.key")), inp["id"], inp["system"])


# ---------------------------------------------------------------- the reference relay (HEART Command Center 1.0, Section 4.9)

def _relay_verify(pins, facts, msg):
    """What a relay checks once before it sends one switch message to more
    than one device: well-formed by its schema, and signed under a key the
    target devices pinned, or one a valid root certificate names for that
    job. The devices still judge everything else themselves."""
    obj(msg, "message", ("kind", "wrapper"))
    kind, w = need_enum(msg["kind"], "message.kind", ("cut", "lift")), msg["wrapper"]
    st = new_state()
    if kind == "cut":
        s = validate_cut_wrapper(w)
        cands = cut_signers(pins, facts, st, w, s)
        if "key" in s:
            cands = [c for c in cands if key_bytes(c[0]) == key_bytes(s["key"])]
        if not any(verify_typed(c[0], "cut", s, w["signature"]) for c in cands):
            deny("relay: the cut does not verify under a pinned or certified key")
        return
    L = validate_lift_wrapper(w)
    if L["by"] == "root":
        r = w.get("restore")
        if not pins.get("root") or not r or not verify_typed(pins["root"]["key"], "restore", r["restore"], r["signature"]):
            deny("relay: the restore does not verify under the root key")
        return
    keys = [k for k in ((pins.get("commandCenter") or {}).get("lift"),) if k]
    keys += [a["key"] for a in pins.get("cutAuthorities", [])]
    if "certificate" in w and pins.get("root"):
        keys.append(check_certificate(pins, st, w["certificate"], CUT_PURPOSES + ("lift",),
                                      parse_time_ns(L["at"]), facts)["key"])
    if "signature" not in w or not any(verify_typed(k, "lift", L, w["signature"]) for k in keys):
        deny("relay: the Lift does not verify under a pinned or certified key")


def run_relay(pins, facts, inp):
    """The reference relay: it verifies a message once, sends it to every device
    only when it verifies, and counts each failure against its source; after
    10 failures from one source in an hour it takes nothing more from that
    source for an hour. A forgery is dropped at the relay, so it costs the
    devices no check. It charges no key: anyone can name one."""
    obj(inp, "relay", ("source", "devices", "message"), ("failures", "blockedAgeMs"))
    need_str(inp["source"], "relay.source", maxlen=200)
    n = need_int(inp["devices"], "relay.devices", 1, 10 ** 7)
    fails = inp.get("failures", [])
    if not isinstance(fails, list):
        bad("relay.failures")
    fails = [a for a in fails if need_int(a, "relay.failures[]") < HOUR]
    blocked = inp.get("blockedAgeMs")
    if blocked is not None and need_int(blocked, "relay.blockedAgeMs") < RELAY_BLOCK_MS:
        return {"ok": False, "status": 429, "result": {"sent": 0, "deviceChecks": 0, "failures": len(fails), "blocked": True}}
    try:
        _relay_verify(pins, facts, inp["message"])
    except (Refuse, ValueError, KeyError, TypeError, JCSError) as e:
        fails.append(0)
        status = e.status if isinstance(e, Refuse) else 400
        return {"ok": False, "status": status, "result": {"sent": 0, "deviceChecks": 0, "failures": len(fails),
                                                          "blocked": len(fails) >= RELAY_FAILURES}}
    return {"ok": True, "status": 200, "result": {"sent": n, "deviceChecks": n, "failures": len(fails), "blocked": False}}


# ---------------------------------------------------------------- vector runner

def run(v):
    """Run one vector; return {"ok", "status"?, "result"?, "why"?}."""
    kind = v["kind"]
    inp = v.get("input")
    try:
        if kind == "b64":
            data = b64u_decode(inp["text"], inp.get("len"))
            return {"ok": True, "result": data.hex()}
        if kind == "time":
            ns = parse_time_ns(inp["text"])
            return {"ok": True, "result": [ns // 1_000_000_000, ns % 1_000_000_000]}
        if kind == "jcs":
            val = parse_json_strict(inp["text"], allow_float=inp.get("floats", False))
            return {"ok": True, "result": jcs(val, allow_float=inp.get("floats", False)).decode("utf-8")}
        if kind == "typed":
            if "signature" in inp:
                return {"ok": verify_typed(inp["key"], inp["type"], inp["object"], inp["signature"])}
            return {"ok": True, "result": signed_bytes(inp["type"], inp["object"]).hex()}
        if kind == "merkle":
            op = inp["op"]
            if op == "leaf":
                return {"ok": True, "result": leaf_hash(inp["entry"]).hex()}
            if op == "root":
                return {"ok": True, "result": tree_hash([leaf_hash(e) for e in inp["entries"]]).hex()}
            if op == "verify":
                ok = verify_inclusion(leaf_hash(inp["entry"]), inp["index"], inp["size"],
                                      [bytes.fromhex(p) for p in inp["path"]], bytes.fromhex(inp["root"]))
                return {"ok": ok}
            raise ValueError("op")
        if kind == "bucket":
            return {"ok": True, "result": run_bucket(inp)}
        if kind == "scratch":
            return {"ok": True, "result": run_scratch(inp)}
        if kind == "approval-action":
            return {"ok": True, "result": run_action(inp)}
        pins = v.get("pins") or {}
        facts = facts_from_config(v.get("config"))
        del _HEADS_SEEN[:]
        del _JOBS_SEEN[:]
        _JOBS[0] = dict((v.get("state") or {}).get("keyJobs") or {})
        _REVOKED[0] = tuple((v.get("state") or {}).get("revoked") or ())
        _WCERTS[0] = tuple((v.get("state") or {}).get("witnessCertificates") or ())
        if kind == "head":
            n = check_head(pins, inp)
            return {"ok": True, "status": 200, "result": {"witnesses": n}}
        if kind == "relay":
            return run_relay(pins, facts, inp)
        _CAP[0] = None
        if v.get("capacity") is not None:
            cap = obj(v["capacity"], "capacity", ("cuts", "ids", "memoryFullId"))
            need_int(cap["cuts"], "capacity.cuts", 2)
            need_int(cap["ids"], "capacity.ids", 1, SEEN_MAX - 1)
            need_uuid(cap["memoryFullId"], "capacity.memoryFullId")
            _CAP[0] = cap
        state = load_state(expand_runs(v.get("state")))
        if _CAP[0]:
            ages = state.get("idAgeMs") or {}
            state["idAgeMs"] = {x: ages.get(x, 0) for lst in _limited_lists(state) for x in lst}
        tick(state, v.get("monoStepMs", 0))
        now = synchronised_ms(v["clock"]) if v.get("clock") is not None else v.get("now", 0)
        drop_ended_revocations(state, now)
        _REVOKED[0] = tuple(state["revoked"])
        ticked = json.loads(json.dumps(state))
        if kind == "rotation":
            return {"ok": True, "status": 200, "result": check_rotation(pins, facts, state, inp, now)}
        if kind == "cut":
            if "own" in inp:
                res = own_cut(pins, facts, state, inp["own"])
            else:
                res = apply_cut(pins, facts, state, inp, now)
        elif kind == "lift":
            res = check_lift(pins, facts, state, inp, now)
        elif kind == "lease":
            if "consult" in inp:
                res = consult(state, inp["consult"])
            elif "revocations" in inp:
                res = apply_revocations(pins, state, inp)
            elif "witnessCertificates" in inp:
                res = apply_witness_certificates(pins, state, inp)
            else:
                res = accept_lease(pins, facts, state, inp, now)
        else:
            raise ValueError("unknown kind")
        if isinstance(res, dict) and res.get("outcome") == "staged":
            # a broad cut its step does not reach: nothing recorded (rule 9.8)
            return {"ok": True, "status": 200, "result": res, "_state": ticked}
        if _HEADS_SEEN:                               # an accepted message raises the time floor
            state["timeFloor"] = max(state.get("timeFloor", 0) or 0, max(_HEADS_SEEN))
        for k, j in _JOBS_SEEN:                       # one key, one job: remembered (rule 16)
            state["keyJobs"].setdefault(k, j)
        status = res.pop("_status", 200) if isinstance(res, dict) else 200
        return {"ok": True, "status": status, "result": res, "_state": state}
    except Refuse as r:
        if kind in ("bucket", "scratch", "approval-action"):
            return {"ok": False, "why": r.why}
        out = {"ok": False, "status": r.status, "why": r.why}
        if r.body is not None:
            out["result"] = r.body
        renewal = kind == "lease" and any(k in (inp or {}) for k in ("revocations", "witnessCertificates"))
        if kind in ("cut", "lift", "lease", "rotation") and not (kind == "lease" and "consult" in (inp or {})) \
                and not renewal:
            out["forgery"] = r.forgery                # refused and counted; never tamper
        if kind == "lease" and "consult" not in (inp or {}):
            del out["status"]                         # a refused lease or renewal reply has no HTTP status
        if kind == "rotation":
            return out                                # a rotation has no saved state here
        if r.keep:
            out["_state"] = state                     # a refusal for a full store records memory-full
        elif "ticked" in locals():
            out["_state"] = ticked                    # a refusal leaves the state as the clock step left it
        if r.forgery and "_state" in out and "forged" in out["_state"]:
            # the forgery counts per source (rule 20): the one change a
            # forgery makes; it never causes tamper
            f = out["_state"]["forged"]
            f[kind] = f.get(kind, 0) + 1
        return out
    except (ValueError, JCSError, KeyError, TypeError) as e:
        out = {"ok": False, "why": type(e).__name__ + ": " + str(e)[:80]}
        if kind in ("bucket", "scratch", "approval-action"):
            return out
        if kind in ("cut", "lift", "lease", "rotation") and not (kind == "lease" and "consult" in (inp or {})):
            out["forgery"] = False
        return out
