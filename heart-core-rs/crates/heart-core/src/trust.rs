//! The modules `security`, `platform`, `provisioning`, `peers` and `native`
//! (API Standard 10.1, 13.2 rules 7, 8 and 20, and 14.6), and the allowlist
//! of module `control` (6.3 and 13.2 rule 10). Keys stay with the host: it
//! signs evidence ([`Effect::Attest`]), rotates the identity key
//! ([`Effect::RotateKey`]) and keeps a new claim code where only someone at
//! the device can read it ([`Effect::ClaimCode`]). The Core decides.
//!
//! Settings, all optional, in [`Config::modules`](crate::Config):
//!
//! - `security`: `{"tls": bool, "secureBoot": bool, "certificateExpiresAt":
//!   time, "auditCapacity": 1000}`.
//! - `platform`: `{"hardware", "os", "power", "network", "clock",
//!   "location"}`, as in `platform.schema.json`. The host reports power,
//!   network and clock as they change (`{"platform": {...}}`).
//! - `provisioning`: `{"codeSha256": hex, "maxAttempts": 5, "lockSec": 3600,
//!   "localOnly": false}`. Without `codeSha256` nothing can be claimed.
//! - `peers`: `{"max": 100}`.
//! - `native`: `{"protocols": ["modbus-tcp"], "targets": [target],
//!   "allowWrites": false, "protected": [{"target", "register"}],
//!   "timeoutMs": 2000, "maxRequestBytes": 4096}`. `process` is never open.
//!
//! Every store is bounded, with the defaults above and hard ceilings.
use crate::api::{done, fail, finish, json_reply, native_problem};
use crate::core_impl::{b64url, normalize_allow, text, Cont, Core, Request, Step};
use crate::gate::Risk;
use crate::manage::only_keys;
use crate::modules::{cut, redact, setting_of};
use crate::time::{parse_rfc3339, rfc3339};
use crate::vocab::{Kind, Level};
use crate::Effect;
use alloc::{
    format,
    string::{String, ToString},
    vec::Vec,
};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};

const CLOUDEVENT: &str = "application/cloudevents+json";
/// Audit entries kept, by default and at most.
pub const AUDIT_CAPACITY: (u64, u64) = (1000, 100_000);
/// Peers kept, by default and at most.
pub const PEERS: (u64, u64) = (100, 10_000);
/// Wrong claim codes before claims stop, by default and at most.
pub const CLAIM_ATTEMPTS: (u64, u64) = (5, 20);
/// How long claims stop after too many wrong codes, in seconds, by default and at most.
pub const CLAIM_LOCK_SEC: (u64, u64) = (3600, 86_400);
/// Claims started by key exchange and not finished, at most at once.
pub const CLAIM_SESSIONS: usize = 4;
/// How long a started claim waits for its finish, in seconds.
pub const CLAIM_SESSION_SEC: u64 = 120;

/// A claim between `claim/start` and `claim/finish` (13.2 rule 8).
#[derive(Debug)]
pub struct ClaimSession {
    sid: Vec<u8>,
    isk: [u8; 64],
    share: Vec<u8>,
    ada: Vec<u8>,
    yb: [u8; 32],
    adb: Vec<u8>,
    owner: Value,
    until: u64,
}
/// A native request's time limit in ms, by default and at most.
pub const NATIVE_TIMEOUT_MS: (u64, u64) = (2000, 30_000);
/// Largest native request in bytes, by default and at most.
pub const NATIVE_REQUEST_BYTES: (u64, u64) = (4096, 65_536);
/// How long an old identity key stays served after a rotation (API Standard 10.1 rule 7).
pub const ROTATION_OVERLAP_SEC: u64 = 604_800;
/// Most allowlist entries.
pub const ALLOWLIST_MAX: usize = 200;
const CATEGORIES: [&str; 6] = ["access", "change", "action", "valve", "security", "native"];
const OUTCOMES: [&str; 3] = ["allowed", "denied", "failed"];

pub(crate) fn sha_hex(bytes: &[u8]) -> String {
    Sha256::digest(bytes).iter().map(|b| format!("{b:02x}")).collect()
}

fn hex_bytes(s: &str) -> Option<Vec<u8>> {
    if s.len() % 2 != 0 {
        return None;
    }
    (0..s.len()).step_by(2).map(|i| u8::from_str_radix(s.get(i..i + 2)?, 16).ok()).collect()
}

/// Compares two digests in time that does not depend on where they differ.
fn same_digest(a: &[u8], b: &[u8]) -> bool {
    a.len() == b.len() && a.iter().zip(b).fold(0u8, |acc, (x, y)| acc | (x ^ y)) == 0
}

/// The public half of an Ed25519 JWK, or why it is not one. A key with a
/// private part (`d`) is refused: it must never be sent.
pub(crate) fn public_jwk(v: &Value) -> Result<Value, &'static str> {
    if v.get("d").is_some() {
        return Err("The key must be public: it holds a private part (d)");
    }
    let x =
        v["x"].as_str().filter(|x| x.len() == 43 && x.bytes().all(|b| b.is_ascii_alphanumeric() || b"-_".contains(&b)));
    match (v["kty"].as_str(), v["crv"].as_str(), x) {
        (Some("OKP"), Some("Ed25519"), Some(x)) => Ok(json!({"kty": "OKP", "crv": "Ed25519", "x": x})),
        _ => Err("The key must be an Ed25519 public JWK: {\"kty\": \"OKP\", \"crv\": \"Ed25519\", \"x\"}"),
    }
}

/// RFC 7638 thumbprint of an Ed25519 public JWK, base64url.
pub(crate) fn jwk_thumbprint(jwk: &Value) -> String {
    let canon = format!("{{\"crv\":\"Ed25519\",\"kty\":\"OKP\",\"x\":\"{}\"}}", jwk["x"].as_str().unwrap_or(""));
    b64url(&Sha256::digest(canon.as_bytes()))
}

fn base32(bytes: &[u8]) -> String {
    const ALPHABET: &[u8; 32] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
    let mut out = String::new();
    let (mut buffer, mut bits) = (0u32, 0u32);
    for b in bytes {
        buffer = (buffer << 8) | u32::from(*b);
        bits += 8;
        while bits >= 5 {
            bits -= 5;
            out.push(ALPHABET[((buffer >> bits) & 31) as usize] as char);
        }
    }
    if bits > 0 {
        out.push(ALPHABET[((buffer << (5 - bits)) & 31) as usize] as char);
    }
    out
}

/// True if `new` lets something run automatically that `old` does not: a
/// new target or initiator, or an envelope that names a new argument, goes
/// further, allows a bigger step, more Trials a day or a shorter cooldown.
pub(crate) fn allowlist_widens(old: &[Value], new: &[Value]) -> bool {
    new.iter().any(|n| {
        let target = &n["target"];
        let initiators: Vec<&Value> = n["initiators"].as_array().map(|a| a.iter().collect()).unwrap_or_default();
        initiators.iter().any(|i| {
            let Some(o) = old
                .iter()
                .find(|o| o["target"] == *target && o["initiators"].as_array().is_some_and(|a| a.contains(i)))
            else {
                return true;
            };
            envelope_widens(&o["envelope"], &n["envelope"])
        })
    })
}

fn envelope_widens(old: &Value, new: &Value) -> bool {
    // Without an envelope no argument may change automatically.
    if !new.is_object() {
        return false;
    }
    if !old.is_object() {
        return true;
    }
    let Some(args) = new["arguments"].as_object() else { return false };
    let more = |o: &Value, n: &Value, larger_is_wider: bool| match (o.as_f64(), n.as_f64()) {
        (Some(_), None) => true,
        (Some(a), Some(b)) => {
            if larger_is_wider {
                b > a
            } else {
                b < a
            }
        }
        _ => false,
    };
    args.iter().any(|(name, n)| {
        let o = &old["arguments"][name];
        !o.is_object()
            || n["min"].as_f64().zip(o["min"].as_f64()).is_none_or(|(a, b)| a < b)
            || n["max"].as_f64().zip(o["max"].as_f64()).is_none_or(|(a, b)| a > b)
            || more(&o["maxStep"], &n["maxStep"], true)
    }) || more(&old["maxPerDay"], &new["maxPerDay"], true)
        || more(&old["cooldownSec"], &new["cooldownSec"], false)
}

impl Core {
    // ---- start -------------------------------------------------------------

    /// Checks the settings of these modules.
    pub(crate) fn trust_start(&mut self) -> Result<(), String> {
        let s = self.module("security").clone();
        if s.get("certificateExpiresAt").is_some_and(|t| !t.as_str().is_some_and(|t| parse_rfc3339(t).is_some())) {
            return Err("security.certificateExpiresAt must be an RFC 3339 time".to_string());
        }
        let p = self.module("provisioning").clone();
        if p.get("codeSha256").is_some_and(|c| !c.as_str().is_some_and(|c| c.len() == 64 && hex_bytes(c).is_some())) {
            return Err("provisioning.codeSha256 is the SHA-256 of the claim code, in hex".to_string());
        }
        let n = self.module("native").clone();
        if let Some(list) = n.get("protocols") {
            let names: Vec<&str> =
                list.as_array().map(|a| a.iter().filter_map(Value::as_str).collect()).unwrap_or_default();
            if names.len() != list.as_array().map_or(usize::MAX, Vec::len) || names.iter().any(|x| x.is_empty()) {
                return Err("native.protocols lists protocol names".to_string());
            }
            if names.contains(&"process") {
                return Err("native.protocols cannot list process: passthrough never runs programs".to_string());
            }
        }
        if n.get("targets").is_some_and(|t| !t.as_array().is_some_and(|a| a.iter().all(Value::is_string))) {
            return Err("native.targets lists targets such as tcp:host:port:unit".to_string());
        }
        if n.get("protected").is_some_and(|t| !t.as_array().is_some_and(|a| a.iter().all(|e| e["target"].is_string())))
        {
            return Err("native.protected lists {\"target\", \"register\"}".to_string());
        }
        let pl = self.module("platform").clone();
        if !pl.is_null() && !pl.is_object() {
            return Err("platform is an object as in platform.schema.json".to_string());
        }
        self.live.allowlist_configured = sha_hex(json!(self.cfg.allowlist).to_string().as_bytes());
        Ok(())
    }

    /// After saved state is loaded: the allowlist stays as changed through
    /// the API, unless the configured one changed since.
    pub(crate) fn trust_restored(&mut self) {
        if self.st.allowlist["_configured"] == self.live.allowlist_configured.as_str() {
            if let Some(entries) = self.st.allowlist["entries"].as_array() {
                self.cfg.allowlist = entries.iter().map(normalize_allow).collect();
            }
        } else {
            self.st.allowlist = Value::Null;
        }
        let cap = setting_of(self.module("security"), "auditCapacity", AUDIT_CAPACITY) as usize;
        while self.st.audit.len() > cap {
            self.st.audit.pop_front();
        }
    }

    // ---- audit -------------------------------------------------------------

    /// Adds an entry to the audit log, chained to the one before it by the
    /// SHA-256 of its RFC 8785 JSON (13.2 rule 7).
    pub(crate) fn audit(
        &mut self,
        category: &str,
        outcome: &str,
        operation: Option<&str>,
        target: Option<&str>,
        actor: Option<&str>,
        detail: Value,
    ) {
        if !self.module_on("security") {
            return;
        }
        let mut entry = json!({"sequence": self.st.audit_next, "time": rfc3339(self.now), "category": category, "outcome": outcome});
        if let Some(o) = operation {
            entry["operation"] = json!(cut(o, 300));
        }
        if let Some(t) = target.filter(|t| !t.is_empty()) {
            entry["target"] = json!(cut(t, 300));
        }
        entry["actor"] = json!(actor.unwrap_or("anonymous"));
        if detail.is_object() {
            entry["detail"] = detail;
        }
        if !self.st.audit_hash.is_empty() {
            entry["previousHash"] = json!(self.st.audit_hash);
        }
        self.st.audit_hash = sha_hex(crate::jcs::to_string(&entry).as_bytes());
        self.st.audit_next += 1;
        let cap = setting_of(self.module("security"), "auditCapacity", AUDIT_CAPACITY) as usize;
        while self.st.audit.len() >= cap {
            self.st.audit.pop_front();
        }
        self.st.audit.push_back(entry);
        self.dirty = true;
    }

    /// What will be logged of a request once its outcome is known: every
    /// request that may change something, and any refused read.
    pub(crate) fn audit_begin(
        &self,
        id: &str,
        risk: &str,
        req: &Request,
        params: &[(String, String)],
    ) -> Option<Value> {
        if !self.module_on("security") || id == "postBatch" {
            return None;
        }
        let category = match id {
            "postNativeProtocol" => "native",
            "invokeCapability" | "decideAction" => "action",
            "postSecurityRotate"
            | "postProvisioningClaim"
            | "postProvisioningClaimStart"
            | "postProvisioningClaimFinish"
            | "postProvisioningTransfer"
            | "putPeersId"
            | "deletePeersId"
            | "postPresenceMethods"
            | "deletePresenceMethodsId" => "security",
            "putValvePolicy" | "postConsents" | "deleteConsentsId" | "postDataExport" | "postDataErase" => "valve",
            _ if req.method == "GET" || risk == "read" => "access",
            _ => "change",
        };
        let mut detail = json!({"kind": req.caller.kind.as_str()});
        if id == "postNativeProtocol" {
            // The content is never logged, only its digest (14.6 rule 5).
            let body: Value = serde_json::from_slice(&req.body).unwrap_or(Value::Null);
            let content = json!({"target": body["target"], "request": body["request"]});
            detail["sha256"] = json!(sha_hex(crate::jcs::to_string(&content).as_bytes()));
        }
        Some(json!({"category": category, "operation": format!("{} {}", req.method, req.path),
            "target": params.first().map(|(_, v)| v.clone()), "actor": req.caller.principal,
            "detail": detail, "_onlyDenied": category == "access"}))
    }

    /// Writes a pending entry with the request's outcome, or keeps it until
    /// the host's effect ends.
    pub(crate) fn audit_end(&mut self, entry: Value, step: &Step) {
        match step {
            Step::Effect { token, .. } => {
                self.audit_tokens.insert(*token, entry);
            }
            Step::Done(r) => {
                if matches!(r.status, 404 | 501) {
                    return;
                }
                let code = if r.status >= 400 { r.json()["code"].as_str().map(ToString::to_string) } else { None };
                let denied = matches!(r.status, 401 | 403 | 429)
                    || matches!(code.as_deref(), Some("autonomy-stopped" | "guard-failed" | "valve-blocked"));
                if entry["_onlyDenied"] == true && !denied {
                    return;
                }
                let outcome = if r.status < 400 {
                    "allowed"
                } else if denied {
                    "denied"
                } else {
                    "failed"
                };
                let mut detail = entry["detail"].clone();
                detail["status"] = json!(r.status);
                if let Some(c) = code {
                    detail["code"] = json!(c);
                }
                let answer = if r.status < 400 { r.json() } else { Value::Null };
                if answer["type"] == "heart.action" {
                    detail["actionId"] = answer["data"]["id"].clone();
                    detail["actionStatus"] = answer["data"]["status"].clone();
                }
                self.audit(
                    entry["category"].as_str().unwrap_or("change"),
                    outcome,
                    entry["operation"].as_str(),
                    entry["target"].as_str(),
                    entry["actor"].as_str(),
                    detail,
                );
            }
        }
    }

    /// Logs an Action that a person denied, or the system refused or let expire.
    pub(crate) fn audit_action(&mut self, id: &str, status: &str) {
        if !matches!(status, "denied" | "refused" | "expired") || !self.module_on("security") {
            return;
        }
        let Some(a) = self.st.actions.get(id).cloned() else { return };
        let operation = a["operation"].as_str().or_else(|| a["capability"].as_str()).unwrap_or("").to_string();
        let actor = a
            .pointer("/decision/by")
            .and_then(Value::as_str)
            .or_else(|| a.pointer("/initiator/id").and_then(Value::as_str))
            .map(ToString::to_string);
        self.audit("action", "denied", Some(&operation), Some(id), actor.as_deref(), json!({"actionStatus": status}));
    }

    fn audit_list(&mut self, req: &Request) -> Step {
        let category = req.param("category");
        if category.is_some_and(|c| !CATEGORIES.contains(&c)) {
            return fail(400, "invalid-request", "category is access, change, action, valve, security or native");
        }
        let outcome = req.param("outcome");
        if outcome.is_some_and(|o| !OUTCOMES.contains(&o)) {
            return fail(400, "invalid-request", "outcome is allowed, denied or failed");
        }
        let cursor = match req.param("cursor").map(str::parse::<u64>) {
            None => None,
            Some(Ok(c)) => Some(c),
            Some(Err(_)) => return fail(400, "invalid-request", "cursor is not one this system gave"),
        };
        let first = self.st.audit.front().and_then(|e| e["sequence"].as_u64()).unwrap_or(self.st.audit_next);
        let gap = cursor.is_some_and(|c| c < first);
        let limit = crate::api::limit(req);
        let mut picked = Vec::new();
        let mut next = None;
        for e in self.st.audit.iter().filter(|e| e["sequence"].as_u64().unwrap_or(0) >= cursor.unwrap_or(0)) {
            if picked.len() >= limit {
                next = e["sequence"].as_u64();
                break;
            }
            if category.is_some_and(|c| e["category"] != c) || outcome.is_some_and(|o| e["outcome"] != o) {
                continue;
            }
            picked.push(e.clone());
        }
        let clearance = req.caller.clearance;
        let items: Vec<Value> = picked
            .into_iter()
            .map(|e| {
                let m = self.envelope("heart.audit", e);
                self.view(&m, clearance)
            })
            .collect();
        json_reply(200, &json!({"items": items, "nextCursor": next.map(|n| n.to_string()), "gap": gap}))
    }

    // ---- security ----------------------------------------------------------

    /// The rotation statement while the old key is still served.
    pub(crate) fn rotation_statement(&self) -> Option<String> {
        let r = &self.st.security["rotation"];
        if r["untilMs"].as_u64().is_some_and(|u| u > self.now) {
            r["statement"].as_str().map(ToString::to_string)
        } else {
            None
        }
    }

    fn security_data(&self) -> Value {
        let s = self.module("security");
        let mut d = json!({
            "keyVersion": self.st.security["keyVersion"].as_str().unwrap_or("1"),
            "tls": s["tls"].as_bool().unwrap_or(false),
            "presenceMethods": self.st.presence_methods.len(),
            "updateKeys": self.module("software")["keys"].as_array().map_or(0, Vec::len),
            "auditEntries": self.st.audit.len(),
        });
        if let Some(b) = s["secureBoot"].as_bool() {
            d["secureBoot"] = json!(b);
        }
        if let Some(t) = s["certificateExpiresAt"].as_str() {
            d["certificateExpiresAt"] = json!(t);
        }
        if let Some(t) = self.st.security["lastRotation"].as_str() {
            d["lastRotation"] = json!(t);
        }
        let id = &self.cfg.card["identity"];
        if id.is_object() {
            let mut identity = json!({"kid": id["kid"], "thumbprint": id["thumbprint"]});
            if self.rotation_statement().is_some() {
                let r = &self.st.security["rotation"];
                identity["previousThumbprint"] = r["previousThumbprint"].clone();
                identity["overlapUntil"] = json!(rfc3339(r["untilMs"].as_u64().unwrap_or(0)));
            }
            d["identity"] = identity;
        }
        if self.module_on("provisioning") {
            let owner = &self.st.provisioning["owner"];
            d["claimable"] = json!(!owner.is_object());
            if owner.is_object() {
                let mut o = json!({"thumbprint": owner["thumbprint"], "claimedAt": owner["claimedAt"]});
                if let Some(i) = owner["issuer"].as_str() {
                    o["issuer"] = json!(i);
                }
                d["owner"] = o;
            }
        }
        d
    }

    fn security_message(&mut self) -> Value {
        let data = self.security_data();
        self.envelope("heart.security", data)
    }

    fn attestation(&mut self, req: &Request) -> Step {
        if req.caller.clearance < Level::Internal {
            return fail(403, "insufficient-clearance", "Attestation evidence needs internal clearance");
        }
        let Some(nonce) =
            req.param("nonce").filter(|n| (8..=128).contains(&n.len()) && n.bytes().all(|b| b.is_ascii_graphic()))
        else {
            return fail(
                400,
                "invalid-request",
                "nonce is required: 8 to 128 printable characters, chosen by the caller",
            );
        };
        let system = self.cfg.card["system"]["id"].clone();
        let software: Vec<Value> = self.module("software")["packages"]
            .as_array()
            .into_iter()
            .flatten()
            .map(|p| {
                let name = text(p, "name");
                let mut out = json!({"name": name, "version": self.installed_version(&name).unwrap_or_else(|| text(p, "version"))});
                if let Some(d) = self.st.software["digests"][&name].as_str() {
                    out["sha256"] = json!(d);
                }
                out
            })
            .collect();
        let rules: Vec<Value> =
            self.cfg.rules.iter().filter(|r| r["status"] == "adopted").map(|r| r["id"].clone()).collect();
        let claims = json!({
            "eat_nonce": nonce, "iss": system, "iat": self.now / 1000, "system": system,
            "keyVersion": self.st.security["keyVersion"].as_str().unwrap_or("1"),
            "card": sha_hex(crate::jcs::to_string(&self.cfg.card).as_bytes()),
            "software": software,
            "configRevision": self.st.config_revisions.back().map_or(Value::Null, |r| r["revision"].clone()),
            "policies": {
                "valve": self.st.valve_policy["revision"].clone(),
                "ai": self.st.ai_policy["revision"].clone(),
                "allowlist": sha_hex(crate::jcs::to_string(&json!(self.cfg.allowlist)).as_bytes()),
                "playbooks": sha_hex(crate::jcs::to_string(&json!(rules)).as_bytes()),
                "autonomyMax": self.st.max,
                "mode": self.mode(),
            },
            "secureBoot": self.module("security")["secureBoot"].clone(),
        });
        let token = self.token(Cont::Attest { clearance: req.caller.clearance });
        Step::Effect { token, effect: Effect::Attest { claims } }
    }

    pub(crate) fn finish_attest(&mut self, result: Result<Value, String>, clearance: Level) -> Step {
        let jws =
            result.ok().and_then(|v| v["jws"].as_str().map(ToString::to_string)).filter(|j| j.split('.').count() == 3);
        let Some(jws) = jws else {
            return fail(500, "internal-error", "The identity key could not sign the evidence");
        };
        let mut data = self.security_data();
        data["attestation"] = json!(jws);
        let m = self.envelope("heart.security", data);
        self.reply(&m, clearance)
    }

    /// Checks a rotation before anyone is asked to approve it.
    pub(crate) fn rotate_check(&self, body: &Value) -> Result<(), Step> {
        if !only_keys(body, &["key", "reason"]) {
            return Err(fail(400, "invalid-request", "The body is {\"key\": \"identity\", \"reason\"}"));
        }
        if body.get("key").is_some_and(|k| k != "identity") {
            return Err(fail(400, "invalid-request", "key is identity: the TLS certificate is managed with the host"));
        }
        if body.get("reason").is_some_and(|r| !r.as_str().is_some_and(|r| r.len() <= 2000)) {
            return Err(fail(400, "invalid-request", "reason is text, at most 2000 characters"));
        }
        if !self.cfg.card["identity"].is_object() {
            return Err(fail(409, "conflict", "This system has no identity key to rotate"));
        }
        // A second rotation now would stop serving a key peers may still pin.
        if self.rotation_statement().is_some() {
            return Err(fail(409, "conflict", "The last rotation's 7 days still run; peers may still pin the old key"));
        }
        Ok(())
    }

    fn rotate(&mut self, body: &Value, req: &Request) -> Step {
        if let Err(step) = self.rotate_check(body) {
            return step;
        }
        let action = self.current_action.clone();
        if let Some(a) = &action {
            self.set_action(a, "running", None);
        }
        let system = text(&self.cfg.card["system"], "id");
        let token = self.token(Cont::RotateKey { action: action.clone(), clearance: req.caller.clearance });
        Step::Effect { token, effect: Effect::RotateKey { action, system, overlap_sec: ROTATION_OVERLAP_SEC } }
    }

    pub(crate) fn finish_rotate(
        &mut self,
        action: Option<String>,
        result: Result<Value, String>,
        clearance: Level,
    ) -> Step {
        let checked = result.and_then(|v| {
            let ok = v["kid"].as_str().is_some_and(|k| !k.is_empty() && k.len() <= 200)
                && v["thumbprint"].as_str().is_some_and(|t| t.len() == 43)
                && v["previousThumbprint"].as_str().is_some_and(|t| t.len() == 43)
                && v["statement"].as_str().is_some_and(|s| s.split('.').count() == 3)
                && v["at"].as_str().and_then(parse_rfc3339).is_some();
            if ok {
                Ok(v)
            } else {
                Err("The host's answer is not a rotation".to_string())
            }
        });
        let v = match checked {
            Ok(v) => v,
            Err(e) => {
                let e = redact(&e, &self.live.secrets);
                self.record("security.key.rotation-failed", "security", "error", None, &e);
                return match action {
                    Some(a) => {
                        self.set_action(&a, "failed", Some(&e));
                        self.reply_action_at(&a, clearance, 0)
                    }
                    None => fail(500, "internal-error", &e),
                };
            }
        };
        let at = parse_rfc3339(v["at"].as_str().unwrap_or("")).unwrap_or(self.now);
        let version = self.st.security["keyVersion"].as_str().and_then(|s| s.parse::<u64>().ok()).unwrap_or(1) + 1;
        self.cfg.card["identity"]["kid"] = v["kid"].clone();
        self.cfg.card["identity"]["thumbprint"] = v["thumbprint"].clone();
        self.st.security = json!({"keyVersion": version.to_string(), "lastRotation": rfc3339(at),
            "rotation": {"statement": v["statement"], "previousThumbprint": v["previousThumbprint"],
                         "untilMs": at + ROTATION_OVERLAP_SEC * 1000}});
        self.dirty = true;
        self.record(
            "security.key.rotated",
            "security",
            "warning",
            None,
            "The identity key was rotated; the old one stays served for 7 days",
        );
        let data = self.security_data();
        match action {
            Some(a) => {
                if let Some(x) = self.st.actions.get_mut(&a) {
                    x["result"] = data;
                }
                self.set_action(&a, "succeeded", None);
                self.reply_action_at(&a, clearance, 0)
            }
            None => {
                let m = self.envelope("heart.security", data);
                self.reply(&m, clearance)
            }
        }
    }

    // ---- platform ----------------------------------------------------------

    /// Takes the host's report of power, network or clock (module `platform`).
    pub fn set_platform(&mut self, report: &Value, now: u64) -> Result<(), String> {
        self.now = now;
        let Some(map) = report.as_object() else { return Err("platform report is an object".to_string()) };
        for (part, v) in map {
            let ok = match part.as_str() {
                "power" => {
                    only_keys(v, &["source", "batteryPct", "lowPower"])
                        && v.get("source")
                            .is_none_or(|s| matches!(s.as_str(), Some("mains" | "battery" | "solar" | "poe" | "other")))
                        && v.get("batteryPct").is_none_or(|b| b.as_f64().is_some_and(|b| (0.0..=100.0).contains(&b)))
                        && v.get("lowPower").is_none_or(Value::is_boolean)
                }
                "network" => {
                    only_keys(v, &["connected", "kind", "signalDbm"])
                        && v.get("connected").is_none_or(Value::is_boolean)
                        && v.get("kind").is_none_or(|k| k.as_str().is_some_and(|k| k.len() <= 64))
                        && v.get("signalDbm").is_none_or(|s| s.as_f64().is_some_and(f64::is_finite))
                }
                "clock" => {
                    only_keys(v, &["synced", "source", "driftMs"])
                        && v.get("synced").is_none_or(Value::is_boolean)
                        && v.get("source").is_none_or(|k| k.as_str().is_some_and(|k| k.len() <= 128))
                        && v.get("driftMs").is_none_or(|s| s.as_f64().is_some_and(f64::is_finite))
                }
                _ => false,
            };
            if !ok {
                return Err(format!(
                    "bad platform report for {part}: power, network and clock as in platform.schema.json"
                ));
            }
        }
        if !self.live.platform.is_object() {
            self.live.platform = json!({});
        }
        for (part, v) in map {
            if !self.live.platform[part].is_object() {
                self.live.platform[part] = json!({});
            }
            for (k, x) in v.as_object().into_iter().flatten() {
                self.live.platform[part][k] = x.clone();
            }
        }
        Ok(())
    }

    fn platform_data(&self) -> Value {
        let mut d = self.module("platform").clone();
        if !d.is_object() {
            d = json!({});
        }
        if let Some(m) = d.as_object_mut() {
            m.retain(|k, _| matches!(k.as_str(), "hardware" | "os" | "power" | "network" | "clock" | "location"));
        }
        for (part, v) in self.live.platform.as_object().into_iter().flatten() {
            if !d[part].is_object() {
                d[part] = json!({});
            }
            for (k, x) in v.as_object().into_iter().flatten() {
                d[part][k] = x.clone();
            }
        }
        d
    }

    // ---- provisioning ------------------------------------------------------

    /// The owner's authority, once the system is claimed (module
    /// `provisioning`): `(public JWK, issuer)`. From then on, the host
    /// accepts only tokens this key signs (13.2 rule 8).
    pub fn owner_authority(&self) -> Option<(Value, Option<String>)> {
        if !self.module_on("provisioning") {
            return None;
        }
        let o = &self.st.provisioning["owner"];
        o["jwk"].is_object().then(|| (o["jwk"].clone(), o["issuer"].as_str().map(ToString::to_string)))
    }

    fn owner_fields(&self, key: &Value, issuer: &Value) -> Result<Value, Step> {
        let jwk = public_jwk(key).map_err(|e| fail(400, "invalid-request", e))?;
        if !issuer.is_null() && !issuer.as_str().is_some_and(|i| i.starts_with("https://") && i.len() <= 2000) {
            return Err(fail(400, "invalid-request", "issuer is the owner's token issuer, an https URI"));
        }
        let mut owner = json!({"jwk": jwk, "thumbprint": jwk_thumbprint(&jwk), "claimedAt": rfc3339(self.now)});
        if let Some(i) = issuer.as_str() {
            owner["issuer"] = json!(i);
        }
        Ok(owner)
    }

    /// A new claim code: 160 random bits in base32. Only its digest is kept.
    fn new_claim_code(&mut self) -> String {
        let bytes = self.random_bytes();
        let code = base32(&bytes[..20]);
        self.st.provisioning["codeSha256"] = json!(sha_hex(code.as_bytes()));
        code
    }

    fn set_owner(&mut self, owner: Value) {
        match owner["issuer"].as_str() {
            Some(i) => {
                if !self.cfg.card["auth"].is_object() {
                    self.cfg.card["auth"] = json!({});
                }
                self.cfg.card["auth"]["issuer"] = json!(i);
            }
            None => {
                if let Some(m) = self.cfg.card["auth"].as_object_mut() {
                    m.remove("issuer");
                }
            }
        }
        self.st.provisioning["owner"] = owner;
        self.dirty = true;
    }

    /// What every claim checks before the code: the interface, an owner
    /// already there, a lock after wrong codes. Returns the digest of the
    /// claim code.
    fn claim_checks(&mut self, req: &Request) -> Result<Vec<u8>, Step> {
        let p = self.module("provisioning").clone();
        if p["localOnly"] == true && !req.caller.local {
            return Err(fail(403, "insufficient-clearance", "This system is claimed only through its local interface"));
        }
        if self.st.provisioning["owner"].is_object() {
            return Err(fail(409, "conflict", "This system is already claimed; a new claim needs a reset"));
        }
        if self.st.provisioning["decommissioned"] == true {
            return Err(fail(409, "conflict", "This system was decommissioned"));
        }
        if let Some(until) = self.st.provisioning["lockedUntilMs"].as_u64().filter(|u| *u > self.now) {
            let mut r =
                crate::api::problem(429, "rate-limited", "Too many wrong claim codes: claims are refused for now");
            r.headers.push(("Retry-After".to_string(), format!("{}", (until - self.now).div_ceil(1000))));
            return Err(done(r));
        }
        let expected =
            self.st.provisioning["codeSha256"].as_str().or_else(|| p["codeSha256"].as_str()).and_then(hex_bytes);
        expected.ok_or_else(|| fail(409, "conflict", "This system has no claim code"))
    }

    /// A wrong claim code, by either way of claiming: counted, and claims
    /// stop for a while after too many.
    fn claim_failed(&mut self) -> Step {
        let p = self.module("provisioning").clone();
        let failures = self.st.provisioning["failures"].as_u64().unwrap_or(0) + 1;
        let most = setting_of(&p, "maxAttempts", CLAIM_ATTEMPTS);
        if failures >= most {
            let lock = p["lockSec"].as_u64().unwrap_or(CLAIM_LOCK_SEC.0).clamp(60, CLAIM_LOCK_SEC.1);
            self.st.provisioning["lockedUntilMs"] = json!(self.now + lock * 1000);
            self.st.provisioning["failures"] = json!(0);
            self.claims.clear();
            self.record(
                "security.claim.locked",
                "security",
                "warning",
                None,
                "Too many wrong claim codes: claims are refused for a while",
            );
        } else {
            self.st.provisioning["failures"] = json!(failures);
            self.record("security.claim.refused", "security", "warning", None, "A claim with a wrong code was refused");
        }
        self.dirty = true;
        fail(401, "unauthenticated", "Wrong claim code")
    }

    /// The claim succeeded: the owner is recorded, the code replaced.
    fn claim_done(&mut self, owner: Value, confirm: Option<String>) -> Step {
        if let Some(m) = self.st.provisioning.as_object_mut() {
            m.remove("failures");
            m.remove("lockedUntilMs");
        }
        self.claims.clear();
        self.set_owner(owner);
        let code = self.new_claim_code();
        self.record("security.claimed", "security", "warning", None, "The system was claimed by its owner");
        let mut answer = self.card_view(Level::Public);
        if let Some(c) = confirm {
            answer["heartclaimconfirm"] = json!(c);
        }
        let token = self.token(Cont::ClaimCode { action: None, answer, clearance: Level::Public });
        Step::Effect { token, effect: Effect::ClaimCode { code, owner_changed: false } }
    }

    /// `POST /heart/v1/provisioning/claim`: the code in the body. Only
    /// through the local interface (loopback, the Unix socket, a USB link),
    /// where it crosses no network (13.2 rule 8).
    fn claim(&mut self, body: &Value, req: &Request) -> Step {
        if !only_keys(body, &["claimToken", "ownerKey", "issuer"]) {
            return fail(400, "invalid-request", "The body is {\"claimToken\", \"ownerKey\", \"issuer\"}");
        }
        let Some(code) = body["claimToken"].as_str().filter(|c| (16..=200).contains(&c.len())) else {
            return fail(
                400,
                "invalid-request",
                "claimToken is the code that came with the device, 16 to 200 characters",
            );
        };
        let owner = match self.owner_fields(&body["ownerKey"], &body["issuer"]) {
            Ok(o) => o,
            Err(step) => return step,
        };
        if !req.caller.local {
            return fail(
                403,
                "insufficient-clearance",
                "Over a network, claim with claim/start and claim/finish: the code never travels",
            );
        }
        let expected = match self.claim_checks(req) {
            Ok(e) => e,
            Err(step) => return step,
        };
        if !same_digest(&Sha256::digest(code.as_bytes()), &expected) {
            return self.claim_failed();
        }
        self.claim_done(owner, None)
    }

    /// The associated data the system sends (`ADb`): the JCS of
    /// `{"system", "identity"}`, as the start answer shows them.
    fn claim_adb(&self) -> (Value, Vec<u8>) {
        let mut shown = json!({"system": self.cfg.card["system"]["id"]});
        let id = &self.cfg.card["identity"];
        if id.is_object() {
            shown["identity"] = json!({"kid": id["kid"], "thumbprint": id["thumbprint"]});
        }
        let bytes = crate::jcs::to_string(&shown).into_bytes();
        (shown, bytes)
    }

    /// `POST /heart/v1/provisioning/claim/start` (13.2 rule 8): the first
    /// message of CPace ([`crate::pake`]). The password is the SHA-256 of the
    /// claim code, so the code itself never travels and is never stored.
    fn claim_start(&mut self, body: &Value, req: &Request) -> Step {
        if !only_keys(body, &["sid", "share", "ownerKey", "issuer"]) {
            return fail(400, "invalid-request", "The body is {\"sid\", \"share\", \"ownerKey\", \"issuer\"}");
        }
        let sid = body["sid"].as_str().and_then(crate::brain::unb64url).filter(|b| (16..=32).contains(&b.len()));
        let Some(sid) = sid else {
            return fail(400, "invalid-request", "sid is 16 to 32 random bytes, base64url");
        };
        let Some(share) = body["share"].as_str().and_then(crate::brain::unb64url).filter(|b| b.len() == 32) else {
            return fail(400, "invalid-request", "share is the 32-byte CPace share, base64url");
        };
        let owner = match self.owner_fields(&body["ownerKey"], &body["issuer"]) {
            Ok(o) => o,
            Err(step) => return step,
        };
        let expected = match self.claim_checks(req) {
            Ok(e) => e,
            Err(step) => return step,
        };
        let key = b64url(&sid);
        if self.claims.contains_key(&key) {
            return fail(409, "conflict", "This sid is in use: choose a new one");
        }
        let mut ad = json!({"ownerKey": body["ownerKey"]});
        if !body["issuer"].is_null() {
            ad["issuer"] = body["issuer"].clone();
        }
        let ada = crate::jcs::to_string(&ad).into_bytes();
        let (shown, adb) = self.claim_adb();
        let random = self.random_bytes();
        let Some((yb, isk)) = crate::pake::respond(&expected, crate::pake::CLAIM_CI, &sid, &share, &ada, &adb, random)
        else {
            return fail(400, "invalid-request", "share is not a valid ristretto255 element");
        };
        // A few at a time, each for a short while.
        self.claims.retain(|_, c| c.until > self.now);
        while self.claims.len() >= CLAIM_SESSIONS {
            let oldest = self.claims.iter().min_by_key(|(_, c)| c.until).map(|(k, _)| k.clone());
            if let Some(k) = oldest {
                self.claims.remove(&k);
            }
        }
        let until = self.now + CLAIM_SESSION_SEC * 1000;
        self.claims.insert(key.clone(), ClaimSession { sid, isk, share, ada, yb, adb, owner, until });
        let mut answer = shown;
        answer["sid"] = json!(key);
        answer["share"] = json!(b64url(&yb));
        answer["expiresAt"] = json!(rfc3339(until));
        json_reply(200, &answer)
    }

    /// `POST /heart/v1/provisioning/claim/finish`: the owner's confirmation
    /// tag. A wrong one counts as a wrong code; a right one claims, and the
    /// answer carries the system's own tag in `heartclaimconfirm`.
    fn claim_finish(&mut self, body: &Value, req: &Request) -> Step {
        if !only_keys(body, &["sid", "confirm"]) {
            return fail(400, "invalid-request", "The body is {\"sid\", \"confirm\"}");
        }
        let (Some(key), Some(confirm)) =
            (body["sid"].as_str(), body["confirm"].as_str().and_then(crate::brain::unb64url))
        else {
            return fail(400, "invalid-request", "sid is the start's sid and confirm the 64-byte tag, base64url");
        };
        if let Err(step) = self.claim_checks(req) {
            self.claims.clear();
            return step;
        }
        let Some(c) = self.claims.remove(key).filter(|c| c.until > self.now) else {
            return fail(409, "conflict", "No claim was started with this sid, or it expired: start again");
        };
        let expected = crate::pake::confirmation(&c.sid, &c.isk, &c.share, &c.ada);
        if !crate::pake::same(&expected, &confirm) {
            return self.claim_failed();
        }
        let ours = crate::pake::confirmation(&c.sid, &c.isk, &c.yb, &c.adb);
        self.claim_done(c.owner, Some(b64url(&ours)))
    }

    /// Checks a transfer before anyone is asked to approve it. The body
    /// must carry the current owner's proof of presence.
    pub(crate) fn transfer_check(&self, body: &Value, raw: &Value, req: &Request) -> Result<Value, Step> {
        if !self.st.provisioning["owner"].is_object() {
            return Err(fail(409, "conflict", "This system has no owner yet: it is claimed, not transferred"));
        }
        if req.caller.kind != Kind::Human {
            return Err(fail(403, "capability-not-allowed", "Only a person transfers a system"));
        }
        if !only_keys(body, &["newOwnerKey", "issuer", "reason"]) {
            return Err(fail(
                400,
                "invalid-request",
                "The body is {\"newOwnerKey\", \"issuer\", \"reason\", \"actionId\", \"presence\"}",
            ));
        }
        if raw.get("presence").is_none() {
            return Err(fail(
                400,
                "invalid-request",
                "A transfer needs the current owner's proof of presence, with actionId",
            ));
        }
        if body.get("reason").is_some_and(|r| !r.as_str().is_some_and(|r| r.len() <= 2000)) {
            return Err(fail(400, "invalid-request", "reason is text, at most 2000 characters"));
        }
        let owner = self.owner_fields(&body["newOwnerKey"], &body["issuer"])?;
        if owner["thumbprint"] == self.st.provisioning["owner"]["thumbprint"] {
            return Err(fail(409, "conflict", "That key is already the owner's"));
        }
        Ok(owner)
    }

    fn transfer(&mut self, body: &Value, req: &Request) -> Step {
        let owner = match self.transfer_check(body, &json!({"presence": true}), req) {
            Ok(o) => o,
            Err(step) => return step,
        };
        let action = self.current_action.clone();
        if let Some(a) = &action {
            self.set_action(a, "running", None);
        }
        self.set_owner(owner);
        // What belonged to the old owner goes (13.2 rule 8.5).
        self.end_ownership(action.as_deref(), "The system was transferred to a new owner");
        let code = self.new_claim_code();
        self.st.provisioning["transferredAt"] = json!(rfc3339(self.now));
        self.record("security.transferred", "security", "warning", None, "The system was transferred to a new owner");
        let answer = self.card_view(Level::Public);
        let token = self.token(Cont::ClaimCode { action, answer, clearance: req.caller.clearance });
        Step::Effect { token, effect: Effect::ClaimCode { code, owner_changed: true } }
    }

    /// What belonged to an owner goes when ownership ends or changes (13.2
    /// rule 8, the table of effects): presence methods, grants,
    /// subscriptions, consents and schedules, and every Action still waiting
    /// for approval but `keep`.
    pub(crate) fn end_ownership(&mut self, keep: Option<&str>, why: &str) {
        self.st.presence_methods.clear();
        self.st.grants.clear();
        self.st.subscriptions.clear();
        self.st.consents.clear();
        self.st.schedules.clear();
        let waiting: Vec<String> = self
            .st
            .actions
            .iter()
            .filter(|(k, a)| a["status"] == "awaiting-approval" && Some(k.as_str()) != keep)
            .map(|(k, _)| k.clone())
            .collect();
        for id in waiting {
            self.st.requests.remove(&id);
            self.set_action(&id, "cancelled", Some(why));
        }
        self.dirty = true;
    }

    fn remove_owner(&mut self) {
        if let Some(m) = self.st.provisioning.as_object_mut() {
            m.remove("owner");
        }
        if let Some(m) = self.cfg.card["auth"].as_object_mut() {
            m.remove("issuer");
        }
        self.dirty = true;
    }

    /// Checks a release before anyone is asked to approve it. Like a
    /// transfer, it carries the owner's proof of presence.
    pub(crate) fn release_check(&self, body: &Value, raw: &Value, req: &Request) -> Result<(), Step> {
        if !self.st.provisioning["owner"].is_object() {
            return Err(fail(409, "conflict", "This system has no owner to release it"));
        }
        if req.caller.kind != Kind::Human {
            return Err(fail(403, "capability-not-allowed", "Only a person releases a system"));
        }
        if !only_keys(body, &["reason"]) {
            return Err(fail(400, "invalid-request", "The body is {\"reason\", \"actionId\", \"presence\"}"));
        }
        if raw.get("presence").is_none() {
            return Err(fail(400, "invalid-request", "A release needs the owner's proof of presence, with actionId"));
        }
        if body.get("reason").is_some_and(|r| !r.as_str().is_some_and(|r| r.len() <= 2000)) {
            return Err(fail(400, "invalid-request", "reason is text, at most 2000 characters"));
        }
        Ok(())
    }

    /// `POST /provisioning/release`: the owner gives the system up without
    /// naming anyone. It can then be claimed again, with a new claim code
    /// shown only at the device (13.2 rule 8).
    fn release(&mut self, body: &Value, req: &Request) -> Step {
        if let Err(step) = self.release_check(body, &json!({"presence": true}), req) {
            return step;
        }
        let action = self.current_action.clone();
        if let Some(a) = &action {
            self.set_action(a, "running", None);
        }
        self.remove_owner();
        self.end_ownership(action.as_deref(), "The owner released the system");
        let code = self.new_claim_code();
        self.st.provisioning["releasedAt"] = json!(rfc3339(self.now));
        self.record(
            "security.released",
            "security",
            "warning",
            None,
            "The owner released the system: it can be claimed again",
        );
        let answer = self.card_view(Level::Public);
        let token = self.token(Cont::ClaimCode { action, answer, clearance: req.caller.clearance });
        Step::Effect { token, effect: Effect::ClaimCode { code, owner_changed: true } }
    }

    pub(crate) fn finish_claim_code(
        &mut self,
        action: Option<String>,
        answer: Value,
        result: Result<Value, String>,
        clearance: Level,
    ) -> Step {
        if let Err(e) = result {
            let e = redact(&e, &self.live.secrets);
            self.record(
                "security.claim-code.unsaved",
                "security",
                "error",
                None,
                &format!("The new claim code could not be kept: {e}"),
            );
        }
        match action {
            Some(a) => {
                if let Some(x) = self.st.actions.get_mut(&a).filter(|_| !answer["data"].is_null()) {
                    x["result"] = answer["data"].clone();
                }
                self.set_action(&a, "succeeded", None);
                self.reply_action_at(&a, clearance, 0)
            }
            None => done(finish(200, CLOUDEVENT, answer.to_string().into_bytes())),
        }
    }

    /// A factory reset or a decommission ends ownership (13.2 rule 8, the
    /// table of effects) and erases personal data. After a factory reset the
    /// system can be claimed again with a new claim code, which the host
    /// keeps where only someone at the device can read it; a decommissioned
    /// system cannot be claimed. `None` means no new code.
    pub(crate) fn provisioning_reset(&mut self, action: &str, op: &str) -> Option<String> {
        let had_owner = self.st.provisioning["owner"].is_object();
        self.remove_owner();
        self.end_ownership(Some(action), "The system was reset");
        self.st.peers.clear();
        // Personal data goes: what the system remembers about people, their
        // consents and ratings, links from receipts to them, the records of
        // earlier erasures, and every Action but this one.
        self.st.memory.clear();
        self.st.feedback.clear();
        self.st.receipt_subjects.clear();
        self.st.erasures.clear();
        let others: Vec<String> = self.st.actions.keys().filter(|k| k.as_str() != action).cloned().collect();
        for id in others {
            self.st.actions.remove(&id);
            self.st.requests.remove(&id);
        }
        self.st.action_order.retain(|k| k == action);
        if had_owner {
            self.record("security.unclaimed", "security", "warning", None, "The owner was removed by a reset");
        }
        if op == "decommission" {
            if let Some(m) = self.st.provisioning.as_object_mut() {
                m.remove("codeSha256");
            }
            self.st.provisioning["decommissioned"] = json!(true);
            self.phase = "decommissioned".to_string();
            return None;
        }
        self.module_on("provisioning").then(|| self.new_claim_code())
    }

    // ---- peers -------------------------------------------------------------

    /// The clearance a peer caller keeps, or its refusal (13.2 rule 20).
    pub(crate) fn peer_clearance(&self, kind: Kind, principal: Option<&str>, clearance: Level) -> Result<Level, Step> {
        if kind != Kind::Peer || !self.module_on("peers") {
            return Ok(clearance);
        }
        let Some(peer) = principal.and_then(|p| self.st.peers.get(p)) else { return Ok(clearance) };
        match peer["trust"].as_str() {
            Some("blocked") => Err(fail(403, "insufficient-clearance", "This peer is blocked")),
            Some("trusted") => {
                let most = peer["clearance"].as_str().and_then(Level::parse).unwrap_or(Level::Internal);
                Ok(clearance.min(most))
            }
            _ => Ok(Level::Public),
        }
    }

    /// Whether the inbox takes this message from this caller. Messages stay
    /// data either way: they never start an Action.
    pub(crate) fn peer_inbox(&mut self, principal: Option<&str>, kind: &str) -> Result<(), Step> {
        if !self.module_on("peers") {
            return Ok(());
        }
        let Some(p) = principal else { return Ok(()) };
        let now = rfc3339(self.now);
        let Some(peer) = self.st.peers.get_mut(p) else { return Ok(()) };
        if peer["trust"] == "blocked" {
            return Err(fail(403, "insufficient-clearance", "This peer is blocked"));
        }
        if peer["types"].as_array().is_some_and(|t| !t.iter().any(|x| x == kind)) {
            return Err(fail(403, "insufficient-clearance", "This peer may not send that message type"));
        }
        peer["lastSeen"] = json!(now);
        self.dirty = true;
        Ok(())
    }

    fn valid_peer_id(id: &str) -> bool {
        !id.is_empty() && id.len() <= 256 && id.chars().all(|c| !c.is_control() && !c.is_whitespace())
    }

    /// Checks a peer change before anyone is asked to approve it.
    pub(crate) fn peer_check(&self, id: &str, body: &Value) -> Result<Value, Step> {
        let bad = |d: &str| Err(fail(400, "invalid-request", d));
        if !Self::valid_peer_id(id) {
            return bad("A peer ID is the principal it calls with, at most 256 characters");
        }
        if !only_keys(body, &["trust", "clearance", "types", "reason"]) {
            return bad("The body is {\"trust\", \"clearance\", \"types\", \"reason\"}");
        }
        let Some(trust) = body["trust"].as_str().filter(|t| matches!(*t, "pending" | "trusted" | "blocked")) else {
            return bad("trust is pending, trusted or blocked");
        };
        if body.get("clearance").is_some_and(|c| !matches!(c.as_str(), Some("public" | "internal" | "private"))) {
            return bad("clearance is public, internal or private");
        }
        if let Some(t) = body.get("types") {
            let list: Vec<&str> =
                t.as_array().map(|a| a.iter().filter_map(Value::as_str).collect()).unwrap_or_default();
            let mut sorted = list.clone();
            sorted.sort_unstable();
            sorted.dedup();
            if list.len() != t.as_array().map_or(usize::MAX, Vec::len)
                || list.len() > 64
                || sorted.len() != list.len()
                || list.iter().any(|x| x.is_empty() || x.len() > 128)
            {
                return bad("types lists at most 64 different message types");
            }
        }
        if body.get("reason").is_some_and(|r| !r.as_str().is_some_and(|r| r.len() <= 2000)) {
            return bad("reason is text, at most 2000 characters");
        }
        let cap = setting_of(self.module("peers"), "max", PEERS) as usize;
        if !self.st.peers.contains_key(id) && self.st.peers.len() >= cap {
            return Err(fail(409, "conflict", "This system keeps no more peers"));
        }
        let mut peer = json!({"id": id, "trust": trust, "updatedAt": rfc3339(self.now)});
        for k in ["clearance", "types"] {
            if let Some(v) = body.get(k) {
                peer[k] = v.clone();
            }
        }
        if let Some(seen) = self.st.peers.get(id).and_then(|p| p.get("lastSeen")) {
            peer["lastSeen"] = seen.clone();
        }
        Ok(peer)
    }

    fn put_peer(&mut self, id: &str, body: &Value, req: &Request) -> Step {
        let peer = match self.peer_check(id, body) {
            Ok(p) => p,
            Err(step) => return step,
        };
        let trust = text(&peer, "trust");
        self.st.peers.insert(id.to_string(), peer.clone());
        self.dirty = true;
        self.record("security.peer.changed", "security", "warning", None, &format!("A peer is now {trust}"));
        let m = self.envelope("heart.peer", peer);
        self.reply(&m, req.caller.clearance)
    }

    fn peer_list(&mut self, req: &Request) -> Step {
        let peers: Vec<Value> = self.st.peers.values().cloned().collect();
        let clearance = req.caller.clearance;
        let items: Vec<Value> = peers
            .into_iter()
            .map(|p| {
                let m = self.envelope("heart.peer", p);
                self.view(&m, clearance)
            })
            .collect();
        crate::modules::page(items, req)
    }

    // ---- native passthrough -------------------------------------------------

    /// True if a native request writes: for Modbus anything but a read.
    /// For a protocol the Core cannot read, every request counts as a write.
    fn native_writes(protocol: &str, request: &Value) -> bool {
        match protocol {
            "modbus-tcp" | "modbus-rtu" | "modbus" => !matches!(request["function"].as_u64(), Some(1..=4)),
            _ => true,
        }
    }

    /// True if a write reaches an address the owner protects, or one a
    /// custom definition marks physical or guards (14.6 rules 4 and 6).
    fn native_protected(&self, protocol: &str, target: &str, request: &Value) -> bool {
        let register = &request["register"];
        let same_place = |t: &Value, r: &Value| t == target && (r.is_null() || register.is_null() || r == register);
        let listed = self.module("native")["protected"]
            .as_array()
            .is_some_and(|l| l.iter().any(|p| same_place(&p["target"], &p["register"])));
        let defined = self.customs.values().any(|d| {
            let guarded = d["physical"] == true
                || d["guards"].as_object().is_some_and(|g| !g.is_empty())
                || d.pointer("/guards/interlocks").and_then(Value::as_array).is_some_and(|i| !i.is_empty());
            guarded
                && d["native"]["protocol"] == protocol
                && same_place(&d["native"]["target"], &d["native"]["request"]["register"])
        });
        listed || defined
    }

    /// Checks a native request before anyone is asked to approve it.
    pub(crate) fn native_check(&self, protocol: &str, body: &Value, req: &Request) -> Result<Value, Step> {
        let n = self.module("native");
        if req.caller.kind != Kind::Human {
            return Err(fail(403, "capability-not-allowed", "Native passthrough is closed to ai, peer and rule"));
        }
        if req.caller.clearance < Level::Private {
            return Err(fail(403, "insufficient-clearance", "Native passthrough needs private clearance"));
        }
        if !only_keys(body, &["target", "request", "timeoutMs", "reason"]) {
            return Err(fail(
                400,
                "invalid-request",
                "The body is {\"target\", \"request\", \"timeoutMs\", \"reason\"}",
            ));
        }
        if !body["reason"].as_str().is_some_and(|r| !r.trim().is_empty() && r.len() <= 2000) {
            return Err(fail(400, "invalid-request", "reason is required: why this raw request is needed"));
        }
        if !n["protocols"].as_array().is_some_and(|p| p.iter().any(|x| x == protocol)) {
            return Err(fail(404, "not-found", "No passthrough is open for that protocol"));
        }
        let Some(target) = body["target"].as_str() else {
            return Err(fail(400, "invalid-request", "target is required"));
        };
        if !n["targets"].as_array().is_some_and(|t| t.iter().any(|x| x == target)) {
            return Err(fail(404, "not-found", "No passthrough is open for that target"));
        }
        let request = &body["request"];
        if !(request.is_object() || request.is_string() || request.is_array()) {
            return Err(fail(400, "invalid-request", "request is an object, a string or an array"));
        }
        let most = setting_of(n, "maxRequestBytes", NATIVE_REQUEST_BYTES) as usize;
        if crate::jcs::to_string(request).len() > most {
            return Err(fail(400, "invalid-request", "The native request is larger than this system takes"));
        }
        let cap = setting_of(n, "timeoutMs", NATIVE_TIMEOUT_MS);
        let timeout = match body.get("timeoutMs") {
            None => cap.min(NATIVE_TIMEOUT_MS.0),
            Some(t) => match t.as_u64() {
                Some(t) if (1..=cap).contains(&t) => t,
                _ => return Err(fail(422, "out-of-range", "timeoutMs is above what this system allows")),
            },
        };
        if Self::native_writes(protocol, request) {
            if n["allowWrites"] != true {
                return Err(fail(409, "guard-failed", "Native writes are off on this system: passthrough only reads"));
            }
            if self.native_protected(protocol, target, request) {
                return Err(fail(
                    409,
                    "guard-failed",
                    "That address is guarded or physical: write it through its definition",
                ));
            }
        }
        Ok(json!({"protocol": protocol, "target": target, "request": request, "timeoutMs": timeout}))
    }

    fn native_pass(&mut self, protocol: &str, body: &Value, req: &Request) -> Step {
        let native = match self.native_check(protocol, body, req) {
            Ok(n) => n,
            Err(step) => return step,
        };
        let action = self.current_action.clone();
        if let Some(a) = &action {
            self.set_action(a, "running", None);
        }
        let reason = redact(body["reason"].as_str().unwrap_or(""), &self.live.secrets);
        let target = text(&native, "target");
        self.record(
            "security.native.request",
            "security",
            "warning",
            None,
            &cut(&format!("Native {protocol} request to {target}: {reason}"), 500),
        );
        let token = self.token(Cont::NativePass { action, clearance: req.caller.clearance });
        Step::Effect { token, effect: Effect::Native { native } }
    }

    pub(crate) fn finish_native_pass(
        &mut self,
        action: Option<String>,
        result: Result<Value, String>,
        clearance: Level,
    ) -> Step {
        match result {
            Ok(raw) => {
                let raw = if raw.to_string().len() > 65_536 { json!({"truncated": true}) } else { raw };
                match action {
                    Some(a) => {
                        if let Some(x) = self.st.actions.get_mut(&a) {
                            x["result"] = json!({"response": raw});
                        }
                        self.set_action(&a, "succeeded", None);
                        self.reply_action_at(&a, clearance, 0)
                    }
                    None => json_reply(200, &json!({"response": raw})),
                }
            }
            Err(e) => {
                if let Some(a) = &action {
                    self.set_action(a, "failed", Some(&e));
                }
                native_problem(&e)
            }
        }
    }

    // ---- allowlist ---------------------------------------------------------

    /// Checks a whole new allowlist before anyone is asked to approve it.
    /// Entries with `playbook` belong to their Playbook and are ignored
    /// (API Standard 13.2 rule 10).
    pub(crate) fn allowlist_candidate(&self, body: &Value) -> Result<Vec<Value>, Step> {
        let bad = |d: &str| Err(fail(400, "invalid-request", d));
        if !only_keys(body, &["allowlist", "reason"]) {
            return bad("The body is {\"allowlist\", \"reason\"}");
        }
        check_reason(body)?;
        let Some(list) = body["allowlist"].as_array() else { return bad("allowlist is an array of entries") };
        let list: Vec<Value> = list.iter().filter(|e| e.get("playbook").is_none()).cloned().collect();
        self.check_allowlist(&list)?;
        Ok(list)
    }

    /// The allowlist after `PUT` (`body` an entry without its target) or
    /// `DELETE` (`body` `None`) of one target's entries, checked before
    /// anyone is asked to approve it (API Standard 13.2 rule 10).
    pub(crate) fn allowlist_target_candidate(&self, target: &str, body: Option<&Value>) -> Result<Vec<Value>, Step> {
        let mut list: Vec<Value> = self.cfg.allowlist.iter().filter(|e| e["target"] != target).cloned().collect();
        match body {
            None => {
                if list.len() == self.cfg.allowlist.len() {
                    return Err(fail(404, "not-found", "No allowlist entry a person wrote has this target"));
                }
            }
            Some(body) => {
                if !only_keys(body, &["initiators", "envelope", "reason"]) {
                    return Err(fail(400, "invalid-request", "The body is {\"initiators\", \"envelope\", \"reason\"}"));
                }
                check_reason(body)?;
                let mut entry = json!({"target": target, "initiators": body["initiators"]});
                if let Some(env) = body.get("envelope") {
                    entry["envelope"] = env.clone();
                }
                list.push(entry);
                self.check_allowlist(&list)?;
            }
        }
        Ok(list)
    }

    /// Checks the entries a person wrote.
    fn check_allowlist(&self, list: &[Value]) -> Result<(), Step> {
        let bad = |d: &str| Err(fail(400, "invalid-request", d));
        if list.len() > ALLOWLIST_MAX {
            return bad("The allowlist holds at most 200 entries");
        }
        let caps = self.capabilities();
        let mut seen: Vec<(String, String)> = Vec::new();
        for e in list {
            if !only_keys(e, &["target", "initiators", "envelope"]) {
                return bad("An entry is {\"target\", \"initiators\", \"envelope\"}");
            }
            let Some(target) = e["target"].as_str().filter(|t| !t.is_empty() && t.len() <= 256) else {
                return bad("An entry's target is a capability name, \"METHOD /path\" or property:<name>");
            };
            // Nothing automatic reaches a hazardous target (6.3 rule 6.1).
            if self.target_hazardous(target) {
                return bad("A hazardous target can never be allowlisted");
            }
            // One value, one target: a property's value is named only as
            // property:<name>, and never when its writes are physical (6.3).
            // A human envelope lists `human` alone: a person's own routine
            // change runs inside it without fresh presence (6.3).
            let human = crate::core_impl::human_entry(e);
            if let Some(why) = self.allowlist_target_refusal(target, human) {
                return bad(&why);
            }
            let inits: Vec<&str> =
                e["initiators"].as_array().map(|a| a.iter().filter_map(Value::as_str).collect()).unwrap_or_default();
            if inits.is_empty()
                || inits.len() != e["initiators"].as_array().map_or(0, Vec::len)
                || (!human && inits.iter().any(|i| !matches!(*i, "rule" | "ai" | "peer")))
            {
                return bad("initiators lists rule, ai or peer, at least one, or human alone (a human envelope)");
            }
            for i in &inits {
                let pair = (target.to_string(), (*i).to_string());
                if seen.contains(&pair) {
                    return bad("One entry per target and initiator");
                }
                seen.push(pair);
            }
            if let Some(env) = e.get("envelope") {
                if let Err(d) = check_envelope(env) {
                    return bad(&d);
                }
            }
            // An allowlist never covers anything destructive, and only a human
            // envelope covers something physical (6.3).
            if let Some(c) = caps.iter().find(|c| c["name"] == target) {
                if c["risk"] == "destructive" {
                    return bad("An allowlist entry never covers a destructive capability");
                }
                if c["physical"] == true && !human {
                    return bad("Only a human envelope covers a physical capability");
                }
            }
        }
        Ok(())
    }

    fn put_allowlist(&mut self, id: &str, target: &str, body: &Value, req: &Request) -> Step {
        let candidate = match id {
            "putTendingAllowlistTarget" => self.allowlist_target_candidate(target, Some(body)),
            "deleteTendingAllowlistTarget" => self.allowlist_target_candidate(target, None),
            _ => self.allowlist_candidate(body),
        };
        let list = match candidate {
            Ok(l) => l,
            Err(step) => return step,
        };
        let widened = allowlist_widens(&self.cfg.allowlist, &list);
        self.cfg.allowlist = list.clone();
        self.st.allowlist = json!({"entries": list, "_configured": self.live.allowlist_configured});
        self.dirty = true;
        let (severity, how) = if widened { ("warning", "widened") } else { ("info", "narrowed") };
        self.record("tending.allowlist.changed", "tending", severity, None, &format!("The allowlist was {how}"));
        self.reply_control_view(req.caller.clearance)
    }

    // ---- gate and routing --------------------------------------------------

    /// Checks a request of these modules before anyone is asked to approve
    /// it. `Ok(Some(risk))` sets its risk. No allowlist covers any of them.
    pub(crate) fn trust_gate(
        &mut self,
        id: &str,
        params: &[(String, String)],
        body: &Value,
        raw: &Value,
        req: &Request,
    ) -> Result<Option<Risk>, Step> {
        let p = |n: &str| params.iter().find(|(k, _)| k == n).map_or("", |(_, v)| v.as_str());
        let module = match id {
            "postSecurityRotate" => "security",
            "postProvisioningTransfer" | "postProvisioningRelease" => "provisioning",
            "putPeersId" | "deletePeersId" => "peers",
            "postNativeProtocol" => "native",
            "putTendingAllowlist" | "putTendingAllowlistTarget" | "deleteTendingAllowlistTarget" => "control",
            _ => return Ok(None),
        };
        if !self.module_on(module) {
            return Err(fail(501, "not-implemented", "Not offered by this system"));
        }
        match id {
            "postSecurityRotate" => self.rotate_check(body).map(|()| None),
            "postProvisioningTransfer" => self.transfer_check(body, raw, req).map(|_| None),
            "postProvisioningRelease" => self.release_check(body, raw, req).map(|()| None),
            "putPeersId" => self.peer_check(p("id"), body).map(|_| None),
            "deletePeersId" => {
                if self.st.peers.contains_key(p("id")) {
                    Ok(None)
                } else {
                    Err(fail(404, "not-found", "No such peer"))
                }
            }
            "postNativeProtocol" => self.native_check(p("protocol"), body, req).map(|_| Some(Risk::Destructive)),
            "putTendingAllowlistTarget" => {
                let list = self.allowlist_target_candidate(p("target"), Some(body))?;
                Ok(allowlist_widens(&self.cfg.allowlist, &list).then_some(Risk::Destructive))
            }
            // Removing only lowers authority: a write.
            "deleteTendingAllowlistTarget" => self.allowlist_target_candidate(p("target"), None).map(|_| None),
            _ => {
                let list = self.allowlist_candidate(body)?;
                Ok(allowlist_widens(&self.cfg.allowlist, &list).then_some(Risk::Destructive))
            }
        }
    }

    /// The operations of `security`, `platform`, `provisioning`, `peers`,
    /// `native`, and the allowlist.
    pub(crate) fn trust_op(&mut self, id: &str, name: &str, body: &Value, req: &Request) -> Step {
        let module = match id {
            "getSecurity" | "getSecurityAttestation" | "postSecurityRotate" | "getAudit" => "security",
            "getPlatform" => "platform",
            "postProvisioningClaim"
            | "postProvisioningClaimStart"
            | "postProvisioningClaimFinish"
            | "postProvisioningTransfer"
            | "postProvisioningRelease" => "provisioning",
            "getPeers" | "putPeersId" | "deletePeersId" => "peers",
            "postNativeProtocol" => "native",
            _ => "control",
        };
        // Reached through /serve too, which does not check the Card.
        if !self.module_on(module) {
            return fail(501, "not-implemented", "Not offered by this system");
        }
        match id {
            "getSecurity" => {
                let m = self.security_message();
                self.reply(&m, req.caller.clearance)
            }
            "getSecurityAttestation" => self.attestation(req),
            "postSecurityRotate" => self.rotate(body, req),
            "getAudit" => self.audit_list(req),
            "getPlatform" => {
                let data = self.platform_data();
                let m = self.envelope("heart.platform", data);
                self.reply(&m, req.caller.clearance)
            }
            "postProvisioningClaim" => self.claim(body, req),
            "postProvisioningClaimStart" => self.claim_start(body, req),
            "postProvisioningClaimFinish" => self.claim_finish(body, req),
            "postProvisioningTransfer" => self.transfer(body, req),
            "postProvisioningRelease" => self.release(body, req),
            "getPeers" => self.peer_list(req),
            "putPeersId" => self.put_peer(name, body, req),
            "deletePeersId" => {
                if self.st.peers.remove(name).is_none() {
                    return fail(404, "not-found", "No such peer");
                }
                self.dirty = true;
                self.record("security.peer.removed", "security", "info", None, "A peer was removed");
                done(finish(204, "application/json", Vec::new()))
            }
            "postNativeProtocol" => self.native_pass(name, body, req),
            _ => self.put_allowlist(id, name, body, req),
        }
    }
}

fn check_reason(body: &Value) -> Result<(), Step> {
    if body.get("reason").is_some_and(|r| !r.as_str().is_some_and(|r| r.len() <= 2000)) {
        return Err(fail(400, "invalid-request", "reason is text, at most 2000 characters"));
    }
    Ok(())
}

pub(crate) fn check_envelope(env: &Value) -> Result<(), String> {
    if !only_keys(env, &["arguments", "maxPerDay", "cooldownSec"]) {
        return Err("An envelope is {\"arguments\", \"maxPerDay\", \"cooldownSec\"}".to_string());
    }
    let Some(args) = env["arguments"].as_object().filter(|a| !a.is_empty()) else {
        return Err("An envelope names at least one argument".to_string());
    };
    for (name, a) in args {
        if !only_keys(a, &["min", "max", "maxStep"]) {
            return Err(format!("envelope {name}: {{\"min\", \"max\", \"maxStep\"}}"));
        }
        let (Some(min), Some(max)) = (a["min"].as_f64(), a["max"].as_f64()) else {
            return Err(format!("envelope {name}: min and max are numbers"));
        };
        if !min.is_finite() || !max.is_finite() || min > max {
            return Err(format!("envelope {name}: min is at most max"));
        }
        if a.get("maxStep").is_some_and(|s| !s.as_f64().is_some_and(|s| s.is_finite() && s > 0.0)) {
            return Err(format!("envelope {name}: maxStep is above 0"));
        }
    }
    for k in ["maxPerDay", "cooldownSec"] {
        if env.get(k).is_some_and(|v| v.as_u64().is_none()) {
            return Err(format!("envelope {k} is a whole number, at least 0"));
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn widening_the_allowlist_is_seen() {
        let old = vec![json!({"target": "setpoint", "initiators": ["rule"],
            "envelope": {"arguments": {"value": {"min": 10, "max": 20, "maxStep": 2}}, "maxPerDay": 4, "cooldownSec": 600}})];
        assert!(!allowlist_widens(&old, &old));
        assert!(!allowlist_widens(&old, &[]));
        let narrower = vec![json!({"target": "setpoint", "initiators": ["rule"],
            "envelope": {"arguments": {"value": {"min": 12, "max": 18, "maxStep": 1}}, "maxPerDay": 2, "cooldownSec": 900}})];
        assert!(!allowlist_widens(&old, &narrower));
        for wider in [
            json!({"target": "setpoint", "initiators": ["rule", "ai"], "envelope": old[0]["envelope"]}),
            json!({"target": "other", "initiators": ["rule"]}),
            json!({"target": "setpoint", "initiators": ["rule"], "envelope": {"arguments": {"value": {"min": 5, "max": 20, "maxStep": 2}}, "maxPerDay": 4, "cooldownSec": 600}}),
            json!({"target": "setpoint", "initiators": ["rule"], "envelope": {"arguments": {"value": {"min": 10, "max": 20}}, "maxPerDay": 4, "cooldownSec": 600}}),
            json!({"target": "setpoint", "initiators": ["rule"], "envelope": {"arguments": {"value": {"min": 10, "max": 20, "maxStep": 2}, "speed": {"min": 0, "max": 1}}, "maxPerDay": 4, "cooldownSec": 600}}),
            json!({"target": "setpoint", "initiators": ["rule"], "envelope": {"arguments": {"value": {"min": 10, "max": 20, "maxStep": 2}}, "cooldownSec": 600}}),
            json!({"target": "setpoint", "initiators": ["rule"], "envelope": {"arguments": {"value": {"min": 10, "max": 20, "maxStep": 2}}, "maxPerDay": 4, "cooldownSec": 60}}),
        ] {
            assert!(allowlist_widens(&old, std::slice::from_ref(&wider)), "{wider}");
        }
        // An entry with no envelope gains one: arguments may now change.
        let bare = vec![json!({"target": "setpoint", "initiators": ["rule"]})];
        assert!(allowlist_widens(&bare, &old));
        assert!(!allowlist_widens(&old, &bare));
    }

    #[test]
    fn claim_codes_and_keys() {
        assert_eq!(base32(b"foobar"), "MZXW6YTBOI");
        assert!(same_digest(&[1, 2, 3], &[1, 2, 3]));
        assert!(!same_digest(&[1, 2, 3], &[1, 2, 4]));
        assert!(!same_digest(&[1, 2], &[1, 2, 3]));
        // RFC 8037 Appendix A.3: the thumbprint of its Ed25519 key.
        let jwk = json!({"kty": "OKP", "crv": "Ed25519", "x": "11qYAYKxCrfVS_7TyWQHOg7hcvPapiMlrwIaaPcHURo"});
        assert_eq!(jwk_thumbprint(&public_jwk(&jwk).unwrap()), "kPrK_qmxVWaYVA9wwBF6Iuo3vVzz7TxHCTwXBygrS4k");
        let mut private = jwk.clone();
        private["d"] = json!("nWGxne_9WmC6hEr0kuwsxERJxWl7MmkZcDusAxyuf2A");
        assert!(public_jwk(&private).is_err());
        assert!(public_jwk(&json!({"kty": "RSA"})).is_err());
    }

    #[test]
    fn native_reads_and_writes() {
        assert!(!Core::native_writes("modbus-tcp", &json!({"function": 3})));
        assert!(Core::native_writes("modbus-tcp", &json!({"function": 6})));
        assert!(Core::native_writes("modbus-tcp", &json!({})));
        assert!(Core::native_writes("bacnet", &json!({"read": true})));
    }
}
