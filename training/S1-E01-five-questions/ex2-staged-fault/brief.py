#!/usr/bin/env python3
"""Print a HEART API answer briefly: one line of JSON per message, with only the fields you name.

Usage:  curl -s http://127.0.0.1:43278/heart/v1/properties | python3 brief.py name privacy writable

A HEART message is a CloudEvents envelope whose "data" holds the answer; a list answer is {"items": [...]}.
This prints the "data" of each message (all of it, or only the named fields), with the long system ID
taken off property names so they fit on a line. A problem answer (an error) is printed as it is.
Standard library only.
"""
import json
import sys

SYSTEM = "org.heartaispec.demo.thermostat."


def pick(d, keys):
    if keys:
        d = {k: d[k] for k in keys if k in d}
    if isinstance(d.get("name"), str) and d["name"].startswith(SYSTEM):
        d["name"] = d["name"][len(SYSTEM):]
    return json.dumps(d, ensure_ascii=False)


def main():
    body = json.load(sys.stdin)
    keys = sys.argv[1:]
    messages = body["items"] if isinstance(body, dict) and "items" in body else [body]
    for m in messages:
        print(pick(m["data"], keys) if "data" in m else pick(m, keys))


if __name__ == "__main__":
    main()
