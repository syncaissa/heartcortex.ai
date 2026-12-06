//! The modules `privacy`, `ai`, `memory` and `evolving` (API Standard 4, 7,
//! 11 and 13.2 rules 6, 11, 18 and 19): happy paths, scopes, the Valve, the
//! gate and proof of presence for loosening and erasure, Stop, every bound,
//! a consent withdrawal that stops a flow at once, an erasure that leaves
//! only its record, a pin refused when the regression suite fails, and a
//! rollback to the previous pin.
use heart_core::{Caller, Config, Core, Effect, Kind, Level, Request, Response, Step};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};

const T0: u64 = 1_794_000_000_000; // 2026-11-06T21:20:00Z
const DAY: u64 = 86_400_000;

fn caller(name: &str, kind: Kind, clearance: Level, scopes: &[&str]) -> Caller {
    Caller {
        principal: Some(name.to_string()),
        kind,
        clearance,
        scopes: scopes.iter().map(ToString::to_string).collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

const ALL: &[&str] =
    &["heart.read", "heart.ask", "heart.data", "heart.approve", "heart.tend", "heart.admin", "heart.invoke"];

fn operator() -> Caller {
    caller("op", Kind::Human, Level::Private, ALL)
}

/// A person with their own data rights, but no heart.admin.
fn maria() -> Caller {
    caller("maria", Kind::Human, Level::Private, &["heart.read", "heart.ask", "heart.data"])
}

fn reader() -> Caller {
    caller("reader", Kind::Human, Level::Internal, &["heart.read"])
}

fn peer() -> Caller {
    caller("peer", Kind::Peer, Level::Internal, ALL)
}

fn agent() -> Caller {
    caller("agent", Kind::Ai, Level::Internal, ALL)
}

fn config() -> Config {
    let mut cfg = Config::example();
    let mut list = cfg.card["modules"].as_array().cloned().unwrap();
    for m in ["privacy", "ai", "memory", "evolving", "telemetry"] {
        list.push(json!(m));
    }
    cfg.card["modules"] = json!(list);
    cfg.model = true;
    cfg.autonomy_level = 2;
    cfg.pins = vec![
        json!({"purpose": "explain", "provider": "acme", "model": "acme-small-1", "pinnedAt": "2026-11-01T00:00:00Z"}),
    ];
    cfg.rules = vec![json!({"id": "learned-pump-1", "enabled": false, "origin": "learned", "status": "proposed",
        "description": "Learned: lower the setpoint when the motor runs hot",
        "when": {"signal": "temp", "op": ">", "value": 80},
        "then": {"capability": "setpoint", "arguments": {"value": 20}}})];
    cfg.modules = json!({
        "privacy": {"consents": 3, "erasures": 2, "exportMaxBytes": 1_048_576},
        "ai": {"modes": ["org-proxy"], "providers": ["acme", "other"], "dailyBudgetUsd": 1.0, "maxCallUsd": 0.05,
               "usageDays": 2},
        "memory": {"maxItems": 3, "maxSummaryBytes": 200, "shortTermSec": 3600},
        "evolving": {"suite": "pump-answers", "candidates": 2, "feedback": 2},
        "telemetry": {"logCapacity": 50}
    });
    cfg
}

fn new_core() -> Core {
    Core::new(config(), [9; 32], T0).unwrap()
}

/// The same system without a model, at the default promised level (A4), so
/// a peer's or an AI's write waits for approval instead of being refused.
fn new_core_a4() -> Core {
    let mut cfg = config();
    cfg.model = false;
    cfg.autonomy_level = 4;
    Core::new(cfg, [9; 32], T0).unwrap()
}

fn done(step: Step) -> Response {
    match step {
        Step::Done(r) => r,
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
    }
}

fn effect(step: Step) -> (u64, Effect) {
    match step {
        Step::Effect { token, effect } => (token, effect),
        Step::Done(r) => panic!("expected an effect, got {} {}", r.status, String::from_utf8_lossy(&r.body)),
    }
}

fn get(core: &mut Core, path: &str, who: Caller) -> Response {
    done(core.api(Request::get(path, who), T0))
}

fn send(method: &str, path: &str, body: &Value, who: Caller, key: Option<&str>) -> Request {
    let mut r = Request::json(method, path, body, who);
    r.idempotency_key = key.map(|k| format!("key-{k}-0000"));
    r
}

fn call(core: &mut Core, method: &str, path: &str, body: &Value, who: Caller, key: Option<&str>) -> Response {
    done(core.api(send(method, path, body, who, key), T0))
}

fn items(r: &Response) -> Vec<Value> {
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    r.json()["items"].as_array().cloned().unwrap()
}

fn digest_for(id: &str, operation: &str, args: &Value) -> String {
    let canon =
        json!({"system": "org.example.demo", "id": id, "operation": operation, "arguments": args, "physical": false});
    Sha256::digest(heart_core::jcs::to_string(&canon).as_bytes()).iter().map(|b| format!("{b:02x}")).collect()
}

/// A person's own request with proof of presence, in one call (6.3 rule 3).
fn proved(method: &str, path: &str, body: &Value, id: &str, who: Caller) -> Request {
    let presence = digest_for(id, &format!("{method} {path}"), body);
    let mut b = body.clone();
    b["actionId"] = json!(id);
    let mut who = who;
    who.presence = Some(presence);
    send(method, path, &b, who, Some(id))
}

fn rhythm(core: &mut Core) -> Vec<Value> {
    let mut r = Request::get("/heart/v1/rhythm", operator());
    r.query.push(("limit".to_string(), "500".to_string()));
    done(core.api(r, T0)).json()["items"].as_array().cloned().unwrap()
}

fn rhythm_has(core: &mut Core, name: &str) -> bool {
    rhythm(core).iter().any(|m| m["data"]["name"] == name)
}

fn inbox(core: &mut Core, id: &str, privacy: &str, subject: Option<&str>, data: Value) -> Response {
    let mut msg = json!({"specversion": "1.0", "id": id, "source": "/heart/org.example.peer/x", "type": "heart.rhythm",
        "time": "2026-11-06T21:00:00Z", "datacontenttype": "application/json", "heartversion": "1.0",
        "heartprivacy": privacy, "data": data});
    if let Some(s) = subject {
        msg["subject"] = json!(s);
    }
    call(core, "POST", "/heart/v1/inbox", &msg, caller("peer", Kind::Peer, Level::Internal, &["heart.send"]), None)
}

const A1: &str = "1f1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f51";
const A2: &str = "1f1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f52";
const A3: &str = "1f1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f53";
const A4: &str = "1f1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f54";

// ---- not offered -----------------------------------------------------------

#[test]
fn every_operation_is_501_when_its_module_is_not_offered() {
    let mut core = Core::new(Config::example(), [1; 32], T0).unwrap();
    let id = "/11111111-2222-4333-8444-555555555555";
    for (method, path) in [
        ("GET", "/heart/v1/valve/policy".to_string()),
        ("PUT", "/heart/v1/valve/policy".to_string()),
        ("GET", "/heart/v1/consents".to_string()),
        ("POST", "/heart/v1/consents".to_string()),
        ("DELETE", format!("/heart/v1/consents{id}")),
        ("POST", "/heart/v1/data/export".to_string()),
        ("POST", "/heart/v1/data/erase".to_string()),
        ("GET", "/heart/v1/ai/policy".to_string()),
        ("PUT", "/heart/v1/ai/policy".to_string()),
        ("GET", "/heart/v1/ai/usage".to_string()),
        ("GET", "/heart/v1/memory".to_string()),
        ("POST", "/heart/v1/memory/search".to_string()),
        ("DELETE", format!("/heart/v1/memory{id}")),
        ("PUT", "/heart/v1/evolution/pins/explain".to_string()),
        ("POST", "/heart/v1/evolution/rollback".to_string()),
        ("GET", "/heart/v1/evolution/lessons".to_string()),
        ("POST", "/heart/v1/feedback".to_string()),
    ] {
        let r = call(&mut core, method, &path, &json!({}), operator(), Some("k-12345"));
        assert_eq!(r.status, 501, "{method} {path}");
    }
    // getEvolution is Full level, not a module: always real.
    let e = get(&mut core, "/heart/v1/evolution", operator());
    assert_eq!((e.status, e.json()["data"]["candidates"].clone()), (200, json!([])));
}

#[test]
fn bad_module_settings_are_refused_at_start() {
    for bad in [
        json!({"privacy": {"consentRequired": ["the-moon"]}}),
        json!({"privacy": {"retentionDays": 0}}),
        json!({"ai": {"modes": ["telepathy"]}}),
        json!({"ai": {"uses": ["everything"]}}),
        json!({"ai": {"dailyBudgetUsd": -1}}),
        json!({"evolving": {"suite": ""}}),
        json!({"evolving": {"purposes": ["Not A Name"]}}),
    ] {
        let mut cfg = Config::example();
        cfg.modules = bad.clone();
        assert!(Core::new(cfg, [1; 32], T0).is_err(), "{bad}");
    }
    // With the brain module the system holds no provider keys (7.4 rule 4).
    let mut cfg = Config::example();
    cfg.card["modules"] = json!(["brain", "ai"]);
    cfg.modules = json!({"ai": {"modes": ["byok"]}});
    assert!(Core::new(cfg, [1; 32], T0).is_err());
}

// ---- Valve policy ----------------------------------------------------------

#[test]
fn the_valve_policy_is_shown_at_the_callers_clearance() {
    let mut core = new_core();
    let r = get(&mut core, "/heart/v1/valve/policy", reader());
    assert_eq!(r.json()["type"], "heart.policy");
    assert_eq!(r.json()["data"]["llmCeiling"], "internal");
    assert_eq!(r.json()["data"]["revision"], 0);
    assert!(r.json()["data"].get("_configured").is_none(), "internal fields never leave");
    let public = get(&mut core, "/heart/v1/valve/policy", Caller::anonymous()).json();
    assert!(public["data"].get("classifications").is_none(), "{public}");
}

#[test]
fn tightening_the_valve_is_a_write_and_loosening_needs_proof() {
    let mut core = new_core();
    let tighter = json!({"llmCeiling": "public", "classifications": [{"path": "rhythm:/summary", "level": "private"}],
        "retentionDays": 30});
    // Scope first.
    assert_eq!(call(&mut core, "PUT", "/heart/v1/valve/policy", &tighter, reader(), Some("v0")).status, 403);
    for bad in [
        json!({"llmCeiling": "never-share"}),
        json!({"classifications": [{"path": "nowhere", "level": "private"}]}),
        json!({"classifications": [{"path": "rhythm:/summary", "level": "secret"}]}),
        json!({"retentionDays": 0}),
        json!({"extra": 1}),
    ] {
        let r = call(&mut core, "PUT", "/heart/v1/valve/policy", &bad, operator(), Some(&format!("v-{bad}")));
        assert_eq!(r.status, 400, "{bad}");
    }
    // A person tightens it at once.
    let r = call(&mut core, "PUT", "/heart/v1/valve/policy", &tighter, operator(), Some("v1"));
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert_eq!(r.json()["data"]["revision"], 1);
    // It applies to the next message: a Rhythm summary is now private.
    let events = rhythm(&mut core);
    let mut req = Request::get("/heart/v1/rhythm", reader());
    req.query.push(("limit".into(), "500".into()));
    let seen = done(core.api(req, T0)).json()["items"].as_array().cloned().unwrap();
    assert!(events.iter().any(|m| m["data"]["summary"].is_string()));
    assert!(seen.iter().all(|m| m["data"].get("summary").is_none()), "internal callers lose the summary");
    assert!(rhythm_has(&mut core, "valve.policy.changed"));
    // Loosening without proof waits for a person, as destructive.
    let looser = json!({"llmCeiling": "internal"});
    let r = call(&mut core, "PUT", "/heart/v1/valve/policy", &looser, operator(), Some("v2"));
    assert_eq!((r.status, r.json()["data"]["risk"].clone()), (202, json!("destructive")));
    // With proof, in one call, it runs.
    let r = done(core.api(proved("PUT", "/heart/v1/valve/policy", &looser, A1, operator()), T0));
    assert_eq!((r.status, r.json()["data"]["status"].clone()), (200, json!("succeeded")), "{}", r.json());
    assert_eq!(get(&mut core, "/heart/v1/valve/policy", operator()).json()["data"]["revision"], 2);
}

#[test]
fn a_peers_valve_change_waits_and_stop_refuses_it() {
    let mut core = new_core_a4();
    let tighter = json!({"llmCeiling": "public"});
    let r = call(&mut core, "PUT", "/heart/v1/valve/policy", &tighter, peer(), Some("p1"));
    assert_eq!((r.status, r.json()["data"]["status"].clone()), (202, json!("awaiting-approval")));
    assert_eq!(r.json()["data"]["risk"], "write");
    let waiting = r.json()["data"]["id"].as_str().unwrap().to_string();
    done(core.api(Request::json("POST", "/heart/v1/tending/stop", &json!({}), operator()), T0));
    assert_eq!(
        get(&mut core, &format!("/heart/v1/actions/{waiting}"), operator()).json()["data"]["status"],
        "cancelled"
    );
    let r = call(&mut core, "PUT", "/heart/v1/valve/policy", &tighter, peer(), Some("p2"));
    assert_eq!((r.status, r.json()["code"].clone()), (409, json!("autonomy-stopped")));
}

// ---- consents --------------------------------------------------------------

/// Starts an `ask` that consults the model and returns the level its context was sent at.
fn ask_level(core: &mut Core, who: Caller) -> String {
    let step = core.api(Request::json("POST", "/heart/v1/ask", &json!({"question": "How is the pump?"}), who), T0);
    let (token, e) = effect(step);
    let Effect::Consult { request } = e else { panic!("{e:?}") };
    done(core.resume(token, Ok(json!({"id": "x", "status": "completed", "text": "Fine", "usage": {"costUsd": 0.01, "inputTokens": 100, "outputTokens": 20}})), T0));
    request["context"][0]["privacy"].as_str().unwrap().to_string()
}

#[test]
fn private_data_reaches_a_model_only_while_consent_is_granted() {
    let mut cfg = config();
    cfg.card["valve"]["llmCeiling"] = json!("private");
    let mut core = Core::new(cfg, [9; 32], T0).unwrap();
    // Configured private, but no consent: internal at most.
    assert_eq!(ask_level(&mut core, operator()), "internal");
    let r = call(
        &mut core,
        "POST",
        "/heart/v1/consents",
        &json!({"purpose": "explain alerts", "recipient": "model-provider"}),
        maria(),
        Some("c1"),
    );
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert_eq!(
        (r.json()["type"].clone(), r.json()["data"]["status"].clone()),
        (json!("heart.consent"), json!("granted"))
    );
    assert_eq!(r.json()["data"]["subject"], "maria");
    let id = r.json()["data"]["id"].as_str().unwrap().to_string();
    assert_eq!(ask_level(&mut core, operator()), "private");
    // Someone else cannot withdraw it, or even see that it exists.
    let r = call(
        &mut core,
        "DELETE",
        &format!("/heart/v1/consents/{id}"),
        &json!({}),
        caller("bob", Kind::Human, Level::Private, &["heart.data"]),
        None,
    );
    assert_eq!(r.status, 404);
    // Withdrawn: the very next call is filtered as if it had never been granted.
    let r = call(&mut core, "DELETE", &format!("/heart/v1/consents/{id}"), &json!({}), maria(), None);
    assert_eq!(r.status, 204);
    assert_eq!(ask_level(&mut core, operator()), "internal");
    assert!(rhythm_has(&mut core, "valve.consent.withdrawn"));
    let list = items(&get(&mut core, "/heart/v1/consents", reader()));
    assert_eq!(list[0]["data"]["status"], "withdrawn");
    assert!(list[0]["data"].get("subject").is_none(), "the subject is private");
}

#[test]
fn llm_ceiling_private_needs_a_consent_and_consents_are_bounded() {
    let mut core = new_core();
    let private = json!({"llmCeiling": "private"});
    let r = call(&mut core, "PUT", "/heart/v1/valve/policy", &private, operator(), Some("x1"));
    assert_eq!((r.status, r.json()["code"].clone()), (409, json!("conflict")));
    // Recording for someone else needs heart.admin.
    let body = json!({"purpose": "p", "recipient": "model-provider", "subject": "someone"});
    assert_eq!(call(&mut core, "POST", "/heart/v1/consents", &body, maria(), Some("c0")).status, 403);
    for bad in [
        json!({"recipient": "x"}),
        json!({"purpose": "p"}),
        json!({"purpose": "p", "recipient": "x", "expiresAt": "2001-01-01T00:00:00Z"}),
    ] {
        assert_eq!(
            call(&mut core, "POST", "/heart/v1/consents", &bad, maria(), Some(&format!("c-{bad}"))).status,
            400,
            "{bad}"
        );
    }
    assert_eq!(call(&mut core, "POST", "/heart/v1/consents", &body, operator(), Some("c1")).status, 200);
    let r = done(core.api(proved("PUT", "/heart/v1/valve/policy", &private, A1, operator()), T0));
    assert_eq!(r.json()["data"]["status"], "succeeded", "{}", r.json());
    // At most three; all granted, so a fourth is refused.
    for k in ["c2", "c3"] {
        assert_eq!(
            call(
                &mut core,
                "POST",
                "/heart/v1/consents",
                &json!({"purpose": k, "recipient": "peer"}),
                maria(),
                Some(k)
            )
            .status,
            200
        );
    }
    assert_eq!(
        call(
            &mut core,
            "POST",
            "/heart/v1/consents",
            &json!({"purpose": "c4", "recipient": "peer"}),
            maria(),
            Some("c4")
        )
        .status,
        409
    );
    // An expired consent makes room.
    let mut core = new_core();
    let soon = heart_core::time::rfc3339(T0 + 60_000);
    let r = call(
        &mut core,
        "POST",
        "/heart/v1/consents",
        &json!({"purpose": "p", "recipient": "peer", "expiresAt": soon}),
        maria(),
        Some("e1"),
    );
    assert_eq!(r.status, 200);
    core.tick(T0 + 120_000);
    let list = items(&done(core.api(Request::get("/heart/v1/consents", reader()), T0 + 120_000)));
    assert_eq!(list[0]["data"]["status"], "expired");
}

#[test]
fn an_ai_consent_record_waits_for_a_person() {
    let mut core = new_core_a4();
    let r = call(
        &mut core,
        "POST",
        "/heart/v1/consents",
        &json!({"purpose": "p", "recipient": "peer", "subject": "operator-1"}),
        agent(),
        Some("a1"),
    );
    assert_eq!((r.status, r.json()["data"]["status"].clone()), (202, json!("awaiting-approval")));
}

// ---- export and erasure ----------------------------------------------------

fn export(core: &mut Core, subject: &str, who: Caller) -> Response {
    call(core, "POST", "/heart/v1/data/export", &json!({"subject": subject, "authority": "self"}), who, None)
}

#[test]
fn a_person_exports_their_own_data_filtered_and_bounded() {
    let mut core = new_core();
    inbox(&mut core, "m1", "internal", Some("maria"), json!({"note": "maria asked for a cooler room"}));
    call(
        &mut core,
        "POST",
        "/heart/v1/consents",
        &json!({"purpose": "explain", "recipient": "model-provider"}),
        maria(),
        Some("c1"),
    );
    core.record("domain.visit", "domain", "info", None, "maria opened the valve");
    // Only the person, or a person with heart.admin acting for them.
    assert_eq!(export(&mut core, "maria", caller("bob", Kind::Human, Level::Private, &["heart.data"])).status, 403);
    assert_eq!(export(&mut core, "maria", caller("bot", Kind::Ai, Level::Private, ALL)).status, 403);
    assert_eq!(
        call(&mut core, "POST", "/heart/v1/data/export", &json!({"subject": "maria"}), maria(), None).status,
        400
    );
    let r = export(&mut core, "maria", maria());
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    let d = r.json()["data"].clone();
    assert_eq!(r.json()["type"], "heart.export");
    assert_eq!(d["subject"], "maria");
    assert_eq!(d["sections"]["memory"].as_array().unwrap().len(), 1);
    assert_eq!(d["sections"]["consents"].as_array().unwrap().len(), 1);
    assert!(d["sections"]["events"].as_array().unwrap().iter().any(|e| e["summary"] == "maria opened the valve"));
    assert_eq!(d["truncated"], false);
    // An administrator acting for her, at internal clearance, gets the internal view.
    let admin = caller("admin", Kind::Human, Level::Internal, ALL);
    let r = export(&mut core, "maria", admin);
    assert_eq!(r.json()["data"]["privacy"], "internal");
    assert!(r.json()["data"]["sections"]["consents"][0].get("subject").is_none());
    // The bound holds.
    let mut cfg = config();
    cfg.modules["privacy"]["exportMaxBytes"] = json!(1);
    let mut small = Core::new(cfg, [9; 32], T0).unwrap();
    for i in 0..3 {
        small.record("domain.visit", "domain", "info", None, &format!("maria visit {i}"));
    }
    let r = export(&mut small, "maria", maria());
    assert_eq!(r.json()["data"]["truncated"], true);
    assert_eq!(r.json()["data"]["sections"]["events"], json!([]));
}

#[test]
fn with_artifacts_an_export_is_stored_and_named() {
    let mut cfg = config();
    let mut list = cfg.card["modules"].as_array().cloned().unwrap();
    list.push(json!("artifacts"));
    cfg.card["modules"] = json!(list);
    cfg.modules["artifacts"] = json!({});
    let mut core = Core::new(cfg, [9; 32], T0).unwrap();
    let (t, e) = effect(core.api(
        send("POST", "/heart/v1/data/export", &json!({"subject": "maria", "authority": "self"}), maria(), None),
        T0,
    ));
    let Effect::ArtifactPut { id, content } = e else { panic!("{e:?}") };
    let package: Value = serde_json::from_slice(&content).unwrap();
    assert_eq!(package["subject"], "maria");
    let r = done(core.resume(t, Ok(json!({})), T0));
    assert_eq!(r.json()["data"]["artifactId"], id.as_str());
    assert!(r.json()["data"].get("sections").is_none());
    let a = get(&mut core, &format!("/heart/v1/artifacts/{id}"), maria());
    assert_eq!(
        (a.json()["data"]["kind"].clone(), a.json()["data"]["privacy"].clone()),
        (json!("export"), json!("private"))
    );
    assert!(a.json()["data"]["expiresAt"].is_string());
    // Erasing her data removes the stored export too.
    let req = proved("POST", "/heart/v1/data/erase", &json!({"subject": "maria", "authority": "self"}), A1, maria());
    assert_eq!(done(core.api(req, T0)).json()["data"]["status"], "succeeded");
    assert!(core.take_effects().iter().any(|(_, e)| matches!(e, Effect::ArtifactDelete { id: x } if *x == id)));
    assert_eq!(get(&mut core, &format!("/heart/v1/artifacts/{id}"), maria()).status, 404);
}

#[test]
fn erasing_needs_proof_and_leaves_only_its_record() {
    let mut core = new_core();
    inbox(&mut core, "m1", "internal", Some("maria"), json!({"note": "hello"}));
    call(
        &mut core,
        "POST",
        "/heart/v1/consents",
        &json!({"purpose": "explain", "recipient": "model-provider"}),
        maria(),
        Some("c1"),
    );
    core.record("domain.visit", "domain", "info", None, "maria opened the valve");
    let body = json!({"subject": "maria", "authority": "self", "reason": "maria is moving out"});
    // A peer is never allowed; a person needs the key, then proof.
    assert_eq!(call(&mut core, "POST", "/heart/v1/data/erase", &body, peer(), Some("e0")).status, 403);
    assert_eq!(call(&mut core, "POST", "/heart/v1/data/erase", &body, maria(), None).status, 400);
    let r = call(&mut core, "POST", "/heart/v1/data/erase", &body, maria(), Some("e1"));
    assert_eq!((r.status, r.json()["data"]["risk"].clone()), (202, json!("destructive")));
    let waiting = r.json()["data"]["id"].as_str().unwrap().to_string();
    done(core.api(
        Request::json(
            "POST",
            &format!("/heart/v1/actions/{waiting}/decision"),
            &json!({"decision": "cancel"}),
            maria(),
        ),
        T0,
    ));
    let r = done(core.api(proved("POST", "/heart/v1/data/erase", &body, A2, maria()), T0));
    assert_eq!((r.status, r.json()["data"]["status"].clone()), (200, json!("succeeded")), "{}", r.json());
    let record = r.json()["data"]["result"].clone();
    assert_eq!(record["removed"]["memory"], 1);
    assert_eq!(record["removed"]["consents"], 1);
    assert_eq!(record["by"], "the subject");
    assert_eq!(record["reason"], "[erased] is moving out");
    assert!(!record.to_string().contains("maria"), "{record}");
    assert_eq!(r.json()["data"]["arguments"]["subject"], "[erased]");
    // Nothing names her any more: not Memory, not consents, not the Rhythm, not Actions.
    assert_eq!(items(&get(&mut core, "/heart/v1/memory", operator())).len(), 0);
    assert_eq!(items(&get(&mut core, "/heart/v1/consents", operator())).len(), 0);
    let all = rhythm(&mut core);
    assert!(!serde_json::to_string(&all).unwrap().contains("maria"));
    assert!(all.iter().any(|m| m["data"]["summary"] == "[erased] opened the valve"));
    assert!(rhythm_has(&mut core, "valve.data.erased"));
    let actions = get(&mut core, "/heart/v1/actions", operator());
    assert!(!String::from_utf8_lossy(&actions.body).contains("maria"));
    // A later export holds only the record that the erasure happened.
    let d = export(&mut core, "maria", maria()).json()["data"].clone();
    for (name, list) in d["sections"].as_object().unwrap() {
        let n = list.as_array().unwrap().len();
        assert_eq!(n, usize::from(name == "erasures"), "{name}: {list}");
    }
    assert_eq!(d["sections"]["erasures"][0]["subjectDigest"], record["subjectDigest"]);
    // Erasure records are bounded.
    for (i, id) in [A3, A4].iter().enumerate() {
        let b = json!({"subject": format!("person-{i}"), "authority": "court order 12"});
        assert_eq!(
            done(core.api(proved("POST", "/heart/v1/data/erase", &b, id, operator()), T0)).json()["data"]["status"],
            "succeeded"
        );
    }
    assert_eq!(export(&mut core, "maria", maria()).json()["data"]["sections"]["erasures"], json!([]));
}

// ---- memory ----------------------------------------------------------------

#[test]
fn memory_holds_received_messages_per_clearance_and_is_bounded() {
    let mut core = new_core();
    assert_eq!(inbox(&mut core, "m1", "internal", None, json!({"note": "the north gate is stuck"})).status, 202);
    assert_eq!(inbox(&mut core, "m2", "private", None, json!({"note": "the code is 4411"})).status, 202);
    assert_eq!(
        inbox(&mut core, "m2", "private", None, json!({"note": "the code is 4411"})).status,
        202,
        "a repeat is a duplicate"
    );
    let all = items(&get(&mut core, "/heart/v1/memory", operator()));
    assert_eq!(all.len(), 2);
    assert_eq!(all[0]["type"], "heart.memory");
    assert_eq!(all[0]["data"]["scope"], "short-term");
    assert!(all[0]["data"]["expiresAt"].is_string());
    // A caller below an item's level does not see that it exists.
    let seen = items(&get(&mut core, "/heart/v1/memory", reader()));
    assert_eq!(seen.len(), 1);
    assert!(seen[0]["data"]["summary"].as_str().unwrap().contains("north gate"));
    let private_id =
        all.iter().find(|m| m["data"]["privacy"] == "private").unwrap()["data"]["id"].as_str().unwrap().to_string();
    let reader_data = caller("reader", Kind::Human, Level::Internal, &["heart.read", "heart.data"]);
    assert_eq!(
        call(&mut core, "DELETE", &format!("/heart/v1/memory/{private_id}"), &json!({}), reader_data, None).status,
        404
    );
    // Search: every word, at the caller's clearance.
    let hit = |core: &mut Core, q: &str, who: Caller| {
        items(&call(core, "POST", "/heart/v1/memory/search", &json!({"query": q}), who, None)).len()
    };
    assert_eq!(hit(&mut core, "north gate", operator()), 1);
    assert_eq!(hit(&mut core, "north code", operator()), 0);
    assert_eq!(hit(&mut core, "code", operator()), 1);
    assert_eq!(hit(&mut core, "code", reader()), 0);
    assert_eq!(
        call(&mut core, "POST", "/heart/v1/memory/search", &json!({"query": "x", "limit": 101}), operator(), None)
            .status,
        400
    );
    assert_eq!(call(&mut core, "POST", "/heart/v1/memory/search", &json!({}), operator(), None).status, 400);
    // Forgetting.
    assert_eq!(
        call(&mut core, "DELETE", &format!("/heart/v1/memory/{private_id}"), &json!({}), operator(), None).status,
        204
    );
    assert_eq!(items(&get(&mut core, "/heart/v1/memory", operator())).len(), 1);
    assert!(rhythm_has(&mut core, "valve.memory.forgotten"));
    // At most three items, oldest short-term first; long summaries are cut.
    for i in 0..4 {
        inbox(&mut core, &format!("b{i}"), "internal", None, json!({"note": "x".repeat(400), "i": i}));
    }
    let all = items(&get(&mut core, "/heart/v1/memory", operator()));
    assert_eq!(all.len(), 3);
    assert!(all.iter().all(|m| m["data"]["summary"].as_str().unwrap().len() <= 200));
    // Short-term items expire.
    core.tick(T0 + 3_600_001);
    assert_eq!(items(&done(core.api(Request::get("/heart/v1/memory", operator()), T0 + 3_600_001))).len(), 0);
}

#[test]
fn an_ai_cannot_forget_after_stop() {
    let mut core = new_core();
    inbox(&mut core, "m1", "internal", None, json!({"note": "n"}));
    let id = items(&get(&mut core, "/heart/v1/memory", operator()))[0]["data"]["id"].as_str().unwrap().to_string();
    done(core.api(Request::json("POST", "/heart/v1/tending/stop", &json!({}), operator()), T0));
    let r = call(&mut core, "DELETE", &format!("/heart/v1/memory/{id}"), &json!({}), agent(), None);
    assert_eq!((r.status, r.json()["code"].clone()), (409, json!("autonomy-stopped")));
}

#[test]
fn retention_in_the_valve_policy_bounds_memory() {
    let mut core = new_core();
    let body = json!({"retentionDays": 1});
    assert_eq!(call(&mut core, "PUT", "/heart/v1/valve/policy", &body, operator(), Some("r1")).status, 200);
    let mut cfg_core = core;
    // A long-term item from a Trial is not short-term, so only retention ends it.
    cfg_core.record("domain.note", "domain", "info", None, "x");
    inbox(&mut cfg_core, "m1", "internal", None, json!({"n": 1}));
    assert_eq!(items(&get(&mut cfg_core, "/heart/v1/memory", operator())).len(), 1);
    cfg_core.tick(T0 + DAY);
    assert_eq!(items(&done(cfg_core.api(Request::get("/heart/v1/memory", operator()), T0 + DAY))).len(), 0);
}

// ---- ai --------------------------------------------------------------------

#[test]
fn any_change_to_the_ai_policy_needs_proof() {
    let mut core = new_core();
    let r = get(&mut core, "/heart/v1/ai/policy", reader());
    assert_eq!(r.json()["type"], "heart.aipolicy");
    assert_eq!(r.json()["data"]["providers"], json!(["acme", "other"]));
    assert!(get(&mut core, "/heart/v1/ai/policy", Caller::anonymous()).json()["data"].get("providers").is_none());
    let narrower = json!({"modes": ["org-proxy"], "providers": ["acme"], "dailyBudgetUsd": 0.5, "maxCallUsd": 0.05,
        "allowFallback": false});
    assert_eq!(call(&mut core, "PUT", "/heart/v1/ai/policy", &narrower, reader(), Some("a0")).status, 403);
    assert_eq!(
        call(&mut core, "PUT", "/heart/v1/ai/policy", &json!({"modes": ["x"]}), operator(), Some("a1")).status,
        400
    );
    // Even narrowing changes budgets and providers: destructive (6.3).
    let r = call(&mut core, "PUT", "/heart/v1/ai/policy", &narrower, operator(), Some("a2"));
    assert_eq!((r.status, r.json()["data"]["risk"].clone()), (202, json!("destructive")));
    let r = done(core.api(proved("PUT", "/heart/v1/ai/policy", &narrower, A2, operator()), T0));
    assert_eq!(r.json()["data"]["status"], "succeeded", "{}", r.json());
    assert_eq!(r.json()["data"]["result"]["revision"], 1);
    assert!(rhythm_has(&mut core, "ai.policy.changed"));
    let wider = json!({"modes": ["org-proxy"], "providers": ["acme"], "dailyBudgetUsd": 5.0, "maxCallUsd": 0.05,
        "allowFallback": false});
    let r = call(&mut core, "PUT", "/heart/v1/ai/policy", &wider, operator(), Some("a3"));
    assert_eq!((r.status, r.json()["data"]["risk"].clone()), (202, json!("destructive")));
    let r = done(core.api(proved("PUT", "/heart/v1/ai/policy", &wider, A1, operator()), T0));
    assert_eq!(r.json()["data"]["status"], "succeeded", "{}", r.json());
    // A system with the brain module stays org-proxy.
    let mut cfg = config();
    let mut list = cfg.card["modules"].as_array().cloned().unwrap();
    list.push(json!("brain"));
    cfg.card["modules"] = json!(list);
    cfg.card["brain"] =
        json!({"commandCenter": {"url": "https://cc.example", "key": "11qYAYKxCrfVS_7TyWQHOg7hcvPapiMlrwIaaPcHURo"}});
    let mut braincore = Core::new(cfg, [9; 32], T0).unwrap();
    let byok = json!({"modes": ["byok"]});
    let r = call(&mut braincore, "PUT", "/heart/v1/ai/policy", &byok, operator(), Some("b1"));
    assert_eq!((r.status, r.json()["code"].clone()), (409, json!("conflict")));
}

#[test]
fn the_policy_applies_to_the_next_call_and_usage_is_counted() {
    let mut core = new_core();
    assert_eq!(ask_level(&mut core, operator()), "internal");
    let usage = items(&get(&mut core, "/heart/v1/ai/usage", reader()));
    assert_eq!(usage.len(), 1);
    assert_eq!(usage[0]["type"], "heart.usage");
    assert_eq!(usage[0]["data"]["day"], "2026-11-06");
    assert_eq!((usage[0]["data"]["calls"].clone(), usage[0]["data"]["inputTokens"].clone()), (json!(1), json!(100)));
    assert!(get(&mut core, "/heart/v1/ai/usage", Caller::anonymous()).json()["items"][0]["data"]
        .get("calls")
        .is_none());
    // A budget it would pass: 429.
    let broke =
        json!({"modes": ["org-proxy"], "providers": ["acme", "other"], "dailyBudgetUsd": 0.0, "maxCallUsd": 0.05});
    let r = done(core.api(proved("PUT", "/heart/v1/ai/policy", &broke, A1, operator()), T0));
    assert_eq!(r.json()["data"]["status"], "succeeded", "{}", r.json());
    let r =
        done(core.api(Request::json("POST", "/heart/v1/ask", &json!({"question": "How are you?"}), operator()), T0));
    assert_eq!(r.status, 429);
    // A use the policy does not allow is answered from rules, without a model.
    let only_serve = json!({"modes": ["org-proxy"], "providers": ["acme", "other"], "uses": ["serve"],
        "dailyBudgetUsd": 0.0, "maxCallUsd": 0.05});
    let r = done(core.api(proved("PUT", "/heart/v1/ai/policy", &only_serve, A2, operator()), T0));
    assert_eq!(r.json()["data"]["status"], "succeeded", "{}", r.json());
    let step = core.api(Request::json("POST", "/heart/v1/ask", &json!({"question": "How are you?"}), operator()), T0);
    let Step::Done(r) = step else { panic!("no model call") };
    assert_ne!(r.status, 429, "answered from rules, so no budget is used");
    // The usage history is bounded to two days.
    let mut core = new_core();
    for d in 0..3 {
        let now = T0 + d * DAY;
        let (t, _) =
            effect(core.api(Request::json("POST", "/heart/v1/ask", &json!({"question": "q"}), operator()), now));
        done(core.resume(t, Ok(json!({"status": "completed", "text": "ok", "usage": {"costUsd": 0.01}})), now));
    }
    assert_eq!(items(&get(&mut core, "/heart/v1/ai/usage", reader())).len(), 2);
}

#[test]
fn a_monthly_budget_counts_every_day_of_the_month() {
    let mut cfg = config();
    cfg.modules["ai"]["monthlyBudgetUsd"] = json!(0.09);
    let mut core = Core::new(cfg, [9; 32], T0).unwrap();
    let ask = |core: &mut Core, now: u64| {
        core.api(Request::json("POST", "/heart/v1/ask", &json!({"question": "q"}), operator()), now)
    };
    let (t, _) = effect(ask(&mut core, T0));
    done(core.resume(t, Ok(json!({"status": "completed", "text": "ok", "usage": {"costUsd": 0.03}})), T0));
    let (t, _) = effect(ask(&mut core, T0 + DAY));
    done(core.resume(t, Ok(json!({"status": "completed", "text": "ok", "usage": {"costUsd": 0.03}})), T0 + DAY));
    // 0.03 spent today, under the daily budget, but 0.06 this month, and a
    // call may cost 0.05: over 0.09.
    let r = done(ask(&mut core, T0 + DAY));
    assert_eq!((r.status, r.json()["code"].clone()), (429, json!("budget-exceeded")));
}

// ---- evolving --------------------------------------------------------------

/// Pins a model with proof, then answers the regression suite.
fn pin(core: &mut Core, model: &str, id: &str, answer: Result<Value, String>) -> Response {
    let body = json!({"provider": "acme", "model": model});
    let (t, e) = effect(core.api(proved("PUT", "/heart/v1/evolution/pins/explain", &body, id, operator()), T0));
    let Effect::Regression { purpose, candidate, suite, action, .. } = e else { panic!("{e:?}") };
    assert_eq!((purpose.as_str(), suite.as_str(), action.as_deref()), ("explain", "pump-answers", Some(id)));
    assert_eq!(candidate["model"], model);
    done(core.resume(t, answer, T0))
}

#[test]
fn evolution_shows_pins_candidates_and_lessons() {
    let mut core = new_core();
    let r = get(&mut core, "/heart/v1/evolution", reader());
    let d = r.json()["data"].clone();
    assert_eq!(d["pins"][0]["model"], "acme-small-1");
    assert_eq!(d["lessons"], 1);
    let lessons = items(&get(&mut core, "/heart/v1/evolution/lessons", reader()));
    assert_eq!(
        (lessons[0]["type"].clone(), lessons[0]["data"]["status"].clone()),
        (json!("heart.lesson"), json!("proposed"))
    );
    assert_eq!(lessons[0]["data"]["ruleId"], "learned-pump-1");
}

#[test]
fn a_model_is_pinned_only_after_its_regression_suite_passes() {
    let mut core = new_core();
    let body = json!({"provider": "acme", "model": "acme-large-2"});
    // Scope, purpose and body first.
    assert_eq!(call(&mut core, "PUT", "/heart/v1/evolution/pins/explain", &body, reader(), Some("p0")).status, 403);
    assert_eq!(call(&mut core, "PUT", "/heart/v1/evolution/pins/dreaming", &body, operator(), Some("p1")).status, 404);
    assert_eq!(
        call(&mut core, "PUT", "/heart/v1/evolution/pins/explain", &json!({"model": "m"}), operator(), Some("p2"))
            .status,
        400
    );
    let other = json!({"provider": "elsewhere", "model": "m"});
    assert_eq!(
        call(&mut core, "PUT", "/heart/v1/evolution/pins/explain", &other, operator(), Some("p3")).status,
        409,
        "the AI policy does not allow it"
    );
    let same = json!({"provider": "acme", "model": "acme-small-1"});
    assert_eq!(call(&mut core, "PUT", "/heart/v1/evolution/pins/explain", &same, operator(), Some("p4")).status, 409);
    // Destructive: without proof it waits.
    let r = call(&mut core, "PUT", "/heart/v1/evolution/pins/explain", &body, operator(), Some("p5"));
    assert_eq!((r.status, r.json()["data"]["risk"].clone()), (202, json!("destructive")));
    // Fails the suite: nothing changes.
    let r = pin(
        &mut core,
        "acme-large-2",
        A1,
        Ok(json!({"passed": false, "score": 0.4, "findings": ["3 of 10 answers wrong"]})),
    );
    assert_eq!(r.json()["data"]["status"], "failed", "{}", r.json());
    assert!(r.json()["data"]["error"].as_str().unwrap().contains("3 of 10"));
    assert!(rhythm_has(&mut core, "evolving.model.rejected"));
    let d = get(&mut core, "/heart/v1/evolution", operator()).json()["data"].clone();
    assert_eq!(d["pins"][0]["model"], "acme-small-1");
    assert_eq!(d["candidates"][0]["state"], "rejected");
    assert_eq!(d["candidates"][0]["regression"]["passed"], false);
    assert_eq!(
        call(&mut core, "POST", "/heart/v1/evolution/rollback", &json!({}), operator(), Some("rb0")).status,
        409
    );
    // Passes: pinned, recorded, and the old pin is kept for rollback.
    let r = pin(&mut core, "acme-large-2", A2, Ok(json!({"passed": true, "score": 0.97, "findings": []})));
    assert_eq!(r.json()["data"]["status"], "succeeded", "{}", r.json());
    assert!(rhythm_has(&mut core, "evolving.model.adopted"));
    let d = get(&mut core, "/heart/v1/evolution", operator()).json()["data"].clone();
    assert_eq!(
        (d["pins"][0]["model"].clone(), d["pins"][0]["regression"]["score"].clone()),
        (json!("acme-large-2"), json!(0.97))
    );
    assert_eq!(get(&mut core, "/heart/v1/pulse", operator()).json()["data"]["ai"]["model"], "acme-large-2");
    // The next model call is pinned to it.
    let (_, e) = effect(core.api(Request::json("POST", "/heart/v1/ask", &json!({"question": "q"}), operator()), T0));
    let Effect::Consult { request } = e else { panic!() };
    assert_eq!(request["modelPolicy"]["pinned"]["model"], "acme-large-2");
    assert_eq!(request["modelPolicy"]["allowFallback"], true);
    // Rollback returns to the previous pin, once. It is a write.
    let r = call(&mut core, "POST", "/heart/v1/evolution/rollback", &json!({}), operator(), Some("rb1"));
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert_eq!(r.json()["data"]["pins"][0]["model"], "acme-small-1");
    assert_eq!(
        call(&mut core, "POST", "/heart/v1/evolution/rollback", &json!({}), operator(), Some("rb2")).status,
        409
    );
    // Candidates are bounded.
    assert_eq!(
        get(&mut core, "/heart/v1/evolution", operator()).json()["data"]["candidates"].as_array().unwrap().len(),
        2
    );
}

#[test]
fn stop_cancels_a_running_regression_and_no_suite_refuses() {
    let mut core = new_core();
    let body = json!({"provider": "acme", "model": "acme-large-2"});
    let (t, _) = effect(core.api(proved("PUT", "/heart/v1/evolution/pins/explain", &body, A1, operator()), T0));
    let a = get(&mut core, &format!("/heart/v1/actions/{A1}"), operator()).json()["data"].clone();
    assert_eq!((a["status"].clone(), a["cancellable"].clone()), (json!("running"), json!(true)));
    // A second test for the same purpose waits its turn.
    let other = json!({"provider": "acme", "model": "acme-large-3"});
    assert_eq!(call(&mut core, "PUT", "/heart/v1/evolution/pins/explain", &other, operator(), Some("x")).status, 409);
    done(core.api(Request::json("POST", "/heart/v1/tending/stop", &json!({}), operator()), T0));
    assert!(core.cancel_requested(A1));
    let r = done(core.resume(t, Ok(json!({"cancelled": true})), T0));
    assert_eq!(r.json()["data"]["status"], "cancelled");
    assert_eq!(get(&mut core, "/heart/v1/evolution", operator()).json()["data"]["pins"][0]["model"], "acme-small-1");
    // An AI's pin change after Stop is refused.
    let r = call(&mut core, "PUT", "/heart/v1/evolution/pins/explain", &body, agent(), Some("ai"));
    assert_eq!(r.status, 409);
    // Without a suite, no model can be adopted.
    let mut cfg = config();
    cfg.modules["evolving"] = json!({});
    let mut bare = Core::new(cfg, [9; 32], T0).unwrap();
    let r = call(&mut bare, "PUT", "/heart/v1/evolution/pins/explain", &body, operator(), Some("n"));
    assert_eq!((r.status, r.json()["code"].clone()), (409, json!("conflict")));
}

#[test]
fn feedback_is_kept_bounded_and_exported() {
    let mut core = new_core();
    // An answer from /ask, rated by its receiptId.
    let (t, e) = effect(core.api(Request::json("POST", "/heart/v1/ask", &json!({"question": "q"}), maria()), T0));
    let Effect::Consult { request } = e else { panic!() };
    let receipt = request["receiptId"].as_str().unwrap().to_string();
    done(core.resume(t, Ok(json!({"status": "completed", "text": "ok"})), T0));
    let rate = |core: &mut Core, body: Value| call(core, "POST", "/heart/v1/feedback", &body, maria(), None);
    assert_eq!(
        rate(&mut core, json!({"about": "answer", "id": receipt, "rating": 2, "comment": "too vague"})).status,
        204
    );
    assert_eq!(rate(&mut core, json!({"about": "answer", "id": "nope", "rating": 2})).status, 404);
    assert_eq!(rate(&mut core, json!({"about": "answer", "id": receipt, "rating": 9})).status, 400);
    assert_eq!(rate(&mut core, json!({"about": "everything", "id": receipt, "rating": 1})).status, 400);
    let lesson =
        items(&get(&mut core, "/heart/v1/evolution/lessons", reader()))[0]["data"]["id"].as_str().unwrap().to_string();
    assert_eq!(rate(&mut core, json!({"about": "lesson", "id": lesson, "rating": 5})).status, 204);
    assert_eq!(
        call(
            &mut core,
            "POST",
            "/heart/v1/feedback",
            &json!({"about": "lesson", "id": lesson, "rating": 5}),
            reader(),
            None
        )
        .status,
        403
    );
    assert!(rhythm_has(&mut core, "evolving.feedback.received"));
    let d = export(&mut core, "maria", maria()).json()["data"].clone();
    assert_eq!(d["sections"]["feedback"].as_array().unwrap().len(), 2);
    assert_eq!(d["sections"]["receipts"].as_array().unwrap().len(), 1, "the transfer made for her");
    // At most two kept.
    assert_eq!(rate(&mut core, json!({"about": "lesson", "id": lesson, "rating": 4})).status, 204);
    let d = export(&mut core, "maria", maria()).json()["data"].clone();
    assert_eq!(d["sections"]["feedback"].as_array().unwrap().len(), 2);
    assert_eq!(d["sections"]["feedback"][1]["rating"], 4);
}

#[test]
fn policies_pins_and_memory_survive_a_restart() {
    let mut core = new_core();
    assert_eq!(
        call(&mut core, "PUT", "/heart/v1/valve/policy", &json!({"llmCeiling": "public"}), operator(), Some("v1"))
            .status,
        200
    );
    inbox(&mut core, "m1", "internal", None, json!({"n": 1}));
    pin(&mut core, "acme-large-2", A1, Ok(json!({"passed": true})));
    let saved = core.snapshot();
    let mut again = Core::new(config(), [9; 32], T0).unwrap();
    again.restore(&saved).unwrap();
    assert_eq!(get(&mut again, "/heart/v1/valve/policy", operator()).json()["data"]["llmCeiling"], "public");
    assert_eq!(get(&mut again, "/heart/v1/card", operator()).json()["data"]["valve"]["llmCeiling"], "public");
    assert_eq!(items(&get(&mut again, "/heart/v1/memory", operator())).len(), 1);
    assert_eq!(get(&mut again, "/heart/v1/evolution", operator()).json()["data"]["pins"][0]["model"], "acme-large-2");
    // The owner changed the Card's valve: that wins, as a new revision.
    let mut cfg = config();
    cfg.card["valve"]["llmCeiling"] = json!("public");
    cfg.card["valve"]["classifications"] = json!([{"path": "memory:/origin", "level": "private"}]);
    let mut changed = Core::new(cfg, [9; 32], T0).unwrap();
    changed.restore(&saved).unwrap();
    let p = get(&mut changed, "/heart/v1/valve/policy", operator()).json()["data"].clone();
    assert_eq!((p["revision"].clone(), p["classifications"][0]["path"].clone()), (json!(2), json!("memory:/origin")));
}

#[test]
fn private_data_goes_to_a_subscriber_only_with_consent() {
    let mut cfg = config();
    cfg.modules["privacy"]["consentRequired"] = json!(["model-provider", "subscriber"]);
    cfg.card["valve"]["classifications"] = json!([{"path": "rhythm:/summary", "level": "private"}]);
    let mut core = Core::new(cfg, [9; 32], T0).unwrap();
    let owner = caller("maria", Kind::Human, Level::Private, &["heart.subscribe", "heart.data", "heart.read"]);
    let sub = json!({"sink": "https://hooks.example/heart", "types": ["heart.rhythm"]});
    let r = call(&mut core, "POST", "/heart/v1/subscriptions", &sub, owner.clone(), Some("sub1"));
    let id = r.json()["id"].as_str().unwrap().to_string();
    core.set_subscription_status(&id, "active");
    let summary = |core: &mut Core| {
        let msg = core.message(
            "heart.rhythm",
            json!({"sequence": 1, "name": "domain.x", "category": "domain",
            "severity": "info", "summary": "the door opened"}),
            T0,
        );
        core.deliveries(&msg)[0].2["data"].get("summary").cloned()
    };
    assert_eq!(summary(&mut core), None, "no consent: delivered at internal");
    let r = call(
        &mut core,
        "POST",
        "/heart/v1/consents",
        &json!({"purpose": "alerts", "recipient": "https://hooks.example/heart"}),
        owner.clone(),
        Some("s1"),
    );
    let consent = r.json()["data"]["id"].as_str().unwrap().to_string();
    assert_eq!(summary(&mut core), Some(json!("the door opened")));
    assert_eq!(
        call(&mut core, "DELETE", &format!("/heart/v1/consents/{consent}"), &json!({}), owner, None).status,
        204
    );
    assert_eq!(summary(&mut core), None, "withdrawn: the next delivery is filtered at once");
}
