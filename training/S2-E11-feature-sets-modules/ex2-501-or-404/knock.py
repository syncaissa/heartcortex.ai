#!/usr/bin/env python3
"""Knock on doors of a HEART's API and print what each one answers: 200, 501 or 404.

Usage:  python3 knock.py [base URL]      (default http://127.0.0.1:43278)

501 "not-implemented" means: the standard defines this, and this product does not offer it.
404 "not-found" means: there is no such thing. Standard library only.
"""
import json
import sys
import urllib.error
import urllib.request

base = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:43278").rstrip("/")

# Paths of the standard, grouped by where they come from, and one typing mistake at the end.
DOORS = [
    ("Basic", "/heart/v1/pulse"),
    ("Basic", "/heart/v1/arrhythmias"),
    ("Connected", "/heart/v1/rhythm"),
    ("Connected", "/heart/v1/ask"),
    ("Connected", "/heart/v1/inbox"),
    ("Connected", "/heart/v1/subscriptions"),
    ("Full", "/heart/v1/capabilities"),
    ("Full", "/heart/v1/evolution"),
    ("module", "/heart/v1/properties"),
    ("Actions", "/heart/v1/actions"),
    ("typo", "/heart/v1/rhytm"),
]

for where, path in DOORS:
    try:
        with urllib.request.urlopen(base + path, timeout=5) as r:
            status, code = r.status, "ok"
    except urllib.error.HTTPError as e:
        # A refusal is a standard problem document: its "code" says why, for a program to read.
        status, code = e.code, json.load(e).get("code", "?")
    print(f"{where:<10} {path:<26} {status} {code}")
