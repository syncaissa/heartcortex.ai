#!/usr/bin/env python3
"""Read the standard's published Valve receipt (Pitch Lab), field by field, with each field's privacy level.

A receipt is itself a message with its own levels, taken here from the receipt schema's x-heart-privacy:
anyone may see THAT a transfer happened and how private it was; the purpose, size and commitment are internal.

Standard library only. Reads two files of the repository:
  specification_heartcortex/Version1/examples/receipt.json
  specification_heartcortex/Version1/schemas/1.1/receipt.schema.json
Usage:  python3 fields.py
"""
import json
import os

# The repository root: three folders up from this script (training/<episode>/<example>/), or $REPO.
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.."))
SPEC = os.path.join(REPO, "specification_heartcortex", "Version1")


def main():
    receipt = json.load(open(os.path.join(SPEC, "examples", "receipt.json")))
    schema = json.load(open(os.path.join(SPEC, "schemas", "1.1", "receipt.schema.json")))
    props = schema["properties"]
    print(f"{receipt['type']} from {receipt['source']}")
    for name, value in receipt["data"].items():
        level = props[name].get("x-heart-privacy", "?")
        if name == "transforms":                       # paths and operations only, never the values
            shown = ", ".join(f"{t['path'].split('/')[-1]}: {t['op']}" for t in value)
        elif name == "recipient":
            name_level = props["recipient"]["properties"]["name"]["x-heart-privacy"]
            shown = f"kind {value['kind']}, name ({name_level})"
        elif name in ("id", "contentSha256"):
            shown = value[:12] + "…"
        else:
            shown = json.dumps(value)
        print(f"  {name:16} {level:8}  {shown}")


if __name__ == "__main__":
    main()
