#!/usr/bin/env python3
"""End-to-end test of hazardous commands and stop requests (API Standard 6.3 rule 6, 13.2 rule 25; Part 6,
Sections 9.3 and 9.4).

The real heartd drives a simulated Modbus machine: a pallet lift (`hazardous`, two people, the `forklift`
qualification, the precondition "nobody in the zone" read live from a register). Its [safety] section passes stop
requests to a file the test's "controller" answers, and reads the safety system's state from another file, as a
controller would. Then:
  1. approval arms, never sends; a late fire lapses; only the second approver fires, in time (P6-HAZ-ARM, P6-TWO-PERSON);
  2. a person in the zone refuses arming and firing (P6-PRECOND); a person without the qualification is refused;
  3. nothing automatic may reach it (P6-HAZ-NOAUTO);
  4. a stop request goes through with no approval and no control, while autonomy is stopped (P6-STOP-PASS);
  5. an emergency stop and the safety system's protective stop are never released through HEART; HEART's own stop
     is released by arm and fire (P6-STOP-NORELEASE).

Usage: python conformance/safety.py [path/to/heartd]
"""
import json, subprocess, sys, threading, time, uuid
sys.argv = sys.argv[:2]
import run  # noqa: E402  shared helpers
from run import EXTRA, TMP, Client, Daemon, test, until, valid, results, presence, token, ALL  # noqa: E402
import simulator  # noqa: E402

PORT, MODBUS = EXTRA + 33, EXTRA + 34
LIFT = "com.example.robot.lift"
PEOPLE = "com.example.zone.people"
QOP = token("operator", "private", ALL, heart_qual=["forklift"])
QOP2 = token("second-operator", "private", ALL, heart_qual=["forklift"])
NOQUAL = token("operator-phone", "private", ALL)
AGENT = token("planner", "internal", "heart.read heart.invoke", kind="ai", heart_qual=["forklift"])
RULE = token("order-runner", "internal", "heart.read heart.invoke", kind="rule")
OPERATE = token("shift-lead", "internal", "heart.read heart.operate")


def main():
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ed25519", "-nodes", "-keyout", str(TMP / "key.pem"),
                    "-out", str(TMP / "cert.pem"), "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=IP:127.0.0.1,DNS:localhost"], check=True, capture_output=True)
    sim = simulator.start(MODBUS)
    sim.state.registers[100] = 0    # people in the zone
    d = Daemon("safety", port=PORT, tls=False)
    req_file, ans_file, state_file = (d.dir / n for n in ("safety-requests.jsonl", "safety-answer.json", "safety-state.json"))
    target = f"tcp:127.0.0.1:{MODBUS}:3"
    (d.dir / "custom" / "lift.json").write_text(json.dumps({
        "name": LIFT, "kind": "command", "title": "Lift a pallet", "description": "Raise the forks with a pallet.",
        "inputSchema": {"type": "object", "additionalProperties": False, "required": ["heightCm"],
                        "properties": {"heightCm": {"type": "integer", "minimum": 0, "maximum": 200}}},
        "risk": "hazardous", "privacy": "internal", "physical": True, "callers": ["human", "ai", "rule"],
        "preconditions": [{"signal": PEOPLE, "op": "==", "value": 0}],
        "approvalsRequired": 2, "requiresQualification": ["forklift"],
        "native": {"protocol": "modbus-tcp", "target": target, "request": {"function": 6, "register": 40102, "value": "{{arguments.heightCm}}"}, "timeoutMs": 1000}}))
    (d.dir / "custom" / "people.json").write_text(json.dumps({
        "name": PEOPLE, "kind": "property", "title": "People in the zone", "description": "From the safety scanner.",
        "valueSchema": {"type": "number"}, "privacy": "internal",
        "native": {"protocol": "modbus-tcp", "target": target, "request": {"function": 3, "register": 40101, "count": 1},
                   "response": {"extract": {"value": {"from": "registers[0]"}}}, "timeoutMs": 1000}}))
    (d.dir / "heartd.toml").write_text((d.dir / "heartd.toml").read_text() + f'''
[safety]
request_file = "{req_file}"
answer_file = "{ans_file}"
answer_ms = 2000
state_file = "{state_file}"
arm_window_sec = 5
''')
    stop_controller = threading.Event()
    seen = {"n": 0}

    def controller():
        """The machine's controller: answers each request it is given."""
        while not stop_controller.is_set():
            lines = req_file.read_text().splitlines() if req_file.exists() else []
            if len(lines) > seen["n"]:
                seen["n"] = len(lines)
                last = json.loads(lines[-1])
                said = "Stopped in 0.4 s" if last["action"] == "stop" else "Released"
                ans_file.write_text(json.dumps({"ok": True, "controller": said}))
            time.sleep(0.02)

    threading.Thread(target=controller, daemon=True).start()
    d.start(PORT)
    c = Client(PORT, tls=False)
    lifts = lambda: [w for w in sim.state.writes if w[0] == 101]  # noqa: E731

    def action(aid):
        return c.call("GET", f"/heart/v1/actions/{aid}", auth=QOP)[1]["data"]

    def ask(height=120, auth=AGENT):
        s, m, _r = c.call("POST", f"/heart/v1/capabilities/{LIFT}/invoke", {"arguments": {"heightCm": height}}, auth)
        return s, m

    def approve(aid, auth, who):
        digest = action(aid)["digest"]
        return c.call("POST", f"/heart/v1/actions/{aid}/decision", {"decision": "approve", "presence": presence(digest, who)}, auth)

    def fire(aid, auth, who):
        digest = action(aid)["digest"]
        return c.call("POST", f"/heart/v1/actions/{aid}/execute", {"presence": presence(digest, who)}, auth)

    def armed():
        s, m = ask()
        assert s == 202 and m["data"]["risk"] == "hazardous", (s, m)
        aid = m["data"]["id"]
        s, m, _r = approve(aid, QOP2, "second-operator")
        assert s == 202 and m["data"]["status"] == "awaiting-approval", ("one approval is not enough", s, m)
        s, m, _r = approve(aid, QOP, "operator")
        assert s == 202 and m["data"]["status"] == "armed", (s, m)
        return aid

    try:
        @test("Safety: the Card offers it with an arm window; the public view shows only whether it is stopped")
        def _():
            card = c.call("GET", "/heart/v1/card", auth=QOP)[1]["data"]
            assert "safety" in card["modules"] and card["limits"]["armWindowSec"] == 5, card.get("limits")
            s, m, _r = c.call("GET", "/heart/v1/safety", auth=QOP)
            assert s == 200 and m["type"] == "heart.safety" and m["data"]["stopped"] is False, m
            valid("safety", m["data"])
            pub = c.call("GET", "/heart/v1/safety")[1]["data"]
            assert set(pub) == {"stopped"}, pub

        @test("Hazardous: approval arms and sends nothing; a late fire lapses; only the second approver fires, in time (P6-HAZ-ARM, P6-TWO-PERSON)")
        def _():
            aid = armed()
            a = action(aid)
            assert a["wouldSend"]["request"]["register"] == 40102 and len(a["approvals"]) == 2, a
            valid("action", a)
            assert lifts() == [], "nothing is sent when armed"
            time.sleep(5.2)
            s, e, _r = fire(aid, QOP, "operator")
            assert s == 409 and e["code"] == "arm-expired", (s, e)
            assert action(aid)["status"] == "expired" and lifts() == []
            aid = armed()
            s, e, _r = fire(aid, QOP2, "second-operator")
            assert s == 403, ("the first approver may not fire", s, e)
            s, m, _r = fire(aid, QOP, "operator")
            assert s < 300, (s, m)
            until(lambda: lifts() == [(101, 120)], 5)

        @test("Hazardous: a person in the zone refuses arming and firing; without the qualification nobody may ask or approve (P6-PRECOND)")
        def _():
            sim.state.registers[100] = 1
            s, m = ask()
            aid = m["data"]["id"]
            approve(aid, QOP2, "second-operator")
            s, e, _r = approve(aid, QOP, "operator")
            assert s == 409 and e["code"] == "precondition-failed", (s, e)
            sim.state.registers[100] = 0
            aid = armed()
            sim.state.registers[100] = 2
            s, e, _r = fire(aid, QOP, "operator")
            assert s == 409 and e["code"] == "precondition-failed", (s, e)
            assert action(aid)["status"] == "failed" and len(lifts()) == 1
            sim.state.registers[100] = 0
            s, e = ask(auth=NOQUAL)
            assert s == 403 and e["code"] == "not-qualified", (s, e)

        @test("Hazardous: nothing automatic reaches it: a rule is refused, and no allowlist entry or batch may name it (P6-HAZ-NOAUTO)")
        def _():
            s, e = ask(auth=RULE)
            assert s == 403 and e["code"] == "capability-not-allowed", (s, e)
            s, e, _r = c.call("PUT", "/heart/v1/tending/allowlist", {"allowlist": [{"target": LIFT, "initiators": ["rule"]}]}, QOP)
            assert s == 400, (s, e)
            assert len(lifts()) == 1

        @test("Safety: a stop request goes through at once with no approval and no control, while autonomy is stopped (P6-STOP-PASS)")
        def _():
            assert c.call("POST", "/heart/v1/tending/stop", {}, QOP)[0] == 200
            s, m, _r = c.call("POST", "/heart/v1/safety/stop", {"category": 0, "reason": "Tote in aisle 14"}, OPERATE)
            assert s == 200 and m["data"]["heartStop"]["state"] == "stopped" and m["data"]["stopped"] is True, (s, m)
            assert m["data"]["heartStop"]["controller"] == "Stopped in 0.4 s"
            last = json.loads([x for x in req_file.read_text().split("\n")[:-1] if x.strip()][-1])
            assert last == {"action": "stop", "category": 0, "reason": "Tote in aisle 14"}, last

        @test("Safety: an e-stop and the scanner's protective stop are never released through HEART; HEART's own stop is released by arm and fire (P6-STOP-NORELEASE)")
        def _():
            state_file.write_text(json.dumps({"estop": True}))
            until(lambda: c.call("GET", "/heart/v1/safety", auth=QOP)[1]["data"]["estop"] is True, 3)
            s, e, _r = c.call("POST", "/heart/v1/safety/release", {}, QOP)
            assert s == 409 and e["code"] == "conflict", (s, e)
            state_file.write_text(json.dumps({"estop": False, "protectiveStop": {"active": True, "source": "safety scanner"}}))
            until(lambda: c.call("GET", "/heart/v1/safety", auth=QOP)[1]["data"].get("protectiveStop", {}).get("active") is True, 3)
            assert c.call("POST", "/heart/v1/safety/release", {}, QOP)[0] == 409
            state_file.write_text(json.dumps({"estop": False, "protectiveStop": {"active": False}}))
            until(lambda: c.call("GET", "/heart/v1/safety", auth=QOP)[1]["data"].get("protectiveStop", {}).get("active") is False, 3)
            aid = str(uuid.uuid4())
            # A person's own release, proved in the request: armed by the proof, then fired.
            body = {"actionId": aid, "presence": presence(run.digest_for(aid, "POST /heart/v1/safety/release", {}, True), "operator")}
            s, m, _r = c.call("POST", "/heart/v1/safety/release", body, QOP)
            assert s == 202 and m["data"]["status"] == "armed", (s, m)
            before = len(req_file.read_text().splitlines())
            s, m, _r = fire(aid, QOP, "operator")
            assert s < 300, (s, m)
            assert len(req_file.read_text().splitlines()) == before + 1
            st = c.call("GET", "/heart/v1/safety", auth=QOP)[1]["data"]
            assert st["heartStop"]["state"] == "released" and st["stopped"] is False, st
    finally:
        stop_controller.set()
        d.stop()
        sim.shutdown()
    passed = sum(r["passed"] for r in results)
    (run.ROOT / "conformance" / "safety-results.json").write_text(json.dumps({"passed": passed, "total": len(results), "tests": results}, indent=1) + "\n")
    print(f"\n{passed}/{len(results)} passed")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
