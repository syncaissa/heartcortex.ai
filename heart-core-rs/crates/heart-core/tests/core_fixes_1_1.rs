//! The reference Core brought to the HEART-CORTEX 1.1 rules where it differed
//! (owner decisions of 9 Dec 2026). Each test names its Part 9 test ID and
//! the clauses it checks.
use heart_core::{Caller, Config, Core, Kind, Level, Request, Step};
use serde_json::{json, Value};

const T0: u64 = 1_794_000_000_000;

fn person(name: &str, clearance: Level) -> Caller {
    Caller {
        principal: Some(name.to_string()),
        kind: Kind::Human,
        clearance,
        scopes: [
            "heart.read",
            "heart.ask",
            "heart.invoke",
            "heart.approve",
            "heart.tend",
            "heart.configure",
            "heart.subscribe",
            "heart.admin",
            "heart.operate",
        ]
        .iter()
        .map(ToString::to_string)
        .collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

fn operator() -> Caller {
    person("op", Level::Private)
}

fn as_kind(name: &str, kind: Kind) -> Caller {
    Caller { kind, ..person(name, Level::Internal) }
}

fn done(step: Step) -> heart_core::Response {
    match step {
        Step::Done(r) => r,
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
    }
}

static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
fn key() -> String {
    format!("fix-key-{:08}", NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed))
}

fn send(method: &str, path: &str, body: &Value, who: Caller) -> Request {
    Request::json(method, path, body, who).with_key(&key())
}

fn code(r: &heart_core::Response) -> (u16, String) {
    (r.status, r.json()["code"].as_str().unwrap_or("").to_string())
}

fn pump() -> Value {
    json!({"name": "com.acme.pump.set_flow", "kind": "command", "title": "Set pump flow",
        "description": "Set the flow target of a pump.",
        "inputSchema": {"type": "object", "required": ["litresPerMin"], "additionalProperties": false,
            "properties": {"litresPerMin": {"type": "integer", "minimum": 0, "maximum": 120, "default": 20}}},
        "risk": "write", "privacy": "internal", "physical": true, "callers": ["human", "ai", "rule"],
        "native": {"protocol": "modbus-tcp", "target": "unit:3",
            "request": {"function": 6, "register": 40021, "value": "{{arguments.litresPerMin}}"}}})
}

fn core_with(f: impl FnOnce(&mut Config)) -> Core {
    let mut cfg = Config::example();
    cfg.custom = vec![pump()];
    f(&mut cfg);
    Core::new(cfg, [7; 32], T0).unwrap()
}

fn action(core: &mut Core, id: &str) -> Value {
    done(core.api(Request::get(&format!("/heart/v1/actions/{id}"), operator()), T0)).json()["data"].clone()
}

fn approve_with_proof(core: &mut Core, id: &str, who: &str, now: u64) -> heart_core::Response {
    let mut approver = person(who, Level::Private);
    approver.presence = action(core, id)["digest"].as_str().map(ToString::to_string);
    done(core.api(
        Request::json("POST", &format!("/heart/v1/actions/{id}/decision"), &json!({"decision": "approve"}), approver),
        now,
    ))
}

// ---- P6-GATE: Connected writes on alerts and subscriptions are gated ------
// HC 6.2.4(2), HC 14.5.1(2), HC 6.2.3(15) (STRICT-A Core gap; owner decision 1).

#[test]
fn p6_gate_connected_writes_from_ai_and_peer_ask_a_person() {
    let mut core = core_with(|_| {});
    let hook = json!({"sink": "https://hooks.example/h", "types": ["heart.pulse"]});
    // A person's own write runs at once (HC 6.2.3(15), human column).
    let r = done(core.api(send("POST", "/heart/v1/subscriptions", &hook, operator()), T0));
    assert_eq!(r.status, 201, "{}", r.json());
    // An AI or a peer that is not allowlisted waits for a person.
    for (who, kind) in [("assistant", Kind::Ai), ("neighbour", Kind::Peer)] {
        let r = done(core.api(send("POST", "/heart/v1/subscriptions", &hook, as_kind(who, kind)), T0));
        assert_eq!(r.status, 202, "{who}: {}", r.json());
        assert_eq!(r.json()["data"]["status"], "awaiting-approval");
        let r = done(core.api(
            send(
                "POST",
                "/heart/v1/arrhythmias",
                &json!({"code": "sensors.stuck", "summary": "x"}),
                as_kind(who, kind),
            ),
            T0,
        ));
        assert_eq!(r.status, 202, "{who}: {}", r.json());
    }
    let listed = done(core.api(Request::get("/heart/v1/arrhythmias", operator()), T0)).json();
    assert!(listed["items"].as_array().unwrap().is_empty(), "nothing was raised before approval: {listed}");
    // Once approved, the subscription is the asker's, at the asker's clearance.
    let ai = as_kind("assistant", Kind::Ai);
    let r = done(core.api(send("POST", "/heart/v1/subscriptions", &hook, ai.clone()), T0));
    let id = r.json()["data"]["id"].as_str().unwrap().to_string();
    let r = approve_with_proof(&mut core, &id, "owner", T0 + 10);
    assert_eq!(r.json()["data"]["status"], "succeeded", "{}", r.json());
    let mine = done(core.api(Request::get("/heart/v1/subscriptions", ai.clone()), T0 + 20)).json();
    assert_eq!(mine["items"].as_array().unwrap().len(), 1, "it belongs to the AI that asked: {mine}");
    let sub = mine["items"][0]["id"].as_str().unwrap().to_string();
    // Pausing and deleting it are gated too; a subscription that is not the
    // caller's is refused before anyone is asked.
    let r =
        done(core.api(
            send("PATCH", &format!("/heart/v1/subscriptions/{sub}"), &json!({"paused": true}), ai.clone()),
            T0 + 30,
        ));
    assert_eq!(r.status, 202, "{}", r.json());
    let r = done(core.api(send("DELETE", &format!("/heart/v1/subscriptions/{sub}"), &json!({}), ai), T0 + 30));
    assert_eq!(r.status, 202, "{}", r.json());
    let other = as_kind("other-agent", Kind::Ai);
    let r = done(core.api(send("DELETE", &format!("/heart/v1/subscriptions/{sub}"), &json!({}), other), T0 + 30));
    assert_eq!(r.status, 404);
    // An alert patch from a peer waits as well.
    let r = done(core.api(
        send("POST", "/heart/v1/arrhythmias", &json!({"code": "sensors.stuck", "summary": "x"}), operator()),
        T0 + 40,
    ));
    let alert = r.json()["data"]["id"].as_str().unwrap().to_string();
    let r = done(core.api(
        send(
            "PATCH",
            &format!("/heart/v1/arrhythmias/{alert}"),
            &json!({"status": "resolved"}),
            as_kind("neighbour", Kind::Peer),
        ),
        T0 + 50,
    ));
    assert_eq!(r.status, 202, "{}", r.json());
    let a = done(core.api(Request::get(&format!("/heart/v1/arrhythmias/{alert}"), operator()), T0 + 50)).json();
    assert_ne!(a["data"]["status"], "resolved", "{a}");
    // A request that could never run is refused before the gate.
    let r = done(core.api(
        send("POST", "/heart/v1/subscriptions", &json!({"sink": "http://x", "types": []}), as_kind("a", Kind::Ai)),
        T0,
    ));
    assert_eq!(r.status, 400);
}

// ---- P4-IDEMPOTENCY: HC 4.4.3(3), (5), (6) (STRICT-C Q2) -------------------

#[test]
fn p4_idempotency_fire_and_serve_need_a_key() {
    let mut core = core_with(|c| {
        let mut m: Vec<Value> = c.card["modules"].as_array().cloned().unwrap_or_default();
        m.push(json!("safety"));
        c.card["modules"] = json!(m);
    });
    let r = done(
        core.api(Request::json("POST", "/heart/v1/serve", &json!({"text": "what is the status"}), operator()), T0),
    );
    assert_eq!(code(&r), (400, "invalid-request".to_string()), "serve is not exempt");
    let r = done(core.api(
        Request::json("POST", "/heart/v1/actions/6f1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f50/execute", &json!({}), operator()),
        T0,
    ));
    assert_eq!(code(&r), (400, "invalid-request".to_string()), "firing is not exempt");
    // A decision stays exempt: this one finds no Action, it is not refused for its key.
    let r = done(core.api(
        Request::json(
            "POST",
            "/heart/v1/actions/6f1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f50/decision",
            &json!({"decision": "deny"}),
            operator(),
        ),
        T0,
    ));
    assert_eq!(r.status, 404);
}

#[test]
fn p4_idempotency_keys_are_kept_24_hours_even_when_the_store_is_full() {
    let mut core = core_with(|c| c.store_capacity = 4);
    let report = |core: &mut Core, k: &str, n: u32, now: u64| {
        let body = json!({"code": "sensors.stuck", "summary": format!("report {n}"), "component": format!("c{n}")});
        done(core.api(Request::json("POST", "/heart/v1/arrhythmias", &body, operator()).with_key(k), now))
    };
    for n in 0..4 {
        assert_eq!(report(&mut core, &format!("full-key-{n}"), n, T0).status, 200);
    }
    // Full of keys under 24 hours old: a new keyed request is refused, never
    // run with an old key dropped.
    let r = report(&mut core, "full-key-9", 9, T0 + 1000);
    assert_eq!(code(&r), (429, "rate-limited".to_string()));
    // The first key still answers its first answer.
    let r = report(&mut core, "full-key-0", 0, T0 + 2000);
    assert_eq!(r.status, 200);
    // Stop only lowers risk: it still runs.
    let r = done(core.api(send("POST", "/heart/v1/tending/stop", &json!({}), operator()), T0 + 3000));
    assert!(r.status < 300, "{}", r.json());
    // After 24 hours the old keys may go.
    core.tick(T0 + 86_400_000 + 5000);
    let r = report(&mut core, "full-key-9", 9, T0 + 86_400_000 + 6000);
    assert_ne!(r.status, 429, "{}", r.json());
    // A Basic device may keep only its last keys instead (HC 4.4.3(6)).
    let mut basic = core_with(|c| {
        c.store_capacity = 9;
        c.card["featureSet"] = json!("basic");
    });
    for n in 0..12 {
        assert_ne!(report(&mut basic, &format!("basic-key-{n}"), n, T0).status, 429, "basic: {n}");
    }
}

// ---- P6-PRESENCE: HC 6.3.6(2), (2)(a), (2)(d) (STRICT-F Q3) ----------------

#[test]
fn p6_presence_codes_follow_the_clauses() {
    let mut core = core_with(|_| {});
    let ai = as_kind("assistant", Kind::Ai);
    let r = done(core.api(
        send(
            "POST",
            "/heart/v1/capabilities/com.acme.pump.set_flow/invoke",
            &json!({"arguments": {"litresPerMin": 9}}),
            ai,
        ),
        T0,
    ));
    assert_eq!(r.status, 202, "{}", r.json());
    let id = r.json()["data"]["id"].as_str().unwrap().to_string();
    let decide = |core: &mut Core, body: Value, who: Caller| {
        done(core.api(Request::json("POST", &format!("/heart/v1/actions/{id}/decision"), &body, who), T0))
    };
    // No presence: presence-required (HC 6.3.6(2)).
    assert_eq!(code(&decide(&mut core, json!({"decision": "approve"}), operator())).1, "presence-required");
    // A verified proof over another digest: presence-invalid (HC 6.3.6(2)(a)).
    let mut wrong = operator();
    wrong.presence = Some("0".repeat(64));
    assert_eq!(code(&decide(&mut core, json!({"decision": "approve"}), wrong)), (403, "presence-invalid".to_string()));
    // device-button on a decision for another person's Action carries no proof:
    // presence-required (HC 6.3.6(2)(d)).
    assert_eq!(
        code(&decide(&mut core, json!({"decision": "approve", "presence": {"method": "device-button"}}), operator())),
        (403, "presence-required".to_string())
    );
}

// ---- P8-CUSTOM-CHECK: deleting a definition fails its pending Actions ------
// Part 8 Section 9.5 table, HC 8.9.5(2) (STRICT-D Q3).

#[test]
fn p8_custom_check_deleting_a_definition_fails_its_waiting_actions() {
    let mut core = core_with(|_| {});
    let ai = as_kind("assistant", Kind::Ai);
    let r = done(core.api(
        send(
            "POST",
            "/heart/v1/capabilities/com.acme.pump.set_flow/invoke",
            &json!({"arguments": {"litresPerMin": 9}}),
            ai,
        ),
        T0,
    ));
    let id = r.json()["data"]["id"].as_str().unwrap().to_string();
    assert_eq!(action(&mut core, &id)["status"], "awaiting-approval");
    // The owner deletes the definition, with proof (a destructive... or write change: approve if asked).
    let r = done(core.api(send("DELETE", "/heart/v1/custom/com.acme.pump.set_flow", &json!({}), operator()), T0 + 10));
    assert!(r.status == 204 || r.status == 202, "{}", String::from_utf8_lossy(&r.body));
    if r.status == 202 {
        let del = r.json()["data"]["id"].as_str().unwrap().to_string();
        approve_with_proof(&mut core, &del, "owner", T0 + 20);
    }
    let a = action(&mut core, &id);
    assert_eq!(a["status"], "failed", "{a}");
    // Approving it now cannot send anything.
    let r = approve_with_proof(&mut core, &id, "owner", T0 + 30);
    assert_eq!(r.status, 409, "{}", r.json());
}

// ---- P8-PROFILE-LIMITS: HC 8.3(2)(k) region codes (STRICT-D Q4) ------------

#[test]
fn p8_profile_limits_a_user_assigned_region_must_be_defined_by_a_claimed_profile() {
    use heart_core::profile::{is_user_assigned_region, known, problems_with};
    for (c, user) in
        [("XS", true), ("AA", true), ("QM", true), ("QZ", true), ("ZZ", true), ("DE", false), ("QL", false)]
    {
        assert_eq!(is_user_assigned_region(c), user, "{c}");
    }
    let mut known = known();
    let mut space = known[0].clone();
    space.name = "space-test".to_string();
    space.region_codes = vec!["XS".to_string()];
    known.push(space);
    let card = |region: &str, profiles: Value| json!({"brain": {"region": region}, "profiles": profiles});
    let region_problems = |card: &Value| {
        problems_with(card, &known).into_iter().filter(|p| p.requirement == "brain.regionCodes").collect::<Vec<_>>()
    };
    assert!(region_problems(&card("DE", json!([]))).is_empty());
    assert!(region_problems(&card("US-CA", json!([]))).is_empty());
    assert!(region_problems(&card("ZZ", json!([]))).is_empty(), "ZZ means no region");
    assert!(region_problems(&card("XS", json!(["space-test"]))).is_empty());
    let p = region_problems(&card("XS", json!([])));
    assert!(p.len() == 1 && p[0].refuses_start, "{p:?}");
    let p = region_problems(&card("XQ", json!(["space-test"])));
    assert!(p.len() == 1 && p[0].refuses_start, "{p:?}");
}

// ---- P2-A1-4: every alert not fixed without a person reaches the route -----
// HC 2.4(5), (5)(a); Part 3 Section 3.4 (STRICT-P Q1; owner decision 6).

fn alerts(core: &mut Core, now: u64) -> Vec<Value> {
    done(core.api(Request::get("/heart/v1/arrhythmias", operator()), now)).json()["items"]
        .as_array()
        .unwrap()
        .iter()
        .map(|i| i["data"].clone())
        .collect()
}

#[test]
fn p2_a1_4_an_unfixed_alert_is_escalated_whatever_its_severity() {
    let mut core = core_with(|c| {
        c.escalate_after_sec = 5;
        c.escalate_to = Some("owner-app".to_string());
    });
    for (n, severity) in ["info", "warning"].iter().enumerate() {
        let body =
            json!({"code": "sensors.stuck", "severity": severity, "summary": "stuck", "component": format!("s{n}")});
        assert_eq!(done(core.api(send("POST", "/heart/v1/arrhythmias", &body, operator()), T0)).status, 200);
    }
    // One acknowledged by a person has reached a person already.
    let body = json!({"code": "sensors.drift", "severity": "error", "summary": "drift"});
    let a = done(core.api(send("POST", "/heart/v1/arrhythmias", &body, operator()), T0)).json()["data"]["id"].clone();
    let a = a.as_str().unwrap();
    let r =
        done(core.api(
            send("PATCH", &format!("/heart/v1/arrhythmias/{a}"), &json!({"status": "acknowledged"}), operator()),
            T0,
        ));
    assert_eq!(r.status, 200, "{}", r.json());
    core.tick(T0 + 1000);
    assert!(alerts(&mut core, T0 + 1000).iter().all(|a| a["status"] != "escalated"), "a person may still respond");
    core.tick(T0 + 6000);
    let list = alerts(&mut core, T0 + 6000);
    for alert in &list {
        if alert["code"] == "sensors.drift" {
            assert_eq!(alert["status"], "acknowledged");
            continue;
        }
        assert_eq!(alert["status"], "escalated", "{alert}");
        assert!(alert["escalation"]["at"].is_string() && alert["escalation"]["reason"].is_string(), "{alert}");
        assert_eq!(alert["escalation"]["to"], "owner-app");
    }
}

#[test]
fn p2_a1_4_at_a2_every_alert_goes_to_a_person() {
    let mut core = core_with(|c| {
        c.autonomy_level = 2;
        c.escalate_after_sec = 5;
    });
    let body = json!({"code": "sensors.stuck", "severity": "info", "summary": "stuck"});
    done(core.api(send("POST", "/heart/v1/arrhythmias", &body, operator()), T0));
    core.tick(T0 + 6000);
    let a = &alerts(&mut core, T0 + 6000)[0];
    assert_eq!(a["status"], "escalated");
    assert!(a["escalation"]["reason"].as_str().unwrap().contains("fixes nothing"), "{a}");
}

#[test]
fn p2_a1_4_an_automatic_fix_gets_its_time_then_the_alert_goes_to_a_person() {
    let rule = json!({"id": "r", "enabled": true, "status": "adopted", "adoptedPhysical": true,
        "when": {"event": "x.happened"},
        "then": {"raise": {"code": "flow.low", "severity": "warning"},
                 "capability": "com.acme.pump.set_flow", "arguments": {"litresPerMin": 5}}});
    let mut core = core_with(|c| {
        c.rules = vec![rule];
        c.escalate_after_sec = 30;
    });
    core.record("x.happened", "domain", "info", None, "trigger");
    core.tick(T0 + 1000);
    let a = &alerts(&mut core, T0 + 1000)[0];
    assert_eq!(a["status"], "tending", "a running automatic fix is given its time: {a}");
    core.tick(T0 + 31_000);
    let a = &alerts(&mut core, T0 + 31_000)[0];
    assert_eq!(a["status"], "escalated", "{a}");
}

// ---- P7-GROUNDING: HC 7.6.1(2), (3) (STRICT-E Q-E3, test 1) ----------------

fn twin_pumps() -> Core {
    let mut a = pump();
    a["name"] = json!("com.acme.pump.left.set_flow");
    a["title"] = json!("Set pump flow");
    let mut b = pump();
    b["name"] = json!("com.acme.pump.right.set_flow");
    b["title"] = json!("Set pump flow");
    let mut cfg = Config::example();
    cfg.custom = vec![a, b];
    Core::new(cfg, [7; 32], T0).unwrap()
}

fn serve(core: &mut Core, text: &str) -> Step {
    core.api(send("POST", "/heart/v1/serve", &json!({"text": text}), operator()), T0)
}

#[test]
fn p7_grounding_two_targets_that_fit_make_the_core_ask() {
    let mut core = twin_pumps();
    let body = done(serve(&mut core, "Set the pump flow to 40 litres per minute")).json();
    assert_eq!(body["outcome"], "needs-clarification", "{body}");
    assert!(body.get("actionId").is_none(), "nothing is created while two targets remain: {body}");
}

fn consulted(text: &str, reply: Value) -> Value {
    let mut cfg = Config::example();
    cfg.custom = vec![pump()];
    cfg.model = true;
    cfg.autonomy_level = 2;
    let mut core = Core::new(cfg, [7; 32], T0).unwrap();
    let Step::Effect { token, .. } = serve(&mut core, text) else { panic!("should consult the model") };
    done(core.resume(token, Ok(json!({"json": reply, "usage": {"costUsd": 0.0}})), T0)).json()
}

#[test]
fn p7_grounding_invented_values_and_unchecked_claims_are_refused() {
    let ask = "make the pump go a bit faster please";
    let target = "com.acme.pump.set_flow";
    // An invented value claimed as stated.
    let b = consulted(
        ask,
        json!({"target": target, "arguments": {"litresPerMin": 120}, "grounding": {"litresPerMin": "stated"}}),
    );
    assert_eq!(b["outcome"], "needs-clarification", "{b}");
    // A default that is not the definition's default.
    let b = consulted(
        ask,
        json!({"target": target, "arguments": {"litresPerMin": 120}, "grounding": {"litresPerMin": "default"}}),
    );
    assert_eq!(b["outcome"], "needs-clarification", "{b}");
    // A claim the Core cannot check.
    let b = consulted(
        ask,
        json!({"target": target, "arguments": {"litresPerMin": 7}, "grounding": {"litresPerMin": "system-state"}}),
    );
    assert_eq!(b["outcome"], "needs-clarification", "{b}");
    // No claim at all.
    let b = consulted(ask, json!({"target": target, "arguments": {"litresPerMin": 7}, "grounding": {}}));
    assert_eq!(b["outcome"], "needs-clarification", "{b}");
    // The definition's own default is accepted, and the request waits for a person.
    let b = consulted(
        ask,
        json!({"target": target, "arguments": {"litresPerMin": 20}, "grounding": {"litresPerMin": "default"}}),
    );
    assert_ne!(b["outcome"], "needs-clarification", "{b}");
}

// ---- 1.1 operations of modules this Core does not offer --------------------
// postAgentsPlansPlanIdCancel (STRICT-J Q1), deleteEvolutionDriftId
// (STRICT-G Q2): the Agents module and drift records are not built in this
// Core, so it answers 501 not-implemented (API Standard 5.6).

#[test]
fn p3_501_new_operations_of_modules_not_offered() {
    let mut core = core_with(|_| {});
    for (method, path) in [("POST", "/heart/v1/agents/plans/p1/cancel"), ("DELETE", "/heart/v1/evolution/drift/d1")] {
        let r = done(core.api(send(method, path, &json!({}), operator()), T0));
        assert_eq!(code(&r), (501, "not-implemented".to_string()), "{method} {path}");
    }
}

/// P2-A1-4 with a silence (owner decision 9 Dec 2026): a silenced alert is not
/// escalated while the silence lasts; a silence always ends (at most 30 days
/// ahead); when it ends and the alert is still unfixed, it escalates.
#[test]
fn p2_a1_4_a_silence_holds_escalation_only_until_it_ends() {
    let mut core = core_with(|c| c.escalate_after_sec = 5);
    let body = json!({"code": "sensors.stuck", "severity": "warning", "summary": "stuck"});
    let id = done(core.api(send("POST", "/heart/v1/arrhythmias", &body, operator()), T0)).json()["data"]["id"]
        .as_str()
        .unwrap()
        .to_string();
    let path = format!("/heart/v1/arrhythmias/{id}");
    // Open-ended or too long: refused.
    for bad in [json!("forever"), json!(heart_core::time::rfc3339(T0 + 31 * 86_400_000))] {
        let r = done(core.api(send("PATCH", &path, &json!({"silencedUntil": bad}), operator()), T0));
        assert_eq!(r.status, 400, "{bad}");
    }
    let until = heart_core::time::rfc3339(T0 + 120_000);
    let r = done(core.api(send("PATCH", &path, &json!({"silencedUntil": until}), operator()), T0));
    assert_eq!(r.status, 200, "{}", r.json());
    core.tick(T0 + 60_000);
    assert_eq!(alerts(&mut core, T0 + 60_000)[0]["status"], "open", "silenced: not escalated");
    core.tick(T0 + 121_000);
    let a = &alerts(&mut core, T0 + 121_000)[0];
    assert_eq!(a["status"], "escalated", "the silence ended and the alert is unfixed: {a}");
}

// ---- P4-ROBUST: bodies nested more than 100 deep (INTEGRATION-3) ----------

/// A body nested more than 100 levels deep is refused `400 invalid-request`
/// by every operation that reads one, `config/validate` included; 100 is accepted.
#[test]
fn p4_robust_bodies_nested_deeper_than_100_are_refused() {
    let mut cfg = Config::example();
    let mut m: Vec<Value> = cfg.card["modules"].as_array().cloned().unwrap_or_default();
    m.push(json!("config"));
    cfg.card["modules"] = json!(m);
    let mut core = Core::new(cfg, [7; 32], T0).unwrap();
    let nested = |n: usize| format!("{}1{}", "{\"a\":".repeat(n), "}".repeat(n)).into_bytes();
    for path in ["/heart/v1/config/validate", "/heart/v1/arrhythmias", "/heart/v1/tending/stop"] {
        let mut req = Request::json("POST", path, &json!({}), operator()).with_key(&key());
        req.body = nested(101);
        let r = done(core.api(req, T0));
        assert_eq!(code(&r), (400, "invalid-request".to_string()), "{path}: {}", r.json());
        let mut req = Request::json("POST", path, &json!({}), operator()).with_key(&key());
        req.body = nested(100);
        let r = done(core.api(req, T0));
        assert_ne!(r.json()["detail"], "Body is nested more than 100 levels deep", "{path}");
    }
}
