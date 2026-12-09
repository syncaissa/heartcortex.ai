//! The brain switch in the Core: Lease, Cut and Lift (API Standard 7.4
//! rules 1 to 22), against the fake Command Center of `common::cc`.
mod common;

use common::cc::*;
use heart_core::switch::{self, CutSet, Facts, LiftCheck, Pins};
use heart_core::{Caller, Config, Core, Effect, Kind, Level, Request, Step};
use serde_json::{json, Value};

const RAMP: &str = "com.example.aircon.set_ramp_rate";

fn person() -> Caller {
    Caller {
        principal: Some("owner".to_string()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: ["heart.read", "heart.ask", "heart.approve", "heart.tend", "heart.admin", "heart.invoke"]
            .iter()
            .map(ToString::to_string)
            .collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

fn second_person() -> Caller {
    Caller { principal: Some("partner".to_string()), ..person() }
}

fn agent() -> Caller {
    Caller { kind: Kind::Ai, principal: Some("agent".to_string()), ..person() }
}

fn ramp(physical: bool) -> Value {
    json!({"name": RAMP, "kind": "command", "title": "Target temperature ramp rate",
        "description": "How fast the air conditioner moves towards its target temperature.",
        "inputSchema": {"type": "object", "required": ["ramp_rate"], "additionalProperties": false,
            "properties": {"ramp_rate": {"type": "number", "minimum": 0.5, "maximum": 5}}},
        "risk": "write", "privacy": "internal", "physical": physical, "callers": ["human", "ai", "rule"],
        "native": {"protocol": "modbus-tcp", "target": "unit:3",
            "request": {"function": 6, "register": 40100, "value": "{{arguments.ramp_rate}}"}}})
}

/// A Core with the brain module pinned to `cc`. `brain_extra` is merged into
/// `card.brain`.
fn core_full(cc: &Cc, physical: bool, rooted: bool, scopes: &[&str], brain_extra: Value) -> Core {
    core_built(cc, physical, rooted, scopes, brain_extra, 0)
}

/// As `core_full`, with the firmware built at `built_ms`.
fn core_built(cc: &Cc, physical: bool, rooted: bool, scopes: &[&str], brain_extra: Value, built_ms: u64) -> Core {
    let mut cfg = Config::example();
    cfg.firmware_built_ms = built_ms;
    cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain"]);
    cfg.card["labels"] = json!({"fleet": FLEET});
    cfg.card["profiles"] = json!(["greenhouse"]);
    let mut brain = cc.card_brain(rooted, scopes);
    merge(&mut brain, brain_extra);
    cfg.card["brain"] = brain;
    cfg.custom = vec![ramp(physical)];
    cfg.allowlist = vec![json!({"target": RAMP, "initiators": ["ai"],
        "envelope": {"arguments": {"ramp_rate": {"min": 1.0, "max": 3.0, "maxStep": 1.0}}}})];
    cfg.model = true;
    cfg.autonomy_level = 5;
    let mut c = Core::new(cfg, [3; 32], T0).unwrap();
    c.setting(RAMP, &json!({"ramp_rate": 2.0}), T0);
    c
}

fn core_with(cc: &Cc, physical: bool, offline_cap: u64) -> Core {
    let extra = if offline_cap > 0 { json!({"offline": {"maxSec": offline_cap}}) } else { json!({}) };
    core_full(cc, physical, false, &["all"], extra)
}

fn core(cc: &Cc) -> Core {
    core_with(cc, false, 0)
}

fn rooted(cc: &Cc) -> Core {
    core_full(cc, false, true, &["all"], json!({}))
}

/// Renews and takes the lease the Command Center signs for that renewal.
fn lease_at(c: &mut Core, cc: &Cc, n: u64, now: u64, sec: u64, uses: &[&str]) -> Result<(), String> {
    let r = c.brain_renewal();
    c.brain_lease(&cc.lease(&r, &uid(1, n), now, sec, uses, json!({})), now)
}

fn leased(c: &mut Core, cc: &Cc, now: u64, sec: u64, uses: &[&str]) {
    lease_at(c, cc, now / SEC, now, sec, uses).unwrap();
}

fn get(c: &mut Core, path: &str, now: u64) -> Value {
    match c.api(Request::get(path, person()), now) {
        Step::Done(r) => r.json(),
        Step::Effect { .. } => panic!("reading needs no effect"),
    }
}

fn brain_at(c: &mut Core, now: u64) -> Value {
    get(c, "/heart/v1/brain", now)["data"].clone()
}

fn brain(c: &mut Core) -> Value {
    brain_at(c, T0)
}

fn cut_ids(c: &mut Core) -> Vec<String> {
    brain(c)["cuts"].as_array().unwrap().iter().map(|x| x["id"].as_str().unwrap().to_string()).collect()
}

fn lease_id(c: &mut Core) -> String {
    brain(c)["lease"]["id"].as_str().unwrap().to_string()
}

fn post(c: &mut Core, path: &str, body: &Value, caller: Caller, now: u64) -> heart_core::Response {
    static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    let key = format!("test-key-{:08}", NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed));
    match c.api(Request::json("POST", path, body, caller).with_key(&key), now) {
        Step::Done(r) => r,
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
    }
}

fn proposal(id: &str, rate: f64) -> Value {
    json!({"id": id, "target": RAMP, "arguments": {"ramp_rate": rate},
        "expect": [{"signal": "room.temperature", "feature": "overshoot", "op": "<", "value": 5, "withinSec": 3600}],
        "undoIf": {"any": [{"signal": "room.temperature", "feature": "overshoot", "op": ">", "value": 15}]},
        "basis": "A gentler ramp overshoots less when it is hot outside.", "brain": {"tier": "cloud", "model": "example/large"}})
}

fn good_proposal(c: &mut Core, cc: &Cc, id: &str, rate: f64) -> Value {
    let consultation = c.consultation("hvac.overshoot", &["room.temperature"], &[RAMP], 600);
    let lease = lease_id(c);
    cc.answer_for(&cc.answer, &proposal(id, rate), &lease, &consultation, T0)
}

const P1: &str = "7a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c51";
const P2: &str = "7a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c52";
const DEV: &str = "device:org.example.demo";

// ================================================================ leases

#[test]
fn without_a_lease_the_system_is_brainless_and_says_why() {
    let cc = Cc::default();
    let mut c = core(&cc);
    let b = brain(&mut c);
    assert_eq!(b["state"], "brainless");
    assert_eq!(b["why"], "no-lease");
    assert_eq!(b["restoreNeedsOwner"], false, "no physical capability: no owner needed by default");
    let pulse = get(&mut c, "/heart/v1/pulse", T0)["data"].clone();
    assert_eq!(pulse["autonomy"]["limitedBy"], "brain-cut");
    assert_eq!(c.propose(&proposal(P1, 1.6), T0).unwrap_err().status, 409);
}

#[test]
fn a_renewal_carries_a_fresh_nonce_the_cut_epoch_and_every_cut() {
    let cc = Cc::default();
    let mut c = core(&cc);
    let a = c.brain_renewal();
    let b = c.brain_renewal();
    assert_eq!(a["type"], "renewal");
    assert_eq!(a["system"], SYS);
    assert_eq!(a["nonce"].as_str().unwrap().len(), 22, "16 random bytes, base64url");
    assert_ne!(a["nonce"], b["nonce"], "a new nonce for every renewal");
    assert_eq!(a["cutEpoch"], 0);
    assert_eq!(a["class"], "KS-0", "the kill switch class it states, KS-0 without a Warden");
    c.brain_signal(&cc.cut(&uid(2, 1), T0), T0).unwrap();
    let r = c.brain_renewal();
    assert_eq!(r["cutEpoch"], 1);
    assert_eq!(
        r["cuts"],
        json!([{"id": uid(2, 1), "by": "command-center", "scope": DEV, "kind": "brain-off", "epoch": 0, "key": public(&cc.cut)}])
    );
}

/// Rules: API-7.4.21, Part6-6.2.6
#[test]
fn a_checked_lease_gives_the_brain_back_and_ends_on_time_even_with_every_message_blocked() {
    let cc = Cc::default();
    let mut c = core(&cc);
    leased(&mut c, &cc, T0, 60, &["explain", "propose"]);
    let b = brain(&mut c);
    assert_eq!(b["state"], "leased");
    assert_eq!(b["lease"]["uses"], json!(["explain", "propose"]));
    c.tick(T0 + 59 * SEC);
    assert_eq!(brain_at(&mut c, T0 + 59 * SEC)["state"], "leased");
    c.tick(T0 + 60 * SEC);
    let b = brain_at(&mut c, T0 + 60 * SEC);
    assert_eq!((b["state"].as_str(), b["why"].as_str()), (Some("brainless"), Some("lease-expired")));
    assert!(get(&mut c, "/heart/v1/arrhythmias", T0 + 60 * SEC).to_string().contains("ai.lease-expired"));
}

#[test]
fn leases_that_cannot_be_checked_are_treated_as_absent() {
    let cc = Cc::default();
    let mut c = core(&cc);
    let r = c.brain_renewal();
    let refused = |c: &mut Core, body: Value| c.brain_lease(&body, T0).unwrap_err();
    // Signed with another key, or with another of the Command Center's keys.
    let forged = cc.lease_raw(&key(99), r["nonce"].as_str().unwrap(), 0, &uid(1, 1), T0, 60, &["explain"], json!({}));
    assert!(refused(&mut c, forged).contains("pinned"));
    let wrong_job = cc.lease_raw(&cc.cut, r["nonce"].as_str().unwrap(), 0, &uid(1, 2), T0, 60, &["explain"], json!({}));
    assert!(refused(&mut c, wrong_job).contains("pinned"));
    let other_system = cc.lease(&r, &uid(1, 3), T0, 60, &["explain"], json!({"system": "org.example.other"}));
    assert!(refused(&mut c, other_system).contains("another system"));
    let backwards = cc.lease(&r, &uid(1, 4), T0, 300, &["explain"], json!({"expiresAt": rfc(T0)}));
    assert!(refused(&mut c, backwards).contains("ends before it starts"));
    let dance = cc.lease(&r, &uid(1, 5), T0, 60, &["dance"], json!({}));
    assert!(refused(&mut c, dance).contains("uses"));
    let twice = cc.lease(&r, &uid(1, 9), T0, 60, &["explain", "explain"], json!({}));
    assert!(refused(&mut c, twice).contains("use"));
    let local = cc.lease(
        &r,
        &uid(1, 6),
        T0,
        60,
        &["explain"],
        json!({"models": [{"id": "robot/small", "version": "3", "local": true}]}),
    );
    assert!(refused(&mut c, local).contains("configuration"), "robot/small is not a configured model");
    let untyped = cc.lease(&r, &uid(1, 7), T0, 60, &["explain"], json!({"type": null}));
    assert!(refused(&mut c, untyped).contains("missing members"));
    assert_eq!(brain(&mut c)["state"], "brainless", "a refused lease changes nothing");
    // A long lease is cut to card.brain.maxLeaseSec (default 300).
    c.brain_lease(&cc.lease(&r, &uid(1, 8), T0, 86_400, &["explain"], json!({})), T0).unwrap();
    c.tick(T0 + 300 * SEC);
    assert_eq!(brain_at(&mut c, T0 + 300 * SEC)["state"], "brainless");
}

/// Each nonce is used once and is good for 600 s on the lease clock.
#[test]
fn a_lease_answers_one_current_renewal_once() {
    let cc = Cc::default();
    let mut c = core(&cc);
    let r = c.brain_renewal();
    let l = cc.lease(&r, &uid(1, 1), T0, 60, &["explain"], json!({}));
    c.brain_lease(&l, T0).unwrap();
    // The same lease again, or another lease on the same nonce: refused.
    assert!(c.brain_lease(&l, T0 + SEC).unwrap_err().contains("nonce"));
    let again = cc.lease(&r, &uid(1, 2), T0 + SEC, 60, &["explain"], json!({}));
    assert!(c.brain_lease(&again, T0 + SEC).unwrap_err().contains("nonce"));
    // A nonce the system never sent, or none at all (pre-signed leases).
    let made_up =
        cc.lease_raw(&cc.lease, "AAAAAAAAAAAAAAAAAAAAAA", 0, &uid(1, 3), T0 + SEC, 60, &["explain"], json!({}));
    assert!(c.brain_lease(&made_up, T0 + SEC).unwrap_err().contains("nonce"));
    let none = cc.lease_raw(&cc.lease, "", 0, &uid(1, 4), T0 + SEC, 60, &["explain"], json!({}));
    assert!(c.brain_lease(&none, T0 + SEC).unwrap_err().contains("nonce"));
    // 600 s is the limit.
    let r = c.brain_renewal();
    let fresh = cc.lease(&r, &uid(1, 5), T0 + 600 * SEC, 60, &["explain"], json!({}));
    c.tick(T0 + 600 * SEC);
    c.brain_lease(&fresh, T0 + 600 * SEC).unwrap();
    let r = c.brain_renewal();
    let stale = cc.lease(&r, &uid(1, 6), T0 + 1201 * SEC, 60, &["explain"], json!({}));
    c.tick(T0 + 1201 * SEC);
    assert!(c.brain_lease(&stale, T0 + 1201 * SEC).unwrap_err().contains("nonce"));
}

/// A lease dated more than 5 minutes ahead of a synced clock is refused,
/// and does not lock out honest leases afterwards.
#[test]
fn a_future_dated_lease_is_refused() {
    let cc = Cc::default();
    let mut c = core(&cc);
    let r = c.brain_renewal();
    let future = cc.lease(&r, &uid(1, 1), T0 + 301 * SEC, 300, &["explain"], json!({}));
    assert!(c.brain_lease(&future, T0).unwrap_err().contains("future"));
    let year = cc.lease(&r, &uid(1, 2), T0 + YEAR, 300, &["explain"], json!({}));
    assert!(c.brain_lease(&year, T0).unwrap_err().contains("future"));
    let near = cc.lease(&r, &uid(1, 3), T0 + 299 * SEC, 300, &["explain"], json!({}));
    c.brain_lease(&near, T0).unwrap();
    leased(&mut c, &cc, T0 + SEC, 300, &["explain"]);
    assert_eq!(brain(&mut c)["state"], "leased");
}

/// The lease runs on the monotonic clock: a wall clock that jumps
/// back or forward never lengthens it.
#[test]
fn wall_clock_jumps_never_lengthen_a_lease() {
    let cc = Cc::default();
    // Without a monotonic source: the wall clock's forward steps count.
    let mut c = core(&cc);
    leased(&mut c, &cc, T0, 60, &["explain"]);
    c.tick(T0 - YEAR);
    assert_eq!(c.brain_state(), "leased", "a wall clock that goes back does not end it early either");
    c.tick(T0 + 61 * SEC);
    assert_eq!(c.brain_state(), "brainless");
    // With the host's monotonic clock: the wall clock does not count at all.
    let mut c = core(&cc);
    c.brain_clock(5_000);
    leased(&mut c, &cc, T0, 60, &["explain"]);
    c.tick(T0 - YEAR);
    c.tick(T0 + YEAR);
    c.brain_clock(64_000);
    c.tick(T0 + YEAR);
    assert_eq!(c.brain_state(), "leased", "59 s on the monotonic clock");
    c.brain_clock(65_000);
    c.tick(T0 + YEAR);
    assert_eq!(c.brain_state(), "brainless", "60 s on the monotonic clock, whatever the wall says");
}

/// Cut-epoch fencing. A lease signed before a cut names the old epoch
/// and is refused, even after the cut is lifted.
/// Rules: Part6-6.2.2
#[test]
fn a_lease_signed_before_a_cut_is_refused() {
    let cc = Cc::default();
    let mut c = core(&cc);
    let before = c.brain_renewal();
    let in_flight = cc.lease(&before, &uid(1, 1), T0, 300, &["explain"], json!({}));
    c.brain_signal(&cc.cut_by(&cc.cut, &uid(2, 1), "revoke-use", DEV, T0, json!({"use": "chat"})), T0).unwrap();
    assert!(c.brain_lease(&in_flight, T0).unwrap_err().contains("epoch"));
    // A fresh renewal names the new epoch; its lease is taken.
    leased(&mut c, &cc, T0 + SEC, 300, &["explain", "chat"]);
    assert_eq!(brain(&mut c)["lease"]["uses"], json!(["explain"]), "a revoke-use stays after the next lease");
}

/// Revocations are cuts in the saved cut set: the next lease does not
/// bring the model or use back.
/// Rules: Part6-6.2.2
#[test]
fn a_revoked_model_or_use_stays_revoked_across_leases_and_restarts() {
    let cc = Cc::default();
    let mut c = core(&cc);
    c.brain_signal(&cc.cut_by(&cc.cut, &uid(2, 1), "revoke-use", DEV, T0, json!({"use": "propose"})), T0).unwrap();
    leased(&mut c, &cc, T0, 300, &["explain", "propose"]);
    assert_eq!(brain(&mut c)["lease"]["uses"], json!(["explain"]));
    // The owner's: without a root it lasts, as the system's own do.
    c.brain_signal(&cc.cut_by(&cc.owner, &uid(2, 2), "revoke-model", DEV, T0, json!({"model": model()})), T0).unwrap();
    assert_eq!(c.brain_state(), "brainless", "every model of the lease is cut");
    let saved = c.snapshot();
    let mut again = core(&cc);
    again.restore(&saved).unwrap();
    assert_eq!(cut_ids(&mut again), vec![uid(2, 1), uid(2, 2)]);
    leased(&mut again, &cc, T0 + SEC, 300, &["explain", "propose"]);
    assert_eq!(again.brain_state(), "brainless", "a lease naming only cut models gives no brain");
}

// ================================================================ answers

/// Rules: API-7.4.12
#[test]
fn only_answers_signed_with_the_answer_key_for_this_request_under_this_lease_are_used() {
    let cc = Cc::default();
    let mut c = core(&cc);
    leased(&mut c, &cc, T0, 300, &["explain", "propose"]);
    let lease = lease_id(&mut c);
    let consultation = c.consultation("hvac.overshoot", &["room.temperature"], &[RAMP], 600);
    let p = proposal(P1, 1.6);
    for (i, answer) in [p.clone(), cc.answer_for(&cc.lease, &p, &lease, &consultation, T0)].iter().enumerate() {
        let err = c.propose(answer, T0).unwrap_err();
        assert_eq!(err.status, 403, "case {i}: {}", err.detail);
    }
    assert_eq!(brain(&mut c)["rejectedAnswers"], 2);
    let mut tampered = cc.answer_for(&cc.answer, &p, &lease, &consultation, T0);
    tampered["arguments"]["ramp_rate"] = json!(2.9);
    assert_eq!(c.propose(&tampered, T0).unwrap_err().status, 403);
    let b = brain(&mut c);
    assert_eq!(
        (b["state"].as_str(), b["why"].as_str()),
        (Some("brainless"), Some("self-cut")),
        "three rejections cut the brain"
    );
}

#[test]
fn answers_for_another_request_another_lease_or_model_are_rejected() {
    let cc = Cc::default();
    for case in 0..3 {
        let mut c = core(&cc);
        leased(&mut c, &cc, T0, 300, &["propose"]);
        let lease = lease_id(&mut c);
        let consultation = c.consultation("hvac.overshoot", &["room.temperature"], &[RAMP], 600);
        let p = proposal(P1, 1.6);
        let answer = match case {
            0 => cc.answer_for(&cc.answer, &p, &lease, &json!({"another": "request"}), T0),
            1 => cc.answer_for(&cc.answer, &p, &uid(1, 99), &consultation, T0),
            _ => {
                let mut a = cc.answer_for(&cc.answer, &p, &lease, &consultation, T0);
                a["signed"]["model"] = json!({"id": "example/large", "version": "1999"});
                a
            }
        };
        assert_eq!(c.propose(&answer, T0).unwrap_err().status, 403, "case {case}");
    }
}

#[test]
fn a_signed_proposal_is_used_once_and_for_its_own_consultation_only() {
    let cc = Cc::default();
    let mut c = core(&cc);
    leased(&mut c, &cc, T0, 300, &["propose"]);
    let good = good_proposal(&mut c, &cc, P1, 1.6);
    c.propose(&good, T0).expect("a signed Proposal for this Consultation is accepted");
    let mut again = good.clone();
    again["id"] = json!(P2);
    assert_eq!(c.propose(&again, T0).unwrap_err().status, 403);
}

#[test]
fn an_explanation_uses_a_signed_answer_and_falls_back_to_rules_otherwise() {
    let cc = Cc::default();
    let mut c = core(&cc);
    leased(&mut c, &cc, T0, 300, &["explain"]);
    let ask = |c: &mut Core| {
        c.api(Request::json("POST", "/heart/v1/ask", &json!({"question": "Why is it warm?"}), person()), T0)
    };
    let Step::Effect { token, effect: Effect::Consult { request } } = ask(&mut c) else {
        panic!("expected a consultation")
    };
    let lease = lease_id(&mut c);
    let answer = json!({"id": "33333333-3333-4333-8333-333333333333", "status": "completed", "text": "It is a hot day.",
        "model": {"reasoning": "cloud", "provider": "example", "model": "example/large"}, "usage": {"inputTokens": 1, "outputTokens": 1}});
    let good = cc.answer_for(&cc.answer, &answer, &lease, &request, T0);
    let Step::Done(r) = c.resume(token, Ok(good), T0) else { panic!() };
    assert!(String::from_utf8_lossy(&r.body).contains("hot day"));
    let Step::Effect { token, .. } = ask(&mut c) else { panic!() };
    let Step::Done(r) = c.resume(token, Ok(answer), T0) else { panic!() };
    assert!(!String::from_utf8_lossy(&r.body).contains("hot day"));
    assert_eq!(brain(&mut c)["rejectedAnswers"], 1);
}

#[test]
fn an_answer_in_flight_during_a_renewal_still_counts() {
    let cc = Cc::default();
    let mut c = core(&cc);
    leased(&mut c, &cc, T0, 300, &["propose"]);
    let consultation = c.consultation("hvac.overshoot", &["room.temperature"], &[RAMP], 600);
    let old = lease_id(&mut c);
    lease_at(&mut c, &cc, 77, T0, 300, &["propose"]).unwrap();
    assert_ne!(lease_id(&mut c), old);
    let answer = cc.answer_for(&cc.answer, &proposal(P1, 1.6), &old, &consultation, T0);
    c.propose(&answer, T0 + SEC).expect("signed under the lease the renewal replaced, which has not ended");
}

/// A local model's answer counts only with the runtime key's signature
/// over this request, released under this lease.
#[test]
fn a_local_answer_needs_the_runtime_signature() {
    use ed25519_dalek::SigningKey;
    let cc = Cc::default();
    let mut c = core_full(&cc, false, false, &["all"], json!({"models": [model(), {"id": "robot/small"}]}));
    let local = json!({"id": "robot/small", "version": "3", "local": true, "sha256": "ab".repeat(32)});
    let r = c.brain_renewal();
    let l = cc.lease(
        &r,
        &uid(1, 1),
        T0,
        300,
        &["explain"],
        json!({"models": [local], "countersign": {"explain": "lease"}}),
    );
    c.brain_lease(&l, T0).unwrap();
    assert!(c.brain_model_loadable("robot/small", "3", &"ab".repeat(32)));
    assert!(!c.brain_model_loadable("robot/small", "3", &"cd".repeat(32)), "a file with another hash is not loaded");
    let runtime = SigningKey::from_bytes(&c.brain_runtime_key().expect("released while the lease holds"));
    let ask = |c: &mut Core| {
        c.api(Request::json("POST", "/heart/v1/ask", &json!({"question": "Why is it warm?"}), person()), T0)
    };
    let text = json!({"id": "33333333-3333-4333-8333-333333333333", "status": "completed", "text": "Local says hi.",
        "model": {"reasoning": "local", "model": "robot/small"}, "usage": {"inputTokens": 1, "outputTokens": 1}});
    let sign_local = |k: &SigningKey, request: &Value| {
        let body = json!({"type": "answer", "system": SYS, "lease": uid(1, 1), "requestDigest": digest(request),
            "answerDigest": digest(&text), "model": {"id": "robot/small", "version": "3", "local": true, "sha256": "ab".repeat(32)}, "at": rfc(T0)});
        let mut out = text.clone();
        let mut s = body.clone();
        s["by"] = json!("runtime");
        s["signature"] = json!(sign_as(k, "answer", &body));
        out["signed"] = s;
        out
    };
    // Signed by the runtime key: used.
    let Step::Effect { token, effect: Effect::Consult { request } } = ask(&mut c) else { panic!() };
    let good = sign_local(&runtime, &request);
    let Step::Done(r) = c.resume(token, Ok(good.clone()), T0) else { panic!() };
    assert!(String::from_utf8_lossy(&r.body).contains("Local says hi"));
    // Replayed for another request: rejected.
    let Step::Effect { token, .. } = ask(&mut c) else { panic!() };
    let Step::Done(r) = c.resume(token, Ok(good), T0) else { panic!() };
    assert!(!String::from_utf8_lossy(&r.body).contains("Local says hi"));
    assert_eq!(brain(&mut c)["rejectedAnswers"], 1);
    // Claims to be the local model, signed by another key: rejected.
    let mut d = core_full(&cc, false, false, &["all"], json!({"models": [model(), {"id": "robot/small"}]}));
    let r = d.brain_renewal();
    let l = cc.lease(&r, &uid(1, 1), T0, 300, &["explain"], json!({"models": [{"id": "robot/small", "version": "3", "local": true, "sha256": "ab".repeat(32)}], "countersign": {"explain": "lease"}}));
    d.brain_lease(&l, T0).unwrap();
    let Step::Effect { token, effect: Effect::Consult { request } } = ask(&mut d) else { panic!() };
    let Step::Done(r) = d.resume(token, Ok(sign_local(&key(98), &request)), T0) else { panic!() };
    assert!(!String::from_utf8_lossy(&r.body).contains("Local says hi"));
    assert_eq!(brain(&mut d)["rejectedAnswers"], 1);
}

// ================================================================ brainless

/// Rules: Part6-6.2.1, W-7.4
#[test]
fn brainless_cancels_waiting_ai_work_and_undoes_a_brain_trial_but_people_carry_on() {
    let cc = Cc::default();
    let mut c = core_with(&cc, true, 0);
    leased(&mut c, &cc, T0, 60, &["propose"]);
    let good = good_proposal(&mut c, &cc, P1, 1.6);
    let action = c.propose(&good, T0).unwrap();
    assert_eq!(get(&mut c, &format!("/heart/v1/actions/{action}"), T0)["data"]["status"], "awaiting-approval");
    c.tick(T0 + 61 * SEC);
    assert_eq!(get(&mut c, &format!("/heart/v1/actions/{action}"), T0 + 61 * SEC)["data"]["status"], "cancelled");
    let trial = c.trial_of_action(&action).unwrap();
    assert_eq!(c.trial(&trial, Level::Private).unwrap()["data"]["state"], "stopped");
    let mut me = person();
    me.presence = Some("any".to_string());
    let mut req = Request::json(
        "POST",
        &format!("/heart/v1/capabilities/{RAMP}/invoke"),
        &json!({"arguments": {"ramp_rate": 1.5}}),
        me,
    );
    req.idempotency_key = Some("k1".to_string());
    if let Step::Done(ref x) = c.api(req, T0 + 61 * SEC) {
        assert!(x.status < 400, "a person's command is refused: {} {}", x.status, String::from_utf8_lossy(&x.body));
    }
}

/// Rules: W-7.4
#[test]
fn a_running_brain_trial_is_undone_when_the_brain_is_cut() {
    let cc = Cc::default();
    let mut c = core(&cc);
    leased(&mut c, &cc, T0, 60, &["propose"]);
    let good = good_proposal(&mut c, &cc, P1, 1.6);
    let action = c.propose(&good, T0).unwrap();
    for (token, _e) in c.take_effects() {
        let _ = c.resume(token, Ok(json!({})), T0);
    }
    let trial = c.trial_of_action(&action).unwrap();
    assert_eq!(c.trial(&trial, Level::Private).unwrap()["data"]["state"], "running");
    c.brain_signal(&cc.cut(&uid(2, 1), T0), T0 + SEC).unwrap();
    let mut undo = Vec::new();
    for (token, e) in c.take_effects() {
        if let Effect::Native { native } = &e {
            undo.push(native["request"]["value"].clone());
        }
        let _ = c.resume(token, Ok(json!({})), T0 + SEC);
    }
    assert_eq!(undo, vec![json!(2.0)], "the undo restores the value from before the Trial");
    assert_eq!(c.trial(&trial, Level::Private).unwrap()["data"]["state"], "stopped");
}

/// Rules: API-7.4.12, Part6-6.2.11
#[test]
fn the_self_cut_follows_too_many_refused_proposals_and_is_a_cut_in_the_set() {
    let cc = Cc::default();
    let mut c = core(&cc);
    leased(&mut c, &cc, T0, 3000, &["propose"]);
    for i in 0..10u8 {
        let good = good_proposal(&mut c, &cc, &format!("7a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c{i:02}"), 9.0);
        assert_eq!(c.propose(&good, T0).unwrap_err().status, 422);
    }
    let b = brain(&mut c);
    assert_eq!((b["state"].as_str(), b["why"].as_str()), (Some("brainless"), Some("self-cut")));
    assert_eq!(b["cuts"][0]["by"], "self");
    assert_eq!(b["cutEpoch"], 1);
    assert_eq!(c.brain_renewal()["cuts"][0]["by"], "self", "the Command Center hears of it at the next renewal");
}

// ================================================================ cuts

/// Rules: API-7.4.9.5, API-7.4.21, Part6-6.2.3, Part6-6.2.13
#[test]
fn cuts_only_lower_risk_and_are_checked() {
    let cc = Cc::default();
    let mut c = core(&cc);
    leased(&mut c, &cc, T0, 300, &["explain", "propose"]);
    let path = "/heart/v1/brain/signal";
    let nobody = Caller { principal: None, scopes: Vec::new(), clearance: Level::Public, ..person() };
    let r = post(&mut c, path, &cc.cut_by(&key(99), &uid(2, 1), "brain-off", DEV, T0, json!({})), nobody.clone(), T0);
    assert_eq!((r.status, r.json()["code"].clone()), (403, json!("signature-invalid")));
    let other = cc.cut_by(&cc.cut, &uid(2, 2), "brain-off", "device:org.example.other", T0, json!({}));
    assert_eq!(post(&mut c, path, &other, nobody.clone(), T0).status, 403);
    let other_system = cc.cut_by(&cc.cut, &uid(2, 3), "brain-off", DEV, T0, json!({"system": "org.example.other"}));
    assert_eq!(post(&mut c, path, &other_system, nobody.clone(), T0).status, 403);
    let no_scope = cc.cut_by(&cc.cut, &uid(2, 4), "brain-off", DEV, T0, json!({"scope": null}));
    assert_eq!(post(&mut c, path, &no_scope, nobody.clone(), T0).status, 400);
    let bad_kind = cc.cut_by(&cc.cut, &uid(2, 5), "brain-on", DEV, T0, json!({}));
    assert_eq!(post(&mut c, path, &bad_kind, nobody.clone(), T0).status, 400);
    assert_eq!(brain(&mut c)["state"], "leased", "nothing changed so far");
    // revoke-use removes one use; the rest stays.
    let ru = cc.cut_by(&cc.cut, &uid(2, 6), "revoke-use", DEV, T0, json!({"use": "propose"}));
    let r = post(&mut c, path, &ru, nobody.clone(), T0);
    assert_eq!(r.status, 200);
    assert!(r.json()["data"].get("lease").is_none(), "an anonymous caller sees only the state");
    assert_eq!(brain(&mut c)["lease"]["uses"], json!(["explain"]));
    // Rules 9.4 and 15: the same cut again from the same signer changes nothing
    // and answers `{"duplicate": true}`.
    let r = post(&mut c, path, &ru, nobody.clone(), T0);
    assert_eq!((r.status, r.content_type.as_str(), r.json()), (200, "application/json", json!({"duplicate": true})));
    assert_eq!(brain(&mut c)["lease"]["uses"], json!(["explain"]));
    assert_eq!(c.propose(&proposal(P1, 1.6), T0).unwrap_err().status, 409);
    // The same cut again changes nothing, and the epoch counts it once.
    assert_eq!(post(&mut c, path, &ru, nobody.clone(), T0).status, 200);
    assert_eq!(brain(&mut c)["cutEpoch"], 1);
    // autonomy-stop is the stop button.
    let stop = cc.cut_by(&cc.cut, &uid(2, 7), "autonomy-stop", DEV, T0, json!({}));
    assert_eq!(post(&mut c, path, &stop, nobody.clone(), T0).status, 200);
    assert_eq!(get(&mut c, "/heart/v1/tending/autonomy", T0)["data"]["mode"], "observe");
    // brain-off cuts at once (the owner's: without a root the Command
    // Center has one cut per 30 days, its revoke-use above).
    let off = cc.cut_by(&cc.owner, &uid(2, 8), "brain-off", DEV, T0, json!({"reason": "test"}));
    let r = post(&mut c, path, &off, nobody, T0);
    assert_eq!(r.json()["data"]["state"], "brainless");
    assert_eq!(brain(&mut c)["why"], "brain-off");
}

/// A cut is applied whatever its `at` says and whatever the clock says:
/// unset, a year slow, a year fast.
#[test]
fn cuts_apply_with_the_clock_unset_a_year_slow_or_a_year_fast() {
    let cc = Cc::default();
    for (n, now) in [(1u64, 1_000u64), (2, T0 - YEAR), (3, T0 + YEAR)] {
        let mut c = core(&cc);
        c.brain_clock(0);
        leased(&mut c, &cc, T0, 300, &["explain"]);
        c.brain_signal(&cc.cut(&uid(2, n), T0), now).unwrap_or_else(|e| panic!("clock {now}: {e:?}"));
        assert_eq!(c.brain_state(), "brainless", "clock {now}");
        // A broadcast, dated now, offered until tomorrow.
        let b = cc.cut_by(
            &cc.authority,
            &uid(3, n),
            "brain-off",
            "all",
            T0,
            json!({"broadcast": {"notAfter": rfc(T0 + DAY)}}),
        );
        let applied = c.brain_signal(&b, now);
        if now == T0 + YEAR {
            assert_eq!(applied.unwrap_err().0, 403, "a synced clock past notAfter ends a broadcast's offer");
        } else {
            applied.unwrap_or_else(|e| panic!("clock {now}: {e:?}"));
        }
    }
    // A clock that is not set never ends an offer.
    let mut c = core(&cc);
    let b = cc.cut_by(
        &cc.authority,
        &uid(3, 9),
        "brain-off",
        "all",
        T0 - 2 * DAY,
        json!({"broadcast": {"notAfter": rfc(T0 - DAY)}}),
    );
    assert_eq!(c.brain_signal(&b, T0).unwrap_err().0, 403);
    c.brain_signal(&b, 1_000).unwrap();
}

/// The wall clock is synchronised only when a trusted source set it since
/// start and it reads at or after the firmware's build time (rule 17).
/// Unsynchronised, a broadcast's offer does not end at `notAfter`, and every
/// message says `hearttimesynced: false`.
#[test]
fn a_clock_before_the_firmware_build_time_is_not_synchronised() {
    let cc = Cc::default();
    let offer = |n: u64| {
        cc.cut_by(
            &cc.authority,
            &uid(3, n),
            "brain-off",
            "all",
            T0 - 2 * DAY,
            json!({"broadcast": {"notAfter": rfc(T0 - DAY)}}),
        )
    };
    let synced = |c: &mut Core, now: u64| {
        let r = c.api(Request::get("/heart/v1/pulse", Caller::anonymous()), now);
        let Step::Done(r) = r else { panic!() };
        r.json().get("hearttimesynced").is_none()
    };
    // Built before T0: at T0 the clock is synchronised, and the offer has ended.
    let mut c = core_built(&cc, false, false, &["all"], json!({}), T0 - YEAR);
    assert!(synced(&mut c, T0));
    assert_eq!(c.brain_signal(&offer(1), T0).unwrap_err().0, 403, "a synchronised clock past notAfter ends the offer");
    // Built after T0: a clock that reads T0 is earlier than the build, so
    // not synchronised, even when the host says a source set it.
    let mut c = core_built(&cc, false, false, &["all"], json!({}), T0 + DAY);
    c.host_report(&json!({"platform": {"clock": {"synced": true, "source": "ntp"}}}), T0).unwrap();
    assert!(!synced(&mut c, T0));
    c.brain_signal(&offer(2), T0).expect("an unsynchronised clock never ends an offer");
    // At or after the build time, and with the host's word, it is.
    let mut c = core_built(&cc, false, false, &["all"], json!({}), T0 + DAY);
    c.host_report(&json!({"platform": {"clock": {"synced": true, "source": "ntp"}}}), T0 + DAY).unwrap();
    assert!(synced(&mut c, T0 + DAY));
    assert_eq!(c.brain_signal(&offer(3), T0 + DAY).unwrap_err().0, 403);
    // After the build time, but no trusted source set it: not synchronised.
    c.host_report(&json!({"platform": {"clock": {"synced": false}}}), T0 + DAY).unwrap();
    assert!(!synced(&mut c, T0 + DAY));
    c.brain_signal(&offer(4), T0 + DAY).expect("the host says no source set it");
}

/// Authority comes from the signer's scopes and the system's facts.
#[test]
fn a_scoped_key_cannot_cut_another_device_or_fleet() {
    let cc = Cc::default();
    let mut c = core_full(&cc, false, false, &[&format!("fleet:{FLEET}")], json!({}));
    let refused = |c: &mut Core, scope: &str, extra: Value, n: u64| {
        let w = cc.cut_by(&cc.authority, &uid(2, n), "brain-off", scope, T0, extra);
        c.brain_signal(&w, T0).unwrap_err().0
    };
    assert_eq!(refused(&mut c, "device:org.example.other", json!({}), 1), 403);
    assert_eq!(refused(&mut c, "fleet:another", json!({}), 2), 403);
    assert_eq!(refused(&mut c, "all", json!({}), 3), 403);
    assert_eq!(refused(&mut c, "device", json!({}), 5), 400, "the scope grammar is strict");
    assert_eq!(refused(&mut c, &format!("fleet:{FLEET}"), json!({"system": "org.example.other"}), 6), 403);
    assert_eq!(c.brain_state(), "brainless");
    assert!(cut_ids(&mut c).is_empty());
    // Its own fleet, on a system of that fleet: obeyed.
    // A broad cut from anyone but the owner reaches a system at the step
    // its bucket falls in (rule 9.8): this ID's bucket is below 100.
    let staged = cc.cut_by(&cc.authority, &uid(2, 7), "brain-off", &format!("fleet:{FLEET}"), T0, json!({}));
    if switch::bucket(&cc.authority.verifying_key().to_bytes(), &uid(2, 7), SYS) >= 100 {
        assert_eq!(
            c.brain_signal_applied(&staged, T0),
            Ok(switch::Applied::Staged),
            "step 1 does not reach this system"
        );
    }
    let reach = reaching(&cc.authority, 2, 7000);
    c.brain_signal(&cc.cut_by(&cc.authority, &reach, "brain-off", &format!("fleet:{FLEET}"), T0, json!({})), T0)
        .unwrap();
    assert_eq!(cut_ids(&mut c), vec![reach.clone()]);
    // One device of its fleet, on this system: obeyed (on another system
    // of it: without a root a signer has one cut per 30 days on each).
    let mut other = core_full(&cc, false, false, &[&format!("fleet:{FLEET}")], json!({}));
    other.brain_signal(&cc.cut_by(&cc.authority, &uid(2, 9), "brain-off", DEV, T0, json!({})), T0).unwrap();
    assert_eq!(cut_ids(&mut other), vec![uid(2, 9)]);
    assert_eq!(refused(&mut c, "owner:acme", json!({}), 10), 403, "not an owner scope");
    assert_eq!(cut_ids(&mut c).len(), 1);
    // The same cut on a system outside that fleet: refused, and so is its device.
    let mut cfg = Config::example();
    cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain"]);
    cfg.card["brain"] = cc.card_brain(false, &[&format!("fleet:{FLEET}")]);
    let mut lone = Core::new(cfg, [3; 32], T0).unwrap();
    let w = cc.cut_by(&cc.authority, &uid(2, 8), "brain-off", &format!("fleet:{FLEET}"), T0, json!({}));
    assert_eq!(lone.brain_signal(&w, T0).unwrap_err().0, 403);
    let w = cc.cut_by(&cc.authority, &uid(2, 11), "brain-off", DEV, T0, json!({}));
    assert_eq!(lone.brain_signal(&w, T0).unwrap_err().0, 403);
}

/// Autonomy-stop only from the Command Center or the owner, for this
/// system; a hard wide cut is carried out as controlled.
/// Rules: Part6-6.2.5
#[test]
fn a_cut_can_never_be_the_weapon() {
    let cc = Cc::default();
    let mut c = core(&cc);
    let b = cc.cut_by(&cc.authority, &uid(2, 1), "autonomy-stop", "all", T0, json!({}));
    assert_eq!(c.brain_signal(&b, T0).unwrap_err().1, "capability-not-allowed");
    let a = cc.cut_by(&cc.authority, &uid(2, 2), "autonomy-stop", DEV, T0, json!({}));
    assert_eq!(c.brain_signal(&a, T0).unwrap_err().1, "capability-not-allowed");
    let all = cc.cut_by(&cc.cut, &uid(2, 3), "autonomy-stop", "all", T0, json!({}));
    assert_eq!(c.brain_signal(&all, T0).unwrap_err().1, "capability-not-allowed");
    assert_ne!(get(&mut c, "/heart/v1/tending/autonomy", T0)["data"]["mode"], "observe");
    c.brain_signal(&cc.cut_by(&cc.owner, &uid(2, 4), "autonomy-stop", DEV, T0, json!({})), T0).unwrap();
    assert_eq!(get(&mut c, "/heart/v1/tending/autonomy", T0)["data"]["mode"], "observe");
    // A hard wide cut is controlled.
    let mut set = CutSet::default();
    let pins = pins_of(&cc, true);
    let w = cc.cut_by(&cc.authority, &reaching(&cc.authority, 2, 5000), "brain-off", "all", T0, json!({"cut": "hard"}));
    let Ok(switch::Applied::Cut(e)) = set.apply_cut(&pins, &facts(), &w, 0) else { panic!() };
    assert_eq!(e.category, "controlled");
}

// ================================================================ the who-may-lift table

fn facts() -> Facts {
    Facts {
        id: SYS.into(),
        owner: OWNER.into(),
        labels: vec![FLEET.into(), format!("fleet={FLEET}")],
        profiles: vec!["greenhouse".into()],
        ..Facts::default()
    }
}

fn pins_of(cc: &Cc, rooted: bool) -> Pins {
    Pins::from_brain(&cc.card_brain(rooted, &["all"]), false)
}

/// Every wrong actor for a cut: signed by the wrong key, or by none.
fn wrong_lifts(cc: &Cc, cut: &str, scope: &str) -> Vec<(&'static str, Value)> {
    let l = |k: &ed25519_dalek::SigningKey, n: u64, by: &str| {
        cc.lift_by(k, &uid(4, n), cut, scope, 0, by, T0, json!({"review": REVIEW}))
    };
    let mut unsigned = l(&cc.lift, 90, "command-center");
    unsigned.as_object_mut().unwrap().remove("signature");
    vec![
        ("stranger", l(&key(99), 91, "command-center")),
        ("cc-cut-key", l(&cc.cut, 92, "command-center")),
        ("cc-lease-key", l(&cc.lease, 93, "command-center")),
        ("cc-answer-key", l(&cc.answer, 94, "command-center")),
        ("authority", l(&cc.authority, 95, "command-center")),
        ("root-as-lift", l(&cc.root, 96, "root")),
        ("unsigned", unsigned),
    ]
}

/// Table row 1: the owner's cut is lifted only by the owner.
/// Rules: Part6-6.2.8, W-14.4
#[test]
fn an_owners_cut_is_lifted_only_by_the_owner() {
    let cc = Cc::default();
    let mut c = core(&cc);
    leased(&mut c, &cc, T0, 300, &["explain"]);
    let cut = uid(2, 1);
    c.brain_signal(&cc.cut_by(&cc.owner, &cut, "brain-off", DEV, T0, json!({})), T0).unwrap();
    assert_eq!(brain(&mut c)["cuts"][0]["by"], "owner");
    // The Command Center alone, and every other key: never (at most held for the owner).
    let mut wrong = wrong_lifts(&cc, &cut, DEV);
    wrong.push(("cc-lift-key", cc.lift(&uid(4, 1), &cut, DEV, T0)));
    for (who, l) in wrong {
        let r = c.brain_lift(&l, false);
        assert!(matches!(r, Ok("pending") | Err(_)), "{who}: {r:?}");
        assert_eq!(cut_ids(&mut c), vec![cut.clone()], "{who} lifted the owner's cut");
    }
    // The owner's own key: lifted.
    c.brain_lift(&cc.lift_by(&cc.owner, &uid(4, 2), &cut, DEV, 0, "owner", T0, json!({})), false).unwrap();
    assert!(cut_ids(&mut c).is_empty());
    assert_eq!(c.brain_state(), "brainless", "the brain comes back only with a lease");
    leased(&mut c, &cc, T0 + SEC, 300, &["explain"]);
    assert_eq!(c.brain_state(), "leased");
    // Or the owner's presence approval of a lift.
    c.brain_signal(&cc.cut_by(&cc.owner, &uid(2, 2), "brain-off", DEV, T0, json!({})), T0).unwrap();
    let mut unsigned = cc.lift_by(&cc.owner, &uid(4, 3), &uid(2, 2), DEV, 0, "owner", T0, json!({}));
    unsigned.as_object_mut().unwrap().remove("signature");
    assert_eq!(c.brain_lift(&unsigned, false), Ok("pending"));
    assert_eq!(c.brain_lift(&unsigned, true), Ok("lifted"));
}

/// Table row 2: the system's own self-cut: the Command Center's lift key
/// and the owner, whatever restoreNeedsOwner says, then an hour.
/// Rules: Part6-6.2.8, API-7.4.13.1
#[test]
fn the_systems_own_cut_is_lifted_by_the_command_center_and_the_owner_where_needed() {
    let cc = Cc::default();
    for physical in [false, true] {
        let mut c = core_with(&cc, physical, 0);
        c.brain_own_cut(&uid(2, 99), "self-cut").unwrap();
        let cut = cut_ids(&mut c)[0].clone();
        assert_eq!(brain(&mut c)["cuts"][0]["by"], "self");
        for (who, l) in wrong_lifts(&cc, &cut, DEV) {
            assert!(c.brain_lift(&l, true).is_err(), "{who} (physical {physical})");
        }
        // The owner alone, by key or presence: not enough.
        let owner = cc.lift_by(&cc.owner, &uid(4, 9), &cut, DEV, 0, "owner", T0, json!({}));
        assert!(c.brain_lift(&owner, true).is_err(), "the owner alone (physical {physical})");
        let l = cc.lift(&uid(4, 1), &cut, DEV, T0);
        assert_eq!(c.brain_lift(&l, false), Ok("pending"), "a self-cut needs the owner too (physical {physical})");
        assert_eq!(brain(&mut c)["pendingLifts"], json!([{"id": uid(4, 1), "cut": cut}]));
        assert_eq!(cut_ids(&mut c), vec![cut.clone()]);
        assert_eq!(c.brain_lift(&l, true), Ok("held"));
        assert_eq!(c.brain_lift_cooling(), Some(3600));
        assert!(brain(&mut c).get("pendingLifts").is_none());
        assert_eq!(cut_ids(&mut c), vec![cut.clone()], "held for an hour");
        c.brain_clock_add(HOUR);
        assert!(cut_ids(&mut c).is_empty());
        assert_eq!(brain(&mut c)["cutEpoch"], 1, "the epoch never goes down");
        // The same lift again: used.
        c.brain_rollback("rolled-back");
        let again = cut_ids(&mut c)[0].clone();
        let reused = cc.lift(&uid(4, 1), &again, DEV, T0);
        assert_eq!(c.brain_lift(&reused, true).unwrap_err().0, 409, "a lift ID is used once");
    }
}

/// Table row 3: the Command Center's cut of this device or this owner: the
/// lift key and the owner. An operator alone cannot lift it.
/// Rules: Part6-6.2.8
#[test]
fn a_command_center_cut_needs_the_lift_key_and_the_owner() {
    let cc = Cc::default();
    for (n, scope) in [(1u64, DEV.to_string()), (2, format!("owner:{OWNER}"))] {
        let mut c = core(&cc);
        let cut = uid(2, n);
        c.brain_signal(&cc.cut_by(&cc.cut, &cut, "brain-off", &scope, T0, json!({})), T0).unwrap();
        for (who, l) in wrong_lifts(&cc, &cut, &scope) {
            assert!(c.brain_lift(&l, true).is_err(), "{who} ({scope})");
        }
        let owner = cc.lift_by(&cc.owner, &uid(4, 9), &cut, &scope, 0, "owner", T0, json!({}));
        assert!(c.brain_lift(&owner, true).is_err(), "the owner alone ({scope})");
        let other_scope = cc.lift_by(&cc.lift, &uid(4, 8), &cut, "all", 0, "command-center", T0, json!({}));
        assert!(c.brain_lift(&other_scope, true).is_err(), "a lift naming another scope");
        let l = cc.lift(&uid(4, 1), &cut, &scope, T0);
        assert_eq!(c.brain_lift(&l, false), Ok("pending"), "the operator alone");
        assert_eq!(cut_ids(&mut c), vec![cut.clone()]);
        // The owner's signature on the same lift, or presence.
        let mut both = l.clone();
        both["ownerSignature"] = json!(sign_as(&cc.owner, "lift", &l["lift"]));
        assert_eq!(c.brain_lift(&both, false), Ok("held"), "complete: held an hour (rule 13.1)");
        c.brain_clock_add(HOUR - 1);
        assert_eq!(cut_ids(&mut c), vec![cut.clone()], "59:59.999 is not an hour");
        c.brain_clock_add(1);
        assert!(cut_ids(&mut c).is_empty());
    }
}

/// Table row 4: a tripwire needs a written review and 1 h on the monotonic
/// clock; a wall clock that jumps does not make the hour pass.
/// Rules: Part6-6.2.8, Part6-6.2.11
#[test]
fn a_tripwire_needs_a_review_and_an_hour_on_the_monotonic_clock() {
    let cc = Cc::default();
    let mut c = core(&cc);
    c.brain_clock(0);
    let cut = uid(2, 1);
    c.brain_signal(&cc.cut_by(&cc.cut, &cut, "brain-off", DEV, T0, json!({"trip": true})), T0).unwrap();
    assert_eq!(brain(&mut c)["cuts"][0]["why"], "tripwire");
    let no_review = cc.lift(&uid(4, 1), &cut, DEV, T0);
    let reviewed =
        |n: u64| cc.lift_by(&cc.lift, &uid(4, n), &cut, DEV, 0, "command-center", T0, json!({"review": REVIEW}));
    assert_eq!(c.brain_lift(&no_review, true).unwrap_err().0, 403);
    c.brain_clock(HOUR - 1);
    assert_eq!(c.brain_lift(&reviewed(2), true).unwrap_err().0, 403, "59:59 is not an hour");
    c.tick(T0 + 10 * HOUR);
    assert_eq!(c.brain_lift(&reviewed(3), true).unwrap_err().0, 403, "the wall clock does not count");
    for (who, l) in wrong_lifts(&cc, &cut, DEV) {
        assert!(c.brain_lift(&l, true).is_err(), "{who}");
    }
    c.brain_clock(HOUR);
    assert!(c.brain_lift(&no_review, true).is_err(), "still no review");
    assert_eq!(c.brain_lift(&reviewed(4), false), Ok("pending"), "and the owner");
    assert_eq!(c.brain_lift(&reviewed(4), true), Ok("held"));
    c.brain_clock(2 * HOUR);
    assert!(cut_ids(&mut c).is_empty(), "lifted after the hour of its cooling-off");
}

#[test]
fn a_tripwires_wait_is_not_shortened_by_a_restart() {
    let cc = Cc::default();
    let mut c = core(&cc);
    c.brain_clock(0);
    let cut = uid(2, 1);
    c.brain_signal(&cc.cut_by(&cc.cut, &cut, "brain-off", DEV, T0, json!({"trip": true})), T0).unwrap();
    c.brain_clock(30 * MIN);
    let saved = c.snapshot();
    let mut again = core(&cc);
    again.restore(&saved).unwrap();
    again.brain_clock(10_000_000);
    let l = |n: u64| cc.lift_by(&cc.lift, &uid(4, n), &cut, DEV, 0, "command-center", T0, json!({"review": REVIEW}));
    assert_eq!(again.brain_lift(&l(1), true).unwrap_err().0, 403, "a restart does not make the wait pass");
    again.brain_clock(10_000_000 + 30 * MIN);
    assert_eq!(again.brain_lift(&l(2), true), Ok("held"), "the half hour before the restart was kept");
    // The cooling-off survives a restart too, with the time it waited.
    again.brain_clock(10_000_000 + 60 * MIN);
    let saved = again.snapshot();
    let mut third = core(&cc);
    third.restore(&saved).unwrap();
    third.brain_clock(5);
    assert_eq!(cut_ids(&mut third), vec![cut.clone()]);
    third.brain_clock(5 + 30 * MIN);
    assert!(cut_ids(&mut third).is_empty(), "the held Lift kept its half hour");
}

/// Table row 5 without a root: the Command Center's wider cut lapses 24 h
/// after this system heard it (rule 11). Its key-holder lift needs a day
/// on the monotonic clock, so no Lift ends it sooner, and none is needed:
/// the brain comes back with a fresh lease once it lapsed.
/// Rules: API-7.4.10.1, API-7.4.11, Part6-6.2.8
#[test]
fn a_wide_command_center_cut_without_a_root_lapses_after_a_day() {
    let cc = Cc::default();
    for physical in [false, true] {
        let mut c = core_with(&cc, physical, 0);
        c.brain_clock(0);
        let cut = reaching(&cc.cut, 2, 1);
        c.brain_signal(&cc.cut_by(&cc.cut, &cut, "brain-off", "all", T0, json!({})), T0).unwrap();
        assert_eq!(brain(&mut c)["cuts"][0]["provisional"], true, "without a root it lapses in a day");
        let holders = json!(["kh1@example.org", "kh2@example.org", "kh3@example.org"]);
        let l = |id: u64| {
            cc.lift_by(
                &cc.lift,
                &uid(4, id),
                &cut,
                "all",
                0,
                "key-holders",
                T0,
                json!({"holders": holders, "review": REVIEW}),
            )
        };
        c.brain_clock(DAY - 1);
        assert_eq!(c.brain_lift(&l(5), true).unwrap_err().0, 403, "a day less a millisecond");
        for (who, w) in wrong_lifts(&cc, &cut, "all") {
            assert!(c.brain_lift(&w, true).is_err(), "{who}");
        }
        assert_eq!(cut_ids(&mut c), vec![cut.clone()]);
        c.brain_clock(DAY);
        assert!(cut_ids(&mut c).is_empty(), "lapsed");
        leased(&mut c, &cc, T0 + DAY, 300, &["explain"]);
        assert_eq!(c.brain_state(), "leased");
    }
}

// ---------------------------------------------------------------- the root path

/// A rooted system with an authority's logged wide cut of `scope`, heard at
/// monotonic time 0. Returns the core and the cut ID.
fn wide_cut(cc: &mut Cc, scope: &str, n: u64) -> (Core, String) {
    let mut c = rooted(cc);
    c.brain_clock(0);
    let cut = uid(2, n);
    let w = cc.cut_by(&cc.authority, &cut, "brain-off", scope, T0, json!({}));
    let all = cc.log.all();
    let w = cc.log_cut(w, T0, &all);
    let w = stepped(cc, w, &key(11), T0);
    c.brain_signal(&w, T0).unwrap();
    let b = brain(&mut c);
    assert_eq!(b["cuts"][0]["by"], "cut-authority");
    assert!(b["cuts"][0].get("provisional").is_none(), "logged: lasting");
    (c, cut)
}

/// A broad cut's wrapper with the witnessed proof of its last step (rule
/// 9.8): a `rollout` entry for step 3, an hour after the head `head_at` of
/// the cut's own log. Other wrappers are returned as they are.
fn stepped(cc: &mut Cc, w: Value, k: &ed25519_dalek::SigningKey, head_at: u64) -> Value {
    if !switch::broad(w["signal"]["scope"].as_str().unwrap_or("")) {
        return w;
    }
    let all = cc.log.all();
    cc.rollout(w, k, 3, head_at + HOUR, head_at + HOUR, &all)
}

/// A cut ID (`uid(tag, n)` for the first fitting `n` from `from`) whose
/// bucket on this system, for a broad cut signed by `k`, is below 100: step
/// 1 reaches it without a step proof (rule 9.8).
fn reaching(k: &ed25519_dalek::SigningKey, tag: u8, from: u64) -> String {
    let pk = k.verifying_key().to_bytes();
    (from..).map(|n| uid(tag, n)).find(|id| switch::bucket(&pk, id, SYS) < 100).unwrap()
}

/// A Lift through the root; it names the veto epoch its restore names.
/// A written review of a lift after a move (rule 18): at least 200
/// characters, naming the cut.
fn move_review(cut: &str) -> String {
    format!("Review of cut {cut}: the old Command Center no longer answers; its operator confirmed in writing that the cut was made in error during maintenance, and the owner inspected the machine in person before this lift.")
}

/// SHA-256 hex of a review's text: the signed `review`.
fn digest_of(text: &str) -> String {
    use sha2::{Digest, Sha256};
    hex(&Sha256::digest(text.as_bytes()))
}

fn root_lift(cc: &Cc, n: u64, cut: &str, scope: &str, restore: Value) -> Value {
    let epoch = restore["restore"]["epoch"].as_u64().unwrap_or(0);
    let mut l = cc.lift_by(&cc.lift, &uid(4, n), cut, scope, epoch, "root", T0 + 4 * DAY, json!({}));
    l["restore"] = restore;
    l
}

/// An unconfirmed wide cut is lifted at once by a root-signed restore
/// for this very cut, in the log, followed by its lift entry.
/// Rules: Part6-6.2.8, Part6-6.2.12
#[test]
fn an_unconfirmed_wide_cut_is_lifted_by_a_logged_root_restore_without_waiting() {
    let mut cc = Cc::default();
    let (mut c, cut) = wide_cut(&mut cc, "all", 1);
    for (who, l) in wrong_lifts(&cc, &cut, "all") {
        assert!(c.brain_lift(&l, true).is_err(), "{who}");
    }
    assert!(c.brain_lift(&cc.lift(&uid(4, 1), &cut, "all", T0), true).is_err(), "the Command Center and the owner: no");
    let all = cc.log.all();
    let r = cc.restore(&uid(5, 1), &cut, "all", T0 + HOUR, T0 + HOUR + HOUR, T0 + DAY, 0, T0 + HOUR + HOUR, &all);
    assert_eq!(c.brain_lift(&root_lift(&cc, 2, &cut, "all", r), false), Ok("lifted"));
    assert!(cut_ids(&mut c).is_empty());
}

/// The restore must be the root's, for this cut, logged, and followed
/// by its lift entry, under good heads.
/// Rules: Part6-6.2.12
#[test]
fn a_restore_that_is_not_bound_to_this_cut_and_the_root_is_refused() {
    let mut cc = Cc::default();
    let (mut c, cut) = wide_cut(&mut cc, "all", 1);
    let all = cc.log.all();
    let fresh = |cc: &mut Cc, id: u64| {
        cc.restore(&uid(5, id), &cut, "all", T0 + HOUR, T0 + HOUR + HOUR, T0 + DAY, 0, T0 + HOUR + HOUR, &all)
    };
    let mut n = 10;
    let mut refused = |c: &mut Core, cc: &Cc, r: Value, why: &str| {
        n += 1;
        let e = c.brain_lift(&root_lift(cc, n, &cut, "all", r), true).unwrap_err();
        assert!(e.0 == 400 || e.0 == 403 || e.0 == 409, "{why}: {e:?}");
        assert_eq!(cut_ids(c), vec![cut.clone()], "{why}");
    };
    // Another cut's restore.
    let other =
        cc.restore(&uid(5, 2), &uid(2, 77), "all", T0 + HOUR, T0 + HOUR + HOUR, T0 + DAY, 0, T0 + HOUR + HOUR, &all);
    refused(&mut c, &cc, other, "another cut");
    // Not signed by the root (a cut authority's or the Command Center's key).
    let mut r = fresh(&mut cc, 3);
    r["signature"] = json!(sign_as(&cc.authority, "restore", &r["restore"]));
    refused(&mut c, &cc, r, "not the root");
    let mut r = fresh(&mut cc, 4);
    r.as_object_mut().unwrap().remove("signature");
    refused(&mut c, &cc, r, "no signature");
    // The root signed it as something else.
    let mut r = fresh(&mut cc, 5);
    r["signature"] = json!(sign_as(&cc.root, "lift", &r["restore"]));
    refused(&mut c, &cc, r, "signed as another type");
    // Changed after signing.
    let mut r = fresh(&mut cc, 6);
    r["restore"]["notBefore"] = json!(rfc(T0));
    refused(&mut c, &cc, r, "changed");
    // No lift entry, or one for another restore, or logged before notBefore.
    let mut r = fresh(&mut cc, 7);
    r.as_object_mut().unwrap().remove("liftLog");
    refused(&mut c, &cc, r, "no lift entry");
    let r8 = fresh(&mut cc, 8);
    let mut r = fresh(&mut cc, 9);
    r["liftLog"] = r8["liftLog"].clone();
    refused(&mut c, &cc, r, "another restore's lift entry");
    let early = cc.restore(&uid(5, 10), &cut, "all", T0 + HOUR, T0 + 2 * HOUR, T0 + DAY, 0, T0 + HOUR, &all);
    refused(&mut c, &cc, early, "lift logged before notBefore");
    // The restore's log entry is not this restore.
    let mut r = fresh(&mut cc, 11);
    r["log"] = r8["log"].clone();
    refused(&mut c, &cc, r, "another restore's log entry");
    // A broken inclusion path.
    let mut r = fresh(&mut cc, 12);
    r["log"]["path"][0] = json!("00".repeat(32));
    refused(&mut c, &cc, r, "inclusion path");
    let mut r = fresh(&mut cc, 13);
    r["liftLog"]["index"] = json!(0);
    refused(&mut c, &cc, r, "wrong index");
    // Too few witnesses, unpinned witnesses, one witness counted twice.
    let one = cc.restore(&uid(5, 14), &cut, "all", T0 + HOUR, T0 + HOUR + HOUR, T0 + DAY, 0, T0 + HOUR + HOUR, &[0, 1]);
    refused(&mut c, &cc, one, "two of three witnesses (quorum 3)");
    let mut r = fresh(&mut cc, 15);
    let w0 = r["log"]["head"]["witnesses"][0].clone();
    r["log"]["head"]["witnesses"] = json!([w0, w0, w0]);
    refused(&mut c, &cc, r, "one witness three times");
    let mut r = fresh(&mut cc, 16);
    let mut stranger = r["log"]["head"].clone();
    stranger.as_object_mut().unwrap().remove("witnesses");
    let sig = sign_as(&key(97), "head", &stranger);
    r["log"]["head"]["witnesses"][2] = json!({"key": public(&key(97)), "signature": sig});
    refused(&mut c, &cc, r, "an unpinned witness");
    // A restore logged before the cut (an old proof for a new cut).
    let ok = fresh(&mut cc, 17);
    assert_eq!(c.brain_lift(&root_lift(&cc, 1, &cut, "all", ok), true), Ok("lifted"));
}

/// An old restore logged before the cut cannot lift it.
#[test]
fn a_restore_older_than_the_cut_in_the_log_is_refused() {
    let mut cc = Cc::default();
    let all = cc.log.all();
    let cut = uid(2, 1);
    // A restore (and lift) written before the cut it names.
    let old = cc.restore(&uid(5, 1), &cut, "all", T0, T0 + HOUR, T0 + DAY, 0, T0 + HOUR, &all);
    let mut c = rooted(&cc);
    let w = cc.cut_by(&cc.authority, &cut, "brain-off", "all", T0, json!({}));
    let w = cc.log_cut(w, T0, &all);
    c.brain_signal(&w, T0).unwrap();
    assert!(c.brain_lift(&root_lift(&cc, 1, &cut, "all", old), true).is_err());
}

/// A cut that two other authorities
/// confirmed (in the log) waits 24 h (72 h for `all`), counted from the
/// device's own table; every confirmation raises the veto epoch and voids
/// older restores; a signer cannot confirm its own cut, nor twice; a restore
/// ID is used once; a restore past its notAfter is refused.
/// Rules: API-7.4.10.1, Part6-6.2.8
#[test]
fn confirmed_cuts_wait_and_a_veto_voids_an_earlier_restore() {
    for (scope, wait) in [("all", 3 * DAY), (&*format!("fleet:{FLEET}"), DAY)] {
        let mut cc = Cc::default();
        let (mut c, cut) = wide_cut(&mut cc, scope, 1);
        let all = cc.log.all();
        let r0 =
            cc.restore(&uid(5, 1), &cut, scope, T0 + HOUR, T0 + HOUR + HOUR, T0 + 9 * DAY, 0, T0 + HOUR + HOUR, &all);
        let confirm = |cc: &mut Cc, k: &ed25519_dalek::SigningKey, n: u64, logged: bool| {
            certified_confirm(cc, k, n, &cut, scope, logged)
        };
        let authority = cc.authority.clone();
        let cut_key = key(41);
        let root_key = key(42);
        // The Command Center, the owner and the root key do not confirm.
        for (n, k) in [(30u64, cc.cut.clone()), (31, cc.owner.clone()), (32, cc.root.clone())] {
            let w = cc.cut_by(&k, &uid(2, n), "brain-off", scope, T0, json!({"confirms": cut}));
            let w = cc.log_cut(w, T0, &all);
            // The Command Center's cut key has no broad scope under a root (403).
            let want = if n == 30 { 403 } else { 409 };
            assert_eq!(c.brain_signal(&w, T0).unwrap_err().0, want, "{scope}: only cut authorities confirm");
        }
        let mut own = cc.cut_by(&authority, &uid(2, 2), "brain-off", scope, T0, json!({"confirms": cut}));
        own = cc.log_cut(own, T0, &all);
        assert_eq!(c.brain_signal(&own, T0).unwrap_err().0, 409, "{scope}: its own cut");
        let unlogged = confirm(&mut cc, &cut_key, 3, false);
        assert_eq!(c.brain_signal(&unlogged, T0).unwrap_err().0, 409, "{scope}: a wide cut's confirmation is logged");
        let first = confirm(&mut cc, &cut_key, 3, true);
        c.brain_signal(&first, T0).unwrap();
        assert_eq!(brain(&mut c)["cutEpoch"], 2);
        assert_eq!(cut_ids(&mut c), vec![cut.clone()], "a confirmation is not a second cut");
        let twice = confirm(&mut cc, &cut_key, 4, true);
        assert_eq!(c.brain_signal(&twice, T0).unwrap_err().0, 409, "{scope}: one veto per authority");
        // The restore made before the confirmation is void.
        assert!(c.brain_lift(&root_lift(&cc, 1, &cut, scope, r0), true).is_err(), "{scope}: stale epoch");
        // A second, distinct confirmer: confirmed, the waits apply.
        let second = confirm(&mut cc, &root_key, 5, true);
        c.brain_signal(&second, T0).unwrap();
        let short = cc.restore(
            &uid(5, 2),
            &cut,
            scope,
            T0 + HOUR,
            T0 + HOUR + wait - SEC,
            T0 + 9 * DAY,
            2,
            T0 + HOUR + wait,
            &all,
        );
        assert!(c.brain_lift(&root_lift(&cc, 2, &cut, scope, short), true).is_err(), "{scope}: short wait");
        if scope == "all" {
            let day =
                cc.restore(&uid(5, 3), &cut, scope, T0 + HOUR, T0 + HOUR + DAY, T0 + 9 * DAY, 2, T0 + HOUR + DAY, &all);
            assert!(c.brain_lift(&root_lift(&cc, 3, &cut, scope, day), true).is_err(), "all waits 72 h, not 24 h");
        }
        let late = cc.restore(
            &uid(5, 4),
            &cut,
            scope,
            T0 - 10 * DAY,
            T0 - 10 * DAY + wait,
            T0 - DAY,
            2,
            T0 - 10 * DAY + wait,
            &all,
        );
        assert_eq!(
            c.brain_lift(&root_lift(&cc, 4, &cut, scope, late), true).unwrap_err().0,
            403,
            "{scope}: notAfter passed"
        );
        let good =
            cc.restore(&uid(5, 5), &cut, scope, T0 + HOUR, T0 + HOUR + wait, T0 + 9 * DAY, 2, T0 + HOUR + wait, &all);
        assert_eq!(c.brain_lift(&root_lift(&cc, 5, &cut, scope, good), true), Ok("lifted"), "{scope}");
        // The same restore ID again, for a new cut: used.
        c.brain_clock(31 * DAY);
        let w = cc.cut_by(&cc.authority, &uid(2, 9), "brain-off", scope, T0 + 30 * DAY, json!({}));
        // Logged under a head fresh on the trusted time (rule 10.6).
        let floor = c.brain_switch_state()["timeFloor"].as_u64().unwrap();
        let w = cc.log_cut(w, floor, &all);
        let w = stepped(&mut cc, w, &key(11), floor);
        c.brain_signal(&w, T0 + 30 * DAY).unwrap();
        let replay = cc.restore(
            &uid(5, 5),
            &uid(2, 9),
            scope,
            T0 + HOUR,
            T0 + HOUR + wait,
            T0 + 99 * DAY,
            0,
            T0 + HOUR + wait,
            &all,
        );
        assert_eq!(
            c.brain_lift(&root_lift(&cc, 6, &uid(2, 9), scope, replay), true).unwrap_err().0,
            409,
            "{scope}: restore ID reused"
        );
    }
}

/// A confirmation by an authority certified for `cut` under the root.
fn certified_confirm(
    cc: &mut Cc,
    k: &ed25519_dalek::SigningKey,
    n: u64,
    cut: &str,
    scope: &str,
    logged: bool,
) -> Value {
    let mut w = cc.cut_by(k, &uid(2, n), "brain-off", scope, T0, json!({"confirms": cut}));
    w["certificate"] = cc.certificate(k, &["wide-cut"], &["all"], T0 - HOUR, T0 + HOUR);
    if logged {
        let all = cc.log.all();
        let cert = w["certificate"].clone();
        w = cc.log_cut(w, T0, &all);
        w["certificate"] = cert;
    }
    w
}

/// One confirmation by another authority already starts
/// the wait; with none, the root lifts at once.
#[test]
fn one_confirmation_starts_the_wait() {
    let mut cc = Cc::default();
    let (mut c, cut) = wide_cut(&mut cc, "all", 1);
    let all = cc.log.all();
    let w = certified_confirm(&mut cc, &key(41), 3, &cut, "all", true);
    c.brain_signal(&w, T0).unwrap();
    let quick =
        cc.restore(&uid(5, 1), &cut, "all", T0 + HOUR, T0 + HOUR + HOUR, T0 + 9 * DAY, 1, T0 + HOUR + HOUR, &all);
    assert!(c.brain_lift(&root_lift(&cc, 1, &cut, "all", quick), true).is_err());
    let waited =
        cc.restore(&uid(5, 2), &cut, "all", T0 + HOUR, T0 + HOUR + 3 * DAY, T0 + 9 * DAY, 1, T0 + HOUR + 3 * DAY, &all);
    assert_eq!(c.brain_lift(&root_lift(&cc, 2, &cut, "all", waited), true), Ok("lifted"));
}

/// A broadcast older than its signer's newest cut less 7 days
/// is refused.
#[test]
fn an_old_broadcast_is_refused() {
    let cc = Cc::default();
    let mut c = core(&cc);
    c.brain_clock(0);
    c.brain_signal(&cc.cut_by(&cc.authority, &uid(2, 1), "brain-off", DEV, T0 + 10 * DAY, json!({})), 1_000).unwrap();
    // Past the one cut per 30 days a signer has without a root.
    c.brain_clock(31 * DAY);
    let old = cc.cut_by(
        &cc.authority,
        &uid(2, 2),
        "brain-off",
        "all",
        T0 + 2 * DAY,
        json!({"broadcast": {"notAfter": rfc(T0 + 3 * DAY)}}),
    );
    assert_eq!(c.brain_signal(&old, 1_000).unwrap_err().0, 403);
    let recent = cc.cut_by(
        &cc.authority,
        &uid(2, 3),
        "brain-off",
        "all",
        T0 + 4 * DAY,
        json!({"broadcast": {"notAfter": rfc(T0 + 5 * DAY)}}),
    );
    c.brain_signal(&recent, 1_000).unwrap();
}

/// Without a root, a cut authority's cut is lifted by that
/// same authority key, or by the Command Center's lift key and the owner.
/// No cut is ever unliftable.
/// Rules: Part6-6.2.8
#[test]
fn without_a_root_an_authoritys_cut_is_lifted_by_itself_or_the_command_center_and_the_owner() {
    let cc = Cc::default();
    for scope in [DEV.to_string(), "all".to_string(), format!("fleet:{FLEET}")] {
        let mut c = core(&cc);
        // A broad one reaches this system at step 1 (rule 9.8).
        let cut = reaching(&cc.authority, 2, 1);
        c.brain_signal(&cc.cut_by(&cc.authority, &cut, "brain-off", &scope, T0, json!({})), T0).unwrap();
        assert_eq!(brain(&mut c)["cuts"][0]["provisional"], true, "{scope}: without a root it lapses in a day");
        let other = cc.lift_by(&key(99), &uid(4, 1), &cut, &scope, 0, "cut-authority", T0, json!({}));
        assert!(c.brain_lift(&other, true).is_err(), "{scope}: another key");
        let cc_alone = cc.lift(&uid(4, 2), &cut, &scope, T0);
        assert_eq!(c.brain_lift(&cc_alone, false), Ok("pending"), "{scope}");
        let own = cc.lift_by(&cc.authority, &uid(4, 3), &cut, &scope, 0, "cut-authority", T0, json!({}));
        assert_eq!(
            c.brain_lift(&own, false),
            Ok("pending"),
            "{scope}: its own retraction and the owner's part (rule 13.1)"
        );
        assert_eq!(c.brain_lift(&own, true), Ok("held"), "{scope}: its own retraction");
        c.brain_clock_add(HOUR);
        assert!(cut_ids(&mut c).is_empty());
        let mut c = core(&cc);
        c.brain_signal(&cc.cut_by(&cc.authority, &cut, "brain-off", &scope, T0, json!({})), T0).unwrap();
        assert_eq!(
            c.brain_lift(&cc.lift(&uid(4, 4), &cut, &scope, T0), true),
            Ok("held"),
            "{scope}: the Command Center and the owner"
        );
    }
}

/// With a root, a cut authority's narrow cut, in the log, is lifted
/// through the root as the table says.
#[test]
fn an_authoritys_narrow_cut_is_lifted_through_the_root() {
    let mut cc = Cc::default();
    let mut c = rooted(&cc);
    let cut = uid(2, 1);
    let all = cc.log.all();
    let logged = cc.log_cut(cc.cut_by(&cc.authority, &cut, "brain-off", DEV, T0, json!({})), T0, &all);
    c.brain_signal(&logged, T0).unwrap();
    assert!(c.brain_lift(&cc.lift(&uid(4, 1), &cut, DEV, T0), true).is_err(), "not the Command Center and the owner");
    let all = cc.log.all();
    let r = cc.restore(&uid(5, 1), &cut, DEV, T0, T0 + HOUR, T0 + DAY, 0, T0 + HOUR, &all);
    assert_eq!(c.brain_lift(&root_lift(&cc, 2, &cut, DEV, r), false), Ok("lifted"));
}

/// A head counts only with more than half of the witnesses plus
/// the dishonest ones tolerated, so two heads of a split view always share an
/// honest witness.
#[test]
fn a_split_view_cannot_reach_the_witness_quorum() {
    assert_eq!(switch::RootPins::quorum(3, 1, 2), 3);
    assert_eq!(switch::RootPins::quorum(5, 1, 2), 4);
    assert_eq!(switch::RootPins::quorum(9, 2, 2), 6);
    assert_eq!(switch::RootPins::quorum(1, 0, 2), 2, "never fewer than 2");
    for (n, f) in [(3usize, 1usize), (4, 1), (5, 1), (7, 2), (9, 2)] {
        let q = switch::RootPins::quorum(n, f, 2);
        // Two quorums overlap in more than f witnesses: one is honest.
        assert!(2 * q > n + f, "n={n} f={f}");
    }
    // Two forks of one log, each shown to a different set of witnesses.
    let mut a = Cc::new(5);
    let mut b = Cc::new(5);
    let pins = Pins::from_brain(&a.card_brain(true, &["all"]), false);
    a.log.append(json!({"kind": "drill", "at": rfc(T0)}));
    b.log.append(json!({"kind": "veto", "at": rfc(T0)}));
    let root = pins.root.unwrap();
    assert_eq!(root.min_witnesses, 4);
    let ha = a.log.head(1, T0, &[0, 1, 2]);
    let hb = b.log.head(1, T0, &[2, 3, 4]);
    assert!(
        switch::check_head(&root, &ha).is_err() && switch::check_head(&root, &hb).is_err(),
        "each half of a split view is refused"
    );
    assert!(switch::check_head(&root, &a.log.head(1, T0, &[0, 1, 2, 3])).is_ok());
}

// ---------------------------------------------------------------- provisional cuts

/// A wide cut outside the log is provisional: it lapses after 24 h on
/// the monotonic clock; no lift removes it sooner; a second one from the same
/// signer within 30 days of the device's monotonic clock is refused (409).
/// Rules: API-7.4.10.3, Part6-6.2.5, Part6-6.2.12
#[test]
fn an_unlogged_wide_cut_lapses_after_a_day_and_a_second_is_refused() {
    let mut cc = Cc::default();
    let mut c = rooted(&cc);
    c.brain_clock(0);
    let cut = reaching(&cc.authority, 2, 1000);
    c.brain_signal(&cc.cut_by(&cc.authority, &cut, "brain-off", "all", T0, json!({})), T0).unwrap();
    assert_eq!(brain(&mut c)["cuts"][0]["provisional"], true);
    assert_eq!(c.brain_state(), "brainless");
    let all = cc.log.all();
    let r = cc.restore(&uid(5, 1), &cut, "all", T0, T0 + HOUR, T0 + DAY, 0, T0 + HOUR, &all);
    assert_eq!(
        c.brain_lift(&root_lift(&cc, 1, &cut, "all", r), true).unwrap_err().0,
        403,
        "no lift for a provisional cut"
    );
    c.brain_clock(DAY - 1);
    assert_eq!(cut_ids(&mut c), vec![cut.clone()]);
    // A second unlogged wide cut from the same signer within 30 days, whatever its at says.
    let second_id = reaching(&cc.authority, 2, 2000);
    let second = cc.cut_by(&cc.authority, &second_id, "brain-off", "all", T0 + 40 * DAY, json!({}));
    assert_eq!(c.brain_signal(&second, T0).unwrap_err().0, 409);
    // From another signer too: one unlogged wide cut per system in 30 days,
    // whoever signs (rule 11).
    let other = key(41);
    let mut third = cc.cut_by(&other, &reaching(&other, 2, 3000), "brain-off", DEV, T0, json!({}));
    third["certificate"] = cc.certificate(&other, &["cut"], &[DEV], T0 - HOUR, T0 + HOUR);
    assert_eq!(c.brain_signal(&third, T0).unwrap_err().0, 409, "another signer, the same system");
    c.brain_clock(DAY);
    assert!(cut_ids(&mut c).is_empty(), "lapsed after 24 h");
    assert_eq!(c.brain_signal(&second, T0).unwrap_err().0, 409, "still refused");
    // After 30 days on the monotonic clock, another one is honoured again.
    c.brain_clock(30 * DAY);
    c.brain_signal(&second, T0).unwrap();
    assert_eq!(cut_ids(&mut c), vec![second_id]);
}

/// Rules: API-7.4.10.2
#[test]
fn a_lapsed_provisional_cut_reapplies_when_its_logged_version_arrives() {
    let mut cc = Cc::default();
    let mut c = rooted(&cc);
    c.brain_clock(0);
    let cut = reaching(&cc.authority, 2, 1);
    let bare = cc.cut_by(&cc.authority, &cut, "brain-off", "all", T0, json!({}));
    c.brain_signal(&bare, T0).unwrap();
    c.brain_clock(DAY);
    assert!(cut_ids(&mut c).is_empty());
    // Sent again without its log: nothing.
    c.brain_signal(&bare, T0).unwrap();
    assert!(cut_ids(&mut c).is_empty());
    let all = cc.log.all();
    let logged = cc.log_cut(bare, T0, &all);
    c.brain_signal(&logged, T0).unwrap();
    let b = brain(&mut c);
    assert_eq!(b["cuts"][0]["id"], cut);
    assert!(b["cuts"][0].get("provisional").is_none(), "lasting now");
    c.brain_clock(9 * DAY);
    assert_eq!(cut_ids(&mut c), vec![cut]);
}

/// Rules: API-7.4.10.2, Part6-6.2.12
#[test]
fn a_provisional_cut_becomes_lasting_when_its_logged_version_arrives_in_time() {
    let mut cc = Cc::default();
    let mut c = rooted(&cc);
    c.brain_clock(0);
    let cut = reaching(&cc.authority, 2, 1);
    let bare = cc.cut_by(&cc.authority, &cut, "brain-off", "all", T0, json!({}));
    c.brain_signal(&bare, T0).unwrap();
    c.brain_clock(HOUR);
    // A broken proof changes nothing.
    let all = cc.log.all();
    let mut broken = cc.log_cut(bare.clone(), T0, &all);
    broken["log"]["path"] = json!(["00".repeat(32)]);
    c.brain_signal(&broken, T0).unwrap();
    assert_eq!(brain(&mut c)["cuts"][0]["provisional"], true);
    let logged = cc.log_cut(bare, T0, &all);
    c.brain_signal(&logged, T0).unwrap();
    assert_eq!(cut_ids(&mut c), vec![cut.clone()]);
    assert!(brain(&mut c)["cuts"][0].get("provisional").is_none());
    c.brain_clock(3 * DAY);
    assert_eq!(cut_ids(&mut c), vec![cut], "it did not lapse");
}

/// From one signer at most one unconfirmed lasting wide cut; beyond
/// that its logged cuts are provisional.
#[test]
fn one_signer_holds_one_unconfirmed_lasting_wide_cut() {
    let mut cc = Cc::default();
    let (mut c, _first) = wide_cut(&mut cc, "all", 1);
    let all = cc.log.all();
    let w = cc.cut_by(&cc.authority, &uid(2, 2), "revoke-use", "all", T0 + HOUR, json!({"use": "chat"}));
    let w = cc.log_cut(w, T0, &all);
    let w = stepped(&mut cc, w, &key(11), T0);
    c.brain_signal(&w, T0).unwrap();
    let b = brain(&mut c);
    assert_eq!(b["cuts"][1]["provisional"], true, "{b}");
}

// ================================================================ the key domains and parsing

/// A signature made for one type never verifies as another (6 x 6).
#[test]
fn a_signature_for_one_type_never_verifies_as_another() {
    let k = key(42);
    let kinds = ["lease", "cut", "lift", "answer", "restore", "head"];
    for a in kinds {
        let obj = json!({"type": a, "id": "x", "at": rfc(T0)});
        let sig = sign_as(&k, a, &obj);
        for b in kinds {
            let mut as_b = obj.clone();
            let same_type = switch::verify_typed(&public(&k), b, &obj, &sig);
            as_b["type"] = json!(b);
            let retyped = switch::verify_typed(&public(&k), b, &as_b, &sig);
            assert_eq!(same_type, a == b, "{a} as {b}");
            assert_eq!(retyped, a == b, "{a} re-typed as {b}");
        }
        // Not the old untyped bytes either.
        use ed25519_dalek::Signer;
        let raw = b64(&k.sign(common::jcs(&obj).as_bytes()).to_bytes());
        assert!(!switch::verify_typed(&public(&k), a, &obj, &raw), "untyped {a}");
    }
}

/// Canonical base64url only, keys compared as bytes.
#[test]
fn only_canonical_base64url_is_accepted() {
    let k = key(42);
    let good = public(&k);
    assert_eq!(switch::unb64(&good).unwrap(), k.verifying_key().as_bytes().to_vec());
    // The last character of a 32-byte key carries 2 bits that must be zero.
    let last = good.chars().last().unwrap();
    let abc = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    let i = abc.find(last).unwrap();
    let sloppy = format!("{}{}", &good[..good.len() - 1], abc.chars().nth(i | 1).unwrap());
    assert_ne!(sloppy, good);
    assert_eq!(switch::unb64(&sloppy), None, "non-zero trailing bits");
    assert!(!switch::same_key(&good, &sloppy));
    for bad in
        [format!("{good}="), good.replace('-', "+").replace('_', "/"), format!("{good}AA"), "A".into(), " ".into()]
    {
        if bad != good {
            assert_eq!(switch::unb64(&bad), None, "{bad}");
        }
    }
    let obj = json!({"type": "cut", "id": "x"});
    let sig = sign_as(&k, "cut", &obj);
    assert!(switch::verify_typed(&good, "cut", &obj, &sig));
    assert!(!switch::verify_typed(&sloppy, "cut", &obj, &sig), "a key in another spelling");
    let i = abc.find(sig.chars().last().unwrap()).unwrap();
    let sloppy_sig = format!("{}{}", &sig[..sig.len() - 1], abc.chars().nth(i | 1).unwrap());
    assert!(!switch::verify_typed(&good, "cut", &obj, &sloppy_sig), "a signature in another spelling");
    // A pin spelled non-canonically pins nothing.
    let cc = Cc::default();
    let mut pins = pins_of(&cc, false);
    let lift = public(&cc.lift);
    let i = abc.find(lift.chars().last().unwrap()).unwrap();
    pins.lift = format!("{}{}", &lift[..lift.len() - 1], abc.chars().nth(i | 1).unwrap());
    let mut set = CutSet::default();
    set.system_cut(&uid(2, 1), "self-cut", "controlled", 0, SYS);
    assert!(set.check_lift(&pins, &facts(), &cc.lift(&uid(4, 1), &uid(2, 1), DEV, T0), false, 0).is_err());
}

/// Times are strict RFC 3339 in UTC with Z, on a real calendar.
#[test]
fn times_are_strict() {
    let cc = Cc::default();
    let mut c = core(&cc);
    for bad in [
        "2026-11-19T00:00:00+05:00Z",
        "2026-11-19T00:00:00+00:00",
        "2027-02-31T00:00:00Z",
        "2027-02-29T00:00:00Z",
        "+027-11-12T00:00:00Z",
        "2027-11-12T00:00:00.Z",
        "2027-11-12 00:00:00Z",
        "2027-11-12T00:00:00z",
        "2027-11-12T24:00:00Z",
        "2027-11-12T00:00:00.1234567890Z",
        "1969-12-31T23:59:59Z",
        "2027-11-12T00:00:00",
    ] {
        assert_eq!(heart_core::time::parse_rfc3339(bad), None, "{bad}");
        if bad.starts_with("1969") {
            // A real time, before 1970: the switch reads years 0000 to 9999.
            continue;
        }
        let w = cc.cut_by(&cc.cut, &uid(2, 1), "brain-off", DEV, T0, json!({"at": bad}));
        assert_eq!(c.brain_signal(&w, T0).unwrap_err().0, 400, "{bad}");
        let r = c.brain_renewal();
        let l = cc.lease(&r, &uid(1, 1), T0, 60, &["explain"], json!({"issuedAt": bad}));
        assert!(c.brain_lease(&l, T0).unwrap_err().contains("times"), "{bad}");
    }
    assert!(heart_core::time::parse_rfc3339("2028-02-29T23:59:59.123456789Z").is_some());
}

// ================================================================ saved state

/// On the Core side: cuts, the epoch and the IDs seen survive a restart; a
/// lease answering a renewal from before the restart is refused.
#[test]
fn cuts_survive_a_restart_and_old_renewals_do_not() {
    let cc = Cc::default();
    let mut c = core(&cc);
    let r = c.brain_renewal();
    let before = cc.lease(&r, &uid(1, 1), T0, 300, &["explain"], json!({"cutEpoch": 1}));
    c.brain_signal(&cc.cut(&uid(2, 1), T0), T0).unwrap();
    let saved = c.snapshot();
    let mut again = core(&cc);
    again.restore(&saved).unwrap();
    assert_eq!(cut_ids(&mut again), vec![uid(2, 1)]);
    assert_eq!(brain(&mut again)["cutEpoch"], 1);
    assert!(again.brain_lease(&before, T0).unwrap_err().contains("nonce"));
    // The same cut again after the restart is a duplicate: the epoch stays.
    again.brain_signal(&cc.cut(&uid(2, 1), T0), T0).unwrap();
    assert_eq!(brain(&mut again)["cutEpoch"], 1);
}

/// The host found the saved state rolled back: the brain stays cut
/// until the Command Center lifts it.
#[test]
fn a_rolled_back_state_keeps_the_brain_cut() {
    let cc = Cc::default();
    let mut c = core(&cc);
    leased(&mut c, &cc, T0, 300, &["explain"]);
    let generation = c.brain_generation();
    c.brain_rollback("rolled-back");
    assert!(c.brain_generation() > generation);
    assert_eq!(c.brain_state(), "brainless");
    leased(&mut c, &cc, T0 + SEC, 300, &["explain"]);
    assert_eq!(c.brain_state(), "brainless", "a lease never removes a cut");
    let cut = cut_ids(&mut c)[0].clone();
    let saved = c.snapshot();
    let mut again = core(&cc);
    again.restore(&saved).unwrap();
    // The cuts it may stand for are unknown: the Command Center's lift key
    // and the owner, whatever restoreNeedsOwner says.
    assert_eq!(again.brain_lift(&cc.lift(&uid(4, 1), &cut, DEV, T0), false), Ok("pending"));
    assert_eq!(again.brain_lift(&cc.lift(&uid(4, 1), &cut, DEV, T0), true), Ok("held"));
    again.brain_clock_add(HOUR);
    leased(&mut again, &cc, T0 + 2 * SEC, 300, &["explain"]);
    assert_eq!(again.brain_state(), "leased");
}

// ================================================================ POST /heart/v1/brain/lift

/// A lift that needs the owner answers 202 and runs after a person's
/// approval with proof of presence; a non-human cannot ask.
/// Rules: Part6-6.2.10
#[test]
fn post_brain_lift_needs_a_person_and_presence_when_the_owner_must_approve() {
    let cc = Cc::default();
    let mut c = core(&cc);
    leased(&mut c, &cc, T0, 300, &["explain"]);
    let cut = uid(2, 1);
    c.brain_signal(&cc.cut(&cut, T0), T0).unwrap();
    let lift = cc.lift(&uid(4, 1), &cut, DEV, T0);
    let r = post(&mut c, "/heart/v1/brain/lift", &lift, agent(), T0);
    assert_eq!(
        (r.status, r.json()["code"].clone()),
        (403, json!("capability-not-allowed")),
        "{}",
        String::from_utf8_lossy(&r.body)
    );
    let r = post(&mut c, "/heart/v1/brain/lift", &lift, person(), T0);
    assert_eq!(r.status, 202, "{}", String::from_utf8_lossy(&r.body));
    let held = r.json()["data"].clone();
    assert_eq!(held["risk"], "destructive");
    assert_eq!(cut_ids(&mut c), vec![cut.clone()], "nothing lifted before approval");
    // Approval without presence: refused. With presence for this digest: lifted.
    let path = format!("/heart/v1/actions/{}/decision", held["id"].as_str().unwrap());
    assert_eq!(post(&mut c, &path, &json!({"decision": "approve"}), second_person(), T0).status, 403);
    let mut me = second_person();
    me.presence = held["digest"].as_str().map(ToString::to_string);
    let r = post(&mut c, &path, &json!({"decision": "approve"}), me, T0 + SEC);
    assert!(r.status < 300, "{}", String::from_utf8_lossy(&r.body));
    // Complete: held for its cooling-off of an hour (rule 13.1).
    assert_eq!(cut_ids(&mut c), vec![cut.clone()]);
    assert_eq!(brain(&mut c)["cuts"].as_array().map(Vec::len), Some(1));
    c.brain_clock_add(HOUR);
    assert!(cut_ids(&mut c).is_empty());
    leased(&mut c, &cc, T0 + SEC, 300, &["explain"]);
    assert_eq!(c.brain_state(), "leased");
    // A bad lift is refused before anyone is asked.
    let r = post(
        &mut c,
        "/heart/v1/brain/lift",
        &cc.lift_by(&key(99), &uid(4, 2), &uid(2, 9), DEV, 0, "command-center", T0, json!({})),
        person(),
        T0,
    );
    assert!(r.status == 403 || r.status == 404, "{}", r.status);
}

/// The system's own `offline-ended` cut records a timer, not a judgement:
/// the Command Center's lift key alone lifts it at once (rule 13.1).
/// Rules: API-7.4.13.1
#[test]
fn post_brain_lift_runs_at_once_when_no_owner_is_needed() {
    let cc = Cc::default();
    let mut c = core(&cc);
    c.brain_own_cut(&uid(2, 99), "offline-ended").unwrap();
    let cut = cut_ids(&mut c)[0].clone();
    let r = post(&mut c, "/heart/v1/brain/lift", &cc.lift(&uid(4, 1), &cut, DEV, T0), person(), T0);
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert!(cut_ids(&mut c).is_empty());
}

#[test]
fn a_lift_that_needs_the_owner_in_a_renewal_reply_waits_and_the_owner_approves_it() {
    let cc = Cc::default();
    let mut c = core(&cc);
    let r = c.brain_renewal();
    let cut = uid(2, 1);
    // The reply carries the cut the device lacked, a lift, and a lease.
    let reply0 = json!({"cuts": [cc.cut(&cut, T0)], "lifts": [], "lease": cc.lease(&r, &uid(1, 1), T0, 300, &["explain"], json!({}))});
    assert!(c.brain_reply(&reply0, T0).unwrap_err().contains("epoch"), "the lease was signed for the old epoch");
    assert_eq!(cut_ids(&mut c), vec![cut.clone()]);
    let lift = cc.lift(&uid(4, 1), &cut, DEV, T0);
    let r = c.brain_renewal();
    let reply =
        json!({"cuts": [], "lifts": [lift], "lease": cc.lease(&r, &uid(1, 2), T0, 300, &["explain"], json!({}))});
    c.brain_reply(&reply, T0).unwrap();
    assert_eq!(brain(&mut c)["pendingLifts"], json!([{"id": uid(4, 1), "cut": cut}]));
    assert_eq!(c.brain_state(), "brainless");
    let (body, me) = with_proof(&lift, "POST /heart/v1/brain/lift", "5d0c1e2f-3a4b-4c5d-8e6f-7a8b9c0d1e31");
    let r = post(&mut c, "/heart/v1/brain/lift", &body, me, T0);
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert_eq!(r.json()["data"]["result"]["coolingSec"], 3600, "complete: held for its cooling-off");
    assert_eq!(cut_ids(&mut c), vec![cut.clone()]);
    // The renewal shows the time left on the held Lift.
    assert_eq!(c.brain_renewal()["cuts"][0]["cooling"], 3600);
    c.brain_clock_add(HOUR);
    assert!(cut_ids(&mut c).is_empty());
    leased(&mut c, &cc, T0 + SEC, 300, &["explain"]);
    assert_eq!(c.brain_state(), "leased");
}

/// A person's request with proof of presence for the Action it creates.
fn with_proof(body: &Value, operation: &str, id: &str) -> (Value, Caller) {
    let canon = json!({"system": SYS, "id": id, "operation": operation, "arguments": body, "physical": false});
    let mut me = person();
    me.presence = Some(heart_core::brain::digest(&canon));
    let mut body = body.clone();
    body["actionId"] = json!(id);
    (body, me)
}

// ================================================================ auto mode

fn offline_lease(c: &mut Core, cc: &Cc, now: u64) {
    let extra = json!({"offline": {"maxSec": 120, "uses": ["explain", "plan"], "stepDown": [{"afterSec": 30, "uses": ["explain"]}]}});
    let r = c.brain_renewal();
    c.brain_lease(&cc.lease(&r, &uid(1, now / SEC), now, 60, &["explain", "plan", "propose"], extra), now).unwrap();
}

fn put_offline(c: &mut Core, body: &Value, caller: Caller) -> heart_core::Response {
    match c.api(Request::json("PUT", "/heart/v1/brain/offline", body, caller), T0) {
        Step::Done(r) => r,
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
    }
}

/// Rules: API-7.4.19.1, API-7.4.19.3, Part6-6.2.7
#[test]
fn auto_mode_is_the_owners_decision_narrows_with_time_and_ends_with_a_cut_of_its_own() {
    let cc = Cc::default();
    let mut c = core_with(&cc, false, 600);
    // Brainless (no lease yet): an AI's request is refused outright, not held
    // for a person (HC 16.15.2(5), owner decision 9 Dec 2026; was 202).
    assert_eq!(put_offline(&mut c, &json!({"enabled": true, "maxSec": 120}), agent()).status, 409);
    assert_eq!(put_offline(&mut c, &json!({"enabled": true, "maxSec": 9999}), person()).status, 422);
    let (body, me) = with_proof(
        &json!({"enabled": true, "maxSec": 120}),
        "PUT /heart/v1/brain/offline",
        "00000001-0000-4000-8000-0000000000aa",
    );
    assert!(put_offline(&mut c, &body, me).status < 300);
    assert_eq!(brain(&mut c)["offline"]["enabled"], true);
    offline_lease(&mut c, &cc, T0);
    c.brain_link(false, T0 + 40 * SEC);
    c.tick(T0 + 61 * SEC);
    let b = brain_at(&mut c, T0 + 61 * SEC);
    assert_eq!(b["state"], "offline");
    assert_eq!(b["offline"]["uses"], json!(["explain", "plan"]));
    c.tick(T0 + 95 * SEC);
    assert_eq!(brain_at(&mut c, T0 + 95 * SEC)["offline"]["uses"], json!(["explain"]));
    c.tick(T0 + 181 * SEC);
    let b = brain_at(&mut c, T0 + 181 * SEC);
    assert_eq!((b["state"].as_str(), b["why"].as_str()), (Some("brainless"), Some("offline-ended")));
    assert_eq!(b["cuts"][0]["by"], "self", "the end of auto mode is a cut, lifted by the Command Center");
}

/// Rules: API-7.4.19.5, API-7.4.21, Part6-6.2.6, Part6-6.2.7
#[test]
fn reconnecting_ends_auto_mode_before_the_brain_is_used_again() {
    let cc = Cc::default();
    let mut c = core_with(&cc, false, 600);
    let (body, me) =
        with_proof(&json!({"enabled": true}), "PUT /heart/v1/brain/offline", "00000002-0000-4000-8000-0000000000aa");
    assert!(put_offline(&mut c, &body, me).status < 300);
    offline_lease(&mut c, &cc, T0);
    c.brain_link(false, T0 + 40 * SEC);
    c.tick(T0 + 61 * SEC);
    assert_eq!(brain_at(&mut c, T0 + 61 * SEC)["state"], "offline");
    c.brain_link(true, T0 + 70 * SEC);
    assert_eq!(brain_at(&mut c, T0 + 70 * SEC)["state"], "brainless");
    leased(&mut c, &cc, T0 + 71 * SEC, 60, &["explain"]);
    assert_eq!(c.brain_state(), "brainless", "the offline-ended cut needs its lift");
}

/// Rules: API-7.4.19.1, API-7.4.19.2, Part6-6.2.7
#[test]
fn without_the_link_lost_or_the_owners_consent_there_is_no_auto_mode() {
    let cc = Cc::default();
    let mut c = core_with(&cc, false, 600);
    offline_lease(&mut c, &cc, T0);
    c.brain_link(false, T0 + 40 * SEC);
    c.tick(T0 + 61 * SEC);
    assert_eq!(brain_at(&mut c, T0 + 61 * SEC)["state"], "brainless");
    assert_eq!(put_offline(&mut c, &json!({"enabled": false}), agent()).status, 200);
}

/// Takes a lease whose `offline` block is `offline` and loses the link, so
/// the system is in auto mode at `T0 + 61 s`; returns the lease ID.
fn auto_mode_with(c: &mut Core, cc: &Cc, offline: Value, proof: &str) -> String {
    let (body, me) = with_proof(&json!({"enabled": true}), "PUT /heart/v1/brain/offline", proof);
    assert!(put_offline(c, &body, me).status < 300);
    let r = c.brain_renewal();
    c.brain_lease(&cc.lease(&r, &uid(1, 1), T0, 60, &["propose"], json!({"offline": offline})), T0).unwrap();
    let lease = lease_id(c);
    c.brain_link(false, T0 + 40 * SEC);
    c.tick(T0 + 61 * SEC);
    assert_eq!(brain_at(c, T0 + 61 * SEC)["state"], "offline");
    lease
}

/// The Card's named offline envelopes (`card.brain.offline.envelopes`):
/// `tunnel` narrows the ramp rate to 1.5 to 2.5, a step of at most 0.5;
/// `mine` names another target only.
fn core_with_envelopes(cc: &Cc) -> Core {
    let named = json!({
        "tunnel": {RAMP: {"arguments": {"ramp_rate": {"min": 1.5, "max": 2.5, "maxStep": 0.5}}}},
        "mine": {"com.example.aircon.set_fan": {"arguments": {"speed": {"min": 1, "max": 2}}}},
        "once": {RAMP: {"arguments": {"ramp_rate": {"min": 1.0, "max": 3.0}}, "maxPerDay": 0}},
    });
    core_full(cc, false, false, &["all"], json!({"offline": {"maxSec": 600, "envelopes": named}}))
}

/// The status of an offline Proposal of ramp rate `value` in auto mode
/// under a lease whose `offline` block is `offline`.
fn offline_status(cc: &Cc, offline: Value, value: f64, proof: &str) -> Value {
    let mut c = core_with_envelopes(cc);
    let lease = auto_mode_with(&mut c, cc, offline, proof);
    let consultation = c.consultation("hvac.overshoot", &["room.temperature"], &[RAMP], 600);
    let p = cc.answer_for(&cc.answer, &proposal(P1, value), &lease, &consultation, T0);
    let action = c.propose(&p, T0 + 61 * SEC).expect("the Proposal is taken");
    get(&mut c, &format!("/heart/v1/actions/{action}"), T0 + 61 * SEC)["data"]["status"].clone()
}

/// Rule 19.4: offline Proposals pass the tighter envelopes named by
/// `offline.envelope`, which the Card defines in
/// `card.brain.offline.envelopes`. In auto mode an allowlisted Proposal
/// runs by itself only inside both the allowlist's envelope (1 to 3, a
/// step of at most 1) and the named envelope's entry for its target; a
/// name the Card does not define, a named envelope with no entry for the
/// target, or one whose limits are used up, waits for a person. A lease
/// that names none keeps the allowlist's envelope.
/// Rules: API-7.4.19.4 (P6-BRAIN-OFFLINE-ENVELOPE)
#[test]
fn an_offline_proposal_outside_the_offline_envelope_never_runs_by_itself() {
    let cc = Cc::default();
    let off = |name: Option<&str>| {
        let mut o = json!({"maxSec": 120, "uses": ["propose"]});
        if let Some(n) = name {
            o["envelope"] = json!(n);
        }
        o
    };
    let waits = json!("awaiting-approval");
    let inside = offline_status(&cc, off(Some("tunnel")), 2.4, "00000006-0000-4000-8000-0000000000aa");
    assert_ne!(inside, waits, "2.4 is inside both envelopes: it runs by itself");
    let outside = offline_status(&cc, off(Some("tunnel")), 2.9, "00000006-0000-4000-8000-0000000000ab");
    assert_eq!(outside, waits, "2.9 is inside the allowlist's envelope, outside tunnel: it waits for a person");
    let undefined = offline_status(&cc, off(Some("cave")), 2.4, "00000006-0000-4000-8000-0000000000ac");
    assert_eq!(undefined, waits, "the Card defines no envelope cave: it waits for a person");
    let no_entry = offline_status(&cc, off(Some("mine")), 2.4, "00000006-0000-4000-8000-0000000000ad");
    assert_eq!(no_entry, waits, "mine has no entry for the ramp rate: it waits for a person");
    let used_up = offline_status(&cc, off(Some("once")), 2.4, "00000006-0000-4000-8000-0000000000ae");
    assert_eq!(used_up, waits, "once allows no automatic change a day: it waits for a person");
    let none = offline_status(&cc, off(None), 2.9, "00000007-0000-4000-8000-0000000000aa");
    assert_ne!(none, waits, "with no offline envelope named, the allowlist's own envelope applies");
}

/// On line a lease's `offline.envelope` changes nothing: the named
/// envelope applies only in auto mode.
/// Rules: API-7.4.19.4 (P6-BRAIN-OFFLINE-ENVELOPE)
#[test]
fn a_named_offline_envelope_does_not_narrow_on_line_proposals() {
    let cc = Cc::default();
    let mut c = core_with_envelopes(&cc);
    let r = c.brain_renewal();
    let extra = json!({"offline": {"maxSec": 120, "uses": ["propose"], "envelope": "tunnel"}});
    c.brain_lease(&cc.lease(&r, &uid(1, 1), T0, 60, &["propose"], extra), T0).unwrap();
    let p = good_proposal(&mut c, &cc, P1, 2.9);
    let action = c.propose(&p, T0).unwrap();
    assert_ne!(get(&mut c, &format!("/heart/v1/actions/{action}"), T0)["data"]["status"], "awaiting-approval");
}

/// `card.brain.offline.envelopes` is checked at start-up: a malformed
/// named envelope stops the system, it is never read as no limit (the
/// first, well formed, starts).
/// Rules: API-7.4.19.4 (P6-BRAIN-OFFLINE-ENVELOPE)
#[test]
fn a_card_with_a_malformed_named_offline_envelope_does_not_start() {
    let cc = Cc::default();
    for (i, bad) in [
        json!({"tunnel": {RAMP: {"arguments": {"ramp_rate": {"min": 1, "max": 2}}}}}),
        json!([]),
        json!({"Tunnel": {RAMP: {"arguments": {"ramp_rate": {"min": 1, "max": 2}}}}}),
        json!({"tunnel": {}}),
        json!({"tunnel": {RAMP: {"arguments": {}}}}),
        json!({"tunnel": {RAMP: {"arguments": {"ramp_rate": {"min": 3, "max": 2}}}}}),
        json!({"tunnel": {RAMP: {"arguments": {"ramp_rate": {"min": 1, "max": 2, "maxStep": 0}}}}}),
        json!({"tunnel": {RAMP: {"arguments": {"ramp_rate": {"min": 1, "max": 2}}, "extra": 1}}}),
    ]
    .into_iter()
    .enumerate()
    {
        let mut cfg = Config::example();
        cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain"]);
        cfg.card["labels"] = json!({"fleet": FLEET});
        let mut brain = cc.card_brain(false, &["all"]);
        merge(&mut brain, json!({"offline": {"maxSec": 600, "envelopes": bad}}));
        cfg.card["brain"] = brain;
        assert_eq!(Core::new(cfg, [3; 32], T0).is_ok(), i == 0, "envelopes {bad} (only the first is well formed)");
    }
}

/// `offline.envelope` is a name (brain-lease schema): a lease that puts an
/// envelope object there, or a name of another shape, is refused.
/// Rules: API-7.4.19.4 (P6-BRAIN-OFFLINE-ENVELOPE)
#[test]
fn a_lease_whose_offline_envelope_is_not_a_name_is_refused() {
    let cc = Cc::default();
    for bad in [json!({"arguments": {"ramp_rate": {"min": 1, "max": 2}}}), json!("Tunnel"), json!(""), json!("-x")] {
        let mut c = core_with(&cc, false, 600);
        let r = c.brain_renewal();
        let extra = json!({"offline": {"maxSec": 120, "uses": ["propose"], "envelope": bad}});
        assert!(c.brain_lease(&cc.lease(&r, &uid(1, 1), T0, 60, &["propose"], extra), T0).is_err(), "envelope {bad}");
    }
}

/// Rule 19.4: a `hazardous` target is never proposed offline. On line the
/// brain's Proposal on a hazardous target waits for a person (then arm and
/// fire); in auto mode it is refused.
/// Rules: API-7.4.19.4
#[test]
fn a_hazardous_target_is_never_proposed_in_auto_mode() {
    let cc = Cc::default();
    let hazardous = |c: &mut Core| {
        let mut cap = ramp(true);
        cap["risk"] = json!("hazardous");
        let mut cfg = Config::example();
        cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain", "safety"]);
        cfg.card["labels"] = json!({"fleet": FLEET});
        cfg.card["profiles"] = json!(["greenhouse"]);
        let mut brain = cc.card_brain(false, &["all"]);
        merge(&mut brain, json!({"offline": {"maxSec": 600}}));
        cfg.card["brain"] = brain;
        cfg.custom = vec![cap];
        cfg.model = true;
        cfg.autonomy_level = 5;
        *c = Core::new(cfg, [3; 32], T0).unwrap();
        c.setting(RAMP, &json!({"ramp_rate": 2.0}), T0);
    };
    let mut c = core_with(&cc, false, 600);
    hazardous(&mut c);
    leased(&mut c, &cc, T0, 60, &["propose"]);
    let online = good_proposal(&mut c, &cc, P1, 2.5);
    let action = c.propose(&online, T0).expect("on line it waits for a person");
    assert_eq!(get(&mut c, &format!("/heart/v1/actions/{action}"), T0)["data"]["status"], "awaiting-approval");

    let mut c = core_with(&cc, false, 600);
    hazardous(&mut c);
    let lease = auto_mode_with(
        &mut c,
        &cc,
        json!({"maxSec": 120, "uses": ["propose"]}),
        "00000008-0000-4000-8000-0000000000aa",
    );
    let consultation = c.consultation("hvac.overshoot", &["room.temperature"], &[RAMP], 600);
    let offline = cc.answer_for(&cc.answer, &proposal(P2, 2.5), &lease, &consultation, T0);
    let refused = c.propose(&offline, T0 + 61 * SEC).unwrap_err();
    assert_eq!((refused.status, refused.code), (403, "capability-not-allowed"), "{}", refused.detail);
}

/// Turning auto mode on is the owner's, in person: a request without
/// proof of presence, or with a proof over another body, waits for
/// approval and changes nothing.
/// Rules: API-7.4.19.1
#[test]
fn turning_auto_mode_on_needs_the_owners_proof_of_presence_over_that_very_body() {
    let cc = Cc::default();
    let mut c = core_with(&cc, false, 600);
    let r = put_offline(&mut c, &json!({"enabled": true, "maxSec": 120}), person());
    assert_eq!(r.status, 202, "{}", String::from_utf8_lossy(&r.body));
    assert_eq!(brain(&mut c)["offline"]["enabled"], false);
    let (mut other, me) = with_proof(
        &json!({"enabled": true, "maxSec": 60}),
        "PUT /heart/v1/brain/offline",
        "00000003-0000-4000-8000-0000000000aa",
    );
    other["maxSec"] = json!(120);
    assert!(put_offline(&mut c, &other, me).status >= 300, "a proof over another body");
    assert_eq!(brain(&mut c)["offline"]["enabled"], false);
    let (body, me) = with_proof(
        &json!({"enabled": true, "maxSec": 120}),
        "PUT /heart/v1/brain/offline",
        "00000004-0000-4000-8000-0000000000aa",
    );
    assert!(put_offline(&mut c, &body, me).status < 300);
    assert_eq!(brain(&mut c)["offline"]["enabled"], true);
}

/// At the first contact after auto mode the system renews before the
/// brain is consulted again: its renewal carries the cut that ended auto
/// mode, and the reply's cuts made meanwhile are applied before its lease.
/// Rules: API-7.4.19.5
#[test]
fn after_reconnecting_the_renewal_comes_first_and_its_reply_carries_the_cuts_made_meanwhile() {
    let cc = Cc::default();
    let mut c = core_with(&cc, false, 600);
    let (body, me) =
        with_proof(&json!({"enabled": true}), "PUT /heart/v1/brain/offline", "00000005-0000-4000-8000-0000000000aa");
    assert!(put_offline(&mut c, &body, me).status < 300);
    offline_lease(&mut c, &cc, T0);
    c.brain_link(false, T0 + 40 * SEC);
    c.tick(T0 + 61 * SEC);
    assert_eq!(brain_at(&mut c, T0 + 61 * SEC)["state"], "offline");
    c.brain_link(true, T0 + 70 * SEC);
    assert!(c.brain_consult(&model(), "explain").is_err(), "not consulted before the renewal");
    let r = c.brain_renewal();
    let ended: Vec<&Value> = r["cuts"].as_array().unwrap().iter().filter(|x| x["by"] == "self").collect();
    assert_eq!(ended.len(), 1, "the renewal carries the cut that ended auto mode: {r}");
    let meanwhile = uid(2, 9);
    let reply = json!({"cuts": [cc.cut(&meanwhile, T0 + 50 * SEC)], "lifts": [], "lease": cc.lease(&r, &uid(1, 9), T0 + 71 * SEC, 60, &["explain"], json!({}))});
    assert!(c.brain_reply(&reply, T0 + 71 * SEC).is_err(), "the lease was signed before the cut made meanwhile");
    assert!(cut_ids(&mut c).contains(&meanwhile));
    assert_eq!(c.brain_state(), "brainless");
    assert!(c.brain_consult(&model(), "explain").is_err());
}

/// Rules: API-7.4.19.1
#[test]
fn heart_tend_turns_auto_mode_off_and_only_heart_admin_turns_it_on() {
    let cc = Cc::default();
    let mut c = core_with(&cc, false, 600);
    let mut tender = person();
    tender.scopes = vec!["heart.read".to_string(), "heart.tend".to_string()];
    assert_eq!(put_offline(&mut c, &json!({"enabled": false}), tender.clone()).status, 200);
    let r = put_offline(&mut c, &json!({"enabled": true, "maxSec": 120}), tender);
    assert_eq!((r.status, r.json()["code"].clone()), (403, json!("insufficient-clearance")));
    let mut admin = person();
    admin.scopes = vec!["heart.read".to_string(), "heart.admin".to_string()];
    assert_eq!(put_offline(&mut c, &json!({"enabled": false}), admin.clone()).status, 200);
    assert_eq!(put_offline(&mut c, &json!({"enabled": true, "maxSec": 120}), admin).status, 202);
}

// ================================================================ moving

#[test]
fn moving_to_another_command_center_is_the_owners_and_its_lift_pins_it() {
    let cc = Cc::default();
    let mut next = Cc::default();
    for (i, k) in
        [&mut next.lease, &mut next.cut, &mut next.lift, &mut next.answer, &mut next.decision].into_iter().enumerate()
    {
        *k = key(60 + i as u8);
    }
    let mut c = core(&cc);
    leased(&mut c, &cc, T0, 60, &["explain"]);
    let body = json!({"url": "https://cc.new.example", "keys": next.keys(), "reason": "Our own Command Center"});
    let put = |c: &mut Core, body: &Value, caller: Caller| match c
        .api(Request::json("PUT", "/heart/v1/brain/command-center", body, caller), T0)
    {
        Step::Done(r) => r,
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
    };
    assert_eq!(put(&mut c, &body, agent()).status, 403);
    assert_eq!(put(&mut c, &body, person()).status, 202);
    assert_eq!(brain(&mut c)["state"], "leased", "nothing moved before approval");
    assert_eq!(put(&mut c, &json!({"url": "https://cc.example.com", "keys": cc.keys()}), person()).status, 409);
    assert_eq!(put(&mut c, &json!({"url": "http://cc.new.example", "keys": next.keys()}), person()).status, 400);
    assert_eq!(put(&mut c, &json!({"url": "https://cc.new.example", "keys": {"lease": "x"}}), person()).status, 400);
    let (proved, me) = with_proof(&body, "PUT /heart/v1/brain/command-center", "5d0c1e2f-3a4b-4c5d-8e6f-7a8b9c0d1e21");
    let r = put(&mut c, &proved, me);
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    let b = brain(&mut c);
    assert_eq!((b["state"].as_str(), b["why"].as_str()), (Some("brainless"), Some("moving")), "{b}");
    assert_eq!(b["cuts"][0]["by"], "self");
    assert_eq!(b["commandCenterNext"]["url"], "https://cc.new.example");
    assert_eq!(b["commandCenter"]["keys"], cc.keys(), "the old pins stay until the move's lift");
    assert_eq!(c.command_center().as_deref(), Some("https://cc.new.example"));
    let moving = cut_ids(&mut c)[0].clone();
    // The old Command Center's cut key still lowers risk; its lift key cannot end the move.
    c.brain_signal(&cc.cut_by(&cc.cut, &uid(2, 7), "autonomy-stop", DEV, T0, json!({})), T0).unwrap();
    assert!(c.brain_lift(&cc.lift(&uid(4, 1), &moving, DEV, T0), true).is_err());
    // The new Command Center's lift ends it and pins its keys.
    assert_eq!(c.brain_lift(&next.lift(&uid(4, 2), &moving, DEV, T0), false), Ok("lifted"));
    let b = brain(&mut c);
    assert_eq!(b["commandCenter"], json!({"url": "https://cc.new.example", "keys": next.keys()}));
    assert!(b.get("commandCenterNext").is_none());
    leased(&mut c, &next, T0 + SEC, 60, &["explain"]);
    assert_eq!(c.brain_state(), "leased");
    // From now on the old keys sign nothing the system accepts.
    assert_eq!(c.brain_signal(&cc.cut(&uid(2, 8), T0), T0).unwrap_err().0, 403);
    assert!(lease_at(&mut c, &cc, 9, T0 + 2 * SEC, 60, &["explain"]).is_err());
    let saved = c.snapshot();
    let mut again = core(&cc);
    again.restore(&saved).unwrap();
    assert_eq!(brain(&mut again)["commandCenter"]["keys"], next.keys());
}

/// P6-MOVE-CC (HC 14.7.4(45)(b), (c); API Standard 7.4 rule 18): while
/// the move's `moving` cut stands, the old Command Center's cut key stays
/// pinned for cuts only. A lease signed by the old lease key, answering a
/// fresh renewal nonce, is refused as an error (a key no longer pinned for
/// leases), never a forgery; the new Command Center's lease is accepted but
/// the brain stays off until the new Command Center's Lift of the move pins
/// its keys. After that the old cut key cuts nothing.
#[test]
fn p6_move_cc_an_old_key_lease_with_a_fresh_nonce_is_refused_while_moving() {
    let cc = Cc::default();
    let mut next = Cc::default();
    for (i, k) in
        [&mut next.lease, &mut next.cut, &mut next.lift, &mut next.answer, &mut next.decision].into_iter().enumerate()
    {
        *k = key(70 + i as u8);
    }
    let mut c = core(&cc);
    leased(&mut c, &cc, T0, 60, &["explain"]);
    let body = json!({"url": "https://cc.new.example", "keys": next.keys()});
    let (proved, me) = with_proof(&body, "PUT /heart/v1/brain/command-center", "5d0c1e2f-3a4b-4c5d-8e6f-7a8b9c0d1e31");
    let Step::Done(r) = c.api(Request::json("PUT", "/heart/v1/brain/command-center", &proved, me), T0) else {
        panic!()
    };
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    let moving = cut_ids(&mut c)[0].clone();
    let forged = |c: &Core| c.brain_switch_state()["forged"]["lease"].as_u64().unwrap_or(0);
    // The old lease key, on a fresh nonce and the current epoch: refused.
    let e = lease_at(&mut c, &cc, 2, T0 + SEC, 60, &["explain"]).unwrap_err();
    assert!(e.contains("old Command Center"), "{e}");
    assert_eq!(forged(&c), 0, "a key no longer pinned for leases is an error, not a forgery");
    // The old cut key still cuts while moving.
    c.brain_signal(&cc.cut_by(&cc.cut, &uid(2, 7), "autonomy-stop", DEV, T0, json!({})), T0).unwrap();
    // The new Command Center's lease is accepted, but the move's cut stands.
    lease_at(&mut c, &next, 3, T0 + 2 * SEC, 60, &["explain"]).unwrap();
    assert_eq!(brain(&mut c)["state"], "brainless");
    assert_eq!(brain(&mut c)["commandCenter"]["keys"], cc.keys(), "the old keys stay pinned until the Lift");
    // The old key's lease is still refused after the new one came.
    assert!(lease_at(&mut c, &cc, 4, T0 + 3 * SEC, 60, &["explain"]).is_err());
    // And the old cut key still cuts until the move's Lift.
    c.brain_signal(&cc.cut(&uid(2, 8), T0 + 3 * SEC), T0 + 3 * SEC).unwrap();
    assert_eq!(c.brain_lift(&next.lift(&uid(4, 2), &moving, DEV, T0), false), Ok("lifted"));
    assert_eq!(brain(&mut c)["commandCenter"]["keys"], next.keys());
    // From now on the old cut key cuts nothing.
    assert_eq!(c.brain_signal(&cc.cut(&uid(2, 9), T0 + 4 * SEC), T0 + 4 * SEC).unwrap_err().0, 403);
    assert!(lease_at(&mut c, &cc, 5, T0 + 4 * SEC, 60, &["explain"]).is_err());
}

// ================================================================ with a root: certificates

/// With a root, only a key certified for leases, in the log, whose
/// window holds issuedAt and is at most 24 h, signs a lease.
#[test]
fn with_a_root_only_a_certified_logged_key_signs_a_lease() {
    let mut cc = Cc::default();
    let signer = cc.lease.clone();
    let mut c = core_full(&cc, false, true, &["all"], json!({}));
    let scope = format!("owner:{OWNER}");
    let try_lease = |c: &mut Core, cc: &Cc, cert: Value, n: u64, scope: &str| {
        let r = c.brain_renewal();
        let mut body = cc.lease_raw(
            &signer,
            r["nonce"].as_str().unwrap(),
            0,
            &uid(1, n),
            T0,
            300,
            &["explain"],
            json!({"scope": scope}),
        );
        body["certificate"] = cert;
        c.brain_lease(&body, T0)
    };
    // The Command Center's pinned key with no certificate.
    let r = c.brain_renewal();
    assert!(c.brain_lease(&cc.lease(&r, &uid(1, 1), T0, 300, &["explain"], json!({"scope": scope})), T0).is_err());
    let good = cc.certificate(&signer, &["lease"], &[&scope], T0 - HOUR, T0 + HOUR);
    let mut not_root = good.clone();
    not_root["signature"] = json!(sign_as(&cc.authority, "certificate", &good["certificate"]));
    let too_long = cc.certificate(&signer, &["lease"], &[&scope], T0 - HOUR, T0 + DAY);
    let expired = cc.certificate(&signer, &["lease"], &[&scope], T0 - 3 * HOUR, T0 - HOUR);
    let for_cuts = cc.certificate(&signer, &["cut"], &[&scope], T0 - HOUR, T0 + HOUR);
    let mut unlogged = good.clone();
    unlogged["log"]["entry"]["certificate"]["certificate"]["scopes"] = json!(["all"]);
    let mut no_log = good.clone();
    no_log.as_object_mut().unwrap().remove("log");
    for (n, (cert, s, why)) in [
        (not_root, scope.as_str(), "not signed by the root"),
        (too_long, &scope, "longer than 24 h"),
        (expired, &scope, "expired"),
        (for_cuts, &scope, "not for leases"),
        (good.clone(), "owner:other", "another scope"),
        (unlogged, &scope, "the log holds another certificate"),
        (no_log, &scope, "not in the log"),
    ]
    .into_iter()
    .enumerate()
    {
        assert!(try_lease(&mut c, &cc, cert, 10 + n as u64, s).is_err(), "{why}");
    }
    try_lease(&mut c, &cc, good, 2, &scope).unwrap();
    assert_eq!(c.brain_state(), "leased");
}

/// With a root, the Command Center's lift key counts only under a
/// certificate for `lift` (7.4 rule 16).
#[test]
fn with_a_root_the_lift_key_needs_its_certificate() {
    let mut cc = Cc::default();
    let mut c = rooted(&cc);
    let cut = uid(2, 1);
    c.brain_signal(&cc.cut_certified(&cut, T0), T0).unwrap();
    let bare = cc.lift(&uid(4, 1), &cut, DEV, T0);
    assert!(c.brain_lift(&bare, true).is_err(), "no certificate");
    let lift_key = cc.lift.clone();
    let mut wrong = bare.clone();
    wrong["certificate"] = cc.certificate(&lift_key, &["lease"], &["all"], T0 - HOUR, T0 + HOUR);
    assert!(c.brain_lift(&wrong, true).is_err(), "a certificate for leases");
    let mut good = bare;
    good["certificate"] = cc.certificate(&lift_key, &["lift"], &["all"], T0 - HOUR, T0 + HOUR);
    // Under a root a Lift beyond the owner's own waits for its log proof
    // (rule 10.6): without it, or under a head over an hour old, 202.
    let e = c.brain_lift(&good, true).unwrap_err();
    assert_eq!((e.0, e.1), (202, switch::PROOF_STALE), "no liftLog");
    let stale = cc.log_lift(good.clone(), T0 - 2 * HOUR);
    let e = c.brain_lift(&stale, true).unwrap_err();
    assert_eq!((e.0, e.1), (202, switch::PROOF_STALE), "a stale liftLog");
    let mut other = cc.log_lift(good.clone(), T0);
    other["liftLog"]["entry"]["cut"] = json!(uid(2, 9));
    assert_eq!(c.brain_lift(&other, true).unwrap_err().0, 403, "the entry of another cut does not verify");
    let good = cc.log_lift(good, T0);
    assert_eq!(c.brain_lift(&good, true), Ok("held"));
}

/// A certified cut key is held to its certificate's scopes.
#[test]
fn a_certified_cut_key_cuts_only_within_its_scopes() {
    let mut cc = Cc::default();
    let mut c = rooted(&cc);
    let k = key(41);
    let cert = cc.certificate(&k, &["cut"], &["device:org.example.other"], T0 - HOUR, T0 + HOUR);
    let mut w = cc.cut_by(&k, &uid(2, 1), "brain-off", DEV, T0, json!({}));
    w["certificate"] = cert.clone();
    assert_eq!(c.brain_signal(&w, T0).unwrap_err().0, 403);
    let mut w = cc.cut_by(&k, &uid(2, 2), "brain-off", "device:org.example.other", T0, json!({}));
    w["certificate"] = cert;
    assert_eq!(c.brain_signal(&w, T0).unwrap_err().0, 403);
    let mine = cc.certificate(&k, &["cut"], &[DEV], T0 - HOUR, T0 + HOUR);
    let mut w = cc.cut_by(&k, &uid(2, 3), "brain-off", DEV, T0, json!({}));
    w["certificate"] = mine;
    c.brain_signal(&w, T0).unwrap();
    assert_eq!(c.brain_state(), "brainless");
}

// ================================================================ the judge, directly

#[test]
fn check_lift_names_one_cut_and_removes_only_it() {
    let cc = Cc::default();
    let pins = pins_of(&cc, false);
    let mut set = CutSet::default();
    // Three signers: without a root each has one cut here per 30 days
    // but the owner.
    for (n, k) in [(1, &cc.cut), (2, &cc.authority), (3, &cc.owner)] {
        set.apply_cut(&pins, &facts(), &cc.cut_by(k, &uid(2, n), "brain-off", DEV, T0, json!({})), 0).unwrap();
    }
    let mut l = cc.lift(&uid(4, 1), &uid(2, 2), DEV, T0);
    l["ownerSignature"] = json!(sign_as(&cc.owner, "lift", &l["lift"]));
    assert_eq!(set.check_lift(&pins, &facts(), &l, false, 0), Ok(LiftCheck::Hold(uid(2, 2), switch::COOLING_MS)));
    assert_eq!(set.hold(&uid(2, 2), &l, switch::COOLING_MS), 3600);
    assert_eq!(
        set.check_lift(&pins, &facts(), &l, false, 0),
        Ok(LiftCheck::Cooling(3600)),
        "a copy of a held Lift changes nothing"
    );
    set.elapse(HOUR);
    assert_eq!(set.cuts.iter().map(|c| c.id.clone()).collect::<Vec<_>>(), vec![uid(2, 1), uid(2, 3)]);
    assert_eq!(set.epoch, 3);
    assert_eq!(set.check_lift(&pins, &facts(), &cc.lift(&uid(4, 2), &uid(2, 9), DEV, T0), true, 0).unwrap_err().0, 404);
    // The cut set is keyed by ID: another signer's cut whose ID is in force
    // is refused, and its ID not recorded, so it applies once that cut is
    // lifted (rule 9.4).
    let owners = cc.cut_by(&cc.owner, &uid(2, 1), "brain-off", DEV, T0, json!({}));
    assert_eq!(set.apply_cut(&pins, &facts(), &owners, 0).unwrap_err().0, 409);
    assert_eq!(set.cuts.iter().filter(|c| c.id == uid(2, 1)).count(), 1);
    assert_eq!(set.cuts[0].role, "command-center");
    let mut l = cc.lift(&uid(4, 3), &uid(2, 1), DEV, T0);
    l["ownerSignature"] = json!(sign_as(&cc.owner, "lift", &l["lift"]));
    set.check_lift(&pins, &facts(), &l, false, 0).unwrap();
    set.lift(&uid(2, 1), &l);
    assert!(
        matches!(set.apply_cut(&pins, &facts(), &owners, 0), Ok(switch::Applied::Cut(_))),
        "its ID was not recorded"
    );
}

// ================================================================ shapes, drills and certificates

/// `by` names the signer; only an authority broadcasts, for at
/// most 7 days; signed objects hold integers only.
#[test]
fn cut_shapes_by_and_broadcasts() {
    let cc = Cc::default();
    let mut c = core(&cc);
    let by = |k: &ed25519_dalek::SigningKey, n: u64, by: &str| {
        cc.cut_by(k, &uid(2, n), "brain-off", DEV, T0, json!({"by": by}))
    };
    assert_eq!(c.brain_signal(&by(&cc.cut, 1, "owner"), T0).unwrap_err().0, 403);
    assert_eq!(c.brain_signal(&by(&cc.authority, 2, "command-center"), T0).unwrap_err().0, 403);
    assert_eq!(c.brain_signal(&by(&cc.authority, 3, "root"), T0).unwrap_err().0, 403);
    assert_eq!(c.brain_signal(&by(&cc.cut, 4, "lease-signer"), T0).unwrap_err().0, 400);
    let from_cc =
        cc.cut_by(&cc.cut, &uid(2, 5), "brain-off", "all", T0, json!({"broadcast": {"notAfter": rfc(T0 + DAY)}}));
    assert_eq!(c.brain_signal(&from_cc, T0).unwrap_err().0, 403, "only an authority or the root broadcasts");
    let long = cc.cut_by(
        &cc.authority,
        &uid(2, 6),
        "brain-off",
        "all",
        T0,
        json!({"broadcast": {"notAfter": rfc(T0 + 8 * DAY)}}),
    );
    assert_eq!(c.brain_signal(&long, T0).unwrap_err().0, 400);
    let scoped = cc.cut_by(
        &cc.authority,
        &uid(2, 7),
        "brain-off",
        "all",
        T0,
        json!({"broadcast": {"notAfter": rfc(T0 + DAY), "scope": "all"}}),
    );
    assert_eq!(c.brain_signal(&scoped, T0).unwrap_err().0, 400, "a broadcast is {{notAfter}} only");
    let fraction = cc.cut_by(&cc.cut, &uid(2, 8), "brain-off", DEV, T0, json!({"n": 0.5}));
    assert_eq!(c.brain_signal(&fraction, T0).unwrap_err().0, 400);
    let big = cc.cut_by(&cc.cut, &uid(2, 9), "brain-off", DEV, T0, json!({"n": 9_007_199_254_740_992u64}));
    assert_eq!(c.brain_signal(&big, T0).unwrap_err().0, 400);
    let upper = cc.cut_by(&cc.cut, &uid(2, 10).to_uppercase(), "brain-off", DEV, T0, json!({}));
    assert_eq!(c.brain_signal(&upper, T0).unwrap_err().0, 400, "UUIDs are lower-case");
    assert!(cut_ids(&mut c).is_empty());
    c.brain_signal(&by(&cc.cut, 11, "command-center"), T0).unwrap();
    assert_eq!(cut_ids(&mut c), vec![uid(2, 11)]);
}

/// A Cut or Lift body with a key twice is refused at the API.
#[test]
fn duplicate_keys_are_refused() {
    assert!(switch::duplicate_keys(r#"{"a":1,"b":{"c":2,"c":3}}"#));
    assert!(switch::duplicate_keys(r#"{"a":1,"a":2}"#), "the same key, escaped");
    assert!(!switch::duplicate_keys(r#"{"a":[{"b":1},{"b":2}],"b":"a:a,a"}"#));
    let cc = Cc::default();
    let mut c = core(&cc);
    let w = cc.cut(&uid(2, 1), T0);
    let text = w.to_string();
    let doubled = text.replacen("\"kind\":", "\"kind\":\"autonomy-stop\",\"kind\":", 1);
    let nobody = Caller { principal: None, scopes: Vec::new(), clearance: Level::Public, ..person() };
    let mut req = Request::json("POST", "/heart/v1/brain/signal", &json!({}), nobody.clone());
    req.body = doubled.into_bytes();
    let Step::Done(r) = c.api(req, T0) else { panic!() };
    assert_eq!(r.status, 400);
    let mut req = Request::json("POST", "/heart/v1/brain/signal", &json!({}), nobody);
    req.body = text.into_bytes();
    let Step::Done(r) = c.api(req, T0) else { panic!() };
    assert_eq!(r.status, 200);
}

/// A provisional cut upgraded by its logged version keeps its epoch.
#[test]
fn an_upgrade_does_not_raise_the_epoch() {
    let mut cc = Cc::default();
    let mut c = rooted(&cc);
    let bare = cc.cut_by(&cc.authority, &reaching(&cc.authority, 2, 1), "brain-off", "all", T0, json!({}));
    c.brain_signal(&bare, T0).unwrap();
    assert_eq!(brain(&mut c)["cutEpoch"], 1);
    let all = cc.log.all();
    c.brain_signal(&cc.log_cut(bare, T0, &all), T0).unwrap();
    let b = brain(&mut c);
    assert!(b["cuts"][0].get("provisional").is_none());
    assert_eq!(b["cutEpoch"], 1);
}

/// A drill is not a cut in the set; it ends the lease; its ID is
/// kept: a repeat is a duplicate.
/// Rules: API-7.4.9.5
#[test]
fn a_drill_ends_the_lease_and_is_kept_as_seen() {
    let cc = Cc::default();
    let mut c = core(&cc);
    leased(&mut c, &cc, T0, 300, &["explain"]);
    let r = c.brain_renewal();
    let drill = cc.cut_by(&cc.cut, &uid(2, 1), "brain-off", DEV, T0, json!({"drill": true}));
    c.brain_signal(&drill, T0).unwrap();
    assert_eq!(c.brain_state(), "brainless");
    assert!(cut_ids(&mut c).is_empty());
    assert_eq!(brain(&mut c)["cutEpoch"], 0);
    // The next valid lease, even for a nonce sent before the drill, ends it.
    c.brain_lease(&cc.lease(&r, &uid(1, 9), T0, 300, &["explain"], json!({})), T0).unwrap();
    assert_eq!(c.brain_state(), "leased");
    c.brain_signal(&drill, T0).unwrap();
    assert_eq!(c.brain_state(), "leased", "a repeated drill is a duplicate");
}

/// The system's own cut has scope device:<system>, and its lift names it.
#[test]
fn the_systems_own_cut_names_its_device() {
    let cc = Cc::default();
    let mut c = core(&cc);
    c.brain_own_cut(&uid(2, 99), "offline-ended").unwrap();
    let b = brain(&mut c);
    assert_eq!(b["cuts"][0]["scope"], DEV);
    let cut = b["cuts"][0]["id"].as_str().unwrap().to_string();
    assert!(c.brain_lift(&cc.lift(&uid(4, 1), &cut, "device:org.example.other", T0), false).is_err());
    assert_eq!(c.brain_lift(&cc.lift(&uid(4, 2), &cut, DEV, T0), false), Ok("lifted"));
}

/// The renewal's cuts carry their why (at most 40 characters).
#[test]
fn renewal_cuts_carry_their_why() {
    let cc = Cc::default();
    let mut c = core(&cc);
    c.brain_rollback("rolled-back");
    c.brain_signal(&cc.cut_by(&cc.cut, &uid(2, 1), "brain-off", DEV, T0, json!({"trip": true})), T0).unwrap();
    c.brain_signal(&cc.cut_by(&cc.owner, &uid(2, 2), "brain-off", DEV, T0, json!({"reason": "x".repeat(99)})), T0)
        .unwrap();
    let r = c.brain_renewal();
    assert_eq!(r["cuts"][0]["why"], "state-rollback");
    assert_eq!(r["cuts"][1]["why"], "tripwire");
    assert_eq!(r["cuts"][2]["why"].as_str().unwrap().len(), 40);
}

/// Coordinator rule 1: a cut's certificate is judged on the cut's own `at`,
/// never on the device's clock (a cut re-sent days later still counts).
#[test]
fn a_cut_certificate_is_judged_on_the_cuts_at() {
    let mut cc = Cc::default();
    let mut c = rooted(&cc);
    let k = key(41);
    let cert = cc.certificate(&k, &["cut"], &[DEV], T0 - HOUR, T0 + HOUR);
    let mut w = cc.cut_by(&k, &uid(2, 1), "brain-off", DEV, T0, json!({}));
    w["certificate"] = cert.clone();
    c.brain_signal(&w, T0 + 5 * DAY).unwrap();
    assert_eq!(c.brain_state(), "brainless");
    let mut late = cc.cut_by(&k, &uid(2, 2), "brain-off", DEV, T0 + 2 * HOUR, json!({}));
    late["certificate"] = cert;
    assert_eq!(c.brain_signal(&late, T0).unwrap_err().0, 403, "the cut's at is outside the window");
    // One purpose per certificate.
    let two = cc.certificate(&k, &["cut", "lease"], &[DEV], T0 - HOUR, T0 + HOUR);
    let mut w = cc.cut_by(&k, &uid(2, 3), "brain-off", DEV, T0, json!({}));
    w["certificate"] = two;
    assert_eq!(c.brain_signal(&w, T0).unwrap_err().0, 403);
}

/// Revocations in a renewal reply refuse those certificates from then on.
#[test]
fn a_revoked_certificate_is_refused() {
    let mut cc = Cc::default();
    let mut c = rooted(&cc);
    let k = key(41);
    let cert = cc.certificate(&k, &["cut"], &[DEV], T0 - HOUR, T0 + HOUR);
    let serial = cert["certificate"]["serial"].clone();
    let i = cc.log.append(
        json!({"kind": "revoke", "at": rfc(T0), "serial": serial, "notAfter": cert["certificate"]["notAfter"]}),
    );
    let all = cc.log.all();
    let proof = cc.log.inclusion(i, cc.log.entries.len(), T0, &all);
    let mut bad = proof.clone();
    bad["entry"]["serial"] = json!(uid(3, 77));
    c.brain_reply(&json!({"cuts": [], "lifts": [], "revocations": [bad, proof]}), T0).unwrap();
    let mut w = cc.cut_by(&k, &uid(2, 1), "brain-off", DEV, T0, json!({}));
    w["certificate"] = cert;
    assert_eq!(c.brain_signal(&w, T0).unwrap_err().0, 403);
}

/// Coordinator rule 2: under a root, answers are checked with the key
/// certified for `answer` that came with the lease, and refused without one.
#[test]
fn under_a_root_answers_need_the_answer_certificate() {
    let mut cc = Cc::default();
    let signer = cc.lease.clone();
    for with_cert in [false, true] {
        let mut c = rooted(&cc);
        let r = c.brain_renewal();
        let mut body = cc.lease_raw(
            &signer,
            r["nonce"].as_str().unwrap(),
            0,
            &uid(1, 1),
            T0,
            300,
            &["propose"],
            json!({"scope": "all"}),
        );
        body["certificate"] = cc.certificate(&signer, &["lease"], &["all"], T0 - HOUR, T0 + HOUR);
        if with_cert {
            let answer = cc.answer.clone();
            body["answerCertificate"] = cc.certificate(&answer, &["answer"], &["all"], T0 - HOUR, T0 + HOUR);
        }
        c.brain_lease(&body, T0).unwrap();
        let good = good_proposal(&mut c, &cc, P1, 1.6);
        assert_eq!(c.propose(&good, T0).is_ok(), with_cert, "with an answer certificate: {with_cert}");
    }
}

/// Under a root, the answer certificate must cover this system (strict
/// containment of the lease's scope) and its window must hold the answer's `at`.
#[test]
fn under_a_root_the_answer_certificate_covers_this_system_and_the_answers_time() {
    let mut cc = Cc::default();
    let signer = cc.lease.clone();
    let answer = cc.answer.clone();
    for (n, scopes, at, ok_lease, ok_answer) in [
        (1u64, vec!["device:org.example.other"], T0, false, false),
        (2, vec!["fleet:greenhouses"], T0, false, false),
        (3, vec!["all"], T0 + 2 * HOUR, true, false),
        (4, vec!["all"], T0 + HOUR / 2, true, true),
    ] {
        let mut c = rooted(&cc);
        let r = c.brain_renewal();
        let mut body = cc.lease_raw(
            &signer,
            r["nonce"].as_str().unwrap(),
            0,
            &uid(1, n),
            T0,
            300,
            &["propose"],
            json!({"scope": "all"}),
        );
        body["certificate"] = cc.certificate(&signer, &["lease"], &["all"], T0 - HOUR, T0 + HOUR);
        body["answerCertificate"] = cc.certificate(&answer, &["answer"], &scopes, T0 - HOUR, T0 + HOUR);
        assert_eq!(c.brain_lease(&body, T0).is_ok(), ok_lease, "case {n}");
        if !ok_lease {
            continue;
        }
        let consultation = c.consultation("hvac.overshoot", &["room.temperature"], &[RAMP], 600);
        let good = cc.answer_for(&cc.answer, &proposal(P1, 1.6), &uid(1, n), &consultation, at);
        assert_eq!(c.propose(&good, T0).is_ok(), ok_answer, "case {n}");
    }
}

// ================================================================ the decisions of the kill switch

/// Rule 14: a restore dated back still waits, in real time, from the
/// witnessed head that proves it is in the log; its log entry's `at` is
/// checked against the restore's own.
#[test]
fn a_backdated_restore_waits_from_its_witnessed_head() {
    let mut cc = Cc::default();
    let (mut c, cut) = wide_cut(&mut cc, "all", 1);
    let all = cc.log.all();
    c.brain_signal(&certified_confirm(&mut cc, &key(41), 3, &cut, "all", true), T0).unwrap();
    // Signed three days back, so its notBefore is now; witnessed now.
    let now = T0 + 4 * DAY;
    let early =
        cc.restore_witnessed(&uid(5, 1), &cut, "all", now - 3 * DAY, now, now + 9 * DAY, 1, now, now + 10 * MIN, &all);
    let e = c.brain_lift_at(&root_lift(&cc, 1, &cut, "all", early), false, None, 0).unwrap_err();
    assert!(e.2.contains("witnessed"), "{e:?}");
    assert_eq!(cut_ids(&mut c), vec![cut.clone()]);
    // Dated more than 10 minutes before its own log entry: refused.
    let mut moved =
        cc.restore_witnessed(&uid(5, 2), &cut, "all", now - 3 * DAY, now, now + 9 * DAY, 1, now, now + 3 * DAY, &all);
    moved["log"]["entry"]["at"] = json!(rfc(now - 3 * DAY + 11 * MIN));
    assert!(c.brain_lift_at(&root_lift(&cc, 2, &cut, "all", moved), false, None, 0).is_err());
    // The full wait after it was witnessed: lifted.
    let late =
        cc.restore_witnessed(&uid(5, 3), &cut, "all", now - 3 * DAY, now, now + 9 * DAY, 1, now, now + 3 * DAY, &all);
    assert_eq!(c.brain_lift_at(&root_lift(&cc, 3, &cut, "all", late), false, None, 0), Ok("lifted"));
}

/// HEART Command Center 1.0, Section 4.4 rule 3: the device checks
/// `notBefore - at` against the wait in its own table for the cut's stage:
/// an hour for an unconfirmed wide cut, three days for a confirmed cut of
/// everything. A root-signed, logged and witnessed restore with a shorter
/// wait lifts nothing; one with the full wait lifts the cut.
/// Rules: CC-4.4.3
#[test]
fn a_restore_whose_wait_is_shorter_than_the_devices_table_lifts_nothing() {
    let mut cc = Cc::default();
    let (mut c, cut) = wide_cut(&mut cc, "all", 1);
    let all = cc.log.all();
    let short = cc.restore(&uid(5, 1), &cut, "all", T0 + HOUR, T0 + 2 * HOUR - MIN, T0 + DAY, 0, T0 + 2 * HOUR, &all);
    let e = c.brain_lift(&root_lift(&cc, 1, &cut, "all", short), false).unwrap_err();
    assert!(e.2.contains("shorter than this system's table"), "59 minutes for an unconfirmed wide cut: {e:?}");
    assert_eq!(cut_ids(&mut c), vec![cut.clone()]);
    // Confirmed by another authority: three days for a cut of everything.
    c.brain_signal(&certified_confirm(&mut cc, &key(41), 3, &cut, "all", true), T0).unwrap();
    let now = T0 + 4 * DAY;
    let day = cc.restore_witnessed(&uid(5, 2), &cut, "all", now, now + DAY, now + 9 * DAY, 1, now, now + DAY, &all);
    let e = c.brain_lift_at(&root_lift(&cc, 2, &cut, "all", day), false, None, 0).unwrap_err();
    assert!(e.2.contains("shorter than this system's table"), "a day for a confirmed cut of everything: {e:?}");
    assert_eq!(cut_ids(&mut c), vec![cut.clone()]);
    let full =
        cc.restore_witnessed(&uid(5, 3), &cut, "all", now, now + 3 * DAY, now + 9 * DAY, 1, now, now + 3 * DAY, &all);
    assert_eq!(c.brain_lift_at(&root_lift(&cc, 3, &cut, "all", full), false, None, 0), Ok("lifted"));
}

/// Rule 11: the logged version of a provisional cut upgrades it only within
/// the signer's limits, and an upgraded cut still counts as the signer's
/// one unlogged wide cut for 30 days.
#[test]
fn an_upgrade_is_held_to_the_limits() {
    let mut cc = Cc::default();
    let (mut c, first) = wide_cut(&mut cc, "all", 1);
    let all = cc.log.all();
    // A second wide cut, unlogged: provisional.
    let second_id = reaching(&cc.authority, 2, 2000);
    let second = cc.cut_by(&cc.authority, &second_id, "brain-off", "all", T0, json!({}));
    assert!(
        matches!(c.brain_signal_applied(&second, T0), Ok(switch::Applied::Cut(e)) if e.provisional_left_ms.is_some())
    );
    // Its logged version, while the signer's first lasting unconfirmed cut
    // stands: nothing changes.
    let logged = cc.log_cut(second.clone(), T0, &all);
    assert_eq!(c.brain_signal_applied(&logged, T0), Ok(switch::Applied::Duplicate));
    assert_eq!(brain(&mut c)["cuts"][1]["provisional"], true);
    // The first lifted through the root: the logged resend now upgrades it.
    let r = cc.restore(&uid(5, 1), &first, "all", T0 + HOUR, T0 + HOUR + HOUR, T0 + DAY, 0, T0 + HOUR + HOUR, &all);
    assert_eq!(c.brain_lift(&root_lift(&cc, 1, &first, "all", r), false), Ok("lifted"));
    // Its logged version under a head that is fresh on the trusted time,
    // which the restore's heads raised (rule 10.6).
    let logged = cc.log_cut(second.clone(), T0 + 2 * HOUR, &all);
    assert!(matches!(c.brain_signal_applied(&logged, T0), Ok(switch::Applied::Upgraded(_))));
    let state = c.brain_switch_state();
    let item = state["wideHistory"].as_array().unwrap().iter().find(|h| h["id"] == second_id).unwrap().clone();
    assert_eq!(
        (item["logged"].clone(), item["lasting"].clone()),
        (json!(false), json!(true)),
        "upgrade sets lasting, never logged"
    );
    // So a third unlogged wide cut from that signer within 30 days: 409.
    let third = cc.cut_by(&cc.authority, &reaching(&cc.authority, 2, 3000), "brain-off", "all", T0, json!({}));
    assert_eq!(c.brain_signal(&third, T0).unwrap_err().0, 409);
}

/// Rule 10.3: a logged cut held provisional for being over its signer's
/// limits lapses for good: its logged resend is never applied again.
#[test]
fn a_lapsed_over_limit_cut_never_returns() {
    let mut cc = Cc::default();
    let (mut c, first) = wide_cut(&mut cc, "all", 1);
    let all = cc.log.all();
    let over = cc.log_cut(cc.cut_by(&cc.authority, &uid(2, 2), "brain-off", "all", T0, json!({})), T0, &all);
    let over = stepped(&mut cc, over, &key(11), T0);
    assert!(matches!(c.brain_signal_applied(&over, T0), Ok(switch::Applied::Cut(e)) if e.limit_provisional));
    c.brain_clock(DAY);
    assert_eq!(cut_ids(&mut c), vec![first.clone()], "lapsed after 24 hours");
    assert!(c.brain_switch_state()["lapsed"].as_array().unwrap().is_empty(), "not listed: it lapsed over its limits");
    // The lift entry under a head fresh on the trusted time, a day on (rule 10.6).
    let r = cc.restore(&uid(5, 1), &first, "all", T0 + HOUR, T0 + HOUR + HOUR, T0 + 2 * DAY, 0, T0 + DAY, &all);
    assert_eq!(c.brain_lift(&root_lift(&cc, 1, &first, "all", r), false), Ok("lifted"));
    assert_eq!(c.brain_signal_applied(&over, T0), Ok(switch::Applied::Duplicate), "never applied again");
    assert!(cut_ids(&mut c).is_empty());
}

/// Rule 16: a Lift dated inside its certificate's window is refused once
/// the system's trusted time (its time floor, raised by witnessed heads)
/// is past the certificate's end, with the clock unset.
#[test]
fn a_backdated_lift_under_an_ended_certificate_is_refused_with_the_clock_unset() {
    let mut cc = Cc::default();
    let cut = uid(2, 1);
    let lift_key = cc.lift.clone();
    let mut l = cc.lift(&uid(4, 1), &cut, DEV, T0);
    l["certificate"] = cc.certificate(&lift_key, &["lift"], &["all"], T0 - HOUR, T0 + HOUR);
    let l = cc.log_lift(l, T0);
    let cw = cc.cut_certified(&cut, T0);
    let rev = cc.revocation(&uid(3, 999), T0 + 2 * DAY);
    let mut c = rooted(&cc);
    c.brain_signal(&cw, 0).unwrap();
    // A renewal reply proves real time two days later.
    c.brain_reply(&json!({"revocations": [rev]}), 0).unwrap();
    assert_eq!(c.brain_switch_state()["timeFloor"], T0 + 2 * DAY);
    let e = c.brain_lift_at(&l, true, None, 0).unwrap_err();
    assert!(e.2.contains("trusted time"), "{e:?}");
    assert_eq!(cut_ids(&mut c), vec![cut.clone()]);
    // A system that has not seen that time takes the same Lift.
    let mut fresh = rooted(&cc);
    fresh.brain_signal(&cw, 0).unwrap();
    assert_eq!(fresh.brain_lift_at(&l, true, None, 0), Ok("held"));
}

/// Rule 3.4: under a root a lease names its scope, within its certificate's.
#[test]
fn under_a_root_a_lease_without_scope_is_refused() {
    let mut cc = Cc::default();
    let lease_key = cc.lease.clone();
    let cert = cc.certificate(&lease_key, &["lease"], &["all"], T0 - HOUR, T0 + HOUR);
    let mut c = rooted(&cc);
    let r = c.brain_renewal();
    let mut bare = cc.lease(&r, &uid(1, 1), T0, 300, &["explain"], json!({}));
    bare["certificate"] = cert.clone();
    assert!(c.brain_lease(&bare, T0).unwrap_err().contains("scope"));
    let r = c.brain_renewal();
    let mut scoped = cc.lease(&r, &uid(1, 2), T0, 300, &["explain"], json!({"scope": "all"}));
    scoped["certificate"] = cert;
    c.brain_lease(&scoped, T0).unwrap();
    assert_eq!(c.brain_state(), "leased");
}

/// Rules 1 and 16: under a root the certified lease and lift keys are the
/// pinned ones; another Command Center's certified key cannot lease or lift.
#[test]
fn a_certified_key_of_another_command_center_cannot_lease() {
    let mut cc = Cc::default();
    let other = key(40);
    let lease_cert = cc.certificate(&other, &["lease"], &["all"], T0 - HOUR, T0 + HOUR);
    let lift_cert = cc.certificate(&other, &["lift"], &["all"], T0 - HOUR, T0 + HOUR);
    let lift_key = cc.lift.clone();
    let pinned_lift_cert = cc.certificate(&lift_key, &["lift"], &["all"], T0 - HOUR, T0 + HOUR);
    let mut c = rooted(&cc);
    let r = c.brain_renewal();
    let mut l = cc.lease_raw(
        &other,
        r["nonce"].as_str().unwrap(),
        0,
        &uid(1, 1),
        T0,
        300,
        &["explain"],
        json!({"scope": "all"}),
    );
    l["certificate"] = lease_cert;
    assert!(c.brain_lease(&l, T0).unwrap_err().contains("pinned"));
    let cut = uid(2, 1);
    c.brain_signal(&cc.cut_certified(&cut, T0), T0).unwrap();
    let mut foreign = cc.lift_by(&other, &uid(4, 1), &cut, DEV, 0, "command-center", T0, json!({}));
    foreign["certificate"] = lift_cert;
    assert!(c.brain_lift(&foreign, true).unwrap_err().2.contains("pinned"));
    let mut own = cc.lift(&uid(4, 2), &cut, DEV, T0);
    own["certificate"] = pinned_lift_cert;
    let own = cc.log_lift(own, T0);
    assert_eq!(c.brain_lift(&own, true), Ok("held"));
}

/// Rule 13: under a root, an authority's cut of this device is wide: in the
/// log it is taken back by that authority at once (or through the root);
/// no other Lift. Without its log it is provisional and lapses by itself.
#[test]
fn under_a_root_an_authoritys_device_cut_is_retracted_by_its_authority() {
    let mut cc = Cc::default();
    let other = key(41);
    let other_cert = cc.certificate(&other, &["wide-cut"], &["all"], T0 - HOUR, T0 + HOUR);
    let mut c = rooted(&cc);
    let unlogged = uid(2, 9);
    c.brain_signal(&cc.cut_by(&cc.authority, &unlogged, "brain-off", DEV, T0, json!({})), T0).unwrap();
    let own = cc.lift_by(&cc.authority, &uid(4, 9), &unlogged, DEV, 0, "cut-authority", T0, json!({}));
    assert!(c.brain_lift(&own, false).is_err(), "a provisional cut lapses by itself");
    let cut = uid(2, 1);
    let all = cc.log.all();
    c.brain_signal(&cc.log_cut(cc.cut_by(&cc.authority, &cut, "brain-off", DEV, T0, json!({})), T0, &all), T0).unwrap();
    let mut theirs = cc.lift_by(&other, &uid(4, 1), &cut, DEV, 0, "cut-authority", T0, json!({}));
    theirs["certificate"] = other_cert;
    assert!(c.brain_lift(&theirs, true).is_err(), "another authority cannot retract it");
    assert!(c.brain_lift(&cc.lift(&uid(4, 2), &cut, DEV, T0), true).is_err(), "nor the Command Center and the owner");
    let own = cc.lift_by(&cc.authority, &uid(4, 3), &cut, DEV, 0, "cut-authority", T0, json!({}));
    assert_eq!(c.brain_lift(&own, false), Ok("pending"), "and the owner's part (rule 13.1)");
    let own = cc.log_lift(own, T0);
    assert_eq!(c.brain_lift(&own, true), Ok("held"));
}

/// Rule 16: the root is not removed or replaced while a wide cut is in
/// force; once none is, it may go.
#[test]
fn removing_the_root_is_refused_while_a_wide_cut_stands() {
    let mut cc = Cc::default();
    let (c, cut) = wide_cut(&mut cc, "all", 1);
    let all = cc.log.all();
    let r = cc.restore(&uid(5, 1), &cut, "all", T0 + HOUR, T0 + HOUR + HOUR, T0 + DAY, 0, T0 + HOUR + HOUR, &all);
    let mut unrooted = core(&cc);
    unrooted.restore(&c.snapshot()).unwrap();
    // The root stays pinned, so the wide cut keeps the root that lifts it.
    assert_eq!(unrooted.brain_lift(&root_lift(&cc, 1, &cut, "all", r), false), Ok("lifted"));
    let mut again = core(&cc);
    again.restore(&unrooted.snapshot()).unwrap();
    // No wide cut: the root is gone, and the Command Center's cut key has
    // its scope all again (under a root it would be refused).
    again.brain_signal(&cc.cut_by(&cc.cut, &uid(2, 7), "brain-off", "all", T0, json!({})), T0).unwrap();
}

/// A Core with the access module: `owner` holds the owner's role, `partner`
/// is an operator (with heart.admin in its own credential).
fn owned(cc: &Cc) -> Core {
    let mut cfg = Config::example();
    cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain", "access"]);
    cfg.card["brain"] = cc.card_brain(false, &["all"]);
    cfg.model = true;
    let mut c = Core::new(cfg, [3; 32], T0).unwrap();
    for (n, who, role) in [(1u64, "owner", "owner"), (2, "partner", "operator")] {
        let body = json!({"role": role});
        let r =
            proved(&mut c, "PUT", &format!("/heart/v1/access/grants/{who}"), &body, &uid(9, n), person(), "webauthn");
        assert!(r.status < 300, "{}", String::from_utf8_lossy(&r.body));
    }
    c
}

/// A person's own request with proof of presence for its digest.
fn proved(
    c: &mut Core,
    method: &str,
    path: &str,
    body: &Value,
    id: &str,
    mut who: Caller,
    how: &str,
) -> heart_core::Response {
    let canon =
        json!({"system": SYS, "id": id, "operation": format!("{method} {path}"), "arguments": body, "physical": false});
    who.presence = Some(heart_core::brain::digest(&canon));
    let mut b = body.clone();
    b["actionId"] = json!(id);
    b["presence"] = json!({"method": how, "digest": heart_core::brain::digest(&canon), "proof": "x"});
    match c.api(Request::json(method, path, &b, who).with_key(&format!("proved-{id}")), T0) {
        Step::Done(r) => r,
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
    }
}

/// Rules 13 and 18: the owner's part is a person holding the owner's role,
/// with a passkey or the machine's presence control; heart.admin is not it.
/// Rules: Part6-6.2.10
#[test]
fn an_admin_who_is_not_the_owner_cannot_give_the_owners_part() {
    let cc = Cc::default();
    let mut c = owned(&cc);
    let cut = uid(2, 1);
    c.brain_signal(&cc.cut(&cut, T0), T0).unwrap();
    let lift = cc.lift(&uid(4, 1), &cut, DEV, T0);
    let r = proved(&mut c, "POST", "/heart/v1/brain/lift", &lift, &uid(8, 1), second_person(), "webauthn");
    assert_eq!(
        (r.status, r.json()["code"].clone()),
        (403, json!("capability-not-allowed")),
        "an administrator who is not the owner: {}",
        r.json()
    );
    let r = proved(&mut c, "POST", "/heart/v1/brain/lift", &lift, &uid(8, 2), person(), "ciba");
    assert_eq!(
        (r.status, r.json()["code"].clone()),
        (403, json!("presence-invalid")),
        "a remote approval is not the owner present"
    );
    // The owner asks without proof; the partner's approval is not the owner's.
    let r = post(&mut c, "/heart/v1/brain/lift", &lift, person(), T0);
    assert_eq!(r.status, 202);
    let held = r.json()["data"].clone();
    let mut partner = second_person();
    partner.presence = held["digest"].as_str().map(ToString::to_string);
    let path = format!("/heart/v1/actions/{}/decision", held["id"].as_str().unwrap());
    assert_eq!(post(&mut c, &path, &json!({"decision": "approve"}), partner, T0).status, 403);
    assert_eq!(cut_ids(&mut c), vec![cut.clone()]);
    // The owner, present.
    let r = proved(&mut c, "POST", "/heart/v1/brain/lift", &lift, &uid(8, 3), person(), "webauthn");
    assert!(r.status < 300, "{}", String::from_utf8_lossy(&r.body));
    c.brain_clock_add(HOUR);
    assert!(cut_ids(&mut c).is_empty());
}

/// Rule 1: a system with an empty or malformed ID does not start its brain.
#[test]
fn core_refuses_an_empty_system_id() {
    let cc = Cc::default();
    for id in ["", "Org.Example.Demo", "demo", "org..demo"] {
        let mut cfg = Config::example();
        cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain"]);
        cfg.card["system"]["id"] = json!(id);
        cfg.card["brain"] = cc.card_brain(false, &["all"]);
        assert!(Core::new(cfg, [3; 32], T0).is_err(), "{id:?}");
    }
}

/// Rule 9.4: several cuts lapsing in one step keep the lapsed list at
/// 4,096, the oldest forgotten first, in cut-set order.
#[test]
fn many_lapses_in_one_step_trim_to_4096() {
    let mut set = CutSet { lapsed: (0..4095u64).map(|n| uid(6, n)).collect(), ..CutSet::default() };
    for n in 0..3u64 {
        set.cuts.push(switch::CutEntry {
            id: uid(2, n),
            role: "authority".into(),
            scope: "all".into(),
            kind: "brain-off".into(),
            wide: true,
            provisional_left_ms: Some(HOUR),
            ..Default::default()
        });
    }
    set.elapse(HOUR);
    assert_eq!(set.lapsed.len(), 4096);
    assert_eq!(set.lapsed[0], uid(6, 2), "the two oldest forgotten");
    assert_eq!(&set.lapsed[4093..], &[uid(2, 0), uid(2, 1), uid(2, 2)]);
}

// ================================================================ key rotation (7.4 rule 17)

/// A rotation statement for `purpose`, signed by `signer`.
fn rotation(
    signer: &ed25519_dalek::SigningKey,
    old: &ed25519_dalek::SigningKey,
    purpose: &str,
    new: &ed25519_dalek::SigningKey,
    at: u64,
    extra: Value,
) -> Value {
    let mut r = json!({"type": "rotation", "purpose": purpose, "old": public(old), "new": public(new), "at": rfc(at)});
    merge(&mut r, extra);
    json!({"rotation": r, "signature": sign_as(signer, "rotation", &r)})
}

/// The owner, present, sends a rotation: true if it was done.
fn rotate(c: &mut Core, body: &Value, n: u64) -> bool {
    let (proved, me) = with_proof(body, "PUT /heart/v1/brain/command-center", &uid(8, n));
    match c.api(Request::json("PUT", "/heart/v1/brain/command-center", &proved, me), T0) {
        Step::Done(r) => r.status == 200 && r.json()["data"]["status"] == "succeeded",
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
    }
}

/// Without a Warden: a pinned key is replaced only by a statement its old
/// key signed, approved by the owner in person; the old cut and answer
/// keys count during the overlap, the old lift key never again; no
/// `moving` cut.
#[test]
fn a_key_rotation_needs_a_statement_signed_by_the_old_key() {
    let cc = Cc::default();
    let mut c = core(&cc);
    leased(&mut c, &cc, T0, 300, &["explain"]);
    let (new_cut, new_lift) = (key(72), key(73));
    let mut keys = cc.keys();
    keys["cut"] = json!(public(&new_cut));
    keys["lift"] = json!(public(&new_lift));
    let url = "https://cc.example.com";
    let statements = |signer: &ed25519_dalek::SigningKey| {
        json!([
            rotation(signer, &cc.cut, "cut", &new_cut, T0, json!({"overlapSec": 60})),
            rotation(&cc.lift, &cc.lift, "lift", &new_lift, T0, json!({}))
        ])
    };
    // An agent, or the owner without presence: never.
    let body = json!({"url": url, "keys": keys, "rotations": statements(&cc.cut)});
    let Step::Done(r) = c.api(Request::json("PUT", "/heart/v1/brain/command-center", &body, agent()), T0) else {
        panic!()
    };
    assert_eq!(r.status, 403);
    // Signed by another key: refused.
    assert!(!rotate(&mut c, &json!({"url": url, "keys": keys, "rotations": statements(&key(99))}), 1));
    // A key changed with no statement: refused.
    assert!(!rotate(&mut c, &json!({"url": url, "keys": keys, "rotations": [statements(&cc.cut)[0]]}), 2));
    // A rotation that also moves: refused (a move has no rotations).
    assert!(!rotate(
        &mut c,
        &json!({"url": "https://cc.other.example", "keys": keys, "rotations": statements(&cc.cut)}),
        3
    ));
    assert_eq!(brain(&mut c)["commandCenter"]["keys"], cc.keys());
    assert!(rotate(&mut c, &body, 4));
    let b = brain(&mut c);
    assert_eq!(b["commandCenter"]["keys"], keys);
    assert_eq!((b["state"].as_str(), b["cuts"].as_array().unwrap().len()), (Some("leased"), 0), "no moving cut: {b}");
    // Replayed: refused.
    assert!(!rotate(&mut c, &body, 5));
    // The old cut key still cuts during the overlap (it only lowers risk).
    c.brain_signal(&cc.cut_by(&cc.cut, &uid(2, 1), "brain-off", DEV, T0, json!({})), T0 + SEC)
        .expect("old cut key within its overlap");
    // The old lift key never lifts again; the new one does.
    assert!(c.brain_lift(&cc.lift(&uid(4, 1), &uid(2, 1), DEV, T0), true).is_err());
    let next = Cc { cut: new_cut.clone(), lift: new_lift.clone(), ..Cc::default() };
    assert_eq!(c.brain_lift(&next.lift(&uid(4, 2), &uid(2, 1), DEV, T0), true), Ok("held"));
    // After the overlap the old cut key is refused.
    c.tick(T0 + 30 * SEC);
    c.tick(T0 + 62 * SEC);
    assert!(c.brain_signal(&cc.cut_by(&cc.cut, &uid(2, 3), "brain-off", DEV, T0, json!({})), T0 + 62 * SEC).is_err());
    c.brain_signal(&next.cut_by(&new_cut, &uid(2, 4), "brain-off", DEV, T0, json!({})), T0 + 62 * SEC).unwrap();
}

/// Under a root, a rotation also needs the root's logged certificate for
/// the new key's job.
#[test]
fn under_a_root_a_rotation_needs_the_new_keys_certificate() {
    let mut cc = Cc::default();
    let mut c = rooted(&cc);
    let new_lift = key(74);
    let mut keys = cc.keys();
    keys["lift"] = json!(public(&new_lift));
    let st = rotation(&cc.lift, &cc.lift, "lift", &new_lift, T0, json!({}));
    let url = "https://cc.example.com";
    assert!(!rotate(&mut c, &json!({"url": url, "keys": keys, "rotations": [st]}), 1), "no certificate");
    let mut wrong = st.clone();
    wrong["certificate"] = cc.certificate(&key(75), &["lift"], &["all"], T0 - HOUR, T0 + HOUR);
    let wrong = json!({"url": url, "keys": keys, "rotations": [wrong]});
    assert!(!rotate(&mut c, &wrong, 2), "a certificate for another key");
    let mut good = st.clone();
    good["certificate"] = cc.certificate(&new_lift, &["lift"], &["all"], T0 - HOUR, T0 + HOUR);
    assert!(rotate(&mut c, &json!({"url": url, "keys": keys, "rotations": [good]}), 3));
    assert_eq!(brain(&mut c)["commandCenter"]["keys"]["lift"], public(&new_lift));
}

/// Rule 17 under a root: a rotation of the cut key whose certificate for
/// `cut` ended on this system's trusted time is refused, though its window
/// holds the statement's `at`; with a certificate still valid it is done.
#[test]
fn under_a_root_a_cut_key_rotation_under_an_ended_certificate_is_refused() {
    let url = "https://cc.example.com";
    let new_cut = key(76);
    for (from, to, at, done) in
        [(T0 - HOUR, T0 + HOUR, T0, true), (T0 - 2 * HOUR, T0 - HOUR, T0 - 90 * 60 * SEC, false)]
    {
        let mut cc = Cc::default();
        let mut c = rooted(&cc);
        let mut keys = cc.keys();
        keys["cut"] = json!(public(&new_cut));
        let mut st = rotation(&cc.cut, &cc.cut, "cut", &new_cut, at, json!({}));
        st["certificate"] = cc.certificate(&new_cut, &["cut"], &[DEV, "owner:acme"], from, to);
        assert_eq!(
            rotate(&mut c, &json!({"url": url, "keys": keys, "rotations": [st]}), 1),
            done,
            "certificate to {}",
            rfc(to)
        );
        let pinned = if done { public(&new_cut) } else { public(&cc.cut) };
        assert_eq!(brain(&mut c)["commandCenter"]["keys"]["cut"], pinned);
    }
}

/// At KS-0 the loader may load a local model only when the lease names
/// it with exactly the hash it measured.
#[test]
fn the_loader_loads_a_local_model_only_with_the_hash_the_lease_names() {
    let cc = Cc::default();
    let mut c = core_full(&cc, false, false, &["all"], json!({"models": [model(), {"id": "robot/small"}]}));
    assert!(c.brain_load_model("robot/small", "3", &"ab".repeat(32)).is_err(), "no lease");
    let local = json!({"id": "robot/small", "version": "3", "local": true, "sha256": "ab".repeat(32)});
    let r = c.brain_renewal();
    c.brain_lease(&cc.lease(&r, &uid(1, 1), T0, 300, &["explain"], json!({"models": [local]})), T0).unwrap();
    assert!(c.brain_load_model("robot/small", "3", &"cd".repeat(32)).is_err());
    c.brain_load_model("robot/small", "3", &"ab".repeat(32)).unwrap();
}

// ================================================================ ceilings, the root path, moves

/// Rule 19.2: with no Part 8 profile, auto mode's ceiling is 3600 s, and a
/// Card above it is refused at start-up; with a profile this Core knows,
/// the profile's ceiling (never above 24 hours).
#[test]
fn without_a_profile_auto_mode_is_capped_at_an_hour() {
    let cc = Cc::default();
    let mut admin = person();
    admin.scopes = vec!["heart.read".to_string(), "heart.admin".to_string()];
    let mut cfg = Config::example();
    cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain"]);
    let mut b = cc.card_brain(false, &["all"]);
    b["offline"] = json!({"maxSec": 7200});
    cfg.card["brain"] = b;
    if let Some(m) = cfg.card.as_object_mut() {
        m.remove("profiles");
    }
    cfg.model = true;
    // Above the ceiling: refused at start-up, never clamped.
    let refused = Core::new(cfg.clone(), [3; 32], T0).err().unwrap();
    assert!(refused.contains("at most 3600"), "{refused}");
    cfg.card["brain"]["offline"] = json!({"maxSec": 3600});
    let mut c = Core::new(cfg.clone(), [3; 32], T0).unwrap();
    assert_eq!(
        put_offline(&mut c, &json!({"enabled": true, "maxSec": 3601}), admin.clone()).status,
        422,
        "no profile: an hour at most"
    );
    assert_eq!(put_offline(&mut c, &json!({"enabled": true, "maxSec": 3600}), admin.clone()).status, 202);
    // A standard profile this Core does not know, and a vendor's own, set
    // no ceiling: an hour (rule 19.2).
    for name in ["greenhouse", "org.example.rover"] {
        cfg.card["profiles"] = json!([name]);
        cfg.card["brain"]["offline"] = json!({"maxSec": 7200});
        assert!(Core::new(cfg.clone(), [3; 32], T0).err().unwrap().contains("at most 3600"), "{name}");
    }
    // A known profile sets its own: space allows a day, never more.
    cfg.card["profiles"] = json!(["space"]);
    cfg.card["modules"] = json!([
        "control",
        "properties",
        "custom",
        "core",
        "brain",
        "authority",
        "safety",
        "mission",
        "power",
        "redundancy",
        "recorder"
    ]);
    cfg.card["brain"]["offline"] = json!({"maxSec": 86_401});
    assert!(Core::new(cfg.clone(), [3; 32], T0).err().unwrap().contains("86400"), "never above 24 hours");
    cfg.card["brain"]["offline"] = json!({"maxSec": 86_400});
    let mut p = Core::new(cfg, [3; 32], T0).unwrap();
    assert_eq!(
        put_offline(&mut p, &json!({"enabled": true, "maxSec": 7200}), admin).status,
        202,
        "a profile allows the Card's cap"
    );
}

/// Under a root, a cut authority's cut is wide whatever its scope: once
/// another authority confirmed it (in the log), the root's restore waits a
/// day, while the authority's own retraction keeps no wait.
#[test]
fn under_a_root_a_confirmed_narrow_authority_cut_waits_a_day_through_the_root() {
    let mut cc = Cc::default();
    let other = key(41);
    let mut b = cc.card_brain(true, &["all"]);
    b["cutAuthorities"]
        .as_array_mut()
        .unwrap()
        .push(json!({"id": "second", "key": public(&other), "by": "cut-authority", "scopes": ["all"]}));
    let mut c = core_full(&cc, false, true, &["all"], json!({"cutAuthorities": b["cutAuthorities"].clone()}));
    let cut = uid(2, 1);
    let all = cc.log.all();
    let logged = cc.log_cut(cc.cut_by(&cc.authority, &cut, "brain-off", DEV, T0, json!({})), T0, &all);
    c.brain_signal(&logged, T0).unwrap();
    let confirm = cc.log_cut(cc.cut_by(&other, &uid(2, 2), "brain-off", DEV, T0, json!({"confirms": cut})), T0, &all);
    c.brain_signal(&confirm, T0).unwrap();
    let r = cc.restore(&uid(5, 1), &cut, DEV, T0, T0 + HOUR, T0 + DAY, 1, T0 + HOUR, &all);
    assert!(
        c.brain_lift(&root_lift(&cc, 2, &cut, DEV, r), false).is_err(),
        "a confirmed wide cut waits a day through the root"
    );
    let r = cc.restore(&uid(5, 2), &cut, DEV, T0, T0 + DAY, T0 + 2 * DAY, 1, T0 + DAY, &all);
    let mut snapshot = c.brain_switch_state();
    assert_eq!(c.brain_lift(&root_lift(&cc, 3, &cut, DEV, r), false), Ok("lifted"), "after a day");
    // Once another authority confirmed it, its own authority's retraction
    // never lifts it, even with the owner: the root path only (rule 13.1).
    snapshot["usedLifts"] = json!([]);
    let mut again = core_full(&cc, false, true, &["all"], json!({"cutAuthorities": b["cutAuthorities"].clone()}));
    again.brain_switch_load(&snapshot);
    let own = cc.lift_by(&cc.authority, &uid(4, 9), &cut, DEV, 1, "cut-authority", T0, json!({}));
    assert_eq!(again.brain_lift(&own, true).unwrap_err().0, 403);
}

/// Rule 18: after a move, a cut recorded before it keeps its lift bound to
/// the old Command Center's lift key. The new Command Center's lift key
/// alone never lifts it; with a written review and the owner in person it
/// does, and an ownerSignature alone is not the owner in person.
#[test]
fn after_a_move_old_cuts_keep_their_lift_bound_to_the_old_command_center() {
    let cc = Cc::default();
    let mut next = Cc::default();
    for (i, k) in
        [&mut next.lease, &mut next.cut, &mut next.lift, &mut next.answer, &mut next.decision].into_iter().enumerate()
    {
        *k = key(60 + i as u8);
    }
    let mut c = core(&cc);
    let (a, b2) = (uid(2, 1), uid(2, 2));
    c.brain_signal(&cc.cut(&a, T0), T0).unwrap();
    // The system's own cut, bound to the old Command Center's lift key too.
    c.brain_own_cut(&b2, "self-cut").unwrap();
    let body = json!({"url": "https://cc.new.example", "keys": next.keys()});
    let (proved, me) = with_proof(&body, "PUT /heart/v1/brain/command-center", "5d0c1e2f-3a4b-4c5d-8e6f-7a8b9c0d1e21");
    let Step::Done(r) = c.api(Request::json("PUT", "/heart/v1/brain/command-center", &proved, me), T0) else {
        panic!()
    };
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    let moving = cut_ids(&mut c).into_iter().find(|x| *x != a && *x != b2).unwrap();
    assert_eq!(c.brain_lift(&next.lift(&uid(4, 1), &moving, DEV, T0), false), Ok("lifted"));
    assert_eq!(brain(&mut c)["commandCenter"]["keys"], next.keys(), "moved");
    // The new lift key alone, even with the owner: refused.
    assert!(c.brain_lift(&next.lift(&uid(4, 2), &a, DEV, T0), true).is_err());
    // A review that is short, names no cut, or is not the signed digest: refused, even with the owner.
    let text = move_review(&a);
    for (n, (t, digest)) in [
        (move_review(&a)[..199].to_string(), digest_of(&move_review(&a)[..199])),
        (text.replace(&a, &b2), digest_of(&text.replace(&a, &b2))),
        (text.clone(), REVIEW.to_string()),
    ]
    .into_iter()
    .enumerate()
    {
        let l = next.lift_by(
            &next.lift,
            &uid(4, 20 + n as u64),
            &a,
            DEV,
            0,
            "command-center",
            T0,
            json!({"review": digest, "reviewText": t}),
        );
        assert!(c.brain_lift(&l, true).is_err(), "review {n}");
    }
    // The new lift key with the review and an ownerSignature: still waits for the owner in person.
    let mut signed = next.lift_by(
        &next.lift,
        &uid(4, 3),
        &a,
        DEV,
        0,
        "command-center",
        T0,
        json!({"review": digest_of(&text), "reviewText": text}),
    );
    signed["ownerSignature"] = json!(sign_as(&cc.owner, "lift", &signed["lift"]));
    assert_eq!(c.brain_lift(&signed, false), Ok("pending"));
    // The owner in person, the new lift key and the review: lifted.
    let reviewed = next.lift_by(
        &next.lift,
        &uid(4, 4),
        &a,
        DEV,
        0,
        "command-center",
        T0,
        json!({"review": digest_of(&text), "reviewText": text}),
    );
    assert_eq!(c.brain_lift(&reviewed, true), Ok("held"));
    // The old Command Center's lift key still lifts the cut recorded under it, as rule 13 says.
    assert_eq!(c.brain_lift(&cc.lift(&uid(4, 5), &b2, DEV, T0), true), Ok("held"));
    c.brain_clock_add(HOUR);
    assert!(cut_ids(&mut c).is_empty());
    // A cut the new Command Center makes is lifted by its own key as usual.
    c.brain_signal(&next.cut(&uid(2, 9), T0), T0).unwrap();
    assert_eq!(c.brain_lift(&next.lift(&uid(4, 6), &uid(2, 9), DEV, T0), true), Ok("held"));
}

/// After auto mode the Core hands the host its audit, once: the lease,
/// when auto mode began and ended, each answer the local model gave
/// meanwhile, and `cut`, the ID of the system's own `offline-ended` cut,
/// for the host to sign with the identity key and upload after reconnecting.
/// Rules: API-7.4.19.5, CC-3.9
#[test]
fn after_auto_mode_the_core_gives_its_audit_naming_the_offline_ended_cut() {
    use ed25519_dalek::SigningKey;
    let cc = Cc::default();
    let mut c = core_full(
        &cc,
        false,
        false,
        &["all"],
        json!({"models": [model(), {"id": "robot/small"}], "offline": {"maxSec": 600}}),
    );
    let (body, me) =
        with_proof(&json!({"enabled": true}), "PUT /heart/v1/brain/offline", "00000004-0000-4000-8000-0000000000aa");
    assert!(put_offline(&mut c, &body, me).status < 300);
    let local = json!({"id": "robot/small", "version": "3", "local": true, "sha256": "ab".repeat(32)});
    let r = c.brain_renewal();
    let l = cc.lease(
        &r,
        &uid(1, 1),
        T0,
        60,
        &["explain"],
        json!({"models": [local.clone()], "countersign": {"explain": "answer"},
        "offline": {"maxSec": 120, "uses": ["explain"]}}),
    );
    c.brain_lease(&l, T0).unwrap();
    assert!(c.brain_take_offline_audits().is_empty());
    c.brain_link(false, T0 + 40 * SEC);
    c.tick(T0 + 61 * SEC);
    assert_eq!(c.brain_state(), "offline");
    let runtime = SigningKey::from_bytes(&c.brain_runtime_key().expect("released in auto mode"));
    let text = json!({"id": "33333333-3333-4333-8333-333333333333", "status": "completed", "text": "Local says hi.",
        "model": {"reasoning": "local", "model": "robot/small"}, "usage": {"inputTokens": 1, "outputTokens": 1}});
    let Step::Effect { token, effect: Effect::Consult { request } } =
        c.api(Request::json("POST", "/heart/v1/ask", &json!({"question": "Why is it warm?"}), person()), T0 + 62 * SEC)
    else {
        panic!()
    };
    let signed = json!({"type": "answer", "system": SYS, "lease": uid(1, 1), "requestDigest": digest(&request),
        "answerDigest": digest(&text), "model": local, "at": rfc(T0 + 62 * SEC)});
    let mut answer = text.clone();
    let mut s = signed.clone();
    s["by"] = json!("runtime");
    s["signature"] = json!(sign_as(&runtime, "answer", &signed));
    answer["signed"] = s;
    let Step::Done(r) = c.resume(token, Ok(answer), T0 + 62 * SEC) else { panic!() };
    assert!(String::from_utf8_lossy(&r.body).contains("Local says hi"), "{}", String::from_utf8_lossy(&r.body));
    assert!(c.brain_take_offline_audits().is_empty(), "nothing before auto mode ends");
    c.brain_link(true, T0 + 70 * SEC);
    let b = brain_at(&mut c, T0 + 70 * SEC);
    let cut = b["cuts"][0]["id"].as_str().unwrap().to_string();
    assert_eq!(b["cuts"][0]["why"], "offline-ended");
    let audits = c.brain_take_offline_audits();
    assert_eq!(audits.len(), 1, "{audits:?}");
    let a = &audits[0];
    assert_eq!(a["cut"], cut.as_str(), "the audit names the offline-ended cut: {a}");
    assert_eq!((a["system"].as_str(), a["lease"].as_str()), (Some(SYS), Some(uid(1, 1).as_str())));
    assert_eq!(
        (a["from"].as_str(), a["to"].as_str()),
        (Some(rfc(T0 + 61 * SEC).as_str()), Some(rfc(T0 + 70 * SEC).as_str()))
    );
    assert_eq!(
        a["entries"],
        json!([{"at": rfc(T0 + 62 * SEC), "use": "explain", "requestDigest": digest(&request), "answerDigest": digest(&text)}])
    );
    assert!(c.brain_take_offline_audits().is_empty(), "taken once");
}

// ================================================================ authority cuts, IDs, confirmations, moves

/// A Core whose Card pins a second cut authority (`key(41)`, scopes `all`).
fn with_second_authority(cc: &Cc, rooted: bool) -> Core {
    let mut b = cc.card_brain(rooted, &["all"]);
    b["cutAuthorities"]
        .as_array_mut()
        .unwrap()
        .push(json!({"id": "second", "key": public(&key(41)), "by": "cut-authority", "scopes": ["all"]}));
    core_full(cc, false, rooted, &["all"], json!({"cutAuthorities": b["cutAuthorities"].clone()}))
}

/// The cut with this ID in the saved state.
fn saved_cut(c: &Core, id: &str) -> Value {
    c.brain_switch_state()["cuts"].as_array().unwrap().iter().find(|x| x["id"] == id).cloned().unwrap_or(Value::Null)
}

/// Rule 10.1: under a root, a cut authority's cut is wide whatever its
/// scope, its own `device:` scope included. Without its log it is
/// provisional and lapses after 24 hours; a second one within 30 days is
/// refused; it is never `hard`; logged, it lasts and counts against the
/// authority's limits (one unconfirmed lasting cut at a time).
/// Rules: API-7.4.10, API-7.4.11
#[test]
fn under_a_root_every_authority_cut_is_wide_whatever_its_scope() {
    let mut cc = Cc::default();
    let mut c = rooted(&cc);
    c.brain_clock(0);
    let hard = json!({"cut": "hard"});
    c.brain_signal(&cc.cut_by(&cc.authority, &uid(2, 1), "brain-off", DEV, T0, hard.clone()), T0).unwrap();
    let x = saved_cut(&c, &uid(2, 1));
    assert_eq!(
        (x["wide"].clone(), x["provisional"].clone(), x["category"].clone()),
        (json!(true), json!(true), json!("controlled")),
        "{x}"
    );
    assert_eq!(brain(&mut c)["cuts"][0]["provisional"], true);
    // A second unlogged one from the same authority within 30 days: refused.
    let again = c.brain_signal(&cc.cut_by(&cc.authority, &uid(2, 2), "brain-off", DEV, T0, json!({})), T0);
    assert_eq!(again.unwrap_err().0, 409);
    // In the log it lasts, and is the authority's one unconfirmed lasting cut.
    let all = cc.log.all();
    let logged = cc.log_cut(cc.cut_by(&cc.authority, &uid(2, 3), "brain-off", DEV, T0, hard), T0, &all);
    c.brain_signal(&logged, T0).unwrap();
    let z = saved_cut(&c, &uid(2, 3));
    assert_eq!(
        (z["wide"].clone(), z["provisional"].clone(), z["category"].clone()),
        (json!(true), json!(false), json!("controlled")),
        "{z}"
    );
    let next = cc.log_cut(cc.cut_by(&cc.authority, &uid(2, 4), "brain-off", DEV, T0, json!({})), T0, &all);
    c.brain_signal(&next, T0).unwrap();
    assert_eq!(saved_cut(&c, &uid(2, 4))["limitProvisional"], true, "over its limits: held provisional");
    // A day later the unlogged cut and the one over the limits have lapsed.
    c.brain_clock(DAY + SEC);
    c.brain_signal(&cc.cut_certified(&uid(2, 9), T0), T0).unwrap();
    let left: Vec<String> = c.brain_switch_state()["cuts"]
        .as_array()
        .unwrap()
        .iter()
        .map(|x| x["id"].as_str().unwrap().to_string())
        .collect();
    assert_eq!(left, vec![uid(2, 3), uid(2, 9)]);
    // Without a root nothing is wide: the owner's device stays as before.
    let mut plain = core(&cc);
    plain.brain_signal(&cc.cut_by(&cc.authority, &uid(2, 1), "brain-off", DEV, T0, json!({})), T0).unwrap();
    assert_eq!(saved_cut(&plain, &uid(2, 1))["wide"], false);
    assert_eq!(saved_cut(&plain, &uid(2, 1))["provisional"], true, "but it lapses in a day");
}

/// Rule 16: under a root, the Command Center's pinned cut key counts only
/// with its logged, unrevoked root certificate for `cut` covering the cut's
/// scope. Without one the cut is refused (403), an error and not a
/// forgery: stripping the certificate from a cut never makes it count.
/// Rules: API-7.4.16
#[test]
fn under_a_root_the_command_centers_cut_key_needs_its_certificate() {
    let mut cc = Cc::default();
    let mut c = rooted(&cc);
    let certified = cc.cut_certified(&uid(2, 1), T0);
    let mut stripped = certified.clone();
    stripped.as_object_mut().unwrap().remove("certificate");
    for (why, w) in [
        ("bare", stripped.clone()),
        ("naming its key", cc.cut_by(&cc.cut, &uid(2, 2), "brain-off", DEV, T0, json!({"key": public(&cc.cut)}))),
    ] {
        let e = c.brain_signal(&w, T0).unwrap_err();
        assert_eq!((e.0, e.3), (403, false), "{why}: refused, not a forgery");
    }
    assert!(cut_ids(&mut c).is_empty());
    assert!(c.brain_switch_state()["forged"]["cut"].as_u64().unwrap_or(0) == 0, "no forgery counted");
    // A signature that does not verify under the pinned key it names stays a forgery.
    let mut junk = certified.clone();
    junk["signal"]["key"] = json!(public(&cc.cut));
    junk["signature"] = json!(sign_as(&key(99), "cut", &junk["signal"]));
    let e = c.brain_signal(&junk, T0).unwrap_err();
    assert_eq!((e.0, e.3), (403, true), "a forgery");
    // A certificate for leases, or one whose scopes miss this system: refused.
    let k = cc.cut.clone();
    let mut lease_cert = cc.cut(&uid(2, 3), T0);
    lease_cert["certificate"] = cc.certificate(&k, &["lease"], &["all"], T0 - HOUR, T0 + HOUR);
    assert_eq!(c.brain_signal(&lease_cert, T0).unwrap_err().0, 403, "a certificate for leases");
    let mut elsewhere = cc.cut(&uid(2, 4), T0);
    elsewhere["certificate"] = cc.certificate(&k, &["cut"], &["device:org.example.other"], T0 - HOUR, T0 + HOUR);
    assert_eq!(c.brain_signal(&elsewhere, T0).unwrap_err().0, 403, "scopes that miss this system");
    // A revoked certificate: refused, and so is the same cut without it.
    let mut revoked = cc.cut(&uid(2, 5), T0);
    revoked["certificate"] = cc.certificate(&k, &["cut"], &[DEV, "owner:acme"], T0 - HOUR, T0 + HOUR);
    let serial = revoked["certificate"]["certificate"]["serial"].as_str().unwrap().to_string();
    let rev = cc.revocation(&serial, T0);
    c.brain_reply(&json!({"revocations": [rev]}), 0).unwrap();
    assert_eq!(c.brain_signal(&revoked, T0).unwrap_err().0, 403, "revoked");
    revoked.as_object_mut().unwrap().remove("certificate");
    assert_eq!(c.brain_signal(&revoked, T0).unwrap_err().0, 403, "revoked, then stripped");
    assert!(cut_ids(&mut c).is_empty());
    // With its certificate it counts, and lapses in a day (rule 10.5).
    c.brain_signal(&certified, T0).unwrap();
    let x = saved_cut(&c, &uid(2, 1));
    assert_eq!(
        (x["role"].clone(), x["wide"].clone(), x["provisional"].clone()),
        (json!("command-center"), json!(false), json!(true)),
        "{x}"
    );
    // Without a root the pinned key counts by itself.
    let mut plain = core(&cc);
    plain.brain_signal(&stripped, T0).unwrap();
    assert_eq!(cut_ids(&mut plain), vec![uid(2, 1)]);
}

/// Rule 11 without a root: every cut but the owner's and the system's own
/// lapses 24 hours after this system heard it, whoever signed it (the
/// Command Center, a tripwire, a cut authority) and whatever its scope; a
/// signer gets one such cut per 30 days, a further one is refused (409).
/// Before it lapses it is lifted by its own row. The owner's cut and the
/// system's own stay until lifted.
/// Rules: API-7.4.11, API-7.4.13
#[test]
fn without_a_root_every_cut_but_the_owners_and_the_systems_lapses_in_a_day() {
    let cc = Cc::default();
    let mut c = core(&cc);
    c.brain_clock(0);
    c.brain_signal(&cc.cut(&uid(2, 1), T0), T0).unwrap();
    c.brain_signal(&cc.cut_by(&cc.authority, &uid(2, 2), "brain-off", DEV, T0, json!({"cut": "hard"})), T0).unwrap();
    c.brain_signal(&cc.cut_by(&cc.owner, &uid(2, 3), "brain-off", DEV, T0, json!({})), T0).unwrap();
    c.brain_own_cut(&uid(2, 4), "self-cut").unwrap();
    for (id, lapses) in [(uid(2, 1), true), (uid(2, 2), true), (uid(2, 3), false), (uid(2, 4), false)] {
        let x = saved_cut(&c, &id);
        assert_eq!((x["wide"].clone(), x["provisional"].clone()), (json!(false), json!(lapses)), "{x}");
    }
    // One per signer per 30 days: the Command Center's next cut, its
    // tripwire and broad cut included, and the authority's next: 409.
    for (k, id, scope, extra) in [
        (&cc.cut, uid(2, 5), DEV, json!({})),
        (&cc.cut, uid(2, 6), DEV, json!({"trip": true})),
        (&cc.cut, reaching(&cc.cut, 2, 7000), "all", json!({})),
        (&cc.authority, reaching(&cc.authority, 2, 8000), "all", json!({})),
    ] {
        let e = c.brain_signal(&cc.cut_by(k, &id, "brain-off", scope, T0, extra), T0).unwrap_err();
        assert_eq!(e.0, 409, "{id}");
    }
    // The owner's are never limited.
    c.brain_signal(&cc.cut_by(&cc.owner, &uid(2, 9), "brain-off", DEV, T0, json!({})), T0).unwrap();
    // The same cut again is a duplicate, not a second cut.
    assert_eq!(c.brain_signal_applied(&cc.cut(&uid(2, 1), T0), T0), Ok(switch::Applied::Duplicate));
    // Before it lapses, the Command Center's cut is lifted by its own row.
    assert_eq!(c.brain_lift(&cc.lift(&uid(4, 1), &uid(2, 1), DEV, T0), true), Ok("held"));
    c.brain_clock(DAY - 1);
    assert_eq!(cut_ids(&mut c), vec![uid(2, 2), uid(2, 3), uid(2, 4), uid(2, 9)]);
    c.brain_clock(DAY);
    assert_eq!(cut_ids(&mut c), vec![uid(2, 3), uid(2, 4), uid(2, 9)], "the authority's lapsed after 24 hours");
    assert!(!c.brain_switch_state()["lapsed"].as_array().unwrap().contains(&json!(uid(2, 2))), "it never comes back");
    let resent = cc.cut_by(&cc.authority, &uid(2, 2), "brain-off", DEV, T0, json!({"cut": "hard"}));
    assert_eq!(c.brain_signal_applied(&resent, T0), Ok(switch::Applied::Duplicate));
    assert_eq!(c.brain_signal(&cc.cut(&uid(2, 10), T0), T0).unwrap_err().0, 409, "still within 30 days");
    // After 30 days each signer has its one cut again.
    c.brain_clock(30 * DAY + SEC);
    c.brain_signal(&cc.cut(&uid(2, 11), T0), T0).unwrap();
    let broad = reaching(&cc.authority, 2, 12_000);
    c.brain_signal(&cc.cut_by(&cc.authority, &broad, "brain-off", "all", T0, json!({})), T0).unwrap();
    assert_eq!(cut_ids(&mut c), vec![uid(2, 3), uid(2, 4), uid(2, 9), uid(2, 11), broad]);
    // Saved and restored, the 24 hours and the 30 days go on.
    let saved = c.snapshot();
    let mut again = core(&cc);
    again.restore(&saved).unwrap();
    again.brain_clock(0);
    assert_eq!(again.brain_signal(&cc.cut(&uid(2, 13), T0), T0).unwrap_err().0, 409);
    again.brain_clock(DAY);
    assert_eq!(cut_ids(&mut again), vec![uid(2, 3), uid(2, 4), uid(2, 9)]);
}

/// Rule 10.5 under a root: the Command Center's cuts and tripwires lapse
/// 24 hours after this system heard them, and its cut key gets one such
/// cut per 30 days, a further one is refused (409). The owner's cut stays.
/// Rules: API-7.4.10, API-7.4.13
#[test]
fn under_a_root_the_command_centers_cuts_lapse_in_a_day_one_per_30_days() {
    let mut cc = Cc::default();
    let k = cc.cut.clone();
    let mut c = rooted(&cc);
    c.brain_clock(0);
    c.brain_signal(&cc.cut_certified(&uid(2, 1), T0), T0).unwrap();
    let x = saved_cut(&c, &uid(2, 1));
    assert_eq!(
        (x["role"].clone(), x["wide"].clone(), x["provisional"].clone()),
        (json!("command-center"), json!(false), json!(true)),
        "{x}"
    );
    c.brain_signal(&cc.cut_by(&cc.owner, &uid(2, 2), "brain-off", DEV, T0, json!({})), T0).unwrap();
    // Its next cut and its tripwire within 30 days: refused.
    let mut trip = cc.cut_by(&k, &uid(2, 3), "brain-off", DEV, T0, json!({"trip": true}));
    trip["certificate"] = cc.certificate(&k, &["cut"], &[DEV, "owner:acme"], T0 - HOUR, T0 + HOUR);
    for w in [cc.cut_certified(&uid(2, 4), T0), trip.clone()] {
        assert_eq!(c.brain_signal(&w, T0).unwrap_err().0, 409);
    }
    c.brain_clock(DAY - 1);
    assert_eq!(cut_ids(&mut c), vec![uid(2, 1), uid(2, 2)]);
    c.brain_clock(DAY);
    assert_eq!(cut_ids(&mut c), vec![uid(2, 2)], "the Command Center's cut lapsed after 24 hours");
    assert_eq!(c.brain_signal(&cc.cut_certified(&uid(2, 5), T0), T0).unwrap_err().0, 409, "still within 30 days");
    // After 30 days its cut key has its one cut again.
    c.brain_clock(30 * DAY + SEC);
    c.brain_signal(&cc.cut_certified(&uid(2, 6), T0), T0).unwrap();
    assert_eq!(cut_ids(&mut c), vec![uid(2, 2), uid(2, 6)]);
    // A tripwire alone lapses in a day too.
    let mut t = rooted(&cc);
    t.brain_clock(0);
    t.brain_signal(&trip, T0).unwrap();
    assert_eq!(saved_cut(&t, &uid(2, 3))["provisional"], true);
    t.brain_clock(DAY);
    assert!(cut_ids(&mut t).is_empty());
}

/// Rule 16: a certificate for `cut` counts only while its `notAfter` is
/// less than the replay window (30 days) before the trusted time; with no
/// trusted time the cut's own `at` alone is judged. A revoked serial is
/// kept until that window has passed, so a backdated cut under a revoked
/// certificate stays refused after the certificate ended.
/// Rules: API-7.4.16
#[test]
fn a_cut_certificate_counts_only_within_the_replay_window_after_its_end() {
    let mut cc = Cc::default();
    let k = cc.cut.clone();
    let mut w = cc.cut(&uid(2, 1), T0);
    w["certificate"] = cc.certificate(&k, &["cut"], &[DEV, "owner:acme"], T0 - HOUR, T0 + HOUR);
    let end = T0 + HOUR;
    rooted(&cc).brain_signal(&w, end + 30 * DAY - SEC).unwrap();
    let e = rooted(&cc).brain_signal(&w, end + 30 * DAY).unwrap_err();
    assert!(e.0 == 403 && e.2.contains("replay window"), "{e:?}");
    rooted(&cc).brain_signal(&w, 0).unwrap();
    // Revoked, its serial is kept past the certificate's end.
    let serial = w["certificate"]["certificate"]["serial"].as_str().unwrap().to_string();
    let i = cc.log.append(json!({"kind": "revoke", "at": rfc(T0), "serial": serial, "notAfter": rfc(end)}));
    let all = cc.log.all();
    let rev = cc.log.inclusion(i, cc.log.entries.len(), T0, &all);
    let mut c = rooted(&cc);
    c.brain_reply(&json!({"revocations": [rev]}), T0).unwrap();
    for now in [T0 + 2 * DAY, end + 30 * DAY - SEC] {
        let e = c.brain_signal(&w, now).unwrap_err();
        assert!(e.0 == 403 && e.2.contains("revoked"), "{e:?}");
        assert!(c.brain_switch_state()["revoked"].as_array().unwrap().contains(&json!(serial)), "kept at {}", rfc(now));
    }
    // Once the window has passed, the serial is dropped: no cut uses that certificate any more.
    let e = c.brain_signal(&w, end + 30 * DAY + SEC).unwrap_err();
    assert!(e.2.contains("replay window"), "{e:?}");
    assert!(!c.brain_switch_state()["revoked"].as_array().unwrap().contains(&json!(serial)));
}

/// Rule 9.6: the system's own cut, as any brain-off, ends the lease held at
/// once; lifting it never brings the AI back by itself, a fresh lease does.
/// Rules: API-7.4.9, API-7.4.13
#[test]
fn the_systems_own_cut_ends_the_lease_held() {
    for why in ["self-cut", "memory-full"] {
        let cc = Cc::default();
        let mut c = core(&cc);
        leased(&mut c, &cc, T0, 300, &["explain"]);
        assert_eq!(c.brain_state(), "leased");
        c.brain_own_cut(&uid(2, 1), why).unwrap();
        assert_eq!(c.brain_state(), "brainless", "{why}");
        assert!(brain(&mut c)["lease"].is_null(), "{why}: the lease ended");
        assert_eq!(c.brain_lift(&cc.lift(&uid(4, 1), &uid(2, 1), DEV, T0), true), Ok("held"), "{why}");
        c.brain_clock_add(HOUR);
        assert!(cut_ids(&mut c).is_empty(), "{why}");
        assert_eq!(c.brain_state(), "brainless", "{why}: the lift alone brings nothing back");
        leased(&mut c, &cc, T0 + SEC, 300, &["explain"]);
        assert_eq!(c.brain_state(), "leased");
    }
}

/// Rule 9.4: cut IDs are per signer. The owner's drill with a recall's ID
/// never makes the recall a duplicate; the same signer with the same ID is
/// one; an ID in force from another signer is refused.
/// Rules: API-7.4.9
#[test]
fn a_cut_id_another_signer_used_is_a_new_cut() {
    let mut cc = Cc::default();
    let mut c = rooted(&cc);
    let x = uid(2, 1);
    let k = cc.cut.clone();
    let mut drill = cc.cut_by(&k, &x, "brain-off", DEV, T0, json!({"drill": true}));
    drill["certificate"] = cc.certificate(&k, &["cut"], &[DEV], T0 - HOUR, T0 + HOUR);
    assert_eq!(c.brain_signal_applied(&drill, T0), Ok(switch::Applied::Drill));
    let all = cc.log.all();
    let recall = cc.log_cut(cc.cut_by(&cc.authority, &x, "brain-off", DEV, T0, json!({})), T0, &all);
    assert!(
        matches!(c.brain_signal_applied(&recall, T0), Ok(switch::Applied::Cut(_))),
        "not a duplicate of the Command Center's drill"
    );
    assert_eq!(c.brain_signal_applied(&recall, T0), Ok(switch::Applied::Duplicate), "the same signer, the same ID");
    // An ID in force from another signer: refused, the system's own
    // included; the same signer again is a duplicate.
    let y = uid(2, 2);
    c.brain_own_cut(&y, "self-cut").unwrap();
    assert_eq!(c.brain_signal_applied(&cc.cut_certified(&y, T0), T0).unwrap_err().0, 409);
    assert_eq!(c.brain_own_cut(&y, "self-cut"), Ok(switch::Applied::Duplicate));
    assert_eq!(c.brain_own_cut(&x, "self-cut").unwrap_err().0, 409, "the authority's cut is in force");
}

/// Rule 10.4: only a wide cut by a cut authority is confirmed, by another
/// cut authority. Anything else is refused with 409 and never raises a
/// veto epoch; the renewal reports each cut's veto epoch.
/// Rules: API-7.4.10
#[test]
fn only_a_wide_authority_cut_is_confirmed_and_the_renewal_reports_its_epoch() {
    let mut cc = Cc::default();
    let second = key(41);
    let mut c = with_second_authority(&cc, true);
    let owner_cut = uid(2, 2);
    let own = uid(2, 3);
    c.brain_signal(&cc.cut_certified(&uid(2, 1), T0), T0).unwrap();
    c.brain_signal(&cc.cut_by(&cc.owner, &owner_cut, "brain-off", DEV, T0, json!({})), T0).unwrap();
    c.brain_own_cut(&own, "self-cut").unwrap();
    let all = cc.log.all();
    for (n, target) in [uid(2, 1), owner_cut, own].into_iter().enumerate() {
        let before = c.brain_switch_state()["cutEpoch"].clone();
        let confirm = cc.log_cut(
            cc.cut_by(&second, &uid(3, n as u64), "brain-off", DEV, T0, json!({"confirms": target})),
            T0,
            &all,
        );
        assert_eq!(c.brain_signal(&confirm, T0).unwrap_err().0, 409, "{target}");
        assert_eq!(c.brain_switch_state()["cutEpoch"], before);
        assert_eq!(saved_cut(&c, &target)["epoch"], 0);
    }
    let wide = uid(2, 4);
    c.brain_signal(&cc.log_cut(cc.cut_by(&cc.authority, &wide, "brain-off", DEV, T0, json!({})), T0, &all), T0)
        .unwrap();
    let confirm = cc.log_cut(cc.cut_by(&second, &uid(3, 9), "brain-off", DEV, T0, json!({"confirms": wide})), T0, &all);
    assert!(matches!(c.brain_signal_applied(&confirm, T0), Ok(switch::Applied::Confirmed(_))));
    let r = c.brain_renewal();
    let item = r["cuts"].as_array().unwrap().iter().find(|x| x["id"] == wide.as_str()).unwrap().clone();
    assert_eq!(item["epoch"], 1, "{item}");
}

/// Rule 18: after a move, a cut authority's cut is never lifted by the
/// owner and a Command Center, old or new: only by that authority (or the
/// root). The owner-approved move gives a move record, which the first
/// renewal to the new Command Center carries for the identity key's
/// signature, once.
/// Rules: API-7.4.18
#[test]
fn after_a_move_an_authority_cut_is_lifted_only_by_its_authority_and_the_move_is_recorded() {
    let cc = Cc::default();
    let mut next = Cc::default();
    for (i, k) in
        [&mut next.lease, &mut next.cut, &mut next.lift, &mut next.answer, &mut next.decision].into_iter().enumerate()
    {
        *k = key(60 + i as u8);
    }
    let mut c = core(&cc);
    let a = uid(2, 1);
    c.brain_signal(&cc.cut_by(&cc.authority, &a, "brain-off", DEV, T0, json!({})), T0).unwrap();
    assert!(c.brain_renewal().get("move").is_none(), "no move yet");
    let body = json!({"url": "https://cc.new.example", "keys": next.keys()});
    let (proved, me) = with_proof(&body, "PUT /heart/v1/brain/command-center", "5d0c1e2f-3a4b-4c5d-8e6f-7a8b9c0d1e31");
    let Step::Done(r) = c.api(Request::json("PUT", "/heart/v1/brain/command-center", &proved, me), T0) else {
        panic!()
    };
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    let moving = cut_ids(&mut c).into_iter().find(|x| *x != a).unwrap();
    let renewal = c.brain_renewal();
    let record = &renewal["move"]["record"];
    assert_eq!(
        *record,
        json!({"type": "move", "system": SYS, "cut": moving, "url": "https://cc.new.example", "at": rfc(T0)}),
        "{renewal}"
    );
    c.brain_renewal_sent();
    assert!(c.brain_renewal().get("move").is_none(), "carried once");
    assert_eq!(c.brain_lift(&next.lift(&uid(4, 1), &moving, DEV, T0), false), Ok("lifted"));
    // The new Command Center and the owner in person: refused; the old one too.
    let reviewed = next.lift_by(
        &next.lift,
        &uid(4, 2),
        &a,
        DEV,
        0,
        "command-center",
        T0,
        json!({"review": digest_of(&move_review(&a)), "reviewText": move_review(&a)}),
    );
    assert!(c.brain_lift(&reviewed, true).is_err());
    assert!(c.brain_lift(&next.lift(&uid(4, 3), &a, DEV, T0), true).is_err());
    assert!(c.brain_lift(&cc.lift(&uid(4, 4), &a, DEV, T0), true).is_err());
    // The authority's own retraction: lifted.
    let own = cc.lift_by(&cc.authority, &uid(4, 5), &a, DEV, 0, "cut-authority", T0, json!({}));
    assert_eq!(c.brain_lift(&own, false), Ok("pending"), "with the owner's part (rule 13.1)");
    assert_eq!(c.brain_lift(&own, true), Ok("held"));
}

/// Rule 16: a renewal reply's `witnessCertificates` gives the next year's
/// certificate for a pinned witness, taken only if the root signed it and
/// it is in the log; so a head after the old certificates end still counts
/// and a year's end never strands a standing wide cut.
/// Rules: API-7.4.16
#[test]
fn newer_witness_certificates_from_a_renewal_keep_heads_counting_past_the_year() {
    let mut cc = Cc::default();
    let witnesses = cc.log.witnesses.clone();
    let (from, to) = (T0 + 100 * DAY, T0 + 465 * DAY);
    let newer: Vec<Value> = witnesses.iter().map(|w| cc.certificate(w, &["witness"], &["all"], from, to)).collect();
    // The same, signed by another key, or without its log: never taken.
    let mut forged = newer[0].clone();
    forged["signature"] = json!(sign_as(&key(99), "certificate", &forged["certificate"]));
    let mut unlogged = newer[1].clone();
    unlogged.as_object_mut().unwrap().remove("log");
    let late = T0 + 300 * DAY;
    let all = cc.log.all();
    let cut = cc.log_cut(cc.cut_by(&cc.authority, &uid(2, 1), "brain-off", DEV, late, json!({})), late, &all);
    for (name, certs, lasting) in
        [("none", json!([]), false), ("bad", json!([forged, unlogged]), false), ("good", json!(newer), true)]
    {
        let mut c = rooted(&cc);
        c.brain_reply(&json!({"cuts": [], "lifts": [], "witnessCertificates": certs}), T0).unwrap();
        c.brain_signal(&cut, T0).unwrap();
        assert_eq!(
            saved_cut(&c, &uid(2, 1))["provisional"],
            !lasting,
            "{name}: the head after the old certificates end counts only with the new ones"
        );
        // A restart keeps them: another authority's cut under a late head.
        let saved = c.snapshot();
        let mut again = with_second_authority(&cc, true);
        again.restore(&saved).unwrap();
        let other = cc.log_cut(cc.cut_by(&key(41), &uid(2, 2), "brain-off", DEV, late, json!({})), late, &all);
        if lasting {
            again.brain_signal(&other, T0).unwrap();
            assert_eq!(saved_cut(&again, &uid(2, 2))["provisional"], false, "{name}: after a restart");
        } else {
            // Outside the log: one such cut per system in 30 days, whoever signs (rule 11).
            assert_eq!(again.brain_signal(&other, T0).unwrap_err().0, 409, "{name}: after a restart");
        }
    }
}

/// Rule 16: a revocation names the revoked certificate's `notAfter`; the
/// serial is dropped once the trusted time is more than the replay window
/// (30 days) past it, and a revocation without it is ignored.
/// Rules: API-7.4.9
#[test]
fn a_revocation_is_dropped_once_its_certificate_has_ended() {
    let mut cc = Cc::default();
    let mut c = rooted(&cc);
    c.brain_clock(0);
    let all = cc.log.all();
    let (ending, lasting, bare) = (uid(3, 70), uid(3, 71), uid(3, 72));
    let i = cc.log.append(json!({"kind": "revoke", "at": rfc(T0), "serial": ending, "notAfter": rfc(T0 + HOUR)}));
    let j = cc.log.append(json!({"kind": "revoke", "at": rfc(T0), "serial": lasting, "notAfter": rfc(T0 + DAY)}));
    let k = cc.log.append(json!({"kind": "revoke", "at": rfc(T0), "serial": bare}));
    let size = cc.log.entries.len();
    let proofs = json!([
        cc.log.inclusion(i, size, T0, &all),
        cc.log.inclusion(j, size, T0, &all),
        cc.log.inclusion(k, size, T0, &all)
    ]);
    c.brain_reply(&json!({"cuts": [], "lifts": [], "revocations": proofs}), 0).unwrap();
    assert_eq!(c.brain_switch_state()["revoked"], json!([ending, lasting]), "one without notAfter is ignored");
    c.brain_clock(HOUR / 2);
    // Any signal advances the clocks, whatever its verdict.
    let _ = c.brain_signal(&cc.cut(&uid(2, 1), T0), 0);
    assert_eq!(c.brain_switch_state()["revoked"], json!([ending, lasting]), "not yet ended");
    c.brain_clock(2 * HOUR);
    let _ = c.brain_signal(&cc.cut(&uid(2, 2), T0), 0);
    assert_eq!(c.brain_switch_state()["revoked"], json!([ending, lasting]), "ended, but within the replay window");
    c.brain_clock(30 * DAY + 2 * HOUR);
    let _ = c.brain_signal(&cc.cut(&uid(2, 3), T0), 0);
    assert_eq!(c.brain_switch_state()["revoked"], json!([lasting]), "dropped once its certificate ended 30 days ago");
}

// ================================================================ passkeys: Ed25519 and P-256

/// WebAuthn's signed message: `authenticatorData || SHA-256(clientDataJSON)`.
fn webauthn_message() -> Vec<u8> {
    use sha2::{Digest, Sha256};
    let mut m = Sha256::digest(b"heartcortex.ai").to_vec();
    m.extend_from_slice(&[0x05, 0, 0, 0, 9]);
    m.extend_from_slice(&Sha256::digest(br#"{"type":"webauthn.get","challenge":"x"}"#));
    m
}

fn p256_key() -> (p256::ecdsa::SigningKey, Vec<u8>) {
    let sk = p256::ecdsa::SigningKey::from_bytes(&[7u8; 32].into()).unwrap();
    let point = sk.verifying_key().to_encoded_point(false).as_bytes().to_vec();
    (sk, point)
}

/// Rule 13: a passkey entry's `publicKey` is the raw key its `alg` names: 32
/// bytes for Ed25519 (`alg` -8, or no `alg`), the 65-byte uncompressed point
/// for P-256 (`alg` -7). Every other pair is refused.
/// Rules: API-7.4.13
#[test]
fn a_passkeys_raw_key_and_its_alg_must_agree() {
    use switch::{passkey_key, PasskeyKey};
    let (_, point) = p256_key();
    assert_eq!(passkey_key(None, &[1; 32]), Some(PasskeyKey::Ed25519));
    assert_eq!(passkey_key(Some(-8), &[1; 32]), Some(PasskeyKey::Ed25519));
    assert_eq!(passkey_key(Some(-7), &point), Some(PasskeyKey::P256));
    assert_eq!(passkey_key(None, &point), None, "no alg means Ed25519");
    assert_eq!(passkey_key(Some(-8), &point), None);
    assert_eq!(passkey_key(Some(-7), &[1; 32]), None);
    assert_eq!(passkey_key(Some(-7), &point[..33]), None, "a compressed point is not the raw key");
    let mut compressed_tag = point.clone();
    compressed_tag[0] = 2;
    assert_eq!(passkey_key(Some(-7), &compressed_tag), None);
    assert_eq!(passkey_key(Some(-257), &[1; 32]), None, "RS256 is not a passkey alg here");
}

/// Rule 13: a system verifies P-256 passkeys too (ES256: the signature is
/// DER over the WebAuthn message), accepting a low or a high `s` as
/// WebAuthn does, and refusing a bad signature, bad DER and a point off
/// the curve.
/// Rules: API-7.4.13
#[test]
fn a_p256_passkey_assertion_verifies_with_a_low_or_a_high_s() {
    use p256::ecdsa::signature::Signer;
    use switch::{verify_passkey, PasskeyFail, PasskeyKey::P256};
    let (sk, point) = p256_key();
    let msg = webauthn_message();
    let sig: p256::ecdsa::Signature = sk.sign(&msg);
    let low = sig.normalize_s().unwrap_or(sig);
    assert_eq!(verify_passkey(P256, &point, &msg, low.to_der().as_bytes()), Ok(()));
    let (r, s) = low.split_scalars();
    let high = p256::ecdsa::Signature::from_scalars(r.to_bytes(), (-*s).to_bytes()).unwrap();
    assert_eq!(verify_passkey(P256, &point, &msg, high.to_der().as_bytes()), Ok(()), "a high s is accepted");
    let mut other = msg.clone();
    other[0] ^= 1;
    assert_eq!(verify_passkey(P256, &point, &other, low.to_der().as_bytes()), Err(PasskeyFail::Signature));
    assert_eq!(verify_passkey(P256, &point, &msg, &low.to_bytes()), Err(PasskeyFail::Form), "r || s is not DER");
    let mut trailing = low.to_der().as_bytes().to_vec();
    trailing.push(0);
    assert_eq!(verify_passkey(P256, &point, &msg, &trailing), Err(PasskeyFail::Form));
    let mut off = point.clone();
    off[64] ^= 1;
    assert_eq!(
        verify_passkey(P256, &off, &msg, low.to_der().as_bytes()),
        Err(PasskeyFail::Key),
        "a point off the curve"
    );
    assert_eq!(verify_passkey(P256, &point[..33], &msg, low.to_der().as_bytes()), Err(PasskeyFail::Key));
}

/// An Ed25519 passkey's signature is 64 bytes: a DER signature under an
/// Ed25519 key is refused for its form.
/// Rules: API-7.4.13
#[test]
fn an_ed25519_passkey_takes_only_a_64_byte_signature() {
    use p256::ecdsa::signature::Signer;
    use switch::{verify_passkey, PasskeyFail, PasskeyKey::Ed25519};
    let (sk, _) = p256_key();
    let msg = webauthn_message();
    let sig: p256::ecdsa::Signature = sk.sign(&msg);
    assert_eq!(verify_passkey(Ed25519, &[9; 32], &msg, sig.to_der().as_bytes()), Err(PasskeyFail::Form));
    assert!(verify_passkey(Ed25519, &[9; 32], &msg, &[0; 64]).is_err());
}

/// Part 9 P6-TOOL-CUT (Agents 1.1, HC 16.15.2(5); owner decision 9 Dec 2026):
/// while brainless or under Stop, every `ai` request that is not `read` is
/// refused `409 autonomy-stopped`, with one `detail` for every reason; an
/// AI's read, a person's command and an adopted Playbook behave as before.
#[test]
fn p6_tool_cut_no_ai_acts_after_a_cut_or_stop() {
    let cc = Cc::default();
    let invoke = |c: &mut Core, who: Caller, rate: f64, now: u64| -> (u16, Value) {
        static N: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
        let key = format!("cut-key-{:08}", N.fetch_add(1, std::sync::atomic::Ordering::Relaxed));
        let req = Request::json(
            "POST",
            &format!("/heart/v1/capabilities/{RAMP}/invoke"),
            &json!({"arguments": {"ramp_rate": rate}}),
            who,
        )
        .with_key(&key);
        match c.api(req, now) {
            Step::Done(r) => (r.status, r.json()),
            Step::Effect { .. } => (200, json!({"sent": true})),
        }
    };
    // Leased: the allowlisted AI command runs.
    let mut c = core(&cc);
    leased(&mut c, &cc, T0, 60, &["propose"]);
    let (s, _) = invoke(&mut c, agent(), 2.5, T0 + SEC);
    assert!(s < 300, "leased, allowlisted: runs ({s})");
    // The lease lapses: brainless. Refused, even allowlisted.
    let later = T0 + 61 * SEC;
    c.tick(later);
    assert_eq!(c.brain_state(), "brainless");
    let (s, lapse) = invoke(&mut c, agent(), 2.0, later);
    assert_eq!((s, lapse["code"].as_str()), (409, Some("autonomy-stopped")), "{lapse}");
    // Every AI-initiated change, also an operation, not only invoke.
    let r = post(&mut c, "/heart/v1/arrhythmias", &json!({"code": "sensors.stuck", "summary": "x"}), agent(), later);
    assert_eq!(r.status, 409, "{}", r.json());
    // An AI's read still answers; a person's command is not refused.
    match c.api(Request::get("/heart/v1/pulse", agent()), later) {
        Step::Done(r) => assert_eq!(r.status, 200),
        Step::Effect { .. } => panic!("a read needs no effect"),
    }
    let (s, b) = invoke(&mut c, person(), 2.0, later);
    assert!(s < 400, "a person's command: {s} {b}");
    // Stop while leased: the same refusal, with the same detail.
    let mut c = core(&cc);
    leased(&mut c, &cc, T0, 600, &["propose"]);
    let r = post(&mut c, "/heart/v1/tending/stop", &json!({}), person(), T0 + SEC);
    assert!(r.status < 300, "{}", r.json());
    let (s, stop) = invoke(&mut c, agent(), 2.0, T0 + 2 * SEC);
    assert_eq!((s, stop["code"].as_str()), (409, Some("autonomy-stopped")));
    assert_eq!(stop["detail"], lapse["detail"], "one detail whatever the reason");
}

/// P6-TOOL-CUT, the other side: an adopted Playbook (initiator `rule`) is not
/// an AI, so a lapse does not refuse it; its own allowlist entry still lets it run.
#[test]
fn p6_tool_cut_a_playbook_is_not_refused_by_a_lapse() {
    let cc = Cc::default();
    let mut cfg = Config::example();
    cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain"]);
    cfg.card["labels"] = json!({"fleet": FLEET});
    cfg.card["profiles"] = json!(["greenhouse"]);
    cfg.card["brain"] = cc.card_brain(false, &["all"]);
    cfg.custom = vec![ramp(false)];
    cfg.rules = vec![json!({"id": "r", "enabled": true, "status": "adopted", "when": {"event": "x.happened"},
        "then": {"capability": RAMP, "arguments": {"ramp_rate": 2.0}}})];
    cfg.autonomy_level = 5;
    let mut c = Core::new(cfg, [3; 32], T0).unwrap();
    assert_eq!(c.brain_state(), "brainless");
    c.record("x.happened", "domain", "info", None, "trigger");
    let list = get(&mut c, "/heart/v1/actions", T0);
    let a = &list["items"][0]["data"];
    assert_eq!(a["initiator"]["kind"], "rule", "{a}");
    assert_eq!(a["status"], "running", "the Playbook runs on its own entry: {a}");
}
