//! Modules for machines (API Standard 13.2 rule 27; Part 6, Section 9.6):
//! `motion`, `zones`, `maps`, `tools`, `power`, `redundancy`, `recorder`,
//! `operator`, `permits` and `environment`.
//!
//! One mechanism serves all ten. The machine reports each module's state
//! ([`Core::machine_state`]); reads answer it; changes are gated, then handed
//! to the host as [`Effect::Machine`]. The Core adds the rules that are not
//! data: lockouts refuse every physical request, loosening a zone or raising
//! a limit is destructive, moving needs control and an expiring command,
//! and the black box freezes itself after a critical alert or a stop.
use crate::api::fail;
use crate::core_impl::{Cont, Core, Effect, Request, Step};
use crate::gate::Risk;
use crate::time::rfc3339;
use crate::vocab::Level;
use alloc::{format, string::String, string::ToString, vec::Vec};
use serde_json::{json, Value};

/// The machine modules, by operation: (operationId, module).
pub const OPS: &[(&str, &str)] = &[
    ("getMotion", "motion"),
    ("postMotionGoal", "motion"),
    ("postMotionHold", "motion"),
    ("postMotionHome", "motion"),
    ("postMotionJog", "motion"),
    ("putMotionLimits", "motion"),
    ("getZones", "zones"),
    ("putZonesId", "zones"),
    ("deleteZonesId", "zones"),
    ("getMaps", "maps"),
    ("putMapsId", "maps"),
    ("postMapsIdActivate", "maps"),
    ("postLocalizationReset", "maps"),
    ("getTools", "tools"),
    ("postToolsIdOp", "tools"),
    ("getPower", "power"),
    ("putPowerMode", "power"),
    ("postPowerLoadsIdOp", "power"),
    ("postPowerDock", "power"),
    ("getRedundancy", "redundancy"),
    ("postRedundancyUnitOp", "redundancy"),
    ("getRecorder", "recorder"),
    ("postRecorderFreeze", "recorder"),
    ("getRecorderExport", "recorder"),
    ("getOperator", "operator"),
    ("postOperatorSignIn", "operator"),
    ("postOperatorSignOut", "operator"),
    ("getPermits", "permits"),
    ("postPermits", "permits"),
    ("deletePermitsId", "permits"),
    ("getEnvironment", "environment"),
];

/// The module an operation belongs to, if it is a machine operation.
pub fn module_of(id: &str) -> Option<&'static str> {
    OPS.iter().find(|(o, _)| *o == id).map(|(_, m)| *m)
}

/// Operations that change the machine's motion, tools, power or units.
pub(crate) fn physical_op(id: &str) -> bool {
    matches!(
        id,
        "postMotionGoal"
            | "postMotionHome"
            | "postMotionJog"
            | "putMotionLimits"
            | "postMapsIdActivate"
            | "postLocalizationReset"
            | "postToolsIdOp"
            | "putPowerMode"
            | "postPowerLoadsIdOp"
            | "postPowerDock"
            | "postRedundancyUnitOp"
            | "deletePermitsId"
    )
}

/// Operations that move the machine: control and an expiring command.
fn moves(id: &str) -> bool {
    matches!(id, "postMotionGoal" | "postMotionHome" | "postMotionJog" | "postPowerDock")
}

impl Core {
    /// The machine reports a module's state (its `GET` message's data, in
    /// part or whole). Only the machine says what it is.
    pub fn machine_state(&mut self, module: &str, state: &Value, now: u64) {
        self.now = now;
        if !self.machine[module].is_object() {
            self.machine[module] = json!({});
        }
        if let Some(m) = state.as_object() {
            for (k, v) in m {
                self.machine[module][k] = v.clone();
            }
        }
        self.dirty = true;
    }

    fn mstate(&self, module: &str) -> Value {
        self.machine.get(module).cloned().unwrap_or_else(|| json!({}))
    }

    /// True while any lockout is in place (13.2 rule 27.9).
    pub(crate) fn locked_out(&self) -> bool {
        self.st.permits.values().any(|p| p["kind"] == "lockout")
            || self
                .machine
                .pointer("/permits/permits")
                .and_then(Value::as_array)
                .is_some_and(|a| a.iter().any(|p| p["kind"] == "physical" || p["kind"] == "lockout"))
    }

    /// `409 locked-out` for a physical request while a lockout is in place.
    pub(crate) fn lockout_refusal(&self, physical: bool) -> Result<(), Step> {
        if physical && self.locked_out() {
            return Err(fail(
                409,
                "locked-out",
                "A lockout is in place: nothing physical runs until the person who placed it removes it",
            ));
        }
        Ok(())
    }

    /// The `GET` view of a module.
    pub(crate) fn machine_view(&self, module: &str) -> Value {
        let mut v = self.mstate(module);
        match module {
            "motion" if v.get("state").is_none() => v["state"] = json!("idle"),
            "zones" => {
                if v.get("breached").is_none() {
                    v["breached"] = json!(false);
                }
                let mut zones: Vec<Value> = v["zones"].as_array().cloned().unwrap_or_default();
                for z in self.st.zones.values() {
                    if !zones.iter().any(|x| x["id"] == z["id"]) {
                        zones.push(z.clone());
                    }
                }
                v["zones"] = json!(zones);
            }
            "maps" if v.get("localization").is_none() => v["localization"] = json!({"state": "good"}),
            "power" if v.get("mode").is_none() => v["mode"] = json!("balanced"),
            "redundancy" if v.get("degraded").is_none() => v["degraded"] = json!(false),
            "recorder" if v.get("recording").is_none() => v["recording"] = json!(false),
            "operator" if v.get("present").is_none() => v["present"] = json!(false),
            "permits" => {
                let mut list: Vec<Value> = self.st.permits.values().cloned().collect();
                list.extend(v["permits"].as_array().cloned().unwrap_or_default());
                v["permits"] = json!(list);
                v["lockedOut"] = json!(self.locked_out());
            }
            _ => {}
        }
        v
    }

    fn zone_of(&self, id: &str) -> Option<Value> {
        self.st.zones.get(id).cloned().or_else(|| {
            self.machine
                .pointer("/zones/zones")
                .and_then(Value::as_array)
                .and_then(|a| a.iter().find(|z| z["id"] == id).cloned())
        })
    }

    /// The gate's view of a machine operation (13.2 rule 27): refused, free,
    /// or a risk and whether it is physical. Checked before anyone is asked.
    pub(crate) fn machine_gate(
        &mut self,
        id: &str,
        params: &[(String, String)],
        body: &Value,
        req: &Request,
    ) -> Result<Option<(Risk, bool)>, Step> {
        let p = |n: &str| params.iter().find(|(k, _)| k == n).map_or("", |(_, v)| v.as_str()).to_string();
        let physical = physical_op(id);
        // Removing a lockout is the one physical request a lockout allows.
        if id != "deletePermitsId" {
            self.lockout_refusal(physical)?;
        }
        // A sign-in is a person at the controls: only on the local interface (13.2 rule 27.8).
        if id == "postOperatorSignIn" && !req.caller.local {
            return Err(fail(403, "capability-not-allowed", "Sign in at the machine itself"));
        }
        if moves(id) {
            if self.authority_on() {
                self.control_for(&req.caller).map_err(|(s, c, d)| fail(s, c, &d))?;
            }
            if self.authority_on() || self.req_valid_until.is_some() {
                self.control_timing(false)?;
            }
            if id == "postMotionJog" && self.req_valid_until.is_none_or(|u| u > self.now + 1000) {
                return Err(fail(400, "invalid-request", "A jog is valid for at most 1 second (Heart-Valid-Until)"));
            }
        }
        let risk = match id {
            "putMotionLimits" => {
                let cur = self.mstate("motion")["limits"].clone();
                let raise = body.as_object().is_some_and(|m| {
                    m.iter().any(|(k, v)| match (v.as_f64(), cur[k].as_f64()) {
                        (Some(new), Some(old)) => new > old,
                        (Some(_), None) => true,
                        _ => false,
                    })
                });
                if raise {
                    Risk::Destructive
                } else {
                    Risk::Write
                }
            }
            "putZonesId" => {
                let zid = p("id");
                if body["id"].as_str().is_some_and(|b| b != zid) {
                    return Err(fail(400, "invalid-request", "The zone's id must equal the one in the path"));
                }
                if !matches!(body["kind"].as_str(), Some("no-go" | "speed" | "cell" | "people"))
                    || !body["shape"].is_object()
                {
                    return Err(fail(
                        400,
                        "invalid-request",
                        "A zone is {\"kind\": no-go, speed, cell or people, \"shape\", \"maxSpeed\"?, \"active\"?}",
                    ));
                }
                match self.zone_of(&zid) {
                    Some(z) if z["source"] == "machine" => {
                        return Err(fail(409, "conflict", "The machine keeps this zone itself"))
                    }
                    None => Risk::Write,
                    Some(z) => {
                        let loosens = z["kind"] != body["kind"]
                            || z["shape"] != body["shape"]
                            || body["active"] == false
                            || match (body["maxSpeed"].as_f64(), z["maxSpeed"].as_f64()) {
                                (Some(new), Some(old)) => new > old,
                                (None, Some(_)) => true,
                                _ => false,
                            };
                        if loosens {
                            Risk::Destructive
                        } else {
                            Risk::Write
                        }
                    }
                }
            }
            "deleteZonesId" => {
                if self.zone_of(&p("id")).is_some_and(|z| z["source"] == "machine") {
                    return Err(fail(409, "conflict", "The machine keeps this zone itself"));
                }
                Risk::Destructive
            }
            "postMapsIdActivate" => {
                let still =
                    matches!(self.mstate("motion")["state"].as_str(), None | Some("idle" | "holding" | "stopped"));
                if still {
                    Risk::Write
                } else {
                    Risk::Hazardous
                }
            }
            "postToolsIdOp" => {
                let op = p("op");
                if !matches!(op.as_str(), "attach" | "detach" | "enable" | "disable" | "check") {
                    return Err(fail(
                        404,
                        "not-found",
                        "The tool operation is attach, detach, enable, disable or check",
                    ));
                }
                let loaded = self.mstate("tools")["tools"]
                    .as_array()
                    .is_some_and(|a| a.iter().any(|t| t["id"] == p("id").as_str() && t["loaded"] == true));
                if op == "detach" && loaded {
                    Risk::Hazardous
                } else {
                    Risk::Write
                }
            }
            "postPowerLoadsIdOp" => {
                if !matches!(p("op").as_str(), "shed" | "restore") {
                    return Err(fail(404, "not-found", "The load operation is shed or restore"));
                }
                Risk::Write
            }
            "putPowerMode" => {
                if !matches!(body["mode"].as_str(), Some("performance" | "balanced" | "eco" | "survival")) {
                    return Err(fail(400, "invalid-request", "mode is performance, balanced, eco or survival"));
                }
                Risk::Write
            }
            "postRedundancyUnitOp" => {
                if !matches!(p("op").as_str(), "switch-to" | "isolate" | "restore") {
                    return Err(fail(404, "not-found", "The unit operation is switch-to, isolate or restore"));
                }
                Risk::Destructive
            }
            "deletePermitsId" => {
                let pid = p("id");
                match self.st.permits.get(&pid) {
                    None if self
                        .machine
                        .pointer("/permits/permits")
                        .and_then(Value::as_array)
                        .is_some_and(|a| a.iter().any(|x| x["id"] == pid.as_str())) =>
                    {
                        return Err(fail(
                            409,
                            "conflict",
                            "A lock on the machine itself is never removed through HEART",
                        ));
                    }
                    None => return Err(fail(404, "not-found", "No such permit")),
                    Some(x) if x["placedBy"].as_str() != req.caller.principal.as_deref() => {
                        return Err(fail(
                            403,
                            "capability-not-allowed",
                            "Only the person who placed a lockout may remove it",
                        ));
                    }
                    Some(_) => Risk::Hazardous,
                }
            }
            _ => match self.index.iter().find(|o| o.id == id).map(|o| o.risk.clone()) {
                Some(r) if r == "read" || r == "none" => return Ok(None),
                Some(r) if r == "per-item" => Risk::Write,
                Some(r) => Risk::parse(&r),
                None => Risk::Write,
            },
        };
        Ok(Some((risk, physical || risk == Risk::Hazardous)))
    }

    /// Serves a machine operation once it may run.
    pub(crate) fn machine_op(&mut self, id: &str, params: &[(String, String)], body: &Value, req: &Request) -> Step {
        let Some(module) = module_of(id) else { return fail(404, "not-found", "No such operation") };
        let clearance = req.caller.clearance;
        if id.starts_with("get") && id != "getRecorderExport" {
            let msg = self.envelope(&format!("heart.{module}"), self.machine_view(module));
            return self.reply(&msg, clearance);
        }
        // Checked again just before it is sent: a lockout may have come meanwhile.
        if let Err(step) = self.lockout_refusal(physical_op(id) && id != "deletePermitsId") {
            if let Some(a) = self.current_action.clone() {
                self.set_action(&a, "failed", Some("locked out"));
            }
            return step;
        }
        let p = |n: &str| params.iter().find(|(k, _)| k == n).map_or("", |(_, v)| v.as_str()).to_string();
        match id {
            "postPermits" => {
                if !matches!(body["kind"].as_str(), None | Some("lockout" | "tagout")) {
                    return fail(400, "invalid-request", "kind is lockout or tagout");
                }
                let pid = body["id"].as_str().map_or_else(|| self.uuid(), ToString::to_string);
                let permit = json!({"id": pid, "kind": body["kind"].as_str().unwrap_or("lockout"), "placedBy": req.caller.principal,
                    "at": rfc3339(self.now), "reason": body["reason"].as_str().map(|r| r.chars().take(500).collect::<String>())});
                self.st.permits.insert(pid, permit);
                self.record("system.permit.placed", "system", "warning", None, "A lockout or tag was placed");
                self.dirty = true;
                let msg = self.envelope("heart.permits", self.machine_view("permits"));
                return self.reply(&msg, clearance);
            }
            "deletePermitsId" => {
                self.st.permits.remove(&p("id"));
                self.record(
                    "system.permit.removed",
                    "system",
                    "warning",
                    None,
                    "A lockout or tag was removed by the person who placed it",
                );
                self.dirty = true;
                let msg = self.envelope("heart.permits", self.machine_view("permits"));
                return self.reply(&msg, clearance);
            }
            "putZonesId" => {
                let mut z = body.clone();
                z["id"] = json!(p("id"));
                z["source"] = json!("owner");
                self.st.zones.insert(p("id"), z);
                self.record("system.zone.changed", "system", "info", None, "A zone was added or changed");
            }
            "deleteZonesId" => {
                self.st.zones.remove(&p("id"));
                self.record("system.zone.changed", "system", "warning", None, "A zone was removed");
            }
            _ => {}
        }
        let request = json!({"params": params.iter().map(|(k, v)| (k.clone(), json!(v))).collect::<serde_json::Map<String, Value>>(), "body": body});
        let token =
            self.token(Cont::Machine { module: module.to_string(), clearance, action: self.current_action.clone() });
        Step::Effect { token, effect: Effect::Machine { operation: id.to_string(), request } }
    }

    /// The machine's answer: `{"state": {...}}` updates the module; the
    /// answer is the module's view.
    pub(crate) fn machine_done(
        &mut self,
        module: &str,
        result: Result<Value, String>,
        clearance: Level,
        action: Option<&str>,
    ) -> Step {
        // The Action that carried the request ends with the controller's answer (6.3 rule 8).
        if let Some(a) = action {
            match &result {
                Ok(v) if v["ok"] != false => {
                    if let Some(x) = self.st.actions.get_mut(a) {
                        x["result"] = v.get("state").cloned().unwrap_or_else(|| v.clone());
                    }
                    self.set_action(a, "succeeded", None);
                }
                Ok(v) => {
                    let why = v["controller"].as_str().unwrap_or("The controller refused it").to_string();
                    self.set_action(a, "failed", Some(&why));
                }
                Err(e) => self.set_action(a, "failed", Some(e)),
            }
        }
        match result {
            Ok(v) => {
                if let Some(s) = v.get("state") {
                    let s = s.clone();
                    self.machine_state(module, &s, self.now);
                }
                if module == "recorder" && v["frozen"] == true {
                    self.record("system.recorder.frozen", "system", "warning", None, "The black box was frozen");
                }
                if let Some(data) = v.get("export") {
                    return crate::api::json_reply(200, &json!({"export": data}));
                }
                let msg = self.envelope(&format!("heart.{module}"), self.machine_view(module));
                self.reply(&msg, clearance)
            }
            Err(e) => fail(502, "native-failed", &format!("The machine did not do it: {e}")),
        }
    }

    /// The black box freezes itself after a critical alert or a stop request
    /// (13.2 rule 27.7).
    pub(crate) fn recorder_autofreeze(&mut self, reason: &str) {
        if !self.offers("module-recorder") {
            return;
        }
        let token =
            self.token(Cont::Machine { module: "recorder".to_string(), clearance: Level::Internal, action: None });
        self.deferred.push((
            token,
            Effect::Machine {
                operation: "postRecorderFreeze".to_string(),
                request: json!({"params": {}, "body": {"reason": reason, "automatic": true}}),
            },
        ));
    }
}
