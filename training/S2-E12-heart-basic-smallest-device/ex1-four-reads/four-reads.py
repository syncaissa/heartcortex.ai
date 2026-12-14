#!/usr/bin/env python3
"""Ask a HEART the four reads every HEART Basic product answers, then one operation Basic does not offer.

Usage:  python3 four-reads.py                       (asks http://127.0.0.1:43278)
        HEART_URL=http://127.0.0.1:43279 python3 four-reads.py
It prints one line per request: a short name, the HTTP status and the fields that matter. The names are
  card  = GET /.well-known/heart-card.json     pulse      = GET /heart/v1/pulse
  alarms = GET /heart/v1/arrhythmias          alarm/<id> = GET /heart/v1/arrhythmias/<id>
  logs  = GET /heart/v1/logs (not a Basic operation)
Needs only Python 3.8+.
"""
import json
import os
import urllib.error
import urllib.request

BASE = os.environ.get("HEART_URL", "http://127.0.0.1:43278").rstrip("/")


def get(path):
    """GET a path; return (HTTP status, parsed JSON body). Error replies (4xx, 5xx) have a body too."""
    try:
        with urllib.request.urlopen(BASE + path, timeout=5) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def show(path, status, text):
    print(f"{path:<11} {status}  {text}")


# 1. The public Card: who are you? Four fields carry the claim.
s, card = get("/.well-known/heart-card.json")
d = card.get("data", {})
show("card", s, f"featureSet={d.get('featureSet')} modules={d.get('modules')} "
                f"autonomy={d.get('autonomy', {}).get('level')}")
print(f"  template={d.get('template')}")

# 2. The Pulse: how are you now? It answers 200 even when the product is failing.
s, pulse = get("/heart/v1/pulse")
d = pulse.get("data", {})
show("pulse", s, f"status={d.get('status')} sequence={d.get('sequence')}")

# 3. List the alarms (Arrhythmias), newest first; show the newest.
s, page = get("/heart/v1/arrhythmias")
items = [i["data"] for i in page.get("items", [])]
show("alarms", s, f"{len(items)}: {items[0]['code']} {items[0]['status']}" if items else "0 alarms")

# 4. Read one alarm, by its id (only if there is one).
if items:
    s, one = get("/heart/v1/arrhythmias/" + items[0]["id"])
    d = one.get("data", {})
    show("alarm/<id>", s, f"{d.get('code')} {d.get('severity')} {d.get('status')}")

# Not Basic: the event log. A Basic product answers 501 with a stable code a program can switch on.
s, problem = get("/heart/v1/logs")
show("logs", s, f"code={problem.get('code')}")
