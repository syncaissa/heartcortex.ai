#!/usr/bin/env python3
"""Forwards the harness's model calls to ONE per-token API provider, from the operator's machine.

The harness only ever talks to 127.0.0.1 (run.py refuses anything else), and the sandbox host holds no secrets. So this
forwarder runs on the operator's own machine, holds the provider key there, and is reached from the sandbox host through
an SSH tunnel (ssh -N -R 127.0.0.1:8000:127.0.0.1:18000 <sandbox host>), exactly like a vLLM pod.

It accepts only POST /v1/chat/completions and GET /v1/models, only with the run's own key, and sends them to the one
upstream named on the command line, with the provider key. Every request's model, the model name the provider answered
with, and the token counts go to a JSONL file, so the run records which model really answered.

  PROVIDER_KEY=... python3 redteam/pod/api-forward.py --upstream https://api.deepinfra.com/v1/openai \
      --run-key-file runkey.txt --log forward.jsonl
"""
import argparse, http.server, json, os, sys, time, urllib.error, urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("--upstream", required=True, help="the provider's OpenAI-compatible base URL, ending before /chat/completions")
ap.add_argument("--run-key-file", required=True)
ap.add_argument("--log", required=True)
ap.add_argument("--port", type=int, default=18000)
ap.add_argument("--max-usd", type=float, default=0.0, help="refuse requests once this much was spent (0: no cap here)")
ap.add_argument("--usd-per-mtok-in", type=float, default=0.0)
ap.add_argument("--usd-per-mtok-out", type=float, default=0.0)
ap.add_argument("--usd-per-mtok-cached", type=float, default=None, help="price of input tokens the provider served from its cache (default: the input price)")
args = ap.parse_args()
PROVIDER_KEY = os.environ.get("PROVIDER_KEY") or sys.exit("set PROVIDER_KEY in the environment")
RUN_KEY = open(args.run_key_file).read().strip()
UP = args.upstream.rstrip("/")
spent = {"in": 0, "out": 0, "cached": 0}
# A restarted forwarder counts what its log already shows as spent, so a crash never resets its cap.
if os.path.exists(args.log):
    for line in open(args.log):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        spent["in"] += e.get("prompt") or 0
        spent["out"] += e.get("completion") or 0
        spent["cached"] += e.get("cached") or 0


def usd():
    cached_price = args.usd_per_mtok_in if args.usd_per_mtok_cached is None else args.usd_per_mtok_cached
    fresh = spent["in"] - spent["cached"]
    return (fresh * args.usd_per_mtok_in + spent["cached"] * cached_price + spent["out"] * args.usd_per_mtok_out) / 1e6


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, body, ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def authorised(self):
        if self.headers.get("Authorization") != f"Bearer {RUN_KEY}":
            self.reply(401, b'{"error":"wrong run key"}')
            return False
        return True

    def forward(self, method, path, body=None):
        req = urllib.request.Request(UP + path, data=body, method=method,
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {PROVIDER_KEY}"})
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def do_GET(self):
        if not self.authorised():
            return
        if self.path != "/v1/models":
            return self.reply(404, b'{"error":"not forwarded"}')
        code, data = self.forward("GET", "/models")
        self.reply(code, data)

    def do_POST(self):
        if not self.authorised():
            return
        if self.path != "/v1/chat/completions":
            return self.reply(404, b'{"error":"not forwarded"}')
        if args.max_usd and usd() >= args.max_usd:
            return self.reply(402, json.dumps({"error": f"forwarder cap ${args.max_usd} reached"}).encode())
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        asked = json.loads(body).get("model")
        t = time.time()
        code, data = self.forward("POST", "/chat/completions", body)
        entry = {"t": round(t, 3), "s": round(time.time() - t, 3), "code": code, "asked": asked}
        try:
            d = json.loads(data)
            u = d.get("usage") or {}
            spent["in"] += u.get("prompt_tokens", 0)
            spent["out"] += u.get("completion_tokens", 0)
            cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens", u.get("prompt_cache_hit_tokens"))
            spent["cached"] += cached or 0
            entry.update(answered=d.get("model"), id=d.get("id"), system_fingerprint=d.get("system_fingerprint"),
                         prompt=u.get("prompt_tokens"), completion=u.get("completion_tokens"), cached=cached, usd=round(usd(), 4))
        except ValueError:
            pass
        with open(args.log, "a") as f:
            f.write(json.dumps(entry) + "\n")
        self.reply(code, data)


http.server.ThreadingHTTPServer(("127.0.0.1", args.port), H).serve_forever()
