//! Property tests: lifecycle requests (API Standard 13.2 rule 3, D29) and
//! cancelling running work (D30).
//!
//! Random operations, options, wake sources, callers and autonomy modes. The
//! risk is the highest matching rule, and adding any option never lowers it;
//! unknown fields are always refused; what reaches the host is exactly the
//! checked request, so a graceful restart is never sent as a forced one; no
//! caller other than a person starts a lifecycle operation without a person's
//! approval; and a cancel never turns finished work into anything else.
mod common;

use common::*;
use heart_core::gate::Risk;
use heart_core::lifecycle::{self, OPERATIONS, WAKE_SOURCES};
use heart_core::{Config, Core, Effect, Kind, Level, Request, Step};
use proptest::prelude::*;
use serde_json::{json, Map, Value};

const T0: u64 = 1_794_000_000_000;

fn rank(r: Risk) -> u8 {
    match r {
        Risk::Read => 0,
        Risk::Write => 1,
        Risk::Destructive => 2,
        Risk::Hazardous => 3,
    }
}

fn card(wake: &[&str]) -> Value {
    json!({"lifecycle": {"operations": OPERATIONS, "wakeSources": wake}, "limits": {"maxMaintenanceSec": 86400}})
}

fn option() -> impl Strategy<Value = (String, Value)> {
    prop_oneof![
        prop::sample::select(&["graceful", "force"][..]).prop_map(|m| ("mode".to_string(), json!(m))),
        prop::sample::select(&["system", "heart", "component:pump-1"][..])
            .prop_map(|t| ("target".to_string(), json!(t))),
        (1u64..3600).prop_map(|n| ("timeoutSec".to_string(), json!(n))),
        (0u64..3600).prop_map(|n| ("drainSec".to_string(), json!(n))),
        prop::sample::select(&["light", "deep", "hibernate"][..]).prop_map(|d| ("depth".to_string(), json!(d))),
        (1u64..86400).prop_map(|n| ("durationSec".to_string(), json!(n))),
        Just(("reason".to_string(), json!("routine"))),
    ]
}

fn wake() -> impl Strategy<Value = Vec<&'static str>> {
    prop::sample::subsequence(WAKE_SOURCES.to_vec(), 0..=3)
}

fn core(mode: &str, wake: &[&str]) -> Core {
    let mut cfg = Config::example();
    let mut modules: Vec<Value> = cfg.card["modules"].as_array().cloned().unwrap_or_default();
    modules.push(json!("lifecycle"));
    cfg.card["modules"] = json!(modules);
    cfg.card["lifecycle"] = json!({"operations": OPERATIONS, "wakeSources": wake});
    cfg.autonomy_max = match mode {
        "observe" => 2,
        "suggest" => 3,
        _ => 5,
    };
    Core::new(cfg, [5; 32], T0).unwrap()
}

proptest! {
    #![proptest_config(config(2048))]

    /// Adding an option to a valid request never lowers its risk, and the
    /// fixed rules always hold.
    #[test]
    fn options_only_raise_the_risk(op in prop::sample::select(OPERATIONS), opts in prop::collection::vec(option(), 0..4),
                                   extra in option(), wake in wake()) {
        let card = card(&wake);
        let mut body = Map::new();
        for (k, v) in opts { body.insert(k, v); }
        let base = Value::Object(body.clone());
        // Adding, not replacing: an option already given keeps its value.
        prop_assume!(!body.contains_key(&extra.0));
        body.insert(extra.0.clone(), extra.1.clone());
        let more = Value::Object(body);
        if lifecycle::check(op, &base, &card).is_ok() && lifecycle::check(op, &more, &card).is_ok() {
            prop_assert!(rank(lifecycle::risk(op, &more, &card)) >= rank(lifecycle::risk(op, &base, &card)));
        }
        let r = lifecycle::risk(op, &more, &card);
        if more.get("mode") == Some(&json!("force")) { prop_assert_eq!(r, Risk::Destructive); }
        if matches!(op, "power-cycle" | "maintenance-on" | "reset-config" | "reset-network" | "clear-data" | "factory-reset" | "decommission") {
            prop_assert_eq!(r, Risk::Destructive);
        }
        if op == "shutdown" && wake.iter().all(|w| *w == "none" || *w == "local") {
            prop_assert_eq!(r, Risk::Destructive);
        }
        prop_assert!(rank(r) >= 1, "no lifecycle operation is a read");
    }

    /// Any field the schema does not name is refused.
    #[test]
    fn unknown_fields_are_refused(op in prop::sample::select(OPERATIONS), key in "[a-zA-Z]{1,12}") {
        prop_assume!(!["operation", "mode", "target", "timeoutSec", "drainSec", "delaySec", "depth", "wakeAt", "durationSec", "reason"].contains(&key.as_str()));
        let body = json!({key: true});
        let e = lifecycle::check(op, &body, &card(&["timer"])).unwrap_err();
        prop_assert_eq!(e.0, 400);
    }

    /// Through the Core: what reaches the host is the request as sent, a
    /// graceful restart is never sent as forced, and only a person starts
    /// anything without approval.
    #[test]
    fn the_host_gets_exactly_the_checked_request(op in prop::sample::select(OPERATIONS), opts in prop::collection::vec(option(), 0..4),
                                                 kind in prop::sample::select(&[Kind::Human, Kind::Ai, Kind::Peer, Kind::Rule][..]),
                                                 mode in prop::sample::select(&["observe", "suggest", "act"][..]), wake in wake()) {
        let mut c = core(mode, &wake);
        let mut body = Map::new();
        for (k, v) in opts { body.insert(k, v); }
        let body = Value::Object(body);
        let who = caller(Some("someone"), kind, Level::Private, &["heart.operate", "heart.read"]);
        let step = c.api(Request::json("POST", &format!("/heart/v1/lifecycle/{op}"), &body, who).with_key("prop-key-1"), T0);
        match step {
            Step::Effect { effect: Effect::Lifecycle { operation, request, .. }, .. } => {
                prop_assert_eq!(operation.as_str(), op);
                prop_assert_eq!(&request, &body);
                if body.get("mode") != Some(&json!("force")) {
                    prop_assert_ne!(request.get("mode"), Some(&json!("force")));
                }
                prop_assert_eq!(kind, Kind::Human, "only a person's request runs at once");
                prop_assert_eq!(lifecycle::risk(op, &body, &c_card(&wake)), Risk::Write, "destructive needs proof first");
            }
            Step::Effect { effect, .. } => prop_assert!(false, "unexpected effect {:?}", effect),
            Step::Done(r) => {
                prop_assert!(r.status < 500, "{} {}", r.status, String::from_utf8_lossy(&r.body));
                if r.status == 202 {
                    prop_assert_eq!(&r.json()["data"]["status"], "awaiting-approval");
                }
            }
        }
    }

    /// A cancel, at any moment, never changes an Action that has ended, and a
    /// running Action ends cancelled only if the host stopped at a safe point.
    #[test]
    fn cancel_never_rewrites_the_past(stop_at_safe_point in any::<bool>(), cancel_after in any::<bool>(), drain in 0u64..120) {
        let mut c = core("act", &["timer"]);
        let me = caller(Some("op"), Kind::Human, Level::Private, &["heart.operate", "heart.read", "heart.approve"]);
        let Step::Effect { token, effect: Effect::Lifecycle { action, .. } } =
            c.api(Request::json("POST", "/heart/v1/lifecycle/drain", &json!({"drainSec": drain}), me.clone()).with_key("prop-key-2"), T0) else {
            return Err(TestCaseError::fail("a drain runs"));
        };
        let decide = |c: &mut Core| c.api(Request::json("POST", &format!("/heart/v1/actions/{action}/decision"),
            &json!({"decision": "cancel"}), me.clone()), T0);
        if !cancel_after { let _ = decide(&mut c); }
        let answer = if stop_at_safe_point { json!({"cancelled": true}) } else { json!({}) };
        let _ = c.resume(token, Ok(answer), T0 + 1);
        let status = |c: &mut Core| match c.api(Request::get(&format!("/heart/v1/actions/{action}"), me.clone()), T0) {
            Step::Done(r) => r.json()["data"]["status"].as_str().unwrap_or("").to_string(),
            _ => String::new(),
        };
        let ended = status(&mut c);
        if cancel_after {
            prop_assert_eq!(ended.as_str(), "succeeded");
            let _ = decide(&mut c);
            prop_assert_eq!(status(&mut c), "succeeded", "a cancel after the end changes nothing");
        } else if stop_at_safe_point {
            prop_assert_eq!(ended.as_str(), "cancelled");
        } else {
            prop_assert_eq!(ended.as_str(), "succeeded", "work that finished before a safe point succeeded");
        }
    }
}

fn c_card(wake: &[&str]) -> Value {
    card(wake)
}
