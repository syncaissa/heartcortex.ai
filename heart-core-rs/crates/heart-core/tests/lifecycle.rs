//! Module lifecycle (API Standard 13.2 rule 3, D29) and cancelling running
//! work (API Standard 6.3 rule 5, D30).
use heart_core::{Caller, Config, Core, Effect, Kind, Level, Request, Step};
use serde_json::{json, Value};

const T0: u64 = 1_794_000_000_000;

fn person(name: &str) -> Caller {
    Caller {
        principal: Some(name.to_string()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: ["heart.read", "heart.operate", "heart.approve", "heart.tend", "heart.subscribe"]
            .iter()
            .map(ToString::to_string)
            .collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

fn agent() -> Caller {
    Caller { kind: Kind::Ai, principal: Some("agent".to_string()), ..person("agent") }
}

fn core(wake: &[&str]) -> Core {
    let mut cfg = Config::example();
    let mut modules: Vec<Value> = cfg.card["modules"].as_array().cloned().unwrap_or_default();
    modules.push(json!("lifecycle"));
    cfg.card["modules"] = json!(modules);
    cfg.card["lifecycle"] = json!({
        "operations": ["restart", "shutdown", "sleep", "drain", "maintenance-on", "maintenance-off", "factory-reset"],
        "wakeSources": wake,
    });
    cfg.card["limits"] = json!({"maxMaintenanceSec": 7200});
    Core::new(cfg, [3; 32], T0).unwrap()
}

fn post(op: &str, body: Value, caller: Caller) -> Request {
    // A lifecycle request carries an Idempotency-Key (API Standard 5.5).
    static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    let key = format!("test-key-{:08}", NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed));
    Request::json("POST", &format!("/heart/v1/lifecycle/{op}"), &body, caller).with_key(&key)
}

/// A lifecycle request with the person's proof of presence for the Action it
/// creates, under the `actionId` they chose (API Standard 6.3, rules 1 and 3).
fn proved(core: &mut Core, op: &str, body: Value, id: &str) -> Request {
    let card = done(core.api(Request::get("/heart/v1/card", person("op")), T0)).json();
    let canon = json!({"system": card["data"]["system"]["id"], "id": id,
        "operation": format!("POST /heart/v1/lifecycle/{op}"), "arguments": body, "physical": false});
    let mut me = person("op");
    me.presence = Some(heart_core::brain::digest(&canon));
    let mut body = body;
    body["actionId"] = json!(id);
    post(op, body, me)
}

fn done(step: Step) -> heart_core::Response {
    match step {
        Step::Done(r) => r,
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
    }
}

/// Runs a request that the gate lets through, returning the token, the
/// effect's operation and request, and the Action ID.
fn started(core: &mut Core, req: Request) -> (u64, String, Value, String) {
    match core.api(req, T0) {
        Step::Effect { token, effect: Effect::Lifecycle { action, operation, request } } => {
            (token, operation, request, action)
        }
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
        Step::Done(r) => panic!("expected the operation to start: {} {}", r.status, String::from_utf8_lossy(&r.body)),
    }
}

fn action(core: &mut Core, id: &str) -> Value {
    done(core.api(Request::get(&format!("/heart/v1/actions/{id}"), person("op")), T0)).json()["data"].clone()
}

fn decide(core: &mut Core, id: &str, decision: &str, caller: Caller) -> Step {
    core.api(
        Request::json("POST", &format!("/heart/v1/actions/{id}/decision"), &json!({"decision": decision}), caller),
        T0,
    )
}

#[test]
fn a_graceful_restart_by_a_person_runs_at_once_and_says_when_the_system_is_back() {
    let mut c = core(&["timer"]);
    let (token, op, request, id) = started(
        &mut c,
        post("restart", json!({"mode": "graceful", "timeoutSec": 30, "reason": "new settings"}), person("op")),
    );
    assert_eq!(op, "restart");
    assert_eq!(request["timeoutSec"], 30);
    let a = action(&mut c, &id);
    assert_eq!(a["status"], "running");
    assert_eq!(a["risk"], "write");
    assert!(a["nextReachableAt"].is_string(), "{a}");
    let r = done(c.resume(token, Ok(json!({"exitCode": 0})), T0 + 1000));
    assert_eq!(r.status, 200);
    assert_eq!(action(&mut c, &id)["status"], "succeeded");
}

#[test]
fn a_force_restart_is_destructive_and_waits_for_proof_of_presence() {
    let mut c = core(&["timer"]);
    let r = done(c.api(post("restart", json!({"mode": "force"}), person("op")), T0));
    assert_eq!(r.status, 202, "{}", String::from_utf8_lossy(&r.body));
    let a = r.json()["data"].clone();
    assert_eq!(a["status"], "awaiting-approval");
    assert_eq!(a["risk"], "destructive");
    // The person who asked may not approve it afterwards, even with proof.
    let mut present = person("op");
    present.presence = a["digest"].as_str().map(ToString::to_string);
    let r = done(decide(&mut c, a["id"].as_str().unwrap(), "approve", present));
    assert_eq!(r.status, 403);
    // Another person needs proof of presence for this digest.
    let r = done(decide(&mut c, a["id"].as_str().unwrap(), "approve", person("second")));
    assert_eq!((r.status, r.json()["code"].clone()), (403, json!("presence-required")));
    let mut second = person("second");
    second.presence = a["digest"].as_str().map(ToString::to_string);
    let Step::Effect { effect: Effect::Lifecycle { request, .. }, .. } =
        decide(&mut c, a["id"].as_str().unwrap(), "approve", second)
    else {
        panic!("approval runs the restart")
    };
    assert_eq!(request["mode"], "force");
    // A person alone sends the proof with the request, and it runs at once.
    let id = "3c1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f52";
    let req = proved(&mut c, "restart", json!({"mode": "force"}), id);
    let (_, op, request, action) = started(&mut c, req);
    assert_eq!((op.as_str(), action.as_str()), ("restart", id));
    assert_eq!(request, json!({"mode": "force"}), "the proof is not part of the request the host gets");
}

#[test]
fn an_ai_never_restarts_on_its_own_and_a_shutdown_nothing_can_wake_is_destructive() {
    let mut c = core(&["none"]);
    let r = done(c.api(post("restart", json!({}), agent()), T0));
    assert_eq!(r.status, 202);
    assert_eq!(r.json()["data"]["status"], "awaiting-approval");
    let r = done(c.api(post("shutdown", json!({}), person("op")), T0));
    assert_eq!(r.status, 202);
    let a = r.json()["data"].clone();
    assert_eq!(a["risk"], "destructive", "no remote wake source: {a}");

    let mut d = core(&["wake-on-lan"]);
    let (_, _, _, id) = started(&mut d, post("shutdown", json!({}), person("op")));
    let a = action(&mut d, &id);
    assert_eq!(a["risk"], "write");
    assert!(a["nextReachableAt"].is_null());
    assert!(a["nextReachableNote"].as_str().unwrap().contains("wake-on-lan"), "{a}");
}

#[test]
fn bad_requests_are_refused_before_anyone_is_asked() {
    let mut c = core(&["timer"]);
    for (op, body, status) in [
        ("reboot", json!({}), 404),
        ("power-cycle", json!({}), 501),
        ("restart", json!({"hard": true}), 400),
        ("restart", json!({"mode": "violent"}), 400),
        ("restart", json!({"operation": "shutdown"}), 400),
        ("sleep", json!({"wakeAt": "2026-11-13T00:00:00Z", "durationSec": 60}), 400),
        ("maintenance-on", json!({}), 400),
        ("maintenance-on", json!({"durationSec": 99999}), 422),
        ("restart", json!({"delaySec": 60}), 400),
        ("drain", json!({"target": "heart"}), 400),
    ] {
        let r = done(c.api(post(op, body.clone(), person("op")), T0));
        assert_eq!(r.status, status, "{op} {body}: {}", String::from_utf8_lossy(&r.body));
    }
    assert!(c
        .api(Request::get("/heart/v1/actions", person("op")), T0)
        .done_with(|v| { v["items"].as_array().is_some_and(Vec::is_empty) }));
}

trait DoneWith {
    fn done_with(self, f: impl Fn(&Value) -> bool) -> bool;
}
impl DoneWith for Step {
    fn done_with(self, f: impl Fn(&Value) -> bool) -> bool {
        matches!(self, Step::Done(r) if f(&r.json()))
    }
}

#[test]
fn sleep_states_when_it_wakes() {
    let mut c = core(&["timer"]);
    let (_, _, _, id) = started(&mut c, post("sleep", json!({"durationSec": 600, "depth": "deep"}), person("op")));
    let a = action(&mut c, &id);
    assert_eq!(a["nextReachableAt"], heart_core::time::rfc3339(T0 + 600_000));
}

#[test]
fn maintenance_ends_by_itself() {
    let mut c = core(&["timer"]);
    // maintenance-on is destructive: the person proves presence with the request.
    let req = proved(&mut c, "maintenance-on", json!({"durationSec": 600}), "4c1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f53");
    let (token, _, _, _) = started(&mut c, req);
    done(c.resume(token, Ok(json!({})), T0));
    let lc = done(c.api(Request::get("/heart/v1/lifecycle", person("op")), T0)).json();
    assert_eq!(lc["data"]["phase"], "maintenance");
    assert_eq!(lc["data"]["maintenanceUntil"], heart_core::time::rfc3339(T0 + 600_000));
    c.tick(T0 + 600_001);
    let lc = done(c.api(Request::get("/heart/v1/lifecycle", person("op")), T0 + 600_001)).json();
    assert_eq!(lc["data"]["phase"], "running");
    assert!(lc["data"].get("maintenanceUntil").is_none());
}

#[test]
fn a_running_drain_is_cancelled_at_its_safe_point_and_keeps_its_progress() {
    let mut c = core(&["timer"]);
    let (token, _, _, id) = started(&mut c, post("drain", json!({"drainSec": 60}), person("op")));
    assert_eq!(action(&mut c, &id)["cancellable"], true);
    assert!(!c.cancel_requested(&id));
    // Cancelling needs no proof of presence; anyone allowed to decide may ask.
    let r = done(decide(&mut c, &id, "cancel", agent()));
    assert_eq!(r.status, 202, "{}", String::from_utf8_lossy(&r.body));
    assert_eq!(action(&mut c, &id)["status"], "cancelling");
    assert!(c.cancel_requested(&id));
    // The host stops at its safe point.
    done(c.resume(token, Ok(json!({"cancelled": true, "progress": 0.4})), T0 + 5000));
    let a = action(&mut c, &id);
    assert_eq!(a["status"], "cancelled");
    assert_eq!(a["progress"], 0.4);
}

#[test]
fn work_that_finishes_before_its_safe_point_succeeds_and_work_that_cannot_stop_refuses_a_cancel() {
    let mut c = core(&["timer"]);
    let (token, _, _, id) = started(&mut c, post("drain", json!({}), person("op")));
    done(decide(&mut c, &id, "cancel", person("op")));
    done(c.resume(token, Ok(json!({})), T0 + 10));
    assert_eq!(action(&mut c, &id)["status"], "succeeded", "a cancel never undoes what is done");

    let (_, _, _, id) = started(&mut c, post("sleep", json!({}), person("op")));
    assert_eq!(action(&mut c, &id)["cancellable"], false);
    let r = done(decide(&mut c, &id, "cancel", person("op")));
    assert_eq!(r.status, 409);
    assert_eq!(action(&mut c, &id)["status"], "running");
}

#[test]
fn stop_asks_running_cancellable_work_to_stop() {
    let mut c = core(&["timer"]);
    let (_, _, _, id) = started(&mut c, post("restart", json!({"drainSec": 30}), person("op")));
    done(c.api(Request::json("POST", "/heart/v1/tending/stop", &json!({}), person("op")), T0));
    assert_eq!(action(&mut c, &id)["status"], "cancelling");
}

#[test]
fn a_silence_can_be_ended_early_and_a_subscription_paused() {
    let mut c = core(&["timer"]);
    let r = done(
        c.api(
            Request::json(
                "POST",
                "/heart/v1/arrhythmias",
                &json!({"code": "sensors.stuck", "severity": "warning", "summary": "x"}),
                person("op"),
            )
            .with_key("report-x-1"),
            T0,
        ),
    );
    let alert = r.json()["data"]["id"].as_str().unwrap().to_string();
    let path = format!("/heart/v1/arrhythmias/{alert}");
    let patch = |c: &mut heart_core::Core, path: &str, body: Value| {
        done(c.api(Request::json("PATCH", path, &body, person("op")), T0))
    };
    let at = |ms: u64| heart_core::time::rfc3339(T0 + ms);
    // 60 seconds to 30 days ahead (API Standard 5.1); a bad patch changes nothing.
    for bad in [
        json!({"silencedUntil": at(2_592_001_000)}),
        json!({"silencedUntil": at(59_000)}),
        json!({"silencedUntil": 3600}),
        json!({"durationSec": 3600}),
        json!({"status": "open"}),
        json!({"note": 1}),
        json!({"status": "acknowledged", "silencedUntil": at(2_592_001_000)}),
    ] {
        assert_eq!(patch(&mut c, &path, bad.clone()).status, 400, "{bad}");
    }
    assert_eq!(patch(&mut c, &path, json!({})).json()["data"]["status"], "open", "nothing changed");
    // Acknowledged once, from open; a repeat changes nothing more.
    let r = patch(&mut c, &path, json!({"status": "acknowledged", "note": "on my way"}));
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert_eq!(
        (r.json()["data"]["status"].as_str(), r.json()["data"]["acknowledgedAt"].as_str()),
        (Some("acknowledged"), Some(at(0).as_str()))
    );
    assert_eq!(patch(&mut c, &path, json!({"status": "acknowledged"})).status, 200);
    let r = patch(&mut c, &path, json!({"silencedUntil": at(1_209_600_000)}));
    assert_eq!(r.status, 200);
    assert_eq!(r.json()["data"]["silencedUntil"], at(1_209_600_000), "14 days are kept");
    // A repeat while silenced is still raised and listed, but not notified.
    assert_eq!(patch(&mut c, &path, json!({"status": "resolved"})).status, 200);
    assert_eq!(patch(&mut c, &path, json!({"status": "resolved"})).status, 200, "a repeat changes nothing more");
    let r = patch(&mut c, &path, json!({"status": "acknowledged"}));
    assert_eq!((r.status, r.json()["code"].as_str()), (409, Some("conflict")), "a resolved alert is not acknowledged");
    c.take_outbox();
    let again = done(
        c.api(
            Request::json(
                "POST",
                "/heart/v1/arrhythmias",
                &json!({"code": "sensors.stuck", "severity": "warning", "summary": "y"}),
                person("op"),
            )
            .with_key("report-y-1"),
            T0,
        ),
    );
    assert_eq!(again.status, 200, "{}", String::from_utf8_lossy(&again.body));
    let repeat = again.json()["data"]["id"].as_str().unwrap().to_string();
    assert_ne!(repeat, alert);
    assert!(again.json()["data"]["silencedUntil"].is_string(), "the repeat shows its silence");
    assert!(!c.take_outbox().iter().any(|m| m["type"] == "heart.arrhythmia"), "a silenced alert is not notified");
    let listed = done(c.api(Request::get("/heart/v1/arrhythmias", person("op")), T0)).json();
    assert!(listed["items"].as_array().unwrap().iter().any(|m| m["data"]["id"] == repeat.as_str()), "and is listed");
    // Ending the silence early notifies again.
    let repeat_path = format!("/heart/v1/arrhythmias/{repeat}");
    assert_eq!(patch(&mut c, &repeat_path, json!({"silencedUntil": null})).status, 200);
    let shown = done(c.api(Request::get(&repeat_path, person("op")), T0)).json();
    assert!(shown["data"].get("silencedUntil").is_none(), "{shown}");
    assert_eq!(patch(&mut c, &repeat_path, json!({"status": "resolved"})).status, 200);
    let after = done(
        c.api(
            Request::json(
                "POST",
                "/heart/v1/arrhythmias",
                &json!({"code": "sensors.stuck", "severity": "warning", "summary": "z"}),
                person("op"),
            )
            .with_key("report-z-1"),
            T0,
        ),
    );
    assert_eq!(after.status, 200, "{}", String::from_utf8_lossy(&after.body));
    assert!(c.take_outbox().iter().any(|m| m["type"] == "heart.arrhythmia"), "notified again");

    let r = done(
        c.api(
            Request::json(
                "POST",
                "/heart/v1/subscriptions",
                &json!({"sink": "https://hooks.example.org/h", "types": ["heart.arrhythmia"]}),
                person("op"),
            )
            .with_key("subscribe-1"),
            T0,
        ),
    );
    let sub = r.json()["id"].as_str().map(ToString::to_string).unwrap_or_else(|| panic!("{}", r.json()));
    c.set_subscription_status(&sub, "active");
    let msg = json!({"type": "heart.arrhythmia", "heartprivacy": "public", "data": {"severity": "warning"}});
    assert_eq!(c.deliveries(&msg).len(), 1);
    let p = format!("/heart/v1/subscriptions/{sub}");
    assert_eq!(done(c.api(Request::json("PATCH", &p, &json!({"paused": true}), person("op")), T0)).status, 200);
    assert!(c.deliveries(&msg).is_empty(), "a paused subscription gets nothing");
    assert_eq!(done(c.api(Request::json("PATCH", &p, &json!({"paused": "yes"}), person("op")), T0)).status, 400);
    assert_eq!(done(c.api(Request::json("PATCH", &p, &json!({"paused": false}), person("op")), T0)).status, 200);
    assert_eq!(c.deliveries(&msg).len(), 1);
}
