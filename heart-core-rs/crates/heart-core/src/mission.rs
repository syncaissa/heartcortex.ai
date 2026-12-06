//! Module `mission` (API Standard 13.2 rule 26; Part 6, Section 9.5): a plan
//! of ordinary requests, approved once, carried out by the machine.
//!
//! - `POST /missions` is checked whole before anyone is asked, and is
//!   `destructive`: one approval, whose digest covers every step, creates
//!   the mission.
//! - A running mission holds `autonomy` control (with the `authority`
//!   module) under a lease that ends at `endsBy`, never extended.
//! - A step is a capability invocation, or a request to a machine module
//!   (`operation` and `body`), and may add its own `preconditions`.
//! - Each step, when due, is an Action that passes its guards, interlocks,
//!   preconditions, `riskWhen` and control, but not the gate again; a
//!   `hazardous` step waits for its own approval, arming and firing.
//! - Under a claimed profile with `missions.hazardousSteps: preapproved`, a
//!   hazardous step may be pre-approved (13.2 rule 26.9): a simulation gives
//!   it a step Action whose digest covers the step, two people approve that
//!   Action, and the mission fires it at its time, inside its window, once,
//!   only if no lockout, stop or cut is in force and its preconditions hold.
//! - Missions are saved: one running when the HEART restarts goes on.
use crate::api::{fail, json_reply};
use crate::authority::Holder;
use crate::core_impl::{Caller, Core, Effect, Request, Step};
use crate::gate::Risk;
use crate::schema;
use crate::time::{parse_rfc3339, rfc3339};
use crate::vocab::{Kind, Level};
use alloc::{format, string::String, string::ToString, vec::Vec};
use serde_json::{json, Value};

const FIELDS: &[&str] = &["title", "steps", "endsBy", "resumeWithinSec", "simulateFirst"];
const STEP_FIELDS: &[&str] = &[
    "id",
    "capability",
    "arguments",
    "operation",
    "body",
    "preconditions",
    "preapproved",
    "at",
    "after",
    "when",
    "validForSec",
    "timeoutSec",
    "onFailure",
];
/// Machine modules a mission never carries out: lockouts and sign-ins belong
/// to the person at the machine (13.2 rules 27.8 and 27.9).
const NOT_IN_MISSIONS: &[&str] = &["operator", "permits"];
/// Default `resumeWithinSec`.
pub const DEFAULT_RESUME_SEC: u64 = 300;

fn step_id_ok(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 64
        && s.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
        && !s.starts_with('-')
}

impl Core {
    /// Checks an upload whole (13.2 rule 26.1 and 26.2). Answers the mission
    /// as it will be stored, without its id.
    pub(crate) fn mission_check(&self, body: &Value) -> Result<Value, String> {
        let m = body.as_object().ok_or("The body must be a mission object")?;
        if let Some(k) = m.keys().find(|k| !FIELDS.contains(&k.as_str())) {
            return Err(format!("Unknown field {k}"));
        }
        let title = body["title"]
            .as_str()
            .filter(|t| !t.is_empty() && t.chars().count() <= 200)
            .ok_or("title is required, at most 200 characters")?;
        let ends = body["endsBy"].as_str().and_then(parse_rfc3339).ok_or("endsBy is required: an RFC 3339 time")?;
        if ends <= self.now {
            return Err("endsBy must be in the future".to_string());
        }
        let steps =
            body["steps"].as_array().filter(|s| !s.is_empty() && s.len() <= 200).ok_or("steps lists 1 to 200 steps")?;
        let mut ids: Vec<String> = Vec::new();
        for s in steps {
            let id = s["id"]
                .as_str()
                .filter(|i| step_id_ok(i))
                .ok_or("Each step has an id: lower-case letters, digits and dashes")?;
            if ids.iter().any(|x| x == id) {
                return Err(format!("Two steps share the id {id}"));
            }
            ids.push(id.to_string());
        }
        let mut out = Vec::new();
        let mut highest = Risk::Read;
        let mut physical = false;
        for s in steps {
            let map = s.as_object().ok_or("Each step is an object")?;
            if let Some(k) = map.keys().find(|k| !STEP_FIELDS.contains(&k.as_str())) {
                return Err(format!("Unknown step field {k}"));
            }
            let id = s["id"].as_str().unwrap_or_default();
            let (risk, step_physical) = match (s["capability"].as_str(), s["operation"].as_str()) {
                (Some(_), Some(_)) | (None, None) => {
                    return Err(format!("Step {id} names a capability or an operation, one of them"))
                }
                (Some(cap_name), None) => {
                    if s.get("body").is_some() {
                        return Err(format!("Step {id}: a capability takes arguments, not body"));
                    }
                    let cap = self
                        .capabilities()
                        .into_iter()
                        .find(|c| c["name"] == cap_name)
                        .ok_or(format!("Step {id}: no capability {cap_name}"))?;
                    let args = s.get("arguments").cloned().unwrap_or(json!({}));
                    if let Some(schema) = cap.get("inputSchema") {
                        schema::validate(schema, &args, "arguments").map_err(|e| format!("Step {id}: {e}"))?;
                    }
                    let risk = Risk::parse(cap["risk"].as_str().unwrap_or("destructive"));
                    let risk = cap["riskWhen"]
                        .as_array()
                        .into_iter()
                        .flatten()
                        .map(|r| Risk::parse(r["risk"].as_str().unwrap_or("destructive")))
                        .fold(risk, |a, b| if b.rank() > a.rank() { b } else { a });
                    (risk, self.cap_physical(&cap) || risk == Risk::Hazardous)
                }
                (None, Some(op)) => {
                    if s.get("arguments").is_some() {
                        return Err(format!("Step {id}: an operation takes body, not arguments"));
                    }
                    if s.get("body").is_some_and(|b| !b.is_object()) {
                        return Err(format!("Step {id}: body is an object"));
                    }
                    let (op_id, _) = self.step_operation(op).ok_or(format!(
                        "Step {id}: operation is \"METHOD /path\" of a changing operation of a machine module this system offers (13.2 rule 26.1)"
                    ))?;
                    self.step_operation_risk(&op_id)
                }
            };
            if let Some(p) = s.get("preconditions") {
                let ok = p.as_array().is_some_and(|a| {
                    a.len() <= 20 && a.iter().all(|c| crate::custom::Interlock::from_value(c).is_some())
                });
                if !ok {
                    return Err(format!("Step {id}: preconditions lists at most 20 checks"));
                }
            }
            let triggers = ["at", "after", "when"].iter().filter(|t| map.contains_key(**t)).count();
            if triggers > 1 {
                return Err(format!("Step {id} has more than one trigger"));
            }
            if s.get("at").is_some_and(|a| !a.as_str().is_some_and(|a| parse_rfc3339(a).is_some())) {
                return Err(format!("Step {id}: at must be an RFC 3339 time"));
            }
            if let Some(a) = s.get("after") {
                if !a.as_str().is_some_and(|a| ids.iter().any(|x| x == a) && a != id) {
                    return Err(format!("Step {id}: after must name another step"));
                }
            }
            if s.get("when").is_some_and(|w| crate::custom::Interlock::from_value(w).is_none()) {
                return Err(format!("Step {id}: when must be a check"));
            }
            for k in ["validForSec", "timeoutSec"] {
                if s.get(k).is_some_and(|v| !v.as_u64().is_some_and(|v| (1..=86_400).contains(&v))) {
                    return Err(format!("Step {id}: {k} is 1 to 86400"));
                }
            }
            if let Some(f) = s.get("onFailure") {
                let f = f.as_str().unwrap_or("");
                let ok = matches!(f, "abort" | "skip" | "hold" | "safe-mode")
                    || f.strip_prefix("branch:").is_some_and(|b| ids.iter().any(|x| x == b) && b != id);
                if !ok {
                    return Err(format!("Step {id}: onFailure is abort, skip, hold, safe-mode or branch:<step>"));
                }
            }
            if risk.rank() > highest.rank() {
                highest = risk;
            }
            // Under `expiringCommands: physical`, each physical step states
            // how long it stays valid (Part 8, Section 3 rule 2.4).
            if self.profiles.expiring_physical() && step_physical {
                let most = self.max_valid_sec();
                if !s["validForSec"].as_u64().is_some_and(|v| v <= most) {
                    return Err(format!(
                        "Step {id} is physical: it states validForSec, at most {most} (limits.maxValidSec)"
                    ));
                }
            }
            // A pre-approved hazardous step (13.2 rule 26.9.1).
            if s.get("preapproved").is_some_and(|v| !v.is_boolean()) {
                return Err(format!("Step {id}: preapproved is true or false"));
            }
            if s["preapproved"] == true {
                if !self.profiles.preapproved_steps() {
                    return Err(format!(
                        "Step {id}: a pre-approved hazardous step needs a claimed profile whose missions.hazardousSteps is preapproved (13.2 rule 26.9)"
                    ));
                }
                if risk != Risk::Hazardous {
                    return Err(format!("Step {id} is not hazardous: only a hazardous step is pre-approved"));
                }
                let most = self.max_valid_sec();
                if s.get("at").is_none() || !s["validForSec"].as_u64().is_some_and(|v| v <= most) {
                    return Err(format!("Step {id} is pre-approved: it has an at trigger and validForSec, at most {most} (limits.maxValidSec)"));
                }
            }
            physical |= step_physical;
            let mut step = s.clone();
            if step.get("operation").is_some() {
                step["body"] = s.get("body").cloned().unwrap_or(json!({}));
            } else {
                step["arguments"] = s.get("arguments").cloned().unwrap_or(json!({}));
            }
            step["status"] = json!("waiting");
            out.push(step);
        }
        if body.get("resumeWithinSec").is_some_and(|v| !v.as_u64().is_some_and(|v| (1..=86_400).contains(&v))) {
            return Err("resumeWithinSec is 1 to 86400".to_string());
        }
        if body.get("simulateFirst").is_some_and(|v| !v.is_boolean()) {
            return Err("simulateFirst is true or false".to_string());
        }
        let mut mission = json!({"title": title, "steps": out, "endsBy": rfc3339(ends), "_endsBy": ends,
            "resumeWithinSec": body["resumeWithinSec"].as_u64().unwrap_or(DEFAULT_RESUME_SEC),
            "simulateFirst": body["simulateFirst"] == true, "risk": highest.name(), "current": null});
        if physical {
            mission["_physical"] = json!(true);
        }
        Ok(mission)
    }

    /// The mission's public and internal view (strips `_` fields).
    fn mission_view(m: &Value) -> Value {
        let mut v = m.clone();
        if let Some(map) = v.as_object_mut() {
            map.retain(|k, _| !k.starts_with('_'));
        }
        if let Some(steps) = v["steps"].as_array_mut() {
            for s in steps {
                if let Some(map) = s.as_object_mut() {
                    map.retain(|k, _| !k.starts_with('_'));
                }
            }
        }
        v
    }

    fn mission_reply(&mut self, id: &str, clearance: Level) -> Step {
        let Some(m) = self.st.missions.get(id).cloned() else { return fail(404, "not-found", "No such mission") };
        let msg = self.envelope("heart.mission", Self::mission_view(&m));
        self.reply(&msg, clearance)
    }

    /// The gate's view of a mission control (13.2 rule 26.5): `None` is free.
    pub(crate) fn mission_control_risk(&self, id: &str, control: &str) -> Result<Option<Risk>, Step> {
        let Some(m) = self.st.missions.get(id) else { return Err(fail(404, "not-found", "No such mission")) };
        match control {
            "pause" | "abort" => Ok(None),
            "start" | "skip" => Ok(Some(Risk::Write)),
            "resume" => {
                let paused = m["_pausedAt"].as_u64().unwrap_or(self.now);
                let within = m["resumeWithinSec"].as_u64().unwrap_or(DEFAULT_RESUME_SEC) * 1000;
                Ok(Some(if self.now.saturating_sub(paused) > within { Risk::Destructive } else { Risk::Write }))
            }
            _ => Err(fail(404, "not-found", "The control is start, pause, resume, abort or skip")),
        }
    }

    /// Routes the module's operations.
    pub(crate) fn mission_op(&mut self, id: &str, params: &[(String, String)], body: &Value, req: &Request) -> Step {
        let p = |n: &str| params.iter().find(|(k, _)| k == n).map_or("", |(_, v)| v.as_str()).to_string();
        let clearance = req.caller.clearance;
        match id {
            "listMissions" => {
                let items: Vec<Value> = self
                    .st
                    .missions
                    .values()
                    .cloned()
                    .collect::<Vec<_>>()
                    .into_iter()
                    .map(|m| {
                        let msg = self.envelope("heart.mission", Self::mission_view(&m));
                        self.view(&msg, clearance)
                    })
                    .collect();
                json_reply(200, &json!({"items": items, "nextCursor": null}))
            }
            "getMission" => self.mission_reply(&p("id"), clearance),
            "postMissions" => {
                let mut m = match self.mission_check(body) {
                    Ok(m) => m,
                    Err(e) => return fail(400, "invalid-request", &e),
                };
                let mid = self.uuid();
                m["id"] = json!(mid);
                m["status"] = json!("approved");
                m["actionId"] = json!(self.current_action);
                // Its author is the person who uploaded it, whoever approved it.
                let author = self
                    .current_action
                    .as_ref()
                    .and_then(|a| self.st.actions.get(a))
                    .and_then(|a| a.pointer("/initiator/id").cloned());
                m["_author"] = author.unwrap_or_else(|| json!(req.caller.principal));
                self.st.missions.insert(mid.clone(), m);
                self.dirty = true;
                self.mission_reply(&mid, clearance)
            }
            "deleteMission" => {
                let mid = p("id");
                match self.st.missions.get(&mid).map(|m| m["status"].clone()) {
                    None => fail(404, "not-found", "No such mission"),
                    Some(s) if s == "running" => fail(409, "conflict", "A running mission is aborted first"),
                    Some(_) => {
                        self.cancel_step_actions(&mid, "The mission was deleted before the step fired");
                        self.st.missions.remove(&mid);
                        self.dirty = true;
                        Step::Done(crate::api::finish(204, "application/json", Vec::new()))
                    }
                }
            }
            "simulateMission" => {
                let mid = p("id");
                let Some(m) = self.st.missions.get(&mid).cloned() else {
                    return fail(404, "not-found", "No such mission");
                };
                // The simulation creates the step Actions two people approve:
                // only a person runs it for a mission with a pre-approved step (13.2 rule 26.9.2).
                let preapproved = m["steps"].as_array().is_some_and(|s| s.iter().any(|x| x["preapproved"] == true));
                if preapproved && req.caller.kind != Kind::Human {
                    return fail(
                        403,
                        "capability-not-allowed",
                        "Only a person simulates a mission with a pre-approved hazardous step",
                    );
                }
                let token = self.token(crate::core_impl::Cont::Simulate { mission: mid, clearance });
                Step::Effect { token, effect: Effect::Simulate { mission: Self::mission_view(&m) } }
            }
            "controlMission" => self.mission_control(&p("id"), &p("control"), req),
            _ => fail(404, "not-found", "No such operation"),
        }
    }

    /// The twin's answer to a simulation: `{"steps": [expected, ...]}`.
    pub(crate) fn simulated(&mut self, mid: &str, result: Result<Value, String>, clearance: Level) -> Step {
        let v = match result {
            Ok(v) => v,
            Err(e) => return fail(501, "not-implemented", &format!("This machine cannot simulate: {e}")),
        };
        let now = rfc3339(self.now);
        if let Some(m) = self.st.missions.get_mut(mid) {
            if let (Some(steps), Some(exp)) = (m["steps"].as_array_mut(), v["steps"].as_array()) {
                for (s, e) in steps.iter_mut().zip(exp) {
                    s["expected"] = e.clone();
                }
            }
            m["simulatedAt"] = json!(now);
            m["_simulatedMs"] = json!(self.now);
        }
        self.dirty = true;
        self.preapproved_simulated(mid);
        self.mission_reply(mid, clearance)
    }

    fn mission_control(&mut self, mid: &str, control: &str, req: &Request) -> Step {
        let clearance = req.caller.clearance;
        let Some(m) = self.st.missions.get(mid).cloned() else { return fail(404, "not-found", "No such mission") };
        let status = m["status"].as_str().unwrap_or("");
        match control {
            "start" | "resume" if self.st.stopped_at.is_some() => {
                return fail(409, "autonomy-stopped", "Automatic action is stopped: a person starts it again first");
            }
            "start" => {
                if status != "approved" {
                    return fail(409, "conflict", "Only an approved mission that has not run can start");
                }
                if m["simulateFirst"] == true && m["_simulatedMs"].as_u64().is_none() {
                    return fail(409, "conflict", "This mission must be simulated before it starts");
                }
                if self.now >= m["_endsBy"].as_u64().unwrap_or(0) {
                    return fail(409, "conflict", "This mission's endsBy has passed");
                }
                if self.authority_on() && !self.mission_take_control(mid) {
                    return fail(409, "conflict", "Someone else holds control of the machine");
                }
                self.mission_set(mid, |m, now| {
                    m["status"] = json!("running");
                    m["startedAt"] = json!(rfc3339(now));
                    m["current"] = m["steps"][0]["id"].clone();
                });
                self.record(
                    "tending.mission.started",
                    "tending",
                    "info",
                    None,
                    &format!("Mission started: {}", m["title"].as_str().unwrap_or("")),
                );
                self.mission_tick();
            }
            "pause" => {
                if status != "running" {
                    return fail(409, "conflict", "Only a running mission can be paused");
                }
                self.mission_pause(mid, "Paused by a person");
            }
            "resume" => {
                if status != "paused" {
                    return fail(409, "conflict", "Only a paused mission can be resumed");
                }
                if self.authority_on() && !self.mission_take_control(mid) {
                    return fail(409, "conflict", "Someone else holds control of the machine");
                }
                self.mission_set(mid, |m, _| {
                    m["status"] = json!("running");
                    if let Some(o) = m.as_object_mut() {
                        o.remove("pausedAt");
                        o.remove("_pausedAt");
                    }
                });
                self.record("tending.mission.resumed", "tending", "info", None, "Mission resumed");
                self.mission_tick();
            }
            "abort" => {
                if !matches!(status, "running" | "paused" | "approved") {
                    return fail(409, "conflict", "This mission has ended");
                }
                self.mission_end(mid, "aborted", Some("Aborted by a person"));
            }
            "skip" => {
                if status != "running" {
                    return fail(409, "conflict", "Only a running mission can skip a step");
                }
                let cur = m["current"].as_str().unwrap_or("").to_string();
                self.step_set(mid, &cur, "skipped");
                self.mission_advance(mid);
                self.mission_tick();
            }
            _ => return fail(404, "not-found", "The control is start, pause, resume, abort or skip"),
        }
        self.mission_reply(mid, clearance)
    }

    fn mission_set(&mut self, mid: &str, f: impl FnOnce(&mut Value, u64)) {
        let now = self.now;
        if let Some(m) = self.st.missions.get_mut(mid) {
            f(m, now);
            self.dirty = true;
        }
    }

    fn step_set(&mut self, mid: &str, step: &str, status: &str) {
        self.mission_set(mid, |m, _| {
            if let Some(s) = m["steps"].as_array_mut().and_then(|a| a.iter_mut().find(|s| s["id"] == step)) {
                s["status"] = json!(status);
            }
        });
    }

    /// The mission takes `autonomy` control under a lease ending at
    /// `endsBy`, if nobody else holds it (13.2 rule 26.4).
    fn mission_take_control(&mut self, mid: &str) -> bool {
        let principal = format!("mission:{mid}");
        let ends = self.st.missions.get(mid).and_then(|m| m["_endsBy"].as_u64()).unwrap_or(self.now);
        if let Some(h) = &self.auth.holder {
            let alive = h.kind == "local" || (self.now >= h.received && self.now < h.until);
            if alive && h.principal.as_deref() != Some(principal.as_str()) {
                return false;
            }
        }
        self.auth.epoch += 1;
        self.auth.holder = Some(Holder {
            kind: "autonomy".to_string(),
            principal: Some(principal),
            caller: Kind::Rule,
            lease: Some(mid.to_string()),
            lease_ms: ends.saturating_sub(self.now),
            received: self.now,
            until: ends,
            since: self.now,
            epoch: self.auth.epoch,
        });
        self.record(
            "system.authority.claimed",
            "system",
            "info",
            None,
            "A mission took control: autonomy, until it must end",
        );
        true
    }

    fn mission_holds(&self, mid: &str) -> bool {
        let principal = format!("mission:{mid}");
        self.auth.holder.as_ref().is_some_and(|h| {
            h.principal.as_deref() == Some(principal.as_str()) && self.now >= h.received && self.now < h.until
        })
    }

    fn mission_release(&mut self, mid: &str) {
        if self.mission_holds(mid) {
            self.auth.holder = None;
            self.auth.epoch += 1;
            self.record("system.authority.released", "system", "info", None, "A mission ended and gave up control");
        }
    }

    fn mission_pause(&mut self, mid: &str, why: &str) {
        self.mission_set(mid, |m, now| {
            m["status"] = json!("paused");
            m["pausedAt"] = json!(rfc3339(now));
            m["_pausedAt"] = json!(now);
        });
        self.mission_release(mid);
        self.record("tending.mission.paused", "tending", "info", None, why);
    }

    /// Stop pauses every running mission (13.2 rule 26.5).
    pub(crate) fn mission_stop(&mut self) {
        let running: Vec<String> =
            self.st.missions.iter().filter(|(_, m)| m["status"] == "running").map(|(k, _)| k.clone()).collect();
        for mid in running {
            self.mission_pause(&mid, "Stop paused the mission");
        }
    }

    fn mission_end(&mut self, mid: &str, status: &str, reason: Option<&str>) {
        self.cancel_step_actions(mid, "The mission ended before the step fired");
        self.mission_set(mid, |m, now| {
            m["status"] = json!(status);
            m["endedAt"] = json!(rfc3339(now));
            if let Some(r) = reason {
                m["reason"] = json!(r);
            }
        });
        self.mission_release(mid);
        if status == "completed" {
            self.record("tending.mission.completed", "tending", "info", None, "Mission completed");
        } else {
            let why = reason.unwrap_or("The mission did not finish");
            self.record("tending.mission.aborted", "tending", "warning", None, why);
            self.raise("system.mission-failed", "warning", None, Some(why));
        }
    }

    /// Moves to the next waiting step in order, or completes.
    fn mission_advance(&mut self, mid: &str) {
        let Some(m) = self.st.missions.get(mid).cloned() else { return };
        // The steps after the current one, in list order (13.2 rule 26.1).
        let steps = m["steps"].as_array().cloned().unwrap_or_default();
        let at = steps.iter().position(|s| s["id"] == m["current"]).unwrap_or(0);
        let next = steps.iter().skip(at + 1).find(|s| s["status"] == "waiting").map(|s| s["id"].clone());
        match next {
            Some(id) => self.mission_set(mid, |m, _| m["current"] = id),
            None => self.mission_end(mid, "completed", None),
        }
    }

    fn step_failed(&mut self, mid: &str, step: &Value, why: &str) {
        let sid = step["id"].as_str().unwrap_or("").to_string();
        self.step_set(mid, &sid, "failed");
        let on = step["onFailure"].as_str().unwrap_or("abort").to_string();
        self.record("tending.mission.step", "tending", "warning", None, &format!("Step {sid} failed: {why}"));
        match on.as_str() {
            "skip" => self.mission_advance(mid),
            "hold" => self.mission_pause(mid, &format!("Step {sid} failed; the mission holds: {why}")),
            "safe-mode" => {
                self.auth
                    .losses
                    .push(json!({"at": rfc3339(self.now), "kind": "mission", "policy": "safe-mode", "mission": mid}));
                self.mission_end(
                    mid,
                    "failed",
                    Some(&format!("Step {sid} failed ({why}); safe mode was asked of the machine")),
                );
            }
            b if b.starts_with("branch:") => {
                let target = b.trim_start_matches("branch:").to_string();
                self.step_set(mid, &target, "waiting");
                self.mission_set(mid, |m, _| m["current"] = json!(target));
            }
            _ => self.mission_end(mid, "failed", Some(&format!("Step {sid} failed: {why}"))),
        }
    }

    /// Carries running missions forward. Runs on every tick and request.
    pub(crate) fn mission_tick(&mut self) {
        let running: Vec<String> =
            self.st.missions.iter().filter(|(_, m)| m["status"] == "running").map(|(k, _)| k.clone()).collect();
        for mid in running {
            // A few steps may complete in one go; bounded so a tick stays short.
            for _ in 0..8 {
                if !self.mission_step(&mid) {
                    break;
                }
            }
        }
    }

    /// One move of a running mission; true if it may move again at once.
    fn mission_step(&mut self, mid: &str) -> bool {
        let Some(m) = self.st.missions.get(mid).cloned() else { return false };
        if m["status"] != "running" {
            return false;
        }
        if self.now >= m["_endsBy"].as_u64().unwrap_or(0) {
            self.mission_end(mid, "failed", Some("It reached endsBy before its last step"));
            return false;
        }
        // Control (13.2 rule 26.4): taken back after a restart; lost to
        // anyone else, the mission pauses.
        if self.authority_on() && !self.mission_holds(mid) {
            let free = self
                .auth
                .holder
                .as_ref()
                .is_none_or(|h| h.kind != "local" && !(self.now >= h.received && self.now < h.until));
            if !(free && self.mission_take_control(mid)) {
                self.mission_pause(mid, "Someone else took control of the machine");
                return false;
            }
        }
        let cur = m["current"].as_str().unwrap_or("").to_string();
        let Some(step) = m["steps"].as_array().and_then(|a| a.iter().find(|s| s["id"] == cur.as_str())).cloned() else {
            self.mission_advance(mid);
            return true;
        };
        match step["status"].as_str().unwrap_or("waiting") {
            "waiting" => {
                let prev_done = |s: &str| {
                    m["steps"].as_array().is_some_and(|a| {
                        a.iter().any(|x| x["id"] == s && matches!(x["status"].as_str(), Some("done" | "skipped")))
                    })
                };
                let due = if let Some(at) = step["at"].as_str().and_then(parse_rfc3339) {
                    self.now >= at
                } else if let Some(after) = step["after"].as_str() {
                    prev_done(after)
                } else if step.get("when").is_some() {
                    self.check_when(&step["when"]) == Some(true)
                } else {
                    true
                };
                if !due {
                    return false;
                }
                if step["preapproved"] == true {
                    return self.preapproved_due(mid, &step);
                }
                self.start_step(mid, &step);
                true
            }
            "due" | "running" | "awaiting-approval" | "armed" => self.watch_step(mid, &step),
            _ => {
                self.mission_advance(mid);
                true
            }
        }
    }

    fn check_when(&self, check: &Value) -> Option<bool> {
        let i = crate::custom::Interlock::from_value(check)?;
        let v = self.properties.iter().find(|(k, _)| i.matches(k)).map(|(_, (v, _, _))| v.clone())?;
        Some(i.holds(&v))
    }

    fn start_step(&mut self, mid: &str, step: &Value) {
        let sid = step["id"].as_str().unwrap_or("").to_string();
        let initiator = json!({"kind": "rule", "id": format!("mission:{mid}")});
        let valid_for = step["validForSec"].as_u64();
        let now = self.now;
        let (action, risk, physical, controlled) = if let Some(op) = step["operation"].as_str() {
            // A request to a machine module: its own checks, as when a person sends it (13.2 rule 26.1).
            let Some((op_id, params)) = self.step_operation(op) else {
                self.step_failed(mid, step, "its operation is not offered");
                return;
            };
            let body = step["body"].clone();
            let risk = match self.step_machine_gate(mid, &op_id, &params, &body, valid_for.map(|v| now + v * 1000)) {
                Ok(r) => r,
                Err((status, code, detail)) => {
                    self.step_failed(mid, step, &format!("{status} {code}: {detail}"));
                    return;
                }
            };
            let physical = crate::machine::physical_op(&op_id) || risk == Risk::Hazardous;
            let action = self.new_action(&op_id, risk.name(), initiator, body.clone());
            self.as_operation(&action, op);
            self.st.requests.insert(action.clone(), op_request(&op_id, &params, &body));
            (action, risk, physical, false)
        } else {
            let Some(cap) = self.capabilities().into_iter().find(|c| c["name"] == step["capability"]) else {
                self.step_failed(mid, step, "its capability no longer exists");
                return;
            };
            let risk = self.effective_risk(&cap);
            let action = self.new_action(
                step["capability"].as_str().unwrap_or(""),
                risk.name(),
                initiator,
                step["arguments"].clone(),
            );
            let controlled = self.authority_on() && self.needs_control(&cap);
            (action, risk, self.cap_physical(&cap) || risk == Risk::Hazardous, controlled)
        };
        let epoch = self.auth.holder.as_ref().map(|h| h.epoch);
        if let Some(a) = self.st.actions.get_mut(&action) {
            a["missionId"] = json!(mid);
            if let Some(p) = step.get("preconditions") {
                a["_preconditions"] = p.clone();
            }
            if physical {
                a["physical"] = json!(true);
            }
            if controlled {
                if let Some(e) = epoch {
                    a["_control"] = json!(e);
                }
            }
            if let Some(v) = valid_for {
                a["_validUntil"] = json!(now + v * 1000);
                a["validUntil"] = json!(rfc3339(now + v * 1000));
            }
        }
        let timeout = step["timeoutSec"].as_u64().map(|t| now + t * 1000);
        self.mission_set(mid, |m, _| {
            if let Some(s) = m["steps"].as_array_mut().and_then(|a| a.iter_mut().find(|s| s["id"] == sid.as_str())) {
                s["actionId"] = json!(action);
                s["_dueAt"] = json!(now);
                if let Some(t) = timeout {
                    s["_timeoutAt"] = json!(t);
                }
                s["status"] = json!("running");
            }
        });
        // A hazardous step waits for its own approval, arming and firing (13.2 rule 26.3).
        if risk == Risk::Hazardous {
            self.set_action(&action, "awaiting-approval", None);
            self.step_set(mid, &sid, "awaiting-approval");
            self.record(
                "tending.mission.step",
                "tending",
                "warning",
                None,
                &format!("Step {sid} is hazardous: it waits for a person"),
            );
            return;
        }
        let step_run = self.run_action(&action, None, Level::Private);
        if let Step::Effect { token, effect } = step_run {
            self.deferred.push((token, effect));
        }
    }

    fn watch_step(&mut self, mid: &str, step: &Value) -> bool {
        let sid = step["id"].as_str().unwrap_or("").to_string();
        let Some(aid) = step["actionId"].as_str() else { return false };
        let status = self
            .st
            .actions
            .get(aid)
            .map_or("failed".to_string(), |a| a["status"].as_str().unwrap_or("failed").to_string());
        match status.as_str() {
            "succeeded" => {
                self.step_set(mid, &sid, "done");
                self.record("tending.mission.step", "tending", "info", None, &format!("Step {sid} done"));
                self.mission_advance(mid);
                true
            }
            "armed" => {
                self.step_set(mid, &sid, "armed");
                false
            }
            "failed" | "refused" | "expired" | "denied" | "cancelled" => {
                let why =
                    self.st.actions.get(aid).and_then(|a| a["error"].as_str()).unwrap_or(status.as_str()).to_string();
                self.step_failed(mid, step, &why);
                true
            }
            _ => {
                if step["_timeoutAt"].as_u64().is_some_and(|t| self.now >= t) {
                    // Not yet sent (a read still out): it ends, and a late
                    // read sends nothing.
                    if status == "approved" {
                        let aid = aid.to_string();
                        self.st.requests.remove(&aid);
                        self.end_step_action(&aid, "failed", "expired", "Its step timed out before it was sent");
                    }
                    self.step_failed(mid, step, "it timed out");
                    return true;
                }
                false
            }
        }
    }

    // ---- requests to machine modules (13.2 rule 26.1) ------------------------

    /// A step's `operation` (`"METHOD /path"`): its operation id and path
    /// parameters, if it is a changing operation of a machine module the
    /// system offers. Lockouts and sign-ins never go in a mission.
    pub(crate) fn step_operation(&self, op: &str) -> Option<(String, Vec<(String, String)>)> {
        let (method, path) = op.split_once(' ')?;
        let segments: Vec<String> = path.split('/').filter(|s| !s.is_empty()).map(crate::api::decode_segment).collect();
        let (id, params, level) = self.index.iter().find_map(|o| {
            if !o.method.eq_ignore_ascii_case(method) || o.path.len() != segments.len() {
                return None;
            }
            let mut params = Vec::new();
            for (template, actual) in o.path.iter().zip(&segments) {
                if let Some(name) = template.strip_prefix('{').and_then(|t| t.strip_suffix('}')) {
                    params.push((name.to_string(), actual.clone()));
                } else if template != actual {
                    return None;
                }
            }
            Some((o.id.clone(), params, o.feature_set.clone()))
        })?;
        let module = crate::machine::module_of(&id)?;
        if NOT_IN_MISSIONS.contains(&module)
            || method.eq_ignore_ascii_case("GET")
            || !crate::api::implemented(&id)
            || !self.offers(&level)
        {
            return None;
        }
        Some((id, params))
    }

    /// The least risk of a machine operation in a mission, raised by the
    /// claimed profiles, and whether it is physical. When the step is due its
    /// risk is worked out again on the machine's state ([`Core::step_machine_gate`]).
    fn step_operation_risk(&self, id: &str) -> (Risk, bool) {
        let base = self.index.iter().find(|o| o.id == id).map_or_else(|| "write".to_string(), |o| o.risk.clone());
        let mut risk = match base.as_str() {
            "read" | "none" => Risk::Read,
            "per-item" => Risk::Write,
            r => Risk::parse(r),
        };
        if self.profiles.hazardous(id) {
            risk = Risk::Hazardous;
        }
        (risk, crate::machine::physical_op(id) || risk == Risk::Hazardous)
    }

    /// The principal a mission acts as: `rule`, `mission:<id>`, the holder
    /// of `autonomy` control while it runs (13.2 rule 26.4).
    pub(crate) fn mission_caller(&self, mid: &str) -> Caller {
        Caller {
            principal: Some(format!("mission:{mid}")),
            kind: Kind::Rule,
            clearance: Level::Private,
            scopes: Vec::new(),
            presence: None,
            local: false,
            qualifications: Vec::new(),
        }
    }

    /// A machine operation's own checks, when its step is due, as the mission
    /// and valid until `valid_until`: lockouts, control, expiry, and its risk
    /// on the machine's state now. Answers the risk, or the refusal.
    fn step_machine_gate(
        &mut self,
        mid: &str,
        op_id: &str,
        params: &[(String, String)],
        body: &Value,
        valid_until: Option<u64>,
    ) -> Result<Risk, (u16, String, String)> {
        let req = Request {
            method: String::new(),
            path: String::new(),
            query: Vec::new(),
            body: body.to_string().into_bytes(),
            caller: self.mission_caller(mid),
            idempotency_key: None,
            valid_until: None,
            not_before: None,
        };
        let saved = self.req_valid_until;
        self.req_valid_until = valid_until;
        let gate = self.machine_gate(op_id, params, body, &req);
        self.req_valid_until = saved;
        match gate {
            Ok(None) => Ok(Risk::Read),
            Ok(Some((risk, _))) => Ok(if self.profiles.hazardous(op_id) { Risk::Hazardous } else { risk }),
            Err(Step::Done(r)) => {
                let p = r.json();
                Err((
                    r.status,
                    p["code"].as_str().unwrap_or("conflict").to_string(),
                    p["detail"].as_str().unwrap_or("").to_string(),
                ))
            }
            Err(_) => {
                Err((500, "internal-error".to_string(), "The machine operation could not be checked".to_string()))
            }
        }
    }

    // ---- pre-approved hazardous steps (13.2 rule 26.9) ----------------------

    /// Exactly what the system sends for a step (as an armed Action shows it).
    fn step_would_send(&self, step: &Value) -> Value {
        if let Some(op) = step["operation"].as_str() {
            return json!({"operation": op, "body": step["body"]});
        }
        let name = step["capability"].as_str().unwrap_or("");
        match self.customs.get(name) {
            Some(def) => crate::custom::render(&def["native"], &step["arguments"]),
            None => json!({"capability": name, "arguments": step["arguments"]}),
        }
    }

    /// What a step Action's digest covers besides the Action itself
    /// (`common.schema.json#/$defs/digestInput`, `step`).
    fn step_input(&self, mid: &str, step: &Value) -> Value {
        json!({"mission": mid, "id": step["id"], "at": step["at"], "validForSec": step["validForSec"],
            "preconditions": step.get("preconditions").cloned().unwrap_or(json!([])),
            "wouldSend": self.step_would_send(step), "expected": step.get("expected").cloned().unwrap_or(Value::Null)})
    }

    /// After a simulation: each pre-approved step gets its step Action, and
    /// one whose `wouldSend` or `expected` changed gets a new one, its old
    /// Action and approvals cancelled (13.2 rules 26.9.2 and 26.9.3).
    fn preapproved_simulated(&mut self, mid: &str) {
        let Some(m) = self.st.missions.get(mid).cloned() else { return };
        if !matches!(m["status"].as_str(), Some("approved" | "running" | "paused")) {
            return;
        }
        let author = m["_author"].clone();
        for step in m["steps"].as_array().cloned().unwrap_or_default() {
            if step["preapproved"] != true {
                continue;
            }
            let sid = step["id"].as_str().unwrap_or("").to_string();
            let input = self.step_input(mid, &step);
            let old = step["actionId"].as_str().and_then(|a| self.st.actions.get(a).cloned());
            match &old {
                Some(a) if a["_stepInput"] == input => continue,
                Some(a) if !matches!(a["status"].as_str(), Some("awaiting-approval" | "approved")) => continue,
                Some(a) => {
                    let old_id = a["id"].as_str().unwrap_or("").to_string();
                    self.st.requests.remove(&old_id);
                    self.set_action(
                        &old_id,
                        "cancelled",
                        Some("A new simulation changed the step: its approvals lapsed"),
                    );
                    self.record(
                        "tending.mission.step",
                        "tending",
                        "warning",
                        None,
                        &format!("Step {sid} changed in a new simulation: it needs two approvals again"),
                    );
                }
                None => {}
            }
            let Some(aid) = self.new_step_action(mid, &step, &author, &input) else { continue };
            self.mission_set(mid, |m, _| {
                if let Some(s) = m["steps"].as_array_mut().and_then(|a| a.iter_mut().find(|s| s["id"] == sid.as_str()))
                {
                    s["actionId"] = json!(aid);
                    s["wouldSend"] = input["wouldSend"].clone();
                }
            });
        }
    }

    /// The step Action of a pre-approved step: `awaiting-approval`, its
    /// initiator the person who uploaded the mission, its digest covering
    /// the step, waiting at most until its window closes.
    fn new_step_action(&mut self, mid: &str, step: &Value, author: &Value, input: &Value) -> Option<String> {
        let initiator = json!({"kind": "human", "id": author});
        let aid = if let Some(op) = step["operation"].as_str() {
            let (op_id, params) = self.step_operation(op)?;
            let aid = self.new_action(&op_id, "hazardous", initiator, step["body"].clone());
            self.as_operation(&aid, op);
            self.st.requests.insert(aid.clone(), op_request(&op_id, &params, &step["body"]));
            aid
        } else {
            self.new_action(
                step["capability"].as_str().unwrap_or(""),
                "hazardous",
                initiator,
                step["arguments"].clone(),
            )
        };
        let end = Self::window_end(step);
        if let Some(a) = self.st.actions.get_mut(&aid) {
            if let Some(o) = a.as_object_mut() {
                o.remove("validUntil");
                o.remove("_validUntil");
            }
            a["missionId"] = json!(mid);
            a["step"] = step["id"].clone();
            a["wouldSend"] = input["wouldSend"].clone();
            a["expected"] = input["expected"].clone();
            a["physical"] = json!(true);
            a["_preapproved"] = json!(true);
            a["_stepInput"] = input.clone();
            a["_expiresMs"] = json!(end);
            a["expiresAt"] = json!(rfc3339(end));
            if let Some(p) = step.get("preconditions") {
                a["_preconditions"] = p.clone();
            }
        }
        self.set_action(&aid, "awaiting-approval", None);
        Some(aid)
    }

    /// The end of a pre-approved step's window: `at` plus `validForSec`.
    fn window_end(step: &Value) -> u64 {
        let at = step["at"].as_str().and_then(parse_rfc3339).unwrap_or(0);
        at + step["validForSec"].as_u64().unwrap_or(0) * 1000
    }

    /// The approval of a step Action (13.2 rule 26.9.4): two different
    /// people, each with proof of presence by passkey or CIBA and the
    /// target's qualifications. The second leaves it `approved`, not armed.
    pub(crate) fn approve_step(&mut self, id: &str, action: &Value, body: &Value, req: &Request) -> Step {
        if !matches!(body.pointer("/presence/method").and_then(Value::as_str), None | Some("webauthn" | "ciba")) {
            return fail(
                403,
                "presence-invalid",
                "A pre-approved step is approved with a passkey (webauthn) or CIBA, by the person",
            );
        }
        let cap = self.cap_of(action);
        if let Some(cap) = &cap {
            if let Err(step) = Self::qualified(cap, &req.caller) {
                return step;
            }
        }
        let needed = cap.and_then(|c| c["approvalsRequired"].as_u64()).unwrap_or(2).max(2);
        let by = req.caller.principal.clone().unwrap_or_default();
        let mut approvals: Vec<Value> = action["approvals"].as_array().cloned().unwrap_or_default();
        if approvals.iter().any(|x| x["by"] == by.as_str()) {
            return fail(403, "capability-not-allowed", "The two approvals must come from two different people");
        }
        approvals.push(json!({"by": by, "at": rfc3339(self.now)}));
        let enough = approvals.len() as u64 >= needed;
        if let Some(a) = self.st.actions.get_mut(id) {
            a["approvals"] = json!(approvals);
            if !enough {
                if let Some(m) = a.as_object_mut() {
                    m.remove("decision");
                }
            }
        }
        let step = action["step"].as_str().unwrap_or("").to_string();
        if !enough {
            self.dirty = true;
            self.record("tending.mission.step", "tending", "info", None, &format!("Step {step}: one of two approvals"));
            return self.reply_action_at(id, req.caller.clearance, 202);
        }
        self.set_action(id, "approved", None);
        self.record(
            "tending.mission.step",
            "tending",
            "warning",
            None,
            &format!("Step {step} is pre-approved by two people; it fires at its time"),
        );
        self.reply_action_at(id, req.caller.clearance, 200)
    }

    /// A pre-approved step that is due (13.2 rule 26.9.5): it fires now, with
    /// nobody asked, or waits for its approvals, or fails and follows its
    /// `onFailure`. True if the mission may move on at once.
    fn preapproved_due(&mut self, mid: &str, step: &Value) -> bool {
        let sid = step["id"].as_str().unwrap_or("").to_string();
        let aid = step["actionId"].as_str().map(ToString::to_string);
        let action = aid.as_ref().and_then(|a| self.st.actions.get(a).cloned());
        let status = action.as_ref().and_then(|a| a["status"].as_str()).unwrap_or("").to_string();
        let digest = action.as_ref().and_then(|a| a["digest"].as_str()).unwrap_or("").to_string();
        let end = Self::window_end(step);
        if self.now >= end {
            if let (Some(a), true) = (&aid, matches!(status.as_str(), "awaiting-approval" | "approved")) {
                self.st.requests.remove(a);
                self.end_step_action(a, "expired", "expired", "Its window closed before it could fire");
            }
            self.recorder_autofreeze("pre-approved step did not fire");
            self.record(
                "tending.mission.step",
                "tending",
                "warning",
                None,
                &format!("Pre-approved step {sid} did not fire: its window closed (digest {digest})"),
            );
            self.step_failed(mid, step, "409 expired: its window closed before it could fire");
            return true;
        }
        match status.as_str() {
            // Waits for its simulation and its two approvals while the window is open.
            "" | "awaiting-approval" => return false,
            // It fires once: a step reached again after it fired, its read
            // still out, ends its Action and fires nothing.
            "approved" if action.as_ref().is_some_and(|a| a["_fired"] == true) => {
                let a = aid.unwrap_or_default();
                self.st.requests.remove(&a);
                self.end_step_action(&a, "failed", "conflict", "It fired once already");
                self.record(
                    "tending.mission.step",
                    "tending",
                    "warning",
                    None,
                    &format!("Pre-approved step {sid} did not fire again: it fires once (digest {digest})"),
                );
                self.step_failed(mid, step, "409 conflict: it fired once already");
                return true;
            }
            "approved" => {}
            other => {
                let why = format!("409 conflict: its step Action is {other}");
                self.record(
                    "tending.mission.step",
                    "tending",
                    "warning",
                    None,
                    &format!("Pre-approved step {sid} did not fire: {why}"),
                );
                self.step_failed(mid, step, &why);
                return true;
            }
        }
        let aid = aid.unwrap_or_default();
        // Checked at its time: the moment is recorded and the black box keeps it.
        let at = rfc3339(self.now);
        if let Some(a) = self.st.actions.get_mut(&aid) {
            Self::stage(a, "accepted", &at);
        }
        self.recorder_autofreeze("pre-approved step due");
        let mut refusal: Option<(String, String)> =
            action.as_ref().and_then(|a| self.preapproved_refusal(a)).map(|(c, w)| (c.to_string(), w));
        if let (None, Some(op)) = (&refusal, step["operation"].as_str()) {
            match self.step_operation(op) {
                None => refusal = Some(("not-found".to_string(), "Its operation is not offered".to_string())),
                Some((op_id, params)) => {
                    if let Err((_, code, detail)) =
                        self.step_machine_gate(mid, &op_id, &params, &step["body"], Some(end))
                    {
                        refusal = Some((code, detail));
                    }
                }
            }
        }
        if let Some((code, why)) = refusal {
            self.st.requests.remove(&aid);
            self.end_step_action(&aid, "failed", &code, &why);
            self.record(
                "tending.mission.step",
                "tending",
                "warning",
                None,
                &format!("Pre-approved step {sid} did not fire: 409 {code} (digest {digest})"),
            );
            self.step_failed(mid, step, &format!("409 {code}: {why}"));
            return true;
        }
        let controlled = self.authority_on()
            && self.cap_of(action.as_ref().unwrap_or(&Value::Null)).is_some_and(|c| self.needs_control(&c));
        let epoch = self.auth.holder.as_ref().map(|h| h.epoch);
        let timeout = step["timeoutSec"].as_u64().map(|t| self.now + t * 1000);
        let now = self.now;
        if let Some(a) = self.st.actions.get_mut(&aid) {
            a["_fired"] = json!(true);
            a["_validUntil"] = json!(end);
            a["validUntil"] = json!(rfc3339(end));
            if let (true, Some(e)) = (controlled, epoch) {
                a["_control"] = json!(e);
            }
        }
        self.mission_set(mid, |m, _| {
            if let Some(s) = m["steps"].as_array_mut().and_then(|a| a.iter_mut().find(|s| s["id"] == sid.as_str())) {
                s["_dueAt"] = json!(now);
                if let Some(t) = timeout {
                    s["_timeoutAt"] = json!(t);
                }
                s["status"] = json!("running");
            }
        });
        self.record(
            "tending.mission.step",
            "tending",
            "warning",
            None,
            &format!("Pre-approved step {sid} fires at its time (digest {digest})"),
        );
        if let Step::Effect { token, effect } = self.run_action(&aid, None, Level::Private) {
            self.deferred.push((token, effect));
        }
        true
    }

    /// Why a pre-approved step Action may not fire now, if it may not:
    /// checked when it is due and again just before it is sent, once its
    /// reads are in (13.2 rule 26.9.5). A lockout, a stop of the machine, a
    /// cut of the whole brain, or a change of what it would send since it
    /// was approved (its content is what the two people approved, never
    /// what it became).
    pub(crate) fn preapproved_refusal(&self, action: &Value) -> Option<(&'static str, String)> {
        if self.locked_out() {
            return Some(("locked-out", "A lockout is in place: nothing physical runs".to_string()));
        }
        if self.safety_view()["stopped"] == true {
            return Some((
                "autonomy-stopped",
                "The machine is stopped by its safety system or a stop request".to_string(),
            ));
        }
        if self.brain_on() && self.st.brain.cuts.full() {
            return Some(("autonomy-stopped", "A cut of the brain is in force".to_string()));
        }
        let mid = action["missionId"].as_str().unwrap_or("");
        let step = self
            .st
            .missions
            .get(mid)
            .and_then(|m| m["steps"].as_array()?.iter().find(|s| s["id"] == action["step"]).cloned());
        if step.is_none_or(|s| self.step_input(mid, &s) != action["_stepInput"]) {
            return Some(("conflict", "What it would send changed after it was approved".to_string()));
        }
        None
    }

    /// Ends a step Action that did not fire, with the problem code in its
    /// `failed` stage (6.3 rule 8).
    fn end_step_action(&mut self, id: &str, status: &str, code: &str, why: &str) {
        self.set_action(id, status, Some(why));
        self.stage_code(id, code);
    }

    /// Cancels the step Actions of a mission that have not fired (13.2 rule 26.9.5).
    fn cancel_step_actions(&mut self, mid: &str, why: &str) {
        let Some(m) = self.st.missions.get(mid) else { return };
        let ids: Vec<String> = m["steps"]
            .as_array()
            .into_iter()
            .flatten()
            .filter(|s| s["preapproved"] == true)
            .filter_map(|s| s["actionId"].as_str().map(ToString::to_string))
            .filter(|a| {
                self.st
                    .actions
                    .get(a)
                    .is_some_and(|x| matches!(x["status"].as_str(), Some("awaiting-approval" | "approved")))
            })
            .collect();
        for id in ids {
            self.st.requests.remove(&id);
            self.set_action(&id, "cancelled", Some(why));
        }
    }
}

/// The stored request of a machine operation a mission step carries out.
fn op_request(op_id: &str, params: &[(String, String)], body: &Value) -> Value {
    json!({"id": op_id, "params": params.iter().map(|(k, v)| json!([k, v])).collect::<Vec<_>>(), "body": body.to_string()})
}
