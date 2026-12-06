//! One approval for a fleet command (API Standard 13.3; Part 6, Section 8).
//!
//! A person approves a whole fleet command once, at the Gateway, with proof
//! of presence over the fleet digest. The Gateway then sends each system the
//! operation with an approval it signs for that system: presence method
//! `fleet`. A system takes it as the approval of its own Action only if the
//! Gateway key it pinned signed it, the fleet covers this system and exactly
//! this request, and it is fresh. Its own gate, guards, envelope and Stop
//! still apply, because the approval only stands where a person's would.
//!
//! Settings, in [`Config::modules`](crate::Config): `gateway`: `{"key":
//! base64url of the pinned Gateway's Ed25519 public key, "fleetPhysical":
//! false}`.
use crate::api::fail;
use crate::core_impl::{Core, Request, Step};
use crate::time::{parse_rfc3339, rfc3339};
use alloc::{format, string::String, vec::Vec};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};

/// How old a fleet approval may be when it arrives, in ms.
pub const FLEET_APPROVAL_MAX_AGE_MS: u64 = 300_000;

/// The fleet digest: lower-case hex SHA-256 over the RFC 8785 JSON of
/// `{command, operation, arguments, physical, selector, targets, rollout}`.
pub fn fleet_digest(fleet: &Value) -> String {
    Sha256::digest(crate::jcs::to_string(fleet).as_bytes()).iter().map(|b| format!("{b:02x}")).collect()
}

/// What the Gateway signs for one system: the RFC 8785 JSON of
/// `{actionId, approvedBy, at, fleetDigest, system}`.
pub fn fleet_signed_bytes(fleet_digest: &str, system: &str, action_id: &str, approved_by: &str, at: &str) -> Vec<u8> {
    let signed = json!({"actionId": action_id, "approvedBy": approved_by, "at": at,
        "fleetDigest": fleet_digest, "system": system});
    crate::jcs::to_string(&signed).into_bytes()
}

fn canonical(method: &str, path: &str) -> String {
    let segments: Vec<&str> = path.split('/').filter(|s| !s.is_empty()).collect();
    format!("{} /{}", method.to_ascii_uppercase(), segments.join("/"))
}

impl Core {
    /// Checks a fleet approval sent as `presence` with method `fleet`, for the
    /// Action `action_id` this request creates. `arguments` is the request
    /// body without `actionId` and `presence`. Gives the decision to record,
    /// or `403 presence-invalid`.
    pub(crate) fn fleet_approval(
        &self,
        presence: &Value,
        action_id: &str,
        req: &Request,
        arguments: &Value,
        physical: bool,
    ) -> Result<Value, Step> {
        let invalid = |d: &str| Err(fail(403, "presence-invalid", d));
        let gateway = self.module("gateway");
        let Some(key) = gateway["key"].as_str() else {
            return invalid("This system has pinned no Gateway key, so it takes no fleet approval");
        };
        let proof: Option<Value> =
            presence["proof"].as_str().and_then(crate::brain::unb64url).and_then(|b| serde_json::from_slice(&b).ok());
        let Some(proof) = proof.filter(Value::is_object) else {
            return invalid("A fleet approval's proof is base64url JSON");
        };
        let fleet = &proof["fleet"];
        let digest = fleet_digest(fleet);
        if presence["digest"].as_str() != Some(digest.as_str()) {
            return invalid("The fleet approval is for another fleet command");
        }
        let text = |k: &str| proof[k].as_str().unwrap_or("");
        let (system, approved_by, at) = (text("system"), text("approvedBy"), text("at"));
        let signed = fleet_signed_bytes(&digest, system, text("actionId"), approved_by, at);
        if !crate::brain::verify(key, &signed, text("signature")) {
            return invalid("The fleet approval is not signed by the Gateway key this system pinned");
        }
        let card = &self.cfg.card["system"];
        let mine = |r: &str| !r.is_empty() && (card["id"].as_str() == Some(r) || card["alias"].as_str() == Some(r));
        if !mine(system) || !fleet["targets"].as_array().is_some_and(|t| t.iter().any(|x| x.as_str() == Some(system))) {
            return invalid("The fleet command does not cover this system");
        }
        if !text("actionId").eq_ignore_ascii_case(action_id) {
            return invalid("The fleet approval is for another Action");
        }
        let fresh = parse_rfc3339(at)
            .is_some_and(|t| t <= self.now + 60_000 && self.now.saturating_sub(t) <= FLEET_APPROVAL_MAX_AGE_MS);
        if !fresh {
            return invalid("The fleet approval is older than 300 seconds");
        }
        if fleet["operation"].as_str() != Some(canonical(&req.method, &req.path).as_str())
            || crate::jcs::to_string(&fleet["arguments"]) != crate::jcs::to_string(arguments)
        {
            return invalid("The fleet command approved another operation or other arguments");
        }
        if physical && fleet["physical"] != true {
            return invalid("The fleet command was not approved as physical");
        }
        if physical && gateway["fleetPhysical"] != true {
            return invalid("The owner has not allowed fleet approvals for physical actions on this system");
        }
        if approved_by.is_empty() || req.caller.principal.as_deref() == Some(approved_by) {
            return invalid("The approver must be a person other than the initiator");
        }
        let note: String = format!("Fleet command {}", fleet["command"].as_str().unwrap_or(""));
        Ok(json!({"decision": "approve", "at": rfc3339(self.now), "by": approved_by,
            "presenceMethod": "fleet", "note": note}))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn digests_cover_every_field() {
        let f = json!({"command": "c", "operation": "POST /heart/v1/x", "arguments": {}, "physical": false,
            "selector": {}, "targets": ["a", "b"], "rollout": {"batchSize": 1}});
        let d = fleet_digest(&f);
        assert_eq!(d.len(), 64);
        for (k, v) in [("targets", json!(["a"])), ("physical", json!(true)), ("arguments", json!({"x": 1}))] {
            let mut g = f.clone();
            g[k] = v;
            assert_ne!(d, fleet_digest(&g), "{k}");
        }
        assert_ne!(fleet_signed_bytes(&d, "a", "1", "p", "t"), fleet_signed_bytes(&d, "b", "1", "p", "t"));
    }
}
