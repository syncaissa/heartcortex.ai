#!/usr/bin/env python3
"""Look at how your HEART keeps its owner key (S2-E14, Example 1). Standard library only.

  python3 owner_key.py check KEY [FILE]   does FILE keep the key, or only its SHA-256?
  python3 owner_key.py forget [FILE]      remove the stored hash, so the next start makes a new key

FILE is heart-lifecycle.json in the current folder unless you name another. Run "forget" only while the HEART is
stopped: this is the template's own way to replace the key ("remove ownerKeySha256 from that file and restart").
"""
import hashlib, json, sys


def load(path):
    with open(path) as f:
        return json.load(f)


def check(key, path):
    raw = open(path).read()
    stored = load(path).get("ownerKeySha256", "")
    mine = hashlib.sha256(key.encode()).hexdigest()    # what the HEART compares a presented key against
    print(f"{path} keeps: ownerKeySha256 {stored[:16]}…")
    print(f"SHA-256 of the key you hold:      {mine[:16]}…")
    print("they match:", "yes" if stored and stored == mine else "no")
    print("the key itself is in the file:", "yes" if key in raw else "no")


def forget(path):
    data = load(path)
    if data.pop("ownerKeySha256", None) is None:
        sys.exit(f"{path} has no ownerKeySha256: nothing to forget")
    with open(path, "w") as f:
        json.dump(data, f)
    print(f"ownerKeySha256 removed from {path}: the next start makes a new owner key, and the old one stops")


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) >= 2 and args[0] == "check":
        check(args[1], args[2] if len(args) > 2 else "heart-lifecycle.json")
    elif args and args[0] == "forget":
        forget(args[1] if len(args) > 1 else "heart-lifecycle.json")
    else:
        sys.exit(__doc__)
