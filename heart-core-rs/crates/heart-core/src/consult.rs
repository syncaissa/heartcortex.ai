//! Consulting a brain, and Trials (HEART Core Standard, Sections 7.1 to 7.7).
//!
//! A brain's Proposal becomes an ordinary Action with initiator `ai`, so the
//! mode, gate, guards, interlocks and approvals apply unchanged. The Core
//! reads the values to restore itself, and the first Action's digest covers
//! every step and the undo, so one approval covers the whole plan. Later steps
//! and the undo are Actions that point to the first one and pass the guards.
//! A fix that worked becomes a proposed Playbook, and a learned Playbook that
//! fires runs as a Trial too.
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;
use serde_json::{json, Value};

use crate::core_impl::{strip_internal, text, Core};
use crate::gate::{self, Decision, Risk};
use crate::time::{parse_rfc3339, rfc3339};
use crate::trial;
use crate::vocab::{severity_rank, Kind, Level};
use crate::Step;

const YEAR_MS: u64 = 365 * 86_400_000;
const DAY_MS: u64 = 86_400_000;
/// Trial states in which the Trial still holds its target (Section 7.5).
const LIVE: [&str; 3] = ["awaiting-approval", "running", "undoing"];

/// Why a Proposal was refused (Core Standard, Section 7.3): the HTTP status,
/// the problem code and a plain explanation.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Refusal {
    /// HTTP status: 400, 403, 404, 409 or 422.
    pub status: u16,
    /// Problem code, such as `cannot-undo`.
    pub code: &'static str,
    /// What went wrong, in plain language.
    pub detail: String,
}

fn refuse(status: u16, code: &'static str, detail: impl Into<String>) -> Refusal {
    Refusal { status, code, detail: detail.into() }
}

/// True if an allowlist entry covers a plan: it changes no argument from
/// `previous`, or every change stays inside the entry's envelope.
fn entry_covers(entry: &Value, previous: &Value, plan: &[Value]) -> bool {
    let changes = plan.iter().any(|s| s.as_object().is_some_and(|m| m.iter().any(|(k, v)| previous.get(k) != Some(v))));
    !changes || (entry["envelope"].is_object() && trial::within_envelope(&entry["envelope"], previous, plan).is_ok())
}

impl Core {
    /// Records a sample of a signal for checks and Consultations. Bounded.
    pub(crate) fn sample(&mut self, name: &str, value: f64) {
        if !self.samples.contains_key(name) && self.samples.len() >= trial::MAX_SIGNALS {
            return;
        }
        let s = self.samples.entry(name.to_string()).or_default();
        if s.len() >= trial::SAMPLES_PER_SIGNAL {
            s.pop_front();
        }
        s.push_back((self.now, value));
    }

    /// The value a check looks at. A statistic the host computes, such as
    /// overshoot, arrives as its own vital (`room.temperature.overshoot`): its
    /// latest sample in the window counts. Other statistics are computed from
    /// the signal's samples in the window: the last `windowSec` seconds, but
    /// never before `since`.
    pub(crate) fn observe(&self, check: &Value, since: u64) -> Option<f64> {
        let signal = check["signal"].as_str().unwrap_or("");
        let feature = check["feature"].as_str().unwrap_or("value");
        let since = match check["windowSec"].as_u64() {
            Some(w) => since.max(self.now.saturating_sub(w * 1000)),
            None => since,
        };
        if feature != "value" {
            if let Some(s) = self.samples.get(&trial::vital_name(check)) {
                return s.back().filter(|b| b.0 >= since).map(|b| b.1);
            }
        }
        let samples = self.samples.get(signal)?;
        // A check never looks at samples from before the step being judged
        // (Core Standard 7.3), not even for `value`, the latest sample.
        if feature == "value" {
            return samples.back().filter(|b| b.0 >= since).map(|b| b.1);
        }
        trial::stat(samples, since, feature)
    }

    fn check_holds(&self, check: &Value, since: u64) -> Option<f64> {
        let observed = self.observe(check, since)?;
        let value = check["value"].as_f64()?;
        trial::holds(check["op"].as_str().unwrap_or(""), observed, value).then_some(observed)
    }

    fn features(&self, signals: &[String], since: u64, window_sec: u64) -> Vec<Value> {
        signals
            .iter()
            .filter_map(|s| {
                let samples = self.samples.get(s)?;
                let mut stats = serde_json::Map::new();
                for f in ["value", "min", "max", "mean", "stddev", "trend", "count"] {
                    if let Some(v) = trial::stat(samples, since, f) {
                        stats.insert(f.to_string(), json!(v));
                    }
                }
                if let Some(o) = self.samples.get(&format!("{s}.overshoot")).and_then(|o| trial::stat(o, since, "max"))
                {
                    stats.insert("overshoot".to_string(), json!(o));
                }
                let privacy = self.customs.get(s).and_then(|d| d["privacy"].as_str()).unwrap_or("internal");
                (!stats.is_empty())
                    .then(|| json!({"signal": s, "windowSec": window_sec.max(1), "stats": stats, "privacy": privacy}))
            })
            .collect()
    }

    fn signals_of(proposal: &Value) -> Vec<String> {
        let mut out: Vec<String> = Vec::new();
        let checks = proposal["expect"]
            .as_array()
            .into_iter()
            .flatten()
            .chain(proposal["undoIf"]["any"].as_array().into_iter().flatten());
        for c in checks {
            if let Some(s) = c["signal"].as_str() {
                if !out.iter().any(|x| x == s) {
                    out.push(s.to_string());
                }
            }
        }
        out
    }

    /// The current Autonomy Level and what limits it (Part 2, Section 7):
    /// the promised level, capped by the mode, and A4 while the Model Slot's
    /// model is down.
    pub fn autonomy(&self) -> (u8, Option<&'static str>) {
        let promised = self.cfg.autonomy_level.min(5);
        let (mut cap, mut why) = if self.warden.as_ref().is_some_and(crate::warden::Warden::drill_failed) {
            // A failed fire drill caps the system at A2 until one passes (HEART Warden 1.0, Section 13).
            (2, Some("brain-cut"))
        } else if self.brain_on() && self.brain_state() == "brainless" {
            (4, Some("brain-cut"))
        } else if self.cfg.model && self.now < self.model_down_until {
            (4, Some("no-model"))
        } else {
            (5, None)
        };
        // The ceiling a person set comes first: a person lowered it, or pressed Stop.
        if self.st.max < 5 && self.st.max <= cap {
            (cap, why) = (self.st.max, Some("stopped"));
        }
        if promised > cap {
            (cap, why)
        } else {
            (promised, None)
        }
    }

    /// The mode, worked out from the current level and never set (Part 2,
    /// Section 7): 0 to 2 `observe`, 3 `suggest`, 4 and 5 `act`.
    pub fn mode(&self) -> &'static str {
        match self.autonomy().0 {
            0..=2 => "observe",
            3 => "suggest",
            _ => "act",
        }
    }

    /// The allowlist entry for `target` that lists initiator `kind`, if any.
    pub(crate) fn allow_entry(&self, target: &str, kind: Kind) -> Option<Value> {
        self.cfg
            .allowlist
            .iter()
            .find(|e| {
                e["target"] == target && e["initiators"].as_array().is_some_and(|i| i.contains(&json!(kind.as_str())))
            })
            .cloned()
    }

    /// True if an allowlist entry matches (Core Standard, Section 7.4): it
    /// names the target, lists the initiator kind, and every argument the plan
    /// changes from `previous` is inside its envelope. A plan that changes no
    /// argument needs no envelope.
    pub(crate) fn allowlisted(&self, target: &str, kind: Kind, previous: &Value, plan: &[Value]) -> bool {
        self.allow_entry(target, kind).is_some_and(|entry| {
            entry_covers(&entry, previous, plan)
                && (kind != Kind::Human || self.human_counters_allow(&entry["envelope"], target))
        })
    }

    /// The `maxPerDay` and `cooldownSec` of a human envelope (API Standard
    /// 6.3): a person's changes under it in any rolling 24 hours, and the
    /// least time since the last one. Past them, presence is needed again.
    fn human_counters_allow(&self, env: &Value, target: &str) -> bool {
        let times = self.st.human_changes.get(target).map(Vec::as_slice).unwrap_or_default();
        let recent = times.iter().filter(|t| self.now.saturating_sub(**t) < DAY_MS).count() as u64;
        if env["maxPerDay"].as_u64().is_some_and(|m| recent >= m) {
            return false;
        }
        let last = times.iter().max().copied();
        !matches!((env["cooldownSec"].as_u64(), last), (Some(gap), Some(at)) if self.now.saturating_sub(at) < gap * 1000)
    }

    /// Counts a person's change that ran inside a human envelope.
    pub(crate) fn human_envelope_used(&mut self, target: &str) {
        let now = self.now;
        let list = self.st.human_changes.entry(target.to_string()).or_default();
        list.retain(|t| now.saturating_sub(*t) < DAY_MS);
        list.push(now);
        self.dirty = true;
    }

    /// True if a Playbook's run is allowlisted (Section 7.6, rule 5): its own
    /// entry, or a person-written entry for `rule` on the target, covers it.
    pub(crate) fn rule_allowlisted(&self, rule: &Value, target: &str, previous: &Value, plan: &[Value]) -> bool {
        let own = &rule["_adopted"]["entry"];
        let own_covers = rule["status"] == "adopted" && own["target"] == target && entry_covers(own, previous, plan);
        own_covers || self.allowlisted(target, Kind::Rule, previous, plan)
    }

    /// The allowlist entry that adopting `rule` installs (Section 7.6, rule
    /// 5): target `then.capability` (`property:<name>` when it writes a
    /// property), initiator `rule` only, `playbook` its
    /// id, and the Playbook's envelope, or, without one, each numeric
    /// argument held at its value. `None` when it runs no capability, when the
    /// capability is destructive, or when it is physical and the Playbook is
    /// not adopted as physical.
    pub(crate) fn playbook_entry(&self, rule: &Value) -> Option<Value> {
        let capability = rule["then"]["capability"].as_str()?;
        if let Some(cap) = self.capabilities().into_iter().find(|c| c["name"] == capability) {
            if cap["risk"] == "destructive" || (self.cap_physical(&cap) && rule["adoptedPhysical"] != json!(true)) {
                return None;
            }
        }
        // A capability that writes a property: the entry names the property (Section 7.4, rule 6).
        let target = self.value_target(capability);
        let mut entry = json!({"target": target, "initiators": ["rule"], "playbook": rule["id"]});
        if rule["envelope"].is_object() {
            entry["envelope"] = rule["envelope"].clone();
        } else {
            let held: serde_json::Map<String, Value> = rule["then"]["arguments"]
                .as_object()
                .into_iter()
                .flatten()
                .filter(|(_, v)| v.is_number())
                .map(|(k, v)| (k.clone(), json!({"min": v, "max": v})))
                .collect();
            if !held.is_empty() {
                entry["envelope"] = json!({"arguments": held});
            }
        }
        Some(entry)
    }

    /// The own allowlist entry of the adopted Playbook `id`, if it has one.
    pub(crate) fn own_entry_of(&self, id: &str) -> Option<Value> {
        self.cfg
            .rules
            .iter()
            .find(|r| r["id"] == id && r["status"] == "adopted")
            .map(|r| r["_adopted"]["entry"].clone())
            .filter(Value::is_object)
    }

    /// The allowlist as `heart.control` shows it: the entries a person wrote,
    /// then each adopted Playbook's own entry.
    pub(crate) fn allowlist_view(&self) -> Vec<Value> {
        let own = self
            .cfg
            .rules
            .iter()
            .filter(|r| r["status"] == "adopted")
            .filter_map(|r| r["_adopted"]["entry"].as_object().map(|e| Value::Object(e.clone())));
        self.cfg.allowlist.iter().cloned().chain(own).collect()
    }

    /// The gate for one Action, after the mode (Section 7.4).
    pub(crate) fn gate_for(&self, risk: Risk, physical: bool, kind: Kind, allowlisted: bool) -> Decision {
        gate::decide(risk, physical, kind, allowlisted, self.mode(), self.autonomy().0)
    }

    /// Tells the Core the current values of a capability's settings, when
    /// they changed outside the Core. A Trial restores these.
    pub fn setting(&mut self, capability: &str, values: &Value, now: u64) {
        self.now = now;
        let Some(map) = values.as_object() else { return };
        let key = self.value_target(capability);
        let entry = self.st.last_args.entry(key).or_insert_with(|| json!({}));
        if !entry.is_object() {
            *entry = json!({});
        }
        for (k, v) in map {
            entry[k] = v.clone();
        }
        self.dirty = true;
    }

    /// Builds a Consultation (Section 7.2): statistics of `signals` over the
    /// last `window_sec` seconds, never raw samples, and up to 8 `targets`
    /// with their current values, ranges, envelopes and guards. Signals
    /// classed `never-share` are left out. The host sends it to a brain as
    /// untrusted context in a Reason request with task `propose`.
    pub fn consultation(&mut self, code: &str, signals: &[&str], targets: &[&str], window_sec: u64) -> Value {
        let since = self.now.saturating_sub(window_sec * 1000);
        let allowed: Vec<String> = signals
            .iter()
            .filter(|s| self.customs.get(**s).is_none_or(|d| d["privacy"] != "never-share"))
            .map(ToString::to_string)
            .collect();
        let caps = self.capabilities();
        let candidates: Vec<Value> = targets
            .iter()
            .take(8)
            .filter_map(|t| {
                let cap = caps.iter().find(|c| c["name"] == *t)?;
                // A capability that writes a property: the property's value and entry (Section 7.4, rule 6).
                let key = self.value_target(t);
                let mut c = json!({"target": t, "current": self.st.last_args.get(&key).cloned().unwrap_or(json!({})),
                    "physical": self.cap_physical(cap)});
                if let Some(title) = cap["title"].as_str() {
                    c["title"] = json!(title);
                }
                let mut range = serde_json::Map::new();
                for (k, p) in cap.pointer("/inputSchema/properties").and_then(Value::as_object).into_iter().flatten() {
                    if p["minimum"].is_number() || p["maximum"].is_number() {
                        let mut r = serde_json::Map::new();
                        for (from, to) in [("minimum", "min"), ("maximum", "max")] {
                            if p[from].is_number() {
                                r.insert(to.to_string(), p[from].clone());
                            }
                        }
                        range.insert(k.clone(), Value::Object(r));
                    }
                }
                if !range.is_empty() {
                    c["range"] = Value::Object(range);
                }
                if let Some(e) =
                    self.allow_entry(&key, Kind::Ai).map(|e| e["envelope"].clone()).filter(Value::is_object)
                {
                    c["envelope"] = e;
                }
                if cap["guards"].is_object() {
                    c["guards"] = cap["guards"].clone();
                }
                Some(c)
            })
            .collect();
        let history: Vec<Value> = self
            .st
            .trials
            .values()
            .filter(|r| targets.contains(&r["target"].as_str().unwrap_or("")) && !LIVE.contains(&r["state"].as_str().unwrap_or("")))
            .rev()
            .take(16)
            .map(|r| json!({"trialId": r["id"], "target": r["target"], "arguments": r["plan"].as_array().and_then(|p| p.last()).cloned().unwrap_or(json!({})),
                "result": r["state"]}))
            .collect();
        let detected = self
            .st
            .arrhythmias
            .values()
            .filter(|a| a["code"] == code && a["status"] != "resolved")
            .filter_map(|a| a["_detectedMs"].as_u64())
            .min()
            .unwrap_or(self.now);
        let consultation = json!({"id": self.uuid(), "problem": {"code": code, "since": rfc3339(detected)},
            "features": self.features(&allowed, since, window_sec), "candidates": candidates, "history": history});
        // A Proposal answering it must be signed for exactly this (API Standard 7.4 rule 5).
        self.brain_sent(&consultation, "propose");
        consultation
    }

    fn busy(&self, target: &str) -> bool {
        self.st.trials.values().any(|r| r["target"] == target && LIVE.contains(&r["state"].as_str().unwrap_or("")))
    }

    /// The `maxPerDay` and `cooldownSec` limits of an envelope (Section 7.4):
    /// automatic Trials in any rolling 24 hours, and the least time since the
    /// last automatic Trial on the target ended.
    fn counters_allow(&mut self, env: &Value, target: &str) -> Result<(), String> {
        let now = self.now;
        let list = self.st.auto_changes.entry(target.to_string()).or_default();
        list.retain(|t| now.saturating_sub(*t) < DAY_MS);
        let count = list.len() as u64;
        if env["maxPerDay"].as_u64().is_some_and(|m| count >= m) {
            return Err("The daily limit of automatic changes is reached".to_string());
        }
        if let (Some(gap), Some(ended)) = (env["cooldownSec"].as_u64(), self.st.auto_ended.get(target)) {
            if now.saturating_sub(*ended) < gap * 1000 {
                return Err("The last automatic change ended too recently".to_string());
            }
        }
        Ok(())
    }

    /// Accepts a brain's Proposal (Section 7.3) and returns the ID of the
    /// Action that carries its first step. The Core reads the values to
    /// restore from its own state; it never takes them from the brain.
    ///
    /// The first Action passes the mode and the gate. It runs at once only in
    /// mode `act`, at level 5, for a non-physical `write` on the allowlist
    /// for `ai` with every step inside the envelope. Otherwise it waits for a
    /// person, and its digest covers every step and the undo.
    pub fn propose(&mut self, proposal: &Value, now: u64) -> Result<String, Refusal> {
        self.now = now;
        self.brain_tick();
        let by = proposal.pointer("/brain/tier").and_then(Value::as_str).unwrap_or("brain").to_string();
        self.propose_for(proposal, &by)
    }

    /// As [`Core::propose`], for the brain `by` (`POST /heart/v1/tending/proposals`).
    /// With the `brain` module, the Proposal must be the Command Center's
    /// signed answer under the current lease (API Standard 7.4), and a refusal
    /// counts towards the self-cut.
    pub(crate) fn propose_for(&mut self, proposal: &Value, by: &str) -> Result<String, Refusal> {
        if self.brain_on() {
            let use_ = if proposal["steps"].as_array().is_some_and(|s| s.len() > 1) { "plan" } else { "propose" };
            if !self.brain_allows(use_) {
                return Err(refuse(
                    409,
                    "conflict",
                    format!("No brain lease allows {use_} now: this system is brainless for it"),
                ));
            }
            if let Err(e) = self.brain_check(proposal, use_) {
                return Err(refuse(403, "signature-invalid", e));
            }
        }
        let out = self.propose_checked(proposal, by);
        if out.is_err() {
            self.brain_refused();
        }
        out
    }

    fn propose_checked(&mut self, proposal: &Value, by: &str) -> Result<String, Refusal> {
        trial::check_proposal(proposal).map_err(|e| refuse(400, "invalid-request", e))?;
        if self.mode() == "observe" {
            return Err(refuse(409, "autonomy-stopped", "Autonomous action is stopped"));
        }
        let target = text(proposal, "target");
        let Some(cap) = self.capabilities().into_iter().find(|c| c["name"] == target.as_str()) else {
            return Err(refuse(404, "not-found", "The Proposal names something this system cannot do"));
        };
        if !cap["callers"].as_array().is_some_and(|c| c.contains(&json!("ai"))) {
            return Err(refuse(403, "caller-not-allowed", "This capability does not accept proposals from an AI"));
        }
        let risk = text(&cap, "risk");
        if Risk::parse(&risk) == Risk::Destructive {
            return Err(refuse(
                422,
                "cannot-undo",
                "A brain may not propose a destructive change, which could not be undone",
            ));
        }
        // Auto mode (API Standard 7.4 rule 19.4): a hazardous target is
        // never proposed offline, whatever the approvals.
        let offline = self.brain_on() && self.brain_state() == "offline";
        if offline
            && (self.effective_risk(&cap) == Risk::Hazardous || self.target_hazardous(&self.value_target(&target)))
        {
            return Err(refuse(
                403,
                "capability-not-allowed",
                "A hazardous target is never proposed in auto mode (offline)",
            ));
        }
        let plan = trial::plan(proposal);
        let props = cap.pointer("/inputSchema/properties").cloned().unwrap_or(Value::Null);
        for step in &plan {
            for (k, v) in step.as_object().into_iter().flatten() {
                let (Some(x), p) = (v.as_f64(), &props[k]) else { continue };
                if p["minimum"].as_f64().is_some_and(|m| x < m) || p["maximum"].as_f64().is_some_and(|m| x > m) {
                    return Err(refuse(422, "out-of-range", format!("{k} = {x} is outside the declared range")));
                }
            }
        }
        if let Some(s) = cap.get("inputSchema") {
            for step in &plan {
                crate::schema::validate(s, step, "arguments").map_err(|e| refuse(400, "invalid-request", e))?;
            }
        }
        // One value, one target: a capability that writes a property uses
        // the property's value and allowlist entry (Section 7.4, rule 6).
        let key = self.value_target(&target);
        let previous = self.st.last_args.get(&key).cloned().filter(Value::is_object).ok_or_else(|| {
            refuse(422, "cannot-undo", "The current value is unknown, so the change could not be undone")
        })?;
        for step in &plan {
            for k in step.as_object().into_iter().flatten().map(|(k, _)| k) {
                if previous.get(k).is_none() {
                    return Err(refuse(
                        422,
                        "cannot-undo",
                        format!("The current {k} is unknown, so the change could not be undone"),
                    ));
                }
            }
        }
        if self.busy(&target) {
            return Err(refuse(409, "conflict", format!("Another Trial is already changing {target}")));
        }
        let physical = self.cap_physical(&cap);
        let mut listed = self.allowlisted(&key, Kind::Ai, &previous, &plan);
        if let Some(env) = self.allow_entry(&key, Kind::Ai).map(|e| e["envelope"].clone()).filter(Value::is_object) {
            if listed {
                if let Err(why) = self.counters_allow(&env, &key) {
                    self.record("tending.envelope.exceeded", "tending", "info", None, &why);
                    listed = false;
                }
            } else {
                self.record(
                    "tending.envelope.exceeded",
                    "tending",
                    "info",
                    None,
                    &format!("{target}: a step is outside the envelope"),
                );
            }
        }
        // Auto mode: offline Proposals pass the tighter envelopes the lease
        // names (rule 19.4), defined in `card.brain.offline.envelopes`. A
        // step runs by itself only inside both the allowlist's envelope and
        // the named envelope's entry for this target; a name the Card does
        // not define, or a target it has no entry for, waits for a person.
        if listed {
            if let Some(name) = self.brain_offline_envelope() {
                let named = self.cfg.card.pointer("/brain/offline/envelopes").and_then(|e| e.get(&name)).cloned();
                let why = match named.as_ref().map(|n| n.get(&key).filter(|e| e.is_object()).cloned()) {
                    None => Err(format!("{target}: auto mode, the lease names the offline envelope {name}, which this system's Card does not define: it waits for a person")),
                    Some(None) => Err(format!("{target}: auto mode, the offline envelope {name} has no entry for {key}: it waits for a person")),
                    Some(Some(env)) => trial::within_envelope(&env, &previous, &plan)
                        .and_then(|()| self.counters_allow(&env, &key))
                        .map_err(|e| format!("{target}: auto mode, outside the offline envelope {name}: {e}")),
                };
                if let Err(why) = why {
                    self.record("tending.envelope.exceeded", "tending", "info", None, &why);
                    listed = false;
                }
            }
        }
        let automatic = self.gate_for(Risk::parse(&risk), physical, Kind::Ai, listed) == Decision::Run;
        let id = self.uuid();
        // The Core names and stamps what it received (Section 7.3): an absent
        // id gets a UUID, and createdAt is always the time of receipt. Both
        // happen after the brain's signature was checked on the body as sent.
        let mut p = proposal.clone();
        if p["id"].is_null() {
            p["id"] = json!(self.uuid());
        }
        p["createdAt"] = json!(rfc3339(self.now));
        let rec = json!({"id": id, "proposalId": p["id"], "target": target, "state": "awaiting-approval", "proposal": p,
            "previous": previous, "plan": plan, "step": 0, "steps": [], "createdMs": self.now});
        self.store_trial(rec);
        let mut data = p.clone();
        strip_internal(&mut data);
        let msg = self.envelope("heart.proposal", data);
        self.outbox.push(msg);
        let basis = text(&p, "basis");
        self.record("tending.proposal.received", "tending", "info", None, &format!("{target}: {basis}"));
        let initiator = json!({"kind": "ai", "onBehalfOf": by});
        let action = self.trial_action(&id, &plan[0], initiator, &format!("Proposed: {basis}"), None);
        // The digest covers the whole plan and the undo (Section 7.5).
        if let Some(a) = self.st.actions.get_mut(&action) {
            a["_plan"] = json!(plan);
            a["_restore"] = previous;
        }
        if automatic {
            self.begin(&id, "allowlist", &action);
            self.st.auto_changes.entry(key).or_default().push(self.now);
            if let Step::Effect { token, effect } = self.run_action(&action, None, Level::Private) {
                self.deferred.push((token, effect));
            }
        } else {
            self.set_action(&action, "awaiting-approval", None);
        }
        Ok(action)
    }

    fn store_trial(&mut self, rec: Value) {
        while self.st.trials.len() >= self.cfg.store_capacity {
            let oldest = self
                .st
                .trials
                .iter()
                .filter(|(_, r)| !LIVE.contains(&r["state"].as_str().unwrap_or("")))
                .min_by_key(|(_, r)| r["createdMs"].as_u64().unwrap_or(0))
                .map(|(k, _)| k.clone());
            match oldest {
                Some(k) => {
                    self.st.trials.remove(&k);
                }
                None => break,
            }
        }
        let id = text(&rec, "id");
        self.st.trials.insert(id, rec);
        self.dirty = true;
    }

    /// A new Action for a Trial. `first` is the Trial's first Action, whose
    /// approval covers this one (a later step or the undo).
    fn trial_action(
        &mut self,
        trial_id: &str,
        args: &Value,
        initiator: Value,
        why: &str,
        first: Option<&str>,
    ) -> String {
        let (target, proposal) =
            self.st.trials.get(trial_id).map(|r| (text(r, "target"), r["proposalId"].clone())).unwrap_or_default();
        let cap = self.capabilities().into_iter().find(|c| c["name"] == target.as_str()).unwrap_or(Value::Null);
        let action = self.new_action(&target, &text(&cap, "risk"), initiator, args.clone());
        if let Some(a) = self.st.actions.get_mut(&action) {
            a["trialId"] = json!(trial_id);
            if !proposal.is_null() {
                a["proposalId"] = proposal;
            }
            a["explanation"] = json!(why);
            if cap["physical"] == json!(true) {
                a["physical"] = json!(true);
            }
            if let Some(f) = first {
                a["approvedBy"] = json!(f);
            }
        }
        action
    }

    fn first_action(&self, id: &str) -> Option<String> {
        self.st
            .trials
            .get(id)
            .and_then(|r| r.pointer("/approvedBy/actionId"))
            .and_then(Value::as_str)
            .map(ToString::to_string)
    }

    /// The first Action is approved, by a person, the allowlist or a Playbook.
    fn begin(&mut self, id: &str, kind: &str, action: &str) {
        let signals = self.st.trials.get(id).map(|r| Self::signals_of(&r["proposal"])).unwrap_or_default();
        let window = self.st.trials.get(id).map_or(3600, |r| Self::window_sec(&r["proposal"]));
        let before = self.features(&signals, self.now.saturating_sub(window * 1000), window);
        let mut approved = json!({"kind": kind, "actionId": action});
        match kind {
            "human" => {
                if let Some(by) =
                    self.st.actions.get(action).and_then(|a| a.pointer("/decision/by")).and_then(Value::as_str)
                {
                    approved["person"] = json!(by);
                }
            }
            "rule" => {
                if let Some(rule) = self.st.trials.get(id).and_then(|r| r["ruleId"].as_str()) {
                    approved["rule"] = json!(rule);
                }
            }
            _ => {}
        }
        let now = self.now;
        if let Some(r) = self.st.trials.get_mut(id) {
            r["state"] = json!("running");
            r["approvedBy"] = approved;
            r["startedMs"] = json!(now);
            r["inFlight"] = json!(action);
            r["before"] = json!(before);
            r["windowSec"] = json!(window);
        }
        self.record(
            "tending.trial.started",
            "tending",
            "info",
            None,
            &format!("Trying a change to {}", self.trial_target(id)),
        );
        self.dirty = true;
    }

    /// The window for `before` and `after`: the longest window a check names,
    /// else the longest `withinSec`, else an hour.
    fn window_sec(proposal: &Value) -> u64 {
        let checks = proposal["expect"]
            .as_array()
            .into_iter()
            .flatten()
            .chain(proposal["undoIf"]["any"].as_array().into_iter().flatten());
        checks.filter_map(|c| c["windowSec"].as_u64().or(c["withinSec"].as_u64())).max().unwrap_or(3600)
    }

    fn trial_target(&self, id: &str) -> String {
        self.st.trials.get(id).map(|r| text(r, "target")).unwrap_or_default()
    }

    /// Called whenever an Action that belongs to a Trial changes status.
    pub(crate) fn trial_event(&mut self, id: &str, action: &str, status: &str) {
        let Some(rec) = self.st.trials.get(id).cloned() else { return };
        let state = text(&rec, "state");
        let is_undo = rec["undoAction"].as_str() == Some(action);
        match (state.as_str(), status) {
            ("awaiting-approval", "approved") => {
                let kind = if rec["ruleId"].is_string()
                    && self.st.actions.get(action).is_some_and(|a| a["decision"].is_null())
                {
                    "rule"
                } else {
                    "human"
                };
                self.begin(id, kind, action);
            }
            ("awaiting-approval", "denied" | "cancelled" | "expired" | "failed") => {
                self.finish(id, "refused", &format!("The first step was {status}"));
            }
            ("undoing", "succeeded") if is_undo => {
                let end = rec["endAs"].as_str().unwrap_or("undone").to_string();
                let why = text(&rec, "reason");
                self.finish(id, &end, &why);
            }
            ("undoing", "failed" | "cancelled" | "denied" | "expired") if is_undo => {
                self.undo_failed(id, "The undo did not run");
            }
            ("running", "succeeded") if rec["inFlight"].as_str() == Some(action) => {
                let step = rec["step"].as_u64().unwrap_or(0) as usize;
                let plan = rec["plan"].as_array().cloned().unwrap_or_default();
                let wait = trial::wait_after(&rec["proposal"], step);
                let watch = trial::watch_ms(&rec["proposal"]);
                let now = self.now;
                if let Some(r) = self.st.trials.get_mut(id) {
                    if let Some(list) = r["steps"].as_array_mut() {
                        list.push(json!({"at": rfc3339(now), "arguments": plan.get(step).cloned().unwrap_or(Value::Null), "guard": "passed"}));
                    }
                    r["step"] = json!(step + 1);
                    r["inFlight"] = Value::Null;
                    r["lastStepMs"] = json!(now);
                    if step + 1 < plan.len() {
                        r["nextAtMs"] = json!(now + wait);
                    } else {
                        r["watchUntilMs"] = json!(now + watch);
                    }
                }
                self.dirty = true;
            }
            ("running", "failed" | "cancelled" | "denied" | "expired") if rec["inFlight"].as_str() == Some(action) => {
                let error = self.st.actions.get(action).map(|a| text(a, "error")).unwrap_or_default();
                let applied = rec["steps"].as_array().map_or(0, Vec::len);
                if let Some(r) = self.st.trials.get_mut(id) {
                    r["inFlight"] = Value::Null;
                }
                if applied == 0 {
                    self.finish(id, "refused", &format!("The first step {status}: {error}"));
                } else {
                    self.undo(id, &format!("A step {status}: {error}"));
                }
            }
            _ => {}
        }
    }

    /// Starts the undo: the stored values go back, through the guards. The
    /// undo was approved with the first Action, so it needs no new approval.
    pub(crate) fn undo(&mut self, id: &str, reason: &str) {
        let Some(rec) = self.st.trials.get(id).cloned() else { return };
        if !matches!(rec["state"].as_str(), Some("running" | "undoing")) {
            return;
        }
        let target = text(&rec, "target");
        if let Some(r) = self.st.trials.get_mut(id) {
            r["state"] = json!("undoing");
            r["reason"] = json!(reason);
            r["undoRequested"] = Value::Null;
        }
        // Nothing was changed yet: nothing to put back.
        let untouched = rec["steps"].as_array().is_none_or(Vec::is_empty)
            && rec["inFlight"].is_null()
            && rec["mayHaveApplied"] != json!(true);
        if untouched {
            let end = rec["endAs"].as_str().unwrap_or("refused").to_string();
            self.finish(id, &end, reason);
            return;
        }
        let cap = self.capabilities().into_iter().find(|c| c["name"] == target.as_str()).unwrap_or(Value::Null);
        if let Err(e) = self.check_guards(&cap, &target) {
            self.undo_failed(id, &format!("A guard refused the undo: {e}"));
            return;
        }
        let initiator = match rec.pointer("/approvedBy/kind").and_then(Value::as_str) {
            Some("rule") => json!({"kind": "rule", "id": rec["ruleId"]}),
            _ => json!({"kind": "ai", "onBehalfOf": "trial"}),
        };
        let previous = rec["previous"].clone();
        let first = self.first_action(id);
        let action = self.trial_action(id, &previous, initiator, &format!("Undo: {reason}"), first.as_deref());
        if let Some(r) = self.st.trials.get_mut(id) {
            r["undoAction"] = json!(action);
        }
        self.record(
            "tending.trial.undoing",
            "tending",
            "warning",
            None,
            &format!("Undoing a change to {target}: {reason}"),
        );
        if let Step::Effect { token, effect } = self.run_action(&action, None, Level::Private) {
            self.deferred.push((token, effect));
        }
    }

    /// An undo that cannot run leaves the system changed: a person must look.
    fn undo_failed(&mut self, id: &str, why: &str) {
        let target = self.trial_target(id);
        self.finish(id, "undo-failed", why);
        self.raise(
            "system.undo-failed",
            "critical",
            None,
            Some(&format!("A change to {target} could not be undone: {why}")),
        );
        if self.st.max > 2 {
            self.stop_autonomy();
        }
    }

    pub(crate) fn finish(&mut self, id: &str, state: &str, reason: &str) {
        let Some(rec) = self.st.trials.get(id).cloned() else { return };
        let signals = Self::signals_of(&rec["proposal"]);
        let window = rec["windowSec"].as_u64().unwrap_or(3600);
        let after = self.features(&signals, self.now.saturating_sub(window * 1000), window);
        let now = self.now;
        let target = text(&rec, "target");
        if matches!(rec.pointer("/approvedBy/kind").and_then(Value::as_str), Some("allowlist" | "rule")) {
            let key = self.value_target(&target);
            self.st.auto_ended.insert(key, now);
        }
        if let Some(r) = self.st.trials.get_mut(id) {
            r["state"] = json!(state);
            r["reason"] = json!(reason);
            r["endedMs"] = json!(now);
            if rec["startedMs"].is_u64() {
                r["after"] = json!(after);
            }
            r["inFlight"] = Value::Null;
        }
        let severity = if state == "kept" || state == "refused" { "info" } else { "warning" };
        self.record(&format!("tending.trial.{state}"), "tending", severity, None, &format!("{target}: {reason}"));
        // How a Trial ended is kept as long-term Memory (13.2 rule 19).
        self.remember(
            "long-term",
            "tending",
            &format!("Trial on {target} ended {state}: {reason}"),
            Level::Internal,
            None,
        );
        // Learning (Section 7.6).
        if let Some(rule) = rec["ruleId"].as_str() {
            self.rule_outcome(rule, state);
        } else if state == "kept" {
            let rule_id = format!(
                "learned-{}-{}",
                target.replace(|c: char| !c.is_ascii_alphanumeric(), "-"),
                &id[..8.min(id.len())]
            );
            let allow_env = self
                .allow_entry(&self.value_target(&target), Kind::Ai)
                .map(|e| e["envelope"].clone())
                .unwrap_or(Value::Null);
            let plan = rec["plan"].as_array().cloned().unwrap_or_default();
            if let Some(rule) = trial::learned_rule(&rule_id, &rec["proposal"], id, &rec["previous"], &plan, &allow_env)
            {
                self.cfg.rules.retain(|r| r["id"] != rule_id.as_str());
                self.cfg.rules.push(rule);
                if let Some(r) = self.st.trials.get_mut(id) {
                    r["ruleProposed"] = json!(rule_id);
                }
                self.record(
                    "tending.rule.proposed",
                    "tending",
                    "info",
                    None,
                    "A fix that worked was proposed as a Playbook",
                );
            }
        }
        let msg = self.trial_message(id);
        self.outbox.push(msg);
        self.dirty = true;
    }

    /// The form of a Trial in messages, as `heart.trial` (`trial.schema.json`).
    pub(crate) fn trial_message(&mut self, id: &str) -> Value {
        let r = self.st.trials.get(id).cloned().unwrap_or(Value::Null);
        let mut data = json!({"id": r["id"], "target": r["target"], "state": r["state"],
            "plan": r["plan"], "previous": r["previous"], "steps": r["steps"], "before": r["before"], "after": r["after"],
            "createdAt": rfc3339(r["createdMs"].as_u64().unwrap_or(self.now))});
        if let Some(t) = r["startedMs"].as_u64() {
            data["startedAt"] = json!(rfc3339(t));
        }
        if let Some(t) = r["endedMs"].as_u64() {
            data["endedAt"] = json!(rfc3339(t));
        }
        // A Playbook's run has no Proposal (Section 7.6).
        let keys: &[&str] = if r["ruleId"].is_string() { &["ruleId"] } else { &["proposalId"] };
        for key in keys.iter().chain(&["approvedBy", "reason", "ruleProposed"]) {
            if !r[*key].is_null() {
                data[*key] = r[*key].clone();
            }
        }
        for key in ["before", "after", "previous", "steps", "plan"] {
            if data[key].is_null() {
                data.as_object_mut().map(|m| m.remove(key));
            }
        }
        self.envelope("heart.trial", data)
    }

    /// A Trial's record, as `heart.trial`, seen at `clearance`. Trials are
    /// never public, so a public caller gets nothing.
    pub fn trial(&mut self, id: &str, clearance: Level) -> Option<Value> {
        if clearance == Level::Public || !self.st.trials.contains_key(id) {
            return None;
        }
        let msg = self.trial_message(id);
        Some(self.view(&msg, clearance))
    }

    /// The Trial an Action belongs to, if any.
    pub fn trial_of_action(&self, action: &str) -> Option<String> {
        self.st.actions.get(action).and_then(|a| a["trialId"].as_str()).map(ToString::to_string)
    }

    fn rule_outcome(&mut self, rule_id: &str, state: &str) {
        let now = self.now;
        let mut suspend = false;
        for r in &mut self.cfg.rules {
            if r["id"] != rule_id {
                continue;
            }
            let ev = &mut r["evidence"];
            let bump = |ev: &mut Value, key: &str| ev[key] = json!(ev[key].as_u64().unwrap_or(0) + 1);
            match state {
                "kept" => {
                    bump(ev, "kept");
                    ev["undoneInARow"] = json!(0);
                }
                "undone" => {
                    bump(ev, "undone");
                    bump(ev, "undoneInARow");
                    if ev["undoneInARow"].as_u64().unwrap_or(0) >= 2 {
                        r["enabled"] = json!(false);
                        r["status"] = json!("suspended");
                        r["_suspendedMs"] = json!(now);
                        suspend = true;
                    }
                }
                _ => {}
            }
        }
        if suspend {
            self.record(
                "tending.rule.suspended",
                "tending",
                "warning",
                None,
                &format!("Playbook {rule_id} was suspended: its fix was undone twice in a row"),
            );
        }
    }

    /// A learned Playbook fired (Section 7.6): run its fix as a Trial.
    pub(crate) fn rule_trial(&mut self, rule: &Value, alert: Option<&str>) {
        let rule_id = text(rule, "id");
        if rule["status"] != "adopted" {
            return;
        }
        if rule["reviewBy"].as_str().and_then(parse_rfc3339).is_some_and(|t| t <= self.now) {
            self.suspend_for_review(&rule_id);
            return;
        }
        let then = &rule["then"];
        let target = text(then, "capability");
        if self.busy(&target) {
            return;
        }
        let fix = json!({"id": self.uuid(), "target": target, "arguments": then["arguments"], "expect": then["expect"],
            "undoIf": then["undoIf"], "basis": rule["description"], "createdAt": rfc3339(self.now)});
        let refused = |core: &mut Core, why: &str| {
            core.record("tending.rule.refused", "tending", "info", None, &format!("Playbook {rule_id}: {why}"));
        };
        if let Err(e) = trial::check_proposal(&fix) {
            return refused(self, &e);
        }
        let key = self.value_target(&target);
        let Some(previous) = self.st.last_args.get(&key).cloned() else {
            return refused(self, "the current value is unknown, so its fix could not be undone");
        };
        let plan = trial::plan(&fix);
        // The Core must know the current value of every argument the fix
        // changes, or it could not undo it (Section 7.5 rule 1, D10).
        if let Some(k) = plan
            .iter()
            .flat_map(|s| s.as_object().into_iter().flatten())
            .map(|(k, _)| k)
            .find(|k| previous.get(k.as_str()).is_none())
        {
            return refused(self, &format!("the current {k} is unknown, so its fix could not be undone"));
        }
        if let Some(env) = rule.get("envelope").filter(|e| e.is_object()).cloned() {
            if let Err(e) =
                trial::within_envelope(&env, &previous, &plan).and_then(|()| self.counters_allow(&env, &key))
            {
                return refused(self, &e);
            }
        }
        if let Some(env) = self.allow_entry(&key, Kind::Rule).map(|e| e["envelope"].clone()).filter(Value::is_object) {
            if let Err(e) = self.counters_allow(&env, &key) {
                return refused(self, &e);
            }
        }
        let id = self.uuid();
        let rec = json!({"id": id, "ruleId": rule_id, "target": target, "state": "awaiting-approval",
            "proposal": fix, "previous": previous, "plan": plan, "step": plan.len().saturating_sub(1), "steps": [], "createdMs": self.now});
        self.store_trial(rec);
        // Through the same path as any Playbook: adoption, the mode, the gate and the guards.
        let Some(action) = self.tend(&target, plan.last().cloned().unwrap_or(json!({})), alert, rule) else {
            return self.finish(&id, "refused", "The Playbook could not start its fix");
        };
        let system = self.cfg.card["system"]["id"].clone();
        if let Some(a) = self.st.actions.get_mut(&action) {
            a["trialId"] = json!(id);
            a["_plan"] = json!(plan);
            a["_restore"] = previous;
            if a["status"] == "awaiting-approval" {
                // Nobody has seen it yet: the digest now covers the plan and the undo.
                a["digest"] = json!(crate::api::action_digest(&system, a));
            }
        }
        self.st.auto_changes.entry(key).or_default().push(self.now);
        match self.st.actions.get(&action).map(|a| text(a, "status")).as_deref() {
            Some("awaiting-approval") => {}
            Some("failed" | "denied" | "cancelled") => self.finish(&id, "refused", "The Playbook's fix could not run"),
            _ => self.begin(&id, "rule", &action),
        }
    }

    fn suspend_for_review(&mut self, rule_id: &str) {
        let mut changed = false;
        for r in &mut self.cfg.rules {
            if r["id"] == rule_id && r["status"] != "suspended" {
                r["enabled"] = json!(false);
                r["status"] = json!("suspended");
                changed = true;
            }
        }
        if changed {
            self.record(
                "tending.rule.suspended",
                "tending",
                "warning",
                None,
                &format!("Playbook {rule_id} passed its review date and needs a person to renew it"),
            );
        }
    }

    /// Sets `reviewBy` on adopting a learned Playbook (Section 7.6): one year
    /// later, unless the person gave a date.
    pub(crate) fn review_date(&self, rule: &mut Value) {
        if rule["origin"] == "learned" && rule["status"] == "adopted" && !rule["reviewBy"].is_string() {
            rule["reviewBy"] = json!(rfc3339(self.now + YEAR_MS));
        }
    }

    /// Advances Trials, watches their checks, and expires learned Playbooks. Called from `tick`.
    pub(crate) fn tick_trials(&mut self) {
        let now = self.now;
        let due: Vec<String> = self
            .cfg
            .rules
            .iter()
            .filter(|r| r["origin"] == "learned" && r["status"] == "adopted")
            .filter(|r| r["reviewBy"].as_str().and_then(parse_rfc3339).is_some_and(|t| t <= now))
            .map(|r| text(r, "id"))
            .collect();
        for id in due {
            self.suspend_for_review(&id);
        }
        let ids: Vec<String> = self
            .st
            .trials
            .iter()
            .filter(|(_, r)| matches!(r["state"].as_str(), Some("running" | "undoing")))
            .map(|(k, _)| k.clone())
            .collect();
        for id in ids {
            let Some(rec) = self.st.trials.get(&id).cloned() else { continue };
            if let Some(why) = rec["undoRequested"].as_str() {
                let why = why.to_string();
                self.undo(&id, &why);
                continue;
            }
            if rec["state"] != "running" || !rec["inFlight"].is_null() {
                continue;
            }
            let started = rec["startedMs"].as_u64().unwrap_or(now);
            let applied = rec["steps"].as_array().map_or(0, Vec::len);
            if applied > 0 {
                if let Some(why) = self.undo_reason(&rec, started) {
                    self.undo(&id, &why);
                    continue;
                }
            }
            let step = rec["step"].as_u64().unwrap_or(0) as usize;
            let plan_len = rec["plan"].as_array().map_or(0, Vec::len);
            if step < plan_len {
                if now >= rec["nextAtMs"].as_u64().unwrap_or(0) {
                    self.next_step(&id);
                }
                continue;
            }
            let last_step = rec["lastStepMs"].as_u64().unwrap_or(started);
            if rec["expectMetMs"].is_null() {
                // Each expect check must hold by its own withinSec after the
                // last step (Core Standard 7.5 rule 4). A check that held in
                // time stays held.
                let expect = rec["proposal"]["expect"].as_array().cloned().unwrap_or_default();
                let mut held: Vec<Value> = rec["expectHeld"].as_array().cloned().unwrap_or_default();
                held.resize(expect.len(), Value::Null);
                let mut late = false;
                for (i, c) in expect.iter().enumerate() {
                    if !held[i].is_null() {
                        continue;
                    }
                    let deadline = last_step + trial::within_ms(c);
                    match self.check_holds(c, last_step) {
                        Some(observed) if now <= deadline => held[i] = json!(observed),
                        _ if now >= deadline => late = true,
                        _ => {}
                    }
                }
                let all = !expect.is_empty() && held.iter().all(|h| !h.is_null());
                if let Some(r) = self.st.trials.get_mut(&id) {
                    r["expectHeld"] = json!(held);
                    if all {
                        r["expectMetMs"] = json!(now);
                        if let Some(last) = r["steps"].as_array_mut().and_then(|s| s.last_mut()) {
                            last["checks"] = json!(expect
                                .iter()
                                .zip(&held)
                                .map(|(c, m)| json!({"check": c, "observed": m, "held": true}))
                                .collect::<Vec<_>>());
                        }
                    }
                }
                if !all {
                    if late {
                        self.undo(&id, "The expected effect did not appear in time");
                    }
                    continue;
                }
            }
            // Kept only once the longest undoIf watch has passed (Section 7.5).
            if now >= last_step + trial::undo_watch_ms(&rec["proposal"]) {
                self.finish(&id, "kept", "The expected effect appeared");
            }
        }
    }

    fn undo_reason(&self, rec: &Value, started: u64) -> Option<String> {
        for c in rec["proposal"]["undoIf"]["any"].as_array().into_iter().flatten() {
            if let Some(seen) = self.check_holds(c, started) {
                return Some(format!(
                    "{} {} {} {} (seen {seen})",
                    c["signal"].as_str().unwrap_or(""),
                    c["feature"].as_str().unwrap_or("value"),
                    c["op"].as_str().unwrap_or(""),
                    c["value"]
                ));
            }
        }
        let floor = rec["proposal"]["undoIf"]["newAlert"].as_str().map(severity_rank)?;
        let alert = self.st.arrhythmias.values().find(|a| {
            a["status"] != "resolved"
                && a["_detectedMs"].as_u64().is_some_and(|t| t >= started)
                && severity_rank(a["severity"].as_str().unwrap_or("")) >= floor
                && a["code"] != "system.undo-failed"
        })?;
        Some(format!("A new alert appeared: {}", alert["code"].as_str().unwrap_or("")))
    }

    fn next_step(&mut self, id: &str) {
        let Some(rec) = self.st.trials.get(id).cloned() else { return };
        let target = text(&rec, "target");
        let step = rec["step"].as_u64().unwrap_or(0) as usize;
        let Some(args) = rec["plan"].get(step).cloned() else { return };
        let cap = self.capabilities().into_iter().find(|c| c["name"] == target.as_str()).unwrap_or(Value::Null);
        if let Err(e) = self.check_guards(&cap, &target) {
            if let Some(list) = self.st.trials.get_mut(id).and_then(|r| r["steps"].as_array_mut()) {
                list.push(json!({"at": rfc3339(self.now), "arguments": args, "guard": "failed"}));
            }
            self.undo(id, &format!("A guard refused the next step: {e}"));
            return;
        }
        let initiator = match rec.pointer("/approvedBy/kind").and_then(Value::as_str) {
            Some("rule") => json!({"kind": "rule", "id": rec["ruleId"]}),
            _ => json!({"kind": "ai", "onBehalfOf": "trial"}),
        };
        let first = self.first_action(id);
        let action =
            self.trial_action(id, &args, initiator, &format!("Step {} of a Trial", step + 1), first.as_deref());
        if let Some(r) = self.st.trials.get_mut(id) {
            r["inFlight"] = json!(action);
        }
        if let Step::Effect { token, effect } = self.run_action(&action, None, Level::Private) {
            self.deferred.push((token, effect));
        }
    }

    /// Stop was pressed, before waiting Actions are cancelled: Trials waiting
    /// for approval end `stopped`, with nothing applied.
    pub(crate) fn stop_waiting_trials(&mut self) {
        let ids: Vec<String> =
            self.st.trials.iter().filter(|(_, r)| r["state"] == "awaiting-approval").map(|(k, _)| k.clone()).collect();
        for id in ids {
            self.finish(&id, "stopped", "Stop was pressed");
        }
    }

    /// Stop was pressed: running Trials are undone and end `stopped`. The undo
    /// is the only action allowed after stop, and it still passes the guards.
    pub(crate) fn stop_trials(&mut self) {
        let ids: Vec<String> = self
            .st
            .trials
            .iter()
            .filter(|(_, r)| matches!(r["state"].as_str(), Some("running" | "undoing")))
            .map(|(k, _)| k.clone())
            .collect();
        for id in ids {
            if let Some(r) = self.st.trials.get_mut(&id) {
                r["endAs"] = json!("stopped");
                if r["state"] == "running" {
                    r["undoRequested"] = json!("Stop was pressed");
                }
            }
        }
        self.tick_trials();
    }

    /// After a restart, a Trial that was running is undone (Section 7.5).
    pub(crate) fn resume_trials(&mut self) {
        for r in self.st.trials.values_mut() {
            if matches!(r["state"].as_str(), Some("running" | "undoing")) {
                // The state stays as it was: `undoing` never goes back to
                // `running` (Core Standard 7.5, D11). Either way the undo runs again.
                // A step that was out when the Core stopped may have been applied.
                if !r["inFlight"].is_null() {
                    r["mayHaveApplied"] = json!(true);
                }
                r["inFlight"] = Value::Null;
                r["undoRequested"] = json!("The Core restarted during the Trial");
            }
        }
    }
}
