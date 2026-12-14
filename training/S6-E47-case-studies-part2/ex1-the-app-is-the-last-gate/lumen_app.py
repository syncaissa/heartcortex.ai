#!/usr/bin/env python3
"""Play the photo editor around its HEART: the effect loop of guide 2, with the real definitions.

The photo-editor case study (guides/Photo-Editing-Software.md) runs HEART Core inside the app, as WebAssembly. The
Core has no I/O of its own: when something must be done it hands the app an EFFECT, and the app decides whether
and how to carry it out. This script plays both sides, in Python with the standard library only:

  * the app: it sends a request, shows the approval dialog, runs its own exportImage, and resumes the Core;
  * a teaching copy of the Core's part: custom::check() when a definition loads, schema::validate() on the
    arguments, the wait for approval, and custom::render() for the effect
    (heart-core-rs/crates/heart-core/src/custom.rs and schema.rs).

It reads the four definitions of heart-core-rs/examples/photo-editor/custom/ as they are. Nothing is exported:
"exportImage" here only prints what the app would do. No model, no network.

Usage:
  python3 lumen_app.py check                  # load the definitions, as the Core does at start
  python3 lumen_app.py check --free-text      # the same, with a free-text file name added to export_image
  python3 lumen_app.py export png 1080        # one export through the loop; the dialog asks you
  python3 lumen_app.py export png 1080 --yes  # ... and answers yes for you (--no answers no)
"""
import json, os, pathlib, re, sys, uuid

sys.dont_write_bytecode = True   # leave no __pycache__ in the repository
HERE = pathlib.Path(__file__).resolve().parent
# The repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = pathlib.Path(os.environ.get("REPO") or HERE.parent.parent.parent)
CUSTOM = REPO / "heart-core-rs" / "examples" / "photo-editor" / "custom"
FILES = ["export-image", "auto-enhance", "clear-cache", "gpu-memory"]   # the order the conformance test loads them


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
    """custom::check(): the rules a definition must pass when it loads. Returns the first problem, or None."""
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
        # The rule of the episode: a string that reaches the app must be limited, by enum or pattern.
        if spec.get("type") == "string" and "enum" not in spec and "pattern" not in spec:
            return f"{name}: string input {arg} needs enum or pattern"
    return None


def validate(schema, value, path):
    """schema::validate(), the small subset the photo editor's definitions use. Returns the first problem."""
    kind = schema.get("type")
    ok = {"object": isinstance(value, dict), "string": isinstance(value, str),
          "integer": isinstance(value, int) and not isinstance(value, bool)}.get(kind, True)
    if not ok:
        return f"{path}: expected {kind}"
    if "enum" in schema and value not in schema["enum"]:
        return f"{path}: not an allowed value"
    if isinstance(value, int) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            return f"{path}: below minimum"
        if "maximum" in schema and value > schema["maximum"]:
            return f"{path}: above maximum"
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


def render(template, args):
    """custom::render(): fill the placeholders. A string that is exactly one placeholder keeps the value's type."""
    if isinstance(template, str):
        whole = re.fullmatch(r"\s*\{\{\s*arguments\.([^{}]*?)\s*\}\}\s*", template)
        if whole:
            return args.get(whole.group(1))
        return re.sub(r"\{\{\s*arguments\.(.*?)\s*\}\}", lambda m: str(args.get(m.group(1))), template)
    if isinstance(template, dict):
        return {k: render(v, args) for k, v in sorted(template.items())}
    if isinstance(template, list):
        return [render(t, args) for t in template]
    return template


def load(free_text=False, verbose=True):
    """Load the definitions as the Core does at start. One bad definition and the Core does not start."""
    defs = []
    for f in FILES:
        path = CUSTOM / f"{f}.json"
        if not path.exists():
            sys.exit(f"Not found: {path} (set REPO to the repository root)")
        defs.append(json.loads(path.read_text()))
    if free_text:
        # What a product team might be tempted to add: let people name the exported file in their own words.
        d = defs[0]
        d["inputSchema"]["properties"]["filename"] = {"type": "string"}
        d["native"]["request"]["file"] = "{{arguments.filename}}"
        print('added to export_image: input "filename" {"type": "string"}, sent to the app as "file"')
    for d in defs:
        err = check(d)
        if err:
            print(f"refused when loaded: {err}")
            print("the Core does not start: nothing from this definition can ever reach the app")
            return None
        if verbose:
            print(f"loaded: {d['name']} ({d['kind']}, protocol {d['native']['protocol']})")
    if not verbose:
        print(f"loaded {len(defs)} definitions from heart-core-rs/examples/photo-editor/custom")
    return {d["name"]: d for d in defs}


def app_export_image(call, **args):
    """The app's own export function. A real editor writes the file here; the pixels never pass through HEART."""
    print(f"app           runs its own {call}({', '.join(f'{k}={v}' for k, v in args.items())})")
    return {"file": f"photo.{args.get('format')}"}


def export(fmt, width, answer):
    defs = load(verbose=False)
    if defs is None:
        return
    d = defs["com.example.lumen.export_image"]
    args = {"format": fmt, "width": int(width) if re.fullmatch(r"-?\d+", width) else width}
    print(f"app  -> Core  export_image {json.dumps(args)}")
    # The Core: validate the arguments against the definition, before anything else happens.
    err = validate(d["inputSchema"], args, "arguments")
    if err:
        print(f"Core -> app   refused: {err}")
        print("no dialog, no effect: the app is never asked to do anything")
        return
    action = str(uuid.uuid4())
    print(f"Core -> app   pending-approval (action {action[:8]}…): it changes someone's work, so a person decides")
    # The app: a dialog with the exact values, as guide 2 step 7 says.
    question = f"app  dialog   Export image as {fmt}, {args['width']} wide? [y/N] "
    if answer is None:
        reply = input(question).strip().lower()
    else:
        reply = answer
        print(question + reply)
    if reply != "y":
        print("Core -> app   denied: no effect is handed back, so nothing is exported")
        return
    # The Core: approved, so it hands the app an effect: the native request with the values filled in.
    effect = {"kind": "native", "native": render(d["native"], args)}
    print(f"Core -> app   effect {json.dumps(effect, separators=(',', ':'))}")
    req = dict(effect["native"]["request"])
    # The app decides whether and how to carry it out: here, only its own functions, by name.
    if effect["native"]["protocol"] != "function" or req.get("call") != "exportImage":
        print("app           not something this app does: answers an error")
        return
    ok = app_export_image(**req)
    print(f"app  -> Core  resume {json.dumps({'ok': ok})}")
    print(f"Core          action {action[:8]}… succeeded")


def main():
    argv = sys.argv[1:]
    if argv[:1] == ["check"]:
        load(free_text="--free-text" in argv)
    elif argv[:1] == ["export"] and len(argv) >= 3:
        answer = "y" if "--yes" in argv else "n" if "--no" in argv else None
        export(argv[1], argv[2], answer)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
