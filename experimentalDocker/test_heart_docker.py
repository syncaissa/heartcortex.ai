#!/usr/bin/env python3
"""End-to-end tests of Docker Engine with the HEART built in. EXPERIMENTAL.
SPDX-License-Identifier: Apache-2.0

Runs the real patched dockerd, beside Docker's own containerd and runc, in its own data root and socket (it never
touches a Docker already on the machine), makes real faults happen in real containers, and checks that the HEART
notices each one, says so only in fault codes publicly, and stops saying so when it is over. Then it compares the
patched daemon with Docker's stock dockerd of the same version: memory, start-up time, Engine API behaviour.

Usage (as root):
  python3 test_heart_docker.py --heart dockerd-heart --stock /opt/docker/dockerd --bin /opt/docker \
      --schemas specification_heartcortex/Version1/schemas/1.0 --rating heart-rating/client/heart_rating.py --metrics heart-metrics.json --out results/
Writes results.json and results.md to --out.
"""
import argparse, http.client, json, os, pathlib, shutil, signal, socket, statistics, subprocess, sys, time, urllib.request

PORT = int(os.environ.get("HEART_TEST_PORT", "43278"))
results, measures = [], {}
OUT = None


class Unix(http.client.HTTPConnection):
    def __init__(self, path, timeout=10):
        super().__init__("docker", timeout=timeout)
        self.path_ = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path_)


def engine(sock, method, path, body=None, timeout=10):
    c = Unix(sock, timeout)
    c.request(method, path, None if body is None else json.dumps(body), {"Content-Type": "application/json"} if body is not None else {})
    r = c.getresponse()
    raw = r.read()
    c.close()
    try:
        return r.status, json.loads(raw) if raw else None
    except ValueError:
        return r.status, raw.decode(errors="replace")


def heart(path, key=None, port=PORT):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers={"Authorization": f"Bearer {key}"} if key else {})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read()), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}"), dict(e.headers)


def until(check, seconds, step=0.5):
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


def record(name, ok, detail="", **extra):
    results.append({"name": name, "passed": bool(ok), "detail": str(detail)[:600], **extra})
    print(f"{'PASS' if ok else 'FAIL'}  {name}{'  ' + str(detail)[:200] if detail else ''}", flush=True)


class Daemon:
    """One dockerd, in its own data root, exec root and socket."""

    def __init__(self, binary, name, bindir, driver, env=None):
        self.binary, self.name, self.bindir, self.driver = binary, name, bindir, driver
        self.base = pathlib.Path(os.environ.get("HEART_TEST_BASE", "/var/tmp")) / f"hd-{name}"
        self.sock = str(self.base / "docker.sock")
        self.env = {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}", "HEART_ADDR": f"127.0.0.1:{PORT}", "HEART_POLL": "2s", **(env or {})}
        self.proc = None

    def start(self, wait=60):
        for d in ("root", "exec"):
            (self.base / d).mkdir(parents=True, exist_ok=True)
        self.log = open(self.base / "dockerd.log", "ab")
        cmd = [self.binary, "--data-root", str(self.base / "root"), "--exec-root", str(self.base / "exec"), "-H", f"unix://{self.sock}",
               "--pidfile", str(self.base / "docker.pid"), "--iptables=false", "--ip6tables=false", "--bridge=none",
               "--storage-driver", self.driver, "--log-level", "info"]
        t0 = time.time()
        self.proc = subprocess.Popen(cmd, env=self.env, stdout=self.log, stderr=self.log, start_new_session=True)
        ok = until(lambda: self.proc.poll() is None and engine(self.sock, "GET", "/_ping")[0] == 200, wait)
        self.ready_sec = round(time.time() - t0, 2)
        return bool(ok)

    def docker(self, *args, timeout=120):
        return subprocess.run([f"{self.bindir}/docker", "-H", f"unix://{self.sock}", *args], capture_output=True, text=True, timeout=timeout, env=self.env)

    def rss_kb(self):
        return int([l for l in open(f"/proc/{self.proc.pid}/status") if l.startswith("VmRSS")][0].split()[1])

    def stop(self):
        if self.proc and self.proc.poll() is None:
            os.killpg(self.proc.pid, signal.SIGTERM)
            try:
                self.proc.wait(30)
            except subprocess.TimeoutExpired:
                os.killpg(self.proc.pid, signal.SIGKILL)
                self.proc.wait()
        subprocess.run(["umount", "-R", str(self.base / "exec")], capture_output=True)
        subprocess.run(["umount", "-R", str(self.base / "root")], capture_output=True)

    def tail(self, n=40):
        try:
            return "\n".join((self.base / "dockerd.log").read_text(errors="replace").splitlines()[-n:])
        except OSError:
            return ""


class Sidecar:
    """The HEART as its own program beside an unchanged dockerd, reading it through its socket."""

    def __init__(self, binary, daemon, env=None):
        self.binary, self.d = binary, daemon
        self.state = daemon.base / "sidecar-state"
        self.env = {**os.environ, "HEART_ADDR": f"127.0.0.1:{PORT}", "HEART_POLL": "2s", **(env or {})}
        self.proc = None

    def start(self):
        self.log = open(self.d.base / "sidecar.log", "ab")
        self.proc = subprocess.Popen([self.binary, "-engine", f"unix://{self.d.sock}", "-root", str(self.d.base / "root"), "-state", str(self.state)],
                                     env=self.env, stdout=self.log, stderr=self.log, start_new_session=True)
        return until(lambda: heart("/.well-known/heart-card.json")[0] == 200, 15)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    def rss_kb(self):
        return int([l for l in open(f"/proc/{self.proc.pid}/status") if l.startswith("VmRSS")][0].split()[1])


def pick_driver(heart_bin, bindir):
    """overlay2 where the kernel and the container allow it; vfs (no mounts) otherwise."""
    for driver in ("overlay2", "vfs"):
        d = Daemon(heart_bin, f"probe-{driver}", bindir, driver, {"HEART": "off"})
        ok = d.start(40)
        d.stop()
        shutil.rmtree(d.base, ignore_errors=True)
        if ok:
            return driver
    return None


def alerts(key=None):
    s, page, _h = heart("/heart/v1/arrhythmias", key)
    return [i["data"] for i in page.get("items", [])] if s == 200 else []


def open_kinds(key=None):
    return {a["kind"] for a in alerts(key) if a["status"] != "resolved"}


def validator(schemas):
    try:
        from jsonschema import Draft202012Validator, FormatChecker
        from referencing import Registry, Resource
    except ImportError:
        return None
    docs = {p.stem.replace(".schema", ""): json.loads(p.read_text()) for p in pathlib.Path(schemas).glob("*.json")}
    reg = Registry().with_resources([(d["$id"], Resource.from_contents(d)) for d in docs.values()])

    def valid(name, value):
        errs = [e.message for e in Draft202012Validator(docs[name], registry=reg, format_checker=FormatChecker()).iter_errors(value)]
        assert not errs, f"{name}: {errs[:2]}"
    return valid


def main():
    ap = argparse.ArgumentParser()
    for a in ("--heart", "--stock", "--bin", "--schemas", "--rating", "--metrics", "--out", "--sidecar"):
        ap.add_argument(a, required=a in ("--bin", "--out"))
    ap.add_argument("--mode", choices=("builtin", "sidecar"), default="builtin")
    args = ap.parse_args()
    side = args.mode == "sidecar"
    if side and not (args.sidecar and args.stock):
        sys.exit("--mode sidecar needs --sidecar and --stock")
    if not side and not args.heart:
        sys.exit("--mode builtin needs --heart")
    measures["mode"] = args.mode
    global OUT
    out = OUT = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    valid = validator(args.schemas) if args.schemas else None
    measures["heart_binary_bytes"] = os.path.getsize(args.sidecar if side else args.heart)
    if args.stock:
        measures["stock_binary_bytes"] = os.path.getsize(args.stock)

    driver = pick_driver(args.stock if side else args.heart, args.bin)
    measures["storage_driver"] = driver
    record("Docker's unchanged dockerd starts and answers its Engine API" if side else "The patched dockerd starts and answers its Engine API",
           driver is not None, f"storage driver {driver}")
    if not driver:
        finish(out)
        return
    d = Daemon(args.stock if side else args.heart, "sidecar" if side else "heart", args.bin, driver)
    car = Sidecar(args.sidecar, d) if side else None
    try:
        d.start()
        measures["heart_ready_sec"] = d.ready_sec
        if car:
            t0 = time.time()
            car.start()
            measures["sidecar_ready_sec"] = round(time.time() - t0, 2)
        keyfile = (car.state if car else d.base / "root" / "heart") / "owner.key"
        key = until(lambda: keyfile.read_text().strip(), 10)

        # ---- the HEART API itself
        s, card, h = until(lambda: heart("/.well-known/heart-card.json"), 15) or (0, {}, {})
        ok = s == 200 and card.get("data", {}).get("system", {}).get("id") == "com.docker.engine" and h.get("Heart-Version") == "1.0"
        record("The HEART answers on loopback once the daemon is serving: Card", ok, card.get("data", {}).get("system"))
        s, pulse, _ = heart("/heart/v1/pulse")
        record("Pulse: public view shows only the status", s == 200 and set(pulse["data"]) == {"system", "status", "sequence", "intervalSec"}, pulse.get("data"))
        s, own, _ = heart("/heart/v1/pulse", key)
        record("Pulse: the owner key adds Docker's own figures", s == 200 and "com.docker.engine" in own["data"].get("ext", {}), own.get("data", {}).get("ext"))
        if valid:
            try:
                valid("envelope", card); valid("card", card["data"]); valid("envelope", pulse); valid("pulse", pulse["data"])
                valid("envelope", own); valid("pulse", own["data"])
                for m in alerts() + alerts(key):
                    valid("arrhythmia", m)
                record("Every reply matches the published HEART schemas", True)
            except AssertionError as e:
                record("Every reply matches the published HEART schemas", False, e)
        record("Unknown paths: 501 for a known module, 404 otherwise", heart("/heart/v1/components")[0] == 501 and heart("/heart/v1/nothing")[0] == 404)
        record("A wrong key is refused", heart("/heart/v1/pulse", "wrong")[0] == 401)
        s, body = engine(d.sock, "GET", "/heart/v1/pulse")
        record("The Engine API itself is unchanged: it does not serve HEART paths", s == 404, s)
        if args.rating:
            rep = out / "heart-rating.json"
            subprocess.run([sys.executable, args.rating, f"http://127.0.0.1:{PORT}", "--metrics", args.metrics, "--json", str(rep)],
                           capture_output=True, text=True, timeout=300)
            try:
                r = json.loads(rep.read_text())
                failed = [x["id"] for x in r["results"] if x["result"] == "fail"]
                measures["heart_rating"] = {"rating": r["rating"], "label": r["label"], "provisional": r["provisional"], "failed": failed}
                record("HEART-Rating client", r["rating"] is not None, f"{r['rating']} {r['label']}, failed: {failed}")
            except (OSError, ValueError, KeyError) as e:
                record("HEART-Rating client", False, e)

        # ---- real containers, real faults
        pull = d.docker("pull", "busybox:1.37", timeout=300)
        run = d.docker("run", "--rm", "--network", "none", "busybox:1.37", "true")
        can_run = pull.returncode == 0 and run.returncode == 0
        measures["containers_can_run"] = can_run
        record("Containers run under " + ("Docker's unchanged daemon" if measures.get("mode") == "sidecar" else "the patched daemon"), can_run, (pull.stderr + run.stderr)[-400:])
        if can_run:
            faults = [
                ("restart-loop", ["run", "-d", "--name", "ht-c1-r7q", "--network", "none", "--restart", "always", "busybox:1.37", "sh", "-c", "sleep 1; exit 3"],
                 "com.docker.engine.restart-loop", "system.main-function-degraded", 120),
                ("out of memory", ["run", "-d", "--name", "ht-c2-m4z", "--network", "none", "-m", "16m", "--memory-swap", "16m", "busybox:1.37",
                                   "tail", "/dev/zero"], "com.docker.engine.oom-killed", "performance.memory-exhausted", 90),
                ("failing health check", ["run", "-d", "--name", "ht-c3-h9k", "--network", "none", "--health-cmd", "false", "--health-interval", "1s",
                                          "--health-retries", "1", "busybox:1.37", "sleep", "600"], "com.docker.engine.container-unhealthy", "system.main-function-degraded", 60),
            ]
            for label, cmd, kind, code, limit in faults:
                t0 = time.time()
                r = d.docker(*cmd)
                seen = until(lambda: kind in open_kinds(), limit, 0.25)
                secs = round(time.time() - t0, 1)
                measures[f"notice_sec_{kind.rsplit('.', 1)[1]}"] = secs if seen else None
                public = json.dumps(alerts())
                private = json.dumps(alerts(key))
                code_ok = any(a["kind"] == kind and a["code"] == code for a in alerts())
                name = cmd[cmd.index("--name") + 1]
                why = ""
                if not seen:
                    st = d.docker("inspect", "-f", "status={{.State.Status}} oomKilled={{.State.OOMKilled}} exit={{.State.ExitCode}} restarts={{.RestartCount}}", cmd[cmd.index("--name") + 1])
                    why = f"not seen; run rc={r.returncode} {r.stderr.strip()[-120:]}; {st.stdout.strip()}; open={sorted(open_kinds())}"
                record(f"Fault noticed: {label} -> {code}", bool(seen) and code_ok and r.returncode == 0, f"after {secs} s" if seen else why, seconds=secs)
                record(f"Privacy: the public view of the {label} names no container; the owner's does",
                       name not in public and "explanation" not in public and name in private)
            s, p, _ = heart("/heart/v1/pulse")
            record("While faults are open the Pulse says degraded", p["data"]["status"] == "degraded", p["data"]["status"])
            t0 = time.time()
            d.docker("rm", "-f", "ht-c1-r7q", "ht-c2-m4z", "ht-c3-h9k")
            # The disk under the data root may really be nearly full (it is on a small machine): that alert is true, and stays.
            disk = "com.docker.engine.disk-nearly-full"
            gone = until(lambda: not (open_kinds() - {disk}) and heart("/heart/v1/pulse")[1]["data"]["status"] == ("degraded" if disk in open_kinds() else "healthy"), 60)
            note = " (the real disk alert stays open: the disk is nearly full)" if disk in open_kinds() else ""
            record("When the containers are gone, every container alert resolves, and the Pulse follows", bool(gone), f"after {round(time.time() - t0, 1)} s{note}")
            measures["real_disk_alert_open"] = disk in open_kinds()

        # ---- Pulse latency
        lat = []
        for _ in range(300):
            t = time.perf_counter()
            heart("/heart/v1/pulse")
            lat.append((time.perf_counter() - t) * 1000)
        lat.sort()
        measures["pulse_ms_p50"], measures["pulse_ms_p95"] = round(statistics.median(lat), 2), round(lat[int(len(lat) * 0.95)], 2)
        time.sleep(10)
        if not car:
            measures["heart_rss_kb_idle"] = d.rss_kb()
        else:
            measures["sidecar_rss_kb_idle"] = car.rss_kb()
            measures["stock_rss_kb_idle"] = d.rss_kb()
            sidecar_checks(d, car, args, driver)
    finally:
        if car:
            car.stop()
        d.stop()
        hdlog = d.tail(200)
        (out / ("dockerd-stock.log" if car else "dockerd-heart.log")).write_text(hdlog)
        if car:
            (out / "sidecar.log").write_text((d.base / "sidecar.log").read_text(errors="replace")[-20000:])
    if car:
        finish(out)
        return

    # ---- the disk check, with its threshold lowered so it trips
    disk = Daemon(args.heart, "heart", args.bin, driver, {"HEART_DISK_PERCENT": "1"})
    try:
        disk.start()
        seen = until(lambda: "com.docker.engine.disk-nearly-full" in open_kinds(), 30)
        record("Disk: storage.nearly-full when the disk under the data root passes the threshold (lowered to 1% to trip it)", bool(seen))
    finally:
        disk.stop()

    # ---- HEART=off, and the same daemon without a HEART
    off = Daemon(args.heart, "heart", args.bin, driver, {"HEART": "off"})
    try:
        off.start()
        closed = until(lambda: socket.socket().connect_ex(("127.0.0.1", PORT)) != 0, 5)
        record("HEART=off: no HEART port, and the Engine works as usual", bool(closed) and engine(off.sock, "GET", "/_ping")[0] == 200)
        time.sleep(10)
        measures["heart_off_rss_kb_idle"] = off.rss_kb()
        measures["heart_off_ready_sec"] = off.ready_sec
    finally:
        off.stop()
    if args.stock:
        stock = Daemon(args.stock, "stock", args.bin, driver)
        try:
            ok = stock.start()
            record("Docker's stock dockerd of the same version runs the same way, for comparison", ok, stock.tail(5) if not ok else "")
            if ok:
                measures["stock_ready_sec"] = stock.ready_sec
                time.sleep(10)
                measures["stock_rss_kb_idle"] = stock.rss_kb()
        finally:
            stock.stop()
    finish(out)


def sidecar_checks(d, car, args, driver):
    """What only a sidecar can show: it outlives the daemon, and the daemon does not need it."""
    lost = "com.docker.engine.api-down"
    # Docker stops: the sidecar says so.
    t0 = time.time()
    d.stop()
    seen = until(lambda: lost in open_kinds() and heart("/heart/v1/pulse")[1]["data"]["status"] == "failing", 60)
    measures["notice_sec_engine-down"] = round(time.time() - t0, 1) if seen else None
    record("Docker stops: the sidecar reports system.main-function-lost, and the Pulse says failing",
           bool(seen) and any(a["kind"] == lost and a["code"] == "system.main-function-lost" for a in alerts()), f"after {measures['notice_sec_engine-down']} s")
    # Docker comes back: the sidecar sees it, and follows its events again.
    t0 = time.time()
    d.start()
    back = until(lambda: lost not in open_kinds(), 60)
    record("Docker comes back: the alert resolves", bool(back), f"after {round(time.time() - t0, 1)} s")
    d.docker("run", "-d", "--name", "ht-c4-x2v", "--network", "none", "--restart", "always", "busybox:1.37", "sh", "-c", "sleep 1; exit 3")
    again = until(lambda: "com.docker.engine.restart-loop" in open_kinds(), 120, 0.25)
    record("After the restart the sidecar follows Docker's events again: a new restart loop is noticed", bool(again))
    d.docker("rm", "-f", "ht-c4-x2v")
    until(lambda: "com.docker.engine.restart-loop" not in open_kinds(), 30)
    # The disk check, with its threshold lowered so it trips.
    car.stop()
    disk = Sidecar(car.binary, d, {"HEART_DISK_PERCENT": "1"})
    disk.start()
    seen = until(lambda: "com.docker.engine.disk-nearly-full" in open_kinds(), 30)
    record("Disk: storage.nearly-full when the disk under the data root passes the threshold (lowered to 1% to trip it)", bool(seen))
    # The sidecar stops: Docker and its containers do not notice.
    d.docker("run", "-d", "--name", "ht-c5-k8w", "--network", "none", "busybox:1.37", "sleep", "300")
    disk.stop()
    closed = until(lambda: socket.socket().connect_ex(("127.0.0.1", PORT)) != 0, 5)
    st = d.docker("inspect", "-f", "{{.State.Status}}", "ht-c5-k8w").stdout.strip()
    record("The sidecar stops: its port closes, and Docker and its containers carry on", bool(closed) and st == "running" and engine(d.sock, "GET", "/_ping")[0] == 200, st)
    d.docker("rm", "-f", "ht-c5-k8w")
    car.proc = disk.proc


def finish(out):
    passed = sum(r["passed"] for r in results)
    doc = {"passed": passed, "total": len(results), "measures": measures, "tests": results, "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (out / "results.json").write_text(json.dumps(doc, indent=1) + "\n")
    lines = [f"# Docker Engine with the HEART built in: results", "", f"{passed} of {len(results)} checks passed ({doc['when']}).", "",
             "| Check | Result | Detail |", "|---|---|---|"]
    lines += [f"| {r['name']} | {'pass' if r['passed'] else 'FAIL'} | {r['detail'].replace('|', '/')[:160]} |" for r in results]
    lines += ["", "| Measure | Value |", "|---|---|"] + [f"| {k} | {v} |" for k, v in measures.items()]
    (out / "results.md").write_text("\n".join(lines) + "\n")
    print(f"\n{passed}/{len(results)} passed")
    print(json.dumps(measures, indent=1))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001  a crash is a result too: record it and write what we have
        import traceback
        record("The test run finished without an unexpected error", False, f"{e!r} {traceback.format_exc()[-400:]}")
        if OUT:
            finish(OUT)
        sys.exit(1)
