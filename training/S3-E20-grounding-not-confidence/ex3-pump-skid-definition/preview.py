#!/usr/bin/env python3
"""Preview a custom definition: check it, validate the arguments, and show the exact native request,
without sending anything.

A teaching copy, in Python with the standard library only, of what the reference Core does
(heart-core-rs/crates/heart-core/src): custom::check() when a definition is loaded,
schema::validate() on the arguments, custom::render() for POST /heart/v1/custom/{name}/preview
(which answers {"native": ..., "sent": false}), custom::extract() for a property's raw value,
and Interlock::holds() for a guard. Nothing here talks to a device.

Usage:
  python3 preview.py DEFINITION.json '{"litresPerMin": 45}'          # a command: preview it
  python3 preview.py DEFINITION.json '{"litresPerMin": 45}' --reading com.acme.tank.level=8
  python3 preview.py DEFINITION.json --raw '{"registers": [1234]}'   # a property: decode a raw value
DEFINITION may be a file name from the spec's examples/custom/ folder, or a path.
"""
import json, os, pathlib, re, sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = pathlib.Path(os.environ.get("REPO") or HERE.parent.parent.parent)
CUSTOM = REPO / "specification_heartcortex" / "Version1" / "examples" / "custom"


def placeholders(value, found):
    """Every {{...}} in a native request, wherever it sits."""
    if isinstance(value, str):
        found += [m.strip() for m in re.findall(r"\{\{(.*?)\}\}", value)]
    elif isinstance(value, list):
        for v in value:
            placeholders(v, found)
    elif isinstance(value, dict):
        for v in value.values():
            placeholders(v, found)
    return found


def check(d):
    """The injection rules, checked when a definition loads (first problem only, as in custom.rs)."""
    name = d.get("name") or ""
    if len(name.split(".")) < 3 or not name.isascii():
        return f"{name}: names must be reverse-DNS"
    native = d.get("native")
    if not native or not native.get("protocol") or "request" not in native:
        return f"{name}: native mapping needs a protocol and a request"
    props = (d.get("inputSchema") or {}).get("properties", {})
    for ph in placeholders(native["request"], []):
        if ph == "value" and d.get("kind") == "property":
            continue
        if not ph.startswith("arguments."):
            return f"{name}: unknown placeholder {ph}"
        arg = ph[len("arguments."):]
        if arg not in props:
            return f"{name}: undeclared input {arg}"
        spec = props[arg]
        if spec.get("type") == "string" and "enum" not in spec and "pattern" not in spec:
            return f"{name}: string input {arg} needs enum or pattern"
    request = native["request"]
    # The process adapter takes an argument list and never invokes a shell.
    if native["protocol"] == "process" and not (isinstance(request, dict) and isinstance(request.get("argv"), list)):
        return f"{name}: the process adapter needs an argv list"
    return None


def validate(schema, value, path):
    """The Core's small JSON Schema subset (schema.rs). Returns the first problem, or None."""
    kind = schema.get("type")
    ok = {"object": isinstance(value, dict), "string": isinstance(value, str),
          "boolean": isinstance(value, bool), "array": isinstance(value, list),
          "number": isinstance(value, (int, float)) and not isinstance(value, bool),
          "integer": isinstance(value, int) and not isinstance(value, bool)}.get(kind, True)
    if not ok:
        return f"{path}: expected {kind}"
    if "enum" in schema and value not in schema["enum"]:
        return f"{path}: not an allowed value"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            return f"{path}: below minimum"
        if "maximum" in schema and value > schema["maximum"]:
            return f"{path}: above maximum"
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            return f"{path}: too short"
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            return f"{path}: too long"
        if "pattern" in schema and not re.fullmatch(schema["pattern"].strip("^$"), value):
            return f"{path}: does not match pattern"
    if isinstance(value, dict):
        for name in schema.get("required", []):
            if name not in value:
                return f"{path}/{name}: required"
        props = schema.get("properties", {})
        for key, item in value.items():
            if key in props:
                err = validate(props[key], item, f"{path}/{key}")
                if err:
                    return err
            elif schema.get("additionalProperties") is False:
                return f"{path}/{key}: not allowed"
    return None


def arg_name(placeholder):
    """'arguments.litresPerMin' -> 'litresPerMin'."""
    p = placeholder.strip()
    return p[len("arguments."):] if p.startswith("arguments.") else p


def render(template, args):
    """Fill the placeholders. A string that is exactly one placeholder keeps the argument's type."""
    if isinstance(template, str):
        whole = re.fullmatch(r"\s*\{\{([^{}]*)\}\}\s*", template)
        if whole:
            return args.get(arg_name(whole.group(1)))

        def one(m):
            v = args.get(arg_name(m.group(1)))
            return v if isinstance(v, str) else json.dumps(v)
        return re.sub(r"\{\{(.*?)\}\}", one, template)
    if isinstance(template, list):
        return [render(t, args) for t in template]
    if isinstance(template, dict):
        return {k: render(v, args) for k, v in template.items()}
    return template


def extract(native, raw):
    """A property's raw adapter result, through native.response.extract (scale and offset)."""
    rules = (native.get("response") or {}).get("extract")
    if not rules:
        return raw
    out = {}
    for key, rule in rules.items():
        src = rule.get("from", "")
        m = re.fullmatch(r"(\w+)\[(\d+)\]", src)
        value = (raw.get(m.group(1)) or [None] * (int(m.group(2)) + 1))[int(m.group(2))] if m else raw.get(src)
        if isinstance(value, (int, float)) and (rule.get("scale", 1.0) != 1.0 or rule.get("offset", 0.0) != 0.0):
            value = value * rule.get("scale", 1.0) + rule.get("offset", 0.0)
        out[key] = value
    return out


def holds(op, value, limit):
    """One interlock. A value that is missing or of the wrong type fails: a guard that can't be checked fails."""
    if not isinstance(value, (int, float)):
        return False
    return {"<": value < limit, "<=": value <= limit, ">": value > limit, ">=": value >= limit,
            "==": value == limit, "!=": value != limit}[op]


def main():
    argv = sys.argv[1:]
    if not argv:
        sys.exit(__doc__)
    path = pathlib.Path(argv[0])
    if not path.exists():
        path = CUSTOM / argv[0]
    if not path.exists():
        sys.exit(f"Not found: {argv[0]} (set REPO to the repository root)")
    d = json.loads(path.read_text())
    print(f"definition: {d.get('name')} ({d.get('kind')}, {d.get('native', {}).get('protocol')})")
    err = check(d)
    if err:
        print(f"refused when loaded: {err}")
        return
    if "--raw" in argv:
        raw = json.loads(argv[argv.index("--raw") + 1])
        value = extract(d["native"], raw)
        print(f"raw {json.dumps(raw)} -> {json.dumps(value)} {d.get('unit', '')}".rstrip())
        return
    args = json.loads(argv[1]) if len(argv) > 1 and not argv[1].startswith("--") else {}
    err = validate(d.get("inputSchema") or {}, args, "arguments")
    if err:
        print(f"refused: {err}. Nothing reaches the device.")
        return
    print(json.dumps({"native": render(d["native"], args), "sent": False}))
    if "--reading" in argv:
        name, _, val = argv[argv.index("--reading") + 1].partition("=")
        for lock in d.get("guards", {}).get("interlocks", []):
            got = float(val) if lock["signal"] == name else None
            ok = holds(lock["op"], got, lock["value"])
            print(f"guard {lock['signal']} {lock['op']} {lock['value']}: read {got}, "
                  + ("holds" if ok else "fails, so the command is refused"))


if __name__ == "__main__":
    main()
