//! The HEART API, routed by the API Index itself.
use crate::core_impl::{adoption, strip_internal, text, Cont, Core, Request, Response, Step};
use crate::custom;
use crate::gate::{Decision, Risk};
use crate::presence::public_method;
use crate::schema;
use crate::time::rfc3339;
use crate::vocab::{severity_rank, Kind, Level};
use crate::{Caller, Effect, API_INDEX};
use alloc::{
    format,
    string::{String, ToString},
    vec,
    vec::Vec,
};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};

const CLOUDEVENT: &str = "application/cloudevents+json";
const JSON: &str = "application/json";
/// The one `detail` of HC 16.15.2(5), whatever the reason (cut, lapse, Stop).
const AI_STOPPED: &str = "AI requests that change anything are refused now";

/// Operations this Core implements. Anything else in the index returns 501.
pub(crate) fn implemented(id: &str) -> bool {
    matches!(
        id,
        "discoverCard"
            | "getCard"
            | "getPulse"
            | "getRhythm"
            | "listArrhythmias"
            | "getArrhythmia"
            | "postArrhythmias"
            | "patchArrhythmia"
            | "patchSubscriptionsId"
            | "getLifecycle"
            | "getBrain"
            | "getAuthority"
            | "getSafety"
            | "getMotion"
            | "postMotionGoal"
            | "postMotionHold"
            | "postMotionHome"
            | "postMotionJog"
            | "putMotionLimits"
            | "getZones"
            | "putZonesId"
            | "deleteZonesId"
            | "getMaps"
            | "putMapsId"
            | "postMapsIdActivate"
            | "postLocalizationReset"
            | "getTools"
            | "postToolsIdOp"
            | "getPower"
            | "putPowerMode"
            | "postPowerLoadsIdOp"
            | "postPowerDock"
            | "getRedundancy"
            | "postRedundancyUnitOp"
            | "getRecorder"
            | "postRecorderFreeze"
            | "getRecorderExport"
            | "getOperator"
            | "postOperatorSignIn"
            | "postOperatorSignOut"
            | "getPermits"
            | "postPermits"
            | "deletePermitsId"
            | "getEnvironment"
            | "listMissions"
            | "postMissions"
            | "getMission"
            | "simulateMission"
            | "controlMission"
            | "deleteMission"
            | "postSafetyStop"
            | "postSafetyRelease"
            | "executeAction"
            | "postAuthorityClaim"
            | "postAuthorityRenew"
            | "postAuthorityHandover"
            | "postAuthorityRelease"
            | "postAuthorityReclaim"
            | "postBrainSignal"
            | "postBrainLift"
            | "putBrainOffline"
            | "postLifecycleOperation"
            | "getCapabilities"
            | "getCapabilitiesName"
            | "invokeCapability"
            | "listActions"
            | "getAction"
            | "decideAction"
            | "ask"
            | "receiveMessage"
            | "listSubscriptions"
            | "createSubscription"
            | "getSubscriptionsId"
            | "deleteSubscription"
            | "listReceipts"
            | "getEvolution"
            | "getTendingAutonomy"
            | "putTendingAutonomy"
            | "postTendingStop"
            | "getTendingRules"
            | "putTendingRulesId"
            | "deleteTendingRulesId"
            | "postTendingProposals"
            | "getTendingTrialsId"
            | "getProperties"
            | "getPropertiesName"
            | "putPropertiesName"
            | "getCustom"
            | "getCustomName"
            | "putCustomName"
            | "deleteCustomName"
            | "postCustomNamePreview"
            | "serve"
            | "getCore"
            | "getCoreIndex"
            | "getPresenceMethods"
            | "postPresenceMethods"
            | "deletePresenceMethodsId"
            | "getComponents"
            | "getComponentsId"
            | "getDependencies"
            | "getConfig"
            | "patchConfig"
            | "postConfigValidate"
            | "getConfigHistory"
            | "postConfigRollback"
            | "getMetrics"
            | "getMetricsName"
            | "getLogs"
            | "getDiagnostics"
            | "postDiagnosticsBundle"
            | "postDiagnosticsTest"
            | "getSoftware"
            | "getSoftwareSbom"
            | "getSoftwareUpdates"
            | "postSoftwareUpdates"
            | "getSoftwareUpdatesId"
            | "postSoftwareRollback"
            | "getArtifacts"
            | "postArtifacts"
            | "getArtifactsId"
            | "deleteArtifactsId"
            | "getArtifactsIdContent"
            | "getSchedules"
            | "postSchedules"
            | "getSchedulesId"
            | "deleteSchedulesId"
            | "getValvePolicy"
            | "putValvePolicy"
            | "getConsents"
            | "postConsents"
            | "deleteConsentsId"
            | "postDataExport"
            | "postDataErase"
            | "getAiPolicy"
            | "putAiPolicy"
            | "getAiUsage"
            | "getMemory"
            | "postMemorySearch"
            | "deleteMemoryId"
            | "putEvolutionPinsPurpose"
            | "postEvolutionRollback"
            | "getEvolutionLessons"
            | "postFeedback"
            | "getSecurity"
            | "getSecurityAttestation"
            | "postSecurityRotate"
            | "getAudit"
            | "getPlatform"
            | "postProvisioningClaim"
            | "postProvisioningClaimStart"
            | "postProvisioningClaimFinish"
            | "postProvisioningTransfer"
            | "postProvisioningRelease"
            | "getAccessGrants"
            | "putAccessGrantsPrincipal"
            | "deleteAccessGrantsPrincipal"
            | "getPeers"
            | "putPeersId"
            | "deletePeersId"
            | "postBatch"
            | "postNativeProtocol"
            | "putTendingAllowlist"
            | "putTendingAllowlistTarget"
            | "deleteTendingAllowlistTarget"
            | "reason"
            | "getMutes"
            | "postMutes"
            | "deleteMutesId"
            | "getSoftwarePolicy"
            | "putSoftwarePolicy"
            | "getMonitoring"
            | "putMonitoring"
            | "putBrainCommandCenter"
            | "postComponentsIdService"
    )
}

/// What a request proved for the Action it creates (API Standard 6.3, 13.3).
#[derive(PartialEq)]
pub(crate) enum Proof {
    /// Nothing: the Action waits for a person, or needs no approval.
    None,
    /// The person who asked proved presence for its digest.
    Person,
    /// A fleet approval the pinned Gateway signed: the decision to record.
    Fleet(Value),
    /// The person asked for proof by the device's own button: the Action
    /// waits for a press on the device (API Standard 6.3, `device-button`).
    Button,
}

/// How the gate sees one operation request.
pub(crate) enum Gate {
    /// Refused before anyone is asked: the request could never run.
    Refuse(Step),
    /// Not gated: `read`, or a request that only lowers risk.
    Free,
    /// Gated with this risk.
    Check {
        /// The risk the request has.
        risk: Risk,
        /// It is physical.
        physical: bool,
        /// An allowlist entry covers it.
        allow: bool,
        /// The operation's risk in the API Index.
        op_risk: String,
    },
}

/// True for a request that only lowers risk: it never expires and is never
/// refused for its time (API Standard 6.3 rule 7.5).
pub(crate) fn lowers_risk(id: &str, params: &[(String, String)], body: &[u8]) -> bool {
    matches!(id, "postTendingStop" | "postSafetyStop" | "postAuthorityRelease" | "postAuthorityReclaim")
        || (id == "controlMission"
            && params.iter().any(|(k, v)| k == "control" && matches!(v.as_str(), "pause" | "abort")))
        || (id == "decideAction"
            && serde_json::from_slice::<Value>(body)
                .is_ok_and(|b| matches!(b["decision"].as_str(), Some("cancel" | "deny"))))
}

pub(crate) fn problem(status: u16, code: &str, detail: &str) -> Response {
    let title = code.replace('-', " ");
    let body = json!({"type": format!("https://heartcortex.ai/problems/{code}"),
        "title": title, "status": status, "detail": detail, "code": code});
    finish(status, "application/problem+json", body.to_string().into_bytes())
}

pub(crate) fn finish(status: u16, content_type: &str, body: Vec<u8>) -> Response {
    Response {
        status,
        content_type: content_type.to_string(),
        headers: vec![("Heart-Version".to_string(), crate::version::HEART_VERSION.to_string())],
        body,
    }
}

pub(crate) fn done(r: Response) -> Step {
    Step::Done(r)
}

pub(crate) fn fail(status: u16, code: &str, detail: &str) -> Step {
    done(problem(status, code, detail))
}

/// A refusal of the brain switch: a cut beyond the per-system cap is `409
/// conflict` with `cap: "device"` (API Standard 7.4 rule 11.1).
pub(crate) fn refusal(status: u16, code: &str, detail: &str) -> Step {
    if code == crate::switch::CAP_DEVICE {
        let body = json!({"type": "https://heartcortex.ai/problems/conflict", "title": "conflict", "status": 409,
            "detail": detail, "code": "conflict", "cap": "device"});
        return done(finish(409, "application/problem+json", body.to_string().into_bytes()));
    }
    // A Lift that waits for a fresh log proof (rule 10.6): 202, nothing changed.
    if code == crate::switch::PROOF_STALE {
        return json_reply(202, &json!({"proof": "stale", "detail": detail}));
    }
    fail(status, code, detail)
}

pub(crate) fn json_reply(status: u16, value: &Value) -> Step {
    done(finish(status, JSON, value.to_string().into_bytes()))
}

impl Core {
    /// Handles one API request.
    pub fn api(&mut self, req: Request, now: u64) -> Step {
        self.now = now;
        // An ended lease ends before any request is served (D36), and so
        // does an ended control lease (13.2 rule 24.8).
        self.brain_tick();
        self.authority_tick();
        self.hazard_tick();
        self.mission_tick();
        self.route(req)
    }

    /// Finds a request's operation and runs it with every check: what a
    /// request sent alone, or one item of a batch, goes through.
    pub(crate) fn route(&mut self, req: Request) -> Step {
        // Split first, then decode each segment once, so a parameter may hold
        // an encoded `/` (API Standard 13.2 rule 10).
        let segments: Vec<String> = req.path.split('/').filter(|s| !s.is_empty()).map(decode_segment).collect();
        let found = self.index.iter().find_map(|op| {
            if op.method != req.method || op.path.len() != segments.len() {
                return None;
            }
            let mut params = Vec::new();
            for (template, actual) in op.path.iter().zip(&segments) {
                if let Some(name) = template.strip_prefix('{').and_then(|t| t.strip_suffix('}')) {
                    params.push((name.to_string(), actual.clone()));
                } else if template != actual {
                    return None;
                }
            }
            Some((op.id.clone(), op.scope.clone(), params, op.feature_set.clone(), op.risk.clone()))
        });
        let Some((id, scope, params, level, risk)) = found else {
            return fail(404, "not-found", "No such operation");
        };
        let audit = self.audit_begin(&id, &risk, &req, &params);
        let mut step = self.route_op(&id, scope, &params, &level, req);
        if let Some(entry) = audit {
            self.audit_end(entry, &step);
        }
        // For 7 days after a rotation, every Card carries the statement (10.1 rule 7).
        if let (Step::Done(r), Some(s)) = (&mut step, self.rotation_statement()) {
            if matches!(id.as_str(), "discoverCard" | "getCard") && r.status == 200 {
                r.headers.push(("Heart-Key-Rotation".to_string(), s));
            }
        }
        step
    }

    fn route_op(
        &mut self,
        id: &str,
        scope: Option<String>,
        params: &[(String, String)],
        level: &str,
        req: Request,
    ) -> Step {
        let (id, params) = (id.to_string(), params.to_vec());
        if !implemented(&id) || !self.offers(level) {
            return fail(501, "not-implemented", "Not offered by this system");
        }
        // A Cut or Lift with a key twice would be judged on another object
        // than the one signed: refused.
        if matches!(id.as_str(), "postBrainSignal" | "postBrainLift")
            && crate::switch::duplicate_keys(&String::from_utf8_lossy(&req.body))
        {
            return fail(400, "invalid-request", "A key appears twice in an object");
        }
        // At most 10 switch messages a minute from one source (rule 15): the
        // Command Center's own channel is the renewal, never counted here,
        // and one client's flood never holds back another's.
        if matches!(id.as_str(), "postBrainSignal" | "postBrainLift") {
            if let Some(wait_ms) = self.brain_source_limited(&req.caller) {
                let mut r = problem(429, "rate-limited", "At most 10 switch messages a minute from one source");
                r.headers.push(("Retry-After".to_string(), format!("{}", wait_ms.div_ceil(1000).max(1))));
                return done(r);
            }
        }
        // The Action operations follow the Actions: offered by every system
        // that can create one, whatever its level (API Standard 2).
        if matches!(id.as_str(), "listActions" | "getAction" | "decideAction") && !self.creates_actions() {
            return fail(501, "not-implemented", "This system creates no Actions");
        }
        let mut req = req;
        match scope_check(&id, scope.as_deref(), req.method.eq_ignore_ascii_case("GET"), &req.caller) {
            ScopeCheck::Allowed => {}
            ScopeCheck::PublicView => req.caller.clearance = Level::Public,
            ScopeCheck::NoCredentials => return fail(401, "unauthenticated", "This operation needs credentials"),
            ScopeCheck::Missing => return fail(403, "insufficient-clearance", "Missing scope"),
        }
        // A listed peer is held to the trust its owner gave it (13.2 rule 20).
        match self.peer_clearance(req.caller.kind, req.caller.principal.as_deref(), req.caller.clearance) {
            Ok(c) => req.caller.clearance = c,
            Err(step) => return step,
        }
        // A changing request may expire (6.3 rule 7), except one that only
        // lowers risk (rule 7.5).
        let lowers = lowers_risk(&id, &params, &req.body);
        if !req.method.eq_ignore_ascii_case("GET") && !lowers {
            match self.request_times(&req) {
                Ok(until) => self.req_valid_until = until,
                Err(step) => return step,
            }
        }
        let key = match self.idempotency_begin(&id, &params, &req) {
            Ok(k) => k,
            Err(step) => {
                self.req_valid_until = None;
                return step;
            }
        };
        let step = self.dispatch(&id, &params, &req, false);
        self.req_valid_until = None;
        if let Some(k) = key {
            // A batch keeps its key with its whole answer, once its last item ends.
            match (&step, id.as_str()) {
                (Step::Effect { token, .. }, "postBatch") => {
                    if let Some(run) = self.batch_tokens.get_mut(token) {
                        run.key = Some(k);
                    }
                }
                _ => self.idempotency_track(k, &step),
            }
        }
        step
    }

    /// Operations whose `Idempotency-Key` the Core keeps generically, with
    /// whether the key is required (HC 4.4.3(3)). Every `POST` whose risk is
    /// not `read` needs one, because a repeat would act twice. A `PUT`,
    /// `PATCH` or `DELETE` sets or removes a whole value, so for them it is
    /// optional: a retry with a key finds the Action the first made. Only two
    /// `POST`s are exempt: a decision, which changes nothing more when
    /// repeated, and the two steps of a claim by key exchange. Firing an armed
    /// Action (`executeAction`) and `/serve` are not exempt (owner decision
    /// 9 Dec 2026, STRICT-C Q2): a repeated fire or plain request acts twice.
    /// `invokeCapability` keeps its keys itself.
    fn idempotent_op(&self, id: &str, params: &[(String, String)]) -> Option<bool> {
        let op = self.index.iter().find(|o| o.id == id)?;
        match (op.method.as_str(), op.risk.as_str(), id) {
            (_, _, "invokeCapability") => None,
            ("PUT" | "PATCH" | "DELETE", _, _) => Some(false),
            ("POST", _, "decideAction") => Some(false),
            // Each claim step carries its own fresh sid (13.2 rule 8).
            ("POST", _, "postProvisioningClaimStart" | "postProvisioningClaimFinish") => Some(false),
            ("POST", "read" | "none", _) => None,
            // A per-item operation follows the item: a self-test by its test,
            // a plain request by what it turns out to be.
            ("POST", "per-item", "postDiagnosticsTest") => {
                let test = params.iter().find(|(k, _)| k == "test").map_or("", |(_, v)| v.as_str());
                Some(self.test_def(test).is_some_and(|t| t["disruptive"] == true))
            }
            ("POST", _, _) => Some(true),
            _ => None,
        }
    }

    /// Checks a request's `Idempotency-Key`. A repeat with the same body gets
    /// the original answer and runs nothing; one with another body gets `422
    /// idempotency-conflict`; one while the first still runs, `409 conflict`.
    fn idempotency_begin(
        &mut self,
        id: &str,
        params: &[(String, String)],
        req: &Request,
    ) -> Result<Option<String>, Step> {
        let Some(required) = self.idempotent_op(id, params) else { return Ok(None) };
        let Some(k) = req.idempotency_key.as_deref() else {
            return if required {
                Err(fail(400, "invalid-request", "This operation needs an Idempotency-Key"))
            } else {
                Ok(None)
            };
        };
        if !(8..=255).contains(&k.len()) {
            return Err(fail(400, "invalid-request", "Idempotency-Key must be 8 to 255 characters"));
        }
        let key = format!("{}\u{1f}{id}\u{1f}{k}", req.caller.principal.as_deref().unwrap_or(""));
        let hash: String = Sha256::digest(&req.body).iter().map(|b| format!("{b:02x}")).collect();
        if let Some(seen) = self.st.idempotency.get(&key) {
            if seen["hash"].as_str() != Some(hash.as_str()) {
                return Err(fail(422, "idempotency-conflict", "Key reused with a different body"));
            }
            let Some(r) = seen.get("response") else {
                return Err(fail(409, "conflict", "The first request with this key is still running"));
            };
            let mut out = finish(
                u16::try_from(r["status"].as_u64().unwrap_or(500)).unwrap_or(500),
                r["contentType"].as_str().unwrap_or(JSON),
                r["body"].as_str().unwrap_or("").as_bytes().to_vec(),
            );
            if let Some(at) = r["location"].as_str() {
                out.headers.push(("Location".to_string(), at.to_string()));
            }
            return Err(done(out));
        }
        if !self.bound_idempotency() {
            // Every key held is under 24 hours old (HC 4.4.3(5)). A request
            // that only lowers risk still runs, without keeping its key: a
            // repeat of it does no harm (API Standard 6.3 rule 7.5).
            if lowers_risk(id, params, &req.body) {
                return Ok(None);
            }
            return Err(fail(429, "rate-limited", "Too many keyed requests in the last 24 hours; try again later"));
        }
        self.st.idempotency.insert(key.clone(), json!({"hash": hash, "at": self.now, "pending": true}));
        self.dirty = true;
        Ok(Some(key))
    }

    /// Keeps the answer for a key, or follows it to the host's effect.
    pub(crate) fn idempotency_track(&mut self, key: String, step: &Step) {
        match step {
            Step::Done(r) => {
                let location = r.headers.iter().find(|(h, _)| h == "Location").map(|(_, v)| v.clone());
                if let Some(seen) = self.st.idempotency.get_mut(&key) {
                    if let Some(m) = seen.as_object_mut() {
                        m.remove("pending");
                    }
                    seen["response"] = json!({"status": r.status, "contentType": r.content_type,
                        "body": String::from_utf8_lossy(&r.body), "location": location});
                    self.dirty = true;
                }
            }
            Step::Effect { token, .. } => {
                self.idem_tokens.insert(*token, key);
            }
        }
    }

    pub(crate) fn dispatch(&mut self, id: &str, params: &[(String, String)], req: &Request, gated: bool) -> Step {
        let p = |n: &str| params.iter().find(|(k, _)| k == n).map_or("", |(_, v)| v.as_str()).to_string();
        let body: Value = if req.body.is_empty() {
            json!({})
        } else {
            match serde_json::from_slice(&req.body) {
                Ok(v) => v,
                Err(_) => return fail(400, "invalid-request", "Body is not valid JSON"),
            }
        };
        // No operation takes a body nested deeper than this, on any route.
        if json_depth(&body) > MAX_JSON_DEPTH {
            return fail(400, "invalid-request", "Body is nested more than 100 levels deep");
        }
        // Every body this API defines is a JSON object. Definitions and
        // Playbooks are filled in from it, so anything else is refused here.
        if !body.is_object() && matches!(id, "putTendingRulesId" | "putCustomName") {
            return fail(400, "invalid-request", "The body must be a JSON object");
        }
        // `actionId` and `presence` carry a person's proof with the request
        // itself (API Standard 6.3, rules 1 and 3). They are checked here and
        // are never part of what the operation receives.
        let body = if matches!(id, "decideAction" | "executeAction") {
            body
        } else {
            if body.get("actionId").is_some_and(|a| !a.as_str().is_some_and(is_uuid)) {
                return fail(400, "invalid-request", "actionId must be a UUID");
            }
            if body.get("presence").is_some() && body.get("actionId").is_none() {
                return fail(400, "invalid-request", "presence needs actionId: the Action whose digest it proves");
            }
            without_proof(&body)
        };
        let clearance = req.caller.clearance;
        if !gated {
            // An alert change that could never apply is refused before the
            // gate, so it never waits for an approval (API Standard 5.1).
            if id == "patchArrhythmia" {
                if let Err(step) = self.alert_patch(&p("id"), &body) {
                    return step;
                }
            }
            // So is a Connected write that could never run (HC 6.2.4(2)).
            if let Some(step) = self.connected_refusal(id, &p("id"), &body, req) {
                return step;
            }
            if let Some(step) = self.gate_operation(id, params, req) {
                return step;
            }
        }
        match id {
            "discoverCard" => self.reply_card(Level::Public),
            "getCard" => self.reply_card(clearance),
            "getPulse" => {
                let msg = self.pulse();
                self.reply(&msg, clearance)
            }
            "getRhythm" => self.rhythm(req),
            "listArrhythmias" => self.list_alerts(req),
            "getArrhythmia" => self.reply_alert(&p("id"), clearance),
            "postArrhythmias" => {
                // The report names its fault code (OpenAPI postArrhythmias).
                let Some(code) = body["code"].as_str().map(ToString::to_string) else {
                    return fail(400, "invalid-request", "code is required: a fault code such as sensors.stuck");
                };
                if !crate::core_impl::valid_code(&code) {
                    return fail(
                        400,
                        "invalid-request",
                        "code must be a fault code: area.problem, a profile or a product code",
                    );
                }
                let severity = body["severity"].as_str().unwrap_or("warning").to_string();
                if !matches!(severity.as_str(), "info" | "warning" | "error" | "critical") {
                    return fail(400, "invalid-request", "Unknown severity");
                }
                let component = body["component"].as_str().map(ToString::to_string);
                if component.as_ref().is_some_and(|c| c.is_empty() || c.len() > 256) {
                    return fail(400, "invalid-request", "component must be a component ID");
                }
                let summary = body["summary"].as_str().map(|s| s.chars().take(500).collect::<String>());
                match self.raise(&code, &severity, component.as_deref(), summary.as_deref()) {
                    Some(alert) => {
                        if let Some(text) = body["explanation"].as_str() {
                            if let Some(a) = self.st.arrhythmias.get_mut(&alert) {
                                a["explanation"] = json!(text.chars().take(2000).collect::<String>());
                            }
                        }
                        self.reply_alert(&alert, clearance)
                    }
                    None => fail(409, "conflict", "Alerts with this code are silenced"),
                }
            }
            "patchArrhythmia" => {
                let alert = p("id");
                let (status, silence) = match self.alert_patch(&alert, &body) {
                    Ok(change) => change,
                    Err(step) => return step,
                };
                // Silence first, so that resolving in the same patch keeps it
                // off this alert's repeats.
                if let Some(until) = silence {
                    let code = self.st.arrhythmias.get(&alert).map(|a| text(a, "code")).unwrap_or_default();
                    match until {
                        Some(t) => {
                            self.st.silenced.insert(code.clone(), t);
                        }
                        None => {
                            if self.st.silenced.remove(&code).is_some_and(|t| t > self.now) {
                                self.record(
                                    "tending.silence.ended",
                                    "tending",
                                    "info",
                                    None,
                                    "A silence was ended early",
                                );
                            }
                        }
                    }
                    self.mark_silenced(Some(&code));
                    self.dirty = true;
                }
                match status {
                    Some("acknowledged") => {
                        let at = rfc3339(self.now);
                        let by = req.caller.principal.clone();
                        if let Some(a) = self.st.arrhythmias.get_mut(&alert) {
                            a["status"] = json!("acknowledged");
                            if a.get("acknowledgedAt").is_none() {
                                a["acknowledgedAt"] = json!(at);
                                if let Some(by) = by {
                                    a["acknowledgedBy"] = json!(by);
                                }
                            }
                            self.dirty = true;
                        }
                    }
                    Some(_) => self.resolve_alert(&alert),
                    None => {}
                }
                self.reply_alert(&alert, clearance)
            }
            "getLifecycle" => {
                let msg = self.lifecycle_message();
                self.reply(&msg, clearance)
            }
            "postLifecycleOperation" => self.lifecycle_op(&p("operation"), &body, req),
            "getCapabilities" => {
                let q = req.param("q").map(str::to_ascii_lowercase);
                let items: Vec<Value> = self
                    .capabilities()
                    .into_iter()
                    .filter(|c| level_of(c) <= clearance)
                    .filter(|c| req.param("kind").is_none_or(|k| c["kind"].as_str().unwrap_or("product") == k))
                    .filter(|c| req.param("risk").is_none_or(|r| c["risk"] == r))
                    .filter(|c| {
                        q.as_ref().is_none_or(|q| {
                            text(c, "name").to_ascii_lowercase().contains(q.as_str())
                                || text(c, "description").to_ascii_lowercase().contains(q.as_str())
                        })
                    })
                    .map(|c| public_capability(c, clearance))
                    .collect();
                json_reply(200, &json!({"items": items, "nextCursor": null}))
            }
            "getCapabilitiesName" => match self.capabilities().into_iter().find(|c| c["name"] == p("name").as_str()) {
                Some(c) if level_of(&c) <= clearance => json_reply(200, &public_capability(c, clearance)),
                _ => fail(404, "not-found", "No such capability"),
            },
            "invokeCapability" => self.invoke(&p("name"), &body, req, None),
            "listActions" => {
                let status = req.param("status").map(ToString::to_string);
                let picked: Vec<Value> = self
                    .st
                    .actions
                    .values()
                    .filter(|a| status.as_ref().is_none_or(|s| a["status"] == s.as_str()))
                    .cloned()
                    .collect();
                let (picked, next) = match newest_first(picked, "createdAt", req) {
                    Ok(page) => page,
                    Err(step) => return step,
                };
                let items: Vec<Value> = picked
                    .into_iter()
                    .map(|mut a| {
                        strip_internal(&mut a);
                        let m = self.envelope("heart.action", a);
                        self.view(&m, clearance)
                    })
                    .collect();
                json_reply(200, &json!({"items": items, "nextCursor": next}))
            }
            "getAction" => self.reply_action(&p("id"), clearance),
            "decideAction" => self.decide(&p("id"), &body, req),
            "ask" => self.ask(&body, req),
            "serve" => self.serve(&body, req),
            "receiveMessage" => self.inbox(&body, req),
            "listSubscriptions" => {
                let items: Vec<Value> = self
                    .st
                    .subscriptions
                    .values()
                    .filter(|s| s["_owner"].as_str() == req.caller.principal.as_deref())
                    .map(|s| {
                        let mut s = s.clone();
                        strip_internal(&mut s);
                        s
                    })
                    .collect();
                json_reply(200, &json!({"items": items}))
            }
            "createSubscription" => self.subscribe(&body, req),
            "getSubscriptionsId" => match self.owned_subscription(&p("id"), req) {
                Some(mut s) => {
                    strip_internal(&mut s);
                    json_reply(200, &s)
                }
                None => fail(404, "not-found", "No such subscription"),
            },
            "patchSubscriptionsId" => {
                if self.owned_subscription(&p("id"), req).is_none() {
                    return fail(404, "not-found", "No such subscription");
                }
                let Some(map) = body.as_object() else {
                    return fail(400, "invalid-request", "The body must be a JSON object");
                };
                if map.keys().any(|k| k != "paused") || !body["paused"].is_boolean() {
                    return fail(400, "invalid-request", "The body is {\"paused\": true or false}");
                }
                let mut s = match self.st.subscriptions.get_mut(&p("id")) {
                    Some(s) => {
                        s["paused"] = body["paused"].clone();
                        s.clone()
                    }
                    None => return fail(404, "not-found", "No such subscription"),
                };
                self.dirty = true;
                strip_internal(&mut s);
                json_reply(200, &s)
            }
            "deleteSubscription" => {
                if self.owned_subscription(&p("id"), req).is_none() {
                    return fail(404, "not-found", "No such subscription");
                }
                self.st.subscriptions.remove(&p("id"));
                self.dirty = true;
                done(finish(204, JSON, Vec::new()))
            }
            "listReceipts" => {
                if clearance < Level::Internal {
                    return fail(403, "insufficient-clearance", "Receipts need internal clearance");
                }
                let cursor = req.param("cursor").and_then(|c| c.parse().ok());
                let (items, next, gap) = self.st.receipts.after(cursor, limit(req));
                let items: Vec<Value> = items.into_iter().map(|m| self.view(m, clearance)).collect();
                json_reply(200, &json!({"items": items, "nextCursor": next, "gap": gap}))
            }
            "getEvolution" => {
                let data = self.evolution_data();
                let msg = self.envelope("heart.evolution", data);
                self.reply(&msg, clearance)
            }
            "getTendingAutonomy" => self.reply_control(clearance),
            "putTendingAutonomy" => {
                let Some(max) = body["max"].as_u64().filter(|m| *m <= 5).map(|m| m as u8) else {
                    return fail(400, "invalid-request", "max must be a whole number from 0 to 5");
                };
                // 2 or below is Stop, with exactly its effects, unless it
                // starts the system again (API Standard 13.4).
                if max <= 2 && !self.starts_again(max) {
                    self.stop_autonomy();
                    self.st.max = max;
                    return self.reply_control(clearance);
                }
                if (max > self.st.max || self.starts_again(max)) && req.caller.kind != Kind::Human {
                    return fail(403, "capability-not-allowed", "Only a person can raise autonomy");
                }
                if self.starts_again(max) {
                    self.st.max = max;
                    self.st.stopped_at = None;
                    self.dirty = true;
                    self.record("tending.autonomy.changed", "tending", "warning", None, "Started again after Stop");
                    return self.reply_control(clearance);
                }
                if max != self.st.max {
                    self.st.max = max;
                    self.st.stopped_at = None;
                    self.dirty = true;
                    self.record("tending.autonomy.changed", "tending", "warning", None, "Autonomy ceiling changed");
                }
                self.reply_control(clearance)
            }
            "postTendingStop" => {
                self.stop_autonomy();
                self.reply_control(clearance)
            }
            // The brain switch (API Standard 7.4, D36).
            "getBrain" => {
                let msg = self.envelope("heart.brain", self.brain_view());
                self.reply(&msg, clearance)
            }
            "postBrainSignal" => match self.brain_signal_applied(&body, self.now) {
                // A cut this signer sent before changes nothing (7.4 rules 9.4 and 15).
                Ok(crate::switch::Applied::Duplicate) => json_reply(200, &json!({"duplicate": true})),
                // A broad cut its step does not reach here yet (rule 9.8).
                Ok(crate::switch::Applied::Staged) => json_reply(200, &json!({"staged": true})),
                Ok(_) => {
                    let msg = self.envelope("heart.brain", self.brain_view());
                    self.reply(&msg, clearance)
                }
                Err((status, code, detail, _)) => refusal(status, code, &detail),
            },
            "postBrainLift" => {
                // Here only after the gate: either it needed no owner (the
                // free path, which never carries presence), or the owner
                // approved this very Lift with proof of presence (`gated`).
                let lift = without_proof(&body);
                let proof = if gated { self.owner_proof(req, "POST /heart/v1/brain/lift", &lift) } else { None };
                let now = self.now;
                match self.brain_lift_at(&lift, gated, proof.as_ref(), now) {
                    // A complete Lift waits out its cooling-off (rule 13.1).
                    Ok("held") => json_reply(202, &json!({"coolingSec": self.brain_lift_cooling().unwrap_or(0)})),
                    Ok(_) => {
                        let msg = self.envelope("heart.brain", self.brain_view());
                        self.reply(&msg, clearance)
                    }
                    Err((status, code, detail, _)) => refusal(status, code, &detail),
                }
            }
            "putBrainOffline" => {
                let enabled = body["enabled"].as_bool().unwrap_or(false);
                let max = body["maxSec"].as_u64().unwrap_or_else(|| self.offline_cap_sec());
                self.brain_set_offline(enabled, max);
                let msg = self.envelope("heart.brain", self.brain_view());
                self.reply(&msg, clearance)
            }
            // A brain delivers a Proposal (Core Standard 7.3). Delivering changes nothing by
            // itself: the change is a separate Action that passes the gate.
            "postTendingProposals" => {
                let by = req.caller.principal.clone().unwrap_or_else(|| "brain".to_string());
                // The Core reads the values to restore itself (Core Standard 7.5).
                if body.get("previous").is_some() {
                    return fail(
                        400,
                        "invalid-request",
                        "previous is not accepted: the Core reads current values itself",
                    );
                }
                // A brain's Proposal never reaches a hazardous target (6.3 rule 6.1).
                if body["target"].as_str().is_some_and(|t| self.target_hazardous(t)) {
                    return fail(400, "invalid-request", "A Proposal can never name a hazardous target");
                }
                match self.propose_for(&body, &by) {
                    Ok(action) => self.reply_action_at(&action, clearance, 202),
                    Err(r) => fail(r.status, r.code, &r.detail),
                }
            }
            "getTendingTrialsId" => {
                // Trials are never public (Core Standard 7.5).
                if clearance == Level::Public || !self.st.trials.contains_key(&p("id")) {
                    return fail(404, "not-found", "No such Trial");
                }
                let msg = self.trial_message(&p("id"));
                self.reply(&msg, clearance)
            }
            "getTendingRules" => {
                let items: Vec<Value> = self
                    .cfg
                    .rules
                    .clone()
                    .into_iter()
                    .map(|mut r| {
                        strip_internal(&mut r);
                        let m = self.envelope("heart.rule", r);
                        self.view(&m, clearance)
                    })
                    .collect();
                json_reply(200, &json!({"items": items, "nextCursor": null}))
            }
            "putTendingRulesId" => {
                // A Playbook never reaches a hazardous target (6.3 rule 6.1).
                if body.pointer("/then/capability").and_then(Value::as_str).is_some_and(|c| self.target_hazardous(c)) {
                    return fail(400, "invalid-request", "A Playbook can never run a hazardous capability");
                }
                let mut rule = body.clone();
                rule["id"] = json!(p("id"));
                if !rule["enabled"].is_boolean() {
                    return fail(400, "invalid-request", "enabled is required");
                }
                // Adding a Playbook is destructive, so by now a person with
                // proof of presence has approved it. Only an administrator
                // may adopt one (API Standard 6.3).
                if req.caller.kind != Kind::Human || !req.caller.has("heart.admin") {
                    return fail(403, "capability-not-allowed", "Only a human administrator may adopt a Playbook");
                }
                let by = req.caller.principal.clone().unwrap_or_default();
                crate::core_impl::normalize_rule(&mut rule);
                // Only an adopted rule runs; adopting records who and when (Core Standard 4.3).
                let had_entry = self.own_entry_of(&p("id")).is_some();
                if rule["status"] == "adopted" {
                    rule["adoptedBy"] = json!(by);
                    rule["adoptedAt"] = json!(rfc3339(self.now));
                    self.review_date(&mut rule);
                    rule["_adopted"] = adoption(&rule, &by, &rfc3339(self.now));
                    // Its own allowlist entry: exactly the one the person
                    // approved, which the Action's digest covers (Core Standard 7.6).
                    let approved = self.current_action.as_ref().and_then(|a| self.st.actions.get(a)).filter(|a| {
                        a["operation"].as_str().is_some_and(|o| o.starts_with("PUT /heart/v1/tending/rules/"))
                    });
                    let entry = match approved {
                        Some(a) => a.get("allowlistEntry").cloned(),
                        None => self.playbook_entry(&rule),
                    };
                    rule["_adopted"]["entry"] = entry.unwrap_or(Value::Null);
                } else if let Some(m) = rule.as_object_mut() {
                    m.remove("_adopted");
                    m.remove("adoptedBy");
                    m.remove("adoptedAt");
                }
                self.cfg.rules.retain(|r| r["id"] != p("id").as_str());
                self.cfg.rules.push(rule.clone());
                if rule["_adopted"]["entry"].is_object() {
                    self.record(
                        "tending.allowlist.changed",
                        "tending",
                        "warning",
                        None,
                        &format!("Playbook {} was adopted with its own allowlist entry", p("id")),
                    );
                } else if had_entry {
                    self.record(
                        "tending.allowlist.changed",
                        "tending",
                        "info",
                        None,
                        &format!("Playbook {} is no longer adopted, so its allowlist entry is gone", p("id")),
                    );
                }
                strip_internal(&mut rule);
                let msg = self.envelope("heart.rule", rule);
                self.reply(&msg, clearance)
            }
            "deleteTendingRulesId" => {
                let had_entry = self.own_entry_of(&p("id")).is_some();
                self.cfg.rules.retain(|r| r["id"] != p("id").as_str());
                if had_entry {
                    self.record(
                        "tending.allowlist.changed",
                        "tending",
                        "info",
                        None,
                        &format!("Playbook {} was removed, with its own allowlist entry", p("id")),
                    );
                }
                done(finish(204, JSON, Vec::new()))
            }
            "getProperties" => {
                let names: Vec<String> =
                    self.customs.iter().filter(|(_, d)| d["kind"] == "property").map(|(k, _)| k.clone()).collect();
                let items: Vec<Value> = names
                    .iter()
                    .map(|n| {
                        let m = self.property_message(n);
                        self.view(&m, clearance)
                    })
                    .collect();
                json_reply(200, &json!({"items": items, "nextCursor": null}))
            }
            "getPropertiesName" => {
                let name = p("name");
                let Some(def) = self.customs.get(&name).filter(|d| d["kind"] == "property").cloned() else {
                    return fail(404, "not-found", "No such property");
                };
                // Above the caller's clearance it does not exist for them (5.6).
                if level_of(&def) > clearance {
                    return fail(404, "not-found", "No such property");
                }
                let native = def["native"].clone();
                let token = self.token(Cont::ReadProperty { name, clearance });
                Step::Effect { token, effect: Effect::Native { native } }
            }
            "putPropertiesName" => {
                if self.property_needs_control(&p("name")) {
                    if let Err(step) = self.control_at_run(req) {
                        return step;
                    }
                }
                self.write_property(&p("name"), &body, clearance)
            }
            m if crate::machine::module_of(m).is_some() => self.machine_op(id, params, &body, req),
            "listMissions" | "postMissions" | "getMission" | "simulateMission" | "controlMission" | "deleteMission" => {
                self.mission_op(id, params, &body, req)
            }
            "getSafety" => {
                let msg = self.envelope("heart.safety", self.safety_view());
                self.reply(&msg, clearance)
            }
            "postSafetyStop" => self.safety_stop(&body, req),
            "postSafetyRelease" => self.safety_release(req),
            "executeAction" => self.execute(&p("id"), req),
            "getAuthority" => {
                let msg = self.envelope("heart.authority", self.authority_view());
                self.reply(&msg, clearance)
            }
            "postAuthorityClaim"
            | "postAuthorityRenew"
            | "postAuthorityHandover"
            | "postAuthorityRelease"
            | "postAuthorityReclaim" => {
                let done = match id {
                    "postAuthorityClaim" => self.claim_run(&body, &req.caller),
                    "postAuthorityRenew" => self.renew_run(&body, &req.caller),
                    "postAuthorityHandover" => self.handover_run(&body, &req.caller),
                    "postAuthorityRelease" => self.release_run(&body, &req.caller),
                    _ => self.reclaim_run(&body, &req.caller),
                };
                match done {
                    Ok(view) => {
                        let msg = self.envelope("heart.authority", view);
                        self.reply(&msg, clearance)
                    }
                    Err((s, c, d)) => fail(s, c, &d),
                }
            }
            "getCustom" => {
                let defs: Vec<Value> = self.customs.values().cloned().collect();
                let items: Vec<Value> = defs
                    .into_iter()
                    .map(|d| {
                        let m = self.envelope("heart.custom", d);
                        self.view(&m, clearance)
                    })
                    .collect();
                json_reply(200, &json!({"items": items, "nextCursor": null}))
            }
            "getCustomName" => match self.customs.get(&p("name")).cloned() {
                Some(d) => {
                    let m = self.envelope("heart.custom", d);
                    self.reply(&m, clearance)
                }
                None => fail(404, "not-found", "No such definition"),
            },
            "putCustomName" => {
                let mut def = body.clone();
                def["name"] = json!(p("name"));
                if let Err(e) = custom::check(&def).and_then(|()| self.check_writes(&def)) {
                    return fail(400, "invalid-request", &e);
                }
                self.customs.insert(p("name"), def.clone());
                self.record("system.custom.changed", "system", "warning", None, "Custom definition added or changed");
                let m = self.envelope("heart.custom", def);
                self.reply(&m, clearance)
            }
            "deleteCustomName" => {
                if self.customs.remove(&p("name")).is_none() {
                    return fail(404, "not-found", "No such definition");
                }
                self.fail_pending_custom(&p("name"));
                done(finish(204, JSON, Vec::new()))
            }
            "postCustomNamePreview" => {
                if clearance < Level::Private {
                    return fail(403, "insufficient-clearance", "Preview shows the native mapping");
                }
                let Some(def) = self.customs.get(&p("name")).cloned() else {
                    return fail(404, "not-found", "No such definition");
                };
                let args = body.get("arguments").cloned().unwrap_or(json!({}));
                if let Some(s) = def.get("inputSchema") {
                    if let Err(e) = schema::validate(s, &args, "arguments") {
                        return fail(400, "invalid-request", &e);
                    }
                }
                json_reply(200, &json!({"native": custom::render(&def["native"], &args), "sent": false}))
            }
            "getCore" => {
                let data = json!({
                    "class": "core-m", "activeTier": self.tier(),
                    "tiers": self.tiers(), "indexVersion": "1.0",
                    "mapRevision": self.customs.len(), "playbooks": self.cfg.rules.len(),
                    "restarts": self.st.restarts,
                });
                let mut data = data;
                if let Some(at) = &self.st.last_restart {
                    data["lastRestart"] = json!(at);
                }
                let m = self.envelope("heart.core", data);
                self.reply(&m, clearance)
            }
            "getCoreIndex" => done(finish(200, JSON, API_INDEX.as_bytes().to_vec())),
            // Ways to prove presence (API Standard 13.2 rule 13).
            "getPresenceMethods" => {
                if req.caller.kind != Kind::Human {
                    return fail(403, "capability-not-allowed", "Only a person manages presence methods");
                }
                let items: Vec<Value> = self.st.presence_methods.values().map(public_method).take(limit(req)).collect();
                json_reply(200, &json!({"items": items, "nextCursor": null}))
            }
            "postPresenceMethods" => self.enrol_method(&body, req, gated),
            "deletePresenceMethodsId" => self.remove_method(&p("id"), req),
            "getComponents"
            | "getComponentsId"
            | "getDependencies"
            | "getConfig"
            | "patchConfig"
            | "postConfigValidate"
            | "getConfigHistory"
            | "postConfigRollback"
            | "getMetrics"
            | "getMetricsName"
            | "getLogs"
            | "getDiagnostics"
            | "postDiagnosticsBundle"
            | "postDiagnosticsTest" => {
                let name = [p("id"), p("name"), p("test")].into_iter().find(|v| !v.is_empty()).unwrap_or_default();
                self.module_op(id, &name, &body, req)
            }
            "getSoftware"
            | "getSoftwareSbom"
            | "getSoftwareUpdates"
            | "postSoftwareUpdates"
            | "getSoftwareUpdatesId"
            | "postSoftwareRollback"
            | "getArtifacts"
            | "postArtifacts"
            | "getArtifactsId"
            | "deleteArtifactsId"
            | "getArtifactsIdContent"
            | "getSchedules"
            | "postSchedules"
            | "getSchedulesId"
            | "deleteSchedulesId" => {
                let name = p("id");
                // Bodies are checked in full by the operation; `null` or an
                // array is refused there as not an object.
                self.manage_op(id, &name, &body, req)
            }
            "getValvePolicy" | "putValvePolicy" | "getConsents" | "postConsents" | "deleteConsentsId"
            | "postDataExport" | "postDataErase" | "getMemory" | "postMemorySearch" | "deleteMemoryId" => {
                self.rights_op(id, &p("id"), &body, req)
            }
            "getAiPolicy"
            | "putAiPolicy"
            | "getAiUsage"
            | "putEvolutionPinsPurpose"
            | "postEvolutionRollback"
            | "getEvolutionLessons"
            | "postFeedback" => self.evolve_op(id, &p("purpose"), &body, req),
            "getSecurity"
            | "getSecurityAttestation"
            | "postSecurityRotate"
            | "getAudit"
            | "getPlatform"
            | "postProvisioningClaim"
            | "postProvisioningClaimStart"
            | "postProvisioningClaimFinish"
            | "postProvisioningTransfer"
            | "postProvisioningRelease"
            | "getPeers"
            | "putPeersId"
            | "deletePeersId"
            | "postNativeProtocol"
            | "putTendingAllowlist"
            | "putTendingAllowlistTarget"
            | "deleteTendingAllowlistTarget" => {
                let name =
                    [p("id"), p("protocol"), p("target")].into_iter().find(|v| !v.is_empty()).unwrap_or_default();
                self.trust_op(id, &name, &body, req)
            }
            "getAccessGrants" | "putAccessGrantsPrincipal" | "deleteAccessGrantsPrincipal" => {
                self.access_op(id, &p("principal"), &body, req)
            }
            "postBatch" => self.batch(&body, req),
            "reason" => self.reason(&body, req),
            "getMutes" | "postMutes" | "deleteMutesId" => self.mutes_op(id, &p("id"), &body, req),
            "getSoftwarePolicy" | "putSoftwarePolicy" => self.policy_op(id, &body, req),
            "getMonitoring" | "putMonitoring" => self.monitoring_op(id, &body, req),
            "putBrainCommandCenter" => self.put_command_center(&body, req),
            "postComponentsIdService" => self.service_op(&p("id"), &body, req),
            _ => fail(501, "not-implemented", "Not offered by this system"),
        }
    }

    /// True if the system offers any operation that can create an Action:
    /// every Connected or Full system, and a Basic one with a module that
    /// changes anything (API Standard 2).
    pub(crate) fn creates_actions(&self) -> bool {
        self.offers("connected")
            || self.index.iter().any(|o| {
                o.feature_set.starts_with("module-")
                    && !matches!(o.risk.as_str(), "read" | "none")
                    && self.offers(&o.feature_set)
            })
    }

    /// True if the Card's Feature Set and modules include an operation's.
    pub(crate) fn offers(&self, level: &str) -> bool {
        let rank = |l: &str| match l {
            "basic" => 1,
            "connected" => 2,
            "full" => 3,
            _ => 0,
        };
        let claimed = rank(crate::core_impl::feature_set(&self.cfg.card));
        match level.strip_prefix("module-") {
            Some(module) => self.cfg.card["modules"].as_array().is_some_and(|m| m.iter().any(|x| x == module)),
            // A Reasoning Gateway is a role, set up by its settings (7.2).
            None if level == "reasoning-gateway" => self.module("reasoning").is_object(),
            None => rank(level) != 0 && rank(level) <= claimed,
        }
    }

    fn tiers(&self) -> Vec<&str> {
        let mut t = vec!["reflex", "recall"];
        if self.cfg.model {
            t.push(&self.cfg.model_tier);
        }
        t
    }

    /// True if a `PUT /tending/autonomy` with this `max` starts the system
    /// again (API Standard 13.4): a `max` of 2 or below that is higher than
    /// the current one, or the same while stopped. A lower `max`, or the same
    /// while running, is Stop; above 2 it is plain raising or lowering.
    pub(crate) fn starts_again(&self, max: u8) -> bool {
        max <= 2 && (max > self.st.max || (max == self.st.max && self.st.stopped_at.is_some()))
    }

    /// Stops all autonomous action. Needs no approval and no network.
    pub fn stop_autonomy(&mut self) {
        self.st.max = self.st.max.min(2);
        // Missions pause (13.2 rule 26.5), and the system's own control ends
        // with its policy (13.2 rule 24.9).
        self.mission_stop();
        self.authority_stop();
        self.st.stopped_at = Some(rfc3339(self.now));
        self.stop_waiting_trials();
        let ids: Vec<String> = self
            .st
            .actions
            .iter()
            .filter(|(_, a)| matches!(a["status"].as_str(), Some("awaiting-approval" | "approved")))
            .map(|(k, _)| k.clone())
            .collect();
        for id in ids {
            self.set_action(&id, "cancelled", None);
        }
        // Running work stops at its next safe point where it can (Part 6, Section 6).
        let running: Vec<String> = self
            .st
            .actions
            .iter()
            .filter(|(_, a)| a["status"] == "running" && a["cancellable"] == true)
            .map(|(k, _)| k.clone())
            .collect();
        for id in running {
            self.set_action(&id, "cancelling", None);
        }
        self.record("tending.stopped", "tending", "warning", None, "Autonomous action stopped");
        self.stop_trials();
        self.dirty = true;
    }

    /// How the gate sees an operation: refused before anyone is asked, free
    /// of the gate, or checked with its risk. Schedules use it too, for the
    /// operation they hold, as their author (API Standard 6.3).
    pub(crate) fn operation_gate(&mut self, id: &str, params: &[(String, String)], req: &Request) -> Gate {
        let gate = self.operation_gate_inner(id, params, req);
        // A claimed profile makes some operations always hazardous, so
        // physical: armed, then fired, never automatic (Part 8, Section 3
        // rule 2.3). It only raises a risk; a request that only lowers risk
        // stays free.
        if !self.profiles.hazardous(id) || lowers_risk(id, params, &req.body) {
            return gate;
        }
        let op_risk = self.index.iter().find(|o| o.id == id).map_or_else(String::new, |o| o.risk.clone());
        match gate {
            Gate::Refuse(step) => Gate::Refuse(step),
            Gate::Free | Gate::Check { .. } => {
                if let Err(step) = self.lockout_refusal(id != "deletePermitsId") {
                    return Gate::Refuse(step);
                }
                Gate::Check { risk: Risk::Hazardous, physical: true, allow: false, op_risk }
            }
        }
    }

    fn operation_gate_inner(&mut self, id: &str, params: &[(String, String)], req: &Request) -> Gate {
        let Some(op) = self.index.iter().find(|o| o.id == id) else { return Gate::Free };
        // A Proposal's change is gated as the Trial's first Action, not here (Core Standard 7.3).
        if id == "postTendingProposals" {
            return Gate::Free;
        }
        // The claim code is the proof: a claim runs at once (13.2 rule 8.1).
        if matches!(id, "postProvisioningClaim" | "postProvisioningClaimStart" | "postProvisioningClaimFinish") {
            return Gate::Free;
        }
        if !matches!(op.risk.as_str(), "write" | "destructive" | "hazardous" | "per-item")
            || !op.path.iter().any(|s| {
                matches!(
                    s.as_str(),
                    "tending"
                        | "properties"
                        | "custom"
                        | "lifecycle"
                        | "brain"
                        | "authority"
                        | "safety"
                        | "missions"
                        | "motion"
                        | "zones"
                        | "maps"
                        | "localization"
                        | "tools"
                        | "power"
                        | "redundancy"
                        | "recorder"
                        | "operator"
                        | "permits"
                        | "presence"
                        | "config"
                        | "diagnostics"
                        | "software"
                        | "artifacts"
                        | "schedules"
                        | "valve"
                        | "consents"
                        | "data"
                        | "ai"
                        | "memory"
                        | "evolution"
                        | "security"
                        | "provisioning"
                        | "peers"
                        | "native"
                        | "access"
                        | "mutes"
                        | "monitoring"
                        | "components"
                        // Connected writes on alerts and subscriptions are gated too
                        // (HC 6.2.4(2), HC 14.5.1(2): their Risk is `write`).
                        | "arrhythmias"
                        | "subscriptions"
                )
            })
        {
            return Gate::Free;
        }
        // per-item: the item decides; what is not raised below is a write.
        let mut risk = if op.risk == "per-item" { Risk::Write } else { Risk::parse(&op.risk) };
        let op_risk = op.risk.clone();
        let raw: Value = serde_json::from_slice(&req.body).unwrap_or(json!({}));
        let body = without_proof(&raw);
        let mut allow = self.allowlisted(id, req.caller.kind, &Value::Null, core::slice::from_ref(&body));
        let mut physical = false;
        // Control of the machine (13.2 rule 24): the holder's own requests
        // need no approval; a claim is checked before anyone is asked, and a
        // lease is destructive.
        if matches!(
            id,
            "postAuthorityRenew" | "postAuthorityHandover" | "postAuthorityRelease" | "postAuthorityReclaim"
        ) {
            return Gate::Free;
        }
        // Machine modules (13.2 rule 27): lockouts, control and expiry,
        // loosening zones and raising limits, hazardous when the situation says.
        if crate::machine::module_of(id).is_some() {
            match self.machine_gate(id, params, &body, req) {
                Err(step) => return Gate::Refuse(step),
                Ok(None) => return Gate::Free,
                Ok(Some((r, p))) => {
                    risk = r;
                    physical = p;
                    allow = false;
                }
            }
        }
        // A mission is checked whole before anyone is asked (13.2 rule 26.2).
        if id == "postMissions" {
            // Only a person uploads a pre-approved hazardous step (13.2 rule 26.9.1).
            let preapproved = body["steps"].as_array().is_some_and(|s| s.iter().any(|x| x["preapproved"] == true));
            if preapproved && req.caller.kind != Kind::Human {
                return Gate::Refuse(fail(
                    403,
                    "capability-not-allowed",
                    "Only a person uploads a mission with a pre-approved hazardous step",
                ));
            }
            match self.mission_check(&body) {
                Err(e) => return Gate::Refuse(fail(400, "invalid-request", &e)),
                Ok(m) => physical = m["_physical"] == true,
            }
            allow = false;
        }
        // Pause and abort are free; resume after a long pause is destructive (13.2 rule 26.5).
        if id == "controlMission" {
            let mid = params.iter().find(|(k, _)| k == "id").map_or("", |(_, v)| v.as_str());
            let control = params.iter().find(|(k, _)| k == "control").map_or("", |(_, v)| v.as_str());
            match self.mission_control_risk(mid, control) {
                Err(step) => return Gate::Refuse(step),
                Ok(None) => return Gate::Free,
                Ok(Some(r)) => risk = r,
            }
            allow = false;
        }
        // Releasing a stop is hazardous, and never touches the safety
        // system's own stops (13.2 rule 25.3).
        if id == "postSafetyRelease" {
            if let Some(why) = self.release_refusal() {
                return Gate::Refuse(fail(409, "conflict", why));
            }
            physical = true;
            allow = false;
        }
        if id == "postAuthorityClaim" {
            match self.claim_check(&body, &req.caller) {
                Err((s, c, d)) => return Gate::Refuse(fail(s, c, &d)),
                Ok(false) => return Gate::Free,
                Ok(true) => {
                    risk = Risk::Destructive;
                    allow = false;
                }
            }
        }
        // A configuration change is checked in full before anyone is asked
        // to approve it. An allowlist entry names it as "METHOD /path", and
        // its envelope bounds each setting (API Standard 6.3, 13.2 rule 2).
        if matches!(id, "patchConfig" | "postConfigRollback") {
            let candidate = match self.config_candidate(id, &body, req.caller.clearance) {
                Ok(c) => c,
                Err(step) => return Gate::Refuse(step),
            };
            let target = format!("{} {}", req.method.to_ascii_uppercase(), canonical_path(&req.path));
            let current = self.current_config();
            allow |= self.allowlisted(&target, req.caller.kind, &current, core::slice::from_ref(&candidate));
        }
        // A self-test takes its risk from the test (API Standard 13.2 rule 5).
        if id == "postDiagnosticsTest" {
            let test = params.iter().find(|(k, _)| k == "test").map_or("", |(_, v)| v.as_str());
            match self.test_refusal(test, &body) {
                Err(step) => return Gate::Refuse(step),
                Ok(def) if def["disruptive"] != true => return Gate::Free,
                Ok(_) => {}
            }
            let target = format!("POST {}", canonical_path(&req.path));
            allow |= self.allowlisted(&target, req.caller.kind, &Value::Null, core::slice::from_ref(&body));
        }
        if id == "putTendingAutonomy" {
            // Checked before anyone is asked to approve it.
            let Some(max) = body["max"].as_u64().filter(|m| *m <= 5) else {
                return Gate::Refuse(fail(400, "invalid-request", "max must be a whole number from 0 to 5"));
            };
            // Lowering is free: to 2 or below it is Stop (API Standard 13.4).
            // The same max while stopped starts the system again, which is
            // raising.
            let again = u8::try_from(max).is_ok_and(|m| self.starts_again(m));
            if max <= u64::from(self.st.max) && !again {
                return Gate::Free;
            }
            if !req.caller.has("heart.admin") {
                return Gate::Refuse(fail(403, "insufficient-clearance", "Raising autonomy also needs heart.admin"));
            }
            // Raising autonomy changes what may happen later without a
            // person, so it is destructive.
            risk = Risk::Destructive;
        }
        // A person writing a physical property proves presence, as for any
        // physical action (API Standard 6.3).
        if id == "putPropertiesName" {
            let name = params.iter().find(|(k, _)| k == "name").map_or("", |(_, v)| v.as_str());
            if let Some(step) = self.property_refusal(name, req.caller.clearance) {
                return Gate::Refuse(step);
            }
            // One value, one target (6.3): only the entry property:<name>
            // covers it, with `value` measured from the last known value.
            physical = self.property_physical(name);
            // Only the control holder may write it (13.2 rule 24.1), checked
            // before anyone is asked.
            if self.property_needs_control(name) {
                if let Err((s, c, d)) = self.control_for(&req.caller) {
                    return Gate::Refuse(fail(s, c, &d));
                }
                if let Err(step) = self.control_timing(false) {
                    return Gate::Refuse(step);
                }
            }
            let target = crate::core_impl::property_target(name);
            let previous = self.st.last_args.get(&target).cloned().unwrap_or(Value::Null);
            let value = json!({"value": body.get("value").cloned().unwrap_or(Value::Null)});
            allow = self.allowlisted(&target, req.caller.kind, &previous, core::slice::from_ref(&value));
        }
        // A lifecycle request is checked before anyone is asked to approve
        // it, and takes its risk from the request (API Standard 13.2 rule 3).
        if id == "postLifecycleOperation" {
            let op = params.iter().find(|(k, _)| k == "operation").map_or("", |(_, v)| v.as_str());
            if let Err(step) = self.lifecycle_refusal(op, &body) {
                return Gate::Refuse(step);
            }
            risk = crate::lifecycle::risk(op, &body, &self.cfg.card);
            // With delaySec it creates a schedule, which no allowlist covers (13.2 rule 17).
            if body.get("delaySec").and_then(Value::as_u64).unwrap_or(0) > 0 {
                allow = false;
            }
        }
        // The brain switch: restoring raises autonomy, so it is destructive
        // and is checked before anyone is asked. Auto mode on is destructive;
        // off only lowers risk, so it runs at once (API Standard 7.4).
        // A Lift: one that needs no owner runs at once; one that needs the
        // owner is destructive, asked only by a person, and approved with
        // proof of presence over this Lift (API Standard 7.4 rule 13).
        if id == "postBrainLift" {
            let mut lift = body.clone();
            if let Some(m) = lift.as_object_mut() {
                m.remove("actionId");
                m.remove("presence");
            }
            match self.brain_lift_needs_owner(&lift) {
                Err((status, code, detail, _)) => return Gate::Refuse(fail(status, code, &detail)),
                Ok(false) => return Gate::Free,
                Ok(true) => {
                    // The owner's part: the owner, present (7.4 rule 13).
                    if let Some(step) = self.owner_part_refusal(req) {
                        return Gate::Refuse(step);
                    }
                }
            }
        }
        if id == "putBrainOffline" {
            if !body.is_object()
                || body.as_object().is_some_and(|m| m.keys().any(|k| !matches!(k.as_str(), "enabled" | "maxSec")))
                || !body["enabled"].is_boolean()
            {
                return Gate::Refuse(fail(400, "invalid-request", "Send {\"enabled\": true or false, \"maxSec\"?}"));
            }
            if body["enabled"] == false {
                return Gate::Free;
            }
            if !req.caller.has("heart.admin") {
                return Gate::Refuse(fail(
                    403,
                    "insufficient-clearance",
                    "Turning auto mode on also needs heart.admin",
                ));
            }
            let cap = self.offline_cap_sec();
            if cap == 0 {
                return Gate::Refuse(fail(409, "conflict", "This system has no auto mode (card.brain.offline.maxSec)"));
            }
            if body["maxSec"].as_u64().is_some_and(|m| m > cap) {
                return Gate::Refuse(fail(422, "out-of-range", "maxSec is above card.brain.offline.maxSec"));
            }
            risk = Risk::Destructive;
        }
        // A Playbook for a hazardous target could never run (6.3 rule 6.1).
        if id == "putTendingRulesId"
            && body.pointer("/then/capability").and_then(Value::as_str).is_some_and(|c| self.target_hazardous(c))
        {
            return Gate::Refuse(fail(400, "invalid-request", "A Playbook can never run a hazardous capability"));
        }
        // Refuse a definition that could never run before asking anyone to
        // approve it.
        if id == "putCustomName" {
            let mut def = body.clone();
            def["name"] = params.iter().find(|(k, _)| k == "name").map_or(Value::Null, |(_, v)| json!(v));
            if let Err(e) = custom::check(&def).and_then(|()| self.check_writes(&def)) {
                return Gate::Refuse(fail(400, "invalid-request", &e));
            }
        }
        // Presence methods are a person's own (API Standard 13.2 rule 13).
        if matches!(id, "postPresenceMethods" | "deletePresenceMethodsId") {
            if req.caller.kind != Kind::Human {
                return Gate::Refuse(fail(403, "capability-not-allowed", "Only a person manages presence methods"));
            }
            if id == "postPresenceMethods" {
                if let Some(step) = self.method_refusal(&body) {
                    return Gate::Refuse(step);
                }
                // The system's first method is proved by presence at the device:
                // the request came through its local interface.
                if self.st.presence_methods.is_empty() && req.caller.local {
                    self.record(
                        "security.presence.local",
                        "security",
                        "warning",
                        None,
                        "First presence method, proved at the device",
                    );
                    return Gate::Free;
                }
            }
        }
        // The software, artifacts and schedules modules check a request whole
        // before anyone is asked to approve it (13.2 rules 4, 16 and 17). A
        // schedule takes the risk of what it schedules, and no allowlist covers it.
        match self.manage_gate(id, params, &body, req) {
            Err(step) => return Gate::Refuse(step),
            Ok(Some((r, p))) => {
                risk = r;
                physical = p;
                allow = false;
            }
            Ok(None) => {}
        }
        // The privacy, ai, memory and evolving modules check a request whole
        // before anyone is asked. Loosening the Valve policy is destructive,
        // and no allowlist covers it (6.3, 13.2 rule 6).
        match self.rights_gate(id, params, &body, req) {
            Err(step) => return Gate::Refuse(step),
            Ok(Some(r)) => {
                risk = r;
                allow = false;
            }
            Ok(None) => {}
        }
        // Keys, owners, peers, raw access and the allowlist change authority
        // or reach past the definitions, so no allowlist covers them.
        if matches!(
            id,
            "postSecurityRotate"
                | "postProvisioningTransfer"
                | "postProvisioningRelease"
                | "putPeersId"
                | "deletePeersId"
                | "postNativeProtocol"
                | "putTendingAllowlist"
                | "putTendingAllowlistTarget"
                | "deleteTendingAllowlistTarget"
        ) {
            allow = false;
            match self.trust_gate(id, params, &body, &raw, req) {
                Err(step) => return Gate::Refuse(step),
                Ok(Some(r)) => risk = r,
                Ok(None) => {}
            }
        }
        // A mute, a service record, the update policy, and a move to another
        // Hub or Command Center are checked whole before anyone is asked.
        // Widening the policy and moving are authority changes, which no
        // allowlist covers (13.2 rules 4.7, 14, 22 and 23; 7.4 rule 18).
        if matches!(id, "postMutes" | "deleteMutesId") {
            let mute = params.iter().find(|(k, _)| k == "id").map_or("", |(_, v)| v.as_str());
            if let Err(step) = self.mutes_gate(id, mute, &body) {
                return Gate::Refuse(step);
            }
        }
        if id == "postComponentsIdService" {
            let component = params.iter().find(|(k, _)| k == "id").map_or("", |(_, v)| v.as_str());
            if let Err(step) = self.service_gate(component, &body) {
                return Gate::Refuse(step);
            }
        }
        if id == "putSoftwarePolicy" {
            allow = false;
            match self.policy_gate(&body) {
                Err(step) => return Gate::Refuse(step),
                Ok(r) => risk = r,
            }
        }
        if matches!(id, "putMonitoring" | "putBrainCommandCenter") {
            allow = false;
            if let Err(step) = self.move_gate(id, &body, req) {
                return Gate::Refuse(step);
            }
        }
        // Who may call the system: widening a grant is an authority change,
        // so destructive; narrowing or removing is a write (13.2 rule 21).
        if matches!(id, "putAccessGrantsPrincipal" | "deleteAccessGrantsPrincipal") {
            allow = false;
            let principal = params.iter().find(|(k, _)| k == "principal").map_or("", |(_, v)| v.as_str());
            match self.access_gate(id, principal, &body, req) {
                Err(step) => return Gate::Refuse(step),
                Ok(Some(r)) => risk = r,
                Ok(None) => risk = Risk::Write,
            }
        }
        // While a lockout is in place nothing physical runs (13.2 rule 27.9),
        // except its removal by the person who placed it.
        if let Err(step) = self.lockout_refusal(physical && id != "deletePermitsId") {
            return Gate::Refuse(step);
        }
        Gate::Check { risk, physical, allow, op_risk }
    }

    /// HC 16.15.2(5) (owner decision 9 Dec 2026): on a system with the `brain`
    /// module, while it is brainless or Stop is in force, every `ai` request
    /// whose risk is not `read` is refused with `409 autonomy-stopped`, with
    /// one `detail` whatever the reason, so the reply does not say which.
    pub(crate) fn ai_cut_refusal(&self) -> Option<Step> {
        if !self.module_on("brain") {
            return None;
        }
        if self.brain_state() == "brainless" || self.st.stopped_at.is_some() {
            return Some(fail(409, "autonomy-stopped", AI_STOPPED));
        }
        None
    }

    fn gate_operation(&mut self, id: &str, params: &[(String, String)], req: &Request) -> Option<Step> {
        let (risk, physical, allow, op_risk) = match self.operation_gate(id, params, req) {
            Gate::Refuse(step) => return Some(step),
            Gate::Free => return None,
            Gate::Check { risk, physical, allow, op_risk } => (risk, physical, allow, op_risk),
        };
        // Every AI-initiated call, not only tool calls (owner decision 9 Dec 2026).
        if req.caller.kind == Kind::Ai && risk != Risk::Read && !lowers_risk(id, params, &req.body) {
            if let Some(step) = self.ai_cut_refusal() {
                return Some(step);
            }
        }
        // Under a profile with `expiringCommands: physical`, every physical
        // request carries Heart-Valid-Until (Part 8, Section 3 rule 2.4). A
        // mission's steps carry their own validForSec instead.
        if physical && id != "postMissions" && self.profiles.expiring_physical() {
            if let Err(step) = self.control_timing(risk == Risk::Hazardous) {
                return Some(step);
            }
        }
        let raw: Value = serde_json::from_slice(&req.body).unwrap_or(json!({}));
        let mut body = without_proof(&raw);
        // A property's value has the arguments {"value"} by every route (6.3).
        if id == "putPropertiesName" {
            body = json!({"value": raw.get("value").cloned().unwrap_or(Value::Null)});
        }
        match self.gate_for(risk, physical, req.caller.kind, allow) {
            Decision::Run => {
                // A person's physical change inside the human envelope (6.3).
                if physical && allow && req.caller.kind == Kind::Human && id == "putPropertiesName" {
                    if let Some((_, name)) = params.iter().find(|(k, _)| k == "name") {
                        self.human_envelope_used(&crate::core_impl::property_target(name));
                    }
                }
                None
            }
            Decision::Refused => Some(fail(409, "autonomy-stopped", "Autonomous action is stopped")),
            Decision::Never => Some(fail(403, "capability-not-allowed", "A hazardous Action is never automatic")),
            decision @ (Decision::RunConfirmed | Decision::Approval) => {
                let chosen = match self.claim_id(&raw) {
                    Ok(c) => c,
                    Err(step) => return Some(step),
                };
                let mut operation = format!("{} {}", req.method.to_ascii_uppercase(), canonical_path(&req.path));
                // Every route to a property's value has one operation (6.3).
                if id == "putPropertiesName" {
                    if let Some((_, name)) = params.iter().find(|(k, _)| k == "name") {
                        operation = crate::core_impl::property_operation(name);
                    }
                }
                // A person's own request runs at once with proof of presence for
                // its digest, sent with the request (API Standard 6.3, rule 3).
                // Adopting a Playbook: the entry it installs is part of what
                // the person approves (Core Standard 7.6, rule 5).
                let entry = if id == "putTendingRulesId" { self.adoption_entry(params, &body) } else { None };
                let proved = match self.proof_for(
                    decision,
                    req,
                    chosen.as_deref(),
                    "operation",
                    &operation,
                    &body,
                    physical,
                    entry.as_ref(),
                ) {
                    Ok(p) => p,
                    Err(step) => return Some(step),
                };
                let id = id.to_string();
                // A per-item operation records the risk its request was given.
                let risk = match risk {
                    Risk::Destructive | Risk::Hazardous => risk.name().to_string(),
                    _ if op_risk == "per-item" => "write".to_string(),
                    _ => op_risk,
                };
                let action = self.new_action_as(
                    chosen,
                    &id,
                    &risk,
                    json!({"kind": req.caller.kind.as_str(), "id": req.caller.principal}),
                    body,
                );
                self.as_operation(&action, &operation);
                // What the initiator could see and do: a schedule it creates keeps them.
                if let Some(a) = self.st.actions.get_mut(&action) {
                    if let Some(e) = entry {
                        a["allowlistEntry"] = e;
                    }
                    a["_scopes"] = json!(req.caller.scopes);
                    a["_clearance"] = json!(req.caller.clearance.as_str());
                }
                if physical {
                    if let Some(a) = self.st.actions.get_mut(&action) {
                        a["physical"] = json!(true);
                    }
                }
                let mut stored = json!({"id": id, "params": params.iter().map(|(k, v)| json!([k, v])).collect::<Vec<_>>(),
                    "body": String::from_utf8_lossy(&req.body)});
                // A claim, and a write that needs control, run as the one who
                // asked, under the control they had (13.2 rule 24.1).
                let control_write = id == "putPropertiesName"
                    && params.iter().any(|(k, v)| k == "name" && self.property_needs_control(v));
                // A Connected write on an alert or a subscription runs as the one who
                // asked, whoever approves it: the subscription is theirs and filtered
                // at their clearance (HC 6.2.4(2); Part 5).
                let connected = matches!(
                    id.as_str(),
                    "postArrhythmias"
                        | "patchArrhythmia"
                        | "createSubscription"
                        | "patchSubscriptionsId"
                        | "deleteSubscription"
                );
                if id == "postAuthorityClaim" || control_write || connected {
                    stored["caller"] = serde_json::to_value(&req.caller).unwrap_or(Value::Null);
                }
                if control_write {
                    if let (Ok(epoch), Some(a)) = (self.control_for(&req.caller), self.st.actions.get_mut(&action)) {
                        a["_control"] = json!(epoch);
                    }
                }
                if let Proof::Fleet(record) = &proved {
                    if let Some(a) = self.st.actions.get_mut(&action) {
                        a["decision"] = record.clone();
                    }
                }
                if proved == Proof::Button {
                    stored["caller"] = serde_json::to_value(&req.caller).unwrap_or(Value::Null);
                    self.st.requests.insert(action.clone(), stored);
                    self.set_action(&action, "awaiting-approval", None);
                    self.await_button(&action);
                    return Some(self.reply_action_at(&action, req.caller.clearance, 202));
                }
                if proved != Proof::None {
                    self.set_digest(&action);
                    // A hazardous request is armed by the proof, and fired later (6.3 rule 6.2).
                    if risk == "hazardous" {
                        self.st.requests.insert(action.clone(), stored);
                        return Some(self.begin_arm(&action, req.caller.principal.clone(), req.caller.clearance));
                    }
                    self.set_action(&action, "approved", None);
                    return Some(self.run_operation(&action, &stored, req.caller.clone()));
                }
                self.st.requests.insert(action.clone(), stored);
                self.set_action(&action, "awaiting-approval", None);
                Some(self.reply_action_at(&action, req.caller.clearance, 202))
            }
        }
    }

    /// Why `req` cannot give the owner's part (API Standard 7.4 rules 13 and
    /// 18): only a `human` holding the `owner` role, with a passkey
    /// (`webauthn`) or the machine's own presence control (`device-button`).
    /// On a system that holds no access grants, a person with `heart.admin`
    /// stands for the owner: such a system has no roles to tell them apart.
    pub(crate) fn owner_part_refusal(&self, req: &Request) -> Option<Step> {
        if !self.is_owner(&req.caller) {
            return Some(fail(
                403,
                "capability-not-allowed",
                "Only the owner, a person holding the owner role, gives the owner's part",
            ));
        }
        let raw: Value = serde_json::from_slice(&req.body).unwrap_or(Value::Null);
        match raw.pointer("/presence/method").and_then(Value::as_str) {
            None | Some("webauthn" | "device-button") => None,
            Some(_) => Some(fail(
                403,
                "presence-invalid",
                "The owner's part needs a passkey or the machine's presence control",
            )),
        }
    }

    /// The Action ID the client chose, if any. One already used is refused
    /// with `409 conflict` (API Standard 6.3, rule 1).
    fn claim_id(&self, body: &Value) -> Result<Option<String>, Step> {
        let Some(id) = body.get("actionId").and_then(Value::as_str) else {
            return Ok(None);
        };
        if !is_uuid(id) {
            return Err(fail(400, "invalid-request", "actionId must be a UUID"));
        }
        let id = id.to_ascii_lowercase();
        if self.st.actions.contains_key(&id) || self.st.requests.contains_key(&id) {
            return Err(fail(409, "conflict", "This actionId was already used"));
        }
        Ok(Some(id))
    }

    /// Whether a person proved presence, with the request, for the Action it
    /// is about to create. Only a person's own destructive or physical request
    /// (`RunConfirmed`) can run this way. A proof for any other digest is
    /// refused with `403 presence-invalid`.
    #[allow(clippy::too_many_arguments)]
    fn proof_for(
        &self,
        decision: Decision,
        req: &Request,
        chosen: Option<&str>,
        field: &str,
        target: &str,
        arguments: &Value,
        physical: bool,
        allowlist_entry: Option<&Value>,
    ) -> Result<Proof, Step> {
        // A fleet approval the pinned Gateway signed stands where a person's
        // approval would, for any initiator (API Standard 13.3). It is
        // checked whenever it is sent.
        let raw: Value = serde_json::from_slice(&req.body).unwrap_or(Value::Null);
        if raw["presence"]["method"] == "fleet" {
            let Some(id) = chosen else { return Ok(Proof::None) };
            let record = self.fleet_approval(&raw["presence"], id, req, &without_proof(&raw), physical)?;
            return Ok(if matches!(decision, Decision::RunConfirmed | Decision::Approval) {
                Proof::Fleet(record)
            } else {
                Proof::None
            });
        }
        // The device's own button: no proof travels; a press on the device
        // within the window proves a person is there (6.3, `device-button`).
        if raw["presence"]["method"] == "device-button" {
            if !self.button_offered() {
                return Err(fail(
                    403,
                    "presence-invalid",
                    "This system has no presence button (card.presence.methods)",
                ));
            }
            if chosen.is_none() {
                return Err(fail(400, "invalid-request", "presence needs actionId"));
            }
            if decision != Decision::RunConfirmed || req.caller.kind != Kind::Human {
                return Ok(Proof::None);
            }
            if self.button_waiting().is_some() {
                return Err(fail(
                    409,
                    "conflict",
                    "Another Action is waiting for the button: press it or let its window pass",
                ));
            }
            return Ok(Proof::Button);
        }
        let (Some(proved), Some(id)) = (req.caller.presence.as_deref(), chosen) else {
            return Ok(Proof::None);
        };
        if decision != Decision::RunConfirmed || req.caller.kind != Kind::Human {
            return Ok(Proof::None);
        }
        let system = self.cfg.card["system"]["id"].clone();
        let mut draft = json!({"id": id, "arguments": arguments, "physical": physical});
        draft[field] = json!(target);
        if let Some(e) = allowlist_entry {
            draft["allowlistEntry"] = e.clone();
        }
        let digest = action_digest(&system, &draft);
        if !proved.split(',').any(|d| d == digest) {
            return Err(fail(403, "presence-invalid", "The proof of presence is for a different Action"));
        }
        Ok(Proof::Person)
    }

    /// The allowlist entry a `PUT /heart/v1/tending/rules/{id}` body would
    /// install: `None` unless it adopts a Playbook that gets one.
    fn adoption_entry(&self, params: &[(String, String)], body: &Value) -> Option<Value> {
        let mut rule = body.clone();
        if !rule.is_object() {
            return None;
        }
        rule["id"] = json!(params.iter().find(|(k, _)| k == "id").map_or("", |(_, v)| v.as_str()));
        crate::core_impl::normalize_rule(&mut rule);
        if rule["status"] != "adopted" {
            return None;
        }
        self.playbook_entry(&rule)
    }

    pub(crate) fn set_digest(&mut self, action: &str) {
        let system = self.cfg.card["system"]["id"].clone();
        if let Some(a) = self.st.actions.get_mut(action) {
            a["digest"] = json!(action_digest(&system, a));
        }
    }

    pub(crate) fn reply(&mut self, msg: &Value, clearance: Level) -> Step {
        let view = self.view(msg, clearance);
        done(finish(200, CLOUDEVENT, view.to_string().into_bytes()))
    }

    fn reply_card(&mut self, clearance: Level) -> Step {
        let view = self.card_view(clearance);
        done(finish(200, CLOUDEVENT, view.to_string().into_bytes()))
    }

    /// The Card the system sends its Command Center at hello and in a
    /// renewal whenever it changed (HEART Command Center 1.0, Section 2):
    /// the Card itself, as an `internal` reader sees it, holding the facts
    /// every cut scope is matched against (API Standard 7.4 rule 9.2).
    pub fn card_for_command_center(&mut self) -> Value {
        self.card_view(Level::Internal)["data"].clone()
    }

    /// The Card as a caller with this clearance sees it.
    pub(crate) fn card_view(&mut self, clearance: Level) -> Value {
        let mut data = self.cfg.card.clone();
        if let Value::Array(items) = &mut data["capabilities"] {
            items.clear();
        }
        data["capabilities"] = Value::Array(self.capabilities());
        data["heartVersion"] = json!(env!("CARGO_PKG_VERSION"));
        let msg = self.envelope("heart.card", data);
        self.view(&msg, clearance)
    }

    pub(crate) fn stream_allowed(&self, stream: &str, clearance: Level) -> bool {
        let need = self.cfg.card["shares"][stream].as_str().and_then(Level::parse).unwrap_or(Level::Internal);
        need <= clearance
    }

    fn rhythm(&mut self, req: &Request) -> Step {
        let clearance = req.caller.clearance;
        if !self.stream_allowed("rhythm", clearance) {
            return fail(403, "insufficient-clearance", "Reading rhythm requires internal clearance");
        }
        let cursor = req.param("cursor").and_then(|c| c.parse().ok());
        let category = req.param("category").map(ToString::to_string);
        let floor = req.param("minSeverity").map_or(0, severity_rank);
        let since = req.param("since").map(ToString::to_string);
        let (items, next, gap) = self.st.rhythm.after(cursor, limit(req));
        let items: Vec<Value> = items
            .into_iter()
            .filter(|m| category.as_ref().is_none_or(|c| m["data"]["category"] == c.as_str()))
            .filter(|m| severity_rank(m["data"]["severity"].as_str().unwrap_or("")) >= floor)
            .filter(|m| since.as_ref().is_none_or(|s| m["time"].as_str().unwrap_or("") >= s.as_str()))
            // A tool-call record is `internal` or higher, whole (HC 16.15.2(6)(a)).
            .filter(|m| clearance >= event_floor(m))
            .map(|m| self.view(m, clearance))
            .collect();
        json_reply(200, &json!({"items": items, "nextCursor": next, "gap": gap}))
    }

    fn list_alerts(&mut self, req: &Request) -> Step {
        let clearance = req.caller.clearance;
        let status = req.param("status").map(ToString::to_string);
        let floor = req.param("minSeverity").map_or(0, severity_rank);
        let picked: Vec<Value> = self
            .st
            .arrhythmias
            .values()
            .filter(|a| status.as_ref().is_none_or(|s| a["status"] == s.as_str()))
            .filter(|a| severity_rank(a["severity"].as_str().unwrap_or("")) >= floor)
            .cloned()
            .collect();
        let (picked, next) = match newest_first(picked, "detectedAt", req) {
            Ok(page) => page,
            Err(step) => return step,
        };
        let items: Vec<Value> = picked
            .into_iter()
            .map(|mut a| {
                strip_internal(&mut a);
                let m = self.envelope("heart.arrhythmia", a);
                self.view(&m, clearance)
            })
            .collect();
        json_reply(200, &json!({"items": items, "nextCursor": next}))
    }

    /// Sets `silencedUntil` on the unresolved alerts with this code (or
    /// every code), or removes it when they are no longer muted.
    pub(crate) fn mark_silenced(&mut self, code: Option<&str>) {
        let now: Vec<(String, Option<String>)> = self
            .st
            .arrhythmias
            .iter()
            .filter(|(_, a)| a["status"] != "resolved" && code.is_none_or(|c| a["code"] == c))
            .map(|(k, a)| {
                let until =
                    self.muted_until(&text(a, "code"), a["component"].as_str(), a["severity"].as_str().unwrap_or(""));
                (k.clone(), until.map(rfc3339))
            })
            .collect();
        for (id, until) in now {
            let Some(a) = self.st.arrhythmias.get_mut(&id) else { continue };
            match (&until, a.as_object_mut()) {
                (Some(t), _) => a["silencedUntil"] = json!(t),
                (None, Some(m)) => {
                    m.remove("silencedUntil");
                }
                (None, None) => {}
            }
        }
    }

    fn reply_alert(&mut self, id: &str, clearance: Level) -> Step {
        let Some(mut data) = self.st.arrhythmias.get(id).cloned() else {
            return fail(404, "not-found", "No such alert");
        };
        strip_internal(&mut data);
        let msg = self.envelope("heart.arrhythmia", data);
        self.reply(&msg, clearance)
    }

    /// Checks a `PATCH /arrhythmias/{id}` (API Standard 5.1) against the alert
    /// as it is, and gives the change it makes: the status to set, if it
    /// changes, and the silence, where `Some(None)` ends it. Nothing is changed.
    #[allow(clippy::option_option)]
    fn alert_patch(&self, id: &str, body: &Value) -> Result<(Option<&'static str>, Option<Option<u64>>), Step> {
        let Some(alert) = self.st.arrhythmias.get(id) else {
            return Err(fail(404, "not-found", "No such alert"));
        };
        let Some(fields) = body.as_object() else {
            return Err(fail(400, "invalid-request", "The body must be a JSON Merge Patch object"));
        };
        if let Some(k) = fields.keys().find(|k| !matches!(k.as_str(), "status" | "silencedUntil" | "note")) {
            return Err(fail(
                400,
                "invalid-request",
                &format!("Unknown field {k}: only status, silencedUntil and note"),
            ));
        }
        if body.get("note").is_some_and(|n| !n.as_str().is_some_and(|n| n.chars().count() <= 2000)) {
            return Err(fail(400, "invalid-request", "note is text of at most 2000 characters"));
        }
        // 60 seconds to 30 days ahead; null ends the silence.
        let silence = match body.get("silencedUntil") {
            None => None,
            Some(Value::Null) => Some(None),
            Some(v) => match v.as_str().and_then(crate::time::parse_rfc3339) {
                Some(t) if t >= self.now + 60_000 && t <= self.now + 2_592_000_000 => Some(Some(t)),
                Some(_) => return Err(fail(400, "invalid-request", "silencedUntil is 60 seconds to 30 days ahead")),
                None => return Err(fail(400, "invalid-request", "silencedUntil is a time or null")),
            },
        };
        let current = alert["status"].as_str().unwrap_or("open");
        let status = match body.get("status") {
            None => None,
            Some(s) => match (s.as_str(), current) {
                (Some("acknowledged"), "acknowledged") | (Some("resolved"), "resolved") => None,
                (Some("acknowledged"), "open") => Some("acknowledged"),
                (Some("resolved"), _) => Some("resolved"),
                (Some("acknowledged"), _) => {
                    return Err(fail(409, "conflict", &format!("An alert that is {current} cannot be acknowledged")))
                }
                _ => return Err(fail(400, "invalid-request", "status is acknowledged or resolved")),
            },
        };
        Ok((status, silence))
    }

    fn reply_control(&mut self, clearance: Level) -> Step {
        self.reply_control_view(clearance)
    }

    /// `heart.control`: the mode, and the allowlist the gate uses (Part 6, Section 2.3).
    pub(crate) fn reply_control_view(&mut self, clearance: Level) -> Step {
        let (current, _) = self.autonomy();
        let mut data = json!({"max": self.st.max, "current": current, "mode": self.mode(), "allowlist": self.allowlist_view(),
            "approvalTimeoutSec": self.cfg.approval_timeout_sec.max(60)});
        if let Some(at) = &self.st.stopped_at {
            data["stoppedAt"] = json!(at);
        }
        // Whether fleet approvals from the pinned Gateway cover physical Actions (13.3).
        if self.module("gateway")["key"].is_string() {
            data["fleetPhysical"] = json!(self.module("gateway")["fleetPhysical"] == true);
        }
        let msg = self.envelope("heart.control", data);
        self.reply(&msg, clearance)
    }

    fn inbox(&mut self, body: &Value, req: &Request) -> Step {
        let (Some(id), Some(source), Some(kind)) =
            (body["id"].as_str(), body["source"].as_str(), body["type"].as_str())
        else {
            return fail(400, "invalid-request", "Not a CloudEvent");
        };
        if body["specversion"] != "1.0" {
            return fail(400, "invalid-request", "Not a CloudEvent");
        }
        if let Err(step) = self.peer_inbox(req.caller.principal.as_deref(), kind) {
            return step;
        }
        let key = format!("{source} {id}");
        if !self.st.seen.contains(&key) {
            if self.st.seen.len() >= self.cfg.store_capacity {
                self.st.seen.pop_front();
            }
            self.st.seen.push_back(key);
            let summary = format!("Received {kind} from {source}");
            self.record("circulation.received", "circulation", "info", None, &summary);
            self.remember_received(body);
        }
        done(finish(202, JSON, Vec::new()))
    }

    fn subscribe(&mut self, body: &Value, req: &Request) -> Step {
        let sink = body["sink"].as_str().unwrap_or("");
        let types = body["types"].as_array();
        if !sink.starts_with("https://") || types.is_none_or(|t| t.is_empty()) {
            return fail(400, "invalid-request", "sink must be https and types must not be empty");
        }
        let id = self.uuid();
        let mut sub = json!({"id": id, "sink": sink, "types": body["types"], "status": "pending-validation",
            "createdAt": rfc3339(self.now), "_owner": req.caller.principal, "_clearance": req.caller.clearance.as_str()});
        if let Some(s) = body.get("minSeverity") {
            sub["minSeverity"] = s.clone();
        }
        self.st.subscriptions.insert(id, sub.clone());
        self.dirty = true;
        strip_internal(&mut sub);
        json_reply(201, &sub)
    }

    /// Deleting a custom definition fails its pending Actions: every one not
    /// yet sent (awaiting approval, approved, armed) that targets it, as a
    /// command or as a property write (Part 8, Section 9.5 table; HC 8.9.5(2),
    /// owner decision 9 Dec 2026). A running Action was already sent and ends
    /// as it would.
    fn fail_pending_custom(&mut self, name: &str) {
        let operation = crate::core_impl::property_operation(name);
        let pending: Vec<String> = self
            .st
            .actions
            .iter()
            .filter(|(_, a)| matches!(a["status"].as_str(), Some("awaiting-approval" | "approved" | "armed")))
            .filter(|(_, a)| a["capability"] == name || a["operation"] == operation.as_str())
            .map(|(id, _)| id.clone())
            .collect();
        for id in pending {
            self.st.requests.remove(&id);
            self.set_action(&id, "failed", Some("The custom definition it used was deleted"));
        }
    }

    /// A Connected write (a reported alert, a subscription change) that could
    /// never run is refused before the gate, so it never waits for approval.
    fn connected_refusal(&self, id: &str, item: &str, body: &Value, req: &Request) -> Option<Step> {
        match id {
            "postArrhythmias" => {
                let Some(code) = body["code"].as_str() else {
                    return Some(fail(400, "invalid-request", "code is required: a fault code such as sensors.stuck"));
                };
                if !crate::core_impl::valid_code(code) {
                    return Some(fail(
                        400,
                        "invalid-request",
                        "code must be a fault code: area.problem, a profile or a product code",
                    ));
                }
                if !matches!(body["severity"].as_str().unwrap_or("warning"), "info" | "warning" | "error" | "critical")
                {
                    return Some(fail(400, "invalid-request", "Unknown severity"));
                }
                None
            }
            "createSubscription" => {
                let sink = body["sink"].as_str().unwrap_or("");
                if !sink.starts_with("https://") || body["types"].as_array().is_none_or(|t| t.is_empty()) {
                    return Some(fail(400, "invalid-request", "sink must be https and types must not be empty"));
                }
                None
            }
            "patchSubscriptionsId" | "deleteSubscription" => {
                if self.owned_subscription(item, req).is_none() {
                    return Some(fail(404, "not-found", "No such subscription"));
                }
                if id == "patchSubscriptionsId"
                    && (body.as_object().is_none_or(|m| m.keys().any(|k| k != "paused"))
                        || !body["paused"].is_boolean())
                {
                    return Some(fail(400, "invalid-request", "The body is {\"paused\": true or false}"));
                }
                None
            }
            _ => None,
        }
    }

    fn owned_subscription(&self, id: &str, req: &Request) -> Option<Value> {
        self.st.subscriptions.get(id).filter(|s| s["_owner"].as_str() == req.caller.principal.as_deref()).cloned()
    }

    /// Subscriptions that still need the webhook handshake: `(id, sink)`.
    pub fn pending_subscriptions(&self) -> Vec<(String, String)> {
        self.st
            .subscriptions
            .values()
            .filter(|s| s["status"] == "pending-validation" && s["_validating"].is_null())
            .map(|s| (text(s, "id"), text(s, "sink")))
            .collect()
    }

    /// True while a subscription still wants deliveries: it exists, is not
    /// paused and is not suspended. A failed delivery to one that was
    /// deleted or paused meanwhile is dropped, not retried (HC 4.8.2(4)).
    pub fn subscription_wanted(&self, id: &str) -> bool {
        self.st.subscriptions.get(id).is_some_and(|s| s["paused"] != true && s["status"] != "suspended")
    }

    /// Sets a subscription's status.
    pub fn set_subscription_status(&mut self, id: &str, status: &str) {
        if let Some(s) = self.st.subscriptions.get_mut(id) {
            if status == "validating" {
                s["_validating"] = json!(true);
            } else {
                s["status"] = json!(status);
            }
            self.dirty = true;
        }
    }

    /// Webhook deliveries for one message: `(subscription, sink, filtered message)`.
    pub fn deliveries(&mut self, msg: &Value) -> Vec<(String, String, Value)> {
        let kind = msg["type"].clone();
        let severity = msg["data"]["severity"].as_str().unwrap_or("");
        let subs: Vec<Value> = self
            .st
            .subscriptions
            .values()
            .filter(|s| s["status"] == "active" && s["paused"] != true)
            .filter(|s| s["types"].as_array().is_some_and(|t| t.contains(&kind)))
            .filter(|s| severity_rank(severity) >= s["minSeverity"].as_str().map_or(0, severity_rank))
            .cloned()
            .collect();
        let mut out = Vec::new();
        for s in subs {
            let clearance = s["_clearance"].as_str().and_then(Level::parse).unwrap_or(Level::Public);
            // Private data goes to a subscriber only with consent, where asked (13.2 rule 6).
            let clearance = self.subscriber_clearance(clearance, &text(&s, "sink"));
            if clearance < event_floor(msg) {
                continue;
            }
            let mut view = self.view(msg, clearance);
            let level = view["heartprivacy"].as_str().and_then(Level::parse).unwrap_or(Level::Private);
            // Only receipts about other data, or the record would never end.
            if level > Level::Public && kind != "heart.receipt" {
                let bytes = view.to_string().into_bytes();
                let (_, salt) =
                    self.receipt("subscriber", &text(&s, "sink"), level, "webhook delivery", &bytes, json!([]));
                // The salt travels with the data, as a CloudEvents extension.
                // The commitment covers the message without it.
                view["heartreceiptsalt"] = json!(salt);
            }
            out.push((text(&s, "id"), text(&s, "sink"), view));
        }
        out
    }

    pub(crate) fn property_message(&mut self, name: &str) -> Value {
        let def = self.customs.get(name).cloned().unwrap_or(Value::Null);
        let mut data = json!({"name": name, "privacy": def["privacy"].as_str().unwrap_or("private"),
            "writable": def["writable"] == json!(true)});
        if let Some(u) = def["unit"].as_str() {
            data["unit"] = json!(u);
        }
        if let Some((value, at, good)) = self.properties.get(name) {
            data["value"] = value.clone();
            data["time"] = json!(rfc3339(*at));
            data["quality"] = json!(if *good { "good" } else { "bad" });
        }
        self.envelope("heart.property", data)
    }

    /// Why a property cannot be written by this caller: `404 not-found` for
    /// one that does not exist or is above the caller's clearance, and `409
    /// conflict` for one that is read-only (API Standard 5.6).
    fn property_refusal(&self, name: &str, clearance: Level) -> Option<Step> {
        match self.customs.get(name).filter(|d| d["kind"] == "property") {
            None => Some(fail(404, "not-found", "No such property")),
            Some(d) if level_of(d) > clearance => Some(fail(404, "not-found", "No such property")),
            Some(d) if d["writable"] != json!(true) => Some(fail(409, "conflict", "Property is read-only")),
            Some(_) => None,
        }
    }

    fn write_property(&mut self, name: &str, body: &Value, clearance: Level) -> Step {
        if let Some(step) = self.property_refusal(name, clearance) {
            return step;
        }
        let Some(def) = self.customs.get(name).cloned() else {
            return fail(404, "not-found", "No such property");
        };
        let value = body.get("value").cloned().unwrap_or(Value::Null);
        if let Err(e) = schema::validate(&def["valueSchema"], &value, "value") {
            return fail(400, "invalid-request", &e);
        }
        let native = custom::render(&def["native"], &json!({"value": value}));
        let action = self.current_action.take();
        let token = self.token(Cont::WriteProperty { name: name.to_string(), clearance, action, value });
        Step::Effect { token, effect: Effect::Native { native } }
    }

    pub(crate) fn invoke(&mut self, name: &str, body: &Value, req: &Request, serve: Option<Value>) -> Step {
        let Some(cap) = self.capabilities().into_iter().find(|c| c["name"] == name) else {
            return fail(404, "not-found", "No such capability");
        };
        let caller = &req.caller;
        if level_of(&cap) > caller.clearance {
            return fail(404, "not-found", "No such capability");
        }
        let kind = if serve.is_some() { Kind::Ai } else { caller.kind };
        let allowed = cap["callers"].as_array().map_or(kind == Kind::Human, |c| c.contains(&json!(kind.as_str())));
        if !allowed {
            return fail(403, "capability-not-allowed", "This caller kind may not use this capability");
        }
        let args = body.get("arguments").cloned().unwrap_or(json!({}));
        if let Some(s) = cap.get("inputSchema") {
            if let Err(e) = schema::validate(s, &args, "arguments") {
                return fail(400, "invalid-request", &e);
            }
        }
        // Retries: the same key returns the same Action and never runs twice.
        let key = req.idempotency_key.as_ref().map(|k| format!("{} {k}", caller.principal.as_deref().unwrap_or("")));
        let hash: Option<String> =
            key.as_ref().map(|_| Sha256::digest(&req.body).iter().map(|b| format!("{b:02x}")).collect());
        if serve.is_none() {
            let Some(k) = &key else {
                return fail(400, "invalid-request", "invoke needs an Idempotency-Key");
            };
            if let Some(seen) = self.st.idempotency.get(k).cloned() {
                if seen["hash"].as_str() != hash.as_deref() {
                    return fail(422, "idempotency-conflict", "Key reused with a different body");
                }
                let id = text(&seen, "action");
                return self.reply_action(&id, caller.clearance);
            }
            // Keys are kept 24 hours (HC 4.4.3(5)): with no room, refuse
            // before anything is created.
            if !self.bound_idempotency() {
                return fail(429, "rate-limited", "Too many keyed requests in the last 24 hours; try again later");
            }
        }
        if let Err(e) = self.check_guards(&cap, name) {
            self.record("tending.guard.refused", "tending", "warning", None, &format!("{name}: {e}"));
            return fail(409, "guard-failed", &e);
        }
        // Only the control holder may invoke it (13.2 rule 24.1), checked
        // before anyone is asked and again just before it is sent.
        let control = if self.needs_control(&cap) {
            let mut who = caller.clone();
            who.kind = kind;
            match self.control_for(&who) {
                Ok(epoch) => {
                    // ... and must say until when it is valid (6.3 rule 7.3).
                    if serve.is_none() {
                        let hazardous = self.effective_risk(&cap) == Risk::Hazardous;
                        if let Err(step) = self.control_timing(hazardous) {
                            return step;
                        }
                    }
                    Some(epoch)
                }
                Err((s, c, d)) => return fail(s, c, &d),
            }
        } else {
            None
        };
        // Under a profile with `expiringCommands: physical`, every physical
        // request carries Heart-Valid-Until (Part 8, Section 3 rule 2.4).
        if control.is_none() && serve.is_none() && self.profiles.expiring_physical() {
            let eff = self.effective_risk(&cap);
            if self.cap_physical(&cap) || eff == Risk::Hazardous {
                if let Err(step) = self.control_timing(eff == Risk::Hazardous) {
                    return step;
                }
            }
        }
        if body["dryRun"] == json!(true) {
            let id = self.uuid();
            let would = self.customs.get(name).map(|d| custom::render(&d["native"], &args));
            let data = json!({"id": id, "capability": name, "status": "succeeded", "risk": cap["risk"],
                "createdAt": rfc3339(self.now), "dryRun": true, "result": {"wouldSend": would}});
            let msg = self.envelope("heart.action", data);
            return self.reply(&msg, caller.clearance);
        }
        // Its risk now: raised by riskWhen, never lowered (6.3 rule 6.5).
        let effective = self.effective_risk(&cap);
        let hazardous = effective == Risk::Hazardous;
        let risk = effective.name().to_string();
        // A capability that writes a property is gated, allowlisted and
        // digested as that property's PUT (6.3, "One value, one target").
        let physical = self.cap_physical(&cap) || hazardous;
        let target = self.value_target(name);
        let previous = self.st.last_args.get(&target).cloned().unwrap_or(Value::Null);
        let allow = !hazardous && self.allowlisted(&target, kind, &previous, core::slice::from_ref(&args));
        // After a cut or Stop, no AI acts (HC 16.15.2(5)): refused before the gate.
        if kind == Kind::Ai && effective != Risk::Read {
            if let Some(step) = self.ai_cut_refusal() {
                return step;
            }
        }
        let mut decision = self.gate_for(effective, physical, kind, allow);
        if decision == Decision::Refused {
            return fail(409, "autonomy-stopped", "Autonomous action is stopped");
        }
        if decision == Decision::Never {
            return fail(403, "capability-not-allowed", "A hazardous Action is never automatic");
        }
        if let Err(step) = self.lockout_refusal(physical) {
            return step;
        }
        // Only a qualified person may ask for it (6.3 rule 6.7).
        if let Err(step) = Self::qualified(&cap, caller) {
            return step;
        }
        if decision == Decision::Run && physical && allow && kind == Kind::Human {
            self.human_envelope_used(&target);
        }
        let raw: Value =
            if serve.is_some() { json!({}) } else { serde_json::from_slice(&req.body).unwrap_or(json!({})) };
        let chosen = match self.claim_id(&raw) {
            Ok(c) => c,
            Err(step) => return step,
        };
        // A person's destructive or physical action runs at once only with
        // proof of presence for its digest, in this request (API Standard 6.3).
        let mut proved = false;
        let mut button = false;
        let mut fleet_record = None;
        if serve.is_none() {
            let (field, op) = match cap["writes"].as_str() {
                Some(p) => ("operation", crate::core_impl::property_operation(p)),
                None => ("capability", name.to_string()),
            };
            match self.proof_for(decision, req, chosen.as_deref(), field, &op, &args, physical, None) {
                Ok(Proof::None) => {}
                Ok(Proof::Button) => button = true,
                Ok(p) => {
                    decision = Decision::Run;
                    proved = true;
                    fleet_record = match p {
                        Proof::Fleet(r) => Some(r),
                        _ => None,
                    };
                }
                Err(step) => return step,
            }
        }
        let mut initiator = json!({"kind": kind.as_str()});
        match kind {
            Kind::Ai => initiator["onBehalfOf"] = json!(caller.principal),
            _ => initiator["id"] = json!(caller.principal),
        }
        let action = self.new_action_as(chosen, name, &risk, initiator, args);
        if let (Some(epoch), Some(a)) = (control, self.st.actions.get_mut(&action)) {
            a["_control"] = json!(epoch);
        }
        if physical {
            if let Some(a) = self.st.actions.get_mut(&action) {
                a["physical"] = json!(true);
            }
        }
        if proved {
            self.set_digest(&action);
            if let (Some(r), Some(a)) = (fleet_record, self.st.actions.get_mut(&action)) {
                a["decision"] = r;
            }
        }
        if let Some(k) = key {
            self.bound_idempotency();
            self.st.idempotency.insert(k, json!({"hash": hash, "action": action, "at": self.now}));
        }
        // A person's own hazardous request is armed by its proof, never run
        // in one step (6.3 rule 6.2).
        if hazardous && proved && serve.is_none() {
            return self.begin_arm(&action, caller.principal.clone(), caller.clearance);
        }
        // Interpreted requests read without confirmation, and nothing more.
        if serve.is_some() && Risk::parse(&risk) != Risk::Read {
            decision = Decision::Approval;
        }
        match decision {
            // A person's destructive or physical action sent without proof
            // waits for another person's approval (API Standard 6.3).
            Decision::Approval | Decision::RunConfirmed | Decision::Refused => {
                self.set_action(&action, "awaiting-approval", None);
                if button {
                    self.await_button(&action);
                }
                match serve {
                    Some(intent) => self
                        .serve_reply(&json!({"outcome": "pending-approval", "intent": intent, "actionId": action,
                        "answer": format!("This will run {name} with the values shown. It is waiting for approval.")})),
                    None => self.reply_action_at(&action, caller.clearance, 202),
                }
            }
            _ => self.run_action(&action, serve, caller.clearance),
        }
    }

    /// Makes room for one more key. Keys are kept for at least 24 hours
    /// (HC 4.4.3(5)): only a key older than that is dropped, except on a
    /// Basic device, which may instead keep the keys of at least its last 8
    /// requests (HC 4.4.3(6)). False when there is no room.
    fn bound_idempotency(&mut self) -> bool {
        const DAY_MS: u64 = 86_400_000;
        if self.st.idempotency.len() < self.cfg.store_capacity {
            return true;
        }
        let now = self.now;
        self.st.idempotency.retain(|_, v| now.saturating_sub(v["at"].as_u64().unwrap_or(0)) <= DAY_MS);
        let basic = crate::core_impl::feature_set(&self.cfg.card) == "basic" && self.cfg.store_capacity > 8;
        while self.st.idempotency.len() >= self.cfg.store_capacity {
            if !basic {
                return false;
            }
            let oldest =
                self.st.idempotency.iter().min_by_key(|(_, v)| v["at"].as_u64().unwrap_or(0)).map(|(k, _)| k.clone());
            match oldest {
                Some(k) => {
                    self.st.idempotency.remove(&k);
                }
                None => break,
            }
        }
        self.dirty = true;
        true
    }

    pub(crate) fn check_guards(&mut self, cap: &Value, name: &str) -> Result<(), String> {
        let guards = &cap["guards"];
        if guards.is_null() {
            return Ok(());
        }
        if let Some(states) = guards["whenStates"].as_array() {
            if !states.contains(&json!(self.state_name)) {
                return Err("The system is not in a state that allows this".to_string());
            }
        }
        if let Some(list) = guards["whenStatus"].as_array() {
            if !list.contains(&json!(self.status())) {
                return Err("The system's status does not allow this".to_string());
            }
        }
        if guards["requiresMaintenance"] == json!(true) && self.phase != "maintenance" {
            return Err("This needs maintenance phase".to_string());
        }
        let now = self.now;
        let fired = self.st.fired.entry(name.to_string()).or_default();
        fired.retain(|t| now.saturating_sub(*t) < 3_600_000);
        if let Some(gap) = guards["minIntervalSec"].as_u64() {
            if fired.last().is_some_and(|t| now.saturating_sub(*t) < gap * 1000) {
                return Err("Repeated too soon".to_string());
            }
        }
        if let Some(most) = guards["maxPerHour"].as_u64() {
            if fired.len() as u64 >= most {
                return Err("Hourly limit reached".to_string());
            }
        }
        Ok(())
    }

    pub(crate) fn new_action(&mut self, capability: &str, risk: &str, initiator: Value, args: Value) -> String {
        self.new_action_as(None, capability, risk, initiator, args)
    }

    /// Creates an Action, under the ID the client chose if it chose one.
    pub(crate) fn new_action_as(
        &mut self,
        chosen: Option<String>,
        capability: &str,
        risk: &str,
        initiator: Value,
        args: Value,
    ) -> String {
        while self.st.action_order.len() >= self.cfg.store_capacity {
            match self.st.action_order.iter().position(|id| {
                self.st.actions.get(id).is_none_or(|a| {
                    matches!(
                        a["status"].as_str(),
                        Some("succeeded" | "failed" | "denied" | "refused" | "cancelled" | "expired")
                    )
                })
            }) {
                Some(at) => {
                    if let Some(old) = self.st.action_order.remove(at) {
                        self.st.actions.remove(&old);
                        self.st.requests.remove(&old);
                    }
                }
                None => break,
            }
        }
        let id = chosen.unwrap_or_else(|| self.uuid());
        let at = rfc3339(self.now);
        let mut data = json!({"id": id, "capability": capability, "status": "approved", "risk": risk,
            "createdAt": at, "updatedAt": at, "initiator": initiator, "arguments": args,
            "_expiresMs": self.now + self.cfg.approval_timeout_sec.max(60) * 1000,
            "expiresAt": rfc3339(self.now + self.cfg.approval_timeout_sec.max(60) * 1000)});
        // The property it writes, so the digest names that property's PUT (6.3).
        if let Some(p) = self.writes_of(capability) {
            data["writes"] = json!(p);
            if self.property_physical(&p) {
                data["physical"] = json!(true);
            }
        }
        if let Some(u) = self.req_valid_until {
            data["validUntil"] = json!(rfc3339(u));
            data["_validUntil"] = json!(u);
        }
        self.st.actions.insert(id.clone(), data);
        self.st.action_order.push_back(id.clone());
        self.dirty = true;
        id
    }

    pub(crate) fn set_action(&mut self, id: &str, status: &str, error: Option<&str>) {
        let at = rfc3339(self.now);
        let system = self.cfg.card["system"]["id"].clone();
        if let Some(a) = self.st.actions.get_mut(id) {
            if status == "awaiting-approval" && a.get("digest").is_none() {
                a["digest"] = json!(action_digest(&system, a));
            }
            // When it began to wait: its notification (HC 19.12(1)).
            if status == "awaiting-approval" && a.get("_notifiedMs").is_none() {
                a["_notifiedMs"] = json!(self.now);
            }
            a["status"] = json!(status);
            a["updatedAt"] = json!(at);
            Self::stage(a, status, &at);
            if let Some(e) = error {
                a["error"] = json!(e);
            }
            let mut data = a.clone();
            strip_internal(&mut data);
            let msg = self.envelope("heart.action", data);
            self.outbox.push(msg);
            self.dirty = true;
        }
        self.audit_action(id, status);
        if let Some(trial) = self.trial_of_action(id) {
            self.trial_event(&trial, id, status);
        }
    }

    /// Starts a Tending action from a rule. Runs through the same gate.
    pub(crate) fn tend(&mut self, capability: &str, args: Value, alert: Option<&str>, rule: &Value) -> Option<String> {
        let Some(cap) = self.capabilities().into_iter().find(|c| c["name"] == capability) else {
            self.record("tending.rule.failed", "tending", "warning", None, "A rule names an unknown capability");
            return None;
        };
        // Mode first (Part 6, Section 2.3): observe refuses every non-read Action.
        if self.mode() == "observe" && Risk::parse(&text(&cap, "risk")) != Risk::Read {
            return None;
        }
        if rule["enabled"] != json!(true) || rule["status"] != "adopted" {
            return None;
        }
        if cap["callers"].as_array().is_some_and(|c| !c.contains(&json!("rule"))) || cap["callers"].is_null() {
            self.record("tending.rule.failed", "tending", "warning", None, "A rule may not use this capability");
            return None;
        }
        // A Playbook runs only what a person adopted it to run (API Standard 6.3).
        let adopted = &rule["_adopted"];
        if !adopted["capabilities"].as_array().is_some_and(|c| c.contains(&json!(capability))) {
            self.record("tending.rule.failed", "tending", "warning", None, "A rule may only run what was adopted");
            return None;
        }
        let physical = self.cap_physical(&cap);
        let unadopted_physical = physical && adopted["physical"] != json!(true);
        // A Playbook never reaches a hazardous target (6.3 rule 6.1).
        if self.effective_risk(&cap) == Risk::Hazardous {
            self.record("tending.rule.refused", "tending", "warning", None, "A hazardous Action is never automatic");
            return None;
        }
        let risk = text(&cap, "risk");
        let action = self.new_action(capability, &risk, json!({"kind": "rule", "id": rule["id"]}), args);
        if let Some(a) = self.st.actions.get_mut(&action) {
            a["explanation"] = rule["description"].clone();
            if let Some(alert) = alert {
                a["arrhythmiaId"] = json!(alert);
            }
        }
        if let Some(alert) = alert.and_then(|id| self.st.arrhythmias.get_mut(id)) {
            alert["status"] = json!("tending");
            if let Some(list) = alert["actions"].as_array_mut() {
                list.push(json!(action));
            }
        }
        let target = self.value_target(capability);
        let previous = self.st.last_args.get(&target).cloned().unwrap_or(Value::Null);
        let args_now = self.st.actions.get(&action).map(|a| a["arguments"].clone()).unwrap_or(Value::Null);
        let plan = [args_now];
        // Its own entry, or a person-written one, and never past the
        // Playbook's own envelope (Core Standard 7.6, rule 5).
        let inside_own =
            !rule["envelope"].is_object() || crate::trial::within_envelope(&rule["envelope"], &previous, &plan).is_ok();
        let allow = inside_own && self.rule_allowlisted(rule, &target, &previous, &plan);
        let decision = self.gate_for(Risk::parse(&risk), physical, Kind::Rule, allow);
        if decision != Decision::Run || unadopted_physical {
            self.set_action(&action, "awaiting-approval", None);
            return Some(action);
        }
        if let Step::Effect { token, effect } = self.run_action(&action, None, Level::Private) {
            self.deferred.push((token, effect));
        }
        Some(action)
    }

    /// Sends an Action, after its guards and interlocks. Guards are checked
    /// here, just before sending, whoever asked and however it was approved
    /// (Part 6, Section 9.1): an Action approved later, or the first step of a
    /// Trial, meets the guards as they are at that moment.
    pub(crate) fn run_action(&mut self, id: &str, serve: Option<Value>, clearance: Level) -> Step {
        let name = self.st.actions.get(id).map(|a| text(a, "capability")).unwrap_or_default();
        if let Some(cap) = self.capabilities().into_iter().find(|c| c["name"] == name.as_str()) {
            if let Err(e) = self.check_guards(&cap, &name) {
                self.record("tending.guard.refused", "tending", "warning", None, &format!("{name}: {e}"));
                self.set_action(id, "failed", Some(&e));
                return fail(409, "guard-failed", &e);
            }
        }
        self.next_interlock(id, 0, serve, clearance)
    }

    pub(crate) fn next_interlock(&mut self, id: &str, index: usize, serve: Option<Value>, clearance: Level) -> Step {
        let Some(action) = self.st.actions.get(id).cloned() else {
            return fail(404, "not-found", "No such action");
        };
        let checks = self.checks_for(&action);
        if let Some((rule, code)) = checks.get(index) {
            let code = *code;
            let def = crate::hazard::check_interlock(rule).and_then(|i| {
                let props = || self.customs.iter().filter(|(_, d)| d["kind"] == "property");
                props()
                    .find(|(k, _)| **k == i.property)
                    .or_else(|| props().find(|(k, _)| i.matches(k)))
                    .map(|(k, d)| (k.clone(), d["native"].clone()))
            });
            let Some((property, native)) = def else {
                // A check that cannot be read counts as failed.
                let detail = format!("Could not be checked: {rule}");
                let end = if action["_phase"] == "arm" { "refused" } else { "failed" };
                self.set_action(id, end, Some(&detail));
                self.stage_code(id, code);
                return fail(409, code, &detail);
            };
            let token = self.token(Cont::Interlock { action: id.to_string(), serve, index, property, clearance });
            return Step::Effect { token, effect: Effect::Native { native } };
        }
        // A pre-approved step is checked again once its reads are in: a
        // lockout, a stop, a cut of the brain or a change of what it would
        // send that came while they were read stops it (13.2 rule 26.9).
        if action["_preapproved"] == true {
            if let Some((code, why)) = self.preapproved_refusal(&action) {
                self.st.requests.remove(id);
                self.set_action(id, "failed", Some(&why));
                self.stage_code(id, code);
                self.record(
                    "tending.mission.step",
                    "tending",
                    "warning",
                    None,
                    &format!("Pre-approved step did not fire: 409 {code}"),
                );
                return fail(409, code, &why);
            }
        }
        if action["_phase"] == "arm" {
            return self.arm_now(id, clearance);
        }
        // A mission's request to a machine module runs as the mission (13.2 rule 26.1).
        if let (Some(mid), true) = (action["missionId"].as_str(), action["operation"].is_string()) {
            if let Some(stored) = self.st.requests.remove(id) {
                let caller = self.mission_caller(mid);
                self.set_action(id, "running", None);
                return self.run_operation(id, &stored, caller);
            }
        }
        self.send_action(id, &action, serve, clearance)
    }

    /// An Action whose interlock or precondition was with the host is sent
    /// only if it is still `approved` when the read returns: Stop, a cancel,
    /// a lockout, its expiry or its step's timeout may have ended it
    /// meanwhile (6.3 rules 5 and 7.1; 13.2 rules 26.9 and 27.9). Then
    /// nothing is sent and it keeps the end it was given; one being
    /// cancelled ends `cancelled`.
    fn ended_while_read(&mut self, id: &str, action: &Value) -> Option<Step> {
        match action["status"].as_str() {
            Some("approved") => None,
            Some("cancelling") => {
                self.st.requests.remove(id);
                self.set_action(id, "cancelled", None);
                Some(fail(409, "conflict", "The action was cancelled while its checks were read: nothing was sent"))
            }
            other => {
                Some(fail(409, "conflict", &format!("The action is {}: nothing was sent", other.unwrap_or("gone"))))
            }
        }
    }

    fn send_action(&mut self, id: &str, action: &Value, serve: Option<Value>, clearance: Level) -> Step {
        let name = text(action, "capability");
        // It may have expired while it waited (6.3 rule 7.1).
        if let Err(step) = self.still_valid(id) {
            return step;
        }
        // A lockout may have come while it waited (13.2 rule 27.9).
        if action["physical"] == true && self.locked_out() {
            self.set_action(id, "failed", Some("locked out"));
            return fail(409, "locked-out", "A lockout is in place: nothing physical runs");
        }
        // Control may have changed hands, or its lease ended, since the
        // request was accepted (13.2 rule 24.1).
        if let Some(epoch) = action["_control"].as_u64() {
            if !self.control_still(epoch) {
                let why = "Control of the machine changed or its lease ended before this could run";
                self.set_action(id, "failed", Some(why));
                return fail(409, "not-control-holder", why);
            }
        }
        let args = action["arguments"].clone();
        self.st.fired.entry(name.clone()).or_default().push(self.now);
        self.set_action(id, "running", None);
        let token = self.token(Cont::Invoke { action: id.to_string(), serve, clearance });
        let effect = match self.customs.get(&name) {
            Some(def) => Effect::Native { native: custom::render(&def["native"], &args) },
            None => Effect::Handler { name, arguments: args },
        };
        Step::Effect { token, effect }
    }

    fn decide(&mut self, id: &str, body: &Value, req: &Request) -> Step {
        let Some(action) = self.st.actions.get(id).cloned() else {
            return fail(404, "not-found", "No such action");
        };
        let decision = body["decision"].as_str().unwrap_or("");
        if !matches!(decision, "approve" | "deny" | "cancel") {
            return fail(400, "invalid-request", "decision must be approve, deny or cancel");
        }
        // Cancelling only lowers risk, so it needs no proof and works on
        // approved and running work too, at its next safe point (API Standard 6.3 rule 5).
        // Cancelling, or denying, an armed hazardous Action disarms it (6.3 rule 6.3).
        if matches!(decision, "cancel" | "deny") && action["status"] == "armed" {
            self.st.requests.remove(id);
            if let Some(a) = self.st.actions.get_mut(id) {
                a["decision"] = json!({"decision": decision, "at": rfc3339(self.now), "by": req.caller.principal});
            }
            self.set_action(id, if decision == "cancel" { "cancelled" } else { "denied" }, None);
            return self.reply_action(id, req.caller.clearance);
        }
        // A pre-approved step that has not fired is denied or cancelled at any time (13.2 rule 26.9.4).
        if matches!(decision, "cancel" | "deny") && action["_preapproved"] == true && action["status"] == "approved" {
            self.st.requests.remove(id);
            if let Some(a) = self.st.actions.get_mut(id) {
                a["decision"] = json!({"decision": decision, "at": rfc3339(self.now), "by": req.caller.principal});
            }
            self.set_action(id, if decision == "cancel" { "cancelled" } else { "denied" }, None);
            return self.reply_action(id, req.caller.clearance);
        }
        if decision == "cancel" && action["status"] != "awaiting-approval" {
            return self.cancel_running(id, &action, req);
        }
        if action["status"] != "awaiting-approval" {
            return fail(409, "conflict", "This action is not awaiting a decision");
        }
        if req.caller.kind != Kind::Human {
            return fail(403, "capability-not-allowed", "Only a human may decide");
        }
        // The approver is never the initiator, whatever its kind. A person
        // proves presence for their own request with the request itself, and
        // may still deny or cancel it here (API Standard 6.3).
        let initiator = action.pointer("/initiator/id").and_then(Value::as_str);
        if decision == "approve" && initiator.is_some() && initiator == req.caller.principal.as_deref() {
            return fail(403, "capability-not-allowed", "The approver must not be the initiator");
        }
        // Approving needs proof that a person approved this exact digest. A
        // token alone is not enough, because an AI agent can hold one.
        let proved =
            req.caller.presence.as_deref().is_some_and(|p| p.split(',').any(|d| Some(d) == action["digest"].as_str()));
        if decision == "approve" && !proved {
            // A proof that verified but covers another digest does not verify
            // for this Action: `presence-invalid` (HC 6.3.6(2)(a)). No proof at
            // all, and a `device-button` approval (which carries none), is
            // `presence-required` (HC 6.3.6(2)(d)).
            if req.caller.presence.is_some() {
                return fail(403, "presence-invalid", "The proof of presence is for a different Action");
            }
            return fail(403, "presence-required", "Approving needs proof of presence for this action's digest");
        }
        // A Lift that needs the owner, and a move, are approved by the owner
        // alone (7.4 rules 13 and 18).
        let owners_only = self
            .st
            .requests
            .get(id)
            .is_some_and(|r| matches!(r["id"].as_str(), Some("postBrainLift" | "putBrainCommandCenter")));
        if decision == "approve" && owners_only {
            if let Some(step) = self.owner_part_refusal(req) {
                return step;
            }
        }
        let mut record = json!({"decision": decision, "at": rfc3339(self.now), "by": req.caller.principal});
        if let Some(note) = body["note"].as_str() {
            record["note"] = json!(note);
        }
        // How long the person took, and whether that was fast (HC 19.12(1)).
        self.oversight_decision(&action, &mut record, None);
        if let Some(a) = self.st.actions.get_mut(id) {
            a["decision"] = record;
        }
        match decision {
            "deny" => {
                self.set_action(id, "denied", None);
                self.reply_action(id, req.caller.clearance)
            }
            "cancel" => {
                self.set_action(id, "cancelled", None);
                self.reply_action(id, req.caller.clearance)
            }
            _ if action["_preapproved"] == true => self.approve_step(id, &action, body, req),
            _ if action["risk"] == "hazardous" => self.approve_hazardous(id, &action, req),
            _ => {
                self.set_action(id, "approved", None);
                if let Some(stored) = self.st.requests.remove(id) {
                    return self.run_operation(id, &stored, req.caller.clone());
                }
                self.run_action(id, None, req.caller.clearance)
            }
        }
    }

    pub(crate) fn run_operation(&mut self, action: &str, stored: &Value, caller: Caller) -> Step {
        let params: Vec<(String, String)> = stored["params"]
            .as_array()
            .map(|p| {
                p.iter()
                    .map(|x| (x[0].as_str().unwrap_or("").to_string(), x[1].as_str().unwrap_or("").to_string()))
                    .collect()
            })
            .unwrap_or_default();
        let id = text(stored, "id");
        if let Err(step) = self.still_valid(action) {
            return step;
        }
        // A schedule's run is carried out as its author, whoever approved it.
        let run_as = stored.get("caller").and_then(|c| serde_json::from_value::<Caller>(c.clone()).ok());
        let req = Request {
            method: String::new(),
            path: String::new(),
            query: Vec::new(),
            body: text(stored, "body").into_bytes(),
            caller: run_as.unwrap_or_else(|| caller.clone()),
            idempotency_key: None,
            valid_until: None,
            not_before: None,
        };
        self.current_action = Some(action.to_string());
        let step = self.dispatch(&id, &params, &req, true);
        self.current_action = None;
        match step {
            Step::Done(r) => {
                // The operation's own answer is the Action's result (API Standard 6.3, rule 3).
                let answer = r.json();
                let answer = if answer["specversion"].is_string() { answer["data"].clone() } else { answer };
                let (status, error) = if r.status < 300 {
                    if !answer.is_null() {
                        if let Some(a) = self.st.actions.get_mut(action) {
                            a["result"] = answer;
                        }
                    }
                    ("succeeded", None)
                } else {
                    ("failed", answer["detail"].as_str().map(ToString::to_string))
                };
                self.set_action(action, status, error.as_deref());
                self.reply_action(action, caller.clearance)
            }
            effect => effect,
        }
    }

    fn reply_action(&mut self, id: &str, clearance: Level) -> Step {
        self.reply_action_at(id, clearance, 0)
    }

    pub(crate) fn reply_action_at(&mut self, id: &str, clearance: Level, status: u16) -> Step {
        let Some(mut data) = self.st.actions.get(id).cloned() else {
            return fail(404, "not-found", "No such action");
        };
        strip_internal(&mut data);
        let finished = matches!(
            data["status"].as_str(),
            Some("succeeded" | "failed" | "denied" | "refused" | "cancelled" | "expired")
        );
        let msg = self.envelope("heart.action", data);
        let view = self.view(&msg, clearance);
        let status = if status != 0 {
            status
        } else if finished {
            200
        } else {
            202
        };
        let mut r = finish(status, CLOUDEVENT, view.to_string().into_bytes());
        if status == 202 {
            r.headers.push(("Location".to_string(), format!("/heart/v1/actions/{id}")));
        }
        done(r)
    }

    /// Passes the result of an [`Effect`] back to the Core.
    pub fn resume(&mut self, token: u64, result: Result<Value, String>, now: u64) -> Step {
        let key = self.idem_tokens.remove(&token);
        let batch = self.batch_tokens.remove(&token);
        let audit = self.audit_tokens.remove(&token);
        let step = self.resume_effect(token, result, now);
        if let Some(k) = key {
            self.idempotency_track(k, &step);
        }
        if let Some(entry) = audit {
            self.audit_end(entry, &step);
        }
        match batch {
            Some(run) => self.batch_after(run, step),
            None => step,
        }
    }

    fn resume_effect(&mut self, token: u64, result: Result<Value, String>, now: u64) -> Step {
        self.now = now;
        self.brain_tick();
        let Some(cont) = self.pending.remove(&token) else {
            return fail(500, "internal-error", "Unknown effect");
        };
        match cont {
            Cont::Invoke { action, serve, clearance } => self.finish_action(&action, result, serve, clearance),
            Cont::Interlock { action, serve, index, property, clearance } => {
                let Some(a) = self.st.actions.get(&action).cloned() else {
                    return fail(404, "not-found", "No such action");
                };
                if let Some(step) = self.ended_while_read(&action, &a) {
                    return step;
                }
                let (rule, code) = self.checks_for(&a).get(index).cloned().unwrap_or((Value::Null, "guard-failed"));
                // `property` is the full name chosen when the check was read.
                let def = self.customs.get(&property).cloned().unwrap_or(Value::Null);
                let value = result.as_ref().ok().map(|raw| custom::extract(&def["native"], raw)["value"].clone());
                if !crate::hazard::check_holds(&rule, value.as_ref()) {
                    let detail = if code == "guard-failed" {
                        format!("Interlock not satisfied: {rule}")
                    } else {
                        format!("Precondition not satisfied: {rule}")
                    };
                    let end = if a["_phase"] == "arm" { "refused" } else { "failed" };
                    self.set_action(&action, end, Some(&detail));
                    self.stage_code(&action, code);
                    self.record("tending.guard.refused", "tending", "warning", None, &detail);
                    return fail(409, code, &detail);
                }
                self.next_interlock(&action, index + 1, serve, clearance)
            }
            Cont::ReadProperty { name, clearance } => {
                let def = self.customs.get(&name).cloned().unwrap_or(Value::Null);
                match result {
                    Ok(raw) => {
                        let value = custom::extract(&def["native"], &raw)["value"].clone();
                        if let Some(v) = value.as_f64() {
                            self.metric_point(&name, v);
                        }
                        // The value every route's step limit is measured from (6.3).
                        self.st.last_args.insert(crate::core_impl::property_target(&name), json!({"value": value}));
                        self.properties.insert(name.clone(), (value, self.now, true));
                        let m = self.property_message(&name);
                        self.reply(&m, clearance)
                    }
                    Err(e) => native_problem(&e),
                }
            }
            Cont::WriteProperty { name, clearance, action, value } => match result {
                Ok(_) => {
                    self.st.last_args.insert(crate::core_impl::property_target(&name), json!({"value": value}));
                    self.dirty = true;
                    if let Some(a) = &action {
                        self.set_action(a, "succeeded", None);
                    }
                    let m = self.property_message(&name);
                    self.reply(&m, clearance)
                }
                Err(e) => {
                    if let Some(a) = &action {
                        self.set_action(a, "failed", Some(&e));
                    }
                    native_problem(&e)
                }
            },
            Cont::Poll { name } => {
                let def = self.customs.get(&name).cloned().unwrap_or(Value::Null);
                let component = text(&def["native"], "target");
                let was_good = self.properties.get(&name).is_none_or(|p| p.2);
                match result {
                    Ok(raw) => {
                        let value = custom::extract(&def["native"], &raw)["value"].clone();
                        self.properties.insert(name.clone(), (value.clone(), now, true));
                        // A polled value reaches rules, Trials and metrics as a
                        // host-feed value does (Core Standard 4.3 and 7.3).
                        if let Some(v) = value.as_f64() {
                            self.signal(&name, v);
                        }
                        if !was_good {
                            self.record(
                                "component.recovered",
                                "component",
                                "info",
                                Some(&component),
                                "Device is answering again",
                            );
                            self.recovered(&component);
                        }
                    }
                    Err(e) => {
                        let last = self.properties.get(&name).map_or(Value::Null, |p| p.0.clone());
                        self.properties.insert(name, (last, now, false));
                        self.record("component.failed", "component", "error", Some(&component), &e);
                    }
                }
                done(finish(204, JSON, Vec::new()))
            }
            Cont::Ask { receipt, question, caller } => self.finish_ask(result, &receipt, &question, &caller),
            Cont::Serve { text, shortlist, caller, dry_run, receipt } => {
                self.finish_serve(result, &text, &shortlist, &caller, dry_run, &receipt)
            }
            Cont::Safety { kind, clearance } => self.safety_done(&kind, result, clearance),
            Cont::Simulate { mission, clearance } => self.simulated(&mission, result, clearance),
            Cont::Machine { module, clearance, action } => {
                self.machine_done(&module, result, clearance, action.as_deref())
            }
            Cont::Lifecycle { action, operation, duration_sec, clearance } => {
                self.finish_lifecycle(&action, &operation, duration_sec, result, clearance)
            }
            Cont::ApplyConfig { action, revision, values, changed_by, clearance } => {
                self.finish_config(action, revision, values, &changed_by, result, clearance)
            }
            Cont::Diagnostic { run, action, clearance } => self.finish_test(&run, action, result, clearance),
            Cont::UpdateList { clearance } => self.finish_update_list(result, clearance),
            Cont::UpdateStart { update, action, clearance } => {
                self.finish_update_start(&update, &action, result, clearance)
            }
            Cont::UpdateDownload { update, action, manifest, clearance } => {
                self.finish_update_download(&update, &action, manifest, result, clearance)
            }
            Cont::UpdateInstall { update, action, manifest, clearance } => {
                self.finish_update_install(&update, &action, &manifest, result, clearance)
            }
            Cont::Rollback { update, action, clearance } => self.finish_rollback(&update, action, result, clearance),
            Cont::ArtifactPut { meta, action, clearance } => self.finish_artifact_put(meta, action, result, clearance),
            Cont::ArtifactGet { id } => self.finish_artifact_get(&id, result),
            Cont::ArtifactDelete { id, action } => self.finish_artifact_delete(&id, action, result),
            Cont::Regression { candidate, action, clearance } => {
                self.finish_regression(&candidate, action, result, clearance)
            }
            Cont::ExportPut { data, action, clearance } => self.finish_export_put(data, action, result, clearance),
            Cont::Attest { clearance } => self.finish_attest(result, clearance),
            Cont::RotateKey { action, clearance } => self.finish_rotate(action, result, clearance),
            Cont::ClaimCode { action, answer, clearance } => self.finish_claim_code(action, answer, result, clearance),
            Cont::NativePass { action, clearance } => self.finish_native_pass(action, result, clearance),
            Cont::Reason { call, tried } => self.finish_reason(call, tried, result),
            Cont::Background => done(finish(204, JSON, Vec::new())),
        }
    }

    fn finish_action(
        &mut self,
        id: &str,
        result: Result<Value, String>,
        serve: Option<Value>,
        clearance: Level,
    ) -> Step {
        let name = self.st.actions.get(id).map(|a| text(a, "capability")).unwrap_or_default();
        let native = self.customs.get(&name).map(|d| d["native"].clone()).unwrap_or(Value::Null);
        match result {
            Ok(raw) => {
                let out = custom::extract(&native, &raw);
                if let Some(a) = self.st.actions.get_mut(id) {
                    a["result"] = out.clone();
                }
                // What a Trial would restore (Core Standard, Section 7.5).
                if let Some(args) = self.st.actions.get(id).map(|a| a["arguments"].clone()).filter(Value::is_object) {
                    let key = self.value_target(&name);
                    self.st.last_args.insert(key, args);
                }
                self.set_action(id, "succeeded", None);
                match serve {
                    Some(intent) => self.serve_reply(&json!({"outcome": "done", "intent": intent, "actionId": id,
                        "answer": format!("{name}: {out}")})),
                    None => self.reply_action_at(id, clearance, 200),
                }
            }
            Err(e) => {
                self.set_action(id, "failed", Some(&e));
                self.record("tending.action.failed", "tending", "error", None, &e);
                native_problem(&e)
            }
        }
    }

    /// An Action for an API operation names it as `operation`, `"METHOD /path"`,
    /// instead of `capability` (action.schema.json, D19).
    pub(crate) fn as_operation(&mut self, action: &str, operation: &str) {
        if let Some(a) = self.st.actions.get_mut(action) {
            if let Some(m) = a.as_object_mut() {
                m.remove("capability");
                m.remove("writes");
            }
            a["operation"] = json!(operation);
        }
    }

    /// True once a cancel has been asked for a running Action (D30). A host
    /// carrying out work checks it at each safe point.
    pub fn cancel_requested(&self, action: &str) -> bool {
        self.st.actions.get(action).is_some_and(|a| a["status"] == "cancelling")
    }

    fn cancel_running(&mut self, id: &str, action: &Value, req: &Request) -> Step {
        match action["status"].as_str() {
            Some("approved") => {}
            Some("running") if action["cancellable"] == true => {}
            Some("running") => return fail(409, "conflict", "This action cannot be cancelled once it has started"),
            Some("cancelling") => return self.reply_action(id, req.caller.clearance),
            _ => return fail(409, "conflict", "This action has already ended"),
        }
        let record = json!({"decision": "cancel", "at": rfc3339(self.now), "by": req.caller.principal});
        if let Some(a) = self.st.actions.get_mut(id) {
            a["decision"] = record;
        }
        if action["status"] == "approved" {
            self.st.requests.remove(id);
            self.set_action(id, "cancelled", None);
        } else {
            self.set_action(id, "cancelling", None);
        }
        self.reply_action(id, req.caller.clearance)
    }

    fn lifecycle_message(&mut self) -> Value {
        let mut phase = match self.phase.as_str() {
            p @ ("provisioning" | "starting" | "running" | "maintenance" | "sleeping" | "stopping"
            | "decommissioned") => p.to_string(),
            _ => "running".to_string(),
        };
        let mut data = json!({"allowed": crate::lifecycle::offered(&self.cfg.card),
            "wakeSources": crate::lifecycle::wake_sources(&self.cfg.card)});
        if let Some(until) = self.st.maintenance_until {
            phase = "maintenance".to_string();
            data["maintenanceUntil"] = json!(rfc3339(until));
        }
        data["phase"] = json!(phase);
        self.envelope("heart.lifecycle", data)
    }

    /// Refuses a lifecycle request this system cannot carry out, before any approval.
    fn lifecycle_refusal(&self, op: &str, body: &Value) -> Result<(), Step> {
        if let Err((status, code, detail)) = crate::lifecycle::check(op, body, &self.cfg.card) {
            return Err(fail(status, code, &detail));
        }
        if !crate::lifecycle::offered(&self.cfg.card).iter().any(|o| o == op) {
            return Err(fail(501, "not-implemented", "This system does not offer that lifecycle operation"));
        }
        if body.get("delaySec").and_then(Value::as_u64).unwrap_or(0) > 0 && !self.module_on("schedules") {
            return Err(fail(400, "invalid-request", "delaySec needs the schedules module, which this system lacks"));
        }
        Ok(())
    }

    /// `POST /heart/v1/lifecycle/{operation}`: checked, gated, then handed to the host.
    fn lifecycle_op(&mut self, op: &str, body: &Value, req: &Request) -> Step {
        if let Err(step) = self.lifecycle_refusal(op, body) {
            return step;
        }
        // Later: the request, already gated, becomes a schedule (13.2 rule 3.7).
        let delay = body.get("delaySec").and_then(Value::as_u64).unwrap_or(0);
        if delay > 0 {
            return self.lifecycle_later(op, body, delay, req);
        }
        let card = self.cfg.card.clone();
        let risk = crate::lifecycle::risk_name(crate::lifecycle::risk(op, body, &card));
        let action = match self.current_action.clone() {
            Some(a) => a,
            None => {
                let operation = format!("POST /heart/v1/lifecycle/{op}");
                let a = self.new_action(
                    &operation,
                    risk,
                    json!({"kind": req.caller.kind.as_str(), "id": req.caller.principal}),
                    body.clone(),
                );
                self.as_operation(&a, &operation);
                a
            }
        };
        let reach = crate::lifecycle::next_reachable(op, body, &card, self.now);
        // A sleep with a known end is a planned silence: the Pulse says so (5.3).
        if op == "sleep" {
            if let Some(until) = reach.as_ref().and_then(|(at, _)| at.as_str()).and_then(crate::time::parse_rfc3339) {
                self.plan_silence(until.saturating_sub(self.now) / 1000);
            }
        }
        let cancellable = crate::lifecycle::cancellable(op, body);
        if let Some(a) = self.st.actions.get_mut(&action) {
            if let Some((at, note)) = reach {
                a["nextReachableAt"] = at;
                if let Some(n) = note {
                    a["nextReachableNote"] = json!(n);
                }
            }
            a["cancellable"] = json!(cancellable);
        }
        // Restarting the HEART or the whole system undoes a running Trial first (Core Standard 7.5).
        let target = body.get("target").and_then(Value::as_str).unwrap_or("system");
        if op == "restart" && matches!(target, "heart" | "system") {
            self.stop_trials();
        }
        let reason = body.get("reason").and_then(Value::as_str).unwrap_or("");
        let summary =
            if reason.is_empty() { format!("Lifecycle {op} started") } else { format!("Lifecycle {op}: {reason}") };
        self.record("system.lifecycle.started", "system", "warning", None, &summary);
        self.set_action(&action, "running", None);
        let duration_sec = body.get("durationSec").and_then(Value::as_u64);
        let token = self.token(Cont::Lifecycle {
            action: action.clone(),
            operation: op.to_string(),
            duration_sec,
            clearance: req.caller.clearance,
        });
        Step::Effect { token, effect: Effect::Lifecycle { action, operation: op.to_string(), request: body.clone() } }
    }

    fn finish_lifecycle(
        &mut self,
        action: &str,
        op: &str,
        duration_sec: Option<u64>,
        result: Result<Value, String>,
        clearance: Level,
    ) -> Step {
        match result {
            Ok(out) => {
                let stopped = out["cancelled"] == true
                    && self.st.actions.get(action).is_some_and(|a| a["status"] == "cancelling");
                if let Some(a) = self.st.actions.get_mut(action) {
                    if let Some(p) = out["progress"].as_f64().filter(|p| (0.0..=1.0).contains(p)) {
                        a["progress"] = json!(p);
                    } else if !stopped {
                        a["progress"] = json!(1.0);
                    }
                    if let Some(at) = out["nextReachableAt"].as_str() {
                        a["nextReachableAt"] = json!(at);
                        a.as_object_mut().map(|m| m.remove("nextReachableNote"));
                    }
                    a["cancellable"] = json!(false);
                }
                if stopped {
                    self.set_action(action, "cancelled", None);
                    self.record(
                        "system.lifecycle.cancelled",
                        "system",
                        "info",
                        None,
                        &format!("Lifecycle {op} cancelled"),
                    );
                } else {
                    match op {
                        "maintenance-on" => {
                            let secs = duration_sec.unwrap_or(crate::lifecycle::DEFAULT_MAX_MAINTENANCE_SEC);
                            self.st.maintenance_until = Some(self.now + secs * 1000);
                            self.phase = "maintenance".to_string();
                        }
                        "maintenance-off" => {
                            self.st.maintenance_until = None;
                            self.phase = "running".to_string();
                        }
                        // A factory reset or a decommission ends ownership
                        // and erases personal data (13.2 rule 8, the table of effects).
                        "factory-reset" | "decommission" => {
                            if let Some(code) = self.provisioning_reset(action, op) {
                                self.record(
                                    "system.lifecycle.done",
                                    "system",
                                    "info",
                                    None,
                                    &format!("Lifecycle {op} done"),
                                );
                                self.dirty = true;
                                // The new claim code goes where only someone at the device can read it.
                                let answer = json!({"data": null});
                                let token =
                                    self.token(Cont::ClaimCode { action: Some(action.to_string()), answer, clearance });
                                return Step::Effect { token, effect: Effect::ClaimCode { code, owner_changed: true } };
                            }
                        }
                        _ => {}
                    }
                    self.set_action(action, "succeeded", None);
                    self.record("system.lifecycle.done", "system", "info", None, &format!("Lifecycle {op} done"));
                }
            }
            Err(e) => {
                if let Some(a) = self.st.actions.get_mut(action) {
                    a["cancellable"] = json!(false);
                }
                self.set_action(action, "failed", Some(&e));
                self.record("system.lifecycle.failed", "system", "error", None, &e);
            }
        }
        self.dirty = true;
        self.reply_action_at(action, clearance, 0)
    }
}

pub(crate) fn native_problem(e: &str) -> Step {
    if e.starts_with("timeout") {
        fail(504, "native-timeout", e)
    } else {
        fail(502, "native-failed", e)
    }
}

/// One page of items, newest first by the time in `field`, then by `id`: a
/// total, stable order (API Standard 5.5). The cursor is the last item's time
/// and ID, so items added or removed meanwhile never make a page skip or
/// repeat one.
fn newest_first(mut items: Vec<Value>, field: &str, req: &Request) -> Result<(Vec<Value>, Value), Step> {
    let key = |a: &Value| (text(a, field), text(a, "id"));
    items.sort_by_key(|a| core::cmp::Reverse(key(a)));
    if let Some(c) = req.param("cursor") {
        let Some((t, id)) = c.split_once('|') else {
            return Err(fail(400, "invalid-request", "cursor is not one this system gave"));
        };
        let after = (t.to_string(), id.to_string());
        items.retain(|a| key(a) < after);
    }
    let n = limit(req);
    let next = if items.len() > n {
        items.get(n - 1).map(|a| json!(format!("{}|{}", text(a, field), text(a, "id"))))
    } else {
        None
    };
    items.truncate(n);
    Ok((items, next.unwrap_or(Value::Null)))
}

pub(crate) fn limit(req: &Request) -> usize {
    req.param("limit").and_then(|l| l.parse().ok()).unwrap_or(100).clamp(1, 500)
}

/// The deepest nesting a request body may have (objects and arrays). The
/// JSON parser itself stops at 128; every body the standard defines is far
/// shallower.
pub(crate) const MAX_JSON_DEPTH: usize = 100;

/// The nesting depth of a JSON value: a scalar is 0, `{}` and `[]` are 1.
pub(crate) fn json_depth(v: &Value) -> usize {
    match v {
        Value::Array(a) => 1 + a.iter().map(json_depth).max().unwrap_or(0),
        Value::Object(m) => 1 + m.values().map(json_depth).max().unwrap_or(0),
        _ => 0,
    }
}

/// The least clearance that sees a Rhythm event at all, name included:
/// `internal` for the tool-call records (HC 16.15.2(6)(a)), `private` for the
/// oversight summary (HC 19.12(2)(a)); `public` for every other event.
pub(crate) fn event_floor(msg: &Value) -> Level {
    let name = msg["data"]["name"].as_str().unwrap_or("");
    if msg["type"] != "heart.rhythm" {
        Level::Public
    } else if name == crate::oversight::SUMMARY_EVENT {
        Level::Private
    } else if name.starts_with("ai.tool.") {
        Level::Internal
    } else {
        Level::Public
    }
}

fn level_of(cap: &Value) -> Level {
    cap["privacy"].as_str().and_then(Level::parse).unwrap_or(Level::Private)
}

fn public_capability(mut cap: Value, clearance: Level) -> Value {
    if clearance < Level::Internal {
        if let Value::Object(map) = &mut cap {
            map.remove("guards");
        }
    }
    cap
}

/// The request body without the fields that carry a person's proof
/// (`actionId`, `presence`): what an operation's Action holds as `arguments`.
pub(crate) fn without_proof(body: &Value) -> Value {
    let mut body = body.clone();
    if let Some(m) = body.as_object_mut() {
        m.remove("actionId");
        m.remove("presence");
    }
    body
}

/// True for a UUID written in the usual 8-4-4-4-12 hex form.
pub(crate) fn is_uuid(s: &str) -> bool {
    s.len() == 36
        && s.char_indices().all(|(i, c)| if matches!(i, 8 | 13 | 18 | 23) { c == '-' } else { c.is_ascii_hexdigit() })
}

/// One path segment, percent-decoded once (RFC 3986, Section 2.1). `+` stays
/// a plus sign, and a `%` not followed by two hex digits stays as it is.
pub(crate) fn decode_segment(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = Vec::with_capacity(b.len());
    let mut i = 0;
    while i < b.len() {
        let hex = |x: u8| (x as char).to_digit(16);
        if b[i] == b'%' && i + 2 < b.len() {
            if let (Some(h), Some(l)) = (hex(b[i + 1]), hex(b[i + 2])) {
                out.push((h * 16 + l) as u8);
                i += 3;
                continue;
            }
        }
        out.push(b[i]);
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

/// A path as the digest names it: `/` and its segments, without empty ones.
fn canonical_path(path: &str) -> String {
    let segments: Vec<&str> = path.split('/').filter(|s| !s.is_empty()).collect();
    format!("/{}", segments.join("/"))
}

/// SHA-256 over the RFC 8785 (JCS) JSON of what an Action will do (Part 6,
/// Section 3.2). Object keys are sorted, so the same Action always gives the same
/// digest, and any change to it gives a different one.
pub(crate) fn action_digest(system: &Value, action: &Value) -> String {
    let canon = json!({
        "system": system,
        "id": action["id"],
        "operation": match action["writes"].as_str() {
            Some(p) => json!(crate::core_impl::property_operation(p)),
            None if action["operation"].is_string() => action["operation"].clone(),
            None => action["capability"].clone(),
        },
        "arguments": action["arguments"],
        "physical": action["physical"] == json!(true),
    });
    // The first Action of a Trial: its approval covers every step and the undo
    // (Core Standard 7.5, common.schema.json#/$defs/digestInput).
    let mut canon = canon;
    if action["_plan"].is_array() {
        canon["plan"] = action["_plan"].clone();
        canon["restore"] = action["_restore"].clone();
    }
    // Adopting a Playbook: the allowlist entry it installs (Core Standard 7.6).
    if action["allowlistEntry"].is_object() {
        canon["allowlistEntry"] = action["allowlistEntry"].clone();
    }
    // A pre-approved mission step: the step, at its time and window, with
    // what the twin showed (API Standard 13.2 rule 26.9.2).
    if action["_stepInput"].is_object() {
        canon["step"] = action["_stepInput"].clone();
    }
    Sha256::digest(crate::jcs::to_string(&canon).as_bytes()).iter().map(|b| format!("{b:02x}")).collect()
}

impl Core {
    /// A write that needs control, as it runs: under the control it was
    /// accepted with if it waited for approval, else the caller's own.
    pub(crate) fn control_at_run(&self, req: &Request) -> Result<(), Step> {
        let epoch =
            self.current_action.as_ref().and_then(|a| self.st.actions.get(a)).and_then(|a| a["_control"].as_u64());
        let ok = match epoch {
            Some(e) => self.control_still(e) && self.control_for(&req.caller).is_ok(),
            None => self.control_for(&req.caller).is_ok(),
        };
        if ok {
            Ok(())
        } else {
            Err(fail(409, "not-control-holder", "This needs control of the machine, and the caller does not hold it"))
        }
    }
}

/// What an operation's scope (API Standard 8.2) allows a caller: the check
/// of every direct route, which `/serve` also applies to the target it
/// grounds, so an interpreted request never reaches further than the
/// caller's own request would (Core Standard 6.2 rule 1).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum ScopeCheck {
    /// The caller holds the scope, or the operation needs none.
    Allowed,
    /// A read without `heart.read`: the public view (D24).
    PublicView,
    /// The operation needs credentials.
    NoCredentials,
    /// The caller lacks the scope.
    Missing,
}

/// [`ScopeCheck`] for operation `id`, whose scope is `scope`.
pub(crate) fn scope_check(id: &str, scope: Option<&str>, get: bool, caller: &Caller) -> ScopeCheck {
    match scope {
        None => ScopeCheck::Allowed,
        Some(s) if s == "heart.read" && get => {
            if caller.has(s) {
                ScopeCheck::Allowed
            } else {
                ScopeCheck::PublicView
            }
        }
        Some(_) if caller.principal.is_none() => ScopeCheck::NoCredentials,
        // Auto mode is turned off with heart.tend or heart.admin; on needs
        // heart.admin, which the gate checks (13.2 rule 12).
        Some(s) if caller.has(s) || (id == "putBrainOffline" && caller.has("heart.admin")) => ScopeCheck::Allowed,
        Some(_) => ScopeCheck::Missing,
    }
}
