//! Webhook subscriptions the HEART Gateway serves on behalf of pushed systems
//! (API Standard 9.3, "Limits for pushed systems" rule 2, and 8.1).
//!
//! A pushed system cannot be reached, so the Gateway keeps its subscribers
//! and sends them what the system pushes, with the rules of a direct system:
//! the caller needs `heart.subscribe` and an `Idempotency-Key`, sinks are
//! `https`, nothing goes out before the CloudEvents handshake, deliveries
//! are filtered to the subscriber's clearance exactly as a read would be,
//! signed (RFC 9421), retried, and a sink that keeps failing is suspended.
//!
//! This file holds the rules, with no I/O; `gateway.rs` makes the handshake
//! and sends.
use heart_core::time::rfc3339;
use heart_core::vocab::severity_rank;
use heart_core::{Caller, Level};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, HashSet};

/// At most this many subscriptions for one pushed system.
pub const MAX_PER_SYSTEM: usize = 64;
/// Idempotency keys kept per pushed system, oldest dropped first.
const MAX_KEYS: usize = 256;
const SEVERITIES: &[&str] = &["info", "warning", "error", "critical"];

/// A problem answer: status, code and detail.
pub type Problem = (u16, &'static str, String);

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
pub struct Subs {
    /// By ID. `_owner` and `_clearance` are kept with each and never shown.
    #[serde(default)]
    items: BTreeMap<String, Value>,
    /// `principal \x1f key` to `{hash, at, body}`: the first answer for a key.
    #[serde(default)]
    keys: BTreeMap<String, Value>,
}

fn shown(s: &Value) -> Value {
    let mut s = s.clone();
    if let Some(m) = s.as_object_mut() {
        m.retain(|k, _| !k.starts_with('_'));
    }
    s
}

fn bad(detail: &str) -> Problem {
    (400, "invalid-request", detail.to_string())
}

impl Subs {
    /// One subscription operation, by `operationId`, for one caller.
    /// `id` is the new subscription's ID, used only by `createSubscription`.
    #[allow(clippy::too_many_arguments)]
    pub fn handle(
        &mut self,
        op: &str,
        sub: &str,
        body: &[u8],
        key: Option<&str>,
        caller: &Caller,
        id: String,
        now_ms: u64,
    ) -> Result<(u16, Value), Problem> {
        let Some(principal) = caller.principal.as_deref() else {
            return Err((401, "unauthenticated", "This operation needs credentials".to_string()));
        };
        if !caller.has("heart.subscribe") {
            return Err((403, "insufficient-clearance", "Missing scope heart.subscribe".to_string()));
        }
        let mine = |s: &&Value| s["_owner"].as_str() == Some(principal);
        match op {
            "listSubscriptions" => {
                let items: Vec<Value> = self.items.values().filter(mine).map(shown).collect();
                Ok((200, json!({"items": items})))
            }
            "getSubscriptionsId" => self.items.get(sub).filter(mine).map(|s| (200, shown(s))).ok_or_else(not_found),
            "deleteSubscription" => {
                self.items.get(sub).filter(mine).ok_or_else(not_found)?;
                self.items.remove(sub);
                Ok((204, Value::Null))
            }
            "patchSubscriptionsId" => {
                self.items.get(sub).filter(mine).ok_or_else(not_found)?;
                let patch: Value = serde_json::from_slice(body).map_err(|_| bad("The body must be a JSON object"))?;
                let ok =
                    patch.as_object().is_some_and(|m| m.len() == 1 && m.get("paused").is_some_and(Value::is_boolean));
                if !ok {
                    return Err(bad("The body is {\"paused\": true or false}"));
                }
                let s = self.items.get_mut(sub).ok_or_else(not_found)?;
                s["paused"] = patch["paused"].clone();
                Ok((200, shown(s)))
            }
            "createSubscription" => self.create(body, key, principal, caller.clearance, id, now_ms),
            _ => Err((404, "not-found", "No such operation".to_string())),
        }
    }

    fn create(
        &mut self,
        body: &[u8],
        key: Option<&str>,
        principal: &str,
        clearance: Level,
        id: String,
        now_ms: u64,
    ) -> Result<(u16, Value), Problem> {
        // Every non-read POST carries a key (API Standard 5.5).
        let key = key.ok_or_else(|| bad("This operation needs an Idempotency-Key"))?;
        if !(8..=255).contains(&key.len()) {
            return Err(bad("Idempotency-Key must be 8 to 255 characters"));
        }
        let slot = format!("{principal}\u{1f}{key}");
        let hash: String = Sha256::digest(body).iter().map(|b| format!("{b:02x}")).collect();
        if let Some(seen) = self.keys.get(&slot) {
            if seen["hash"].as_str() != Some(hash.as_str()) {
                return Err((422, "idempotency-conflict", "Key reused with a different body".to_string()));
            }
            return Ok((201, seen["body"].clone()));
        }
        let req: Value = serde_json::from_slice(body).map_err(|_| bad("The body must be a JSON object"))?;
        let sink = req["sink"].as_str().unwrap_or("");
        let types = req["types"].as_array().filter(|t| !t.is_empty() && t.iter().all(Value::is_string));
        if !sink.starts_with("https://") || sink.len() > 2048 || types.is_none() {
            return Err(bad("sink must be https and types must not be empty"));
        }
        if req.get("minSeverity").is_some_and(|s| !s.as_str().is_some_and(|s| SEVERITIES.contains(&s))) {
            return Err(bad("minSeverity is info, warning, error or critical"));
        }
        if self.items.len() >= MAX_PER_SYSTEM {
            return Err((409, "conflict", "This system has as many subscriptions as the Gateway keeps".to_string()));
        }
        let mut sub = json!({"id": id, "sink": sink, "types": req["types"], "status": "pending-validation",
            "createdAt": rfc3339(now_ms), "_owner": principal, "_clearance": clearance.as_str()});
        if let Some(s) = req.get("minSeverity") {
            sub["minSeverity"] = s.clone();
        }
        self.items.insert(id, sub.clone());
        if self.keys.len() >= MAX_KEYS {
            let oldest = self.keys.iter().min_by_key(|(_, v)| v["at"].as_u64().unwrap_or(0)).map(|(k, _)| k.clone());
            if let Some(k) = oldest {
                self.keys.remove(&k);
            }
        }
        let body = shown(&sub);
        self.keys.insert(slot, json!({"hash": hash, "at": now_ms, "body": body}));
        Ok((201, body))
    }

    /// Subscriptions that still need the handshake: `(id, sink)`.
    pub fn pending(&self, validating: &HashSet<String>) -> Vec<(String, String)> {
        self.items
            .values()
            .filter(|s| s["status"] == "pending-validation")
            .filter_map(|s| Some((s["id"].as_str()?.to_string(), s["sink"].as_str()?.to_string())))
            .filter(|(id, _)| !validating.contains(id))
            .collect()
    }

    /// True while the subscription exists, is active and is not paused.
    pub fn is_active(&self, id: &str) -> bool {
        self.items.get(id).is_some_and(|s| s["status"] == "active" && s["paused"] != true)
    }

    /// Sets a subscription's status: `active` after the handshake,
    /// `suspended` when it failed or deliveries kept failing.
    pub fn set_status(&mut self, id: &str, status: &str) -> bool {
        match self.items.get_mut(id) {
            Some(s) if s["status"] != status => {
                s["status"] = json!(status);
                true
            }
            _ => false,
        }
    }

    /// Deliveries for one message the system pushed: `(subscription, sink,
    /// message)`. `view` gives the message as a reader at that clearance
    /// would get it, or `None` when such a reader may not have it.
    pub fn deliveries(&self, msg: &Value, view: impl Fn(Level) -> Option<Value>) -> Vec<(String, String, Value)> {
        let kind = &msg["type"];
        let severity = msg["data"]["severity"].as_str().unwrap_or("");
        self.items
            .values()
            .filter(|s| s["status"] == "active" && s["paused"] != true)
            .filter(|s| s["types"].as_array().is_some_and(|t| t.contains(kind)))
            .filter(|s| severity_rank(severity) >= s["minSeverity"].as_str().map_or(0, severity_rank))
            .filter_map(|s| {
                let clearance = s["_clearance"].as_str().and_then(Level::parse).unwrap_or(Level::Public);
                Some((s["id"].as_str()?.to_string(), s["sink"].as_str()?.to_string(), view(clearance)?))
            })
            .collect()
    }
}

fn not_found() -> Problem {
    (404, "not-found", "No such subscription".to_string())
}

#[cfg(test)]
mod tests {
    use super::*;
    use heart_core::Kind;

    fn caller(who: &str, clearance: Level, scopes: &str) -> Caller {
        Caller {
            principal: Some(who.to_string()),
            kind: Kind::Human,
            clearance,
            scopes: scopes.split(' ').map(str::to_string).collect(),
            presence: None,
            local: false,
            qualifications: Vec::new(),
        }
    }

    fn create(s: &mut Subs, c: &Caller, body: &Value, key: &str, id: &str) -> Result<(u16, Value), Problem> {
        s.handle("createSubscription", "", body.to_string().as_bytes(), Some(key), c, id.to_string(), 0)
    }

    #[test]
    fn creating_needs_the_scope_a_key_and_an_https_sink() {
        let mut s = Subs::default();
        let body = json!({"sink": "https://hooks.example/x", "types": ["heart.pulse"]});
        let none = Caller::anonymous();
        assert_eq!(create(&mut s, &none, &body, "key-00001", "a").unwrap_err().0, 401);
        let reader = caller("r", Level::Public, "heart.read");
        assert_eq!(create(&mut s, &reader, &body, "key-00001", "a").unwrap_err().0, 403);
        let sub = caller("r", Level::Public, "heart.subscribe");
        let raw = body.to_string();
        let no_key = s.handle("createSubscription", "", raw.as_bytes(), None, &sub, "a".into(), 0);
        assert_eq!(no_key.unwrap_err().0, 400);
        let http = json!({"sink": "http://hooks.example/x", "types": ["heart.pulse"]});
        assert_eq!(create(&mut s, &sub, &http, "key-00002", "a").unwrap_err().0, 400);
        let empty = json!({"sink": "https://hooks.example/x", "types": []});
        assert_eq!(create(&mut s, &sub, &empty, "key-00003", "a").unwrap_err().0, 400);
        let severity = json!({"sink": "https://hooks.example/x", "types": ["heart.pulse"], "minSeverity": "loud"});
        assert_eq!(create(&mut s, &sub, &severity, "key-00004", "a").unwrap_err().0, 400);
        let (status, made) = create(&mut s, &sub, &body, "key-00005", "a").unwrap();
        assert_eq!(status, 201);
        assert_eq!(made["status"], "pending-validation");
        assert!(made.get("_owner").is_none() && made.get("_clearance").is_none(), "internal fields stay hidden");
    }

    #[test]
    fn a_repeated_key_gives_the_first_answer_and_another_body_is_a_conflict() {
        let mut s = Subs::default();
        let c = caller("r", Level::Internal, "heart.subscribe");
        let body = json!({"sink": "https://hooks.example/x", "types": ["heart.pulse"]});
        let first = create(&mut s, &c, &body, "key-00001", "a").unwrap();
        assert_eq!(create(&mut s, &c, &body, "key-00001", "b").unwrap(), first);
        let other = json!({"sink": "https://hooks.example/y", "types": ["heart.pulse"]});
        assert_eq!(create(&mut s, &c, &other, "key-00001", "c").unwrap_err().0, 422);
        assert_eq!(
            s.handle("listSubscriptions", "", b"", None, &c, String::new(), 0).unwrap().1["items"]
                .as_array()
                .unwrap()
                .len(),
            1
        );
    }

    #[test]
    fn each_caller_sees_and_changes_only_their_own() {
        let mut s = Subs::default();
        let alice = caller("alice", Level::Internal, "heart.subscribe");
        let bob = caller("bob", Level::Internal, "heart.subscribe");
        create(&mut s, &alice, &json!({"sink": "https://a.example/", "types": ["heart.pulse"]}), "key-00001", "a")
            .unwrap();
        let list =
            |s: &mut Subs, c: &Caller| s.handle("listSubscriptions", "", b"", None, c, String::new(), 0).unwrap().1;
        assert_eq!(list(&mut s, &bob)["items"], json!([]));
        assert_eq!(s.handle("getSubscriptionsId", "a", b"", None, &bob, String::new(), 0).unwrap_err().0, 404);
        assert_eq!(s.handle("deleteSubscription", "a", b"", None, &bob, String::new(), 0).unwrap_err().0, 404);
        let pause = br#"{"paused": true}"#;
        assert_eq!(
            s.handle("patchSubscriptionsId", "a", b"{\"x\":1}", None, &alice, String::new(), 0).unwrap_err().0,
            400
        );
        assert_eq!(
            s.handle("patchSubscriptionsId", "a", pause, None, &alice, String::new(), 0).unwrap().1["paused"],
            true
        );
        assert_eq!(s.handle("deleteSubscription", "a", b"", None, &alice, String::new(), 0).unwrap().0, 204);
        assert_eq!(list(&mut s, &alice)["items"], json!([]));
    }

    #[test]
    fn only_active_unpaused_matching_subscriptions_get_a_message_at_their_clearance() {
        let mut s = Subs::default();
        let public = caller("p", Level::Public, "heart.subscribe");
        let internal = caller("i", Level::Internal, "heart.subscribe");
        let pulse = json!({"sink": "https://a.example/", "types": ["heart.pulse"]});
        create(&mut s, &public, &pulse, "key-00001", "pub").unwrap();
        create(&mut s, &internal, &pulse, "key-00002", "int").unwrap();
        let alerts = json!({"sink": "https://b.example/", "types": ["heart.arrhythmia"], "minSeverity": "error"});
        create(&mut s, &internal, &alerts, "key-00003", "alerts").unwrap();
        let msg = json!({"type": "heart.pulse", "heartprivacy": "internal", "data": {"status": "healthy"}});
        let view = |l: Level| Some(json!({"level": l.as_str()}));
        assert!(s.deliveries(&msg, view).is_empty(), "nothing before the handshake");
        assert_eq!(s.pending(&HashSet::new()).len(), 3);
        assert!(s.pending(&HashSet::from(["pub".to_string()])).iter().all(|(id, _)| id != "pub"));
        for id in ["pub", "int", "alerts"] {
            assert!(s.set_status(id, "active"));
        }
        assert!(!s.set_status("pub", "active"), "unchanged");
        let mut got = s.deliveries(&msg, view);
        got.sort_by(|a, b| a.0.cmp(&b.0));
        assert_eq!(got.len(), 2);
        assert_eq!(got[0], ("int".to_string(), "https://a.example/".to_string(), json!({"level": "internal"})));
        assert_eq!(got[1].2, json!({"level": "public"}), "each at its own clearance");
        assert_eq!(
            s.deliveries(&msg, |l| (l >= Level::Internal).then(|| json!({}))).len(),
            1,
            "none where a reader gets none"
        );
        s.handle("patchSubscriptionsId", "int", br#"{"paused": true}"#, None, &internal, String::new(), 0).unwrap();
        assert_eq!(s.deliveries(&msg, view).len(), 1, "paused: nothing");
        let warn = json!({"type": "heart.arrhythmia", "data": {"severity": "warning"}});
        let crit = json!({"type": "heart.arrhythmia", "data": {"severity": "critical"}});
        assert!(s.deliveries(&warn, view).is_empty(), "below minSeverity");
        assert_eq!(s.deliveries(&crit, view).len(), 1);
        s.set_status("alerts", "suspended");
        assert!(s.deliveries(&crit, view).is_empty(), "suspended: nothing");
    }

    #[test]
    fn a_system_has_a_bounded_number_of_subscriptions() {
        let mut s = Subs::default();
        let c = caller("r", Level::Public, "heart.subscribe");
        for i in 0..MAX_PER_SYSTEM {
            let body = json!({"sink": format!("https://a.example/{i}"), "types": ["heart.pulse"]});
            create(&mut s, &c, &body, &format!("key-{i:05}"), &format!("s{i}")).unwrap();
        }
        let body = json!({"sink": "https://a.example/last", "types": ["heart.pulse"]});
        assert_eq!(create(&mut s, &c, &body, "key-last1", "last").unwrap_err().0, 409);
    }
}
