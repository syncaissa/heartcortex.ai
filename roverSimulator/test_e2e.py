#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""End to end: the rover simulator, the space profile, and HEART Hub on this machine.

It runs the staged day (Part 2) in the background from the start, and the other parts meanwhile, each on a
simulator of its own on a second port, with no light delay and constant contact (a rover on the bench), so the whole
test takes about six minutes. Every Part 9 test the space profile lists (profiles/1.0/space.json, "tests") that
applies is named where it is checked.

Part 0, the profile (P8-PROFILE-MODULES, P8-PROFILE-LIMITS): a setting that breaks the space profile (an arm window,
a validity or a lease above the profile's, a required module left out) stops the simulator at start with the
requirement and the value; --brain is refused, naming the 600-second nonce and the open item; the defaults start.
Part 1, control authority (P6-AUTH-ONE, P6-AUTH-LEASE, P6-AUTH-RECLAIM, P8-PROFILE-MODULES, P8-PROFILE-LIMITS): the
Card claims profiles ["space"], lists every required module, keeps its limits within the profile's, names the
profile's link-loss policies, and has no brain; nobody moves the rover without control, and a non-holder is refused
before any approval; a remote claim waits for a second person (the asker never approves it); claims are checked; a
lease kept alive holds, and one not renewed runs out into hold with connectivity.control-lost, after which a late
renewal, a drive, and a drive approved after the lease ended are refused; the test port reclaims at once without the
old holder's policy; a handover goes to the person named; every message is valid.
Part 1b, hazardous commands and the safety module (P6-HAZ-ARM, P6-HAZ-NOAUTO, P6-STOP-PASS, P6-STOP-NORELEASE), with
a 5 s arm window: a unit switch (postRedundancyUnitOp) and a localisation reset (postLocalizationReset) are hazardous:
they need Heart-Valid-Until within maxValidSec plus the arm window, a qualified initiator, two different qualified
approvers (never the asker) with proof of presence, arming, and firing by the second approver before the window ends
(409 arm-expired after it); rover.pyro's preconditions are read at arming and at firing; no allowlist entry may name a
hazardous target; a stop request needs no approval, no control and no valid time, asks for category 2 when it names
none, passes while HEART is degraded and automatic action is stopped, and freezes the black box; releasing it is
armed and fired; safe mode is never released through HEART; hold is never refused for its time.
Part 1c, commands that expire, Action stages and missions (P4-TIME-EXPIRED, P4-ACTION-STAGES, P6-MISSION-ONE,
P6-MISSION-HAZARD), at 20x: every physical request carries Heart-Valid-Until (400 without, or more than 3600 s
ahead); one that arrives late is 409 expired and nothing runs; Heart-Not-Before answers 409 with Retry-After; one
approved after its time ends expired; deny with an old time still works; stages are recorded; an upload is checked
whole (each physical step states validForSec at most 3600); one approval by a second person covers the plan;
simulateFirst; start takes autonomy control (continue-mission) to endsBy; a hazardous step waits for its own two
people, arming and firing; a wheel stall fails a drive and onFailure safe-mode puts the rover in safe mode; a step
that can no longer start within its validForSec is refused, never run late; Stop and a reclaim pause; abort with an
old time works; a running mission goes on after a restart; DELETE.
Part 1e, pre-approved hazardous steps (P6-MISSION-PREAPPROVED), at 20x and at real time: an upload with a pre-approved
step is refused 400 when the step is not hazardous or has no at or validForSec, and 403 from a peer; a step may be a
machine module's operation with its own preconditions; a simulation gives the step its step Action, whose digest covers
the step; two different people approve it, never the uploader, never with remote-site, fleet or device-button proof,
and one is not enough; a changed simulation cancels it; at its time a false precondition (409 precondition-failed), a
closed window (409 expired) or a lockout (409 locked-out) keeps it from firing and the step follows its onFailure; a
pause holds it until a resume inside the window; Stop and abort cancel it; it fires at most once, also across a
restart, with its stages, a tending.mission.step record with its digest, and the black box frozen.
Part 1d, the machine modules (P4-RECORDER-FREEZE): motion, maps, tools, power, redundancy, recorder and environment
come from the rover, with only public fields in public; hold needs nothing; a power mode and a load are physical
writes with Heart-Valid-Until and a second person, and the heaters are never shed; survival mode below 20 % raises
power.survival and a critical alert, which freezes the black box; a person freezes it with no approval; it is
exported through the Valve with a key, never without, and never erased.
Part 2, the staged day at 60x with a 20-minute light delay and three passes, registered on a HEART Hub site running
here (heart-monitor/test/serve.mjs): the ground's late command is refused as expired; a drive approved by a second
person runs; the timeline is uploaded, approved once, simulated, started and runs with no contact; the wheel stall
fails the drive back, onFailure safe-mode puts the rover in safe mode, the black box freezes on the critical alert,
and HEART Hub hears of it only at the next pass; radio B is switched in at its time with no contact, by the timeline's
pre-approved step, which two people approved on the ground after the twin's simulation; safe mode is left and the rover driven home; the ground's remote lease runs out in the
next loss of signal into hold, reported at pass 3; every served message is valid, public views hold only public data,
every staged fault shows on the owner's page with its code, nothing private reaches it, and it is private until shared.

It leaves nothing running: every process it starts is stopped when it ends, also on failure or Ctrl-C.
Needs: Node 20+, Python 3 with jsonschema and referencing (pip install "jsonschema[format]>=4.18" referencing).
Usage, from the project's top folder:  python3 roverSimulator/test_e2e.py
"""
import atexit
import hashlib
import http.client
import json
import os
import pathlib
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "heart-monitor" / "test"))
import e2e  # noqa: E402  the monitor site's own end-to-end helpers (sign in, forms, outbox)
import jsonschema  # noqa: E402
from referencing import Registry, Resource  # noqa: E402

SITE_PORT, DAY_PORT, API_PORT, RUN_SEC = 8812, 43312, 43313, 352
e2e.SITE_PORT, e2e.SITE = SITE_PORT, f"http://127.0.0.1:{SITE_PORT}"
SIM = HERE / "roverSimulator.py"
SPEC = ROOT / "specification_heartcortex" / "Version1"
PROFILE = json.loads((SPEC / "profiles" / "1.0" / "space.json").read_text())
DAY_CODES = ["actuators.stalled", "system.mission-failed", "system.main-function-lost", "connectivity.link-unstable",
             "system.redundancy-switched", "connectivity.control-lost"]
MODULES = ["motion", "maps", "tools", "power", "redundancy", "recorder", "permits", "environment"]
MODULE_PUBLIC = {"heart.motion": {"state", "mode"}, "heart.maps": {"localization"}, "heart.tools": set(),
                 "heart.power": {"mode"}, "heart.redundancy": {"degraded"}, "heart.recorder": {"recording"},
                 "heart.permits": {"lockedOut"}, "heart.environment": set()}
ROVER = "org.heartaispec.demo.rover"
PUBLIC_PROPS = {"battery_pct", "battery_status"}
# Words a page could only show if something private or internal leaked.
NEVER_ON_SITE = ["principal", "flight-director", "planner", "rock-1", "outcrop", "camp", "leaseUntil", "onLinkLoss",
                 "lastLoss", "Sol 1013", "missionId", "endsBy", "validUntil", "armedUntil", "wouldSend", "heartStop",
                 "radio-b", "rce-a", "x-band", "samples", "position_x", "solar_w", "draw_w", "freeze-", "drawW",
                 "safeMode", "wheelA", "light_delay", "next_pass"]

registry = Registry()
for p in (SPEC / "schemas" / "1.0").glob("*.json"):
    d = json.loads(p.read_text())
    registry = registry.with_resource(d["$id"], Resource.from_contents(d))
validator = jsonschema.Draft202012Validator(json.loads((SPEC / "schemas/1.0/envelope.schema.json").read_text()),
                                            registry=registry)
authority_validator = jsonschema.Draft202012Validator(
    json.loads((SPEC / "schemas/1.0/authority.schema.json").read_text()), registry=registry)
digest_validator = jsonschema.Draft202012Validator(
    {"$ref": "https://heartcortex.ai/schemas/1.0/common.schema.json#/$defs/digestInput"}, registry=registry)
results = []
PROCS = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name}{'' if ok else ': ' + str(detail)[:700]}", flush=True)


def errors(msg):
    out = [x.message[:160] for x in validator.iter_errors(msg)]
    if msg.get("type") == "heart.authority":
        out += [x.message[:160] for x in authority_validator.iter_errors(msg.get("data"))]
    return out


def invalid(msgs):
    return [(m.get("type"), e[0]) for m in msgs for e in [errors(m)] if e]


# ------------------------------------------------------------------------------------------------ processes

def spawn(cmd, cwd, out=None):
    """Starts a process in a group of its own, and remembers it, so that it is always stopped."""
    p = subprocess.Popen(cmd, cwd=cwd, stdout=out or subprocess.DEVNULL, stderr=out or subprocess.DEVNULL,
                         start_new_session=True)
    PROCS.append(p)
    return p


def halt(p):
    if p.poll() is not None:
        return
    for sig, wait in ((signal.SIGTERM, 10), (signal.SIGKILL, 5)):
        try:
            os.killpg(p.pid, sig)
        except (ProcessLookupError, PermissionError):
            return
        try:
            p.wait(timeout=wait)
            return
        except subprocess.TimeoutExpired:
            pass


def cleanup():
    for p in PROCS:
        halt(p)


atexit.register(cleanup)
for _sig in (signal.SIGTERM, signal.SIGHUP):
    signal.signal(_sig, lambda *_: sys.exit(1))


def put_file(path, content):
    """Writes a simulator file in one step: written beside it, then renamed into place. The simulator polls for the
    file, so a plain write could be read while still empty (a person's name lost from presence.press)."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(content)
    tmp.replace(path)


def poll(fn, sec, step=0.1):
    end = time.time() + sec
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(step)
    return None


class UnixConnection(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=10)
        self.unix_path = path

    def connect(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(10)
        s.connect(self.unix_path)
        self.sock = s


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + f".{int((t % 1) * 1000):03d}Z"


class Sim:
    """One simulator, its keys, its clock and its files. The test talks to its HEART API like a client on the
    ground with no light delay, and to its test port (heart.sock) as a person at the rover."""

    def __init__(self, d, port, *flags, duration=240, monitor=None, log="simulator.log"):
        d.mkdir(parents=True, exist_ok=True)
        self.d, self.port, self.headers = d, port, {}
        self.log_path = d / log
        mon = ["--monitor-url", monitor, "--state-file", str(d / "rover-monitor.json")] if monitor else ["--no-monitor"]
        with open(self.log_path, "a") as logf:
            self.proc = spawn([sys.executable, str(SIM), *mon, "--port", str(port), "--duration", str(duration), *flags],
                              d, logf)
        text = self.text
        self.keys = {}
        for name, pat in (("owner", r"owner key for private views: (\S+)\)"), ("fd", r"Flight director key \(.*\): (\S+)"),
                          ("planner", r"Rover planner key \(.*\): (\S+)"), ("sys", r"Systems engineer key \(.*\): (\S+)"),
                          ("seq", r"Ground sequencer key \(.*\): (\S+)")):
            self.keys[name] = e2e.until(lambda: re.findall(pat, text()), 20, name)[-1]
        m = e2e.until(lambda: re.findall(r"Rover clock: ([0-9.]+) at start, ([0-9.]+) rover seconds", text()), 5, "clock")[-1]
        self.w0, self.speed = float(m[0]), float(m[1])
        e2e.until(lambda: (d / "heart.sock").exists(), 5, "the test port socket")
        self.msgs = []

    def text(self):
        return self.log_path.read_text()

    def now(self):
        return self.w0 + (time.time() - self.w0) * self.speed

    def stamp(self, sec):
        """A time sec rover seconds from now, on the rover's clock."""
        return iso(self.now() + sec)

    def call(self, method, path, key=None, body=None, headers=None):
        data = json.dumps(body).encode() if body is not None else (b"{}" if method not in ("GET", "DELETE") else None)
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, method=method,
                                     headers={"Content-Type": "application/json", **(headers or {}),
                                              **({"Authorization": f"Bearer {key}"} if key else {})})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                self.headers = dict(r.headers.items())
                out = r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            self.headers = dict(e.headers.items())
            try:
                out = e.code, json.loads(e.read() or b"{}")
            except ValueError:
                out = e.code, {}
        if out[1].get("specversion"):
            self.msgs.append(out[1])
        return out

    def get(self, path, key=None):
        s, b = self.call("GET", path, key)
        if s != 200:
            raise OSError(f"GET {path} answered {s}")
        self.msgs.extend(b["items"] if "items" in b else [b])
        return b

    def local(self, method, path, body=None, headers=None):
        c = UnixConnection(str(self.d / "heart.sock"))
        c.request(method, path, None if body is None else json.dumps(body),
                  {"Content-Type": "application/json", **(headers or {})})
        r = c.getresponse()
        raw = r.read()
        c.close()
        return r.status, json.loads(raw or b"{}")

    def valid(self, sec):
        return {"Heart-Valid-Until": self.stamp(sec)}

    def invoke(self, cap, args, key, valid=600, **extra):
        return self.call("POST", f"/heart/v1/capabilities/{cap}/invoke", key, {"arguments": args, **extra},
                         None if valid is None else self.valid(valid))

    def claim(self, key, kind="remote", lease=None, **extra):
        return self.call("POST", "/heart/v1/authority/claim", key,
                         {"kind": kind, **({"leaseSec": lease} if lease is not None else {}), **extra})

    def drop(self, name, content=""):
        put_file(self.d / name, content)
        e2e.until(lambda: not (self.d / name).exists(), 5, name)
        time.sleep(0.5)                 # the simulator acts on it at its next tick

    def press(self, who, aid):
        self.drop("presence.press", f"{who} {aid}")

    def act(self, aid):
        return self.get(f"/heart/v1/actions/{aid}", self.keys["owner"])["data"]

    def actions(self):
        return self.get("/heart/v1/actions", self.keys["owner"])["items"]

    def view(self, key=None):
        return self.get("/heart/v1/authority", key or self.keys["owner"])["data"]

    def alerts(self):
        return [a["data"] for a in self.get("/heart/v1/arrhythmias", self.keys["owner"])["items"]]

    def alert_open(self, code):
        return any(a["code"] == code and a["status"] != "resolved" for a in self.alerts())

    def events(self, name=None):
        ev = [e["data"] for e in self.get("/heart/v1/rhythm", self.keys["owner"])["items"]]
        return [e for e in ev if name is None or e["name"] == name]

    def prop(self, name):
        return next(p["data"]["value"] for p in self.get("/heart/v1/properties", self.keys["owner"])["items"]
                    if p["data"]["name"].endswith("." + name))

    def module(self, name, key=None):
        return self.get(f"/heart/v1/{name}", key or self.keys["owner"])["data"]

    def lease(self):
        return self.view()["holder"]["lease"]

    def hold_remote(self, key, approver, lease=3600):
        """A claim of remote control, approved by a second person; returns the lease."""
        s, b = self.claim(key, "remote", lease)
        assert s == 202, (s, b)
        self.press(approver, b["data"]["id"])
        return poll(lambda: self.view().get("holder", {}).get("lease"), 5)

    def stop(self):
        halt(self.proc)


def code_of(r):
    return r[0], r[1].get("code")


def stages(a):
    return [x["stage"] for x in a.get("stages", [])]


# ------------------------------------------------------------------------------------------------ Part 0

def profile_tests(work):
    d = work / "profile"
    d.mkdir()

    def run(*flags):
        r = subprocess.run([sys.executable, str(SIM), "--no-monitor", "--port", "0", "--duration", "1", "--scenario",
                            "none", "--contact", "always", *flags], cwd=d, capture_output=True, text=True, timeout=60)
        return r.returncode, r.stderr

    cases = [(("--arm-window", "600"), "limits.armWindowSec at most 300: 600"),
             (("--max-valid", "7200"), "limits.maxValidSec at most 3600: 7200"),
             (("--max-lease", "7200"), "limits.maxLeaseSec at most 3600: 7200"),
             (("--without-module", "redundancy"), "requiredModules: card.modules lists redundancy: missing"),
             (("--without-module", "mission"), "requiredModules: card.modules lists mission: missing")]
    got = [(flags, *run(*flags), want) for flags, want in cases]
    check("P8-PROFILE-LIMITS, P8-PROFILE-MODULES: a setting that breaks the space profile stops the simulator at start, "
          "naming the requirement and the value (arm window 600 s, maxValidSec 7200, maxLeaseSec 7200, redundancy or "
          "mission left out of the Card); nothing is clamped to fit",
          all(rc != 0 and want in err and "claims the profile space" in err for _, rc, err, want in got),
          [(f, rc, err[-200:]) for f, rc, err, _ in got])
    rc, err = run("--brain")
    check("--brain is refused at start: a brain lease answers a nonce at most 600 s old (API Standard 7.4 rule 3.1), "
          "the round trip is 2400 s, and how such a craft leases a model is open (Part 8, Section 8)",
          rc != 0 and "nonce at most 600 s old" in err and "2400 s" in err and "Part 8, Section 8" in err, err[-400:])
    rc, err = run()
    check("with the defaults it starts, says it is a demonstration, and stops cleanly",
          rc == 0 and "DEMONSTRATION ONLY" in err and "not flight software" in err.lower(), err[-300:])


# ------------------------------------------------------------------------------------------------ Part 1

BENCH = ("--scenario", "none", "--contact", "always", "--light-delay", "0")


def authority_tests(work):
    s = Sim(work / "auth", API_PORT, *BENCH, "--speed", "1", "--seed", "3", duration=240)
    k = s.keys
    owner, fd, pl, sy = k["owner"], k["fd"], k["planner"], k["sys"]
    try:
        card, pub = s.get("/.well-known/heart-card.json", owner)["data"], s.get("/.well-known/heart-card.json")["data"]
        lim = card["limits"]
        check("P8-PROFILE-MODULES: the Card claims profiles [\"space\"] and lists every module the profile requires "
              f"({', '.join(PROFILE['requiredModules'])}), and the recommended motion, maps, tools and environment",
              card["profiles"] == ["space"] and set(PROFILE["requiredModules"]) <= set(card["modules"])
              and set(PROFILE["recommendedModules"]) <= set(card["modules"]), card)
        check("P8-PROFILE-LIMITS: the Card's limits keep within the profile's (maxLeaseSec 3600, maxValidSec 3600, "
              "armWindowSec 300) and names the profile's link-loss policies (remote and fleet hold, autonomy "
              "continue-mission); a stop with no category asks for 2",
              all(lim[x] <= PROFILE["limits"][x] for x in PROFILE["limits"]) and lim["maxValidSec"] == 3600
              and card["authority"]["onLinkLoss"] == PROFILE["onLinkLoss"]
              and card["authority"]["kinds"] == ["local", "remote", "fleet", "autonomy"], card.get("limits"))
        check("the rover is brainless: no brain module and no card.brain; the public Card shows no capabilities or "
              "authority", "brain" not in card["modules"] and "brain" not in card
              and "capabilities" not in pub and "authority" not in pub, pub)
        v, pv = s.view(), s.view("x")
        check("the authority view is valid, free at start, and public shows only its state",
              v["state"] == "free" and set(pv) == {"state"} and not invalid(s.msgs[-2:]), (v, pv))

        # P6-AUTH-ONE
        before = len(s.actions())
        r = s.invoke("rover.drive", {"to": "outcrop-view"}, fd)
        check("P6-AUTH-ONE: nobody holds control, so a drive is refused 409 not-control-holder before any approval "
              "(no Action is made)", code_of(r) == (409, "not-control-holder") and len(s.actions()) == before, r)
        r = s.claim(fd, "remote", 3)
        aid = r[1].get("data", {}).get("id")
        s.press("flight-director", aid)
        own = s.act(aid)["status"]
        d = s.call("POST", f"/heart/v1/actions/{aid}/decision", owner, {"decision": "approve"})
        s.press("systems", aid)
        v = s.view()
        check("a remote claim is destructive and waits for a second person: the asker's own proof does not approve it, "
              "a key alone is refused (403 presence-required), the systems engineer's proof of presence approves it",
              r[0] == 202 and r[1]["data"]["risk"] == "destructive" and own == "awaiting-approval"
              and code_of(d) == (403, "presence-required") and v["holder"]["kind"] == "remote"
              and v["holder"]["principal"] == "flight-director" and "never approves their own" in s.text(), (r, own, d, v))
        r1, r2 = s.claim(pl, "remote", 60), s.invoke("rover.drive", {"to": "camp"}, pl)
        check("P6-AUTH-ONE: while the flight director holds control, another claim is 409 conflict and another's drive "
              "409 not-control-holder", code_of(r1) == (409, "conflict") and code_of(r2) == (409, "not-control-holder"),
              (r1, r2))
        bad = [code_of(s.claim(fd, "local")), code_of(s.claim(fd, "autonomy", 60)), code_of(s.claim(fd, "fleet", 60)),
               code_of(s.claim(pl, "remote", 0.5)), code_of(s.claim(pl, "remote", 7200)), code_of(s.claim(pl, "remote")),
               code_of(s.claim(pl, "remote", 60, colour="red")),
               code_of(s.call("POST", "/heart/v1/authority/reclaim", fd, {}))]
        check("claims are checked: local, autonomy and fleet from a person on the network 403, a lease of 0.5 s or "
              "7200 s 422 (1 to 3600), no lease or an unknown field 400, a reclaim over the network 403",
              bad == [(403, "capability-not-allowed")] * 3 + [(422, "out-of-range")] * 2 + [(400, "invalid-request")] * 2
              + [(403, "capability-not-allowed")], bad)

        # P6-AUTH-LEASE
        lease, stop_at, ok = s.lease(), time.time() + 4.5, []
        while time.time() < stop_at:
            ok.append(s.call("POST", "/heart/v1/authority/renew", fd, {"lease": lease})[0])
            time.sleep(0.5)
        held = s.view()["state"] == "held"
        last = time.time()
        free = poll(lambda: s.view()["state"] == "free", 6, 0.05)
        took = time.time() - last
        v = s.view()
        late = s.call("POST", "/heart/v1/authority/renew", fd, {"lease": lease})
        drive = s.invoke("rover.drive", {"to": "camp"}, fd)
        check("P6-AUTH-LEASE: a 3 s lease renewed every 0.5 s holds past 4 s; when renewals stop it ends within one "
              "lease, the rover holds (lastLoss policy hold), connectivity.control-lost is raised, and a late renewal "
              "(409 conflict) and a drive (409 not-control-holder) are refused",
              held and set(ok) == {200} and free and took < 3.6 and v["lastLoss"]["policy"] == "hold"
              and s.alert_open("connectivity.control-lost") and s.events("system.authority.lease-expired")
              and code_of(late) == (409, "conflict") and code_of(drive) == (409, "not-control-holder"),
              (ok, held, took, v, late, drive))
        s.hold_remote(fd, "systems", 3)
        r = s.invoke("rover.drive", {"to": "outcrop-view"}, fd)
        poll(lambda: s.view()["state"] == "free", 6, 0.1)
        s.press("planner", r[1]["data"]["id"])
        a = s.act(r[1]["data"]["id"])
        check("P6-AUTH-LEASE: a drive approved only after its holder's lease ran out is refused just before it is sent "
              "(failed, not-control-holder), and the rover does not move",
              a["status"] == "failed" and a["stages"][-1].get("code") == "not-control-holder"
              and s.prop("place") == "camp", a)

        # P6-AUTH-RECLAIM
        s.hold_remote(fd, "systems", 600)
        loss = s.view()["lastLoss"]["at"]
        r = s.invoke("rover.drive", {"to": "outcrop-view"}, fd)
        s.press("planner", r[1]["data"]["id"])
        moving = poll(lambda: s.module("motion")["state"] == "moving", 5)
        rc = s.local("POST", "/heart/v1/authority/reclaim", {})
        lease_fd = s.lease() if s.view()["holder"]["kind"] != "local" else None
        v = s.view()
        after = [code_of(s.call("POST", "/heart/v1/authority/renew", fd, {"lease": "x"})),
                 code_of(s.invoke("rover.drive", {"to": "camp"}, fd))]
        stopped = poll(lambda: s.module("motion")["state"] != "moving", 3)
        no_hv = s.local("POST", "/heart/v1/capabilities/rover.drive/invoke", {"arguments": {"to": "camp"}})
        here = s.local("POST", "/heart/v1/capabilities/rover.drive/invoke", {"arguments": {"to": "camp"}},
                       {"Heart-Valid-Until": s.stamp(60)})
        check("P6-AUTH-RECLAIM: the test port at the rover reclaims at once: local control, the flight director can no "
              "longer renew or drive, the drive stops, and no link-loss policy runs (lastLoss unchanged)",
              moving and rc[0] == 200 and v["holder"]["kind"] == "local" and lease_fd is None
              and after == [(409, "not-control-holder")] * 2 and stopped and v["lastLoss"]["at"] == loss
              and s.events("system.authority.reclaimed"), (rc, v, after))
        check("the person at the rover drives at once through the test port, still with Heart-Valid-Until (400 "
              "without: every physical request carries it)",
              no_hv[0] == 400 and here[0] == 200 and here[1]["data"]["status"] == "succeeded", (no_hv, here))
        rel = s.local("POST", "/heart/v1/authority/release", {})
        s.hold_remote(fd, "systems", 600)
        h = s.call("POST", "/heart/v1/authority/handover", fd,
                   {"lease": s.lease(), "to": {"kind": "remote", "principal": "planner"}, "withinSec": 60})
        wrong = s.claim(sy, "remote", 600)
        r = s.claim(pl, "remote", 600)
        s.press("systems", r[1]["data"]["id"])
        v = s.view()
        check("a handover goes to exactly the person named (another's claim 409 conflict), after a second person "
              "approves; it is not a link loss",
              rel[0] == 200 and h[0] == 200 and code_of(wrong) == (409, "conflict") and v["holder"]["principal"] == "planner"
              and s.events("system.authority.handed-over") and v["lastLoss"]["at"] == loss, (h, wrong, v))
        bad = invalid(s.msgs)
        check(f"every served message is valid against the official schemas ({len(s.msgs)} messages)", not bad, bad[:3])
    finally:
        s.stop()


# ------------------------------------------------------------------------------------------------ Part 1b

def hazard_tests(work):
    s = Sim(work / "hazard", API_PORT, *BENCH, "--speed", "1", "--seed", "4", "--arm-window", "5", duration=300)
    k = s.keys
    owner, fd, pl, sy = k["owner"], k["fd"], k["planner"], k["sys"]
    try:
        card = s.get("/.well-known/heart-card.json", owner)["data"]
        pyro = next(c for c in card["capabilities"] if c["name"] == "rover.pyro")
        check("the Card offers module safety, armWindowSec 5 here, and rover.pyro: hazardous, two approvals, "
              "rover-systems, preconditions", "safety" in card["modules"] and card["limits"]["armWindowSec"] == 5
              and pyro["risk"] == "hazardous" and pyro["approvalsRequired"] == 2
              and pyro["requiresQualification"] == ["rover-systems"] and len(pyro["preconditions"]) == 3, pyro)
        pub, full = s.get("/heart/v1/safety")["data"], s.get("/heart/v1/safety", owner)["data"]
        check("GET /heart/v1/safety shows only whether the rover is stopped in public, and the rest with a key",
              set(pub) == {"stopped"} and "note" in full and "protectiveStop" in full, (pub, full))

        # P6-HAZ-ARM: a unit switch, the profile's postRedundancyUnitOp
        path = "/heart/v1/redundancy/radio-b/switch-to"
        r0 = code_of(s.call("POST", path, sy, {}))
        r1 = code_of(s.call("POST", path, sy, {}, s.valid(3600 + 5 + 60)))
        r2 = code_of(s.call("POST", path, pl, {}, s.valid(600)))
        r = s.call("POST", path, sy, {}, s.valid(600))
        aid = r[1]["data"]["id"]
        s.press("systems", aid)
        s.press("planner", aid)
        d = s.call("POST", f"/heart/v1/actions/{aid}/decision", fd, {"decision": "approve"})
        s.press("flight-director", aid)
        one = s.act(aid)
        s.press("flight-director", aid)
        still = s.act(aid)
        s.press("owner", aid)
        armed = s.act(aid)
        prime = [u["id"] for u in s.module("redundancy")["units"] if u["role"] == "prime"]
        check("P6-HAZ-ARM: a unit switch (postRedundancyUnitOp) is hazardous under the profile: 400 without "
              "Heart-Valid-Until or with one more than maxValidSec + armWindowSec ahead; the planner (no rover-systems) "
              "403 not-qualified; the asker, an unqualified person and a key without proof do not approve; two "
              "different people do, and the second ARMS it (wouldSend), with nothing sent yet",
              r0 == (400, "invalid-request") and r1 == (400, "invalid-request") and r2 == (403, "not-qualified")
              and r[0] == 202 and r[1]["data"]["risk"] == "hazardous" and r[1]["data"]["physical"] is True
              and code_of(d) == (403, "presence-required") and [x["by"] for x in one.get("approvals", [])] == ["flight-director"]
              and len(still.get("approvals", [])) == 1 and armed["status"] == "armed" and armed["wouldSend"]["unit"] == "radio-b"
              and "radio-a" in prime and "radio-b" not in prime, (r0, r1, r2, one, armed))
        e1 = code_of(s.call("POST", f"/heart/v1/actions/{aid}/execute", fd, {}))
        e2 = code_of(s.call("POST", f"/heart/v1/actions/{aid}/execute", owner, {}))
        time.sleep(6)
        s.press("owner", aid)
        lapsed = s.act(aid)
        check("P6-HAZ-ARM: only the second approver fires (the first 403); a key without fresh proof 403 "
              "presence-required; fired after the 5 s window it is 409 arm-expired, expired with a failed stage, and "
              "nothing is sent", e1 == (403, "capability-not-allowed") and e2 == (403, "presence-required")
              and lapsed["status"] == "expired" and lapsed["stages"][-1] == {**lapsed["stages"][-1], "stage": "failed",
                                                                             "code": "arm-expired"}
              and "409 arm-expired" in s.text() and "radio-b" not in [u["id"] for u in s.module("redundancy")["units"]
                                                                      if u["role"] == "prime"], lapsed)
        r = s.call("POST", path, sy, {}, s.valid(600))
        aid = r[1]["data"]["id"]
        s.press("flight-director", aid)
        s.press("owner", aid)
        s.press("owner", aid)
        a = s.act(aid)
        prime = [u["id"] for u in s.module("redundancy")["units"] if u["role"] == "prime"]
        check("P6-HAZ-ARM: asked again, armed by two people and fired in time by the second, radio B becomes the prime "
              "radio, and the Action records accepted, started, completed",
              a["status"] == "succeeded" and stages(a) == ["accepted", "started", "completed"] and "radio-b" in prime, a)

        # rover.pyro: preconditions at arming and at firing
        s.hold_remote(fd, "systems", 3600)
        r = s.invoke("rover.pyro", {"device": "sample-tube-seal"}, fd, 600)
        aid = r[1]["data"]["id"]
        s.press("systems", aid)
        s.press("owner", aid)
        armed = s.act(aid)["status"]
        s.drop("battery.at", "25")
        s.press("owner", aid)
        fire_fail = s.act(aid)
        r = s.invoke("rover.pyro", {"device": "sample-tube-seal"}, fd, 600)
        aid = r[1]["data"]["id"]
        s.press("systems", aid)
        s.press("owner", aid)
        arm_fail = s.act(aid)
        s.drop("battery.at", "76")
        r = s.invoke("rover.pyro", {"device": "sample-tube-seal"}, fd, 600)
        aid = r[1]["data"]["id"]
        s.press("systems", aid)
        s.press("owner", aid)
        s.press("owner", aid)
        good = s.act(aid)
        check("P6-HAZ-ARM: rover.pyro's preconditions (stand still, arm stowed, battery 30 % or more) are read when it is "
              "armed and again when it is fired: a battery at 25 % fails it at firing (failed) and at arming (refused, "
              "not armed), both 409 precondition-failed; with the battery back it is armed and fired",
              armed == "armed" and fire_fail["status"] == "failed" and fire_fail["error"].startswith("precondition-failed")
              and arm_fail["status"] == "refused" and arm_fail["error"].startswith("precondition-failed")
              and good["status"] == "succeeded", (fire_fail.get("error"), arm_fail.get("status"), good["status"]))

        # P6-HAZ-NOAUTO
        q = lambda t: "/heart/v1/tending/allowlist/" + urllib.parse.quote(t, safe="")  # noqa: E731
        got = [code_of(s.call("PUT", q(t), owner, {"initiators": ["rule"]})) for t in
               ("POST /heart/v1/redundancy/radio-a/switch-to", "rover.pyro", "POST /heart/v1/localization/reset",
                "POST /heart/v1/safety/release", "rover.drive")]
        check("P6-HAZ-NOAUTO: no allowlist entry may name a hazardous target (a unit switch, rover.pyro, the "
              "localisation reset, a release: 400), while rover.drive is only closed (403)",
              got == [(400, "invalid-request")] * 4 + [(403, "capability-not-allowed")], got)

        # postLocalizationReset
        s.drop("loc.lost")
        lost = poll(lambda: s.alert_open("sensors.localization-lost"), 10)
        r0 = code_of(s.call("POST", "/heart/v1/localization/reset", fd, {}))
        r = s.call("POST", "/heart/v1/localization/reset", fd, {}, s.valid(600))
        aid = r[1]["data"]["id"]
        s.press("flight-director", aid)
        own = s.act(aid)["status"]
        s.press("owner", aid)
        armed = s.act(aid)["status"]
        s.press("owner", aid)
        a = s.act(aid)
        found = poll(lambda: not s.alert_open("sensors.localization-lost"), 10)
        check("a localisation reset (postLocalizationReset) is hazardous under the profile: 400 without "
              "Heart-Valid-Until; the asker cannot approve it; a person arms it and fires it; the rover knows where it "
              "is again and sensors.localization-lost resolves",
              lost and r0 == (400, "invalid-request") and r[1]["data"]["risk"] == "hazardous" and own == "awaiting-approval"
              and armed == "armed" and a["status"] == "succeeded" and found, (r0, own, armed, a.get("status")))

        # P6-STOP-PASS
        s.drop("loc.lost")
        poll(lambda: s.alert_open("sensors.localization-lost"), 10)
        s.call("POST", "/heart/v1/tending/stop", owner, {"reason": "test"})
        n = len(s.actions())
        st = s.call("POST", "/heart/v1/safety/stop", pl, {"reason": "Something looks wrong"},
                    {"Heart-Valid-Until": s.stamp(-30)})
        ev = s.events("system.safety.stop-requested")[0]
        frozen = [f["reason"] for f in s.module("recorder")["frozen"]]
        check("P6-STOP-PASS: the planner, holding no control, asks for a stop with no category and an old "
              "Heart-Valid-Until while HEART is degraded and automatic action is stopped: it passes at once, with no "
              "approval and no Action, asks for category 2 (the profile's stopCategory: power kept on), and freezes "
              "the black box",
              st[0] == 200 and st[1]["data"]["stopped"] is True and st[1]["data"]["category"] == 2
              and len(s.actions()) == n and ev["summary"].startswith("A category 2 stop")
              and "stop request" in frozen and "power kept on for the heaters" in s.text(), (st, ev, frozen))
        r0 = code_of(s.call("POST", "/heart/v1/safety/release", fd, {}))
        r = s.call("POST", "/heart/v1/safety/release", fd, {}, s.valid(600))
        aid = r[1]["data"]["id"]
        s.press("owner", aid)
        s.press("owner", aid)
        a = s.act(aid)
        check("releasing the stop is hazardous: 400 without Heart-Valid-Until; armed and fired by a second person; the "
              "rover may move again", r0 == (400, "invalid-request") and r[1]["data"]["risk"] == "hazardous"
              and a["status"] == "succeeded" and s.get("/heart/v1/safety")["data"]["stopped"] is False, (r0, a))

        # P6-STOP-NORELEASE
        s.drop("safemode.press")
        sv = s.get("/heart/v1/safety", owner)["data"]
        rel = s.call("POST", "/heart/v1/safety/release", fd, {}, s.valid(600))
        check("P6-STOP-NORELEASE: safe mode, the rover's own fault protection, is shown as its protective stop and is "
              "never released through HEART (409 conflict)",
              sv["stopped"] and sv["protectiveStop"]["active"] and code_of(rel) == (409, "conflict")
              and "never released through HEART" in rel[1].get("detail", ""), (sv, rel))
        hold = s.call("POST", "/heart/v1/motion/hold", pl, {}, {"Heart-Valid-Until": s.stamp(-60)})
        s.call("PUT", "/heart/v1/tending/autonomy", owner, {"max": 1})
        s.hold_remote(fd, "systems", 3600) if s.view()["state"] != "held" else None
        r = s.invoke("rover.leave-safe-mode", {}, fd, 600)
        s.press("systems", r[1]["data"]["id"])
        a = s.act(r[1]["data"]["id"])
        check("hold, which lowers risk, is never refused for its time (an old Heart-Valid-Until: 200); the flight "
              "software leaves safe mode when the ground asks (rover.leave-safe-mode, a second person approves)",
              hold[0] == 200 and a["status"] == "succeeded" and s.prop("safe_mode") is False, (hold[0], a))
        bad = invalid(s.msgs)
        check(f"every served message is valid ({len(s.msgs)} messages)", not bad, bad[:3])
    finally:
        s.stop()


# ------------------------------------------------------------------------------------------------ Part 1c

def mission_tests(work):
    d = work / "mission"
    s = Sim(d, API_PORT, *BENCH, "--speed", "20", "--seed", "5", duration=400)
    k = s.keys
    owner, fd, pl, sy = k["owner"], k["fd"], k["planner"], k["sys"]
    try:
        card = s.get("/.well-known/heart-card.json", owner)["data"]
        check("the Card offers module mission (shares: public) and limits.maxValidSec 3600",
              "mission" in card["modules"] and card["shares"]["mission"] == "public"
              and card["limits"]["maxValidSec"] == 3600, card["limits"])
        s.hold_remote(fd, "systems")
        n = len(s.actions())
        t = [code_of(s.invoke("rover.drive", {"to": "outcrop-view"}, fd, None)),
             code_of(s.invoke("rover.drive", {"to": "outcrop-view"}, fd, 4000)),
             code_of(s.call("POST", "/heart/v1/capabilities/rover.drive/invoke", fd, {"arguments": {"to": "camp"}},
                            {"Heart-Valid-Until": "soon"})),
             code_of(s.invoke("rover.drive", {"to": "outcrop-view"}, fd, -1))]
        nb = s.call("POST", "/heart/v1/capabilities/rover.drive/invoke", fd, {"arguments": {"to": "camp"}},
                    {"Heart-Valid-Until": s.stamp(1200), "Heart-Not-Before": s.stamp(600)})
        retry = s.headers.get("Retry-After")
        pm = code_of(s.call("PUT", "/heart/v1/power/mode", fd, {"mode": "eco"}))
        check("P4-TIME-EXPIRED: every physical request carries Heart-Valid-Until (expiringCommands physical): without "
              "it, more than 3600 s ahead, or not a time 400; one that arrives after it 409 expired, and no Action is "
              "made; before Heart-Not-Before 409 conflict with Retry-After; a power mode without it 400 too",
              t == [(400, "invalid-request")] * 3 + [(409, "expired")] and len(s.actions()) == n
              and code_of(nb) == (409, "conflict") and retry and pm == (400, "invalid-request"), (t, nb, retry, pm))
        r = s.call("PUT", "/heart/v1/power/mode", fd, {"mode": "eco"}, s.valid(600))
        deny = s.call("POST", f"/heart/v1/actions/{r[1]['data']['id']}/decision", owner, {"decision": "deny"},
                      {"Heart-Valid-Until": s.stamp(-60)})
        r = s.invoke("rover.drive", {"to": "outcrop-view"}, fd, 40)
        time.sleep(3)
        s.press("planner", r[1]["data"]["id"])
        late = s.act(r[1]["data"]["id"])
        check("P4-TIME-EXPIRED: a drive valid 40 s approved 60 s later ends expired just before it is sent (a failed "
              "stage with code expired) and the rover does not move; a deny with an old Heart-Valid-Until still works "
              "(it lowers risk)",
              late["status"] == "expired" and stages(late) == ["accepted", "failed"]
              and late["stages"][-1].get("code") == "expired"
              and s.prop("place") == "camp" and deny[0] == 200 and deny[1]["data"]["status"] == "denied", (late, deny))
        r = s.invoke("rover.drive", {"to": "outcrop-view"}, fd, 900)
        s.press("planner", r[1]["data"]["id"])
        a = s.act(r[1]["data"]["id"])
        there = poll(lambda: s.prop("place") == "outcrop-view", 20)
        refused = [x["data"] for x in s.actions() if x["data"]["status"] in ("failed", "expired", "refused")]
        check("P4-ACTION-STAGES: a drive approved in time records accepted, started and completed, each with its time, "
              "and the rover gets there; every failed, expired or refused Action ends with a failed stage and its code",
              stages(a) == ["accepted", "started", "completed"] and all(x["at"] for x in a["stages"]) and there
              and refused and all(stages(x)[-1:] == ["failed"] and x["stages"][-1].get("code") for x in refused),
              (a, [(x.get("capability"), stages(x)) for x in refused]))

        def mission(mid, key=owner):
            return s.get(f"/heart/v1/missions/{mid}", key)["data"]

        def step(mid, sid):
            return next(x for x in mission(mid)["steps"] if x["id"] == sid)

        def upload(steps, ends=7200, key=pl, **extra):
            return s.call("POST", "/heart/v1/missions", key, {"title": "Test", "steps": steps,
                                                              "endsBy": s.stamp(ends), **extra})

        def approved(steps, ends=7200, **extra):
            r = upload(steps, ends, **extra)
            assert r[0] == 202, r
            s.press("flight-director", r[1]["data"]["id"])
            return s.act(r[1]["data"]["id"])["missionId"]

        def ctl(mid, what, key=fd, headers=None):
            return s.call("POST", f"/heart/v1/missions/{mid}/{what}", key, {}, headers)

        drive = lambda sid, to, **x: {"id": sid, "capability": "rover.drive", "arguments": {"to": to}, **x}  # noqa: E731
        comm = lambda sid, **x: {"id": sid, "capability": "rover.comm", "arguments": {"window": "pass-x"}, **x}  # noqa: E731
        n = len(s.actions())
        bad = [code_of(upload([drive("a", "camp")])), code_of(upload([drive("a", "camp", validForSec=4000)])),
               code_of(upload([{"id": "a", "capability": "rover.fly", "arguments": {}, "validForSec": 60}])),
               code_of(s.call("POST", "/heart/v1/missions", pl, {"title": "x", "steps": [drive("a", "camp", validForSec=60)]})),
               code_of(s.call("POST", "/heart/v1/missions", None, {"title": "x"}))]
        check("an upload is checked whole before anyone is asked: a physical step without validForSec, or with more "
              "than 3600 (the profile), an unknown capability, no endsBy 400; no key 401; no Action is made",
              bad == [(400, "invalid-request")] * 4 + [(401, "unauthenticated")] and len(s.actions()) == n, bad)

        # P6-MISSION-ONE and P6-MISSION-HAZARD
        steps = [drive("home", "camp", at=s.stamp(60), validForSec=600, timeoutSec=1800),
                 {"id": "seal", "capability": "rover.pyro", "arguments": {"device": "sample-tube-seal"},
                  "validForSec": 600, "timeoutSec": 3600},
                 comm("comm", validForSec=600)]
        r = upload(steps, simulateFirst=True)
        aid = r[1]["data"]["id"]
        s.press("planner", aid)
        own = s.act(aid)["status"]
        s.press("flight-director", aid)
        up = s.act(aid)
        mid = up["missionId"]
        pub = s.get(f"/heart/v1/missions/{mid}")["data"]
        early = code_of(ctl(mid, "start"))
        sim = s.call("POST", f"/heart/v1/missions/{mid}/simulate", fd, {})
        busy = code_of(ctl(mid, "start"))
        s.call("POST", "/heart/v1/authority/release", fd, {"lease": s.lease()})
        st = ctl(mid, "start")
        v = s.view()
        check("P6-MISSION-ONE: one destructive Action covers the whole plan (risk hazardous, its highest step); the "
              "planner cannot approve their own upload; the flight director approves it once; the public view holds "
              "only its status; simulateFirst: start before a simulation 409; the twin predicts each step; start while "
              "someone holds control 409; then it takes autonomy control to endsBy, policy continue-mission",
              r[0] == 202 and r[1]["data"]["risk"] == "destructive" and own == "awaiting-approval"
              and up["decision"]["by"] == "flight-director" and mission(mid)["risk"] == "hazardous"
              and set(pub) == {"status"} and early == (409, "conflict") and sim[0] == 200
              and all("expected" in x for x in sim[1]["data"]["steps"]) and busy == (409, "conflict")
              and st[0] == 200 and v["holder"]["kind"] == "autonomy" and v["holder"]["principal"] == f"mission:{mid}"
              and v["holder"]["onLinkLoss"] == "continue-mission" and v["onLinkLoss"]["autonomy"] == "continue-mission",
              (r, own, early, busy, v))
        waits = poll(lambda: step(mid, "seal")["status"] == "awaiting-approval", 40)
        home = step(mid, "home")
        sa = step(mid, "seal")["actionId"]
        s.press("systems", sa)
        s.press("owner", sa)
        armed = s.act(sa)["status"]
        s.press("owner", sa)
        done = poll(lambda: mission(mid)["status"] == "completed", 30)
        m = mission(mid)
        acts = [s.act(x["actionId"]) for x in m["steps"]]
        check("P6-MISSION-HAZARD: each step passes its own checks without the gate (the drive runs at once as the "
              "mission), but the hazardous seal step waits for its own two people, is armed, and fired by the second; "
              "every step is done, and the mission completes and gives control back",
              waits and home["status"] == "done" and armed == "armed" and done
              and [x["status"] for x in m["steps"]] == ["done"] * 3 and all(x["status"] == "succeeded" for x in acts)
              and acts[0]["initiator"]["id"] == f"mission:{mid}" and [x["by"] for x in acts[1]["approvals"]] == ["systems", "owner"]
              and s.view()["state"] == "free", (m, [x["status"] for x in acts]))

        # onFailure safe-mode: a wheel stall fails the drive
        mid = approved([drive("out", "outcrop-view", at=s.stamp(30), validForSec=600, timeoutSec=1800,
                              onFailure="safe-mode"), comm("comm", validForSec=600)])
        ctl(mid, "start")
        poll(lambda: s.module("motion")["state"] == "moving", 20)
        s.drop("wheel.stall")
        failed = poll(lambda: mission(mid)["status"] == "failed", 30)
        m = mission(mid)
        check("a wheel stall: the motor controller cuts it and the flight software stops the drive (outside HEART); the "
              "step fails, its onFailure safe-mode puts the rover in safe mode (category 2), the mission ends failed, "
              "and actuators.stalled and system.mission-failed are raised",
              failed and m["steps"][0]["status"] == "failed" and s.prop("safe_mode") is True
              and poll(lambda: s.alert_open("actuators.stalled") and s.alert_open("system.mission-failed"), 15)
              and "asked to enter safe mode" in m.get("reason", ""), m)
        s.drop("wheel.clear")
        s.hold_remote(fd, "systems")
        r = s.invoke("rover.leave-safe-mode", {}, fd, 600)
        s.press("systems", r[1]["data"]["id"])
        left = s.prop("safe_mode") is False
        s.call("POST", "/heart/v1/authority/release", fd, {"lease": s.lease()})

        # never run late
        mid = approved([comm("late", at=s.stamp(-1200), validForSec=600, onFailure="skip"), comm("next", validForSec=600)])
        sim = s.call("POST", f"/heart/v1/missions/{mid}/simulate", fd, {})
        ctl(mid, "start")
        done = poll(lambda: mission(mid)["status"] == "completed", 20)
        m = mission(mid)
        la = s.act(m["steps"][0]["actionId"])
        check("a timeline step that can no longer start within its validForSec (its at time 20 minutes ago, valid 10) "
              "is refused, never run late: its Action ends expired, onFailure skip goes on; the twin foresaw it",
              left and done and [x["status"] for x in m["steps"]] == ["failed", "done"] and la["status"] == "expired"
              and sim[1]["data"]["steps"][0]["expected"]["ok"] is False, (m, la))

        # Stop and a reclaim pause; abort with an old time
        mid = approved([comm("later", at=s.stamp(3000), validForSec=600)])
        ctl(mid, "start")
        s.call("POST", "/heart/v1/tending/stop", owner, {"reason": "test"})
        paused = mission(mid)["status"]
        blocked = code_of(ctl(mid, "resume"))
        r = s.call("PUT", "/heart/v1/tending/autonomy", owner, {"max": 1})
        s.press("systems", r[1]["data"]["id"])
        res = ctl(mid, "resume")
        s.local("POST", "/heart/v1/authority/reclaim", {})
        again = mission(mid)["status"]
        s.local("POST", "/heart/v1/authority/release", {})
        ab = ctl(mid, "abort", headers={"Heart-Valid-Until": s.stamp(-60)})
        check("Stop pauses a running mission and resume is refused (409 autonomy-stopped) until a second person starts "
              "automatic action again; resumed within resumeWithinSec it runs (a write); a reclaim at the test port "
              "pauses it; abort with an old Heart-Valid-Until works (it lowers risk) and raises system.mission-failed",
              paused == "paused" and blocked == (409, "autonomy-stopped") and res[0] == 200 and again == "paused"
              and ab[0] == 200 and mission(mid)["status"] == "aborted" and s.alert_open("system.mission-failed"),
              (paused, blocked, res[0], again, ab[0]))
        gone = s.call("DELETE", f"/heart/v1/missions/{mid}", fd)[0]

        # a running mission goes on after a restart
        mid = approved([comm("later", at=s.stamp(3000), validForSec=600)])
        ctl(mid, "start")
        s.stop()
        s = Sim(d, API_PORT, *BENCH, "--speed", "20", "--seed", "6", duration=60, log="simulator-restart.log")
        k = s.keys
        m = mission(mid, k["owner"])
        busy = s.call("DELETE", f"/heart/v1/missions/{mid}", k["fd"])[0]
        check("a running mission is saved and goes on after a restart of the HEART, taking autonomy control again; a "
              "running mission cannot be deleted (409), an ended one can (204)",
              m["status"] == "running" and s.view(k["owner"])["holder"]["principal"] == f"mission:{mid}"
              and "goes on from step" in s.text() and busy == 409 and gone == 204, (m["status"], busy, gone))
        s.call("POST", f"/heart/v1/missions/{mid}/abort", k["fd"], {})
        bad = invalid(s.msgs)
        check(f"every served message is valid ({len(s.msgs)} messages)", not bad, bad[:3])
    finally:
        s.stop()


# ------------------------------------------------------------------------------------------------ Part 1e

def jcs(v):
    """RFC 8785 for the values used here (strings, integers, booleans, objects, arrays)."""
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def preapproved_tests(work):
    d = work / "preapproved"
    s = Sim(d, API_PORT, *BENCH, "--speed", "20", "--seed", "9", duration=500)
    k = s.keys
    owner, fd, pl, sy, seq = k["owner"], k["fd"], k["planner"], k["sys"], k["seq"]
    try:
        def mission(mid, key=None):
            return s.get(f"/heart/v1/missions/{mid}", key or s.keys["owner"])["data"]

        def step(mid, sid):
            return next(x for x in mission(mid)["steps"] if x["id"] == sid)

        def upload(steps, key=None, ends=9000):
            return s.call("POST", "/heart/v1/missions", key or s.keys["planner"],
                          {"title": "Test", "steps": steps, "endsBy": s.stamp(ends)})

        def ctl(mid, what, key=None):
            return s.call("POST", f"/heart/v1/missions/{mid}/{what}", key or s.keys["fd"], {})

        def simulate(mid):
            return s.call("POST", f"/heart/v1/missions/{mid}/simulate", s.keys["fd"], {})

        def approved(steps):
            r = upload(steps)
            assert r[0] == 202, r
            s.press("flight-director", r[1]["data"]["id"])
            return s.act(r[1]["data"]["id"])["missionId"]

        def decide(aid, key, method="webauthn"):
            return code_of(s.call("POST", f"/heart/v1/actions/{aid}/decision", key, {
                "decision": "approve", "presence": {"method": method, "digest": "0" * 64, "proof": "x"}}))

        def both(aid):
            s.press("flight-director", aid)
            s.press("systems", aid)

        def prime(group="x-band-radio"):
            return next(u["id"] for u in s.module("redundancy")["units"] if u["group"] == group and u["role"] == "prime")

        def until_rover(t):
            while s.now() < t:
                time.sleep(0.2)

        chk = lambda name, op, v: {"signal": f"{ROVER}.{name}", "op": op, "value": v}  # noqa: E731
        sw = lambda sid, unit, at, **x: {"id": sid, "operation": f"POST /heart/v1/redundancy/{unit}/switch-to",  # noqa
                                         "body": {"reason": "test"}, "preapproved": True, "at": s.stamp(at),
                                         "validForSec": 600, **x}
        reset = lambda sid, at, **x: {"id": sid, "operation": "POST /heart/v1/localization/reset",  # noqa: E731
                                      "preapproved": True, "at": s.stamp(at), "validForSec": 600, **x}
        comm = lambda sid, **x: {"id": sid, "capability": "rover.comm", "arguments": {"window": "pass-x"},  # noqa
                                 "validForSec": 600, **x}

        # 26.9.1: what an upload with a pre-approved step must be
        n = len(s.actions())
        no_at, no_vf = sw("a", "radio-b", 600), sw("a", "radio-b", 600)
        no_at.pop("at")
        no_vf.pop("validForSec")
        bad = [code_of(upload([{"id": "a", "operation": "PUT /heart/v1/power/mode", "body": {"mode": "eco"},
                                "preapproved": True, "at": s.stamp(600), "validForSec": 600}])),
               code_of(upload([no_at])), code_of(upload([no_vf])), code_of(upload([sw("a", "radio-b", 600, validForSec=4000)])),
               code_of(upload([sw("a", "radio-c", 600)])),
               code_of(upload([{**sw("a", "radio-b", 600), "capability": "rover.comm"}])),
               code_of(upload([sw("a", "radio-b", 600, preconditions=[chk("colour", "==", 1)])])),
               code_of(upload([sw("a", "radio-b", 600)], key=seq))]
        peer = upload([comm("c")], key=seq)
        check("P6-MISSION-PREAPPROVED: an upload with a pre-approved step is checked whole: a step that is not "
              "hazardous (a power mode), one with no at or no validForSec, a window over maxValidSec, an unknown unit, "
              "a step naming both a capability and an operation, or a check on nothing readable 400 invalid-request; "
              "the ground sequencer (a peer, not a person) 403 capability-not-allowed, while it may upload an ordinary "
              "mission for a person to approve",
              bad == [(400, "invalid-request")] * 7 + [(403, "capability-not-allowed")] and peer[0] == 202
              and len(s.actions()) == n + 1, (bad, peer[0]))

        # 26.1: a step that is a machine module's operation, with its own preconditions
        mid = approved([{"id": "eco", "operation": "PUT /heart/v1/power/mode", "body": {"mode": "eco"},
                         "validForSec": 600, "preconditions": [chk("battery_pct", ">=", 30)]},
                        {"id": "shed", "operation": "POST /heart/v1/power/loads/mastcam/shed", "validForSec": 600,
                         "preconditions": [chk("battery_pct", ">=", 99)], "onFailure": "skip"}])
        ctl(mid, "start")
        done = poll(lambda: mission(mid)["status"] == "completed", 20)
        m = mission(mid)
        shed = s.act(m["steps"][1]["actionId"])
        check("a mission step may be a machine module's operation (13.2 rule 26.1): PUT /heart/v1/power/mode runs as "
              "the mission; a step's own precondition is read just before it is sent, and one that does not hold "
              "(battery 99 %) is 409 precondition-failed, nothing is sent, and onFailure skip goes on",
              done and [x["status"] for x in m["steps"]] == ["done", "failed"] and s.module("power")["mode"] == "eco"
              and shed["status"] == "failed" and shed["stages"][-1].get("code") == "precondition-failed"
              and not next(x for x in s.module("power")["loads"] if x["id"] == "mastcam")["shed"], m)

        # 26.9.2 to 26.9.4: the step Action, its digest, its two approvers; a changed simulation; a false precondition
        at = s.now() + 420
        mid = approved([{**sw("rce", "rce-b", 0, onFailure="hold", preconditions=[chk("battery_pct", ">=", 30)]),
                         "at": iso(at)}])
        before = "actionId" in step(mid, "rce")
        by_peer = code_of(s.call("POST", f"/heart/v1/missions/{mid}/simulate", seq, {}))
        check("P6-MISSION-PREAPPROVED: only a person simulates a mission with a pre-approved step: the sequencer (a "
              "peer) 403 capability-not-allowed, and no step Action is made",
              by_peer == (403, "capability-not-allowed") and "actionId" not in step(mid, "rce"),
              by_peer)
        sim = simulate(mid)
        st = step(mid, "rce")
        a = s.act(st["actionId"])
        di = {"system": ROVER, "id": a["id"], "operation": a["operation"], "arguments": a["arguments"],
              "physical": True, "step": {"mission": mid, "id": "rce", "at": st["at"], "validForSec": 600,
                                         "preconditions": st["preconditions"], "wouldSend": st["wouldSend"],
                                         "expected": st["expected"]}}
        check("P6-MISSION-PREAPPROVED: a simulation gives the pre-approved step its own step Action: awaiting-approval, "
              "with missionId, step, wouldSend and the twin's expected result, its initiator the planner who uploaded "
              "the mission; its digest is SHA-256 over the Action digest input plus the step (mission, id, at, "
              "validForSec, preconditions, wouldSend, expected), valid against common.schema.json digestInput",
              not before and sim[0] == 200 and a["status"] == "awaiting-approval" and a["missionId"] == mid
              and a["step"] == "rce" and a["wouldSend"] == st["wouldSend"] == {"to": "flight software", "unit": "rce-b",
                                                                             "op": "switch-to"}
              and a["expected"] == st["expected"] and st["expected"]["ok"] is True and a["risk"] == "hazardous"
              and a["initiator"] == {"kind": "human", "id": "planner"} and not a.get("stages")
              and not list(digest_validator.iter_errors(di))
              and a["digest"] == hashlib.sha256(jcs(di).encode()).hexdigest(), (a, di))
        first = st["actionId"]
        refused = [decide(first, pl), decide(first, seq)]
        s.press("flight-director", first)
        one = s.act(first)
        refused += [decide(first, fd), decide(first, owner, "remote-site"), decide(first, owner, "fleet"),
                    decide(first, owner, "device-button")]
        again = simulate(mid)
        same = step(mid, "rce")["actionId"] == first
        check("P6-MISSION-PREAPPROVED: two different people approve the step Action: the uploader (the planner) and "
              "the sequencer 403 capability-not-allowed; one approval is not enough (awaiting-approval, approvals "
              "[flight-director]); the same person again 403 capability-not-allowed; remote-site, fleet and "
              "device-button proof 403 presence-invalid; a simulation with the same result keeps the step Action",
              refused == [(403, "capability-not-allowed")] * 3 + [(403, "presence-invalid")] * 3
              and one["status"] == "awaiting-approval" and [x["by"] for x in one["approvals"]] == ["flight-director"]
              and again[0] == 200 and same, (refused, one.get("approvals"), same))
        s.drop("battery.at", "25")
        simulate(mid)
        st = step(mid, "rce")
        old, new = s.act(first), s.act(st["actionId"])
        late_proof = decide(first, owner)
        check("P6-MISSION-PREAPPROVED: a later simulation with another expected result (the twin sees the battery "
              "below the step's 30 % precondition) ends the step Action cancelled, with the approval it had, and gives "
              "the step a new one with a new digest; approving the old one is 409 conflict",
              old["status"] == "cancelled" and [x["by"] for x in old["approvals"]] == ["flight-director"]
              and new["id"] != first and new["digest"] != old["digest"] and new["status"] == "awaiting-approval"
              and new["expected"]["ok"] is False and late_proof == (409, "conflict"), (old["status"], new, late_proof))
        s.drop("battery.at", "76")
        simulate(mid)
        aid = step(mid, "rce")["actionId"]
        both(aid)
        ok = s.act(aid)
        ctl(mid, "start")
        until_rover(at - 60)
        s.drop("battery.at", "25")
        held = poll(lambda: mission(mid)["status"] == "paused", 25)
        a, m = s.act(aid), mission(mid)
        ev = [e for e in s.events("tending.mission.step") if e.get("attributes", {}).get("fired") is False]
        frozen = [f["reason"] for f in s.module("recorder")["frozen"]]
        check("P6-MISSION-PREAPPROVED: approved by the flight director and the systems engineer it is approved, not "
              "armed, with no stage yet; at its time its precondition does not hold (battery 25 %), so it does not "
              "fire: nothing is sent (rce-a stays prime), the step Action ends failed with accepted and a failed "
              "stage 409 precondition-failed, onFailure hold pauses the mission, tending.mission.step records it with "
              "the digest, and the black box freezes",
              ok["status"] == "approved" and not ok.get("stages") and "armedUntil" not in ok and held
              and a["status"] == "failed" and stages(a) == ["accepted", "failed"]
              and a["stages"][-1].get("code") == "precondition-failed" and prime("rover-computer") == "rce-a"
              and m["steps"][0]["status"] == "failed" and ev and ev[0]["attributes"]["digest"] == a["digest"]
              and "pre-approved step rce did not fire (precondition-failed)" in frozen, (a, m["status"], frozen))
        s.drop("battery.at", "76")
        ctl(mid, "abort")

        # 26.9.5: a step that falls due after its window
        mid = approved([comm("first", at=s.stamp(180)), reset("reset", 200, validForSec=60, onFailure="skip"),
                        comm("next")])
        simulate(mid)
        aid = step(mid, "reset")["actionId"]
        both(aid)
        ctl(mid, "start")
        done = poll(lambda: mission(mid)["status"] == "completed", 40)
        m, a = mission(mid), s.act(aid)
        check("P6-MISSION-PREAPPROVED: a pre-approved step that falls due after its window (the step before ends after "
              "it closed) is not fired: its step Action ends expired, 409 expired, and onFailure skip goes on",
              done and [x["status"] for x in m["steps"]] == ["done", "failed", "done"] and a["status"] == "expired"
              and a["stages"][-1].get("code") == "expired" and "409 expired" in s.text(), (m, a))

        # 26.9.5: a pause holds it; it fires after a resume, inside its window
        at = s.now() + 200
        mid = approved([{**sw("rce", "rce-b", 0), "at": iso(at)}])
        simulate(mid)
        aid = step(mid, "rce")["actionId"]
        both(aid)
        ctl(mid, "start")
        ctl(mid, "pause")
        until_rover(at + 20)
        waited = s.act(aid)["status"], prime("rover-computer")
        ctl(mid, "resume")
        done = poll(lambda: mission(mid)["status"] == "completed", 15)
        a = s.act(aid)
        ev = [e for e in s.events("tending.mission.step") if e.get("attributes", {}).get("fired") is True]
        check("P6-MISSION-PREAPPROVED, P4-ACTION-STAGES: a paused mission does not fire its pre-approved step at its "
              "time; resumed inside the window, the mission fires it with nobody asked: rce-b becomes the prime "
              "computer, the step Action records accepted, started, completed, tending.mission.step records the "
              "firing with its digest, and the black box freezes",
              waited == ("approved", "rce-a") and done and a["status"] == "succeeded"
              and stages(a) == ["accepted", "started", "completed"] and prime("rover-computer") == "rce-b"
              and ev and ev[0]["attributes"]["digest"] == a["digest"]
              and "pre-approved step rce fired" in [f["reason"] for f in s.module("recorder")["frozen"]], (waited, a))

        # 26.9.5: a lockout; Stop cancels a step Action
        mid = approved([sw("radio", "radio-b", 200, onFailure="skip"), reset("later", 4000)])
        simulate(mid)
        a1, a2 = step(mid, "radio")["actionId"], step(mid, "later")["actionId"]
        both(a1)
        both(a2)
        lo = s.call("POST", "/heart/v1/permits", owner, {"kind": "lockout", "id": "loto-test", "reason": "test"})
        drive = code_of(s.invoke("rover.drive", {"to": "camp"}, fd))
        ctl(mid, "start")
        failed = poll(lambda: step(mid, "radio")["status"] == "failed", 25)
        a = s.act(a1)
        rm = s.call("DELETE", "/heart/v1/permits/loto-test", owner, headers=s.valid(600))
        s.press("owner", rm[1]["data"]["id"])
        s.press("owner", rm[1]["data"]["id"])
        free = s.module("permits")["lockedOut"] is False
        s.call("POST", "/heart/v1/tending/stop", owner, {"reason": "test"})
        st2 = s.act(a2)["status"], mission(mid)["status"]
        check("P6-MISSION-PREAPPROVED: while a lockout is in place (POST /heart/v1/permits, no approval) every physical "
              "request is 409 locked-out, and the approved pre-approved step does not fire: its step Action fails "
              "409 locked-out, radio A stays prime, onFailure skip goes on; the lockout is removed by the person who "
              "placed it (hazardous: armed, then fired); Stop pauses the mission and cancels the approved step Action "
              "of the next step",
              lo[0] == 200 and lo[1]["data"]["lockedOut"] is True and drive == (409, "locked-out") and failed
              and a["status"] == "failed" and a["stages"][-1].get("code") == "locked-out" and prime() == "radio-a"
              and rm[0] == 202 and free and st2 == ("cancelled", "paused"), (lo[0], drive, a, rm[0], st2))
        ctl(mid, "abort")
        r = s.call("PUT", "/heart/v1/tending/autonomy", owner, {"max": 1})
        s.press("systems", r[1]["data"]["id"])

        bad = invalid(s.msgs)
        check(f"every served message is valid ({len(s.msgs)} messages)", not bad, bad[:3])

        # 26.9.5: at most once, also across a restart; abort cancels a step Action that has not fired. At real time:
        # the rover's clock starts again at this computer's time after a restart.
        s.stop()
        d = work / "preapproved-restart"
        s = Sim(d, API_PORT, *BENCH, "--speed", "1", "--seed", "12", duration=120)
        at = s.now() + 15
        mid = approved([{**sw("radio", "radio-b", 0), "at": iso(at)}, reset("later", 4000), comm("last", at=s.stamp(5000))])
        simulate(mid)
        aid, a2 = step(mid, "radio")["actionId"], step(mid, "later")["actionId"]
        both(aid)
        s.press("flight-director", a2)
        ctl(mid, "start")
        s.stop()
        s = Sim(d, API_PORT, *BENCH, "--speed", "1", "--seed", "10", duration=120, log="simulator-restart1.log")
        kept = s.act(aid)
        fired = poll(lambda: step(mid, "radio")["status"] == "done", 25)
        a = s.act(aid)
        first_prime = prime()
        s.stop()
        s = Sim(d, API_PORT, *BENCH, "--speed", "1", "--seed", "11", duration=60, log="simulator-restart2.log")
        time.sleep(1)
        m, a_again = mission(mid), s.act(aid)
        log2 = s.text()
        r = ctl(mid, "abort")
        later = s.act(a2)
        check("P6-MISSION-PREAPPROVED: a pre-approved step fires at most once, also across a restart: its approved "
              "step Action and its approvals are saved with the mission and kept through a restart before its time, "
              "it fires once after it (radio B prime), and after a second restart it is done and never sent again "
              "(the restarted rover keeps radio A prime); abort cancels the next step's Action, which had not fired",
              kept["status"] == "approved" and [x["by"] for x in kept["approvals"]] == ["flight-director", "systems"]
              and fired and a["status"] == "succeeded" and first_prime == "radio-b" and m["status"] == "running"
              and a_again["status"] == "succeeded" and "FIRED" not in log2 and prime() == "radio-a"
              and r[0] == 200 and later["status"] == "cancelled", (kept.get("status"), a.get("status"), m["status"],
                                                                     later.get("status")))
        bad = invalid(s.msgs)
        check(f"every served message is valid ({len(s.msgs)} messages)", not bad, bad[:3])
    finally:
        s.stop()


# ------------------------------------------------------------------------------------------------ Part 1d

def machine_tests(work):
    s = Sim(work / "machine", API_PORT, *BENCH, "--speed", "1", "--seed", "8", duration=240)
    k = s.keys
    owner, fd, pl, sy = k["owner"], k["fd"], k["planner"], k["sys"]
    try:
        full = {m: s.get(f"/heart/v1/{m}", owner) for m in MODULES}
        pub = {m: s.get(f"/heart/v1/{m}") for m in MODULES}
        leaks = [f"{m} {x}" for m, e in pub.items() for x in e["data"] if x not in MODULE_PUBLIC[e["type"]]]
        check("the machine modules motion, maps, tools, power, redundancy, recorder and environment answer from the "
              "rover; each public view holds only its public fields",
              not leaks and all(e["heartprivacy"] == "public" for e in pub.values())
              and full["power"]["data"]["budgetW"] and full["redundancy"]["data"]["units"]
              and full["environment"]["data"]["readings"] and full["tools"]["data"]["tools"], leaks)
        props = {p["data"]["name"].rsplit(".", 1)[1] for p in s.get("/heart/v1/properties")["items"]}
        check("public properties are only the battery's charge and status", props == PUBLIC_PROPS, props)
        hold = s.call("POST", "/heart/v1/motion/hold", pl, {})
        goal = code_of(s.call("POST", "/heart/v1/motion/goal", fd, {"place": "camp"}))
        check("hold needs no control and no approval (200); a goal is 403: this rover takes drives as rover.drive",
              hold[0] == 200 and goal == (403, "capability-not-allowed"), (hold[0], goal))
        r0 = code_of(s.call("PUT", "/heart/v1/power/mode", fd, {"mode": "eco"}))
        r = s.call("PUT", "/heart/v1/power/mode", fd, {"mode": "eco"}, s.valid(600))
        s.press("systems", r[1]["data"]["id"])
        mode = s.module("power")["mode"]
        vital = code_of(s.call("POST", "/heart/v1/power/loads/heaters/shed", fd, {}, s.valid(600)))
        r1 = s.call("POST", "/heart/v1/power/loads/mastcam/shed", fd, {}, s.valid(600))
        s.press("planner", r1[1]["data"]["id"])
        shed = next(x for x in s.module("power")["loads"] if x["id"] == "mastcam")["shed"]
        check("a power mode and a load are physical writes: 400 without Heart-Valid-Until; with it, a second person "
              "approves; the heaters and radio are never shed (409)",
              r0 == (400, "invalid-request") and r[0] == 202 and r[1]["data"]["risk"] == "write" and mode == "eco"
              and vital == (409, "conflict") and shed is True, (r0, mode, vital, shed))
        s.drop("battery.at", "19")
        surv = poll(lambda: s.alert_open("power.survival") and s.alert_open("system.main-function-lost"), 15)
        frozen = [f["reason"] for f in s.module("recorder")["frozen"]]
        status = s.get("/heart/v1/pulse")["data"]["status"]
        s.drop("battery.at", "40")
        back = poll(lambda: not s.alert_open("power.survival") and not s.alert_open("system.main-function-lost"), 15)
        check("P4-RECORDER-FREEZE: below 20 % the flight software enters survival mode by itself: power.survival and "
              "the critical system.main-function-lost are raised (status failing), and the black box freezes itself "
              "on the critical alert; at 40 % it leaves survival mode and both resolve",
              surv and "critical alert system.main-function-lost" in frozen and status == "failing" and back, (frozen, status))
        f = s.call("POST", "/heart/v1/recorder/freeze", pl, {"reason": "A look at the last hour"})
        rec = s.module("recorder")
        e_pl = s.call("GET", "/heart/v1/recorder/export", pl)
        e_none = code_of(s.call("GET", "/heart/v1/recorder/export"))
        erase = s.call("DELETE", "/heart/v1/recorder", owner)[0]
        check("P4-RECORDER-FREEZE: a person freezes the black box with no approval; a frozen stretch is exported through "
              "the Valve with a key (internal), never without one (403), and nothing erases it",
              f[0] == 200 and rec["frozen"][-1]["reason"] == "A look at the last hour" and e_pl[0] == 200
              and e_pl[1]["export"]["samples"] and e_none == (403, "insufficient-clearance") and erase == 403
              and len(s.module("recorder")["frozen"]) == len(rec["frozen"]), (f[0], e_pl[0], e_none, erase))
        bad = invalid(s.msgs)
        check(f"every served message is valid ({len(s.msgs)} messages)", not bad, bad[:3])
    finally:
        s.stop()


# ------------------------------------------------------------------------------------------------ Part 2

class DayWatch(threading.Thread):
    """Reads the staged day's HEART API and the owner's page every 10 s while the day runs."""

    def __init__(self, s, dev, cookie):
        super().__init__(daemon=True)
        self.s, self.dev, self.cookie, self.halt = s, dev, cookie, threading.Event()
        self.invalid, self.leaks, self.pages, self.acts, self.missions, self.kinds = [], [], [], {}, {}, set()

    def run(self):
        s, key = self.s, self.s.keys["owner"]
        while not self.halt.is_set() and s.proc.poll() is None:
            try:
                s.msgs = []
                for p in ("/.well-known/heart-card.json", "/heart/v1/pulse", "/heart/v1/authority",
                          "/heart/v1/tending/autonomy", "/heart/v1/safety", "/heart/v1/arrhythmias",
                          "/heart/v1/properties", "/heart/v1/missions") + tuple(f"/heart/v1/{m}" for m in MODULES):
                    s.get(p, key)
                s.get("/heart/v1/rhythm", key)
                s.get("/heart/v1/actions", key)
                full = list(s.msgs)
                s.msgs = []
                for p in ("/heart/v1/pulse", "/heart/v1/authority", "/heart/v1/tending/autonomy", "/heart/v1/safety",
                          "/heart/v1/arrhythmias", "/heart/v1/properties", "/heart/v1/missions") \
                        + tuple(f"/heart/v1/{m}" for m in MODULES):
                    s.get(p)
                public = list(s.msgs)
                card = s.get("/.well-known/heart-card.json")
            except OSError:
                break
            self.invalid += invalid(full + public)
            for e in full:
                if e["type"] == "heart.action":
                    self.acts[e["data"]["id"]] = e["data"]
                if e["type"] == "heart.mission":
                    self.missions[e["data"]["id"]] = e["data"]
            leaks = [e["type"] for e in public + [card] if e["heartprivacy"] != "public"]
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
            if "capabilities" in card["data"] or "authority" in card["data"]:
                leaks.append("card capabilities or authority")
            self.leaks += leaks
            for e in public:
                if e["type"] == "heart.authority":
                    self.kinds.add((e["data"].get("holder") or {}).get("kind"))
            minute = (s.now() - s.w0) / 60
            self.pages.append((minute, e2e.http("GET", f"/device/{self.dev}", cookie=self.cookie)[2]))
            self.halt.wait(10)


def minute_of(text, pattern):
    """The rover minute of the first log line matching pattern (lines carry T+hh:mm; a line without one takes the
    last one before it), or None."""
    last = None
    for line in text.splitlines():
        m = re.search(r"T\+(\d\d):(\d\d)", line)
        if m:
            last = int(m[1]) * 60 + int(m[2])
        if re.search(pattern, line):
            return last
    return None


def day_checks(day, watch, text):
    s, key = day, day.keys["owner"]
    w = watch
    check("every served message of the staged day is valid against the official schemas (card, pulse, authority, "
          "control, safety, missions, alerts, properties, rhythm, actions, the seven machine modules)",
          not w.invalid and w.missions and w.acts, w.invalid[:3])
    check("public views carry only public data: the authority view says only whether control is held, by which kind "
          "and whether by lease; the safety view only whether the rover is stopped; a mission only its status; each "
          "machine module only its public fields", not w.leaks and {"autonomy", "remote"} <= w.kinds,
          f"{sorted(set(w.leaks))} {w.kinds}")
    acts = w.acts
    check("the staged late command: a drive the planner set valid for 15 minutes arrives after the 20-minute light "
          "delay and is refused, 409 expired; nothing moves",
          re.search(r"rover: T\+00:2\d rover\.drive to rock-1 \(valid 15 min\) from flight-director arrives -> 409 expired", text)
          and not any(a.get("capability") == "rover.drive" and a["arguments"] == {"to": "rock-1"} and "missionId" not in a
                      for a in acts.values()), text[:3000])
    view = [a for a in acts.values() if a.get("capability") == "rover.drive" and a["arguments"] == {"to": "outcrop-view"}]
    check("a drive sent valid for 40 minutes arrives in time, waits for a second person (the planner's approval sent "
          "right behind it), and runs under the flight director's remote control, claimed with the systems "
          "engineer's approval",
          view and view[0]["status"] == "succeeded" and view[0]["decision"]["by"] == "planner"
          and stages(view[0]) == ["accepted", "started", "completed"]
          and "claimed by flight-director (remote, 3600 s lease)" in text, view[:1])
    ms = list(w.missions.values())
    tl = next((m for m in ms if m["title"].startswith("Sol 1013")), {})
    up = acts.get(tl.get("actionId"), {})
    steps = {x["id"]: x["status"] for x in tl.get("steps", [])}
    los = minute_of(text, r"LOSS OF SIGNAL")
    done = {sid: minute_of(text, rf"step {sid} done") for sid in ("drive-out", "arm-out", "sample", "arm-in")}
    check("P6-MISSION-ONE in the day: the planner uploads the timeline (every step has an at time and validForSec at "
          "most 3600), the flight director approves it once, the twin predicts it, the remote lease is released and "
          "the timeline starts as the autonomy holder",
          up.get("risk") == "destructive" and up.get("decision", {}).get("by") == "flight-director"
          and up.get("initiator", {}).get("id") == "planner" and "simulatedAt" in tl
          and all("at" in x and x["validForSec"] <= 3600 for x in tl.get("steps", []))
          and "the twin predicts every step: drive-out ok" in text and "STARTED by flight-director" in text, (tl, up))
    check("the timeline runs with no contact: at loss of signal it goes on (autonomy onLinkLoss continue-mission), and "
          "the arm, the sample and the stow are done while no station sees the rover",
          los and "goes on, as approved (autonomy onLinkLoss continue-mission)" in text
          and all(done[x] and done[x] > los for x in ("arm-out", "sample", "arm-in"))
          and [steps.get(x) for x in ("drive-out", "arm-out", "sample", "arm-in")] == ["done"] * 4, (los, done, steps))
    stall, safe = minute_of(text, r"wheel motor draws 3\.8 A"), minute_of(text, r"SAFE MODE")
    pass2 = 200
    hub = [(m, p) for m, p in w.pages]
    first_seen = next((m for m, p in hub if "actuators.stalled" in p), None)
    frozen = [e["summary"] for e in s.events("system.recorder.frozen")] if s.proc.poll() is None else []
    check("the wheel fault: the motor controller cuts the stalled wheel during the drive back (no contact), the step "
          "fails, onFailure safe-mode puts the rover in safe mode (power kept on), the mission ends failed, and the "
          "black box freezes on the critical alert",
          stall and safe and stall < pass2 and steps.get("drive-back") == "failed" and steps.get("comm") == "waiting"
          and tl.get("status") == "failed" and "critical alert system.main-function-lost" in text
          and "black box is frozen (freeze-2, critical alert system.main-function-lost)" in text
          and "radio kept on (stop category 2)" in text, (stall, safe, steps, frozen))
    check("the next contact pass reports it: HEART Hub hears nothing of the fault before pass 2 begins and its report "
          "crosses the light delay, then shows actuators.stalled, system.mission-failed and system.main-function-lost",
          first_seen is not None and first_seen >= pass2 + 20
          and any(all(c in p for c in ("actuators.stalled", "system.mission-failed", "system.main-function-lost"))
                  for _, p in hub), (first_seen, [m for m, _ in hub][:40]))
    rstep = next((x for x in tl.get("steps", []) if x["id"] == "radio-b"), {})
    radio = acts.get(rstep.get("actionId"), {})
    fired = minute_of(text, r"FIRED\s+T\+\S+ pre-approved step radio-b")
    check("P6-MISSION-PREAPPROVED in the day: the switch to radio B (postRedundancyUnitOp, hazardous) is a "
          "pre-approved step of the timeline (POST /heart/v1/redundancy/radio-b/switch-to, with at, validForSec and "
          "preconditions); the twin's simulation gives it its step Action; the flight director and the systems "
          "engineer, not the planner who uploaded it, approve its digest with proof of presence sent up across the "
          "light delay; nothing is armed; at T+02:41, with no station seeing the rover, the mission fires it once: "
          "radio B is prime, connectivity.link-unstable resolves, system.redundancy-switched says the radio has no "
          "healthy spare, and the black box freezes",
          radio.get("status") == "succeeded" and radio.get("step") == "radio-b" and radio.get("missionId") == tl.get("id")
          and rstep.get("preapproved") is True and rstep.get("status") == "done" and rstep.get("preconditions")
          and [x["by"] for x in radio.get("approvals", [])] == ["flight-director", "systems"]
          and radio.get("initiator", {}).get("id") == "planner" and stages(radio) == ["accepted", "started", "completed"]
          and fired is not None and los is not None and los < fired == 161 < pass2 and text.count("HEART FIRED") == 1
          and "ARMED" not in text and "radio-b is now the prime x-band-radio" in text
          and "resolved   connectivity.link-unstable" in text and "system.redundancy-switched" in text
          and "black box is frozen (freeze-1, pre-approved step radio-b fired)" in text, (rstep, radio, fired))
    home = [a for a in acts.values() if a.get("capability") == "rover.drive" and a["arguments"] == {"to": "camp"}
            and "missionId" not in a]
    lost = minute_of(text, r"remote control lease ran out without a renewal: the flight software was asked to hold")
    check("in pass 2 the flight director takes remote control again, the flight software leaves safe mode, and the "
          "rover drives home; the 30-minute lease runs out after the pass ends, into hold, with "
          "connectivity.control-lost, and pass 3 reports it",
          home and home[0]["status"] == "succeeded" and "Safe mode left" in text and lost and lost >= 270
          and "pass 3: the rover reports that the flight director's remote lease ran out" in text
          and any("connectivity.control-lost" in p for m, p in hub if m >= 300), (lost, home[:1]))
    check("the black box export goes down through the Valve to the owner only",
          "the black box export (freeze-2, frozen on critical alert system.main-function-lost" in text, "")
    wrong = [(a.get("capability") or a.get("operation"), a["status"], stages(a)) for a in acts.values()
             if (a["status"] == "succeeded" and stages(a) != ["accepted", "started", "completed"])
             or (a["status"] in ("failed", "expired", "refused") and stages(a)[-1:] != ["failed"])
             or (a["status"] in ("awaiting-approval", "denied") and stages(a))]
    check(f"P4-ACTION-STAGES in the day: every Action records its stages ({len(acts)} Actions)", acts and not wrong,
          wrong[:4])
    pages = [p for _, p in w.pages]
    shown = set(re.findall(r"(?:system|sensors|power|actuators|connectivity)\.[a-z-]+", " ".join(pages)))
    missing = [c for c in DAY_CODES if c not in shown]
    check("every staged fault shows on the owner's page with its fault code", not missing, f"missing {missing}")
    found = [x for x in NEVER_ON_SITE if any(x in p for p in pages)]
    check("nothing private or internal reaches the site: no holder, place, timeline, unit, power figure or black box",
          not found and len(pages) > 10, f"found {found}")


def main():
    work = pathlib.Path(tempfile.mkdtemp(prefix="heart-rover-"))
    ok = False
    try:
        site = spawn(["node", str(ROOT / "heart-monitor/test/serve.mjs"), str(SITE_PORT)], ROOT)

        def site_up():
            try:
                return e2e.http("GET", "/monitor")[0] == 200
            except OSError:
                return False
        e2e.until(site_up, 20, "the monitor site")
        profile_tests(work)
        day = Sim(work / "day", DAY_PORT, "--speed", "60", "--seed", "7", duration=RUN_SEC, monitor=e2e.SITE)
        text = day.text
        m = e2e.until(lambda: re.search(r"register\?id=([0-9a-f]{16})\n\s+3\. Enter the claim code\s+([0-9A-Z-]{23})",
                                        text()), 20, "the claim code on the console")
        cookie = e2e.login("owner@example.com")
        st = e2e.http("POST", "/register", {"id": m.group(1), "code": m.group(2).lower(), "name": "Rover demo"},
                      cookie=cookie)[0]
        check("the owner registers the rover with its claim code", st in (200, 303), f"status {st}")
        watch = DayWatch(day, m.group(1), cookie)
        watch.start()
        for part in (authority_tests, hazard_tests, mission_tests, preapproved_tests, machine_tests):
            try:
                part(work)
            except Exception as e:  # noqa: BLE001  one part's crash is a failure, and the others still run
                check(f"{part.__name__} ran to the end", False, repr(e))
        end = time.time() + RUN_SEC + 30
        while day.proc.poll() is None and time.time() < end:
            if day.now() - day.w0 >= 60 * 343:          # pass 3 is reported: the day is done
                break
            time.sleep(2)
        watch.halt.set()
        watch.join(timeout=30)
        day_checks(day, watch, text())
        public_page = e2e.http("GET", f"/device/{m.group(1)}")[0]
        check("the device page is private until shared", public_page in (403, 404), f"status {public_page}")
        ok = results and all(results)
    finally:
        cleanup()
        print(f"\n{sum(results)}/{len(results)} passed" + ("" if ok else f"  (logs kept: {work})"))
        if ok:
            shutil.rmtree(work, ignore_errors=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
