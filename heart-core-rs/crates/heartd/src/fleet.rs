//! Fleet commands at the HEART Gateway (API Standard 13.3, Part 6 Section 8):
//! one operation sent to many systems, in stages, with a failure limit, and
//! approved by a person at the Gateway when it is not `read`.
//!
//! This file holds the rules, with no I/O; `gateway.rs` sends the requests.
use heart_core::Caller;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;

/// How a command rolls out (Part 6, Section 8 rule 3 gives the defaults).
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Rollout {
    pub batch_size: usize,
    pub max_failures: usize,
    pub pause_sec: u64,
}

/// The rollout a request asks for, with the defaults for anything left out:
/// 5% of the targets per stage (rounded up), one failure, 300 seconds.
pub fn rollout(asked: &Value, targets: usize) -> Result<Rollout, String> {
    let get = |k: &str| match asked.get(k) {
        None | Some(Value::Null) => Ok(None),
        Some(v) => v.as_u64().map(Some).ok_or_else(|| format!("rollout.{k} must be a whole number")),
    };
    if !asked.is_null() && !asked.is_object() {
        return Err("rollout must be an object".to_string());
    }
    let batch = get("batchSize")?;
    if batch == Some(0) {
        return Err("rollout.batchSize must be at least 1".to_string());
    }
    Ok(Rollout {
        batch_size: batch.map_or_else(|| targets.div_ceil(20).max(1), |b| b as usize),
        max_failures: get("maxFailures")?.unwrap_or(1) as usize,
        pause_sec: get("pauseSec")?.unwrap_or(300),
    })
}

/// How many systems the next stage reaches. The first stage never takes more
/// than 10% of the targets (at least one), whatever the batch size.
pub fn stage_size(r: &Rollout, targets: usize, started: usize) -> usize {
    let size = if started == 0 { r.batch_size.min((targets / 10).max(1)) } else { r.batch_size };
    size.min(targets.saturating_sub(started))
}

/// True when the failures since the command started (or was last resumed)
/// reach the limit, so the rollout pauses. A limit of 0 or 1 pauses at the first failure.
pub fn limit_reached(r: &Rollout, failures_since: usize) -> bool {
    failures_since > 0 && failures_since >= r.max_failures.max(1)
}

/// The outcome of sending the operation to one system.
pub fn outcome(status: u16) -> &'static str {
    match status {
        202 => "accepted",
        200..=299 => "succeeded",
        _ => "failed",
    }
}

/// A fleet command and its progress.
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Command {
    pub id: String,
    /// `awaiting-approval`, `running`, `paused`, `succeeded`, `partial`, `failed` or `cancelled`.
    pub status: String,
    pub selector: Value,
    pub operation: Value,
    pub rollout: Rollout,
    pub asked_rollout: Value,
    pub targets: Vec<String>,
    /// Per system: `{"status", "httpStatus", "code", "at"}`.
    pub results: BTreeMap<String, Value>,
    pub next: usize,
    pub next_stage_ms: u64,
    /// Who sent it: each system sees this caller, and applies its own gate.
    pub caller: Caller,
    pub read: bool,
    /// The Gateway Action waiting for a person, if any.
    pub action: Option<String>,
    /// Failures counted before the last resume.
    pub failures_base: usize,
    pub paused_by: Option<String>,
    pub resumed_by: Option<String>,
    pub cancelled_by: Option<String>,
    pub created_ms: u64,
    /// What the person approves once for every system (API Standard 13.3):
    /// `{command, operation, arguments, physical, selector, targets, rollout}`.
    #[serde(default)]
    pub fleet: Value,
    /// The fleet digest, over `fleet`.
    #[serde(default)]
    pub digest: String,
    /// The person who approved the command at the Gateway.
    #[serde(default)]
    pub approved_by: Option<String>,
}

impl Command {
    pub fn count(&self, status: &str) -> usize {
        self.results.values().filter(|r| r["status"] == status).count()
    }

    /// Failures since the command started or was last resumed.
    pub fn failures_since(&self) -> usize {
        self.count("failed").saturating_sub(self.failures_base)
    }

    /// The final status once every system has been reached.
    pub fn finished_status(&self) -> &'static str {
        let failed = self.count("failed");
        if failed == 0 {
            "succeeded"
        } else if failed == self.targets.len() {
            "failed"
        } else {
            "partial"
        }
    }

    /// The `heart.fleet` data (fleet.schema.json).
    pub fn data(&self, rfc3339: impl Fn(u64) -> String) -> Value {
        let systems: Vec<Value> = self
            .targets
            .iter()
            .map(|t| {
                let mut row = self.results.get(t).cloned().unwrap_or_else(|| json!({"status": "pending"}));
                row["id"] = json!(t);
                row
            })
            .collect();
        let mut data = json!({
            "id": self.id, "status": self.status, "total": self.targets.len(),
            "succeeded": self.count("succeeded"), "accepted": self.count("accepted"),
            "failed": self.count("failed"), "pending": self.targets.len().saturating_sub(self.results.len()),
            "selector": self.selector, "operation": self.operation,
            "rollout": {"batchSize": self.rollout.batch_size, "maxFailures": self.rollout.max_failures,
                "pauseSec": self.rollout.pause_sec},
            "systems": systems,
        });
        if let Some(a) = &self.action {
            data["actionId"] = json!(a);
        }
        if !self.digest.is_empty() {
            data["digest"] = json!(self.digest);
            data["physical"] = json!(self.fleet["physical"] == true);
        }
        if self.status == "running" && self.next < self.targets.len() {
            data["nextStageAt"] = json!(rfc3339(self.next_stage_ms));
        }
        for (k, v) in
            [("pausedBy", &self.paused_by), ("resumedBy", &self.resumed_by), ("cancelledBy", &self.cancelled_by)]
        {
            if let Some(v) = v {
                data[k] = json!(v);
            }
        }
        data
    }
}

/// A Gateway Action: a person's approval of a fleet command, or of its resume.
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Approval {
    pub id: String,
    pub fleet: String,
    /// `start` or `resume`.
    pub purpose: String,
    pub status: String,
    pub risk: String,
    pub operation: String,
    pub arguments: Value,
    pub digest: String,
    pub initiator: Value,
    pub created_ms: u64,
    pub updated_ms: u64,
    pub expires_ms: u64,
    pub decision: Option<Value>,
    #[serde(default)]
    pub physical: bool,
    /// For a pushed system's subscription change held for approval
    /// (purpose `subscription`): `{system, op, sub, body, key, caller, newId}`.
    /// Never shown.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub pending: Option<Value>,
}

impl Approval {
    /// The `heart.action` data (action.schema.json).
    pub fn data(&self, rfc3339: impl Fn(u64) -> String) -> Value {
        let mut data = json!({
            "id": self.id, "operation": self.operation, "status": self.status, "risk": self.risk,
            "digest": self.digest, "createdAt": rfc3339(self.created_ms), "updatedAt": rfc3339(self.updated_ms),
            "expiresAt": rfc3339(self.expires_ms), "initiator": self.initiator, "arguments": self.arguments,
            "physical": self.physical,
        });
        if let Some(d) = &self.decision {
            data["decision"] = d.clone();
        }
        data
    }
}

/// The digest a person's proof of presence must cover (API Standard 6.3):
/// SHA-256 over RFC 8785 JSON of `{system, id, operation, arguments, physical}`.
pub fn digest(system: &str, id: &str, operation: &str, arguments: &Value) -> String {
    let canon = json!({"system": system, "id": id, "operation": operation, "arguments": arguments, "physical": false});
    Sha256::digest(heart_core::jcs::to_string(&canon).as_bytes()).iter().map(|b| format!("{b:02x}")).collect()
}

/// The fleet object a person approves once (API Standard 13.3), and its
/// digest: `{command, operation, arguments, physical, selector, targets,
/// rollout}`, with the targets as the sorted system IDs the selector found.
pub fn approved(
    id: &str,
    operation: &Value,
    physical: bool,
    selector: &Value,
    targets: &[String],
    r: &Rollout,
) -> (Value, String) {
    let mut targets = targets.to_vec();
    targets.sort();
    let fleet = json!({
        "command": id,
        "operation": format!("{} {}", operation["method"].as_str().unwrap_or("GET"), operation["path"].as_str().unwrap_or("")),
        "arguments": operation.get("body").filter(|b| !b.is_null()).cloned().unwrap_or_else(|| json!({})),
        "physical": physical,
        "selector": selector,
        "targets": targets,
        "rollout": {"batchSize": r.batch_size, "maxFailures": r.max_failures, "pauseSec": r.pause_sec},
    });
    let digest = heart_core::fleet::fleet_digest(&fleet);
    (fleet, digest)
}

/// The approval the Gateway signs for one system, sent as `presence` with
/// method `fleet`: valid for this system's Action `action_id` only, and only
/// for 300 seconds from `at`.
pub fn system_approval(
    identity: &crate::crypto::Identity,
    fleet: &Value,
    digest: &str,
    system: &str,
    action_id: &str,
    approved_by: &str,
    at: &str,
) -> Value {
    let signed = heart_core::fleet::fleet_signed_bytes(digest, system, action_id, approved_by, at);
    let signature = crate::crypto::b64url(&identity.sign(&signed));
    let proof = json!({"fleet": fleet, "system": system, "actionId": action_id, "approvedBy": approved_by,
        "at": at, "signature": signature});
    json!({"method": "fleet", "digest": digest, "proof": crate::crypto::b64url(proof.to_string().as_bytes())})
}

/// Checks a fleet command request (fleet-request.schema.json). Returns the
/// selector, the operation and the rollout as asked.
pub fn check(body: &Value) -> Result<(Value, Value, Value), String> {
    let map = body.as_object().ok_or("The body must be a JSON object")?;
    if let Some(k) = map.keys().find(|k| !matches!(k.as_str(), "selector" | "operation" | "rollout" | "physical")) {
        return Err(format!("Unknown field {k}"));
    }
    if body.get("physical").is_some_and(|p| !p.is_boolean()) {
        return Err("physical is true or false".to_string());
    }
    let selector = body.get("selector").filter(|s| s.as_object().is_some_and(|m| !m.is_empty()));
    let selector = selector.ok_or("selector must be an object with at least one condition")?.clone();
    for (k, v) in selector.as_object().into_iter().flatten() {
        let ok = match k.as_str() {
            "systems" => v.as_array().is_some_and(|a| a.iter().all(Value::is_string)),
            "labels" => v.as_object().is_some_and(|m| m.values().all(Value::is_string)),
            "profile" => v.is_string(),
            "status" => v.as_array().is_some_and(|a| {
                a.iter().all(|s| matches!(s.as_str(), Some("healthy" | "degraded" | "failing" | "unknown")))
            }),
            _ => false,
        };
        if !ok {
            return Err(format!("selector.{k} is not valid"));
        }
    }
    let op = body.get("operation").filter(|o| o.is_object()).ok_or("operation is required")?.clone();
    let method = op["method"].as_str().unwrap_or("");
    if !matches!(method, "GET" | "POST" | "PUT" | "PATCH" | "DELETE") {
        return Err("operation.method must be GET, POST, PUT, PATCH or DELETE".to_string());
    }
    let path = op["path"].as_str().unwrap_or("");
    if !path.starts_with("/heart/v1/") || path.contains("..") || path.contains('?') || path.contains("/systems/") {
        return Err("operation.path must be a HEART path such as /heart/v1/lifecycle/restart".to_string());
    }
    // Each system gets its own Action ID and the Gateway's approval for it.
    if op.get("body").is_some_and(|b| b.get("actionId").is_some() || b.get("presence").is_some()) {
        return Err(
            "operation.body cannot carry actionId or presence: the Gateway gives each system its own".to_string()
        );
    }
    if op.get("body").is_some_and(|b| !b.is_object() && !b.is_null()) {
        return Err("operation.body is a JSON object".to_string());
    }
    let rollout = body.get("rollout").cloned().unwrap_or(Value::Null);
    Ok((selector, op, rollout))
}

/// True if a hosted system matches the selector. `card` is the Card data,
/// `status` the system's latest Pulse status.
pub fn matches(selector: &Value, id: &str, alias: Option<&str>, card: &Value, status: Option<&str>) -> bool {
    if let Some(list) = selector["systems"].as_array() {
        if !list.iter().any(|s| s.as_str() == Some(id) || (alias.is_some() && s.as_str() == alias)) {
            return false;
        }
    }
    if let Some(labels) = selector["labels"].as_object() {
        if !labels.iter().all(|(k, v)| card["labels"][k] == *v) {
            return false;
        }
    }
    if let Some(p) = selector["profile"].as_str() {
        if !card["profiles"].as_array().is_some_and(|ps| ps.iter().any(|x| x == p)) {
            return false;
        }
    }
    if let Some(list) = selector["status"].as_array() {
        if !list.iter().any(|s| s.as_str() == Some(status.unwrap_or("unknown"))) {
            return false;
        }
    }
    true
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn defaults_follow_part_6() {
        let r = rollout(&Value::Null, 40).unwrap();
        assert_eq!(r, Rollout { batch_size: 2, max_failures: 1, pause_sec: 300 });
        assert_eq!(rollout(&Value::Null, 1).unwrap().batch_size, 1);
        assert_eq!(rollout(&json!({"batchSize": 7}), 100).unwrap().max_failures, 1);
        assert!(rollout(&json!({"batchSize": 0}), 10).is_err());
        assert!(rollout(&json!({"pauseSec": "soon"}), 10).is_err());
    }

    #[test]
    fn the_first_stage_never_exceeds_ten_percent() {
        for n in 1..300 {
            for batch in [1, 3, 10, 50, 1000] {
                let r = Rollout { batch_size: batch, max_failures: 1, pause_sec: 0 };
                let first = stage_size(&r, n, 0);
                assert!(first >= 1 && first <= (n / 10).max(1), "n={n} batch={batch} first={first}");
                // Every system is reached, once.
                let (mut started, mut stages) = (0, 0);
                while started < n {
                    let s = stage_size(&r, n, started);
                    assert!(s >= 1);
                    started += s;
                    stages += 1;
                    assert!(stages <= n);
                }
                assert_eq!(started, n);
            }
        }
        let r = rollout(&json!({"batchSize": 10}), 40).unwrap();
        assert_eq!(stage_size(&r, 40, 0), 4);
        assert_eq!(stage_size(&r, 40, 4), 10);
        assert_eq!(stage_size(&r, 40, 34), 6);
    }

    #[test]
    fn the_failure_limit() {
        let one = Rollout { batch_size: 5, max_failures: 1, pause_sec: 0 };
        assert!(!limit_reached(&one, 0));
        assert!(limit_reached(&one, 1));
        let zero = Rollout { max_failures: 0, ..one.clone() };
        assert!(!limit_reached(&zero, 0));
        assert!(limit_reached(&zero, 1));
        let three = Rollout { max_failures: 3, ..one };
        assert!(!limit_reached(&three, 2));
        assert!(limit_reached(&three, 3));
    }

    #[test]
    fn requests_and_selectors_are_checked() {
        let ok = json!({"selector": {"labels": {"site": "north"}},
            "operation": {"method": "POST", "path": "/heart/v1/lifecycle/restart", "body": {}}});
        assert!(check(&ok).is_ok());
        for bad in [
            json!({"selector": {}, "operation": {"method": "GET", "path": "/heart/v1/pulse"}}),
            json!({"selector": {"colour": "red"}, "operation": {"method": "GET", "path": "/heart/v1/pulse"}}),
            json!({"selector": {"systems": ["a"]}, "operation": {"method": "TRACE", "path": "/heart/v1/pulse"}}),
            json!({"selector": {"systems": ["a"]}, "operation": {"method": "GET", "path": "/etc/passwd"}}),
            json!({"selector": {"systems": ["a"]}, "operation": {"method": "GET", "path": "/heart/v1/systems/b/pulse"}}),
            json!({"selector": {"systems": ["a"]}, "operation": {"method": "GET", "path": "/heart/v1/pulse"}, "x": 1}),
        ] {
            assert!(check(&bad).is_err(), "{bad}");
        }
        let card = json!({"labels": {"site": "north"}, "profiles": ["hvac"]});
        assert!(matches(&json!({"labels": {"site": "north"}}), "a", None, &card, Some("healthy")));
        assert!(!matches(&json!({"labels": {"site": "south"}}), "a", None, &card, Some("healthy")));
        assert!(matches(&json!({"systems": ["unit-7"]}), "a", Some("unit-7"), &card, None));
        assert!(matches(&json!({"profile": "hvac", "status": ["degraded"]}), "a", None, &card, Some("degraded")));
        assert!(!matches(&json!({"status": ["degraded"]}), "a", None, &card, None));
    }

    #[test]
    fn one_approval_covers_exactly_the_targets_it_names() {
        let op = json!({"method": "POST", "path": "/heart/v1/lifecycle/restart", "body": {"mode": "graceful"}});
        let r = Rollout { batch_size: 2, max_failures: 1, pause_sec: 0 };
        let t = ["b".to_string(), "a".to_string(), "c".to_string()];
        let (fleet, digest) = approved("f1", &op, false, &json!({"labels": {"site": "x"}}), &t, &r);
        assert_eq!(fleet["targets"], json!(["a", "b", "c"]), "sorted");
        assert_eq!(fleet["operation"], "POST /heart/v1/lifecycle/restart");
        assert_eq!(digest, heart_core::fleet::fleet_digest(&fleet));
        let (_, other) = approved("f1", &op, false, &json!({"labels": {"site": "x"}}), &t[..2], &r);
        assert_ne!(digest, other, "a different target list is a different approval");
        let (_, physical) = approved("f1", &op, true, &json!({"labels": {"site": "x"}}), &t, &r);
        assert_ne!(digest, physical);
        assert!(check(&json!({"selector": {"systems": ["a"]}, "physical": "yes",
            "operation": {"method": "POST", "path": "/heart/v1/x"}}))
        .is_err());
        assert!(check(&json!({"selector": {"systems": ["a"]},
            "operation": {"method": "POST", "path": "/heart/v1/x", "body": {"actionId": "1"}}}))
        .is_err());
    }

    #[test]
    fn a_digest_changes_with_every_argument() {
        let a = digest("gw", "1", "POST /heart/v1/fleet/commands", &json!({"x": 1}));
        assert_eq!(a.len(), 64);
        assert_ne!(a, digest("gw", "1", "POST /heart/v1/fleet/commands", &json!({"x": 2})));
        assert_ne!(a, digest("gw", "2", "POST /heart/v1/fleet/commands", &json!({"x": 1})));
        assert_eq!(a, digest("gw", "1", "POST /heart/v1/fleet/commands", &json!({"x": 1.0})));
    }
}
