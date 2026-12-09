//! Property tests: malformed and hostile input (Core Standard, Section 9;
//! API Standard, Section 5).
//!
//! Random requests to every operation of the API Index, with hostile path
//! parameters, query strings and bodies (not JSON, wrong types, very long
//! strings, deep nesting, huge numbers, NaN-like words, unicode, injection
//! strings), from random callers. The Core must never panic, never answer
//! 500, answer every refusal with a problem document, refuse a malformed body
//! with a 4xx, and never send a capability to the device because of one. The
//! same for Proposals handed to the Core directly.
mod common;

use common::*;
use heart_core::{Caller, Config, Core, Effect, Kind, Level, Request, Step, API_INDEX};
use proptest::prelude::*;
use serde_json::{json, Value};
use std::sync::OnceLock;

fn ops() -> &'static Vec<(String, String, String)> {
    static O: OnceLock<Vec<(String, String, String)>> = OnceLock::new();
    O.get_or_init(|| {
        let d: Value = serde_json::from_str(API_INDEX).unwrap();
        d["operations"]
            .as_array()
            .unwrap()
            .iter()
            .map(|o| {
                (
                    o["method"].as_str().unwrap().to_string(),
                    o["path"].as_str().unwrap().to_string(),
                    o["id"].as_str().unwrap().to_string(),
                )
            })
            .collect()
    })
}

const HOSTILE: &[&str] = &[
    "",
    " ",
    "..",
    "../../etc/passwd",
    "%2e%2e%2f",
    "\u{0}",
    "{{arguments.litresPerMin}}",
    "'; DROP TABLE actions;--",
    "<script>alert(1)</script>",
    "\u{202e}gnp.exe",
    "\u{1f916}\u{200d}",
    "NaN",
    "Infinity",
    "-0",
    "1e999",
    "null",
    "com.acme.pump.set_flow",
    "00000000-0000-4000-8000-000000000000",
    "$(rm -rf /)",
    "\\u0000",
    "a\nb\rc",
];

fn hostile_string() -> impl Strategy<Value = String> {
    prop_oneof![
        6 => prop::sample::select(HOSTILE).prop_map(ToString::to_string),
        2 => "\\PC{0,40}",
        1 => (1usize..20_000).prop_map(|n| "A".repeat(n)),
        1 => (1usize..400).prop_map(|n| "\u{fffd}\u{10ffff}".repeat(n)),
    ]
}

fn hostile_json() -> impl Strategy<Value = Value> {
    let leaf = prop_oneof![
        Just(Value::Null),
        any::<bool>().prop_map(Value::Bool),
        any::<i64>().prop_map(|x| json!(x)),
        any::<u64>().prop_map(|x| json!(x)),
        prop_oneof![
            Just(1e308),
            Just(-1e308),
            Just(5e-324),
            Just(-0.0),
            Just(1.7976931348623157e308),
            any::<f64>().prop_filter("finite", |x| x.is_finite())
        ]
        .prop_map(|x| json!(x)),
        hostile_string().prop_map(Value::String),
    ];
    leaf.prop_recursive(5, 48, 6, |inner| {
        prop_oneof![
            prop::collection::vec(inner.clone(), 0..6).prop_map(Value::Array),
            prop::collection::btree_map(
                prop_oneof![
                    3 => prop::sample::select(&["arguments", "decision", "mode", "proposal", "previous", "value", "kind", "severity",
                        "summary", "text", "question", "enabled", "status", "litresPerMin", "id", "target", "steps", "expect", "undoIf",
                        "dryRun", "forSec", "sink", "type", "data", "native", "name", "inputSchema"][..]).prop_map(ToString::to_string),
                    1 => hostile_string(),
                ],
                inner,
                0..6
            )
            .prop_map(|m| Value::Object(m.into_iter().collect())),
        ]
    })
}

#[derive(Clone, Debug)]
enum Body {
    Empty,
    /// Not JSON at all.
    Garbage(Vec<u8>),
    /// JSON-like text that is not valid JSON.
    Broken(String),
    /// Nested deeper than any parser should follow.
    Deep(usize, bool),
    /// A valid JSON value of the wrong shape.
    Hostile(Value),
}

impl Body {
    fn bytes(&self) -> Vec<u8> {
        match self {
            Body::Empty => Vec::new(),
            Body::Garbage(b) => b.clone(),
            Body::Broken(s) => s.clone().into_bytes(),
            Body::Deep(n, arrays) => {
                let (o, c) = if *arrays { ("[", "]") } else { ("{\"a\":", "}") };
                format!("{}1{}", o.repeat(*n), c.repeat(*n)).into_bytes()
            }
            Body::Hostile(v) => v.to_string().into_bytes(),
        }
    }
    /// True if the body is not a JSON document (so any operation that reads a
    /// body must refuse it).
    fn malformed(&self) -> bool {
        match self {
            Body::Empty | Body::Hostile(_) => false,
            Body::Deep(n, _) => *n > 100,
            Body::Garbage(b) => serde_json::from_slice::<Value>(b).is_err(),
            Body::Broken(s) => serde_json::from_str::<Value>(s).is_err(),
        }
    }
}

fn body() -> impl Strategy<Value = Body> {
    prop_oneof![
        1 => Just(Body::Empty),
        1 => prop::collection::vec(any::<u8>(), 0..64).prop_map(Body::Garbage),
        2 => prop::sample::select(&["{", "{\"a\":NaN}", "{\"a\":Infinity}", "{\"a\":-Infinity}", "{\"a\":1e999}", "{\"a\":01}",
            "{\"a\":\"\\ud800\"}", "{'a':1}", "{\"a\":1,}", "[1,2", "\u{feff}{}", "{\"a\":1}{\"b\":2}", "nul", "{\"a\":\"\u{0}\"}",
            "{\"arguments\":{\"litresPerMin\":1e999}}", "{\"decision\":\"approve\"", "{\"mode\":\"act\"}}"][..])
            .prop_map(|s| Body::Broken(s.to_string())),
        1 => (1usize..5000, any::<bool>()).prop_map(|(n, a)| Body::Deep(n, a)),
        5 => hostile_json().prop_map(Body::Hostile),
    ]
}

fn kind() -> impl Strategy<Value = Kind> {
    prop_oneof![Just(Kind::Human), Just(Kind::Ai), Just(Kind::Peer), Just(Kind::Rule)]
}

fn level() -> impl Strategy<Value = Level> {
    prop_oneof![Just(Level::Public), Just(Level::Internal), Just(Level::Private), Just(Level::NeverShare)]
}

fn random_caller() -> impl Strategy<Value = Caller> {
    (
        prop::option::weighted(0.8, prop_oneof![Just("op".to_string()), hostile_string()]),
        kind(),
        level(),
        prop::collection::vec(any::<bool>(), ALL_SCOPES.len()),
        prop::option::weighted(0.2, hostile_string()),
    )
        .prop_map(|(principal, kind, clearance, mask, presence)| Caller {
            principal,
            kind,
            clearance,
            scopes: ALL_SCOPES.iter().zip(mask).filter(|(_, m)| *m).map(|(s, _)| s.to_string()).collect(),
            presence,
            local: false,
            qualifications: Vec::new(),
        })
}

#[derive(Clone, Debug)]
struct Req {
    method: String,
    path: String,
    query: Vec<(String, String)>,
    body: Body,
    caller: Caller,
    key: Option<String>,
}

fn request() -> impl Strategy<Value = Req> {
    let path = prop_oneof![
        8 => (any::<prop::sample::Index>(), prop::collection::vec(hostile_string(), 3)).prop_map(|(i, params)| {
            let (_, p, _) = &ops()[i.index(ops().len())];
            let mut n = 0;
            p.split('/').map(|seg| if seg.starts_with('{') { n += 1; params[(n - 1) % 3].replace('/', "%2F") } else { seg.to_string() })
                .collect::<Vec<_>>().join("/")
        }),
        1 => prop::collection::vec(hostile_string(), 0..6).prop_map(|s| format!("/{}", s.join("/"))),
        1 => Just("/heart/v1/capabilities/com.acme.pump.set_flow/invoke".to_string()),
    ];
    let method = prop_oneof![
        8 => Just(None),
        2 => prop::sample::select(&["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "get", "", "TRACE"][..]).prop_map(Some),
    ];
    (
        any::<prop::sample::Index>(),
        method,
        path,
        prop::collection::vec((hostile_string(), hostile_string()), 0..3),
        body(),
        random_caller(),
        prop::option::weighted(0.7, hostile_string()),
    )
        .prop_map(|(i, method, path, query, body, caller, key)| {
            // Mostly the operation's own method for its own path.
            let own = ops().iter().find(|(_, p, _)| {
                let a: Vec<&str> = p.split('/').collect();
                let b: Vec<&str> = path.split('/').collect();
                a.len() == b.len() && a.iter().zip(&b).all(|(x, y)| x.starts_with('{') || x == y)
            });
            let method = method
                .map(ToString::to_string)
                .or_else(|| own.map(|o| o.0.clone()))
                .unwrap_or_else(|| ops()[i.index(ops().len())].0.clone());
            Req { method, path, query, body, caller, key }
        })
}

fn pump() -> Value {
    json!({"name": "com.acme.pump.set_flow", "kind": "command", "title": "Set pump flow", "description": "Set the flow target of a pump.",
        "inputSchema": {"type": "object", "required": ["litresPerMin"], "additionalProperties": false,
            "properties": {"litresPerMin": {"type": "integer", "minimum": 0, "maximum": 120}}},
        "risk": "write", "privacy": "internal", "physical": false, "callers": ["human", "ai", "peer", "rule"],
        "native": {"protocol": "modbus-tcp", "target": "unit:9", "request": {"function": 6, "register": 21, "value": "{{arguments.litresPerMin}}"}}})
}

fn tank() -> Value {
    json!({"name": "com.acme.tank.level", "kind": "property", "title": "Tank level", "description": "Water level.",
        "valueSchema": {"type": "number"}, "unit": "cm", "privacy": "internal", "writable": true,
        "native": {"protocol": "modbus-tcp", "target": "unit:8", "request": {"function": 3, "register": 1, "count": 1, "value": "{{value}}"}}})
}

fn new_core(mode: &str) -> Core {
    let mut cfg = Config::example();
    cfg.custom = vec![pump(), tank()];
    cfg.autonomy_max = match mode {
        "observe" => 2,
        "suggest" => 3,
        _ => 5,
    };
    cfg.autonomy_level = 5;
    // Everything allowlisted, so only the input checks stand between a hostile body and the device.
    cfg.allowlist = vec![json!({"target": "com.acme.pump.set_flow", "initiators": ["rule", "ai", "peer"],
        "envelope": {"arguments": {"litresPerMin": {"min": 0, "max": 120}}}})];
    // The modules served from the Core's own data, so hostile requests reach them too.
    let mut modules = cfg.card["modules"].as_array().cloned().unwrap();
    modules.extend(
        ["inventory", "config", "telemetry", "diagnostics", "privacy", "ai", "memory", "evolving"].map(|m| json!(m)),
    );
    cfg.card["modules"] = json!(modules);
    cfg.modules = json!({
        "inventory": {"components": [{"id": "board", "kind": "board"}, {"id": "pump", "kind": "actuator", "parent": "board"}],
            "dependencies": [{"id": "cloud", "kind": "service"}]},
        "config": {"settings": {"setpoint": {"type": "number", "minimum": 10, "maximum": 30, "default": 20},
            "key": {"type": "string", "privacy": "never-share", "default": "secret-value"}}},
        "telemetry": {},
        "diagnostics": {"tests": [{"name": "quick"}, {"name": "cycle", "disruptive": true}]},
        "privacy": {}, "ai": {}, "memory": {}, "evolving": {"suite": "answers"},
    });
    Core::new(cfg, [4; 32], T0).unwrap()
}

/// What the device was asked to do (a write to the pump, or any handler).
fn device_writes(effects: &[Effect]) -> Vec<String> {
    effects
        .iter()
        .filter_map(|e| match e {
            Effect::Native { native } if native["target"] == "unit:9" => {
                Some(format!("pump {}", native["request"]["value"]))
            }
            Effect::Handler { name, .. } => Some(format!("handler {name}")),
            _ => None,
        })
        .collect()
}

fn check_response(r: &heart_core::Response, req: &Req) -> Result<(), TestCaseError> {
    prop_assert!((200..600).contains(&r.status), "status {}", r.status);
    prop_assert_ne!(r.status, 500, "500 for {:?}", req);
    if r.status >= 400 {
        prop_assert_eq!(&r.content_type, "application/problem+json", "a refusal is a problem document: {:?}", req);
        let p: Value =
            serde_json::from_slice(&r.body).map_err(|e| TestCaseError::fail(format!("problem is not JSON: {e}")))?;
        prop_assert_eq!(p["status"].as_u64(), Some(u64::from(r.status)));
        prop_assert!(p["code"].is_string() && p["type"].is_string() && p["title"].is_string());
    } else if !r.body.is_empty() {
        prop_assert!(serde_json::from_slice::<Value>(&r.body).is_ok(), "a success body is not JSON");
    }
    Ok(())
}

proptest! {
    #![proptest_config(config(1024))]

    #[test]
    fn hostile_requests_are_refused_cleanly(req in request(), mode in prop::sample::select(&["observe", "suggest", "act"][..]), times in 1usize..3) {
        let mut core = new_core(mode);
        for _ in 0..times {
            let mut r = Request { method: req.method.clone(), path: req.path.clone(), query: req.query.clone(), body: req.body.bytes(),
                caller: req.caller.clone(), idempotency_key: req.key.clone(), valid_until: None, not_before: None };
            if req.path.contains('?') {
                r.path = req.path.split('?').next().unwrap().to_string();
            }
            let step = core.api(r, T0);
            let mut effects: Vec<Effect> = core.take_effects().into_iter().map(|(_, e)| e).collect();
            match step {
                Step::Done(resp) => {
                    check_response(&resp, &req)?;
                    let found = ops().iter().any(|(m, p, _)| {
                        let a: Vec<&str> = p.split('/').filter(|s| !s.is_empty()).collect();
                        let b: Vec<&str> = req.path.split('/').filter(|s| !s.is_empty()).collect();
                        *m == req.method && a.len() == b.len() && a.iter().zip(&b).all(|(x, y)| x.starts_with('{') || x == y)
                    });
                    // A body that is not JSON is refused wherever it is read.
                    if req.body.malformed() && found && resp.status < 300 {
                        prop_assert!(req.method == "GET" || req.method == "DELETE", "{} {} accepted a malformed body ({})", req.method, req.path, resp.status);
                    }
                }
                Step::Effect { effect, .. } => effects.push(effect),
            }
            // A configuration reaches the host only whole and inside its ranges.
            for e in &effects {
                if let Effect::ApplyConfig { values, .. } = e {
                    let sp = values["setpoint"].as_f64();
                    prop_assert!(sp.is_some_and(|v| (10.0..=30.0).contains(&v)), "bad configuration applied: {}", values);
                    prop_assert_eq!(&values["key"], &json!("secret-value"), "a never-share setting changed: {}", values);
                }
            }
            let writes = device_writes(&effects);
            if !writes.is_empty() {
                // Only a well-formed invoke with an in-range integer reaches the pump.
                prop_assert!(!req.body.malformed(), "a malformed body reached the device: {:?}", writes);
                let Body::Hostile(v) = &req.body else { return Err(TestCaseError::fail(format!("{:?} reached the device", req.body))) };
                let n = v["arguments"]["litresPerMin"].as_u64();
                prop_assert!(n.is_some_and(|n| n <= 120) && v["arguments"].as_object().is_some_and(|a| a.len() == 1),
                    "invalid arguments reached the device: {} -> {:?}", v, writes);
                prop_assert!(mode == "act" || req.caller.kind == Kind::Human, "in {} a {:?} request ran", mode, req.caller.kind);
            }
        }
    }

    #[test]
    fn hostile_proposals_never_run(p in hostile_json(), via_api in any::<bool>()) {
        let mut core = new_core("act");
        core.setting("com.acme.pump.set_flow", &json!({"litresPerMin": 10}), T0);
        let mut proposal = p;
        // Sometimes a nearly valid Proposal with one hostile part.
        if proposal.is_object() && proposal.get("target").is_none() {
            proposal["target"] = json!("com.acme.pump.set_flow");
        }
        if via_api {
            let brain = caller(Some("brain"), Kind::Ai, Level::Internal, &["heart.propose"]);
            let step = core.api(Request::json("POST", "/heart/v1/tending/proposals", &proposal, brain), T0);
            match step {
                Step::Done(r) => {
                    let req = Req { method: "POST".into(), path: "/heart/v1/tending/proposals".into(), query: vec![], body: Body::Hostile(proposal.clone()), caller: Caller::anonymous(), key: None };
                    check_response(&r, &req)?;
                }
                Step::Effect { effect, .. } => {
                    let writes = device_writes(&[effect]);
                    prop_assert!(writes.is_empty() || heart_core::trial::check_proposal(&proposal).is_ok(), "{:?}", writes);
                }
            }
        } else {
            match core.propose(&proposal, T0) {
                Ok(_) => prop_assert!(heart_core::trial::check_proposal(&proposal).is_ok(), "an invalid Proposal was accepted: {}", proposal),
                Err(e) => prop_assert!((400..500).contains(&e.status), "{e:?}"),
            }
        }
        let writes = device_writes(&core.take_effects().into_iter().map(|(_, e)| e).collect::<Vec<_>>());
        if !writes.is_empty() {
            prop_assert!(heart_core::trial::check_proposal(&proposal).is_ok(), "an invalid Proposal reached the device: {:?}", writes);
            prop_assert!(proposal.get("previous").is_none());
        }
    }

    /// Host feed reports and settings: anything a product sends is checked, never a panic.
    #[test]
    fn hostile_host_reports_never_panic(v in hostile_json(), name in hostile_string(), x in any::<f64>()) {
        let mut core = new_core("act");
        let _ = core.host_report(&v, T0);
        core.setting(&name, &v, T0);
        core.vital(&name, x);
        core.set_state(&name);
        core.tick(T0 + 1000);
        let _ = core.consultation(&name, &[name.as_str()], &[name.as_str(), "com.acme.pump.set_flow"], 3600);
        let _ = core.restore(v.to_string().as_bytes());
        let _ = core.take_effects();
    }
}

fn model_core() -> Core {
    let mut cfg = Config::example();
    cfg.custom = vec![pump(), tank()];
    cfg.model = true;
    // A model without the brain switch is promised at most A2 (7.4 rule 2).
    cfg.autonomy_level = 2;
    Core::new(cfg, [4; 32], T0).unwrap()
}

proptest! {
    #![proptest_config(config(512))]

    /// What comes back from the host (a device reply, a model reply) is
    /// untrusted too: any value, or an error, must be handled without a panic.
    #[test]
    fn hostile_effect_results_never_panic(reply in hostile_json(), fail in prop::bool::weighted(0.2), which in 0usize..5) {
        let mut core = model_core();
        let op = operator();
        let mut req = match which {
            0 => Request::json("POST", "/heart/v1/ask", &json!({"question": "How are things?"}), op),
            1 => Request::json("POST", "/heart/v1/serve", &json!({"text": "set the pump to 20 please"}), op).with_key(&fresh_key()),
            2 => Request::json("POST", "/heart/v1/capabilities/com.acme.pump.set_flow/invoke", &json!({"arguments": {"litresPerMin": 20}}), op),
            3 => Request::get("/heart/v1/properties/com.acme.tank.level", op),
            _ => Request::json("PUT", "/heart/v1/properties/com.acme.tank.level", &json!({"value": 3}), op),
        };
        req.idempotency_key = Some("k".into());
        let mut step = core.api(req, T0);
        for _ in 0..4 {
            let Step::Effect { token, .. } = step else { break };
            let result = if fail { Err(reply.to_string()) } else { Ok(reply.clone()) };
            step = core.resume(token, result, T0);
        }
        if let Step::Done(r) = &step {
            prop_assert_ne!(r.status, 500);
            if r.status >= 400 {
                prop_assert_eq!(&r.content_type, "application/problem+json");
            }
        }
        core.tick(T0 + 1000);
        let _ = core.take_effects();
    }
}

/// Found by `hostile_requests_are_refused_cleanly` (20,000-case pass): a PUT
/// of a custom definition or a Playbook whose body is a JSON array, string,
/// number or boolean panicked the Core (`value["name"] = …` on a non-object).
#[test]
fn regression_a_put_body_that_is_not_an_object_is_refused_not_a_panic() {
    for path in ["/heart/v1/custom/com.acme.x.y", "/heart/v1/tending/rules/r1"] {
        for body in [json!([1]), json!("x"), json!(3), json!(true)] {
            let mut core = new_core("act");
            let Step::Done(r) = core.api(Request::json("PUT", path, &body, operator()), T0) else { panic!() };
            assert_eq!(r.status, 400, "{path} {body}");
        }
    }
}

/// Found while fixing the above: a model reply that is not a JSON object
/// panicked `POST /ask`; and a negative reported cost refunded the budget.
#[test]
fn regression_a_model_reply_that_is_not_an_object_is_not_a_panic() {
    let mut core = model_core();
    let Step::Effect { token, .. } =
        core.api(Request::json("POST", "/heart/v1/ask", &json!({"question": "status?"}), operator()), T0)
    else {
        panic!("ask consults the model")
    };
    let Step::Done(r) = core.resume(token, Ok(json!([1, 2])), T0) else { panic!() };
    assert!(r.status < 500);
    let mut core = model_core();
    let Step::Effect { token, .. } =
        core.api(Request::json("POST", "/heart/v1/ask", &json!({"question": "status?"}), operator()), T0)
    else {
        panic!()
    };
    let _ = core.resume(token, Ok(json!({"text": "ok", "usage": {"costUsd": -1000}})), T0);
    let Step::Done(p) = core.api(Request::get("/heart/v1/pulse", operator()), T0) else { panic!() };
    assert!(p.json()["data"]["ai"]["costUsdToday"].as_f64().unwrap() >= 0.0);
}

/// A fresh Idempotency-Key: `/serve` and firing need one (HC 4.4.3(3)).
fn fresh_key() -> String {
    static N: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    format!("fresh-key-{:08}", N.fetch_add(1, std::sync::atomic::Ordering::Relaxed))
}
