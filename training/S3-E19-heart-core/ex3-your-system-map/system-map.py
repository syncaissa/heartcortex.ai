#!/usr/bin/env python3
"""Build a small System Map for your running HEART from its Card, then resolve one request against it.

Usage:  python3 system-map.py "Is it working?"
        python3 system-map.py --custom DEFINITION.json "How full is the tank?"
        HEART_URL=http://127.0.0.1:43279 python3 system-map.py "..."   (if your HEART uses another port)

The API Index lists what ANY HEART can do (every standard operation). A Core's System Map is what THIS system can
do: the Core Standard (Section 4.2) builds it from the system's own Card, card.modules, custom definitions,
properties and components. This script does the first part of that, from the Card only:
  - it keeps the index operations of the Card's Feature Set and of every Feature Set below it
    (basic < connected < full), and of every module the Card lists (module "lifecycle" -> "module-lifecycle");
  - it adds each custom definition given with --custom, understood from its own title and description.
Then it ranks the request against the map with the standard's no-model ranking (tools/recall_check.py) and the
reference Core's threshold (0.25) and margin (0.02). It is a look at the idea, not a HEART Core: it never calls
anything. Standard library only.
"""
import importlib.util, json, os, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SPEC = os.path.join(REPO, "specification_heartcortex", "Version1")
HEART_URL = os.environ.get("HEART_URL", "http://127.0.0.1:43278")
THRESHOLD, MARGIN = 0.25, 0.02
BELOW = {"basic": ["basic"], "connected": ["basic", "connected"], "full": ["basic", "connected", "full"]}

args, customs = sys.argv[1:], []
while len(args) >= 2 and args[0] == "--custom":
    customs.append(args[1])
    args = args[2:]
if not args:
    sys.exit('Usage: python3 system-map.py [--custom DEFINITION.json] "Is it working?"')
text = " ".join(args)

# The standard's ranking tool, loaded from the repository (without leaving a .pyc there).
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("recall_check", os.path.join(SPEC, "tools", "recall_check.py"))
recall = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recall)

with open(os.path.join(SPEC, "core", "api-index-1.0.json")) as f:
    index = {op["id"]: op for op in json.load(f)["operations"]}

# 1. Ask the HEART who it is: its Card says its Feature Set and its modules.
with urllib.request.urlopen(HEART_URL + "/.well-known/heart-card.json", timeout=5) as r:
    card = json.load(r)["data"]
feature_set, modules = card.get("featureSet", "basic"), card.get("modules", [])
keep = set(BELOW.get(feature_set, ["basic"])) | {"module-" + m for m in modules}

# 2. Filter the index down to what this system offers (never the brain's Proposal), then add its own definitions.
ops = [op for op in index.values() if op["featureSet"] in keep and op["id"] not in recall.NOT_SERVED]
entries = [(op["id"], [op["summary"]] + op["phrases"]) for op in ops]
for path in customs:
    with open(path) as f:
        d = json.load(f)
    entries.append((d["name"], [d.get("title", ""), d["description"]]))
extra = f" + {len(customs)} custom" if customs else ""
print(f"Card: featureSet {feature_set}, modules {json.dumps(modules)}")
print(f"System Map: {len(ops)} of {len(index)} standard operations{extra}")

# 3. Resolve the request against the map, with the reference Core's two rules.
ranked = recall.rank(text, entries) + [(0.0, "")]
(best_score, best), (runner_score, _) = ranked[0], ranked[1]
if best_score < THRESHOLD:
    print(f'"{text}": nothing on this map matches -> not understood')
    whole = recall.rank(text, recall.load_entries())[0]
    if whole[0] >= THRESHOLD and whole[1] in index:
        print(f"  (the API Index knows {whole[1]}, of {index[whole[1]]['featureSet']}: not on this map)")
elif best_score - runner_score <= MARGIN:
    print(f'"{text}": a tie at {best_score:.2f} -> the person is asked what they mean')
elif best in index:
    op = index[best]
    print(f'"{text}" -> {best} {best_score:.2f}: {op["method"]} {op["path"]}, risk {op["risk"]}')
else:
    print(f'"{text}" -> {best} {best_score:.2f}: the product\'s own definition')
