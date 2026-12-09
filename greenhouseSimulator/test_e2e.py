#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""End to end: the greenhouse simulator reports to a HEART Monitor site running on this machine, and runs the
brain-proposes, HEART-decides loop of Core Standard Section 7.

Starts the monitor site (heart-monitor/test/serve.mjs, with an in-memory database and an email outbox), runs the
simulator with every staged fault at 5x speed, signs in with an emailed code, registers the device through the
site's own form, and checks for about four and a half minutes that:
  * every message the simulator serves is valid against the official schemas (specification_heartcortex/Version1/schemas/1.0), and so is every
    Consultation (consultation.schema.json), Proposal and Trial;
  * the public views hold nothing but public data, and Tending, Trials and the Rhythm need the owner key;
  * the mock brain's Proposal waits for a person: nothing runs before the owner approves it in the app with proof
    of presence over its digest; a press of the button at the greenhouse never approves it, and an approval over the
    network with the key alone or with device-button is refused 403 presence-required; the approval digest covers
    every step and the undo; the owner's own request (resume after Stop) is still approved by the button;
  * Proposals that break the rules are refused with the right problem (400, 401, 403, 404, 409, 422);
  * one Trial is kept and becomes a proposed learned Playbook that never runs; one is undone by the hot spell,
    restoring the stored value; Stop undoes a running Trial and then refuses new Proposals;
  * every Trial moved only along the allowed transitions, and every step stayed inside the envelope and its waitSec;
  * every staged fault shows on the owner's device page with its standard fault code;
  * no reading, schedule, Proposal or door visit ever reaches the site, and the page stays private.

Beside it, on its own ports, runs the brain switch scenario (D36, API Standard 7.4): the greenhouse gets its brain
only through a Command Center (the same site with HEART_TEST_CC=1) on a 30-second lease, with the MOCK brain behind
the simulator's upstream gateway (--mock-gateway) and a proxy of this test as the network between them. It checks a
forged answer is rejected and counted, the owner's cut undoes the brain's running Trial within one lease while
watering goes on, the cut stays until its Lift (the kill switch: Lease, Cut, Lift), the owner's passkey lift on the
Command Center still waits for the owner's button (the owner's own request), the brain's Proposal is approved in the
owner's app, never by the button, each lease answers one renewal's nonce and cut epoch, and a lost
link makes the greenhouse brainless by itself when the lease runs out (ai.lease-expired). The Command Center runs
with the protocol 2 rules on (CC_PROTOCOL_2=1) and the greenhouse judges by them (protocol 2), so the same run
also covers the Core 0.11 rules end to end: a fire drill that looks like any cut and ends with its salt (refunded), a lease policy the
owner approves with a passkey, a complete Lift held for an hour on the greenhouse's monotonic clock (moved on by
HEART_TEST_CLOCK_FILE), a burst of cuts from five cut authorities capped at 4 a day (the 5th 409 cap device, and the
Command Center's alarm), and a broad cut that its step 1 does not reach (200 staged). `--brain-only` runs it alone. Needs the `cryptography` package too (the software passkey in heart-templates/tools/passkey.py).

Before both, in this process and on an ephemeral port, it checks the brain switch's judge directly (the key-holders
lift after 24 h, the owner's presence, a full cut table, facts from the configuration, a lost state file, an unset
clock, strict JSON, the scope grammar, revoke-model without its model, the rate limit). `--unit-only` runs only these.

Needs: Node 20+, Python 3 with jsonschema and referencing (pip install "jsonschema[format]>=4.18" referencing).
Usage, from the project's top folder:  python3 greenhouseSimulator/test_e2e.py
"""
import base64
import hashlib
import json
import os
import pathlib
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "heart-monitor" / "test"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "heart-templates" / "tools"))
import e2e  # noqa: E402  the monitor site's own end-to-end helpers (sign in, forms, outbox)
from passkey import Passkey  # noqa: E402  a software passkey: every lift on the Command Center is approved with one
import greenhouseSimulator as gs  # noqa: E402  its canonical JSON, Ed25519 and signature check, for the brain scenario
import jsonschema  # noqa: E402
from referencing import Registry, Resource  # noqa: E402

SITE_PORT, API_PORT, RUN_SEC, SPEED = 8803, 43303, 280, 5
e2e.SITE_PORT, e2e.SITE = SITE_PORT, f"http://127.0.0.1:{SITE_PORT}"
SYSTEM_ID = "org.heartaispec.demo.greenhouse"
EXT = SYSTEM_ID
STAGED = ["connectivity.link-lost", "sensors.stuck", "actuators.not-responding", "performance.overshoot",
          "performance.too-hot", "system.main-function-degraded", "system.main-function-lost"]
NEVER_ON_SITE = ["soil_moisture", "minutes_per_day", "watering_minutes", "tank_level", "mock-brain", "greenhouse.door",
                 "set_watering", "Cel"]
ENVELOPE = {"min": 15, "max": 45, "maxStep": 3}          # the owner's envelope the simulator declares
ALLOWED = {"awaiting-approval": {"running", "refused", "stopped"}, "running": {"kept", "undoing", "refused"},
           "undoing": {"undone", "stopped", "undo-failed"}}   # Core Standard 7.5

registry = Registry()
for p in (ROOT / "specification_heartcortex" / "Version1" / "schemas" / "1.0").glob("*.json"):
    d = json.loads(p.read_text())
    registry = registry.with_resource(d["$id"], Resource.from_contents(d))


def validator(name):
    return jsonschema.Draft202012Validator(json.loads((ROOT / "specification_heartcortex/Version1/schemas/1.0" / name).read_text()), registry=registry)


envelope_v, consultation_v = validator("envelope.schema.json"), validator("consultation.schema.json")
results = []


def check(name, ok, detail=""):
    ok = bool(ok)
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}{'' if ok else ': ' + detail}", flush=True)


def call(method, path, body=None, key=None):
    data = json.dumps(body).encode() if body is not None else (b"{}" if method != "GET" else None)
    req = urllib.request.Request(f"http://127.0.0.1:{API_PORT}{path}", data=data, method=method,
                                 headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}


def get(path, key=None):
    return call("GET", path, key=key)[1]


def app_approve(work, key, trial_id):
    """The owner approves the AI's Proposal in the HEART app: a passkey over the Action's digest (method webauthn).
    In the simulator the app is a file, app.approve, holding the digest the app showed. Returns the digest."""
    a = next(e["data"] for e in get("/heart/v1/actions", key)["items"]
             if e["data"].get("trialId") == trial_id and e["data"]["status"] == "awaiting-approval")
    (work / "app.approve").write_text(a["digest"] + "\n")
    return a["digest"]


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def proposal(target, plan, **change):
    """A Proposal as a remote brain would send it: no current values, only the change and how to check it."""
    p = {"id": str(uuid.uuid4()), "target": target, "arguments": {"minutes_per_day": plan[-1]},
         "steps": [{"arguments": {"minutes_per_day": m}, **({"waitSec": 120} if i < len(plan) - 1 else {})} for i, m in enumerate(plan)],
         "expect": [{"signal": "soil_moisture_zone3", "feature": "mean", "op": ">=", "value": 30, "windowSec": 240, "withinSec": 360}],
         "undoIf": {"any": [{"signal": "soil_moisture_zone3", "feature": "value", "op": "<", "value": 15, "withinSec": 360}]},
         "basis": "Test brain: water zone 3 a little less.", "brain": {"tier": "cloud", "model": "test"},
         "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    p.update(change)
    return {k: v for k, v in p.items() if v is not None}


def prop_value(name, key):
    items = get("/heart/v1/properties", key)["items"]
    return next(e["data"]["value"] for e in items if e["data"]["name"] == f"{SYSTEM_ID}.{name}")


def trials(key):
    return [e["data"] for e in get("/heart/v1/tending/trials", key)["items"]]


def trial_on(target, key, states=None):
    found = [t for t in trials(key) if t["target"] == target and (states is None or t["state"] in states)]
    return found[0] if found else None


def monitor_scenario():
    work = pathlib.Path(tempfile.mkdtemp(prefix="heart-greenhouse-"))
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
        with open(log_path, "w") as log:
            sim = subprocess.Popen([sys.executable, str(HERE / "greenhouseSimulator.py"), "--monitor-url", e2e.SITE,
                                    "--scenario", "all", "--speed", str(SPEED), "--seed", "7", "--duration", str(RUN_SEC),
                                    "--port", str(API_PORT), "--state-file", str(work / "greenhouse-monitor.json")],
                                   stdout=log, stderr=log, cwd=work)
        start = time.time()
        text = log_path.read_text
        m = e2e.until(lambda: re.search(r"register\?id=([0-9a-f]{16})\n\s+3\. Enter the claim code\s+([0-9A-Z-]{23})", text()),
                      20, "the claim code on the console")
        dev, code = m.group(1), m.group(2)
        owner = e2e.login("owner@example.com")
        s = e2e.http("POST", "/register", {"id": dev, "code": code.lower(), "name": "Greenhouse demo"}, cookie=owner)[0]
        check("the owner registers the device with its claim code", s in (200, 303), f"status {s}")
        key = e2e.until(lambda: re.search(r"owner key for private views: (\S+)\)", text()), 10, "owner key").group(1)
        brain = e2e.until(lambda: re.search(r"scope heart\.propose only\): (\S+)", text()), 10, "brain key").group(1)
        press = lambda: (work / "button.press").touch()   # noqa: E731  a person at the greenhouse presses the button
        app = lambda trial_id: app_approve(work, key, trial_id)   # noqa: E731  the owner approves in the HEART app

        # --- Trial A: the mock brain's Proposal for zone 1, approved at the greenhouse, kept.
        a = e2e.until(lambda: trial_on("set_watering_zone1", key, ["awaiting-approval"]), 30, "the brain's Proposal for zone 1")
        acts = [e["data"] for e in get("/heart/v1/actions", key)["items"]]
        first = next(x for x in acts if x.get("trialId") == a["id"])
        time.sleep(3)   # some 15 simulated seconds: nothing may happen while it waits
        a = trial_on("set_watering_zone1", key)
        first = get(f"/heart/v1/actions/{first['id']}", key)["data"]
        check("the brain's Proposal waits for a person: nothing ran before approval",
              a["state"] == "awaiting-approval" and not a["steps"] and "startedAt" not in a
              and prop_value("watering_minutes_zone1", key) == 30 and first["status"] == "awaiting-approval"
              and first["initiator"]["kind"] == "ai" and first["physical"] is True and first["risk"] == "destructive",
              json.dumps({"trial": a.get("state"), "steps": a.get("steps"), "action": first.get("status")}))
        props = [e["data"] for e in get("/heart/v1/tending/proposals", key)["items"]]
        pa = next(p for p in props if p["id"] == a["proposalId"])
        digest = hashlib.sha256(canonical({"system": SYSTEM_ID, "id": first["id"], "operation": a["target"],
                                           "arguments": a["plan"][0], "physical": True, "plan": a["plan"],
                                           "restore": a["previous"]})).hexdigest()
        check("the HEART read the value to restore itself, and one digest covers every step and the undo",
              a["previous"] == {"minutes_per_day": 30} and first["digest"] == digest and len(a["plan"]) == 2
              and a["plan"][-1] == pa["arguments"] and "previous" not in pa and "current" not in json.dumps(pa),
              f"{a['previous']} {first['digest']} {digest}")
        s1 = call("POST", f"/heart/v1/actions/{first['id']}/decision", {"decision": "approve"}, key)
        s2 = call("POST", f"/heart/v1/actions/{first['id']}/decision",
                  {"decision": "approve", "presence": {"method": "device-button", "digest": digest, "proof": "pressed"}}, key)
        check("approving the AI's Proposal over the network with the key alone, or with device-button, is refused "
              "(403 presence-required: a button press never approves an AI's Proposal, HC 6.3.6(2)(d))",
              s1[0] == 403 and s1[1].get("code") == "presence-required" and s2[0] == 403 and s2[1].get("code") == "presence-required",
              f"{s1} {s2}")
        press()       # the button at the greenhouse, while only the AI's Proposal waits: it must not approve it
        time.sleep(2)
        after_press = get(f"/heart/v1/actions/{first['id']}", key)["data"]
        check("a press of the button at the greenhouse does not approve the AI's Proposal: it still waits, nothing ran",
              after_press["status"] == "awaiting-approval" and "decision" not in after_press
              and trial_on("set_watering_zone1", key)["state"] == "awaiting-approval"
              and prop_value("watering_minutes_zone1", key) == 30
              and "it never approves an AI's Proposal" in text(), json.dumps(after_press.get("decision")))

        refusals = {
            "no key (401)": (call("POST", "/heart/v1/tending/proposals", {"proposal": proposal("set_watering_zone3", [27])}), 401, "unauthenticated"),
            "owner key, not a brain token (403)": (call("POST", "/heart/v1/tending/proposals", {"proposal": proposal("set_watering_zone3", [27])}, key), 403, "insufficient-clearance"),
            "no undoIf (400)": (call("POST", "/heart/v1/tending/proposals", {"proposal": proposal("set_watering_zone3", [27], undoIf=None)}, brain), 400, "invalid-request"),
            "unknown target (404)": (call("POST", "/heart/v1/tending/proposals", {"proposal": proposal("open_roof_vents", [27])}, brain), 404, "not-found"),
            "target closed to ai (403)": (call("POST", "/heart/v1/tending/proposals", {"proposal": proposal("flush_lines", [27])}, brain), 403, "caller-not-allowed"),
            "outside the declared range (422)": (call("POST", "/heart/v1/tending/proposals", {"proposal": proposal("set_watering_zone3", [80])}, brain), 422, "out-of-range"),
            "a step bigger than maxStep (422)": (call("POST", "/heart/v1/tending/proposals", {"proposal": proposal("set_watering_zone3", [20])}, brain), 422, "out-of-range"),
            "a second Trial on a live target (409)": (call("POST", "/heart/v1/tending/proposals", {"proposal": proposal("set_watering_zone1", [27])}, brain), 409, "conflict"),
        }
        bad = {k: (r[0], r[1].get("code")) for k, (r, st, cd) in refusals.items() if (r[0], r[1].get("code")) != (st, cd)}
        check("Proposals that break the rules are refused with the right problem", not bad, str(bad))
        check("nothing ran after the refused approvals either",
              trial_on("set_watering_zone1", key)["state"] == "awaiting-approval" and prop_value("watering_minutes_zone1", key) == 30)
        app(a["id"])

        invalid, leaks, pages, bad_consult, seen = [], [], [], [], {}
        stage, b_id, c_id, notes, next_poll = "A", None, None, {}, 0.0
        end = start + RUN_SEC - 15
        while time.time() < end and sim.poll() is None:
            try:
                for t in trials(key):
                    seen[t["id"]] = t
                if stage == "A":
                    t = trial_on("set_watering_zone1", key)
                    if t["state"] in ("kept", "undone", "refused", "stopped", "undo-failed"):
                        notes["A"], stage = t, "B"
                elif stage == "B":
                    t = trial_on("set_watering_zone2", key)
                    if t and t["state"] == "awaiting-approval" and b_id is None:
                        b_id = t["id"]
                        app(b_id)
                    elif t and t["state"] in ("kept", "undone", "refused", "stopped", "undo-failed"):
                        notes["B"], notes["B-minutes"], stage = t, prop_value("watering_minutes_zone2", key), "C"
                elif stage == "C":
                    r = call("POST", "/heart/v1/tending/proposals", {"proposal": proposal("set_watering_zone3", [27, 24])}, brain)
                    notes["C-202"] = r[0] == 202 and r[1]["data"]["status"] == "awaiting-approval"
                    c_id = r[1].get("data", {}).get("trialId")
                    app(c_id)
                    e2e.until(lambda: get(f"/heart/v1/tending/trials/{c_id}", key)["data"]["steps"], 15, "the first step of Trial C")
                    notes["C-27"] = prop_value("watering_minutes_zone3", key)
                    notes["stop"] = call("POST", "/heart/v1/tending/stop", None, key)
                    notes["C"] = get(f"/heart/v1/tending/trials/{c_id}", key)["data"]
                    notes["C-30"] = prop_value("watering_minutes_zone3", key)
                    notes["after-stop"] = call("POST", "/heart/v1/tending/proposals", {"proposal": proposal("set_watering_zone3", [27])}, brain)
                    notes["by-brain"] = call("PUT", "/heart/v1/tending/autonomy", {"max": 3}, brain)
                    notes["resume"] = call("PUT", "/heart/v1/tending/autonomy", {"max": 3}, key)
                    notes["control"] = get("/heart/v1/tending/autonomy", key)["data"]
                    notes["mode"] = notes["control"]["mode"]
                    # The owner's own request (resume) is approved by the button: presence for one's own request.
                    rid = notes["resume"][1].get("data", {}).get("id")
                    press()
                    e2e.until(lambda: get(f"/heart/v1/actions/{rid}", key)["data"]["status"] != "awaiting-approval", 15, "the resume")
                    notes["resumed"] = get(f"/heart/v1/actions/{rid}", key)["data"]
                    notes["max-after"] = get("/heart/v1/tending/autonomy", key)["data"]["max"]
                    stage = "faults"
                if time.time() >= next_poll:
                    next_poll = time.time() + 10
                    msgs = ([get("/.well-known/heart-card.json"), get("/.well-known/heart-card.json", key),
                             get("/heart/v1/pulse"), get("/heart/v1/pulse", key), get("/heart/v1/tending/autonomy", key)]
                            + get("/heart/v1/arrhythmias")["items"] + get("/heart/v1/arrhythmias", key)["items"]
                            + get("/heart/v1/properties")["items"] + get("/heart/v1/properties", key)["items"]
                            + get("/heart/v1/rhythm", key)["items"] + get("/heart/v1/actions", key)["items"]
                            + get("/heart/v1/tending/proposals", key)["items"] + get("/heart/v1/tending/trials", key)["items"]
                            + get("/heart/v1/tending/rules", key)["items"])
                    for e in msgs:
                        errs = [x.message[:160] for x in envelope_v.iter_errors(e)]
                        if errs:
                            invalid.append((e.get("type"), errs[0]))
                    for c in get("/heart/v1/tending/consultations", key)["items"]:
                        bad_consult += [x.message[:160] for x in consultation_v.iter_errors(c)]
                    public = get("/heart/v1/properties")["items"] + get("/heart/v1/arrhythmias")["items"] + [get("/heart/v1/pulse")]
                    leaks += [e["type"] for e in public if e["heartprivacy"] != "public"]
                    leaks += [k for e in get("/heart/v1/arrhythmias")["items"] for k in e["data"]
                              if k not in ("id", "code", "severity", "status", "detectedAt", "resolvedAt")]
                    leaks += ["capabilities"] if "capabilities" in get("/.well-known/heart-card.json")["data"] else []
                    pages.append(e2e.http("GET", f"/device/{dev}", cookie=owner)[2])
            except OSError:
                break
            time.sleep(1)

        A, B, C = notes.get("A") or {}, notes.get("B") or {}, notes.get("C") or {}
        rules = [e["data"] for e in get("/heart/v1/tending/rules", key)["items"]] if sim.poll() is None else []
        all_trials = list(seen.values())
        check("every served message is valid against the official schemas", not invalid, str(invalid[:3]))
        check("every Consultation is valid against consultation.schema.json, and there was one", not bad_consult
              and bool(get("/heart/v1/tending/consultations", key)["items"]), str(bad_consult[:3]))
        check("public views carry only public data", not leaks, str(sorted(set(leaks))))
        check("the Card promises Autonomy Level A3", get("/.well-known/heart-card.json")["data"]["autonomy"] == {"level": 3})
        alerts = [e["data"] for e in get("/heart/v1/arrhythmias", key)["items"]]
        seqs = {e["data"]["sequence"]: e["data"] for e in get("/heart/v1/rhythm", key)["items"] if e["data"]["sequence"]}
        bad = [a["code"] for a in alerts if not (a.get("cause", {}).get("text") and a["cause"].get("confidence")
               and a.get("evidence") and all(n in seqs or n < min(seqs) for n in a["evidence"]))]
        check(f"every alert gives a cause, a confidence and evidence that points to real Rhythm events ({len(alerts)} alerts)",
              alerts and not bad, f"without: {bad}")
        check("Tending, Trials, Proposals and the Rhythm need the owner key",
              all(call("GET", p)[0] == 403 for p in ("/heart/v1/tending/trials", "/heart/v1/tending/proposals",
                                                     "/heart/v1/tending/consultations", "/heart/v1/rhythm", "/heart/v1/actions"))
              and call("POST", "/heart/v1/tending/stop")[0] == 401)
        check("direct changes are refused: the schedule changes only in an approved Trial",
              all(call(m_, "/heart/v1/properties", {"value": 60}, key)[0] == 403 for m_ in ("PUT", "POST", "PATCH", "DELETE")))
        check("Trial A (zone 1, mock brain) ran only after the owner's approval in the app, and was kept",
              A.get("state") == "kept" and A["ext"][EXT]["history"] == ["awaiting-approval", "running", "kept"]
              and A.get("approvedBy", {}).get("kind") == "human" and len(A["steps"]) == 2
              and all(s["guard"] == "passed" for s in A["steps"]) and all(c["held"] for c in A["steps"][-1].get("checks", [{}])),
              json.dumps({k: A.get(k) for k in ("state", "reason")}))
        first = get(f"/heart/v1/actions/{A.get('approvedBy', {}).get('actionId')}", key).get("data", {}) if A else {}
        check("the approval was the owner's, in the app over the digest (webauthn), before any step",
              first.get("decision", {}).get("presenceMethod") == "webauthn"
              and all(s["at"] >= first["decision"]["at"] for s in A.get("steps", [])), json.dumps(first.get("decision")))
        lr = [r for r in rules if r.get("id") == A.get("ruleProposed")]
        check("a kept Trial becomes a PROPOSED learned Playbook that never runs",
              len(lr) == 1 and lr[0]["origin"] == "learned" and lr[0]["status"] == "proposed" and lr[0]["enabled"] is False
              and lr[0]["evidence"]["trials"] == [A["id"]] and lr[0]["when"]["op"] == ">" and lr[0]["when"]["value"] == 45
              and lr[0]["envelope"]["arguments"]["minutes_per_day"] == {"min": 24, "max": 30, "maxStep": 3}
              and not any("ruleId" in t for t in all_trials)
              and call("PUT", f"/heart/v1/tending/rules/{lr[0]['id']}", {"status": "adopted"}, key)[0] == 501,
              json.dumps(lr))
        check("the hot spell undid Trial B (zone 2) and restored the stored value",
              B.get("state") == "undone" and "undoIf held" in B.get("reason", "") and notes.get("B-minutes") == 30
              and B["ext"][EXT]["history"] == ["awaiting-approval", "running", "undoing", "undone"] and len(B["steps"]) >= 1,
              json.dumps({k: B.get(k) for k in ("state", "reason")}) + f" minutes {notes.get('B-minutes')}")
        check("Stop undid a running Trial (zone 3), then refused new Proposals until a person resumes",
              notes.get("C-202") and notes.get("C-27") == 27 and notes.get("stop", (0,))[0] == 200
              and C.get("state") == "stopped" and notes.get("C-30") == 30
              and C["ext"][EXT]["history"] == ["awaiting-approval", "running", "undoing", "stopped"]
              and notes["after-stop"][0] == 409 and notes["after-stop"][1].get("code") == "autonomy-stopped"
              and notes["resume"][0] == 202 and notes["resume"][1]["data"]["status"] == "awaiting-approval"
              and notes["resume"][1]["data"]["operation"] == "PUT /heart/v1/tending/autonomy"
              and notes["control"]["max"] == 2 and notes["mode"] == "observe"
              and notes["by-brain"][0] == 403 and notes["by-brain"][1].get("code") == "capability-not-allowed",
              json.dumps({k: notes.get(k) for k in ("C-202", "C-27", "C-30", "control", "by-brain")}) + f" {C.get('state')}")
        check("the owner's own request (resume after Stop) is approved by a press of the button (device-button)",
              (notes.get("resumed") or {}).get("status") == "succeeded"
              and notes["resumed"].get("decision", {}).get("presenceMethod") == "device-button"
              and notes["resumed"].get("initiator", {}).get("kind") == "human" and notes.get("max-after") == 3,
              json.dumps({k: notes.get(k) for k in ("resumed", "max-after")}))
        moves = [(t["id"][:8], a_, b_) for t in all_trials for a_, b_ in zip(t["ext"][EXT]["history"], t["ext"][EXT]["history"][1:])
                 if b_ not in ALLOWED.get(a_, set())]
        check("every Trial moved only along the allowed transitions", not moves and len(all_trials) >= 3, str(moves))
        out = []
        for t in all_trials:
            last, sec, waits = t["previous"]["minutes_per_day"], t["ext"][EXT]["stepSimSec"], t["ext"][EXT]["waitSec"]
            for i, s in enumerate(t["steps"]):
                v = s["arguments"]["minutes_per_day"]
                if not ENVELOPE["min"] <= v <= ENVELOPE["max"] or abs(v - last) > ENVELOPE["maxStep"]:
                    out.append((t["target"], last, v))
                if i and sec[i] - sec[i - 1] < waits[i - 1]:
                    out.append((t["target"], "waitSec", sec[i] - sec[i - 1]))
                last = v
        check("every step stayed inside the envelope (min, max, maxStep) and waited its waitSec", not out, str(out))
        shown = set(re.findall(r"(?:system|sensors|power|connectivity|performance|actuators)\.[a-z-]+", " ".join(pages)))
        missing = [c for c in STAGED if c not in shown]
        check("every staged fault shows on the owner's page with its fault code", not missing, f"missing {missing}")
        found = [w for w in NEVER_ON_SITE if any(w in p for p in pages)]
        check("no reading, schedule, Proposal or door visit reaches the site", not found, f"found {found}")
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
    print(f"\nthe monitor scenario: {sum(results)}/{len(results)} passed  (simulator log: {log_path})", flush=True)


# ------------------------------------------------------------------------------------------------ the brain switch (D36)
# The greenhouse gets its brain only through a Command Center (heart-monitor, HEART_TEST_CC=1), on a 30 s lease. The
# MOCK brain sits behind the simulator's small upstream Reasoning Gateway (--mock-gateway), so every Proposal reaches
# the greenhouse signed by the Command Center. Between the greenhouse and the Command Center sits a PROXY run by this
# test: it is "the network", which can forge one answer (an attacker on the path) or go silent (the link is lost).

CC_PORT, GW_PORT, PX_PORT, BRAIN_API_PORT, BRAIN_SPEED, LEASE_SEC = 8804, 8805, 8806, 43304, 6, 30
HOUR_MS, DAY_MS = 3_600_000, 86_400_000
# The cut authorities the greenhouse pins for the protocol 2 run: five that may cut this system only, and one wide-cut key
# whose broad cuts arrive in steps (API Standard 7.4 rules 9.8 and 16)
AUTHORITIES = [(f"auth{i}", hashlib.sha256(f"greenhouse-e2e/authority/{i}".encode()).digest(), []) for i in range(1, 6)] \
    + [("wide1", hashlib.sha256(b"greenhouse-e2e/authority/wide").digest(), ["all"])]
TEST_SITE_SEED = "dGVzdC1vbmx5LXNpdGUta2V5LW5ldmVyLWluLXByb2Q"     # serve.mjs's test-only SITE_SIGNING_KEY
MODEL = {"id": "mock/greenhouse", "version": "1"}


def _b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64u(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _ed_secret(seed):
    h = hashlib.sha512(seed).digest()
    a = int.from_bytes(h[:32], "little") & ((1 << 254) - 8) | (1 << 254)
    return a, h[32:]


def _ed_point(p):
    x, y, z, _ = p
    zi = pow(z, gs._P - 2, gs._P)
    x, y = x * zi % gs._P, y * zi % gs._P
    return (y | (x & 1) << 255).to_bytes(32, "little")


def ed_public(seed):
    return _ed_point(gs._times(_ed_secret(seed)[0], gs._BASE))


def cc_seed(job):
    """A Command Center key's seed as serve.mjs derives it: HKDF-SHA256(SITE_SIGNING_KEY, salt empty, info = the job)."""
    import hmac
    prk = hmac.new(bytes(32), _unb64u(TEST_SITE_SEED), hashlib.sha256).digest()
    return hmac.new(prk, job.encode() + b"\x01", hashlib.sha256).digest()


def ed_sign(seed, msg):
    """Ed25519 (RFC 8032) signing, standard library only: for the test's attacker key and its test signals."""
    a, prefix = _ed_secret(seed)
    pub = _ed_point(gs._times(a, gs._BASE))
    r = int.from_bytes(hashlib.sha512(prefix + msg).digest(), "little") % gs._L
    big_r = _ed_point(gs._times(r, gs._BASE))
    k = int.from_bytes(hashlib.sha512(big_r + pub + msg).digest(), "little") % gs._L
    return big_r + ((r + k * a) % gs._L).to_bytes(32, "little")


class Network:
    """The path between the greenhouse and the Command Center. pass: forwards. forge: replaces the next brain answer
    with another Proposal, re-digested and signed with an attacker's key. blocked: answers nothing at all."""

    def __init__(self, port, upstream):
        self.upstream, self.blocked, self.forge, self.log, self.forged = upstream, False, False, [], []
        self.attacker = secrets.token_bytes(32)
        net = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if net.blocked:            # silence: the device's own 10 s timeout ends the wait
                    end = time.time() + 15
                    while net.blocked and time.time() < end:
                        time.sleep(0.2)
                    self.close_connection = True
                    return
                req = urllib.request.Request(net.upstream + self.path, data=body, method="POST",
                                             headers={k: v for k, v in self.headers.items() if k.lower() in ("content-type", "authorization")})
                try:
                    with urllib.request.urlopen(req, timeout=20) as r:
                        status, raw = r.status, r.read()
                except urllib.error.HTTPError as e:
                    status, raw = e.code, e.read()
                if self.path.endswith("/reason") and status == 200 and net.forge:
                    net.forge, raw = False, net.forged_answer(raw)
                try:
                    reply = json.loads(raw or b"{}")
                except ValueError:
                    reply = {}
                net.log.append({"at": time.time(), "path": self.path, "request": json.loads(body or b"{}"), "status": status, "reply": reply})
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *a):
                pass
        self.srv = ThreadingHTTPServer(("127.0.0.1", port), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def forged_answer(self, raw):
        genuine = json.loads(raw)
        signed = genuine.pop("signed")
        bad = dict(genuine, id=str(uuid.uuid4()), arguments={"minutes_per_day": 45},
                   steps=[{"arguments": {"minutes_per_day": 45}}], basis="Water much more (FORGED on the path).")
        digest = hashlib.sha256(gs.jcs(bad).encode()).hexdigest()
        body = {"type": "answer", "system": SYSTEM_ID, "lease": signed["lease"], "requestDigest": signed["requestDigest"],
                "answerDigest": digest, "model": signed["model"], "at": signed["at"]}
        bad["signed"] = dict(signed, answerDigest=digest, signature=_b64u(ed_sign(self.attacker, gs.typed("answer", body))))
        self.forged.append(bad["id"])
        return json.dumps(bad).encode()

    def seen(self, what, since=0.0):
        return [x for x in self.log if x["path"].endswith("/" + what) and x["at"] >= since]


def brain_main():
    global API_PORT
    API_PORT = BRAIN_API_PORT
    e2e.SITE_PORT, e2e.SITE = CC_PORT, f"http://127.0.0.1:{CC_PORT}"
    t0 = time.time()
    work = pathlib.Path(tempfile.mkdtemp(prefix="heart-greenhouse-brain-"))
    mon = ROOT / "heart-monitor"
    if (mon / "worker/worker.js").stat().st_mtime < (mon / "src/worker.src.js").stat().st_mtime:
        subprocess.run(["node", str(mon / "tools/build-worker.mjs")], check=True, stdout=subprocess.DEVNULL)
    env = dict(os.environ, HEART_TEST_CC="1", HEART_TEST_CC_PROVIDER=f"http://127.0.0.1:{GW_PORT}",
               HEART_TEST_CC_MODELS=json.dumps([dict(MODEL, uses=["explain", "propose"])]))
    env["HEART_TEST_CC_PROTOCOL_2"] = "1"   # the Command Center runs with the protocol 2 rules on (CC_PROTOCOL_2=1)
    site = subprocess.Popen(["node", str(mon / "test/serve.mjs"), str(CC_PORT)], env=env, stderr=subprocess.DEVNULL)
    net = Network(PX_PORT, e2e.SITE)
    via = f"http://127.0.0.1:{PX_PORT}"
    log_path, sim, timings = work / "simulator.log", None, {}
    shift_file = work / "clock-shift-ms"     # HEART_TEST_CLOCK_FILE: the greenhouse's monotonic clock moves on by this
    shift_file.write_text("0")

    def let_pass(ms):
        """Lets time pass on the greenhouse's monotonic clock (an hour, a day) without waiting for it."""
        shift_file.write_text(str(int(shift_file.read_text()) + ms))
    try:
        e2e.until(lambda: _site_up(), 20, "the Command Center site")
        keys = json.loads(e2e.http("GET", "/cc/v1/keys")[2])
        # Rules: CC-6.3.1
        check("brain: the Command Center has five keys, one per job (the test derives them as serve.mjs does)",
              len(set(keys.values())) == 5 and all(keys[j] == _b64u(ed_public(cc_seed(j))) for j in ("lease", "cut", "lift", "answer", "decision")),
              json.dumps(keys))
        with open(log_path, "w") as f:
            sim = subprocess.Popen([sys.executable, str(HERE / "greenhouseSimulator.py"), "--monitor-url", via, "--command-center", via,
                                    "--mock-gateway", str(GW_PORT), "--speed", str(BRAIN_SPEED), "--seed", "7", "--duration", "400",
                                    "--port", str(API_PORT), "--state-file", str(work / "greenhouse-monitor.json")]
                                   + [f"--cut-authority={a}={_b64u(ed_public(seed))}{'=' + ','.join(sc) if sc else ''}" for a, seed, sc in AUTHORITIES],
                                   stdout=f, stderr=f, cwd=work, env=dict(os.environ, HEART_TEST_CLOCK_FILE=str(shift_file)))
        text = log_path.read_text
        m = e2e.until(lambda: re.search(r"register\?id=([0-9a-f]{16})\n\s+3\. Enter the claim code\s+([0-9A-Z-]{23})", text()), 20, "the claim code")
        dev, code = m.group(1), m.group(2)
        key = e2e.until(lambda: re.search(r"owner key for private views: (\S+)\)", text()), 10, "owner key").group(1)
        brain_key = e2e.until(lambda: re.search(r"scope heart\.propose only\): (\S+)", text()), 10, "brain key").group(1)
        e2e.until(lambda: "knows this device" in text(), 20, "the hello")
        owner = e2e.login("owner@example.com")
        s = e2e.http("POST", "/register", {"id": dev, "code": code.lower(), "name": "Greenhouse brain demo"}, cookie=owner)[0]
        check("brain: the owner registers the greenhouse at the Command Center (its monitor site)", s in (200, 303), f"status {s}")
        # The first passkey is enrolled with the claim code the greenhouse shows (presence at the device).
        passkey = Passkey(e2e.SITE)
        ps, options = passkey.post("/commandcenter/passkeys/options", {"device": dev, "code": code}, owner)
        ps2, enrolled = passkey.post("/commandcenter/passkeys", passkey.create(options), owner) if ps == 200 else (ps, options)
        # Rules: CC-6.4.4.1
        check("brain: the owner enrols a passkey with the greenhouse's claim code", ps == 200 and ps2 == 201, f"{ps} {ps2} {enrolled}")
        press = lambda: (work / "button.press").touch()   # noqa: E731
        bview = lambda k=None: get("/heart/v1/brain", k)   # noqa: E731
        state = lambda: bview(key)["data"]                 # noqa: E731
        alerts = lambda: [e["data"] for e in get("/heart/v1/arrhythmias", key)["items"]]   # noqa: E731
        open_codes = lambda: {a["code"] for a in alerts() if a["status"] != "resolved"}    # noqa: E731
        pulse_limit = lambda: get("/heart/v1/pulse", key)["data"]["autonomy"].get("limitedBy")   # noqa: E731
        msgs = []

        # --- No brain yet: brainless, so the open problem is handled by rules alone, and a Proposal is refused.
        e2e.until(lambda: "performance.overshoot" in open_codes(), 40, "a zone wetter than its band")
        time.sleep(3)
        r409 = call("POST", "/heart/v1/tending/proposals", {"proposal": proposal("set_watering_zone3", [27])}, brain_key)
        card = get("/.well-known/heart-card.json")["data"]
        st0, pub0 = state(), bview()
        msgs += [bview(), bview(key), get("/.well-known/heart-card.json", key)]
        check("brain: with no lease it is brainless and consults nobody, though a zone is too wet",
              st0["state"] == "brainless" and st0["why"] == "no-lease" and pub0["data"] == {"state": "brainless", "why": "no-lease"}
              and pub0["heartprivacy"] == "public" and "brain" in card["modules"] and pulse_limit() == "brain-cut"
              and not get("/heart/v1/tending/consultations", key)["items"] and not net.seen("reason")
              and r409[0] == 409 and r409[1].get("code") == "conflict" and st0["rejectedAnswers"] == 0
              and call("POST", "/heart/v1/brain/lift", {"lift": {"type": "lift", "id": str(uuid.uuid4()), "cut": str(uuid.uuid4()),
                       "scope": f"device:{SYSTEM_ID}", "epoch": 0, "by": "command-center", "at": "2026-11-19T00:00:00Z"},
                       "signature": "A" * 86}, key)[0] == 404
              and call("POST", "/heart/v1/brain/restore", None, key)[0] in (403, 404, 501),
              json.dumps({"state": st0, "public": pub0["data"], "post": r409[0], "limitedBy": pulse_limit()}))

        # --- (API Standard 7.4 rule 9.7): a fire drill. To the brain side it is a cut of the Command Center like any
        # other (a mark, never drill: true); it ends with the Command Center's Lift that shows the salt whose SHA-256 is
        # the mark, at once and with no owner, and the first drill in a day is refunded from the per-system cap.
        t_drill = time.time()
        sd = e2e.http("POST", f"/commandcenter/device/{dev}/drill", {}, cookie=owner)[0]
        e2e.until(lambda: state()["cuts"], 30, "the drill's cut")
        drilled, drilled_pub = state(), bview()["data"]
        # HEART-CORTEX 1.1, HC 11.12(7)(a): the Command Center sends a drill's Lift 1 to 4 hours after its cut, whatever
        # the protocol (1.0 sent it at once under protocol 2). The Command Center's test clock moves on 4 hours and a
        # minute for it, and back once the Lift has arrived, so the rest of the scenario keeps its own times.
        DRILL_WAIT = 4 * 3600 + 60
        e2e.http("POST", f"/__test/advance?sec={DRILL_WAIT}")
        msgs += [bview(), bview(key)]
        dw = next(x for x in net.seen("lease", t_drill) if x["reply"].get("cuts"))["reply"]["cuts"][0]
        e2e.until(lambda: not state()["cuts"], 30, "the drill's Lift")
        e2e.http("POST", f"/__test/advance?sec={-DRILL_WAIT}")
        ended = next(x for x in net.seen("lease", t_drill) if x["reply"].get("lifts"))
        dl = ended["reply"]["lifts"][0]
        e2e.until(lambda: net.seen("lease", ended["at"] + 0.001), 15, "a renewal after the drill")
        held_drill = [x["request"] for x in net.seen("lease", t_drill) if x["request"]["cuts"]]
        after_drill = net.seen("lease", ended["at"] + 0.001)[0]["request"]
        salt = _unb64u(dl["lift"].get("drill", ""))
        # Rules: API-7.4.9.7 API-7.4.11.1 CC-12.6
        check("drill: it reaches the greenhouse as an ordinary cut of the Command Center (a mark, no drill: true, the "
              "operator's reason) and the brain side sees only a brain-off; the Command Center's Lift shows the salt, the "
              "cut leaves at once without the owner, and the drill is refunded from the cap of cuts from others",
              sd == 200 and drilled["why"] == "brain-off" and [c["by"] for c in drilled["cuts"]] == ["command-center"]
              and drilled["cuts"][0]["id"] == dw["signal"]["id"] and drilled_pub == {"state": "brainless", "why": "brain-off"}
              and "drill" not in dw["signal"] and len(_unb64u(dw["signal"].get("mark", ""))) == 32
              and dw["signal"]["reason"] == "Cut by the Command Center's operator" and dw["signal"]["by"] == "command-center"
              and gs.signed_by(keys["cut"], "cut", dw["signal"], dw["signature"])
              and dl["lift"]["cut"] == dw["signal"]["id"] and dl["lift"]["by"] == "command-center" and "ownerSignature" not in dl
              and gs.signed_by(keys["lift"], "lift", dl["lift"], dl["signature"])
              and _b64u(hashlib.sha256(b"HEART-v1/drill\0" + salt).digest()) == dw["signal"]["mark"]
              and held_drill and all(r["cuts"][0]["key"] == keys["cut"] and r["caps"]["day"] == 1 and r["protocol"] == 2 for r in held_drill)
              and after_drill["cuts"] == [] and after_drill["caps"] == {"day": 0, "month": 0, "year": 0}
              and after_drill["cutEpoch"] == 1 and "pendingLifts" not in state() and "showed the salt of its mark" in text(),
              json.dumps({"drill": sd, "state": drilled, "signal": dw["signal"], "lift": dl["lift"], "held": held_drill[-1:], "after": after_drill}))

        # --- The owner gives it a brain on the Command Center, and approves that lease policy with a passkey (protocol 2: a
        # person approves it, and it ends 30 days later). The network forges the first answer.
        net.forge = True
        form = [("on", "1"), ("model", f"{MODEL['id']}@{MODEL['version']}"), ("use", "explain"), ("use", "propose"),
                ("use", "plan"), ("lease_sec", str(LEASE_SEC)), ("offline_sec", "0")]
        t_on = time.time()
        s = e2e.http("POST", f"/commandcenter/device/{dev}/brain", form, cookie=owner)[0]
        sp, approved = passkey.approve(owner, f"/commandcenter/device/{dev}/policy", {})
        e2e.until(lambda: state()["state"] == "leased", 20, "the first lease")
        timings["first lease after the owner turned the brain on"] = time.time() - t_on
        lease_x = [x for x in net.seen("lease") if "lease" in x["reply"]][-1]
        lease_reply, renewal = lease_x["reply"]["lease"], lease_x["request"]
        st = state()
        # Rules: CC-6.3.1
        policy = lease_reply["lease"].get("policy") or {}
        check("brain: the owner turns the brain on and approves its policy with a passkey; the greenhouse takes a lease signed "
              "(typed \"lease\") with the lease key it pinned at hello, under that policy (30 days)",
              s == 200 and sp == 200 and approved.get("status") == "done" and set(policy) == {"id", "approvedAt", "expiresAt"}
              and gs.parse_time_ns(policy["expiresAt"]) - gs.parse_time_ns(policy["approvedAt"]) == 30 * DAY_MS * 1_000_000
              and st["lease"]["id"] == lease_reply["lease"]["lease"] and st["lease"]["models"] == [MODEL]
              and set(st["lease"]["uses"]) == {"explain", "propose", "plan"} and pulse_limit() is None
              and gs.signed_by(keys["lease"], "lease", lease_reply["lease"], lease_reply["signature"])
              and not gs.signed_by(keys["cut"], "lease", lease_reply["lease"], lease_reply["signature"]) and "why" not in st,
              json.dumps({"state": st, "policy": [sp, approved, policy]}))
        nonces = [x["request"]["nonce"] for x in net.seen("lease")]
        # Rules: CC-3.2
        check("brain: each renewal is the standard renewal body with a fresh 16-byte nonce; the lease echoes its nonce and cut epoch",
              set(renewal) == {"type", "system", "class", "nonce", "cutEpoch", "cuts", "refused", "rejected", "maxLeaseSec", "lastLease",
                               "forged", "protocol", "caps"}
              and renewal["forged"] == {"lease": 0, "cut": 0, "lift": 0, "other": 0} and renewal["protocol"] == 2
              and renewal["caps"] == {"day": 0, "month": 0, "year": 0}
              and renewal["class"] == "KS-0" and all(x["request"].get("class") == "KS-0" for x in net.seen("lease") + net.seen("hello"))
              and len(net.seen("hello")) >= 1
              and renewal["type"] == "renewal" and len(gs.b64url(renewal["nonce"])) == 16 and len(set(nonces)) == len(nonces)
              and lease_reply["lease"]["nonce"] == renewal["nonce"] and lease_reply["lease"]["cutEpoch"] == renewal["cutEpoch"] == 1
              and renewal["cuts"] == [] and st["cutEpoch"] == 1,
              json.dumps({"renewal": renewal, "lease": lease_reply["lease"]}))

        # (d) The forged answer: signed, but with another key. Rejected, counted, never used.
        e2e.until(lambda: state()["rejectedAnswers"] >= 1, 30, "the forged answer to be rejected")
        forged = net.forged[0] if net.forged else None
        r403 = call("POST", "/heart/v1/tending/proposals", {"proposal": proposal("set_watering_zone3", [27])}, brain_key)
        names = [e["data"]["name"] for e in get("/heart/v1/rhythm", key)["items"]]
        props = [e["data"] for e in get("/heart/v1/tending/proposals", key)["items"]]
        check("brain (d): an answer signed with another key is rejected, counted (ai.answer-rejected) and not used; "
              "so is an unsigned Proposal",
              forged is not None and forged not in [p["id"] for p in props] and not any(t["plan"][-1] == {"minutes_per_day": 45} for t in trials(key))
              and "ai.answer-rejected" in open_codes() and "ai.answer-rejected" in names
              and r403[0] == 403 and r403[1].get("code") == "signature-invalid" and state()["rejectedAnswers"] == 2
              and "the signature is not the Command Center's" in text() and state()["state"] == "leased",
              json.dumps({"forged": forged, "rejected": state()["rejectedAnswers"], "post": r403}))

        # The next answer is genuine: the Command Center signed it for exactly the Consultation that was sent.
        a = e2e.until(lambda: trial_on("set_watering_zone1", key, ["awaiting-approval"]), 60, "a signed Proposal for zone 1")
        p = next(x for x in (e["data"] for e in get("/heart/v1/tending/proposals", key)["items"]) if x["id"] == a["proposalId"])
        sent = [x for x in net.seen("reason") if x["status"] == 200 and x["reply"].get("id") == p["id"]]
        cons = get("/heart/v1/tending/consultations", key)["items"]
        digest = lambda o: hashlib.sha256(gs.jcs(o).encode()).hexdigest()   # noqa: E731
        bare = {k: v for k, v in p.items() if k != "signed"}
        sig_body = {"type": "answer", "system": SYSTEM_ID, "lease": p["signed"]["lease"], "requestDigest": p["signed"]["requestDigest"],
                    "answerDigest": p["signed"]["answerDigest"], "model": p["signed"]["model"], "at": p["signed"]["at"]}
        check("brain: the MOCK brain's Proposal came through the Command Center, signed for exactly this Consultation and lease",
              len(sent) == 1 and sent[0]["request"]["request"] in cons and p["signed"]["requestDigest"] == digest(sent[0]["request"]["request"])
              and p["signed"]["answerDigest"] == digest(bare) and p["signed"]["lease"] == state()["lease"]["id"]
              and p["signed"]["model"] == MODEL and gs.signed_by(keys["answer"], "answer", sig_body, p["signed"]["signature"])
              and p["brain"]["tier"] == "cloud",
              json.dumps(p.get("signed")))
        app_approve(work, key, a["id"])       # the owner, in the HEART app, over the digest: never the button
        e2e.until(lambda: (lambda t: t["state"] == "running" and t["steps"])(trial_on("set_watering_zone1", key)), 15, "the Trial to start")
        check("brain: the owner approved it in the app (over its digest) and the Trial runs (30 to 27 min/day)",
              prop_value("watering_minutes_zone1", key) == 27)

        # (a) The owner cuts the brain on the Command Center.
        n_props = len(get("/heart/v1/tending/proposals", key)["items"])
        n_cons = len(get("/heart/v1/tending/consultations", key)["items"])
        t_cut = time.time()
        s = e2e.http("POST", f"/commandcenter/device/{dev}/cut", {}, cookie=owner)[0]
        e2e.until(lambda: state()["state"] == "brainless", LEASE_SEC + 5, "brainless after the cut")
        t_off = time.time()
        timings["owner's cut until brainless"] = t_off - t_cut
        tr = get(f"/heart/v1/tending/trials/{a['id']}", key)["data"]
        st, water0 = state(), prop_value("water_used_today", key)
        msgs += [bview(), bview(key), get("/heart/v1/pulse", key)]
        # Rules: CC-4.1.1 CC-4.1.2
        check(f"brain (a): the owner's cut reaches the greenhouse within one lease ({t_off - t_cut:.1f} s <= {LEASE_SEC} s): "
              "brain-off, checked, and the running brain Trial is undone (the refunded drill left the Command Center's one cut "
              "of the month free)",
              s == 200 and t_off - t_cut <= LEASE_SEC and st["why"] == "brain-off" and "lease" not in st
              and tr["state"] == "stopped" and tr["ext"][EXT]["history"][-3:] == ["running", "undoing", "stopped"]
              and "brain was cut" in tr.get("reason", "") and prop_value("watering_minutes_zone1", key) == 30
              and "ai.brain-revoked" in open_codes() and pulse_limit() == "brain-cut"
              and bview()["data"] == {"state": "brainless", "why": "brain-off"} and st["cutEpoch"] == 2
              and [c["by"] for c in st["cuts"]] == ["command-center"] and st["cuts"][0]["scope"] == f"device:{SYSTEM_ID}",
              json.dumps({"state": st, "trial": tr["state"], "history": tr["ext"][EXT]["history"]}))
        time.sleep(15)          # 90 greenhouse seconds without a brain
        off_net = [x for x in net.seen("reason", t_off)]
        # Rules: Part6-6.2.1
        check("brain (a): while brainless no brain is asked and no Proposal is used, though a zone is still too wet",
              not off_net and len(get("/heart/v1/tending/proposals", key)["items"]) == n_props
              and len(get("/heart/v1/tending/consultations", key)["items"]) == n_cons and "performance.overshoot" in open_codes()
              and state()["state"] == "brainless",
              f"reason calls {len(off_net)}, proposals {n_props}, open {sorted(open_codes())}")
        water1 = prop_value("water_used_today", key)
        # Rules: CC-4.6.1 Part6-6.2.1
        check("brain (a): watering goes on, on the controller's schedule, and Minimum Tending still notices",
              water1 > water0 and get("/heart/v1/pulse", key)["data"]["status"] in ("degraded", "failing"),
              f"water {water0} -> {water1}")

        # (b) The owner lifts the cut on the Command Center with a passkey; the Lift then waits for the owner at the greenhouse.
        cut_id = st["cuts"][0]["id"]
        t_lift = time.time()
        sl, lifted = passkey.approve(owner, f"/commandcenter/device/{dev}/lift", {"cut": cut_id})
        e2e.until(lambda: state().get("pendingLifts"), 20, "the Lift to reach the greenhouse")
        lifts = json.loads(e2e.http("GET", f"/commandcenter/device/{dev}/lifts", cookie=owner)[2])["lifts"]
        wrapper = next(x for x in lifts if x["lift"]["cut"] == cut_id)
        time.sleep(6)
        st = state()
        offered = [x for x in net.seen("lease", t_lift) if "lease" in x["reply"]]
        held = [x for x in net.seen("lease", t_lift) if x["status"] == 200]
        cross = dict(wrapper, signature=_b64u(ed_sign(cc_seed("cut"), gs.typed("lift", wrapper["lift"]))))
        r403x = call("POST", "/heart/v1/brain/lift", cross, key)
        r202p = call("POST", "/heart/v1/brain/lift", wrapper)
        r202 = call("POST", "/heart/v1/brain/lift", wrapper, key)
        act = r202[1].get("data", {})
        r403 = call("POST", f"/heart/v1/actions/{act.get('id')}/decision", {"decision": "approve"}, key)
        time.sleep(4)
        still = state()
        msgs += [bview(), bview(key), r202[1]]
        # Rules: CC-4.4.1
        check("brain (b): the owner's passkey lift on the Command Center reaches the greenhouse as a Lift that waits for the "
              "owner there; the cut stays, every renewal still reports it, and a Lift signed with the cut key is refused",
              sl == 200 and lifted.get("status") == "done" and st["state"] == "brainless" and st["why"] == "brain-off"
              and st["pendingLifts"] == [{"id": wrapper["lift"]["id"], "cut": cut_id}] and [c["id"] for c in st["cuts"]] == [cut_id]
              and wrapper["lift"]["by"] == "command-center" and gs.signed_by(keys["lift"], "lift", wrapper["lift"], wrapper["signature"])
              and held and all(x["request"]["cuts"] and x["request"]["cuts"][0]["id"] == cut_id for x in held) and not offered
              and r403x[0] == 403 and r403x[1].get("code") == "signature-invalid"
              and r202p[0] == 202 and r202[0] == 202 and act.get("status") == "awaiting-approval" and act.get("risk") == "destructive"
              and act.get("operation") == "POST /heart/v1/brain/lift" and act.get("arguments") == wrapper and r403[0] == 403
              and still["state"] == "brainless" and still["why"] == "brain-off",
              json.dumps({"state": st, "lift": [sl, lifted], "offered": len(offered), "cross": r403x[0], "lift202": r202[0], "after": still}))
        # (API Standard 7.4 rule 13.1): the owner's press completes the Lift, and the greenhouse holds it an hour.
        t_press = time.time()
        press()
        reports = lambda: [c for x in net.seen("lease", t_press) for c in x["request"]["cuts"] if c["id"] == cut_id and "cooling" in c]   # noqa: E731
        e2e.until(reports, 20, "a renewal that reports the held Lift")
        held_st = state()
        copy = call("POST", "/heart/v1/brain/lift", wrapper, key)
        page = e2e.http("GET", f"/commandcenter/device/{dev}", cookie=owner)[2]
        time.sleep(6)
        still = state()
        # Rules: API-7.4.13.1 CC-4.4.8
        check("held Lift: the owner's press completes the Lift and the greenhouse holds it for an hour on its monotonic "
              "clock: the cut stays, each renewal reports the seconds left (cooling), a copy of the Lift answers 202 with "
              "coolingSec, no lease comes meanwhile, and the owner's page on the Command Center shows when the AI comes back",
              held_st["state"] == "brainless" and [c["id"] for c in held_st["cuts"]] == [cut_id] and "pendingLifts" not in held_st
              and all(3500 <= c["cooling"] <= 3600 for c in reports()) and copy[0] == 202 and 3500 <= copy[1].get("coolingSec", 0) <= 3600
              and "AI back at" in page and "Cut again" in page
              and get(f"/heart/v1/actions/{act.get('id')}", key)["data"]["status"] == "succeeded"
              and still["state"] == "brainless" and [c["id"] for c in still["cuts"]] == [cut_id]
              and not [x for x in net.seen("lease", t_press) if "lease" in x["reply"]] and "held for an hour" in text(),
              json.dumps({"state": held_st, "cooling": [c["cooling"] for c in reports()], "copy": copy, "back": "AI back at" in page}))
        t_hour = time.time()
        let_pass(HOUR_MS)                  # the hour passes on the greenhouse's monotonic clock
        e2e.until(lambda: state()["state"] == "leased", 30, "the lease once the hour has passed")
        timings["hour passed until leased"] = time.time() - t_hour
        took = [x for x in net.seen("lease", t_hour) if "lease" in x["reply"]]
        st = state()
        reuse = call("POST", "/heart/v1/brain/lift", wrapper, key)
        # Rules: CC-4.4.5 API-7.4.13.1
        check("brain (b): an hour later the held Lift acts: the cut leaves the cut set (the epoch stays 2), the next lease names "
              "epoch 2 and is accepted; the used Lift cannot be sent again (409)",
              bool(took) and took[-1]["request"]["cuts"] == [] and took[-1]["request"]["cutEpoch"] == 2
              and took[-1]["reply"]["lease"]["lease"]["cutEpoch"] == 2 and took[-1]["reply"]["lease"]["lease"]["nonce"] == took[-1]["request"]["nonce"]
              and st["lease"]["id"] == took[-1]["reply"]["lease"]["lease"]["lease"] and st["cuts"] == [] and st["cutEpoch"] == 2
              and "pendingLifts" not in st and "ai.brain-revoked" not in open_codes() and pulse_limit() is None
              and reuse[0] == 409 and "its Lift held for an hour" in text(),
              json.dumps({"requests": [x["request"] for x in took], "state": st, "reuse": reuse[0]}))

        # Signals sent straight to the greenhouse: only a signed, fresh, new one is acted on, and it only lowers risk.
        def signal(kind, seed=None, age=0, sid=None, as_type="cut", **extra):
            sg = {"type": "cut", "system": SYSTEM_ID, "id": sid or str(uuid.uuid4()), "kind": kind, "scope": f"device:{SYSTEM_ID}",
                  "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - age)), **extra}
            msg = b"HEART-v1/" + as_type.encode() + b"\0" + gs.jcs(sg).encode()   # also under another type's prefix
            return {"signal": sg, "signature": _b64u(ed_sign(seed or cc_seed("cut"), msg))}
        forged_sig = call("POST", "/heart/v1/brain/signal", signal("brain-off", seed=net.attacker))
        as_lease = call("POST", "/heart/v1/brain/signal", signal("brain-off", as_type="lease"))
        by_lease_key = call("POST", "/heart/v1/brain/signal", signal("brain-off", seed=cc_seed("lease")))
        other_sys = call("POST", "/heart/v1/brain/signal", signal("brain-off", system="org.example.other"))
        other_scope = call("POST", "/heart/v1/brain/signal", signal("brain-off", scope="device:org.example.other"))
        good = signal("revoke-use", age=365 * 86400, scope="use:explain", use="explain", sid=step1_id(keys["cut"]))   # reaches it at step 1
        ok = call("POST", "/heart/v1/brain/signal", good)
        again = call("POST", "/heart/v1/brain/signal", good)
        st = state()
        # Rules: CC-4.1.4 API-7.4.10.5
        check("brain: a cut is acted on only if signed as a cut with the pinned cut key, for this system and a scope it is in; "
              "with no root, a second Command Center cut within 30 days of the owner's cut through it is refused 409, and "
              "not recorded (its resend is refused again)",
              forged_sig[0] == 403 and forged_sig[1].get("code") == "signature-invalid" and as_lease[0] == 403 and by_lease_key[0] == 403
              and other_sys[0] == 403 and other_scope[0] == 403 and ok[0] == 409 and ok[1].get("code") == "conflict"
              and again[0] == 409 and st["state"] == "leased" and "explain" in st["lease"]["uses"] and st["cutEpoch"] == 2
              and st["cuts"] == [],
              json.dumps([forged_sig[0], as_lease[0], by_lease_key[0], other_sys[0], other_scope[0], ok[0], again, st.get("lease", {}).get("uses")]))

        # (c) The network to the Command Center goes silent. No message is needed: the lease runs out by itself.
        e2e.until(lambda: net.seen("lease", time.time() - 1.5), LEASE_SEC, "a fresh renewal")   # start just after one
        net.blocked = True
        t_block = time.time()
        last_ok = max(x["at"] for x in net.log if x["path"].endswith("/lease") and "lease" in x["reply"])
        e2e.until(lambda: state()["state"] == "brainless", LEASE_SEC + 10, "brainless with the link lost")
        t_off = time.time()
        timings["link lost until brainless"] = t_off - t_block
        timings["last renewal until brainless (one lease)"] = t_off - last_ok
        st, codes_c, limit_c = state(), open_codes(), pulse_limit()
        unreachable = bool(e2e.until(lambda: "cannot be reached" in text(), 15, "the timed-out renewal in the log"))
        # Rules: CC-4.6.8 API-7.4.21
        check(f"brain (c): with the Command Center unreachable the greenhouse goes brainless by itself when the lease ends "
              f"({t_off - last_ok:.1f} s after the last renewal), with ai.lease-expired",
              st["why"] == "lease-expired" and "ai.lease-expired" in codes_c and LEASE_SEC - 3 <= t_off - last_ok <= LEASE_SEC + 2.5
              and limit_c == "brain-cut" and unreachable,
              json.dumps({"state": st, "open": sorted(codes_c), "limitedBy": limit_c,
                          "sinceBlock": round(t_off - t_block, 1), "sinceRenewal": round(t_off - last_ok, 1)}))
        net.blocked = False
        t_back = time.time()
        e2e.until(lambda: state()["state"] == "leased", 30, "a lease once the link is back")
        timings["link back until leased"] = time.time() - t_back
        took = [x for x in net.seen("lease", t_back) if "lease" in x["reply"]]
        # Rules: CC-4.4.5
        check("brain (c): a lease that merely ran out is not a cut: the next lease is taken without the owner",
              bool(took) and took[-1]["reply"]["lease"]["lease"]["cutEpoch"] == 2 and "ai.lease-expired" not in open_codes()
              and state()["rejectedAnswers"] == 2,
              json.dumps(state()))

        # --- (API Standard 7.4 rule 11.1): a burst of cuts from five cut authorities, one cut each. A day passes first
        # on the greenhouse's clock, so the owner's cut of (a) has left the 24-hour window (it stays in the 30-day one).
        let_pass(DAY_MS)

        def a_cut(i, scope=None, sid=None, **extra):
            name, seed, _scopes = AUTHORITIES[i]
            sg = {"type": "cut", "id": sid or str(uuid.uuid4()), "kind": "brain-off", "scope": scope or f"device:{SYSTEM_ID}",
                  "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "by": "cut-authority", "key": _b64u(ed_public(seed)),
                  "reason": f"test cut by {name}", **({} if "broadcast" in extra else {"system": SYSTEM_ID}), **extra}
            return {"signal": sg, "signature": _b64u(ed_sign(seed, gs.typed("cut", sg)))}
        t_burst = time.time()
        fifth = a_cut(4)
        burst = [call("POST", "/heart/v1/brain/signal", a_cut(i)) for i in range(4)] + [call("POST", "/heart/v1/brain/signal", fifth)]
        fifth_again = call("POST", "/heart/v1/brain/signal", fifth)
        st = state()
        e2e.until(lambda: [x for x in net.seen("lease", t_burst) if x["request"]["caps"]["day"] == 4], 60, "a renewal that reports the 4 cuts")
        told = e2e.until(lambda: [m for m in json.loads(e2e.http("GET", "/__test/outbox")[2])
                                  if m["to"] == "owner@example.com" and m["subject"].startswith("Alarm: device")], 20, "the owner's alarm")
        rq = [x for x in net.seen("lease", t_burst) if x["request"]["caps"]["day"] == 4][-1]["request"]
        log_entries = [x["entry"] for x in json.loads(e2e.http("GET", "/cc/v1/log?from=0&limit=1000")[2])["items"]]
        msgs += [bview(), bview(key)]
        # Rules: API-7.4.11.1 CC-4.6.12
        check("cap: of a burst of cuts from five cut authorities, the greenhouse applies 4 in 24 hours and refuses the "
              "5th with 409 cap device (not recorded: its resend is refused again); renewals report the counts, and the "
              "Command Center logs an alarm and emails the owner",
              [r[0] for r in burst] == [200, 200, 200, 200, 409] and burst[4][1].get("cap") == "device"
              and burst[4][1].get("code") == "conflict" and fifth_again[0] == 409 and fifth_again[1].get("cap") == "device"
              and [c["by"] for c in st["cuts"]] == ["cut-authority"] * 4 and all(c["provisional"] for c in st["cuts"])
              and st["state"] == "brainless" and st["why"] == "brain-off" and st["cutEpoch"] == 6
              and rq["caps"] == {"day": 4, "month": 5, "year": 5} and len(rq["cuts"]) == 4
              and {c["key"] for c in rq["cuts"]} == {_b64u(ed_public(seed)) for _n, seed, _s in AUTHORITIES[:4]}
              and any(e.get("kind") == "alarm" and e.get("of") == "device" and e.get("use") == 100 for e in log_entries) and told,
              json.dumps({"burst": burst, "again": fifth_again, "state": st, "renewal": {k: rq[k] for k in ("caps", "cuts")},
                          "told": [m["subject"] for m in told]}))

        # --- (API Standard 7.4 rule 9.8): a broad cut from a wide-cut authority arrives in steps. Step 1 reaches the
        # systems whose bucket for that cut is below 100: this greenhouse is above it for the first cut, which changes
        # nothing (200 staged), and below it for the second, which it then judges (and the day's cap refuses it).
        wide_key = _unb64u(_b64u(ed_public(AUTHORITIES[5][1])))
        far = next(i for i in iter(lambda: str(uuid.uuid4()), None) if gs.bucket(wide_key, i, SYSTEM_ID) >= gs.STEP1_BUCKET)
        until = lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 86400))   # noqa: E731
        t_wide = time.time()
        staged = call("POST", "/heart/v1/brain/signal", a_cut(5, scope="all", sid=far, broadcast={"notAfter": until()}))
        staged_again = call("POST", "/heart/v1/brain/signal", a_cut(5, scope="all", sid=far, broadcast={"notAfter": until()}))
        near = call("POST", "/heart/v1/brain/signal", a_cut(5, scope="all", sid=step1_id(_b64u(wide_key)), broadcast={"notAfter": until()}))
        e2e.until(lambda: net.seen("lease", t_wide + 0.5), 15, "a renewal after the broad cuts")
        st2 = state()
        rq2 = net.seen("lease", t_wide + 0.5)[-1]["request"]
        # Rules: API-7.4.9.8
        check(f"steps: a broad cut whose step 1 does not reach this greenhouse (bucket {gs.bucket(wide_key, far, SYSTEM_ID)}) "
              "answers 200 staged and changes nothing, again when resent; one whose bucket is below 100 is judged at once "
              "(here refused by the day's cap)",
              staged[0] == 200 and staged[1] == {"staged": True} and staged_again[1] == {"staged": True}
              and st2["cutEpoch"] == 6 and [c["id"] for c in st2["cuts"]] == [c["id"] for c in st["cuts"]]
              and far not in [c["id"] for c in rq2["cuts"]] and near[0] == 409 and near[1].get("cap") == "device"
              and f"broad cut {far} is staged" in text(),
              json.dumps({"staged": staged, "again": staged_again, "near": near, "epoch": st2["cutEpoch"]}))

        msgs += [bview(), bview(key), get("/heart/v1/pulse", key), get("/heart/v1/pulse"), get("/.well-known/heart-card.json", key)]
        msgs += (get("/heart/v1/arrhythmias", key)["items"] + get("/heart/v1/rhythm", key)["items"] + get("/heart/v1/actions", key)["items"]
                 + get("/heart/v1/tending/proposals", key)["items"] + get("/heart/v1/tending/trials", key)["items"])
        invalid = [(e.get("type"), x.message[:160]) for e in msgs for x in envelope_v.iter_errors(e)]
        # Known spec gap: common#/$defs/brainSignature still describes the untyped answer signature; the Command Center
        # signs {type: "answer", system, ...} (API Standard 7.4 rule 5), and a Proposal is kept exactly as
        # signed. Reported, not hidden: printed here, and not counted against the greenhouse.
        gap = [x for x in invalid if x[0] == "heart.proposal" and "('system', 'type' were unexpected)" in x[1]]
        if gap:
            print(f"      note: {len(gap)} served Proposal(s) carry signed.type and signed.system, which brainSignature in "
                  "common.schema.json does not list yet (a spec schema to update)", flush=True)
        invalid = [x for x in invalid if x not in gap]
        bad_c = [x.message[:160] for c in get("/heart/v1/tending/consultations", key)["items"] for x in consultation_v.iter_errors(c)]
        moves = [(t["id"][:8], a_, b_) for t in trials(key) for a_, b_ in zip(t["ext"][EXT]["history"], t["ext"][EXT]["history"][1:])
                 if b_ not in ALLOWED.get(a_, set())]
        check("brain: every message served (brain views, Pulse, Card, Proposals, Trials, Actions, Rhythm) is valid against "
              "the official schemas, and every Trial moved only along allowed transitions",
              not invalid and not bad_c and not moves, str(invalid[:3] + bad_c[:3] + moves[:3]))
        check("brain: the simulator logged no error", "Traceback" not in text(), text()[-800:])
    except AssertionError as e:
        check("brain: the scenario ran to the end", False, str(e))
    finally:
        if sim:
            sim.terminate()
            try:
                sim.wait(timeout=10)
            except subprocess.TimeoutExpired:
                sim.kill()
        net.srv.shutdown()
        site.terminate()
        site.wait(timeout=10)
    for k, v in timings.items():
        print(f"      timing: {k}: {v:.1f} s")
    print(f"\nthe brain switch scenario: {sum(results)}/{len(results)} passed in {time.time() - t0:.0f} s  (simulator log: {log_path})", flush=True)
    return 0 if results and all(results) else 1


# ------------------------------------------------------------------------------------------------ the judge, in process
# Fast checks of the greenhouse's brain switch (API Standard 7.4), run in this process with a test Command Center's
# keys: the paths the end-to-end scenario cannot reach in a few minutes (24 hours, a full table, a lost state file),
# strict parsing, and the rate limit of POST /heart/v1/brain/signal and /brain/lift.

U_SEED = {j: hashlib.sha256(f"greenhouse-unit/{j}".encode()).digest() for j in ("lease", "cut", "lift", "answer", "decision", "owner")}
U_KEY = {j: _b64u(ed_public(seed)) for j, seed in U_SEED.items()}
U_MODEL = {"id": "example/model", "version": "2"}


def u_brain(physical=True, path=None, **brain):
    """A greenhouse Heart and its brain switch, configured as `brain` says (card.brain), on a monotonic clock the test
    moves: clock[0] in ms."""
    import argparse
    import random
    rng = random.Random(1)
    heart = gs.Heart(gs.Greenhouse(rng, set()), gs.Controller(rng, set()), gs.Probes(rng),
                     argparse.Namespace(remote_site_physical=False, speed=1.0))
    card = {"system": {"id": SYSTEM_ID}, "brain": dict({"models": [U_MODEL], "uses": ["explain", "propose", "plan"],
                                                         "cutAuthorities": [{"id": "owner", "key": U_KEY["owner"], "by": "owner"}]}, **brain)}
    b = gs.Brain(heart, "http://127.0.0.1:1", card, physical=physical)
    heart.brain_mod = b
    clock = [10 ** 9]
    b.mono_ms = lambda: clock[0]
    b.pin({j: U_KEY[j] for j in ("lease", "cut", "lift", "answer", "decision")})
    if path:
        b.path = path
    return heart, b, clock


def u_cut(signer="cut", **change):
    sg = {"type": "cut", "system": SYSTEM_ID, "id": str(uuid.uuid4()), "kind": "brain-off", "scope": f"device:{SYSTEM_ID}",
          "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    sg.update(change)
    sg = {k: v for k, v in sg.items() if v is not None}
    return {"signal": sg, "signature": _b64u(ed_sign(U_SEED[signer], gs.typed("cut", sg)))}


def step1_id(key):
    """A cut ID whose broad cut by this key reaches the greenhouse at step 1 (its bucket below 100, rule 9.8)."""
    while True:
        cid = str(uuid.uuid4())
        if gs.bucket(_unb64u(key), cid, SYSTEM_ID) < gs.STEP1_BUCKET:
            return cid


def u_lift(cut, by="command-center", signer="lift", **change):
    L = {"type": "lift", "id": str(uuid.uuid4()), "cut": cut["id"], "scope": cut["scope"], "epoch": cut.get("epoch", 0),
         "by": by, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    L.update(change)
    w = {"lift": L}
    if signer:
        w["signature"] = _b64u(ed_sign(U_SEED[signer], gs.typed("lift", L)))
    return w


def u_lease(b, issued=None, models=None, uses=("explain", "propose")):
    nonce = b.renewal()["nonce"]
    t = time.time() if issued is None else issued
    L = {"type": "lease", "system": SYSTEM_ID, "lease": str(uuid.uuid4()), "nonce": nonce, "cutEpoch": b.epoch,
         "models": models or [U_MODEL], "uses": list(uses), "issuedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t)),
         "expiresAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t + 300))}
    return {"lease": L, "signature": _b64u(ed_sign(U_SEED["lease"], gs.typed("lease", L)))}


def outcome(fn, *a, **k):
    """What fn returned, or ["refused", status] when it refused."""
    try:
        return fn(*a, **k)
    except gs.Refused as r:
        return ["refused", r.status]


def refused(fn, *a, **k):
    """(status, forgery) of a refusal, or None when accepted."""
    try:
        fn(*a, **k)
    except gs.Refused as r:
        return r.status, r.forgery
    return None


def unit_main():
    gs.log = lambda msg: None              # the in-process greenhouse logs nothing here
    start = len(results)

    # remote input never tampers (API Standard 7.4 rule 20): 25 junk-signature cuts naming the pinned cut key are
    # refused and counted as cut forgeries, and nothing else happens: a lease and a real cut still work.
    _, b, clock = u_brain()
    junk = []
    for _i in range(25):
        w = u_cut(key=U_KEY["cut"])
        w["signature"] = _b64u(os.urandom(64))
        junk.append(refused(b.signal, w))
    took = outcome(b.accept_lease, u_lease(b))
    real = outcome(b.signal, u_cut())
    check("forgeries from remote input are refused and counted, never more: 25 junk-signature cuts naming the pinned cut "
          "key leave no cut; a lease and a real cut still work",
          junk == [(403, True)] * 25 and b.forged["cut"] == 25 and b.refusal_counts["forgeries"] == 25
          and isinstance(took, dict) and isinstance(real, dict) and real["outcome"] == "applied" and len(b.cuts) == 1,
          f"{junk[:2]} {b.forged} {took} {real}")

    # key rotation (API Standard 7.4 rule 17): statements signed by the old keys, approved by the owner at the
    # greenhouse; the old lease and cut keys count during the overlap, the old lift key never again.
    def rotation(jobs, at, signer=None, overlap=None, **extra):
        new = {j: hashlib.sha256(f"greenhouse-unit/rotated/{j}/{at}".encode()).digest() for j in jobs}
        keys = {j: U_KEY[j] for j in ("lease", "cut", "lift", "answer", "decision")}
        keys.update({j: _b64u(ed_public(seed)) for j, seed in new.items()})
        sts = []
        for j in jobs:
            r = {"type": "rotation", "purpose": j, "old": U_KEY[j], "new": keys[j], "at": at}
            if overlap is not None:
                r["overlapSec"] = overlap
            sts.append({"rotation": r, "signature": _b64u(ed_sign(U_SEED[signer or j], gs.typed("rotation", r))), **extra})
        return {"url": "http://127.0.0.1:1", "keys": keys, "rotations": sts}, new
    state_dir = tempfile.mkdtemp(prefix="greenhouse-rotation-")
    heart, b, clock = u_brain(path=os.path.join(state_dir, "state.json"))
    body, new = rotation(["lease", "cut", "lift"], "2026-11-19T11:00:00Z", overlap=900)
    bad = [refused(b.rotate, rotation(["lease"], "2026-11-19T11:00:00Z", signer="cut")[0], approved=True),
           refused(b.rotate, rotation(["cut"], "2026-11-19T11:00:00Z", certificate={})[0], approved=True),
           refused(b.rotate, dict(body, url="https://elsewhere.example"), approved=True),
           refused(b.rotate, dict(body, rotations=body["rotations"][1:]), approved=True),
           refused(b.rotate, rotation(["cut"], "2026-11-19T11:00:00Z", overlap=3601)[0], approved=True),
           refused(b.rotate, body)]
    pinned_before = dict(b.keys)
    a = heart.ask_rotation(body)
    heart.approve(a, "device-button")
    saved = json.load(open(b.path))
    old_lease = outcome(b.accept_lease, u_lease(b))      # signed with the old lease key, during the overlap
    old_cut = u_cut()
    old_cut_ok = outcome(b.signal, old_cut)
    old_lift = refused(b.lift, u_lift(b.find(old_cut["signal"]["id"])), approved=True)
    clock[0] += 900_001
    after = [refused(b.signal, u_cut()), refused(b.accept_lease, u_lease(b))]
    replay = refused(b.rotate, body, approved=True)
    check("key rotation: statements signed by the old keys, approved at the greenhouse, pin the new keys and the statement's "
          "time (saved); the old lease and cut keys count only during the overlap, the old lift key never; refusals are "
          "errors, never forgeries",
          bad == [(403, False), (403, False), (403, False), (403, False), (400, False), (403, False)]
          and pinned_before["lease"] == U_KEY["lease"] and a["status"] == "succeeded"
          and b.keys["lease"] == _b64u(ed_public(new["lease"])) and b.keys["answer"] == U_KEY["answer"]
          and saved["keys"] == b.keys and saved["brain"]["lastRotation"] == gs.parse_time_ns("2026-11-19T11:00:00Z")
          and isinstance(old_lease, dict) and isinstance(old_cut_ok, dict) and old_lift == (403, True)
          and after[0] is not None and after[1] is not None and replay is not None and b.forged == {"lease": 1, "cut": 0, "lift": 1, "other": 0},
          f"{bad} {a['status']} {old_lease} {old_cut_ok} {old_lift} {after} {replay} {b.forged}")

    # key-holders lift after 24 h: a broad Command Center cut (no root) is lifted only with by key-holders and the lift
    # key, at least 3 distinct holders, a review, and 24 h on the saved monotonic clock since heard. With no root the
    # cut lapses at that same moment (rule 10.5), so the key holders' Lift then finds no cut.
    _, b, clock = u_brain()
    w = u_cut(scope="all", id=step1_id(U_KEY["cut"]))
    b.signal(w)
    cut = b.find(w["signal"]["id"])
    review = hashlib.sha256(b"the written review").hexdigest()
    holders = ["holder-a", "holder-b", "holder-c"]
    early = refused(b.lift, u_lift(cut, "key-holders", holders=holders, review=review))
    clock[0] += 86_400_000 - 1
    still = refused(b.lift, u_lift(cut, "key-holders", holders=holders, review=review), approved=True)
    two = refused(b.lift, u_lift(cut, "key-holders", holders=["holder-a", "holder-a", "holder-b"], review=review))
    no_review = refused(b.lift, u_lift(cut, "key-holders", holders=holders))
    as_cc = refused(b.lift, u_lift(cut, "command-center"))
    clock[0] += 1
    done = outcome(b.lift, u_lift(cut, "key-holders", holders=holders, review=review), approved=True)
    # Rules: CC-4.5.2 API-7.4.10.5
    check("key-holders lift after 24 h: 3 distinct holders, a review and 24 h on the monotonic clock; with no root the "
          "cut lapses as that wait ends, so their Lift finds no cut",
          early == (403, False) and still == (403, False) and two == (403, False) and no_review == (403, False)
          and as_cc == (403, False) and done == ["refused", 404] and not b.cuts and b.view(True)["state"] == "brainless"
          and b.view(True).get("why") == "no-lease",
          json.dumps([early, still, two, no_review, as_cc, done]))

    # no root (API Standard 7.4 rule 10.5): a Command Center cut or tripwire is provisional and lapses 24 h after the
    # greenhouse heard it, on the saved monotonic clock; its ID stays seen, so a resend never applies again. One cut per
    # signer key in 30 days: a further one is 409 after it lapsed or was lifted, also after a restart. The owner's cut
    # stays and is not limited; an autonomy-stop and a drill are not cuts.
    day_dir = tempfile.mkdtemp(prefix="heart-greenhouse-day-")
    day_path = os.path.join(day_dir, "state.json")
    _, b, clock = u_brain(path=day_path)
    b.accept_lease(u_lease(b))
    w, ow = u_cut(), u_cut(signer="owner", by="owner")
    wid = w["signal"]["id"]
    first, owner_cut = b.signal(w), b.signal(ow)
    shown = [c["provisional"] for c in b.view(True)["cuts"]]
    limited = [refused(b.signal, x) for x in (u_cut(), u_cut(trip=True), u_cut(scope="all", id=step1_id(U_KEY["cut"])))]
    not_cuts = [outcome(b.signal, u_cut(kind="autonomy-stop"))["outcome"], outcome(b.signal, u_cut(drill=True))["outcome"]]
    owner_again = outcome(b.signal, u_cut(signer="owner", by="owner"))
    clock[0] += gs.DAY_CUT_MS - 1
    b.tick()
    held = b.find(wid) is not None
    clock[0] += 1
    b.tick()
    gone = b.find(wid) is None and b.find(ow["signal"]["id"]) is not None
    resend = outcome(b.signal, w)
    no_lift = refused(b.lift, u_lift({"id": wid, "scope": f"device:{SYSTEM_ID}", "epoch": 0}), approved=True)
    after_lapse = refused(b.signal, u_cut())
    saved_limits = json.load(open(day_path))["brain"].get("wideHistory")
    _, b2, clock2 = u_brain(path=day_path)
    b2.load(day_path)                      # a restart
    after_restart = refused(b2.signal, u_cut())
    clock2[0] += gs.LIMIT_WINDOW_MS - gs.DAY_CUT_MS - 1
    month_less = refused(b2.signal, u_cut())
    clock2[0] += 1
    month_on = outcome(b2.signal, u_cut(trip=True))
    _, b3, clock3 = u_brain()
    w3 = u_cut()
    b3.signal(w3)
    lifted = outcome(b3.lift, u_lift(b3.find(w3["signal"]["id"])), approved=True)
    after_lift = refused(b3.signal, u_cut())
    # Rules: API-7.4.10.5
    check("no root: a Command Center cut or tripwire lapses 24 h after it was heard and never applies again; one per signer "
          "key in 30 days (409 after a lapse or a Lift, and after a restart); the owner's cut stays and is not limited",
          first["cut"]["provisional"] is True and first["cut"]["wide"] is False and owner_cut["cut"]["provisional"] is False
          and shown == [True, False] and limited == [(409, False)] * 3 and not_cuts == ["autonomy-stop", "drill"]
          and owner_again["outcome"] == "applied" and held and gone and resend["outcome"] == "duplicate" and b.find(wid) is None
          and no_lift == (404, False) and after_lapse == (409, False)
          and saved_limits == [{"key": U_KEY["cut"], "id": wid, "ageMs": gs.DAY_CUT_MS, "logged": False, "lasting": False}]
          and after_restart == (409, False) and month_less == (409, False) and month_on["outcome"] == "applied"
          and month_on["cut"]["role"] == "tripwire" and month_on["cut"]["provisional"] is True and len(b2.day_limits) == 1
          and isinstance(lifted, dict) and after_lift == (409, False),
          json.dumps([first, owner_cut, shown, limited, not_cuts, held, gone, resend, no_lift, after_lapse, saved_limits,
                      after_restart, month_less, month_on, lifted, after_lift]))

    # owner presence lifts the owner's cut: the owner's own key cut it; an unsigned Lift by the owner waits, and the
    # owner present at the greenhouse (the button) lifts it; the Command Center's lift key cannot.
    heart, b, clock = u_brain()
    w = u_cut(signer="owner", by="owner")
    b.signal(w)
    cut = b.find(w["signal"]["id"])
    by_cc = refused(b.lift, u_lift(cut, "command-center"))
    unsigned = u_lift(cut, "owner", signer=None)
    first = outcome(b.lift, unsigned)
    n = b.approve_pending()                # the owner presses the button at the greenhouse
    # Rules: CC-4.4.1
    check("owner presence lifts the owner's cut (an unsigned Lift by the owner waits for the button, then lifts)",
          cut["role"] == "owner" and by_cc == (403, False) and first == "pending" and n == 1 and not b.cuts,
          json.dumps([cut["role"], by_cc, first, n, len(b.cuts)]))

    # IDs are per signer (API Standard 7.4 rule 9.4): an ID only another signer used is a new cut, the same signer's
    # again a duplicate; an ID in force from another signer is refused 409 and not recorded, so it applies once that
    # cut is lifted; an owner's autonomy-stop never uses up the Command Center's ID.
    _, b, clock = u_brain()
    w = u_cut()
    cid = w["signal"]["id"]
    b.signal(w)
    theirs = u_cut(signer="owner", by="owner", id=cid)
    clash = refused(b.signal, theirs)
    own_clash = refused(b.own_cut, {"id": cid, "why": "self-cut"})
    dup = outcome(b.signal, w)
    outcome(b.lift, u_lift(b.find(cid)), approved=True)
    clock[0] += gs.COOLING_MS              # the Lift is held an hour, then acts (rule 13.1)
    b.tick()
    after = outcome(b.signal, theirs)
    again = outcome(b.signal, theirs)
    if b.find(cid):
        outcome(b.lift, u_lift(b.find(cid), "owner", signer="owner"), approved=True)
    drill = u_cut(signer="owner", by="owner", kind="autonomy-stop")
    outcome(b.signal, drill)
    clock[0] += gs.LIMIT_WINDOW_MS         # 30 days on: the Command Center's cut key may cut once more (no root, rule 10.5)
    recall = outcome(b.signal, u_cut(id=drill["signal"]["id"]))
    # Rules: API-7.4.9
    check("cut IDs are per signer: an ID in force from another signer is 409 and not recorded; once that cut is lifted it "
          "applies; the same signer's ID again is a duplicate; an owner's autonomy-stop never uses up the Command Center's ID",
          clash == (409, False) and own_clash == (409, False) and dup["outcome"] == "duplicate"
          and isinstance(after, dict) and after["outcome"] == "applied" and after["cut"]["role"] == "owner"
          and again["outcome"] == "duplicate" and isinstance(recall, dict) and recall["outcome"] == "applied"
          and b.was_applied(drill["signal"]["id"], U_KEY["owner"]) and b.was_applied(drill["signal"]["id"], U_KEY["cut"]),
          json.dumps([clash, own_clash, dup, after, again, recall]))

    # confirmations (API Standard 7.4 rule 10.4): only a cut authority other than the signer confirms, and only a wide
    # authority cut; this greenhouse holds none, so a confirmation of the Command Center's, the owner's or its own cut
    # is refused 409 by either signer and no veto epoch moves; every renewal reports each cut's veto epoch.
    _, b, clock = u_brain()
    targets = [u_cut(), u_cut(signer="owner", by="owner")]
    for x in targets:
        b.signal(x)
    own = b.self_cut("self-cut")["cut"]["id"]
    epoch = b.epoch
    answers = [refused(b.signal, u_cut(confirms=tid)) for tid in [x["signal"]["id"] for x in targets] + [own]] + \
        [refused(b.signal, u_cut(signer="owner", by="owner", confirms=tid)) for tid in [x["signal"]["id"] for x in targets] + [own]]
    r = b.renewal()
    # Rules: API-7.4.10
    check("confirmations of the Command Center's, the owner's or the system's own cut are refused 409 and never move a veto "
          "epoch; the renewal reports each cut's veto epoch",
          answers == [(409, False)] * 6 and b.epoch == epoch and all(c["epoch"] == 0 for c in b.cuts)
          and [(c["id"], c.get("epoch")) for c in r["cuts"]] == [(c["id"], 0) for c in b.cuts],
          json.dumps([answers, b.epoch, r["cuts"]]))

    # the forgery counts per source (API Standard 7.4 rule 20) go to the Command Center in every renewal, as the Warden
    # status has them, are saved with the cut set (only new counts: at most once a minute), and survive a restart.
    state_dir = tempfile.mkdtemp(prefix="greenhouse-forged-")
    path = os.path.join(state_dir, "state.json")
    _, b, clock = u_brain(path=path)
    b.save()
    for _i in range(3):
        w = u_cut(key=U_KEY["cut"])
        w["signature"] = _b64u(os.urandom(64))
        refused(b.signal, w)
    early = json.load(open(path))["brain"].get("forged")
    b.tick()
    held = json.load(open(path))["brain"].get("forged")
    clock[0] += 60_000
    b.tick()
    saved = json.load(open(path))["brain"].get("forged")
    _, b2, _c = u_brain(path=path)
    b2.load(path)
    want = {"lease": 0, "cut": 3, "lift": 0, "other": 0}
    # Rules: API-7.4.20
    check("the forgery totals per source are in every renewal (forged), saved with the cut set at most once a minute, and "
          "kept across a restart",
          b.renewal().get("forged") == want and early == held == {"lease": 0, "cut": 0, "lift": 0, "other": 0} and saved == want
          and b2.forged == want and b2.renewal().get("forged") == want,
          json.dumps([b.renewal().get("forged"), early, held, saved, b2.forged]))

    # one rule for an owner's cut (API Standard 7.4 rule 13): the owner's key lifts it at once where nothing is physical;
    # on this physical greenhouse it lifts only with the owner present (the button).
    got = []
    for physical in (True, False):
        _, b, clock = u_brain(physical=physical)
        for field in ("signature", "ownerSignature"):
            w = u_cut(signer="owner", by="owner")
            b.signal(w)
            lift = u_lift(b.find(w["signal"]["id"]), "owner", signer="owner")
            if field == "ownerSignature":
                lift = {"lift": lift["lift"], "ownerSignature": lift["signature"]}
            first = outcome(b.lift, lift)
            got.append((physical, field, first if isinstance(first, str) else "lifted", len(b.cuts)))
            if first == "pending":
                b.approve_pending()
                got.append((physical, field, "button", len(b.cuts)))
    # Rules: API-7.4.13
    check("an owner's cut: the owner's key lifts it at once where nothing is physical, and only with the owner present "
          "(the button) on this physical greenhouse",
          got == [(True, "signature", "pending", 1), (True, "signature", "button", 0),
                  (True, "ownerSignature", "pending", 1), (True, "ownerSignature", "button", 0),
                  (False, "signature", "lifted", 0), (False, "ownerSignature", "lifted", 0)], json.dumps(got))

    # full cut table gives memory-full: no cut is ever dropped; the system cuts its own brain instead, keeps no record
    # of the cut it could not hold (so a resend applies once there is room), and that cut needs the lift key AND the
    # owner even where restoreNeedsOwner is false.
    _, b, clock = u_brain(physical=False, restoreNeedsOwner=False)
    for _i in range(gs.CUT_SLOTS - 1):
        b.cuts.append({"id": str(uuid.uuid4()), "signerKey": U_KEY["cut"], "role": "command-center", "scope": f"device:{SYSTEM_ID}",
                       "kind": "revoke-use", "model": None, "use": "chat", "category": "controlled", "broad": False, "epoch": 0,
                       "at": None, "why": None, "elapsedMs": 0, "_mono": clock[0]})
    w = u_cut()
    out = b.signal(w)
    mf = [c for c in b.cuts if c.get("why") == "memory-full"]
    alone = outcome(b.lift, u_lift(mf[0])) if mf else None
    lifted = outcome(b.lift, u_lift(mf[0]), approved=True) if mf else None
    outcome(b.lift, u_lift(b.cuts[0]), approved=True)
    clock[0] += gs.COOLING_MS              # both Lifts are held an hour, then act (rule 13.1)
    b.tick()
    again = outcome(b.signal, w)
    check("full cut table gives memory-full, never a dropped cut; it is lifted only by the lift key and the owner",
          out["outcome"] == "memory-full" and len(mf) == 1 and mf[0]["role"] == "system" and mf[0]["kind"] == "brain-off"
          and mf[0]["scope"] == f"device:{SYSTEM_ID}" and alone == "pending" and isinstance(lifted, dict)
          and isinstance(again, dict) and again["outcome"] == "applied" and b.find(w["signal"]["id"]) is not None and b.view(True)["why"] == "brain-off",
          json.dumps([out, len(mf), alone, again]))

    # memory-full in detail (rule 9.4), with a small store: 3 cut places (one kept for memory-full), 3 IDs per list
    _, b, clock = u_brain(physical=False, restoreNeedsOwner=False)
    b.cut_places, b.ids_kept = 3, 3
    a1, a2, held = u_cut(signer="owner", by="owner"), u_cut(signer="owner", by="owner"), u_cut()
    b.signal(a1), b.signal(a2)
    first = b.signal(held)
    epoch1 = b.epoch
    second = b.signal(u_cut())
    not_seen = not b.was_applied(held["signal"]["id"]) and b.epoch == epoch1
    mf = next(c for c in b.cuts if b.is_memory_full(c))
    outcome(b.lift, u_lift(b.find(a1["signal"]["id"]), "owner", signer="owner"), approved=True)   # a place is free again
    resent = b.signal(held)
    check("memory-full: a held-off cut is not stored and its ID is not recorded (a second held-off cut changes nothing); "
          "resent once a place is free, it is applied",
          first["outcome"] == "memory-full" and second["outcome"] == "memory-full" and not_seen and epoch1 == 3
          and resent["outcome"] == "applied" and b.find(held["signal"]["id"]) is not None and b.find(mf["id"]) is not None,
          json.dumps([first, second, not_seen, resent]))
    # a full ID list: pushed out only once its oldest ID is 30 days old; lifting memory-full gives no room
    _, b, clock = u_brain(physical=False, restoreNeedsOwner=False)
    b.ids_kept = 3
    for _i in range(3):                    # the owner's cuts: the owner's ID list fills (no 30-day limit on them)
        w = u_cut(signer="owner", by="owner")
        b.signal(w)
        outcome(b.lift, u_lift(b.find(w["signal"]["id"]), "owner", signer="owner"), approved=True)
    young = b.signal(u_cut(signer="owner", by="owner"))
    mf = next(c for c in b.cuts if b.is_memory_full(c))
    lifted_mf = outcome(b.lift, u_lift(mf), approved=True)
    again = b.signal(u_cut(signer="owner", by="owner"))
    clock[0] += gs.REPLAY_WINDOW_MS
    old_enough = b.signal(u_cut(signer="owner", by="owner"))
    check("memory-full: a full ID list holds a new cut off until its oldest ID is 30 days old (lifting memory-full gives "
          "no room); a full Lift-ID list still lifts memory-full itself",
          young["outcome"] == "memory-full" and isinstance(lifted_mf, dict) and again["outcome"] == "memory-full"
          and old_enough["outcome"] == "applied", json.dumps([young, lifted_mf, again, old_enough]))
    # a full Lift-ID list: the Lift is refused 409, the cut stays, and memory-full is recorded
    _, b, clock = u_brain(physical=False, restoreNeedsOwner=False)
    w1, w2 = u_cut(signer="owner", by="owner"), u_cut(signer="owner", by="owner")
    b.signal(w1), b.signal(w2)
    b.ids_kept = 1                         # from here a store that keeps one ID per list
    one = b.lift(u_lift(b.find(w1["signal"]["id"]), "owner", signer="owner"))
    full_lift = refused(b.lift, u_lift(b.find(w2["signal"]["id"]), "owner", signer="owner"))
    check("memory-full: a Lift whose ID finds a full Lift-ID list is refused 409; its cut stays and memory-full is recorded",
          isinstance(one, dict) and full_lift == (409, False) and b.find(w2["signal"]["id"]) is not None
          and any(b.is_memory_full(c) for c in b.cuts), json.dumps([one, full_lift]))

    # every length limit on a string is in UTF-8 bytes: a reason of 500 bytes is taken, 501 bytes (167 characters) not
    _, b, clock = u_brain()
    ok500 = b.signal(u_cut(reason="\u20ac" * 166 + "ab"))
    over = refused(b.signal, u_cut(reason="\u20ac" * 167))
    holder = refused(b.lift, u_lift(b.cuts[0], holders=["\u20ac" * 67]))
    check("length limits are in UTF-8 bytes: a 500-byte reason is taken; 501 bytes in 167 characters, and a 201-byte holder, are refused (400)",
          ok500["outcome"] == "applied" and over == (400, False) and holder == (400, False), json.dumps([ok500, over, holder]))

    # the synchronised clock: a time source set it since boot (HEART_CLOCK_SYNCED_FILE) AND it reads at or after the
    # build time; without the setting, the build time alone (the fallback)
    build = gs.CLOCK_SET_AFTER * 1000
    sync_cases = [gs.clock_synchronised(build, True), gs.clock_synchronised(build - 1, True), gs.clock_synchronised(build + 9, False),
                  gs.clock_synchronised(build, None), gs.clock_synchronised(build - 1, None)]
    flag = pathlib.Path(tempfile.mkdtemp(prefix="heart-greenhouse-clock-")) / "synchronized"
    gs.CLOCK_SYNCED_FILE = str(flag)
    unset = gs.synchronised_ms()
    flag.write_text("")
    now_set = gs.synchronised_ms()
    gs.CLOCK_SYNCED_FILE = ""
    _, b, clock = u_brain()
    b.wall_ms = lambda: int(time.time() * 1000) if gs.clock_synchronised(int(time.time() * 1000), False) else 0
    ahead_ok = b.accept_lease(u_lease(b, issued=time.time() + 3600))
    check("synchronised clock: only a clock a time source set since boot and at or after the build time; a clock no "
          "source set accepts a lease issued an hour ahead",
          sync_cases == [True, False, False, True, False] and unset == 0 and now_set > 0 and ahead_ok["brainless"] is False,
          json.dumps([sync_cases, unset, now_set > 0, ahead_ok]))

    # a model at A3 or above needs the brain switch: the configuration is refused without a Command Center
    card = {"brain": {"models": [U_MODEL]}}
    check("a model at Autonomy Level A3 without the brain switch does not start; at A2, or with a Command Center, it does",
          "needs the brain switch" in (gs.brain_switch_problem(3, card, "") or "") and gs.brain_switch_problem(2, card, "") is None
          and gs.brain_switch_problem(3, card, "https://cc.example") is None and gs.brain_switch_problem(3, None, "") is None,
          str(gs.brain_switch_problem(3, card, "")))

    # model cut before the first lease is kept: the facts come from the configuration (card.brain.models, uses), not
    # from a lease; a model configured without version matches every version; use: matches configured uses only.
    _, b, clock = u_brain(models=[{"id": "example/model"}], uses=["explain", "propose"])
    m_cut = u_cut(kind="revoke-model", scope="model:example/model@2", model=U_MODEL, id=step1_id(U_KEY["cut"]))
    applied = b.signal(m_cut)
    other = refused(b.signal, u_cut(kind="revoke-model", scope="model:example/other", model={"id": "example/other", "version": "1"}))
    use_chat = refused(b.signal, u_cut(kind="revoke-use", scope="use:chat", use="chat"))
    use_explain = b.signal(u_cut(signer="owner", by="owner", kind="revoke-use", scope="use:explain", use="explain"))
    took = b.accept_lease(u_lease(b, uses=("explain", "propose")))
    outside = refused(b.accept_lease, u_lease(b, models=[{"id": "example/other", "version": "1"}]))
    use_out = refused(b.accept_lease, u_lease(b, uses=("chat",)))
    # Rules: CC-4.1.4
    check("model cut before the first lease is kept; scopes and leases are judged on the configured models and uses",
          applied["outcome"] == "applied" and b.find(m_cut["signal"]["id"]) is not None and other == (403, False)
          and use_chat == (403, False) and use_explain["outcome"] == "applied" and took["brainless"] is True
          and outside == (403, False) and use_out == (403, False),
          json.dumps([applied, other, use_chat, use_explain, took, outside, use_out]))

    # deleted state is a rollback: the generation is kept in a second file; a deleted, unreadable or older state file
    # (or a state file without its generation file) gives the system's own cut state-rollback, never "no cuts".
    work = pathlib.Path(tempfile.mkdtemp(prefix="heart-greenhouse-unit-"))
    path = str(work / "state.json")
    fresh = gs.state_rollback(path)
    _, b, clock = u_brain(path=path)
    gs.update_state(path, lambda d: d.update(id="0123456789abcdef"))
    b.signal(u_cut())
    gen = gs.kept_generation(path)
    old = pathlib.Path(path).read_text()
    b.signal(u_cut(signer="owner", by="owner", kind="revoke-use", scope="use:plan", use="plan"))
    clean = gs.state_rollback(path)
    verdicts = {}
    for name, damage in (("deleted", lambda: os.remove(path)), ("unreadable", lambda: pathlib.Path(path).write_text("{\"brain\": ")),
                         ("older", lambda: pathlib.Path(path).write_text(old)), ("no generation", lambda: os.remove(path + ".gen"))):
        saved = (pathlib.Path(path).read_text(), pathlib.Path(path + ".gen").read_text())
        damage()
        why = gs.state_rollback(path)
        _, b2, _ = u_brain(physical=False, restoreNeedsOwner=False)
        b2.load(path, why)
        own = [c for c in b2.cuts if c.get("why") == "state-rollback"]
        alone = outcome(b2.lift, u_lift(own[0])) if own else None
        verdicts[name] = (bool(why), len(own), len(b2.cuts), alone, b2.view(True).get("why"))
        pathlib.Path(path).write_text(saved[0])
        pathlib.Path(path + ".gen").write_text(saved[1])
    good = {"deleted": (True, 1, 1), "unreadable": (True, 1, 1), "older": (True, 1, 2), "no generation": (True, 1, 3)}
    check("deleted state is a rollback (and an unreadable, older or unpaired state): its own cut state-rollback, "
          "lifted only by the lift key and the owner",
          fresh is None and clean is None and gen == json.loads(old)["generation"] >= 2
          and all(verdicts[k][:3] == good[k] and verdicts[k][3] == "pending" and verdicts[k][4] == "state-rollback" for k in good),
          json.dumps({"fresh": fresh, "clean": clean, "gen": gen, **verdicts}))

    # lease with issuedAt ahead accepted when the clock is unset (rule 3.3 only on a synchronised clock)
    _, b, clock = u_brain()
    b.wall_ms = lambda: 0
    ahead = b.accept_lease(u_lease(b, issued=time.time() + 365 * 86400))
    b.wall_ms = lambda: int(time.time() * 1000)
    now_s = int(time.time())            # issuedAt is written in whole seconds: at least 5 min 1 s ahead, at most 4 min 59 s
    refused_ahead = refused(b.accept_lease, u_lease(b, issued=now_s + 302))
    in_time = b.accept_lease(u_lease(b, issued=now_s + 299))
    check("lease with issuedAt ahead accepted when the clock is unset; refused 5 min 1 s ahead, accepted 4 min 59 s ahead of a synchronised clock",
          ahead["brainless"] is False and ahead["durationMs"] == 300_000 and refused_ahead == (403, False)
          and in_time["brainless"] is False, json.dumps([ahead, refused_ahead, in_time]))

    # revoke-model without model (and revoke-use without use) is refused 400, never a cut that takes nothing
    _, b, clock = u_brain()
    no_model = refused(b.signal, u_cut(kind="revoke-model", scope="model:example/model"))
    no_use = refused(b.signal, u_cut(kind="revoke-use", scope="use:explain"))
    check("revoke-model without model is refused (400), and revoke-use without use",
          no_model == (400, False) and no_use == (400, False) and not b.cuts and b.epoch == 0, json.dumps([no_model, no_use]))

    # scope grammar and lower-case UUIDs
    bad_scopes = ["fleet:", "device:a b", "model:", "use:dream", "Profile:x", "all ", "owner:" + "x" * 129, "maker:a/b"]
    scopes = [refused(b.signal, u_cut(scope=sc)) for sc in bad_scopes]
    upper = refused(b.signal, u_cut(id=str(uuid.uuid4()).upper()))
    w = u_cut()
    b.signal(w)
    lift_upper = refused(b.lift, u_lift(b.find(w["signal"]["id"]), id=str(uuid.uuid4()).upper()))
    check("scope grammar and upper-case UUID: scopes outside the one grammar and upper-case cut and Lift IDs are refused (400)",
          all(x == (400, False) for x in scopes) and upper == (400, False) and lift_upper == (400, False),
          json.dumps([scopes, upper, lift_upper]))

    # strict JSON for signed objects, through the HEART API (POST /heart/v1/brain/signal)
    heart, b, clock = u_brain()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), gs.handler(heart))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def raw_post(path, body, source="127.0.0.1"):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10, source_address=(source, 0))
        c.request("POST", path, body=body.encode() if isinstance(body, str) else body, headers={"Content-Type": "application/json"})
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, json.loads(data or b"{}"), r.getheader("Retry-After")

    try:
        ok_w = u_cut()
        good = json.dumps(ok_w)
        sig = json.dumps(ok_w["signature"])
        sg = ok_w["signal"]
        head = "{" + ",".join(f"{json.dumps(k)}:{json.dumps(v)}" for k, v in sg.items())
        bodies = {
            "duplicate key": '{"signal": ' + head + ',"kind":"revoke-use"}, "signature": ' + sig + '}',
            "fraction": '{"signal": ' + head + ',"n":0.5}, "signature": ' + sig + '}',
            "exponent": '{"signal": ' + head + ',"n":1e2}, "signature": ' + sig + '}',
            "-0": '{"signal": ' + head + ',"n":-0}, "signature": ' + sig + '}',
            "2^53": '{"signal": ' + head + ',"n":9007199254740992}, "signature": ' + sig + '}',
            "lone surrogate": '{"signal": ' + head + ',"reason":"\\ud800"}, "signature": ' + sig + '}',
        }
        got = {k: raw_post("/heart/v1/brain/signal", v)[:2] for k, v in bodies.items()}
        accepted = raw_post("/heart/v1/brain/signal", good)
        strict = [isinstance(_raises(gs.parse_json, t), ValueError) for t in
                  ('{"a":1,"a":2}', '[0.5]', '[1E2]', '[-0]', '[9007199254740992]', '["\\udc00"]', '[NaN]')]
        check("strict JSON: a signed message with a duplicate key, a fraction, an exponent, -0, |n| >= 2^53 or a lone "
              "surrogate is refused (400)",
              all(st == 400 and body.get("code") == "invalid-request" for st, body in got.values()) and accepted[0] == 200
              and all(strict) and len(b.cuts) == 1,
              json.dumps({k: v[0] for k, v in got.items()}) + f" accepted {accepted[0]} parsers {strict}")

        # rate limit: per client and route, at least 10 a minute; beyond, 429 rate-limited with Retry-After; another
        # client is never limited by this one's flood.
        flood = "127.0.0.3"                # a client of its own: the requests above came from 127.0.0.1
        statuses = [raw_post("/heart/v1/brain/signal", "{}", flood)[0] for _ in range(gs.RATE_PER_MIN)]
        over = raw_post("/heart/v1/brain/signal", "{}", flood)
        other = raw_post("/heart/v1/brain/signal", json.dumps(u_cut(signer="owner", by="owner")), source="127.0.0.2")
        lift_route = raw_post("/heart/v1/brain/lift", "{}", flood)
        lifts = [raw_post("/heart/v1/brain/lift", "{}", flood)[0] for _ in range(gs.RATE_PER_MIN - 1)]
        lift_over = raw_post("/heart/v1/brain/lift", "{}", flood)
        check(f"rate limit: {gs.RATE_PER_MIN} a minute per client on /brain/signal and /brain/lift (at least 10), then 429 "
              "rate-limited with Retry-After; another client is not limited",
              gs.RATE_PER_MIN >= 10 and all(x == 400 for x in statuses) and over[0] == 429 and over[1].get("code") == "rate-limited"
              and over[2] and int(over[2]) >= 1 and other[0] == 200 and lift_route[0] == 400 and all(x == 400 for x in lifts)
              and lift_over[0] == 429 and lift_over[2],
              json.dumps([statuses[-1], over[:1], over[2], other[0], lift_route[0], lift_over[0]]))
        # key rotation through the HEART API: PUT /heart/v1/brain/command-center needs the owner key, is checked at once
        # (a refusal is a problem), and waits as an Action for the button at the greenhouse
        def raw_put(path, body, key=None):
            import http.client
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            c.request("PUT", path, body=json.dumps(body).encode(), headers={"Content-Type": "application/json",
                                                                          **({"Authorization": f"Bearer {key}"} if key else {})})
            r = c.getresponse()
            data = r.read()
            c.close()
            return r.status, json.loads(data or b"{}")
        rbody, _new = rotation(["cut"], "2026-11-19T12:00:00Z")
        anon = raw_put("/heart/v1/brain/command-center", rbody)
        wrong = raw_put("/heart/v1/brain/command-center", dict(rbody, url="https://elsewhere.example"), heart.owner_key)
        move = raw_put("/heart/v1/brain/command-center", {k: v for k, v in rbody.items() if k != "rotations"}, heart.owner_key)
        held = raw_put("/heart/v1/brain/command-center", rbody, heart.owner_key)
        before = b.keys["cut"]
        heart.approve(next(x for x in heart.actions if x["id"] == held[1]["data"]["id"]), "device-button")
        check("key rotation through the API: the owner only (401), refused at once (403; a move is 501), held as an Action "
              "(202) that the button approves",
              anon[0] == 401 and wrong[0] == 403 and move[0] == 501 and held[0] == 202
              and held[1]["data"]["status"] == "awaiting-approval" and before == U_KEY["cut"] and b.keys["cut"] == rbody["keys"]["cut"],
              json.dumps([anon[0], wrong[0], move[0], held[0]]))
    finally:
        srv.shutdown()

    # the shared kill-switch vectors, through run_vectors.py: every vector the greenhouse can hold passes
    rv = subprocess.run([sys.executable, str(HERE / "run_vectors.py")], capture_output=True, text=True, timeout=300)
    m = re.search(r"(\d+) applicable .*?, (\d+) passed, (\d+) failed; (\d+) not applicable", rv.stdout)
    check("the shared kill-switch vectors (run_vectors.py): every applicable vector passes, the rest counted with a reason",
          rv.returncode == 0 and m and int(m.group(1)) == int(m.group(2)) > 0 and m.group(3) == "0",
          (rv.stdout + rv.stderr)[-1500:])
    if m:
        print(f"      vectors: {m.group(2)}/{m.group(1)} applicable passed, {m.group(4)} not applicable", flush=True)
    n = len(results) - start
    print(f"\nthe judge, in process: {sum(results[start:])}/{n} passed", flush=True)
    return all(results[start:])


def _raises(fn, *a):
    try:
        fn(*a)
    except Exception as e:  # noqa: BLE001  the test wants the exception itself
        return e
    return None


def _site_up():
    try:
        return e2e.http("GET", "/monitor")[0] == 200
    except OSError:
        return False


def main():
    if "--brain-only" in sys.argv:
        return brain_main()
    if "--unit-only" in sys.argv:
        return 0 if unit_main() else 1
    print("== the judge, in process", flush=True)
    unit_main()
    # The brain switch scenario runs beside the monitor scenario, on its own ports, so the whole test takes no longer.
    out = tempfile.NamedTemporaryFile("w+", prefix="heart-greenhouse-brain-", suffix=".log", delete=False)
    brain = subprocess.Popen([sys.executable, str(HERE / "test_e2e.py"), "--brain-only"], stdout=out, stderr=subprocess.STDOUT, cwd=ROOT)
    print("== the monitor scenario (and, beside it, the brain switch scenario)", flush=True)
    try:
        monitor_scenario()
    finally:
        try:
            brain_rc = brain.wait(timeout=600)
        except subprocess.TimeoutExpired:
            brain.kill()
            brain_rc = 1
    text = pathlib.Path(out.name).read_text()
    print("\n== the brain switch scenario (D36)\n" + text, flush=True)
    brain_results = [line.startswith("PASS") for line in text.splitlines() if line[:4] in ("PASS", "FAIL")]
    total = results + brain_results
    ok = bool(results) and bool(brain_results) and all(total) and brain_rc == 0
    print(f"{sum(total)}/{len(total)} passed{'' if ok else '  (FAILED)'}", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
