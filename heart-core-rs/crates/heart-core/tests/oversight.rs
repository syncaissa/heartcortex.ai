//! Measuring human oversight (HEART AI Judgement and People 1.1, Section
//! 12; HC 19.12). Part 9: P6-JUDGE-OVERSIGHT, P6-JUDGE-OVERSIGHT-PRIVACY.
use heart_core::{Caller, Config, Core, Effect, Kind, Level, Request, Response, Step};
use serde_json::{json, Value};

const T0: u64 = 1_794_000_000_000;
const SEC: u64 = 1000;
const DAY: u64 = 86_400 * SEC;
const WRITE: &str = "com.acme.pump.set_flow";
const DESTROY: &str = "com.acme.pump.flush";

fn who(name: &str, kind: Kind, clearance: Level) -> Caller {
    Caller {
        principal: Some(name.to_string()),
        kind,
        clearance,
        scopes: ["heart.read", "heart.invoke", "heart.approve", "heart.ask"].iter().map(ToString::to_string).collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

fn command(name: &str, risk: &str) -> Value {
    json!({"name": name, "kind": "command", "title": name, "description": "A command.",
        "inputSchema": {"type": "object", "additionalProperties": false, "properties": {"n": {"type": "integer"}}},
        "risk": risk, "privacy": "internal", "physical": false, "callers": ["human", "ai"],
        "native": {"protocol": "modbus-tcp", "target": "unit:3", "request": {"function": 6, "register": 1, "value": 1}}})
}

fn core() -> Core {
    core_with(4, false)
}

fn core_with(level: u8, model: bool) -> Core {
    let mut cfg = Config::example();
    cfg.custom = vec![command(WRITE, "write"), command(DESTROY, "destructive")];
    cfg.autonomy_level = level;
    cfg.model = model;
    Core::new(cfg, [6; 32], T0).unwrap()
}

fn drive(c: &mut Core, mut step: Step, now: u64) -> Response {
    loop {
        match step {
            Step::Done(r) => return r,
            Step::Effect { token, .. } => step = c.resume(token, Ok(json!({"ok": true})), now),
        }
    }
}

static N: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

/// An AI asks; the Action waits.
fn waiting(c: &mut Core, cap: &str, now: u64) -> Value {
    waiting_as(c, cap, Kind::Ai, now)
}

fn waiting_as(c: &mut Core, cap: &str, kind: Kind, now: u64) -> Value {
    let k = format!("ov-{}", N.fetch_add(1, std::sync::atomic::Ordering::Relaxed));
    let req = Request::json(
        "POST",
        &format!("/heart/v1/capabilities/{cap}/invoke"),
        &json!({"arguments": {"n": 1}}),
        who("owner", kind, Level::Internal),
    )
    .with_key(&k);
    let step = c.api(req, now);
    let r = drive(c, step, now);
    assert_eq!(r.status, 202, "{}", r.json());
    r.json()["data"].clone()
}

fn decide(c: &mut Core, a: &Value, by: &str, decision: &str, now: u64) -> Value {
    let mut p = who(by, Kind::Human, Level::Private);
    p.presence = a["digest"].as_str().map(ToString::to_string);
    let id = a["id"].as_str().unwrap();
    let step = c.api(
        Request::json("POST", &format!("/heart/v1/actions/{id}/decision"), &json!({"decision": decision}), p),
        now,
    );
    let r = drive(c, step, now);
    assert!(r.status < 300, "{}", r.json());
    let step = c.api(Request::get(&format!("/heart/v1/actions/{id}"), who("viewer", Kind::Human, Level::Private)), now);
    drive(c, step, now).json()["data"].clone()
}

fn alerts(c: &mut Core, now: u64) -> Vec<Value> {
    let step = c.api(Request::get("/heart/v1/arrhythmias", who("viewer", Kind::Human, Level::Private)), now);
    let r = drive(c, step, now).json();
    r["items"]
        .as_array()
        .unwrap()
        .iter()
        .map(|m| m["data"].clone())
        .filter(|a| a["code"] == "ai.oversight-weak")
        .collect()
}

/// P6-JUDGE-OVERSIGHT (HC 19.12(1), (1)(a), (1)(b), (2), (3), (3)(a)):
/// `decisionMs` and `fast` against 5 s (`write`) and 15 s (`destructive`);
/// the daily summary per approver and presence method; the signals `fast`
/// and `approve-all`; and a later approval works exactly as before.
#[test]
fn p6_judge_oversight_decision_times_summary_and_signals() {
    let mut c = core();
    let cases = [(WRITE, 2, true), (WRITE, 20, false), (DESTROY, 10, true), (DESTROY, 30, false)];
    for (cap, after, fast) in cases {
        let a = waiting(&mut c, cap, T0);
        let d = decide(&mut c, &a, "alice", "approve", T0 + after * SEC);
        assert_eq!(d["decision"]["decisionMs"], after * SEC, "{d}");
        assert_eq!(d["decision"]["fast"], fast, "{cap} after {after} s");
    }
    // A denial and a cancel are recorded, never fast.
    let a = waiting(&mut c, WRITE, T0);
    let d = decide(&mut c, &a, "bob", "deny", T0 + SEC);
    assert_eq!(d["decision"]["fast"], false);
    // Two more fast approvals by alice make five in 7 days: one `fast` alert.
    assert!(alerts(&mut c, T0 + 40 * SEC).is_empty());
    for i in 0..3 {
        let a = waiting(&mut c, WRITE, T0 + 40 * SEC);
        decide(&mut c, &a, "alice", "approve", T0 + 41 * SEC + i);
    }
    let raised = alerts(&mut c, T0 + 50 * SEC);
    assert_eq!(raised.len(), 1, "{raised:?}");
    // carol approves 20 AI Actions over 7 days and denies none.
    for i in 0..20u64 {
        let at = T0 + i * 7 * 3600 * SEC;
        let a = waiting(&mut c, WRITE, at);
        decide(&mut c, &a, "carol", "approve", at + 60 * SEC);
    }
    let now = T0 + 6 * DAY;
    let raised = alerts(&mut c, now);
    assert_eq!(raised.len(), 2, "fast and approve-all: {raised:?}");
    // A day after the first decision: the summary, per approver and presence method.
    c.tick(T0 + 7 * DAY);
    let step = c.api(Request::get("/heart/v1/rhythm", who("viewer", Kind::Human, Level::Private)), T0 + 7 * DAY);
    let page = drive(&mut c, step, T0 + 7 * DAY).json();
    let summary: Vec<Value> = page["items"]
        .as_array()
        .unwrap()
        .iter()
        .map(|m| m["data"].clone())
        .filter(|d| d["name"] == "tending.oversight.summary")
        .collect();
    assert_eq!(summary.len(), 1, "{page}");
    let rows = summary[0]["attributes"]["month"]["approvers"].as_array().unwrap().clone();
    let alice = rows.iter().find(|r| r["approver"] == "alice").unwrap();
    assert_eq!(alice["approve"], 7);
    assert_eq!(alice["fast"], 5);
    assert_eq!(alice["presenceMethod"], "webauthn");
    assert_eq!(
        (alice["decisionMsMedian"].as_u64(), alice["decisionMsP10"].as_u64()),
        (Some(2000), Some(1000)),
        "{alice}"
    );
    let bob = rows.iter().find(|r| r["approver"] == "bob").unwrap();
    assert_eq!((bob["deny"].as_u64(), bob["aiOverridden"].as_u64()), (Some(1), Some(1)));
    // The signal changes nothing: the next approval works as before.
    let a = waiting(&mut c, WRITE, T0 + 7 * DAY);
    let d = decide(&mut c, &a, "alice", "approve", T0 + 7 * DAY + SEC);
    assert_eq!(d["status"], "succeeded", "{d}");
}

/// P6-JUDGE-OVERSIGHT-PRIVACY (HC 19.12(2)(a)-(c)): `decisionMs`, `fast` and
/// the summary only at `private`; approvers by principal ID; nothing of it
/// in a request to a model.
#[test]
fn p6_judge_oversight_privacy_figures_are_private_and_never_reach_a_model() {
    // A2 with a model: a person's destructive request waits for another person.
    let mut c = core_with(2, true);
    let a = waiting_as(&mut c, DESTROY, Kind::Human, T0);
    decide(&mut c, &a, "alice", "approve", T0 + SEC);
    c.tick(T0 + DAY + SEC);
    let id = a["id"].as_str().unwrap();
    for clearance in [Level::Internal, Level::Private] {
        let step =
            c.api(Request::get(&format!("/heart/v1/actions/{id}"), who("v", Kind::Human, clearance)), T0 + DAY + SEC);
        let d = drive(&mut c, step, T0 + DAY + SEC).json()["data"]["decision"].clone();
        assert_eq!(d.get("decisionMs").is_some(), clearance == Level::Private, "{clearance:?} {d}");
        assert_eq!(d.get("fast").is_some(), clearance == Level::Private);
        let step = c.api(Request::get("/heart/v1/rhythm", who("v", Kind::Human, clearance)), T0 + DAY + SEC);
        let page = drive(&mut c, step, T0 + DAY + SEC).json();
        let seen = page.to_string().contains("tending.oversight.summary");
        assert_eq!(seen, clearance == Level::Private, "{clearance:?}");
    }
    // A question to the model: no oversight event, figure or alert in it.
    let mut asker = who("alice", Kind::Human, Level::Private);
    asker.scopes.push("heart.ask".to_string());
    let step = c
        .api(Request::json("POST", "/heart/v1/ask", &json!({"question": "What happened?"}), asker), T0 + DAY + 2 * SEC);
    match step {
        Step::Effect { effect: Effect::Consult { request }, .. } => {
            let text = request.to_string();
            assert!(!text.contains("oversight") && !text.contains("decisionMs"), "{text}");
        }
        other => panic!("expected a model request, got {other:?}"),
    }
}
