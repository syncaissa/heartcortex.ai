#!/usr/bin/env python3
"""Look up what is built: the reference Core's MCP conformance results, and the rules they test.

    python3 lookup.py

It only reads files of this repository:
  heart-core-rs/conformance/mcp-results.json   the last run of heart-core-rs/conformance/mcp.py, kept in the repo
  specification_heartcortex/Version1/HEART-API-Standard-1.0.md   the rules HC 14.7.4(53)(e) and (g)
Running mcp.py itself needs the Rust daemon heartd built (see heart-core-rs/README.md); this script does not.
Set REPO if you run it from somewhere else. Standard library only.
"""
import json, os, re, sys

REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
RESULTS = os.path.join(REPO, "heart-core-rs", "conformance", "mcp-results.json")
API = os.path.join(REPO, "specification_heartcortex", "Version1", "HEART-API-Standard-1.0.md")
if not os.path.exists(RESULTS):
    sys.exit(f"{RESULTS} not found: set REPO to the repository root")

r = json.load(open(RESULTS))
print(f"reference Core, MCP server: {r['passed']} of {r['total']} pass")
for t in r["tests"]:
    test_id = re.search(r"\((P\d-[A-Z0-9-]+)\)", t["name"])
    line = f"  {'pass' if t['passed'] else 'FAIL'}  {t['name'].split(':')[0]:15} {test_id.group(1) if test_id else ''}"
    print(line.rstrip())

# The two rules behind "the switch is never a tool" and the three-column checklist, word for word.
for line in open(API, encoding="utf-8"):
    m = re.search(r"\*\*(HC 14\.7\.4\(53\)\((e|g)\))\*\* \*\[Advanced\]\* (.*)", line)
    if m:
        print(f"\n{m.group(1)}: {m.group(3)}")
