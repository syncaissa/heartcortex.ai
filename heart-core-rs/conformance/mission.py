#!/usr/bin/env python3
"""End-to-end test of missions and Action stages (API Standard 6.3 rule 8, 13.2 rule 26; Part 6, Section 9.5).

The real heartd, with [mission], [safety] and [authority], drives a simulated Modbus robot (a goto command, a dock
command guarded by a battery interlock, and a hazardous pallet lift). Its twin is a small program given the mission
on stdin. Then:
  1. a mission is checked whole before anyone is asked, and one approval with proof of presence creates it;
  2. it is simulated against the twin, touching nothing, then started: its steps run in order without asking
     again, it holds autonomy control, and every Action records its stages (P6-MISSION-ONE, P4-ACTION-STAGES);
  3. the hazardous step waits for its own approval, arming and firing by a present person (P6-MISSION-HAZARD); with
     no profile that selects pre-approved hazardous steps, a mission with one is refused (P6-MISSION-PREAPPROVED);
  4. the daemon is restarted in the middle of a mission, which goes on from its step;
  5. a failing interlock ends the mission by its onFailure, raising system.mission-failed;
  6. pause and abort need no approval.

Usage: python conformance/mission.py [path/to/heartd]
"""
import json, sys, time, uuid
sys.argv = sys.argv[:2]
import run  # noqa: E402  shared helpers
from run import EXTRA, TMP, Client, Daemon, test, until, valid, results, presence, token, ALL  # noqa: E402
import simulator  # noqa: E402
import subprocess  # noqa: E402

PORT, MODBUS = EXTRA + 35, EXTRA + 36
QOP = token("operator", "private", ALL)
QOP2 = token("second-operator", "private", ALL)
GOTO, DOCK, LIFT, BATTERY = "com.example.robot.goto", "com.example.robot.dock", "com.example.robot.lift", "com.example.robot.battery"


def stamp(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + seconds))


def main():
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ed25519", "-nodes", "-keyout", str(TMP / "key.pem"),
                    "-out", str(TMP / "cert.pem"), "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=IP:127.0.0.1,DNS:localhost"], check=True, capture_output=True)
    sim = simulator.start(MODBUS)
    sim.state.registers[200] = 80    # battery %
    d = Daemon("mission", port=PORT, tls=False)
    target = f"tcp:127.0.0.1:{MODBUS}:3"

    def command(name, register, risk, guard=None):
        c = {"name": name, "kind": "command", "title": name.rsplit(".", 1)[1], "description": "A robot command.",
             "inputSchema": {"type": "object", "additionalProperties": False, "required": ["to"], "properties": {"to": {"type": "integer"}}},
             "risk": risk, "privacy": "internal", "physical": True, "callers": ["human", "ai", "rule"],
             "native": {"protocol": "modbus-tcp", "target": target, "request": {"function": 6, "register": register, "value": "{{arguments.to}}"}, "timeoutMs": 1000}}
        if guard:
            c["guards"] = {"interlocks": [guard]}
        return c
    for i, c in enumerate([command(GOTO, 40301, "write"), command(DOCK, 40302, "write", {"signal": BATTERY, "op": ">", "value": 10}),
                           command(LIFT, 40303, "hazardous")]):
        (d.dir / "custom" / f"robot-{i}.json").write_text(json.dumps(c))
    (d.dir / "custom" / "battery.json").write_text(json.dumps({
        "name": BATTERY, "kind": "property", "title": "Battery", "description": "Charge.", "valueSchema": {"type": "number"}, "privacy": "internal",
        "native": {"protocol": "modbus-tcp", "target": target, "request": {"function": 3, "register": 40201, "count": 1},
                   "response": {"extract": {"value": {"from": "registers[0]"}}}, "timeoutMs": 1000}}))
    twin = d.dir / "twin.py"
    twin.write_text("import json, sys\nm = json.load(sys.stdin)\nprint(json.dumps({'steps': [{'ok': True, 'note': 'reaches ' + str(s['arguments'])} for s in m['steps']]}))\n")
    (d.dir / "heartd.toml").write_text((d.dir / "heartd.toml").read_text() + f'''
[mission]
twin_command = ["{sys.executable}", "{twin}"]

[safety]
request_file = "{d.dir / 'safety.jsonl'}"

[authority]
kinds = ["local", "remote", "autonomy"]
''')
    d.start(PORT)
    c = Client(PORT, tls=False)
    moves = lambda: [w for w in sim.state.writes if w[0] in (300, 301, 302)]  # noqa: E731

    def upload(steps, ends=600, extra=None):
        body = {"title": "Order 4471", "steps": steps, "endsBy": stamp(ends), **(extra or {})}
        return c.call("POST", "/heart/v1/missions", body, QOP)

    def approve(aid, auth=QOP2, who="second-operator"):
        digest = c.call("GET", f"/heart/v1/actions/{aid}", auth=QOP)[1]["data"]["digest"]
        return c.call("POST", f"/heart/v1/actions/{aid}/decision", {"decision": "approve", "presence": presence(digest, who)}, auth)

    def approved(steps, ends=600, extra=None):
        s, a, _r = upload(steps, ends, extra)
        assert s == 202 and a["data"]["status"] == "awaiting-approval" and a["data"]["risk"] == "destructive", (s, a)
        s, a, _r = approve(a["data"]["id"])
        assert s == 200, (s, a)
        return a["data"]["result"]["id"], a["data"]

    def mission(mid):
        s, m, _r = c.call("GET", f"/heart/v1/missions/{mid}", auth=QOP)
        assert s == 200 and m["type"] == "heart.mission", (s, m)
        valid("mission", m["data"])
        return m["data"]

    def ctl(mid, what, auth=QOP):
        return c.call("POST", f"/heart/v1/missions/{mid}/{what}", {}, auth)

    try:
        @test("Missions: checked whole before anyone is asked; one approval with proof of presence creates it")
        def _():
            assert "mission" in c.call("GET", "/heart/v1/card", auth=QOP)[1]["data"]["modules"]
            s, e, _r = upload([{"id": "a", "capability": "com.example.nope"}])
            assert s == 400, (s, e)
            s, e, _r = upload([{"id": "a", "capability": GOTO, "arguments": {"to": "x"}}])
            assert s == 400, (s, e)
            mid, action = approved([{"id": "go", "capability": GOTO, "arguments": {"to": 14}}])
            m = mission(mid)
            assert m["status"] == "approved" and m["actionId"] == action["id"] and m["risk"] == "write", m
            assert c.call("GET", f"/heart/v1/missions/{mid}")[1]["data"] == {"status": "approved"}, "public: only the status"
            assert moves() == []

        @test("Missions: simulated against the twin first; then each step runs in order without asking again, under autonomy control, with stages (P6-MISSION-ONE, P4-ACTION-STAGES)")
        def _():
            mid, _a = approved([{"id": "go", "capability": GOTO, "arguments": {"to": 14}},
                                {"id": "dock", "capability": DOCK, "arguments": {"to": 2}},
                                {"id": "back", "capability": GOTO, "arguments": {"to": 0}}], extra={"simulateFirst": True})
            s, e, _r = ctl(mid, "start")
            assert s == 409, ("simulate first", s, e)
            s, m, _r = c.call("POST", f"/heart/v1/missions/{mid}/simulate", {}, QOP)
            assert s == 200 and m["data"]["steps"][1]["expected"]["note"] == "reaches {'to': 2}" and moves() == [], (s, m)
            s, m, _r = ctl(mid, "start")
            assert s == 200, (s, m)
            until(lambda: mission(mid)["status"] == "completed", 10)
            assert moves() == [(300, 14), (301, 2), (300, 0)], moves()
            m = mission(mid)
            for step in m["steps"]:
                a = c.call("GET", f"/heart/v1/actions/{step['actionId']}", auth=QOP)[1]["data"]
                valid("action", a)
                assert [x["stage"] for x in a["stages"]] == ["accepted", "started", "completed"] and a["missionId"] == mid, a
            assert c.call("GET", "/heart/v1/authority", auth=QOP)[1]["data"]["state"] == "free", "control given up at the end"

        @test("Missions: a hazardous step waits for its own approval, arming and firing by a present person (P6-MISSION-HAZARD)")
        def _():
            before = len(sim.state.writes)
            mid, _a = approved([{"id": "lift", "capability": LIFT, "arguments": {"to": 40}},
                                {"id": "go", "capability": GOTO, "arguments": {"to": 3}}])
            assert mission(mid)["risk"] == "hazardous"
            ctl(mid, "start")
            step = until(lambda: (lambda s: s if s["status"] == "awaiting-approval" else None)(mission(mid)["steps"][0]), 5)
            time.sleep(0.5)
            assert len(sim.state.writes) == before, "nothing is sent for a hazardous step"
            aid = step["actionId"]
            s, a, _r = approve(aid, QOP, "operator")
            assert s == 202 and a["data"]["status"] == "armed", (s, a)
            digest = c.call("GET", f"/heart/v1/actions/{aid}", auth=QOP)[1]["data"]["digest"]
            s, a, _r = c.call("POST", f"/heart/v1/actions/{aid}/execute", {"presence": presence(digest, "operator")}, QOP)
            assert s < 300, (s, a)
            until(lambda: mission(mid)["status"] == "completed", 10)
            assert (302, 40) in sim.state.writes and (300, 3) in sim.state.writes
            # No profile here selects pre-approved hazardous steps (13.2 rule 26.9.1).
            s, e, _r = upload([{"id": "lift", "capability": LIFT, "arguments": {"to": 40}, "at": stamp(60), "validForSec": 60, "preapproved": True}])
            assert s == 400 and e["code"] == "invalid-request" and "missions.hazardousSteps" in e["detail"], (s, e)

        @test("Missions: the daemon restarts in the middle of a mission, which goes on from its step")
        def _():
            mid, _a = approved([{"id": "go", "capability": GOTO, "arguments": {"to": 5}},
                                {"id": "later", "capability": GOTO, "arguments": {"to": 6}, "at": stamp(8)}])
            ctl(mid, "start")
            until(lambda: (300, 5) in sim.state.writes, 5)
            # The first step's result is recorded before the restart: a step whose outcome
            # is unknown after a restart is never repeated (it ends failed).
            until(lambda: mission(mid)["steps"][0]["status"] == "done", 5)
            d.stop()
            assert (300, 6) not in sim.state.writes, "the later step had not run before the restart"
            d.start(PORT)
            st = mission(mid)
            assert st["status"] in ("running", "completed"), ("kept across the restart", st.get("status"), st.get("reason"), [s.get("status") for s in st["steps"]])
            until(lambda: mission(mid)["status"] == "completed", 10)
            assert (300, 6) in sim.state.writes

        @test("Missions: a failing interlock ends the mission by its onFailure, and system.mission-failed is raised")
        def _():
            sim.state.registers[200] = 5
            n = len(moves())
            mid, _a = approved([{"id": "dock", "capability": DOCK, "arguments": {"to": 2}},
                                {"id": "go", "capability": GOTO, "arguments": {"to": 9}}])
            ctl(mid, "start")
            m = until(lambda: (lambda m: m if m["status"] == "failed" else None)(mission(mid)), 5)
            assert m["steps"][0]["status"] == "failed" and len(moves()) == n, m
            alerts = c.call("GET", "/heart/v1/arrhythmias", auth=QOP)[1]["items"]
            assert any(a["data"]["code"] == "system.mission-failed" for a in alerts)
            sim.state.registers[200] = 80

        @test("Missions: pause and abort need no approval; a started mission can be aborted at once")
        def _():
            mid, _a = approved([{"id": "later", "capability": GOTO, "arguments": {"to": 7}, "at": stamp(300)}])
            ctl(mid, "start")
            agent = token("planner", "internal", "heart.read heart.tend", kind="ai")
            s, m, _r = ctl(mid, "pause", agent)
            assert s == 200 and m["data"]["status"] == "paused", (s, m)
            s, m, _r = ctl(mid, "abort", agent)
            assert s == 200 and m["data"]["status"] == "aborted", (s, m)
            assert (300, 7) not in sim.state.writes
    finally:
        d.stop()
        sim.shutdown()
    passed = sum(r["passed"] for r in results)
    (run.ROOT / "conformance" / "mission-results.json").write_text(json.dumps({"passed": passed, "total": len(results), "tests": results}, indent=1) + "\n")
    print(f"\n{passed}/{len(results)} passed")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
