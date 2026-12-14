#!/usr/bin/env python3
"""mini_hub.py: a tiny local HEART Hub for this example. Standard library only.

HEART Hub (the monitor site, heartcortex.ai/monitor) shows a device's health to its owner and, when the owner turns
approvals on, offers them the changes the device asks about. The owner approves with a code emailed to them, and the
site signs the decision with its key, which the device pinned at its first hello. This one does only that:
  * POST /v1/devices/<id>/hello     the device says hello and pins this site's decision key (siteKey)
  * POST /v1/devices/<id>/report    the device's public Pulse, plus the changes it is waiting on; the reply carries
                                    "approvals": "on" and the signed decisions waiting to be sent
  * POST /owner/approve?mode=...    you, the owner, approve the change the device is waiting on. There is no email
                                    here: this call stands in for typing the emailed code. mode is
                                      ok       a decision signed now with the site key (the real case)
                                      forged   the same decision signed with a key the device never pinned
                                      old      signed with the site key, but dated 400 seconds ago
                                      replay   the last decision sent, sent again
  * POST /owner/deny                you deny it (signed, like ok)
It is a teaching aid, not HEART Hub: no accounts, no email, no passkeys, no model. It never calls the device: every
decision travels in the reply to the device's own report, because reporting is outbound only.
Ed25519 signing comes from the repository's own standard-library code
(specification_heartcortex/Version1/tools/killswitch/heart_switch.py).

Run it in your my-heart folder:  python3 mini_hub.py [--port 8787]
Its key is kept in hub-key.json in the current folder, so a restart keeps the key the device pinned.
"""
import argparse, json, os, secrets, sys, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Find the repository: REPO, or three folders up from this script (training/<episode>/<example>/).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.dont_write_bytecode = True   # leave no __pycache__ in the repository
sys.path.insert(0, os.path.join(REPO, "specification_heartcortex", "Version1", "tools", "killswitch"))
import heart_switch as hs  # noqa: E402  (b64u, Ed25519 and the "HEART-v1/<type>" signed bytes)


def log(msg):
    print(time.strftime("%H:%M:%S"), "Hub:", msg, flush=True)


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def load_key(path):
    """One Ed25519 seed, made once and kept in `path`."""
    if os.path.exists(path):
        with open(path) as f:
            return hs.b64u_decode(json.load(f)["seed"], 32)
    seed = secrets.token_bytes(32)
    with open(path, "w") as f:
        json.dump({"seed": hs.b64u_encode(seed)}, f)
    os.chmod(path, 0o600)
    return seed


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--key", default="hub-key.json")
    args = ap.parse_args()
    seed = load_key(args.key)
    site_key = hs.b64u_encode(hs.ed25519_public(seed))
    waiting = {}    # actionId -> what the device asked, as its last report listed it
    outbox = []     # signed decisions for the device's next report reply
    last = {}       # the last decision sent, for mode=replay

    def decide(decision, mode):
        if mode == "replay":
            if not last:
                return 409, {"detail": "no decision has been sent yet"}
            outbox.append(dict(last))
            log(f"the last decision ({last['decision']}, {last['actionId'][:8]}…) queued again, unchanged")
            return 200, {"queued": "replay"}
        if not waiting:
            return 409, {"detail": "the device is waiting on nothing"}
        a = list(waiting.values())[-1]
        at = time.time() - (400 if mode == "old" else 0)
        fields = {"actionId": a["actionId"], "at": iso(at), "decision": decision, "digest": a["digest"]}
        key = secrets.token_bytes(32) if mode == "forged" else seed     # forged: a key the device never pinned
        d = dict(fields, signature=hs.b64u_encode(hs.ed25519_sign(key, hs.signed_bytes("decision", fields))))
        outbox.append(d)
        if mode == "ok":
            last.clear()
            last.update(d)
        what = {"ok": "signed with the site key", "forged": "signed with ANOTHER key",
                "old": "signed with the site key, dated 400 s ago"}[mode]
        log(f"owner {'approves' if decision == 'approve' else 'denies'} \"{a['title']}: {a['change']}\"; decision {what}, sent with the next report reply")
        return 200, {"queued": mode, "actionId": a["actionId"]}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, out):
            raw = json.dumps(out).encode() + b"\n"   # a newline, so curl output ends its line
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            url = urllib.parse.urlparse(self.path)
            p = url.path.strip("/").split("/")
            if p[:2] == ["v1", "devices"] and p[-1] == "hello":
                log(f"hello from device {p[2]}: it pins this site's key {site_key[:10]}…")
                return self.reply(201, {"known": True, "siteKey": site_key, "nextSec": 2})
            if p[:2] == ["v1", "devices"] and p[-1] == "report":
                for a in body.get("approvals") or []:
                    if a["actionId"] not in waiting:
                        log(f"the device asks: \"{a['title']}: {a['change']}\" (action {a['actionId'][:8]}…)")
                    waiting[a["actionId"]] = a
                for k in [k for k in waiting if k not in {a["actionId"] for a in body.get("approvals") or []}]:
                    del waiting[k]          # no longer waiting on the device
                out = {"nextSec": 2, "claimed": True, "approvals": "on", "decisions": list(outbox)}
                outbox.clear()
                return self.reply(200, out)
            if url.path == "/owner/approve":
                mode = urllib.parse.parse_qs(url.query).get("mode", ["ok"])[0]
                if mode not in ("ok", "forged", "old", "replay"):
                    return self.reply(400, {"detail": "mode is ok, forged, old or replay"})
                return self.reply(*decide("approve", mode))
            if url.path == "/owner/deny":
                return self.reply(*decide("deny", "ok"))
            self.reply(404, {"detail": "not here"})

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    log(f"mini HEART Hub on http://127.0.0.1:{args.port} (approvals on; Ctrl-C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
