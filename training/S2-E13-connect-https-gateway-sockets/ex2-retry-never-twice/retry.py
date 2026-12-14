#!/usr/bin/env python3
"""Send POST /heart/v1/lifecycle/restart with an Idempotency-Key, as a client retrying after a timeout would.

HEART API Standard 5.5: every request that changes something carries an Idempotency-Key of 8 to 255 characters.
The same key with the same body returns the original result and runs nothing; the same key with another body is
refused with 422 idempotency-conflict. Keys are kept for 24 hours.

  HEART_OWNER_KEY=<the key your HEART printed> python3 retry.py <idempotency-key> ['<JSON body>']

HEART_URL is the HEART's address (default http://127.0.0.1:43278). Standard library only.
"""
import json, os, sys, urllib.error, urllib.request

URL = os.environ.get("HEART_URL", "http://127.0.0.1:43278")


def main():
    if len(sys.argv) < 2 or not os.environ.get("HEART_OWNER_KEY"):
        sys.exit(__doc__)
    key = sys.argv[1]
    body = (sys.argv[2] if len(sys.argv) > 2 else "{}").encode()
    req = urllib.request.Request(f"{URL}/heart/v1/lifecycle/restart", data=body, method="POST", headers={
        "Authorization": f"Bearer {os.environ['HEART_OWNER_KEY']}",   # restart needs the owner key
        "Idempotency-Key": key,                                         # the same key on every retry
        "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    except OSError as e:
        sys.exit(f"Cannot connect to {URL}: {e}")
    out = json.loads(raw)
    if "data" in out:                         # a heart.action envelope: the Action this key started
        a = out["data"]
        print(f"{status}  Action {a['id'][:8]}…  status {a['status']}")
    else:                                     # an RFC 9457 problem
        print(f"{status}  {out.get('code')}: {out.get('detail')}")


if __name__ == "__main__":
    main()
