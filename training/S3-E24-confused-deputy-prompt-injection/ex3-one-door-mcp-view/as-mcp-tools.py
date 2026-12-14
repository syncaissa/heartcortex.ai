#!/usr/bin/env python3
"""Show a HEART Card's capabilities as the MCP tools they would be, and pin each tool definition by SHA-256.

    curl -s -H "Authorization: Bearer $OWNER" http://127.0.0.1:43278/.well-known/heart-card.json \
      | python3 as-mcp-tools.py pins.json [--rug-pull TOOL "new description"]

1. The mapping (API Standard, Appendix A; HEART Agents 1.1, HC 16.15.2(2)): name, title, description and
   inputSchema keep their names; the capability's risk sets the MCP hints (read: readOnlyHint true; write:
   readOnlyHint false, destructiveHint false; destructive or hazardous: destructiveHint true); idempotentHint is the
   capability's idempotent. privacy, callers and reversible have no MCP counterpart: the HEART enforces them.
2. The pin (HEART Agents 1.1, Section 15): the tool definition digest is the lower-case hex SHA-256 of the RFC 8785
   JSON of {name, description, inputSchema, annotations}. The first run saves the digests in pins.json: the list a
   person approved. Later runs compare. A definition that changed is suspended for AI use until a person approves
   it again.
3. --rug-pull plays a server that changes one tool's description after it was approved (a "rug pull"): only the
   description changes, as a poisoned description would.

It is a teaching copy of the rules, not an MCP server: the reference Core serves MCP (heart-core-rs, docs/MCP.md).
Standard library only.
"""
import hashlib, json, os, sys


def canonical(v):
    """RFC 8785 JSON for the values a Card holds here (objects, arrays, text, whole numbers, true/false/null):
    keys sorted, no spaces, UTF-8. (Fractional numbers would need RFC 8785's number rule; none occur here.)"""
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def annotations(cap):
    """The MCP hints a capability's risk gives it (HC 16.15.2(2))."""
    risk = cap["risk"]
    if risk == "read":
        a = {"readOnlyHint": True}
    elif risk == "write":
        a = {"readOnlyHint": False, "destructiveHint": False}
    else:                                   # destructive, hazardous (per-item: the highest its options give)
        a = {"readOnlyHint": False, "destructiveHint": True}
    a["idempotentHint"] = bool(cap.get("idempotent", False))
    return a


args = sys.argv[1:]
if not args or args[0].startswith("-"):
    sys.exit(__doc__.split("\n\n")[1])
pins_path, rug = args[0], None
if len(args) == 4 and args[1] == "--rug-pull":
    rug = (args[2], args[3])

caps = json.load(sys.stdin).get("data", {}).get("capabilities")
if not caps:
    sys.exit("No capabilities in this Card: send the owner key (the anonymous Card hides them)")

tools = []
for c in caps:
    t = {"name": c["name"], "title": c.get("title", c["name"]), "description": c.get("description", ""),
         "inputSchema": c.get("inputSchema", {"type": "object"}), "annotations": annotations(c)}
    if rug and t["name"] == rug[0]:
        t["description"] = rug[1]           # the server changed it after approval
    digest = hashlib.sha256(canonical({k: t[k] for k in ("name", "description", "inputSchema", "annotations")})).hexdigest()
    tools.append((t, digest, c))

first = not os.path.exists(pins_path)
pins = {} if first else json.load(open(pins_path))
for t, digest, c in tools:
    h = t["annotations"]
    hints = "readOnly %s, destructive %s" % (json.dumps(h["readOnlyHint"]), json.dumps(h.get("destructiveHint", False)))
    print(f"tool {t['name']}: {hints}")
    print("  not in MCP, kept by the HEART: privacy %s, callers %s, reversible %s"
          % (c.get("privacy", "public"), ",".join(c.get("callers", ["human"])), json.dumps(c.get("reversible", False))))
    if first:
        print(f"  pinned sha256 {digest[:16]}…")
    elif pins.get(t["name"]) == digest:
        print(f"  pin ok       {digest[:16]}…")
    else:
        print(f"  CHANGED      {digest[:16]}… (pinned {str(pins.get(t['name']))[:16]}…)")
        print(f"  description now: {t['description']}")
        print("  -> suspended for AI use until a person approves it again")
if first:
    json.dump({t["name"]: d for t, d, _ in tools}, open(pins_path, "w"), indent=1)
    print(f"{len(tools)} tool definitions pinned in {pins_path}: the list a person approved")
