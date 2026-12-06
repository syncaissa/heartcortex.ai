#!/usr/bin/env python3
"""End-to-end test of product profiles (Part 8, Section 3; Part 9 P8-PROFILE-MODULES, P8-PROFILE-LIMITS).

The real heartd, with a Card that claims a Part 8 profile, over real sockets. A small controller in this test answers
the machine's requests through files, as a real controller would. Then:
  1. a configuration that breaks the profile it claims (a required module missing, a looser lease) is refused:
     `heartd check` names the requirement and the value and exits 1, and `heartd run` does not start (P8-PROFILE-MODULES,
     P8-PROFILE-LIMITS);
  2. a standard profile name heartd does not know: `heartd check` reports it and exits 1; `heartd run` starts with the
     standard's own rules;
  3. a good mobile-robot configuration passes `heartd check` (exit 0) and runs; its Card states the profile's limits
     and link-loss policy where it is silent, and a remote lease longer than 1 s is refused;
  4. under mobile-robot, POST /heart/v1/localization/reset is hazardous: an AI's request waits for a person; a
     person's proof arms it, and only a fresh proof fires it;
  5. under space, every physical request carries Heart-Valid-Until, at most maxValidSec ahead, and a stop request
     never needs one; every physical mission step states validForSec;
  6. under space, a pre-approved hazardous step (API Standard 13.2 rule 26.9; P6-MISSION-PREAPPROVED): an AI cannot
     upload one and a peer cannot simulate one; the twin's simulation gives the step its own Action, whose digest covers the step; one approval is
     not enough, the same person twice and the uploader are refused; two people leave it approved, not armed; at its
     time it fires once with nobody asked, records its stages and freezes the black box; one whose precondition
     cannot be read when it is due is not sent and follows its onFailure.

Usage: python conformance/profile.py [path/to/heartd]
"""
import hashlib, json, subprocess, sys, threading, time, uuid
sys.argv = sys.argv[:2]
import run  # noqa: E402  shared helpers
from run import EXTRA, TMP, BIN, Client, Daemon, test, results, presence, token, ALL, digest_for  # noqa: E402

PORT = EXTRA + 43
OWNER = token("operator", "private", ALL)
TECH = token("second-operator", "private", ALL)
AGENT = token("agent", "private", ALL, kind="ai")
FLEET = token("fleet-manager", "private", ALL, kind="peer")


def stamp(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + seconds))


def setup(name, profiles, sections, port):
    """A daemon directory whose Card claims `profiles`, with these extra heartd.toml sections."""
    d = Daemon(name, port=port, tls=False)
    card = json.loads((d.dir / "card.json").read_text())
    card["profiles"] = profiles
    (d.dir / "card.json").write_text(json.dumps(card))
    text = sections.replace("{dir}", str(d.dir))
    (d.dir / "heartd.toml").write_text((d.dir / "heartd.toml").read_text() + text)
    return d


def check(d):
    p = subprocess.run([str(BIN), "check", str(d.dir / "heartd.toml")], capture_output=True, text=True, timeout=30)
    return p.returncode, p.stdout + p.stderr


def refused_to_run(d):
    """`heartd run` exits with an error and never listens."""
    p = subprocess.run([str(BIN), "run", str(d.dir / "heartd.toml")], capture_output=True, text=True, timeout=30)
    return p.returncode, p.stdout + p.stderr


ROBOT = '''
[machine]
modules = ["motion", "zones", "maps", "permits"]
request_file = "{dir}/machine.jsonl"
answer_file = "{dir}/machine-answer.json"
answer_ms = 2000

[safety]
request_file = "{dir}/safety.jsonl"

[authority]
kinds = ["local", "remote", "fleet"]
on_link_loss = { fleet = "stop" }
'''

SPACE = '''
[machine]
modules = ["power", "redundancy", "recorder", "maps"]
request_file = "{dir}/machine.jsonl"
answer_file = "{dir}/machine-answer.json"
answer_ms = 2000

[safety]
request_file = "{dir}/safety.jsonl"

[mission]
twin_command = ["python3", "{dir}/twin.py"]

[authority]
kinds = ["local", "remote", "autonomy"]
'''

TWIN = "import json, sys\nm = json.load(sys.stdin)\nprint(json.dumps({'steps': [{'ok': True, 'prime': 'radio-b'} for s in m['steps']]}))\n"
PLANNER = token("planner", "private", ALL)
SWITCH = "POST /heart/v1/redundancy/radio-b/switch-to"
SNR = "com.example.rover.snr"


def controller(d, stop):
    """The machine's controller: answers each request it is sent."""
    req_f, ans_f = d.dir / "machine.jsonl", d.dir / "machine-answer.json"
    seen = 0
    while not stop.is_set():
        lines = req_f.read_text().splitlines() if req_f.exists() else []
        if len(lines) > seen:
            seen = len(lines)
            ans_f.write_text(json.dumps({}))
        time.sleep(0.02)


def ops(d):
    """The operations the daemon has sent to the controller. The daemon may be
    writing a line as this reads the file, so a last line that does not end
    with a newline yet is left for the next read."""
    f = d.dir / "machine.jsonl"
    if not f.exists():
        return []
    text = f.read_text()
    lines = text.split("\n")
    complete = lines[:-1]   # the part after the last newline is unfinished, or empty
    return [json.loads(x)["operation"] for x in complete if x.strip()]


def main():
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ed25519", "-nodes", "-keyout", str(TMP / "key.pem"),
                    "-out", str(TMP / "cert.pem"), "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=IP:127.0.0.1,DNS:localhost"], check=True, capture_output=True)
    stop = threading.Event()
    daemons = []
    try:
        @test("Profiles: a missing required module or a looser lease refuses the start, naming requirement and value (P8-PROFILE-MODULES, P8-PROFILE-LIMITS)")
        def _():
            d = setup("profile-modules", ["mobile-robot"], ROBOT.replace('"maps", "permits"', '"maps"'), PORT)
            code, out = check(d)
            assert code == 1 and "mobile-robot: requiredModules" in out and "permits" in out, (code, out)
            code, out = refused_to_run(d)
            assert code != 0 and "permits" in out, (code, out)
            d = setup("profile-limits", ["mobile-robot"], ROBOT + "max_lease_sec = 30\n", PORT)
            code, out = check(d)
            assert code == 1 and "limits.maxLeaseSec" in out and "is 30, above the profile's 1" in out, (code, out)
            code, out = refused_to_run(d)
            assert code != 0 and "limits.maxLeaseSec" in out, (code, out)

        @test("Profiles: a standard name heartd does not know is reported by check (exit 1); run starts with the standard's rules")
        def _():
            d = setup("profile-unknown", ["greenhouse"], ROBOT, PORT + 1)
            code, out = check(d)
            assert code == 1 and "greenhouse: unknown" in out, (code, out)
            daemons.append(d.start(PORT + 1))
            card = Client(PORT + 1, tls=False).call("GET", "/heart/v1/card", auth=OWNER)[1]["data"]
            assert card["profiles"] == ["greenhouse"] and "limits" not in card, card.get("limits")
            d.stop()

        robot = setup("profile-robot", ["mobile-robot"], ROBOT, PORT + 2)
        threading.Thread(target=controller, args=(robot, stop), daemon=True).start()
        c = Client(PORT + 2, tls=False)

        @test("Profiles: a good mobile-robot configuration passes check and runs; its Card states the profile's defaults")
        def _():
            code, out = check(robot)
            assert code == 0 and "configuration is valid" in out, (code, out)
            daemons.append(robot.start(PORT + 2))
            card = c.call("GET", "/heart/v1/card", auth=OWNER)[1]["data"]
            assert card["profiles"] == ["mobile-robot"], card.get("profiles")
            assert card["limits"]["maxLeaseSec"] == 1 and card["limits"]["maxValidSec"] == 2 and card["limits"]["armWindowSec"] == 30, card["limits"]
            assert card["authority"]["onLinkLoss"] == {"remote": "hold", "fleet": "stop", "autonomy": "hold"}, card["authority"]
            s, e, _r = c.call("POST", "/heart/v1/authority/claim", {"kind": "fleet", "leaseSec": 5}, FLEET)
            assert s == 422, ("a lease longer than the profile's 1 s", s, e)
            s, e, _r = c.call("POST", "/heart/v1/authority/claim", {"kind": "fleet", "leaseSec": 1}, FLEET)
            assert s == 202, ("a lease within it waits for a person", s, e)

        @test("Profiles: under mobile-robot a localization reset is hazardous: an AI's request waits; armed by proof, fired by fresh proof")
        def _():
            path, op = "/heart/v1/localization/reset", "POST /heart/v1/localization/reset"
            s, a, _r = c.call("POST", path, {}, AGENT)
            assert s == 202 and a["data"]["status"] == "awaiting-approval" and a["data"]["risk"] == "hazardous", ("never automatic", s, a)
            aid = str(uuid.uuid4())
            body = {"actionId": aid, "presence": presence(digest_for(aid, op, {}, True), "operator")}
            s, a, _r = c.call("POST", path, body, OWNER)
            assert s == 202 and a["data"]["status"] == "armed" and a["data"]["risk"] == "hazardous", (s, a)
            assert "postLocalizationReset" not in ops(robot), "armed is not sent"
            digest = c.call("GET", f"/heart/v1/actions/{aid}", auth=OWNER)[1]["data"]["digest"]
            s, a, _r = c.call("POST", f"/heart/v1/actions/{aid}/execute", {"presence": presence(digest, "operator")}, OWNER)
            assert s < 300, (s, a)
            run.until(lambda: "postLocalizationReset" in ops(robot), 5)
        robot.stop()

        space = setup("profile-space", ["space"], SPACE, PORT + 3)
        threading.Thread(target=controller, args=(space, stop), daemon=True).start()
        k = Client(PORT + 3, tls=False)

        @test("Profiles: under space every physical request carries Heart-Valid-Until within maxValidSec; a stop request never needs one")
        def _():
            code, out = check(space)
            assert code == 0, (code, out)
            daemons.append(space.start(PORT + 3))
            card = k.call("GET", "/heart/v1/card", auth=OWNER)[1]["data"]
            assert card["limits"]["maxValidSec"] == 10, card["limits"]
            body = {"mode": "eco"}
            s, e, _r = k.call("PUT", "/heart/v1/power/mode", body, OWNER)
            assert s == 400 and "Heart-Valid-Until" in e["detail"], (s, e)
            s, e, _r = k.call("PUT", "/heart/v1/power/mode", body, OWNER, {"Heart-Valid-Until": stamp(30)})
            assert s == 400 and "at most 10" in e["detail"], (s, e)
            s, e, _r = k.call("PUT", "/heart/v1/power/mode", body, OWNER, {"Heart-Valid-Until": stamp(8)})
            assert s in (200, 202), (s, e)
            s, e, _r = k.call("POST", "/heart/v1/safety/stop", {}, OWNER)
            assert s == 200, ("a stop request lowers risk", s, e)
            lines = (space.dir / "safety.jsonl").read_text().splitlines()
            assert json.loads(lines[-1])["category"] == 2, ("the profile's stop category", lines[-1])

        @test("Profiles: under space every physical mission step states validForSec, at most maxValidSec")
        def _():
            def upload(step):
                m = {"title": "Pump", "endsBy": stamp(3600), "steps": [dict({"id": "a", "capability": "com.acme.pump.set_flow",
                                                                               "arguments": {"litresPerMin": 5}}, **step)]}
                return k.call("POST", "/heart/v1/missions", m, OWNER)
            s, e, _r = upload({})
            assert s == 400 and "validForSec" in e["detail"], (s, e)
            assert upload({"validForSec": 11})[0] == 400
            s, a, _r = upload({"validForSec": 10})
            assert s == 202, (s, a)
        space.stop()

        # A fresh spacecraft: the stop request above is still in force on the first.
        steps = setup("profile-space-steps", ["space"], SPACE, PORT + 4)
        (steps.dir / "twin.py").write_text(TWIN)
        (steps.dir / "custom" / "snr.json").write_text(json.dumps({
            "name": SNR, "kind": "property", "title": "Radio B signal", "description": "Radio B's signal to noise, dB.",
            "valueSchema": {"type": "number"}, "privacy": "internal",
            "native": {"protocol": "modbus-tcp", "target": "tcp:127.0.0.1:1:3", "request": {"function": 3, "register": 50, "count": 1},
                       "response": {"extract": {"value": {"from": "registers[0]"}}}, "timeoutMs": 500}}))
        threading.Thread(target=controller, args=(steps, stop), daemon=True).start()
        p = Client(PORT + 4, tls=False)

        @test("Profiles: under space a hazardous step pre-approved by two people on its digest fires once at its time; one whose precondition fails is not sent (P6-MISSION-PREAPPROVED)")
        def _():
            daemons.append(steps.start(PORT + 4))
            action = lambda aid: p.call("GET", f"/heart/v1/actions/{aid}", auth=OWNER)[1]["data"]  # noqa: E731
            mission = lambda mid: p.call("GET", f"/heart/v1/missions/{mid}", auth=OWNER)[1]["data"]  # noqa: E731

            def step(at, extra=None):
                return dict({"id": "radio-b", "operation": SWITCH, "body": {"reason": "radio A loses frames"}, "at": stamp(at),
                             "validForSec": 10, "preapproved": True, "onFailure": "skip"}, **(extra or {}))

            def body(steps_):
                return {"title": "Sol 212", "endsBy": stamp(600), "steps": steps_}

            def approved_and_simulated(steps_):
                s, a, _r = p.call("POST", "/heart/v1/missions", body(steps_), PLANNER)
                assert s == 202, (s, a)
                s, a, _r = run.approve(p, a["data"]["id"], auth=OWNER, who="operator")
                assert s == 200, (s, a)
                mid = a["data"]["result"]["id"]
                s, e, _r = p.call("POST", f"/heart/v1/missions/{mid}/simulate", {}, FLEET)
                assert s == 403 and e["code"] == "capability-not-allowed", ("only a person simulates it", s, e)
                s, m, _r = p.call("POST", f"/heart/v1/missions/{mid}/simulate", {}, OWNER)
                assert s == 200, (s, m)
                return mid, m["data"]["steps"][0]

            def two_approvals(aid):
                s, a, _r = run.approve(p, aid, auth=TECH, who="second-operator")
                assert s == 202 and a["data"]["status"] == "awaiting-approval", ("one is not enough", s, a)
                s, a, _r = run.approve(p, aid, auth=OWNER, who="operator")
                assert s == 200 and a["data"]["status"] == "approved" and "armedUntil" not in a["data"], ("approved, not armed", s, a)

            s, e, _r = p.call("POST", "/heart/v1/missions", body([step(8)]), AGENT)
            assert s == 403 and e["code"] == "capability-not-allowed", ("only a person uploads one", s, e)
            mid, st = approved_and_simulated([step(8)])
            aid = st["actionId"]
            a = action(aid)
            assert a["status"] == "awaiting-approval" and a["step"] == "radio-b" and a["initiator"]["id"] == "planner", a
            canon = {"system": run.SYSTEM, "id": aid, "operation": SWITCH, "arguments": st["body"], "physical": True,
                     "step": {"mission": mid, "id": "radio-b", "at": st["at"], "validForSec": 10, "preconditions": [],
                              "wouldSend": st["wouldSend"], "expected": st["expected"]}}
            assert a["digest"] == hashlib.sha256(run.jcs(canon).encode()).hexdigest(), ("the digest covers the step", a)
            s, a, _r = run.approve(p, aid, auth=TECH, who="second-operator")
            assert s == 202, (s, a)
            s, e, _r = run.approve(p, aid, auth=TECH, who="second-operator")
            assert s == 403, ("the same person twice", s, e)
            s, e, _r = p.call("POST", f"/heart/v1/actions/{aid}/decision", {"decision": "approve", "presence": presence(action(aid)["digest"], "operator")}, PLANNER)
            assert s == 403, ("the uploader", s, e)
            s, a, _r = run.approve(p, aid, auth=OWNER, who="operator")
            assert s == 200 and a["data"]["status"] == "approved" and "armedUntil" not in a["data"], (s, a)
            s, e, _r = p.call("POST", f"/heart/v1/missions/{mid}/start", {}, OWNER)
            assert s == 200, (s, e)
            assert "postRedundancyUnitOp" not in ops(steps), "not before its time"
            assert run.until(lambda: "postRedundancyUnitOp" in ops(steps), 15), "it fires at its time"
            a = run.until(lambda: (lambda x: x if x["status"] == "succeeded" else None)(action(aid)), 5)
            assert a and [x["stage"] for x in a["stages"]] == ["accepted", "started", "completed"], a
            assert "postRecorderFreeze" in ops(steps), "the black box keeps the moment"
            assert run.until(lambda: mission(mid)["status"] == "completed", 5), mission(mid)
            time.sleep(1.5)
            assert ops(steps).count("postRedundancyUnitOp") == 1, "it fires once"
            # Its precondition cannot be read when it is due: it fails, so nothing is sent, and onFailure skips it.
            mid, st = approved_and_simulated([step(6, {"preconditions": [{"signal": SNR, "op": ">=", "value": 6}]})])
            two_approvals(st["actionId"])
            assert p.call("POST", f"/heart/v1/missions/{mid}/start", {}, OWNER)[0] == 200
            a = run.until(lambda: (lambda x: x if x["status"] == "failed" else None)(action(st["actionId"])), 20)
            assert a and a["stages"][-1] == {**a["stages"][-1], "stage": "failed", "code": "precondition-failed"}, a
            assert run.until(lambda: mission(mid)["status"] == "completed", 5), mission(mid)
            assert mission(mid)["steps"][0]["status"] == "failed"
            assert ops(steps).count("postRedundancyUnitOp") == 1, "nothing sent"
    finally:
        stop.set()
        for d in daemons:
            d.stop()
    passed = sum(r["passed"] for r in results)
    (run.ROOT / "conformance" / "profile-results.json").write_text(json.dumps({"passed": passed, "total": len(results), "tests": results}, indent=1) + "\n")
    print(f"\n{passed}/{len(results)} passed")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
