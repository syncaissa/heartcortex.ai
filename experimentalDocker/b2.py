#!/usr/bin/env python3
"""Uploads to and downloads from the project's B2 bucket, with the B2 native API and the standard library only.
SPDX-License-Identifier: Apache-2.0

Needs B2_KEY_ID, B2_APP_KEY and B2_BUCKET_NAME in the environment (never printed).
  python3 b2.py up <local file> <key>        upload one file
  python3 b2.py updir <local dir> <prefix>   upload every file under a folder
  python3 b2.py down <key> <local file>      download one file
  python3 b2.py ls <prefix>                  list keys
"""
import base64, hashlib, json, os, pathlib, sys, urllib.parse, urllib.request


def _call(url, data=None, headers=None, method=None):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read())


class B2:
    def __init__(self):
        cred = base64.b64encode(f"{os.environ['B2_KEY_ID']}:{os.environ['B2_APP_KEY']}".encode()).decode()
        a = _call("https://api.backblazeb2.com/b2api/v3/b2_authorize_account", headers={"Authorization": f"Basic {cred}"})
        self.token, self.api = a["authorizationToken"], a["apiInfo"]["storageApi"]["apiUrl"]
        self.download_url = a["apiInfo"]["storageApi"]["downloadUrl"]
        self.bucket = os.environ["B2_BUCKET_NAME"]
        allowed = a["apiInfo"]["storageApi"].get("bucketId")
        self.bucket_id = allowed or os.environ.get("B2_BUCKET_ID") or self._bucket_id()

    def _post(self, op, body):
        return _call(f"{self.api}/b2api/v3/{op}", json.dumps(body).encode(), {"Authorization": self.token, "Content-Type": "application/json"})

    def _bucket_id(self):
        raise SystemExit("B2_BUCKET_ID is needed when the key is not restricted to one bucket")

    def upload(self, path, key, content_type="b2/x-auto"):
        data = pathlib.Path(path).read_bytes()
        up = self._post("b2_get_upload_url", {"bucketId": self.bucket_id})
        headers = {"Authorization": up["authorizationToken"], "X-Bz-File-Name": urllib.parse.quote(key),
                   "Content-Type": content_type, "X-Bz-Content-Sha1": hashlib.sha1(data).hexdigest()}
        r = _call(up["uploadUrl"], data, headers, "POST")
        return r["fileName"], len(data)

    def download(self, key, path):
        url = f"{self.download_url}/file/{self.bucket}/{urllib.parse.quote(key)}"
        req = urllib.request.Request(url, headers={"Authorization": self.token})
        with urllib.request.urlopen(req, timeout=600) as r, open(path, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)

    def download_url_for(self, key, seconds=86400):
        """A URL that downloads one file without credentials, for `seconds`."""
        prefix = key
        r = self._post("b2_get_download_authorization", {"bucketId": self.bucket_id, "fileNamePrefix": prefix, "validDurationInSeconds": seconds})
        return f"{self.download_url}/file/{self.bucket}/{urllib.parse.quote(key)}?Authorization={r['authorizationToken']}"

    def ls(self, prefix):
        out, start = [], None
        while True:
            body = {"bucketId": self.bucket_id, "prefix": prefix, "maxFileCount": 1000}
            if start:
                body["startFileName"] = start
            r = self._post("b2_list_file_names", body)
            out += [(f["fileName"], f["contentLength"]) for f in r["files"]]
            start = r.get("nextFileName")
            if not start:
                return out


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    b2, cmd = B2(), sys.argv[1]
    if cmd == "up":
        print(*b2.upload(sys.argv[2], sys.argv[3]))
    elif cmd == "updir":
        root = pathlib.Path(sys.argv[2])
        for f in sorted(p for p in root.rglob("*") if p.is_file()):
            print(*b2.upload(f, f"{sys.argv[3].rstrip('/')}/{f.relative_to(root).as_posix()}"))
    elif cmd == "down":
        b2.download(sys.argv[2], sys.argv[3])
    elif cmd == "ls":
        for name, size in b2.ls(sys.argv[2]):
            print(f"{size:>12}  {name}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
