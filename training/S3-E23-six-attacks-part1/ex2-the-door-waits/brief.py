#!/usr/bin/env python3
"""Read one HEART reply from stdin and print the few lines that matter, instead of the whole envelope.

  curl -s ... | python3 brief.py        an Action: its status and why; a refusal: its code and detail;
                                        a control record: the autonomy ceiling; a list: one line per item
  curl -s ... | python3 brief.py --id   only the Action's ID (the newest one, for a list)
Standard library only.
"""
import json, sys

msg = json.load(sys.stdin)
only_id = "--id" in sys.argv[1:]


def action_line(a):
    what = a.get("capability") or a.get("operation")
    line = f"{a['status']:<18} {what} {json.dumps(a.get('arguments', {}))}"
    if a.get("decision"):
        line += f"  ({a['decision']['decision']} by {a['decision'].get('by', '?')})"
    return line


if "items" in msg:                                   # a list of Actions or rules, newest first
    items = [i.get("data", i) for i in msg["items"]]
    if only_id:
        print(items[0]["id"])
    else:
        for i in items:
            if "initiator" in i:                     # an Action
                print(action_line(i))
            else:                                    # a Playbook (rule): who made it, who adopted it
                print(f"{i.get('status', ''):<18} {i.get('id')}  origin {i.get('origin')}, adopted by "
                      f"{i.get('adoptedBy')}, adopted as physical: {i.get('adoptedPhysical')}")
elif "code" in msg and "detail" in msg:              # a refusal (application/problem+json)
    print(f"{msg['status']} {msg['code']}: {msg['detail']}")
elif msg.get("type") == "heart.action":
    a = msg["data"]
    print(a["id"] if only_id else action_line(a))
    if not only_id and a.get("explanation") and a["status"] == "awaiting-approval":
        print(f"  {a['explanation']}")
elif msg.get("type") == "heart.control":
    c = msg["data"]
    print(f"ceiling (max) {c['max']} · current level {c['current']} · mode {c['mode']}"
          + (f" · stopped: {c['reason']}" if c.get("stoppedAt") else ""))
else:
    print(json.dumps(msg, indent=1))
