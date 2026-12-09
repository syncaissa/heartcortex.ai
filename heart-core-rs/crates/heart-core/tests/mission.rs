//! Requests that expire, Action stages, and missions (API Standard 6.3 rules
//! 7 and 8, 13.2 rule 26; Part 6, Section 9.5; Part 9 P4-TIME-EXPIRED,
//! P4-ACTION-STAGES, P6-MISSION-ONE, P6-MISSION-HAZARD).
use heart_core::time::rfc3339;
use heart_core::{Caller, Config, Core, Effect, Kind, Level, Request, Step};
use serde_json::{json, Value};

const T0: u64 = 1_794_000_000_000;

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

fn cmd(name: &str, register: u64, risk: &str, guard: Option<Value>) -> Value {
    let mut c = json!({"name": name, "kind": "command", "title": name, "description": "A robot command.",
        "inputSchema": {"type": "object", "additionalProperties": false, "properties": {"to": {"type": "integer"}}},
        "risk": risk, "privacy": "internal", "physical": true, "callers": ["human", "ai", "rule"],
        "native": {"protocol": "modbus-tcp", "target": "unit:3", "request": {"function": 6, "register": register, "value": "{{arguments.to}}"}}});
    if let Some(g) = guard {
        c["guards"] = json!({"interlocks": [g]});
    }
    c
}

fn core() -> Core {
    let mut cfg = Config::example();
    let mut m: Vec<Value> = cfg.card["modules"].as_array().cloned().unwrap_or_default();
    m.push(json!("mission"));
    m.push(json!("safety"));
    cfg.card["modules"] = json!(m);
    cfg.custom = vec![
        cmd("com.example.robot.goto", 1, "write", None),
        cmd(
            "com.example.robot.dock",
            2,
            "write",
            Some(json!({"signal": "com.example.robot.battery", "op": ">", "value": 10})),
        ),
        cmd("com.example.robot.lift", 3, "hazardous", None),
        json!({"name": "com.example.robot.battery", "kind": "property", "title": "Battery", "description": "Charge.",
            "valueSchema": {"type": "number"}, "privacy": "internal",
            "native": {"protocol": "modbus-tcp", "request": {"function": 3, "register": 50, "count": 1}}}),
    ];
    Core::new(cfg, [8; 32], T0).unwrap()
}

fn done(step: Step) -> heart_core::Response {
    match step {
        Step::Done(r) => r,
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
    }
}

static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
fn post(path: &str, body: Value, caller: Caller) -> Request {
    let k = format!("mis-key-{:08}", NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed));
    Request::json("POST", path, &body, caller).with_key(&k)
}

fn action(c: &mut Core, id: &str, now: u64) -> Value {
    done(c.api(Request::get(&format!("/heart/v1/actions/{id}"), person("viewer")), now)).json()["data"].clone()
}

fn approve(c: &mut Core, id: &str, who: &str, now: u64) -> Step {
    let mut me = person(who);
    me.presence = action(c, id, now)["digest"].as_str().map(ToString::to_string);
    c.api(Request::json("POST", &format!("/heart/v1/actions/{id}/decision"), &json!({"decision": "approve"}), me), now)
}

fn mission(c: &mut Core, mid: &str, now: u64) -> Value {
    done(c.api(Request::get(&format!("/heart/v1/missions/{mid}"), person("viewer")), now)).json()["data"].clone()
}

fn control(c: &mut Core, mid: &str, what: &str, now: u64) -> heart_core::Response {
    done(c.api(post(&format!("/heart/v1/missions/{mid}/{what}"), json!({}), person("op")), now))
}

/// Answers every write effect the Core handed out, and reads with `battery`.
fn drain(c: &mut Core, now: u64, battery: f64) -> Vec<u64> {
    let mut sent = Vec::new();
    for _ in 0..10 {
        let effects = c.take_effects();
        if effects.is_empty() {
            break;
        }
        for (token, effect) in effects {
            let mut step = Step::Effect { token, effect };
            while let Step::Effect { token, effect } = step {
                let Effect::Native { native } = effect else { panic!("{effect:?}") };
                step = if native["request"]["function"] == 3 {
                    c.resume(token, Ok(json!({"value": battery})), now)
                } else {
                    sent.push(native["request"]["register"].as_u64().unwrap());
                    c.resume(token, Ok(json!({})), now)
                };
            }
        }
        c.tick(now);
    }
    sent
}

/// Uploads and approves a mission; answers its id.
fn approved(c: &mut Core, body: Value, now: u64) -> String {
    let r = done(c.api(post("/heart/v1/missions", body, person("planner")), now));
    assert_eq!(r.status, 202, "one destructive Action: {}", String::from_utf8_lossy(&r.body));
    let aid = r.json()["data"]["id"].as_str().unwrap().to_string();
    let r = done(approve(c, &aid, "supervisor", now));
    assert!(r.status < 300, "{}", String::from_utf8_lossy(&r.body));
    let m = r.json()["data"]["result"].clone();
    assert_eq!((m["status"].as_str(), m["actionId"].as_str()), (Some("approved"), Some(aid.as_str())), "{m}");
    m["id"].as_str().unwrap().to_string()
}

fn plan(steps: Value, ends: u64) -> Value {
    json!({"title": "Order 4471", "steps": steps, "endsBy": rfc3339(ends)})
}

#[test]
fn a_request_arriving_after_its_time_is_refused() {
    let mut c = core();
    let mut r =
        post("/heart/v1/capabilities/com.example.robot.goto/invoke", json!({"arguments": {"to": 1}}), person("op"));
    r.valid_until = Some(rfc3339(T0 - 1000));
    let r = done(c.api(r, T0));
    assert_eq!((r.status, r.json()["code"].as_str()), (409, Some("expired")));
    // One that waits for approval past its time ends expired, and nothing is sent.
    let mut r =
        post("/heart/v1/capabilities/com.example.robot.goto/invoke", json!({"arguments": {"to": 1}}), person("op"));
    r.valid_until = Some(rfc3339(T0 + 2000));
    let r = done(c.api(r, T0));
    assert_eq!(r.status, 202, "physical: waits for a person");
    let id = r.json()["data"]["id"].as_str().unwrap().to_string();
    assert!(action(&mut c, &id, T0)["validUntil"].is_string());
    let r = done(approve(&mut c, &id, "supervisor", T0 + 3000));
    assert_eq!((r.status, r.json()["code"].as_str()), (409, Some("expired")));
    assert_eq!(action(&mut c, &id, T0 + 3000)["status"], "expired");
    // Not before: answered 409 with Retry-After.
    let mut r =
        post("/heart/v1/capabilities/com.example.robot.goto/invoke", json!({"arguments": {"to": 1}}), person("op"));
    r.not_before = Some(rfc3339(T0 + 60_000));
    let r = done(c.api(r, T0));
    assert_eq!(r.status, 409);
    assert!(r.headers.iter().any(|(k, _)| k == "Retry-After"));
}

#[test]
fn an_action_reports_its_stages() {
    let mut c = core();
    let r = done(c.api(
        post(
            "/heart/v1/missions",
            plan(json!([{"id": "a", "capability": "com.example.robot.goto", "arguments": {"to": 4}}]), T0 + 600_000),
            person("planner"),
        ),
        T0,
    ));
    let aid = r.json()["data"]["id"].as_str().unwrap().to_string();
    done(approve(&mut c, &aid, "supervisor", T0));
    let stages: Vec<String> = action(&mut c, &aid, T0)["stages"]
        .as_array()
        .unwrap()
        .iter()
        .map(|s| s["stage"].as_str().unwrap().to_string())
        .collect();
    assert_eq!(stages, ["accepted", "started", "completed"]);
}

#[test]
fn a_mission_is_approved_once_and_each_step_runs_when_due() {
    let mut c = core();
    // Checked whole before anyone is asked.
    let r = done(c.api(
        post("/heart/v1/missions", plan(json!([{"id": "a", "capability": "nope"}]), T0 + 60_000), person("p")),
        T0,
    ));
    assert_eq!(r.status, 400);
    let r = done(c.api(
        post(
            "/heart/v1/missions",
            plan(json!([{"id": "a", "capability": "com.example.robot.goto", "arguments": {"to": "x"}}]), T0 + 60_000),
            person("p"),
        ),
        T0,
    ));
    assert_eq!(r.status, 400);
    let mid = approved(
        &mut c,
        plan(
            json!([
                {"id": "go", "capability": "com.example.robot.goto", "arguments": {"to": 14}},
                {"id": "dock", "capability": "com.example.robot.dock", "arguments": {"to": 2}},
                {"id": "back", "capability": "com.example.robot.goto", "arguments": {"to": 0}, "at": rfc3339(T0 + 20_000)}
            ]),
            T0 + 600_000,
        ),
        T0,
    );
    assert_eq!(control(&mut c, &mid, "start", T0 + 1000).status, 200);
    // No further approval: the steps run in order, each through its own checks.
    let sent = drain(&mut c, T0 + 1000, 80.0);
    assert_eq!(sent, [1, 2], "go, then dock after its interlock read");
    let m = mission(&mut c, &mid, T0 + 1000);
    assert_eq!((m["status"].as_str(), m["current"].as_str()), (Some("running"), Some("back")), "{m}");
    // The timed step waits for its time.
    c.tick(T0 + 10_000);
    assert!(drain(&mut c, T0 + 10_000, 80.0).is_empty());
    c.tick(T0 + 20_000);
    assert_eq!(drain(&mut c, T0 + 20_000, 80.0), [1]);
    assert_eq!(mission(&mut c, &mid, T0 + 20_000)["status"], "completed");
}

#[test]
fn a_failing_step_is_refused_by_its_own_check_and_the_mission_follows_on_failure() {
    let mut c = core();
    let mid = approved(
        &mut c,
        plan(
            json!([
                {"id": "dock", "capability": "com.example.robot.dock", "arguments": {"to": 2}},
                {"id": "go", "capability": "com.example.robot.goto", "arguments": {"to": 1}}
            ]),
            T0 + 600_000,
        ),
        T0,
    );
    control(&mut c, &mid, "start", T0);
    assert!(drain(&mut c, T0, 5.0).is_empty(), "the interlock fails: nothing is sent");
    let m = mission(&mut c, &mid, T0);
    assert_eq!(m["status"], "failed", "onFailure abort: {m}");
    let alerts = done(c.api(Request::get("/heart/v1/arrhythmias", person("v")), T0)).json();
    assert!(alerts["items"].as_array().unwrap().iter().any(|a| a["data"]["code"] == "system.mission-failed"));
    // With skip, it goes on.
    let mid = approved(
        &mut c,
        plan(
            json!([
                {"id": "dock", "capability": "com.example.robot.dock", "arguments": {"to": 2}, "onFailure": "skip"},
                {"id": "go", "capability": "com.example.robot.goto", "arguments": {"to": 1}}
            ]),
            T0 + 600_000,
        ),
        T0,
    );
    control(&mut c, &mid, "start", T0);
    assert_eq!(drain(&mut c, T0, 5.0), [1]);
    assert_eq!(mission(&mut c, &mid, T0)["status"], "completed");
}

#[test]
fn a_hazardous_step_waits_for_its_own_arm_and_fire() {
    let mut c = core();
    let mid = approved(
        &mut c,
        plan(
            json!([
                {"id": "lift", "capability": "com.example.robot.lift", "arguments": {"to": 40}},
                {"id": "go", "capability": "com.example.robot.goto", "arguments": {"to": 1}}
            ]),
            T0 + 600_000,
        ),
        T0,
    );
    assert_eq!(mission(&mut c, &mid, T0)["risk"], "hazardous");
    control(&mut c, &mid, "start", T0);
    assert!(drain(&mut c, T0, 80.0).is_empty(), "nothing is sent for a hazardous step");
    let m = mission(&mut c, &mid, T0);
    let step = m["steps"][0].clone();
    assert_eq!(step["status"], "awaiting-approval", "{m}");
    let aid = step["actionId"].as_str().unwrap().to_string();
    let r = done(approve(&mut c, &aid, "alice", T0 + 1));
    assert_eq!(r.json()["data"]["status"], "armed");
    let mut me = person("alice");
    me.presence = action(&mut c, &aid, T0 + 2)["digest"].as_str().map(ToString::to_string);
    let step = c.api(
        Request::json("POST", &format!("/heart/v1/actions/{aid}/execute"), &json!({}), me).with_key(&fresh_key()),
        T0 + 2,
    );
    let Step::Effect { token, effect: Effect::Native { native } } = step else { panic!("{step:?}") };
    assert_eq!(native["request"]["register"], 3);
    c.resume(token, Ok(json!({})), T0 + 2);
    c.tick(T0 + 3);
    assert_eq!(drain(&mut c, T0 + 3, 80.0), [1]);
    assert_eq!(mission(&mut c, &mid, T0 + 3)["status"], "completed");
}

#[test]
fn pause_and_abort_are_free_and_a_long_pause_needs_a_new_approval() {
    let mut c = core();
    let mid = approved(
        &mut c,
        plan(
            json!([
                {"id": "a", "capability": "com.example.robot.goto", "arguments": {"to": 1}, "at": rfc3339(T0 + 500_000)}
            ]),
            T0 + 900_000,
        ),
        T0,
    );
    control(&mut c, &mid, "start", T0);
    let mut ai = person("planner-ai");
    ai.kind = Kind::Ai;
    let r = done(c.api(post(&format!("/heart/v1/missions/{mid}/pause"), json!({}), ai), T0 + 1000));
    assert_eq!(r.status, 200, "pause needs no approval");
    let r = control(&mut c, &mid, "resume", T0 + 2000);
    assert_eq!(r.status, 200, "a short pause resumes as a write");
    control(&mut c, &mid, "pause", T0 + 3000);
    let r = control(&mut c, &mid, "resume", T0 + 3000 + 301_000);
    assert_eq!(r.status, 202, "a long pause needs a new approval: {}", String::from_utf8_lossy(&r.body));
    let r = control(&mut c, &mid, "abort", T0 + 400_000);
    assert_eq!(r.status, 200);
    assert_eq!(mission(&mut c, &mid, T0 + 400_000)["status"], "aborted");
}

#[test]
fn a_mission_ends_by_its_time_and_stop_pauses_it() {
    let mut c = core();
    let mid = approved(
        &mut c,
        plan(
            json!([
                {"id": "a", "capability": "com.example.robot.goto", "arguments": {"to": 1}, "at": rfc3339(T0 + 500_000)}
            ]),
            T0 + 100_000,
        ),
        T0,
    );
    control(&mut c, &mid, "start", T0);
    c.tick(T0 + 100_000);
    assert_eq!(mission(&mut c, &mid, T0 + 100_000)["status"], "failed");
    let mid = approved(
        &mut c,
        plan(
            json!([
                {"id": "a", "capability": "com.example.robot.goto", "arguments": {"to": 1}, "at": rfc3339(T0 + 500_000)}
            ]),
            T0 + 900_000,
        ),
        T0,
    );
    control(&mut c, &mid, "start", T0);
    done(c.api(post("/heart/v1/tending/stop", json!({}), person("anyone")), T0 + 10));
    assert_eq!(mission(&mut c, &mid, T0 + 10)["status"], "paused");
}

/// A fresh Idempotency-Key: `/serve` and firing need one (HC 4.4.3(3)).
fn fresh_key() -> String {
    static N: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    format!("fresh-key-{:08}", N.fetch_add(1, std::sync::atomic::Ordering::Relaxed))
}
