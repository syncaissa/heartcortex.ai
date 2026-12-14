#!/usr/bin/env python3
"""A small reference Valve over the standard's own schemas: see each field's level, then filter a message.

Usage:
  python3 valve.py levels MSG [POINTER] [--raise MSGTYPE:POINTER=LEVEL ...]
      each field's level and the step that gave it (schema, inherits, card, fail closed),
      for the top of data, or for the object at POINTER (such as /reconnaissance)
  python3 valve.py CLEARANCE MSG [--raise ...] [--json] [--compare FILE]
      the view a recipient with CLEARANCE (public, internal or private) receives:
      what was kept and removed, and the envelope's heartredacted and heartprivacy.
      --json prints the filtered message; --compare says whether it equals FILE.

MSG is a file holding one HEART message (an envelope), or - for standard input.
--raise is a Card classification (Part 5, Section 4.2, step 3), such as pulse:/reconnaissance/vitals=private.
It may raise a level, never lower it.

It follows Part 5, Section 4 and the reference Valve in specification_heartcortex/Version1/tools/validate.py.
Standard library only; nothing is sent anywhere.
"""
import copy, json, os, sys
from urllib.parse import urljoin

# The repository root is three folders up from this example (training/<episode>/<example>/), or set REPO.
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SCHEMAS = os.path.join(REPO, "specification_heartcortex", "Version1", "schemas", "1.1")
BASE = "https://heartcortex.ai/schemas/1.1/"
RANK = {"public": 0, "internal": 1, "private": 2, "never-share": 3}
CLEARANCES = ("public", "internal", "private")     # no clearance reaches never-share

# Every published schema, by its $id, so that a $ref can be followed.
DOCS = {}
for name in sorted(os.listdir(SCHEMAS)):
    if name.endswith(".json"):
        with open(os.path.join(SCHEMAS, name), encoding="utf-8") as f:
            d = json.load(f)
        DOCS[d["$id"]] = d


def resolve(schema, base):
    """Follow a $ref, keeping sibling keywords (such as x-heart-privacy). Returns (schema, base)."""
    while "$ref" in schema:
        url, _, frag = urljoin(base, schema["$ref"]).partition("#")
        target = DOCS[url]
        for part in filter(None, frag.split("/")):
            target = target[part]
        schema = {**target, **{k: v for k, v in schema.items() if k != "$ref"}}
        base = url
    return schema, base


def higher(a, b):
    return a if RANK[a] >= RANK[b] else b


def field_schema(parent_schema, key, parent_value):
    """The schema of one field, and how it is classified: a field the schema does not know fails closed."""
    props = parent_schema.get("properties", {})
    if key not in props:
        return {"x-heart-privacy": "private"}, "fail closed"
    sub = props[key]
    if sub.get("x-heart-privacy") == "dynamic":
        # Its level is the sibling field "privacy"; missing or not a level: private (fail closed).
        lvl = parent_value.get("privacy")
        if lvl in RANK:
            return {**sub, "x-heart-privacy": lvl}, f"dynamic: its sibling privacy says {lvl}"
        return {**sub, "x-heart-privacy": "private"}, "dynamic, no valid sibling privacy: fail closed"
    return sub, None


def level(schema, base, inherited, pointer, raises, how=None):
    """Steps 1 to 3: the schema's annotation, the parent's level, a Card classification. The highest wins,
    so inheritance and the Card can raise a level, never lower it. Returns (schema, base, level, how)."""
    schema, base = resolve(schema, base)
    own = schema.get("x-heart-privacy")
    if how is None:
        how = "schema" if own is not None else "inherits"
    lvl = higher(own, inherited) if own is not None else inherited
    if how == "schema" and RANK[own] < RANK[inherited]:
        how = "inherits (its own label is lower)"
    if pointer in raises:
        card = raises[pointer]
        if RANK[card] > RANK[lvl]:
            lvl, how = card, "card"
    return schema, base, lvl, how


DROP = object()


def valve(value, schema, base, inherited, clearance, raises, pointer="", removed=None, how=None):
    """Keep only what is at or below the clearance. Removed fields go away entirely: never null, never blank."""
    schema, base, lvl, how = level(schema, base, inherited, pointer, raises, how)
    if RANK[lvl] > RANK[clearance]:
        if removed is not None:
            removed.append((pointer, lvl))
        return DROP
    if isinstance(value, dict) and "properties" in schema:
        out = {}
        for key, item in value.items():
            sub, sub_how = field_schema(schema, key, value)
            kept = valve(item, sub, base, lvl, clearance, raises, f"{pointer}/{key}", removed, sub_how)
            if kept is not DROP:
                out[key] = kept
        return out
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        kept = [valve(v, schema["items"], base, lvl, clearance, raises, f"{pointer}/{i}", removed)
                for i, v in enumerate(value)]
        return [k for k in kept if k is not DROP]
    return value


def schema_of(msg):
    """heart.pulse -> the published pulse schema."""
    url = BASE + msg["type"].split(".", 1)[1] + ".schema.json"
    if url not in DOCS:
        sys.exit(f"no published schema for {msg['type']}")
    return url


def filter_message(msg, clearance, raises=None, url=None):
    """The whole envelope as a recipient with this clearance receives it, and the list of removed fields."""
    url = url or schema_of(msg)
    raises, removed = raises or {}, []
    out = copy.deepcopy(msg)
    data = valve(msg["data"], DOCS[url], url, "public", clearance, raises, "", removed)
    out["data"] = {} if data is DROP else data
    out.pop("heartredacted", None)
    if out["data"] != msg["data"]:
        out["heartredacted"] = True          # rule 3: say that something was removed
    out["heartprivacy"] = content_level(out["data"], url, raises)
    return out, removed


def content_level(data, url, raises=None):
    """The most private level still present: the lowest clearance that keeps everything."""
    return next(c for c in CLEARANCES if valve(data, DOCS[url], url, "public", c, raises or {}) == data)


def read_message(arg):
    text = sys.stdin.read() if arg == "-" else open(arg, encoding="utf-8").read()
    return json.loads(text)


def parse_raises(args, msgtype):
    """--raise pulse:/reconnaissance/vitals=private  ->  {"/reconnaissance/vitals": "private"} for a heart.pulse."""
    out = {}
    for a in args:
        path, _, lvl = a.rpartition("=")
        kind, _, pointer = path.partition(":")
        if lvl not in RANK or not pointer.startswith("/"):
            sys.exit(f"--raise {a}: write it as <message>:<JSON Pointer into data>=<level>")
        if pointer.startswith("/data/"):        # also accept a pointer that starts at the envelope
            pointer = pointer[len("/data"):]
        if "heart." + kind == msgtype:
            out[pointer] = lvl
    return out


def show_levels(msg, under, given):
    url = schema_of(msg)
    schema, base, lvl, how = level(DOCS[url], url, "public", "", given, "message root")
    value, pointer = msg["data"], ""
    for key in filter(None, under.split("/")):      # walk down to the object asked for
        sub, sub_how = field_schema(schema, key, value)
        pointer += "/" + key
        schema, base, lvl, how = level(sub, base, lvl, pointer, given, sub_how)
        value = value[key]
    width = max(len(pointer) + len(k) + 2 for k in value)
    for key in value:
        sub, sub_how = field_schema(schema, key, value)
        _, _, sub_lvl, sub_how = level(sub, base, lvl, f"{pointer}/{key}", given, sub_how)
        print(f"  {pointer + '/' + key:<{width}} {sub_lvl:<9} {sub_how}")
    for p, card in given.items():
        _, _, _, real = level_at(msg, p, {})
        if RANK[card] < RANK[real]:
            print(f"  card {p}={card} ignored: a Card may raise a level, never lower it ({real} stays)")


def level_at(msg, pointer, raises):
    url = schema_of(msg)
    schema, base, lvl, how = level(DOCS[url], url, "public", "", raises)
    value, p = msg["data"], ""
    for key in filter(None, pointer.split("/")):
        sub, sub_how = field_schema(schema, key, value if isinstance(value, dict) else {})
        p += "/" + key
        schema, base, lvl, how = level(sub, base, lvl, p, raises, sub_how)
        value = value.get(key, {}) if isinstance(value, dict) else {}
    return schema, base, how, lvl


def main(argv):
    opts = {"--raise": [], "--compare": None, "--json": False}
    rest, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--raise":
            opts["--raise"].append(argv[i + 1]); i += 2
        elif a == "--compare":
            opts["--compare"] = argv[i + 1]; i += 2
        elif a == "--json":
            opts["--json"] = True; i += 1
        else:
            rest.append(a); i += 1
    if len(rest) < 2 or rest[0] not in ("levels",) + CLEARANCES:
        sys.exit(__doc__)
    msg = read_message(rest[1])
    given = parse_raises(opts["--raise"], msg["type"])
    if rest[0] == "levels":
        show_levels(msg, rest[2] if len(rest) > 2 else "", given)
        return
    view, removed = filter_message(msg, rest[0], given)
    if opts["--json"]:
        print(json.dumps(view, indent=2))
    else:
        name = "stdin" if rest[1] == "-" else os.path.basename(rest[1])
        print(f"{msg['type']} from {name}, as a recipient with clearance {rest[0]} receives it:")
        print("  kept:     " + (", ".join("/" + k for k in view["data"]) or "nothing"))
        print("  removed:  " + (", ".join(f"{p} ({l})" for p, l in removed) or "nothing"))
        said, real = msg.get("heartprivacy"), content_level(msg["data"], schema_of(msg), given)
        print(f"  envelope: heartprivacy {said} -> {view['heartprivacy']}, "
              f"heartredacted {'true' if view.get('heartredacted') else 'not set'}")
        if said != real:
            print(f"  note:     the message is labelled {said}, but it holds {real} data")
    if opts["--compare"]:
        with open(opts["--compare"], encoding="utf-8") as f:
            same = json.load(f) == view
        print(f"  same as {os.path.basename(opts['--compare'])}: {'yes' if same else 'no'}")


if __name__ == "__main__":
    main(sys.argv[1:])
