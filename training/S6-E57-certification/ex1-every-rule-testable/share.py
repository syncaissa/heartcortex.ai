#!/usr/bin/env python3
"""Every rule is meant to be testable: how many requirement clauses still cite no test?

Runs the standard's own counter, specification_heartcortex/Version1/tools/must_trace.py, and turns its last line
into the three numbers the episode talks about:
  - requirement clauses that cite a test (a Part 9 test ID, or a kill-switch rule mapped to a test);
  - clauses no software test can check (hardware, inspection or review), each listed with its reason;
  - clauses with no test yet, and their share of all clauses (fewer than 4 % at the 1.1 release).

Usage, from this folder:
  python3 share.py
Set REPO to the repository root if this folder is not inside a clone. Python 3 standard library only;
it reads the specification and writes nothing (it runs must_trace.py with -B, so no __pycache__ appears).
"""
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True

# The repository root is three folders up from training/<episode>/<example>/.
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
TOOL = os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "must_trace.py")
if not os.path.isfile(TOOL):
    sys.exit(f"must_trace.py not found under {REPO} (set REPO to the repository root)")

# must_trace prints a table, then one summary line:
#   must_trace: 2254 requirement clauses, 2165 tested, 6 not executable, 83 untested
out = subprocess.run([sys.executable, "-B", TOOL], capture_output=True, text=True, check=True).stdout
m = re.search(r"must_trace: (\d+) requirement clauses, (\d+) tested, (\d+) not executable, (\d+) untested", out)
if not m:
    sys.exit("unexpected output from must_trace.py")
total, tested, notexec, untested = (int(x) for x in m.groups())

print(f"requirement clauses             {total:5}")
print(f"  cite a test                   {tested:5}")
print(f"  no software test can check    {notexec:5}")
print(f"  no test yet                   {untested:5}")
share = 100 * untested / total
print(f"share with no test yet: {share:.1f} %  ({'fewer' if share < 4 else 'not fewer'} than 4 %)")
