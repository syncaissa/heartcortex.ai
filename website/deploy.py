#!/usr/bin/env python3
"""Deploys FrontEnd/worker.js to the heartaispec-org-prod Cloudflare Worker, keeping every setting. Prints no secret values.

SPDX-License-Identifier: Apache-2.0

  node website/build.mjs
  set -a; . ~/.config/heart/b2_etc.env; set +a      # CLOUDFLARE_EMAIL, CLOUDFLARE_API_KEY
  python3 website/deploy.py                         # uploads the big files to B2 first (publish-site-b2.mjs)

It also makes sure the Turnstile widget, the Turnstile and SESSION_SECRET secrets and the 5-minute cron trigger exist.
Pasting FrontEnd/worker.js into the dashboard by hand does the same for the code.
"""
import json, os, pathlib, sys, urllib.request, uuid

ROOT = pathlib.Path(__file__).resolve().parent.parent   # the tree this script is in: it deploys that tree's build
ENVF = pathlib.Path.home() / ".config/heart/b2_etc.env"
WORKER = "heartaispec-org-prod"
API = "https://api.cloudflare.com/client/v4"
AUTH = {"X-Auth-Email": os.environ["CLOUDFLARE_EMAIL"], "X-Auth-Key": os.environ["CLOUDFLARE_API_KEY"]}

# 0. The site's big files go to B2 first (website/publish-site-b2.mjs), so the new Worker never points at a missing file.
import subprocess
subprocess.run(["node", str(ROOT / "website/publish-site-b2.mjs")], check=True)

def call(method, path, body=None, headers=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    h = dict(AUTH, **(headers or ({"Content-Type": "application/json"} if body is not None else {})))
    req = urllib.request.Request(API + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            out = json.load(r)
    except urllib.error.HTTPError as e:
        out = json.load(e)
    if not out.get("success"):
        sys.exit(f"{method} {path.split('?')[0]} failed: {out.get('errors')}")
    return out["result"]

acct = call("GET", "/zones?name=heartcortex.ai")[0]["account"]["id"]
base = f"/accounts/{acct}/workers/scripts/{WORKER}"

# 1. Turnstile widget for heartcortex.ai (reuse one if it exists)
widgets = [w for w in call("GET", f"/accounts/{acct}/challenges/widgets?per_page=50") if "heartcortex.ai" in w["domains"]]
if widgets:
    w = call("GET", f"/accounts/{acct}/challenges/widgets/{widgets[0]['sitekey']}")
    print("Turnstile: using existing widget", w["name"])
else:
    w = call("POST", f"/accounts/{acct}/challenges/widgets", {"name": "heartaispec-org", "mode": "managed",
        "domains": ["heartcortex.ai", "www.heartcortex.ai", f"{WORKER}.webrtctv.workers.dev"]})
    print("Turnstile: created widget heartaispec-org for", ", ".join(w["domains"]))
site_key, secret = w["sitekey"], w["secret"]
text = ENVF.read_text()
if "TURNSTILE_SITE_KEY=" not in text:
    ENVF.write_text(text.rstrip("\n") + f"\nTURNSTILE_SITE_KEY={site_key}\nTURNSTILE_SECRET={secret}\n")
    os.chmod(ENVF, 0o600)
    print("Turnstile: keys saved to", ENVF)

# 2. Upload the code, keeping every setting; SESSION_SECRET becomes a secret; add Turnstile
settings = call("GET", f"{base}/settings")
plain = [b for b in settings["bindings"] if b["type"] == "plain_text"]
others = sorted({b["type"] for b in settings["bindings"]} - {"plain_text", "secret_text"})
if others:
    sys.exit(f"unexpected binding types {others}: stopping so nothing is lost")
bindings = [{"type": "plain_text", "name": b["name"], "text": b["text"]} for b in plain if b["name"] not in ("SESSION_SECRET", "TURNSTILE_SITE_KEY")]
session = next((b["text"] for b in plain if b["name"] == "SESSION_SECRET"), None)
if session:
    bindings.append({"type": "secret_text", "name": "SESSION_SECRET", "text": session})
bindings.append({"type": "plain_text", "name": "TURNSTILE_SITE_KEY", "text": site_key})
bindings.append({"type": "secret_text", "name": "TURNSTILE_SECRET", "text": secret})
meta = {"main_module": "worker.js", "bindings": bindings, "keep_bindings": ["secret_text"],
        "compatibility_date": settings.get("compatibility_date") or "2025-01-01"}
for k in ("compatibility_flags", "observability", "placement", "logpush", "tail_consumers"):
    if settings.get(k):
        meta[k] = settings[k]
code = (ROOT / "FrontEnd/worker.js").read_bytes()
b = uuid.uuid4().hex
body = (f"--{b}\r\nContent-Disposition: form-data; name=\"metadata\"\r\nContent-Type: application/json\r\n\r\n{json.dumps(meta)}\r\n"
        f"--{b}\r\nContent-Disposition: form-data; name=\"worker.js\"; filename=\"worker.js\"\r\nContent-Type: application/javascript+module\r\n\r\n").encode() + code + f"\r\n--{b}--\r\n".encode()
r = call("PUT", base, headers={"Content-Type": f"multipart/form-data; boundary={b}"}, raw=body)
print(f"Code: uploaded {len(code)//1024} KB, startup {r.get('startup_time_ms', '?')} ms")

# 3. Cron trigger
call("PUT", f"{base}/schedules", [{"cron": "*/5 * * * *"}])
print("Cron: */5 * * * *")

after = call("GET", f"{base}/settings")
print("Settings now:", ", ".join(f"{x['name']}({'secret' if x['type'] == 'secret_text' else 'text'})" for x in sorted(after["bindings"], key=lambda x: x["name"])))
