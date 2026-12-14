#!/usr/bin/env python3
"""Walk an agent's Plan as a HEART Agents 1.1 system does at submission: the pump station of episode S6-E53.

    python3 plan_walk.py plan-1.json            # judge a plan against station.json
    python3 plan_walk.py plan-2.json --approve  # ... and, if it passes, record a person's plan approval
    python3 plan_walk.py plan-2-v2.json         # a changed plan: does the earlier approval still cover it?

A TEACHING AID, not the standard's code: the reference Core has no `agents` module yet (HC 16 is specified, not
built). It follows these clauses of specification_heartcortex/Version1/HEART-Agents-1.1.md:
  HC 16.4.1(5)   walk the fixed steps in order on the predicted state; an open step affects its signals "with no value"
  HC 16.4.1(6)(a) a signal affected with no value makes every check on it hold (the cautious reading)
  HC 16.4.2(3)   the fixed steps' changes, added to the rolling window, must stay inside each cumulative limit
  HC 16.5.1(1)   a destructive or physical step, or more than maxStepsWithoutPlanApproval changing steps: approval: plan
  Section 5.2    the plan digest: SHA-256 over the RFC 8785 JSON of the plan, each fixed step by its Action digest
  HC 16.5.4(1), (2)  any change is a new version with a new digest; no approval carries over
The station (its signals as read now, its targets and its agent declarations) is in station.json, next to this file.
The "approval" it records in approved.json is only a note of the digest a person approved: a real one is a passkey
or phone confirmation over the plan Action's digest (HC 16.5.1(4)). Standard library only; writes only approved.json.
"""
import hashlib, json, os, sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
STATION = json.load(open(os.path.join(HERE, "station.json"), encoding="utf-8"))
APPROVED = "approved.json"  # in the folder you run it from


def jcs(v):
    """RFC 8785 canonical JSON for what plans hold here: objects, arrays, strings, integers, booleans and null.
    Keys are sorted, no spaces. (Non-integer numbers need RFC 8785's number form, so they are refused.)"""
    if isinstance(v, float):
        raise SystemExit("plan_walk.py: use whole numbers in plans (RFC 8785 number form not implemented here)")
    if isinstance(v, dict):
        return "{" + ",".join(json.dumps(k, ensure_ascii=False) + ":" + jcs(v[k]) for k in sorted(v)) + "}"
    if isinstance(v, list):
        return "[" + ",".join(jcs(x) for x in v) + "]"
    return json.dumps(v, ensure_ascii=False)


def sha256(obj):
    return hashlib.sha256(jcs(obj).encode("utf-8")).hexdigest()


def prop(target):
    """'property:pump.setpoint' -> the property's declaration in station.json."""
    if not target.startswith("property:") or target[9:] not in STATION["properties"]:
        raise SystemExit(f"403 capability-not-allowed: {target} is not a target of this station")
    return target[9:], STATION["properties"][target[9:]]


def holds(check, state):
    """One check of an invariant. A signal set to None ("no value") makes the check hold: HC 16.4.1(6)(a)."""
    v = state.get(check["signal"])
    if v is None:
        return True
    return {"<": v < check["value"], "<=": v <= check["value"], ">": v > check["value"],
            ">=": v >= check["value"], "==": v == check["value"], "!=": v != check["value"]}[check["op"]]


def show(state):
    """The predicted state, short: 'open=1 silenced=0 setpoint=55' (the last part of each signal's name)."""
    return " ".join(f"{k.split('.')[-1]}={'any' if v is None else v}" for k, v in state.items())


plan = json.load(open(sys.argv[1], encoding="utf-8"))
agents = STATION["agents"]
steps = plan["steps"]
fixed = [s for s in steps if "actionId" in s]
print(f"plan {plan['id'][:8]}… version {plan['version']}: {len(steps)} steps "
      f"({len(fixed)} fixed, {len(steps) - len(fixed)} open), approval: {plan['approval']}")

# 1. The invariant walk (HC 16.4.1(5)): start from the values the system reads now, never from what the agent says.
state = {s: STATION["read"][s] for s in ("outlet.open", "alarm.silenced", "pump.setpoint")}
rises = {}  # target -> the total rise of its value the fixed steps would make (for HC 16.4.2(3))
print(f"  now                          {show(state)}")
for s in steps:
    name, decl = prop(s["target"])
    mark = "physical" if decl["physical"] else decl["risk"]
    if "actionId" in s:
        new = s["arguments"]["value"]
        rises[s["target"]] = rises.get(s["target"], 0) + max(0, new - state[name])
        state[name] = new
        what = f"{name.split('.')[-1]} = {new}"
    else:
        state[name] = None  # an open step: its value is learned later, so it counts as "any value"
        what = f"{name.split('.')[-1]} open"
    print(f"  step {s['index']} {what:13} {mark:8} -> {show(state)}")
    for inv in agents["invariants"]:
        if all(holds(c, state) for c in inv["forbid"]):
            print(f"409 invariant-failed: step {s['index']} reaches invariant \"{inv['id']}\"")
            print(f"  ({inv['description']})")
            print("  refused at submission: no person is asked about a plan that could never run")
            sys.exit(1)
print("  walk passes: no invariant is reached")

# 2. Cumulative limits (HC 16.4.2(3)): what the fixed steps add to the changes already made in the window.
for lim in agents["cumulative"]:
    total = STATION["window"].get(lim["target"], 0) + rises.get(lim["target"], 0)
    print(f"  limit {lim['target']}: rise {total} of {lim['maxRise']} in {lim['windowSec']} s")
    if total > lim["maxRise"]:
        print(f"422 out-of-range: the fixed steps would take {lim['target']} past its cumulative limit")
        sys.exit(1)

# 3. Does the plan need a person as a whole (HC 16.5.1(1))?
changing = [s for s in steps if prop(s["target"])[1]["risk"] != "read"]
heavy = [s["index"] for s in steps if prop(s["target"])[1]["physical"] or prop(s["target"])[1]["risk"] == "destructive"]
need = bool(heavy) or len(changing) > agents["limits"]["maxStepsWithoutPlanApproval"]
if need and plan["approval"] != "plan":
    print("409 plan-required: this plan must be submitted with approval: plan")
    sys.exit(1)
if need:
    print(f"  needs a plan approval: physical steps {', '.join(map(str, heavy))}")

# 4. The plan digest (Section 5.2): each fixed step by the digest its own Action will have (Part 6, HC 6.3.6(1)).
def step_entry(s):
    name, decl = prop(s["target"])
    if "actionId" in s:
        action = {"system": STATION["system"], "id": s["actionId"], "operation": f"PUT /heart/v1/properties/{name}",
                  "arguments": s["arguments"], "physical": decl["physical"]}
        return {"index": s["index"], "digest": sha256(action)}
    return {"index": s["index"], "open": {"target": s["target"], "bounds": s.get("bounds", {}),
                                          "risk": decl["risk"], "physical": decl["physical"]}}


digest = sha256({"system": STATION["system"], "plan": plan["id"], "version": plan["version"], "agent": plan["agent"],
                 "onBehalfOf": plan["onBehalfOf"], "goal": plan["goal"], "steps": [step_entry(s) for s in steps],
                 "endState": plan.get("endState", []), "budget": plan.get("budget", {}), "expiresAt": plan["expiresAt"]})
print(f"  plan digest {digest}")

# 5. An approval stands only for the exact plan, version and digest a person approved (HC 16.5.4(1), (2)).
if os.path.exists(APPROVED):
    a = json.load(open(APPROVED, encoding="utf-8"))
    if (a["plan"], a["version"], a["digest"]) == (plan["id"], plan["version"], digest):
        print(f"approved: fixed steps may carry the plan proof; physical ones still ask (planPhysical is off)")
        sys.exit(0)
    if a["plan"] == plan["id"]:
        print(f"  the approval was for version {a['version']}, digest {a['digest'][:16]}…")
        print(f"  version {a['version']} is superseded and its approval is void: nothing carries over")
if not need:
    print("no plan approval needed: each step goes through the gate as it comes")
elif "--approve" in sys.argv:
    json.dump({"plan": plan["id"], "version": plan["version"], "digest": digest}, open(APPROVED, "w"), indent=1)
    print(f"plan Action approved by the owner (passkey over its digest): noted in {APPROVED}")
else:
    print("plan Action awaiting-approval: a person approves it with a passkey or phone, over its digest")
