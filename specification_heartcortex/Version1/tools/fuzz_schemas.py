#!/usr/bin/env python3
"""Fuzz the HEART 1.0 schemas and the reference Valve in validate.py.

Random mutations of every example (and custom definition) are validated:

  1. validation never crashes: a mutated message is either valid or rejected
     with ordinary validation errors;
  2. a mutation that removes a property a schema requires at that place, sets
     a value outside an `enum`/`const`, or gives a value of the wrong `type`,
     is always rejected (only where that schema applies unconditionally:
     through $ref, allOf, properties, items, and if/then/else, never inside
     anyOf/oneOf/not);
  3. the reference Valve (validate.py's filter_message) never crashes on a
     valid mutated message, and its view at each clearance is still valid.

Usage: python3 tools/fuzz_schemas.py [cases]   (cases per example; default 200,
or HEART_FUZZ_CASES). Seeded (HEART_FUZZ_SEED, default 1), so runs repeat.
Needs: jsonschema[format] referencing pyyaml (as validate.py).
"""
import copy, json, os, pathlib, random, sys, traceback

HERE = pathlib.Path(__file__).resolve().parent
# Reuse validate.py's loading and its reference Valve without running its checks.
_src = (HERE / "validate.py").read_text()
_ns = {"__file__": str(HERE / "validate.py"), "__name__": "validate_defs"}
exec(compile(_src.split("# 1. schemas")[0], str(HERE / "validate.py"), "exec"), _ns)
docs, registry, BASE, EXAMPLES = _ns["docs"], _ns["registry"], _ns["BASE"], _ns["EXAMPLES"]
filter_message, validator = _ns["filter_message"], _ns["validator"]
from urllib.parse import urljoin  # noqa: E402
from jsonschema import Draft202012Validator, FormatChecker  # noqa: E402

PLAIN = {"reason-request", "reason-response", "ask-request", "invoke-request", "decision-request", "subscription", "problem",
         "batch-request", "fleet-request", "native-request", "serve-request", "serve-response", "signal-table", "consultation",
         "presence-method"}
CASES = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("HEART_FUZZ_CASES", "200"))
SEED = int(os.environ.get("HEART_FUZZ_SEED", "1"))
NOT_IN_ENUM = "zz-not-a-member-zz"
HOSTILE = ["", " ", "\u0000", "A" * 5000, "‮gnp.exe", "\U0001F916", "NaN", "Infinity", "1e999", "{{arguments.x}}",
           "'; DROP TABLE x;--", "<script>", "../../etc/passwd", "퟿", "2026-02-30T25:61:61Z", "null"]
VALIDATORS = {}


def validator_for(name):
    if name not in VALIDATORS:
        VALIDATORS[name] = Draft202012Validator(docs[BASE + name], registry=registry, format_checker=FormatChecker())
    return VALIDATORS[name]


def deref(schema, base):
    """Follow $ref (keeping siblings), as validate.py's resolve does."""
    seen = 0
    while isinstance(schema, dict) and "$ref" in schema and seen < 64:
        url, _, frag = urljoin(base, schema["$ref"]).partition("#")
        target = docs[url]
        for part in filter(None, frag.split("/")):
            target = target[part]
        schema = {**target, **{k: v for k, v in schema.items() if k != "$ref"}}
        base, seen = url, seen + 1
    return schema, base


def valid_here(schema, base, instance):
    """Does `instance` satisfy this (sub)schema? Used for if/then/else."""
    s = dict(schema)
    s.setdefault("$id", base)  # resolve relative refs against the right document
    try:
        return Draft202012Validator(s, registry=registry).is_valid(instance)
    except Exception:  # noqa: BLE001  an unresolvable branch is not applied
        return None


def applying(schema, base, instance):
    """Every schema that applies unconditionally to `instance` at this place."""
    schema, base = deref(schema, base)
    if not isinstance(schema, dict):
        return
    yield schema, base
    for sub in schema.get("allOf", []):
        yield from applying(sub, base, instance)
    if "if" in schema:
        ok = valid_here(deref(schema["if"], base)[0], base, instance)
        branch = schema.get("then") if ok else schema.get("else") if ok is False else None
        if branch is not None:
            yield from applying(branch, base, instance)


def at_path(root_schema, root_base, doc, path):
    """Schemas applying unconditionally at `path` inside `doc`."""
    found = [(root_schema, root_base)]
    node = doc
    for key in path:
        nxt = []
        for s, b in found:
            for sch, bb in applying(s, b, node):
                if isinstance(key, str) and isinstance(node, dict):
                    props = sch.get("properties", {})
                    if key in props:
                        nxt.append((props[key], bb))
                    elif isinstance(sch.get("additionalProperties"), dict) and not sch.get("patternProperties"):
                        nxt.append((sch["additionalProperties"], bb))
                elif isinstance(key, int) and isinstance(node, list):
                    prefix = sch.get("prefixItems", [])
                    if key < len(prefix):
                        nxt.append((prefix[key], bb))
                    elif isinstance(sch.get("items"), dict):
                        nxt.append((sch["items"], bb))
        node = node[key]
        found = nxt
    out = []
    for s, b in found:
        out.extend(applying(s, b, node))
    return out


def paths(v, prefix=()):
    yield prefix
    if isinstance(v, dict):
        for k, x in v.items():
            yield from paths(x, prefix + (k,))
    elif isinstance(v, list):
        for i, x in enumerate(v):
            yield from paths(x, prefix + (i,))


def get(doc, path):
    for k in path:
        doc = doc[k]
    return doc


def hostile_value(rng, depth=0):
    r = rng.random()
    if depth > 3 or r < 0.5:
        return rng.choice(HOSTILE + [0, -1, 1e308, -1e308, 2 ** 64, 2 ** 53 + 1, 0.1, True, False, None, [], {}])
    if r < 0.75:
        return [hostile_value(rng, depth + 1) for _ in range(rng.randrange(4))]
    return {rng.choice(["a", "type", "data", "privacy", "\u0000", "$ref"]): hostile_value(rng, depth + 1) for _ in range(rng.randrange(4))}


def deep(n):
    v = 1
    for _ in range(n):
        v = {"a": v}
    return v


TYPE_OF = {dict: "object", list: "array", str: "string", bool: "boolean", type(None): "null", int: "integer", float: "number"}


def json_type(v):
    t = TYPE_OF[type(v)]
    return t


def type_ok(v, allowed):
    t = json_type(v)
    allowed = [allowed] if isinstance(allowed, str) else allowed
    return t in allowed or (t == "integer" and "number" in allowed) or (t == "number" and "integer" in allowed and float(v).is_integer())


class Stats:
    def __init__(self):
        self.tried = self.valid = self.rejected = self.must_reject = self.valve = 0
        self.failures = []


def fail(stats, label, detail):
    if len(stats.failures) < 50:
        stats.failures.append(f"{label}: {detail}")


def run_example(name, target, doc, rng, stats):
    root = docs[BASE + target]
    v = validator_for(target)
    all_paths = list(paths(doc))
    for _ in range(CASES):
        m = copy.deepcopy(doc)
        path = rng.choice(all_paths)
        kind = rng.choice(["delete", "enum", "type", "hostile", "unknown-key", "deep", "drop-item", "long"])
        must = None  # why it must be rejected, if it must
        try:
            parent = get(m, path[:-1]) if path else None
            node = get(m, path)
            if kind == "delete" and path and isinstance(parent, dict):
                key = path[-1]
                del parent[key]
                for s, _b in at_path(root, BASE + target, m, path[:-1]):
                    if key in s.get("required", []):
                        must = f"required '{key}' removed at /{'/'.join(map(str, path[:-1]))}"
            elif kind == "enum":
                schemas = at_path(root, BASE + target, m, path)
                if path and any("enum" in s or "const" in s for s, _ in schemas):
                    if isinstance(parent, (dict, list)):
                        parent[path[-1]] = NOT_IN_ENUM
                        if any(NOT_IN_ENUM not in s.get("enum", [NOT_IN_ENUM]) or ("const" in s and s["const"] != NOT_IN_ENUM)
                               for s, _ in schemas if "enum" in s or "const" in s):
                            must = f"value outside enum/const at /{'/'.join(map(str, path))}"
            elif kind == "type" and path:
                schemas = [s for s, _ in at_path(root, BASE + target, m, path) if "type" in s]
                if schemas and isinstance(parent, (dict, list)):
                    new = rng.choice([{"x": 1}, [1], "s", True, None, 3, 2.5])
                    parent[path[-1]] = new
                    if any(not type_ok(new, s["type"]) for s in schemas):
                        must = f"wrong type {json_type(new)} at /{'/'.join(map(str, path))}"
            elif kind == "hostile" and path and isinstance(parent, (dict, list)):
                parent[path[-1]] = hostile_value(rng)
            elif kind == "unknown-key" and isinstance(node, dict):
                node[rng.choice(["unknownField", "__proto__", "$ref", "\u0000", "x" * 300])] = hostile_value(rng)
            elif kind == "deep" and path and isinstance(parent, (dict, list)):
                parent[path[-1]] = deep(rng.choice([10, 100, 400]))
            elif kind == "drop-item" and isinstance(node, list) and node:
                node.pop(rng.randrange(len(node)))
            elif kind == "long" and isinstance(node, str) and path:
                parent[path[-1]] = node * rng.choice([2, 50, 2000])
        except Exception:  # noqa: BLE001  the fuzzer itself must not hide anything
            fail(stats, f"{name} mutation {kind}", traceback.format_exc(limit=2))
            continue
        stats.tried += 1
        try:
            errs = list(v.iter_errors(m))
        except RecursionError:
            fail(stats, f"{name} {kind}", "validator hit the recursion limit")
            continue
        except Exception as e:  # noqa: BLE001
            fail(stats, f"{name} {kind}", f"validator crashed: {type(e).__name__}: {e}")
            continue
        if errs:
            stats.rejected += 1
        else:
            stats.valid += 1
        if must:
            stats.must_reject += 1
            if not errs:
                fail(stats, f"{name}", f"accepted although {must}")
        # The reference Valve on valid messages.
        if not errs and target == "envelope.schema.json" and isinstance(m.get("data"), dict):
            for clearance in ("public", "internal", "private"):
                if clearance == "public" and m["type"] in ("heart.proposal", "heart.trial", "heart.agent", "heart.drift", "heart.learning", "heart.decommission"):
                    continue
                try:
                    view = filter_message(m, clearance)
                except Exception as e:  # noqa: BLE001
                    fail(stats, f"{name} valve@{clearance}", f"filter_message crashed: {type(e).__name__}: {e} (mutation {kind} at {path})")
                    break
                stats.valve += 1
                verrs = list(v.iter_errors(view))
                if verrs:
                    fail(stats, f"{name} valve@{clearance}", f"view not valid: {verrs[0].message[:200]} (mutation {kind} at {path})")


def main():
    rng = random.Random(SEED)
    stats = Stats()
    files = sorted(EXAMPLES.glob("*.json"))
    for f in files:
        doc = json.loads(f.read_text())
        target = (f.stem if f.stem in PLAIN else "envelope") + ".schema.json"
        run_example(f.name, target, doc, rng, stats)
    for f in sorted((EXAMPLES / "custom").glob("*.json")):
        run_example("custom/" + f.name, "custom-definition.schema.json", json.loads(f.read_text()), rng, stats)
    print(f"fuzz: {stats.tried} mutated documents ({CASES} per example, seed {SEED}): {stats.valid} valid, "
          f"{stats.rejected} rejected, {stats.must_reject} had to be rejected; {stats.valve} Valve views checked")
    for line in stats.failures:
        print("FAIL", line)
    return 1 if stats.failures else 0


if __name__ == "__main__":
    sys.exit(main())
