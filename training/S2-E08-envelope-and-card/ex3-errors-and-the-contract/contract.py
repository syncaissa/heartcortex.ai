#!/usr/bin/env python3
"""Look things up in the HEART contract: the one OpenAPI file that lists every operation.

Usage:
  python3 contract.py                    count the operations, by lowest feature set
  python3 contract.py /heart/v1/rhythm   one path: each method's operationId, feature set and risk

Each operation in specification_heartcortex/Version1/openapi/heart-api-1.0.yaml carries two HEART keys:
  x-heart-feature-set  the lowest feature set that must offer it (basic, connected, full, or module-<name>)
  x-heart-risk         how risky it is, for the approval gate (read, write, destructive, ...)
The file is read as plain text by its indentation, so no YAML library is needed. Standard library only.
"""
import collections, os, re, sys

# The repository root is three folders up from this example (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
OPENAPI = os.path.join(REPO, "specification_heartcortex", "Version1", "openapi", "heart-api-1.0.yaml")


def operations():
    """Yield one dict per operation: path, method, operationId, feature set, risk."""
    path, op, in_paths = None, None, False
    for line in open(OPENAPI, encoding="utf-8"):
        if line.startswith("paths:"):
            in_paths = True
            continue
        if in_paths and re.match(r"^\S", line):        # the next top-level key (components:) ends the paths
            break
        if not in_paths:
            continue
        m = re.match(r"^  (/\S*):\s*$", line)             # a path, indented 2
        if m:
            path = m.group(1)
            continue
        m = re.match(r"^    (get|put|post|patch|delete):\s*$", line)   # a method, indented 4
        if m:
            if op:
                yield op
            op = {"path": path, "method": m.group(1).upper(), "operationId": "?", "feature-set": "?", "risk": "(none)"}
            continue
        m = re.match(r"^      (operationId|x-heart-feature-set|x-heart-risk):\s*(\S+)", line)   # its keys, indented 6
        if m and op:
            key = {"operationId": "operationId", "x-heart-feature-set": "feature-set", "x-heart-risk": "risk"}[m.group(1)]
            op[key] = m.group(2)
    if op:
        yield op


def main():
    ops = list(operations())
    if len(sys.argv) > 1:
        found = [o for o in ops if o["path"] == sys.argv[1]]
        for o in found:
            print(f"{o['method']} {o['path']}  ({o['operationId']})")
            print(f"  x-heart-feature-set: {o['feature-set']}   x-heart-risk: {o['risk']}")
        if not found:
            sys.exit(f"{sys.argv[1]}: not in the contract")
        return
    print(len(ops), "operations in", os.path.basename(OPENAPI))
    sets = collections.Counter(o["feature-set"] if not o["feature-set"].startswith("module-") else "module-*"
                               for o in ops)
    for name in ("basic", "connected", "full", "module-*"):
        print(f"  {name:18} {sets.pop(name, 0)}")
    for name, n in sets.items():          # anything else, such as a gateway's own operations
        print(f"  {name:18} {n}")


if __name__ == "__main__":
    main()
