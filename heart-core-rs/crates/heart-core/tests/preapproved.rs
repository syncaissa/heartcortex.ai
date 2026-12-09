//! Pre-approved hazardous steps of a mission (API Standard 13.2 rule 26.9;
//! Part 8, Sections 2, 3 and 5; Part 9 P6-MISSION-PREAPPROVED): only under a
//! profile that selects them, two people approve the step's own Action after
//! a simulation, and the mission fires it at its time, inside its window,
//! once, only if it still may.
use heart_core::time::rfc3339;
use heart_core::{Caller, Config, Core, Effect, Kind, Level, Request, Step};
use serde_json::{json, Value};

const T0: u64 = 1_794_000_000_000;
const AT: u64 = T0 + 600_000;
const WINDOW: u64 = 300;
const SWITCH: &str = "POST /heart/v1/redundancy/radio-b/switch-to";

fn person(name: &str) -> Caller {
    Caller {
        principal: Some(name.to_string()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: ["heart.read", "heart.operate", "heart.invoke", "heart.approve", "heart.tend", "heart.admin"]
            .iter()
            .map(ToString::to_string)
            .collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

fn defs() -> Vec<Value> {
    vec![
        json!({"name": "com.example.rover.pyro", "kind": "command", "title": "Fire the seal", "description": "Fires the sample tube's seal.",
            "inputSchema": {"type": "object"}, "risk": "hazardous", "privacy": "internal", "physical": true, "callers": ["human"],
            "requiresQualification": ["rover-systems"],
            "native": {"protocol": "modbus-tcp", "target": "unit:3", "request": {"function": 6, "register": 7, "value": 1}}}),
        json!({"name": "com.example.rover.drive", "kind": "command", "title": "Drive", "description": "Drives.",
            "inputSchema": {"type": "object"}, "risk": "write", "privacy": "internal", "physical": true, "callers": ["human", "rule"],
            "native": {"protocol": "modbus-tcp", "target": "unit:3", "request": {"function": 6, "register": 2, "value": 1}}}),
        json!({"name": "com.example.rover.snr", "kind": "property", "title": "Radio B signal", "description": "Radio B's signal to noise, dB.",
            "valueSchema": {"type": "number"}, "privacy": "internal",
            "native": {"protocol": "modbus-tcp", "request": {"function": 3, "register": 50, "count": 1}}}),
    ]
}

const SPACE_MODULES: &[&str] = &[
    "control",
    "properties",
    "custom",
    "core",
    "authority",
    "safety",
    "mission",
    "power",
    "redundancy",
    "recorder",
    "permits",
];

fn config(profiles: Value, modules: &[&str]) -> Config {
    let mut cfg = Config::example();
    cfg.card["profiles"] = profiles;
    cfg.card["modules"] = json!(modules);
    cfg.card["limits"] = json!({"maxValidSec": 3600, "armWindowSec": 300, "maxLeaseSec": 3600});
    cfg.card["authority"] = json!({"kinds": ["local", "remote", "autonomy"]});
    cfg.custom = defs();
    cfg
}

fn space() -> Core {
    Core::new(config(json!(["space"]), SPACE_MODULES), [9; 32], T0).unwrap_or_else(|e| panic!("refused: {e}"))
}

fn done(step: Step) -> heart_core::Response {
    match step {
        Step::Done(r) => r,
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
    }
}

static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
fn post(path: &str, body: Value, caller: Caller) -> Request {
    let k = format!("pre-key-{:08}", NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed));
    Request::json("POST", path, &body, caller).with_key(&k)
}

fn action(c: &mut Core, id: &str, now: u64) -> Value {
    done(c.api(Request::get(&format!("/heart/v1/actions/{id}"), person("viewer")), now)).json()["data"].clone()
}

fn mission(c: &mut Core, mid: &str, now: u64) -> Value {
    done(c.api(Request::get(&format!("/heart/v1/missions/{mid}"), person("viewer")), now)).json()["data"].clone()
}

/// An approval with proof of presence over `digest`, by `who`.
fn decide_as(c: &mut Core, id: &str, mut who: Caller, digest: &str, body: Value, now: u64) -> heart_core::Response {
    who.presence = Some(digest.to_string());
    done(c.api(Request::json("POST", &format!("/heart/v1/actions/{id}/decision"), &body, who), now))
}

fn approve(c: &mut Core, id: &str, who: &str, now: u64) -> heart_core::Response {
    let digest = action(c, id, now)["digest"].as_str().unwrap_or("").to_string();
    let mut me = person(who);
    me.qualifications = vec!["rover-systems".to_string()];
    decide_as(c, id, me, &digest, json!({"decision": "approve"}), now)
}

fn status_of(r: &heart_core::Response) -> (u16, String) {
    (r.status, r.json()["code"].as_str().unwrap_or("").to_string())
}

fn step(extra: Value) -> Value {
    let mut s = json!({"id": "radio-b", "operation": SWITCH, "body": {"reason": "Radio A loses frames"}, "at": rfc3339(AT),
        "validForSec": WINDOW, "preapproved": true, "onFailure": "skip",
        "preconditions": [{"signal": "com.example.rover.snr", "op": ">=", "value": 6}]});
    for (k, v) in extra.as_object().cloned().unwrap_or_default() {
        if v.is_null() {
            s.as_object_mut().unwrap().remove(&k);
        } else {
            s[k] = v;
        }
    }
    s
}

fn plan(steps: Value) -> Value {
    json!({"title": "Sol 212", "steps": steps, "endsBy": rfc3339(T0 + 7_200_000)})
}

fn plan_with_drive(first: Value) -> Value {
    plan(
        json!([first, {"id": "drive", "capability": "com.example.rover.drive", "at": rfc3339(AT + 1_000_000), "validForSec": 600}]),
    )
}

/// Uploads (as the planner) and approves (as the flight director) a mission.
fn approved(c: &mut Core, body: Value) -> String {
    let r = done(c.api(post("/heart/v1/missions", body, person("planner")), T0));
    assert_eq!(r.status, 202, "{}", String::from_utf8_lossy(&r.body));
    let aid = r.json()["data"]["id"].as_str().unwrap().to_string();
    let r = approve(c, &aid, "director", T0);
    assert!(r.status < 300, "{}", String::from_utf8_lossy(&r.body));
    r.json()["data"]["result"]["id"].as_str().unwrap().to_string()
}

/// Asks the twin to simulate, and answers with `expected` for every step.
fn simulate(c: &mut Core, mid: &str, expected: Value, now: u64) -> Value {
    match c.api(post(&format!("/heart/v1/missions/{mid}/simulate"), json!({}), person("director")), now) {
        Step::Effect { token, effect: Effect::Simulate { mission } } => {
            let n = mission["steps"].as_array().map_or(0, Vec::len);
            let r = done(c.resume(token, Ok(json!({"steps": vec![expected; n]})), now));
            assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
            r.json()["data"].clone()
        }
        other => panic!("simulate: {other:?}"),
    }
}

fn step_action(c: &mut Core, mid: &str, now: u64) -> String {
    mission(c, mid, now)["steps"][0]["actionId"].as_str().expect("the simulation gives the step its Action").to_string()
}

/// A mission with its pre-approved step approved by two people, started.
fn ready(c: &mut Core) -> (String, String) {
    let mid = approved(c, plan_with_drive(step(json!({}))));
    simulate(c, &mid, json!({"ok": true, "prime": "radio-b"}), T0 + 1000);
    let aid = step_action(c, &mid, T0 + 1000);
    assert_eq!(approve(c, &aid, "director", T0 + 2000).status, 202);
    assert_eq!(approve(c, &aid, "systems", T0 + 3000).status, 200);
    let r = done(c.api(post(&format!("/heart/v1/missions/{mid}/start"), json!({}), person("director")), T0 + 4000));
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    (mid, aid)
}

#[derive(Default, Debug)]
struct Sent {
    machine: Vec<String>,
    writes: Vec<u64>,
    freezes: usize,
}

/// Ticks at `now` and answers every effect: property reads with `snr`.
fn run(c: &mut Core, now: u64, snr: f64) -> Sent {
    c.tick(now);
    let mut sent = Sent::default();
    for _ in 0..10 {
        let effects = c.take_effects();
        if effects.is_empty() {
            break;
        }
        for (token, effect) in effects {
            let mut step = Step::Effect { token, effect };
            while let Step::Effect { token, effect } = step {
                step = match effect {
                    Effect::Native { native } if native["request"]["function"] == 3 => {
                        c.resume(token, Ok(json!({"value": snr})), now)
                    }
                    Effect::Native { native } => {
                        sent.writes.push(native["request"]["register"].as_u64().unwrap_or(0));
                        c.resume(token, Ok(json!({})), now)
                    }
                    Effect::Machine { operation, .. } if operation == "postRecorderFreeze" => {
                        sent.freezes += 1;
                        c.resume(token, Ok(json!({"frozen": true})), now)
                    }
                    Effect::Machine { operation, .. } => {
                        sent.machine.push(operation);
                        c.resume(token, Ok(json!({"state": {"prime": "radio-b"}})), now)
                    }
                    other => panic!("{other:?}"),
                };
            }
        }
        c.tick(now);
    }
    sent
}

fn stages(a: &Value) -> Vec<String> {
    a["stages"].as_array().into_iter().flatten().map(|s| s["stage"].as_str().unwrap_or("").to_string()).collect()
}

// ======================================================= only under a profile

/// Rule 26.9.1, Part 8 Section 3 rule 2.6: refused under mobile-robot and
/// with no profile; accepted under space.
#[test]
fn a_pre_approved_step_needs_a_profile_that_selects_it() {
    let robot_modules: Vec<&str> = [
        "control",
        "properties",
        "custom",
        "core",
        "authority",
        "safety",
        "motion",
        "zones",
        "permits",
        "mission",
        "redundancy",
    ]
    .to_vec();
    for (profiles, modules) in [(json!(["mobile-robot"]), robot_modules.as_slice()), (json!([]), SPACE_MODULES)] {
        let mut cfg = config(profiles.clone(), modules);
        cfg.card["limits"] = json!({});
        let mut c = Core::new(cfg, [9; 32], T0).unwrap();
        let r = done(c.api(post("/heart/v1/missions", plan(json!([step(json!({}))])), person("planner")), T0));
        assert_eq!(
            status_of(&r),
            (400, "invalid-request".to_string()),
            "{profiles}: {}",
            String::from_utf8_lossy(&r.body)
        );
        assert!(r.json()["detail"].as_str().unwrap().contains("missions.hazardousSteps"), "{profiles}");
    }
    let mut c = space();
    let r = done(c.api(post("/heart/v1/missions", plan(json!([step(json!({}))])), person("planner")), T0));
    assert_eq!(r.status, 202, "{}", String::from_utf8_lossy(&r.body));
}

/// Rule 26.9.1: hazardous, with at and validForSec within maxValidSec; only
/// a person uploads one.
#[test]
fn a_pre_approved_step_is_hazardous_timed_and_from_a_person() {
    let mut c = space();
    let not_hazardous =
        step(json!({"operation": null, "body": null, "capability": "com.example.rover.drive", "preconditions": null}));
    for (bad, why) in [
        (not_hazardous, "not hazardous"),
        (step(json!({"at": null})), "at"),
        (step(json!({"validForSec": null})), "validForSec"),
        (step(json!({"validForSec": 3601})), "validForSec"),
        (step(json!({"preapproved": "yes"})), "preapproved"),
    ] {
        let r = done(c.api(post("/heart/v1/missions", plan(json!([bad])), person("planner")), T0));
        assert_eq!(status_of(&r), (400, "invalid-request".to_string()), "{why}: {}", String::from_utf8_lossy(&r.body));
    }
    for kind in [Kind::Ai, Kind::Rule, Kind::Peer] {
        let mut who = person("agent");
        who.kind = kind;
        let r = done(c.api(post("/heart/v1/missions", plan(json!([step(json!({}))])), who), T0));
        assert_eq!(status_of(&r), (403, "capability-not-allowed".to_string()), "{kind:?}");
    }
}

// ============================================================ two approvals

/// Rules 26.9.2 and 26.9.4: the simulation gives the step its Action, whose
/// digest covers the step; one approval is not enough; the same person,
/// the initiator, a remote-site proof and an AI are refused; the second
/// person leaves it approved, not armed.
#[test]
fn two_different_people_approve_the_step_after_the_simulation() {
    let mut c = space();
    let mid = approved(&mut c, plan_with_drive(step(json!({}))));
    assert!(mission(&mut c, &mid, T0)["steps"][0]["actionId"].is_null(), "no step Action before a simulation");
    // Only a person simulates it: the simulation creates the step Action.
    for kind in [Kind::Peer, Kind::Ai, Kind::Rule] {
        let mut who = person("ground-station");
        who.kind = kind;
        let r = done(c.api(post(&format!("/heart/v1/missions/{mid}/simulate"), json!({}), who), T0 + 500));
        assert_eq!(status_of(&r), (403, "capability-not-allowed".to_string()), "{kind:?}");
    }
    assert!(mission(&mut c, &mid, T0 + 500)["steps"][0]["actionId"].is_null());
    simulate(&mut c, &mid, json!({"ok": true, "prime": "radio-b"}), T0 + 1000);
    let m = mission(&mut c, &mid, T0 + 1000);
    assert_eq!(m["steps"][0]["wouldSend"], json!({"operation": SWITCH, "body": {"reason": "Radio A loses frames"}}));
    let aid = step_action(&mut c, &mid, T0 + 1000);
    let a = action(&mut c, &aid, T0 + 1000);
    assert_eq!(
        (a["status"].as_str(), a["risk"].as_str(), a["step"].as_str()),
        (Some("awaiting-approval"), Some("hazardous"), Some("radio-b")),
        "{a}"
    );
    assert_eq!(a["initiator"], json!({"kind": "human", "id": "planner"}));
    assert_eq!(a["expected"], json!({"ok": true, "prime": "radio-b"}));
    assert!(a["approvals"].is_null(), "the mission's own approval is not one of the two: {a}");
    // The digest is the Action digest with the step (common.schema.json digestInput).
    let input = json!({"system": "com.example.sensor-01", "id": aid, "operation": SWITCH, "arguments": {"reason": "Radio A loses frames"}, "physical": true,
        "step": {"mission": mid, "id": "radio-b", "at": rfc3339(AT), "validForSec": WINDOW,
            "preconditions": [{"signal": "com.example.rover.snr", "op": ">=", "value": 6}],
            "wouldSend": {"operation": SWITCH, "body": {"reason": "Radio A loses frames"}}, "expected": {"ok": true, "prime": "radio-b"}}});
    let system = config(json!(["space"]), SPACE_MODULES).card["system"]["id"].clone();
    let mut input = input;
    input["system"] = system;
    let mine: String = {
        use sha2::Digest;
        sha2::Sha256::digest(heart_core::jcs::to_string(&input).as_bytes()).iter().map(|b| format!("{b:02x}")).collect()
    };
    assert_eq!(a["digest"].as_str(), Some(mine.as_str()), "the digest covers the step");
    let digest = mine;
    // Without proof; by the initiator; by an AI; by remote-site proof.
    let r = done(c.api(
        Request::json(
            "POST",
            &format!("/heart/v1/actions/{aid}/decision"),
            &json!({"decision": "approve"}),
            person("director"),
        ),
        T0 + 2000,
    ));
    assert_eq!(status_of(&r), (403, "presence-required".to_string()));
    assert_eq!(
        status_of(&decide_as(&mut c, &aid, person("planner"), &digest, json!({"decision": "approve"}), T0 + 2000)),
        (403, "capability-not-allowed".to_string())
    );
    let mut ai = person("director");
    ai.kind = Kind::Ai;
    assert_eq!(
        status_of(&decide_as(&mut c, &aid, ai, &digest, json!({"decision": "approve"}), T0 + 2000)),
        (403, "capability-not-allowed".to_string())
    );
    let mut q = person("director");
    q.qualifications = vec!["rover-systems".to_string()];
    let remote = json!({"decision": "approve", "presence": {"method": "remote-site"}});
    assert_eq!(
        status_of(&decide_as(&mut c, &aid, q, &digest, remote, T0 + 2000)),
        (403, "presence-invalid".to_string())
    );
    // One person: still waiting. The same person again: refused.
    let r = approve(&mut c, &aid, "director", T0 + 2000);
    assert_eq!(r.status, 202, "{}", String::from_utf8_lossy(&r.body));
    let a = action(&mut c, &aid, T0 + 2000);
    assert_eq!(
        (a["status"].as_str(), a["approvals"].as_array().map(Vec::len)),
        (Some("awaiting-approval"), Some(1)),
        "{a}"
    );
    assert_eq!(status_of(&approve(&mut c, &aid, "director", T0 + 2500)), (403, "capability-not-allowed".to_string()));
    // A second person: approved, not armed, and not yet accepted.
    let r = approve(&mut c, &aid, "systems", T0 + 3000);
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    let a = action(&mut c, &aid, T0 + 3000);
    assert_eq!(a["status"], "approved", "{a}");
    assert!(a["armedUntil"].is_null() && stages(&a).is_empty(), "not armed, not accepted: {a}");
    // It is never fired by hand.
    let r = done(c.api(post(&format!("/heart/v1/actions/{aid}/execute"), json!({}), person("systems")), T0 + 3000));
    assert_eq!(status_of(&r), (409, "conflict".to_string()));
}

/// Rule 6.3 rule 6.7 through 26.9.4: a capability step needs each approver's qualification.
#[test]
fn each_approver_holds_the_targets_qualification() {
    let mut c = space();
    let pyro = json!({"id": "seal", "capability": "com.example.rover.pyro", "at": rfc3339(AT), "validForSec": WINDOW, "preapproved": true});
    let mid = approved(&mut c, plan(json!([pyro])));
    simulate(&mut c, &mid, json!({"ok": true}), T0 + 1000);
    let aid = step_action(&mut c, &mid, T0 + 1000);
    let digest = action(&mut c, &aid, T0 + 1000)["digest"].as_str().unwrap().to_string();
    let r = decide_as(&mut c, &aid, person("director"), &digest, json!({"decision": "approve"}), T0 + 2000);
    assert_eq!(status_of(&r), (403, "not-qualified".to_string()));
    assert_eq!(approve(&mut c, &aid, "director", T0 + 2000).status, 202);
}

/// Rule 26.9.3: a new simulation with another expected result cancels the
/// step Action and its approvals; the old digest no longer approves.
#[test]
fn a_changed_step_needs_new_approvals() {
    let mut c = space();
    let mid = approved(&mut c, plan_with_drive(step(json!({}))));
    simulate(&mut c, &mid, json!({"ok": true, "prime": "radio-b"}), T0 + 1000);
    let old = step_action(&mut c, &mid, T0 + 1000);
    let old_digest = action(&mut c, &old, T0 + 1000)["digest"].as_str().unwrap().to_string();
    assert_eq!(approve(&mut c, &old, "director", T0 + 2000).status, 202);
    assert_eq!(approve(&mut c, &old, "systems", T0 + 2000).status, 200);
    // The same result keeps it.
    simulate(&mut c, &mid, json!({"ok": true, "prime": "radio-b"}), T0 + 3000);
    assert_eq!(step_action(&mut c, &mid, T0 + 3000), old);
    // Another result: a new Action, the old one cancelled with its approvals.
    simulate(&mut c, &mid, json!({"ok": true, "prime": "radio-b", "note": "radio B runs warm"}), T0 + 4000);
    let new = step_action(&mut c, &mid, T0 + 4000);
    assert_ne!(new, old);
    assert_eq!(action(&mut c, &old, T0 + 4000)["status"], "cancelled");
    let a = action(&mut c, &new, T0 + 4000);
    assert!(a["approvals"].is_null() && a["status"] == "awaiting-approval", "{a}");
    assert_ne!(a["digest"].as_str(), Some(old_digest.as_str()));
    let mut q = person("third");
    q.qualifications = vec!["rover-systems".to_string()];
    assert_eq!(
        status_of(&decide_as(&mut c, &old, q.clone(), &old_digest, json!({"decision": "approve"}), T0 + 5000)).0,
        409
    );
    assert_eq!(
        // A proof over another digest does not verify for this Action: presence-invalid
        // (HC 6.3.6(2)(a), test P6-PRESENCE; was presence-required before 9 Dec 2026).
        status_of(&decide_as(&mut c, &new, q, &old_digest, json!({"decision": "approve"}), T0 + 5000)),
        (403, "presence-invalid".to_string())
    );
    // Started now, the new step waits for its approvals and its window closes.
    done(c.api(post(&format!("/heart/v1/missions/{mid}/start"), json!({}), person("director")), T0 + 6000));
    let sent = run(&mut c, AT + 1000, 9.0);
    assert!(sent.machine.is_empty(), "never fired on the old approvals: {sent:?}");
    let sent = run(&mut c, AT + WINDOW * 1000, 9.0);
    assert!(sent.machine.is_empty());
    assert_eq!(action(&mut c, &new, AT + WINDOW * 1000)["status"], "expired");
    assert_eq!(mission(&mut c, &mid, AT + WINDOW * 1000)["steps"][0]["status"], "failed");
}

// ====================================================== firing on board

/// Rules 26.9.5 and 26.9.6: at its time, with its precondition holding, the
/// step fires once with nobody asked, records its stages, freezes the black
/// box, and the mission goes on.
#[test]
fn an_approved_step_fires_once_at_its_time() {
    let mut c = space();
    let (mid, aid) = ready(&mut c);
    // While a mission runs, GET /authority reports the policy in force (13.2 rule 24.8).
    let auth = done(c.api(Request::get("/heart/v1/authority", person("viewer")), T0 + 5000)).json()["data"].clone();
    assert_eq!(auth["onLinkLoss"]["autonomy"], "continue-mission", "{auth}");
    assert_eq!(auth["holder"]["onLinkLoss"], "continue-mission", "{auth}");
    let sent = run(&mut c, AT - 1000, 9.0);
    assert!(sent.machine.is_empty(), "not before its time");
    let sent = run(&mut c, AT, 9.0);
    assert_eq!(sent.machine, vec!["postRedundancyUnitOp".to_string()], "{sent:?}");
    assert!(sent.freezes >= 1, "the black box keeps the moment");
    let a = action(&mut c, &aid, AT);
    assert_eq!(a["status"], "succeeded", "{a}");
    assert_eq!(stages(&a), vec!["accepted", "started", "completed"]);
    assert_eq!(a["result"], json!({"prime": "radio-b"}));
    let m = mission(&mut c, &mid, AT);
    assert_eq!((m["steps"][0]["status"].as_str(), m["current"].as_str()), (Some("done"), Some("drive")), "{m}");
    // Never again.
    let sent = run(&mut c, AT + 10_000, 9.0);
    assert!(sent.machine.is_empty());
    let sent = run(&mut c, AT + 1_000_000, 9.0);
    assert_eq!(sent.writes, vec![2], "the drive after it runs");
    assert_eq!(mission(&mut c, &mid, AT + 1_000_000)["status"], "completed");
}

/// Rule 26.9.5: a precondition false when it is read at its time: nothing is
/// sent, the step Action fails with precondition-failed, and the step follows
/// its onFailure (skip).
#[test]
fn a_precondition_false_at_its_time_follows_on_failure() {
    let mut c = space();
    let (mid, aid) = ready(&mut c);
    let sent = run(&mut c, AT, 2.0);
    assert!(sent.machine.is_empty(), "nothing sent: {sent:?}");
    let a = action(&mut c, &aid, AT);
    assert_eq!(a["status"], "failed", "{a}");
    let last = a["stages"].as_array().unwrap().last().unwrap().clone();
    assert_eq!((last["stage"].as_str(), last["code"].as_str()), (Some("failed"), Some("precondition-failed")), "{a}");
    let m = mission(&mut c, &mid, AT);
    assert_eq!(
        (m["steps"][0]["status"].as_str(), m["current"].as_str(), m["status"].as_str()),
        (Some("failed"), Some("drive"), Some("running")),
        "{m}"
    );
    // With safe-mode, the mission ends and asks for safe mode.
    let mut c = space();
    let mid = approved(&mut c, plan(json!([step(json!({"onFailure": "safe-mode"}))])));
    simulate(&mut c, &mid, json!({"ok": true}), T0 + 1000);
    let aid = step_action(&mut c, &mid, T0 + 1000);
    approve(&mut c, &aid, "director", T0 + 2000);
    approve(&mut c, &aid, "systems", T0 + 2000);
    done(c.api(post(&format!("/heart/v1/missions/{mid}/start"), json!({}), person("director")), T0 + 3000));
    run(&mut c, AT, 2.0);
    assert_eq!(mission(&mut c, &mid, AT)["status"], "failed");
    assert!(c.take_link_losses().iter().any(|l| l["policy"] == "safe-mode"));
}

/// Rule 26.9.5: first seen after its window closed (a late tick, a long
/// pause), an approved step does not fire: expired, then onFailure.
#[test]
fn an_approved_step_after_its_window_does_not_fire() {
    let mut c = space();
    let (mid, aid) = ready(&mut c);
    let late = AT + WINDOW * 1000 + 1;
    let sent = run(&mut c, late, 9.0);
    assert!(sent.machine.is_empty());
    let a = action(&mut c, &aid, late);
    assert_eq!(a["status"], "expired", "{a}");
    assert_eq!(a["stages"].as_array().unwrap().last().unwrap()["code"], "expired");
    assert_eq!(mission(&mut c, &mid, late)["steps"][0]["status"], "failed");
}

/// Rule 26.9.5: a lockout, a stop request and Stop each prevent it.
#[test]
fn a_lockout_a_stop_request_or_stop_prevents_it() {
    // A lockout: 409 locked-out, onFailure.
    let mut c = space();
    let (_, aid) = ready(&mut c);
    let r = done(
        c.api(post("/heart/v1/permits", json!({"kind": "lockout", "reason": "wheel work"}), person("tech")), T0 + 5000),
    );
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert!(run(&mut c, AT, 9.0).machine.is_empty());
    let a = action(&mut c, &aid, AT);
    assert_eq!(
        (a["status"].as_str(), a["stages"].as_array().unwrap().last().unwrap()["code"].as_str()),
        (Some("failed"), Some("locked-out")),
        "{a}"
    );
    // A stop request in force: 409 autonomy-stopped.
    let mut c = space();
    let (_, aid) = ready(&mut c);
    match c.api(post("/heart/v1/safety/stop", json!({}), person("tech")), T0 + 5000) {
        Step::Effect { token, .. } => {
            c.resume(token, Ok(json!({"ok": true})), T0 + 5000);
        }
        other => panic!("{other:?}"),
    }
    assert!(run(&mut c, AT, 9.0).machine.is_empty());
    let a = action(&mut c, &aid, AT);
    assert_eq!(a["stages"].as_array().unwrap().last().unwrap()["code"], "autonomy-stopped", "{a}");
    // Stop pauses the mission and cancels the step Action, as every waiting Action.
    let mut c = space();
    let (mid, aid) = ready(&mut c);
    assert_eq!(done(c.api(post("/heart/v1/tending/stop", json!({}), person("tech")), T0 + 5000)).status, 200);
    assert!(run(&mut c, AT, 9.0).machine.is_empty());
    assert_eq!(mission(&mut c, &mid, AT)["status"], "paused");
    assert_eq!(action(&mut c, &aid, AT)["status"], "cancelled");
    // A pause: nothing fires while paused; resumed inside the window, it fires.
    let mut c = space();
    let (mid, aid) = ready(&mut c);
    assert_eq!(
        done(c.api(post(&format!("/heart/v1/missions/{mid}/pause"), json!({}), person("tech")), AT - 2000)).status,
        200
    );
    assert!(run(&mut c, AT, 9.0).machine.is_empty());
    assert_eq!(action(&mut c, &aid, AT)["status"], "approved", "it waits, unfired");
    assert_eq!(
        done(c.api(post(&format!("/heart/v1/missions/{mid}/resume"), json!({}), person("tech")), AT + 1000)).status,
        200
    );
    assert_eq!(run(&mut c, AT + 1000, 9.0).machine, vec!["postRedundancyUnitOp".to_string()]);
    // Abort cancels it.
    let mut c = space();
    let (mid, aid) = ready(&mut c);
    let r = done(c.api(post(&format!("/heart/v1/missions/{mid}/abort"), json!({}), person("tech")), T0 + 5000));
    assert_eq!(r.status, 200);
    assert_eq!(action(&mut c, &aid, T0 + 5000)["status"], "cancelled");
    assert!(run(&mut c, AT, 9.0).machine.is_empty());
}

/// Rule 26.9.4: a step Action denied or cancelled never fires; the step fails when due.
#[test]
fn a_cancelled_step_fails_when_due() {
    let mut c = space();
    let (mid, aid) = ready(&mut c);
    let r = done(c.api(
        Request::json(
            "POST",
            &format!("/heart/v1/actions/{aid}/decision"),
            &json!({"decision": "cancel"}),
            person("director"),
        ),
        T0 + 5000,
    ));
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert!(run(&mut c, AT, 9.0).machine.is_empty());
    assert_eq!(mission(&mut c, &mid, AT)["steps"][0]["status"], "failed");
    assert_eq!(action(&mut c, &aid, AT)["status"], "cancelled");
}

/// Rules 26.6 and 26.9.5: a restart keeps an approved step and its
/// approvals, and it fires after; one sent before a restart is never sent again.
#[test]
fn a_restart_keeps_the_approval_and_never_fires_twice() {
    let mut c = space();
    let (mid, aid) = ready(&mut c);
    let saved = c.snapshot();
    let mut c2 = space();
    c2.restore(&saved).unwrap();
    assert_eq!(action(&mut c2, &aid, T0 + 6000)["status"], "approved");
    let sent = run(&mut c2, AT, 9.0);
    assert_eq!(sent.machine, vec!["postRedundancyUnitOp".to_string()]);
    // Sent, the host's answer lost to a restart: never sent again.
    let mut c = space();
    let (mid2, aid2) = ready(&mut c);
    c.tick(AT);
    let mut pending = c.take_effects();
    // Answer the precondition read, keep the switch unanswered.
    let mut machine_sent = false;
    while let Some((token, effect)) = pending.pop() {
        match effect {
            Effect::Native { .. } => {
                if let Step::Effect { effect: Effect::Machine { operation, .. }, .. } =
                    c.resume(token, Ok(json!({"value": 9.0})), AT)
                {
                    machine_sent = operation == "postRedundancyUnitOp";
                }
            }
            Effect::Machine { .. } => {}
            other => panic!("{other:?}"),
        }
    }
    assert!(machine_sent, "the switch went to the machine");
    let saved = c.snapshot();
    let mut c3 = space();
    c3.restore(&saved).unwrap();
    let sent = run(&mut c3, AT + 1000, 9.0);
    assert!(sent.machine.is_empty(), "not sent again: {sent:?}");
    let a = action(&mut c3, &aid2, AT + 1000);
    assert_eq!(a["status"], "failed", "{a}");
    assert_eq!(mission(&mut c3, &mid2, AT + 1000)["steps"][0]["status"], "failed");
    let _ = mid;
}

/// Rule 26.3: under space, a hazardous step that is not pre-approved still
/// waits for its live approval, arming and firing.
#[test]
fn a_hazardous_step_without_preapproved_waits_live() {
    let mut c = space();
    let mid = approved(&mut c, plan(json!([step(json!({"preapproved": null}))])));
    done(c.api(post(&format!("/heart/v1/missions/{mid}/start"), json!({}), person("director")), T0 + 1000));
    let sent = run(&mut c, AT, 9.0);
    assert!(sent.machine.is_empty());
    let m = mission(&mut c, &mid, AT);
    assert_eq!(m["steps"][0]["status"], "awaiting-approval", "{m}");
    let aid = m["steps"][0]["actionId"].as_str().unwrap().to_string();
    assert_eq!(action(&mut c, &aid, AT)["operation"], SWITCH);
}

// ============================================ checked again once its reads are in

/// Answers the effects held back while something else happened: property
/// reads with 9 (the preconditions hold), and returns what was sent to the
/// machine or a device.
fn answer_held(c: &mut Core, now: u64, held: Vec<(u64, Effect)>) -> Vec<String> {
    let mut sent = Vec::new();
    for (token, effect) in held {
        let mut step = Step::Effect { token, effect };
        while let Step::Effect { token, effect } = step {
            step = match effect {
                Effect::Native { native } if native["request"]["function"] == 3 => {
                    c.resume(token, Ok(json!({"value": 9.0})), now)
                }
                Effect::Native { native } => {
                    sent.push(native["request"].to_string());
                    c.resume(token, Ok(json!({})), now)
                }
                Effect::Machine { operation, .. } if operation == "postRecorderFreeze" => {
                    c.resume(token, Ok(json!({"frozen": true})), now)
                }
                Effect::Machine { operation, .. } => {
                    sent.push(operation);
                    c.resume(token, Ok(json!({"state": {"prime": "radio-b"}})), now)
                }
                other => panic!("{other:?}"),
            };
        }
    }
    sent
}

/// Rule 26.9.5, 6.3 rule 5: Stop pressed while the step's precondition is
/// with the host. When the read returns, nothing is sent and the Action
/// stays cancelled.
#[test]
fn stop_while_its_precondition_is_read_sends_nothing() {
    let mut c = space();
    let (_mid, aid) = ready(&mut c);
    c.tick(AT);
    let held = c.take_effects();
    let r = done(c.api(post("/heart/v1/tending/stop", json!({}), person("tech")), AT));
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    let sent = answer_held(&mut c, AT, held);
    assert!(sent.is_empty(), "sent after Stop: {sent:?}");
    assert_eq!(action(&mut c, &aid, AT)["status"], "cancelled");
}

/// The safety stop request while the precondition is read: nothing is
/// sent, the step Action fails with `autonomy-stopped`.
#[test]
fn a_stop_request_while_its_precondition_is_read_sends_nothing() {
    let mut c = space();
    let (_mid, aid) = ready(&mut c);
    c.tick(AT);
    let held = c.take_effects();
    match c.api(post("/heart/v1/safety/stop", json!({}), person("tech")), AT) {
        Step::Effect { token, .. } => {
            let _ = c.resume(token, Ok(json!({"ok": true})), AT);
        }
        other => panic!("{other:?}"),
    }
    let sent = answer_held(&mut c, AT, held);
    assert!(sent.is_empty(), "sent after the stop request: {sent:?}");
    let a = action(&mut c, &aid, AT);
    assert_eq!(a["status"], "failed");
    assert!(
        a["stages"].as_array().unwrap().iter().any(|s| s["stage"] == "failed" && s["code"] == "autonomy-stopped"),
        "{a}"
    );
}

/// A lockout or a cancel while the precondition is read: nothing is sent.
#[test]
fn a_lockout_or_a_cancel_while_its_precondition_is_read_sends_nothing() {
    for how in ["lockout", "cancel"] {
        let mut c = space();
        let (_mid, aid) = ready(&mut c);
        c.tick(AT);
        let held = c.take_effects();
        let r =
            if how == "lockout" {
                done(c.api(
                    post("/heart/v1/permits", json!({"kind": "lockout", "reason": "wheel work"}), person("tech")),
                    AT,
                ))
            } else {
                done(c.api(
                    Request::json(
                        "POST",
                        &format!("/heart/v1/actions/{aid}/decision"),
                        &json!({"decision": "cancel"}),
                        person("tech"),
                    ),
                    AT,
                ))
            };
        assert!(r.status < 300, "{how}: {}", String::from_utf8_lossy(&r.body));
        let sent = answer_held(&mut c, AT, held);
        assert!(sent.is_empty(), "{how}: sent {sent:?}");
        assert_ne!(action(&mut c, &aid, AT)["status"], "succeeded", "{how}");
    }
}

/// Rule 26.9: a pre-approved step fires at most once. Its read outlasts
/// `timeoutSec`, its failure branch leads back to it: the step Action ends
/// at the timeout, is not fired again when the step comes round, and the
/// late read sends nothing.
#[test]
fn a_pre_approved_step_fires_once_through_a_timeout_and_a_branch_back() {
    let mut c = space();
    let a = json!({"id": "seal", "capability": "com.example.rover.pyro", "arguments": {}, "at": rfc3339(AT), "validForSec": WINDOW,
        "preapproved": true, "timeoutSec": 1, "onFailure": "branch:b", "preconditions": [{"signal": "com.example.rover.snr", "op": ">=", "value": 6}]});
    let b = json!({"id": "b", "capability": "com.example.rover.drive", "arguments": {}, "validForSec": 600, "at": rfc3339(AT),
        "preconditions": [{"signal": "com.example.rover.snr", "op": "<", "value": -100}], "onFailure": "branch:seal"});
    let mid = approved(&mut c, plan(json!([a, b])));
    simulate(&mut c, &mid, json!({"ok": true}), T0 + 1000);
    let aid = step_action(&mut c, &mid, T0 + 1000);
    assert_eq!(approve(&mut c, &aid, "director", T0 + 2000).status, 202);
    assert_eq!(approve(&mut c, &aid, "systems", T0 + 3000).status, 200);
    let r = done(c.api(post(&format!("/heart/v1/missions/{mid}/start"), json!({}), person("director")), T0 + 4000));
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    // Due: its precondition read goes to the host and is held.
    c.tick(AT);
    let held: Vec<(u64, Effect)> =
        c.take_effects().into_iter().filter(|(_, e)| matches!(e, Effect::Native { .. })).collect();
    assert!(!held.is_empty());
    // It times out, branches to b, b fails, and the mission comes back to it.
    let mut now = AT + 2000;
    let mut fired = Vec::new();
    for _ in 0..6 {
        c.tick(now);
        let effects = c.take_effects();
        fired.extend(answer_held(&mut c, now, effects));
        now += 2000;
    }
    assert!(fired.is_empty(), "fired again after its timeout: {fired:?}");
    assert_eq!(action(&mut c, &aid, now)["status"], "failed");
    // The first read returns at last: nothing is sent.
    let late = answer_held(&mut c, now, held);
    assert!(late.is_empty(), "the late read sent {late:?}");
    assert_eq!(action(&mut c, &aid, now)["status"], "failed");
}

/// Rule 26.9: never after its content changes. The capability's mapping is
/// changed (and approved) after the two approvals: at its time the step
/// does not fire and follows its `onFailure`.
#[test]
fn a_definition_changed_after_the_approvals_fires_nothing() {
    let mut c = space();
    let pyro = json!({"id": "seal", "capability": "com.example.rover.pyro", "arguments": {}, "at": rfc3339(AT),
        "validForSec": WINDOW, "preapproved": true, "onFailure": "skip"});
    let mid = approved(&mut c, plan(json!([pyro])));
    simulate(&mut c, &mid, json!({"ok": true}), T0 + 1000);
    let aid = step_action(&mut c, &mid, T0 + 1000);
    assert_eq!(approve(&mut c, &aid, "director", T0 + 2000).status, 202);
    assert_eq!(approve(&mut c, &aid, "systems", T0 + 3000).status, 200);
    let r = done(c.api(post(&format!("/heart/v1/missions/{mid}/start"), json!({}), person("director")), T0 + 4000));
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    let mut def = defs()[0].clone();
    def.as_object_mut().unwrap().remove("name");
    def["native"]["request"]["register"] = json!(99);
    let mut engineer = person("engineer");
    engineer.scopes.push("heart.configure".into());
    let r = done(c.api(
        Request::json("PUT", "/heart/v1/custom/com.example.rover.pyro", &def, engineer).with_key("k-custom"),
        T0 + 5000,
    ));
    assert_eq!(r.status, 202, "{}", String::from_utf8_lossy(&r.body));
    let change = r.json()["data"]["id"].as_str().unwrap().to_string();
    assert_eq!(approve(&mut c, &change, "chief", T0 + 6000).status, 200);
    c.tick(AT);
    let effects = c.take_effects();
    let sent = answer_held(&mut c, AT, effects);
    assert!(sent.is_empty(), "fired the changed definition: {sent:?}");
    let a = action(&mut c, &aid, AT);
    assert_eq!(a["status"], "failed", "{a}");
    c.tick(AT + 1000);
    assert_eq!(mission(&mut c, &mid, AT + 1000)["steps"][0]["status"], "failed");
}
