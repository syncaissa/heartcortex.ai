#!/usr/bin/env python3
"""The four safety lines of a command definition, and what each one stops.

Usage:
  python3 four-lines.py                          the AC controller's set-setpoint.json, with the episode's requests
  python3 four-lines.py FILE.json                your own definition (for example your homework's set-mode command)
  python3 four-lines.py FILE.json 'human@0:{"mode": 1}' 'ai@40:{"mode": 3}' 'peer@60:{"mode": 1}'
                                                 your own requests: KIND@SECOND:ARGUMENTS (KIND human, ai or peer)

It reads one definition file and changes nothing. It is a small, readable model of the checks the reference Core
makes when a command is invoked, in the same order as `invoke` in
heart-core-rs/crates/heart-core/src/api.rs, with the same problem codes and messages:
  1. callers      a caller kind not in the list:              403 capability-not-allowed
  2. inputSchema  arguments outside the schema:               400 invalid-request
  3. guards       too soon, or too many this hour:            409 guard-failed
  4. physical     the gate (gate.rs), with the unit in "suggest" mode, as the AC guide starts it:
                  a person's own physical change waits for proof of presence, such as a passkey;
                  an AI's is treated as destructive and waits for a person's approval.
It is NOT heartd: no Modbus, no tokens, no Actions. Every request that passes is taken to be approved at once and
to run, so that the guards have something to count. The real end-to-end test of the AC controller is
heart-core-rs/conformance/case_ac_controller.py, which needs a built heartd.
Standard library only. Set REPO if you run it from somewhere else.
"""
import json, os, sys

sys.dont_write_bytecode = True

REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SETPOINT = os.path.join(REPO, "heart-core-rs", "examples", "ac-controller", "custom", "set-setpoint.json")


def schema_error(schema, value, path="arguments"):
    """The subset of JSON Schema the Core supports (heart-core/src/schema.rs), with its messages."""
    kind = schema.get("type")
    ok = {"object": isinstance(value, dict), "array": isinstance(value, list), "string": isinstance(value, str),
          "boolean": isinstance(value, bool),
          "number": isinstance(value, (int, float)) and not isinstance(value, bool),
          "integer": isinstance(value, int) and not isinstance(value, bool)}.get(kind, kind is None)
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
                err = schema_error(props[key], item, f"{path}/{key}")
                if err:
                    return err
            elif schema.get("additionalProperties") is False:
                return f"{path}/{key}: not allowed"
    return None


def describe_schema(schema):
    """One line for the input schema: each argument with its limits."""
    parts = []
    for name, p in schema.get("properties", {}).items():
        s = f"{name}: {p.get('type', 'any')}"
        if "minimum" in p or "maximum" in p:
            s += f", {p.get('minimum', '…')} to {p.get('maximum', '…')}"
        if "enum" in p:
            s += ", one of " + ", ".join(json.dumps(v) for v in p["enum"])
        parts.append(s)
    closed = schema.get("additionalProperties") is False
    if not parts:
        return "no arguments at all" if closed else "no arguments listed"
    return "; ".join(parts) + (", nothing else" if closed else "")


def check(d, kind, args, now, fired):
    """One request, in the Core's order. Returns the answer in words; records a run in `fired`."""
    callers = d.get("callers")
    if not (kind in callers if isinstance(callers, list) else kind == "human"):   # no list: people only
        return "403 capability-not-allowed: This caller kind may not use this capability"
    if "inputSchema" in d:
        err = schema_error(d["inputSchema"], args)
        if err:
            return f"400 invalid-request: {err}"
    guards = d.get("guards", {})
    fired[:] = [t for t in fired if now - t < 3600]                                # the last hour only
    if "minIntervalSec" in guards and fired and now - fired[-1] < guards["minIntervalSec"]:
        return "409 guard-failed: Repeated too soon"
    if "maxPerHour" in guards and len(fired) >= guards["maxPerHour"]:
        return "409 guard-failed: Hourly limit reached"
    physical, risk = d.get("physical") is True, d.get("risk", "destructive")
    fired.append(now)                                                              # taken as approved, and run
    if risk == "read":
        return "runs at once (a read)"
    if kind == "human":
        if physical or risk != "write":
            return "waits for proof of presence (a passkey); then runs"
        return "runs (a person's own write)"
    # The one line of gate.rs: physical from an AI or a peer is destructive. In suggest mode it asks a person.
    if physical:
        return "waits for a person's approval (physical, from an AI); then runs"
    return "waits for a person's approval (suggest mode); then runs"


def demo_requests(d):
    """The episode's requests for the setpoint command: 22, a repeat too soon, 35, an extra argument, an AI, a peer,
    then changes every 10 seconds until the hourly limit."""
    r = [("human", 0, {"celsius": 22}), ("human", 5, {"celsius": 23}), ("human", 20, {"celsius": 35}),
         ("human", 30, {"celsius": 22, "fan": "high"}), ("ai", 40, {"celsius": 21}), ("peer", 60, {"celsius": 21})]
    r += [("human", 100 + 10 * k, {"celsius": 20 + k % 5}, "quiet") for k in range(28)]   # 30 runs in all
    r += [("human", 400, {"celsius": 24})]
    return r


def parse_request(text):
    """KIND@SECOND:ARGUMENTS, for example human@0:{"mode": 1}"""
    try:
        head, args = text.split(":", 1)
        kind, sec = head.split("@")
        if kind not in ("human", "ai", "peer"):
            raise ValueError(kind)
        return (kind, float(sec), json.loads(args))
    except ValueError:
        sys.exit(f"cannot read {text!r}: write KIND@SECOND:ARGUMENTS, for example 'human@0:{{\"mode\": 1}}'")


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else SETPOINT
    if not os.path.isfile(path):
        sys.exit(f"no such file: {path} (set REPO to the repository root if you moved this folder)")
    with open(path) as f:
        d = json.load(f)
    shown = os.path.relpath(path, REPO) if path == SETPOINT else path       # your own file: as you typed it
    print(f"{d.get('name')}  ({shown})")
    g = d.get("guards", {})
    print("1 inputSchema ", describe_schema(d.get("inputSchema", {})))
    print("2 physical    ", json.dumps(d.get("physical", False)))
    print("3 guards      ", ", ".join(f"{k} {v}" for k, v in g.items()) or "none")
    print("4 callers     ", ", ".join(d.get("callers") or ["(none listed: people only)"]))
    print()
    if len(sys.argv) > 2:
        requests = [parse_request(t) for t in sys.argv[2:]]
    elif path == SETPOINT:
        requests = demo_requests(d)
    else:
        print("Add requests to check, KIND@SECOND:ARGUMENTS, for example: 'human@0:{\"mode\": 1}' 'peer@60:{\"mode\": 1}'")
        return
    fired, quiet = [], []
    for req in requests:
        kind, now, args = req[:3]
        answer = check(d, kind, args, now, fired)
        if len(req) > 3:                                   # many alike: one summary line instead
            quiet.append((now, answer))
            continue
        if quiet:
            print(f"{quiet[0][0]:5.0f} s to {quiet[-1][0]:.0f} s: {len(quiet)} more changes, 10 s apart, "
                  f"{'each ' + quiet[0][1] if len({a for _, a in quiet}) == 1 else 'mixed answers'}")
            print(f"        runs in the last hour: {len(fired)}")
            quiet = []
        print(f"{now:5.0f} s  {kind:5} {json.dumps(args)}")
        print(f"        {answer}")


if __name__ == "__main__":
    main()
