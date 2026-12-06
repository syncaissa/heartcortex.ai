"""CPace-RISTR255-SHA512 (draft-irtf-cfrg-cpace-18), the client side of a
HEART claim (API Standard 13.2 rule 8), on libsodium's ristretto255.

It is written apart from the Rust Core, from the draft, so the two check each
other. Run this file to check it against the draft's test vectors.
"""
import ctypes, ctypes.util, hashlib, hmac, json

_lib = None


def sodium():
    global _lib
    if _lib is None:
        name = ctypes.util.find_library("sodium") or "libsodium.so.23"
        _lib = ctypes.CDLL(name)
        if _lib.sodium_init() < 0:
            raise RuntimeError("libsodium did not start")
    return _lib


DSI = b"CPaceRistretto255"
CI = b"heart/v1/provisioning/claim"


def prepend_len(data):
    n, out = len(data), b""
    while True:
        out += bytes([n]) if n < 128 else bytes([(n & 0x7F) + 0x80])
        n >>= 7
        if n == 0:
            return out + data


def lv_cat(*parts):
    return b"".join(prepend_len(p) for p in parts)


def generator(prs, ci, sid):
    zpad = max(0, 128 - 1 - len(prepend_len(prs)) - len(prepend_len(DSI)))
    h = hashlib.sha512(lv_cat(DSI, prs, bytes(zpad), ci, sid)).digest()
    g = ctypes.create_string_buffer(32)
    sodium().crypto_core_ristretto255_from_hash(g, h)
    return g.raw


def scalar_mult(y, point):
    """y * point, or None for an invalid point or the neutral element."""
    q = ctypes.create_string_buffer(32)
    return None if sodium().crypto_scalarmult_ristretto255(q, bytes(y), bytes(point)) != 0 else q.raw


def sample_scalar(random32):
    return random32[:31] + bytes([random32[31] & 0x0F])


def isk(sid, k, ya, ada, yb, adb):
    return hashlib.sha512(lv_cat(DSI + b"_ISK", sid, k) + lv_cat(ya, ada) + lv_cat(yb, adb)).digest()


def confirmation(sid, key, y, ad):
    mac_key = hashlib.sha512(b"CPaceMac" + sid + key).digest()
    return hmac.new(mac_key, lv_cat(y, ad), hashlib.sha512).digest()


def jcs(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


class Claimant:
    """The owner's side of a claim: start, then finish."""

    def __init__(self, code, sid, random32, owner_key, issuer=None):
        self.prs = hashlib.sha256(code.encode()).digest()
        self.sid, self.y = sid, sample_scalar(random32)
        self.ada = jcs({"ownerKey": owner_key, **({"issuer": issuer} if issuer else {})})
        self.ya = scalar_mult(self.y, generator(self.prs, CI, sid))

    def finish(self, yb, adb):
        """The tag to send, and the tag the system must answer with."""
        k = scalar_mult(self.y, yb)
        if k is None:
            raise ValueError("the system's share is not valid")
        key = isk(self.sid, k, self.ya, self.ada, yb, adb)
        return confirmation(self.sid, key, self.ya, self.ada), confirmation(self.sid, key, yb, adb)


if __name__ == "__main__":
    h = bytes.fromhex
    ci, sid = h("6f630b425f726573706f6e6465720b415f696e69746961746f72"), h("7e4b4791d6a8ef019b936c79fb7f2c57")
    g = generator(b"Password", ci, sid)
    assert g == h("a6fc82c3b8968fbb2e06fee81ca858586dea50d248f0c7ca6a18b0902a30b36b"), g.hex()
    ya = sample_scalar(h("da3d23700a9e5699258aef94dc060dfda5ebb61f02a5ea77fad53f4ff0976d08"))
    yb = sample_scalar(h("d2316b454718c35362d83d69df6320f38578ed5984651435e2949762d900b80d"))
    A, B = scalar_mult(ya, g), scalar_mult(yb, g)
    assert A == h("d40fb265a7abeaee7939d91a585fe59f7053f982c296ec413c624c669308f87a")
    assert B == h("08bcf6e9777a9c313a3db6daa510f2d398403319c2341bd506a92e672eb7e307")
    k = scalar_mult(ya, B)
    assert k == scalar_mult(yb, A) == h("e22b1ef7788f661478f3cddd4c600774fc0f41e6b711569190ff88fa0e607e09")
    assert isk(sid, k, A, b"ADa", B, b"ADb") == h(
        "4c5469a16b2364c4b944ebc1a79e51d1674ad47db26e8718154f59faebfaa52d"
        "8346f30aa58377117eb20d527f2cbc5c76381f7fd372e89df8239f87f2e02ed1")
    assert scalar_mult(ya, h("2b3c6b8c4f3800e7aef6864025b4ed79bd599117e427c41bd47d93d654b4a51c")) is None
    assert scalar_mult(ya, bytes(32)) is None
    print("CPace test vectors: ok")
