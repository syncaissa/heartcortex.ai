#!/usr/bin/env python3
"""A pump station's agent registry, by the lineage, lease and stop rules of HEART Agents 1.1 (episode S6-E53).

    python3 agents.py start <definition> [--parent ID] [--scopes a,b] [--autonomy N] [--lease SEC]
    python3 agents.py list
    python3 agents.py stop <ID>        # the agent stop: risk read, no proof, the whole tree
    python3 agents.py cut              # the owner cuts the station's model
    python3 agents.py lift             # ... and lifts the cut
    python3 agents.py reset            # forget everything (deletes tree.json)

A TEACHING AID, not the standard's code: the reference Core has no `agents` module yet (HC 16 is specified, not
built). It follows these clauses of specification_heartcortex/Version1/HEART-Agents-1.1.md:
  HC 16.2.3(1), (2)  a root starts only from a person (here: the owner); a child only from its live parent,
                     for a definition its parent's definition lists in `children`
  HC 16.2.3(3)(a)    a child never has more than its parent: asking for more is refused with 403 lineage-exceeded,
                     naming the field, and nothing starts (never narrowed)
  HC 16.2.3(4)       bounded trees: maxDepth (default 3) and maxLive (default 8) under one root
  HC 16.2.4(6)       the lease is the earliest of the definition's leaseSec, maxAgentLeaseSec and the parent's lease
  HC 16.6.1(1), (2)  the stop ends the instance (agent-stop) and every descendant (parent-ended), as risk read
  HC 16.6.3(1), (2)  a cut ends every agent using the cut model, with its descendants (cut); while the system is
                     wholly brainless, a new start is refused with 409 autonomy-stopped until the Lift
  HC 16.8(4)         memory never restarts a goal: after the Lift nothing resumes
Real instance IDs are UUIDs; A1, A2 ... keep the output short. The owner's agent definitions are in
definitions.json, next to this file. The registry is kept in tree.json in the folder you run it from.
Standard library only.
"""
import json, os, sys, time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
DEFS = json.load(open(os.path.join(HERE, "definitions.json"), encoding="utf-8"))
LIMITS = DEFS["limits"]
STATE = "tree.json"
CLEARANCE = ["public", "internal", "private"]  # lowest to highest


def load():
    if os.path.exists(STATE):
        return json.load(open(STATE, encoding="utf-8"))
    return {"next": 1, "brain": "leased", "agents": {}}


def save(st):
    json.dump(st, open(STATE, "w"), indent=1)


def live(st):
    return {i: a for i, a in st["agents"].items() if a["status"] != "ended"}


def descendants(st, i):
    """Every instance below i: its children, their children, and so on."""
    out = []
    for j, a in st["agents"].items():
        if a["parent"] == i:
            out += [j] + descendants(st, j)
    return out


def end(st, i, reason):
    a = st["agents"][i]
    if a["status"] != "ended":
        a.update(status="ended", endReason=reason)
        print(f"  {i} ended: {reason}")


def option(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def refuse(code, text):
    print(f"{code}: {text}")
    print("  nothing started")
    sys.exit(1)


def start(st):
    name = sys.argv[2]
    d = DEFS["definitions"].get(name) or refuse("400 invalid-request", f"no definition {name}")
    parent_id = option("--parent")
    if st["brain"] == "cut":
        refuse("409 autonomy-stopped", "the station is brainless; no agent starts until the Lift")
    now = time.time()
    # What the start asks for. A field it does not name asks for the definition's ceiling.
    ask = {"scopes": option("--scopes", ",".join(d["scopes"])).split(","),
           "clearance": d["clearance"],
           "autonomyMax": int(option("--autonomy", d["autonomyMax"])),
           "tools": d["tools"],
           "maxSteps": d["budget"]["maxSteps"]}
    # The definition's own ceiling (HC 16.2.3(3)): the owner wrote it, no start goes past it.
    over_def = [f for f in ("scopes", "tools") if not set(ask[f]) <= set(d[f])]
    over_def += ["autonomyMax"] if ask["autonomyMax"] > d["autonomyMax"] else []
    if over_def:
        refuse("403 lineage-exceeded", f"{over_def[0]}: more than definition {name} allows")
    lease = min(d["leaseSec"], LIMITS["maxAgentLeaseSec"])
    depth = 1
    if parent_id:
        p = live(st).get(parent_id) or refuse("409 agent-ended", f"{parent_id} is not a live instance")
        if name not in DEFS["definitions"][p["definition"]]["children"]:
            refuse("403 capability-not-allowed", f"{p['definition']} may not start {name}")
        # A child never has more than its parent, on every dimension (HC 16.2.3(3)(a)): refused, not narrowed.
        g = p["granted"]
        checks = [("scopes", not set(ask["scopes"]) <= set(g["scopes"])),
                  ("clearance", CLEARANCE.index(ask["clearance"]) > CLEARANCE.index(g["clearance"])),
                  ("autonomyMax", ask["autonomyMax"] > g["autonomyMax"]),
                  ("tools", not set(ask["tools"]) <= set(g["tools"])),
                  ("budget.maxSteps", ask["maxSteps"] > g["maxSteps"])]
        parent_left = int(p["leaseUntil"] - now)
        if option("--lease") and int(option("--lease")) > parent_left:
            checks.append(("lease", True))
        for field, over in checks:
            if over:
                refuse("403 lineage-exceeded", f"{field}: more than its parent {parent_id} holds")
        lease = min(lease, parent_left)  # HC 16.2.4(6): never past the parent's lease
        depth = p["depth"] + 1
        root = p["root"]
        # Bounded trees (HC 16.2.3(4)).
        if depth > LIMITS["maxDepth"]:
            refuse("403 lineage-exceeded", f"maxDepth: depth {depth} is more than {LIMITS['maxDepth']}")
        under_root = [a for a in live(st).values() if a["root"] == root]
        if len(under_root) + 1 > LIMITS["maxLive"]:
            refuse("403 lineage-exceeded", f"maxLive: {LIMITS['maxLive']} live agents under {root} already")
    if option("--lease"):
        lease = min(lease, int(option("--lease")))
    i = f"A{st['next']}"
    st["next"] += 1
    root = root if parent_id else i
    st["agents"][i] = {"definition": name, "parent": parent_id, "root": root, "depth": depth,
                       "by": "owner" if not parent_id else parent_id, "status": "running",
                       "leaseUntil": now + lease, "granted": ask}
    print(f"started {i} {name}: depth {depth}, lease {lease} s, parent {parent_id or '- (the owner asked)'}")
    print(f"  granted: {' '.join(ask['scopes'])}, autonomyMax {ask['autonomyMax']}")


def show(st):
    for i, a in st["agents"].items():
        state = a["status"] if a["status"] != "ended" else f"ended ({a['endReason']})"
        print(f"  {i:3} {'  ' * (a['depth'] - 1) + a['definition']:19} {state}")
    print(f"  live: {len(live(st))}   brain: {st['brain']}")


st = load()
cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
if cmd == "start":
    start(st)
elif cmd == "list":
    show(st)
elif cmd == "stop":
    i = sys.argv[2]
    if i not in live(st):
        print(f"409 conflict: {i} is not live")
        sys.exit(1)
    print(f"stop {i}: risk read, no approval, no proof of presence")
    end(st, i, "agent-stop")
    for j in descendants(st, i):
        end(st, j, "parent-ended")
elif cmd == "cut":
    # Every agent here consults the station's one model, so the cut covers them all; the station is brainless.
    st["brain"] = "cut"
    print("cut: the station's model is cut; every agent that uses it ends, with its descendants")
    for i in list(live(st)):
        end(st, i, "cut")
    print("  their plans: stopped; their waiting Actions: cancelled")
elif cmd == "lift":
    st["brain"] = "leased"
    print("lift: the brain is back; no agent resumes and no plan restarts")
    print("  a new instance starts only on a person's new request")
elif cmd == "reset":
    if os.path.exists(STATE):
        os.remove(STATE)
    sys.exit(0)
else:
    sys.exit(__doc__)
save(st)
