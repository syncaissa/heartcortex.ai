#!/usr/bin/env python3
"""Show a HEART's two levels side by side: the promised level from its Card, and the current level, its
limitedBy and its mode from the owner's views. Standard library only.

Usage:  KEY=<owner key> python3 levels.py [base URL]      (default http://127.0.0.1:43278)
"""
import json
import os
import sys
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:43278").rstrip("/")
KEY = os.environ.get("KEY", "")


def get(path, owner=False):
    """GET a HEART API path and return the message's data (the Card and Pulse are CloudEvents envelopes)."""
    req = urllib.request.Request(BASE + path)
    if owner:
        req.add_header("Authorization", "Bearer " + KEY)   # the owner key: the internal views
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.load(r)["data"]


if not KEY:
    sys.exit("Set KEY to the owner key the simulator printed")

promised = get("/.well-known/heart-card.json")["autonomy"]["level"]     # stated once, in the Card (public)
auto = get("/heart/v1/pulse", owner=True).get("autonomy", {})          # in every Pulse (internal)
mode = get("/heart/v1/tending/autonomy", owner=True).get("mode")       # follows from current, never set

def row(label, value):
    print(label.ljust(36) + str(value))


row("promised  (Card autonomy.level)", f"A{promised}")
row("ceiling   (max, set by a person)", f"A{auto.get('max', '?')}")
row("current   (Pulse autonomy.current)", f"A{auto['current']}")
row("limitedBy", auto.get("limitedBy", "-"))
row("mode      (follows from current)", mode)
# The funnel: current is the lowest of the ceiling, the promise and what it can deliver now.
# From outside you see only the first two; current can be lower still, and limitedBy then says why.
low = min(promised, auto.get("max", promised))
row("lowest of ceiling and promise", f"A{low}" + ("  (current matches)" if low == auto["current"] else ""))
