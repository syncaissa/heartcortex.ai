#!/usr/bin/env python3
"""Builds data files and test vectors for HEART Core implementations.

Outputs, under core/:
  privacy-table-1.0.json     field privacy levels, flattened from the schemas
  conformance/valve.json     expected Valve output per message and clearance
  conformance/gate.json      expected gate decision for every combination
  conformance/recall.json    expected ranking for every understanding case

The vectors come from the Python tools, so an implementation in another
language is tested against an independent one.
"""
import importlib.util, json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
src = (ROOT / "tools" / "validate.py").read_text()
ns = {"__file__": str(ROOT / "tools" / "validate.py")}
exec(compile(src[: src.index("# 1. schemas")], "validate", "exec"), ns)
docs, BASE, resolve, filter_message = ns["docs"], ns["BASE"], ns["resolve"], ns["filter_message"]
spec = importlib.util.spec_from_file_location("recall", ROOT / "tools" / "recall_check.py")
recall = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recall)


def node(schema, base):
    schema, base = resolve(schema, base)
    out = {}
    if "x-heart-privacy" in schema:
        out["level"] = schema["x-heart-privacy"]
    if "properties" in schema:
        out["props"] = {k: node(v, base) for k, v in schema["properties"].items()}
    if isinstance(schema.get("items"), dict):
        items = node(schema["items"], base)
        if items:
            out["items"] = items
    return out


types = docs[BASE + "common.schema.json"]["$defs"]["messageType"]["anyOf"][0]["enum"]
table = {}
for t in types:
    url = BASE + t.split(".")[1] + ".schema.json"
    table[t] = node(docs[url], url)

examples = sorted((ROOT / "examples").glob("*.json"))
valve = []
for f in examples:
    msg = json.loads(f.read_text())
    if "specversion" not in msg:
        continue
    for clearance in ("public", "internal", "private"):
        valve.append({"name": f"{f.stem}@{clearance}", "clearance": clearance, "input": msg,
                      "expected": filter_message(msg, clearance)})

# The gate (Part 6, Section 2.3), after the autonomy mode (Core Standard, Section 7.4):
#   mode observe: non-read Actions from rule, ai and peer are refused (409 autonomy-stopped)
#   mode suggest: non-read Actions from rule, ai and peer always ask a person
#   mode act: the gate table; an ai Action may use the allowlist only at level 5
# `allowlist` is the initiators of an entry that names the target with every
# changed argument inside its envelope, or null when no entry matches. An entry
# for `human` is a human envelope: it lists `human` alone.
gate = []
MODES = (("observe", 2), ("suggest", 3), ("act", 4), ("act", 5))
ALLOW = (None, ["rule"], ["ai"], ["peer"], ["rule", "ai", "peer"], ["human"])
# hazardous (API Standard 6.3 rule 6): never automatic (rule: "never", 403), always physical;
# a person's own arms with proof of presence (then fires); ai and peer ask a person, who arms it.
for risk in ("read", "write", "destructive", "hazardous"):
    for physical in (False, True):
        for kind in ("rule", "ai", "peer", "human"):
            for allow in ALLOW:
                for mode, level in MODES:
                    r = "destructive" if physical and kind in ("ai", "peer") else risk
                    listed = allow is not None and kind in allow and (kind != "ai" or level == 5)
                    if risk == "hazardous":
                        r = "hazardous"
                    if r == "read":
                        d = "run"
                    elif r == "hazardous" and kind == "rule":
                        d = "never"
                    elif r == "hazardous" and kind == "human":
                        d = "run-confirmed"
                    elif kind == "human":
                        # A person's destructive or physical action needs proof of presence,
                        # except a physical write inside the owner's human envelope (API Standard 6.3).
                        d = "run" if r == "write" and (not physical or listed) else "run-confirmed"
                    elif mode == "observe":
                        d = "refused"
                    elif mode == "suggest":
                        d = "approval"
                    elif r == "write":
                        d = "run" if listed else "approval"
                    else:
                        d = "approval"
                    gate.append({"risk": risk, "physical": physical, "kind": kind, "allowlist": allow,
                                 "mode": mode, "level": level, "expected": d})

entries = recall.load_entries()
cases = json.loads((ROOT / "core" / "understanding-cases.json").read_text())["cases"]
rec = [{"text": c["text"], "target": c["target"],
        "ranked": [n for s, n in recall.rank(c["text"], entries)[:8] if s > 0],
        "bestScore": recall.rank(c["text"], entries)[0][0]} for c in cases]

out = ROOT / "core" / "conformance"
out.mkdir(exist_ok=True)
(ROOT / "core" / "privacy-table-1.0.json").write_text(json.dumps(table, separators=(",", ":")) + "\n")
(out / "valve.json").write_text(json.dumps(valve, separators=(",", ":")) + "\n")
(out / "gate.json").write_text(json.dumps(gate, indent=0) + "\n")
(out / "recall.json").write_text(json.dumps(rec, indent=0) + "\n")
print(f"{len(table)} message types, {len(valve)} valve, {len(gate)} gate, {len(rec)} recall vectors")
