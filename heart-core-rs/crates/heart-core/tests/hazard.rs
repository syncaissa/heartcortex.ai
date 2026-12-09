//! Hazardous Actions (API Standard 6.3 rule 6; Part 6, Section 9.3) and the
//! `safety` module (13.2 rule 25; Part 6, Section 9.4). Part 9: P6-HAZ-ARM,
//! P6-HAZ-NOAUTO, P6-PRECOND, P6-TWO-PERSON, P6-STOP-PASS, P6-STOP-NORELEASE.
use heart_core::{Caller, Config, Core, Effect, Kind, Level, Request, Step};
use serde_json::{json, Value};

const T0: u64 = 1_794_000_000_000;
const LIFT: &str = "com.example.robot.lift";
const DRIVE: &str = "com.example.robot.drive";
const PEOPLE: &str = "com.example.zone.people";

fn person(name: &str) -> Caller {
    Caller {
        principal: Some(name.to_string()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: [
            "heart.read",
            "heart.operate",
            "heart.invoke",
            "heart.approve",
            "heart.tend",
            "heart.admin",
            "heart.configure",
        ]
        .iter()
        .map(ToString::to_string)
        .collect(),
        presence: None,
        local: false,
        qualifications: vec!["forklift".to_string()],
    }
}

fn unqualified(name: &str) -> Caller {
    Caller { qualifications: Vec::new(), ..person(name) }
}

fn with_kind(kind: Kind) -> Caller {
    Caller { kind, ..person("auto") }
}

fn lift(two: bool) -> Value {
    json!({"name": LIFT, "kind": "command", "title": "Lift a pallet", "description": "Raise the forks with a pallet.",
        "inputSchema": {"type": "object", "additionalProperties": false, "properties": {"heightCm": {"type": "integer", "minimum": 0, "maximum": 200}}},
        "risk": "hazardous", "privacy": "internal", "physical": true, "callers": ["human", "ai", "peer", "rule"],
        "preconditions": [{"signal": PEOPLE, "op": "==", "value": 0}],
        "approvalsRequired": if two { 2 } else { 1 }, "requiresQualification": ["forklift"],
        "native": {"protocol": "modbus-tcp", "target": "unit:3", "request": {"function": 6, "register": 7, "value": "{{arguments.heightCm}}"}}})
}

fn drive() -> Value {
    json!({"name": DRIVE, "kind": "command", "title": "Drive", "description": "Drive to an aisle.",
        "inputSchema": {"type": "object", "additionalProperties": false, "properties": {"aisle": {"type": "integer"}}},
        "risk": "write", "privacy": "internal", "physical": true, "callers": ["human", "ai", "peer", "rule"],
        "riskWhen": [{"when": {"signal": PEOPLE, "op": ">", "value": 0}, "risk": "hazardous"}],
        "native": {"protocol": "modbus-tcp", "target": "unit:3", "request": {"function": 6, "register": 9, "value": "{{arguments.aisle}}"}}})
}

fn people() -> Value {
    json!({"name": PEOPLE, "kind": "property", "title": "People in the zone", "description": "From the safety scanner.",
        "valueSchema": {"type": "integer"}, "privacy": "internal",
        "native": {"protocol": "modbus-tcp", "request": {"function": 3, "register": 100, "count": 1}}})
}

fn core(two: bool) -> Core {
    let mut cfg = Config::example();
    let mut m: Vec<Value> = cfg.card["modules"].as_array().cloned().unwrap_or_default();
    m.push(json!("safety"));
    m.push(json!("batch"));
    cfg.card["modules"] = json!(m);
    cfg.card["limits"] = json!({"armWindowSec": 30});
    cfg.custom = vec![lift(two), drive(), people()];
    Core::new(cfg, [4; 32], T0).unwrap()
}

fn done(step: Step) -> heart_core::Response {
    match step {
        Step::Done(r) => r,
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
    }
}

static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
fn post(path: &str, body: Value, caller: Caller) -> Request {
    let k = format!("haz-key-{:08}", NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed));
    Request::json("POST", path, &body, caller).with_key(&k)
}

fn invoke(core: &mut Core, cap: &str, args: Value, caller: Caller, now: u64) -> Step {
    core.api(post(&format!("/heart/v1/capabilities/{cap}/invoke"), json!({"arguments": args}), caller), now)
}

fn action(core: &mut Core, id: &str, now: u64) -> Value {
    done(core.api(Request::get(&format!("/heart/v1/actions/{id}"), person("viewer")), now)).json()["data"].clone()
}

fn proved(core: &mut Core, id: &str, who: Caller, now: u64) -> Caller {
    let mut c = who;
    c.presence = action(core, id, now)["digest"].as_str().map(ToString::to_string);
    c
}

/// Answers a live read of the people count.
fn read(core: &mut Core, step: Step, count: i64, now: u64) -> Step {
    let Step::Effect { token, effect: Effect::Native { native } } = step else {
        panic!("expected a live read, got {step:?}")
    };
    assert_eq!(native["request"]["function"], 3, "a read");
    core.resume(token, Ok(json!({"value": count})), now)
}

fn approve(core: &mut Core, id: &str, who: Caller, now: u64) -> Step {
    let me = proved(core, id, who, now);
    core.api(
        Request::json("POST", &format!("/heart/v1/actions/{id}/decision"), &json!({"decision": "approve"}), me),
        now,
    )
}

fn execute(core: &mut Core, id: &str, who: Caller, now: u64) -> Step {
    let me = proved(core, id, who, now);
    core.api(
        Request::json("POST", &format!("/heart/v1/actions/{id}/execute"), &json!({"presence": {}}), me)
            .with_key(&fresh_key()),
        now,
    )
}

/// An AI asks for a lift: it waits for a person.
fn waiting_lift(c: &mut Core, now: u64) -> String {
    let r = done(invoke(c, LIFT, json!({"heightCm": 120}), with_kind(Kind::Ai), now));
    assert_eq!(r.status, 202, "{}", String::from_utf8_lossy(&r.body));
    let d = r.json()["data"].clone();
    assert_eq!((d["status"].as_str(), d["risk"].as_str()), (Some("awaiting-approval"), Some("hazardous")));
    d["id"].as_str().unwrap().to_string()
}

/// Approves and arms, answering the precondition read with `count`.
fn arm(c: &mut Core, id: &str, who: Caller, count: i64, now: u64) -> heart_core::Response {
    let step = approve(c, id, who, now);
    done(read(c, step, count, now))
}

#[test]
fn approval_arms_and_only_the_same_person_fires_in_time() {
    let mut c = core(false);
    let id = waiting_lift(&mut c, T0);
    let r = arm(&mut c, &id, person("alice"), 0, T0 + 10);
    assert_eq!(r.status, 202, "{}", String::from_utf8_lossy(&r.body));
    let a = r.json()["data"].clone();
    assert_eq!(a["status"], "armed", "approval arms; nothing is sent: {a}");
    assert!(a["armedUntil"].is_string() && a["wouldSend"]["request"]["register"] == 7, "{a}");
    // Another person cannot fire it.
    let r = done(execute(&mut c, &id, person("bob"), T0 + 20));
    assert_eq!((r.status, r.json()["code"].as_str()), (403, Some("capability-not-allowed")));
    // Without fresh proof, not even the same person.
    let r = done(
        c.api(
            Request::json("POST", &format!("/heart/v1/actions/{id}/execute"), &json!({}), person("alice"))
                .with_key(&fresh_key()),
            T0 + 30,
        ),
    );
    assert_eq!((r.status, r.json()["code"].as_str()), (403, Some("presence-required")));
    // The same person, in time: preconditions are read again, then it is sent.
    let step = execute(&mut c, &id, person("alice"), T0 + 40);
    let step = read(&mut c, step, 0, T0 + 40);
    let Step::Effect { effect: Effect::Native { native }, .. } = step else { panic!("expected the lift to be sent") };
    assert_eq!(native["request"]["register"], 7);
}

#[test]
fn an_arm_lapses_after_its_window() {
    let mut c = core(false);
    let id = waiting_lift(&mut c, T0);
    arm(&mut c, &id, person("alice"), 0, T0);
    let r = done(execute(&mut c, &id, person("alice"), T0 + 30_000));
    assert_eq!((r.status, r.json()["code"].as_str()), (409, Some("arm-expired")));
    assert_eq!(action(&mut c, &id, T0 + 30_001)["status"], "expired");
}

#[test]
fn a_persons_own_hazardous_request_is_armed_by_its_proof_and_still_fired() {
    let mut c = core(false);
    let aid = "0f1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f71";
    let card = done(c.api(Request::get("/heart/v1/card", person("x")), T0)).json();
    let args = json!({"heightCm": 50});
    let canon = json!({"system": card["data"]["system"]["id"], "id": aid, "operation": LIFT, "arguments": args, "physical": true});
    let mut me = person("alice");
    me.presence = Some(heart_core::brain::digest(&canon));
    let step = c.api(
        post(&format!("/heart/v1/capabilities/{LIFT}/invoke"), json!({"arguments": args, "actionId": aid}), me),
        T0,
    );
    let r = done(read(&mut c, step, 0, T0));
    assert_eq!(r.json()["data"]["status"], "armed", "{}", String::from_utf8_lossy(&r.body));
    let step = execute(&mut c, aid, person("alice"), T0 + 5);
    assert!(matches!(read(&mut c, step, 0, T0 + 5), Step::Effect { effect: Effect::Native { .. }, .. }));
}

#[test]
fn hazardous_is_never_automatic() {
    let mut c = core(false);
    let r = done(invoke(&mut c, LIFT, json!({"heightCm": 10}), with_kind(Kind::Rule), T0));
    assert_eq!((r.status, r.json()["code"].as_str()), (403, Some("capability-not-allowed")));
    // No allowlist entry, batch or Proposal may name it.
    let r = done(c.api(
        Request::json(
            "PUT",
            "/heart/v1/tending/allowlist",
            &json!({"allowlist": [{"target": LIFT, "initiators": ["rule"]}]}),
            person("owner"),
        ),
        T0,
    ));
    assert_eq!(r.status, 400, "{}", String::from_utf8_lossy(&r.body));
    let r = done(c.api(
        post("/heart/v1/batch", json!({"requests": [{"method": "POST", "path": format!("/heart/v1/capabilities/{LIFT}/invoke"), "body": {"arguments": {}}}]}), person("owner")),
        T0,
    ));
    assert_eq!(r.status, 400, "{}", String::from_utf8_lossy(&r.body));
    let r = done(c.api(
        post(
            "/heart/v1/tending/proposals",
            json!({"target": LIFT, "arguments": {"heightCm": 10}, "basis": "x",
            "expect": [{"signal": PEOPLE, "op": "==", "value": 0}]}),
            Caller { kind: Kind::Ai, scopes: vec!["heart.propose".to_string()], ..person("brain") },
        ),
        T0,
    ));
    assert_eq!(r.status, 400, "{}", String::from_utf8_lossy(&r.body));
    // A target that is hazardous only at times may be allowlisted, but a Playbook
    // run while it is hazardous is refused (no people read yet: unknown holds).
    let r = done(c.api(
        Request::json("PUT", "/heart/v1/tending/allowlist", &json!({"allowlist": [{"target": DRIVE, "initiators": ["human"], "envelope": {"arguments": {"aisle": {"min": 0, "max": 20}}}}]}), person("owner")),
        T0,
    ));
    assert!(r.status < 300, "{}", String::from_utf8_lossy(&r.body));
    let r = done(invoke(&mut c, DRIVE, json!({"aisle": 2}), with_kind(Kind::Rule), T0));
    assert_eq!((r.status, r.json()["code"].as_str()), (403, Some("capability-not-allowed")));
}

#[test]
fn a_failed_or_unreadable_precondition_refuses_arming_and_firing() {
    let mut c = core(false);
    let id = waiting_lift(&mut c, T0);
    let r = arm(&mut c, &id, person("alice"), 1, T0);
    assert_eq!((r.status, r.json()["code"].as_str()), (409, Some("precondition-failed")));
    assert_eq!(action(&mut c, &id, T0)["status"], "refused");
    // Unreadable counts as failed.
    let id = waiting_lift(&mut c, T0);
    let step = approve(&mut c, &id, person("alice"), T0);
    let Step::Effect { token, .. } = step else { panic!() };
    let r = done(c.resume(token, Err("no answer".to_string()), T0));
    assert_eq!((r.status, r.json()["code"].as_str()), (409, Some("precondition-failed")));
    // Holds at arming, fails at firing: the Action ends failed and nothing is sent.
    let id = waiting_lift(&mut c, T0);
    arm(&mut c, &id, person("alice"), 0, T0);
    let step = execute(&mut c, &id, person("alice"), T0 + 1);
    let r = done(read(&mut c, step, 2, T0 + 1));
    assert_eq!((r.status, r.json()["code"].as_str()), (409, Some("precondition-failed")));
    assert_eq!(action(&mut c, &id, T0 + 2)["status"], "failed");
}

#[test]
fn two_people_each_with_proof_and_the_second_fires() {
    let mut c = core(true);
    let id = waiting_lift(&mut c, T0);
    let r = done(approve(&mut c, &id, person("alice"), T0));
    assert_eq!(r.status, 202);
    assert_eq!(action(&mut c, &id, T0)["status"], "awaiting-approval", "one approval is not enough");
    let r = done(approve(&mut c, &id, person("alice"), T0 + 1));
    assert_eq!(r.status, 403, "the same person twice");
    let r = arm(&mut c, &id, person("bob"), 0, T0 + 2);
    assert_eq!(r.json()["data"]["status"], "armed", "{}", String::from_utf8_lossy(&r.body));
    assert_eq!(done(execute(&mut c, &id, person("alice"), T0 + 3)).status, 403, "the second approver fires");
    let step = execute(&mut c, &id, person("bob"), T0 + 4);
    assert!(matches!(read(&mut c, step, 0, T0 + 4), Step::Effect { effect: Effect::Native { .. }, .. }));
}

#[test]
fn qualifications_are_needed_to_ask_approve_and_fire() {
    let mut c = core(false);
    let r = done(invoke(&mut c, LIFT, json!({"heightCm": 1}), unqualified("carl"), T0));
    assert_eq!((r.status, r.json()["code"].as_str()), (403, Some("not-qualified")));
    let id = waiting_lift(&mut c, T0);
    let r = done(approve(&mut c, &id, unqualified("dora"), T0));
    assert_eq!((r.status, r.json()["code"].as_str()), (403, Some("not-qualified")));
}

#[test]
fn risk_rises_with_the_situation_and_is_checked_again_before_sending() {
    let mut c = core(false);
    // Nothing known about people: counts as present, so driving is hazardous.
    let r = done(invoke(&mut c, DRIVE, json!({"aisle": 3}), with_kind(Kind::Ai), T0));
    assert_eq!(r.json()["data"]["risk"], "hazardous");
    // Once the zone is read empty, the same request is a physical write.
    let step = c.api(Request::get(&format!("/heart/v1/properties/{PEOPLE}"), person("x")), T0);
    let Step::Effect { token, .. } = step else { panic!() };
    done(c.resume(token, Ok(json!({"value": 0})), T0));
    let r = done(invoke(&mut c, DRIVE, json!({"aisle": 3}), with_kind(Kind::Ai), T0 + 1));
    let a = r.json()["data"].clone();
    assert_eq!((a["risk"].as_str(), a["status"].as_str()), (Some("write"), Some("awaiting-approval")), "{a}");
    // A person approves it as a write; then someone walks in: refused before sending.
    let id = a["id"].as_str().unwrap().to_string();
    let step = approve(&mut c, &id, person("alice"), T0 + 2);
    let r = done(read(&mut c, step, 1, T0 + 2));
    assert_eq!((r.status, r.json()["code"].as_str()), (409, Some("precondition-failed")));
}

#[test]
fn a_stop_request_always_goes_through() {
    let mut c = core(false);
    // Autonomy stopped, the system failing: a stop request still goes to the controller.
    done(c.api(post("/heart/v1/tending/stop", json!({}), person("x")), T0));
    c.raise("system.main-function-lost", "critical", None, Some("down"));
    let mut op = person("operator");
    op.scopes = vec!["heart.operate".to_string()];
    let step = c.api(
        Request::json("POST", "/heart/v1/safety/stop", &json!({"category": 0, "reason": "tote in aisle"}), op),
        T0,
    );
    let Step::Effect { token, effect: Effect::Safety { request } } = step else {
        panic!("passed on at once: {step:?}")
    };
    assert_eq!((request["action"].as_str(), request["category"].as_u64()), (Some("stop"), Some(0)));
    let r = done(c.resume(token, Ok(json!({"ok": true, "controller": "Stopped in 0.4 s"})), T0));
    let s = r.json()["data"].clone();
    assert_eq!((s["stopped"].as_bool(), s["heartStop"]["state"].as_str()), (Some(true), Some("stopped")), "{s}");
    // The public view shows only that it is stopped.
    let p = done(c.api(Request::get("/heart/v1/safety", Caller::anonymous()), T0)).json()["data"].clone();
    assert_eq!(p["stopped"], true);
    assert!(p.get("heartStop").is_none(), "{p}");
}

#[test]
fn heart_never_releases_the_safety_systems_stops() {
    let mut c = core(false);
    let op = person("operator");
    let Step::Effect { token, .. } = c.api(Request::json("POST", "/heart/v1/safety/stop", &json!({}), op.clone()), T0)
    else {
        panic!()
    };
    done(c.resume(token, Ok(json!({"ok": true})), T0));
    c.safety_state(&json!({"estop": true}), T0);
    let r = done(c.api(post("/heart/v1/safety/release", json!({}), op.clone()), T0));
    assert_eq!((r.status, r.json()["code"].as_str()), (409, Some("conflict")));
    c.safety_state(&json!({"estop": false, "protectiveStop": {"active": true, "source": "scanner"}}), T0);
    let r = done(c.api(post("/heart/v1/safety/release", json!({}), op.clone()), T0));
    assert_eq!(r.status, 409);
    // With only HEART's own stop left, release is hazardous: armed, then fired.
    c.safety_state(&json!({"protectiveStop": {"active": false}}), T0);
    let r = done(c.api(post("/heart/v1/safety/release", json!({}), with_kind(Kind::Ai)), T0));
    assert_eq!(r.status, 202);
    let id = r.json()["data"]["id"].as_str().unwrap().to_string();
    let r = done(approve(&mut c, &id, person("alice"), T0));
    assert_eq!(r.json()["data"]["status"], "armed");
    let step = execute(&mut c, &id, person("alice"), T0 + 1);
    let Step::Effect { token, effect: Effect::Safety { request } } = step else { panic!("{step:?}") };
    assert_eq!(request["action"], "release");
    let r = done(c.resume(token, Ok(json!({"ok": true})), T0 + 1));
    assert!(r.status < 300, "{}", String::from_utf8_lossy(&r.body));
    assert_eq!(
        done(c.api(Request::get("/heart/v1/safety", person("x")), T0 + 2)).json()["data"]["heartStop"]["state"],
        "released"
    );
}

/// A fresh Idempotency-Key: `/serve` and firing need one (HC 4.4.3(3)).
fn fresh_key() -> String {
    static N: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    format!("fresh-key-{:08}", N.fetch_add(1, std::sync::atomic::Ordering::Relaxed))
}
