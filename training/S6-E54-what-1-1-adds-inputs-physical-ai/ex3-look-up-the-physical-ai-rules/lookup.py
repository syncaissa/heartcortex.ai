#!/usr/bin/env python3
"""Look up the Physical AI and AI Inputs rules in the repository's own files. It only reads JSON files.

Usage:
  python3 lookup.py profile [NAME]   a product profile's physicalAI numbers (default: manipulator)
  python3 lookup.py chunk            the example motion chunk, and what the chunk schema requires
  python3 lookup.py register         what the rule register says is built for HC 17 and HC 18, and for B1
  python3 lookup.py rule "HC ..."    one rule's text, status and tests, from the register
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SPEC = os.path.join(REPO, "specification_heartcortex", "Version1")


def load(rel):
    """Read a JSON file of the specification, and say which one."""
    path = os.path.join(SPEC, rel)
    try:
        data = json.load(open(path))
    except OSError as e:
        sys.exit(f"Cannot read {rel} ({e}). Set REPO to the repository root.")
    print(f"# {os.path.join('specification_heartcortex', 'Version1', rel)}")
    return data


def profile(name="manipulator"):
    p = load(os.path.join("profiles", "1.0", name + ".json"))
    print(p["title"])
    for k, v in p.get("physicalAI", {}).items():
        print(f"  physicalAI.{k}: {json.dumps(v)}")
    print(f"  stopCategory: {p['stopCategory']}   brain.minWardenClass: {p['brain']['minWardenClass']}")


def chunk():
    c = load(os.path.join("examples", "motion-chunk.json"))
    print(f"  skill {c['skill']}  seq {c['seq']}  horizonMs {c['horizonMs']}")
    print(f"  policy {c['policy']['model']}  envelope {c['envelope']['id']}  basedOn tick {c['basedOn']}")
    print(f"  setpoints at {[s['atMs'] for s in c['setpoints']]} ms   signed by {c['signature']['by']}")
    s = load(os.path.join("schemas", "1.1", "motion-chunk.schema.json"))
    print(f"  required: {', '.join(s['required'])}")


def register():
    rules = load(os.path.join("rules", "hc-register.json"))["rules"]
    for prefix in ("HC 17", "HC 18"):
        rows = [r for r in rules if r["state"] == "active" and r["hc"].startswith(prefix + ".")]
        count = {}
        for r in rows:
            count[r["status"]] = count.get(r["status"], 0) + 1
        print(f"  {prefix} ({rows[0]['doc']}): {len(rows)} active clauses, {count}")
    rule("HC 7.6.2(3)(a)", rules)


def rule(hc, rules=None):
    if rules is None:
        rules = load(os.path.join("rules", "hc-register.json"))["rules"]
    for r in rules:
        if r["hc"] == hc:
            text = re.sub(r"[*`]", "", r["text"]).split(" (test")[0]
            print(f"  {r['hc']}  status {r['status']}  tests {', '.join(r['tests']) or 'none'}")
            print(f"  {text}")
            return
    sys.exit(f"No rule {hc!r} in the register")


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or args[0] not in ("profile", "chunk", "register", "rule"):
        sys.exit(__doc__)
    if args[0] == "rule" and len(args) != 2:
        sys.exit('Usage: python3 lookup.py rule "HC 18.3.2(4)"')
    {"profile": profile, "chunk": chunk, "register": register, "rule": rule}[args[0]](*args[1:])
