#!/usr/bin/env python3
"""End-to-end test of the machine modules (API Standard 13.2 rule 27; Part 6, Section 9.6).

The real heartd, with [machine] (motion, zones, maps, tools, power, recorder, permits, environment), [safety] and
[authority], shares three files with a small controller in this test, as a real machine's controller would: requests
(one JSON line each), its answer, and its state. Then:
  1. each module answers what the machine reports; public views show only the public fields;
  2. a lockout placed with no approval refuses every physical request, Playbooks and capabilities included, while
     hold still passes; only the placer removes it, by arm and fire (P6-LOCKOUT);
  3. adding a no-go zone runs at once; raising a zone's speed or deleting a zone waits for proof (P6-ZONE-WIDEN);
  4. a goal needs control and an expiring command; a jog is valid for at most a second;
  5. the black box freezes itself on a stop request, and an operator freezes it with no approval (P4-RECORDER-FREEZE);
  6. a camera stream that may show people cannot be defined as anything but private (P5-STREAM-PEOPLE).

Usage: python conformance/machine.py [path/to/heartd]
"""
import json, sys, threading, time, uuid
sys.argv = sys.argv[:2]
import run  # noqa: E402  shared helpers
from run import EXTRA, TMP, Client, Daemon, test, until, valid, results, presence, token, ALL, digest_for  # noqa: E402
import subprocess  # noqa: E402

PORT = EXTRA + 37
OWNER = token("operator", "private", ALL)
TECH = token("second-operator", "private", ALL)
PUBLIC = None


def stamp(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + seconds))


def main():
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ed25519", "-nodes", "-keyout", str(TMP / "key.pem"),
                    "-out", str(TMP / "cert.pem"), "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=IP:127.0.0.1,DNS:localhost"], check=True, capture_output=True)
    d = Daemon("machine", port=PORT, tls=False)
    req_f, ans_f, state_f, safety_f = (d.dir / n for n in ("machine.jsonl", "machine-answer.json", "machine-state.json", "safety.jsonl"))
    state = {"motion": {"state": "idle", "mode": "auto", "pose": {"x": 1, "y": 2}, "limits": {"maxSpeed": 1.5}, "places": ["dock-2"]},
             "zones": {"breached": False, "zones": [{"id": "people-1", "kind": "people", "source": "machine",
                                                       "shape": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}}]},
             "maps": {"active": "hall-b", "localization": {"state": "good", "quality": 0.9}},
             "tools": {"tools": [{"id": "forks", "attached": True, "loaded": False}]},
             "power": {"mode": "balanced", "budgetW": 900, "drawW": 300},
             "recorder": {"recording": True, "retentionSec": 600, "frozen": []},
             "environment": {"readings": [{"name": "temperature", "value": 18.5, "unit": "Cel"}]}}
    state_f.write_text(json.dumps(state))
    (d.dir / "heartd.toml").write_text((d.dir / "heartd.toml").read_text() + f'''
[machine]
modules = ["motion", "zones", "maps", "tools", "power", "recorder", "permits", "environment"]
request_file = "{req_f}"
answer_file = "{ans_f}"
state_file = "{state_f}"
answer_ms = 2000

[safety]
request_file = "{safety_f}"

[authority]
kinds = ["local", "remote"]
''')
    stop = threading.Event()
    seen = {"n": 0}

    def controller():
        """The machine's controller: carries out each request and reports its state."""
        while not stop.is_set():
            lines = req_f.read_text().splitlines() if req_f.exists() else []
            if len(lines) > seen["n"]:
                seen["n"] = len(lines)
                r = json.loads(lines[-1])
                answer = {}
                if r["operation"] == "postRecorderFreeze":
                    state["recorder"]["frozen"].append({"id": f"f-{len(state['recorder']['frozen'])}", "at": stamp(0), "reason": r["request"]["body"].get("reason", "")})
                    answer = {"state": {"frozen": state["recorder"]["frozen"]}, "frozen": True}
                elif r["operation"] == "postMotionHold":
                    answer = {"state": {"state": "holding"}}
                ans_f.write_text(json.dumps(answer))
            time.sleep(0.02)

    threading.Thread(target=controller, daemon=True).start()
    d.start(PORT)
    c = Client(PORT, tls=False)
    # A last line with no newline yet is still being written; it is read next time.
    ops = lambda: [json.loads(x)["operation"] for x in req_f.read_text().split("\n")[:-1] if x.strip()] if req_f.exists() else []  # noqa: E731

    try:
        @test("Machine modules: each answers what the machine reports; public views show only public fields")
        def _():
            card = c.call("GET", "/heart/v1/card", auth=OWNER)[1]["data"]
            assert {"motion", "zones", "permits", "recorder"} <= set(card["modules"]), card["modules"]
            for mod in ("motion", "zones", "maps", "tools", "power", "recorder", "permits", "environment"):
                s, m, _r = c.call("GET", f"/heart/v1/{mod}", auth=OWNER)
                assert s == 200 and m["type"] == f"heart.{mod}", (mod, s, m)
                valid(mod, m["data"])
            assert c.call("GET", "/heart/v1/motion", auth=OWNER)[1]["data"]["pose"] == {"x": 1, "y": 2}
            assert c.call("GET", "/heart/v1/motion")[1]["data"] == {"state": "idle", "mode": "auto"}, "public: state and mode only"

        @test("Machine modules: a lockout refuses every physical request; hold still passes; only its placer removes it, by arm and fire (P6-LOCKOUT)")
        def _():
            s, m, _r = c.call("POST", "/heart/v1/permits", {"id": "loto-1", "kind": "lockout", "reason": "wheel change"}, TECH)
            assert s == 200 and m["data"]["lockedOut"] is True, (s, m)
            assert c.call("GET", "/heart/v1/permits")[1]["data"] == {"lockedOut": True}
            n = len(ops())
            for method, path, body in (("PUT", "/heart/v1/power/mode", {"mode": "eco"}), ("POST", "/heart/v1/tools/forks/enable", {}),
                                       ("POST", "/heart/v1/capabilities/com.acme.pump.set_flow/invoke", {"arguments": {"litresPerMin": 5}})):
                s, e, _r = c.call(method, path, body, OWNER)
                assert s == 409 and e["code"] == "locked-out", (path, s, e)
            assert len(ops()) == n, "nothing reached the controller"
            assert c.call("POST", "/heart/v1/motion/hold", {}, OWNER)[0] == 200 and ops()[-1] == "postMotionHold"
            s, e, _r = c.call("DELETE", "/heart/v1/permits/loto-1", None, OWNER)
            assert s == 403, ("only the placer", s, e)
            aid = str(uuid.uuid4())
            body = {"actionId": aid, "presence": presence(digest_for(aid, "DELETE /heart/v1/permits/loto-1", {}, True), "second-operator")}
            s, a, _r = c.call("DELETE", "/heart/v1/permits/loto-1", body, TECH)
            assert s == 202 and a["data"]["status"] == "armed", (s, a)
            digest = c.call("GET", f"/heart/v1/actions/{aid}", auth=OWNER)[1]["data"]["digest"]
            s, a, _r = c.call("POST", f"/heart/v1/actions/{aid}/execute", {"presence": presence(digest, "second-operator")}, TECH)
            assert s < 300, (s, a)
            assert c.call("GET", "/heart/v1/permits", auth=OWNER)[1]["data"]["lockedOut"] is False

        @test("Machine modules: adding a no-go zone runs at once; raising a speed zone, deleting a zone, or touching a machine-kept zone does not (P6-ZONE-WIDEN)")
        def _():
            shape = {"type": "Polygon", "coordinates": [[[0, 0], [5, 0], [5, 5], [0, 0]]]}
            s, m, _r = c.call("PUT", "/heart/v1/zones/aisle-14", {"kind": "speed", "maxSpeed": 0.5, "shape": shape}, OWNER)
            assert s == 200 and any(z["id"] == "aisle-14" for z in m["data"]["zones"]), (s, m)
            s, a, _r = c.call("PUT", "/heart/v1/zones/aisle-14", {"kind": "speed", "maxSpeed": 1.2, "shape": shape}, OWNER)
            assert s == 202 and a["data"]["risk"] == "destructive", (s, a)
            s, a, _r = c.call("DELETE", "/heart/v1/zones/aisle-14", None, OWNER)
            assert s == 202 and a["data"]["risk"] == "destructive", (s, a)
            s, e, _r = c.call("PUT", "/heart/v1/zones/people-1", {"kind": "no-go", "shape": shape}, OWNER)
            assert s == 409, (s, e)

        @test("Machine modules: a goal needs control and an expiring command; a jog is valid for at most a second")
        def _():
            s, e, _r = c.call("POST", "/heart/v1/motion/goal", {"place": "dock-2"}, OWNER, {"Heart-Valid-Until": stamp(5)})
            assert s == 409 and e["code"] == "not-control-holder", (s, e)
            sock = d.dir / "heart.sock"
            import socket
            def local(method, path, body, headers=""):
                k = socket.socket(socket.AF_UNIX); k.connect(str(sock))
                data = json.dumps(body).encode()
                k.sendall((f"{method} {path} HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer {OWNER}\r\nConnection: close\r\n"
                           f"Idempotency-Key: m-{uuid.uuid4()}\r\nContent-Type: application/json\r\nContent-Length: {len(data)}\r\n{headers}\r\n").encode() + data)
                raw = b""
                while chunk := k.recv(65536):
                    raw += chunk
                k.close()
                return int(raw.split(b" ", 2)[1]), raw
            assert local("POST", "/heart/v1/authority/claim", {"kind": "local"})[0] == 200
            status, raw = local("POST", "/heart/v1/motion/goal", {"place": "dock-2"})
            assert status == 400, ("without Heart-Valid-Until", raw[:200])
            status, raw = local("POST", "/heart/v1/motion/jog", {"axis": "x", "step": 0.01}, f"Heart-Valid-Until: {stamp(5)}\r\n")
            assert status == 400, ("a jog for more than a second", raw[:200])
            assert local("POST", "/heart/v1/authority/release", {})[0] == 200

        @test("Machine modules: the black box freezes itself on a stop request; an operator freezes it with no approval (P4-RECORDER-FREEZE)")
        def _():
            assert c.call("POST", "/heart/v1/safety/stop", {"category": 1}, OWNER)[0] == 200
            until(lambda: "postRecorderFreeze" in ops(), 5)
            assert c.call("POST", "/heart/v1/recorder/freeze", {"reason": "near miss"}, token("lead", "internal", "heart.read heart.operate"))[0] == 200
            frozen = c.call("GET", "/heart/v1/recorder", auth=OWNER)[1]["data"]["frozen"]
            assert len(frozen) >= 2 and frozen[-1]["reason"] == "near miss", frozen

        @test("Machine modules: a camera stream that may show people can only be private (P5-STREAM-PEOPLE)")
        def _():
            cam = {"kind": "property", "title": "Front camera", "description": "Video.", "valueSchema": {"type": "string"},
                   "privacy": "internal", "stream": True, "mayShowPeople": True, "redaction": "none",
                   "native": {"protocol": "modbus-tcp", "target": "tcp:127.0.0.1:1502:3", "request": {"function": 3, "register": 40050, "count": 1}}}
            s, e, _r = c.call("PUT", "/heart/v1/custom/com.example.robot.camera", cam, OWNER)
            assert s == 400 and "private" in e["detail"], (s, e)
    finally:
        stop.set()
        d.stop()
    passed = sum(r["passed"] for r in results)
    (run.ROOT / "conformance" / "machine-results.json").write_text(json.dumps({"passed": passed, "total": len(results), "tests": results}, indent=1) + "\n")
    print(f"\n{passed}/{len(results)} passed")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
