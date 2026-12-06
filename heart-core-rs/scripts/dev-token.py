#!/usr/bin/env python3
"""Development keys and access tokens for heartd. Not for production.

  dev-token.py keygen <dir>              writes issuer.key, prints public_key
  dev-token.py token <dir> <sub> <clearance> <kind> <scopes...>

In production, tokens come from your OAuth 2.0 authorisation server.
Needs: pip install cryptography
"""
import base64, json, pathlib, sys, time
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "keygen":
        folder = pathlib.Path(sys.argv[2])
        key = Ed25519PrivateKey.generate()
        seed = key.private_bytes_raw()
        (folder / "issuer.key").write_bytes(base64.b64encode(seed))
        (folder / "issuer.key").chmod(0o600)
        public = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        print(f'[auth]\nissuer = "dev"\npublic_key = "{base64.b64encode(public).decode()}"')
    elif len(sys.argv) >= 6 and sys.argv[1] == "token":
        folder, sub, clearance, kind, scopes = pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6:]
        key = Ed25519PrivateKey.from_private_bytes(base64.b64decode((folder / "issuer.key").read_bytes()))
        head = b64(json.dumps({"alg": "EdDSA", "typ": "JWT"}).encode())
        body = b64(json.dumps({"sub": sub, "iss": "dev", "exp": int(time.time()) + 86400, "scope": " ".join(scopes),
                               "heart_clearance": clearance, "heart_caller": kind}).encode())
        print(f"{head}.{body}.{b64(key.sign(f'{head}.{body}'.encode()))}")
    else:
        print(__doc__)
        sys.exit(2)


if __name__ == "__main__":
    main()
