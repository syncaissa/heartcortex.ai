//! Ways a person proves presence: enrolled passkeys and CIBA devices (API
//! Standard 13.2 rule 13; Part 6, Section 3.5).
//!
//! The Core keeps the enrolled methods in its saved state. The host verifies
//! proofs (a WebAuthn assertion, say) against them, and tells the Core only
//! the digest a person proved, in [`Caller::presence`](crate::Caller).
use crate::api::problem;
use crate::core_impl::{text, Core, Request, Step};
use crate::time::rfc3339;
use crate::vocab::Kind;
use alloc::{
    string::{String, ToString},
    vec::Vec,
};
use serde_json::{json, Value};

/// Fields a person may send when enrolling (presence-method.schema.json).
const FIELDS: &[&str] = &["method", "label", "credentialId", "alg", "publicKey", "attestationObject", "loginHint"];

fn fail(status: u16, code: &str, detail: &str) -> Step {
    Step::Done(problem(status, code, detail))
}

fn reply(status: u16, value: &Value) -> Step {
    let mut r = problem(status, "x", "");
    r.content_type = "application/json".to_string();
    r.body = value.to_string().into_bytes();
    Step::Done(r)
}

/// A presence method as it is listed: never its key material.
pub(crate) fn public_method(m: &Value) -> Value {
    let mut m = m.clone();
    if let Some(map) = m.as_object_mut() {
        map.remove("publicKey");
        map.remove("attestationObject");
    }
    m
}

fn b64url(s: &str, min: usize, max: usize) -> bool {
    (min..=max).contains(&s.len()) && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_')
}

/// One WebAuthn credential a host may verify an assertion against.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Passkey {
    /// The person it belongs to: the `sub` of their tokens.
    pub principal: String,
    /// Credential ID, base64url.
    pub credential_id: String,
    /// `ES256` or `EdDSA`.
    pub alg: String,
    /// Public key, base64url: 65 bytes uncompressed for ES256, 32 for EdDSA.
    pub public_key: String,
}

/// How long a request waits for a press of the presence button, in seconds:
/// by default, and the least and most `card.presence.buttonWindowSec`.
pub const BUTTON_WINDOW_SEC: (u64, u64, u64) = (60, 10, 300);

impl Core {
    /// True if the Card offers the device's own button as presence
    /// (`card.presence.methods` lists `device-button`).
    pub(crate) fn button_offered(&self) -> bool {
        self.cfg
            .card
            .pointer("/presence/methods")
            .and_then(Value::as_array)
            .is_some_and(|m| m.contains(&json!("device-button")))
    }

    /// The Action waiting for a press now, if any. Only one waits at a time,
    /// so a press is never ambiguous.
    pub(crate) fn button_waiting(&self) -> Option<String> {
        self.st
            .actions
            .iter()
            .find(|(_, a)| {
                a["status"] == "awaiting-approval" && a["_buttonUntil"].as_u64().is_some_and(|u| u > self.now)
            })
            .map(|(id, _)| id.clone())
    }

    /// Marks a person's own request as waiting for the button, for the
    /// window the Card sets.
    pub(crate) fn await_button(&mut self, action: &str) {
        let (default, least, most) = BUTTON_WINDOW_SEC;
        let window = self
            .cfg
            .card
            .pointer("/presence/buttonWindowSec")
            .and_then(Value::as_u64)
            .unwrap_or(default)
            .clamp(least, most);
        let until = self.now + window * 1000;
        self.set_digest(action);
        if let Some(a) = self.st.actions.get_mut(action) {
            a["awaitingPresence"] = json!({"method": "device-button", "until": rfc3339(until)});
            a["_buttonUntil"] = json!(until);
        }
        self.record(
            "presence.button.waiting",
            "security",
            "info",
            None,
            "A request waits for a press of the device's button",
        );
        self.dirty = true;
    }

    /// The host saw a press of the device's presence button (API Standard
    /// 6.3, `device-button`). The one Action waiting for it, inside its
    /// window, runs as its person's own request with proof of presence.
    /// `None` when nothing waits: the press does nothing.
    pub fn button_pressed(&mut self, now: u64) -> Option<Step> {
        self.now = now;
        let id = self.button_waiting()?;
        // The same press is the machine's own presence control for its
        // Warden, which counts it itself (HEART Warden 1.0, Section 3 rule 8).
        if let Some(w) = self.warden.as_mut() {
            w.presence_pressed();
        }
        let action = self.st.actions.get(&id).cloned()?;
        let by = action.pointer("/initiator/id").cloned().unwrap_or(Value::Null);
        if let Some(a) = self.st.actions.get_mut(&id) {
            a["decision"] =
                json!({"decision": "approve", "at": rfc3339(now), "by": by, "presenceMethod": "device-button"});
            if let Some(m) = a.as_object_mut() {
                m.remove("_buttonUntil");
                m.remove("awaitingPresence");
            }
        }
        self.record(
            "presence.button.pressed",
            "security",
            "info",
            None,
            "The device's button confirmed a person's request",
        );
        self.set_action(&id, "approved", None);
        if let Some(stored) = self.st.requests.remove(&id) {
            let caller: crate::Caller = serde_json::from_value(stored["caller"].clone()).ok()?;
            return Some(self.run_operation(&id, &stored, caller));
        }
        Some(self.run_action(&id, None, crate::vocab::Level::Private))
    }

    /// The methods this system verifies: `card.presence.methods`, or
    /// `webauthn` when the Card does not say.
    fn methods_verified(&self) -> Vec<String> {
        self.cfg.card.pointer("/presence/methods").and_then(Value::as_array).map_or_else(
            || alloc::vec!["webauthn".to_string()],
            |m| m.iter().filter_map(Value::as_str).map(ToString::to_string).collect(),
        )
    }

    /// Why an enrolment cannot be accepted, checked before anyone is asked
    /// to approve it.
    pub(crate) fn method_refusal(&self, body: &Value) -> Option<Step> {
        let Some(map) = body.as_object() else {
            return Some(fail(400, "invalid-request", "The body must be a JSON object"));
        };
        if let Some(k) = map.keys().find(|k| !FIELDS.contains(&k.as_str())) {
            return Some(fail(400, "invalid-request", &alloc::format!("Unknown field {k}")));
        }
        let method = body["method"].as_str().unwrap_or("");
        if !matches!(method, "webauthn" | "ciba") {
            return Some(fail(400, "invalid-request", "method must be webauthn or ciba"));
        }
        if !self.methods_verified().iter().any(|m| m == method) {
            return Some(fail(
                501,
                "not-implemented",
                "This system does not verify that method (card.presence.methods)",
            ));
        }
        if body.get("label").is_some_and(|l| !l.as_str().is_some_and(|l| l.chars().count() <= 100)) {
            return Some(fail(400, "invalid-request", "label is text of at most 100 characters"));
        }
        if method == "ciba" {
            if !body["loginHint"].as_str().is_some_and(|h| !h.is_empty() && h.len() <= 256) {
                return Some(fail(400, "invalid-request", "ciba needs loginHint"));
            }
            return None;
        }
        let id = body["credentialId"].as_str().unwrap_or("");
        if !b64url(id, 16, 1366) {
            return Some(fail(400, "invalid-request", "credentialId must be base64url"));
        }
        let key = body["publicKey"].as_str().unwrap_or("");
        let key_ok = match body["alg"].as_str() {
            Some("ES256") => b64url(key, 87, 87),
            Some("EdDSA") => b64url(key, 43, 43),
            _ => return Some(fail(400, "invalid-request", "alg must be ES256 or EdDSA")),
        };
        if !key_ok {
            return Some(fail(400, "invalid-request", "publicKey must be the base64url key for alg"));
        }
        if body.get("attestationObject").is_some_and(|a| !a.as_str().is_some_and(|a| b64url(a, 1, 16384))) {
            return Some(fail(400, "invalid-request", "attestationObject must be base64url"));
        }
        if self.st.presence_methods.values().any(|m| m["credentialId"] == id) {
            return Some(fail(409, "conflict", "This credential is already enrolled"));
        }
        None
    }

    /// `POST /heart/v1/presence/methods`, once the gate let it through: for
    /// the person who asked, never for an approver.
    pub(crate) fn enrol_method(&mut self, body: &Value, req: &Request, gated: bool) -> Step {
        if req.caller.kind != Kind::Human {
            return fail(403, "capability-not-allowed", "Only a person manages presence methods");
        }
        if let Some(step) = self.method_refusal(body) {
            return step;
        }
        let owner = if gated {
            self.current_action
                .as_ref()
                .and_then(|a| self.st.actions.get(a))
                .and_then(|a| a.pointer("/initiator/id"))
                .and_then(Value::as_str)
                .map(ToString::to_string)
        } else {
            req.caller.principal.clone()
        };
        let Some(owner) = owner else {
            return fail(401, "unauthenticated", "Enrolling needs a signed-in person");
        };
        let id = self.uuid();
        let mut m = json!({"id": id, "principal": owner, "method": body["method"], "source": "api",
            "createdAt": rfc3339(self.now)});
        for k in ["label", "credentialId", "alg", "publicKey", "attestationObject", "loginHint"] {
            if let Some(v) = body.get(k) {
                m[k] = v.clone();
            }
        }
        self.st.presence_methods.insert(id, m.clone());
        self.dirty = true;
        self.record("security.presence.enrolled", "security", "warning", None, "A presence method was enrolled");
        reply(201, &public_method(&m))
    }

    /// `DELETE /heart/v1/presence/methods/{id}`: only lowers authority.
    pub(crate) fn remove_method(&mut self, id: &str, req: &Request) -> Step {
        if req.caller.kind != Kind::Human {
            return fail(403, "capability-not-allowed", "Only a person manages presence methods");
        }
        let Some(m) = self.st.presence_methods.get(id) else {
            return fail(404, "not-found", "No such presence method");
        };
        if m["source"] == "config" {
            return fail(409, "conflict", "This method is set in the system's configuration: remove it there");
        }
        let required = self.cfg.card.pointer("/presence/requireMethod") == Some(&json!(true));
        if required && self.st.presence_methods.len() == 1 {
            return fail(
                409,
                "conflict",
                "This system needs at least one presence method (card.presence.requireMethod)",
            );
        }
        self.st.presence_methods.remove(id);
        self.dirty = true;
        self.record("security.presence.removed", "security", "info", None, "A presence method was removed");
        let mut r = problem(204, "x", "");
        r.content_type = "application/json".to_string();
        r.body = Vec::new();
        Step::Done(r)
    }

    /// The passkeys a host verifies WebAuthn proofs against: those enrolled
    /// through the API and those its configuration seeded.
    pub fn passkeys(&self) -> Vec<Passkey> {
        self.st
            .presence_methods
            .values()
            .filter(|m| m["method"] == "webauthn")
            .map(|m| Passkey {
                principal: text(m, "principal"),
                credential_id: text(m, "credentialId"),
                alg: text(m, "alg"),
                public_key: text(m, "publicKey"),
            })
            .collect()
    }

    /// Replaces the methods that come from the host's configuration, which
    /// stays the seed (`source: "config"`). Call it after [`Core::restore`].
    pub fn seed_passkeys(&mut self, seeds: &[Passkey]) {
        let keep: Vec<String> = seeds.iter().map(|s| s.credential_id.clone()).collect();
        self.st
            .presence_methods
            .retain(|_, m| m["source"] != "config" || keep.iter().any(|k| m["credentialId"] == k.as_str()));
        for s in seeds {
            if let Some(m) =
                self.st.presence_methods.values_mut().find(|m| m["credentialId"] == s.credential_id.as_str())
            {
                if m["source"] == "config" {
                    m["principal"] = json!(s.principal);
                    m["alg"] = json!(s.alg);
                    m["publicKey"] = json!(s.public_key);
                }
                continue;
            }
            let id = self.uuid();
            let m = json!({"id": id, "principal": s.principal, "method": "webauthn", "credentialId": s.credential_id,
                "alg": s.alg, "publicKey": s.public_key, "source": "config", "createdAt": rfc3339(self.now)});
            self.st.presence_methods.insert(id, m);
        }
        self.dirty = true;
    }

    /// Records that a passkey proved presence just now (`lastUsedAt`).
    pub fn passkey_used(&mut self, credential_id: &str, now: u64) {
        if let Some(m) = self.st.presence_methods.values_mut().find(|m| m["credentialId"] == credential_id) {
            m["lastUsedAt"] = json!(rfc3339(now));
            self.dirty = true;
        }
    }
}
