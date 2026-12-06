#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""End to end: your own HEART Monitor server, with a simulated device, and a restart in the middle.

Starts ownMonitorServer/server.mjs with a fresh data folder, signs in with the code it prints on its console,
runs the pacemaker simulator against it, registers the device with its claim code, sees its alerts on the device
page, then stops and restarts the server and checks that the account, the session and the device were all kept.
Usage, from the project's top folder:  python3 ownMonitorServer/test_e2e.py
"""
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
PORT = 8811
SITE = f"http://127.0.0.1:{PORT}"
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


def until(check, seconds, what):
    end = time.time() + seconds
    while time.time() < end:
        try:
            v = check()
        except OSError:
            v = None
        if v:
            return v
        time.sleep(0.5)
    raise AssertionError(f"timed out waiting for {what}")


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name}{'' if ok else ': ' + detail}", flush=True)


def start_server(data, log):
    p = subprocess.Popen(["node", str(HERE / "server.mjs"), "--port", str(PORT), "--data", str(data)],
                         stdout=open(log, "a"), stderr=subprocess.STDOUT)
    until(lambda: http("GET", "/monitor")[0] == 200, 20, "the server")
    return p


def main():
    work = pathlib.Path(tempfile.mkdtemp(prefix="heart-own-monitor-"))
    data, log = work / "data", work / "server.log"
    server = start_server(data, log)
    sim = None
    try:
        check("the server answers with the HEART Monitor page", "See how your devices are doing" in http("GET", "/monitor")[2])
        check("its secrets are made once and kept private (mode 600)",
              oct((data / "secrets.json").stat().st_mode)[-3:] == "600")

        email = "me@example.org"
        http("POST", "/login", {"email": email})
        code = until(lambda: (re.findall(r"^\s*(\d{6})\s*$", log.read_text().split(f"--- email to {email}")[-1], re.M)
                              if f"--- email to {email}" in log.read_text() else [None])[0], 10, "the sign-in code on the console")
        s, h, _ = http("POST", "/login/verify", {"email": email, "code": code})
        cookie = h.get("set-cookie", "").split(";")[0]
        check("signing in with the code printed on the server's console works", s == 303 and cookie, f"status {s}")

        sim_log = work / "simulator.log"
        sim = subprocess.Popen([sys.executable, str(ROOT / "pacemakerSimulator/pacemakerSimulator.py"), "--monitor-url", SITE,
                                "--scenario", "noise", "--speed", "5", "--port", "0", "--seed", "3",
                                "--state-file", str(work / "pacemaker-monitor.json")],
                               stdout=open(sim_log, "w"), stderr=subprocess.STDOUT, cwd=work)
        m = until(lambda: re.search(r"register\?id=([0-9a-f]{16})\n\s+3\. Enter the claim code\s+([0-9A-Z-]{23})", sim_log.read_text()),
                  20, "the simulator's claim code")
        dev, claim = m.group(1), m.group(2)
        s = http("POST", "/register", {"id": dev, "code": claim, "name": "My pacemaker demo"}, cookie=cookie)[0]
        check("the device registers with its claim code", s in (200, 303), f"status {s}")
        page = until(lambda: (lambda t: t if "sensors.noisy" in t else None)(http("GET", f"/device/{dev}", cookie=cookie)[2]),
                     90, "the staged fault on the device page")
        check("its alert shows on the owner's device page", "sensors.noisy" in page)
        check("the page is private to its owner", http("GET", f"/device/{dev}")[0] in (403, 404))

        server.terminate()
        server.wait(timeout=10)
        check("the data file was written", (data / "monitor.json").exists() and (data / "monitor.json").stat().st_size > 100)
        server = start_server(data, log)
        s, _, body = http("GET", "/devices", cookie=cookie)
        check("after a restart the session, the account and the device are all still there",
              s == 200 and dev in body, f"status {s}")
        check("and the device keeps reporting", until(
            lambda: "My pacemaker demo" in http("GET", f"/device/{dev}", cookie=cookie)[2], 40, "reports after restart"))
    finally:
        if sim:
            sim.terminate()
            sim.wait(timeout=10)
        server.terminate()
        server.wait(timeout=10)
    print(f"\n{sum(results)}/{len(results)} passed  (logs in {work})")
    return 0 if results and all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
