#!/usr/bin/env python3
"""Read a HEART's public Card and print the two fields that say what it can do: featureSet and modules.

Usage:  python3 card-fields.py [base URL]      (default http://127.0.0.1:43278)

It asks for nothing else and tries nothing: the Card alone says how much a caller can ask of this system.
Standard library only.
"""
import json
import sys
import urllib.request

base = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:43278").rstrip("/")

# The Card is public: no login, no key. It comes in the standard envelope; the Card itself is in "data".
with urllib.request.urlopen(base + "/.well-known/heart-card.json", timeout=5) as r:
    card = json.load(r)["data"]

# What each Feature Set adds, in the words of Chapter 7. Each set includes the one below it.
ADDS = {
    "basic": "Card, Pulse, Arrhythmias, Minimum Tending, Valve",
    "connected": "Basic + Rhythm, Ask, Inbox, Subscriptions, Valve receipts, full Card",
    "full": "Connected + capability invocation, Actions with approval, Evolution, Reason",
}

feature_set = card.get("featureSet", "?")
modules = card.get("modules", [])
print("system:      ", card["system"]["id"])
print("featureSet:  ", feature_set, " ->", ADDS.get(feature_set, "not a Feature Set of the standard"))
print("modules:     ", ", ".join(modules) if modules else "(none)")
# "Level" always means the Autonomy Level, a different scale from the Feature Set.
print("autonomy:     level A%s (not the Feature Set)" % card.get("autonomy", {}).get("level", "?"))
