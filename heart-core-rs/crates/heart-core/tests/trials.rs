//! Trials: a brain proposes, the HEART decides, tries, watches and undoes
//! (HEART Core Standard, Sections 7.1 to 7.7).
use heart_core::{Caller, Config, Core, Effect, Kind, Level, Request, Step};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};

mod common;

const T0: u64 = 1_794_000_000_000;
const RAMP: &str = "com.example.aircon.set_ramp_rate";
const MIN: u64 = 60_000;

fn operator() -> Caller {
    Caller {
        principal: Some("op".to_string()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: [
            "heart.read",
            "heart.ask",
            "heart.invoke",
            "heart.approve",
            "heart.tend",
            "heart.configure",
            "heart.admin",
        ]
        .iter()
        .map(ToString::to_string)
        .collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

fn ramp(physical: bool, guards: Value) -> Value {
    let mut d = json!({"name": RAMP, "kind": "command", "title": "Target temperature ramp rate",
        "description": "How fast the air conditioner moves towards its target temperature.",
        "inputSchema": {"type": "object", "required": ["ramp_rate"], "additionalProperties": false,
            "properties": {"ramp_rate": {"type": "number", "minimum": 0.5, "maximum": 5}, "mode": {"type": "string", "enum": ["auto", "eco"]}}},
        "risk": "write", "privacy": "internal", "physical": physical, "callers": ["human", "ai", "rule"],
        "native": {"protocol": "modbus-tcp", "target": "unit:3",
            "request": {"function": 6, "register": 40100, "value": "{{arguments.ramp_rate}}"}}});
    if !guards.is_null() {
        d["guards"] = guards;
    }
    d
}

fn envelope(max_step: f64) -> Value {
    json!({"arguments": {"ramp_rate": {"min": 1.0, "max": 3.0, "maxStep": max_step}}, "maxPerDay": 4})
}

/// A Core with the ramp-rate command, allowlisted for `initiators`, at
/// Autonomy Level 5. The current ramp rate is reported as `current`.
fn core_with(
    physical: bool,
    guards: Value,
    rules: Vec<Value>,
    initiators: &[&str],
    max_step: f64,
    current: Option<f64>,
) -> Core {
    let mut cfg = Config::example();
    cfg.custom = vec![ramp(physical, guards)];
    cfg.allowlist = vec![json!({"target": RAMP, "initiators": initiators, "envelope": envelope(max_step)})];
    cfg.autonomy_level = 5;
    cfg.rules = rules;
    let mut c = Core::new(cfg, [3; 32], T0).unwrap();
    if let Some(v) = current {
        c.setting(RAMP, &json!({"ramp_rate": v}), T0);
    }
    c
}

fn core(physical: bool, guards: Value, rules: Vec<Value>) -> Core {
    core_with(physical, guards, rules, &["rule", "ai"], 0.2, Some(2.0))
}

fn proposal(steps: bool) -> Value {
    let mut p = json!({"id": "7a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d", "target": RAMP, "arguments": {"ramp_rate": 1.6},
        "expect": [{"signal": "room.temperature", "feature": "overshoot", "op": "<", "value": 5, "withinSec": 3600}],
        "undoIf": {"any": [{"signal": "room.temperature", "feature": "overshoot", "op": ">", "value": 15}]},
        "basis": "A gentler ramp overshoots less when it is hot outside.", "brain": {"tier": "cloud"}});
    if steps {
        p["steps"] = json!([{"arguments": {"ramp_rate": 1.8}, "waitSec": 600}, {"arguments": {"ramp_rate": 1.6}}]);
    }
    p
}

/// Performs every waiting effect successfully, as the device would, and
/// returns the values written.
fn device(core: &mut Core, now: u64) -> Vec<Value> {
    let mut written = Vec::new();
    loop {
        let effects = core.take_effects();
        if effects.is_empty() {
            return written;
        }
        for (token, effect) in effects {
            if let Effect::Native { native } = &effect {
                written.push(native["request"]["value"].clone());
            }
            let _ = core.resume(token, Ok(json!({})), now);
        }
    }
}

fn trial(core: &mut Core, action: &str) -> Value {
    let id = core.trial_of_action(action).expect("the action belongs to a Trial");
    core.trial(&id, Level::Private).unwrap()["data"].clone()
}

fn get(core: &mut Core, path: &str) -> Value {
    match core.api(Request::get(path, operator()), T0) {
        Step::Done(r) => r.json(),
        Step::Effect { .. } => panic!("reading needs no effect"),
    }
}

/// The whole Rhythm, page by page.
fn rhythm(core: &mut Core) -> String {
    let mut all = String::new();
    let mut cursor: Option<String> = None;
    loop {
        let mut r = Request::get("/heart/v1/rhythm", operator());
        r.query.push(("limit".to_string(), "100".to_string()));
        if let Some(c) = &cursor {
            r.query.push(("cursor".to_string(), c.clone()));
        }
        let Step::Done(page) = core.api(r, T0) else { panic!() };
        let page = page.json();
        all.push_str(&page["items"].to_string());
        match page["nextCursor"]
            .as_u64()
            .map(|n| n.to_string())
            .or_else(|| page["nextCursor"].as_str().map(ToString::to_string))
        {
            Some(next) if page["items"].as_array().is_some_and(|i| !i.is_empty()) => cursor = Some(next),
            _ => return all,
        }
    }
}

fn approve(c: &mut Core, action: &str) -> Step {
    let a = get(c, &format!("/heart/v1/actions/{action}"));
    let mut me = operator();
    me.presence = a["data"]["digest"].as_str().map(ToString::to_string);
    c.api(
        Request::json("POST", &format!("/heart/v1/actions/{action}/decision"), &json!({"decision": "approve"}), me),
        T0,
    )
}

#[test]
fn inside_its_envelope_a_change_is_tried_in_steps_watched_and_kept_then_learned() {
    let mut c = core(false, Value::Null, vec![]);
    let action = c.propose(&proposal(true), T0).unwrap();
    assert_eq!(
        device(&mut c, T0),
        vec![json!(1.8)],
        "the first step runs at once: allowlisted for ai, inside its envelope, A5"
    );
    let t = trial(&mut c, &action);
    assert_eq!((t["state"].clone(), t["approvedBy"]["kind"].clone()), (json!("running"), json!("allowlist")));
    assert_eq!(t["approvedBy"]["actionId"], json!(action));
    assert_eq!(t["previous"], json!({"ramp_rate": 2.0}), "the Core read the old value itself");

    c.tick(T0 + 5 * MIN);
    assert!(device(&mut c, T0 + 5 * MIN).is_empty(), "the second step waits 10 minutes");
    c.tick(T0 + 10 * MIN);
    assert_eq!(device(&mut c, T0 + 10 * MIN), vec![json!(1.6)]);

    c.tick(T0 + 20 * MIN);
    c.vital("room.temperature.overshoot", 4.1);
    c.tick(T0 + 21 * MIN);
    let t = trial(&mut c, &action);
    assert_eq!(t["state"], "kept", "{t}");
    assert_eq!(t["steps"].as_array().unwrap().len(), 2);
    assert_eq!(t["steps"][1]["checks"][0]["observed"], 4.1);
    let learned = t["ruleProposed"].as_str().expect("a fix that worked becomes a proposed Playbook").to_string();

    let rules = get(&mut c, "/heart/v1/tending/rules");
    let rule = rules["items"].as_array().unwrap().iter().find(|r| r["data"]["id"] == learned.as_str()).unwrap()["data"]
        .clone();
    assert_eq!(
        (rule["status"].clone(), rule["enabled"].clone(), rule["origin"].clone()),
        (json!("proposed"), json!(false), json!("learned"))
    );
    assert_eq!(rule["when"], json!({"signal": "room.temperature", "feature": "overshoot", "op": ">=", "value": 5}));
    assert_eq!(
        rule["envelope"],
        json!({"arguments": {"ramp_rate": {"min": 1.6, "max": 2.0, "maxStep": 0.2}}, "maxPerDay": 4})
    );
    assert!(rule.get("reviewBy").is_none(), "reviewBy is set when a person adopts it");
    assert!(rhythm(&mut c).contains("tending.trial.kept"));

    // A person adopts it: reviewBy is one year later.
    let mut adopted = rule.clone();
    adopted["status"] = json!("adopted");
    adopted["enabled"] = json!(true);
    let mut me = operator();
    let path = format!("/heart/v1/tending/rules/{learned}");
    let put = Request::json("PUT", &path, &adopted, me.clone());
    let Step::Done(r) = c.api(put, T0) else { panic!() };
    assert_eq!(r.status, 202, "adopting a Playbook is destructive: it needs proof of presence");
    // The adoption installs the Playbook's own allowlist entry, made from its
    // envelope; the waiting Action shows it (Core Standard 7.6 rule 5).
    let entry = json!({"target": RAMP, "initiators": ["rule"], "playbook": learned, "envelope": rule["envelope"]});
    assert_eq!(r.json()["data"]["allowlistEntry"], entry);
    // The person proves presence with the request itself, under an ID they
    // chose. The digest covers the entry.
    let id = "5d1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f54";
    let canon = json!({"system": "org.example.demo", "id": id, "operation": format!("PUT {path}"),
        "arguments": adopted, "physical": false, "allowlistEntry": entry});
    me.presence = Some(heart_core::brain::digest(&canon));
    let mut body = adopted.clone();
    body["actionId"] = json!(id);
    let Step::Done(r) = c.api(Request::json("PUT", &path, &body, me), T0) else { panic!() };
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    let rules = get(&mut c, "/heart/v1/tending/rules");
    let rule = rules["items"].as_array().unwrap().iter().find(|r| r["data"]["id"] == learned.as_str()).unwrap()["data"]
        .clone();
    assert_eq!(rule["status"], "adopted");
    assert!(rule["reviewBy"].as_str().unwrap().starts_with("2027-"), "{rule}");
    assert!(rule["adoptedAt"].is_string());
    let control = get(&mut c, "/heart/v1/tending/autonomy")["data"]["allowlist"].clone();
    assert!(control.as_array().unwrap().contains(&entry), "{control}");
}

/// A Core with an adoptable Playbook for the ramp rate and no allowlist
/// entry for `rule`, so only the Playbook's own entry can let it run.
fn playbook_core() -> (Core, Value) {
    let mut c = core_with(false, Value::Null, vec![], &["ai"], 0.2, Some(2.0));
    c.setting(RAMP, &json!({"ramp_rate": 2.0}), T0);
    let rule = json!({"id": "pb1", "enabled": true, "status": "adopted", "origin": "owner",
        "when": {"signal": "room.temperature", "feature": "overshoot", "op": ">=", "value": 5},
        "then": {"capability": RAMP, "arguments": {"ramp_rate": 1.8}},
        "envelope": {"arguments": {"ramp_rate": {"min": 1.8, "max": 2.0, "maxStep": 0.2}}, "maxPerDay": 3, "cooldownSec": 60}});
    (c, rule)
}

fn adopt(c: &mut Core, rule: &Value, entry_in_digest: Option<&Value>) -> (u16, Value) {
    let path = format!("/heart/v1/tending/rules/{}", rule["id"].as_str().unwrap());
    let id = "6e2e3d4c-5b6a-4f79-9a8b-1c2d3e4f5a65";
    let mut canon = json!({"system": "org.example.demo", "id": id, "operation": format!("PUT {path}"),
        "arguments": rule, "physical": false});
    if let Some(e) = entry_in_digest {
        canon["allowlistEntry"] = e.clone();
    }
    let mut me = operator();
    me.presence = Some(heart_core::brain::digest(&canon));
    let mut body = rule.clone();
    body["actionId"] = json!(id);
    let Step::Done(r) = c.api(Request::json("PUT", &path, &body, me), T0) else { panic!() };
    (r.status, r.json())
}

fn allowlist(c: &mut Core) -> Vec<Value> {
    get(c, "/heart/v1/tending/autonomy")["data"]["allowlist"].as_array().unwrap().clone()
}

#[test]
fn adopting_a_playbook_installs_exactly_the_entry_its_digest_covers() {
    let (mut c, rule) = playbook_core();
    let entry = json!({"target": RAMP, "initiators": ["rule"], "playbook": "pb1", "envelope": rule["envelope"]});
    // A proof over the digest without the entry is for a different Action.
    let (status, body) = adopt(&mut c, &rule, None);
    assert_eq!((status, body["code"].clone()), (403, json!("presence-invalid")), "{body}");
    assert!(!allowlist(&mut c).iter().any(|e| e["playbook"] == "pb1"));
    // With the entry in the digest, the adoption runs and installs exactly it.
    let (status, body) = adopt(&mut c, &rule, Some(&entry));
    assert_eq!(status, 200, "{body}");
    assert_eq!(body["data"]["allowlistEntry"], entry, "the Action shows the entry it approved");
    let list = allowlist(&mut c);
    assert_eq!(list.iter().filter(|e| e["playbook"] == "pb1").collect::<Vec<_>>(), vec![&entry]);
    // The Playbook now runs on its own entry, with no second approval.
    c.vital("room.temperature.overshoot", 6.0);
    assert_eq!(device(&mut c, T0), vec![json!(1.8)], "the adopted Playbook ran without asking");
}

#[test]
fn a_playbook_without_an_envelope_gets_an_entry_that_holds_its_values() {
    let (mut c, mut rule) = playbook_core();
    rule.as_object_mut().unwrap().remove("envelope");
    let entry = json!({"target": RAMP, "initiators": ["rule"], "playbook": "pb1",
        "envelope": {"arguments": {"ramp_rate": {"min": 1.8, "max": 1.8}}}});
    let (status, body) = adopt(&mut c, &rule, Some(&entry));
    assert_eq!(status, 200, "{body}");
    assert!(allowlist(&mut c).contains(&entry));
}

#[test]
fn removing_or_suspending_a_playbook_removes_only_its_own_entry() {
    let (mut c, rule) = playbook_core();
    let entry = json!({"target": RAMP, "initiators": ["rule"], "playbook": "pb1", "envelope": rule["envelope"]});
    assert_eq!(adopt(&mut c, &rule, Some(&entry)).0, 200);
    let mut other = rule.clone();
    other["id"] = json!("pb2");
    let entry2 = json!({"target": RAMP, "initiators": ["rule"], "playbook": "pb2", "envelope": rule["envelope"]});
    let path2 = "/heart/v1/tending/rules/pb2";
    let id2 = "7f3f4e5d-6c7b-4a8a-8b9c-2d3e4f5a6b76";
    let canon = json!({"system": "org.example.demo", "id": id2, "operation": format!("PUT {path2}"),
        "arguments": other, "physical": false, "allowlistEntry": entry2});
    let mut me = operator();
    me.presence = Some(heart_core::brain::digest(&canon));
    let mut body = other.clone();
    body["actionId"] = json!(id2);
    let Step::Done(r) = c.api(Request::json("PUT", path2, &body, me), T0) else { panic!() };
    assert_eq!(r.status, 200);
    let person_written: Vec<Value> = allowlist(&mut c).into_iter().filter(|e| e.get("playbook").is_none()).collect();
    assert!(!person_written.is_empty());
    // A whole-list PUT ignores the Playbooks' entries and keeps them.
    let mut sent = allowlist(&mut c);
    for e in &mut sent {
        if e["playbook"] == "pb1" {
            e["envelope"]["arguments"]["ramp_rate"]["max"] = json!(9.0);
        }
    }
    let put = Request::json("PUT", "/heart/v1/tending/allowlist", &json!({"allowlist": sent}), operator());
    let Step::Done(r) = c.api(put, T0) else { panic!() };
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert!(allowlist(&mut c).contains(&entry), "a Playbook's entry changes only with its Playbook");
    // Removing pb1 (a write) removes its entry, and nothing else.
    let Step::Done(r) = c.api(Request::json("DELETE", "/heart/v1/tending/rules/pb1", &json!({}), operator()), T0)
    else {
        panic!()
    };
    assert_eq!(r.status, 204);
    let list = allowlist(&mut c);
    assert!(!list.contains(&entry));
    assert!(list.contains(&entry2), "another Playbook's entry stays");
    assert_eq!(list.iter().filter(|e| e.get("playbook").is_none()).cloned().collect::<Vec<_>>(), person_written);
    // Setting pb2 to suspended removes its entry too.
    let mut suspended = other;
    suspended["status"] = json!("suspended");
    let id3 = "8a4a5f6e-7d8c-4b9b-9cad-3e4f5a6b7c87";
    let canon = json!({"system": "org.example.demo", "id": id3, "operation": format!("PUT {path2}"),
        "arguments": suspended, "physical": false});
    let mut me = operator();
    me.presence = Some(heart_core::brain::digest(&canon));
    let mut body = suspended.clone();
    body["actionId"] = json!(id3);
    let Step::Done(r) = c.api(Request::json("PUT", path2, &body, me), T0) else { panic!() };
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert!(!allowlist(&mut c).iter().any(|e| e.get("playbook").is_some()));
    assert_eq!(allowlist(&mut c), person_written);
}

#[test]
fn a_change_that_makes_things_worse_is_undone_by_itself() {
    let mut c = core(false, Value::Null, vec![]);
    let action = c.propose(&proposal(true), T0).unwrap();
    device(&mut c, T0);
    c.tick(T0 + MIN);
    c.vital("room.temperature.overshoot", 16.0);
    c.tick(T0 + 2 * MIN);
    assert_eq!(device(&mut c, T0 + 2 * MIN), vec![json!(2.0)], "the stored value goes back");
    let t = trial(&mut c, &action);
    assert_eq!(t["state"], "undone");
    assert!(t["reason"].as_str().unwrap().contains("overshoot > 15"), "{t}");
    c.tick(T0 + 20 * MIN);
    assert!(device(&mut c, T0 + 20 * MIN).is_empty(), "an undone Trial takes no further steps");
}

#[test]
fn a_change_whose_effect_never_appears_is_undone_at_the_deadline() {
    let mut c = core_with(false, Value::Null, vec![], &["ai"], 0.2, Some(1.8));
    let action = c.propose(&proposal(false), T0).unwrap();
    device(&mut c, T0);
    c.vital("room.temperature.overshoot", 9.0);
    c.tick(T0 + 30 * MIN);
    assert_eq!(trial(&mut c, &action)["state"], "running", "still inside the hour it asked for");
    c.tick(T0 + 61 * MIN);
    assert_eq!(device(&mut c, T0 + 61 * MIN), vec![json!(1.8)]);
    assert_eq!(trial(&mut c, &action)["state"], "undone");
}

#[test]
fn a_trial_is_kept_only_after_the_longest_undo_watch() {
    let mut c = core_with(false, Value::Null, vec![], &["ai"], 0.2, Some(1.8));
    let mut p = proposal(false);
    p["undoIf"]["any"][0]["withinSec"] = json!(1800);
    let action = c.propose(&p, T0).unwrap();
    device(&mut c, T0);
    c.vital("room.temperature.overshoot", 4.0);
    c.tick(T0 + MIN);
    assert_eq!(trial(&mut c, &action)["state"], "running", "expect holds, but undoIf is still watched");
    c.tick(T0 + 31 * MIN);
    assert_eq!(trial(&mut c, &action)["state"], "kept");
}

#[test]
fn a_physical_change_waits_and_one_approval_covers_every_step_and_the_undo() {
    let mut c = core(true, Value::Null, vec![]);
    let action = c.propose(&proposal(true), T0).unwrap();
    assert!(device(&mut c, T0).is_empty(), "nothing is sent before a person approves");
    let a = get(&mut c, &format!("/heart/v1/actions/{action}"));
    assert_eq!(a["data"]["status"], "awaiting-approval");
    assert_eq!(a["data"]["proposalId"], "7a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d");
    assert!(a["data"]["expiresAt"].is_string());
    let t = trial(&mut c, &action);
    assert_eq!(t["state"], "awaiting-approval");
    // The digest covers the plan and the values the undo restores, over RFC 8785
    // JSON (so the restored 2.0 is written 2).
    let canon = json!({"system": "org.example.demo", "id": action, "operation": RAMP, "arguments": {"ramp_rate": 1.8},
        "physical": true, "plan": t["plan"], "restore": t["previous"]});
    let digest: String = Sha256::digest(common::jcs(&canon).as_bytes()).iter().map(|b| format!("{b:02x}")).collect();
    assert_eq!(a["data"]["digest"], json!(digest));
    assert_eq!(t["plan"], json!([{"ramp_rate": 1.8}, {"ramp_rate": 1.6}]));

    let Step::Effect { token, effect: Effect::Native { native } } = approve(&mut c, &action) else {
        panic!("approval runs the step")
    };
    assert_eq!(native["request"]["value"], json!(1.8));
    let _ = c.resume(token, Ok(json!({})), T0);
    let t = trial(&mut c, &action);
    assert_eq!((t["state"].clone(), t["approvedBy"]["kind"].clone()), (json!("running"), json!("human")));
    c.tick(T0 + 10 * MIN);
    assert_eq!(device(&mut c, T0 + 10 * MIN), vec![json!(1.6)], "the second step needs no new approval");
    c.vital("room.temperature.overshoot", 20.0);
    c.tick(T0 + 11 * MIN);
    assert_eq!(device(&mut c, T0 + 11 * MIN), vec![json!(2.0)], "nor does the undo");
    let actions = get(&mut c, "/heart/v1/actions");
    let later: Vec<&Value> =
        actions["items"].as_array().unwrap().iter().filter(|x| x["data"]["approvedBy"] == json!(action)).collect();
    assert_eq!(later.len(), 2, "the later step and the undo point to the first Action");
    assert_eq!(trial(&mut c, &action)["state"], "undone");
}

#[test]
fn outside_its_envelope_a_change_waits_for_a_person() {
    let mut c = core(false, Value::Null, vec![]);
    let action = c.propose(&proposal(false), T0).unwrap();
    assert!(device(&mut c, T0).is_empty(), "2.0 to 1.6 in one step is larger than maxStep 0.2");
    assert_eq!(get(&mut c, &format!("/heart/v1/actions/{action}"))["data"]["status"], "awaiting-approval");
    assert!(rhythm(&mut c).contains("tending.envelope.exceeded"));
}

#[test]
fn an_argument_the_envelope_does_not_name_never_changes_automatically() {
    let mut c = core(false, Value::Null, vec![]);
    c.setting(RAMP, &json!({"mode": "auto"}), T0);
    let mut p = proposal(false);
    p["arguments"] = json!({"ramp_rate": 1.8, "mode": "eco"});
    let action = c.propose(&p, T0).unwrap();
    assert!(device(&mut c, T0).is_empty());
    assert_eq!(trial(&mut c, &action)["state"], "awaiting-approval");
}

#[test]
fn an_allowlist_entry_for_rules_only_does_not_let_a_brain_act() {
    let mut c = core_with(false, Value::Null, vec![], &["rule"], 0.2, Some(1.8));
    let action = c.propose(&proposal(false), T0).unwrap();
    assert!(device(&mut c, T0).is_empty(), "the entry lists rule, not ai");
    assert_eq!(trial(&mut c, &action)["state"], "awaiting-approval");
}

#[test]
fn below_level_five_a_brain_never_uses_the_allowlist() {
    let mut cfg = Config::example();
    cfg.custom = vec![ramp(false, Value::Null)];
    cfg.allowlist = vec![json!({"target": RAMP, "initiators": ["ai"], "envelope": envelope(0.2)})];
    cfg.autonomy_level = 4;
    let mut c = Core::new(cfg, [3; 32], T0).unwrap();
    c.setting(RAMP, &json!({"ramp_rate": 1.8}), T0);
    let action = c.propose(&proposal(false), T0).unwrap();
    assert!(device(&mut c, T0).is_empty(), "A4: a person approves");
    assert_eq!(trial(&mut c, &action)["state"], "awaiting-approval");
    let mut p = get(&mut c, "/heart/v1/pulse");
    assert_eq!(p["data"]["autonomy"]["current"], 4);
    let Step::Done(_) = c.api(Request::json("PUT", "/heart/v1/tending/autonomy", &json!({"max": 3}), operator()), T0)
    else {
        panic!()
    };
    p = get(&mut c, "/heart/v1/pulse");
    assert_eq!(p["data"]["autonomy"], json!({"max": 3, "current": 3, "limitedBy": "stopped"}));
}

#[test]
fn in_suggest_mode_every_proposal_waits() {
    let mut c = core_with(false, Value::Null, vec![], &["ai"], 0.2, Some(1.8));
    let Step::Done(_) = c.api(Request::json("PUT", "/heart/v1/tending/autonomy", &json!({"max": 3}), operator()), T0)
    else {
        panic!()
    };
    let action = c.propose(&proposal(false), T0).unwrap();
    assert!(device(&mut c, T0).is_empty());
    assert_eq!(trial(&mut c, &action)["state"], "awaiting-approval");
}

#[test]
fn proposals_are_refused_with_the_standard_codes() {
    let mut c = core(false, Value::Null, vec![]);
    let code = |c: &mut Core, p: &Value| c.propose(p, T0).map(|_| ()).unwrap_err();
    let mut p = proposal(false);
    p.as_object_mut().unwrap().remove("undoIf");
    assert_eq!((code(&mut c, &p).status, code(&mut c, &p).code), (400, "invalid-request"));
    let mut p = proposal(false);
    p["target"] = json!("com.example.aircon.self_destruct");
    assert_eq!(code(&mut c, &p).code, "not-found");
    let mut p = proposal(false);
    p["arguments"] = json!({"ramp_rate": 9});
    assert_eq!((code(&mut c, &p).status, code(&mut c, &p).code), (422, "out-of-range"));
    let mut p = proposal(false);
    p["id"] = json!("p1");
    assert!(code(&mut c, &p).detail.contains("UUID"));
    let mut unknown = core_with(false, Value::Null, vec![], &["ai"], 0.2, None);
    let r = code(&mut unknown, &proposal(false));
    assert_eq!((r.status, r.code), (422, "cannot-undo"), "no known current value: it could not be undone");
    c.propose(&proposal(true), T0).unwrap();
    let r = code(&mut c, &proposal(true));
    assert_eq!((r.status, r.code), (409, "conflict"), "one Trial per target, refused not queued");

    let mut cfg = Config::example();
    let mut human_only = ramp(false, Value::Null);
    human_only["callers"] = json!(["human"]);
    let mut wipe = ramp(false, Value::Null);
    wipe["name"] = json!("com.example.aircon.wipe");
    wipe["risk"] = json!("destructive");
    cfg.custom = vec![human_only, wipe];
    let mut c = Core::new(cfg, [3; 32], T0).unwrap();
    c.setting(RAMP, &json!({"ramp_rate": 2.0}), T0);
    let r = code(&mut c, &proposal(false));
    assert_eq!((r.status, r.code), (403, "caller-not-allowed"));
    let mut p = proposal(false);
    p["target"] = json!("com.example.aircon.wipe");
    let r = code(&mut c, &p);
    assert_eq!((r.status, r.code), (422, "cannot-undo"), "a destructive change cannot be undone");
}

#[test]
fn stop_undoes_a_running_trial_ends_a_waiting_one_and_refuses_new_ones() {
    let mut c = core(false, Value::Null, vec![]);
    let action = c.propose(&proposal(true), T0).unwrap();
    device(&mut c, T0);
    let Step::Done(r) = c.api(Request::json("POST", "/heart/v1/tending/stop", &json!({}), operator()), T0 + MIN) else {
        panic!()
    };
    assert_eq!(r.status, 200);
    assert_eq!(device(&mut c, T0 + MIN), vec![json!(2.0)], "stop puts the old value back");
    assert_eq!(trial(&mut c, &action)["state"], "stopped");
    let mut p = proposal(false);
    p["id"] = json!("8b3c4d5e-6f7a-4b8c-9d0e-1f2a3b4c5d6e");
    let r = c.propose(&p, T0 + 2 * MIN).unwrap_err();
    assert_eq!((r.status, r.code), (409, "autonomy-stopped"));

    let mut c = core(true, Value::Null, vec![]);
    let waiting = c.propose(&proposal(false), T0).unwrap();
    let Step::Done(_) = c.api(Request::json("POST", "/heart/v1/tending/stop", &json!({}), operator()), T0) else {
        panic!()
    };
    assert_eq!(trial(&mut c, &waiting)["state"], "stopped", "a waiting Trial ends stopped, with nothing applied");
    assert!(device(&mut c, T0).is_empty());
}

#[test]
fn after_a_restart_a_running_trial_is_undone() {
    let mut c = core(false, Value::Null, vec![]);
    let action = c.propose(&proposal(true), T0).unwrap();
    device(&mut c, T0);
    let saved = c.snapshot();
    let mut again = core(false, Value::Null, vec![]);
    again.restore(&saved).unwrap();
    again.tick(T0 + MIN);
    assert_eq!(device(&mut again, T0 + MIN), vec![json!(2.0)]);
    assert_eq!(trial(&mut again, &action)["state"], "undone");
    assert!(trial(&mut again, &action)["reason"].as_str().unwrap().contains("restarted"));
}

#[test]
fn an_undo_refused_by_a_guard_ends_undo_failed_raises_a_critical_alert_and_stops_autonomy() {
    let mut c = core(false, json!({"minIntervalSec": 3600}), vec![]);
    let action = c.propose(&proposal(true), T0).unwrap();
    device(&mut c, T0);
    c.vital("room.temperature.overshoot", 20.0);
    c.tick(T0 + MIN);
    assert!(device(&mut c, T0 + MIN).is_empty(), "the guard refuses the undo");
    assert_eq!(trial(&mut c, &action)["state"], "undo-failed");
    let alerts = get(&mut c, "/heart/v1/arrhythmias").to_string() + &rhythm(&mut c);
    assert!(alerts.contains("\"code\":\"system.undo-failed\"") && alerts.contains("critical"), "{alerts}");
    assert_eq!(get(&mut c, "/heart/v1/tending/autonomy")["data"]["mode"], "observe");
}

fn learned(review_by: &str) -> Value {
    json!({"id": "learned-ramp", "enabled": true, "origin": "learned", "status": "adopted",
        "description": "Ramp more gently when the room overshoots",
        "when": {"signal": "room.temperature", "feature": "overshoot", "op": ">=", "value": 5},
        "then": {"capability": RAMP, "arguments": {"ramp_rate": 1.6},
            "expect": [{"signal": "room.temperature", "feature": "overshoot", "op": "<", "value": 5, "withinSec": 600}],
            "undoIf": {"any": [{"signal": "room.temperature", "feature": "overshoot", "op": ">", "value": 15}]}},
        "envelope": {"arguments": {"ramp_rate": {"min": 1.6, "max": 2.0, "maxStep": 0.4}}, "maxPerDay": 5},
        "evidence": {"trials": ["8b3c4d5e-6f7a-4b8c-9d0e-1f2a3b4c5d6e"], "kept": 1, "undone": 0, "undoneInARow": 0},
        "reviewBy": review_by})
}

/// A person sets the ramp rate, so the Core knows the value to restore.
fn set_by_hand(c: &mut Core, value: f64, now: u64) {
    let mut r = Request::json(
        "POST",
        &format!("/heart/v1/capabilities/{RAMP}/invoke"),
        &json!({"arguments": {"ramp_rate": value}}),
        operator(),
    );
    r.idempotency_key = Some(format!("hand-{now}"));
    let Step::Effect { token, .. } = c.api(r, now) else { panic!("a person's write runs") };
    let _ = c.resume(token, Ok(json!({})), now);
}

#[test]
fn an_adopted_learned_playbook_runs_its_fix_as_a_trial_and_is_suspended_after_two_undos() {
    let mut c = core_with(false, Value::Null, vec![learned("2030-01-01T00:00:00Z")], &["rule"], 0.4, None);
    for round in 0..2u64 {
        let t = T0 + round * 120 * MIN;
        set_by_hand(&mut c, 2.0, t);
        c.tick(t);
        c.vital("room.temperature.overshoot", 9.0);
        assert_eq!(device(&mut c, t), vec![json!(1.6)], "round {round}: the reflex applies the learned fix");
        c.tick(t + 11 * MIN);
        assert_eq!(
            device(&mut c, t + 11 * MIN),
            vec![json!(2.0)],
            "round {round}: the effect did not appear, so it is undone"
        );
    }
    let log = rhythm(&mut c);
    assert!(log.contains("tending.rule.suspended"), "{log}");
    let rules = get(&mut c, "/heart/v1/tending/rules");
    let rule = &rules["items"][0]["data"];
    assert_eq!((rule["status"].clone(), rule["enabled"].clone()), (json!("suspended"), json!(false)));
    assert_eq!(rule["evidence"]["undoneInARow"], 2);
    let t = T0 + 300 * MIN;
    set_by_hand(&mut c, 2.0, t);
    c.vital("room.temperature.overshoot", 9.0);
    assert!(device(&mut c, t).is_empty(), "a suspended Playbook does nothing");
}

#[test]
fn a_playbook_trial_has_a_rule_and_no_proposal() {
    let mut c = core_with(false, Value::Null, vec![learned("2030-01-01T00:00:00Z")], &["rule"], 0.4, None);
    set_by_hand(&mut c, 2.0, T0);
    c.vital("room.temperature.overshoot", 9.0);
    device(&mut c, T0);
    let actions = get(&mut c, "/heart/v1/actions");
    let fix = actions["items"].as_array().unwrap().iter().find(|a| a["data"]["trialId"].is_string()).unwrap()["data"]
        ["id"]
        .as_str()
        .unwrap()
        .to_string();
    let t = trial(&mut c, &fix);
    assert_eq!(t["ruleId"], "learned-ramp");
    assert!(t.get("proposalId").is_none());
    assert_eq!(t["approvedBy"]["kind"], "rule");
}

#[test]
fn a_playbook_that_is_not_adopted_never_runs() {
    let mut rule = learned("2030-01-01T00:00:00Z");
    rule["status"] = json!("proposed");
    let mut c = core_with(false, Value::Null, vec![rule], &["rule"], 0.4, None);
    set_by_hand(&mut c, 2.0, T0);
    c.vital("room.temperature.overshoot", 9.0);
    assert!(device(&mut c, T0).is_empty());
}

#[test]
fn a_learned_playbook_past_its_review_date_is_suspended() {
    let mut c = core(false, Value::Null, vec![learned("2026-11-01T00:00:00Z")]);
    c.tick(T0);
    assert!(rhythm(&mut c).contains("passed its review date"));
    set_by_hand(&mut c, 2.0, T0);
    c.vital("room.temperature.overshoot", 9.0);
    assert!(device(&mut c, T0).is_empty());
}

#[test]
fn a_consultation_sends_statistics_never_samples() {
    let mut c = core(false, Value::Null, vec![]);
    for (i, v) in [22.0, 23.5, 25.6, 24.0].iter().enumerate() {
        c.tick(T0 + i as u64 * MIN);
        c.vital("room.temperature", *v);
    }
    c.vital("room.temperature.overshoot", 12.0);
    set_by_hand(&mut c, 2.0, T0 + 4 * MIN);
    let k = c.consultation("process.overshoot", &["room.temperature"], &[RAMP], 3600);
    let f = &k["features"][0];
    assert_eq!(
        (f["signal"].clone(), f["stats"]["max"].clone(), f["stats"]["overshoot"].clone()),
        (json!("room.temperature"), json!(25.6), json!(12.0))
    );
    assert!(f["stats"].get("last").is_none() && f["stats"]["value"] == json!(24.0));
    assert!(!k.to_string().contains("23.5"), "no raw samples leave the system: {k}");
    let cand = &k["candidates"][0];
    assert_eq!(cand["current"], json!({"ramp_rate": 2.0}));
    assert_eq!(cand["envelope"]["arguments"]["ramp_rate"]["maxStep"], 0.2);
    assert_eq!(cand["range"], json!({"ramp_rate": {"min": 0.5, "max": 5}}));
}

fn brain(scopes: &[&str]) -> Caller {
    Caller {
        principal: Some("cloud-brain".to_string()),
        kind: Kind::Ai,
        clearance: Level::Internal,
        scopes: scopes.iter().map(ToString::to_string).collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

#[test]
fn a_brain_delivers_proposals_through_the_api_with_its_own_scope_only() {
    let mut c = core(true, Value::Null, vec![]);
    let deliver = |c: &mut Core, caller: Caller, body: Value| match c.api(
        Request::json("POST", "/heart/v1/tending/proposals", &body, caller).with_key(&format!(
            "deliver-{}-{}",
            heart_core::brain::digest(&body),
            next_key()
        )),
        T0,
    ) {
        Step::Done(r) => (r.status, r.json()),
        Step::Effect { .. } => panic!("a physical change waits, so nothing runs yet"),
    };
    // The body is the Proposal itself.
    let body = proposal(false);
    assert_eq!(deliver(&mut c, brain(&["heart.tend"]), body.clone()).0, 403, "heart.propose is needed");
    let (status, problem) = deliver(&mut c, brain(&["heart.propose"]), {
        let mut p = proposal(false);
        p["previous"] = json!({"ramp_rate": 9.0});
        p
    });
    assert_eq!(
        (status, problem["code"].clone()),
        (400, json!("invalid-request")),
        "the brain may not say what to restore"
    );
    let (status, msg) = deliver(&mut c, brain(&["heart.propose"]), body.clone());
    assert_eq!(status, 202, "{msg}");
    assert_eq!(msg["data"]["status"], "awaiting-approval");
    assert_eq!(msg["data"]["initiator"]["kind"], "ai");
    assert!(
        msg["data"]["initiator"]["onBehalfOf"].is_null(),
        "who is behind an action is private: the brain's own view hides it"
    );
    let seen = get(&mut c, &format!("/heart/v1/actions/{}", msg["data"]["id"].as_str().unwrap()));
    assert_eq!(seen["data"]["initiator"]["onBehalfOf"], "cloud-brain", "the operator sees which brain proposed it");
    let (status, problem) = deliver(&mut c, brain(&["heart.propose"]), body);
    assert_eq!((status, problem["code"].clone()), (409, json!("conflict")), "one Trial per target");
    let mut bad = proposal(false);
    bad.as_object_mut().unwrap().remove("expect");
    let mut c2 = core(true, Value::Null, vec![]);
    let (status, problem) = deliver(&mut c2, brain(&["heart.propose"]), bad);
    assert_eq!((status, problem["code"].clone()), (400, json!("invalid-request")));
    let mut far = proposal(false);
    far["arguments"] = json!({"ramp_rate": 9});
    let (status, problem) = deliver(&mut c2, brain(&["heart.propose"]), far);
    assert_eq!((status, problem["code"].clone()), (422, json!("out-of-range")));

    let action = msg["data"]["id"].as_str().unwrap().to_string();
    let trial_id = c.trial_of_action(&action).unwrap();
    let t = get(&mut c, &format!("/heart/v1/tending/trials/{trial_id}"));
    assert_eq!((t["type"].clone(), t["data"]["state"].clone()), (json!("heart.trial"), json!("awaiting-approval")));
    let Step::Done(r) =
        c.api(Request::get("/heart/v1/tending/trials/00000000-0000-4000-8000-000000000000", operator()), T0)
    else {
        panic!()
    };
    assert_eq!(r.status, 404);
    let Step::Done(r) = c.api(Request::get(&format!("/heart/v1/tending/trials/{trial_id}"), Caller::anonymous()), T0)
    else {
        panic!()
    };
    assert_eq!(r.status, 404, "Trials are never public");
}

#[test]
fn the_core_names_and_stamps_a_delivered_proposal() {
    let mut c = core(true, Value::Null, vec![]);
    let mut p = proposal(false);
    p.as_object_mut().unwrap().remove("id");
    p["createdAt"] = json!("2001-01-01T00:00:00Z");
    let Step::Done(r) = c.api(
        Request::json("POST", "/heart/v1/tending/proposals", &p, brain(&["heart.propose"])).with_key("stamp-0001"),
        T0,
    ) else {
        panic!("a physical change waits, so nothing runs yet")
    };
    assert_eq!(r.status, 202, "{}", r.json());
    let action = r.json()["data"]["id"].as_str().unwrap().to_string();
    let trial_id = c.trial_of_action(&action).unwrap();
    let t = get(&mut c, &format!("/heart/v1/tending/trials/{trial_id}"));
    let id = t["data"]["proposalId"].as_str().expect("the Core assigned an id").to_string();
    assert_eq!(id.len(), 36, "a UUID: {id}");
    let sent = c.take_outbox().into_iter().find(|m| m["type"] == "heart.proposal").expect("the Proposal is a message");
    assert_eq!(sent["data"]["id"], json!(id));
    let stamped = sent["data"]["createdAt"].as_str().unwrap();
    assert_ne!(stamped, "2001-01-01T00:00:00Z", "createdAt is the time the Core received it, not the sender's claim");
    assert!(stamped.starts_with("20"), "{stamped}");
}

fn next_key() -> u64 {
    static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed)
}
