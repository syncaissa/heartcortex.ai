#!/usr/bin/env python3
"""Look things up in the standard's API Index: one entry, or which entries use a phrase.

Usage:  python3 entry.py postTendingStop         one entry, as it is stored
        python3 entry.py --phrase "power cycle"   every entry whose phrases contain these words

The API Index (specification_heartcortex/Version1/core/api-index-1.0.json) is generated from the standard's
OpenAPI file by tools/build_index.py: for each operation, its method and path, its Feature Set or module, a
one-line summary, its risk, the scope it needs, and the plain phrases people use for it. Standard library only.
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
INDEX = os.path.join(REPO, "specification_heartcortex", "Version1", "core", "api-index-1.0.json")

with open(INDEX) as f:
    ops = json.load(f)["operations"]

if len(sys.argv) == 3 and sys.argv[1] == "--phrase":
    # Phrases are the bridge from people's words to the API's names.
    words = sys.argv[2].lower()
    for op in ops:
        hits = [p for p in op["phrases"] if words in p]
        if hits:
            print(f'{op["id"]:<24} {op["method"]} {op["path"]}  phrases: {", ".join(hits)}')
elif len(sys.argv) == 2:
    found = [op for op in ops if op["id"] == sys.argv[1]]
    if not found:
        sys.exit(f"{sys.argv[1]}: no such operation in the API Index")
    print(json.dumps(found[0], indent=2))
else:
    sys.exit('Usage: python3 entry.py postTendingStop  |  python3 entry.py --phrase "power cycle"')
