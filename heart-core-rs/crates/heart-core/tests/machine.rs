//! Modules for machines (API Standard 13.2 rule 27; Part 6, Section 9.6;
//! Part 9 P6-LOCKOUT, P6-ZONE-WIDEN, P5-STREAM-PEOPLE, P4-RECORDER-FREEZE).
use heart_core::{Caller, Config, Core, Effect, Kind, Level, Request, Step};
use serde_json::{json, Value};

const T0: u64 = 1_794_000_000_000;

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

fn core() -> Core {
    let mut cfg = Config::example();
    let mut m: Vec<Value> = cfg.card["modules"].as_array().cloned().unwrap_or_default();
    for x in ["motion", "zones", "maps", "tools", "power", "recorder", "permits", "safety", "operator"] {
        m.push(json!(x));
    }
    cfg.card["modules"] = json!(m);
    cfg.custom = vec![
        json!({"name": "com.example.robot.horn", "kind": "command", "title": "Horn", "description": "Sound the horn.",
        "inputSchema": {"type": "object"}, "risk": "write", "privacy": "internal", "physical": true, "callers": ["human"],
        "native": {"protocol": "modbus-tcp", "target": "unit:3", "request": {"function": 6, "register": 1, "value": 1}}}),
    ];
    let mut c = Core::new(cfg, [2; 32], T0).unwrap();
    c.machine_state("motion", &json!({"state": "idle", "limits": {"maxSpeed": 1.5}}), T0);
    c.machine_state(
        "zones",
        &json!({"zones": [{"id": "people-1", "kind": "people", "source": "machine",
        "shape": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}}]}),
        T0,
    );
    c.machine_state("tools", &json!({"tools": [{"id": "forks", "attached": true, "loaded": true}]}), T0);
    c
}

fn done(step: Step) -> heart_core::Response {
    match step {
        Step::Done(r) => r,
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
    }
}

static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
fn req(method: &str, path: &str, body: Value, caller: Caller) -> Request {
    let k = format!("mach-key-{:08}", NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed));
    Request::json(method, path, &body, caller).with_key(&k)
}

fn machine_effect(step: Step) -> String {
    match step {
        Step::Effect { effect: Effect::Machine { operation, .. }, .. } => operation,
        other => panic!("expected a machine request, got {other:?}"),
    }
}

fn zone(kind: &str, speed: f64) -> Value {
    json!({"kind": kind, "maxSpeed": speed, "shape": {"type": "Polygon", "coordinates": [[[0, 0], [5, 0], [5, 5], [0, 0]]]}})
}

#[test]
fn reads_answer_what_the_machine_reports() {
    let mut c = core();
    let m = done(c.api(Request::get("/heart/v1/motion", person("v")), T0)).json();
    assert_eq!((m["type"].as_str(), m["data"]["state"].as_str()), (Some("heart.motion"), Some("idle")));
    let p = done(c.api(Request::get("/heart/v1/permits", Caller::anonymous()), T0)).json();
    assert_eq!(p["data"], json!({"lockedOut": false}), "public: only whether it is locked out");
}

#[test]
fn a_lockout_stops_everything_physical_until_its_placer_removes_it() {
    let mut c = core();
    // Placing lowers risk: no approval.
    let r = done(c.api(
        req("POST", "/heart/v1/permits", json!({"id": "loto-1", "kind": "lockout", "reason": "wheel"}), person("tech")),
        T0,
    ));
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert_eq!(r.json()["data"]["lockedOut"], true);
    for (m, p, b) in [
        ("POST", "/heart/v1/capabilities/com.example.robot.horn/invoke", json!({"arguments": {}})),
        ("PUT", "/heart/v1/power/mode", json!({"mode": "eco"})),
        ("POST", "/heart/v1/tools/forks/enable", json!({})),
    ] {
        let r = done(c.api(req(m, p, b, person("owner")), T0));
        assert_eq!((r.status, r.json()["code"].as_str()), (409, Some("locked-out")), "{p}");
    }
    // Hold is not physical in this sense: it lowers risk and still passes.
    assert_eq!(
        machine_effect(c.api(req("POST", "/heart/v1/motion/hold", json!({}), person("owner")), T0)),
        "postMotionHold"
    );
    // Only the placer removes it.
    let r = done(c.api(req("DELETE", "/heart/v1/permits/loto-1", json!({}), person("someone")), T0));
    assert_eq!(r.status, 403);
    // The placer's removal is hazardous: armed by their proof, then fired.
    let r = done(c.api(req("DELETE", "/heart/v1/permits/loto-1", json!({}), person("tech")), T0));
    assert_eq!((r.status, r.json()["data"]["risk"].as_str()), (202, Some("hazardous")));
    let aid = r.json()["data"]["id"].as_str().unwrap().to_string();
    // Another person approves; the placer fires it.
    let digest = done(c.api(Request::get(&format!("/heart/v1/actions/{aid}"), person("v")), T0)).json()["data"]
        ["digest"]
        .as_str()
        .unwrap()
        .to_string();
    let mut sup = person("supervisor");
    sup.presence = Some(digest.clone());
    let r = done(c.api(
        Request::json("POST", &format!("/heart/v1/actions/{aid}/decision"), &json!({"decision": "approve"}), sup),
        T0,
    ));
    assert_eq!(r.json()["data"]["status"], "armed");
    let mut sup = person("supervisor");
    sup.presence = Some(digest);
    let r = done(c.api(
        Request::json("POST", &format!("/heart/v1/actions/{aid}/execute"), &json!({}), sup).with_key(&fresh_key()),
        T0,
    ));
    assert!(r.status < 300, "{}", String::from_utf8_lossy(&r.body));
    assert_eq!(done(c.api(Request::get("/heart/v1/permits", person("v")), T0)).json()["data"]["lockedOut"], false);
}

#[test]
fn loosening_a_zone_or_raising_a_limit_is_destructive() {
    let mut c = core();
    // Adding a no-go zone, or a speed zone, runs at once for a person.
    assert_eq!(
        machine_effect(c.api(req("PUT", "/heart/v1/zones/aisle-14", zone("speed", 0.5), person("owner")), T0)),
        "putZonesId"
    );
    // Lowering its speed is a write; raising it is destructive.
    assert_eq!(
        machine_effect(c.api(req("PUT", "/heart/v1/zones/aisle-14", zone("speed", 0.3), person("owner")), T0)),
        "putZonesId"
    );
    let r = done(c.api(req("PUT", "/heart/v1/zones/aisle-14", zone("speed", 1.2), person("owner")), T0));
    assert_eq!(r.status, 202, "raising a zone's speed waits for proof: {}", String::from_utf8_lossy(&r.body));
    assert_eq!(r.json()["data"]["risk"], "destructive");
    let r = done(c.api(req("DELETE", "/heart/v1/zones/aisle-14", json!({}), person("owner")), T0));
    assert_eq!(r.status, 202);
    // A zone the machine keeps itself cannot be changed.
    let r = done(c.api(req("PUT", "/heart/v1/zones/people-1", zone("no-go", 0.0), person("owner")), T0));
    assert_eq!(r.status, 409);
    // Limits: lowering is a (physical) write; raising is destructive.
    let r = done(c.api(req("PUT", "/heart/v1/motion/limits", json!({"maxSpeed": 1.0}), person("owner")), T0));
    assert_eq!(r.json()["data"]["risk"], "write");
    let r = done(c.api(req("PUT", "/heart/v1/motion/limits", json!({"maxSpeed": 2.0}), person("owner")), T0));
    assert_eq!((r.status, r.json()["data"]["risk"].as_str()), (202, Some("destructive")));
}

#[test]
fn the_situation_raises_the_risk() {
    let mut c = core();
    let r = done(c.api(req("POST", "/heart/v1/tools/forks/detach", json!({}), person("owner")), T0));
    assert_eq!((r.status, r.json()["data"]["risk"].as_str()), (202, Some("hazardous")), "detaching a loaded tool");
    c.machine_state("motion", &json!({"state": "moving"}), T0);
    let r = done(c.api(req("POST", "/heart/v1/maps/m2/activate", json!({}), person("owner")), T0));
    assert_eq!(r.json()["data"]["risk"], "hazardous", "switching maps while moving");
    c.machine_state("motion", &json!({"state": "idle"}), T0);
    let r = done(c.api(req("POST", "/heart/v1/maps/m2/activate", json!({}), person("owner")), T0));
    assert_eq!(r.json()["data"]["risk"], "write", "standing still: a write");
}

#[test]
fn a_jog_is_valid_for_at_most_a_second() {
    let mut c = core();
    let mut r = req("POST", "/heart/v1/motion/jog", json!({"axis": "x", "step": 0.01}), person("owner"));
    r.valid_until = Some(heart_core::time::rfc3339(T0 + 5_000));
    let r = done(c.api(r, T0));
    assert_eq!(r.status, 400);
}

#[test]
fn the_black_box_freezes_itself_after_a_critical_alert() {
    let mut c = core();
    c.raise("actuators.stalled", "critical", None, Some("wheel stalled"));
    let effects = c.take_effects();
    assert!(
        effects
            .iter()
            .any(|(_, e)| matches!(e, Effect::Machine { operation, .. } if operation == "postRecorderFreeze")),
        "{effects:?}"
    );
    // A person may freeze it too, with no approval.
    assert_eq!(
        machine_effect(
            c.api(req("POST", "/heart/v1/recorder/freeze", json!({"reason": "near miss"}), person("lead")), T0)
        ),
        "postRecorderFreeze"
    );
}

#[test]
fn a_stream_that_may_show_people_must_be_private() {
    let mut c = core();
    let def = |privacy: &str, redaction: &str| {
        json!({"kind": "property", "title": "Front camera", "description": "Video.",
        "valueSchema": {"type": "string"}, "privacy": privacy, "stream": true, "mayShowPeople": true, "redaction": redaction,
        "native": {"protocol": "modbus-tcp", "request": {"function": 3, "register": 9, "count": 1}}})
    };
    let mut owner = person("owner");
    owner.local = true;
    let r = done(
        c.api(req("PUT", "/heart/v1/custom/com.example.robot.camera", def("internal", "none"), owner.clone()), T0),
    );
    assert_eq!(r.status, 400, "{}", String::from_utf8_lossy(&r.body));
    let r = c.api(req("PUT", "/heart/v1/custom/com.example.robot.camera", def("internal", "on-device"), owner), T0);
    assert!(!matches!(r, Step::Done(ref x) if x.status == 400), "on-device redaction may be internal");
}

#[test]
fn a_sign_in_counts_only_at_the_machine() {
    let mut c = core();
    let r = done(c.api(req("POST", "/heart/v1/operator/sign-in", json!({}), person("owner")), T0));
    assert_eq!(r.status, 403, "over the network: {}", String::from_utf8_lossy(&r.body));
}

#[test]
fn nothing_moves_on_link_loss_while_locked_out() {
    let mut cfg = Config::example();
    let mut m: Vec<Value> = cfg.card["modules"].as_array().cloned().unwrap_or_default();
    for x in ["authority", "permits", "motion"] {
        m.push(json!(x));
    }
    cfg.card["modules"] = json!(m);
    cfg.card["authority"] = json!({"kinds": ["local", "remote"], "onLinkLoss": {"remote": "return-home"}});
    let mut c = Core::new(cfg, [2; 32], T0).unwrap();
    let on = |c: &mut Core| {
        done(c.api(Request::get("/heart/v1/authority", person("v")), T0)).json()["data"]["onLinkLoss"]["remote"].clone()
    };
    assert_eq!(on(&mut c), "return-home");
    let r = done(c.api(
        req("POST", "/heart/v1/permits", json!({"id": "loto-9", "kind": "lockout", "reason": "wheel"}), person("tech")),
        T0,
    ));
    assert_eq!(r.status, 200);
    assert_eq!(on(&mut c), "hold", "a lockout turns a moving link-loss policy into hold");
}

/// A fresh Idempotency-Key: `/serve` and firing need one (HC 4.4.3(3)).
fn fresh_key() -> String {
    static N: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    format!("fresh-key-{:08}", N.fetch_add(1, std::sync::atomic::Ordering::Relaxed))
}
