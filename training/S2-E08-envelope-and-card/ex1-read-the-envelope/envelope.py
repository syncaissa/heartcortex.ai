#!/usr/bin/env python3
"""Read the outside of a HEART message, like the outside of a parcel, and check its envelope.

Usage:
  curl -s <url> | python3 envelope.py              a message, or a list {"items": [...]}, on stdin
  python3 envelope.py message.json                 the same, from a file
  ... | python3 envelope.py --without heartprivacy  first remove one attribute, to see the check fail
  python3 envelope.py --types                      list the standard message types

The rules come from the standard itself, not from this script: the required attributes, the `source`
pattern and the version pattern are read from the envelope schema, and the 57 standard message types
from the common schema (specification_heartcortex/Version1/schemas/1.1/). Standard library only.
"""
import json, os, re, sys, textwrap

# The repository root is three folders up from this example (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
SCHEMAS = os.path.join(REPO, "specification_heartcortex", "Version1", "schemas", "1.1")


def load(name):
    with open(os.path.join(SCHEMAS, name)) as f:
        return json.load(f)


envelope_schema = load("envelope.schema.json")
common = load("common.schema.json")["$defs"]
REQUIRED = envelope_schema["required"]                                  # the nine required attributes
SOURCE = re.compile(envelope_schema["properties"]["source"]["pattern"])  # /heart/<reversed domain>[/<instance>]
VERSION = re.compile(envelope_schema["properties"]["heartversion"]["pattern"])
STANDARD_TYPES = set(common["messageType"]["anyOf"][0]["enum"])           # heart.card, heart.pulse, ...
CUSTOM_TYPE = re.compile(common["messageType"]["anyOf"][1]["pattern"])    # a product's own reverse-DNS type
LEVELS = common["messageLevel"]["enum"]                                   # public, internal, private


def problems(msg):
    """Everything wrong with one envelope, as a list of short sentences (empty: it is fine)."""
    out = ["missing: " + k for k in REQUIRED if k not in msg]
    if "specversion" in msg and msg["specversion"] != "1.0":
        out.append("specversion must be 1.0 (CloudEvents 1.0)")
    if "source" in msg and not SOURCE.match(str(msg["source"])):
        out.append("source is not /heart/<reversed domain>[/<instance>]")
    t = str(msg.get("type", ""))
    if "type" in msg and t not in STANDARD_TYPES and not CUSTOM_TYPE.match(t):
        out.append("type is neither a standard heart.* type nor a reverse-DNS product type")
    if "heartversion" in msg and not VERSION.match(str(msg["heartversion"])):
        out.append("heartversion must be 1.x")
    if "heartprivacy" in msg and msg["heartprivacy"] not in LEVELS:
        out.append("heartprivacy must be one of " + ", ".join(LEVELS))
    if "data" in msg and not isinstance(msg["data"], dict):
        out.append("data must be an object")
    return out


def show(msg):
    """Print the outside of the parcel, then the verdict."""
    print("what:     ", msg.get("type", "?"), "(standard)" if msg.get("type") in STANDARD_TYPES else "")
    print("from:     ", msg.get("source", "?"))
    print("when:     ", msg.get("time", "?"), "(the sender's clock: a label only)")
    print("privacy:  ", msg.get("heartprivacy", "?"))
    print("redacted? ", "yes, the Valve removed something" if msg.get("heartredacted") else "no")
    print("data:     ", ", ".join(msg.get("data", {})) or "(empty)")
    bad = problems(msg)
    present = sum(k in msg for k in REQUIRED)
    print(f"envelope:  {present} of {len(REQUIRED)} required attributes:", "OK" if not bad else "NOT OK")
    for p in bad:
        print("           -", p)
    return not bad


def main():
    args = sys.argv[1:]
    if args == ["--types"]:
        # The schema's list, in its own order. Every one starts with the reserved prefix "heart.".
        names = common["messageType"]["anyOf"][0]["enum"]
        print(len(names), "standard message types, all starting with heart.:")
        print(textwrap.fill(" ".join(names), 78))
        return
    drop = None
    if len(args) >= 2 and args[0] == "--without":
        drop, args = args[1], args[2:]
    text = open(args[0]).read() if args else sys.stdin.read()
    body = json.loads(text)
    messages = body["items"] if isinstance(body, dict) and "items" in body else [body]
    ok = True
    for i, msg in enumerate(messages):
        if i:
            print()
        if drop:
            msg.pop(drop, None)
        ok = show(msg) and ok
    if not messages:
        print("(no messages)")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
