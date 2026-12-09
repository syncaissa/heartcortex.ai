//! Product profiles (Part 8, Section 3; Part 9 P8-PROFILE-MODULES,
//! P8-PROFILE-LIMITS): a Core fails closed on a configuration that breaks a
//! profile it claims, fills in the profile's defaults, raises its hazardous
//! operations, and enforces its expiring commands.
mod common;

use common::cc::*;
use heart_core::{Caller, Config, Core, Effect, Kind, Level, Request, Step};
use serde_json::{json, Value};

const T: u64 = 1_794_000_000_000;
const ROBOT: &[&str] =
    &["control", "properties", "custom", "core", "authority", "safety", "motion", "zones", "permits", "maps"];
const SPACECRAFT: &[&str] = &[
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
    "maps",
];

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
        qualifications: Vec::new(),
    }
}

fn arm() -> Value {
    json!({"name": "com.example.arm.move", "kind": "command", "title": "Move the arm", "description": "Moves the arm.",
        "inputSchema": {"type": "object"}, "risk": "write", "privacy": "internal", "physical": true, "callers": ["human", "rule"],
        "native": {"protocol": "modbus-tcp", "target": "unit:1", "request": {"function": 6, "register": 1, "value": 1}}})
}

fn config(profiles: Value, modules: &[&str]) -> Config {
    let mut cfg = Config::example();
    cfg.card["system"]["id"] = json!(SYS);
    cfg.card["profiles"] = profiles;
    cfg.card["modules"] = json!(modules);
    cfg.custom = vec![arm()];
    cfg
}

fn robot_config() -> Config {
    config(json!(["mobile-robot"]), ROBOT)
}

fn space_config() -> Config {
    config(json!(["space"]), SPACECRAFT)
}

/// A configuration with the brain module pinned to `cc`.
fn with_brain(mut cfg: Config, cc: &Cc, extra: Value) -> Config {
    let mut m: Vec<Value> = cfg.card["modules"].as_array().cloned().unwrap();
    m.push(json!("brain"));
    cfg.card["modules"] = json!(m);
    let mut brain = cc.card_brain(false, &["all"]);
    brain["brainlessService"] = json!("Drives its orders by its own controller");
    merge(&mut brain, extra);
    cfg.card["brain"] = brain;
    cfg.model = true;
    cfg
}

fn start(cfg: Config) -> Core {
    Core::new(cfg, [5; 32], T).unwrap_or_else(|e| panic!("refused: {e}"))
}

fn refused(cfg: Config) -> String {
    match Core::new(cfg, [5; 32], T) {
        Ok(_) => panic!("started with a configuration that breaks its profile"),
        Err(e) => e,
    }
}

fn done(step: Step) -> heart_core::Response {
    match step {
        Step::Done(r) => r,
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
    }
}

static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
fn req(method: &str, path: &str, body: Value, caller: Caller, valid_sec: Option<u64>) -> Request {
    let k = format!("prof-key-{:08}", NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed));
    let mut r = Request::json(method, path, &body, caller).with_key(&k);
    r.valid_until = valid_sec.map(|s| heart_core::time::rfc3339(T + s * 1000));
    r
}

fn status(step: Step) -> (u16, Value) {
    match step {
        Step::Done(r) => (r.status, r.json()),
        Step::Effect { .. } => (0, json!({"effect": true})),
    }
}

fn card(c: &mut Core) -> Value {
    done(c.api(Request::get("/heart/v1/card", person("v")), T)).json()["data"].clone()
}

// ============================================================ fails closed

/// P8-PROFILE-MODULES: a required module missing refuses the start, naming it.
#[test]
fn a_missing_required_module_refuses_the_start() {
    let cfg = config(
        json!(["mobile-robot"]),
        &["control", "properties", "custom", "core", "authority", "safety", "motion", "zones"],
    );
    let e = refused(cfg);
    assert!(e.contains("mobile-robot") && e.contains("requiredModules") && e.contains("permits"), "{e}");
    let e = refused(config(json!(["space"]), ROBOT));
    for m in ["mission", "power", "redundancy", "recorder"] {
        assert!(e.contains(m), "every missing module is named: {e}");
    }
}

/// P8-PROFILE-LIMITS: a looser limit refuses the start, naming the value; it is never clamped.
#[test]
fn a_looser_limit_refuses_the_start() {
    for (key, value, most) in [
        ("maxLeaseSec", json!(2), "1"),
        ("maxLeaseSec", json!(1.5), "1"),
        ("maxValidSec", json!(3), "2"),
        ("armWindowSec", json!(31), "30"),
    ] {
        let mut cfg = robot_config();
        cfg.card["limits"] = json!({key: value});
        let e = refused(cfg);
        assert!(
            e.contains(&format!("limits.{key}")) && e.contains(&format!("is {value}, above the profile's {most}")),
            "{e}"
        );
    }
    // At the profile's number, or below it, it starts and keeps the Card's value.
    let mut cfg = robot_config();
    cfg.card["limits"] = json!({"maxLeaseSec": 0.8, "maxValidSec": 2, "armWindowSec": 10});
    let mut c = start(cfg);
    assert_eq!(card(&mut c)["limits"], json!({"maxLeaseSec": 0.8, "maxValidSec": 2, "armWindowSec": 10}));
}

/// P8-PROFILE-LIMITS: the kill-switch fit. A brain lease, auto mode or a
/// Warden class looser than the profile's refuses the start.
#[test]
fn a_looser_brain_refuses_the_start() {
    let cc = Cc::default();
    let e = refused(with_brain(robot_config(), &cc, json!({"maxLeaseSec": 120})));
    assert!(e.contains("brain.maxLeaseSec") && e.contains("120") && e.contains("60"), "{e}");
    let e = refused(with_brain(robot_config(), &cc, json!({"offline": {"maxSec": 301}})));
    assert!(e.contains("brain.offlineMaxSec") && e.contains("301") && e.contains("300"), "{e}");
    for class in ["KS-1", "KS-2"] {
        let e = refused(with_brain(
            robot_config(),
            &cc,
            json!({"class": class, "warden": {"key": public(&key(40)), "firmware": "0".repeat(64)}}),
        ));
        assert!(e.contains("brain.minWardenClass") && e.contains(class) && e.contains("KS-3"), "{e}");
    }
    // KS-0 (the AI only in the cloud) and the profile's own numbers start.
    start(with_brain(robot_config(), &cc, json!({"class": "KS-0", "maxLeaseSec": 60, "offline": {"maxSec": 300}})));
    // space allows a day of auto mode.
    start(with_brain(space_config(), &cc, json!({"offline": {"maxSec": 86_400}})));
}

/// Rule 19.2: an unknown standard name, or none, gives the 3600 s ceiling;
/// a known profile gives its own.
#[test]
fn the_offline_ceiling_follows_the_profile() {
    let cc = Cc::default();
    for profiles in [json!(["greenhouse"]), json!([]), json!(["com.acme.greenhouse"])] {
        let base = || config(profiles.clone(), &["control", "properties", "custom", "core"]);
        start(with_brain(base(), &cc, json!({"offline": {"maxSec": 3600}})));
        let e = refused(with_brain(base(), &cc, json!({"offline": {"maxSec": 3601}})));
        assert!(e.contains("3600"), "{profiles}: {e}");
    }
    assert_eq!(heart_core::brain::offline_ceiling_sec(&json!({"profiles": ["greenhouse"]})), 3600);
    assert_eq!(heart_core::brain::offline_ceiling_sec(&json!({"profiles": ["mobile-robot"]})), 300);
    assert_eq!(heart_core::brain::offline_ceiling_sec(&json!({"profiles": ["space"]})), 86_400);
}

/// Rule 5: a standard name this Core does not know starts with no profile
/// rules, and the check reports it.
#[test]
fn an_unknown_name_starts_without_profile_rules() {
    let cfg = config(json!(["greenhouse"]), &["control", "properties", "custom", "core", "authority"]);
    let problems = heart_core::profile::profile_problems(&cfg);
    assert_eq!(problems.len(), 1);
    assert!(!problems[0].refuses_start && problems[0].to_string().contains("greenhouse"));
    let mut c = start(cfg);
    let card = card(&mut c);
    assert!(card.get("limits").is_none(), "no profile defaults: {card}");
    assert_eq!(card["authority"].get("onLinkLoss"), None);
}

// ================================================================ defaults

/// Part 8, Section 3 rule 4: with the brain module and no `card.brain`
/// object, the brain lease still defaults to the profile's 60 s, never the
/// standard's 300 s.
#[test]
fn the_profiles_brain_lease_applies_without_a_brain_object() {
    let mut cfg = robot_config();
    let mut m: Vec<Value> = cfg.card["modules"].as_array().cloned().unwrap();
    m.push(json!("brain"));
    cfg.card["modules"] = json!(m);
    if let Some(o) = cfg.card.as_object_mut() {
        o.remove("brain");
    }
    let mut c = start(cfg);
    assert_eq!(c.brain_renewal()["maxLeaseSec"], 60);
    // With no profile, the standard's default.
    let mut cfg = config(json!([]), ROBOT);
    let mut m: Vec<Value> = cfg.card["modules"].as_array().cloned().unwrap();
    m.push(json!("brain"));
    cfg.card["modules"] = json!(m);
    if let Some(o) = cfg.card.as_object_mut() {
        o.remove("brain");
    }
    assert_eq!(start(cfg).brain_renewal()["maxLeaseSec"], 300);
}

/// Warden 1.0, Section 2: a kill switch class other than KS-0 to KS-3 is
/// refused at start, never read as KS-0.
#[test]
fn an_unknown_kill_switch_class_refuses_the_start() {
    let cc = Cc::default();
    for class in ["KS-9", "ks-1", "", "KS-01"] {
        let e = refused(with_brain(robot_config(), &cc, json!({"class": class})));
        assert!(e.contains("card.brain.class"), "{class}: {e}");
    }
    let e = refused(with_brain(robot_config(), &cc, json!({"class": 1})));
    assert!(e.contains("card.brain.class"), "{e}");
    start(with_brain(robot_config(), &cc, json!({"class": "KS-0"})));
}

/// Rule 4: where the Card is silent, the smaller of the profile's number
/// and the standard's default, and the profile's link-loss policy.
#[test]
fn the_profile_fills_what_the_card_leaves_out() {
    let cc = Cc::default();
    let mut c = start(with_brain(robot_config(), &cc, json!({})));
    let served = card(&mut c);
    assert_eq!(served["limits"], json!({"maxLeaseSec": 1, "maxValidSec": 2, "armWindowSec": 30}));
    assert_eq!(served["brain"]["maxLeaseSec"], 60);
    assert_eq!(served["authority"]["onLinkLoss"], json!({"remote": "hold", "fleet": "hold", "autonomy": "hold"}));
    // space: the standard's defaults are smaller than its loosest values.
    let mut c = start(space_config());
    assert_eq!(card(&mut c)["limits"], json!({"maxLeaseSec": 60, "maxValidSec": 10, "armWindowSec": 30}));
    // A policy the Card names stays.
    let mut cfg = robot_config();
    cfg.card["authority"] = json!({"onLinkLoss": {"fleet": "stop"}});
    let mut c = start(cfg);
    assert_eq!(card(&mut c)["authority"]["onLinkLoss"], json!({"remote": "hold", "fleet": "stop", "autonomy": "hold"}));
}

/// Rule 6: several profiles: the stricter number wins; the first default wins.
#[test]
fn several_profiles_the_stricter_number_and_the_first_default() {
    let mut modules: Vec<&str> = ROBOT.to_vec();
    modules.extend(["mission", "power", "redundancy", "recorder"]);
    let mut c = start(config(json!(["space", "mobile-robot"]), &modules));
    let card = card(&mut c);
    assert_eq!(card["limits"], json!({"maxLeaseSec": 1, "maxValidSec": 2, "armWindowSec": 30}));
    assert_eq!(card["authority"]["onLinkLoss"]["autonomy"], "continue-mission", "space is listed first");
    // Each applies in full: a limit within one profile and above the other refuses.
    let mut cfg = config(json!(["space", "mobile-robot"]), &modules);
    cfg.card["limits"] = json!({"maxValidSec": 600});
    assert!(refused(cfg).contains("mobile-robot: limits.maxValidSec"));
    // The stop category is the first profile's.
    let step = c.api(req("POST", "/heart/v1/safety/stop", json!({}), person("op"), None), T);
    let Step::Effect { effect: Effect::Safety { request }, .. } = step else { panic!("{step:?}") };
    assert_eq!(request["category"], 2);
}

/// A remote driver's lease is bounded by the profile's 1 s.
#[test]
fn a_control_lease_is_bounded_by_the_profile() {
    let mut c = start(robot_config());
    let (s, b) = status(c.api(
        req("POST", "/heart/v1/authority/claim", json!({"kind": "remote", "leaseSec": 5}), person("driver"), None),
        T,
    ));
    assert_eq!(s, 422, "{b}");
    let (s, b) = status(c.api(
        req("POST", "/heart/v1/authority/claim", json!({"kind": "remote", "leaseSec": 1}), person("driver"), None),
        T,
    ));
    assert_eq!(s, 202, "a remote lease waits for proof of presence: {b}");
}

/// Rule 4: a stop request that names no category asks for the profile's.
#[test]
fn a_stop_request_without_a_category_asks_for_the_profiles() {
    for (cfg, want) in [
        (robot_config(), 1),
        (space_config(), 2),
        (config(json!([]), &["control", "properties", "custom", "core", "safety"]), 1),
    ] {
        let mut c = start(cfg);
        let step = c.api(req("POST", "/heart/v1/safety/stop", json!({}), person("op"), None), T);
        let Step::Effect { effect: Effect::Safety { request }, .. } = step else { panic!("{step:?}") };
        assert_eq!(request["category"], want);
        let step = c.api(req("POST", "/heart/v1/safety/stop", json!({"category": 0}), person("op"), None), T);
        let Step::Effect { effect: Effect::Safety { request }, .. } = step else { panic!("{step:?}") };
        assert_eq!(request["category"], 0, "the request's own category stays");
    }
}

// ============================================================== hazardous

/// Rule 2.3: postLocalizationReset is hazardous under mobile-robot: armed by
/// a person, then fired; never automatic.
#[test]
fn a_profile_hazardous_operation_is_armed_then_fired() {
    // Without the profile it is a physical write: no arming.
    let mut plain = start(config(json!([]), ROBOT));
    let (s, b) = status(plain.api(req("POST", "/heart/v1/localization/reset", json!({}), person("op"), None), T));
    assert_eq!((s, b["data"]["risk"].as_str()), (202, Some("write")), "{b}");

    let mut c = start(robot_config());
    let rule = Caller { kind: Kind::Rule, principal: Some("rule-1".into()), ..person("rule") };
    let (s, b) = status(c.api(req("POST", "/heart/v1/localization/reset", json!({}), rule, None), T));
    assert_eq!((s, b["code"].as_str()), (403, Some("capability-not-allowed")), "never automatic: {b}");
    let (s, b) = status(c.api(req("POST", "/heart/v1/localization/reset", json!({}), person("op"), None), T));
    assert_eq!(
        (s, b["data"]["risk"].as_str(), b["data"]["physical"].as_bool()),
        (202, Some("hazardous"), Some(true)),
        "{b}"
    );
    let aid = b["data"]["id"].as_str().unwrap().to_string();
    let digest = done(c.api(Request::get(&format!("/heart/v1/actions/{aid}"), person("v")), T)).json()["data"]
        ["digest"]
        .as_str()
        .unwrap()
        .to_string();
    let mut sup = person("supervisor");
    sup.presence = Some(digest.clone());
    let r = done(c.api(
        Request::json(
            "POST",
            &format!("/heart/v1/actions/{aid}/decision"),
            &json!({"decision": "approve"}),
            sup.clone(),
        ),
        T,
    ));
    assert_eq!(r.json()["data"]["status"], "armed");
    match c.api(
        Request::json("POST", &format!("/heart/v1/actions/{aid}/execute"), &json!({}), sup).with_key(&fresh_key()),
        T,
    ) {
        Step::Effect { effect: Effect::Machine { operation, .. }, .. } => {
            assert_eq!(operation, "postLocalizationReset")
        }
        other => panic!("fired: {other:?}"),
    }
}

// ================================================================= expiry

/// Rule 2.4: under space every physical request carries Heart-Valid-Until,
/// at most maxValidSec ahead (plus armWindowSec when hazardous).
#[test]
fn space_physical_requests_expire() {
    let mut c = start(space_config());
    let invoke = |valid: Option<u64>| {
        req("POST", "/heart/v1/capabilities/com.example.arm.move/invoke", json!({"arguments": {}}), person("op"), valid)
    };
    let (s, b) = status(c.api(invoke(None), T));
    assert_eq!((s, b["code"].as_str()), (400, Some("invalid-request")), "{b}");
    assert!(b["detail"].as_str().unwrap().contains("physical"), "{b}");
    let (s, b) = status(c.api(invoke(Some(11)), T));
    assert_eq!(s, 400, "more than maxValidSec (10) ahead: {b}");
    let (s, b) = status(c.api(invoke(Some(10)), T));
    assert_eq!(s, 202, "{b}");
    // A physical operation, and a hazardous one with its arm window.
    let (s, _) = status(c.api(req("PUT", "/heart/v1/power/mode", json!({"mode": "eco"}), person("op"), None), T));
    assert_eq!(s, 400);
    assert_ne!(
        status(c.api(req("PUT", "/heart/v1/power/mode", json!({"mode": "eco"}), person("op"), Some(5)), T)).0,
        400
    );
    let reset = |valid: Option<u64>| req("POST", "/heart/v1/redundancy/a/switch-to", json!({}), person("op"), valid);
    assert_eq!(status(c.api(reset(None), T)).0, 400);
    assert_eq!(status(c.api(reset(Some(41)), T)).0, 400, "above 10 + 30");
    let (s, b) = status(c.api(reset(Some(40)), T));
    assert_eq!((s, b["data"]["risk"].as_str()), (202, Some("hazardous")), "{b}");
    // Reading needs no time.
    assert_eq!(status(c.api(Request::get("/heart/v1/power", person("v")), T)).0, 200);
}

/// Rule 2.4 and API 6.3 rule 7.5: a request that only lowers risk is never
/// refused for its time.
#[test]
fn lowering_risk_is_never_refused_for_its_time() {
    let mut c = start(space_config());
    let step = c.api(req("POST", "/heart/v1/safety/stop", json!({}), person("op"), None), T);
    assert!(matches!(step, Step::Effect { effect: Effect::Safety { .. }, .. }), "no Heart-Valid-Until: {step:?}");
    let mut late = req("POST", "/heart/v1/safety/stop", json!({}), person("op"), None);
    late.valid_until = Some(heart_core::time::rfc3339(T - 5_000));
    let step = c.api(late, T);
    assert!(matches!(step, Step::Effect { effect: Effect::Safety { .. }, .. }), "even after its time: {step:?}");
    let step = c.api(req("POST", "/heart/v1/tending/stop", json!({}), person("op"), None), T);
    assert_eq!(status(step).0, 200);
}

/// Under mobile-robot (`control`) a physical request that needs no control
/// carries no time.
#[test]
fn control_profiles_keep_the_standards_rule() {
    let mut c = start(robot_config());
    let (s, b) = status(c.api(
        req("POST", "/heart/v1/capabilities/com.example.arm.move/invoke", json!({"arguments": {}}), person("op"), None),
        T,
    ));
    assert_eq!(s, 202, "{b}");
}

/// Rule 2.4: under space every physical mission step states validForSec,
/// at most maxValidSec.
#[test]
fn space_mission_steps_state_their_validity() {
    let mut c = start(space_config());
    let mission =
        |step: Value| json!({"title": "Drive", "endsBy": heart_core::time::rfc3339(T + 3_600_000), "steps": [step]});
    let upload = |c: &mut Core, step: Value| {
        status(c.api(req("POST", "/heart/v1/missions", mission(step), person("op"), None), T))
    };
    let (s, b) = upload(&mut c, json!({"id": "a", "capability": "com.example.arm.move"}));
    assert_eq!(s, 400, "{b}");
    assert!(b["detail"].as_str().unwrap().contains("validForSec"), "{b}");
    assert_eq!(upload(&mut c, json!({"id": "a", "capability": "com.example.arm.move", "validForSec": 11})).0, 400);
    let (s, b) = upload(&mut c, json!({"id": "a", "capability": "com.example.arm.move", "validForSec": 10}));
    assert_eq!(s, 202, "{b}");
    // Under mobile-robot a step needs no validForSec.
    let mut cfg = robot_config();
    let mut m: Vec<Value> = cfg.card["modules"].as_array().cloned().unwrap();
    m.push(json!("mission"));
    cfg.card["modules"] = json!(m);
    let mut r = start(cfg);
    assert_eq!(upload(&mut r, json!({"id": "a", "capability": "com.example.arm.move"})).0, 202);
}

// =========================================================== kill switch

/// Rule 2.7: a KS-0 system under a profile that needs a Warden takes no
/// lease for a local model; a cloud model is leased as usual.
#[test]
fn ks0_under_a_warden_profile_refuses_a_local_model() {
    let cc = Cc::default();
    let local = json!({"id": "robot/small", "version": "3", "local": true, "sha256": "ab".repeat(32)});
    let models = json!({"models": [model(), {"id": "robot/small"}]});
    let mut c = start(with_brain(robot_config(), &cc, models.clone()));
    c.brain_clock(0);
    let r = c.brain_renewal();
    let e = c
        .brain_lease(&cc.lease(&r, &uid(1, 1), T, 60, &["explain"], json!({"models": [local.clone()]})), T)
        .unwrap_err();
    assert!(e.contains("KS-0") && e.contains("local model"), "{e}");
    let r = c.brain_renewal();
    c.brain_lease(&cc.lease(&r, &uid(1, 2), T, 60, &["explain"], json!({})), T).expect("a cloud model is leased");
    // Without the profile, the same local lease is taken.
    let mut g =
        start(with_brain(config(json!(["greenhouse"]), &["control", "properties", "custom", "core"]), &cc, models));
    g.brain_clock(0);
    let r = g.brain_renewal();
    g.brain_lease(&cc.lease(&r, &uid(1, 3), T, 60, &["explain"], json!({"models": [local]})), T)
        .expect("no profile, no such rule");
}

/// API 7.4 rule 9.2: a system with the brain module has an ID of at most
/// 128 bytes, so its own `device:<id>` scope is in the grammar and its own
/// cuts can be lifted; a longer ID refuses the start.
#[test]
fn a_brain_system_id_over_128_bytes_refuses_the_start() {
    let cc = Cc::default();
    let id = |n: usize| format!("a.{}", "b".repeat(n - 2));
    let mut long = with_brain(robot_config(), &cc, json!({}));
    long.card["system"]["id"] = json!(id(129));
    let e = refused(long);
    assert!(e.contains("card.system.id"), "{e}");
    let mut ok = with_brain(robot_config(), &cc, json!({}));
    ok.card["system"]["id"] = json!(id(128));
    start(ok);
}

/// A fresh Idempotency-Key: `/serve` and firing need one (HC 4.4.3(3)).
fn fresh_key() -> String {
    static N: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    format!("fresh-key-{:08}", N.fetch_add(1, std::sync::atomic::Ordering::Relaxed))
}
