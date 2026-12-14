#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""A tiny stand-in device: it makes its three random values and says hello to a HEART Hub, nothing more.

It does what every HEART device does the first time it uses a monitor site (HEART Hub profile, Sections 2 and 3),
in the same way as iot-examples/micropython_sensor.py:
  - a device ID (16 hex characters, 64 random bits), a claim code (20 characters, 100 random bits) and a device
    key (256 random bits), all from the operating system's cryptographic random source;
  - a hello that carries only the ID and two SHA-256 hashes, so the site never sees the claim code or the key.
The values are kept in a file (mode 600), so `light-device.json` can be used again by Example 3's curl calls.

Usage:  python3 new_device.py [HUB_URL] [FILE]      (defaults: http://127.0.0.1:8787  light-device.json)
Standard library only.
"""
import hashlib
import json
import os
import secrets
import sys
import urllib.error
import urllib.request

HUB = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8787").rstrip("/")
FILE = sys.argv[2] if len(sys.argv) > 2 else "light-device.json"
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"     # claim codes use Crockford Base32: 5 bits a character


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


# The three random values, never derived from a serial number or a network address.
me = {"id": secrets.token_hex(8),
      "claim": "".join(secrets.choice(ALPHABET) for _ in range(20)),
      "key": secrets.token_urlsafe(32)}

# The hello: the ID in the path, and only hashes in the body.
hello = {"claimHash": sha("heart-claim:" + me["claim"]), "keyHash": sha(me["key"]),
         "template": "heart/training/new-device/v1"}
req = urllib.request.Request(f"{HUB}/v1/devices/{me['id']}/hello", data=json.dumps(hello).encode(),
                             method="POST", headers={"Content-Type": "application/json"})
try:
    with urllib.request.urlopen(req, timeout=10) as r:
        status = r.status
except urllib.error.HTTPError as e:
    status = e.code
if status not in (200, 201):
    sys.exit(f"the Hub answered {status} to the hello: try again")

# Kept private, like the template's heart-monitor.json: the claim code and the key are secrets.
fd = os.open(FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f:
    json.dump(me, f)
code = "-".join(me["claim"][i:i + 5] for i in range(0, 20, 5))
print(f"hello answered {status}. Device ID {me['id']}, claim code {code} (kept in {FILE})")
