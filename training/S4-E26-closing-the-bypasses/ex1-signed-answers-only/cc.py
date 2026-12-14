#!/usr/bin/env python3
"""cc.py: a tiny local Command Center that also answers, for the S4-E26 examples. Standard library only.

A Command Center sits OUTSIDE the device. It holds the model provider keys (the device holds none), hands the
device's brain a short signed Lease, and signs every brain answer (API Standard 7.4; HEART Command Center 1.0).
This one does only that, for your my-heart program (the Python template with HEART_BRAIN=1):
  * POST /v1/devices/<id>/hello      the device says hello and pins this Command Center's five public keys
  * POST /v1/devices/<id>/report     the device's public Pulse (accepted and ignored)
  * POST /cc/v1/devices/<id>/lease   a renewal: a Lease signed with the lease key, echoing the device's nonce and
                                     cut epoch, or NO lease while the device reports a cut
  * POST /cc/v1/devices/<id>/reason  a brain answer, signed with the answer key over the system, the lease, the
                                     request digest, the answer digest, the model and the time
The "model" is a fixed sentence: no AI model and no network. With --answer forged it plays the bypass: an answer
that did not come through this Command Center, signed with a key the device never pinned.
It is a teaching aid, not the real Command Center: no accounts, no passkeys, no cuts or lifts of its own.
Ed25519 and RFC 8785 come from the repository's own standard-library kill switch code
(specification_heartcortex/Version1/tools/killswitch/heart_switch.py).

Run it in a scratch folder:  python3 cc.py [--port 8787] [--lease-sec 60] [--answer good|forged]
Its keys are kept in cc-keys.json in the current folder, so a restart keeps the keys the device pinned.
"""
import argparse, hashlib, json, os, secrets, sys, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Find the repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.dont_write_bytecode = True   # leave no __pycache__ in the repository
sys.path.insert(0, os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch"))
import heart_switch as hs  # noqa: E402  (b64u, RFC 8785, Ed25519 and the "HEART-v1/<type>" signed bytes)

JOBS = ("lease", "cut", "lift", "answer", "decision")   # one key per job; the device pins all five at hello
ANSWER = "(mock model) The main job stopped while fault.flag exists. Remove the file and watch the next check."


def log(msg):
    print(time.strftime("%H:%M:%S"), "CC:", msg, flush=True)


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def digest(obj):
    """SHA-256 (hex) of the RFC 8785 bytes: how a request and an answer are named in a signature."""
    return hashlib.sha256(hs.jcs(obj)).hexdigest()


def load_keys(path):
    """Five Ed25519 seeds, made once and kept in `path`."""
    if os.path.exists(path):
        with open(path) as f:
            seeds = {j: hs.b64u_decode(s, 32) for j, s in json.load(f).items()}
    else:
        seeds = {j: secrets.token_bytes(32) for j in JOBS}
        with open(path, "w") as f:
            json.dump({j: hs.b64u_encode(s) for j, s in seeds.items()}, f)
        os.chmod(path, 0o600)
    return seeds, {j: hs.b64u_encode(hs.ed25519_public(s)) for j, s in seeds.items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--lease-sec", type=int, default=60, help="how long each lease lasts (default 60 s)")
    ap.add_argument("--model", default="mock/my-heart@1", help="the model the lease names, id@version")
    ap.add_argument("--answer", choices=("good", "forged"), default="good",
                    help="good: signed with the answer key; forged: signed with a key the device never pinned")
    ap.add_argument("--keys", default="cc-keys.json")
    args = ap.parse_args()
    seeds, pub = load_keys(args.keys)
    stranger = secrets.token_bytes(32)          # the bypass: a key that is not this Command Center's
    mid, _, mver = args.model.partition("@")
    model = {"id": mid, "version": mver}
    current = {"lease": None, "system": None}   # the last lease given, and the device's system ID

    def sign(seed, kind, obj):
        return hs.b64u_encode(hs.ed25519_sign(seed, hs.signed_bytes(kind, obj)))

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, out):
            raw = json.dumps(out).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == "/cc/v1/keys":
                return self.reply(200, pub)
            self.reply(404, {"detail": "not here"})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            p = self.path.strip("/").split("/")
            if p[:2] == ["v1", "devices"] and p[-1] == "hello":
                log(f"hello from device {p[2]}: it pins this Command Center's five keys")
                return self.reply(201, {"known": True, "siteKey": pub["decision"], "keys": pub, "nextSec": 10})
            if p[:2] == ["v1", "devices"] and p[-1] == "report":
                return self.reply(200, {"nextSec": 10, "claimed": True})
            if p[:3] == ["cc", "v1", "devices"] and p[-1] == "lease":
                return self.renew(body)
            if p[:3] == ["cc", "v1", "devices"] and p[-1] == "reason":
                return self.answer(body)
            self.reply(404, {"detail": "not here"})

        def renew(self, b):
            if b.get("cuts"):    # like a real Command Center: no lease while the device reports a cut
                log(f"renewal at cut epoch {b.get('cutEpoch')} reports {len(b['cuts'])} cut(s): NO lease")
                return self.reply(200, {"cuts": [], "lifts": []})
            now = time.time()
            lease = {"type": "lease", "system": b["system"], "lease": str(uuid.uuid4()), "nonce": b["nonce"],
                     "cutEpoch": b["cutEpoch"], "models": [model], "uses": ["explain"],
                     "issuedAt": iso(now), "expiresAt": iso(now + args.lease_sec)}
            current.update(lease=lease["lease"], system=b["system"])
            log(f"lease {lease['lease'][:8]} for {args.lease_sec} s at cut epoch {b['cutEpoch']}")
            self.reply(200, {"lease": {"lease": lease, "signature": sign(seeds["lease"], "lease", lease)},
                             "cuts": [], "lifts": []})

        def answer(self, b):
            """The model's answer, and the Command Center's signature over what it answers."""
            request = b.get("request")
            ans = {"id": str(uuid.uuid4()), "status": "completed", "text": ANSWER,
                   "model": {"reasoning": "cloud", "provider": "mock", "model": mid}}
            signed = {"type": "answer", "system": current["system"], "lease": b.get("lease"),
                      "requestDigest": digest(request), "answerDigest": digest(ans), "model": model, "at": iso(time.time())}
            key = seeds["answer"] if args.answer == "good" else stranger
            log(f"answer to request {signed['requestDigest'][:8]}…, signed with "
                + ("the answer key" if args.answer == "good" else "a key the device never pinned (forged)"))
            self.reply(200, dict(ans, signed=dict(signed, signature=sign(key, "answer", signed))))

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    log(f"Command Center on http://127.0.0.1:{args.port} (leases of {args.lease_sec} s, answers {args.answer}; Ctrl-C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()
