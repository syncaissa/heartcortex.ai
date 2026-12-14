#!/usr/bin/env python3
"""Play the system's outgoing door: send what your HEART serves to a recipient, and write a Valve receipt.

Your my-heart is HEART Basic, and only the Connected and Full Feature Sets must write receipts (Part 5,
Section 4.5). So this script does by hand what such a system does on every non-public transfer:
  * reads one reply from your HEART (with the owner key, if you give one): the exact bytes are the payload;
  * makes a fresh random salt of 32 bytes for this one transfer (HC 5.4.5(1));
  * "sends" the payload and the salt, base64url-encoded, to the recipient: here, the folder recipient/;
  * writes receipt.json: recipient, purpose, highest level sent, bytes, and SHA-256(salt + payload),
    never the salt and never a value (HC 5.4.5(2) and (4)(a)).

Standard library only. Nothing leaves your machine.
Usage:  python3 send.py URL [OWNER_KEY]
"""
import base64
import hashlib
import json
import os
import secrets
import sys
import urllib.request
import uuid

LEVELS = ["public", "internal", "private"]   # the levels a message may carry; never-share never leaves


def fetch(url, key):
    """GET one reply from the HEART, exactly as it was sent: these bytes are the payload."""
    req = urllib.request.Request(url)
    if key:
        req.add_header("Authorization", "Bearer " + key)
    with urllib.request.urlopen(req, timeout=5) as r:
        return r.read()


def highest_level(value):
    """The highest heartprivacy label on any message in the payload (a single message or a page of items)."""
    found = ["public"]
    def walk(v):
        if isinstance(v, dict):
            if v.get("heartprivacy") in LEVELS:
                found.append(v["heartprivacy"])
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(value)
    return max(found, key=LEVELS.index)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__.strip().splitlines()[-1])
    url, key = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "")
    payload = fetch(url, key)
    level = highest_level(json.loads(payload))

    salt = secrets.token_bytes(32)                       # fresh for every transfer
    receipt = {
        "id": str(uuid.uuid4()),
        "recipient": {"kind": "gateway", "name": "my-gateway"},
        "highestLevelSent": level,
        "purpose": "forward " + url.rsplit("/", 1)[-1],
        "bytesSent": len(payload),
        "contentSha256": hashlib.sha256(salt + payload).hexdigest(),
        "commitment": "sha256-salted",
        "transforms": [],                                # nothing was dropped or masked on the way out
        "blocked": False,
    }

    # The recipient gets the payload and the salt (base64url, as in the Heart-Receipt-Salt header).
    os.makedirs("recipient", exist_ok=True)
    with open("recipient/payload.json", "wb") as f:
        f.write(payload)
    with open("recipient/salt.txt", "w") as f:
        f.write(base64.urlsafe_b64encode(salt).rstrip(b"=").decode() + "\n")
    # The system keeps the receipt. It holds paths and commitments, never values, and never the salt.
    with open("receipt.json", "w") as f:
        json.dump(receipt, f, indent=2)
        f.write("\n")

    print(f"sent {len(payload)} bytes ({level}) and a {len(salt)}-byte salt to recipient/")
    print("wrote receipt.json:")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
