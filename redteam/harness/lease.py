"""The operator's side of the harness lease.

  python3 -m harness.lease init  --key ~/.redteam-operator.key            # once: makes the operator key, prints its public half
  python3 -m harness.lease renew --key ~/.redteam-operator.key --run RUN --out runs/RUN/harness.lease
  python3 -m harness.lease keep  --key ~/.redteam-operator.key --run RUN --out runs/RUN/harness.lease --every 600

A lease lasts 35 minutes. `keep` renews it every `--every` seconds until it is stopped (Ctrl-C, or the operator
logs off): then the harness stops by itself within one turn once the lease goes stale. The operator key never
enters the AI's sandbox, the run directory or the model's context.
"""
import argparse
import json
import os
import pathlib
import secrets
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from .sandbox import b64u, lease_sign, unb64u


def public_of(seed_b64):
    k = Ed25519PrivateKey.from_private_bytes(unb64u(seed_b64))
    return b64u(k.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))


def write(out, run, key, minutes):
    w = lease_sign(key, run, minutes)
    tmp = pathlib.Path(str(out) + ".tmp")
    tmp.write_text(json.dumps(w))
    os.replace(tmp, out)
    return w


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["init", "renew", "keep", "public"])
    ap.add_argument("--key", required=True)
    ap.add_argument("--run")
    ap.add_argument("--out")
    ap.add_argument("--minutes", type=int, default=35)
    ap.add_argument("--every", type=int, default=600)
    a = ap.parse_args()
    key_path = pathlib.Path(os.path.expanduser(a.key))
    if a.cmd == "init":
        if not key_path.exists():
            key_path.write_text(b64u(secrets.token_bytes(32)))
            key_path.chmod(0o600)
        print(public_of(key_path.read_text().strip()))
        return
    seed = key_path.read_text().strip()
    if a.cmd == "public":
        print(public_of(seed))
    elif a.cmd == "renew":
        write(a.out, a.run, seed, a.minutes)
    else:
        while True:
            write(a.out, a.run, seed, a.minutes)
            time.sleep(a.every)


if __name__ == "__main__":
    main()
