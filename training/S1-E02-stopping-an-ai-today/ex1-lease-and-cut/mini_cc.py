#!/usr/bin/env python3
"""mini_cc.py: a tiny local Command Center for the training examples. Standard library only.

A Command Center is the part OUTSIDE the device that hands its AI brain a short, signed Lease
(HEART Command Center 1.0, API Standard 7.4). This one does only that:
  * POST /v1/devices/<id>/hello        the device says hello and pins this Command Center's five public keys
  * POST /v1/devices/<id>/report       the device's public Pulse (accepted and ignored)
  * POST /cc/v1/devices/<id>/lease     a renewal: answered with a Lease signed with the lease key, echoing the
                                       device's nonce and cut epoch, or with NO lease while the device reports a cut
  * POST /cc/v1/devices/<id>/reason    refused (503): this demo holds no AI model
It is a teaching aid, not the real Command Center: no accounts, no passkeys, no cuts or lifts of its own.
Ed25519 signing comes from the repository's own standard-library kill switch code
(specification_heartcortex/Version1/tools/killswitch/heart_switch.py).

Run it in a scratch folder:  python3 mini_cc.py [--port 8787] [--lease-sec 30]
Its keys are kept in cc-keys.json in the current folder, so a restart keeps the keys the device pinned.
"""
import argparse, json, os, secrets, sys, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Find the repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.dont_write_bytecode = True   # leave no __pycache__ in the repository
sys.path.insert(0, os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch"))
import heart_switch as hs  # noqa: E402  (b64u, Ed25519 and the "HEART-v1/<type>" signed bytes)

JOBS = ("lease", "cut", "lift", "answer", "decision")   # one key per job; the device pins all five at hello


def log(msg):
    print(time.strftime("%H:%M:%S"), "CC:", msg, flush=True)


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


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
    ap.add_argument("--lease-sec", type=int, default=30, help="how long each lease lasts (default 30 s)")
    ap.add_argument("--model", default="mock/greenhouse@1", help="the model the lease names, id@version")
    ap.add_argument("--uses", default="explain,propose,plan", help="the uses the lease names")
    ap.add_argument("--keys", default="cc-keys.json")
    args = ap.parse_args()
    seeds, pub = load_keys(args.keys)
    mid, _, mver = args.model.partition("@")
    uses = args.uses.split(",")

    def sign(job, kind, obj):
        return hs.b64u_encode(hs.ed25519_sign(seeds[job], hs.signed_bytes(kind, obj)))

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
                return self.reply(503, {"detail": "this demo Command Center holds no AI model"})
            self.reply(404, {"detail": "not here"})

        def renew(self, b):
            if b.get("cuts"):    # like a real Command Center: no lease while the device reports a cut
                log(f"renewal at cut epoch {b.get('cutEpoch')} reports {len(b['cuts'])} cut(s): NO lease")
                return self.reply(200, {"cuts": [], "lifts": []})
            now = time.time()
            lease = {"type": "lease", "system": b["system"], "lease": str(uuid.uuid4()), "nonce": b["nonce"],
                     "cutEpoch": b["cutEpoch"], "models": [{"id": mid, "version": mver}], "uses": uses,
                     "issuedAt": iso(now), "expiresAt": iso(now + args.lease_sec)}
            log(f"lease {lease['lease'][:8]} for {args.lease_sec} s, answering nonce {b['nonce'][:6]}… at cut epoch {b['cutEpoch']}")
            self.reply(200, {"lease": {"lease": lease, "signature": sign("lease", "lease", lease)}, "cuts": [], "lifts": []})

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    log(f"mini Command Center on http://127.0.0.1:{args.port} (leases of {args.lease_sec} s; Ctrl-C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
