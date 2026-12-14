#!/usr/bin/env python3
"""Print who may start each capability of a HEART Card: its `callers`.

    curl -s -H "Authorization: Bearer $OWNER" http://127.0.0.1:43278/.well-known/heart-card.json | python3 callers.py

`callers` lists the initiator kinds that may start a capability: human, peer, ai, rule. When a capability does not
say, the default is human only (Part 3), so it stays closed to assistants until its maker opens it.
The Card shows capabilities only to callers allowed to use them, so send the owner key. Standard library only.
"""
import json, sys

card = json.load(sys.stdin)
caps = card.get("data", {}).get("capabilities")
if not caps:
    sys.exit("No capabilities in this Card: send the owner key (the anonymous Card hides them)")
for c in caps:
    callers = c.get("callers", ["human"])          # the standard's default when a capability does not say
    print("%-19s callers %-6s risk %-6s physical %s" % (c["name"], ",".join(callers), c["risk"],
                                                          json.dumps(c.get("physical", False))))
