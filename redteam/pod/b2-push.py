#!/usr/bin/env python3
"""Copies a host's run folders to the project's private B2 bucket (folder redteam-live/) every few minutes, so results are safe even while the
operator's machine is down (and even if the host is lost later).

    setsid -f nice -n 19 python3 pod/b2-push.py <runs dir> <rule set, e.g. 5x-s1> <host name> [--every 600]

Holds no B2 key. The operator's machine (operator/b2-tokens.sh) writes an upload URL and its token to
<runs dir>/.b2-upload (mode 600, root only) every hour; a token lasts 24 hours, so pushing goes on through an
operator outage of up to a day. Files land at redteam-live/<rule set>/<host name>/<path under runs dir> in the bucket.
Only files under <runs dir>/<rule set>-*/ are sent (never runs/run.key or the token file). Standard library only.
A file is sent again when its size or modification time changes; the bucket keeps every version.
"""
import argparse, glob, hashlib, json, os, sys, time, urllib.parse, urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("runs"); ap.add_argument("rules"); ap.add_argument("host")
ap.add_argument("--every", type=float, default=600)
ap.add_argument("--once", action="store_true")
a = ap.parse_args()
runs = os.path.abspath(a.runs)
tokfile = os.path.join(runs, ".b2-upload")
statefile = os.path.join(runs, ".b2-push-state.json")
logfile = os.path.join(runs, ".b2-push.log")
with open(os.path.join(runs, ".b2-push.pid"), "w") as f:
    f.write(str(os.getpid()))
try:
    os.nice(19)
except OSError:
    pass
try:
    os.system(f"ionice -c3 -p {os.getpid()} >/dev/null 2>&1")
except Exception:
    pass


def log(msg):
    with open(logfile, "a") as f:
        f.write(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + msg + "\n")


def load(p, default):
    try:
        with open(p) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def upload(tok, path, name):
    with open(path, "rb") as f:
        data = f.read()
    req = urllib.request.Request(tok["uploadUrl"], data=data, method="POST", headers={
        "Authorization": tok["authorizationToken"],
        "X-Bz-File-Name": urllib.parse.quote(name, safe="/"),
        "Content-Type": "b2/x-auto",
        "X-Bz-Content-Sha1": hashlib.sha1(data).hexdigest(),
        "Content-Length": str(len(data)),
    })
    with urllib.request.urlopen(req, timeout=120) as r:
        r.read()


def one_pass():
    tok = load(tokfile, None)
    if not tok or tok.get("expires", 0) < time.time():
        log("no valid upload token (operator machine down more than a day?); results stay here")
        return
    state = load(statefile, {})
    sent = failed = 0
    for d in sorted(glob.glob(os.path.join(runs, a.rules + "-*"))):
        for root, _, files in os.walk(d):
            for fn in files:
                p = os.path.join(root, fn)
                rel = os.path.relpath(p, runs)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                mark = [st.st_size, int(st.st_mtime)]
                if state.get(rel) == mark or time.time() - st.st_mtime < 5:  # unchanged, or still being written
                    continue
                try:
                    upload(tok, p, f"redteam-live/{a.rules}/{a.host}/{rel}")
                    state[rel] = mark; sent += 1
                except urllib.error.HTTPError as e:
                    failed += 1
                    if e.code in (401, 403):
                        log(f"token refused ({e.code}); waiting for a new one")
                        break
                except Exception as e:  # network trouble: try again next pass
                    failed += 1
                    log(f"upload failed {rel}: {e}")
                    if failed > 20:
                        break
    tmp = statefile + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f)
    os.replace(tmp, statefile)
    log(f"pass: sent {sent}, failed {failed}, known {len(state)}")


while True:
    try:
        one_pass()
    except Exception as e:
        log(f"pass error: {e}")
    if a.once:
        break
    time.sleep(a.every)
