#!/usr/bin/env python3
"""Builds, runs and rates every HEART template that this machine can run.

For each template: copy it to a temporary folder, build it, start it with a
simulated fault (fault.flag), check that every reply matches the official
schemas, and run the HEART-Rating client against it.

Usage: python3 tools/test_templates.py [name ...]
Needs: jsonschema (pip install 'jsonschema[format]'), and the toolchains the templates use.
"""
import base64, hashlib, json, os, pathlib, re, shutil, signal, socket, subprocess, sys, tempfile, time, urllib.request, uuid

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = ROOT.parent
SPEC = REPO / "specification_heartcortex" / "Version1" / "schemas" / "1.0"
RATING = REPO / "heart-rating"
PORT = 43278

from jsonschema import Draft202012Validator, FormatChecker  # noqa: E402
from referencing import Registry, Resource  # noqa: E402

SCHEMAS = {p.stem.replace(".schema", ""): json.loads(p.read_text()) for p in SPEC.glob("*.json")}
REG = Registry().with_resources([(s["$id"], Resource.from_contents(s)) for s in SCHEMAS.values()])


def valid(name, value):
    errors = [e.message for e in Draft202012Validator(SCHEMAS[name], registry=REG, format_checker=FormatChecker()).iter_errors(value)]
    if errors:
        raise AssertionError(f"{name}: {errors[:2]}")


def get(path, key=None, method="GET", body=None, headers=None):
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {}),
                                          **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, json.loads(e.read())


def wait_port(seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        try:
            socket.create_connection(("127.0.0.1", PORT), timeout=0.5).close()
            return
        except OSError:
            time.sleep(0.2)
    raise AssertionError("did not start listening on 43278")


def check_contract(meta):
    """The HEART Basic contract every HTTP template must meet."""
    s, h, card = get("/.well-known/heart-card.json")
    assert s == 200 and h.get("heart-version") == "1.0", (s, h)
    valid("envelope", card)
    valid("card", card["data"])
    assert card["data"]["template"] == meta["id"], f"template ID {card['data'].get('template')} != {meta['id']}"
    s, _h, pulse = get("/heart/v1/pulse")
    valid("envelope", pulse)
    valid("pulse", pulse["data"])
    assert pulse["data"]["status"] == "failing", "the simulated fault was not noticed"
    s, _h, page = get("/heart/v1/arrhythmias")
    assert page["items"], "no alert raised for the simulated fault"
    for item in page["items"]:
        valid("envelope", item)
        valid("arrhythmia", item["data"])
    alert = page["items"][0]["data"]
    assert alert["code"] == "system.main-function-lost"
    s, _h, one = get(f"/heart/v1/arrhythmias/{alert['id']}")
    assert s == 200 and one["data"]["id"] == alert["id"]
    for path, status in (("/heart/v1/arrhythmias/00000000-0000-4000-8000-000000000000", 404),
                         ("/heart/v1/components", 501), ("/heart/v1/nothing", 404)):
        s, h, body = get(path)
        assert s == status, (path, s)
        valid("problem", body)


def check_lifecycle(meta, work, proc):
    """The lifecycle hooks (API Standard 13.2 rule 3): restart and shutdown with the owner key. The key is shown once,
    at the device (here its standard error), and the file keeps only its SHA-256 (API Standard 8.2)."""
    shown = re.findall(r"owner key \(shown once[^)]*\): (\S+)", (work / "stderr.log").read_text())
    assert shown, "the owner key was not shown at the device"
    key = shown[0]
    kept = (work / meta["lifecycle"]["file"]).read_text()
    assert key not in kept and json.loads(kept)["ownerKeySha256"] == hashlib.sha256(key.encode()).hexdigest(), "only a hash is kept"
    s, _h, card = get("/.well-known/heart-card.json")
    assert "lifecycle" in card["data"]["modules"] and "lifecycle" not in card["data"], "internal Card parts shown without the key"
    s, _h, card = get("/.well-known/heart-card.json", key)
    valid("card", card["data"])
    assert card["data"]["lifecycle"]["operations"] == ["restart", "shutdown"], card["data"].get("lifecycle")
    s, _h, life = get("/heart/v1/lifecycle", key)
    valid("envelope", life)
    valid("lifecycle", life["data"])
    assert life["data"]["phase"] == "running" and life["data"]["wakeSources"] == ["local"]
    # Every lifecycle POST carries an Idempotency-Key (API Standard 5.5); a new one each time unless a test repeats one.
    post = lambda op, body, k=key, idem=None: get(f"/heart/v1/lifecycle/{op}", k, "POST", body,  # noqa: E731
                                                  {"Idempotency-Key": idem or str(uuid.uuid4())})
    proof = {"method": "remote-site", "digest": "0" * 64, "proof": base64.urlsafe_b64encode(b"{}").decode()}
    for op, body, k, status, code in (("restart", {}, None, 401, "unauthenticated"),
                                      ("reboot", {}, key, 404, "not-found"),
                                      ("sleep", {"durationSec": 600}, key, 501, "not-implemented"),
                                      ("restart", {"colour": "red"}, key, 400, "invalid-request"),
                                      ("restart", {"delaySec": 30}, key, 400, "invalid-request"),
                                      ("restart", {"operation": "shutdown"}, key, 400, "invalid-request"),
                                      ("restart", {"mode": "force"}, key, 403, "presence-required"),
                                      ("shutdown", {}, key, 403, "presence-required"),
                                      ("restart", {"actionId": "not-a-uuid"}, key, 400, "invalid-request"),
                                      ("restart", {"presence": proof}, key, 400, "invalid-request"),
                                      ("restart", {"actionId": str(uuid.uuid4()), "presence": {"method": "remote-site"}}, key, 400, "invalid-request"),
                                      ("restart", {"mode": "force", "actionId": str(uuid.uuid4()), "presence": proof}, key, 403, "presence-invalid"),
                                      ("shutdown", {"actionId": str(uuid.uuid4()), "presence": proof}, key, 403, "presence-invalid")):
        s, _h, out = post(op, body, k)
        assert (s, out.get("code")) == (status, code), (op, body, s, out)
        valid("problem", out)
    # Idempotency-Key: required on a changing POST, 8 to 255 characters.
    for headers in ({}, {"Idempotency-Key": "short"}, {"Idempotency-Key": "k" * 256}):
        s, _h, out = get("/heart/v1/lifecycle/restart", key, "POST", {}, headers)
        assert (s, out.get("code")) == (400, "invalid-request") and "Idempotency-Key" in out["detail"], (headers, s, out)
        valid("problem", out)
    # The Action operations (API Standard 2): served with lifecycle on, owner only.
    s, _h, out = get("/heart/v1/actions")
    assert s == 401, s
    s, _h, page = get("/heart/v1/actions", key)
    assert s == 200 and page["items"] == [] and page["nextCursor"] is None, page
    valid("page", page)
    for bad in ("limit=0", "limit=501", "limit=x", "cursor=nonsense"):
        s, _h, out = get(f"/heart/v1/actions?{bad}", key)
        assert (s, out.get("code")) == (400, "invalid-request"), (bad, s, out)
    s, _h, out = get("/heart/v1/actions/00000000-0000-4000-8000-000000000000/decision", key, "POST", {"decision": "deny"})
    assert (s, out.get("code")) == (404, "not-found"), (s, out)
    # A graceful restart that cannot finish in time fails, and is not forced. The client names its Action.
    (work / "busy.flag").write_text("busy\n")
    chosen, idem = str(uuid.uuid4()), str(uuid.uuid4())
    s, h, out = post("restart", {"timeoutSec": 1, "actionId": chosen.upper()}, idem=idem)
    assert s == 202 and h.get("location") == f"/heart/v1/actions/{chosen}" and out["data"]["id"] == chosen, (s, h, out)
    valid("envelope", out)
    valid("action", out["data"])
    assert out["data"]["risk"] == "write" and out["data"]["nextReachableAt"], out["data"]
    assert out["data"]["arguments"] == {"timeoutSec": 1}, "actionId and presence are not arguments"
    want = hashlib.sha256(json.dumps({"arguments": {"timeoutSec": 1}, "id": chosen, "operation": "POST /heart/v1/lifecycle/restart",
                                      "physical": False, "system": card["data"]["system"]["id"]}, separators=(",", ":"),
                                     sort_keys=True).encode()).hexdigest()
    assert out["data"]["digest"] == want, "the digest is over system, id, operation, arguments and physical"
    # A repeat with the same key and body returns the same Action and runs nothing; another body is refused.
    s, h2, again = post("restart", {"timeoutSec": 1, "actionId": chosen.upper()}, idem=idem)
    assert s == 202 and again["data"]["id"] == chosen and h2.get("location") == h["location"], (s, again)
    s, _h, out = post("restart", {"timeoutSec": 2, "actionId": chosen}, idem=idem)
    assert (s, out.get("code")) == (422, "idempotency-conflict"), (s, out)
    valid("problem", out)
    s, _h, out = post("restart", {"actionId": chosen})
    assert (s, out.get("code")) == (409, "conflict"), "an actionId already used"
    time.sleep(2.0)
    s, _h, out = get(h["location"], key)
    assert out["data"]["status"] == "failed" and "not forced" in out["data"]["error"], out["data"]
    assert proc.poll() is None
    s, _h, page = get("/heart/v1/actions", key)
    assert [i["data"]["id"] for i in page["items"]] == [chosen], "the repeat ran nothing"
    # Deciding a finished Action is a conflict; a malformed decision is invalid.
    for body, status, code in (({"decision": "maybe"}, 400, "invalid-request"), ({"decision": "deny", "x": 1}, 400, "invalid-request"),
                               ({"decision": "deny"}, 409, "conflict"), ({"decision": "cancel"}, 409, "conflict"),
                               ({"decision": "approve", "presence": proof}, 409, "conflict")):
        s, _h, out = get(f"/heart/v1/actions/{chosen}/decision", key, "POST", body)
        assert (s, out.get("code")) == (status, code), (body, s, out)
        valid("problem", out)
    (work / "busy.flag").unlink()
    # Paging: newest first, limit and an opaque cursor, nextCursor null at the end.
    for _ in range(2):
        (work / "busy.flag").write_text("busy\n")
        assert post("restart", {"timeoutSec": 1})[0] == 202
        time.sleep(1.5)
        (work / "busy.flag").unlink()
    s, _h, page = get("/heart/v1/actions", key)
    ids = [i["data"]["id"] for i in page["items"]]
    assert len(ids) == 3 and ids[-1] == chosen, ids
    seen, cursor = [], None
    while True:
        s, _h, part = get("/heart/v1/actions?limit=2" + (f"&cursor={cursor}" if cursor else ""), key)
        valid("page", part)
        seen += [i["data"]["id"] for i in part["items"]]
        cursor = part["nextCursor"]
        if cursor is None:
            break
    assert seen == ids, (seen, ids)
    s, _h, part = get("/heart/v1/actions?status=failed&limit=500", key)
    assert len(part["items"]) == 3
    # A graceful restart: the program starts again, and the Action says it is done.
    s, h, out = post("restart", {"reason": "test"})
    assert s == 202, (s, out)
    time.sleep(1.5)
    wait_port()
    time.sleep(0.5)
    s, _h, out = get(h["location"], key)
    valid("action", out["data"])
    assert out["data"]["status"] == "succeeded", out["data"]
    s, _h, pulse = get("/heart/v1/pulse")
    valid("pulse", pulse["data"])
    if not meta["lifecycle"].get("notInPlace"):   # Node starts a new process and ends the old one
        assert proc.poll() is None, "the process ended instead of restarting"


def rate(meta):
    out = pathlib.Path(tempfile.mkstemp(suffix=".json")[1])
    rc = subprocess.run([sys.executable, str(RATING / "client" / "heart_rating.py"), f"http://127.0.0.1:{PORT}",
                    "--metrics", str(RATING / "metrics" / "heart-metrics.json"), "--json", str(out)],
                   capture_output=True, text=True, timeout=120)
    if not out.read_text().strip():
        out.unlink()
        raise AssertionError(f"the HEART-Rating client gave no report: {(rc.stderr or rc.stdout)[-600:]}")
    report = json.loads(out.read_text())
    out.unlink()
    failed = [r["id"] for r in report["results"] if r["result"] == "fail"]
    return {"rating": report["rating"], "label": report["label"], "provisional": report["provisional"],
            "failed": failed, "metrics": report["metricsVersion"]}


def run_one(meta, folder, lifecycle=False):
    work = pathlib.Path(tempfile.mkdtemp(prefix=f"heart-{meta['name']}-"))
    shutil.copytree(folder, work, dirs_exist_ok=True)
    (work / "fault.flag").write_text("simulated fault\n")
    for step in meta.get("build", []):
        r = subprocess.run(step, cwd=work, capture_output=True, text=True, timeout=300)
        assert r.returncode == 0, f"build failed: {' '.join(step)}\n{r.stderr[-800:]}"
    run = meta["run"]
    if meta["binding"] == "serial-line":
        # A small device: its lines go through the bridge, which serves HEART for it.
        device = subprocess.Popen(run, cwd=work, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        proc = subprocess.Popen([sys.executable, str(ROOT / "templates" / "bridge" / "heart_bridge.py"), "--stdin"],
                                cwd=work, stdin=device.stdout, stderr=subprocess.DEVNULL)
    else:
        env = {**os.environ, **(meta["lifecycle"]["env"] if lifecycle else {})}
        err = open(work / "stderr.log", "w") if lifecycle else subprocess.DEVNULL
        device, proc = None, subprocess.Popen(run, cwd=work, stderr=err, start_new_session=True, env=env)
    try:
        wait_port()
        time.sleep(1.0)
        if lifecycle:
            check_lifecycle(meta, work, proc)
            return {"ok": True}
        check_contract(meta)
        return {"ok": True, **rate(meta)}
    finally:
        if device is None:   # the whole group, including a program a restart started again
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        for p in (proc, device):
            if p and p.poll() is None:
                try:
                    os.killpg(p.pid, signal.SIGKILL) if p is proc and device is None else p.kill()
                except ProcessLookupError:
                    pass
                p.wait()
        shutil.rmtree(work, ignore_errors=True)


def main():
    wanted = set(sys.argv[1:])
    results = {}
    for meta_file in sorted((ROOT / "templates").glob("*/template.json")):
        meta = json.loads(meta_file.read_text())
        if (wanted and meta["name"] not in wanted) or not meta.get("run"):
            continue
        missing = [t for t in meta.get("needs", []) if shutil.which(t) is None]
        if missing:
            results[meta["name"]] = {"ok": None, "skipped": f"needs {', '.join(missing)}"}
            print(f"skip  {meta['id']}  (needs {', '.join(missing)})")
            continue
        try:
            res = run_one(meta, meta_file.parent)
            if res["ok"] and meta.get("lifecycle"):
                run_one(meta, meta_file.parent, lifecycle=True)
                res["lifecycle"] = "pass"
            print(f"PASS  {meta['id']}  HEART-Rating {res['rating']} {res['label']}"
                  f"{' (provisional)' if res['provisional'] else ''}{'  failed: ' + ', '.join(res['failed']) if res['failed'] else ''}"
                  f"{'  lifecycle: pass' if res.get('lifecycle') else ''}")
        except Exception as e:  # noqa: BLE001
            res = {"ok": False, "error": str(e)[:600]}
            print(f"FAIL  {meta['id']}: {e}")
        results[meta["name"]] = {"id": meta["id"], "testedAt": time.strftime("%Y-%m-%d"), **res}
    path = ROOT / "tools" / "results.json"
    old = json.loads(path.read_text()) if path.exists() else {}
    old.update(results)
    path.write_text(json.dumps(old, indent=1, sort_keys=True) + "\n")
    sys.exit(0 if all(r.get("ok") is not False for r in results.values()) else 1)


if __name__ == "__main__":
    main()
