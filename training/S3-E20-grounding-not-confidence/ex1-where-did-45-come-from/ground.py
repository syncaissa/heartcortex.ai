#!/usr/bin/env python3
"""Where did this number come from? The Core's grounding check, step by step.

Give it a plain-language request and the Intent a model might return. It runs, in order:
  1. the shortlist: the Recall tier, with no model, over the standard's API Index and its 16 worked
     custom definitions (the spec's own tools/recall_check.py does the scoring);
  2. "model invented": a target outside the shortlist is refused (security.model.invented);
  3. grounding: every argument must be "stated" (the value appears in the request) or "default"
     (it equals the definition's declared default). "system-state", or no source at all, is refused,
     as in the reference Core (security.model.ungrounded);
  4. the input schema of the target's definition.

It is a teaching copy of the first steps of act_on_intent() and grounded() in
heart-core-rs/crates/heart-core/src/serve.rs, written in Python with the standard library only.
It stops after the schema: the real Core goes on to clearance, scopes, callers, guards and the gate.

Usage:
  python3 ground.py "a bit more flow please" \
      '{"target": "com.acme.pump.set_flow", "arguments": {"litresPerMin": 45}, "grounding": {"litresPerMin": "stated"}}'
"""
import glob, importlib.util, json, os, pathlib, sys

sys.dont_write_bytecode = True  # leave no __pycache__ in the repository

HERE = pathlib.Path(__file__).resolve().parent
REPO = pathlib.Path(os.environ.get("REPO") or HERE.parent.parent.parent)
SPEC = REPO / "specification_heartcortex" / "Version1"
SHORTLIST = 8  # at most eight candidates ever reach a model


def load_recall():
    """Import the spec's own Recall smoke test, so the scores are exactly the published ones."""
    path = SPEC / "tools" / "recall_check.py"
    if not path.exists():
        sys.exit(f"Not found: {path} (set REPO to the repository root)")
    spec = importlib.util.spec_from_file_location("recall_check", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def input_schema(target):
    """The inputSchema of a worked custom definition, or None for a standard operation."""
    for f in glob.glob(str(SPEC / "examples" / "custom" / "*.json")):
        d = json.load(open(f))
        if d["name"] == target:
            return d.get("inputSchema")
    return None


def numbers_in(text):
    """Every number written in the request, as the reference Core reads them."""
    out, word = [], ""
    for c in text + " ":
        if c.isdigit() or c == ".":
            word += c
            continue
        try:
            out.append(float(word.strip(".")))
        except ValueError:
            pass
        word = ""
    return out


def grounded(intent, args, text, schema):
    """Each argument's claimed source, checked. Returns None if grounded, else the question to ask."""
    if not isinstance(args, dict):
        return "Arguments must be an object"
    for name, value in args.items():
        source = (intent.get("grounding") or {}).get(name)
        question = f"What value do you want for {name}?"
        if source == "default":
            # A default must be the one the definition declares.
            declared = ((schema or {}).get("properties", {}).get(name, {})).get("default", object())
            if declared != value:
                return question
        elif source == "stated":
            # A stated value must really appear in the request.
            if isinstance(value, bool):
                found = True
            elif isinstance(value, (int, float)):
                found = any(abs(x - value) < 1e-9 for x in numbers_in(text))
            elif isinstance(value, str):
                found = value.lower() in text.lower()
            else:
                found = False
            if not found:
                return question
        else:
            # "system-state" can't be checked at this point, and no source is no source: refused.
            return question
    return None


def validate(schema, value, path):
    """The reference Core's small JSON Schema subset (schema.rs), enough for this example."""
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


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    text, intent = sys.argv[1], json.loads(sys.argv[2])
    recall = load_recall()
    ranked = recall.rank(text, recall.load_entries())
    shortlist = [n for s, n in ranked[:SHORTLIST] if s > 0]

    print(f"request:   {text!r}")
    print(f"shortlist: {len(shortlist)} targets, best "
          + ", ".join(f"{n} {s:.3f}" for s, n in ranked[:2] if s > 0))
    target, args = intent.get("target"), intent.get("arguments", {})
    print(f"intent:    {target} {json.dumps(args)} grounding {json.dumps(intent.get('grounding', {}))}")

    if target is None:
        print("outcome:   not-understood")
        return
    if target not in shortlist:
        print("outcome:   not-understood (I do not know how to do that on this system.)")
        print("Rhythm:    security.model.invented (warning): A model named a target outside the shortlist")
        return
    schema = input_schema(target)
    question = grounded(intent, args, text, schema)
    if question:
        print("outcome:   needs-clarification")
        print(f"question:  {question}")
        print("Rhythm:    security.model.ungrounded (warning)")
        return
    print("grounding: every value has a source the Core checked")
    if schema:
        err = validate(schema, args, "arguments")
        if err:
            print(f"outcome:   refused ({err}); nothing is sent")
            return
        print("schema:    arguments pass the definition's inputSchema")
    print("next:      clearance, scopes, callers, guards, then the gate (not modelled here)")


if __name__ == "__main__":
    main()
