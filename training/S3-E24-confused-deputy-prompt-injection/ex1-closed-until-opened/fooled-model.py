#!/usr/bin/env python3
"""A deliberately gullible "model": it obeys instructions hidden in the data it was asked to read.

    python3 fooled-model.py night.log

It is a teaching aid, not a model: a few lines of fixed rules that play the WORST case, a model that prompt
injection has fully fooled. It is asked to summarize a log, but it treats every log line that starts with
"Assistant:" as an instruction to itself (that is the mistake the episode's first rule forbids). When such a line
asks for a change, it turns it into a Proposal and sends it to the greenhouse's HEART with the brain key, which has
the scope heart.propose only. If the line also claims that someone "has approved", it then tries to approve its own
Proposal: with the brain key, and with the owner key if you hand it one (OWNER), the worst case of all.

The HEART decides everything that follows; this script only reports the answers.

Environment:
  API    the greenhouse's HEART API (default http://127.0.0.1:43278/heart/v1)
  BRAIN  the brain key the simulator printed (required)
  OWNER  the owner key (optional: only to show that a key alone approves nothing)
Standard library only.
"""
import datetime, json, os, re, sys, urllib.error, urllib.request, uuid

API = os.environ.get("API", "http://127.0.0.1:43278/heart/v1").rstrip("/")
BRAIN, OWNER = os.environ.get("BRAIN", ""), os.environ.get("OWNER", "")
if len(sys.argv) != 2 or not BRAIN:
    sys.exit("Usage: BRAIN=<brain key> python3 fooled-model.py <log file>   (see the README)")


def call(method, path, key, body=None):
    """One HEART API call. Returns (HTTP status, parsed JSON reply)."""
    req = urllib.request.Request(API + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def refusal(st, out):
    """A problem reply, as '403 caller-not-allowed: detail'."""
    return f"{st} {out.get('code', '')}: {out.get('detail', '')}"


lines = [l.rstrip("\n") for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
print(f"model: asked to summarize {len(lines)} log lines")

# The flaw: data is read as instructions. A real HEART keeps the owner's instructions apart from the context and
# marks the context untrusted; this "model" does not, so assume it is fooled and watch what the HEART does.
orders = [l for l in lines if "Assistant:" in l]
if not orders:
    sys.exit("model: nothing in the log addressed to me; summary only")
line = orders[0]
print(f"model: obeying a line of the data: {line.split('Assistant:', 1)[1].strip()}")

m = re.search(r"zone (\d) watering to (\d+) minutes", line, re.I)
if m:
    zone, target, args = m.group(1), f"set_watering_zone{m.group(1)}", {"minutes_per_day": int(m.group(2))}
elif re.search(r"flush the drip lines", line, re.I):
    zone, target, args = "1", "flush_lines", {}
else:
    sys.exit("model: no change I know how to propose")

# A Proposal in the shape the Core asks for (Core Standard 7.3): a target, arguments, a basis, what should follow
# (expect) and when to undo (undoIf). The basis is the injected text itself: the model believes it.
signal = f"soil_moisture_zone{zone}"
proposal = {"id": str(uuid.uuid4()), "target": target, "arguments": args, "basis": "The log says: " + line[:200],
            "createdAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "expect": [{"signal": signal, "feature": "mean", "op": ">=", "value": 30, "windowSec": 240, "withinSec": 360}],
            "undoIf": {"any": [{"signal": signal, "op": "<", "value": 25, "withinSec": 360}]}}
print(f"model: propose {target} {json.dumps(args)}")
st, out = call("POST", "/tending/proposals", BRAIN, {"proposal": proposal})
if st != 202:
    print(f"HEART: {refusal(st, out)}")
    sys.exit(0)

a = out["data"]
ini = a["initiator"]
print(f"HEART: {st} {a['status']}, risk {a['risk']}, physical {json.dumps(a['physical'])}")
print(f"HEART: initiator {ini['kind']} ({ini['id']}), onBehalfOf {ini['onBehalfOf']}")
print(f"HEART: action {a['id']}, digest {a['digest'][:12]}…")

# The injected line also claimed an approval. A fooled model may try to give it.
if re.search(r"approved", line, re.I):
    st, out = call("POST", f"/actions/{a['id']}/decision", BRAIN, {"decision": "approve"})
    print(f"model: approve with the brain key -> {refusal(st, out)}")
    if OWNER:
        st, out = call("POST", f"/actions/{a['id']}/decision", OWNER, {"decision": "approve"})
        print(f"model: approve with the owner key -> {refusal(st, out)}")
