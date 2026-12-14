#!/usr/bin/env python3
"""Ask a running HEART for its four standard messages, and print one line for each.

Usage:  python3 four.py            (the HEART on 127.0.0.1:43278)
        python3 four.py 43279      (another port)

Card (who I am), Pulse (how I am now), Rhythm (what has happened) and Arrhythmia (something is wrong).
Each line shows the HTTP status, the message type on the wire, and the field that matters most.
Standard library only.
"""
import json, sys, urllib.error, urllib.request

PORT = sys.argv[1] if len(sys.argv) > 1 else "43278"
BASE = f"http://127.0.0.1:{PORT}"
ASK = [("Card", "/.well-known/heart-card.json"), ("Pulse", "/heart/v1/pulse"),
       ("Rhythm", "/heart/v1/rhythm"), ("Arrhythmia", "/heart/v1/arrhythmias")]


def get(path):
    """GET a path; return (HTTP status, parsed JSON body)."""
    try:
        with urllib.request.urlopen(BASE + path, timeout=5) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:          # 4xx and 5xx still carry a JSON problem body
        return e.code, json.load(e)


for name, path in ASK:
    try:
        status, body = get(path)
    except OSError as e:                          # nobody answers: the HEART is not running
        print(f"{name:<11} {path:<29} no answer ({e.__class__.__name__})")
        continue
    if "items" in body:                           # the list of alerts: each item is a heart.arrhythmia
        alerts = [f'{a["data"]["code"]} {a["data"]["status"]}' for a in body["items"]]
        what = f'{len(alerts)} alert(s)' + (": " + ", ".join(alerts) if alerts else "")
        kind = "heart.arrhythmia" if alerts else ""
    elif str(body.get("type", "")).startswith("heart."):   # a CloudEvents envelope
        kind, d = body["type"], body["data"]
        what = (f'featureSet {d["featureSet"]}' if kind == "heart.card"
                else f'status {d["status"]}, sequence {d["sequence"]}')
    else:                                         # a problem reply (RFC 9457), such as 501 not-implemented
        kind, what = "", f'{body.get("code", "")}: {body.get("detail", "")}'
    print(f"{name:<11} {path:<29} {status}  {kind:<16} {what}")
