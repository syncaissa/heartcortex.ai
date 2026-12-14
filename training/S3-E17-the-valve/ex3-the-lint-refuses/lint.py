#!/usr/bin/env python3
"""The Redaction Validity lint: a required field may not be more private than its parent.

Usage:
  python3 lint.py                          lint the standard's message schemas
  python3 lint.py FILE                     lint a maker's own schema (its root is public)
  python3 lint.py require NAME FIELD [LEVEL]
                                           print a maker's copy of the standard's schema NAME
                                           (such as arrhythmia) with FIELD made required,
                                           and with LEVEL as its x-heart-privacy, if given
  python3 lint.py view SCHEMA MSG LEVEL    filter the message MSG down to clearance LEVEL with SCHEMA
                                           (a standard name or a file), then check that every
                                           required field survived, as a consumer would

It follows check 3 ("privacy lint") of specification_heartcortex/Version1/tools/validate.py, and uses the
reference Valve of Example 2 (../ex2-pulse-through-the-valve/valve.py). Standard library only.
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True                 # leave no __pycache__ in Example 2's folder
sys.path.insert(0, os.path.join(HERE, "..", "ex2-pulse-through-the-valve"))
import valve                                   # noqa: E402  (Example 2's reference Valve and the schemas)
from valve import BASE, DOCS, RANK, resolve    # noqa: E402

# The message types validate.py lints, with the level of their root. Proposals and Trials are never public.
STANDARD = (("pulse", "public"), ("card", "public"), ("rhythm", "public"), ("arrhythmia", "public"),
            ("action", "public"), ("receipt", "public"), ("evolution", "public"), ("rule", "public"),
            ("control", "public"), ("proposal", "internal"), ("trial", "internal"))


def level_of(schema, inherited):
    """An annotation may raise the inherited level, never lower it. dynamic: the worst case, private."""
    own = schema.get("x-heart-privacy")
    if own is None:
        return inherited
    own = "private" if own == "dynamic" else own
    return own if RANK[own] >= RANK[inherited] else inherited


def lint(schema, base, parent, path, problems):
    """Every required field must have exactly its parent's level (it cannot be lower: levels only rise)."""
    schema, base = resolve(schema, base)
    for key in schema.get("required", []):
        sub = schema.get("properties", {}).get(key)
        if sub is None:
            problems.append(f"{path}: required '{key}' has no definition")
            continue
        lvl = level_of(resolve(sub, base)[0], parent)
        if RANK[lvl] > RANK[parent]:
            problems.append(f"{path}/{key}: required but {lvl}, parent is {parent}")
    for key, sub in schema.get("properties", {}).items():
        resolved, sub_base = resolve(sub, base)
        lint(resolved, sub_base, level_of(resolved, parent), f"{path}/{key}", problems)
    if isinstance(schema.get("items"), dict):
        resolved, sub_base = resolve(schema["items"], base)
        lint(resolved, sub_base, parent, f"{path}[]", problems)


def load_schema(arg):
    """A standard name (arrhythmia) or a schema file. A file is registered under its own $id."""
    if os.path.exists(arg):
        with open(arg, encoding="utf-8") as f:
            doc = json.load(f)
        DOCS[doc["$id"]] = doc
        return doc["$id"], os.path.basename(arg).split(".")[0]
    return BASE + arg + ".schema.json", arg


def absolute_refs(node, base):
    """A maker's schema refers to the standard's definitions by their full URL."""
    if isinstance(node, dict):
        return {k: (BASE + v if k == "$ref" and not v.startswith(("http", "#")) else absolute_refs(v, base))
                for k, v in node.items()}
    if isinstance(node, list):
        return [absolute_refs(v, base) for v in node]
    return node


def missing_required(value, schema, base, path=""):
    """What a consumer checks: every object present holds all its required fields."""
    schema, base = resolve(schema, base)
    out = []
    if isinstance(value, dict):
        out += [f"{path}/{k}" for k in schema.get("required", []) if k not in value]
        for k, v in value.items():
            if k in schema.get("properties", {}):
                out += missing_required(v, schema["properties"][k], base, f"{path}/{k}")
    return out


def main(args):
    if not args:
        problems = []
        for name, root in STANDARD:
            url = BASE + name + ".schema.json"
            lint(DOCS[url], url, root, name, problems)
        print(f"privacy lint: {len(STANDARD)} message schemas of the standard")
        print("\n".join("FAIL " + p for p in problems) or "OK: every required field has its parent's level")
        return 1 if problems else 0
    if args[0] == "require" and len(args) in (3, 4):
        url = BASE + args[1] + ".schema.json"
        copy = absolute_refs(DOCS[url], url)
        copy["$id"] = f"https://example.org/schemas/my-{args[1]}.schema.json"
        copy["title"] = f"{copy.get('title', args[1])}, extended by a maker"
        copy["required"] = copy.get("required", []) + [args[2]]
        if len(args) == 4:
            copy["properties"][args[2]]["x-heart-privacy"] = args[3]
        print(json.dumps(copy, indent=2))
        return 0
    if args[0] == "view" and len(args) == 4:
        url, name = load_schema(args[1])
        with open(args[2], encoding="utf-8") as f:
            msg = json.load(f)
        view, removed = valve.filter_message(msg, args[3], url=url)
        print(f"{args[3]} view of {os.path.basename(args[2])} with the {name} schema:")
        print("  kept:     " + (", ".join("/" + k for k in view["data"]) or "nothing"))
        print("  removed:  " + (", ".join(p for p, _ in removed) or "nothing"))
        missing = missing_required(view["data"], DOCS[url], url)
        if missing:
            print("  INVALID:  required but missing: " + ", ".join(missing))
            print("  a consumer cannot tell this from a broken message, and throws it away")
            return 1
        print("  valid:    every required field is still there")
        return 0
    if len(args) == 1 and os.path.exists(args[0]):
        url, name = load_schema(args[0])
        problems = []
        lint(DOCS[url], url, "public", name, problems)
        print(f"privacy lint: {args[0]}")
        print("\n".join("FAIL " + p for p in problems) or "OK: every required field has its parent's level")
        return 1 if problems else 0
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
