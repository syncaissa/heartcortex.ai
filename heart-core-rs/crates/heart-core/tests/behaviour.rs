//! Behaviour tests against the standards' requirements.
use heart_core::gate::{self, Decision, Risk};
use heart_core::{Caller, Config, Core, Effect, Kind, Level, Request, Step};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};

const T0: u64 = 1_794_000_000_000;

fn person(name: &str, clearance: Level, scopes: &[&str]) -> Caller {
    Caller {
        principal: Some(name.to_string()),
        kind: Kind::Human,
        clearance,
        scopes: scopes.iter().map(ToString::to_string).collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

/// The caller, having proved presence for this action's digest, as a
/// WebAuthn check in the host would establish.
fn present(core: &mut Core, id: &str, mut caller: Caller) -> Caller {
    let a = done(core.api(Request::get(&format!("/heart/v1/actions/{id}"), operator()), T0)).json();
    caller.presence = a["data"]["digest"].as_str().map(ToString::to_string);
    assert!(caller.presence.is_some(), "an action awaiting approval has a digest: {a}");
    caller
}

/// The digest of an Action before it exists, as a client computes it for the
/// `actionId` it chose (API Standard 6.3, rule 1).
fn digest_for(core: &mut Core, id: &str, target: &str, args: &Value, physical: bool) -> String {
    let card = done(core.api(Request::get("/heart/v1/card", operator()), T0)).json();
    let canon = json!({"system": card["data"]["system"]["id"], "id": id, "operation": target,
        "arguments": args, "physical": physical});
    Sha256::digest(heart_core::jcs::to_string(&canon).as_bytes()).iter().map(|b| format!("{b:02x}")).collect()
}

/// The same request, carrying the person's proof of presence for the Action
/// it creates, in one call (API Standard 6.3, rule 3).
fn one_call(core: &mut Core, mut request: Request, id: &str, target: &str, args: &Value, physical: bool) -> Request {
    let mut body: Value = serde_json::from_slice(&request.body).unwrap();
    body["actionId"] = json!(id);
    request.body = body.to_string().into_bytes();
    request.caller.presence = Some(digest_for(core, id, target, args, physical));
    request
}

const ID1: &str = "6f1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f50";

fn approve(id: &str, caller: Caller) -> Request {
    Request::json("POST", &format!("/heart/v1/actions/{id}/decision"), &json!({"decision": "approve"}), caller)
}

/// Starts an action and returns its ID, expecting it to wait.
fn waiting(core: &mut Core, request: Request) -> String {
    let r = done(core.api(request, T0));
    assert_eq!(r.status, 202, "{}", String::from_utf8_lossy(&r.body));
    let body = r.json();
    assert_eq!(body["data"]["status"], "awaiting-approval");
    body["data"]["id"].as_str().unwrap().to_string()
}

fn operator() -> Caller {
    person(
        "op",
        Level::Private,
        &["heart.read", "heart.ask", "heart.invoke", "heart.approve", "heart.tend", "heart.configure", "heart.admin"],
    )
}

fn pump() -> Value {
    json!({"name": "com.acme.pump.set_flow", "kind": "command", "title": "Set pump flow",
        "description": "Set the flow target of a pump.",
        "inputSchema": {"type": "object", "required": ["litresPerMin"], "additionalProperties": false,
            "properties": {"litresPerMin": {"type": "integer", "minimum": 0, "maximum": 120}}},
        "risk": "write", "privacy": "internal", "physical": true, "callers": ["human", "ai"],
        "native": {"protocol": "modbus-tcp", "target": "unit:3",
            "request": {"function": 6, "register": 40021, "value": "{{arguments.litresPerMin}}"}}})
}

fn tank() -> Value {
    json!({"name": "com.acme.tank.level", "kind": "property", "title": "Tank level",
        "description": "Water level in the main tank.", "valueSchema": {"type": "number"},
        "unit": "cm", "privacy": "internal",
        "native": {"protocol": "modbus-tcp", "request": {"function": 3, "register": 40001, "count": 1},
            "response": {"extract": {"value": {"from": "registers[0]", "scale": 0.1}}}}})
}

fn core_with(model: bool) -> Core {
    let mut cfg = Config::example();
    cfg.custom = vec![pump(), tank()];
    cfg.model = model;
    if model {
        // A model without the brain switch is promised at most A2 (7.4 rule 2).
        cfg.autonomy_level = 2;
    }
    Core::new(cfg, [1; 32], T0).unwrap()
}

fn done(step: Step) -> heart_core::Response {
    match step {
        Step::Done(r) => r,
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
    }
}

fn serve(core: &mut Core, text: &str, caller: Caller) -> Step {
    core.api(Request::json("POST", "/heart/v1/serve", &json!({"text": text}), caller).with_key(&fresh_key()), T0)
}

fn invoke(name: &str, args: Value, key: &str, caller: Caller) -> Request {
    let mut r =
        Request::json("POST", &format!("/heart/v1/capabilities/{name}/invoke"), &json!({"arguments": args}), caller);
    r.idempotency_key = Some(key.to_string());
    r
}

#[test]
fn gate_matches_the_published_vectors() {
    let vectors: Vec<Value> = serde_json::from_str(include_str!("../../../spec/1.0/conformance/gate.json")).unwrap();
    assert_eq!(vectors.len(), 768);
    for v in vectors {
        let kind = Kind::parse(v["kind"].as_str().unwrap()).unwrap();
        // The entry lists initiator kinds: it matches only for those (Core Standard 7.4).
        let listed = v["allowlist"].as_array().is_some_and(|a| a.contains(&json!(kind.as_str())));
        let got = gate::decide(
            Risk::parse(v["risk"].as_str().unwrap()),
            v["physical"] == true,
            kind,
            listed,
            v["mode"].as_str().unwrap(),
            u8::try_from(v["level"].as_u64().unwrap()).unwrap(),
        );
        let want = match v["expected"].as_str().unwrap() {
            "run" => Decision::Run,
            "run-confirmed" => Decision::RunConfirmed,
            "refused" => Decision::Refused,
            "never" => Decision::Never,
            _ => Decision::Approval,
        };
        assert_eq!(got, want, "{v}");
    }
}

#[test]
fn anonymous_callers_see_only_the_public_pulse() {
    let mut core = core_with(false);
    let body = done(core.api(Request::get("/heart/v1/pulse", Caller::anonymous()), T0)).json();
    assert_eq!(body["heartprivacy"], "public");
    assert_eq!(body["heartredacted"], true);
    assert!(body["data"].get("ai").is_none());
    assert_eq!(body["data"]["status"], "healthy");
}

#[test]
fn unimplemented_modules_answer_501_and_unknown_paths_404() {
    let mut core = core_with(false);
    assert_eq!(done(core.api(Request::get("/heart/v1/logs", Caller::anonymous()), T0)).status, 501);
    assert_eq!(done(core.api(Request::get("/heart/v1/nope", Caller::anonymous()), T0)).status, 404);
}

#[test]
fn a_late_reply_is_filtered_for_the_original_caller() {
    let mut core = core_with(false);
    let reader = person("reader", Level::Internal, &["heart.read"]);
    let step = core.api(Request::get("/heart/v1/properties/com.acme.tank.level", reader.clone()), T0);
    let Step::Effect { token, .. } = step else { panic!() };
    let body = done(core.resume(token, Ok(json!({"registers": [1824]})), T0)).json();
    assert_eq!(body["data"]["value"], json!(182.4_f64));
    // Above the caller's clearance a property does not exist for them (API 5.6).
    let step = core.api(Request::get("/heart/v1/properties/com.acme.tank.level", Caller::anonymous()), T0);
    assert_eq!(done(step).status, 404);
}

#[test]
fn plain_language_never_changes_anything_without_approval() {
    let mut core = core_with(false);
    let body = done(serve(&mut core, "Set the pump flow to 40 litres per minute", operator())).json();
    assert_eq!(body["outcome"], "pending-approval", "{body}");
    assert_eq!(body["intent"]["arguments"]["litresPerMin"], 40);
    let id = body["actionId"].as_str().unwrap();
    let action = done(core.api(Request::get(&format!("/heart/v1/actions/{id}"), operator()), T0)).json();
    assert_eq!(action["data"]["status"], "awaiting-approval");
    assert_eq!(action["data"]["initiator"]["kind"], "ai");
}

/// Core Standard 6.2 rule 1: an interpreted request has at most the
/// caller's clearance and scopes. A viewer (`heart.read`, `heart.ask`) gets
/// no Action through `/serve` for a target whose own route needs
/// `heart.invoke`, `heart.tend` or `heart.admin`; an operator, who holds
/// them, gets one waiting for approval.
#[test]
fn serve_reaches_no_further_than_the_callers_scopes() {
    let viewer = person("viewer", Level::Private, &["heart.read", "heart.ask"]);
    for text in ["Set the pump flow to 40 litres per minute", "only suggest", "add a passkey"] {
        let mut core = core_with(false);
        let body = done(serve(&mut core, text, viewer.clone())).json();
        assert_eq!(body["outcome"], "refused", "{text}: {body}");
        assert!(body.get("actionId").is_none(), "{text}: {body}");
        let list = done(core.api(Request::get("/heart/v1/actions", operator()), T0)).json();
        assert!(list["data"].as_array().is_none_or(Vec::is_empty), "{text}: no Action is created: {list}");
        let body = done(serve(&mut core, text, operator())).json();
        assert_eq!(body["outcome"], "pending-approval", "{text}: {body}");
        let id = body["actionId"].as_str().unwrap();
        let action = done(core.api(Request::get(&format!("/heart/v1/actions/{id}"), operator()), T0)).json();
        assert_eq!(action["data"]["initiator"]["kind"], "ai");
    }
    // Reading stays open to the viewer.
    let mut core = core_with(false);
    let body = done(serve(&mut core, "What is the tank level?", viewer)).json();
    assert_eq!(body["outcome"], "done", "{body}");
}

#[test]
fn a_dry_run_says_what_it_would_do_and_changes_nothing() {
    let mut core = core_with(false);
    let body = json!({"text": "Set the pump flow to 40 litres per minute", "dryRun": true});
    let r =
        done(core.api(Request::json("POST", "/heart/v1/serve", &body, operator()).with_key(&fresh_key()), T0)).json();
    assert_eq!(r["outcome"], "done", "{r}");
    assert_eq!(r["intent"]["target"], "com.acme.pump.set_flow");
    assert_eq!(r["intent"]["arguments"]["litresPerMin"], 40);
    assert!(r["actionId"].is_null(), "a dry run creates no Action: {r}");
    let actions = done(core.api(Request::get("/heart/v1/actions", operator()), T0)).json();
    assert_eq!(actions["items"].as_array().map(Vec::len), Some(0), "{actions}");
}

#[test]
fn ask_only_answers_and_never_suggests_actions() {
    let mut core = core_with(true);
    let step = core
        .api(Request::json("POST", "/heart/v1/ask", &json!({"question": "Is the pump all right?"}), operator()), T0);
    let Step::Effect { token, effect: Effect::Consult { .. } } = step else { panic!("should consult the model") };
    let reply = json!({"id": "11111111-2222-4333-8444-555555555555", "status": "completed", "text": "It is fine.",
        "proposedActions": [{"capability": "com.acme.pump.set_flow", "arguments": {"litresPerMin": 40}}],
        "model": {"reasoning": "cloud"}, "usage": {"costUsd": 0.001}});
    let body = done(core.resume(token, Ok(reply), T0)).json();
    assert_eq!(body["text"], "It is fine.", "{body}");
    assert!(body.get("proposedActions").is_none(), "/ask answers only: {body}");
}

#[test]
fn approval_releases_the_native_request() {
    let mut core = core_with(false);
    let body = done(serve(&mut core, "Set the pump flow to 40 litres per minute", operator())).json();
    let id = body["actionId"].as_str().unwrap();
    let approver = present(&mut core, id, operator());
    let Step::Effect { token, effect } = core.api(approve(id, approver), T0) else {
        panic!("expected the native effect")
    };
    let Effect::Native { native } = effect else { panic!() };
    assert_eq!(native["request"]["value"], 40);
    let done_body = done(core.resume(token, Ok(json!({"ok": true})), T0)).json();
    assert_eq!(done_body["data"]["status"], "succeeded");
}

#[test]
fn a_model_cannot_invent_a_value() {
    let mut core = core_with(true);
    let step = serve(&mut core, "make the pump go a bit faster please", operator());
    let Step::Effect { token, effect } = step else { panic!("should consult the model") };
    assert!(matches!(effect, Effect::Consult { .. }));
    let reply = json!({"json": {"target": "com.acme.pump.set_flow", "arguments": {"litresPerMin": 120},
        "grounding": {"litresPerMin": "stated"}}, "usage": {"costUsd": 0.001}});
    let body = done(core.resume(token, Ok(reply), T0)).json();
    assert_eq!(body["outcome"], "needs-clarification", "{body}");
}

#[test]
fn a_model_cannot_pass_off_an_invented_value_as_a_default() {
    let mut core = core_with(true);
    let Step::Effect { token, .. } = serve(&mut core, "make the pump go a bit faster please", operator()) else {
        panic!()
    };
    let reply = json!({"json": {"target": "com.acme.pump.set_flow", "arguments": {"litresPerMin": 120},
        "grounding": {"litresPerMin": "default"}}, "usage": {}});
    let body = done(core.resume(token, Ok(reply), T0)).json();
    assert_eq!(body["outcome"], "needs-clarification", "{body}");
    let Step::Effect { token, .. } = serve(&mut core, "make the pump go a bit faster please", operator()) else {
        panic!()
    };
    let reply = json!({"json": {"target": "com.acme.pump.set_flow", "arguments": {"litresPerMin": 120},
        "grounding": {"litresPerMin": "system-state"}}, "usage": {}});
    let body = done(core.resume(token, Ok(reply), T0)).json();
    assert_eq!(body["outcome"], "needs-clarification", "{body}");
}

#[test]
fn a_model_cannot_name_an_unlisted_target() {
    let mut core = core_with(true);
    let Step::Effect { token, .. } = serve(&mut core, "make the pump go a bit faster please", operator()) else {
        panic!()
    };
    let reply = json!({"json": {"target": "putTendingMode", "arguments": {}, "grounding": {}}, "usage": {}});
    let body = done(core.resume(token, Ok(reply), T0)).json();
    assert_eq!(body["outcome"], "not-understood");
}

#[test]
fn model_context_respects_the_ceiling_and_the_caller() {
    let mut core = core_with(true);
    core.record("secret.event", "domain", "info", None, "internal detail");
    let visitor = person("v", Level::Public, &["heart.ask"]);
    let step = core.api(Request::json("POST", "/heart/v1/ask", &json!({"question": "why?"}), visitor), T0);
    let Step::Effect { effect: Effect::Consult { request }, .. } = step else { panic!() };
    let text = request.to_string();
    assert!(!text.contains("internal detail"), "{text}");
    assert_eq!(request["context"][1]["trust"], "untrusted");
    assert_eq!(request["context"][2]["trust"], "untrusted");
    let receipts = done(core.api(Request::get("/heart/v1/receipts", operator()), T0)).json();
    assert_eq!(receipts["items"].as_array().unwrap().len(), 1);
}

#[test]
fn stop_needs_no_approval_and_blocks_new_ai_actions() {
    let mut core = core_with(false);
    let body = done(serve(&mut core, "stop what you are doing", person("x", Level::Public, &["heart.ask"]))).json();
    assert_eq!(body["outcome"], "done", "{body}");
    let mode = done(core.api(Request::get("/heart/v1/tending/autonomy", Caller::anonymous()), T0)).json();
    assert_eq!(mode["data"]["mode"], "observe");
    let body = done(serve(&mut core, "Set the pump flow to 40 litres per minute", operator())).json();
    assert_eq!(body["outcome"], "refused", "{body}");
}

#[test]
fn only_a_human_raises_the_ceiling() {
    let mut core = core_with(false);
    core.stop_autonomy();
    let mut peer = operator();
    peer.kind = Kind::Peer;
    let put = Request::json("PUT", "/heart/v1/tending/autonomy", &json!({"max": 5}), peer);
    // In observe, a peer's change is refused outright (Core Standard 7.4).
    assert_eq!(done(core.api(put, T0)).status, 409);
    // Raising autonomy is destructive: even a person proves presence, with the request.
    let put = Request::json("PUT", "/heart/v1/tending/autonomy", &json!({"max": 5}), operator());
    let put = one_call(&mut core, put, ID1, "PUT /heart/v1/tending/autonomy", &json!({"max": 5}), false);
    let r = done(core.api(put, T0));
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert_eq!(r.json()["data"]["status"], "succeeded");
    assert_eq!(r.json()["data"]["result"]["max"], 5, "the operation's answer is the Action's result");
    assert_eq!(r.json()["data"]["result"]["current"], 4, "the promised level still limits it");
    let mode = done(core.api(Request::get("/heart/v1/tending/autonomy", operator()), T0)).json();
    assert_eq!(mode["data"]["mode"], "act");
    // Lowering it needs nothing.
    let put = Request::json("PUT", "/heart/v1/tending/autonomy", &json!({"max": 2}), operator());
    assert_eq!(done(core.api(put, T0)).status, 200);
}

#[test]
fn retries_never_run_twice() {
    let mut core = core_with(false);
    let args = json!({"litresPerMin": 5});
    let first = one_call(
        &mut core,
        invoke("com.acme.pump.set_flow", args.clone(), "key-1", operator()),
        ID1,
        "com.acme.pump.set_flow",
        &args,
        true,
    );
    let Step::Effect { token, .. } = core.api(first.clone(), T0) else { panic!() };
    done(core.resume(token, Ok(json!({})), T0));
    // The same key and body returns the original Action, actionId and all.
    let again = done(core.api(first, T0));
    assert_eq!((again.status, again.json()["data"]["id"].clone()), (200, json!(ID1)));
    assert_eq!(again.json()["data"]["status"], "succeeded");
    let conflict =
        done(core.api(invoke("com.acme.pump.set_flow", json!({"litresPerMin": 6}), "key-1", operator()), T0));
    assert_eq!(conflict.status, 422);
}

#[test]
fn a_restart_does_not_repeat_a_running_action() {
    let mut core = core_with(false);
    let args = json!({"litresPerMin": 5});
    let first = one_call(
        &mut core,
        invoke("com.acme.pump.set_flow", args.clone(), "key-1", operator()),
        ID1,
        "com.acme.pump.set_flow",
        &args,
        true,
    );
    let Step::Effect { .. } = core.api(first.clone(), T0) else { panic!() };
    let saved = core.snapshot();
    let mut next = core_with(false);
    next.restore(&saved).unwrap();
    let again = done(next.api(first, T0));
    assert_eq!(again.json()["data"]["status"], "failed");
}

#[test]
fn received_messages_never_trigger_rules() {
    let mut cfg = Config::example();
    cfg.rules = vec![
        json!({"id": "r", "enabled": true, "status": "adopted", "when": {"event": "circulation.received"}, "then": {"raise": "software.error-spike"}}),
    ];
    let mut core = Core::new(cfg, [1; 32], T0).unwrap();
    let event = json!({"specversion": "1.0", "id": "1", "source": "/x", "type": "heart.pulse"});
    let mut peer = operator();
    peer.scopes.push("heart.send".to_string());
    assert_eq!(done(core.api(Request::json("POST", "/heart/v1/inbox", &event, peer), T0)).status, 202);
    assert_eq!(core.status(), "healthy");
}

#[test]
fn rules_detect_and_escalate_with_no_model() {
    let mut cfg = Config::example();
    cfg.rules = vec![
        json!({"id": "r", "enabled": true, "status": "adopted", "when": {"event": "component.failed", "count": 2},
        "then": {"raise": "connectivity.dependency-unreachable", "severity": "error"}}),
    ];
    cfg.escalate_after_sec = 10;
    cfg.escalate_to = Some("on-call".to_string());
    let mut core = Core::new(cfg, [1; 32], T0).unwrap();
    core.record("component.failed", "component", "error", Some("modbus"), "no reply");
    assert_eq!(core.status(), "healthy");
    core.record("component.failed", "component", "error", Some("modbus"), "no reply");
    assert_eq!(core.status(), "degraded");
    core.tick(T0 + 1000);
    core.tick(T0 + 12_000);
    let list = done(core.api(Request::get("/heart/v1/arrhythmias", operator()), T0 + 12_000)).json();
    assert_eq!(list["items"][0]["data"]["status"], "escalated");
    assert!(list["items"][0]["data"]["explanation"].as_str().unwrap().contains("modbus"));
    core.recovered("modbus");
    assert_eq!(core.status(), "healthy");
}

#[test]
fn budgets_stop_calls_before_they_are_made() {
    let mut cfg = Config::example();
    cfg.model = true;
    cfg.autonomy_level = 2;
    cfg.daily_budget_usd = 0.01;
    cfg.max_call_usd = 0.05;
    let mut core = Core::new(cfg, [1; 32], T0).unwrap();
    let step = core.api(Request::json("POST", "/heart/v1/ask", &json!({"question": "hello"}), operator()), T0);
    assert_eq!(done(step).status, 429);
}

/// A budget day starts at midnight in the AI policy's time zone (W-12).
#[test]
fn budget_days_follow_the_policy_time_zone() {
    // T0 is 21:20 UTC, 13:20 at -08:00. UTC midnight comes after 2 h 40 min,
    // local midnight after 10 h 40 min.
    let ask = |core: &mut Core, at: u64| {
        core.api(Request::json("POST", "/heart/v1/ask", &json!({"question": "hello"}), operator()), at)
    };
    for (tz, after_utc_midnight_allowed) in [(Some("-08:00"), false), (None, true)] {
        let mut cfg = Config::example();
        cfg.model = true;
        cfg.autonomy_level = 2;
        cfg.daily_budget_usd = 0.06;
        cfg.max_call_usd = 0.05;
        if let Some(z) = tz {
            cfg.modules["ai"] = json!({"timezone": z, "currency": "EUR"});
            cfg.card["modules"].as_array_mut().unwrap().push(json!("ai"));
        }
        let mut core = Core::new(cfg, [1; 32], T0).unwrap();
        let Step::Effect { token, .. } = ask(&mut core, T0) else { panic!("the first call fits the budget") };
        done(core.resume(token, Ok(json!({"text": "ok", "usage": {"costUsd": 0.05}})), T0));
        let later = T0 + 3 * 3_600_000;
        let step = ask(&mut core, later);
        assert_eq!(matches!(step, Step::Effect { .. }), after_utc_midnight_allowed, "{tz:?}");
        if let Step::Effect { token, .. } = step {
            done(core.resume(token, Err("not needed".to_string()), later));
        }
        let next_day = T0 + 11 * 3_600_000;
        assert!(matches!(ask(&mut core, next_day), Step::Effect { .. }), "a new local day has a new budget: {tz:?}");
        let policy = done(core.api(Request::get("/heart/v1/ai/policy", operator()), next_day)).json();
        if tz.is_some() {
            assert_eq!(
                (policy["data"]["currency"].as_str(), policy["data"]["timezone"].as_str()),
                (Some("EUR"), Some("-08:00")),
                "{policy}"
            );
        }
    }
}

#[test]
fn losing_the_model_steps_down_and_recovers() {
    let mut core = core_with(true);
    assert_eq!(core.tier(), "cloud");
    let step = core.api(Request::json("POST", "/heart/v1/ask", &json!({"question": "health status"}), operator()), T0);
    let Step::Effect { token, .. } = step else { panic!() };
    let body = done(core.resume(token, Err("network down".to_string()), T0)).json();
    assert_eq!(body["model"]["reasoning"], "rules-only", "{body}");
    assert_eq!(core.tier(), "recall");
    core.tick(T0 + 61_000);
    assert_eq!(core.tier(), "cloud");
}

#[test]
fn a_flood_stays_within_its_bound() {
    let mut cfg = Config::example();
    cfg.log_capacity = 100;
    let mut core = Core::new(cfg, [1; 32], T0).unwrap();
    core.record("alarm.one", "domain", "critical", None, "keep me");
    for _ in 0..10_000 {
        core.record("noise.event", "domain", "info", None, "noise");
    }
    core.take_outbox();
    let list = done(core.api(Request::get("/heart/v1/rhythm", operator()), T0)).json();
    assert_eq!(list["items"].as_array().unwrap().len(), 100);
    assert!(list["gap"] == true);
    assert!(list["items"].to_string().contains("keep me"));
}

#[test]
fn unsafe_definitions_are_refused_at_startup_and_at_runtime() {
    let mut bad = pump();
    bad["native"]["request"] = json!("X {{arguments.free}}");
    let mut cfg = Config::example();
    cfg.custom = vec![bad.clone()];
    assert!(Core::new(cfg, [1; 32], T0).is_err());
    let mut core = core_with(false);
    let put = Request::json("PUT", "/heart/v1/custom/com.acme.pump.bad", &bad, operator());
    assert_eq!(done(core.api(put, T0)).status, 400);
}

#[test]
fn unmet_interlocks_block_the_command() {
    let mut p = pump();
    p["guards"] = json!({"interlocks": [{"signal": "com.acme.tank.level", "op": ">", "value": 10}]});
    let mut cfg = Config::example();
    cfg.custom = vec![p, tank()];
    let mut core = Core::new(cfg, [1; 32], T0).unwrap();
    let args = json!({"litresPerMin": 5});
    let id = waiting(&mut core, invoke("com.acme.pump.set_flow", args, "k", operator()));
    // Another person approves it, with proof of presence.
    let other = present(&mut core, &id, person("second", Level::Private, &["heart.approve"]));
    let Step::Effect { token, effect } = core.api(approve(&id, other), T0) else { panic!() };
    let Effect::Native { native } = effect else { panic!() };
    assert_eq!(native["request"]["function"], 3, "reads the interlock first");
    let r = done(core.resume(token, Ok(json!({"registers": [50]})), T0));
    assert_eq!(r.status, 409);
    assert_eq!(r.json()["code"], "guard-failed");
}

// ---- Security rules (HEART Security Rules Explained, S1 to S6) ----

#[test]
fn approval_needs_proof_of_presence_for_the_exact_digest() {
    let mut core = core_with(false);
    let body = done(serve(&mut core, "Set the pump flow to 40 litres per minute", operator())).json();
    let id = body["actionId"].as_str().unwrap().to_string();
    // A token alone, as an AI agent holding a person's token would have.
    let r = done(core.api(approve(&id, operator()), T0));
    assert_eq!((r.status, r.json()["code"].clone()), (403, json!("presence-required")));
    // Proof for a different digest does not count.
    let mut wrong = operator();
    wrong.presence = Some("0".repeat(64));
    assert_eq!(done(core.api(approve(&id, wrong), T0)).status, 403);
    // Deny needs no proof, because it only makes things safer.
    let deny =
        Request::json("POST", &format!("/heart/v1/actions/{id}/decision"), &json!({"decision": "deny"}), operator());
    assert_eq!(done(core.api(deny, T0)).json()["data"]["status"], "denied");
}

#[test]
fn a_person_proves_presence_for_their_own_physical_action_in_one_call() {
    let mut core = core_with(false);
    let args = json!({"litresPerMin": 7});
    let name = "com.acme.pump.set_flow";
    // Without proof it waits, and the person may not approve it afterwards.
    let id = waiting(&mut core, invoke(name, args.clone(), "k-6", operator()));
    let me = present(&mut core, &id, operator());
    let r = done(core.api(approve(&id, me), T0));
    assert_eq!((r.status, r.json()["code"].clone()), (403, json!("capability-not-allowed")));
    // But they may cancel it.
    let cancel =
        Request::json("POST", &format!("/heart/v1/actions/{id}/decision"), &json!({"decision": "cancel"}), operator());
    assert_eq!(done(core.api(cancel, T0)).json()["data"]["status"], "cancelled");
    // With the proof in the request, under the ID they chose, it runs at once.
    let request = one_call(&mut core, invoke(name, args.clone(), "k-7", operator()), ID1, name, &args, true);
    let Step::Effect { effect: Effect::Native { native }, .. } = core.api(request, T0) else { panic!() };
    assert_eq!(native["request"]["value"], 7);
    let a = done(core.api(Request::get(&format!("/heart/v1/actions/{ID1}"), operator()), T0)).json();
    assert_eq!(a["data"]["id"], ID1);
    assert_eq!(a["data"]["digest"], json!(digest_for(&mut core, ID1, name, &args, true)));
    // The ID cannot be used again, even with a fresh key.
    let reused = one_call(&mut core, invoke(name, args.clone(), "k-8", operator()), ID1, name, &args, true);
    let r = done(core.api(reused, T0));
    assert_eq!((r.status, r.json()["code"].clone()), (409, json!("conflict")));
    // A proof for another Action is refused, and nothing is created.
    let id2 = "7a1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f51";
    let mut other = one_call(
        &mut core,
        invoke(name, args.clone(), "k-9", operator()),
        id2,
        name,
        &json!({"litresPerMin": 8}),
        true,
    );
    other.caller.presence = Some(digest_for(&mut core, id2, name, &json!({"litresPerMin": 8}), true));
    let r = done(core.api(other, T0));
    assert_eq!((r.status, r.json()["code"].clone()), (403, json!("presence-invalid")));
    let r = done(core.api(Request::get(&format!("/heart/v1/actions/{id2}"), operator()), T0));
    assert_eq!(r.status, 404);
    // Proof without an actionId is refused: it cannot name its Action.
    let mut bare = invoke(name, json!({"litresPerMin": 7, }), "k-10", operator());
    let mut body: Value = serde_json::from_slice(&bare.body).unwrap();
    body["presence"] = json!({"method": "webauthn", "digest": "0".repeat(64), "proof": "x"});
    bare.body = body.to_string().into_bytes();
    let r = done(core.api(bare, T0));
    assert_eq!((r.status, r.json()["code"].clone()), (400, json!("invalid-request")));
    // An actionId that is not a UUID is refused.
    let mut bad = invoke(name, args, "k-11", operator());
    let mut body: Value = serde_json::from_slice(&bad.body).unwrap();
    body["actionId"] = json!("not-a-uuid");
    bad.body = body.to_string().into_bytes();
    assert_eq!(done(core.api(bad, T0)).status, 400);
}

#[test]
fn an_ai_cannot_adopt_a_playbook_and_only_an_administrator_can() {
    let mut core = core_with(false);
    let mut ai = operator();
    ai.kind = Kind::Ai;
    ai.principal = Some("assistant".to_string());
    let rule = json!({"enabled": true, "when": {"event": "x.happened"}, "then": {"raise": "software.error-spike"}});
    let put = |c: Caller| Request::json("PUT", "/heart/v1/tending/rules/r1", &rule, c);
    let id = waiting(&mut core, put(ai.clone()));
    // An approver without heart.admin cannot adopt it.
    let clerk = present(&mut core, &id, person("clerk", Level::Internal, &["heart.approve"]));
    let r = done(core.api(approve(&id, clerk), T0));
    assert_eq!(r.json()["data"]["status"], "failed");
    let rules = done(core.api(Request::get("/heart/v1/tending/rules", operator()), T0)).json();
    assert!(rules["items"].as_array().unwrap().iter().all(|r| r["data"]["id"] != "r1"));
    // An administrator, in person, can.
    let id = waiting(&mut core, put(ai));
    let admin = present(&mut core, &id, operator());
    assert_eq!(done(core.api(approve(&id, admin), T0)).json()["data"]["status"], "succeeded");
    let rules = done(core.api(Request::get("/heart/v1/tending/rules", operator()), T0)).json();
    let r1 = rules["items"].as_array().unwrap().iter().find(|r| r["data"]["id"] == "r1").unwrap().clone();
    assert!(r1["data"].get("_adopted").is_none(), "internal fields stay inside: {r1}");
}

fn pump_for_rules() -> Value {
    let mut p = pump();
    p["callers"] = json!(["human", "ai", "rule"]);
    p
}

fn fire(rule: Value) -> Value {
    let mut cfg = Config::example();
    cfg.custom = vec![pump_for_rules(), tank()];
    cfg.rules = vec![rule];
    cfg.allowlist = vec![json!({"target": "com.acme.pump.set_flow", "initiators": ["rule"],
        "envelope": {"arguments": {"litresPerMin": {"min": 0, "max": 50}}}})];
    let mut core = Core::new(cfg, [1; 32], T0).unwrap();
    core.record("x.happened", "domain", "info", None, "trigger");
    let actions = done(core.api(Request::get("/heart/v1/actions", operator()), T0)).json();
    actions["items"][0]["data"].clone()
}

#[test]
fn a_playbook_runs_a_physical_action_only_if_adopted_as_physical() {
    let base = json!({"id": "r", "enabled": true, "status": "adopted", "when": {"event": "x.happened"},
        "then": {"capability": "com.acme.pump.set_flow", "arguments": {"litresPerMin": 5}}});
    assert_eq!(fire(base.clone())["status"], "awaiting-approval");
    let mut physical = base;
    physical["adoptedPhysical"] = json!(true);
    assert_eq!(fire(physical.clone())["status"], "running");
    let mut legacy = physical;
    legacy.as_object_mut().unwrap().remove("adoptedPhysical");
    legacy["physical"] = json!(true);
    assert_eq!(fire(legacy.clone())["status"], "running", "the older physical flag is read as adoptedPhysical");
    legacy.as_object_mut().unwrap().remove("status");
    assert!(fire(legacy)["status"].is_null(), "a rule with no status is proposed, and never runs");
}

#[test]
fn a_playbook_runs_on_its_own_allowlist_entry_and_never_past_it() {
    let run = |rule: Value| {
        let mut cfg = Config::example();
        cfg.custom = vec![pump_for_rules(), tank()];
        cfg.rules = vec![rule];
        let mut core = Core::new(cfg, [1; 32], T0).unwrap();
        let control = done(core.api(Request::get("/heart/v1/tending/autonomy", operator()), T0)).json();
        core.record("x.happened", "domain", "info", None, "trigger");
        let actions = done(core.api(Request::get("/heart/v1/actions", operator()), T0)).json();
        (control["data"]["allowlist"].clone(), actions["items"][0]["data"]["status"].clone())
    };
    // No entry a person wrote: the Playbook adopted as physical runs on its own entry.
    let rule = json!({"id": "r", "enabled": true, "status": "adopted", "adoptedPhysical": true, "when": {"event": "x.happened"},
        "then": {"capability": "com.acme.pump.set_flow", "arguments": {"litresPerMin": 5}}});
    let (list, status) = run(rule.clone());
    assert_eq!(
        list,
        json!([{"target": "com.acme.pump.set_flow", "initiators": ["rule"], "playbook": "r",
        "envelope": {"arguments": {"litresPerMin": {"min": 5, "max": 5}}}}])
    );
    assert_eq!(status, "running");
    // Not adopted as physical: no entry, and it asks a person.
    let mut plain = rule.clone();
    plain.as_object_mut().unwrap().remove("adoptedPhysical");
    let (list, status) = run(plain);
    assert_eq!(list, json!([]));
    assert_eq!(status, "awaiting-approval");
    // Its own envelope bounds it: a value outside asks a person.
    let mut narrow = rule;
    narrow["envelope"] = json!({"arguments": {"litresPerMin": {"min": 0, "max": 3}}});
    assert_eq!(run(narrow).1, "awaiting-approval");
}

fn b64url_decode(s: &str) -> Vec<u8> {
    let val = |c: u8| match c {
        b'A'..=b'Z' => c - b'A',
        b'a'..=b'z' => c - b'a' + 26,
        b'0'..=b'9' => c - b'0' + 52,
        b'-' => 62,
        _ => 63,
    };
    let bits: Vec<u8> = s.bytes().map(val).collect();
    let mut out = Vec::new();
    for chunk in bits.chunks(4) {
        let n = chunk.iter().enumerate().fold(0u32, |acc, (i, v)| acc | (u32::from(*v) << (18 - 6 * i)));
        for k in 0..chunk.len() - 1 {
            out.push((n >> (16 - 8 * k)) as u8);
        }
    }
    out
}

#[test]
fn receipts_are_salted_commitments_and_the_salt_goes_to_the_recipient() {
    use sha2::{Digest, Sha256};
    let mut core = core_with(true);
    let visitor = person("v", Level::Public, &["heart.ask"]);
    let step = core.api(Request::json("POST", "/heart/v1/ask", &json!({"question": "why?"}), visitor), T0);
    let Step::Effect { effect: Effect::Consult { mut request }, .. } = step else { panic!() };
    let salt = b64url_decode(request["receiptSalt"].as_str().expect("salt sent with the data"));
    assert_eq!(salt.len(), 32);
    let receipts = done(core.api(Request::get("/heart/v1/receipts", operator()), T0)).json();
    let receipt = &receipts["items"][0]["data"];
    assert_eq!(receipt["commitment"], "sha256-salted");
    assert!(!receipt.to_string().contains(request["receiptSalt"].as_str().unwrap()), "salt never in the receipt");
    let map = request.as_object_mut().unwrap();
    map.remove("receiptId");
    map.remove("receiptSalt");
    let mut h = Sha256::new();
    h.update(&salt);
    h.update(request.to_string().as_bytes());
    let expected: String = h.finalize().iter().map(|b| format!("{b:02x}")).collect();
    assert_eq!(receipt["contentSha256"], json!(expected), "an auditor with the salt can check it");
}

// ---- One Stop, and halt for machines (API Standard 13.4 and 6.4) ----

fn conveyor_halt() -> Value {
    json!({"name": "com.acme.conveyor.halt", "kind": "command", "title": "Halt conveyor",
        "description": "Stop the conveyor belt.", "inputSchema": {"type": "object"},
        "risk": "write", "privacy": "internal", "physical": true, "callers": ["human", "ai"],
        "native": {"protocol": "modbus-tcp", "target": "unit:4", "request": {"function": 5, "register": 7, "value": 0}}})
}

#[test]
fn lowering_max_to_two_is_stop_with_the_same_scope_and_effects() {
    let mut core = core_with(false);
    let body = done(serve(&mut core, "Set the pump flow to 40 litres per minute", operator())).json();
    let waiting_id = body["actionId"].as_str().unwrap().to_string();
    // Only heart.tend, as for POST /tending/stop.
    let tender = person("tender", Level::Internal, &["heart.tend"]);
    let put = |max: u8, who: Caller| Request::json("PUT", "/heart/v1/tending/autonomy", &json!({"max": max}), who);
    let r = done(core.api(put(2, tender.clone()), T0));
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert_eq!((r.json()["data"]["mode"].clone(), r.json()["data"]["max"].clone()), (json!("observe"), json!(2)));
    assert!(r.json()["data"]["stoppedAt"].is_string());
    let a = done(core.api(Request::get(&format!("/heart/v1/actions/{waiting_id}"), operator()), T0)).json();
    assert_eq!(a["data"]["status"], "cancelled", "Stop cancels what has not started");
    let rhythm = done(core.api(Request::get("/heart/v1/rhythm", operator()), T0)).json().to_string();
    assert!(rhythm.contains("tending.stopped"));
    // Raising it again needs heart.admin too.
    let r = done(core.api(put(5, tender), T0));
    assert_eq!((r.status, r.json()["code"].clone()), (403, json!("insufficient-clearance")));
    // And POST /tending/stop from observe again changes nothing else.
    let stop =
        Request::json("POST", "/heart/v1/tending/stop", &json!({}), person("t", Level::Internal, &["heart.tend"]));
    assert_eq!(done(core.api(stop, T0)).json()["data"]["mode"], "observe");
}

/// A system whose promised level is 2 or below can always be started again
/// (API Standard 13.4): a lower max, or the same max while running, is Stop;
/// a higher max, or the same max while stopped, starts it again, and that is
/// destructive.
#[test]
fn a_low_promise_system_is_started_again_with_the_same_max() {
    let mut cfg = Config::example();
    cfg.autonomy_level = 1;
    let mut core = Core::new(cfg, [1; 32], T0).unwrap();
    let put = |max: u8, who: Caller| Request::json("PUT", "/heart/v1/tending/autonomy", &json!({"max": max}), who);
    let control = |core: &mut Core| {
        done(core.api(Request::get("/heart/v1/tending/autonomy", operator()), T0)).json()["data"].clone()
    };
    let tender = person("tender", Level::Internal, &["heart.tend"]);
    // Lower: Stop, at once.
    let r = done(core.api(put(1, tender.clone()), T0));
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert!(r.json()["data"]["stoppedAt"].is_string());
    // The same max while stopped starts it again: raising, so heart.tend alone is not enough,
    assert_eq!(done(core.api(put(1, tender.clone()), T0)).status, 403);
    // no other kind of caller may do it,
    let mut peer = operator();
    peer.kind = Kind::Peer;
    assert_ne!(done(core.api(put(1, peer), T0)).status, 200);
    assert!(control(&mut core)["stoppedAt"].is_string(), "still stopped");
    // and a person's request waits for proof of presence, or carries it.
    waiting(&mut core, put(1, operator()));
    let again =
        one_call(&mut core, put(1, operator()), ID1, "PUT /heart/v1/tending/autonomy", &json!({"max": 1}), false);
    let r = done(core.api(again, T0));
    assert_eq!(
        (r.status, r.json()["data"]["status"].clone()),
        (200, json!("succeeded")),
        "{}",
        String::from_utf8_lossy(&r.body)
    );
    let c = control(&mut core);
    assert_eq!((c["max"].clone(), c.get("stoppedAt").is_none()), (json!(1), true), "started again: {c}");
    // The same max while running is Stop again.
    assert!(done(core.api(put(1, tender.clone()), T0)).json()["data"]["stoppedAt"].is_string());
    // A higher max of 2 or below starts it again too.
    let higher = one_call(
        &mut core,
        put(2, operator()),
        "7a2e3d4c-5b6a-4f70-9e8d-1c2b3a4f5e61",
        "PUT /heart/v1/tending/autonomy",
        &json!({"max": 2}),
        false,
    );
    assert_eq!(done(core.api(higher, T0)).status, 200);
    let c = control(&mut core);
    assert_eq!((c["max"].clone(), c.get("stoppedAt").is_none()), (json!(2), true), "{c}");
}

#[test]
fn stop_the_conveyor_halts_the_conveyor_and_stop_autonomy_stops_autonomy() {
    let mut cfg = Config::example();
    cfg.custom = vec![pump(), tank(), conveyor_halt()];
    let mut core = Core::new(cfg, [1; 32], T0).unwrap();
    let mode = |core: &mut Core| {
        done(core.api(Request::get("/heart/v1/tending/autonomy", operator()), T0)).json()["data"]["mode"].clone()
    };
    // A thing named: its halt, waiting for confirmation like any physical action.
    let body = done(serve(&mut core, "Stop the conveyor", operator())).json();
    assert_eq!(body["outcome"], "pending-approval", "{body}");
    assert_eq!(body["intent"]["target"], "com.acme.conveyor.halt");
    assert_eq!(mode(&mut core), "act", "the autonomy Stop would leave the conveyor running");
    // A thing with no halt is never answered with the autonomy Stop.
    let body = done(serve(&mut core, "stop the dishwasher", operator())).json();
    assert_ne!(body["outcome"], "done", "{body}");
    assert_eq!(mode(&mut core), "act");
    // Automatic action named: Stop, at once, with no approval.
    let body = done(serve(&mut core, "Stop all automatic actions", person("x", Level::Public, &["heart.ask"]))).json();
    assert_eq!((body["outcome"].as_str(), body["intent"]["target"].as_str()), (Some("done"), Some("postTendingStop")));
    assert_eq!(mode(&mut core), "observe");
    let mut core = Core::new(Config::example(), [1; 32], T0).unwrap();
    let body = done(serve(&mut core, "stop", operator())).json();
    assert_eq!(body["outcome"], "done", "a bare stop is the autonomy Stop: {body}");
    assert_eq!(mode(&mut core), "observe");
}

// ---- Alerts carry their fault code (Part 3, Section 5) ----

#[test]
fn alerts_carry_a_fault_code() {
    let mut core = core_with(false);
    let report = |body: Value| {
        let key = format!("report-{}", heart_core::brain::digest(&body));
        Request::json("POST", "/heart/v1/arrhythmias", &body, operator()).with_key(&key)
    };
    let r = done(core.api(
        report(json!({"code": "sensors.stuck", "severity": "error", "summary": "Stuck at 21.0",
        "explanation": "The reading has not moved for an hour.", "component": "probe-1"})),
        T0,
    ));
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    let a = r.json()["data"].clone();
    assert_eq!((a["code"].as_str(), a["component"].as_str()), (Some("sensors.stuck"), Some("probe-1")));
    assert_eq!(a["explanation"], "The reading has not moved for an hour.");
    assert!(a.get("kind").is_none(), "an alert carries only its code");
    for bad in [
        json!({"severity": "warning", "summary": "no code"}),
        json!({"code": "Stuck", "severity": "warning", "summary": "x"}),
        json!({"code": "nodot", "severity": "warning", "summary": "x"}),
        json!({"kind": "dependency-failure", "severity": "warning", "summary": "x"}),
    ] {
        assert_eq!(done(core.api(report(bad.clone()), T0)).status, 400, "{bad}");
    }
    // A rule raises its fault code.
    let mut cfg = Config::example();
    cfg.rules = vec![json!({"id": "r", "enabled": true, "status": "adopted", "when": {"event": "x.happened"},
        "then": {"raise": "connectivity.dependency-unreachable", "severity": "error"}})];
    let mut core = Core::new(cfg, [1; 32], T0).unwrap();
    core.record("x.happened", "domain", "info", None, "it happened");
    let alerts = done(core.api(Request::get("/heart/v1/arrhythmias", operator()), T0)).json();
    let codes: Vec<&Value> = alerts["items"].as_array().unwrap().iter().map(|a| &a["data"]["code"]).collect();
    assert_eq!(codes, vec![&json!("connectivity.dependency-unreachable")]);
    assert!(alerts["items"][0]["data"].get("kind").is_none());
    let rules = done(core.api(Request::get("/heart/v1/tending/rules", operator()), T0)).json();
    assert_eq!(rules["items"][0]["data"]["then"]["raise"]["code"], "connectivity.dependency-unreachable");
}

#[test]
fn one_ceiling_sets_autonomy_and_the_mode_follows_from_the_current_level() {
    let mut cfg = Config::example();
    cfg.autonomy_level = 3;
    let mut core = Core::new(cfg, [1; 32], T0).unwrap();
    let get = |core: &mut Core| {
        done(core.api(Request::get("/heart/v1/tending/autonomy", operator()), T0)).json()["data"].clone()
    };
    let c = get(&mut core);
    assert_eq!(
        (c["max"].clone(), c["current"].clone(), c["mode"].clone()),
        (json!(5), json!(3), json!("suggest")),
        "the promise limits it"
    );
    // Lowering needs only heart.tend; 2 is Stop.
    let tender = person("tender", Level::Internal, &["heart.tend"]);
    let put = |max: u8, who: Caller| Request::json("PUT", "/heart/v1/tending/autonomy", &json!({"max": max}), who);
    assert_eq!(done(core.api(put(4, tender.clone()), T0)).status, 200);
    assert_eq!(done(core.api(put(2, tender), T0)).json()["data"]["mode"], "observe");
    let pulse = done(core.api(Request::get("/heart/v1/pulse", operator()), T0)).json();
    assert_eq!(pulse["data"]["autonomy"], json!({"max": 2, "current": 2, "limitedBy": "stopped"}));
    // Only a person raises it.
    let mut peer = operator();
    peer.kind = Kind::Peer;
    assert_ne!(done(core.api(put(3, peer), T0)).status, 200);
    // A value outside 0 to 5 is refused.
    let r = done(core.api(Request::json("PUT", "/heart/v1/tending/autonomy", &json!({"max": 6}), operator()), T0));
    assert_eq!(r.status, 400);
}

/// A model at a promised Autonomy Level of A3 or above gets its brain only
/// through the brain switch: without `brain` and its Command Center the Core
/// does not start (API Standard 7.4 rule 2).
#[test]
fn a_model_at_a3_or_above_needs_the_brain_switch() {
    for level in [3, 4, 5] {
        let mut cfg = Config::example();
        cfg.model = true;
        cfg.autonomy_level = level;
        let err = Core::new(cfg, [1; 32], T0).err().expect("refused without the brain switch");
        assert!(err.contains("needs the brain switch"), "{err}");
    }
    for level in [0, 2] {
        let mut cfg = Config::example();
        cfg.model = true;
        cfg.autonomy_level = level;
        assert!(Core::new(cfg, [1; 32], T0).is_ok(), "a model at A{level} needs no brain switch");
    }
    let mut cfg = Config::example();
    cfg.autonomy_level = 5;
    assert!(Core::new(cfg, [1; 32], T0).is_ok(), "no model, no brain switch needed");
    let mut cfg = Config::example();
    cfg.model = true;
    cfg.autonomy_level = 5;
    cfg.card["modules"].as_array_mut().unwrap().push(json!("brain"));
    let k = "A".repeat(43);
    cfg.card["brain"] = json!({"commandCenter": {"url": "https://cc.example.com", "keys": {"lease": k, "cut": k, "lift": k, "answer": k}}});
    assert!(Core::new(cfg, [1; 32], T0).is_ok(), "with the brain switch");
}

/// A fresh Idempotency-Key: `/serve` and firing need one (HC 4.4.3(3)).
fn fresh_key() -> String {
    static N: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    format!("fresh-key-{:08}", N.fetch_add(1, std::sync::atomic::Ordering::Relaxed))
}
