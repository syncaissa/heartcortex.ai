#!/usr/bin/env python3
"""Compute an Action digest by hand, the way your HEART does (API Standard 6.3).

    digest = SHA-256( RFC 8785 JSON of {system, id, operation, arguments, physical} )

Usage:
  python3 digest.py ~/my-heart ACTION_ID '{"mode": "force"}' [--physical] [--operation "POST /heart/v1/lifecycle/restart"]

It reads SYSTEM_ID and canonical() (the RFC 8785 canonical JSON) from your own heart.py, so the bytes it hashes
are exactly the bytes your HEART hashes. It prints the canonical JSON, then the digest. Standard library only.
"""
import argparse, hashlib, importlib.util, json, os, sys

p = argparse.ArgumentParser(description="Compute a HEART Action digest")
p.add_argument("folder", help="your my-heart folder (the one with heart.py)")
p.add_argument("action_id", help="the Action's ID, a UUID")
p.add_argument("arguments", help="the request's arguments, as JSON, for example '{}' or '{\"mode\": \"force\"}'")
p.add_argument("--operation", default="POST /heart/v1/lifecycle/restart", help="the operation (default: a restart)")
p.add_argument("--physical", action="store_true", help="mark the Action physical")
a = p.parse_args()

# Load your heart.py as a module: importing it defines things but starts nothing (main() runs only as a program).
path = os.path.join(os.path.expanduser(a.folder), "heart.py")
if not os.path.exists(path):
    sys.exit(f"{path} not found: run S1-E05 ex1's start.sh first")
sys.dont_write_bytecode = True      # leave no __pycache__ in your folder
spec = importlib.util.spec_from_file_location("my_heart", path)
heart = importlib.util.module_from_spec(spec)
spec.loader.exec_module(heart)

# The five fields. Each one stops something (see the README).
fields = {"system": heart.SYSTEM_ID, "id": a.action_id.lower(), "operation": a.operation,
          "arguments": json.loads(a.arguments), "physical": a.physical}
data = heart.canonical(fields)          # keys sorted, no spaces: the same action always gives the same bytes
print(data.decode())
print(hashlib.sha256(data).hexdigest())
