#!/usr/bin/env python3
"""A readiness probe that reads the Pulse's body, as the standard asks.

Usage:  python3 probe.py [HEART address]      (default http://127.0.0.1:43278)

The Pulse answers HTTP 200 whenever the HEART can respond, even while the system is failing: the bad news is in
the body. So a probe that checks only the HTTP status never fails. This one reads data.status instead:
readiness fails (exit code 1) while the status is "failing". Standard library only.
"""
import json, sys, urllib.request

base = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:43278").rstrip("/")
try:
    with urllib.request.urlopen(base + "/heart/v1/pulse", timeout=5) as r:
        code, pulse = r.status, json.load(r)
except OSError as e:
    # No answer at all: that is for the liveness side (a Flatline, Example 2), not for this probe.
    print(f"no answer from {base}: {e}")
    sys.exit(2)

status = pulse["data"]["status"]          # healthy, degraded, failing or unknown
ready = status != "failing"               # readiness fails while the system cannot do its main job
print(f"HTTP {code} · status {status} · readiness {'passes' if ready else 'FAILS'}")
sys.exit(0 if ready else 1)
