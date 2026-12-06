#!/usr/bin/env python3
"""The air-conditioner case study, end to end, with no model.

Reproduces the table "Tested results of the AC controller" in the HEART paper: the real heartd runs the example in
examples/ac-controller beside a simulated control board (Modbus TCP), and this script sends the plain-language
requests of the table, an out-of-range setpoint, six compressor starts through the host feed, and stops and restarts
the board.

Usage, from heart-core-rs/:  python3 conformance/case_ac_controller.py [path/to/heartd]
Needs: pip install cryptography. Takes about 1 to 2 minutes. Uses ports 23310 (heartd) and 23311 (the board).
SPDX-License-Identifier: Apache-2.0
"""
import base64, http.client, json, pathlib, shutil, socket, subprocess, sys, tempfile, time, uuid
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "examples" / "pump-station"))
import simulator  # noqa: E402  a small Modbus TCP server; any register map will do

BIN = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "target" / "debug" / "heartd").resolve()
PORT, BOARD = 23310, 23311
EXAMPLE = ROOT / "examples" / "ac-controller"
SYSTEM = json.loads((EXAMPLE / "card.json").read_text())["system"]["id"]
KEY = Ed25519PrivateKey.generate()
results = []


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def token(sub, clearance, scope, kind="human"):
    head = b64(json.dumps({"alg": "EdDSA", "typ": "JWT"}).encode())
    body = b64(json.dumps({"sub": sub, "iss": "dev", "exp": int(time.time()) + 3600, "scope": scope, "aud": SYSTEM,
                           "heart_clearance": clearance, "heart_caller": kind}).encode())
    return f"{head}.{body}.{b64(KEY.sign(f'{head}.{body}'.encode()))}"


OWNER = token("homeowner", "internal", "heart.read heart.ask heart.invoke")


def call(method, path, body=None, auth=OWNER):
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=15)
    h = {"Authorization": f"Bearer {auth}"} if auth else {}
    if method == "POST":
        h["Idempotency-Key"] = str(uuid.uuid4())
    data = None if body is None else json.dumps(body)
    if data:
        h["Content-Type"] = "application/json"
    conn.request(method, path, data, h)
    r = conn.getresponse()
    raw = r.read()
    conn.close()
    return r.status, (json.loads(raw) if raw else None)


def until(check, seconds):
    end = time.time() + seconds
    while time.time() < end:
        v = check()
        if v:
            return v
        time.sleep(0.2)
    return None


def check(name):
    def run(fn):
        started = time.time()
        try:
            detail = fn()
            results.append(True)
            print(f"PASS  {name}  ({time.time() - started:.1f}s){'  ' + detail if detail else ''}")
        except Exception as e:  # noqa: BLE001  report and go on
            results.append(False)
            print(f"FAIL  {name}: {e}")
        return fn
    return run


def open_alerts():
    s, page = call("GET", "/heart/v1/arrhythmias")
    assert s == 200, (s, page)
    return [i["data"] for i in page["items"] if i["data"].get("status", "open") == "open"]


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="heart-ac-"))
    shutil.copytree(EXAMPLE / "custom", tmp / "custom")
    for f in ("card.json", "rules.json"):
        shutil.copy(EXAMPLE / f, tmp / f)
    for f in (tmp / "custom").glob("*.json"):  # the board listens on BOARD, not the example's 1502
        f.write_text(f.read_text().replace("tcp:127.0.0.1:1502:1", f"tcp:127.0.0.1:{BOARD}:1"))
    public = base64.b64encode(KEY.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()
    (tmp / "heartd.toml").write_text(f'''[system]
card = "card.json"
instance = "unit-1"
custom_dir = "custom"
rules = "rules.json"
[server]
bind = "127.0.0.1"
port = {PORT}
unix_socket = "heart.sock"
host_socket = "host.sock"
[auth]
issuer = "dev"
public_key = "{public}"
[storage]
state_file = "state.json"
[core]
escalate_after_sec = 600
escalate_to = "installer"
autonomy_max = 3
''')
    board = simulator.start(BOARD)
    board.state.registers.update({0: 245, 10: 0})  # register 40001: 24.5 degrees C; 40011: compressor off
    log = open(tmp / "log.txt", "ab")
    proc = subprocess.Popen([str(BIN), "run", str(tmp / "heartd.toml")], stdout=log, stderr=log)
    try:
        if not until(lambda: socket.socket().connect_ex(("127.0.0.1", PORT)) == 0, 10):
            sys.exit(f"heartd did not start; see {tmp / 'log.txt'}")

        def serve(text):
            s, b = call("POST", "/heart/v1/serve", {"text": text})
            assert s in (200, 202), (s, b)
            return b

        @check('"Set the temperature to 22": set_setpoint, celsius 22, waiting for approval')
        def _():
            n = len(board.state.writes)
            b = serve("Set the temperature to 22")
            assert b["outcome"] == "pending-approval", b
            assert b["intent"]["target"].endswith("set_setpoint") and b["intent"]["arguments"] == {"celsius": 22}, b
            assert len(board.state.writes) == n, "nothing may reach the board before approval"

        @check('"What is the room temperature?": answered at once, 24.5 C from register 40001')
        def _():
            b = serve("What is the room temperature?")
            assert b["outcome"] == "done" and "24.5" in b["answer"], b

        @check('"Turn the AC off": turn_off, waiting for approval')
        def _():
            b = serve("Turn the AC off")
            assert b["outcome"] == "pending-approval" and b["intent"]["target"].endswith("turn_off"), b

        @check('"It is too hot in here": not understood without a model')
        def _():
            b = serve("It is too hot in here")
            assert b["outcome"] == "not-understood", b

        @check("A setpoint of 35 C is refused before it reaches the board")
        def _():
            n = len(board.state.writes)
            s, b = call("POST", "/heart/v1/capabilities/com.example.hvac.set_setpoint/invoke", {"arguments": {"celsius": 35}})
            assert s in (400, 422), (s, b)
            assert len(board.state.writes) == n, "a refused value reached the board"

        @check("Six compressor starts in an hour: the short-cycling rule warns, with no network and no model")
        def _():
            with socket.socket(socket.AF_UNIX) as s:
                s.connect(str(tmp / "host.sock"))
                f = s.makefile("rw")
                for _ in range(6):
                    f.write('{"event": "compressor.started", "severity": "info"}\n')
                    f.flush()
                    assert f.readline().strip() == "ok"
            got = until(lambda: [a for a in open_alerts() if a["code"] == "com.example.hvac.short-cycling"], 10)
            assert got and got[0]["severity"] == "warning", open_alerts()

        @check("The board stops answering: an alert within seconds; cleared when the board returns")
        def _():
            board.shutdown()
            board.server_close()
            stopped = time.time()
            code = "connectivity.dependency-unreachable"
            assert until(lambda: [a for a in open_alerts() if a["code"] == code], 60), open_alerts()
            noticed = time.time() - stopped
            again = simulator.start(BOARD)
            again.state.registers.update({0: 245, 10: 0})
            back = time.time()
            cleared = until(lambda: not [a for a in open_alerts() if a["code"] == code], 90)
            again.shutdown()
            assert cleared, f"still open {time.time() - back:.0f} s after the board returned: {open_alerts()}"
            return f"noticed after {noticed:.1f} s, cleared {time.time() - back:.1f} s after the board returned"
    finally:
        proc.kill()
        proc.wait()
    print(f"\n{sum(results)}/{len(results)} passed")
    if all(results):
        shutil.rmtree(tmp, ignore_errors=True)
    else:
        print(f"heartd's log: {tmp / 'log.txt'}")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
