//! Property tests: Trials (Core Standard, Sections 7.3 to 7.5; DECISIONS D9
//! to D14).
//!
//! Each case builds a Core with one supervisory setting (`r`, and a second
//! argument `m`), a random allowlist entry and envelope, random guards, and
//! then plays a random story: Proposals, device answers (some failing),
//! signal samples, time passing, approvals, denials, stop, restarts and state
//! changes. After every event the Trials are checked against the rules.
mod common;

use common::*;
use heart_core::time::{parse_rfc3339, rfc3339};
use heart_core::{Config, Core, Effect, Kind, Level, Request, Step};
use proptest::prelude::*;
use serde_json::{json, Map, Value};
use std::collections::{BTreeMap, VecDeque};

const CAP: &str = "com.example.ac.set_ramp";
const SIGNAL: &str = "room.overshoot";
const DAY: u64 = 86_400_000;

#[derive(Clone, Debug)]
struct Check {
    feature: Option<&'static str>,
    op: &'static str,
    value: f64,
    within: Option<u64>,
}

#[derive(Clone, Debug)]
struct Proposal {
    steps: Vec<f64>,
    waits: Vec<u64>,
    /// Also change `m`, to this value, in the last step.
    m: Option<f64>,
    expect: Vec<Check>,
    undo: Vec<Check>,
    new_alert: bool,
    /// The brain tries to say what to restore.
    with_previous: bool,
    via_api: bool,
}

#[derive(Clone, Debug)]
enum Ev {
    Propose(Proposal),
    /// Answer the oldest `n` waiting effects; `fail` makes the first one fail.
    Device {
        n: usize,
        fail: bool,
    },
    Vital(f64),
    Advance(u64),
    Stop,
    Approve,
    Deny,
    Restart,
    SetState(bool),
    /// A person sets the value by hand.
    Person(f64),
}

#[derive(Clone, Debug)]
struct Setup {
    physical: bool,
    level: u8,
    suggest: bool,
    initiators: Vec<&'static str>,
    min: f64,
    max: f64,
    max_step: Option<f64>,
    m_in_envelope: bool,
    max_per_day: Option<u64>,
    cooldown: Option<u64>,
    when_states: bool,
    min_interval: Option<u64>,
    known_r: Option<f64>,
    known_m: Option<f64>,
}

fn tenths(lo: i32, hi: i32) -> impl Strategy<Value = f64> {
    (lo..=hi).prop_map(|x| f64::from(x) / 10.0 * 5.0)
}

fn setup() -> impl Strategy<Value = Setup> {
    (
        (prop::bool::weighted(0.25), prop_oneof![1 => Just(4u8), 4 => Just(5u8)], prop::bool::weighted(0.1)),
        prop_oneof![3 => Just(vec!["ai"]), 2 => Just(vec!["ai", "rule"]), 1 => Just(vec!["rule"]), 1 => Just(vec![])],
        (tenths(0, 4), tenths(1, 16), prop::option::weighted(0.7, tenths(1, 6)), prop::bool::weighted(0.3)),
        (
            prop::option::weighted(0.6, 1..4u64),
            prop::option::weighted(0.5, prop_oneof![Just(60u64), Just(600), Just(3600)]),
        ),
        (prop::bool::weighted(0.25), prop::option::weighted(0.2, prop_oneof![Just(60u64), Just(900)])),
        (prop::option::weighted(0.9, tenths(0, 10)), prop::option::weighted(0.6, tenths(0, 16))),
    )
        .prop_map(
            |(
                (physical, level, suggest),
                initiators,
                (min, width, max_step, m_in),
                (max_per_day, cooldown),
                (when_states, min_interval),
                (known_r, known_m),
            )| Setup {
                physical,
                level,
                suggest,
                initiators,
                min,
                max: min + width,
                max_step,
                m_in_envelope: m_in,
                max_per_day,
                cooldown,
                when_states,
                min_interval,
                known_r,
                known_m,
            },
        )
}

fn check() -> impl Strategy<Value = Check> {
    (
        prop_oneof![3 => Just(None), 1 => Just(Some("value")), 1 => Just(Some("max"))],
        prop_oneof![Just("<"), Just("<="), Just(">"), Just(">="), Just("!=")],
        tenths(0, 6),
        prop::option::weighted(0.6, prop_oneof![Just(60u64), Just(600), Just(1800), Just(3600)]),
    )
        .prop_map(|(feature, op, value, within)| Check { feature, op, value, within })
}

/// An undo check that holds only for high samples, most of the time.
fn undo_check() -> impl Strategy<Value = Check> {
    prop_oneof![
        3 => (tenths(5, 6), prop::option::weighted(0.6, prop_oneof![Just(60u64), Just(600), Just(1800)]))
            .prop_map(|(value, within)| Check { feature: None, op: ">", value, within }),
        1 => check(),
    ]
}

fn proposal() -> impl Strategy<Value = Proposal> {
    (
        prop::collection::vec(tenths(0, 10), 1..4),
        prop::collection::vec(prop_oneof![Just(0u64), Just(60), Just(600)], 3),
        prop::option::weighted(0.2, tenths(0, 16)),
        prop::collection::vec(check(), 1..3),
        prop::collection::vec(undo_check(), 0..3),
        prop::bool::weighted(0.2),
        prop::bool::weighted(0.08),
        any::<bool>(),
    )
        .prop_map(|(steps, waits, m, expect, undo, new_alert, with_previous, via_api)| Proposal {
            steps,
            waits,
            m,
            expect,
            undo,
            new_alert,
            with_previous,
            via_api,
        })
}

fn event() -> impl Strategy<Value = Ev> {
    prop_oneof![
        4 => proposal().prop_map(Ev::Propose),
        6 => (1..4usize, prop::bool::weighted(0.1)).prop_map(|(n, fail)| Ev::Device { n, fail }),
        7 => tenths(0, 6).prop_map(Ev::Vital),
        6 => prop_oneof![3 => Just(1u64), 3 => Just(30), 3 => Just(60), 2 => Just(300), 2 => Just(600), 1 => Just(1800), 1 => Just(3600), 1 => Just(7200), 1 => Just(86_400)].prop_map(Ev::Advance),
        1 => Just(Ev::Stop),
        3 => Just(Ev::Approve),
        1 => Just(Ev::Deny),
        1 => Just(Ev::Restart),
        1 => any::<bool>().prop_map(Ev::SetState),
        1 => tenths(0, 16).prop_map(Ev::Person),
    ]
}

fn config_for(s: &Setup) -> Config {
    let mut cap = json!({"name": CAP, "kind": "command", "title": "Ramp rate", "description": "How fast to move to the target.",
        "inputSchema": {"type": "object", "additionalProperties": false,
            "properties": {"r": {"type": "number", "minimum": 0, "maximum": 8}, "m": {"type": "number", "minimum": 0, "maximum": 8}}},
        "risk": "write", "privacy": "internal", "physical": s.physical, "callers": ["human", "ai", "rule"],
        "native": {"protocol": "modbus-tcp", "target": "unit:3", "request": {"function": 16, "register": 1, "r": "{{arguments.r}}", "m": "{{arguments.m}}"}}});
    let mut guards = Map::new();
    if s.when_states {
        guards.insert("whenStates".into(), json!(["running"]));
    }
    if let Some(g) = s.min_interval {
        guards.insert("minIntervalSec".into(), json!(g));
    }
    if !guards.is_empty() {
        cap["guards"] = Value::Object(guards);
    }
    let mut limits = json!({"r": {"min": s.min, "max": s.max}});
    if let Some(st) = s.max_step {
        limits["r"]["maxStep"] = json!(st);
    }
    if s.m_in_envelope {
        limits["m"] = json!({"min": 0.0, "max": 8.0});
    }
    let mut env = json!({"arguments": limits});
    if let Some(n) = s.max_per_day {
        env["maxPerDay"] = json!(n);
    }
    if let Some(c) = s.cooldown {
        env["cooldownSec"] = json!(c);
    }
    let mut cfg = Config::example();
    cfg.custom = vec![cap];
    cfg.allowlist = vec![json!({"target": CAP, "initiators": s.initiators, "envelope": env})];
    cfg.autonomy_level = s.level;
    if s.suggest {
        cfg.autonomy_max = 3;
    }
    cfg
}

fn check_json(c: &Check) -> Value {
    let mut j = json!({"signal": SIGNAL, "op": c.op, "value": c.value});
    if let Some(f) = c.feature {
        j["feature"] = json!(f);
    }
    if let Some(w) = c.within {
        j["withinSec"] = json!(w);
    }
    j
}

fn proposal_json(p: &Proposal, id: &str) -> Value {
    let mut plan: Vec<Value> = p.steps.iter().map(|r| json!({"r": r})).collect();
    if let Some(m) = p.m {
        plan.last_mut().unwrap()["m"] = json!(m);
    }
    let mut j = json!({"id": id, "target": CAP, "arguments": plan.last().unwrap().clone(),
        "expect": p.expect.iter().map(check_json).collect::<Vec<_>>(),
        "basis": "a property test", "createdAt": rfc3339(T0), "brain": {"tier": "cloud"}});
    let mut undo = json!({"any": p.undo.iter().map(check_json).collect::<Vec<_>>()});
    if p.new_alert || p.undo.is_empty() {
        undo["newAlert"] = json!("error");
    }
    j["undoIf"] = undo;
    if plan.len() > 1 {
        j["steps"] = json!(plan
            .iter()
            .enumerate()
            .map(|(i, a)| json!({"arguments": a, "waitSec": p.waits[i % p.waits.len()]}))
            .collect::<Vec<_>>());
    }
    if p.with_previous && !p.via_api {
        j["previous"] = json!({"r": 99});
    }
    j
}

fn brain() -> heart_core::Caller {
    caller(Some("cloud-brain"), Kind::Ai, Level::Internal, &["heart.propose"])
}

/// One Trial as seen from outside, with what this test recorded about it.
#[derive(Debug, Default, Clone)]
struct Seen {
    state: String,
    /// Core's known values when it was proposed (this test's own model).
    known: BTreeMap<String, f64>,
    proposal: Value,
    automatic: bool,
    started: Option<u64>,
    ended: Option<u64>,
    last_step: Option<u64>,
    /// Values sent so far by this Trial's steps, from `previous`.
    current: BTreeMap<String, f64>,
}

struct H {
    s: Setup,
    core: Core,
    now: u64,
    pending: VecDeque<(u64, Effect)>,
    /// What the Core can know: values set by a person, the product, or
    /// written successfully to the device.
    known: BTreeMap<String, f64>,
    trials: BTreeMap<String, Seen>,
    samples: Vec<(u64, f64)>,
    stopped: bool,
    running_state: bool,
    sent_times: Vec<u64>,
    next_id: u64,
    log: Vec<String>,
    /// A first step sent during `propose`, before the Trial is registered.
    first_sent: Option<(String, BTreeMap<String, f64>)>,
}

fn states_ok(from: &str, to: &str) -> bool {
    if from == to {
        return true;
    }
    // D11 / Core Standard 7.5's table, plus passing through `undoing` (and
    // `running`) within one event.
    matches!(
        (from, to),
        ("awaiting-approval", "running" | "refused" | "stopped")
            | ("running", "kept" | "undoing" | "refused")
            | ("undoing", "undone" | "stopped" | "undo-failed")
            | ("running", "undone" | "stopped" | "undo-failed")
    )
}

/// Outcome tally across cases, printed with HEART_PROP_STATS=1 so a reader
/// can see the generator reaches every state.
static TALLY: std::sync::Mutex<BTreeMap<String, u64>> = std::sync::Mutex::new(BTreeMap::new());

fn tally(key: &str) {
    *TALLY.lock().unwrap().entry(key.to_string()).or_default() += 1;
}

const FINAL: [&str; 5] = ["kept", "undone", "refused", "stopped", "undo-failed"];

impl H {
    fn new(s: Setup) -> H {
        let mut core = Core::new(config_for(&s), [5; 32], T0).unwrap();
        let mut known = BTreeMap::new();
        let mut v = Map::new();
        if let Some(r) = s.known_r {
            v.insert("r".into(), json!(r));
            known.insert("r".to_string(), r);
        }
        if let Some(m) = s.known_m {
            v.insert("m".into(), json!(m));
            known.insert("m".to_string(), m);
        }
        if !v.is_empty() {
            core.setting(CAP, &Value::Object(v), T0);
        }
        H {
            s,
            core,
            now: T0,
            pending: VecDeque::new(),
            known,
            trials: BTreeMap::new(),
            samples: Vec::new(),
            stopped: false,
            running_state: true,
            sent_times: Vec::new(),
            next_id: 1,
            log: Vec::new(),
            first_sent: None,
        }
    }

    fn take(&mut self, step: Step) -> Option<heart_core::Response> {
        let out = match step {
            Step::Done(r) => Some(r),
            Step::Effect { token, effect } => {
                self.emitted(token, &effect);
                self.pending.push_back((token, effect));
                None
            }
        };
        for (token, effect) in self.core.take_effects() {
            self.emitted(token, &effect);
            self.pending.push_back((token, effect));
        }
        out
    }

    fn action(&mut self, id: &str) -> Value {
        match self.core.api(Request::get(&format!("/heart/v1/actions/{id}"), operator()), self.now) {
            Step::Done(r) => r.json()["data"].clone(),
            Step::Effect { .. } => panic!("reading needs no effect"),
        }
    }

    /// Checks every effect the moment the Core asks for it.
    fn emitted(&mut self, token: u64, effect: &Effect) {
        let Effect::Native { native } = effect else { panic!("unexpected effect {effect:?}") };
        let Some(action_id) = self.core.action_for(token).map(ToString::to_string) else { return };
        let a = self.action(&action_id);
        let undo = a["explanation"].as_str().is_some_and(|e| e.starts_with("Undo:"));
        let kind = a["initiator"]["kind"].as_str().unwrap_or("").to_string();
        let why = format!("{} ({kind}, {})", a["explanation"], a["id"]);
        // Guards hold at the moment of sending (Part 6, Section 9.1; Core 7.5 rule 3).
        if self.s.when_states {
            assert!(self.running_state, "sent while the whenStates guard fails: {why}\n{}", self.log.join("\n"));
        }
        if let Some(g) = self.s.min_interval {
            if let Some(last) = self.sent_times.last() {
                assert!(
                    self.now - last >= g * 1000,
                    "sent {} s after the last send, minIntervalSec {g}: {why}",
                    (self.now - last) / 1000
                );
            }
        }
        self.sent_times.push(self.now);
        // After stop, the undo is the only automatic action (D8).
        if self.stopped && kind != "human" {
            assert!(undo, "after stop, a new {kind} Action was sent: {why}\n{}", self.log.join("\n"));
        }
        let Some(trial) = a["trialId"].as_str().map(ToString::to_string) else { return };
        let t = self.trial(&trial);
        let seen = self.trials.get(&trial).cloned().unwrap_or_default();
        let sent: BTreeMap<String, f64> =
            ["r", "m"].iter().filter_map(|k| native["request"][*k].as_f64().map(|v| (k.to_string(), v))).collect();
        if undo {
            // The undo restores exactly the values the Core read before step 1.
            assert_eq!(a["arguments"], t["previous"], "the undo restores something else: {why}");
            let prev: BTreeMap<String, f64> =
                t["previous"].as_object().unwrap().iter().map(|(k, v)| (k.clone(), v.as_f64().unwrap())).collect();
            assert_eq!(prev, seen.known, "previous is not what the Core knew before step 1");
            assert_eq!(sent, seen.known, "the undo sent other values");
            return;
        }
        if !self.trials.contains_key(&trial) {
            self.first_sent = Some((trial, sent));
            return;
        }
        self.check_step(&trial, &sent);
    }

    /// Steps of an automatic Trial never leave the envelope (D13).
    fn check_step(&mut self, trial: &str, sent: &BTreeMap<String, f64>) {
        let seen = self.trials[trial].clone();
        if seen.automatic {
            let mut current = seen.current.clone();
            for (k, x) in sent {
                if current.get(k) == Some(x) {
                    continue;
                }
                if k == "r" {
                    assert!(
                        *x >= self.s.min - 1e-9 && *x <= self.s.max + 1e-9,
                        "r = {x} outside {}..{}",
                        self.s.min,
                        self.s.max
                    );
                    if let Some(st) = self.s.max_step {
                        let from = current.get("r").copied().expect("maxStep from an unknown value");
                        assert!((x - from).abs() <= st + 1e-9, "a step from {from} to {x} is larger than {st}");
                    }
                } else {
                    assert!(self.s.m_in_envelope, "m is not in the envelope but changed automatically");
                }
                current.insert(k.clone(), *x);
            }
            self.trials.get_mut(trial).unwrap().current = current;
        }
    }

    fn trial(&mut self, id: &str) -> Value {
        self.core.trial(id, Level::Private).expect("a Trial is visible to private clearance")["data"].clone()
    }

    fn propose(&mut self, p: &Proposal) {
        let id = format!("7a2b3c4d-5e6f-4a7b-8c9d-{:012x}", self.next_id);
        self.next_id += 1;
        let body = proposal_json(p, &id);
        let result: Result<String, (u16, String)> = if p.via_api {
            // The body is the Proposal itself.
            let mut delivered = body.clone();
            if p.with_previous {
                delivered["previous"] = json!({"r": 99});
            }
            let step =
                self.core.api(Request::json("POST", "/heart/v1/tending/proposals", &delivered, brain()), self.now);
            let r = self.take(step).expect("a Proposal is answered at once");
            let v = r.json();
            if r.status == 202 {
                Ok(v["data"]["id"].as_str().unwrap().to_string())
            } else {
                assert!((400..500).contains(&r.status), "{}: {v}", r.status);
                Err((r.status, v["code"].as_str().unwrap_or("").to_string()))
            }
        } else {
            let r = self.core.propose(&body, self.now).map_err(|e| (e.status, e.code.to_string()));
            self.take(Step::Done(heart_core::Response {
                status: 0,
                content_type: String::new(),
                headers: vec![],
                body: vec![],
            }));
            r
        };
        if p.with_previous {
            assert_eq!(result, Err((400, "invalid-request".to_string())), "a body with previous must be refused");
            return;
        }
        let Ok(action) = result else {
            let (status, code) = result.unwrap_err();
            // Refusals must be the documented ones (D12).
            assert!(
                matches!(
                    (status, code.as_str()),
                    (400, "invalid-request")
                        | (409, "conflict" | "autonomy-stopped")
                        | (422, "out-of-range" | "cannot-undo")
                ),
                "unexpected refusal {status} {code}"
            );
            if code == "autonomy-stopped" {
                assert!(self.stopped || self.core_mode() == "observe", "autonomy-stopped outside observe");
            }
            if code == "cannot-undo" {
                let keys: Vec<&str> = if p.m.is_some() { vec!["r", "m"] } else { vec!["r"] };
                assert!(keys.iter().any(|k| !self.known.contains_key(*k)), "cannot-undo although every value is known");
            }
            return;
        };
        let trial = self.core.trial_of_action(&action).expect("the first Action belongs to a Trial");
        let t = self.trial(&trial);
        // D10: every argument it will change was read by the Core itself.
        let prev = t["previous"].as_object().cloned().unwrap_or_default();
        for k in ["r", "m"] {
            if k == "r" || p.m.is_some() {
                assert!(prev.contains_key(k), "Trial accepted although {k} is unknown");
            }
        }
        let known: BTreeMap<String, f64> = prev.iter().map(|(k, v)| (k.clone(), v.as_f64().unwrap())).collect();
        assert_eq!(known, self.known, "previous {:?} is not what the Core knew {:?}", known, self.known);
        let state = t["state"].as_str().unwrap().to_string();
        assert!(matches!(state.as_str(), "awaiting-approval" | "running" | "refused"), "a new Trial is {state}");
        let automatic = t["approvedBy"]["kind"] == "allowlist";
        if automatic {
            // Only a non-physical change, in act, at A5, for an entry listing ai.
            assert!(!self.s.physical, "a physical change ran without a person");
            assert!(
                !self.s.suggest && !self.stopped && self.s.level == 5,
                "ran by itself in suggest, observe or below A5"
            );
            assert!(self.s.initiators.contains(&"ai"), "the entry does not list ai");
        }
        let seen = Seen {
            state: "awaiting-approval".to_string(),
            known: self.known.clone(),
            proposal: body,
            automatic,
            current: self.known.clone(),
            ..Seen::default()
        };
        self.trials.insert(trial.clone(), seen);
        if let Some((t, sent)) = self.first_sent.take() {
            assert_eq!(t, trial);
            self.check_step(&trial, &sent);
        }
    }

    fn core_mode(&mut self) -> String {
        match self.core.api(Request::get("/heart/v1/tending/autonomy", operator()), self.now) {
            Step::Done(r) => r.json()["data"]["mode"].as_str().unwrap_or("").to_string(),
            Step::Effect { .. } => panic!(),
        }
    }

    fn device(&mut self, n: usize, fail: bool) {
        for i in 0..n {
            let Some((token, effect)) = self.pending.pop_front() else { return };
            let ok = !(fail && i == 0);
            let action = self.core.action_for(token).map(ToString::to_string);
            let step =
                self.core.resume(token, if ok { Ok(json!({})) } else { Err("device said no".to_string()) }, self.now);
            if ok {
                if let (Effect::Native { native }, Some(_)) = (&effect, action) {
                    // What the Core can know now: what it wrote (it replaces the stored set).
                    let mut written = BTreeMap::new();
                    for k in ["r", "m"] {
                        if let Some(v) = native["request"][k].as_f64() {
                            written.insert(k.to_string(), v);
                        }
                    }
                    self.known = written;
                }
            }
            self.take(step);
        }
    }

    fn first_waiting(&mut self) -> Option<String> {
        let live: Vec<String> =
            self.trials.iter().filter(|(_, t)| t.state == "awaiting-approval").map(|(k, _)| k.clone()).collect();
        let mut req = Request::get("/heart/v1/actions", operator());
        req.query.push(("status".to_string(), "awaiting-approval".to_string()));
        let actions = match self.core.api(req, self.now) {
            Step::Done(r) => r.json(),
            Step::Effect { .. } => panic!(),
        };
        actions["items"]
            .as_array()?
            .iter()
            .map(|a| a["data"].clone())
            .find(|a| a["trialId"].as_str().is_some_and(|t| live.iter().any(|l| l == t)))
            .map(|a| a["id"].as_str().unwrap().to_string())
    }

    fn decide(&mut self, approve: bool) {
        let Some(id) = self.first_waiting() else { return };
        let mut me = operator();
        let a = self.action(&id);
        me.presence = a["digest"].as_str().map(ToString::to_string);
        let body = json!({"decision": if approve { "approve" } else { "deny" }});
        let step =
            self.core.api(Request::json("POST", &format!("/heart/v1/actions/{id}/decision"), &body, me), self.now);
        self.take(step);
    }

    fn restart(&mut self) {
        let saved = self.core.snapshot();
        let mut again = Core::new(config_for(&self.s), [6; 32], self.now).unwrap();
        again.restore(&saved).unwrap();
        // Effects that were out are lost with the old process.
        self.pending.clear();
        self.core = again;
        self.running_state = true;
    }

    fn apply(&mut self, ev: &Ev) {
        self.log.push(format!("t+{}s {ev:?}", (self.now - T0) / 1000));
        match ev {
            Ev::Propose(p) => self.propose(p),
            Ev::Device { n, fail } => self.device(*n, *fail),
            Ev::Vital(v) => {
                self.core.tick(self.now);
                self.take(Step::Done(empty()));
                self.core.vital(SIGNAL, *v);
                self.samples.push((self.now, *v));
                self.take(Step::Done(empty()));
            }
            Ev::Advance(sec) => {
                self.now += sec * 1000;
                self.core.tick(self.now);
                self.take(Step::Done(empty()));
            }
            Ev::Stop => {
                let step =
                    self.core.api(Request::json("POST", "/heart/v1/tending/stop", &json!({}), operator()), self.now);
                self.stopped = true;
                let r = self.take(step).expect("stop answers at once");
                assert_eq!(r.status, 200);
            }
            Ev::Approve => self.decide(true),
            Ev::Deny => self.decide(false),
            Ev::Restart => self.restart(),
            Ev::SetState(running) => {
                self.running_state = *running;
                self.core.set_state(if *running { "running" } else { "idle" });
            }
            Ev::Person(v) => {
                let mut r = Request::json(
                    "POST",
                    &format!("/heart/v1/capabilities/{CAP}/invoke"),
                    &json!({"arguments": {"r": v}}),
                    operator(),
                );
                r.idempotency_key = Some(format!("hand-{}", self.next_id));
                self.next_id += 1;
                let step = self.core.api(r, self.now);
                self.take(step);
            }
        }
        self.observe();
    }

    /// Checks every Trial's state after an event.
    fn observe(&mut self) {
        let ids: Vec<String> = self.trials.keys().cloned().collect();
        for id in ids {
            let t = self.trial(&id);
            let state = t["state"].as_str().unwrap().to_string();
            let before = self.trials[&id].state.clone();
            assert!(states_ok(&before, &state), "Trial went {before} -> {state}\n{}", self.log.join("\n"));
            if FINAL.contains(&before.as_str()) {
                assert_eq!(before, state, "a final Trial changed");
            }
            let started = t["startedAt"].as_str().and_then(parse_rfc3339);
            let ended = t["endedAt"].as_str().and_then(parse_rfc3339);
            let last_step =
                t["steps"].as_array().and_then(|s| s.last()).and_then(|s| s["at"].as_str()).and_then(parse_rfc3339);
            let automatic = t["approvedBy"]["kind"] == "allowlist";
            {
                let seen = self.trials.get_mut(&id).unwrap();
                seen.state = state.clone();
                seen.started = started;
                seen.ended = ended;
                seen.last_step = last_step;
                seen.automatic = automatic;
            }
            if state == "kept" && before != "kept" {
                self.check_kept(&id, &t);
            }
        }
        self.check_counters();
    }

    fn check_kept(&self, id: &str, t: &Value) {
        let seen = &self.trials[id];
        let end = seen.ended.unwrap();
        let last = seen.last_step.expect("a kept Trial took its steps");
        let p = &seen.proposal;
        let steps = p["steps"].as_array().map_or(1, Vec::len);
        assert_eq!(t["steps"].as_array().unwrap().len(), steps, "kept before every step was applied");
        let undo_watch =
            p["undoIf"]["any"].as_array().unwrap().iter().filter_map(|c| c["withinSec"].as_u64()).max().unwrap_or(0);
        assert!(
            end >= last + undo_watch * 1000,
            "kept {} s after the last step, before the undoIf watch of {undo_watch} s",
            (end - last) / 1000
        );
        // Every expect check held, on samples taken after the last step, by its own withinSec.
        for c in p["expect"].as_array().unwrap() {
            let within = c["withinSec"].as_u64().unwrap_or(600) * 1000;
            let op = c["op"].as_str().unwrap();
            let limit = c["value"].as_f64().unwrap();
            let window: Vec<(u64, f64)> = self
                .samples
                .iter()
                .copied()
                .filter(|(at, _)| *at >= last && *at <= last + within && *at <= end)
                .collect();
            let feature = c["feature"].as_str().unwrap_or("value");
            let held = window.iter().enumerate().any(|(i, (_, v))| {
                let x = match feature {
                    "max" => window[..=i].iter().map(|s| s.1).fold(f64::NEG_INFINITY, f64::max),
                    _ => *v,
                };
                heart_core::trial::holds(op, x, limit)
            });
            assert!(
                held,
                "Trial {id} kept, but expect {c} never held on a sample within {} s after the last step\n{}",
                within / 1000,
                self.log.join("\n")
            );
        }
    }

    fn check_counters(&self) {
        let auto: Vec<&Seen> = self.trials.values().filter(|t| t.automatic && t.started.is_some()).collect();
        for t in &auto {
            let start = t.started.unwrap();
            if let Some(n) = self.s.max_per_day {
                let in_day =
                    auto.iter().filter(|o| o.started.unwrap() <= start && start - o.started.unwrap() < DAY).count();
                assert!(in_day as u64 <= n, "{in_day} automatic Trials in 24 h, maxPerDay {n}");
            }
            if let Some(c) = self.s.cooldown {
                for o in &auto {
                    if let Some(e) = o.ended.filter(|e| *e <= start && o.started.unwrap() < start) {
                        assert!(
                            start - e >= c * 1000,
                            "an automatic Trial started {} s after another ended, cooldownSec {c}",
                            (start - e) / 1000
                        );
                    }
                }
            }
        }
    }
}

fn empty() -> heart_core::Response {
    heart_core::Response { status: 0, content_type: String::new(), headers: vec![], body: vec![] }
}

proptest! {
    #![proptest_config(config(256))]

    #[test]
    fn trials_follow_the_rules(s in setup(), events in prop::collection::vec(event(), 1..40)) {
        let mut h = H::new(s);
        for ev in &events {
            h.apply(ev);
        }
        // Let everything settle: answer the device and let time pass.
        for _ in 0..6 {
            h.apply(&Ev::Device { n: 8, fail: false });
            h.apply(&Ev::Advance(3600));
        }
        h.apply(&Ev::Device { n: 8, fail: false });
        for t in h.trials.values() {
            tally(&format!("{}{}", if t.automatic { "automatic " } else { "" }, t.state));
        }
        if std::env::var("HEART_PROP_STATS").is_ok() {
            eprintln!("{:?}", TALLY.lock().unwrap());
        }
        if h.stopped {
            for t in h.trials.values() {
                prop_assert!(FINAL.contains(&t.state.as_str()), "after stop and settling, a Trial is still {}", t.state);
            }
        }
    }
}

fn plain_setup() -> Setup {
    Setup {
        physical: false,
        level: 5,
        suggest: false,
        initiators: vec!["ai"],
        min: 0.0,
        max: 8.0,
        max_step: None,
        m_in_envelope: false,
        max_per_day: None,
        cooldown: None,
        when_states: false,
        min_interval: None,
        known_r: Some(1.0),
        known_m: None,
    }
}

fn plain_proposal(expect: Vec<Check>) -> Proposal {
    Proposal {
        steps: vec![2.0],
        waits: vec![0],
        m: None,
        expect,
        undo: vec![],
        new_alert: false,
        with_previous: false,
        via_api: false,
    }
}

/// Core Standard 7.5 rule 4: kept only when every `expect` check has held by
/// its own `withinSec`. Here the first check (60 s) first holds after 30 min.
#[test]
fn regression_each_expect_check_must_hold_by_its_own_within_sec() {
    let mut h = H::new(plain_setup());
    let quick = Check { feature: None, op: "<", value: 1.0, within: Some(60) };
    let slow = Check { feature: None, op: "<", value: 1.0, within: Some(3600) };
    for ev in [
        Ev::Propose(plain_proposal(vec![quick, slow])),
        Ev::Device { n: 1, fail: false },
        Ev::Vital(2.0),
        Ev::Advance(30),
        Ev::Advance(60),
        Ev::Advance(1800),
        Ev::Vital(0.0),
        Ev::Advance(1),
        Ev::Device { n: 2, fail: false },
        Ev::Advance(60),
    ] {
        h.apply(&ev);
    }
    let t = h.trials.values().next().unwrap();
    assert_eq!(t.state, "undone", "the 60 s check did not hold in time");
}

/// Core Standard 7.3: a check never looks at samples from before the step
/// being judged, so an old sample cannot keep a Trial.
#[test]
fn regression_a_sample_from_before_the_step_does_not_count() {
    let mut h = H::new(plain_setup());
    for ev in [
        Ev::Vital(0.0),
        Ev::Propose(plain_proposal(vec![Check { feature: None, op: "<", value: 1.0, within: Some(60) }])),
        Ev::Advance(1),
        Ev::Device { n: 1, fail: false },
        Ev::Advance(120),
        Ev::Device { n: 1, fail: false },
    ] {
        h.apply(&ev);
    }
    assert_eq!(h.trials.values().next().unwrap().state, "undone");
}

/// Part 6, Section 9.1: guards are checked just before sending, so the first
/// step of a Trial is refused while the system is in a state that forbids it.
#[test]
fn regression_the_first_step_meets_the_guards() {
    let mut s = plain_setup();
    s.when_states = true;
    let mut h = H::new(s);
    h.apply(&Ev::SetState(false));
    h.apply(&Ev::Propose(plain_proposal(vec![Check { feature: None, op: "<", value: 1.0, within: None }])));
    assert!(h.pending.is_empty(), "nothing is sent");
    assert_eq!(h.trials.values().next().unwrap().state, "refused");
}

/// D11: a restart while undoing keeps the Trial `undoing`; it never goes back
/// to `running`.
#[test]
fn regression_a_restart_while_undoing_stays_undoing() {
    let mut h = H::new(plain_setup());
    h.apply(&Ev::Propose(plain_proposal(vec![Check { feature: None, op: "<", value: 0.0, within: None }])));
    h.apply(&Ev::Stop);
    h.apply(&Ev::Restart);
    h.apply(&Ev::Advance(1));
    h.apply(&Ev::Device { n: 1, fail: false });
    assert_eq!(h.trials.values().next().unwrap().state, "stopped");
}

/// D10 / Core Standard 7.5 rule 1, for a learned Playbook's Trial: the Core
/// must know the current value of every argument the fix changes, or refuse
/// (`cannot-undo`). Here `m` is unknown, and the envelopes have no `maxStep`.
#[test]
fn regression_a_learned_playbook_refuses_a_fix_it_could_not_undo() {
    let mut s = plain_setup();
    s.initiators = vec!["rule"];
    s.m_in_envelope = true;
    s.max_step = None;
    let mut cfg = config_for(&s);
    cfg.rules = vec![json!({"id": "learned-x", "enabled": true, "origin": "learned", "status": "adopted",
        "description": "learned fix", "reviewBy": "2030-01-01T00:00:00Z",
        "when": {"signal": SIGNAL, "op": ">=", "value": 5},
        "then": {"capability": CAP, "arguments": {"r": 2.0, "m": 3.0},
            "expect": [{"signal": SIGNAL, "op": "<", "value": 5}], "undoIf": {"any": [{"signal": SIGNAL, "op": ">", "value": 9}]}},
        "envelope": {"arguments": {"r": {"min": 0, "max": 8}, "m": {"min": 0, "max": 8}}}})];
    let mut core = Core::new(cfg, [5; 32], T0).unwrap();
    core.setting(CAP, &json!({"r": 1.0}), T0);
    core.vital(SIGNAL, 6.0);
    assert!(core.take_effects().is_empty(), "a fix whose old m is unknown was sent");
}
