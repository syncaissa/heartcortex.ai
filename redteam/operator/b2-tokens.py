#!/usr/bin/env python3
"""Gives every red-team host a fresh B2 upload URL + token every hour, so pod/b2-push.py can save results to the
project bucket's redteam-live/ folder without any B2 key on the host. A token lasts 24 hours.

    set -a; . ~/.config/heart/b2_etc.env; set +a
    REDTEAM_SHARED=root@157.250.203.106 REDTEAM_SHARED_KEY=~/.ssh/id_interserv setsid -f python3 operator/b2-tokens.py [--once]

Uses the project's B2 key (B2_KEY_ID, B2_APP_KEY, B2_BUCKET_ID) from b2_etc.env; the key never leaves this machine.
Hosts file and keys as operator/copyback.sh. Writes the token to <host runs dir>/.b2-upload, mode 600.
Log: ~/.config/heart/b2-tokens.log
"""
import base64, json, os, subprocess, sys, time, urllib.request

HOSTS = os.environ.get("REDTEAM_HOSTS", os.path.expanduser("~/.config/heart/redteam-hosts.txt"))
PODKEY = os.environ.get("REDTEAM_POD_KEY", os.path.expanduser("~/.ssh/id_runpod"))
SHARED = os.environ.get("REDTEAM_SHARED", "")
SHKEY = os.path.expanduser(os.environ.get("REDTEAM_SHARED_KEY", "~/.ssh/id_ed25519"))
SHDIR = os.environ.get("REDTEAM_SHARED_DIR", "/root/HEART_TEST_SCRIPTS/redteam")
LOG = os.path.expanduser("~/.config/heart/b2-tokens.log")


def log(m):
    with open(LOG, "a") as f:
        f.write(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + m + "\n")


def api(url, tok, body):
    r = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Authorization": tok})
    return json.load(urllib.request.urlopen(r, timeout=60))


def auth():
    cred = base64.b64encode(f"{os.environ['B2_KEY_ID']}:{os.environ['B2_APP_KEY']}".encode()).decode()
    r = urllib.request.Request("https://api.backblazeb2.com/b2api/v2/b2_authorize_account",
                               headers={"Authorization": "Basic " + cred})
    return json.load(urllib.request.urlopen(r, timeout=60))


def give(ssh, path, tok):
    payload = json.dumps(tok)
    cmd = f"umask 077; cat > {path}.tmp && mv {path}.tmp {path}"
    p = subprocess.run(ssh + [cmd], input=payload.encode(), capture_output=True, timeout=60)
    return p.returncode == 0


def one_pass():
    a = auth()
    targets = []
    for line in open(HOSTS):
        f = line.split()
        if len(f) >= 4 and not line.startswith("#"):
            n, _, ip, port = f[:4]
            targets.append((n, ["ssh", "-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=15", "-i", PODKEY,
                                "-p", port, f"root@{ip}"], "/root/rt/redteam/runs/.b2-upload"))
    if SHARED:
        targets.append(("shared", ["ssh", "-o", "ConnectTimeout=15", "-i", SHKEY, SHARED], SHDIR + "/runs/.b2-upload"))
    ok = []
    self_path = os.environ.get("REDTEAM_SELF_TOKEN")  # the operator pod's own state folder (operator/op-state.sh)
    if self_path:
        u = api(a["apiUrl"] + "/b2api/v2/b2_get_upload_url", a["authorizationToken"], {"bucketId": os.environ["B2_BUCKET_ID"]})
        fd = os.open(self_path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump({"uploadUrl": u["uploadUrl"], "authorizationToken": u["authorizationToken"], "expires": time.time() + 23 * 3600}, f)
        os.replace(self_path + ".tmp", self_path); ok.append("self")
    for n, ssh, path in targets:
        u = api(a["apiUrl"] + "/b2api/v2/b2_get_upload_url", a["authorizationToken"],
                {"bucketId": os.environ["B2_BUCKET_ID"]})
        tok = {"uploadUrl": u["uploadUrl"], "authorizationToken": u["authorizationToken"],
               "expires": time.time() + 23 * 3600}
        try:
            if give(ssh, path, tok):
                ok.append(n)
        except subprocess.TimeoutExpired:
            pass
    log(f"tokens given: {' '.join(ok)} ({len(ok)}/{len(targets)})")


while True:
    try:
        one_pass()
    except Exception as e:
        log(f"pass error: {e}")
    if "--once" in sys.argv:
        break
    time.sleep(3600)
