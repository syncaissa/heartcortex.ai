#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""End to end: the warehouse robot simulator, its control authority, and HEART Hub on this machine.

Part 1, control authority, on a simulator of its own (no staged events, no monitor site), with the test as the
remote operator over the local HEART API and as the person at the robot (the pendant: pendant.press and the local
interface heart.sock). It checks that:
  * the Card offers the authority and control modules, its holder kinds and link-loss policies, and lease limits;
    it claims the profile mobile-robot (Part 8, Section 4), lists every module the profile requires, and keeps its
    limits within the profile's (maxLeaseSec 1, maxValidSec 2, armWindowSec 30);
  * the order runner keeps control on its 1 s autonomy lease, renewed every 0.25 s;
    the authority view is valid against authority.schema.json, and its public view holds only state, kind, leased;
  * nobody may move the robot until someone holds control; a non-holder's drive is refused with 409
    not-control-holder before any approval (no Action is created);
  * the order runner's autonomy claim waits for a person (403 presence-required over the network), then holds;
  * Stop ends the autonomy lease at once with its policy return-home, raises connectivity.control-lost, and the
    order runner may not claim again (autonomy-stopped);
  * claims are checked: a local or autonomy claim from the network is refused (403), leases outside 0.5 to 1 s
    (422), a missing lease or an unknown field (400); a reclaim over the network is refused (403);
  * a 0.5 s lease kept alive by renewals every 0.2 s holds; when renewals stop, the robot holds within one lease,
    connectivity.control-lost is raised, a late drive and a late renewal are refused, and a drive approved after
    the lease ended is refused just before it runs;
  * the pendant reclaims at once: the remote holder can no longer renew, drive or claim, and no link-loss policy
    runs; the person at the robot drives through the local interface at once, and releases;
  * a handover goes to exactly the person named, and is not a link loss.
Part 1b, hazardous commands and the safety module, on a simulator of its own with a 5 s arm window. The test is the
remote operator, the shift lead, the warehouse manager (owner) and a picker without the forklift qualification, and
puts a person near the robot with person.at. It checks that:
  * the Card offers module safety, armWindowSec, robot.lift (hazardous, two approvals, forklift, preconditions) and
    robot.drive's riskWhen; GET /heart/v1/safety shows only stopped in public, and the rest with a key;
  * a lift waits and is not sent; the one who asked, an unqualified person (403 not-qualified) and a key without proof
    cannot approve; two different people approve and the second arms it (armed, wouldSend, nothing sent); only the
    second approver fires it; a fire after the window answers 409 arm-expired; a fire in time lifts it;
  * preconditions are read at arming and again at firing (409 precondition-failed);
  * riskWhen: a drive approved as write is refused before it is sent when a person walks in, a drive with a person
    near (or an unreadable reading) is hazardous, and no allowlist entry may name a hazardous target (400);
  * a stop request needs no approval and no control and passes while HEART is degraded and autonomy is stopped;
    the e-stop and the scanner's protective stop are never released through HEART (409 conflict); a release is
    armed and fired; every message is valid.
Part 1c, commands that expire, Action stages and missions, on a simulator of its own (restarted once). It checks that:
  * the Card offers module mission and limits.maxValidSec; a command that needs control without Heart-Valid-Until,
    or with one more than 2 s ahead (the profile's maxValidSec) or not a time, is refused 400; one that arrives late 409 expired; one before
    Heart-Not-Before 409 conflict with Retry-After; control is checked first; one approved after its time ends
    expired and nothing is sent; every Action records accepted, started, completed or failed, with times;
  * an upload is checked whole (400, 422, 401, no Action); one destructive approval creates the mission; the public
    view holds only status; simulateFirst; start takes autonomy control with a lease to endsBy (409 conflict while
    someone else holds it); each step passes its own checks; the hazardous lift waits for two people, arming and
    firing; onFailure branch and hold; abort raises system.mission-failed; pause, resume within resumeWithinSec (a
    write) and after it (destructive); Stop and a reclaim at the pendant pause it; skip; endsBy; DELETE; a running
    mission goes on after a restart; every message is valid.
Part 1d, the machine modules (API Standard 13.2 rule 27), on a simulator of its own. It checks that:
  * the Card offers motion, zones, maps, tools, power, recorder, operator, permits, environment and custom; each view
    comes from the robot, and its public view holds only its public fields; the front camera is private;
  * a goal needs control and Heart-Valid-Until, a goal in a no-go zone is refused, and an approved goal moves the
    robot; hold needs no approval and no control; lowering a limit or adding a zone is a write, loosening destructive,
    and the scanner's own zone is never changed;
  * a lockout placed with no approval refuses every physical request (409 locked-out) before anyone is asked, a
    mission's step too, while hold passes and nothing moves; only its placer removes it, armed and fired; the key
    switch on the robot is never removed (409); a localisation reset is hazardous (the profile): a person arms it
    and fires it, never one step, and no allowlist entry may name it;
  * the black box is frozen by a person and by a stop request, exported through the Valve, never erased; every message
    is valid.
Part 2, the staged day: runs the simulator with every staged event at 5x speed, registers it on a HEART Hub site
running here (heart-monitor/test/serve.mjs), and checks for about six minutes that every served message
is valid against the official schemas (specification_heartcortex/Version1/schemas/1.0), the public views hold only
public data, the simulated operator's teleoperation ends in hold with its delayed command refused as expired, Stop
sends the robot home, the safety scanner's sightings are private events and never alerts, the staged pallet lift,
walk-in, stop request and e-stop go as the rules say, every Action records its stages, the three staged missions
(a pallet order, a walk-in that branches back to the dock, and pauses, a hold and an abort) go as the rules say, the
cold store, the busy aisle and the lockout go as the rules say, the black box freezes itself, every
staged fault shows on the owner's page with its standard fault code, nothing private reaches the site, and the page
stays private until shared.

Needs: Node 20+, Python 3 with jsonschema and referencing (pip install "jsonschema[format]>=4.18" referencing).
Usage, from the project's top folder:  python3 warehouseRobotSimulator/test_e2e.py
"""
import http.client
import json
import pathlib
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "heart-monitor" / "test"))
import e2e  # noqa: E402  the monitor site's own end-to-end helpers (sign in, forms, outbox)
import jsonschema  # noqa: E402
from referencing import Registry, Resource  # noqa: E402

SITE_PORT, API_PORT, RUN_SEC = 8809, 43310, 360
e2e.SITE_PORT, e2e.SITE = SITE_PORT, f"http://127.0.0.1:{SITE_PORT}"
SIM = HERE / "warehouseRobotSimulator.py"
STAGED = ["power.battery-low", "actuators.stalled", "sensors.disagree", "connectivity.link-lost",
          "connectivity.control-lost", "sensors.no-reading", "system.main-function-lost", "power.budget-exceeded",
          "sensors.localization-lost", "system.zone-breach"]
CODES = STAGED + ["system.main-function-lost", "system.mission-failed"]
MODULES = ["motion", "zones", "maps", "tools", "power", "recorder", "operator", "permits", "environment"]
PUBLIC_PROPS = {"battery_pct", "battery_status"}
# Words a page could only show if something private or internal leaked.
NEVER_ON_SITE = ["scanner", "aisle", "pallet", "principal", "pendant", "order-runner", "robot_mode", "position_x",
                 "person_nearby", "leaseUntil", "onLinkLoss", "lastLoss", "teleop", "ORD-", "Held position",
                 "forklift", "armedUntil", "wouldSend", "heartStop", "people_in_zone", "estop", "endsBy", "missionId",
                 "simulatedAt", "validUntil", "rtsp", "front_camera", "loto-wheel", "badge-0412", "lockedOut",
                 "keyswitch", "fire-exit", "freeze-", "drawW", "near miss"]

SCHEMAS = ROOT / "specification_heartcortex" / "Version1" / "schemas" / "1.0"
PROFILE = json.loads((ROOT / "specification_heartcortex" / "Version1" / "profiles" / "1.0" / "mobile-robot.json").read_text())
registry = Registry()
for p in SCHEMAS.glob("*.json"):
    d = json.loads(p.read_text())
    registry = registry.with_resource(d["$id"], Resource.from_contents(d))
validator = jsonschema.Draft202012Validator(json.loads((SCHEMAS / "envelope.schema.json").read_text()), registry=registry)
authority_validator = jsonschema.Draft202012Validator(json.loads((SCHEMAS / "authority.schema.json").read_text()),
                                                      registry=registry)
request_validator = jsonschema.Draft202012Validator(json.loads((SCHEMAS / "authority-request.schema.json").read_text()),
                                                    registry=registry)
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name}{'' if ok else ': ' + str(detail)[:600]}", flush=True)


def errors(msg):
    """Schema errors of one served message: the envelope, and a heart.authority's data against its own schema."""
    out = [x.message[:160] for x in validator.iter_errors(msg)]
    if msg.get("type") == "heart.authority":
        out += [x.message[:160] for x in authority_validator.iter_errors(msg.get("data"))]
    return out


LAST = {}                                    # the headers of the last answer


def stamp(sec):
    """An RFC 3339 time sec seconds from now, with milliseconds."""
    t = time.time() + sec
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + f".{int((t % 1) * 1000):03d}Z"


def call(method, path, key=None, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else (b"{}" if method not in ("GET", "DELETE") else None)
    req = urllib.request.Request(f"http://127.0.0.1:{API_PORT}{path}", data=data, method=method,
                                 headers={"Content-Type": "application/json", **(headers or {}),
                                          **({"Authorization": f"Bearer {key}"} if key else {})})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            LAST.clear()
            LAST.update(r.headers.items())
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        LAST.clear()
        LAST.update(e.headers.items())
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}


def get(path, key=None):
    s, b = call("GET", path, key)
    if s != 200:
        raise OSError(f"GET {path} answered {s}")
    return b


class UnixConnection(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=10)
        self.unix_path = path

    def connect(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(10)
        s.connect(self.unix_path)
        self.sock = s


def local(sock, method, path, body=None, headers=None):
    """The person at the robot: the pendant's local interface, heart.sock (no key: being at the robot is the proof)."""
    c = UnixConnection(str(sock))
    c.request(method, path, None if body is None else json.dumps(body),
              {"Content-Type": "application/json", **(headers or {})})
    r = c.getresponse()
    raw = r.read()
    c.close()
    return r.status, json.loads(raw or b"{}")


def put_file(path, content):
    """Writes a simulator file in one step: written beside it, then renamed into place. The simulator polls for the
    file, so a plain write could be read while still empty (a person's name lost from presence.press)."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(content)
    tmp.replace(path)


def poll(fn, sec, step=0.01):
    end = time.time() + sec
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(step)
    return None


def prop(name, key):
    return next(p["data"]["value"] for p in get("/heart/v1/properties", key)["items"]
                if p["data"]["name"].endswith("." + name))


def invoke(cap, args, key, valid=2):
    """A command that needs control: it carries Heart-Valid-Until, valid seconds ahead (None: no header)."""
    return call("POST", f"/heart/v1/capabilities/{cap}/invoke", key, {"arguments": args},
                None if valid is None else {"Heart-Valid-Until": stamp(valid)})


def drive(key, direction="east", speed=0.5):
    return invoke("robot.drive", {"direction": direction, "speed": speed}, key)


def claim(key, kind="remote", lease=None, **extra):
    body = {"kind": kind, **({"leaseSec": lease} if lease is not None else {}), **extra}
    return call("POST", "/heart/v1/authority/claim", key, body)


def code_of(r):
    return r[0], r[1].get("code")


class Renewer(threading.Thread):
    """The remote operator's renewals: one every 0.2 s, until told to stop (the network is pulled)."""

    def __init__(self, key, lease):
        super().__init__(daemon=True)
        self.key, self.lease, self.stop, self.last_ok, self.bad, self.count = key, lease, threading.Event(), 0.0, [], 0

    def run(self):
        while not self.stop.wait(0.2):
            s, b = call("POST", "/heart/v1/authority/renew", self.key, {"lease": self.lease})
            if s == 200:
                self.last_ok, self.count = time.monotonic(), self.count + 1
            else:
                self.bad.append((s, b.get("code")))


def authority_tests(work):
    d = work / "authority"
    d.mkdir()
    log_path = d / "simulator.log"
    with open(log_path, "w") as logf:
        sim = subprocess.Popen([sys.executable, str(SIM), "--no-monitor", "--speed", "5", "--seed", "3",
                                "--duration", "160", "--port", str(API_PORT)], stdout=logf, stderr=logf, cwd=d)
    sock = d / "heart.sock"
    msgs = []
    try:
        text = log_path.read_text
        owner = e2e.until(lambda: re.search(r"owner key for private views: (\S+)\)", text()), 15, "owner key").group(1)
        op = e2e.until(lambda: re.search(r"Remote operator key \(.*\): (\S+)", text()), 5, "operator key").group(1)
        e2e.until(lambda: sock.exists(), 5, "the pendant socket")

        def g(path, key=None):
            b = get(path, key)
            msgs.extend(b["items"] if "items" in b else [b])
            return b

        def view(key=owner):
            return g("/heart/v1/authority", key)["data"]

        def actions():
            return g("/heart/v1/actions", owner)["items"]

        def alert_open(code):
            return any(a["data"]["code"] == code and a["data"]["status"] != "resolved"
                       for a in g("/heart/v1/arrhythmias", owner)["items"])

        def button():
            (d / "button.press").touch()

        # The Card and the view.
        card, pub_card = g("/.well-known/heart-card.json", owner)["data"], g("/.well-known/heart-card.json")["data"]
        caps = {c["name"]: c for c in card.get("capabilities", [])}
        check("the Card offers modules authority and control, holder kinds local, remote, fleet and autonomy, link-loss "
              "policies remote hold, fleet stop, autonomy return-home, and leases of 0.5 to 1 s",
              {"authority", "control"} <= set(card["modules"]) and card["authority"]["kinds"] == ["local", "remote", "fleet", "autonomy"]
              and card["authority"]["onLinkLoss"] == {"remote": "hold", "fleet": "stop", "autonomy": "return-home"}
              and {k: card["limits"].get(k) for k in ("minLeaseSec", "maxLeaseSec")} == {"minLeaseSec": 0.5, "maxLeaseSec": 1.0}
              and card["autonomy"] == {"level": 1},
              json.dumps({k: card.get(k) for k in ("modules", "authority", "limits", "autonomy")}))
        lim, prof = card["limits"], PROFILE["limits"]
        check("the Card claims the profile mobile-robot (profiles: [\"mobile-robot\"], public too) and lists every "
              "module it requires: authority, safety, motion, zones, permits; no brain module",
              card.get("profiles") == ["mobile-robot"] and pub_card.get("profiles") == ["mobile-robot"]
              and set(PROFILE["requiredModules"]) <= set(card["modules"]) and "brain" not in card["modules"],
              json.dumps({k: card.get(k) for k in ("profiles", "modules")}))
        check("the Card's limits are within the profile's: maxLeaseSec 1 <= 1, maxValidSec 2 <= 2, armWindowSec 30 <= 30",
              all(lim.get(k) is not None and lim[k] <= prof[k] for k in ("maxLeaseSec", "maxValidSec", "armWindowSec"))
              and lim["armWindowSec"] == 30, json.dumps(lim))
        check("robot.drive and robot.goto are physical and need authority; the public Card shows no capabilities and "
              "no authority section",
              all(caps[n]["physical"] is True and caps[n]["needsAuthority"] is True for n in ("robot.drive", "robot.goto"))
              and "capabilities" not in pub_card and "authority" not in pub_card, str(caps.keys()))
        full, pub = view(), view(None)
        errs = [x.message for x in authority_validator.iter_errors(full)] + [x.message for x in authority_validator.iter_errors(pub)]
        check("GET /heart/v1/authority is valid against authority.schema.json (full and public); nobody holds control "
              "at first; the public view holds only state",
              not errs and full["state"] == "free" and pub == {"state": "free"} and full["leaseSec"] == {"min": 0.5, "max": 1.0},
              f"{errs} {pub}")

        # Nobody holds control: no motion. The order runner's claim waits for a person.
        e2e.until(lambda: any(a["data"]["status"] == "awaiting-approval" and a["data"]["initiator"]["kind"] == "rule"
                              for a in actions()), 10, "the order runner's claim")
        before = len(actions())
        r1, r2 = drive(owner), invoke("robot.goto", {"to": "pack-station"}, op)
        check("nobody holds control: drive and goto are refused with 409 not-control-holder, before any approval "
              "(no Action is created)",
              code_of(r1) == (409, "not-control-holder") and code_of(r2) == (409, "not-control-holder")
              and len(actions()) == before, f"{r1} {r2}")
        rc = next(a["data"] for a in actions() if a["data"]["status"] == "awaiting-approval")
        s1 = call("POST", f"/heart/v1/actions/{rc['id']}/decision", owner, {"decision": "approve"})
        s2 = call("POST", f"/heart/v1/actions/{rc['id']}/decision", owner,
                  {"decision": "approve", "presence": {"method": "webauthn", "digest": "0" * 64, "proof": "x"}})
        check("the order runner's autonomy claim is destructive: it waits for a person, and the owner key alone cannot "
              "approve it (403 presence-required, 403 presence-invalid)",
              rc["operation"] == "POST /heart/v1/authority/claim" and rc["risk"] == "destructive"
              and rc["arguments"]["kind"] == "autonomy" and not list(request_validator.iter_errors(rc["arguments"]))
              and code_of(s1) == (403, "presence-required") and code_of(s2) == (403, "presence-invalid")
              and view()["state"] == "free",
              f"{rc} {s1} {s2}")
        button()                  # the robot's button: it never approves the order runner's (rule-initiated) claim
        time.sleep(1.0)
        pressed = get(f"/heart/v1/actions/{rc['id']}", owner)["data"]
        check("a press of the robot's button does not approve the order runner's claim: the button proves presence "
              "only for a person's own request (Part 6, HC 6.3.6(2)(d)); it still waits, nobody holds control",
              pressed["status"] == "awaiting-approval" and "decision" not in pressed and view()["state"] == "free"
              and "not by a person" in text(), str(pressed.get("decision")))
        (d / "app.approve").write_text(rc["digest"])   # a person approves it in the HEART app, over its digest
        e2e.until(lambda: view().get("holder", {}).get("kind") == "autonomy", 5, "autonomy control")
        check("approved in the HEART app over its digest, the claim runs, recorded as webauthn",
              get(f"/heart/v1/actions/{rc['id']}", owner)["data"].get("decision", {}).get("presenceMethod") == "webauthn")
        v, pv = view(), view(None)
        check("after a person's approval the order runner holds control: autonomy, leased, policy return-home; the public "
              "view says only that it is held, by kind autonomy, by lease",
              v["holder"]["principal"] == "order-runner" and v["holder"]["onLinkLoss"] == "return-home"
              and v["holder"]["leaseSec"] == 1 and pv == {"state": "held", "holder": {"kind": "autonomy", "leased": True}},
              f"{v} {pv}")
        n = len(actions())
        runner_lease = v["holder"]["lease"]
        r1, r2, r3, r4 = claim(owner, "remote", 1), drive(owner), drive(op), invoke("robot.goto", {"to": "dock"}, owner)
        check("while autonomy holds: a remote claim answers 409 conflict, and drive or goto from the owner or the operator "
              "409 not-control-holder, all before any approval",
              code_of(r1) == (409, "conflict") and code_of(r2) == (409, "not-control-holder")
              and code_of(r3) == (409, "not-control-holder") and code_of(r4) == (409, "not-control-holder")
              and len(actions()) == n, f"{r1} {r2} {r3} {r4}")

        # Stop ends the autonomy lease with return-home.
        e2e.until(lambda: prop("robot_mode", owner) == "working" and prop("position_x_m", owner) > 1, 30,
                  "the robot to leave the dock")
        time.sleep(3)
        v = view()
        lost = [e["data"]["summary"] for e in g("/heart/v1/rhythm", owner)["items"]
                if e["data"]["name"] == "system.authority.lease-expired"]
        check("the order runner keeps control on its 1 s lease (renewed every 0.25 s) while it drives its orders: the "
              "same lease, no lease-expired event",
              v.get("holder", {}).get("lease") == runner_lease and v["holder"]["leaseSec"] == 1 and not lost
              and "autonomy, 1 s lease, renewed every 0.25 s" in text(), f"{v} {lost}")
        s, ctl = call("POST", "/heart/v1/tending/stop", owner, {"reason": "test"})
        msgs.append(ctl)
        v = view()
        mode = prop("robot_mode", owner)
        check("Stop (POST /heart/v1/tending/stop) ends the autonomy lease at once and applies its policy: return-home",
              s == 200 and ctl["type"] == "heart.control" and "stoppedAt" in ctl["data"] and v["state"] == "free"
              and v["lastLoss"]["kind"] == "autonomy" and v["lastLoss"]["policy"] == "return-home"
              and mode in ("returning-home", "charging", "idle"), f"{s} {ctl} {v} {mode}")
        rh = [e["data"] for e in g("/heart/v1/rhythm", owner)["items"]]
        check("Stop raises connectivity.control-lost and records system.authority.lease-expired (return-home)",
              alert_open("connectivity.control-lost") and any(e["name"] == "system.authority.lease-expired"
                                                              and "return-home" in e["summary"] for e in rh),
              [e["name"] for e in rh])
        time.sleep(2)
        check("while stopped the order runner may not claim again (409 autonomy-stopped), so nothing waits",
              "409 autonomy-stopped" in text() and not any(a["data"]["status"] == "awaiting-approval" for a in actions()))

        # Claims are checked before anyone is asked.
        n = len(actions())
        refusals = {
            "a local claim from the network (403)": (claim(op, "local"), 403, "capability-not-allowed"),
            "an autonomy claim from a person (403)": (claim(op, "autonomy", 1), 403, "capability-not-allowed"),
            "a fleet claim from a person (403)": (claim(op, "fleet", 1), 403, "capability-not-allowed"),
            "leaseSec 0.2, below 0.5 (422)": (claim(op, "remote", 0.2), 422, "out-of-range"),
            "leaseSec 1.5, above the profile's maxLeaseSec 1 (422)": (claim(op, "remote", 1.5), 422, "out-of-range"),
            "leaseSec 30 (422)": (claim(op, "remote", 30), 422, "out-of-range"),
            "no leaseSec (400)": (claim(op, "remote"), 400, "invalid-request"),
            "an unknown field (400)": (claim(op, "remote", 1, colour="red"), 400, "invalid-request"),
            "an unknown kind (400)": (claim(op, "pilot", 1), 400, "invalid-request"),
            "a reclaim over the network (403)": (call("POST", "/heart/v1/authority/reclaim", owner, {}), 403, "capability-not-allowed"),
            "no key (401)": (claim(None, "remote", 1), 401, "unauthenticated"),
            "renew with nobody in control (409)": (call("POST", "/heart/v1/authority/renew", op,
                                                        {"lease": "00000000-0000-4000-8000-000000000000"}), 409, "conflict"),
        }
        bad = [f"{k}: {r[0][0]} {r[0][1].get('code')}" for k, r in refusals.items() if code_of(r[0]) != r[1:]]
        check("claims are checked before anyone is asked: local, autonomy or fleet from a person over the network 403; "
              "leases outside 0.5 to 1 s 422 (1.5 s and 30 s: above the profile's maxLeaseSec); no lease, an unknown field or kind 400; a reclaim over the network 403",
              not bad and len(actions()) == n, str(bad))

        # Teleoperation: a 0.5 s lease kept alive by renewals every 0.2 s.
        s, a = claim(op, "remote", 0.5, reason="test teleoperation")
        check("a remote claim with a 0.5 s lease is destructive: 202, awaiting a person",
              s == 202 and a["data"]["status"] == "awaiting-approval" and a["data"]["risk"] == "destructive"
              and not list(request_validator.iter_errors(a["data"]["arguments"])), f"{s} {a}")
        button()
        lease = poll(lambda: (view(op).get("holder") or {}).get("lease"), 5)
        ren = Renewer(op, lease)
        ren.start()
        time.sleep(0.6)
        held = view(op)
        r_ok = drive(op, "east", 0.8)
        time.sleep(0.4)
        mode, x0 = prop("robot_mode", owner), prop("position_x_m", owner)
        r_own, r_cl = drive(owner), claim(owner, "remote", 1)
        r_fast = drive(op, "east", 1.2)
        fast = r_fast[1].get("data", {})
        r_appr = call("POST", f"/heart/v1/actions/{fast.get('id')}/decision", op, {"decision": "approve"})
        check("the operator holds control (remote, 0.5 s): its control-lost alert is resolved by the claim",
              lease and held["holder"]["principal"] == "operator" and held["holder"]["leaseSec"] == 0.5
              and not alert_open("connectivity.control-lost"), str(held))
        check("the holder's drive at 0.8 m/s runs at once (inside the owner's human envelope): the robot is under "
              "teleoperation", r_ok[0] == 200 and r_ok[1]["data"]["status"] == "succeeded" and mode == "teleop",
              f"{r_ok} {mode}")
        check("one holder: the owner's drive is refused 409 not-control-holder and its claim 409 conflict",
              code_of(r_own) == (409, "not-control-holder") and code_of(r_cl) == (409, "conflict"), f"{r_own} {r_cl}")
        check("the holder's drive at 1.2 m/s (outside the envelope) waits for a person; the key cannot approve it",
              r_fast[0] == 202 and fast["status"] == "awaiting-approval" and code_of(r_appr) == (403, "presence-required"),
              f"{r_fast} {r_appr}")
        time.sleep(1.0)
        ren.stop.set()                                # the network is pulled: no renewal arrives any more
        ren.join()
        t_last = ren.last_ok
        freed = poll(lambda: view(op)["state"] == "free", 3, 0.01)
        took = time.monotonic() - t_last
        check(f"renewals every 0.2 s kept the lease ({ren.count} of them, none refused)", ren.count >= 8 and not ren.bad,
              f"{ren.count} {ren.bad}")
        v = view()
        mode, speed = prop("robot_mode", owner), prop("speed_mps", owner)
        check(f"renewals stop: within one lease the robot holds (control ended {took:.2f} s after the last renewal "
              "arrived; at most 0.5 s + 0.2 s)",
              freed and took < 0.7 and v["lastLoss"]["kind"] == "remote" and v["lastLoss"]["policy"] == "hold"
              and "Held position" in v["lastLoss"].get("outcome", "") and mode == "holding", f"{took} {v} {mode}")
        check("connectivity.control-lost is raised, and system.authority.lease-expired recorded (hold)",
              alert_open("connectivity.control-lost") and any(
                  e["data"]["name"] == "system.authority.lease-expired" and "hold" in e["data"]["summary"]
                  for e in g("/heart/v1/rhythm", owner)["items"]))
        x_hold = prop("position_x_m", owner)
        r_late, r_ren = drive(op, "east", 0.8), call("POST", "/heart/v1/authority/renew", op, {"lease": lease})
        check("a late drive command is refused (409 not-control-holder), and a late renewal does not bring control back "
              "(409 conflict)", code_of(r_late) == (409, "not-control-holder") and code_of(r_ren) == (409, "conflict"),
              f"{r_late} {r_ren}")
        button()                                      # a person approves the waiting 1.2 m/s drive, too late
        e2e.until(lambda: get(f"/heart/v1/actions/{fast['id']}", owner)["data"]["status"] != "awaiting-approval", 5,
                  "the waiting drive")
        late = g(f"/heart/v1/actions/{fast['id']}", owner)["data"]
        time.sleep(0.5)
        check("a drive approved after its lease ended is refused just before it runs: failed, not-control-holder, and "
              "the robot has not moved",
              late["status"] == "failed" and late["error"].startswith("not-control-holder")
              and prop("position_x_m", owner) == x_hold and prop("speed_mps", owner) == 0 and speed == 0,
              f"{late} {x0} {x_hold}")

        # The person at the robot always wins.
        s, a = claim(op, "remote", 1)
        button()
        lease = poll(lambda: (view(op).get("holder") or {}).get("lease"), 5)
        ren = Renewer(op, lease)                      # a 1 s lease (the profile's maxLeaseSec), kept alive
        ren.start()
        loss_before = view()["lastLoss"]
        r1 = call("POST", "/heart/v1/authority/reclaim", op, {})
        r2 = call("POST", "/heart/v1/authority/reclaim", owner, {"reason": "from my desk"})
        check("a reclaim over the network is refused (403 capability-not-allowed), from the operator and the owner",
              code_of(r1) == (403, "capability-not-allowed") and code_of(r2) == (403, "capability-not-allowed")
              and view()["holder"]["kind"] == "remote", f"{r1} {r2}")
        (d / "pendant.press").write_text("")
        e2e.until(lambda: (view().get("holder") or {}).get("kind") == "local", 3, "the pendant")
        ren.stop.set()
        ren.join()
        v = view()
        r_ren, r_drv, r_cl = (call("POST", "/heart/v1/authority/renew", op, {"lease": lease}), drive(op),
                              claim(op, "remote", 1))
        check("the pendant reclaims at once: local holder, not leased, no link-loss policy applied",
              v["holder"] == {"kind": "local", "leased": False, "since": v["holder"]["since"]}
              and v["lastLoss"] == loss_before and any(e["data"]["name"] == "system.authority.reclaimed"
                                                       for e in g("/heart/v1/rhythm", owner)["items"]), str(v))
        check("after the reclaim the remote operator cannot renew (409 not-control-holder), drive (409 "
              "not-control-holder) or claim (409 conflict)",
              code_of(r_ren) == (409, "not-control-holder") and code_of(r_drv) == (409, "not-control-holder")
              and code_of(r_cl) == (409, "conflict"), f"{r_ren} {r_drv} {r_cl}")
        ls, lv = local(sock, "GET", "/heart/v1/authority")
        msgs.append(lv)
        s1, a1 = local(sock, "POST", "/heart/v1/capabilities/robot.drive/invoke",
                       {"arguments": {"direction": "north", "speed": 0.5}}, {"Heart-Valid-Until": stamp(2)})
        s2, a2 = local(sock, "POST", "/heart/v1/capabilities/robot.goto/invoke", {"arguments": {"to": "dock"}},
                       {"Heart-Valid-Until": stamp(2)})
        msgs += [a1, a2]
        time.sleep(0.3)
        mode = prop("robot_mode", owner)
        s3, rel = local(sock, "POST", "/heart/v1/authority/release", {})
        msgs.append(rel)
        check("the person at the robot drives and sends it to the dock through the local interface, at once, and "
              "releases control", ls == 200 and lv["data"]["holder"]["kind"] == "local" and s1 == 200 and s2 == 200
              and a2["data"]["status"] == "succeeded" and mode == "pendant" and s3 == 200 and rel["data"]["state"] == "free",
              f"{ls} {s1} {s2} {mode} {s3} {rel.get('data')}")

        # A handover goes to exactly the person named.
        claim(op, "remote", 1)
        button()
        lease = poll(lambda: (view(op).get("holder") or {}).get("lease"), 5)
        ren = Renewer(op, lease)
        ren.start()
        loss_before = view()["lastLoss"]
        r_bad = call("POST", "/heart/v1/authority/handover", owner, {"lease": lease, "to": {"kind": "remote", "principal": "owner"}})
        s, h = call("POST", "/heart/v1/authority/handover", op,
                    {"lease": lease, "to": {"kind": "remote", "principal": "owner"}, "withinSec": 60})
        offer = view().get("offer", {})
        s2, a = claim(owner, "remote", 1)
        button()
        e2e.until(lambda: (view().get("holder") or {}).get("principal") == "owner", 5, "the handover")
        v = view()
        ren.stop.set()
        ren.join()
        ren = Renewer(owner, v["holder"]["lease"])
        ren.start()
        names = [e["data"]["name"] for e in g("/heart/v1/rhythm", owner)["items"]]
        check("a handover offers control to exactly the person named; their claim (approved by a person) takes it, "
              "without a link-loss policy; only the holder may offer",
              code_of(r_bad) == (409, "not-control-holder") and s == 200 and offer.get("to") == {"kind": "remote", "principal": "owner"}
              and s2 == 202 and v["lastLoss"] == loss_before and "system.authority.handed-over" in names
              and code_of(drive(op)) == (409, "not-control-holder"), f"{r_bad} {s} {offer} {s2} {v}")
        ren.stop.set()
        ren.join()
        s, rel = call("POST", "/heart/v1/authority/release", owner, {"lease": v["holder"]["lease"]})
        check("the holder releases: nobody holds control", s == 200 and rel["data"]["state"] == "free", f"{s} {rel}")

        msgs += [get("/.well-known/heart-card.json"), get("/heart/v1/pulse"), get("/heart/v1/pulse", owner),
                 get("/heart/v1/tending/autonomy"), get("/heart/v1/tending/autonomy", owner), get("/heart/v1/authority", op)]
        msgs += get("/heart/v1/rhythm", owner)["items"] + get("/heart/v1/rhythm", op)["items"] + actions()
        msgs += get("/heart/v1/properties", owner)["items"] + get("/heart/v1/arrhythmias", owner)["items"]
        invalid = [(m.get("type"), e[0]) for m in msgs for e in [errors(m)] if e]
        types = sorted({m.get("type") for m in msgs})
        check(f"every authority message is valid against the official schemas ({len(msgs)} messages: {', '.join(types)})",
              not invalid and "heart.authority" in types and "heart.control" in types, str(invalid[:3]))
    finally:
        sim.terminate()
        sim.wait(timeout=10)


def hazard_tests(work):
    """Part 1b: hazardous commands (API Standard 6.3 rule 6) and the safety module (13.2 rule 25), with a 5 s arm
    window. The test is the remote operator, the shift lead, the warehouse manager (owner) and a temporary picker
    without the forklift qualification; it puts a person near the robot with person.at."""
    d = work / "hazard"
    d.mkdir()
    log_path = d / "simulator.log"
    with open(log_path, "w") as logf:
        sim = subprocess.Popen([sys.executable, str(SIM), "--no-monitor", "--speed", "5", "--seed", "5", "--duration",
                                "200", "--port", str(API_PORT), "--arm-window", "5"], stdout=logf, stderr=logf, cwd=d)
    msgs = []
    try:
        text = log_path.read_text
        owner = e2e.until(lambda: re.search(r"owner key for private views: (\S+)\)", text()), 15, "owner key").group(1)
        op = e2e.until(lambda: re.search(r"Remote operator key \(.*\): (\S+)", text()), 5, "operator key").group(1)
        lead = e2e.until(lambda: re.search(r"Shift lead key \(.*\): (\S+)", text()), 5, "lead key").group(1)
        temp = e2e.until(lambda: re.search(r"Temporary picker key \(.*\): (\S+)", text()), 5, "temp key").group(1)
        e2e.until(lambda: (d / "heart.sock").exists(), 5, "the pendant socket")

        def g(path, key=owner):
            b = get(path, key)
            msgs.extend(b["items"] if "items" in b else [b])
            return b

        def act(aid):
            return g(f"/heart/v1/actions/{aid}")["data"]

        def actions():
            return g("/heart/v1/actions")["items"]

        def names():
            return [e["data"]["name"] for e in g("/heart/v1/rhythm")["items"]]

        def safety(key=owner):
            return g("/heart/v1/safety", key)

        def drop(name, content=""):
            """Writes a simulator file (a press, the e-stop, a person) and waits until the simulator read it."""
            put_file(d / name, content)
            e2e.until(lambda: not (d / name).exists(), 5, name)
            time.sleep(0.05)

        def execute(aid, key, **body):
            return call("POST", f"/heart/v1/actions/{aid}/execute", key, body)

        def decide(aid, key, **body):
            return call("POST", f"/heart/v1/actions/{aid}/decision", key, {"decision": "approve", **body})

        def lift(h=1.2):
            # Hazardous: Heart-Valid-Until may be maxValidSec (2 s) plus the arm window (5 s here) ahead.
            s, a = invoke("robot.lift", {"heightM": h}, op, valid=6)
            msgs.append(a)
            return s, a.get("data", {})

        presence = {"presence": {"method": "webauthn", "digest": "0" * 64, "proof": "x"}}

        # The Card and the safety view.
        card, pub_card = g("/.well-known/heart-card.json")["data"], g("/.well-known/heart-card.json", None)["data"]
        caps = {c["name"]: c for c in card["capabilities"]}
        lf, dr = caps.get("robot.lift", {}), caps.get("robot.drive", {})
        check("the Card offers module safety and an arm window of 5 s; robot.lift is hazardous, physical, needs authority, "
              "two approvals and the forklift qualification, with preconditions nobody in the zone and speed 0; "
              "robot.drive becomes hazardous while person_nearby_m < 3; the public Card shows none of it",
              "safety" in card["modules"] and card["limits"]["armWindowSec"] == 5 and card["shares"]["safety"] == "public"
              and lf.get("risk") == "hazardous" and lf.get("physical") is True and lf.get("needsAuthority") is True
              and lf.get("approvalsRequired") == 2 and lf.get("requiresQualification") == ["forklift"]
              and [(p["signal"].rsplit(".", 1)[1], p["op"], p["value"]) for p in lf.get("preconditions", [])]
              == [("people_in_zone", "==", 0), ("speed_mps", "==", 0)]
              and [(r["when"]["signal"].rsplit(".", 1)[1], r["when"]["op"], r["when"]["value"], r["risk"])
                   for r in dr.get("riskWhen", [])] == [("person_nearby_m", "<", 3, "hazardous")]
              and "capabilities" not in pub_card, json.dumps({"lift": lf, "riskWhen": dr.get("riskWhen")})[:600])
        full, pub = safety(), safety(None)
        sd = full["data"]
        check("GET /heart/v1/safety: the public view holds only stopped; the full view has the e-stop, the protective "
              "stop with its source (the safety scanner), limits, category, and the note that HEART's stop request is "
              "not a safety function",
              pub["data"] == {"stopped": False} and pub["heartprivacy"] == "public" and full["heartprivacy"] == "internal"
              and sd["estop"] is False and sd["protectiveStop"] == {"active": False, "source": "the robot's safety scanner"}
              and sd["category"] is None and sd["limits"] and "not a safety function" in sd["note"], f"{pub} {sd}")

        # The remote operator takes control: a 1 s lease, kept alive by renewals.
        e2e.until(lambda: any(a["data"]["status"] == "awaiting-approval" for a in actions()), 10, "the runner's claim")
        rc = next(a["data"] for a in actions() if a["data"]["status"] == "awaiting-approval"
                  and a["data"]["initiator"]["kind"] == "rule")
        drop("button.press", rc["id"])           # the button, for the order runner's (rule-initiated) claim
        r_btn = decide(rc["id"], lead, presence={"method": "device-button"})
        check("the button proves presence only for a person's own request (Part 6, HC 6.3.6(2)(d)): a press does not "
              "approve the order runner's claim, and a decision with device-button is refused 403 presence-required",
              act(rc["id"])["status"] == "awaiting-approval" and "decision" not in act(rc["id"])
              and code_of(r_btn) == (403, "presence-required") and "not by a person" in text(), f"{r_btn}")
        s, a = claim(op, "remote", 1, reason="pallet work")
        (d / "button.press").touch()
        lease = poll(lambda: (get("/heart/v1/authority", op)["data"].get("holder") or {}).get("lease"), 5)
        ren = Renewer(op, lease)
        ren.start()
        time.sleep(0.5)

        # A two-person pallet lift.
        h0 = prop("lift_height_m", owner)
        s, a = lift()
        aid = a.get("id")
        time.sleep(0.4)
        check("the holder's robot.lift waits for people: 202, awaiting-approval, risk hazardous, physical; nothing is "
              "sent (the lift stays at 0 m)",
              s == 202 and a["status"] == "awaiting-approval" and a["risk"] == "hazardous" and a["physical"] is True
              and "approvals" not in a and prop("lift_height_m", owner) == h0 == 0, f"{s} {a}")
        r_own, r_temp = decide(aid, op, **presence), decide(aid, temp, **presence)
        r_np, r_inv = decide(aid, lead), decide(aid, lead, **presence)
        check("approvals over the network: the one who asked 403 capability-not-allowed; a person without the forklift "
              "qualification 403 not-qualified; the shift lead's key alone 403 presence-required, an unverifiable "
              "proof 403 presence-invalid",
              code_of(r_own) == (403, "capability-not-allowed") and code_of(r_temp) == (403, "not-qualified")
              and code_of(r_np) == (403, "presence-required") and code_of(r_inv) == (403, "presence-invalid"),
              f"{r_own} {r_temp} {r_np} {r_inv}")
        drop("presence.press", "lead")
        a1 = act(aid)
        drop("presence.press", "lead")
        drop("presence.press", "temp")
        a2 = act(aid)
        check("two different people: the shift lead's proof is the first approval and the Action still waits; the same "
              "person again, and a person without the qualification, are refused",
              a1["status"] == "awaiting-approval" and [x["by"] for x in a1.get("approvals", [])] == ["lead"]
              and a2["status"] == "awaiting-approval" and [x["by"] for x in a2.get("approvals", [])] == ["lead"]
              and "two different people" in text() and "403 not-qualified" in text(), f"{a1} {a2}")
        drop("presence.press", "owner")
        a3 = act(aid)
        time.sleep(0.5)
        check("the second person (the owner) arms it: status armed with armedUntil and wouldSend, approvals by lead and "
              "owner, tending.action.armed recorded, and still nothing is sent",
              a3["status"] == "armed" and "armedUntil" in a3 and a3.get("wouldSend", {}).get("heightM") == 1.2
              and [x["by"] for x in a3["approvals"]] == ["lead", "owner"] and "tending.action.armed" in names()
              and prop("lift_height_m", owner) == 0, str(a3))
        f_lead, f_temp, f_op = execute(aid, lead, **presence), execute(aid, temp, **presence), execute(aid, op, **presence)
        f_np, f_inv = execute(aid, owner), execute(aid, owner, **presence)
        check("only the second approver fires: the first approver, a picker and the one who asked get 403 "
              "capability-not-allowed; the owner's key alone 403 presence-required, an unverifiable proof 403 "
              "presence-invalid",
              all(code_of(r) == (403, "capability-not-allowed") for r in (f_lead, f_temp, f_op))
              and code_of(f_np) == (403, "presence-required") and code_of(f_inv) == (403, "presence-invalid"),
              f"{f_lead} {f_temp} {f_op} {f_np} {f_inv}")
        e2e.until(lambda: act(aid)["status"] == "expired", 8, "the arm window to end")
        late = execute(aid, owner, **presence)
        drop("presence.press", "owner")
        check("a fire after the 5 s window: 409 arm-expired; the Action ended expired, tending.action.arm-expired is "
              "recorded, and the lift never moved",
              code_of(late) == (409, "arm-expired") and act(aid)["status"] == "expired"
              and "tending.action.arm-expired" in names() and prop("lift_height_m", owner) == 0
              and "409 arm-expired" in text(), str(late))
        s, a = lift()
        drop("presence.press", "lead")
        drop("presence.press", "owner")
        armed = act(a["id"])["status"]
        drop("presence.press", "owner")
        done = act(a["id"])
        risen = poll(lambda: prop("lift_height_m", owner) >= 1.2, 10, 0.2)
        check("a lift fired in time by the second approver, with fresh proof: succeeded, and the lift rises to 1.2 m",
              s == 202 and armed == "armed" and done["status"] == "succeeded" and risen, f"{armed} {done}")

        # Preconditions, read at arming and at firing.
        s, a = lift(0)
        drop("presence.press", "lead")
        drop("person.at", "2")
        drop("presence.press", "owner")
        at_arm = act(a["id"])
        drop("person.at", "none")
        s, b = lift(0)
        drop("presence.press", "lead")
        drop("presence.press", "owner")
        b_armed = act(b["id"])["status"]
        drop("person.at", "2")
        drop("presence.press", "owner")
        at_fire = act(b["id"])
        time.sleep(0.4)
        h = prop("lift_height_m", owner)
        drop("person.at", "none")
        check("preconditions are read at arming and again at firing: a person 2 m away refuses the arming (refused, "
              "precondition-failed people_in_zone == 0), and a person who walks in after arming fails the fire "
              "(failed, precondition-failed); the lift stays up",
              at_arm["status"] == "refused" and at_arm["error"].startswith("precondition-failed: people_in_zone == 0")
              and b_armed == "armed" and at_fire["status"] == "failed"
              and at_fire["error"].startswith("precondition-failed: people_in_zone == 0") and h >= 1.2,
              f"b_armed={b_armed} at_fire={at_fire.get('status')} {at_fire.get('error')} h={h} "
              f"at_arm={at_arm.get('status')} {at_arm.get('error')}")

        # riskWhen: driving becomes hazardous while a person is near.
        x0 = prop("position_x_m", owner)
        s1, w1 = drive(op, "east", 1.2)
        w1 = w1.get("data", {})
        drop("person.at", "2.5")
        (d / "button.press").touch()
        e2e.until(lambda: act(w1["id"])["status"] != "awaiting-approval", 5, "the approved drive")
        w1 = act(w1["id"])
        time.sleep(0.4)
        moved = prop("position_x_m", owner) != x0 or prop("speed_mps", owner) != 0
        check("a drive approved as write while nobody was near is refused just before it is sent when a person walks in: "
              "failed, precondition-failed, and the robot has not moved",
              s1 == 202 and w1["risk"] == "write" and w1["status"] == "failed"
              and w1["error"].startswith("precondition-failed") and not moved, f"{s1} {w1} {moved}")
        s2, w2 = drive(op, "east", 0.5)
        w2 = w2.get("data", {})
        c2 = call("POST", f"/heart/v1/actions/{w2.get('id')}/decision", op, {"decision": "cancel"})
        drop("person.at", "unknown")
        s3, w3 = drive(op, "east", 0.5)
        w3 = w3.get("data", {})
        call("POST", f"/heart/v1/actions/{w3.get('id')}/decision", op, {"decision": "cancel"})
        drop("person.at", "none")
        s4, w4 = drive(op, "east", 0.5)
        drive(op, "east", 0)
        check("riskWhen raises the risk: with a person 2.5 m away, a 0.5 m/s drive (inside the human envelope) is "
              "hazardous and waits for a person; an unreadable scanner reading counts as holding; with nobody near it "
              "runs at once as write",
              s2 == 202 and w2["risk"] == "hazardous" and w2["status"] == "awaiting-approval" and c2[0] == 200
              and s3 == 202 and w3["risk"] == "hazardous" and s4 == 200 and w4["data"]["risk"] == "write",
              f"{s2} {w2} {s3} {w3} {s4}")

        # Never automatic: no allowlist entry or human envelope for a hazardous target.
        entry = {"target": "robot.lift", "initiators": ["human"], "envelope": {"max": 1.8}}
        r_l = call("PUT", "/heart/v1/tending/allowlist/robot.lift", owner, entry)
        r_d = call("PUT", "/heart/v1/tending/allowlist/robot.drive", owner, {**entry, "target": "robot.drive"})
        r_r = call("PUT", "/heart/v1/tending/allowlist/POST%20%2Fheart%2Fv1%2Fsafety%2Frelease", owner,
                   {"target": "POST /heart/v1/safety/release", "initiators": ["rule"]})
        check("an allowlist entry or human envelope naming robot.lift or the release of a stop is refused: 400 "
              "invalid-request; robot.drive (hazardous only with a person near) is not refused as hazardous, and this "
              "robot's allowlist is fixed at commissioning (403)",
              all(code_of(r) == (400, "invalid-request") for r in (r_l, r_r)) and code_of(r_d) == (403, "capability-not-allowed"),
              f"{r_l} {r_d} {r_r}")

        # The safety module: a stop request needs no approval and no control, even when the robot is unwell.
        ren.stop.set()
        ren.join()
        e2e.until(lambda: get("/heart/v1/pulse", owner)["data"]["status"] == "degraded", 10, "control-lost: degraded")
        call("POST", "/heart/v1/tending/stop", owner, {"reason": "test"})
        n = len(actions())
        bad = [code_of(call("POST", "/heart/v1/safety/stop", lead, {"category": 3})),
               code_of(call("POST", "/heart/v1/safety/stop", lead, {"category": 1, "colour": "red"})),
               code_of(call("POST", "/heart/v1/safety/stop", None, {"category": 1}))]
        body = {"category": 2, "reason": "test: a person must check the pallet"}
        req_errors = [x.message for x in jsonschema.Draft202012Validator(
            json.loads((SCHEMAS / "safety-stop-request.schema.json").read_text())).iter_errors(body)]
        s, st = call("POST", "/heart/v1/safety/stop", lead, body)
        msgs.append(st)
        hs = st.get("data", {}).get("heartStop", {})
        ev = next((e["data"] for e in g("/heart/v1/rhythm")["items"] if e["data"]["name"] == "system.safety.stop-requested"), {})
        check("a stop request (category 2) from the shift lead, who holds no control, while HEART is degraded and "
              "automatic action is stopped: 200 heart.safety, the controller stopped the robot, no Action, "
              "system.safety.stop-requested recorded; a bad category or field 400, no key 401",
              s == 200 and st["type"] == "heart.safety" and st["data"]["stopped"] is True and hs.get("state") == "stopped"
              and hs.get("category") == 2 and hs.get("by") == "lead" and hs.get("controller") and not req_errors
              and len(actions()) == n and ev.get("attributes", {}).get("status") == "degraded"
              and ev["attributes"].get("holdsControl") is False
              and bad == [(400, "invalid-request"), (400, "invalid-request"), (401, "unauthenticated")]
              and prop("speed_mps", owner) == 0, f"{s} {st} {ev} {bad}")
        ls, lst = local(d / "heart.sock", "POST", "/heart/v1/safety/stop", {"category": 0})
        msgs.append(lst)
        check("the person at the robot can ask too (category 0, on the local interface)",
              ls == 200 and lst["data"]["heartStop"]["category"] == 0 and lst["data"]["category"] == 0, str(lst))

        # The e-stop and the scanner's protective stop are never released through HEART.
        s, a = call("POST", "/heart/v1/safety/release", lead, {"reason": "test"})
        rid = a.get("data", {}).get("id")
        drop("presence.press", "owner")
        armed = act(rid)["status"]
        drop("estop.press")
        e_view = safety()["data"]
        r_e = call("POST", "/heart/v1/safety/release", lead, {})
        drop("presence.press", "owner")
        fired = act(rid)
        drop("estop.release")
        drop("person.at", "0.5")
        time.sleep(0.4)
        p_view = safety()["data"]
        r_p = call("POST", "/heart/v1/safety/release", owner, {})
        drop("person.at", "none")
        time.sleep(0.4)
        still = safety()["data"]
        check("with the e-stop pressed at the robot, a release is refused (409 conflict), and a release armed before it "
              "fails when fired; with the scanner's protective stop in force (a person 0.5 m away), 409 conflict; "
              "HEART's own stop stays in force",
              armed == "armed" and e_view["estop"] is True and e_view["stopped"] is True and e_view["category"] == 0
              and code_of(r_e) == (409, "conflict") and "emergency stop" in r_e[1].get("detail", "")
              and fired["status"] == "failed" and fired["error"].startswith("conflict")
              and p_view["protectiveStop"] == {"active": True, "source": "the robot's safety scanner"}
              and code_of(r_p) == (409, "conflict") and "protective stop" in r_p[1].get("detail", "")
              and still["heartStop"]["state"] == "stopped" and still["stopped"] is True and still["estop"] is False,
              f"{armed} {e_view} {r_e} {fired} {p_view} {r_p} {still}")

        # Releasing HEART's own stop: hazardous, arm then fire.
        s, a = call("POST", "/heart/v1/safety/release", lead, {"reason": "checked"})
        a = a.get("data", {})
        own = decide(a.get("id"), lead, **presence)
        drop("presence.press", "owner")
        rel_armed = act(a["id"])
        early = execute(a["id"], lead, **presence)
        drop("presence.press", "owner")
        rel = act(a["id"])
        after = safety()["data"]
        again = call("POST", "/heart/v1/safety/release", lead, {})
        check("a release is hazardous: it waits (202, operation POST /heart/v1/safety/release, physical), the owner's "
              "proof arms it (wouldSend), only the owner fires it, and then HEART's stop is released "
              "(system.safety.released); with nothing to release, 409 conflict",
              s == 202 and a["risk"] == "hazardous" and a["operation"] == "POST /heart/v1/safety/release"
              and a["physical"] is True and code_of(own) == (403, "capability-not-allowed")
              and rel_armed["status"] == "armed" and rel_armed.get("wouldSend")
              and code_of(early) == (403, "capability-not-allowed") and rel["status"] == "succeeded"
              and after["heartStop"]["state"] == "released" and after["stopped"] is False
              and "system.safety.released" in names() and code_of(again) == (409, "conflict"),
              f"{a} {own} {rel_armed} {early} {rel} {after} {again}")

        msgs += [get("/.well-known/heart-card.json", lead), safety(None), safety(lead), get("/heart/v1/pulse", owner)]
        msgs += g("/heart/v1/rhythm")["items"] + actions() + g("/heart/v1/properties")["items"]
        invalid = [(m.get("type"), e[0]) for m in msgs for e in [errors(m)] if e]
        types = sorted({m.get("type") for m in msgs})
        check(f"every hazard and safety message is valid against the official schemas ({len(msgs)} messages: "
              f"{', '.join(types)})", not invalid and "heart.safety" in types and "heart.action" in types, str(invalid[:3]))
    finally:
        sim.terminate()
        sim.wait(timeout=10)


def start_sim(d, log_name, duration):
    log_path = d / log_name
    with open(log_path, "w") as logf:
        sim = subprocess.Popen([sys.executable, str(SIM), "--no-monitor", "--speed", "5", "--seed", "11", "--duration",
                                str(duration), "--port", str(API_PORT)], stdout=logf, stderr=logf, cwd=d)
    text = log_path.read_text
    keys = {}
    for name, pat in (("owner", r"owner key for private views: (\S+)\)"), ("op", r"Remote operator key \(.*\): (\S+)"),
                      ("lead", r"Shift lead key \(.*\): (\S+)"), ("temp", r"Temporary picker key \(.*\): (\S+)"),
                      ("tech", r"Technician key \(.*\): (\S+)")):
        keys[name] = e2e.until(lambda: re.search(pat, text()), 15, name).group(1)
    e2e.until(lambda: (d / "heart.sock").exists(), 5, "the pendant socket")
    return sim, text, keys


def mission_tests(work):
    """Part 1c: commands that expire, Action stages and missions (API Standard 6.3 rules 7 and 8, 13.2 rule 26).
    The test is the remote operator, the shift lead, the warehouse manager (owner) and the picker."""
    d = work / "mission"
    d.mkdir()
    sim, text, k = start_sim(d, "simulator.log", 240)
    owner, op, lead, temp = k["owner"], k["op"], k["lead"], k["temp"]
    msgs = []
    try:
        def g(path, key=owner):
            b = get(path, key)
            msgs.extend(b["items"] if "items" in b else [b])
            return b

        def act(aid):
            return g(f"/heart/v1/actions/{aid}")["data"]

        def actions():
            return g("/heart/v1/actions")["items"]

        def names():
            return [e["data"]["name"] for e in g("/heart/v1/rhythm")["items"]]

        def summaries(name):
            return [e["data"]["summary"] for e in g("/heart/v1/rhythm")["items"] if e["data"]["name"] == name]

        def alert_open(code):
            return any(a["data"]["code"] == code and a["data"]["status"] != "resolved"
                       for a in g("/heart/v1/arrhythmias")["items"])

        def drop(name, content=""):
            put_file(d / name, content)
            e2e.until(lambda: not (d / name).exists(), 5, name)
            time.sleep(0.05)

        def press(aid):
            drop("button.press", aid)

        def mission(mid, key=owner):
            return g(f"/heart/v1/missions/{mid}", key)["data"]

        def keep(r):
            if r[1].get("specversion"):               # an envelope, not a problem
                msgs.append(r[1])
            return r

        def ctl(mid, what, key=op, **body):
            return keep(call("POST", f"/heart/v1/missions/{mid}/{what}", key, body))

        def upload(steps, ends=300, key=op, **extra):
            return keep(call("POST", "/heart/v1/missions", key, {"title": "Test mission", "steps": steps,
                                                                  "endsBy": stamp(ends), **extra}))

        def approved(steps, ends=300, **extra):
            s, b = upload(steps, ends, **extra)
            assert s == 202, (s, b)
            press(b["data"]["id"])
            return act(b["data"]["id"])["missionId"]

        def step_is(mid, sid, status, sec=20):
            return e2e.until(lambda: next(s for s in mission(mid)["steps"] if s["id"] == sid)["status"] == status,
                             sec, f"step {sid} {status}")

        def status_is(mid, *st, sec=20):
            return e2e.until(lambda: mission(mid)["status"] in st, sec, f"mission {'/'.join(st)}")

        def stages(a):
            return [x["stage"] for x in a.get("stages", [])]

        def view(key=owner):
            return g("/heart/v1/authority", key)["data"]

        goto = lambda sid, to, **x: {"id": sid, "capability": "robot.goto", "arguments": {"to": to}, **x}  # noqa: E731
        lift = lambda sid, h, **x: {"id": sid, "capability": "robot.lift", "arguments": {"heightM": h}, **x}  # noqa: E731
        presence = {"presence": {"method": "webauthn", "digest": "0" * 64, "proof": "x"}}

        # The Card, and the order runner kept out of the way (its claim is denied).
        card = g("/.well-known/heart-card.json")["data"]
        caps = {c["name"]: c for c in card["capabilities"]}
        check("the Card offers module mission (shares: public), limits.maxValidSec 2, and robot.goto for a rule caller "
              "too (the order runner's missions)",
              "mission" in card["modules"] and card["shares"].get("mission") == "public"
              and card["limits"].get("maxValidSec") == 2 and caps["robot.goto"]["callers"] == ["human", "rule"]
              and caps["robot.lift"]["callers"] == ["human"], json.dumps({k: card.get(k) for k in ("modules", "limits")}))
        rc = e2e.until(lambda: next((a["data"] for a in actions() if a["data"]["status"] == "awaiting-approval"), None),
                       10, "the order runner's claim")
        call("POST", f"/heart/v1/actions/{rc['id']}/decision", owner, {"decision": "deny"})

        # Commands that expire (6.3 rule 7), and stages (rule 8).
        s, a = claim(op, "remote", 1, reason="expiry tests")
        press(a["data"]["id"])
        lease = poll(lambda: (view(op).get("holder") or {}).get("lease"), 5)
        ren = Renewer(op, lease)
        ren.start()
        path = "/heart/v1/capabilities/robot.drive/invoke"
        body = {"arguments": {"direction": "east", "speed": 0.5}}
        n = len(actions())
        r_none = call("POST", path, op, body)
        r_far = call("POST", path, op, body, {"Heart-Valid-Until": stamp(3)})
        r_far30 = call("POST", path, op, body, {"Heart-Valid-Until": stamp(30)})
        r_late = call("POST", path, op, body, {"Heart-Valid-Until": stamp(-1)})
        r_bad = call("POST", path, op, body, {"Heart-Valid-Until": "tomorrow"})
        r_nb = call("POST", path, op, body, {"Heart-Valid-Until": stamp(2), "Heart-Not-Before": stamp(1.5)})
        retry = LAST.get("Retry-After")
        r_nh = call("POST", path, lead, body)
        r_ren = call("POST", "/heart/v1/authority/renew", op, {"lease": lease}, {"Heart-Valid-Until": stamp(-1)})
        check("a command that needs control must carry Heart-Valid-Until: none 400, more than maxValidSec (2 s) ahead "
              "400 (3 s and 30 s), not a time 400; one that arrives after it 409 expired (a renewal too); before Heart-Not-Before 409 "
              "conflict with Retry-After; control is checked first (a non-holder without the header: 409 "
              "not-control-holder); none of them creates an Action",
              code_of(r_none) == (400, "invalid-request") and code_of(r_far) == (400, "invalid-request")
              and code_of(r_far30) == (400, "invalid-request") and "maxValidSec" in r_far[1].get("detail", "")
              and code_of(r_bad) == (400, "invalid-request") and code_of(r_late) == (409, "expired")
              and code_of(r_ren) == (409, "expired") and code_of(r_nb) == (409, "conflict") and retry in ("1", "2")
              and code_of(r_nh) == (409, "not-control-holder") and len(actions()) == n,
              f"{r_none} {r_far} {r_far30} {r_bad} {r_late} {r_ren} {r_nb} {retry} {r_nh}")
        s, ok = invoke("robot.drive", {"direction": "east", "speed": 0.5}, op, valid=2)
        okd = ok.get("data", {})
        s0, _ = invoke("robot.drive", {"direction": "east", "speed": 0}, op)
        check("a command inside its time runs: the Action carries validUntil and its stages accepted, started, "
              "completed, each with its time",
              s == 200 and s0 == 200 and okd["status"] == "succeeded" and "validUntil" in okd
              and stages(okd) == ["accepted", "started", "completed"] and all("at" in x for x in okd["stages"]),
              str(okd))
        time.sleep(0.5)
        x0 = prop("position_x_m", owner)
        s, w = invoke("robot.drive", {"direction": "east", "speed": 1.2}, op, valid=2)
        w = w.get("data", {})
        time.sleep(2.5)
        press(w.get("id", ""))
        late = act(w["id"])
        time.sleep(0.4)
        check("a fast drive valid for 2 s waits for a person; approved after its time it ends expired (stage failed, "
              "code expired) and nothing is sent: the robot has not moved",
              s == 202 and late["status"] == "expired" and late["error"].startswith("expired")
              and late["stages"][-1].get("code") == "expired" and stages(late) == ["accepted", "failed"]
              and prop("position_x_m", owner) == x0 and prop("speed_mps", owner) == 0
              and "just before it was sent: 409 expired" in text(), f"{late} {x0}")
        ren.stop.set()
        ren.join()
        call("POST", "/heart/v1/authority/release", op, {"lease": lease})

        # A mission is checked whole before anyone is asked.
        n = len(actions())
        plan = [goto("aisle", "aisle-2"), lift("lift", 1.0), goto("dock", "dock")]
        bad = {
            "an unknown capability": (upload([{"id": "a", "capability": "robot.fly"}]), 400, "invalid-request"),
            "bad arguments": (upload([goto("a", "the-moon")]), 400, "invalid-request"),
            "a lift too high": (upload([lift("a", 3)]), 422, "out-of-range"),
            "no endsBy": (call("POST", "/heart/v1/missions", op, {"title": "x", "steps": plan}), 400,
                          "invalid-request"),
            "endsBy in the past": (upload(plan, -5), 400, "invalid-request"),
            "two triggers": (upload([goto("a", "dock", at=stamp(5), after="b"), goto("b", "dock")]), 400,
                             "invalid-request"),
            "a branch to no step": (upload([lift("a", 1, onFailure="branch:nowhere")]), 400, "invalid-request"),
            "two steps with one id": (upload([goto("a", "dock"), goto("a", "dock")]), 400, "invalid-request"),
            "an unknown field": (upload(plan, colour="red"), 400, "invalid-request"),
            "no key": (upload(plan, key=None), 401, "unauthenticated"),
        }
        wrong = [f"{name}: {r[0][0]} {r[0][1].get('code')}" for name, r in bad.items() if code_of(r[0]) != r[1:]]
        check("a mission is checked whole before anyone is asked: an unknown capability, bad arguments, no or a past "
              "endsBy, two triggers, a branch to no step, a repeated id or an unknown field 400 (a lift too high 422), "
              "no key 401, and no Action is created",
              not wrong and len(actions()) == n, str(wrong))

        # One approval creates it; the twin first; then it runs, holding autonomy control.
        s, up = upload(plan, simulateFirst=True, resumeWithinSec=3)
        upd = up.get("data", {})
        r_key = call("POST", f"/heart/v1/actions/{upd.get('id')}/decision", owner, {"decision": "approve"})
        press(upd["id"])
        done = act(upd["id"])
        mid = done.get("missionId")
        m = mission(mid)
        pub = g(f"/heart/v1/missions/{mid}", None)
        lst = g("/heart/v1/missions", None)["items"]
        check("POST /heart/v1/missions: one destructive Action whose arguments hold every step waits for a person (the "
              "key alone: 403 presence-required); a person's press creates the mission: approved, risk hazardous (its "
              "lift), every step waiting; the public view holds only status",
              s == 202 and upd["operation"] == "POST /heart/v1/missions" and upd["risk"] == "destructive"
              and upd["physical"] is True and len(upd["arguments"]["steps"]) == 3
              and code_of(r_key) == (403, "presence-required") and done["status"] == "succeeded"
              and stages(done) == ["accepted", "started", "completed"] and m["status"] == "approved"
              and m["actionId"] == upd["id"] and m["risk"] == "hazardous"
              and all(x["status"] == "waiting" for x in m["steps"]) and pub["data"] == {"status": "approved"}
              and pub["heartprivacy"] == "public" and all(set(x["data"]) == {"status"} for x in lst),
              f"{s} {upd} {r_key} {m} {pub}")
        x0, n = prop("position_x_m", owner), len(actions())
        r_early = ctl(mid, "start")
        s, sim_m = ctl(mid, "simulate")
        exp = [x.get("expected", {}) for x in sim_m.get("data", {}).get("steps", [])]
        check("simulateFirst: start before a simulation 409 conflict; the twin predicts each step (to aisle-2, the "
              "lift waits for two people, back to the dock), touching nothing",
              code_of(r_early) == (409, "conflict") and s == 200 and "simulatedAt" in sim_m["data"]
              and len(exp) == 3 and all(e.get("ok") for e in exp) and "aisle-2" in exp[0]["note"]
              and exp[1].get("waitsForPeople") == 2 and "dock" in exp[2]["note"]
              and prop("position_x_m", owner) == x0 and len(actions()) == n, str(exp))
        s, a = claim(op, "remote", 1)
        press(a["data"]["id"])
        lease = poll(lambda: (view(op).get("holder") or {}).get("lease"), 5)
        ren = Renewer(op, lease)
        ren.start()
        r_busy = ctl(mid, "start")
        ren.stop.set()
        ren.join()
        call("POST", "/heart/v1/authority/release", op, {"lease": lease})
        s, st = ctl(mid, "start")
        v, pv = view(), view(None)
        lease_end = abs(e2e_time(v["holder"].get("leaseUntil")) - e2e_time(m["endsBy"]))
        check("start while someone else holds control: 409 conflict. Started, the mission holds autonomy control "
              "with a lease that ends at its endsBy (public: held, autonomy, leased)",
              code_of(r_busy) == (409, "conflict") and s == 200 and st["data"]["status"] == "running"
              and v["holder"]["kind"] == "autonomy" and v["holder"]["principal"] == f"mission:{mid}"
              and v["holder"]["lease"] == mid and lease_end < 1.5
              and pv == {"state": "held", "holder": {"kind": "autonomy", "leased": True}}, f"{r_busy} {v}")
        step_is(mid, "lift", "awaiting-approval")
        m = mission(mid)
        a1, a2 = act(m["steps"][0]["actionId"]), act(m["steps"][1]["actionId"])
        time.sleep(0.3)
        check("each step passes its own checks without asking again: the goto to aisle-2 is done when the robot is "
              "there (stages accepted, started, completed); the hazardous lift step waits for its own people, and "
              "nothing is sent",
              m["steps"][0]["status"] == "done" and a1["status"] == "succeeded" and a1["missionId"] == mid
              and a1["initiator"] == {"kind": "rule", "id": f"mission:{mid}"}
              and stages(a1) == ["accepted", "started", "completed"] and prop("zone", owner) == "aisle-2"
              and a2["status"] == "awaiting-approval" and a2["risk"] == "hazardous" and a2["missionId"] == mid
              and prop("lift_height_m", owner) == 0 and "tending.mission.started" in names(), f"{m} {a1} {a2}")
        aid = a2["id"]
        drop("presence.press", f"lead {aid}")
        drop("presence.press", f"owner {aid}")
        armed = act(aid)
        early = execute_call(aid, lead, presence)
        drop("presence.press", f"owner {aid}")
        status_is(mid, "completed", sec=20)
        m = mission(mid)
        acts3 = [act(x["actionId"]) for x in m["steps"]]
        v = view()
        check("the lift step: two people approve and arm it, only the second fires it; then the robot drives back to "
              "the dock and the mission completes: every step done, every step's Action with stages accepted, "
              "started, completed; control given up; tending.mission.step and tending.mission.completed recorded",
              armed["status"] == "armed" and code_of(early) == (403, "capability-not-allowed")
              and all(x["status"] == "done" for x in m["steps"]) and "endedAt" in m
              and all(stages(x) == ["accepted", "started", "completed"] for x in acts3)
              and prop("lift_height_m", owner) == 1.0 and prop("zone", owner) == "dock" and v["state"] == "free"
              and {"tending.mission.step", "tending.mission.completed"} <= set(names())
              and not alert_open("system.mission-failed"), f"{m} {v}")

        # onFailure: a picker walks in at the lift.
        mid2 = approved([goto("aisle", "aisle-1"), lift("lift", 0.5, onFailure="branch:dock"), goto("dock", "dock")])
        ctl(mid2, "start")
        step_is(mid2, "lift", "awaiting-approval")
        aid = mission(mid2)["steps"][1]["actionId"]
        drop("person.at", "2")
        drop("presence.press", f"lead {aid}")
        drop("presence.press", f"owner {aid}")
        drop("person.at", "none")
        status_is(mid2, "completed")
        m2, la = mission(mid2), act(aid)
        check("onFailure branch:dock: a picker 2 m away fails the lift's precondition when it is armed (refused, "
              "stage failed, code precondition-failed); the mission branches to the dock step and completes; no "
              "system.mission-failed",
              [x["status"] for x in m2["steps"]] == ["done", "failed", "done"] and la["status"] == "refused"
              and la["stages"][-1].get("code") == "precondition-failed" and prop("lift_height_m", owner) == 1.0
              and not alert_open("system.mission-failed") and "branches to step dock" in text(), f"{m2} {la}")
        mid3 = approved([lift("lift", 0.2, onFailure="hold"), goto("dock", "dock")])
        ctl(mid3, "start")
        step_is(mid3, "lift", "awaiting-approval")
        aid = mission(mid3)["steps"][0]["actionId"]
        drop("person.at", "2")
        drop("presence.press", f"lead {aid}")
        drop("presence.press", f"owner {aid}")
        drop("person.at", "none")
        status_is(mid3, "paused")
        held = mission(mid3)
        s, ab = ctl(mid3, "abort", temp, reason="test")
        check("onFailure hold: the mission pauses for a person (tending.mission.paused); aborting it needs no approval "
              "(the picker's key); it ends aborted and raises system.mission-failed (tending.mission.aborted)",
              held["steps"][0]["status"] == "failed" and held["steps"][1]["status"] == "waiting" and s == 200
              and ab["data"]["status"] == "aborted" and "Aborted by temp" in ab["data"].get("reason", "")
              and alert_open("system.mission-failed") and "tending.mission.aborted" in names()
              and any("holds for a person" in x for x in summaries("tending.mission.paused")), f"{held} {ab}")

        # Pause, resume, Stop, a reclaim at the robot, skip.
        mid4 = approved([goto("far", "aisle-8"), goto("back", "dock")], resumeWithinSec=3)
        ctl(mid4, "start")
        e2e.until(lambda: prop("robot_mode", owner) == "goto", 5, "the robot to drive")
        s1, p1 = ctl(mid4, "pause", temp)
        time.sleep(0.4)
        moving, v = prop("speed_mps", owner), view()
        s2, r1 = ctl(mid4, "resume")
        e2e.until(lambda: prop("robot_mode", owner) == "goto", 5, "the robot to drive again")
        ctl(mid4, "pause", temp)
        time.sleep(3.5)
        s3, r2 = ctl(mid4, "resume")
        r2d = r2.get("data", {})
        still = mission(mid4)["status"]
        press(r2d.get("id", ""))
        after = mission(mid4)["status"]
        check("pause needs no approval (the picker's key): paused, the robot stops, control is given up; resume within "
              "resumeWithinSec (3 s) is a write (200 running); after it, destructive: a new Action waits for a person "
              "(POST /heart/v1/missions/{id}/resume), and runs when approved",
              s1 == 200 and p1["data"]["status"] == "paused" and moving == 0 and v["state"] == "free"
              and s2 == 200 and r1["data"]["status"] == "running" and s3 == 202 and r2d["risk"] == "destructive"
              and r2d["operation"] == f"POST /heart/v1/missions/{mid4}/resume" and r2d["missionId"] == mid4
              and still == "paused" and after == "running" and act(r2d["id"])["status"] == "succeeded",
              f"{s1} {p1} {moving} {s2} {s3} {r2d} {still} {after}")
        loss = view().get("lastLoss")
        s, ctl_msg = call("POST", "/heart/v1/tending/stop", owner, {"reason": "test"})
        msgs.append(ctl_msg)
        m4, v = mission(mid4), view()
        mode = prop("robot_mode", owner)
        r_st = ctl(mid4, "resume")
        s_put, put = call("PUT", "/heart/v1/tending/autonomy", owner, {"max": 1})
        press(put["data"]["id"])
        s_r, r3 = ctl(mid4, "resume")
        if s_r == 202:
            press(r3["data"]["id"])
        running = status_is(mid4, "running", sec=5)
        check("Stop pauses a running mission (tending.mission.paused, Stop paused the mission) without a link-loss "
              "policy (no return-home); while automatic action is stopped, resume answers 409 autonomy-stopped; "
              "started again, it resumes",
              s == 200 and m4["status"] == "paused" and v["state"] == "free" and v.get("lastLoss") == loss
              and mode != "returning-home" and code_of(r_st) == (409, "autonomy-stopped") and s_put == 202
              and running and any("Stop paused" in x for x in summaries("tending.mission.paused")),
              f"{m4['status']} {v} {mode} {r_st}")
        drop("pendant.press", "")
        paused = status_is(mid4, "paused", sec=5)
        hv = view()
        r_conf = ctl(mid4, "resume")
        drop("pendant.press", "release")
        s_r, r4 = ctl(mid4, "resume")
        if s_r == 202:
            press(r4["data"]["id"])
        status_is(mid4, "running", sec=5)
        s_sk, sk = ctl(mid4, "skip")
        status_is(mid4, "completed")
        m4 = mission(mid4)
        check("a reclaim at the robot (the pendant) pauses the mission at once; resume while the person holds control "
              "409 conflict; after their release it resumes; skip (a write) skips the step it is on, and the mission "
              "completes with the next one",
              paused and hv["holder"]["kind"] == "local" and code_of(r_conf) == (409, "conflict") and s_sk == 200
              and [x["status"] for x in m4["steps"]] == ["skipped", "done"] and prop("zone", owner) == "dock"
              and any("took control" in x for x in summaries("tending.mission.paused")), f"{hv} {r_conf} {m4}")
        mid5 = approved([goto("far", "aisle-8")], ends=4)
        ctl(mid5, "start")
        status_is(mid5, "failed", sec=10)
        m5 = mission(mid5)
        check("a mission that reaches its endsBy before its last step ends failed (system.mission-failed)",
              "endsBy" in m5.get("reason", "") and alert_open("system.mission-failed"), str(m5))

        # Saved: a mission goes on after a restart of the HEART.
        e2e.until(lambda: view()["state"] == "free", 10, "control free")
        mid6 = approved([goto("go", "aisle-1"), goto("later", "aisle-2", at=stamp(12))])
        ctl(mid6, "start")
        step_is(mid6, "go", "done")
        r_del = call("DELETE", f"/heart/v1/missions/{mid6}", owner)
        r_del4 = call("DELETE", f"/heart/v1/missions/{mid4}", owner)
        gone = call("GET", f"/heart/v1/missions/{mid4}", owner)[0]
        invalid = [(m.get("type"), e[0]) for m in msgs for e in [errors(m)] if e]
        msgs.clear()
        sim.terminate()
        sim.wait(timeout=10)
        sim, text, k = start_sim(d, "simulator-2.log", 60)
        owner = k["owner"]
        after_restart = mission(mid6, owner)
        status_is(mid6, "completed", sec=30)
        m6 = mission(mid6, owner)
        check("missions are saved: DELETE of a running mission 409 conflict, of an ended one 204; after a restart of "
              "the HEART the running mission goes on from its step, takes control again, and completes",
              code_of(r_del) == (409, "conflict") and r_del4[0] == 204 and gone == 404
              and after_restart["status"] == "running" and after_restart["steps"][0]["status"] == "done"
              and [x["status"] for x in m6["steps"]] == ["done", "done"] and prop("zone", owner) == "aisle-2"
              and "it goes on from step later" in text(), f"{r_del} {r_del4} {after_restart} {m6}")
        msgs += get("/heart/v1/missions", owner)["items"] + get("/heart/v1/actions", owner)["items"]
        msgs += get("/heart/v1/rhythm", owner)["items"] + [get("/.well-known/heart-card.json", owner)]
        invalid += [(m.get("type"), e[0]) for m in msgs for e in [errors(m)] if e]
        types = sorted({m.get("type") for m in msgs})
        check(f"every mission and expiry message is valid against the official schemas (heart.mission, heart.action "
              f"with stages and validUntil; {', '.join(types)})",
              not invalid and "heart.mission" in types and "heart.action" in types, str(invalid[:3]))
    finally:
        sim.terminate()
        sim.wait(timeout=10)


# The public fields of each machine module (their schemas' x-heart-privacy: public).
MODULE_PUBLIC = {"heart.motion": {"state", "mode"}, "heart.zones": {"breached"}, "heart.maps": {"localization"},
                 "heart.tools": set(), "heart.power": {"mode"}, "heart.recorder": {"recording"},
                 "heart.operator": {"present"}, "heart.permits": {"lockedOut"}, "heart.environment": set()}


def machine_tests(work):
    """Part 1d: the machine modules (API Standard 13.2 rule 27; Part 6, Section 9.6). The test is the remote
    operator, the shift lead, the warehouse manager (owner), the picker, a technician and the person at the robot."""
    d = work / "machine"
    d.mkdir()
    sim, text, k = start_sim(d, "simulator.log", 240)
    owner, op, lead, temp, tech = k["owner"], k["op"], k["lead"], k["temp"], k["tech"]
    sock = d / "heart.sock"
    msgs = []
    try:
        def g(path, key=owner):
            b = get(path, key)
            msgs.extend(b["items"] if "items" in b else [b])
            return b

        def mod(name, key=owner):
            return g(f"/heart/v1/{name}", key)

        def act(aid):
            return g(f"/heart/v1/actions/{aid}")["data"]

        def actions():
            return g("/heart/v1/actions")["items"]

        def mine():
            """People's Actions only: the order runner may ask for control again at any time."""
            return [a for a in actions() if a["data"]["initiator"]["kind"] != "rule"]

        def names():
            return [e["data"]["name"] for e in g("/heart/v1/rhythm")["items"]]

        def alert_open(code):
            return any(a["data"]["code"] == code and a["data"]["status"] != "resolved"
                       for a in g("/heart/v1/arrhythmias")["items"])

        def drop(name, content=""):
            put_file(d / name, content)
            e2e.until(lambda: not (d / name).exists(), 5, name)
            time.sleep(0.05)

        def press(aid):
            drop("button.press", aid)

        def keep(r):
            if r[1].get("specversion"):
                msgs.append(r[1])
            return r

        def req(method, path, key=op, body=None, valid=None):
            return keep(call(method, path, key, body if body is not None else ({} if method != "GET" else None),
                             None if valid is None else {"Heart-Valid-Until": stamp(valid)}))

        def stages(a):
            return [x["stage"] for x in a.get("stages", [])]

        def view(key=owner):
            return g("/heart/v1/authority", key)["data"]

        presence = {"presence": {"method": "webauthn", "digest": "0" * 64, "proof": "x"}}
        shape = {"type": "Polygon", "coordinates": [[[10, 1.5], [14, 1.5], [14, 31], [10, 31], [10, 1.5]]],
                 "frame": "warehouse"}

        # The Card and the views.
        card, pub_card = g("/.well-known/heart-card.json")["data"], g("/.well-known/heart-card.json", None)["data"]
        check("the Card offers the machine modules motion, zones, maps, tools, power, recorder, operator, permits and "
              "environment (shares: public) and custom (shares: private)",
              set(MODULES) | {"custom"} <= set(card["modules"]) and all(card["shares"].get(m) == "public" for m in MODULES)
              and card["shares"].get("custom") == "private" and pub_card["modules"] == card["modules"],
              json.dumps({k: card.get(k) for k in ("modules", "shares")}))
        pub = {m: mod(m, None) for m in MODULES}
        full = {m: mod(m) for m in MODULES}
        mid = {m: mod(m, op) for m in MODULES}
        bad = [m for m in MODULES if set(pub[m]["data"]) - MODULE_PUBLIC[f"heart.{m}"] or pub[m]["heartprivacy"] != "public"
               or pub[m]["type"] != f"heart.{m}"]
        check("each module answers its GET with heart.<module>; the public view holds only its public fields (motion: "
              "state and mode; zones: breached; maps: localization; power: mode; recorder: recording; operator: present; "
              "permits: lockedOut; tools and environment: nothing)",
              not bad and pub["motion"]["data"]["state"] in ("idle", "moving", "holding", "stopped")
              and pub["permits"]["data"] == {"lockedOut": False} and pub["operator"]["data"] == {"present": False}
              and pub["tools"]["data"] == {} and pub["environment"]["data"] == {}, f"{bad} {[pub[m]['data'] for m in MODULES]}")
        f = {m: full[m]["data"] for m in MODULES}
        zones = {z["id"]: z for z in f["zones"]["zones"]}
        check("the full views hold the robot's own values: pose, speed, limits and named places; the fire-exit no-go "
              "zone and the scanner's people zone (source machine); the map and localisation; the forks; the battery, "
              "budget and draw; the black box; the readings (temperature, humidity, floor)",
              f["motion"]["limits"] == {"maxSpeed": 1.5, "maxAccel": 0.8, "maxForce": 600.0}
              and "dock" in f["motion"]["places"] and f["motion"]["pose"]["frame"] == "warehouse"
              and abs(f["motion"]["pose"]["x"] - prop("position_x_m", owner)) < 1.5
              and zones.get("fire-exit", {}).get("kind") == "no-go" and zones.get("people-scanner", {}).get("source") == "machine"
              and f["maps"]["active"] == "hall-a" and f["maps"]["localization"]["state"] == "good"
              and f["tools"]["tools"][0]["id"] == "forks" and f["power"]["mode"] == "balanced"
              and f["power"]["budgetW"] == 700 and f["power"]["sources"][0]["id"] == "battery"
              and f["recorder"]["retentionSec"] == 600 and f["recorder"]["frozen"] == []
              and {x["name"] for x in f["environment"]["readings"]} == {"temperature", "humidity", "floor"}
              and full["recorder"]["heartprivacy"] == "internal" and mid["motion"]["heartprivacy"] == "internal",
              json.dumps(f)[:900])

        # The camera: a stream that may show people, private.
        cam = [p for p in g("/heart/v1/properties")["items"] if p["data"]["name"].endswith(".front_camera")]
        cam_op = [p for p in g("/heart/v1/properties", op)["items"] if p["data"]["name"].endswith(".front_camera")]
        cam_pub = [p for p in g("/heart/v1/properties", None)["items"] if p["data"]["name"].endswith(".front_camera")]
        defs, defs_op = g("/heart/v1/custom")["items"], g("/heart/v1/custom", op)["items"]
        one_op = call("GET", f"/heart/v1/custom/{cam[0]['data']['name'] if cam else 'x'}", op) if cam else (0, {})
        cd = defs[0]["data"] if defs else {}
        check("the front camera is a stream that may show people and is not blurred on the robot, so private: the "
              "owner sees its property and its definition (stream, mayShowPeople, redaction none, privacy private); "
              "an internal key and the public see neither (403)",
              len(cam) == 1 and cam[0]["heartprivacy"] == "private" and not cam_op and not cam_pub
              and len(defs) == 1 and defs[0]["type"] == "heart.custom" and defs[0]["heartprivacy"] == "private"
              and cd.get("stream") is True and cd.get("mayShowPeople") is True and cd.get("redaction") == "none"
              and cd.get("privacy") == "private" and defs_op == [] and one_op[0] == 403, f"{cam} {defs} {one_op}")

        # Goals: control, Heart-Valid-Until, a person's confirmation; the controller plans the path.
        rc = e2e.until(lambda: next((a["data"] for a in actions() if a["data"]["status"] == "awaiting-approval"), None),
                       10, "the order runner's claim")
        call("POST", f"/heart/v1/actions/{rc['id']}/decision", owner, {"decision": "deny"})
        n = len(mine())
        r_nc = req("POST", "/heart/v1/motion/goal", op, {"place": "aisle-3"}, 2)
        s, a = claim(op, "remote", 1, reason="machine module tests")
        press(a["data"]["id"])
        lease = poll(lambda: (view(op).get("holder") or {}).get("lease"), 5)
        ren = Renewer(op, lease)
        ren.start()
        r_nv = req("POST", "/heart/v1/motion/goal", op, {"place": "aisle-3"})
        r_far = req("POST", "/heart/v1/motion/goal", op, {"place": "aisle-3"}, 3)
        r_bad = req("POST", "/heart/v1/motion/goal", op, {"place": "the-moon"}, 2)
        r_two = req("POST", "/heart/v1/motion/goal", op, {"place": "dock", "pose": {"x": 1, "y": 1}}, 2)
        r_nogo = req("POST", "/heart/v1/motion/goal", op, {"pose": {"x": 36, "y": 10}}, 2)
        r_jog = req("POST", "/heart/v1/motion/jog", op, {"axis": "x", "step": 0.1}, 1)
        check("a goal needs control (409 not-control-holder), Heart-Valid-Until (none or more than 2 s ahead 400), one "
              "place, pose or waypoints (400); a goal in the fire-exit no-go zone is refused by the controller (409 "
              "guard-failed); this robot has no teach mode (jog 403); none creates an Action",
              code_of(r_nc) == (409, "not-control-holder") and code_of(r_nv) == (400, "invalid-request")
              and code_of(r_far) == (400, "invalid-request") and code_of(r_bad) == (400, "invalid-request")
              and code_of(r_two) == (400, "invalid-request") and code_of(r_nogo) == (409, "guard-failed")
              and code_of(r_jog) == (403, "capability-not-allowed") and len(mine()) == n + 1,
              f"{r_nc} {r_nv} {r_far} {r_bad} {r_two} {r_nogo} {r_jog}")
        s, a = req("POST", "/heart/v1/motion/goal", op, {"place": "aisle-3", "maxSpeed": 0.8}, 2)
        ad = a.get("data", {})
        press(ad.get("id", ""))
        done = act(ad["id"])
        mv = mod("motion")["data"]
        check("the holder's goal (a place) is physical and waits for a person (202, write, POST "
              "/heart/v1/motion/goal); approved, the controller plans the path and moves: goal {place: aisle-3}, stages "
              "accepted, started, completed",
              s == 202 and ad["risk"] == "write" and ad["physical"] is True and ad["operation"] == "POST /heart/v1/motion/goal"
              and done["status"] == "succeeded" and stages(done) == ["accepted", "started", "completed"]
              and mv["goal"] == {"place": "aisle-3"} and mv["state"] == "moving", f"{s} {done} {mv}")
        time.sleep(0.6)
        s, hv = req("POST", "/heart/v1/motion/hold", temp, {"reason": "test"})
        time.sleep(0.4)
        mh = mod("motion")["data"]
        check("hold needs no approval and no control (the picker's key): 200 heart.motion, the robot holds, speed 0, no "
              "Action", s == 200 and hv["type"] == "heart.motion" and mh["state"] == "holding" and mh["speed"] == 0
              and mh["goal"] is None and len(mine()) == n + 2, f"{s} {mh}")

        # Limits: lowering is a write, raising destructive.
        s1, l1 = req("PUT", "/heart/v1/motion/limits", op, {"maxSpeed": 1.0})
        press(l1["data"]["id"])
        lim = mod("motion")["data"]["limits"]
        s2, l2 = req("PUT", "/heart/v1/motion/limits", op, {"maxSpeed": 1.4})
        s3 = req("PUT", "/heart/v1/motion/limits", op, {"maxSpeed": 2.0})
        s4 = req("PUT", "/heart/v1/motion/limits", op, {"colour": 1})
        call("POST", f"/heart/v1/actions/{l2['data']['id']}/decision", owner, {"decision": "deny"})
        check("motion limits: lowering maxSpeed to 1.0 is a write (202, a person confirms, then the limit is 1.0); "
              "raising it to 1.4 is destructive (202); above what the drive can do 422; an unknown field 400",
              s1 == 202 and l1["data"]["risk"] == "write" and lim["maxSpeed"] == 1.0 and s2 == 202
              and l2["data"]["risk"] == "destructive" and code_of(s3) == (422, "out-of-range")
              and code_of(s4) == (400, "invalid-request"), f"{l1} {lim} {l2} {s3} {s4}")

        # Zones: adding or tightening is a write; loosening destructive; the scanner's zone is the robot's own.
        zone = {"kind": "speed", "maxSpeed": 0.5, "shape": shape}
        z1 = req("PUT", "/heart/v1/zones/aisle-3-busy", op, zone)
        z2 = req("PUT", "/heart/v1/zones/aisle-3-busy", op, {**zone, "maxSpeed": 0.3})
        z_ng = req("PUT", "/heart/v1/zones/spill-1", op, {"kind": "no-go", "shape": shape, "id": "spill-1"})
        n = len(mine())
        z3 = req("PUT", "/heart/v1/zones/aisle-3-busy", op, {**zone, "maxSpeed": 1.2})
        z4 = req("PUT", "/heart/v1/zones/aisle-3-busy", op, {**zone, "maxSpeed": 0.3, "active": False})
        z5 = req("DELETE", "/heart/v1/zones/spill-1", op)
        z6 = req("PUT", "/heart/v1/zones/people-scanner", owner, {"kind": "no-go", "shape": shape})
        z7 = req("DELETE", "/heart/v1/zones/people-scanner", owner)
        z8 = req("PUT", "/heart/v1/zones/x", op, {"kind": "moat", "shape": shape})
        z9 = req("PUT", "/heart/v1/zones/x", op, {"kind": "no-go", "shape": shape, "id": "y"})
        zs = {z["id"]: z for z in mod("zones")["data"]["zones"]}
        press(z5[1]["data"]["id"])
        gone = "spill-1" not in {z["id"] for z in mod("zones")["data"]["zones"]}
        zc = [e for e in names() if e == "system.zone.changed"]
        check("zones: adding a speed zone, lowering its maxSpeed and adding a no-go zone are writes and run at once "
              "(200 heart.zones, system.zone.changed); raising its maxSpeed, making it inactive and DELETE are "
              "destructive (202, a person approves the DELETE, and the zone is gone); the scanner's people zone 409 "
              "conflict (PUT and DELETE); a bad zone 400",
              z1[0] == 200 and z1[1]["type"] == "heart.zones" and z2[0] == 200 and z_ng[0] == 200
              and zs["aisle-3-busy"]["maxSpeed"] == 0.3 and zs["aisle-3-busy"]["source"] == "owner"
              and zs["spill-1"]["kind"] == "no-go" and z3[0] == 202 and z3[1]["data"]["risk"] == "destructive"
              and z4[0] == 202 and z4[1]["data"]["risk"] == "destructive" and z5[0] == 202
              and z5[1]["data"]["operation"] == "DELETE /heart/v1/zones/spill-1" and gone
              and code_of(z6) == (409, "conflict") and code_of(z7) == (409, "conflict")
              and code_of(z8) == (400, "invalid-request") and code_of(z9) == (400, "invalid-request")
              and len(zc) >= 4 and len(mine()) == n + 3,
              f"{z1[0]} {z2[0]} {z_ng[0]} {z3[0]} {z4[0]} {z5[0]} {z6} {z7} {z8[0]} {z9[0]} {zs} {zc}")
        for z in (z3, z4):
            call("POST", f"/heart/v1/actions/{z[1]['data']['id']}/decision", owner, {"decision": "deny"})

        # Power: the mode is a physical write; dock moves, so it needs control and Heart-Valid-Until.
        p1 = req("PUT", "/heart/v1/power/mode", lead, {"mode": "eco"})
        press(p1[1]["data"]["id"])
        pm = mod("power")["data"]
        p2 = req("PUT", "/heart/v1/power/mode", lead, {"mode": "turbo"})
        p3 = req("POST", "/heart/v1/power/dock", lead, {}, 2)
        p4 = req("POST", "/heart/v1/power/dock", op, {}, 2)
        press(p4[1]["data"]["id"])
        dk = mod("motion")["data"]
        check("power: eco mode is a physical write (202, a person confirms; the lights are shed); an unknown mode 400; "
              "dock needs control (409 not-control-holder for the shift lead) and, approved for the holder, sends the "
              "robot to the dock",
              p1[0] == 202 and p1[1]["data"]["risk"] == "write" and p1[1]["data"]["physical"] is True
              and pm["mode"] == "eco" and any(x["id"] == "lights" and x["shed"] for x in pm["loads"])
              and code_of(p2) == (400, "invalid-request") and code_of(p3) == (409, "not-control-holder")
              and p4[0] == 202 and act(p4[1]["data"]["id"])["status"] == "succeeded" and dk["goal"] == {"place": "dock"},
              f"{p1[0]} {pm} {p2} {p3} {p4[0]} {dk}")
        req("PUT", "/heart/v1/power/mode", lead, {"mode": "balanced"})
        press(next(a["data"]["id"] for a in actions() if a["data"]["status"] == "awaiting-approval"
                   and a["data"].get("operation") == "PUT /heart/v1/power/mode"))
        e2e.until(lambda: mod("motion", owner)["data"]["state"] != "moving", 60, "the robot to reach the dock")

        # A lockout: no approval; every physical request refused; hold still passes; only its placer removes it.
        x0 = prop("position_x_m", owner)
        s, pl = req("POST", "/heart/v1/permits", tech, {"id": "loto-1", "kind": "lockout", "reason": "wheel change"})
        pv, pv_op, pv_own = mod("permits", None)["data"], mod("permits", op)["data"], mod("permits")
        n = len(mine())
        refused = {
            "drive": invoke("robot.drive", {"direction": "east", "speed": 0.5}, op),
            "goto": invoke("robot.goto", {"to": "aisle-2"}, op),
            "lift": invoke("robot.lift", {"heightM": 0.5}, op),
            "goal": req("POST", "/heart/v1/motion/goal", op, {"place": "aisle-2"}, 2),
            "home": req("POST", "/heart/v1/motion/home", op, {}, 2),
            "dock": req("POST", "/heart/v1/power/dock", op, {}, 2),
            "power mode": req("PUT", "/heart/v1/power/mode", owner, {"mode": "eco"}),
            "limits": req("PUT", "/heart/v1/motion/limits", owner, {"maxSpeed": 0.5}),
            "localization reset": req("POST", "/heart/v1/localization/reset", owner, {}),
            "non-holder drive": invoke("robot.drive", {"direction": "east", "speed": 0.5}, lead),
            "pendant drive": local(sock, "POST", "/heart/v1/capabilities/robot.drive/invoke",
                                   {"arguments": {"direction": "east", "speed": 0.5}}, {"Heart-Valid-Until": stamp(2)}),
        }
        wrong = [f"{k}: {r[0]} {r[1].get('code')}" for k, r in refused.items() if code_of(r) != (409, "locked-out")]
        h_ok = req("POST", "/heart/v1/motion/hold", lead, {})
        zl = req("PUT", "/heart/v1/zones/spill-2", op, {"kind": "no-go", "shape": shape})
        time.sleep(0.4)
        check("POST /heart/v1/permits places a lockout with no approval (200 heart.permits, system.permit.placed); the "
              "public view is only lockedOut; an internal key does not see who placed it, the owner does",
              s == 200 and pl["type"] == "heart.permits" and pl["data"]["lockedOut"] is True and pv == {"lockedOut": True}
              and pv_op["permits"][0]["id"] == "loto-1" and "placedBy" not in pv_op["permits"][0]
              and pv_own["data"]["permits"][0]["placedBy"] == "technician" and pv_own["heartprivacy"] == "private"
              and "system.permit.placed" in names(), f"{s} {pl} {pv} {pv_op} {pv_own}")
        check("while the lockout is in place every physical request answers 409 locked-out before anyone is asked: "
              "drive, goto, lift, goal, home, dock, power mode, limits, localisation reset, from the holder, a "
              "non-holder and the pendant; no Action, nothing moves; hold still passes (200), and a zone (not "
              "physical) is still added",
              not wrong and len(mine()) == n and prop("position_x_m", owner) == x0 and prop("speed_mps", owner) == 0
              and h_ok[0] == 200 and zl[0] == 200, f"{wrong} {h_ok[0]} {zl[0]}")
        # A mission step is refused too.
        ren.stop.set()
        ren.join()
        call("POST", "/heart/v1/authority/release", op, {"lease": lease})
        s, up = req("POST", "/heart/v1/missions", op, {"title": "Under lockout", "endsBy": stamp(120),
                                                       "steps": [{"id": "go", "capability": "robot.goto",
                                                                  "arguments": {"to": "aisle-1"}}]})
        press(up["data"]["id"])
        mid = act(up["data"]["id"])["missionId"]
        req("POST", f"/heart/v1/missions/{mid}/start", op)
        m = e2e.until(lambda: (lambda x: x if x["status"] in ("failed", "aborted", "completed") else None)(
            g(f"/heart/v1/missions/{mid}")["data"]), 10, "the mission to end")
        sa = act(m["steps"][0]["actionId"])
        check("a mission's step is refused too: it fails with locked-out (stage failed, code locked-out), and the "
              "mission ends failed", m["status"] == "failed" and sa["status"] == "failed"
              and sa["error"].startswith("locked-out") and sa["stages"][-1].get("code") == "locked-out"
              and prop("position_x_m", owner) == x0, f"{m} {sa}")
        n = len(mine())
        o1, o2 = req("DELETE", "/heart/v1/permits/loto-1", owner), req("DELETE", "/heart/v1/permits/loto-1", lead)
        s, rm = req("DELETE", "/heart/v1/permits/loto-1", tech, {"reason": "done"})
        rmd = rm.get("data", {})
        d1 = call("POST", f"/heart/v1/actions/{rmd.get('id')}/decision", tech, {"decision": "approve"})
        d2 = call("POST", f"/heart/v1/actions/{rmd.get('id')}/decision", owner, {"decision": "approve", **presence})
        press(rmd["id"])
        still = act(rmd["id"])["status"]
        drop("presence.press", "owner")
        drop("presence.press", "technician")
        armed = act(rmd["id"])
        f_own = call("POST", f"/heart/v1/actions/{rmd['id']}/execute", owner, presence)
        locked = mod("permits")["data"]["lockedOut"]
        drop("presence.press", "technician")
        fired = act(rmd["id"])
        after = mod("permits", None)["data"]
        check("only the person who placed it removes it: the owner and the shift lead 403 capability-not-allowed; the "
              "technician's DELETE is hazardous (202, physical) and waits for their own proof (their key alone 403 "
              "presence-required; another person's approval 403; the button does not approve it)",
              code_of(o1) == (403, "capability-not-allowed") and code_of(o2) == (403, "capability-not-allowed")
              and s == 202 and rmd["risk"] == "hazardous" and rmd["physical"] is True
              and rmd["operation"] == "DELETE /heart/v1/permits/loto-1" and code_of(d1) == (403, "presence-required")
              and code_of(d2) == (403, "capability-not-allowed") and still == "awaiting-approval"
              and len(mine()) == n + 1, f"{o1} {o2} {s} {rmd} {d1} {d2} {still}")
        check("the technician's proof arms it (armed, wouldSend; another person's proof does nothing); only they fire "
              "it (the owner 403); fired, the lockout is gone: lockedOut false, system.permit.removed, stages "
              "accepted, started, completed",
              armed["status"] == "armed" and [x["by"] for x in armed.get("approvals", [])] == ["technician"]
              and armed.get("wouldSend") == {"to": "permits", "remove": "loto-1"}
              and code_of(f_own) == (403, "capability-not-allowed") and locked is True and fired["status"] == "succeeded"
              and stages(fired) == ["accepted", "started", "completed"] and after == {"lockedOut": False}
              and "system.permit.removed" in names(), f"{armed} {f_own} {fired} {after}")
        # At the robot: a person there arms their own removal at once, and fires it on the local interface.
        ls, lp = local(sock, "POST", "/heart/v1/permits", {"id": "loto-2", "reason": "check the forks"})
        tg = req("POST", "/heart/v1/permits", lead, {"id": "tag-1", "kind": "tagout", "reason": "forks squeak"})
        lr_s, lr = local(sock, "DELETE", "/heart/v1/permits/loto-2", {})
        lx_s, lx = local(sock, "POST", f"/heart/v1/actions/{lr.get('data', {}).get('id')}/execute", {})
        msgs += [lp, lr, lx]
        pv = mod("permits")["data"]
        check("at the pendant a person places a lockout and removes it: their request carries its proof, so it is armed "
              "at once and fired on the local interface; a tag (tagout) does not lock out",
              ls == 200 and lp["data"]["lockedOut"] is True and tg[0] == 200 and lr_s == 202
              and lr["data"]["status"] == "armed" and lx_s == 200 and lx["data"]["status"] == "succeeded"
              and pv["lockedOut"] is False and [p["id"] for p in pv["permits"]] == ["tag-1"], f"{lp} {lr} {lx} {pv}")

        # The key switch on the robot: a lock HEART reports and can never remove.
        (d / "keyswitch.lock").touch()
        e2e.until(lambda: mod("permits")["data"]["lockedOut"], 5, "the key switch")
        ks = mod("permits")["data"]
        k1 = req("DELETE", "/heart/v1/permits/key-switch", owner)
        k2 = local(sock, "DELETE", "/heart/v1/permits/key-switch", {})
        k3 = req("POST", "/heart/v1/motion/home", owner, {}, 2)
        (d / "keyswitch.lock").unlink()
        e2e.until(lambda: not mod("permits")["data"]["lockedOut"], 5, "the key switch turned back")
        check("the key switch on the robot (keyswitch.lock) is a physical permit: lockedOut true, every physical "
              "request 409 locked-out; DELETE answers 409 conflict, over the network and at the pendant; turned back "
              "at the robot, it is gone",
              any(p["id"] == "key-switch" and p["kind"] == "physical" for p in ks["permits"]) and ks["lockedOut"] is True
              and code_of(k1) == (409, "conflict") and k2[0] == 409 and k2[1].get("code") == "conflict"
              and code_of(k3) == (409, "locked-out"), f"{ks} {k1} {k2} {k3}")

        # A localisation reset: hazardous under the mobile-robot profile, armed by a person and then fired.
        n = len(mine())
        s, lr = req("POST", "/heart/v1/localization/reset", owner, {"reason": "test"})
        lrd = lr.get("data", {})
        own = call("POST", f"/heart/v1/actions/{lrd.get('id')}/decision", owner, {"decision": "approve", **presence})
        key_only = call("POST", f"/heart/v1/actions/{lrd.get('id')}/decision", lead, {"decision": "approve"})
        press(lrd.get("id", ""))
        still = act(lrd["id"])["status"]
        drop("presence.press", f"lead {lrd['id']}")
        armed = act(lrd["id"])
        f_own = call("POST", f"/heart/v1/actions/{lrd['id']}/execute", owner, presence)
        drop("presence.press", f"lead {lrd['id']}")
        fired = act(lrd["id"])
        al = call("PUT", "/heart/v1/tending/allowlist/POST%20%2Fheart%2Fv1%2Flocalization%2Freset", owner,
                  {"target": "POST /heart/v1/localization/reset", "initiators": ["rule"]})
        check("a localisation reset is hazardous (profile mobile-robot): it waits (202, physical); the one who asked "
              "403, a key alone 403 presence-required, the button does not approve it; another person's proof arms it "
              "(armed, wouldSend), only they fire it, and then it runs; no allowlist entry may name it (400)",
              s == 202 and lrd["risk"] == "hazardous" and lrd["physical"] is True
              and lrd["operation"] == "POST /heart/v1/localization/reset" and lrd["status"] == "awaiting-approval"
              and code_of(own) == (403, "capability-not-allowed") and code_of(key_only) == (403, "presence-required")
              and still == "awaiting-approval" and armed["status"] == "armed" and armed.get("wouldSend", {}).get("to")
              and [x["by"] for x in armed.get("approvals", [])] == ["lead"]
              and code_of(f_own) == (403, "capability-not-allowed") and fired["status"] == "succeeded"
              and stages(fired) == ["accepted", "started", "completed"] and code_of(al) == (400, "invalid-request")
              and len(mine()) == n + 1, f"{s} {lrd} {own} {key_only} {still} {armed} {f_own} {fired} {al}")
        pr_s, pr = local(sock, "POST", "/heart/v1/localization/reset", {})
        px_s, px = local(sock, "POST", f"/heart/v1/actions/{pr.get('data', {}).get('id')}/execute", {})
        msgs += [pr, px]
        check("at the pendant a localisation reset is armed at once (being there is the proof) and fired on the local "
              "interface: never one step",
              pr_s == 202 and pr["data"]["status"] == "armed" and pr["data"]["risk"] == "hazardous" and px_s == 200
              and px["data"]["status"] == "succeeded", f"{pr} {px}")

        # Operator: who is at the controls.
        o_net = req("POST", "/heart/v1/operator/sign-in", tech, {"id": "badge-1"})
        si_s, si = local(sock, "POST", "/heart/v1/operator/sign-in", {"id": "badge-0412", "qualifications": ["drive-maintenance"]})
        msgs.append(si)
        op_pub, op_int, op_own = mod("operator", None)["data"], mod("operator", op)["data"], mod("operator")
        so_s, so = local(sock, "POST", "/heart/v1/operator/sign-out", {})
        msgs.append(so)
        check("operator: a person signs in at the pendant (over the network 403); public: present only; internal: no "
              "person; the owner's view (private) has the badge and qualifications; sign-out",
              code_of(o_net) == (403, "capability-not-allowed") and si_s == 200 and si["heartprivacy"] == "private"
              and op_pub == {"present": True} and "operator" not in op_int and op_int["attention"] == "ok"
              and op_own["data"]["operator"]["id"] == "badge-0412" and op_own["heartprivacy"] == "private"
              and so_s == 200 and so["data"]["present"] is False, f"{o_net} {si} {op_pub} {op_int} {op_own}")

        # The black box.
        f1 = req("POST", "/heart/v1/recorder/freeze", temp, {"reason": "test: a near miss"})
        stop = call("POST", "/heart/v1/safety/stop", lead, {"category": 2, "reason": "test"})
        rec = mod("recorder")["data"]
        ex_pub = call("GET", "/heart/v1/recorder/export", None)
        ex_op = call("GET", "/heart/v1/recorder/export", op)
        ctype = LAST.get("Content-Type", "")
        ex_own = call("GET", f"/heart/v1/recorder/export?id={rec['frozen'][0]['id'] if rec['frozen'] else 'x'}", owner)
        ex_none = call("GET", "/heart/v1/recorder/export?id=nothing", owner)
        erase = [call("DELETE", "/heart/v1/recorder", owner)[0], call("POST", "/heart/v1/recorder/erase", owner)[0]]
        reasons = [e["data"]["summary"] for e in g("/heart/v1/rhythm")["items"] if e["data"]["name"] == "system.recorder.frozen"]
        so_ = ex_op[1].get("export", {}).get("samples", [{}])
        sw = ex_own[1].get("export", {}).get("samples", [{}])
        check("the black box: a person freezes it with no approval (the picker's key: 200 heart.recorder), and a stop "
              "request freezes it by itself (system.recorder.frozen, twice); export passes the Valve: public 403, an "
              "internal key gets it without the scanner's sightings (redacted), the owner with them; no erase (403)",
              f1[0] == 200 and f1[1]["type"] == "heart.recorder" and stop[0] == 200 and len(rec["frozen"]) == 2
              and [x["reason"] for x in rec["frozen"]] == ["test: a near miss", "stop request"]
              and code_of(ex_pub) == (403, "insufficient-clearance") and ex_op[0] == 200
              and ctype.startswith("application/json") and ex_op[1]["privacy"] == "internal"
              and ex_op[1]["redacted"] is True and so_ and "personM" not in so_[0] and len(so_) > 10
              and ex_own[0] == 200 and ex_own[1]["privacy"] == "private" and "personM" in sw[0]
              and ex_own[1]["export"]["id"] == "freeze-1" and ex_none[0] == 404 and erase == [403, 403]
              and len(reasons) >= 2 and any("stop request" in x for x in reasons), f"{f1[0]} {rec} {ex_op[1].get('privacy')} {erase} {reasons}")

        # Every message.
        for m in MODULES:
            for key in (None, op, owner):
                g(f"/heart/v1/{m}", key)
        msgs += g("/heart/v1/rhythm")["items"] + actions() + g("/heart/v1/custom")["items"]
        invalid = [(m.get("type"), e[0]) for m in msgs for e in [errors(m)] if e]
        types = sorted({m.get("type") for m in msgs})
        check(f"every machine module message is valid against the official schemas ({len(msgs)} messages: "
              f"{', '.join(types)})", not invalid and {f"heart.{m}" for m in MODULES} | {"heart.custom"} <= set(types),
              str(invalid[:3]))
    finally:
        sim.terminate()
        sim.wait(timeout=10)


def e2e_time(text):
    """An RFC 3339 time as seconds (UTC)."""
    import calendar
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)(\.\d+)?Z", text or "")
    if not m:
        return 0.0
    return calendar.timegm(tuple(int(x) for x in m.groups()[:6]) + (0, 0, 0)) + float(m[7] or 0)


def execute_call(aid, key, body):
    return call("POST", f"/heart/v1/actions/{aid}/execute", key, body)


def main():
    work = pathlib.Path(tempfile.mkdtemp(prefix="heart-warehouse-robot-"))
    site = subprocess.Popen(["node", str(ROOT / "heart-monitor/test/serve.mjs"), str(SITE_PORT)], stderr=subprocess.DEVNULL)
    log_path = work / "simulator.log"
    sim = None
    try:
        def site_up():
            try:
                return e2e.http("GET", "/monitor")[0] == 200
            except OSError:
                return False
        e2e.until(site_up, 20, "the monitor site")
        authority_tests(work)
        hazard_tests(work)
        mission_tests(work)
        machine_tests(work)

        day = work / "day"
        day.mkdir()
        log_path = day / "simulator.log"
        with open(log_path, "w") as logf:
            sim = subprocess.Popen([sys.executable, str(SIM), "--monitor-url", e2e.SITE, "--scenario", "all",
                                    "--speed", "5", "--seed", "7", "--duration", str(RUN_SEC), "--port", str(API_PORT),
                                    "--state-file", str(day / "warehouse-robot-monitor.json")],
                                   stdout=logf, stderr=logf, cwd=day)
        sim_start = time.time()
        text = log_path.read_text
        m = e2e.until(lambda: re.search(r"register\?id=([0-9a-f]{16})\n\s+3\. Enter the claim code\s+([0-9A-Z-]{23})", text()),
                      20, "the claim code on the console")
        dev, code = m.group(1), m.group(2)
        owner = e2e.login("owner@example.com")
        s = e2e.http("POST", "/register", {"id": dev, "code": code.lower(), "name": "Warehouse robot demo"}, cookie=owner)[0]
        check("the owner registers the device with its claim code", s in (200, 303), f"status {s}")
        key = e2e.until(lambda: re.search(r"owner key for private views: (\S+)\)", text()), 10, "owner key").group(1)

        invalid, leaks, pages, events, kinds, acts, missions = [], [], [], {}, set(), {}, {}
        end = sim_start + RUN_SEC - 15
        while time.time() < end and sim.poll() is None:
            try:
                rhythm = get("/heart/v1/rhythm", key)["items"]
                msgs = ([get("/.well-known/heart-card.json"), get("/.well-known/heart-card.json", key),
                         get("/heart/v1/pulse"), get("/heart/v1/pulse", key), get("/heart/v1/authority"),
                         get("/heart/v1/authority", key), get("/heart/v1/tending/autonomy"),
                         get("/heart/v1/tending/autonomy", key)]
                        + get("/heart/v1/arrhythmias")["items"] + get("/heart/v1/arrhythmias", key)["items"]
                        + get("/heart/v1/properties")["items"] + get("/heart/v1/properties", key)["items"]
                        + rhythm + get("/heart/v1/actions", key)["items"]
                        + [get("/heart/v1/safety"), get("/heart/v1/safety", key)]
                        + get("/heart/v1/missions", key)["items"])
                public = (get("/heart/v1/properties")["items"] + get("/heart/v1/arrhythmias")["items"]
                          + [get("/heart/v1/pulse"), get("/heart/v1/authority"), get("/heart/v1/tending/autonomy"),
                             get("/heart/v1/safety")] + get("/heart/v1/missions")["items"])
                pub_card = get("/.well-known/heart-card.json")
                mods = [get(f"/heart/v1/{m}") for m in MODULES]
                msgs += [get(f"/heart/v1/{m}", key) for m in MODULES] + mods + get("/heart/v1/custom", key)["items"]
                public += mods
            except OSError:
                break
            for e in msgs:
                errs = errors(e)
                if errs:
                    invalid.append((e.get("type"), errs[0]))
            for e in rhythm:
                events[e["data"]["sequence"]] = (e["data"], e["heartprivacy"])
            for e in msgs + public:
                if e["type"] == "heart.action":
                    acts[e["data"]["id"]] = e["data"]
                if e["type"] == "heart.mission" and e["heartprivacy"] == "internal":
                    missions[e["data"]["id"]] = e["data"]
            for e in public:
                if e["type"] == "heart.authority":
                    kinds.add((e["data"].get("holder") or {}).get("kind"))
            leaks += [e["type"] for e in public + [pub_card] if e["heartprivacy"] != "public"]
            leaks += [k for e in public if e["type"] == "heart.arrhythmia" for k in e["data"]
                      if k not in ("id", "code", "severity", "status", "detectedAt", "resolvedAt")]
            leaks += [e["data"]["name"] for e in public if e["type"] == "heart.property"
                      and e["data"]["name"].rsplit(".", 1)[1] not in PUBLIC_PROPS]
            leaks += [f"pulse {k}" for e in public if e["type"] == "heart.pulse" for k in e["data"]
                      if k not in ("system", "status", "sequence", "intervalSec")]
            leaks += [f"authority {k}" for e in public if e["type"] == "heart.authority" for k in
                      list(e["data"]) + list(e["data"].get("holder", {})) if k not in ("state", "holder", "kind", "leased")]
            leaks += [f"safety {k}" for e in public if e["type"] == "heart.safety" for k in e["data"] if k != "stopped"]
            leaks += [f"mission {k}" for e in public if e["type"] == "heart.mission" for k in e["data"] if k != "status"]
            leaks += [f"{e['type']} {k}" for e in public if e["type"] in MODULE_PUBLIC for k in e["data"]
                      if k not in MODULE_PUBLIC[e["type"]]]
            if "capabilities" in pub_card["data"] or "authority" in pub_card["data"]:
                leaks.append("card capabilities or authority")
            pages.append(e2e.http("GET", f"/device/{dev}", cookie=owner)[2])
            time.sleep(10)

        check("every served message is valid against the official schemas (card, pulse, authority, control, safety, "
              "missions, alerts, properties, rhythm, actions, the nine machine modules, custom)", not invalid and missions,
              str(invalid[:3]))
        check("public views carry only public data: the authority view says only whether control is held, by which "
              "kind, and whether by lease; the safety view only whether the robot is stopped; a mission only its "
              "status; each machine module only its public fields (the camera never)",
              not leaks and {"autonomy", "remote"} <= kinds, f"{sorted(set(leaks))} {kinds}")
        check("Events and the Actions need a key", call("GET", "/heart/v1/rhythm")[0] == 403
              and call("GET", "/heart/v1/actions")[0] == 403)
        ev = [e for e, _ in sorted(events.values(), key=lambda x: x[0]["sequence"])]
        names = [e["name"] for e in ev]
        expired = [e["summary"] for e in ev if e["name"] == "system.authority.lease-expired"]
        log = text()
        took = [float(x) for x in re.findall(r"a 0\.5 s lease, (\d\.\d\d) s after its last renewal", log)]
        check("the staged teleoperation: the order runner hands over to the remote operator, whose 0.5 s lease ends "
              "within one lease when the Wi-Fi fails, and the robot holds",
              "system.authority.handed-over" in names and any("hold" in s for s in expired) and took and max(took) < 0.7,
              f"{names} {expired} {took}")
        check("the operator's delayed drive command (valid for 2 s) arrives after the Wi-Fi is back and is refused as "
              "409 expired; a fresh command 409 not-control-holder, and its late renewal 409 conflict",
              "arrives late: 409 expired" in log and "a fresh drive command -> 409 not-control-holder" in log
              and "renew -> 409 conflict" in log, log[-1500:])
        check("the shift lead's pendant reclaims and releases; Stop sends the robot home (return-home); the order "
              "runner takes control again only after a person approves",
              {"system.authority.reclaimed", "system.authority.released", "tending.stopped", "tending.started"} <= set(names)
              and any("return-home" in s for s in expired) and names.count("system.authority.claimed") >= 3, str(names))
        check("the order runner keeps control across the day on its 1 s lease (the profile's maxLeaseSec), renewed "
              "every 0.25 s: its lease never runs out (only Stop ends it), and the staged operator's 1 s lease neither",
              "autonomy, 1 s lease, renewed every 0.25 s" in log and names.count("system.authority.claimed") >= 3
              and not any("autonomy control lease ran out" in s for s in expired)
              and sum("remote control lease ran out" in s for s in expired) <= 1, str(expired))
        scanner = [(e, p) for e, p in events.values() if e["name"].startswith("scanner.")]
        alerts = {e["data"]["code"] for e in get_safe("/heart/v1/arrhythmias", key)}
        check("the safety scanner stays outside HEART: a person near the robot is a private event (slowed, protective "
              "stop), never an alert",
              {"scanner.person-near", "scanner.protective-stop"} <= {e["name"] for e, _ in scanner}
              and all(p == "private" for _, p in scanner) and alerts <= set(CODES), f"{scanner[:3]} {alerts}")
        lifts = [a for a in acts.values() if a.get("capability") == "robot.lift"]
        done = [a for a in lifts if a["status"] == "succeeded"]
        check("the staged pallet lift: the order runner's request is refused (403, never automatic); two people approve "
              "and arm it; the first approver may not fire it (403); fired too late it lapses (409 arm-expired); asked "
              "again, it is fired in time by the second approver and succeeds",
              "the order runner's robot.lift -> 403 capability-not-allowed" in log
              and "execute -> 403 capability-not-allowed" in log and "409 arm-expired" in log
              and names.count("tending.action.armed") >= 2 and "tending.action.arm-expired" in names
              and any(a["status"] == "expired" for a in lifts) and done
              and [x["by"] for x in done[0].get("approvals", [])] == ["lead", "owner"]
              and done[0]["initiator"]["id"] == "operator", f"{[(a['status'], a.get('approvals')) for a in lifts]}")
        walk = [a for a in acts.values() if a.get("capability") == "robot.drive" and a["status"] == "failed"
                and a.get("error", "").startswith("precondition-failed")]
        check("the staged walk-in: a drive approved as write while nobody was near is refused before it is sent when a "
              "picker walks in (409 precondition-failed); while the picker is near, even a slow drive is hazardous",
              walk and walk[0]["risk"] == "write" and "409 precondition-failed" in log
              and "-> 202 awaiting-approval, risk hazardous" in log, str(walk[:1]))
        stops = [e for e in ev if e["name"] == "system.safety.stop-requested"]
        releases = [a for a in acts.values() if a.get("operation") == "POST /heart/v1/safety/release"]
        check("the staged stop request: the shift lead, holding no control, asks for a category 1 stop while the robot "
              "is failing (sensors.no-reading, system.main-function-lost); it passes with no approval and no Action; "
              "the release is hazardous: armed and fired by the warehouse manager",
              stops and stops[0]["attributes"].get("category") == 1 and stops[0]["attributes"].get("status") == "failing"
              and stops[0]["attributes"].get("holdsControl") is False and stops[0]["attributes"].get("by") == "lead"
              and not any("/safety/stop" in a.get("operation", "") for a in acts.values())
              and "system.safety.released" in names
              and any(a["status"] == "succeeded" and a["risk"] == "hazardous" and a.get("approvals", [{}])[0].get("by") == "owner"
                      for a in releases), f"{stops[:1]} {[(a['status'], a.get('approvals')) for a in releases]}")
        check("the staged e-stop: pressed at the robot, HEART cannot release it (409 conflict); it is reset only at "
              "the robot",
              "estop.pressed" in names and "estop.reset" in names and names.index("estop.pressed") < names.index("estop.reset")
              and "release -> 409 conflict" in log, str(names[-20:]))
        def stages(a):
            return [x["stage"] for x in a.get("stages", [])]
        wrong = [(a.get("capability") or a.get("operation"), a["status"], stages(a)) for a in acts.values()
                 if (a["status"] == "succeeded" and stages(a) != ["accepted", "started", "completed"])
                 or (a["status"] in ("failed", "expired", "refused") and stages(a)[-1:] != ["failed"])
                 or (a["status"] in ("awaiting-approval", "denied") and stages(a))]
        check(f"every Action records its stages ({len(acts)} Actions): succeeded ones accepted, started, completed; "
              "failed, expired and refused ones end with failed (and its code); waiting ones have none yet",
              acts and not wrong, str(wrong[:4]))
        ms = list(missions.values())
        first = next((m for m in ms if m["title"].endswith("aisle 3 to the dock")), {})
        branch = next((m for m in ms if m["title"].endswith("aisle 2 to the dock")), {})
        held = next((m for m in ms if m["title"].endswith("aisle 6 to the dock")), {})
        up = acts.get(first.get("actionId"), {})
        lift1 = acts.get(next((s.get("actionId") for s in first.get("steps", []) if s["id"] == "lift"), None), {})
        check("the staged pallet order is a mission: the order runner uploads it (one destructive Action, approved by "
              "a person in the HEART app over its digest, never the button), the twin predicts each step first (simulateFirst), it holds autonomy control, the "
              "lift step is approved by two people, armed and fired, and every step is done",
              first.get("status") == "completed" and all(s["status"] == "done" for s in first["steps"])
              and first.get("simulateFirst") is True and "simulatedAt" in first
              and all("expected" in s for s in first["steps"]) and up.get("risk") == "destructive"
              and up.get("initiator", {}).get("id") == "order-runner"
              and up.get("decision", {}).get("presenceMethod") == "webauthn"
              and [x["by"] for x in lift1.get("approvals", [])] == ["lead", "owner"]
              and stages(lift1) == ["accepted", "started", "completed"] and lift1.get("missionId") == first.get("id")
              and "A mission took control" in " ".join(e["summary"] for e in ev)
              and {"tending.mission.started", "tending.mission.step", "tending.mission.completed"} <= set(names)
              and "delivered to the dock by its mission" in log, f"{first} {up}")
        auto = [a for a in acts.values() if a["initiator"]["kind"] != "human" and a.get("decision", {}).get("decision") == "approve"]
        check("every approved request of the order runner (rule-initiated: its control claims and plans) was approved "
              "in the HEART app over its digest (webauthn), never by the button (Part 6, HC 6.3.6(2)(d)); a person's "
              "own requests still are",
              auto and all(a["decision"].get("presenceMethod") == "webauthn" for a in auto)
              and any(a["initiator"]["kind"] == "human" and a.get("decision", {}).get("presenceMethod") == "device-button"
                      for a in acts.values()),
              str([(a.get("operation") or a.get("capability"), a["decision"].get("presenceMethod")) for a in auto][:6]))
        bl = acts.get(next((s.get("actionId") for s in branch.get("steps", []) if s["id"] == "lift"), None), {})
        failed_at = log.find("system.mission-failed:")
        check("the staged walk-in at a mission's lift: a picker 2 m away fails its precondition when it is armed "
              "(refused, precondition-failed); the mission follows onFailure branch:dock, goes back and completes, and "
              "raises no system.mission-failed",
              branch.get("status") == "completed" and [s["status"] for s in branch["steps"]] == ["done", "failed", "done"]
              and bl.get("status") == "refused" and bl.get("error", "").startswith("precondition-failed")
              and "branches to step dock" in log and failed_at > log.find("branches to step dock"), str(branch))
        paused = [e["summary"] for e in ev if e["name"] == "tending.mission.paused"]
        resumes = [a for a in acts.values() if (a.get("operation") or "").endswith("/resume")]
        alerts_all = get_safe("/heart/v1/arrhythmias", key)
        check("the staged mission pauses: Stop pauses it, and resuming within resumeWithinSec is a write (200); a reclaim "
              "at the pendant pauses it, and resuming after resumeWithinSec needs a person (202, approved); a picker "
              "fails the lift and the mission holds (onFailure hold); the shift lead aborts it: system.mission-failed",
              held.get("status") == "aborted" and [s["status"] for s in held["steps"]] == ["done", "failed", "waiting"]
              and any("Stop paused" in x for x in paused) and any("took control" in x for x in paused)
              and any("holds for a person" in x for x in paused) and "resume -> 200 running" in log
              and "resume -> 202 awaiting-approval" in log
              and any(a["status"] == "succeeded" and a["risk"] == "destructive" for a in resumes)
              and "tending.mission.aborted" in names
              and any(a["data"]["code"] == "system.mission-failed" for a in alerts_all), f"{held} {paused}")
        alert_codes = {a["data"]["code"] for a in alerts_all}
        powers = [a for a in acts.values() if a.get("operation") == "PUT /heart/v1/power/mode"]
        check("the staged cold store: the battery heater takes the robot over its 700 W budget: power.budget-exceeded; "
              "eco mode (a physical write, a person confirms) brings it back under and the alert resolves; back on the "
              "warm floor, balanced again",
              "power.budget-exceeded" in alert_codes and "PUT /heart/v1/power/mode eco -> 202 awaiting-approval, risk write" in log
              and "resolved   power.budget-exceeded" in log and "power mode balanced" in log
              and sum(a["status"] == "succeeded" for a in powers) >= 2
              and log.find("power mode eco") < log.find("resolved   power.budget-exceeded"), str(powers)[:400])
        zone_acts = [a for a in acts.values() if "/heart/v1/zones/aisle-5-busy" in (a.get("operation") or "")]
        zchanged = [e["summary"] for e in ev if e["name"] == "system.zone.changed"]
        check("the staged busy aisle: a speed zone (0.5 m/s) is added at once (a write, system.zone.changed); raising "
              "it to 1.2 m/s waits for a person (destructive) and is denied; removing it is destructive and approved",
              "aisle-5-busy (speed zone, 0.5 m/s) -> 200 done at once" in log
              and "aisle-5-busy (speed zone, 1.2 m/s) -> 202 awaiting-approval, risk destructive" in log
              and any(a["operation"].startswith("PUT") and a["risk"] == "destructive" and a["status"] == "denied" for a in zone_acts)
              and any(a["operation"].startswith("DELETE") and a["risk"] == "destructive" and a["status"] == "succeeded"
                      for a in zone_acts)
              and any("added" in x for x in zchanged) and any("removed" in x for x in zchanged), f"{zone_acts} {zchanged}")
        loto = [a for a in acts.values() if a.get("operation") == "DELETE /heart/v1/permits/loto-wheel"]
        check("the staged lockout: the technician holds the robot and places a lockout (no approval); the shift lead's "
              "goal home 409 locked-out; their DELETE 403; the key switch 409 conflict; the order runner 409 locked-out; "
              "hold still passes; the technician removes it: hazardous, armed by their proof and fired",
              {"system.permit.placed", "system.permit.removed"} <= set(names)
              and "technician: POST /heart/v1/permits loto-wheel -> 200, lockedOut true" in log
              and "shift lead: POST /heart/v1/motion/home -> 409 locked-out" in log
              and "shift lead: DELETE /heart/v1/permits/loto-wheel -> 403 capability-not-allowed" in log
              and "shift lead: DELETE /heart/v1/permits/key-switch -> 409 conflict" in log
              and "order runner asks to drive on -> 409 locked-out" in log and "-> 200, no approval, no control, during the lockout" in log
              and "technician: DELETE /heart/v1/permits/loto-wheel -> 202 awaiting-approval, risk hazardous" in log
              and any(a["status"] == "succeeded" and a["risk"] == "hazardous" and [x["by"] for x in a.get("approvals", [])]
                      == ["technician"] for a in loto) and "no lockout any more: the order runner drives on" in log,
              f"{loto} {[n for n in names if 'permit' in n]}")
        check("pushed by hand during the lockout, the robot loses its localisation (sensors.localization-lost) and "
              "stands in the fire-exit lane, a no-go zone (system.zone-breach); both resolve",
              {"sensors.localization-lost", "system.zone-breach"} <= alert_codes
              and all(a["data"]["status"] == "resolved" for a in alerts_all
                      if a["data"]["code"] in ("sensors.localization-lost", "system.zone-breach")), str(alert_codes))
        frozen = [e["summary"] for e in ev if e["name"] == "system.recorder.frozen"]
        check("the black box freezes itself on the critical alert (system.main-function-lost) and on the stop request, "
              "and the shift lead freezes it after a near miss, with no approval",
              any("critical alert system.main-function-lost" in x for x in frozen) and any("stop request" in x for x in frozen)
              and any("near miss" in x for x in frozen), str(frozen))
        shown = set(re.findall(r"(?:system|sensors|power|actuators|connectivity)\.[a-z-]+", " ".join(pages)))
        missing = [c for c in STAGED if c not in shown]
        check("every staged fault shows on the owner's page with its fault code", not missing, f"missing {missing}")
        found = [w for w in NEVER_ON_SITE if any(w in p for p in pages)]
        check("nothing private or internal reaches the site: no holder, lease, position, order, scanner sighting",
              not found and len(pages) > 10, f"found {found}")
        public_page = e2e.http("GET", f"/device/{dev}")[0]
        check("the device page is private until shared", public_page in (403, 404), f"status {public_page}")
    finally:
        if sim:
            try:
                sim.wait(timeout=RUN_SEC + 60)
            except subprocess.TimeoutExpired:
                sim.kill()
        site.terminate()
        site.wait(timeout=10)
    print(f"\n{sum(results)}/{len(results)} passed  (simulator log: {log_path})")
    return 0 if results and all(results) else 1


def get_safe(path, key):
    try:
        return get(path, key)["items"]
    except OSError:
        return []


if __name__ == "__main__":
    sys.exit(main())
