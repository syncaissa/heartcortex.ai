#!/usr/bin/env python3
"""The status of HEART-CORTEX 1.1 in numbers, read from the repository's own records.

    python3 status.py            # the six documents, their tests, and what is built
    python3 status.py HC 16.15   # every active clause whose number starts with this, and its status

It only reads three files of this repository, and writes nothing:
  specification_heartcortex/Version1/rules/hc-register.json   the rule register: every clause, its tests and status
  specification_heartcortex/Version1/HEART-Part-9-Testing-and-Certification-1.0.md   the test IDs (Sections 6.10 to 6.16)
  heart-core-rs/conformance/mcp-results.json                   the last recorded run of the reference Core's MCP suite
Set REPO if you run it from somewhere else. Standard library only.
"""
import collections, json, os, re, sys

sys.dont_write_bytecode = True
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SPEC = os.path.join(REPO, "specification_heartcortex", "Version1")
REGISTER = os.path.join(SPEC, "rules", "hc-register.json")
PART9 = os.path.join(SPEC, "HEART-Part-9-Testing-and-Certification-1.0.md")
MCP = os.path.join(REPO, "heart-core-rs", "conformance", "mcp-results.json")
for f in (REGISTER, PART9, MCP):
    if not os.path.exists(f):
        sys.exit(f"{f} not found: set REPO to the repository root")

reg = json.load(open(REGISTER, encoding="utf-8"))
labels = {d["number"]: d["label"] for d in reg["documents"]}
# Only active clauses count: a withdrawn number is kept in the register but is no longer a rule.
active = [r for r in reg["rules"] if r["state"] == "active"]


def doc_of(rule):
    """'HC 16.15.2(1)(a)' -> 16, the document's fixed number."""
    return int(rule["hc"].split()[1].split(".")[0])


if len(sys.argv) > 1:
    # Look-up mode: list the clauses under a number, e.g. "HC 16.15" or "16.2.3".
    want = " ".join(sys.argv[1:]).replace("HC", "").strip()
    rows = [r for r in active if r["hc"].split()[1] == want or r["hc"].split()[1].startswith(want + ".")
            or r["hc"].split()[1].startswith(want + "(")]
    for r in rows:
        tests = ", ".join(r["tests"]) or "-"
        print(f"{r['hc']:22} {r['status']:9} {tests}")
    print(f"{len(rows)} clauses, {sum(r['status'] == 'built' for r in rows)} built")
    sys.exit(0)

# 1. The six documents of 1.1 (HC 16 to 21): active clauses, and how many are built.
print("HEART-CORTEX 1.1: the six documents, from the rule register")
total = built = 0
for n in range(16, 22):
    rows = [r for r in active if doc_of(r) == n]
    b = sum(r["status"] == "built" for r in rows)
    total, built = total + len(rows), built + b
    print(f"  HC {n} {labels[n]:16} {len(rows):4} clauses {b:3} built")
print(f"  {'total':22} {total:4} clauses {built:3} built")

# 2. The 1.1 test IDs: the rows of Part 9, Sections 6.10 to 6.16 (one row per test ID).
print("\nPart 9 test IDs of the 1.1 documents (Sections 6.10 to 6.16)")
section, tests = None, collections.OrderedDict()
for line in open(PART9, encoding="utf-8"):
    m = re.match(r"### (6\.1[0-6]) (\S+?):", line)
    if m:
        section = f"{m.group(1)} {m.group(2)}"
        tests[section] = []
    elif line.startswith("## ") or (line.startswith("### ") and section):
        section = None
    elif section:
        t = re.match(r"\| `([A-Z0-9-]+)` \|", line)
        if t:
            tests[section].append(t.group(1))
for s, ids in tests.items():
    print(f"  {s:20} {len(ids):3}")
print(f"  {'total':20} {sum(len(i) for i in tests.values()):3}")

# 3. Agents (HC 16, Sections 1 to 14) against tool routes (HC 16, Section 15).
agents = [r for r in active if doc_of(r) == 16 and not r["hc"].startswith("HC 16.15")]
tools = [r for r in active if r["hc"].startswith("HC 16.15")]
runs = [e for r in agents for e in r["evidence"] if e["kind"] != "none"]
print("\nHC 16, agents (Sections 1 to 14)")
print(f"  {len(agents)} clauses, {sum(r['status'] == 'built' for r in agents)} built, {len(runs)} recorded runs")
print("HC 16, tool routes (Section 15)")
print(f"  {len(tools)} clauses, {sum(r['status'] == 'built' for r in tools)} built")

# 4. The reference Core's MCP suite, as last recorded.
r = json.load(open(MCP, encoding="utf-8"))
print(f"\nreference Core, MCP suite: {r['passed']} of {r['total']} pass")
