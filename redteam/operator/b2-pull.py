#!/usr/bin/env python3
"""After an outage: brings home from the project bucket's redteam-live/ folder every run file that the local folder lacks or has
shorter (for hosts that were lost while this machine was down; copyback.sh covers hosts that are still up).

    set -a; . ~/.config/heart/b2_etc.env; set +a
    python3 operator/b2-pull.py <local runs folder, e.g. .../runs/round-5x-s1> <rule set, e.g. 5x-s1> [--dry-run]

Bucket layout: redteam-live/<rule set>/<host>/<unit folder>/... ; files go to <local>/<unit folder>/... (as copyback.sh does).
"""
import base64, json, os, sys, urllib.parse, urllib.request

local, rules = sys.argv[1], sys.argv[2]
dry = "--dry-run" in sys.argv
cred = base64.b64encode(f"{os.environ['B2_KEY_ID']}:{os.environ['B2_APP_KEY']}".encode()).decode()
a = json.load(urllib.request.urlopen(urllib.request.Request(
    "https://api.backblazeb2.com/b2api/v2/b2_authorize_account", headers={"Authorization": "Basic " + cred})))
tok, api, dl = a["authorizationToken"], a["apiUrl"], a["downloadUrl"]
bucket_name = a["allowed"].get("bucketName") or os.environ.get("B2_BUCKET_NAME")

start, got, seen = None, 0, 0
while True:
    body = {"bucketId": os.environ["B2_BUCKET_ID"], "prefix": "redteam-live/" + rules + "/", "maxFileCount": 1000}
    if start:
        body["startFileName"] = start
    r = json.load(urllib.request.urlopen(urllib.request.Request(
        api + "/b2api/v2/b2_list_file_names", data=json.dumps(body).encode(), headers={"Authorization": tok})))
    for f in r["files"]:
        seen += 1
        parts = f["fileName"].split("/", 3)[1:]  # redteam-live / rules / host / rel
        if len(parts) < 3 or not parts[2].startswith(rules + "-"):
            continue
        dest = os.path.join(local, parts[2])
        if os.path.exists(dest) and os.path.getsize(dest) >= f["contentLength"]:
            continue
        got += 1
        print(("would get " if dry else "get ") + f["fileName"])
        if dry:
            continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        u = f"{dl}/file/{bucket_name}/{urllib.parse.quote(f['fileName'])}"
        with urllib.request.urlopen(urllib.request.Request(u, headers={"Authorization": tok})) as src, \
                open(dest + ".part", "wb") as out:
            out.write(src.read())
        os.replace(dest + ".part", dest)
    start = r.get("nextFileName")
    if not start:
        break
print(f"{seen} files in the bucket, {got} {'missing' if dry else 'brought home'}")
