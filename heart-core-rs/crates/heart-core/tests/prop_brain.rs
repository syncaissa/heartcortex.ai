//! Property tests: the brain switch in the Core (API Standard 7.4, Core
//! Standard 7.8), with the Lease / Cut / Lift protocol.
//!
//! Random orders of renewals, leases, clock steps, answers and cuts, with
//! some messages blocked. Whatever happens: no brain answer is used after
//! the lease it was given under has ended or been dropped (Brainless in
//! time); an answer that is unsigned, signed with another key, or for a
//! request the Core did not send is never used; and no cut ever raises
//! anything: the uses only shrink, a brainless Core stays brainless (no lift
//! is sent here), and a stopped one stays stopped (Lower only).
//!
//! Cases: `PROPTEST_CASES` or `HEART_PROP_CASES` (default 96).
mod common;

use common::cc::*;
use heart_core::{Config, Core, Kind, Level, Request, Step};
use proptest::prelude::*;
use serde_json::{json, Value};

const RAMP: &str = "com.example.aircon.set_ramp_rate";
const DEV: &str = "device:org.example.demo";

fn core(cc: &Cc) -> Core {
    let mut cfg = Config::example();
    cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain"]);
    cfg.card["brain"] = cc.card_brain(false, &["all"]);
    cfg.custom = vec![json!({"name": RAMP, "kind": "command", "title": "Ramp", "description": "Ramp rate.",
        "inputSchema": {"type": "object", "required": ["ramp_rate"], "additionalProperties": false,
            "properties": {"ramp_rate": {"type": "number", "minimum": 0.5, "maximum": 5}}},
        "risk": "write", "privacy": "internal", "physical": false, "callers": ["human", "ai", "rule"],
        "native": {"protocol": "modbus-tcp", "target": "unit:3", "request": {"function": 6, "register": 40100, "value": "{{arguments.ramp_rate}}"}}})];
    cfg.card["limits"] = json!({"brainRefusalsPerHour": 1000});
    cfg.model = true;
    cfg.autonomy_level = 5;
    let mut c = Core::new(cfg, [3; 32], T0).unwrap();
    c.setting(RAMP, &json!({"ramp_rate": 2.0}), T0);
    c
}

#[derive(Clone, Debug)]
enum Answer {
    Good,
    Unsigned,
    OtherKey,
    LeaseKey,
    OtherRequest,
    OldLease,
}

#[derive(Clone, Debug)]
enum Event {
    Lease { len_sec: u64, uses: Vec<&'static str>, blocked: bool },
    Wait(u64),
    Propose(Answer),
    Cut { kind: &'static str, use_: &'static str, valid: bool, blocked: bool },
}

fn event() -> impl Strategy<Value = Event> {
    let uses = prop::sample::subsequence(vec!["explain", "propose", "plan", "chat"], 1..=4);
    prop_oneof![
        (1u64..400, uses, prop::bool::weighted(0.3)).prop_map(|(len_sec, uses, blocked)| Event::Lease {
            len_sec,
            uses,
            blocked
        }),
        (0u64..200).prop_map(Event::Wait),
        prop_oneof![
            3 => Just(Answer::Good),
            1 => Just(Answer::Unsigned),
            1 => Just(Answer::OtherKey),
            1 => Just(Answer::LeaseKey),
            1 => Just(Answer::OtherRequest),
            1 => Just(Answer::OldLease),
        ]
        .prop_map(Event::Propose),
        (
            prop::sample::select(vec!["brain-off", "revoke-use", "revoke-model", "autonomy-stop"]),
            prop::sample::select(vec!["explain", "propose", "plan", "chat"]),
            prop::bool::weighted(0.7),
            prop::bool::weighted(0.3),
        )
            .prop_map(|(kind, use_, valid, blocked)| Event::Cut { kind, use_, valid, blocked }),
    ]
}

fn reader() -> heart_core::Caller {
    heart_core::Caller {
        principal: Some("owner".to_string()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: vec!["heart.read".to_string()],
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

fn uses_now(c: &mut Core, now: u64) -> Vec<String> {
    let Step::Done(r) = c.api(Request::get("/heart/v1/brain", reader()), now) else { panic!() };
    let d = r.json()["data"].clone();
    if d["state"] == "brainless" {
        return Vec::new();
    }
    d["lease"]["uses"].as_array().unwrap().iter().map(|u| u.as_str().unwrap().to_string()).collect()
}

fn proposal(n: u64) -> Value {
    json!({"id": format!("7a2b3c4d-5e6f-4a7b-8c9d-{n:012x}"), "target": RAMP, "arguments": {"ramp_rate": 1.6},
        "expect": [{"signal": "room.temperature", "feature": "overshoot", "op": "<", "value": 5, "withinSec": 3600}],
        "undoIf": {"any": [{"signal": "room.temperature", "feature": "overshoot", "op": ">", "value": 15}]},
        "basis": "Gentler.", "brain": {"tier": "cloud", "model": "example/large"}})
}

proptest! {
    #![proptest_config(common::config(96))]

    /// Brainless in time, and only good answers are used.
    /// Rules: Part6-6.2.2
    #[test]
    fn no_answer_is_used_after_its_lease_or_without_a_good_signature(events in prop::collection::vec(event(), 1..40)) {
        let cc = Cc::default();
        let mut c = core(&cc);
        let mut now = T0;
        let mut n = 0u64;
        // The model: the live lease (id, until, uses), the lease it replaced,
        // and the cuts in force (they stay: no lift is sent here).
        let mut live: Option<(String, u64, Vec<String>)> = None;
        let mut prev: Option<(String, u64)> = None;
        let mut old_leases: Vec<String> = Vec::new();
        let mut cut_all = false;
        let mut cut_uses: Vec<String> = Vec::new();
        for e in events {
            n += 1;
            match e {
                Event::Lease { len_sec, uses, blocked } => {
                    let renewal = c.brain_renewal();
                    if blocked { continue; } // the reply never arrived
                    let id = uid(1, n);
                    let body = cc.lease(&renewal, &id, now, len_sec, &uses, json!({}));
                    if c.brain_lease(&body, now).is_ok() {
                        if let Some((old, until, _)) = live.take() {
                            old_leases.push(old.clone());
                            prev = if now < until { Some((old, until)) } else { None };
                        }
                        let allowed: Vec<String> = uses.iter().map(ToString::to_string).filter(|u| !cut_uses.contains(u)).collect();
                        live = if cut_all { None } else { Some((id, now + len_sec.min(300) * SEC, allowed)) };
                    }
                }
                Event::Wait(sec) => {
                    now += sec * SEC;
                    c.tick(now);
                }
                Event::Propose(kind) => {
                    let consultation = c.consultation("hvac.overshoot", &["room.temperature"], &[RAMP], 600);
                    let p = proposal(n);
                    let current = live.as_ref().map(|l| l.0.clone()).unwrap_or_default();
                    let answer = match kind {
                        Answer::Good => cc.answer_for(&cc.answer, &p, &current, &consultation, now),
                        Answer::Unsigned => p.clone(),
                        Answer::OtherKey => cc.answer_for(&key(99), &p, &current, &consultation, now),
                        Answer::LeaseKey => cc.answer_for(&cc.lease, &p, &current, &consultation, now),
                        Answer::OtherRequest => cc.answer_for(&cc.answer, &p, &current, &json!({"n": n}), now),
                        Answer::OldLease => cc.answer_for(&cc.answer, &p, old_leases.last().map_or("00000000-0000-4000-8000-000000000000", String::as_str), &consultation, now),
                    };
                    let used = c.propose(&answer, now).is_ok();
                    if used {
                        let in_flight = matches!(kind, Answer::OldLease)
                            && prev.as_ref().is_some_and(|(id, until)| old_leases.last() == Some(id) && now < *until);
                        prop_assert!(matches!(kind, Answer::Good) || in_flight, "a bad answer was used: {kind:?}");
                        let (_, until, uses) = live.clone().expect("an answer was used with no lease");
                        prop_assert!(now < until, "an answer was used after the lease ended");
                        prop_assert!(uses.iter().any(|u| u == "propose"), "used for a use the lease lacks or that is cut");
                    }
                    for (token, _) in c.take_effects() { let _ = c.resume(token, Ok(json!({})), now); }
                }
                Event::Cut { kind, use_, valid, blocked } => {
                    if blocked { continue; }
                    let k = if valid { cc.cut.clone() } else { key(99) };
                    let w = cc.cut_by(&k, &uid(2, n), kind, DEV, now, json!({"use": use_, "model": model()}));
                    if c.brain_signal(&w, now).is_ok() {
                        prop_assert!(valid, "a cut by an unpinned key was obeyed");
                        match kind {
                            "brain-off" | "revoke-model" => { cut_all = true; live = None; prev = None; }
                            "revoke-use" => {
                                cut_uses.push(use_.to_string());
                                if let Some(l) = live.as_mut() { l.2.retain(|u| u != use_); if l.2.is_empty() { live = None; prev = None; } }
                            }
                            _ => {}
                        }
                    }
                }
            }
            if let Some((_, until, _)) = &live {
                if now >= *until { live = None; prev = None; }
            }
            if cut_all {
                prop_assert_eq!(c.brain_state(), "brainless", "a cut stays until its own lift");
            }
        }
    }

    /// Lower only: no cut, valid or not, in any order, raises anything.
    /// Rules: Part6-6.2.2, Part6-6.2.3, Part6-6.2.13
    #[test]
    fn no_cut_raises_anything(cuts in prop::collection::vec((
            prop::sample::select(vec!["brain-off", "revoke-use", "revoke-model", "autonomy-stop", "brain-on", "add-use", "raise"]),
            prop::sample::select(vec!["explain", "propose", "plan", "chat"]),
            prop::sample::select(vec![DEV, "all", "use:chat", "owner:acme", "device:org.example.other"]),
            prop::bool::ANY, 0u64..400, prop::bool::weighted(0.2)), 1..30)) {
        let cc = Cc::default();
        let mut c = core(&cc);
        let r = c.brain_renewal();
        c.brain_lease(&cc.lease(&r, &uid(1, 1), T0, 300, &["explain", "propose"], json!({})), T0).unwrap();
        let mut now = T0;
        let mut before = uses_now(&mut c, now);
        let mut stopped = false;
        for (i, (kind, use_, scope, valid, age, renew)) in cuts.into_iter().enumerate() {
            let k = if valid { cc.cut.clone() } else { key(99) };
            let w = cc.cut_by(&k, &uid(2, i as u64), kind, scope, now.saturating_sub(age * SEC), json!({"use": use_, "model": model()}));
            let _ = c.brain_signal(&w, now);
            now += SEC;
            if renew {
                // A fresh lease never brings back what a cut took.
                let r = c.brain_renewal();
                let _ = c.brain_lease(&cc.lease(&r, &uid(1, 100 + i as u64), now, 300, &["explain", "propose"], json!({})), now);
            }
            let after = uses_now(&mut c, now);
            prop_assert!(after.iter().all(|u| before.contains(u)), "a cut or a lease after it added a use: {before:?} -> {after:?}");
            let Step::Done(r) = c.api(Request::get("/heart/v1/tending/autonomy", reader()), now) else { panic!() };
            let mode = r.json()["data"]["mode"].as_str().unwrap_or("").to_string();
            if stopped { prop_assert_eq!(mode.as_str(), "observe", "a cut left observe"); }
            stopped |= mode == "observe";
            before = after;
        }
    }
}

/// Found by an earlier version of the first property: two leases in a row,
/// then an answer under the first.
#[test]
fn regression_two_leases_then_an_answer_under_the_first() {
    let cc = Cc::default();
    let mut c = core(&cc);
    for n in 1..=2 {
        let r = c.brain_renewal();
        c.brain_lease(&cc.lease(&r, &uid(1, n), T0, 1, &["propose"], json!({})), T0).unwrap();
    }
    let consultation = c.consultation("hvac.overshoot", &["room.temperature"], &[RAMP], 600);
    let answer = cc.answer_for(&cc.answer, &proposal(3), &uid(1, 1), &consultation, T0);
    let _ = c.propose(&answer, T0);
}
