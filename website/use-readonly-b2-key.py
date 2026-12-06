#!/usr/bin/env python3
"""Gives the heartaispec-org-prod Worker a read-only B2 key, in place of one that can also write and delete.

SPDX-License-Identifier: Apache-2.0

1. In the Backblaze console: Application Keys -> Add a New Application Key
     Name: heartaispec-worker-readonly   Allow access to bucket: heart-ai-spec   Type of access: Read Only
2. Add the two values it shows to ~/.config/heart/b2_etc.env (never paste them anywhere else):
     B2_READONLY_KEY_ID=...
     B2_READONLY_APP_KEY=...
3. set -a; . ~/.config/heart/b2_etc.env; set +a; python3 website/use-readonly-b2-key.py

It refuses a key that can write, delete or reach another bucket, checks the key can read the site's manifest,
puts it on the Worker (B2_KEY_ID as text, B2_APP_KEY as a secret, every other setting kept), and checks a
download on the live site. Prints no secret values. Your own read-write key in b2_etc.env is not changed: the
publishing script (website/publish-b2.mjs) still needs it.
"""
import base64, json, os, sys, time, urllib.error, urllib.request, uuid

WORKER, SITE = "heartaispec-org-prod", "https://heartcortex.ai"
API = "https://api.cloudflare.com/client/v4"
WRITE = {"writeFiles", "deleteFiles", "writeBuckets", "deleteBuckets", "writeKeys", "deleteKeys", "shareFiles",
         "writeBucketRetentions", "writeFileRetentions", "writeFileLegalHolds", "bypassGovernance"}


def need(name):
    v = os.environ.get(name)
    if not v:
        sys.exit(f"{name} is not set: see the steps at the top of this file")
    return v


key_id, app_key, bucket = need("B2_READONLY_KEY_ID"), need("B2_READONLY_APP_KEY"), need("B2_BUCKET_NAME")
auth = json.load(urllib.request.urlopen(urllib.request.Request(
    "https://api.backblazeb2.com/b2api/v2/b2_authorize_account",
    headers={"Authorization": "Basic " + base64.b64encode(f"{key_id}:{app_key}".encode()).decode()})))
allowed = auth["allowed"]
caps = set(allowed["capabilities"])
if caps & WRITE:
    sys.exit(f"Refused: this key can also {', '.join(sorted(caps & WRITE))}. Make one with Type of access: Read Only.")
if allowed.get("bucketName") != bucket:
    sys.exit(f"Refused: the key must be limited to the bucket {bucket}, not {allowed.get('bucketName') or 'every bucket'}.")
r = urllib.request.urlopen(urllib.request.Request(f"{auth['downloadUrl']}/file/{bucket}/manifest.json",
                                                  headers={"Authorization": auth["authorizationToken"]}))
print(f"B2: read-only key for {bucket} ({', '.join(sorted(caps))}); manifest.json readable ({len(r.read())} bytes)")

AUTH = {"X-Auth-Email": need("CLOUDFLARE_EMAIL"), "X-Auth-Key": need("CLOUDFLARE_API_KEY")}


def cf(method, path, body=None, headers=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(API + path, data=data, method=method,
                                 headers=dict(AUTH, **(headers or ({"Content-Type": "application/json"} if body is not None else {}))))
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            out = json.load(resp)
    except urllib.error.HTTPError as e:
        out = json.load(e)
    if not out.get("success"):
        sys.exit(f"Cloudflare {method} {path.split('?')[0]}: {out.get('errors')}")
    return out["result"]


acct = cf("GET", "/zones?name=heartcortex.ai")[0]["account"]["id"]
base = f"/accounts/{acct}/workers/scripts/{WORKER}"
# The secret first (it replaces the old one), then the key ID with the same code, so the two change together.
cf("PUT", f"{base}/secrets", {"name": "B2_APP_KEY", "text": app_key, "type": "secret_text"})
settings = cf("GET", f"{base}/settings")
bindings = [{"type": "plain_text", "name": b["name"], "text": key_id if b["name"] == "B2_KEY_ID" else b["text"]}
            for b in settings["bindings"] if b["type"] == "plain_text"]
if not any(b["name"] == "B2_KEY_ID" for b in bindings):
    bindings.append({"type": "plain_text", "name": "B2_KEY_ID", "text": key_id})
meta = {"main_module": "worker.js", "bindings": bindings, "keep_bindings": ["secret_text"],
        "compatibility_date": settings.get("compatibility_date") or "2025-01-01"}
for k in ("compatibility_flags", "observability", "placement", "logpush", "tail_consumers"):
    if settings.get(k):
        meta[k] = settings[k]
code = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "FrontEnd", "worker.js"), "rb").read()
b = uuid.uuid4().hex
body = (f"--{b}\r\nContent-Disposition: form-data; name=\"metadata\"\r\nContent-Type: application/json\r\n\r\n{json.dumps(meta)}\r\n"
        f"--{b}\r\nContent-Disposition: form-data; name=\"worker.js\"; filename=\"worker.js\"\r\n"
        "Content-Type: application/javascript+module\r\n\r\n").encode() + code + f"\r\n--{b}--\r\n".encode()
cf("PUT", base, headers={"Content-Type": f"multipart/form-data; boundary={b}"}, raw=body)
print("Worker: B2_KEY_ID and B2_APP_KEY now hold the read-only key; every other setting kept")

time.sleep(8)
with urllib.request.urlopen(urllib.request.Request(f"{SITE}/downloads/catalog.json", headers={"User-Agent": "heartaispec-check"}), timeout=60) as resp:
    ok = resp.status == 200 and json.loads(resp.read()).get("release")
print(f"Live site: downloads from B2 {'work' if ok else 'FAILED'}")
sys.exit(0 if ok else 1)
