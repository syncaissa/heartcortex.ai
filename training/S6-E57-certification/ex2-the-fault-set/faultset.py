#!/usr/bin/env python3
"""The fault set: the faults a tester causes, and the answers fixed before the first run.

Reads the generic fault set, rows G-01 to G-23, from Part 9, Section 5.4, and for each row prints the fault, the
cause the product is expected to give, and whether the row is new in HEART-CORTEX 1.1: a row is marked "1.1" when
it feeds a test of one of Part 9's 1.1 test groups (Sections 6.10 to 6.16, whose headings name a 1.1 document). It then checks that
each fault code an expected cause names is in the fault-code registry (fault-codes/1.0/fault-codes.json).

Usage, from this folder:
  python3 faultset.py            # all 23 rows, then the check
  python3 faultset.py G-20       # one row in full, as the test sheet's "Fault set" box needs it
Set REPO to the repository root if this folder is not inside a clone. Python 3 standard library only; reads only.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SPEC = os.path.join(REPO, "specification_heartcortex", "Version1")
PART9 = os.path.join(SPEC, "HEART-Part-9-Testing-and-Certification-1.0.md")
CODES = os.path.join(SPEC, "fault-codes", "1.0", "fault-codes.json")
if not os.path.isfile(PART9):
    sys.exit(f"Part 9 not found under {REPO} (set REPO to the repository root)")


def cells(line):
    """The cells of one Markdown table row."""
    return [c.strip() for c in line.strip().strip("|").split("|")]


# 1. Walk Part 9 once: note which section each test ID is defined in, and collect the fault-set rows.
test_is_11 = {}          # test ID -> True if its Section 6.x heading names a 1.1 document
rows = []                # (row, fault, how, defaults, expected cause, tests it feeds)
section_is_11 = False
for line in open(PART9, encoding="utf-8"):
    if line.startswith("### 6."):
        section_is_11 = "1.1)" in line              # e.g. "### 6.11 SEC-INPUT: ... (HEART AI Inputs 1.1)"
    elif line.startswith("## ") or line.startswith("### "):
        section_is_11 = False
    m = re.match(r"\| `([A-Z0-9][A-Z0-9-]+)` \|", line)
    if m and line.count("|") > 5:
        test_is_11.setdefault(m.group(1), section_is_11)
    if re.match(r"\| G-\d\d \|", line):
        rows.append(cells(line))

codes = {c["code"] for c in json.load(open(CODES, encoding="utf-8"))["codes"]}


def short(text, n):
    """Cut text to n characters, with an ellipsis."""
    return text if len(text) <= n else text[: n - 1] + "…"


# 2. One row in full, if asked.
if len(sys.argv) > 1:
    want = sys.argv[1].upper()
    for r in rows:
        if r[0] == want:
            for name, value in zip(["Row", "Fault", "How it is injected", "Default parameters",
                                    "Expected cause", "Tests it feeds"], r):
                print(f"{name + ':':21}{value}")
            break
    else:
        sys.exit(f"no row {want} (rows are G-01 to G-{len(rows):02})")
    sys.exit(0)

# 3. The table, then the check.
new11, named, missing = [], 0, []
for row, fault, _how, _defaults, cause, feeds in rows:
    tests = re.findall(r"`([A-Z0-9-]+)`", feeds)
    is_new = any(test_is_11.get(t) for t in tests)
    if is_new:
        new11.append(row)
    for code in re.findall(r"`([a-z]+\.[a-z-]+)`", cause):
        named += 1
        if code not in codes:
            missing.append((row, code))
    print(f"{row}  {short(fault.split(':')[0], 22):22}  {short(cause.replace('`', ''), 28):28}"
          f"{' 1.1' if is_new else ''}".rstrip())
print()
print(f"{len(rows)} rows; new in 1.1: {', '.join(new11) or 'none'}")
print(f"{named} fault codes named, {named - len(missing)} in the registry"
      + "".join(f"; {r}: {c} missing" for r, c in missing))
