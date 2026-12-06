#!/usr/bin/env python3
"""test_vectors.py: run vectors.json against heart_switch.py.

    python3 test_vectors.py              # every vector must pass
    python3 test_vectors.py --selftest   # also: RFC 8785 Appendix B and
                                         # examples, RFC 8032 test vectors,
                                         # Merkle code against a naive build,
                                         # cross-check with `cryptography`,
                                         # the approval display template,
                                         # and that vectors.json regenerates
                                         # byte for byte
"""

import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import heart_switch as H  # noqa: E402


def run_vectors(path):
    with open(path) as f:
        doc = json.load(f)
    fails = 0
    counts = {}
    for v in doc["vectors"]:
        out = H.run(json.loads(json.dumps(v)))
        exp = v["expect"]
        got = {"ok": out["ok"]}
        if "status" in exp:
            got["status"] = out.get("status")
        if "result" in exp:
            got["result"] = out.get("result")
        if "forgery" in exp:
            got["forgery"] = out.get("forgery")
        counts[v["kind"]] = counts.get(v["kind"], 0) + 1
        if "stateAfter" in v:
            after = H.canonical_state(out["_state"]) if "_state" in out else None
            if after != H.expand_runs(v["stateAfter"]):
                fails += 1
                print("FAIL %s: stateAfter differs" % v["name"])
                continue
        if got != exp:
            fails += 1
            print("FAIL %s\n  expected %s\n  got      %s  (%s)" % (v["name"], exp, got, out.get("why")))
    total = len(doc["vectors"])
    print("vectors: %d/%d passed  (%s)" % (total - fails, total, " ".join("%s=%d" % kv for kv in sorted(counts.items()))))
    return fails == 0


# ---------------------------------------------------------------- self tests

RFC8785_B = [
    ("0000000000000000", "0"), ("8000000000000000", "0"),
    ("0000000000000001", "5e-324"), ("8000000000000001", "-5e-324"),
    ("7fefffffffffffff", "1.7976931348623157e+308"), ("ffefffffffffffff", "-1.7976931348623157e+308"),
    ("4340000000000000", "9007199254740992"), ("c340000000000000", "-9007199254740992"),
    ("4430000000000000", "295147905179352830000"),
    ("7fffffffffffffff", None), ("7ff0000000000000", None),
    ("44b52d02c7e14af5", "9.999999999999997e+22"), ("44b52d02c7e14af6", "1e+23"),
    ("44b52d02c7e14af7", "1.0000000000000001e+23"),
    ("444b1ae4d6e2ef4e", "999999999999999700000"), ("444b1ae4d6e2ef4f", "999999999999999900000"),
    ("444b1ae4d6e2ef50", "1e+21"),
    ("3eb0c6f7a0b5ed8c", "9.999999999999997e-7"), ("3eb0c6f7a0b5ed8d", "0.000001"),
    ("41b3de4355555553", "333333333.3333332"), ("41b3de4355555554", "333333333.33333325"),
    ("41b3de4355555555", "333333333.3333333"), ("41b3de4355555556", "333333333.3333334"),
    ("41b3de4355555557", "333333333.33333343"),
    ("becbf647612f3696", "-0.0000033333333333333333"),
    ("43143ff3c1cb0959", "1424953923781206.2"),
]

RFC8785_322_IN = ('{\n  "numbers": [333333333.33333329, 1E30, 4.50, 2e-3, 0.000000000000000000000000001],\n'
                  '  "string": "\\u20ac$\\u000F\\u000aA\'\\u0042\\u0022\\u005c\\\\\\"\\/",\n'
                  '  "literals": [null, true, false]\n}')
RFC8785_322_OUT = ('{"literals":[null,true,false],"numbers":[333333333.3333333,1e+30,4.5,0.002,1e-27],'
                   '"string":"€$\\u000f\\nA\'B\\"\\\\\\\\\\"/"}')
RFC8785_323_IN = ('{"\\u20ac":"Euro Sign","\\r":"Carriage Return","\\ufb33":"Hebrew Letter Dalet With Dagesh",'
                  '"1":"One","\\ud83d\\ude00":"Emoji: Grinning Face","\\u0080":"Control",'
                  '"\\u00f6":"Latin Small Letter O With Diaeresis"}')
RFC8785_323_ORDER = ["\r", "1", "\u0080", "ö", "€", "\U0001F600", "דּ"]

RFC8032 = [
    ("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
     "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "",
     "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"),
    ("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
     "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "72",
     "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"),
    ("c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7",
     "fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025", "af82",
     "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a"),
]


def naive_mth(leaves):
    """MTH exactly as RFC 9162 2.1.1 defines it, by recursion."""
    n = len(leaves)
    if n == 0:
        return hashlib.sha256(b"").digest()
    if n == 1:
        return leaves[0]
    k = 1
    while k * 2 < n:
        k *= 2
    return hashlib.sha256(b"\x01" + naive_mth(leaves[:k]) + naive_mth(leaves[k:])).digest()


SPEC_DIR = os.path.dirname(os.path.dirname(HERE))
FORMAL_DIR = os.path.join(os.path.dirname(os.path.dirname(SPEC_DIR)), "heart-core-rs", "formal")


def test_part9_lists_the_warden_tests():
    """HEART Warden 1.0, Section 15 rule 5 (W-15.5): every test ID the rule names is a row of Part 9."""
    with open(os.path.join(SPEC_DIR, "HEART-Warden-1.0.md"), encoding="utf-8") as f:
        warden = f.read()
    with open(os.path.join(SPEC_DIR, "HEART-Part-9-Testing-and-Certification-1.0.md"), encoding="utf-8") as f:
        part9 = f.read()
    import re
    rule = re.search(r"^5\. \*\*Tests\.\*\*(.*)$", warden.split("## 15.", 1)[1], re.M)
    named = re.findall(r"`(P6-[A-Z0-9-]+)`", rule.group(1)) if rule else []
    rows = set(re.findall(r"^\| `(P6-[A-Z0-9-]+)` \|", part9, re.M))
    missing = [t for t in named if t not in rows]
    return ([] if named else ["W-15.5: the rule's list of tests was not found"]) + \
        ["W-15.5: Part 9 has no row for %s" % t for t in missing]


def test_the_warden_proof_properties_are_model_checked():
    """HEART Warden 1.0, Section 15 rule 4 (W-15.4): each model and property the rule names is a TLA+ definition in
    heart-core-rs/formal/ that a .cfg there checks (check.sh runs TLC on every .cfg). Skipped when that folder is not
    beside the standard."""
    if not os.path.isdir(FORMAL_DIR):
        print("selftest: heart-core-rs/formal not found beside the standard; W-15.4 check skipped")
        return []
    with open(os.path.join(SPEC_DIR, "HEART-Warden-1.0.md"), encoding="utf-8") as f:
        warden = f.read()
    import re
    rule = re.search(r"^4\. \*\*Proof\.\*\*(.*)$", warden.split("## 15.", 1)[1], re.M)
    if not rule:
        return ["W-15.4: the rule was not found"]
    out = []
    for model, props in re.findall(r"`(\w+)` \(((?:`\w+`(?:, )?)+)\)", rule.group(1)):
        tla = os.path.join(FORMAL_DIR, model + ".tla")
        if not os.path.isfile(tla):
            out.append("W-15.4: no model %s.tla" % model)
            continue
        with open(tla, encoding="utf-8") as f:
            text = f.read()
        checked = set()
        for cfg in os.listdir(FORMAL_DIR):
            if cfg.endswith(".cfg") and cfg.split("-")[0].split(".")[0] == model:
                with open(os.path.join(FORMAL_DIR, cfg), encoding="utf-8") as f:
                    for m in re.finditer(r"^\s*(?:INVARIANTS?|PROPERT(?:Y|IES))\s+(.*)$", f.read(), re.M):
                        checked |= set(m.group(1).split())
        for p in re.findall(r"`(\w+)`", props):
            if not re.search(r"^%s\s*==" % re.escape(p), text, re.M):
                out.append("W-15.4: %s.tla does not define %s" % (model, p))
            elif p not in checked:
                out.append("W-15.4: no %s .cfg checks %s" % (model, p))
    if not out and not re.findall(r"`(\w+)` \(", rule.group(1)):
        out.append("W-15.4: no model named")
    return out


def selftest():
    bad = 0

    def check(cond, what):
        nonlocal bad
        if not cond:
            bad += 1
            print("SELFTEST FAIL:", what)

    # RFC 8785 Appendix B
    for hx, want in RFC8785_B:
        x = struct.unpack(">d", bytes.fromhex(hx))[0]
        try:
            got = H.es6_number(x)
        except H.JCSError:
            got = None
        check(got == want, "RFC 8785 B %s: %r != %r" % (hx, got, want))
    # RFC 8785 3.2.2 and 3.2.3
    got = H.jcs(H.parse_json_strict(RFC8785_322_IN, allow_float=True), allow_float=True).decode()
    check(got == RFC8785_322_OUT, "RFC 8785 3.2.2: " + got)
    v = H.parse_json_strict(RFC8785_323_IN)
    out = json.loads(H.jcs(v).decode())
    check(list(out.keys()) == RFC8785_323_ORDER, "RFC 8785 3.2.3 order")
    check(H.jcs({"a": 1.5}, allow_float=True) == b'{"a":1.5}', "float mode")
    try:
        H.jcs({"a": 1.5})
        check(False, "HEART mode must refuse floats")
    except H.JCSError:
        pass
    # RFC 8032
    for sk, pk, msg, sig in RFC8032:
        seed = bytes.fromhex(sk)
        check(H.ed25519_public(seed).hex() == pk, "RFC 8032 public " + pk[:8])
        check(H.ed25519_sign(seed, bytes.fromhex(msg)).hex() == sig, "RFC 8032 sign " + pk[:8])
        check(H.ed25519_verify(bytes.fromhex(pk), bytes.fromhex(msg), bytes.fromhex(sig)), "RFC 8032 verify " + pk[:8])
        check(not H.ed25519_verify(bytes.fromhex(pk), bytes.fromhex(msg) + b"x", bytes.fromhex(sig)), "RFC 8032 tamper " + pk[:8])
    # cross-check with `cryptography`, when it is there
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
        from cryptography.exceptions import InvalidSignature
        n = 0
        for i in range(40):
            seed = hashlib.sha256(b"cross/%d" % i).digest()
            msg = hashlib.sha512(b"m/%d" % i).digest()[: i % 64]
            k = Ed25519PrivateKey.from_private_bytes(seed)
            from cryptography.hazmat.primitives import serialization as ser
            pub = k.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
            check(pub == H.ed25519_public(seed), "cryptography public %d" % i)
            check(k.sign(msg) == H.ed25519_sign(seed, msg), "cryptography sign %d" % i)
            n += 1
        # a non-canonical S must be refused by both
        seed = hashlib.sha256(b"cross/x").digest()
        sig = H.ed25519_sign(seed, b"m")
        S = int.from_bytes(sig[32:], "little") + H._L
        bad_sig = sig[:32] + S.to_bytes(32, "little")
        pub = H.ed25519_public(seed)
        try:
            Ed25519PublicKey.from_public_bytes(pub).verify(bad_sig, b"m")
            lib = True
        except InvalidSignature:
            lib = False
        check(not H.ed25519_verify(pub, b"m", bad_sig) and not lib, "non-canonical S")
        print("selftest: cryptography cross-check, %d keys agree" % n)
    except ImportError:
        print("selftest: cryptography not importable; RFC 8032 vectors only")
    # P-256 (ES256 passkeys): strict DER, the point on the curve, low and high s; cross-checked with `cryptography`
    msg = b"webauthn message"
    seed = b"selftest-p256"
    pub = H.p256_public(seed)
    r, s_ = H.p256_sign(seed, msg)
    check(H.p256_verify(pub, msg, H.p256_der(r, s_)), "P-256 low s")
    check(H.p256_verify(pub, msg, H.p256_der(r, H._EN - s_)), "P-256 high s")
    check(not H.p256_verify(pub, msg + b"x", H.p256_der(r, s_)), "P-256 tamper")
    check(H.der_signature(H.p256_der(r, s_) + b"\x00") is None, "P-256 DER with a trailing byte")
    check(H.der_signature(r.to_bytes(32, "big") + s_.to_bytes(32, "big")) is None, "P-256 r || s is not DER")
    check(H.der_signature(H.p256_der(r, 0)) is None and H.der_signature(H.p256_der(r, H._EN)) is None, "P-256 s out of range")
    check(H.p256_point(pub[:64] + bytes([pub[64] ^ 1])) is None, "P-256 point off the curve")
    check(H.p256_point(pub[:33]) is None, "P-256 compressed point")
    check(H.passkey_key(None, b"\x01" * 32) == "ed25519" and H.passkey_key(-7, pub) == "p256"
          and H.passkey_key(None, pub) is None and H.passkey_key(-7, b"\x01" * 32) is None, "passkey alg dispatch")
    try:
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives import hashes, serialization as ser
        from cryptography.exceptions import InvalidSignature
        n = 0
        for i in range(12):
            k = ec.derive_private_key(int.from_bytes(hashlib.sha256(b"p256/%d" % i).digest(), "big") % (H._EN - 1) + 1,
                                      ec.SECP256R1())
            kp = k.public_key().public_bytes(ser.Encoding.X962, ser.PublicFormat.UncompressedPoint)
            m = hashlib.sha512(b"m/%d" % i).digest()[: 5 + i]
            check(H.p256_verify(kp, m, k.sign(m, ec.ECDSA(hashes.SHA256()))), "cryptography P-256 sign %d" % i)
            ours = H.p256_der(*H.p256_sign(b"x/%d" % i, m, high_s=i % 2 == 1))
            lib = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), H.p256_public(b"x/%d" % i))
            try:
                lib.verify(ours, m, ec.ECDSA(hashes.SHA256()))
                n += 1
            except InvalidSignature:
                check(False, "cryptography refuses our P-256 signature %d" % i)
        print("selftest: P-256 cross-check with cryptography, %d keys agree" % n)
    except ImportError:
        print("selftest: cryptography not importable; P-256 own checks only")
    # rule 19.4: the named offline envelopes of the Card (P6-BRAIN-OFFLINE-ENVELOPE)
    env = {"tunnel": {"ramp": {"arguments": {"rate": {"min": 1.5, "max": 2.5, "maxStep": 0.5}}}}}
    allow = {"arguments": {"rate": {"min": 1, "max": 3, "maxStep": 1}}}
    runs = lambda name, v: H.offline_runs_by_itself(env, {"envelope": name} if name else {}, "ramp", {"rate": 2.0}, [{"rate": v}], allow)
    check(runs("tunnel", 2.4) and not runs("tunnel", 2.9) and not runs("cave", 2.4) and runs(None, 2.9) and not runs(None, 3.5),
          "offline envelopes: inside both runs; outside the named one, an undefined name, outside the allowlist wait")
    for badenv in ([], {"Tunnel": env["tunnel"]}, {"tunnel": {}}, {"tunnel": {"ramp": {"arguments": {}}}},
                   {"tunnel": {"ramp": {"arguments": {"rate": {"min": 3, "max": 2}}}}}):
        try:
            H.check_offline_envelopes(badenv)
            check(False, "malformed offline envelopes accepted: %r" % (badenv,))
        except ValueError:
            pass
    H.check_offline_envelopes(env)
    # Merkle against the naive construction
    entries = [{"kind": "policy", "n": i} for i in range(70)]
    leaves = [H.leaf_hash(e) for e in entries]
    proofs = 0
    for n in range(0, 70):
        root = H.tree_hash(leaves[:n])
        check(root == naive_mth(leaves[:n]), "MTH n=%d" % n)
        for m in range(n):
            path = H.inclusion_path(leaves[:n], m)
            check(H.verify_inclusion(leaves[m], m, n, path, root), "inclusion n=%d m=%d" % (n, m))
            if n > 1:
                check(not H.verify_inclusion(leaves[(m + 1) % n], m, n, path, root), "wrong leaf n=%d m=%d" % (n, m))
            proofs += 1
    print("selftest: Merkle tree hash for 0..69 leaves and %d inclusion proofs agree with the naive build" % proofs)
    # base64url round trip
    for i in range(0, 70):
        data = hashlib.sha512(b"b/%d" % i).digest()[: i % 65]
        check(H.b64u_decode(H.b64u_encode(data)) == data, "b64 round trip %d" % i)
    # the approval display template beside the schema is the one the code renders
    with open(os.path.join(HERE, "..", "..", "schemas", "1.0", "approval-action.txt")) as f:
        check(f.read() == H.APPROVAL_TEMPLATE, "schemas/1.0/approval-action.txt differs from heart_switch.APPROVAL_TEMPLATE")
    # the Warden's list of tests is in Part 9, and its named model properties are checked (Warden 1.0, Section 15)
    for why in test_part9_lists_the_warden_tests() + test_the_warden_proof_properties_are_model_checked():
        check(False, why)
    # vectors.json regenerates byte for byte
    import vectors as V
    V.VECTORS.clear()
    for g in V.GENERATORS:
        g()
    with open(os.path.join(HERE, "vectors.json")) as f:
        on_disk = json.load(f)["vectors"]
    check(json.loads(json.dumps(V.VECTORS)) == on_disk, "vectors.json is not what vectors.py makes")
    print("selftest: %s" % ("all passed" if bad == 0 else "%d FAILED" % bad))
    return bad == 0


if __name__ == "__main__":
    ok = run_vectors(os.path.join(HERE, "vectors.json"))
    if "--selftest" in sys.argv:
        ok = selftest() and ok
    sys.exit(0 if ok else 1)
