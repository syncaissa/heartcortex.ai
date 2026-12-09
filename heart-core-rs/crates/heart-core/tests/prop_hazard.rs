//! Hazardous Actions, for every order of events (API Standard 6.3 rule 6):
//! a hazardous command is sent only when a person armed it with proof, the
//! same person fired it with proof inside the window, and its precondition
//! held at both reads; nothing automatic ever reaches it.
use heart_core::{Caller, Config, Core, Effect, Kind, Level, Request, Step};
use proptest::prelude::*;
use serde_json::{json, Value};

const T0: u64 = 1_794_000_000_000;
const LIFT: &str = "com.example.robot.lift";
const PEOPLE: &str = "com.example.zone.people";
const WINDOW: u64 = 30_000;

fn person(name: &str) -> Caller {
    Caller {
        principal: Some(name.to_string()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: ["heart.read", "heart.invoke", "heart.approve", "heart.operate"]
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
    m.push(json!("safety"));
    cfg.card["modules"] = json!(m);
    cfg.custom = vec![
        json!({"name": LIFT, "kind": "command", "title": "Lift", "description": "Raise the forks.",
            "inputSchema": {"type": "object"}, "risk": "hazardous", "privacy": "internal", "physical": true,
            "callers": ["human", "ai", "peer", "rule"], "preconditions": [{"signal": PEOPLE, "op": "==", "value": 0}],
            "native": {"protocol": "modbus-tcp", "target": "unit:3", "request": {"function": 6, "register": 7, "value": 1}}}),
        json!({"name": PEOPLE, "kind": "property", "title": "People", "description": "In the zone.",
            "valueSchema": {"type": "integer"}, "privacy": "internal",
            "native": {"protocol": "modbus-tcp", "request": {"function": 3, "register": 100, "count": 1}}}),
    ];
    Core::new(cfg, [6; 32], T0).unwrap()
}

static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
fn key() -> String {
    format!("prop-haz-{:010}", NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed))
}

#[derive(Clone, Debug)]
enum Ev {
    Wait(u64),
    /// Someone of this kind asks for a lift: 0 ai, 1 rule, 2 peer.
    Ask(u8),
    /// Person 0..3 approves, with or without proof; the zone holds this many people when read.
    Approve(usize, bool, i64),
    /// Person 0..3 fires, with or without proof.
    Fire(usize, bool, i64),
    Cancel,
}

fn ev() -> impl Strategy<Value = Ev> {
    prop_oneof![
        (1u64..20_000).prop_map(Ev::Wait),
        (0u8..3).prop_map(Ev::Ask),
        (0usize..3, prop::bool::weighted(0.8), prop_oneof![4 => Just(0i64), 1 => Just(1i64)])
            .prop_map(|(p, x, c)| Ev::Approve(p, x, c)),
        (0usize..3, prop::bool::weighted(0.8), prop_oneof![4 => Just(0i64), 1 => Just(1i64)])
            .prop_map(|(p, x, c)| Ev::Fire(p, x, c)),
        Just(Ev::Cancel),
    ]
}

#[derive(Clone, Debug, PartialEq)]
enum Model {
    None,
    Waiting,
    Armed { by: usize, until: u64 },
}

fn digest(core: &mut Core, id: &str, now: u64) -> Option<String> {
    let Step::Done(r) = core.api(Request::get(&format!("/heart/v1/actions/{id}"), person("viewer")), now) else {
        return None;
    };
    r.json()["data"]["digest"].as_str().map(ToString::to_string)
}

/// Answers every live read of the zone with `count`; true if the lift was sent.
fn drive(core: &mut Core, mut step: Step, count: i64, now: u64) -> (bool, Option<Value>) {
    loop {
        match step {
            Step::Effect { token, effect: Effect::Native { native } } if native["request"]["function"] == 3 => {
                step = core.resume(token, Ok(json!({"value": count})), now);
            }
            Step::Effect { token, effect: Effect::Native { native } } => {
                assert_eq!(native["request"]["register"], 7);
                let _ = core.resume(token, Ok(json!({})), now);
                return (true, None);
            }
            Step::Effect { effect, .. } => panic!("unexpected {effect:?}"),
            Step::Done(r) => return (false, Some(r.json())),
        }
    }
}

proptest! {
    #![proptest_config(ProptestConfig::with_cases(200))]
    #[test]
    fn a_hazardous_command_runs_only_when_armed_and_fired_by_a_present_person(events in prop::collection::vec(ev(), 1..30)) {
        let mut c = core();
        let names = ["alice", "bob", "carol"];
        let mut now = T0;
        let mut model = Model::None;
        let mut id = String::new();
        for e in events {
            if let Model::Armed { until, .. } = model {
                if now >= until { model = Model::None; }
            }
            match e {
                Ev::Wait(ms) => { now += ms; c.tick(now); }
                Ev::Ask(k) => {
                    let kind = [Kind::Ai, Kind::Rule, Kind::Peer][k as usize];
                    let who = Caller { kind, ..person("asker") };
                    let r = match c.api(Request::json("POST", &format!("/heart/v1/capabilities/{LIFT}/invoke"), &json!({"arguments": {}}), who).with_key(&key()), now) {
                        Step::Done(r) => r,
                        Step::Effect { effect, .. } => { prop_assert!(false, "an automatic request reached the machine: {:?}", effect); unreachable!() }
                    };
                    if kind == Kind::Rule {
                        prop_assert_eq!(r.status, 403, "never automatic");
                    } else if model == Model::None {
                        prop_assert_eq!(r.status, 202);
                        id = r.json()["data"]["id"].as_str().unwrap().to_string();
                        model = Model::Waiting;
                    }
                }
                Ev::Approve(p, with_proof, count) => {
                    if id.is_empty() { continue; }
                    let mut me = person(names[p]);
                    if with_proof { me.presence = digest(&mut c, &id, now); }
                    let step = c.api(Request::json("POST", &format!("/heart/v1/actions/{id}/decision"), &json!({"decision": "approve"}), me), now);
                    let (sent, _) = drive(&mut c, step, count, now);
                    prop_assert!(!sent, "approval never sends a hazardous command");
                    if model == Model::Waiting && with_proof {
                        model = if count == 0 { Model::Armed { by: p, until: now + WINDOW } } else { Model::None };
                    }
                }
                Ev::Fire(p, with_proof, count) => {
                    if id.is_empty() { continue; }
                    let mut me = person(names[p]);
                    if with_proof { me.presence = digest(&mut c, &id, now); }
                    let step = c.api(Request::json("POST", &format!("/heart/v1/actions/{id}/execute"), &json!({}), me).with_key(&fresh_key()), now);
                    let (sent, _) = drive(&mut c, step, count, now);
                    let may = matches!(model, Model::Armed { by, until } if by == p && with_proof && now < until && count == 0);
                    prop_assert_eq!(sent, may, "fire by {} proof {} people {} in {:?} at +{}", p, with_proof, count, model, now - T0);
                    if matches!(model, Model::Armed { by, .. } if by == p && with_proof) { model = Model::None; }
                }
                Ev::Cancel => {
                    if id.is_empty() { continue; }
                    let _ = c.api(Request::json("POST", &format!("/heart/v1/actions/{id}/decision"), &json!({"decision": "cancel"}), person("anyone")), now);
                    if model != Model::None { model = Model::None; }
                }
            }
        }
    }
}

/// A fresh Idempotency-Key: `/serve` and firing need one (HC 4.4.3(3)).
fn fresh_key() -> String {
    static N: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    format!("fresh-key-{:08}", N.fetch_add(1, std::sync::atomic::Ordering::Relaxed))
}
