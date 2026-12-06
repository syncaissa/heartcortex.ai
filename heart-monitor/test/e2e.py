#!/usr/bin/env python3
"""End to end: real templates report to the HEART Monitor site running on this machine.
Template: heart/embeddedstandard/monitor-site/v1.2611
SPDX-License-Identifier: Apache-2.0

For each template (python, esp32-full on Linux): start it with a fault and HEART_MONITOR_URL, read
its claim code from its console, sign in with an emailed code, register it through the web form, and check
that the page shows its health, recovery and the Flatline, and that only public data arrived.
Usage: python3 heart-monitor/test/e2e.py
"""
import json, os, pathlib, re, shutil, signal, subprocess, sys, tempfile, time, urllib.error, urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
SITE_PORT = 8788
SITE = f"http://127.0.0.1:{SITE_PORT}"
results = []


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


opener = urllib.request.build_opener(NoRedirect)


def http(method, path, form=None, cookie=None):
    data = urllib.parse.urlencode(form).encode() if form is not None else None
    req = urllib.request.Request(SITE + path, data=data, method=method)
    if form is not None:
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
        req.add_header("Origin", SITE)
    if cookie:
        req.add_header("Cookie", cookie)
    try:
        with opener.open(req, timeout=10) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read().decode()


def until(check, seconds=40, what="condition"):
    end = time.time() + seconds
    while time.time() < end:
        v = check()
        if v:
            return v
        time.sleep(0.5)
    raise AssertionError(f"timed out waiting for {what}")


def login(email):
    http("POST", "/login", {"email": email})
    mail = [m for m in json.loads(http("GET", "/__test/outbox")[2]) if m["to"] == email][-1]
    code = re.search(r"^ {4}(\d{6})$", mail["body"], re.M).group(1)
    s, h, _ = http("POST", "/login/verify", {"email": email, "code": code})
    assert s == 303, s
    return h["set-cookie"].split(";")[0]


def check(name, fn):
    try:
        fn()
        results.append((name, True))
        print(f"PASS  {name}")
    except Exception as e:  # noqa: BLE001
        results.append((name, False))
        print(f"FAIL  {name}: {e!r}")


def run_template(name, build, cmd, owner):
    work = pathlib.Path(tempfile.mkdtemp(prefix=f"heart-mon-{name}-"))
    src = ROOT / "heart-templates" / "templates" / name
    shutil.copytree(src, work, dirs_exist_ok=True)
    (work / "fault.flag").write_text("x")
    for step in build:
        subprocess.run(step, cwd=work, check=True)
    # The test site's clock runs ahead (it is advanced to test Flatline); the device's clock follows it, because a
    # signed decision is refused when it is more than 300 seconds old, or more than 60 seconds in the future.
    offset = json.loads(http("GET", "/__test/clock")[2])["offsetSec"]
    env = dict(os.environ, HEART_TEST_UTC_OFFSET_SEC=str(offset), HEART_MONITOR_URL=SITE, HEART_MONITOR_MAX_WAIT_SEC="2", HEART_PULSE_SEC="1", HEART_OWNER_KEY="k" * 43,
               HEART_MONITOR_APPROVALS="1", HEART_MONITOR_APPROVALS_PHYSICAL="1", HEART_LIFECYCLE="1")
    log = open(work / "stderr.log", "w")
    proc = subprocess.Popen(cmd, cwd=work, env=env, stderr=log, start_new_session=True)
    try:
        m = until(lambda: re.search(r"register this device at \S+/register\?id=([0-9a-f]{16}) with claim code ([0-9A-Z-]{23})",
                                    (work / "stderr.log").read_text()), 20, "the claim code")
        dev, code = m.group(1), m.group(2)
        ident_file = work / ("heart-monitor.json" if name == "python" else "monitor.id")
        mode = oct(ident_file.stat().st_mode & 0o777)

        def registered():
            assert mode == "0o600", f"identity file is {mode}"
            s, _, body = http("GET", f"/device/{dev}", cookie=owner)
            assert s == 404, "the page must not exist before registration"
            time.sleep(2)                       # let it say hello
            s, h, body = http("POST", "/register", {"id": dev, "code": code.lower(), "name": f"{name} test"}, cookie=owner)
            assert s == 303 and h["location"] == f"/device/{dev}", (s, body[:300])
        check(f"{name}: makes an ID and claim code, says hello, and is registered by its owner", registered)

        def failing():
            page = until(lambda: (lambda b: b if "Failing" in b and "system.main-function-lost" in b else None)(
                http("GET", f"/device/{dev}", cookie=owner)[2]), 40, "a Failing report")
            assert "The system cannot do its main job" in page
            assert http("GET", f"/device/{dev}")[0] == 404, "the page must be private"
        check(f"{name}: its page shows the fault, in plain words, to the owner only", failing)

        def recovers():
            (work / "fault.flag").unlink()
            until(lambda: "Healthy" in http("GET", f"/device/{dev}", cookie=owner)[2], 40, "a Healthy report")
            data = json.loads(http("GET", f"/v1/devices/{dev}", cookie=owner)[2])
            assert data["template"].startswith(f"heart/embeddedstandard/{name}/")
            assert data["alerts"] and data["alerts"][0]["status"] == "resolved", data["alerts"]
            assert set(data["alerts"][0]) <= {"id", "code", "severity", "status", "detectedAt", "resolvedAt"}
        check(f"{name}: recovery is reported, and only public fields arrive", recovers)

        def approves():
            s, _, _ = http("POST", f"/device/{dev}/approvals", {"mode": "on"}, cookie=owner)
            assert s == 200, s
            if name == "python":
                (work / "ask.flag").write_text("x")
            else:                                   # the owner asks the device for a physical change: it waits
                port = re.search(r'"listening": ?"127\.0\.0\.1:(\d+)"', (work / "stderr.log").read_text()).group(1)
                req = urllib.request.Request(f"http://127.0.0.1:{port}/heart/v1/properties/org.example.fan-controller.fan_speed_target",
                                             data=b'{"value": 40}', method="PUT",
                                             headers={"Content-Type": "application/json", "Authorization": "Bearer " + "k" * 43})
                try:
                    urllib.request.urlopen(req, timeout=5)
                except urllib.error.HTTPError as e:
                    assert e.code == 202, e.code
            until(lambda: "Approve…" in http("GET", f"/device/{dev}", cookie=owner)[2], 40, "the request on the device page")
            page = http("GET", f"/device/{dev}", cookie=owner)[2]
            action = re.search(r'name="action" value="([0-9a-f-]{36})"><button>Approve', page).group(1)
            http("POST", "/__test/advance?sec=31")
            http("POST", f"/device/{dev}/approve", {"action": action}, cookie=owner)
            mail = [m for m in json.loads(http("GET", "/__test/outbox")[2]) if "approve a change" in m["body"]][-1]
            code = re.search(r"^ {4}(\d{6})$", mail["body"], re.M).group(1)
            s, _, body = http("POST", f"/device/{dev}/approve/verify", {"action": action, "code": code}, cookie=owner)
            assert "Approved:" in body, body[:400]
            if name == "python":
                until(lambda: (work / "approved.flag").exists(), 40, "the change to be applied")
            else:
                def done():
                    req = urllib.request.Request(f"http://127.0.0.1:{port}/heart/v1/actions/{action}",
                                                 headers={"Authorization": "Bearer " + "k" * 43})
                    with urllib.request.urlopen(req, timeout=5) as r:
                        a = json.loads(r.read())["data"]
                    return a["status"] == "succeeded" and a["decision"]["presenceMethod"] == "remote-site"
                until(done, 40, "the device to run the approved action")
        check(f"{name}: a change the device asked about is approved by its owner on the site, with an emailed code, and applied", approves)

        def force_restart():
            port = re.search(r'"listening": ?"127\.0\.0\.1:(\d+)"', (work / "stderr.log").read_text()).group(1)
            # The owner key, as the device showed it once; only its hash is kept (API Standard 8.2).
            key = re.findall(r"owner key \(shown once[^)]*\): (\S+)", (work / "stderr.log").read_text())[0]

            def device(method, path, body=None, idem=None):
                req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method, headers={
                    "Content-Type": "application/json", "Authorization": f"Bearer {key}",
                    **({"Idempotency-Key": idem} if idem else {})},
                    data=None if body is None else json.dumps(body).encode())
                try:
                    with urllib.request.urlopen(req, timeout=5) as r:
                        return r.status, json.loads(r.read())
                except urllib.error.HTTPError as e:
                    return e.code, json.loads(e.read())
                except OSError:
                    return 0, {}
            # A non-read POST carries an Idempotency-Key (5.5). The device learns from its next
            # report reply that the owner's approvals are on; until then it refuses at once.
            tries = iter(range(1000))
            s, out = until(lambda: (lambda r: r if r[0] == 202 else None)(
                device("POST", "/heart/v1/lifecycle/restart", {"mode": "force"}, f"force-restart-{next(tries):04d}")),
                40, "the device to take a force restart to its owner")
            assert s == 202 and out["data"]["status"] == "awaiting-approval" and out["data"]["risk"] == "destructive", (s, out)
            action = out["data"]["id"]
            until(lambda: f'value="{action}"><button>Approve' in http("GET", f"/device/{dev}", cookie=owner)[2], 40,
                  "the force restart on the device page")
            assert device("GET", f"/heart/v1/actions/{action}")[1]["data"]["status"] == "awaiting-approval"
            http("POST", f"/device/{dev}/approve", {"action": action}, cookie=owner)
            mail = [m for m in json.loads(http("GET", "/__test/outbox")[2]) if "approve a change" in m["body"]][-1]
            code = re.search(r"^ {4}(\d{6})$", mail["body"], re.M).group(1)
            s, _, body = http("POST", f"/device/{dev}/approve/verify", {"action": action, "code": code}, cookie=owner)
            assert "Approved:" in body, body[:400]
            until(lambda: device("GET", f"/heart/v1/actions/{action}")[1].get("data", {}).get("status") == "succeeded", 40,
                  "the device to restart and report the Action done")
            assert proc.poll() is None
        if name == "python":
            check(f"{name}: a force restart waits for the owner's approval on the site, then the program restarts", force_restart)

        def flatline():
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            http("POST", "/__test/advance?sec=200")
            assert "Not heard from" in http("GET", f"/device/{dev}", cookie=owner)[2]
            http("POST", "/__test/sweep")
            mails = [m for m in json.loads(http("GET", "/__test/outbox")[2]) if dev in m["body"] and "approve" not in m["subject"]]
            assert len(mails) == 1 and "gone quiet" in mails[0]["subject"], mails
        check(f"{name}: when the device stops, the page shows Not heard from and the owner gets one email", flatline)
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
        log.close()
        errors = (work / "stderr.log").read_text()
        if "AddressSanitizer" in errors or "runtime error" in errors:
            print(errors[-2000:])
            results.append((f"{name}: no memory errors", False))
        shutil.rmtree(work, ignore_errors=True)


def main():
    subprocess.run(["node", str(ROOT / "heart-monitor" / "tools" / "build-worker.mjs")], check=True)
    site = subprocess.Popen(["node", str(ROOT / "heart-monitor" / "test" / "serve.mjs"), str(SITE_PORT)], stderr=subprocess.DEVNULL)
    try:
        def up():
            try:
                return http("GET", "/")[0] == 200
            except OSError:
                return False
        until(up, 15, "the site")
        owner = login("owner@example.com")
        run_template("python", [], [sys.executable, "heart.py"], owner)
        sanitize = ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"] if os.environ.get("HEART_E2E_ASAN") else []
        cc = ["cc", *sanitize, "-O2", "-std=c99", "-Wall", "-Wextra", "-Werror", "-Imain", "-o", "heart", "host/port_linux.c", "main/heart_core.c", "main/heart_ed25519.c", "-lm"]
        run_template("esp32-full", [cc], ["./heart"], owner)
    finally:
        site.kill()
        site.wait()
    passed = sum(ok for _n, ok in results)
    print(f"\n{passed}/{len(results)} passed")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    import urllib.parse  # noqa: E402
    main()
