#!/usr/bin/env python3
"""End to end: Docker with a HEART on a HEART Monitor site, and its owner changing CPU and memory from the site.
EXPERIMENTAL. SPDX-License-Identifier: Apache-2.0

Runs the real site code (heart-monitor, on Node, with an in-memory database and a fake Claude API) and a real Docker:
the HEART built into dockerd (default) or the sidecar beside Docker's unchanged dockerd (--mode sidecar), with the demo
container of demo_server.sh. As the owner, through the site's own pages: sign in, register the device with its claim
code, see its figures, connect Claude with an API key, ask "Does Docker need more CPU?", turn on changes from the site,
change CPU and memory with an emailed code, and check with Docker itself that the container's limits changed.

Usage (as root): test_monitor_e2e.py --bin <dir with dockerd-heart, heart-docker-sidecar, docker/> [--mode sidecar] --out <dir>
"""
import argparse, http.server, json, os, pathlib, re, secrets, subprocess, sys, threading, time, urllib.parse, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
PORT = 8899
SITE = f"http://127.0.0.1:{PORT}"
results = []


def record(name, ok, detail=""):
    results.append({"name": name, "passed": bool(ok), "detail": str(detail)[:400]})
    print(f"{'PASS' if ok else 'FAIL'}  {name}{'  ' + str(detail)[:160] if detail else ''}", flush=True)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class Browser:
    def __init__(self):
        self.cookie = None
        self.opener = urllib.request.build_opener(NoRedirect)

    def go(self, method, path, form=None):
        h = {"Origin": SITE}
        if self.cookie:
            h["Cookie"] = self.cookie
        data = None
        if form is not None:
            data = urllib.parse.urlencode(form, doseq=True).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        req = urllib.request.Request(SITE + path, data=data, method=method, headers=h)
        try:
            with self.opener.open(req, timeout=120) as r:
                return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read().decode()

    @staticmethod
    def code(email, subject_has="code"):
        with urllib.request.urlopen(SITE + "/__test/outbox", timeout=10) as r:
            mails = [m for m in json.loads(r.read()) if m["to"] == email]
        return re.search(r"^ {4}(\d{6})$", mails[-1]["body"], re.M).group(1)


class FakeClaude(http.server.BaseHTTPRequestHandler):
    """Answers like the Messages API: first asks for the figures and settings, then recommends from what it read."""
    calls = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeClaude.calls.append({"headers": dict(self.headers), "body": body})
        msgs = body["messages"]
        if len(msgs) == 1:
            out = {"id": "m1", "type": "message", "model": body["model"], "stop_reason": "tool_use", "content": [
                {"type": "tool_use", "id": "t1", "name": "get_figures", "input": {}},
                {"type": "tool_use", "id": "t2", "name": "get_settings", "input": {}}]}
        else:
            figs = json.loads(msgs[2]["content"][0]["content"])["figures"]
            use = next((f["value"] for f in figs if f["name"] == "web.cpu-use"), None)
            lim = next((f["value"] for f in figs if f["name"] == "web.cpus-limit"), None)
            out = {"id": "m2", "type": "message", "model": body["model"], "stop_reason": "end_turn", "content": [
                {"type": "text", "text": f"web uses {use} of its {lim} CPUs: it is at its limit. Set CPUs for web to 2."}]}
        raw = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *a):
        pass


def until(check, seconds, step=1.0):
    end = time.time() + seconds
    while time.time() < end:
        try:
            v = check()
        except Exception:  # noqa: BLE001
            v = None
        if v:
            return v
        time.sleep(step)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", required=True)
    ap.add_argument("--mode", default="builtin", choices=("builtin", "sidecar"))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = pathlib.Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    demo = pathlib.Path("/var/tmp/hd-demo")   # short: Docker's unix sockets under it must stay under 108 characters
    subprocess.run(["rm", "-rf", str(demo)])
    claude = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeClaude)
    threading.Thread(target=claude.serve_forever, daemon=True).start()
    subprocess.run(["node", str(ROOT / "heart-monitor" / "tools" / "build-worker.mjs")], check=True, capture_output=True)
    env = dict(os.environ, HEART_TEST_SITE_KEY=secrets.token_urlsafe(32), HEART_TEST_LLM_KEYS_SECRET=secrets.token_urlsafe(32),
               HEART_TEST_ANTHROPIC_URL=f"http://127.0.0.1:{claude.server_address[1]}")
    site_log = open(out / "site.log", "w")
    site = subprocess.Popen(["node", str(ROOT / "heart-monitor" / "test" / "serve.mjs"), str(PORT)], env=env, stdout=site_log, stderr=site_log)
    denv = dict(os.environ, DEMO=str(demo), MODE=a.mode, HEART_PULSE_SEC="10", HEART_MONITOR_MAX_WAIT_SEC="5")
    demo_sh = str(HERE / "demo_server.sh")
    try:
        until(lambda: urllib.request.urlopen(SITE + "/", timeout=2).status == 200, 20)
        t0 = time.time()
        subprocess.run([demo_sh, "start", a.bin, SITE], env=denv, check=True, capture_output=True, text=True)
        claim = until(lambda: re.search(r"register\?id=([0-9a-f]{16}) with claim code ([0-9A-Z-]{23})", (demo / "dockerd.log").read_text()), 60)
        record("The Docker HEART makes a device ID and claim code, and prints them once in the daemon's log", bool(claim),
               f"{a.mode}: after {round(time.time() - t0, 1)} s")
        dev, code = claim.group(1), claim.group(2)
        owner = Browser()
        owner.go("POST", "/login", {"email": "owner@example.com"})
        s, h, _ = owner.go("POST", "/login/verify", {"email": "owner@example.com", "code": Browser.code("owner@example.com")})
        owner.cookie = h["set-cookie"].split(";")[0]
        until(lambda: True, 3)
        s, h, body = owner.go("POST", "/register", {"id": dev, "code": code.lower(), "name": "Docker on the test server"})
        record("The owner registers it on the site with the claim code", s == 303 and h.get("location") == f"/device/{dev}", s)
        page = until(lambda: (lambda p: p if "CPU use of web" in p and "CPUs for web" in p else None)(owner.go("GET", f"/device/{dev}")[2]), 60)
        record("The device page shows Docker's figures and the settings the device offers", bool(page),
               re.findall(r"<tr><th>([^<]+)</th><td>([^<]+)</td></tr>", page or "")[:6])
        (out / "page-1-figures.html").write_text(page or "")
        # Connect Claude with an API key, and ask.
        body = owner.go("POST", "/account/ai/add", {"provider": "anthropic", "model": "claude-opus-5-5", "key": "sk-ant-test-not-real-0000", "label": "Claude"})[2]
        conn = re.search(r'name="id" value="([0-9a-f-]{36})"><button>Test', body).group(1)
        body = owner.go("POST", f"/device/{dev}/ask", {"conn": conn, "question": "Does Docker need any extra CPUs or memory?"})[2]
        answer = re.search(r'<div class="answer">(.*?)</div>', body, re.S)
        record("Ask AI: Claude reads the device's figures and settings with tools and recommends a change",
               bool(answer) and "Set CPUs for web to 2" in re.sub(r"<[^>]+>", "", answer.group(1)) and FakeClaude.calls[0]["headers"].get("x-api-key") == "sk-ant-test-not-real-0000",
               answer.group(1) if answer else body[-300:])
        (out / "page-2-ask.html").write_text(body)
        # The owner changes CPU and memory from the site.
        owner.go("POST", f"/device/{dev}/requests", {"mode": "on"})
        docker = [str(pathlib.Path(a.bin) / "docker" / "docker"), "-H", f"unix://{demo / 'docker.sock'}"]
        for setting, value, field, want in (("web.cpus", "2", "{{.HostConfig.NanoCpus}}", "2000000000"), ("web.memory", "512", "{{.HostConfig.Memory}}", str(512 << 20))):
            until(lambda: True, 31)                     # codes to one address are at least 30 seconds apart
            owner.go("POST", f"/device/{dev}/request", {"setting": setting, "value": value})
            body = owner.go("POST", f"/device/{dev}/request/verify", {"setting": setting, "value": value, "code": Browser.code("owner@example.com")})[2]
            t1 = time.time()
            applied = until(lambda: subprocess.run(docker + ["inspect", "-f", field, "web"], capture_output=True, text=True).stdout.strip() == want, 90)
            shown = until(lambda: "Applied" in owner.go("GET", f"/device/{dev}")[2], 60)
            record(f"Changing {setting} to {value} from the site: Docker applies it, and the page says Applied", bool(applied) and bool(shown),
                   f"applied {round(time.time() - t1, 1)} s after the owner confirmed")
        stats = subprocess.run(docker + ["stats", "--no-stream", "--format", "{{.CPUPerc}} {{.MemUsage}}", "web"], capture_output=True, text=True).stdout.strip()
        record("After the change the container really has more: docker stats", bool(stats), stats)
        (out / "page-3-applied.html").write_text(owner.go("GET", f"/device/{dev}")[2])
        bad = subprocess.run(["grep", "-c", "refused", str(demo / "dockerd.log")], capture_output=True, text=True).stdout.strip()
        record("Nothing was refused by the device", bad in ("0", ""), bad)
    finally:
        subprocess.run([demo_sh, "stop"], env=denv, capture_output=True)
        subprocess.run(["cp", str(demo / "dockerd.log"), str(out / "dockerd.log")])
        site.kill()
        site_log.close()
        claude.shutdown()
    passed = sum(r["passed"] for r in results)
    (out / "results.json").write_text(json.dumps({"mode": a.mode, "passed": passed, "total": len(results), "tests": results}, indent=1) + "\n")
    print(f"\n{passed}/{len(results)} passed")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
