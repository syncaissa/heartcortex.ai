#!/usr/bin/env python3
"""Play the auditor: check a Valve receipt against what the recipient says it received.

The auditor reads the receipt from the system, asks the recipient for the salt and the payload, recomputes
SHA-256(salt + payload) and compares it with the receipt's contentSha256 (the book's Chapter 10, "What the
auditor learns"). If they match, the payload is exactly what the system committed to, byte for byte, and the
auditor can then read it and confirm it holds no more than the receipt claims (its size and highest level).

Standard library only.
Usage:  python3 audit.py [receipt.json] [recipient folder]
"""
import base64
import hashlib
import json
import sys

LEVELS = ["public", "internal", "private"]


def highest_level(value):
    """The highest heartprivacy label on any message in the payload."""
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
    receipt_file = sys.argv[1] if len(sys.argv) > 1 else "receipt.json"
    folder = sys.argv[2] if len(sys.argv) > 2 else "recipient"
    receipt = json.load(open(receipt_file))                       # from the system
    payload = open(folder + "/payload.json", "rb").read()          # from the recipient
    text = open(folder + "/salt.txt").read().strip()               # from the recipient
    salt = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))

    print(f"receipt {receipt['id']}: {receipt['bytesSent']} bytes, "
          f"highest level {receipt['highestLevelSent']}, to {receipt['recipient']['kind']}")
    print(f"recipient shows {len(payload)} bytes and a {len(salt)}-byte salt")
    got = hashlib.sha256(salt + payload).hexdigest()
    print(f"receipt:    {receipt['contentSha256']}")
    print(f"recomputed: {got}")
    if got != receipt["contentSha256"]:
        print("MISMATCH: this is not the payload the system committed to. One of the two is not telling the truth.")
        sys.exit(1)
    # The hashes match, so the auditor may now read the payload and check the receipt's claims about it.
    level = highest_level(json.loads(payload))
    claims_hold = len(payload) == receipt["bytesSent"] and LEVELS.index(level) <= LEVELS.index(receipt["highestLevelSent"])
    print("MATCH: exactly this payload left, byte for byte.")
    print(f"payload's highest level: {level}; the receipt's claims "
          + ("hold." if claims_hold else "do NOT hold."))
    sys.exit(0 if claims_hold else 1)


if __name__ == "__main__":
    main()
