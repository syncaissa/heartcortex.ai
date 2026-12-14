#!/usr/bin/env python3
"""Turn a plain-words request into one standard HEART operation, using the standard's API Index.

Usage:  python3 find-operation.py "what is wrong?"

The API Index (specification_heartcortex/Version1/core/api-index-1.0.json) lists every standard operation with
the plain phrases people use for it. It is generated from the OpenAPI file, so it cannot drift from the standard.
This script ranks the index with the standard's own no-model ranking (tools/recall_check.py, the "Recall tier")
and uses that tool's threshold: a best score under 0.25 means nothing matches, so the request is refused.
It is a small look inside the Core's Knowledge, not a HEART Core. Standard library only.
"""
import importlib.util, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SPEC = os.path.join(REPO, "specification_heartcortex", "Version1")
THRESHOLD = 0.25                      # the same cut-off recall_check.py uses for "unanswerable"

if len(sys.argv) < 2:
    sys.exit('Usage: python3 find-operation.py "what is wrong?"')
text = " ".join(sys.argv[1:])

# Load the standard's ranking tool from the repository, without copying it (and without leaving a .pyc there).
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("recall_check", os.path.join(SPEC, "tools", "recall_check.py"))
recall = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recall)

with open(os.path.join(SPEC, "core", "api-index-1.0.json")) as f:
    index = {op["id"]: op for op in json.load(f)["operations"]}
print(f"API Index: {len(index)} standard operations")

ranked = recall.rank(text, recall.load_entries())
for score, name in [r for r in ranked[:3] if r[0] > 0]:
    op = index.get(name)
    where = f'{op["method"]} {op["path"]}  ({op["featureSet"]})' if op else "(an example product command)"
    print(f"  {score:.2f}  {name:<24} {where}")

score, name = ranked[0]
if score < THRESHOLD:
    print(f'"{text}": nothing matches, so it is refused')
elif name in index:
    op = index[name]
    print(f'"{text}" -> {name}: {op["method"]} {op["path"]}, risk {op["risk"]}')
else:
    print(f'"{text}" -> {name}, an example product command')
