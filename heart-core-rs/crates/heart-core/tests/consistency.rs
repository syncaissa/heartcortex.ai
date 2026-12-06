//! Rules that hold across operations: the Action operations follow the
//! Actions, and lists page newest first (API Standard 2, 5.5).
use heart_core::{Caller, Config, Core, Kind, Level, Request, Step};
use serde_json::json;

const T0: u64 = 1_780_000_000_000;

fn operator() -> Caller {
    Caller {
        principal: Some("op".to_string()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: ["heart.read", "heart.tend", "heart.approve"].iter().map(ToString::to_string).collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

fn done(step: Step) -> heart_core::Response {
    match step {
        Step::Done(r) => r,
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
    }
}

fn with_card(level: &str, modules: &[&str]) -> Core {
    let mut cfg = Config::example();
    cfg.card["featureSet"] = json!(level);
    cfg.card["modules"] = json!(modules);
    Core::new(cfg, [4; 32], T0).unwrap()
}

#[test]
fn the_action_operations_follow_the_actions() {
    let actions = |c: &mut Core| done(c.api(Request::get("/heart/v1/actions", operator()), T0)).status;
    assert_eq!(actions(&mut with_card("basic", &[])), 501, "a Basic system that changes nothing has no Actions");
    assert_eq!(actions(&mut with_card("basic", &["properties"])), 200, "a module that writes can create Actions");
    assert_eq!(actions(&mut with_card("connected", &[])), 200, "every Connected system can");
    let mut c = with_card("basic", &[]);
    let r = done(c.api(
        Request::json(
            "POST",
            "/heart/v1/actions/00000000-0000-4000-8000-000000000001/decision",
            &json!({"decision": "deny"}),
            operator(),
        ),
        T0,
    ));
    assert_eq!(r.status, 501);
}

#[test]
fn alerts_page_newest_first_without_skipping_or_repeating() {
    let mut c = with_card("connected", &[]);
    for i in 0..5u64 {
        let body = json!({"code": format!("sensors.test-{i}"), "severity": "warning", "summary": "x"});
        let r = done(c.api(
            Request::json("POST", "/heart/v1/arrhythmias", &body, operator()).with_key(&format!("report-{i}-key")),
            T0 + i * 1000,
        ));
        assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    }
    let mut seen: Vec<String> = Vec::new();
    let mut cursor: Option<String> = None;
    loop {
        let mut req = Request::get("/heart/v1/arrhythmias", operator());
        req.query = vec![("limit".to_string(), "2".to_string())];
        if let Some(c) = &cursor {
            req.query.push(("cursor".to_string(), c.clone()));
        }
        let page = done(c.api(req, T0 + 10_000)).json();
        for m in page["items"].as_array().unwrap() {
            seen.push(m["data"]["code"].as_str().unwrap().to_string());
        }
        match page["nextCursor"].as_str() {
            Some(n) => cursor = Some(n.to_string()),
            None => break,
        }
        // An alert raised between pages never makes a page repeat one.
        if seen.len() == 2 {
            let body = json!({"code": "sensors.test-new", "severity": "warning", "summary": "x"});
            done(c.api(
                Request::json("POST", "/heart/v1/arrhythmias", &body, operator()).with_key("report-new-key"),
                T0 + 9000,
            ));
        }
    }
    let want: Vec<String> = (0..5).rev().map(|i| format!("sensors.test-{i}")).collect();
    assert_eq!(seen, want, "newest first, each once");
    let mut bad = Request::get("/heart/v1/arrhythmias", operator());
    bad.query = vec![("cursor".to_string(), "nonsense".to_string())];
    assert_eq!(done(c.api(bad, T0)).status, 400);
}
