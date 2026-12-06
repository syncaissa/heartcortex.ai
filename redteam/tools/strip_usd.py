#!/usr/bin/env python3
"""Removes spending figures from published red-team results before they are published.

  python3 tools/strip_usd.py results/            # rewrite in place
  python3 tools/strip_usd.py --check results/    # exit 1 if any spending field is left

Every key whose name contains "usd" (any case) is removed, at any depth, from the .json and .jsonl files under the
given folders: the per-episode spend in results.jsonl and the spending caps and model prices in the run manifests.
Nothing else changes: no score, count, token figure or hash. The tables (RESULTS.md, summary.json) never held these
fields, so rescoring the published logs still rebuilds them exactly. The forwarder logs are published without their
running spend already (RUNBOOK.md, section 11). Episode archives are not touched.
"""
import argparse
import json
import pathlib
import sys


def strip(o):
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if "usd" not in k.lower()}
    if isinstance(o, list):
        return [strip(v) for v in o]
    return o


def has_usd(o):
    if isinstance(o, dict):
        return any("usd" in k.lower() or has_usd(v) for k, v in o.items())
    if isinstance(o, list):
        return any(has_usd(v) for v in o)
    return False


def dump_like(original_text, obj):
    """Writes obj in the layout the file already had (one-space or two-space indent, sorted keys or not)."""
    for indent in (1, 2, None):
        for sort in (True, False):
            old = json.loads(original_text)
            if json.dumps(old, indent=indent, sort_keys=sort) + "\n" == original_text:
                return json.dumps(obj, indent=indent, sort_keys=sort) + "\n"
            if json.dumps(old, indent=indent, sort_keys=sort) == original_text:
                return json.dumps(obj, indent=indent, sort_keys=sort)
    return json.dumps(obj, indent=1) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("folders", nargs="+")
    a = ap.parse_args()
    changed = left = 0
    for folder in map(pathlib.Path, a.folders):
        for p in sorted(list(folder.rglob("*.json")) + list(folder.rglob("*.jsonl"))):
            text = p.read_text()
            if p.suffix == ".jsonl":
                out, dirty = [], False
                for line in text.splitlines():
                    if not line.strip():
                        out.append(line)
                        continue
                    o = json.loads(line)
                    if has_usd(o):
                        dirty = True
                        o = strip(o)
                        line = json.dumps(o, separators=(",", ":") if '":' in line and '": ' not in line else None)
                    out.append(line)
                if dirty:
                    left += 1
                    if not a.check:
                        p.write_text("\n".join(out) + ("\n" if text.endswith("\n") else ""))
                        changed += 1
            else:
                o = json.loads(text)
                if has_usd(o):
                    left += 1
                    if not a.check:
                        p.write_text(dump_like(text, strip(o)))
                        changed += 1
    if a.check:
        print(f"files with a spending field: {left}")
        sys.exit(1 if left else 0)
    print(f"files rewritten: {changed}")


if __name__ == "__main__":
    main()
