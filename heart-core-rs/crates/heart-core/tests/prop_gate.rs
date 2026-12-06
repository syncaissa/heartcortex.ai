//! Property tests: the approval gate, the allowlist and envelopes, stop, and
//! approvals (Part 6, Sections 2 to 4 and 6; Core Standard, Section 7.4;
//! DECISIONS D2 to D4, D8, D13).
//!
//! Each case builds a Core with one random capability, one random allowlist
//! entry, random current values, a random mode and Autonomy Level, maybe
//! presses stop, and then asks for the capability as a random initiator. The
//! outcome must be what the specification's gate gives, computed here from
//! the text, and the safety invariants are also checked one by one.
mod common;

use common::*;
use heart_core::gate::{self, Decision, Risk};
use heart_core::{Config, Core, Effect, Kind, Level, Request, Step};
use proptest::prelude::*;
use serde_json::{json, Map, Value};

const CAP: &str = "com.example.unit.set";
const OTHER: &str = "com.example.unit.other";
const ARGS: [&str; 2] = ["a", "b"];

// ---------------------------------------------------------------------------
// The gate on its own: every input, and the published vectors.

const KINDS: [Kind; 4] = [Kind::Rule, Kind::Ai, Kind::Peer, Kind::Human];
const RISKS: [Risk; 3] = [Risk::Read, Risk::Write, Risk::Destructive];
const MODES: [&str; 3] = ["observe", "suggest", "act"];

#[test]
fn the_gate_alone_holds_every_invariant_for_every_input() {
    let mut n = 0;
    for risk in RISKS {
        for physical in [false, true] {
            for kind in KINDS {
                for listed in [false, true] {
                    for mode in MODES {
                        for level in 0..=5u8 {
                            n += 1;
                            let d = gate::decide(risk, physical, kind, listed, mode, level);
                            let auto = kind != Kind::Human;
                            let why = format!(
                                "{risk:?} physical={physical} {kind:?} listed={listed} {mode} A{level} -> {d:?}"
                            );
                            if auto
                                && (risk == Risk::Destructive || (physical && matches!(kind, Kind::Ai | Kind::Peer)))
                            {
                                assert_ne!(d, Decision::Run, "destructive or physical from ai/peer/rule ran: {why}");
                                if risk != Risk::Read || physical {
                                    assert!(matches!(d, Decision::Approval | Decision::Refused), "{why}");
                                }
                            }
                            if auto && risk != Risk::Read && mode == "observe" {
                                assert_eq!(d, Decision::Refused, "observe must refuse: {why}");
                            }
                            if auto && risk != Risk::Read && mode == "suggest" {
                                assert_eq!(d, Decision::Approval, "suggest must ask: {why}");
                            }
                            if kind == Kind::Ai && risk != Risk::Read && d == Decision::Run {
                                assert!(mode == "act" && level == 5 && listed, "ai used the allowlist below A5: {why}");
                            }
                            if auto && risk == Risk::Write && !physical && mode == "act" && kind != Kind::Ai {
                                assert_eq!(d == Decision::Run, listed, "{why}");
                            }
                            if kind == Kind::Human {
                                // Only the owner's human envelope lets a physical write run without proof.
                                let want = if risk == Risk::Destructive || (risk == Risk::Write && physical && !listed)
                                {
                                    Decision::RunConfirmed
                                } else {
                                    Decision::Run
                                };
                                assert_eq!(d, want, "a person's own action: {why}");
                            }
                        }
                    }
                }
            }
        }
    }
    assert_eq!(n, 3 * 2 * 4 * 2 * 3 * 6);
}

#[test]
fn the_gate_agrees_with_every_published_vector() {
    // heart-core-rs/spec/1.0/conformance/gate.json is a byte-for-byte copy of
    // spec/core/conformance/gate.json in the specification.
    let vectors: Vec<Value> = serde_json::from_str(include_str!("../../../spec/1.0/conformance/gate.json")).unwrap();
    assert_eq!(vectors.len(), 768);
    for v in &vectors {
        let kind = Kind::parse(v["kind"].as_str().unwrap()).unwrap();
        let listed = v["allowlist"].as_array().is_some_and(|a| a.contains(&json!(kind.as_str())));
        let got = gate::decide(
            Risk::parse(v["risk"].as_str().unwrap()),
            v["physical"] == true,
            kind,
            listed,
            v["mode"].as_str().unwrap(),
            u8::try_from(v["level"].as_u64().unwrap()).unwrap(),
        );
        let want = match v["expected"].as_str().unwrap() {
            "run" => Decision::Run,
            "run-confirmed" => Decision::RunConfirmed,
            "refused" => Decision::Refused,
            "approval" => Decision::Approval,
            "never" => Decision::Never,
            other => panic!("unknown expected {other}"),
        };
        assert_eq!(got, want, "{v}");
        // And the vector itself satisfies the invariants.
        assert_eq!(
            spec_gate(
                v["risk"].as_str().unwrap(),
                v["physical"] == true,
                kind,
                listed,
                v["mode"].as_str().unwrap(),
                got_level(v),
                false
            ),
            want,
            "{v}"
        );
    }
}

fn got_level(v: &Value) -> u8 {
    u8::try_from(v["level"].as_u64().unwrap()).unwrap()
}

/// The gate as Part 6, Section 2.3 writes it (mode first, then the table, then
/// the adjustments). `unadopted_physical` is a Playbook running a physical
/// capability it was not adopted for (Part 6, Section 4.2).
fn spec_gate(
    risk: &str,
    physical: bool,
    kind: Kind,
    listed: bool,
    mode: &str,
    level: u8,
    unadopted_physical: bool,
) -> Decision {
    let auto = kind != Kind::Human;
    // Hazardous: never automatic; a person's own is armed with proof; an AI's
    // or a peer's asks a person (API Standard 6.3 rule 6).
    if risk == "hazardous" {
        return match kind {
            Kind::Rule => Decision::Never,
            Kind::Human => Decision::RunConfirmed,
            _ if mode == "observe" => Decision::Refused,
            _ => Decision::Approval,
        };
    }
    let risk = if physical && matches!(kind, Kind::Ai | Kind::Peer) { "destructive" } else { risk };
    // A Playbook may run a physical Action only if adopted as physical (Part 6,
    // Section 4.2), whatever its risk.
    if unadopted_physical {
        return if risk != "read" && mode == "observe" { Decision::Refused } else { Decision::Approval };
    }
    if risk == "read" {
        return Decision::Run;
    }
    if !auto {
        // A physical write inside the owner's human envelope runs without fresh proof (API Standard 6.3).
        return if risk == "destructive" || (physical && !listed) { Decision::RunConfirmed } else { Decision::Run };
    }
    match mode {
        "observe" => return Decision::Refused,
        "suggest" => return Decision::Approval,
        _ => {}
    }
    if risk == "destructive" {
        return Decision::Approval;
    }
    let may_use_list = kind != Kind::Ai || level == 5;
    if listed && may_use_list {
        Decision::Run
    } else {
        Decision::Approval
    }
}

// ---------------------------------------------------------------------------
// The gate inside the Core, through the API and through Playbooks.

#[derive(Clone, Debug)]
struct Limit {
    min: f64,
    max: f64,
    max_step: Option<f64>,
}

/// An allowlist entry: names our capability?, its initiators, its envelope.
type Entry = (bool, Vec<&'static str>, Option<Vec<(usize, Limit)>>);

#[derive(Clone, Debug)]
struct Case {
    risk: &'static str,
    physical: bool,
    /// Initiator kinds the capability accepts (`callers`).
    callers: Vec<&'static str>,
    kind: Kind,
    /// The allowlist entry, if any: names our capability?, initiators, envelope.
    entry: Option<Entry>,
    /// Current values the Core knows, per argument.
    previous: [Option<f64>; 2],
    /// Values asked for, per argument.
    args: [Option<f64>; 2],
    mode: &'static str,
    level: u8,
    stop: bool,
    adopted_physical: bool,
}

fn half_steps(lo: i32, hi: i32) -> impl Strategy<Value = f64> {
    (lo * 2..=hi * 2).prop_map(|x| f64::from(x) / 2.0)
}

fn limit() -> impl Strategy<Value = Limit> {
    (half_steps(-6, 6), half_steps(0, 8), prop::option::of(half_steps(0, 4))).prop_map(|(min, width, max_step)| Limit {
        min,
        max: min + width,
        max_step,
    })
}

fn kind() -> impl Strategy<Value = Kind> {
    prop_oneof![Just(Kind::Human), Just(Kind::Ai), Just(Kind::Peer), Just(Kind::Rule)]
}

fn subset(of: &'static [&'static str]) -> impl Strategy<Value = Vec<&'static str>> {
    prop::collection::vec(any::<bool>(), of.len())
        .prop_map(move |m| of.iter().zip(m).filter(|(_, k)| *k).map(|(s, _)| *s).collect())
}

fn case() -> impl Strategy<Value = Case> {
    let entry = prop::option::weighted(
        0.85,
        (
            prop::bool::weighted(0.9),
            subset(&["rule", "ai", "peer"]),
            prop::option::weighted(0.85, prop::collection::vec((0..2usize, limit()), 0..=2)),
        ),
    );
    (
        (prop_oneof![Just("read"), Just("write"), Just("write"), Just("destructive")], any::<bool>()),
        prop_oneof![1 => subset(&["human", "ai", "peer", "rule"]), 4 => Just(vec!["human", "ai", "peer", "rule"])],
        kind(),
        entry,
        [prop::option::weighted(0.8, half_steps(-8, 8)), prop::option::weighted(0.8, half_steps(-8, 8))],
        [prop::option::weighted(0.7, half_steps(-8, 8)), prop::option::weighted(0.5, half_steps(-8, 8))],
        (prop_oneof![Just("observe"), Just("suggest"), Just("act"), Just("act")], 0..=5u8, prop::bool::weighted(0.15)),
        any::<bool>(),
    )
        .prop_map(
            |((risk, physical), callers, kind, entry, previous, args, (mode, level, stop), adopted_physical)| Case {
                risk,
                physical,
                callers,
                kind,
                entry,
                previous,
                args,
                mode,
                level,
                stop,
                adopted_physical,
            },
        )
}

fn capability(c: &Case) -> Value {
    json!({"name": CAP, "kind": "command", "title": "Set", "description": "Sets two values.",
        "inputSchema": {"type": "object", "additionalProperties": false,
            "properties": {"a": {"type": "number"}, "b": {"type": "number"}}},
        "risk": c.risk, "privacy": "internal", "physical": c.physical, "callers": c.callers,
        "native": {"protocol": "modbus-tcp", "target": "unit:7",
            "request": {"function": 16, "register": 1, "a": "{{arguments.a}}", "b": "{{arguments.b}}"}}})
}

fn args_json(vals: &[Option<f64>; 2]) -> Value {
    let mut m = Map::new();
    for (i, v) in vals.iter().enumerate() {
        if let Some(v) = v {
            m.insert(ARGS[i].to_string(), json!(v));
        }
    }
    Value::Object(m)
}

fn entry_json(c: &Case) -> Option<Value> {
    let (ours, initiators, envelope) = c.entry.as_ref()?;
    let mut e = json!({"target": if *ours { CAP } else { OTHER }, "initiators": initiators});
    if let Some(limits) = envelope {
        let mut args = Map::new();
        for (i, l) in limits {
            let mut x = json!({"min": l.min, "max": l.max});
            if let Some(s) = l.max_step {
                x["maxStep"] = json!(s);
            }
            args.insert(ARGS[*i].to_string(), x);
        }
        e["envelope"] = json!({"arguments": args});
    }
    Some(e)
}

/// The arguments the Action changes: asked for, and different from the value
/// the Core knows (or with no known value).
fn changed(c: &Case) -> Vec<usize> {
    (0..2).filter(|&i| c.args[i].is_some() && c.args[i] != c.previous[i]).collect()
}

/// Core Standard 7.4 rule 2 / Part 6 2.3: does the entry match this Action?
fn spec_listed(c: &Case) -> bool {
    let Some((ours, initiators, envelope)) = &c.entry else { return false };
    if !ours || !initiators.contains(&c.kind.as_str()) {
        return false;
    }
    let changed = changed(c);
    if changed.is_empty() {
        return true;
    }
    let Some(limits) = envelope else { return false };
    changed.iter().all(|&i| {
        // The last entry for a name wins, as in a JSON object.
        let Some((_, l)) = limits.iter().rev().find(|(j, _)| *j == i) else { return false };
        let x = c.args[i].unwrap();
        if x < l.min || x > l.max {
            return false;
        }
        match l.max_step {
            None => true,
            Some(s) => c.previous[i].is_some_and(|p| (x - p).abs() <= s + 1e-9),
        }
    })
}

#[derive(Debug, PartialEq, Eq, Clone, Copy)]
enum Outcome {
    Ran,
    Waits,
    Refused,
    NotAllowed,
}

fn expected(c: &Case) -> Outcome {
    if !c.callers.contains(&c.kind.as_str()) {
        return Outcome::NotAllowed;
    }
    // One ceiling a person sets (Part 2, Section 7); Stop lowers it to 2.
    let max: u8 = match c.mode {
        "observe" => 2,
        "suggest" => 3,
        _ => 5,
    };
    let max = if c.stop { max.min(2) } else { max };
    let level = c.level.min(max);
    // The mode is never set: it follows from the current level.
    let mode = match level {
        0..=2 => "observe",
        3 => "suggest",
        _ => "act",
    };
    let unadopted = c.kind == Kind::Rule && c.physical && !c.adopted_physical;
    // Adopting the Playbook installed its own entry (Core Standard 7.6 rule
    // 5): none for a destructive capability or an unadopted physical one, and
    // otherwise one that holds each argument at the Playbook's value, so it
    // covers the Playbook's own run.
    let own_entry = c.kind == Kind::Rule && c.risk != "destructive" && !unadopted;
    match spec_gate(c.risk, c.physical, c.kind, spec_listed(c) || own_entry, mode, level, unadopted) {
        Decision::Run => Outcome::Ran,
        Decision::Refused => Outcome::Refused,
        _ => Outcome::Waits,
    }
}

struct Run {
    core: Core,
    outcome: Outcome,
    /// The arguments sent to the device, if it ran.
    sent: Option<Value>,
    /// The Action created, if any.
    action: Option<Value>,
}

fn sent_args(native: &Value) -> Value {
    let mut m = Map::new();
    for k in ARGS {
        if !native["request"][k].is_null() {
            m.insert(k.to_string(), native["request"][k].clone());
        }
    }
    Value::Object(m)
}

fn get(core: &mut Core, path: &str) -> Value {
    match core.api(Request::get(path, operator()), T0) {
        Step::Done(r) => r.json(),
        Step::Effect { .. } => panic!("reading needs no effect"),
    }
}

fn last_action(core: &mut Core) -> Option<Value> {
    get(core, "/heart/v1/actions")["items"].as_array().and_then(|a| a.first()).map(|a| a["data"].clone())
}

fn run(c: &Case) -> Run {
    run_with(c, None)
}

/// Like [`run`], but a person's invocation carries `actionId` and, from
/// `proof`, a proof of presence (API Standard 6.3, rules 1 and 3).
fn run_with(c: &Case, proof: Option<(&str, String)>) -> Run {
    let mut cfg = Config::example();
    cfg.custom = vec![capability(c)];
    cfg.allowlist = entry_json(c).into_iter().collect();
    cfg.autonomy_max = match c.mode {
        "observe" => 2,
        "suggest" => 3,
        _ => 5,
    };
    cfg.autonomy_level = c.level;
    if c.kind == Kind::Rule {
        let mut rule = json!({"id": "r1", "enabled": true, "status": "adopted", "description": "test rule",
            "when": {"signal": "trigger", "op": ">", "value": 0}, "then": {"capability": CAP, "arguments": args_json(&c.args)}});
        if c.adopted_physical {
            rule["adoptedPhysical"] = json!(true);
        }
        cfg.rules = vec![rule];
    }
    let mut core = Core::new(cfg, [9; 32], T0).unwrap();
    let prev = args_json(&c.previous);
    if prev.as_object().is_some_and(|m| !m.is_empty()) {
        core.setting(CAP, &prev, T0);
    }
    if c.stop {
        let Step::Done(r) = core.api(Request::json("POST", "/heart/v1/tending/stop", &json!({}), operator()), T0)
        else {
            panic!()
        };
        assert_eq!(r.status, 200);
    }
    let (outcome, sent) = if c.kind == Kind::Rule {
        core.vital("trigger", 1.0);
        let natives: Vec<Value> = core
            .take_effects()
            .into_iter()
            .filter_map(|(_, e)| match e {
                Effect::Native { native } if native["target"] == "unit:7" => Some(native),
                _ => None,
            })
            .collect();
        assert!(natives.len() <= 1);
        match natives.first() {
            Some(n) => (Outcome::Ran, Some(sent_args(n))),
            None => match last_action(&mut core) {
                Some(a) if a["status"] == "awaiting-approval" => (Outcome::Waits, None),
                Some(a) => panic!("a rule's Action neither ran nor waits: {a}"),
                // A rule that may not use the capability at all, or observe.
                None if !c.callers.contains(&"rule") => (Outcome::NotAllowed, None),
                None => (Outcome::Refused, None),
            },
        }
    } else {
        let mut who = caller(Some("asker"), c.kind, Level::Private, &ALL_SCOPES);
        let mut body = json!({"arguments": args_json(&c.args)});
        if let Some((id, digest)) = &proof {
            body["actionId"] = json!(id);
            who.presence = Some(digest.clone());
        }
        let mut r = Request::json("POST", &format!("/heart/v1/capabilities/{CAP}/invoke"), &body, who);
        r.idempotency_key = Some("k1".to_string());
        match core.api(r, T0) {
            Step::Effect { effect: Effect::Native { native }, .. } => (Outcome::Ran, Some(sent_args(&native))),
            Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
            Step::Done(r) => match (r.status, r.json()["code"].as_str().unwrap_or("")) {
                (202, _) => (Outcome::Waits, None),
                (409, "autonomy-stopped") => (Outcome::Refused, None),
                (403, "capability-not-allowed") => (Outcome::NotAllowed, None),
                (403, "presence-invalid") if proof.is_some() => (Outcome::Refused, None),
                (s, _) => panic!("unexpected answer {s}: {}", String::from_utf8_lossy(&r.body)),
            },
        }
    };
    let action = last_action(&mut core);
    Run { core, outcome, sent, action }
}

fn check_invariants(c: &Case, r: &Run) {
    let auto = c.kind != Kind::Human;
    let stopped_or_observe = c.stop || c.mode == "observe";
    // Physical counts as destructive for ai and peer only; for a Playbook a
    // physical `read` stays a read (Part 6, Section 2.3).
    let not_read = c.risk != "read" || (c.physical && matches!(c.kind, Kind::Ai | Kind::Peer));
    if r.outcome == Outcome::Ran && auto && not_read {
        // Nothing destructive or physical from ai or peer without a person.
        assert!(c.risk != "destructive", "a destructive Action from {:?} ran without a person", c.kind);
        assert!(
            !(c.physical && matches!(c.kind, Kind::Ai | Kind::Peer)),
            "a physical Action from {:?} ran without a person",
            c.kind
        );
        // observe (and stop) never acts; suggest never acts on its own.
        assert!(!stopped_or_observe, "a non-read Action from {:?} ran in observe / after stop", c.kind);
        assert!(c.mode != "suggest", "a non-read Action from {:?} ran by itself in suggest", c.kind);
        // ai uses the allowlist only at level 5 in act.
        if c.kind == Kind::Ai {
            assert!(c.mode == "act" && c.level == 5, "ai used the allowlist at A{} in {}", c.level, c.mode);
        }
        // A Playbook ran on its own entry, which holds each argument at the
        // Playbook's value (Core Standard 7.6 rule 5): it sent exactly those.
        if c.kind == Kind::Rule && !spec_listed(c) {
            assert_eq!(r.sent.as_ref(), Some(&args_json(&c.args)), "a Playbook went past its own entry");
            return;
        }
        // An entry matched: it names the target and lists this initiator kind.
        let (ours, initiators, envelope) = c.entry.as_ref().expect("ran with no allowlist entry");
        assert!(*ours && initiators.contains(&c.kind.as_str()), "an entry for {initiators:?} let {:?} act", c.kind);
        // Every changed argument is named in the envelope and inside it; an
        // argument the envelope does not name never changes automatically.
        let sent = r.sent.as_ref().unwrap();
        for i in 0..2 {
            let Some(x) = sent[ARGS[i]].as_f64() else { continue };
            if Some(x) == c.previous[i] {
                continue;
            }
            let limits = envelope.as_ref().unwrap_or_else(|| panic!("{} changed with no envelope", ARGS[i]));
            let (_, l) = limits
                .iter()
                .rev()
                .find(|(j, _)| *j == i)
                .unwrap_or_else(|| panic!("{} is not in the envelope but changed", ARGS[i]));
            assert!(x >= l.min && x <= l.max, "{} = {x} outside {}..{}", ARGS[i], l.min, l.max);
            if let Some(s) = l.max_step {
                let p = c.previous[i].expect("a maxStep move from an unknown value");
                assert!((x - p).abs() <= s + 1e-9, "{}: step {p} -> {x} larger than {s}", ARGS[i]);
            }
        }
    }
    if let Some(sent) = &r.sent {
        assert_eq!(sent, &args_json(&c.args), "the device got other values than asked for");
    }
    if r.outcome == Outcome::Waits {
        let a = r.action.as_ref().unwrap();
        assert_eq!(a["status"], "awaiting-approval");
        assert_eq!(a["arguments"], args_json(&c.args));
        assert!(a["expiresAt"].is_string(), "a waiting Action carries expiresAt (D7)");
    }
}

proptest! {
    #![proptest_config(config(512))]

    #[test]
    fn the_core_gate_matches_the_specification(c in case()) {
        let r = run(&c);
        check_invariants(&c, &r);
        prop_assert_eq!(r.outcome, expected(&c), "case {:?}", c);
    }
}

// ---------------------------------------------------------------------------
// Approvals (Part 6, Section 3.2; D4) and digests.

#[derive(Clone, Debug)]
enum Proof {
    Right,
    None,
    /// The right digest with one hex digit changed.
    Flipped(usize),
    /// The digest of the same Action with other arguments.
    OtherArguments,
    /// The right digest in upper case: a different string.
    Upper,
}

#[derive(Clone, Debug)]
struct Approval {
    kind: Kind,
    /// The approver is the initiator's own principal.
    same_principal: bool,
    proof: Proof,
    decision: &'static str,
}

fn approval() -> impl Strategy<Value = Approval> {
    (
        prop_oneof![4 => Just(Kind::Human), 1 => Just(Kind::Ai), 1 => Just(Kind::Peer), 1 => Just(Kind::Rule)],
        prop::bool::weighted(0.3),
        prop_oneof![4 => Just(Proof::Right), 1 => Just(Proof::None), 1 => (0..64usize).prop_map(Proof::Flipped),
            1 => Just(Proof::OtherArguments), 1 => Just(Proof::Upper)],
        prop_oneof![6 => Just("approve"), 1 => Just("deny"), 1 => Just("cancel")],
    )
        .prop_map(|(kind, same_principal, proof, decision)| Approval { kind, same_principal, proof, decision })
}

/// A case whose Action waits for a person.
fn waiting_case() -> impl Strategy<Value = Case> {
    case().prop_filter("the Action must wait", |c| expected(c) == Outcome::Waits)
}

proptest! {
    #![proptest_config(config(512))]

    #[test]
    fn only_a_present_person_who_is_not_the_initiator_approves_that_exact_digest(c in waiting_case(), a in approval()) {
        let mut r = run(&c);
        let action = r.action.clone().unwrap();
        let id = action["id"].as_str().unwrap().to_string();
        let digest = action["digest"].as_str().unwrap().to_string();

        // The digest is the one the specification defines (RFC 8785).
        prop_assert_eq!(&digest, &spec_digest(&action, None), "digest is not SHA-256 over the RFC 8785 JSON of {}", action);
        // Any change to the arguments changes it.
        let mut other = action.clone();
        let mut moved = other["arguments"].clone();
        let first = moved.as_object().and_then(|m| m.keys().next().cloned());
        match first {
            Some(k) => moved[&k] = json!(moved[&k].as_f64().unwrap() + 0.5),
            None => moved["a"] = json!(0.0),
        }
        other["arguments"] = moved;
        let other_digest = spec_digest(&other, None);
        prop_assert_ne!(&other_digest, &digest);

        let initiator_principal = if c.kind == Kind::Rule { "r1" } else { "asker" };
        let principal = if a.same_principal { initiator_principal } else { "op2" };
        let mut who = caller(Some(principal), a.kind, Level::Private, &ALL_SCOPES);
        who.presence = match &a.proof {
            Proof::Right => Some(digest.clone()),
            Proof::None => None,
            Proof::Flipped(i) => {
                let mut b = digest.clone().into_bytes();
                b[*i] = if b[*i] == b'0' { b'1' } else { b'0' };
                Some(String::from_utf8(b).unwrap())
            }
            Proof::OtherArguments => Some(other_digest.clone()),
            Proof::Upper => Some(digest.to_uppercase()).filter(|u| *u != digest).or_else(|| Some(other_digest.clone())),
        };
        let body = json!({"decision": a.decision});
        let step = r.core.api(Request::json("POST", &format!("/heart/v1/actions/{id}/decision"), &body, who), T0);
        let (accepted, sent) = match step {
            Step::Effect { effect: Effect::Native { native }, .. } => (true, Some(sent_args(&native))),
            Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
            Step::Done(resp) => (resp.status < 300, None),
        };
        let human = a.kind == Kind::Human;
        // The approver may be the person an AI acted for (`onBehalfOf`); the
        // reference Core records the AI token's principal there. Every other
        // initiator, a person included, is named in `initiator.id` and may
        // never approve its own Action (API Standard 6.3).
        let is_initiator = a.same_principal && c.kind != Kind::Ai;
        if a.decision == "approve" {
            // A human, not the initiator, with proof for this exact digest.
            let may = human && matches!(a.proof, Proof::Right) && !is_initiator;
            prop_assert_eq!(accepted, may, "approval by {:?} (same principal {}) with {:?} for an Action from {:?}", a.kind, a.same_principal, a.proof, c.kind);
            if let Some(sent) = sent {
                prop_assert_eq!(sent, args_json(&c.args), "approval sent other values than the ones approved");
            }
            if accepted {
                let after = get(&mut r.core, &format!("/heart/v1/actions/{id}"))["data"].clone();
                prop_assert_eq!(&after["digest"], &json!(digest), "the digest changed after approval");
                prop_assert_eq!(&after["arguments"], &action["arguments"]);
            }
        } else {
            // deny and cancel need no proof, and only lower risk: any person
            // may, the one who asked included.
            let may = human;
            prop_assert_eq!(accepted, may, "{} by {:?}", a.decision, a.kind);
            prop_assert!(sent.is_none(), "deny or cancel sent something to the device");
        }
    }
}

proptest! {
    #![proptest_config(config(256))]

    /// API Standard 6.3, rules 1 and 3: a person's own destructive or physical
    /// request runs at once when it carries `actionId` and proof of presence
    /// for that Action's digest, computed by the client before sending. Any
    /// other proof is refused (`403 presence-invalid`) and nothing is sent.
    #[test]
    fn a_person_alone_runs_their_own_request_with_proof_in_one_call(c in waiting_case(), proof in prop_oneof![
        3 => Just(Proof::Right), 1 => (0..64usize).prop_map(Proof::Flipped), 1 => Just(Proof::OtherArguments)]) {
        prop_assume!(c.kind == Kind::Human);
        let id = "0a1b2c3d-4e5f-4a6b-8c7d-8e9f0a1b2c3d";
        let mut draft = json!({"id": id, "capability": CAP, "arguments": args_json(&c.args), "physical": c.physical});
        let right = spec_digest(&draft, None);
        draft["arguments"]["zz"] = json!(1);
        let digest = match &proof {
            Proof::Right => right.clone(),
            Proof::Flipped(i) => {
                let mut b = right.clone().into_bytes();
                b[*i] = if b[*i] == b'0' { b'1' } else { b'0' };
                String::from_utf8(b).unwrap()
            }
            _ => spec_digest(&draft, None),
        };
        let mut r = run_with(&c, Some((id, digest)));
        if matches!(proof, Proof::Right) {
            prop_assert_eq!(r.outcome, Outcome::Ran, "a person's proof in the request runs it at once");
            prop_assert_eq!(r.sent.clone().unwrap(), args_json(&c.args));
            let a = get(&mut r.core, &format!("/heart/v1/actions/{id}"))["data"].clone();
            prop_assert_eq!(&a["digest"], &json!(right));
        } else {
            prop_assert_eq!(r.outcome, Outcome::Refused, "a proof for another digest is refused");
            prop_assert!(r.sent.is_none());
            prop_assert_eq!(get(&mut r.core, "/heart/v1/actions")["items"].as_array().map(Vec::len), Some(0));
        }
    }
}

/// Part 6, Section 3.2, item 3: "The approver MUST NOT be the Action's
/// initiator ... A person who starts a destructive or physical Action
/// themselves does not approve it afterwards: they send proof of presence with
/// the request itself." The client chooses the `actionId`, so it can prove
/// presence for the digest before sending (API Standard 6.3, rule 1).
#[test]
fn a_person_never_approves_their_own_action_afterwards() {
    let c = Case {
        risk: "destructive",
        physical: false,
        callers: vec!["human"],
        kind: Kind::Human,
        entry: None,
        previous: [None, None],
        args: [Some(1.0), None],
        mode: "act",
        level: 4,
        stop: false,
        adopted_physical: false,
    };
    let mut r = run(&c);
    let action = r.action.clone().unwrap();
    let mut me = caller(Some("asker"), Kind::Human, Level::Private, &ALL_SCOPES);
    me.presence = action["digest"].as_str().map(ToString::to_string);
    let id = action["id"].as_str().unwrap();
    let step = r.core.api(
        Request::json("POST", &format!("/heart/v1/actions/{id}/decision"), &json!({"decision": "approve"}), me),
        T0,
    );
    assert!(matches!(step, Step::Done(ref resp) if resp.status == 403), "the initiator approved their own Action");
}

// ---------------------------------------------------------------------------
// Regression tests for failures found by these properties.

/// Found by `only_a_present_person_...`: the digest used serde_json's
/// formatting, so `{"a": 2.0}` was hashed as `2.0` where RFC 8785 writes `2`.
#[test]
fn regression_the_digest_is_rfc_8785_for_whole_numbers() {
    let c = Case {
        risk: "destructive",
        physical: false,
        callers: vec!["human", "ai"],
        kind: Kind::Ai,
        entry: None,
        previous: [None, None],
        args: [Some(2.0), Some(1e21)],
        mode: "act",
        level: 5,
        stop: false,
        adopted_physical: false,
    };
    let r = run(&c);
    let action = r.action.unwrap();
    assert_eq!(action["digest"], json!(spec_digest(&action, None)));
}

/// Found by `the_core_gate_matches_the_specification`: in `observe`, a
/// Playbook's `read` Action was dropped, although the mode refuses only
/// non-read Actions (Part 6, Section 2.3 and 6.1).
#[test]
fn regression_a_playbook_may_still_read_in_observe() {
    let c = Case {
        risk: "read",
        physical: false,
        callers: vec!["rule"],
        kind: Kind::Rule,
        entry: None,
        previous: [None, None],
        args: [None, None],
        mode: "observe",
        level: 2,
        stop: false,
        adopted_physical: false,
    };
    assert_eq!(run(&c).outcome, Outcome::Ran);
    let c = Case { risk: "write", ..c };
    assert_eq!(run(&c).outcome, Outcome::Refused, "a write is still refused");
}
