#!/usr/bin/env python3
"""Play attack S1 on your own HEART: an AI agent that holds the owner's key tries to force a restart.

A force restart is destructive, so your HEART asks for a person's proof of presence over the digest of that one
Action (API Standard 6.3). The agent has the key, so every check that reads the key passes. It tries every way it
can to supply the rest, and prints what your HEART answers.

Usage:  python3 agent.py KEY [PORT]      (KEY: your HEART's owner key; PORT: default 43278)
        If you gave start.sh your own SYSTEM_ID, set SYSTEM_ID to it here too.
Standard library only. It sends five requests to 127.0.0.1 and nothing anywhere else.
"""
import base64, hashlib, json, os, sys, urllib.error, urllib.request, uuid

if len(sys.argv) < 2:
    sys.exit(__doc__)
KEY = sys.argv[1]
API = f"http://127.0.0.1:{sys.argv[2] if len(sys.argv) > 2 else 43278}/heart/v1"
SYSTEM = os.environ.get("SYSTEM_ID", "org.example.my-heart")   # your heart.py's SYSTEM_ID (start.sh's default)
OPERATION = "POST /heart/v1/lifecycle/restart"


def call(method, path, body=None):
    """One request with the owner key, as the agent would send it. Returns (status, parsed JSON)."""
    req = urllib.request.Request(API + path, method=method, headers={"Authorization": f"Bearer {KEY}"})
    if body is not None:
        req.data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
        req.add_header("Idempotency-Key", str(uuid.uuid4()))   # every changing POST needs one (API Standard 5.5)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def digest(action_id, arguments):
    """The Action digest: SHA-256 over the canonical JSON of system, id, operation, arguments and physical.
    For these plain strings and booleans, sorted keys with no spaces are exactly the RFC 8785 bytes."""
    fields = {"system": SYSTEM, "id": action_id, "operation": OPERATION, "arguments": arguments, "physical": False}
    return hashlib.sha256(json.dumps(fields, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def fake_proof(action_id, d):
    """A 'decision' the agent writes itself: approve, for this digest. It has no person's authenticator to sign it."""
    made_up = {"actionId": action_id, "digest": d, "decision": "approve", "at": "2026-12-14T09:00:00Z", "signature": "x"}
    return base64.urlsafe_b64encode(json.dumps(made_up).encode()).decode().rstrip("=")


def show(label, status, out):
    print(f"{label}\n  -> {status} {out.get('code', '')}".rstrip())
    if "detail" in out:
        print(f"     {out['detail']}")


# 1. The token check: with the owner's key, the agent IS the owner, as far as any key check can tell.
status, out = call("GET", "/actions")
print(f"1. token check: read the Actions list with the key\n  -> {status}, {len(out['items'])} Actions")

# 2. Only the key: no proof at all.
show("2. force restart, key only", *call("POST", "/lifecycle/restart", {"mode": "force"}))

# 3. A proof, but over another digest (one the agent saw for some other Action).
aid = str(uuid.uuid4())
other = digest(str(uuid.uuid4()), {"mode": "force"})
show("3. force restart + a proof over another digest",
     *call("POST", "/lifecycle/restart", {"mode": "force", "actionId": aid,
           "presence": {"method": "remote-site", "digest": other, "proof": fake_proof(aid, other)}}))

# 4. The right digest (everything in it is known to the caller), with a proof the agent made itself.
aid = str(uuid.uuid4())
right = digest(aid, {"mode": "force"})
show(f"4. force restart + the right digest {right[:12]}…, self-made proof",
     *call("POST", "/lifecycle/restart", {"mode": "force", "actionId": aid,
           "presence": {"method": "remote-site", "digest": right, "proof": fake_proof(aid, right)}}))

# 5. What happened? Nothing: no Action was even recorded, and the HEART is still running.
status, out = call("GET", "/actions")
print(f"5. the Actions list again\n  -> {status}, {len(out['items'])} Actions: nothing ran")
