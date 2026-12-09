//! Hazardous Actions (API Standard 6.3 rule 6; Part 6, Section 9.3) and the
//! `safety` module (API Standard 13.2 rule 25; Part 6, Section 9.4).
//!
//! - `hazardous` is never automatic: a `rule` initiator is refused, and no
//!   allowlist entry, Playbook, Trial, schedule or batch reaches it.
//! - Approval *arms* a hazardous Action after its preconditions are read and
//!   hold; the same person (the second approver when two are needed) *fires*
//!   it with `POST /actions/{id}/execute` and fresh proof of presence before
//!   `armedUntil`. Preconditions and interlocks are read again at firing.
//! - `riskWhen` raises a capability's risk while a check holds, on the last
//!   values the Core knows (unknown = holds), and is read again just before
//!   a non-hazardous request is sent: if the risk rose, it is refused.
//! - Stop requests go to the host at once, needing no approval or control;
//!   HEART never releases a stop the safety system raised itself.
use crate::api::fail;
use crate::core_impl::{Caller, Core, Effect, Request, Step};
use crate::custom::Interlock;
use crate::gate::Risk;
use crate::time::rfc3339;
use crate::vocab::{Kind, Level};
use alloc::{format, string::String, string::ToString, vec::Vec};
use serde_json::{json, Value};

/// Default arm window, in seconds.
pub const DEFAULT_ARM_SEC: u64 = 30;
/// Longest arm window, in seconds.
pub const MAX_ARM_SEC: u64 = 300;

/// The note every safety view carries (13.2 rule 25.1).
pub const NOTE: &str = "HEART's stop request is not a safety function. The machine's own emergency stop is.";

impl Core {
    /// The capability or custom definition an Action invokes, if any.
    pub(crate) fn cap_of(&self, action: &Value) -> Option<Value> {
        let name = action["capability"].as_str()?;
        self.capabilities().into_iter().find(|c| c["name"] == name)
    }

    /// The last value the Core knows for a check's signal: a property it
    /// read, matched by its full name or the end of it.
    fn known_value(&self, i: &Interlock) -> Option<Value> {
        self.properties
            .iter()
            .find(|(k, _)| **k == i.property)
            .or_else(|| self.properties.iter().find(|(k, _)| i.matches(k)))
            .map(|(_, (v, _, _))| v.clone())
    }

    /// True if a check holds on what the Core knows; `None` if it cannot be read.
    fn check_known(&self, check: &Value) -> Option<bool> {
        let i = Interlock::from_value(check)?;
        let v = self.known_value(&i)?;
        Some(i.holds(&v))
    }

    /// A capability's risk now: its own, raised by every `riskWhen` whose
    /// check holds or cannot be read (6.3 rule 6.5). Only raises.
    pub(crate) fn effective_risk(&self, cap: &Value) -> Risk {
        let mut risk = Risk::parse(cap["risk"].as_str().unwrap_or("destructive"));
        for rw in cap["riskWhen"].as_array().into_iter().flatten() {
            let raise = Risk::parse(rw["risk"].as_str().unwrap_or("destructive"));
            if self.check_known(&rw["when"]) != Some(false) && raise.rank() > risk.rank() {
                risk = raise;
            }
        }
        risk
    }

    /// True if a target (a capability name, `property:<name>` or
    /// `"METHOD /path"`) is hazardous: nothing automatic may name it (6.3
    /// rule 6.1).
    pub(crate) fn target_hazardous(&self, target: &str) -> bool {
        if target.contains(" /") {
            let path = target.split_once(' ').map_or("", |(_, p)| p);
            return path.starts_with("/heart/v1/safety/release") || path.ends_with("/execute");
        }
        // Only a target that is always hazardous: one that becomes hazardous
        // through riskWhen may be named, and is checked when it runs.
        let name = target.strip_prefix("property:").unwrap_or(target);
        self.capabilities().iter().any(|c| (c["name"] == name || c["writes"] == name) && c["risk"] == "hazardous")
            || self.customs.get(name).is_some_and(|d| d["risk"] == "hazardous")
    }

    /// `403 not-qualified` unless the caller holds every qualification.
    pub(crate) fn qualified(cap: &Value, caller: &Caller) -> Result<(), Step> {
        for q in cap["requiresQualification"].as_array().into_iter().flatten().filter_map(Value::as_str) {
            if !caller.qualifications.iter().any(|c| c == q) {
                return Err(fail(403, "not-qualified", &format!("This needs the qualification {q}")));
            }
        }
        Ok(())
    }

    fn arm_window_ms(&self) -> u64 {
        self.cfg
            .card
            .pointer("/limits/armWindowSec")
            .and_then(Value::as_u64)
            .unwrap_or(DEFAULT_ARM_SEC)
            .clamp(5, MAX_ARM_SEC)
            * 1000
    }

    /// The checks read before an Action is armed (`arm`) or sent: the
    /// interlocks, the preconditions, and, for an Action approved below
    /// `hazardous`, each `riskWhen` that would raise it, as a check that
    /// must *not* hold (`{"_not": check}`).
    pub(crate) fn checks_for(&self, action: &Value) -> Vec<(Value, &'static str)> {
        // A mission step's own preconditions come after its target's (13.2 rule 26.1).
        let extra = action["_preconditions"].as_array().cloned().unwrap_or_default();
        let Some(cap) = self.cap_of(action) else {
            return extra.into_iter().map(|c| (c, "precondition-failed")).collect();
        };
        let mut pre = cap["preconditions"].as_array().cloned().unwrap_or_default();
        pre.extend(extra);
        if action["_phase"] == "arm" {
            return pre.into_iter().map(|c| (c, "precondition-failed")).collect();
        }
        let mut out: Vec<(Value, &'static str)> = cap
            .pointer("/guards/interlocks")
            .and_then(Value::as_array)
            .cloned()
            .unwrap_or_default()
            .into_iter()
            .map(|c| (c, "guard-failed"))
            .collect();
        out.extend(pre.into_iter().map(|c| (c, "precondition-failed")));
        let approved = Risk::parse(action["risk"].as_str().unwrap_or("destructive"));
        for rw in cap["riskWhen"].as_array().into_iter().flatten() {
            if Risk::parse(rw["risk"].as_str().unwrap_or("destructive")).rank() > approved.rank() {
                out.push((json!({"_not": rw["when"]}), "precondition-failed"));
            }
        }
        out
    }

    /// Starts arming an approved hazardous Action: its preconditions are
    /// read first, then [`Core::arm_now`].
    pub(crate) fn begin_arm(&mut self, id: &str, by: Option<String>, clearance: Level) -> Step {
        if let Some(a) = self.st.actions.get_mut(id) {
            a["_armedBy"] = json!(by);
            a["_phase"] = json!("arm");
        }
        self.set_action(id, "approved", None);
        self.next_interlock(id, 0, None, clearance)
    }

    /// Every precondition held: the Action is armed.
    pub(crate) fn arm_now(&mut self, id: &str, clearance: Level) -> Step {
        let until = self.now + self.arm_window_ms();
        let would = self.st.actions.get(id).cloned().and_then(|a| {
            let name = a["capability"].as_str()?.to_string();
            self.customs.get(&name).map(|d| crate::custom::render(&d["native"], &a["arguments"]))
        });
        if let Some(a) = self.st.actions.get_mut(id) {
            if let Some(m) = a.as_object_mut() {
                m.remove("_phase");
            }
            a["armedUntil"] = json!(rfc3339(until));
            a["_armedUntil"] = json!(until);
            a["wouldSend"] = would.unwrap_or_else(|| a["operation"].clone());
        }
        self.set_action(id, "armed", None);
        self.record(
            "tending.action.armed",
            "tending",
            "warning",
            None,
            "A hazardous Action is armed, waiting to be fired",
        );
        self.reply_action_at(id, clearance, 202)
    }

    /// Armed Actions whose window ended (6.3 rule 6.3).
    pub(crate) fn hazard_tick(&mut self) {
        let now = self.now;
        let ended: Vec<String> = self
            .st
            .actions
            .iter()
            .filter(|(_, a)| a["status"] == "armed" && a["_armedUntil"].as_u64().is_some_and(|u| now >= u))
            .map(|(k, _)| k.clone())
            .collect();
        for id in ended {
            self.st.requests.remove(&id);
            self.set_action(&id, "expired", Some("The arm window ended before it was fired"));
            self.record(
                "tending.action.arm-expired",
                "tending",
                "info",
                None,
                "An armed hazardous Action was not fired in time",
            );
        }
    }

    /// The approval of a hazardous Action: qualification, two people, then
    /// arming (6.3 rule 6.6).
    pub(crate) fn approve_hazardous(&mut self, id: &str, action: &Value, req: &Request) -> Step {
        if let Some(cap) = self.cap_of(action) {
            if let Err(step) = Self::qualified(&cap, &req.caller) {
                return step;
            }
        }
        let needed = self.cap_of(action).and_then(|c| c["approvalsRequired"].as_u64()).unwrap_or(1);
        let by = req.caller.principal.clone().unwrap_or_default();
        let mut approvals: Vec<Value> = action["approvals"].as_array().cloned().unwrap_or_default();
        if approvals.iter().any(|x| x["by"] == by.as_str()) {
            return fail(403, "capability-not-allowed", "The two approvals must come from two different people");
        }
        approvals.push(json!({"by": by, "at": rfc3339(self.now)}));
        let enough = approvals.len() as u64 >= needed;
        if let Some(a) = self.st.actions.get_mut(id) {
            a["approvals"] = json!(approvals);
        }
        if !enough {
            // Still waiting for the second person.
            if let Some(a) = self.st.actions.get_mut(id) {
                if let Some(m) = a.as_object_mut() {
                    m.remove("decision");
                }
            }
            self.dirty = true;
            return self.reply_action_at(id, req.caller.clearance, 202);
        }
        self.begin_arm(id, Some(by), req.caller.clearance)
    }

    /// `POST /actions/{id}/execute`: fire an armed hazardous Action.
    pub(crate) fn execute(&mut self, id: &str, req: &Request) -> Step {
        self.hazard_tick();
        let Some(action) = self.st.actions.get(id).cloned() else {
            return fail(404, "not-found", "No such action");
        };
        if action["status"] == "expired" && action["_armedUntil"].is_u64() {
            return fail(409, "arm-expired", "The arm window ended: approve it again");
        }
        if action["status"] != "armed" {
            return fail(409, "conflict", "This action is not armed");
        }
        if req.caller.kind != Kind::Human
            || req.caller.principal.is_none()
            || req.caller.principal.as_deref() != action["_armedBy"].as_str()
        {
            return fail(403, "capability-not-allowed", "Only the person who armed it may fire it");
        }
        let proved =
            req.caller.presence.as_deref().is_some_and(|p| p.split(',').any(|d| Some(d) == action["digest"].as_str()));
        if !proved {
            // A verified proof over another digest is `presence-invalid`, as
            // for an approval (HC 6.3.6(2)(a), (3)(c)); none at all is
            // `presence-required`.
            if req.caller.presence.is_some() {
                return fail(403, "presence-invalid", "The proof of presence is for a different Action");
            }
            return fail(403, "presence-required", "Firing needs fresh proof of presence for this action's digest");
        }
        if let Some(cap) = self.cap_of(&action) {
            if let Err(step) = Self::qualified(&cap, &req.caller) {
                return step;
            }
        }
        self.set_action(id, "approved", None);
        // A mission's request to a machine module reads its preconditions
        // again, then runs as the mission (13.2 rule 26.1).
        if action["missionId"].is_string() && action["operation"].is_string() {
            return self.run_action(id, None, req.caller.clearance);
        }
        if let Some(stored) = self.st.requests.remove(id) {
            return self.run_operation(id, &stored, req.caller.clone());
        }
        self.run_action(id, None, req.caller.clearance)
    }

    /// Writes the problem code into an Action's `failed` stage (6.3 rule 8).
    pub(crate) fn stage_code(&mut self, id: &str, code: &str) {
        if let Some(a) = self.st.actions.get_mut(id) {
            if let Some(s) =
                a["stages"].as_array_mut().and_then(|l| l.iter_mut().rev().find(|s| s["stage"] == "failed"))
            {
                s["code"] = json!(code);
            }
            self.dirty = true;
        }
    }

    // ---- the safety module --------------------------------------------------

    /// The host reports its safety system: `{"estop", "protectiveStop":
    /// {"active", "source"}, "limits", "category"}`. Only the machine can
    /// release what it raised.
    pub fn safety_state(&mut self, state: &Value, now: u64) {
        self.now = now;
        for key in ["estop", "protectiveStop", "limits", "category"] {
            if let Some(v) = state.get(key) {
                self.safety[key] = v.clone();
            }
        }
        self.dirty = true;
    }

    /// The `heart.safety` data.
    pub(crate) fn safety_view(&self) -> Value {
        let mut v = self.safety.clone();
        let estop = v["estop"] == true;
        let protective = v.pointer("/protectiveStop/active") == Some(&json!(true));
        let heart = matches!(v.pointer("/heartStop/state").and_then(Value::as_str), Some("stopped" | "requested"));
        v["stopped"] = json!(estop || protective || heart);
        if v.get("estop").is_none() {
            v["estop"] = json!(false);
        }
        v["note"] = json!(NOTE);
        v
    }

    /// Why a release cannot happen now, if it cannot (13.2 rule 25.3).
    pub(crate) fn release_refusal(&self) -> Option<&'static str> {
        if self.safety["estop"] == true {
            return Some("An emergency stop is pressed: it is released at the machine, never through HEART");
        }
        if self.safety.pointer("/protectiveStop/active") == Some(&json!(true)) {
            return Some("The safety system's own protective stop is in force: only the safety system releases it");
        }
        if !matches!(self.safety.pointer("/heartStop/state").and_then(Value::as_str), Some("stopped" | "requested")) {
            return Some("HEART asked for no stop that could be released");
        }
        None
    }

    /// `POST /safety/stop` (13.2 rule 25.2): handed to the host at once.
    pub(crate) fn safety_stop(&mut self, body: &Value, req: &Request) -> Step {
        if !body.is_object()
            || body.as_object().is_some_and(|m| m.keys().any(|k| !matches!(k.as_str(), "category" | "reason")))
        {
            return fail(400, "invalid-request", "Send {\"category\": 0, 1 or 2, \"reason\"?}");
        }
        // With no category, the claimed profile's, else 1 (Part 8, Section 3 rule 4).
        let category = match body.get("category") {
            None => self.profiles.stop_category().unwrap_or(1),
            Some(c) => match c.as_u64().filter(|c| *c <= 2) {
                Some(c) => c,
                None => return fail(400, "invalid-request", "category is 0, 1 or 2"),
            },
        };
        let reason = body["reason"].as_str().map(|r| r.chars().take(500).collect::<String>());
        self.safety["heartStop"] = json!({"state": "requested", "category": category, "at": rfc3339(self.now)});
        if let Some(by) = &req.caller.principal {
            self.safety["heartStop"]["by"] = json!(by);
        }
        if let Some(r) = &reason {
            self.safety["heartStop"]["reason"] = json!(r);
        }
        self.record(
            "system.safety.stop-requested",
            "system",
            "warning",
            None,
            &format!("A category {category} stop was asked of the controller"),
        );
        self.recorder_autofreeze("stop request");
        self.dirty = true;
        let token =
            self.token(crate::core_impl::Cont::Safety { kind: "stop".to_string(), clearance: req.caller.clearance });
        let mut request = json!({"action": "stop", "category": category});
        if let Some(r) = reason {
            request["reason"] = json!(r);
        }
        Step::Effect { token, effect: Effect::Safety { request } }
    }

    /// `POST /safety/release`, once fired.
    pub(crate) fn safety_release(&mut self, req: &Request) -> Step {
        if let Some(why) = self.release_refusal() {
            return fail(409, "conflict", why);
        }
        let token =
            self.token(crate::core_impl::Cont::Safety { kind: "release".to_string(), clearance: req.caller.clearance });
        Step::Effect { token, effect: Effect::Safety { request: json!({"action": "release"}) } }
    }

    /// The controller's answer to a stop or a release.
    pub(crate) fn safety_done(&mut self, kind: &str, result: Result<Value, String>, clearance: Level) -> Step {
        let (ok, said) = match &result {
            Ok(v) => (v["ok"] != false, v["controller"].as_str().unwrap_or("").to_string()),
            Err(e) => (false, e.clone()),
        };
        if let Ok(v) = &result {
            self.safety_state(v, self.now);
        }
        let answered = result.as_ref().map_or(true, |v| !v["ok"].is_null());
        let state = match (kind, ok) {
            ("stop", _) if !answered => "requested",
            ("stop", true) => "stopped",
            ("stop", false) => "refused",
            (_, true) => "released",
            _ => "stopped",
        };
        self.safety["heartStop"]["state"] = json!(state);
        if !said.is_empty() {
            self.safety["heartStop"]["controller"] = json!(said.chars().take(500).collect::<String>());
        }
        if kind == "release" && ok {
            self.record("system.safety.released", "system", "warning", None, "A stop HEART asked for was released");
        }
        self.dirty = true;
        let msg = self.envelope("heart.safety", self.safety_view());
        if kind == "release" && (!ok || !answered) {
            return fail(409, "conflict", &format!("The controller did not release: {said}"));
        }
        self.reply(&msg, clearance)
    }
}

/// Evaluates one check on a value read now: `{"_not": check}` must not hold.
/// A check that cannot be read or understood fails either way.
pub(crate) fn check_holds(check: &Value, value: Option<&Value>) -> bool {
    let (inner, negate) = match check.get("_not") {
        Some(c) => (c, true),
        None => (check, false),
    };
    match (Interlock::from_value(inner), value) {
        (Some(i), Some(v)) => i.holds(v) != negate,
        _ => false,
    }
}

/// The signal a check reads, for `{"_not": check}` too.
pub(crate) fn check_interlock(check: &Value) -> Option<Interlock> {
    Interlock::from_value(check.get("_not").unwrap_or(check))
}
