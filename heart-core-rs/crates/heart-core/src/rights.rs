//! The modules `privacy` and `memory` (API Standard 4, 8.1 and 13.2 rules 6
//! and 19): the Valve policy, consents, a person's rights of access and
//! erasure, and what the system remembers. The Core keeps every record and
//! makes every decision. The host only stores an export's bytes when the
//! `artifacts` module is offered ([`Effect::ArtifactPut`]).
//!
//! Settings, all optional, in [`Config::modules`](crate::Config):
//!
//! - `privacy`: `{"consentRequired": ["model-provider"], "retentionDays",
//!   "consents": 200, "erasures": 100, "exportMaxBytes": 1048576,
//!   "exportExpiresSec": 604800, "searchLogs": true}`.
//! - `memory`: `{"maxItems": 500, "maxSummaryBytes": 2048,
//!   "shortTermSec": 604800}`.
//!
//! Every store is bounded, with the defaults above and hard ceilings.
use crate::api::{done, fail, finish, is_uuid, json_reply};
use crate::core_impl::{strip_internal, text, Cont, Core, Request, Step};
use crate::gate::Risk;
use crate::manage::only_keys;
use crate::modules::{cut, page, setting_of};
use crate::time::{parse_rfc3339, rfc3339};
use crate::vocab::{Kind, Level};
use crate::Effect;
use alloc::{
    format,
    string::{String, ToString},
    vec::Vec,
};
use serde_json::{json, Map, Value};
use sha2::{Digest, Sha256};

/// Consents kept, by default and at most.
pub const CONSENTS: (u64, u64) = (200, 10_000);
/// Erasure records kept, by default and at most.
pub const ERASURES: (u64, u64) = (100, 10_000);
/// Largest export in bytes, by default and at most.
pub const EXPORT_MAX_BYTES: (u64, u64) = (1_048_576, 16_777_216);
/// How long a stored export is kept, in seconds, by default and at most.
pub const EXPORT_EXPIRES_SEC: (u64, u64) = (604_800, 7_776_000);
/// Memory items kept, by default and at most.
pub const MEMORY_ITEMS: (u64, u64) = (500, 100_000);
/// Longest Memory summary in bytes, by default and at most.
pub const SUMMARY_BYTES: (u64, u64) = (2048, 16_384);
/// How long a short-term Memory item is kept, in seconds, by default and at most.
pub const SHORT_TERM_SEC: (u64, u64) = (604_800, 31_536_000);
/// Longest retention a Valve policy can set, in days.
const MAX_RETENTION_DAYS: u64 = 36_500;
/// Classifications a Valve policy can hold.
const MAX_CLASSIFICATIONS: usize = 500;
/// Kinds of recipient a consent can name.
pub const RECIPIENT_KINDS: [&str; 4] = ["model-provider", "subscriber", "peer", "gateway"];
/// Words a Memory search uses at most.
const MAX_QUERY_WORDS: usize = 20;

fn level_rank(s: &str) -> u8 {
    match s {
        "public" => 0,
        "internal" => 1,
        "private" => 2,
        _ => 3,
    }
}

/// Replaces `word` in `s` with `[erased]` where it stands alone, not inside
/// a longer name. `None` if nothing changed.
pub(crate) fn erase_word(s: &str, word: &str) -> Option<String> {
    if word.is_empty() || !s.contains(word) {
        return None;
    }
    let ident = |c: char| c.is_alphanumeric() || matches!(c, '-' | '_' | '@');
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    let mut changed = false;
    while let Some(pos) = s[i..].find(word) {
        let at = i + pos;
        let end = at + word.len();
        let alone =
            s[..at].chars().next_back().is_none_or(|c| !ident(c)) && s[end..].chars().next().is_none_or(|c| !ident(c));
        out.push_str(&s[i..at]);
        out.push_str(if alone { "[erased]" } else { word });
        changed |= alone;
        i = end;
    }
    out.push_str(&s[i..]);
    changed.then_some(out)
}

/// Erases `word` from every string in `v`. Returns how many strings changed.
pub(crate) fn scrub(v: &mut Value, word: &str) -> usize {
    match v {
        Value::String(s) => match erase_word(s, word) {
            Some(new) => {
                *s = new;
                1
            }
            None => 0,
        },
        Value::Array(a) => a.iter_mut().map(|x| scrub(x, word)).sum(),
        Value::Object(m) => m.values_mut().map(|x| scrub(x, word)).sum(),
        _ => 0,
    }
}

/// True if `word` stands alone somewhere in the strings of `v`.
fn mentions(v: &Value, word: &str) -> bool {
    let mut copy = v.clone();
    scrub(&mut copy, word) > 0
}

/// Lower-case words of a text.
fn words(s: &str) -> Vec<String> {
    s.split(|c: char| !c.is_alphanumeric()).filter(|w| !w.is_empty()).map(str::to_lowercase).collect()
}

impl Core {
    // ---- start -------------------------------------------------------------

    /// Checks the settings of `privacy` and `memory`, and sets up the Valve policy.
    pub(crate) fn rights_start(&mut self) -> Result<(), String> {
        let p = self.module("privacy").clone();
        for k in p["consentRequired"].as_array().into_iter().flatten() {
            if !k.as_str().is_some_and(|k| RECIPIENT_KINDS.contains(&k)) {
                return Err(format!("privacy.consentRequired: each is one of {RECIPIENT_KINDS:?}"));
            }
        }
        if let Some(d) = p.get("retentionDays").filter(|d| !d.is_null()) {
            if !d.as_u64().is_some_and(|d| (1..=MAX_RETENTION_DAYS).contains(&d)) {
                return Err(format!("privacy.retentionDays must be 1 to {MAX_RETENTION_DAYS}"));
            }
        }
        self.valve_seed();
        Ok(())
    }

    /// After saved state is loaded: the saved Valve policy applies again,
    /// unless the owner changed the Card's `valve` since.
    pub(crate) fn rights_restored(&mut self) {
        self.valve_seed();
        let cap = setting_of(self.module("privacy"), "erasures", ERASURES) as usize;
        while self.st.erasures.len() > cap {
            self.st.erasures.pop_front();
        }
    }

    // ---- Valve policy ------------------------------------------------------

    /// The policy the configuration gives: the Card's `valve`, and the
    /// module's `retentionDays`.
    fn configured_valve(&self) -> Value {
        let v = &self.cfg.card["valve"];
        let mut p = json!({"llmCeiling": v["llmCeiling"].as_str().unwrap_or("internal"),
            "classifications": v["classifications"].as_array().cloned().unwrap_or_default()});
        if let Some(d) = self.module("privacy")["retentionDays"].as_u64() {
            p["retentionDays"] = json!(d);
        }
        p
    }

    fn valve_seed(&mut self) {
        let configured = self.configured_valve();
        let digest: String =
            Sha256::digest(configured.to_string().as_bytes()).iter().map(|b| format!("{b:02x}")).collect();
        let saved = &self.st.valve_policy;
        if saved.is_object() && saved["_configured"] == digest.as_str() {
            self.apply_valve();
            return;
        }
        let revision = saved["revision"].as_u64().map_or(0, |r| r + 1);
        let mut policy = configured;
        policy["revision"] = json!(revision);
        policy["_configured"] = json!(digest);
        self.st.valve_policy = policy;
        self.dirty = true;
        self.apply_valve();
    }

    /// The Valve filters with the Card's `valve`: the policy is written there.
    fn apply_valve(&mut self) {
        let p = self.st.valve_policy.clone();
        if !self.cfg.card["valve"].is_object() {
            self.cfg.card["valve"] = json!({});
        }
        self.cfg.card["valve"]["llmCeiling"] = p["llmCeiling"].clone();
        let list = p["classifications"].as_array().cloned().unwrap_or_default();
        if list.is_empty() {
            if let Some(m) = self.cfg.card["valve"].as_object_mut() {
                m.remove("classifications");
            }
        } else {
            self.cfg.card["valve"]["classifications"] = json!(list);
        }
    }

    fn retention_days(&self) -> Option<u64> {
        self.st.valve_policy["retentionDays"].as_u64()
    }

    /// Checks a whole new Valve policy, before anyone is asked to approve it.
    fn valve_candidate(&self, body: &Value) -> Result<Value, Step> {
        let bad = |d: &str| Err(fail(400, "invalid-request", d));
        if !only_keys(body, &["llmCeiling", "classifications", "retentionDays"]) {
            return bad("The body is {llmCeiling, classifications, retentionDays}");
        }
        let ceiling = match body.get("llmCeiling") {
            None => "internal",
            Some(c) => match c.as_str() {
                Some(c @ ("public" | "internal" | "private")) => c,
                _ => return bad("llmCeiling must be public, internal or private"),
            },
        };
        let types: Vec<String> = self.table.as_object().map(|t| t.keys().cloned().collect()).unwrap_or_default();
        let mut list = Vec::new();
        match body.get("classifications") {
            None => {}
            Some(Value::Array(a)) if a.len() <= MAX_CLASSIFICATIONS => {
                for c in a {
                    if !only_keys(c, &["path", "level"]) {
                        return bad("Each classification is {path, level}");
                    }
                    let path = c["path"].as_str().unwrap_or("");
                    let ok = path.split_once(':').is_some_and(|(m, p)| {
                        types.iter().any(|t| t.strip_prefix("heart.") == Some(m))
                            && (p.is_empty() || p.starts_with('/'))
                    });
                    if !ok || path.len() > 500 {
                        return bad("A classification path is <message>:<JSON Pointer>, such as rhythm:/summary");
                    }
                    let Some(level) = c["level"].as_str().and_then(Level::parse) else {
                        return bad("A classification level is public, internal, private or never-share");
                    };
                    // Redaction Validity (Part 5, next to HC 5.4.3(4)).
                    let required: Value = serde_json::from_str(crate::privacy::REQUIRED_FIELDS).unwrap_or(Value::Null);
                    if let Err(e) = crate::privacy::classification_check(&self.table, &required, path, level) {
                        return bad(&e);
                    }
                    list.push(json!({"path": path, "level": c["level"]}));
                }
            }
            Some(_) => return bad(&format!("classifications is an array of at most {MAX_CLASSIFICATIONS}")),
        }
        let mut policy = json!({"llmCeiling": ceiling, "classifications": list});
        match body.get("retentionDays") {
            None => {}
            Some(d) => match d.as_u64() {
                Some(n) if (1..=MAX_RETENTION_DAYS).contains(&n) => policy["retentionDays"] = json!(n),
                _ => return bad(&format!("retentionDays must be a whole number from 1 to {MAX_RETENTION_DAYS}")),
            },
        }
        // Private data reaches a model only with the people's agreement (4.4).
        if ceiling == "private" && !self.consent_covers("model-provider", "") {
            return Err(fail(409, "conflict", "llmCeiling private needs a granted consent for model-provider"));
        }
        Ok(policy)
    }

    /// True if the new policy lets more data leave or stay than the old one.
    fn valve_loosens(old: &Value, new: &Value) -> bool {
        let ceiling = |p: &Value| level_rank(p["llmCeiling"].as_str().unwrap_or("internal"));
        if ceiling(new) > ceiling(old) {
            return true;
        }
        let entries = |p: &Value| p["classifications"].as_array().cloned().unwrap_or_default();
        let new_entries = entries(new);
        for o in entries(old) {
            let was = level_rank(o["level"].as_str().unwrap_or(""));
            let now = new_entries
                .iter()
                .filter(|n| n["path"] == o["path"])
                .map(|n| level_rank(n["level"].as_str().unwrap_or("")))
                .max();
            if now.is_none_or(|n| n < was) {
                return true;
            }
        }
        match (old["retentionDays"].as_u64(), new["retentionDays"].as_u64()) {
            (Some(_), None) => true,
            (Some(o), Some(n)) => n > o,
            _ => false,
        }
    }

    fn policy_message(&mut self) -> Value {
        let mut data = self.st.valve_policy.clone();
        strip_internal(&mut data);
        self.envelope("heart.policy", data)
    }

    fn put_valve(&mut self, body: &Value, req: &Request) -> Step {
        let mut policy = match self.valve_candidate(body) {
            Ok(p) => p,
            Err(step) => return step,
        };
        let loosened = Self::valve_loosens(&self.st.valve_policy, &policy);
        policy["revision"] = json!(self.st.valve_policy["revision"].as_u64().unwrap_or(0) + 1);
        policy["_configured"] = self.st.valve_policy["_configured"].clone();
        self.st.valve_policy = policy;
        self.apply_valve();
        self.dirty = true;
        let (severity, how) = if loosened { ("warning", "loosened") } else { ("info", "tightened") };
        self.record("valve.policy.changed", "valve", severity, None, &format!("The Valve policy was {how}"));
        let m = self.policy_message();
        self.reply(&m, req.caller.clearance)
    }

    // ---- consents ----------------------------------------------------------

    fn consent_state(&self, c: &Value) -> &'static str {
        match c["status"].as_str() {
            Some("withdrawn") => "withdrawn",
            _ if c["_expiresMs"].as_u64().is_some_and(|t| t <= self.now) => "expired",
            _ => "granted",
        }
    }

    /// True if a granted consent names this kind of recipient, or this
    /// recipient by name.
    pub(crate) fn consent_covers(&self, kind: &str, name: &str) -> bool {
        self.st.consents.values().any(|c| {
            self.consent_state(c) == "granted"
                && (c["recipient"] == kind || (!name.is_empty() && c["recipient"] == name))
        })
    }

    /// True if private data may go to this kind of recipient only with a
    /// granted consent (module `privacy`, `consentRequired`).
    pub(crate) fn consent_needed(&self, kind: &str) -> bool {
        if !self.module_on("privacy") {
            return false;
        }
        match self.module("privacy")["consentRequired"].as_array() {
            Some(list) => list.iter().any(|k| k == kind),
            None => kind == "model-provider",
        }
    }

    /// The highest level that may reach a model now: the policy's
    /// `llmCeiling`, but `internal` while private data has no consent.
    pub(crate) fn model_ceiling(&self, provider: &str) -> Level {
        let ceiling = self
            .cfg
            .card
            .pointer("/valve/llmCeiling")
            .and_then(Value::as_str)
            .and_then(Level::parse)
            .unwrap_or(Level::Internal);
        if ceiling >= Level::Private
            && self.consent_needed("model-provider")
            && !self.consent_covers("model-provider", provider)
        {
            return Level::Internal;
        }
        ceiling.min(Level::Private)
    }

    /// The clearance a webhook delivery gets: the subscriber's, but
    /// `internal` while private data has no consent.
    pub(crate) fn subscriber_clearance(&self, clearance: Level, sink: &str) -> Level {
        if clearance >= Level::Private && self.consent_needed("subscriber") && !self.consent_covers("subscriber", sink)
        {
            return Level::Internal;
        }
        clearance
    }

    fn consent_check(&self, body: &Value, req: &Request) -> Result<Value, Step> {
        let bad = |d: &str| Err(fail(400, "invalid-request", d));
        if !only_keys(body, &["purpose", "recipient", "subject", "expiresAt"]) {
            return bad("The body is {purpose, recipient, subject, expiresAt}");
        }
        let Some(purpose) = body["purpose"].as_str().filter(|p| !p.is_empty() && p.len() <= 200) else {
            return bad("purpose is required, at most 200 characters");
        };
        let Some(recipient) = body["recipient"].as_str().filter(|r| !r.is_empty() && r.len() <= 500) else {
            return bad("recipient is required: a kind of recipient or one recipient's name");
        };
        let subject = match body.get("subject") {
            None => match req.caller.principal.as_deref() {
                Some(p) => p.to_string(),
                None => return bad("subject is required"),
            },
            Some(s) => match s.as_str().filter(|s| (3..=200).contains(&s.len())) {
                Some(s) => s.to_string(),
                None => return bad("subject must be 3 to 200 characters"),
            },
        };
        if req.caller.principal.as_deref() != Some(subject.as_str()) && !req.caller.has("heart.admin") {
            return Err(fail(403, "insufficient-clearance", "Recording a consent for someone else needs heart.admin"));
        }
        let mut c = json!({"status": "granted", "purpose": purpose, "recipient": recipient, "subject": subject});
        if let Some(e) = body.get("expiresAt") {
            match e.as_str().and_then(parse_rfc3339) {
                Some(t) if t > self.now => {
                    c["expiresAt"] = json!(rfc3339(t));
                    c["_expiresMs"] = json!(t);
                }
                _ => return bad("expiresAt must be an RFC 3339 time in the future"),
            }
        }
        let cap = setting_of(self.module("privacy"), "consents", CONSENTS) as usize;
        if self.st.consents.len() >= cap && self.st.consents.values().all(|c| self.consent_state(c) == "granted") {
            return Err(fail(409, "conflict", "The system holds as many consents as it may"));
        }
        Ok(c)
    }

    fn consent_message(&mut self, c: &Value) -> Value {
        let mut data = c.clone();
        data["status"] = json!(self.consent_state(c));
        strip_internal(&mut data);
        self.envelope("heart.consent", data)
    }

    fn post_consent(&mut self, body: &Value, req: &Request) -> Step {
        let mut c = match self.consent_check(body, req) {
            Ok(c) => c,
            Err(step) => return step,
        };
        let cap = setting_of(self.module("privacy"), "consents", CONSENTS) as usize;
        while self.st.consents.len() >= cap {
            let oldest = self
                .st
                .consents
                .iter()
                .filter(|(_, c)| self.consent_state(c) != "granted")
                .min_by_key(|(_, c)| c["_grantedMs"].as_u64().unwrap_or(0))
                .map(|(k, _)| k.clone());
            match oldest {
                Some(k) => {
                    self.st.consents.remove(&k);
                }
                None => return fail(409, "conflict", "The system holds as many consents as it may"),
            }
        }
        let id = self.uuid();
        c["id"] = json!(id);
        c["grantedAt"] = json!(rfc3339(self.now));
        c["_grantedMs"] = json!(self.now);
        self.st.consents.insert(id, c.clone());
        self.dirty = true;
        let recipient = text(&c, "recipient");
        self.record("valve.consent.granted", "valve", "info", None, &format!("A consent was recorded for {recipient}"));
        let m = self.consent_message(&c);
        self.reply(&m, req.caller.clearance)
    }

    /// A consent the caller may withdraw: their own, or any with heart.admin.
    fn withdrawable(&self, id: &str, req: &Request) -> Option<Value> {
        self.st
            .consents
            .get(id)
            .filter(|c| req.caller.has("heart.admin") || c["subject"].as_str() == req.caller.principal.as_deref())
            .cloned()
    }

    fn withdraw_consent(&mut self, id: &str, req: &Request) -> Step {
        let Some(c) = self.withdrawable(id, req) else {
            return fail(404, "not-found", "No such consent");
        };
        if c["status"] != "withdrawn" {
            if let Some(x) = self.st.consents.get_mut(id) {
                x["status"] = json!("withdrawn");
                x["withdrawnAt"] = json!(rfc3339(self.now));
            }
            self.dirty = true;
            let recipient = text(&c, "recipient");
            self.record(
                "valve.consent.withdrawn",
                "valve",
                "warning",
                None,
                &format!("A consent for {recipient} was withdrawn"),
            );
        }
        done(finish(204, "application/json", Vec::new()))
    }

    fn list_consents(&mut self, req: &Request) -> Step {
        let mut all: Vec<Value> = self.st.consents.values().cloned().collect();
        all.sort_by(|a, b| {
            b["_grantedMs"].as_u64().cmp(&a["_grantedMs"].as_u64()).then(text(a, "id").cmp(&text(b, "id")))
        });
        let clearance = req.caller.clearance;
        let items: Vec<Value> = all
            .iter()
            .map(|c| {
                let m = self.consent_message(c);
                self.view(&m, clearance)
            })
            .collect();
        page(items, req)
    }

    // ---- export and erasure ------------------------------------------------

    /// Checks who asks for a person's data: the person, or a person with
    /// heart.admin acting for them (13.2 rule 6).
    fn rights_subject(&self, body: &Value, req: &Request) -> Result<String, Step> {
        let bad = |d: &str| Err(fail(400, "invalid-request", d));
        if !only_keys(body, &["subject", "authority", "reason"]) {
            return bad("The body is {subject, authority, reason}");
        }
        let Some(subject) = body["subject"].as_str().filter(|s| (3..=200).contains(&s.len())) else {
            return bad("subject is required, 3 to 200 characters");
        };
        if !body["authority"].as_str().is_some_and(|a| !a.is_empty() && a.len() <= 500) {
            return bad("authority is required: what the caller acts under, at most 500 characters");
        }
        if body.get("reason").is_some_and(|r| !r.as_str().is_some_and(|r| r.len() <= 2000)) {
            return bad("reason is text, at most 2000 characters");
        }
        let own = req.caller.principal.as_deref() == Some(subject);
        if !own && !(req.caller.kind == Kind::Human && req.caller.has("heart.admin")) {
            return Err(fail(
                403,
                "insufficient-clearance",
                "Only the person, or a person with heart.admin acting for them",
            ));
        }
        Ok(subject.to_string())
    }

    /// Notes that a transfer was made for a person, so an export can list it.
    pub(crate) fn note_receipt_subject(&mut self, receipt: &str, principal: Option<&str>) {
        let (Some(p), true) = (principal, self.module_on("privacy")) else { return };
        while self.st.receipt_subjects.len() >= self.cfg.store_capacity.max(1) {
            self.st.receipt_subjects.pop_front();
        }
        self.st.receipt_subjects.push_back(json!([receipt, p]));
        self.dirty = true;
    }

    fn erasure_digest(&self, subject: &str) -> String {
        self.keyed_digest("erasure", subject)
    }

    /// Everything the system holds about `subject`, each part as the
    /// caller may see it.
    fn export_sections(&mut self, subject: &str, clearance: Level) -> Vec<(String, Vec<Value>)> {
        let mut out: Vec<(String, Vec<Value>)> = Vec::new();
        // Memory
        let mut items: Vec<Value> = self
            .st
            .memory
            .values()
            .filter(|m| m["subject"] == subject && Self::memory_level(m) <= clearance)
            .cloned()
            .collect();
        items.sort_by_key(|m| m["_createdMs"].as_u64().unwrap_or(0));
        let memory = items.iter().map(|m| self.memory_view(m, clearance)["data"].clone()).collect();
        out.push(("memory".into(), memory));
        // Consents
        let mine: Vec<Value> = self.st.consents.values().filter(|c| c["subject"] == subject).cloned().collect();
        let consents = mine
            .iter()
            .map(|c| {
                let m = self.consent_message(c);
                self.view(&m, clearance)["data"].clone()
            })
            .collect();
        out.push(("consents".into(), consents));
        // Actions they started or decided
        let ids: Vec<String> = self.st.action_order.iter().cloned().collect();
        let mut actions = Vec::new();
        for id in ids {
            let Some(mut a) = self.st.actions.get(&id).cloned() else { continue };
            let theirs = [a.pointer("/initiator/id"), a.pointer("/initiator/onBehalfOf"), a.pointer("/decision/by")]
                .iter()
                .any(|v| v.and_then(Value::as_str) == Some(subject));
            if theirs {
                strip_internal(&mut a);
                let m = self.envelope("heart.action", a);
                actions.push(self.view(&m, clearance)["data"].clone());
            }
        }
        out.push(("actions".into(), actions));
        // Feedback they gave
        let feedback: Vec<Value> = if clearance >= Level::Internal {
            self.st
                .feedback
                .iter()
                .filter(|f| f["by"] == subject)
                .map(|f| {
                    let mut f = f.clone();
                    strip_internal(&mut f);
                    f
                })
                .collect()
        } else {
            Vec::new()
        };
        out.push(("feedback".into(), feedback));
        // Receipts of transfers made for them
        let theirs: Vec<String> = self
            .st
            .receipt_subjects
            .iter()
            .filter(|r| r[1] == subject)
            .filter_map(|r| r[0].as_str().map(ToString::to_string))
            .collect();
        let found: Vec<Value> = self
            .st
            .receipts
            .after(None, usize::MAX)
            .0
            .into_iter()
            .filter(|m| m["data"]["id"].as_str().is_some_and(|i| theirs.iter().any(|t| t == i)))
            .cloned()
            .collect();
        let receipts = found.iter().map(|m| self.view(m, clearance)["data"].clone()).collect();
        out.push(("receipts".into(), receipts));
        // Rhythm and log entries that name them
        let mut named: Vec<Value> = self
            .st
            .rhythm
            .after(None, usize::MAX)
            .0
            .into_iter()
            .filter(|m| mentions(&m["data"], subject))
            .cloned()
            .collect();
        if self.module("privacy")["searchLogs"].as_bool().unwrap_or(true) {
            if let Some(logs) = self.live.logs.as_ref() {
                named.extend(
                    logs.after(None, usize::MAX).0.into_iter().filter(|m| mentions(&m["data"], subject)).cloned(),
                );
            }
        }
        let events = named
            .iter()
            .map(|m| {
                let mut v = self.view(m, clearance)["data"].clone();
                v["type"] = m["type"].clone();
                v["time"] = m["time"].clone();
                v
            })
            .collect();
        out.push(("events".into(), events));
        // Records of earlier erasures
        let digest = self.erasure_digest(subject);
        let erasures = if clearance >= Level::Internal {
            self.st.erasures.iter().filter(|e| e["subjectDigest"] == digest.as_str()).cloned().collect()
        } else {
            Vec::new()
        };
        out.push(("erasures".into(), erasures));
        out
    }

    fn export(&mut self, body: &Value, req: &Request) -> Step {
        let subject = match self.rights_subject(body, req) {
            Ok(s) => s,
            Err(step) => return step,
        };
        // Never above private, so never-share data cannot be in it.
        let clearance = req.caller.clearance.min(Level::Private);
        let max = setting_of(self.module("privacy"), "exportMaxBytes", EXPORT_MAX_BYTES) as usize;
        let mut sections = self.export_sections(&subject, clearance);
        let size = |s: &[(String, Vec<Value>)]| {
            s.iter().map(|(n, i)| n.len() + 8 + i.iter().map(|v| v.to_string().len() + 1).sum::<usize>()).sum::<usize>()
                + subject.len()
                + 256
        };
        // Keep within the bound: the oldest entries of the largest part go first.
        let mut truncated = false;
        let mut bytes = size(&sections);
        while bytes > max {
            let Some(biggest) = (0..sections.len())
                .filter(|&i| !sections[i].1.is_empty())
                .max_by_key(|&i| sections[i].1.iter().map(|v| v.to_string().len()).sum::<usize>())
            else {
                break;
            };
            let gone = sections[biggest].1.remove(0);
            bytes -= gone.to_string().len() + 1;
            truncated = true;
        }
        let mut map = Map::new();
        for (name, items) in sections {
            map.insert(name, Value::Array(items));
        }
        let id = self.uuid();
        let data = json!({"id": id, "createdAt": rfc3339(self.now), "privacy": clearance.as_str(),
            "subject": subject, "sections": map, "bytes": bytes, "maxBytes": max, "truncated": truncated});
        self.record("valve.data.exported", "valve", "info", None, "One person's data was exported");
        if self.module_on("artifacts") {
            let expires = setting_of(self.module("privacy"), "exportExpiresSec", EXPORT_EXPIRES_SEC);
            let content = data.to_string().into_bytes();
            let upload = json!({"kind": "export", "content": crate::codec::encode(&content),
                "privacy": clearance.as_str(), "mediaType": "application/json",
                "expiresAt": rfc3339(self.now + expires * 1000)});
            // A store that is full answers the package itself.
            if let Ok((mut meta, content)) = self.artifact_refusal(&upload, clearance) {
                let artifact = self.uuid();
                meta["id"] = json!(artifact);
                meta["createdAt"] = json!(rfc3339(self.now));
                meta["_subject"] = json!(self.erasure_digest(&subject));
                let mut pending = meta.clone();
                pending["_pending"] = json!(true);
                self.st.artifacts.insert(artifact.clone(), pending);
                self.dirty = true;
                let mut short = data.clone();
                if let Some(m) = short.as_object_mut() {
                    m.remove("sections");
                }
                short["artifactId"] = json!(artifact);
                short["_meta"] = meta;
                short["_full"] = data;
                let token = self.token(Cont::ExportPut {
                    data: short,
                    action: self.current_action.clone(),
                    clearance: req.caller.clearance,
                });
                return Step::Effect { token, effect: Effect::ArtifactPut { id: artifact, content } };
            }
        }
        self.export_reply(data, req.caller.clearance)
    }

    fn export_reply(&mut self, data: Value, clearance: Level) -> Step {
        let m = self.envelope("heart.export", data);
        self.reply(&m, clearance)
    }

    pub(crate) fn finish_export_put(
        &mut self,
        mut data: Value,
        _action: Option<String>,
        result: Result<Value, String>,
        clearance: Level,
    ) -> Step {
        let meta = data["_meta"].clone();
        let full = data["_full"].clone();
        let id = text(&meta, "id");
        if result.is_err() {
            // The host could not store it: the package itself is the answer.
            self.st.artifacts.remove(&id);
            self.dirty = true;
            return self.export_reply(full, clearance);
        }
        self.st.artifacts.insert(id, meta);
        self.dirty = true;
        self.record("system.artifact.stored", "system", "info", None, "An export file was stored");
        strip_internal(&mut data);
        self.export_reply(data, clearance)
    }

    fn erase(&mut self, body: &Value, req: &Request) -> Step {
        let subject = match self.rights_subject(body, req) {
            Ok(s) => s,
            Err(step) => return step,
        };
        let digest = self.erasure_digest(&subject);
        let before = self.st.memory.len();
        self.st.memory.retain(|_, m| m["subject"] != subject.as_str());
        let memory = before - self.st.memory.len();
        let before = self.st.consents.len();
        self.st.consents.retain(|_, c| c["subject"] != subject.as_str());
        let consents = before - self.st.consents.len();
        let before = self.st.feedback.len();
        self.st.feedback.retain(|f| f["by"] != subject.as_str());
        let feedback = before - self.st.feedback.len();
        let before = self.st.receipt_subjects.len();
        self.st.receipt_subjects.retain(|r| r[1] != subject.as_str());
        let receipts = before - self.st.receipt_subjects.len();
        // Exports of this person: their files go too.
        let files: Vec<String> = self
            .st
            .artifacts
            .iter()
            .filter(|(_, a)| a["_subject"] == digest.as_str())
            .map(|(k, _)| k.clone())
            .collect();
        for f in &files {
            self.st.artifacts.remove(f);
            let token = self.token(Cont::Background);
            self.deferred.push((token, Effect::ArtifactDelete { id: f.clone() }));
        }
        // The identifier goes from every record that keeps it.
        let mut actions = 0;
        for a in self.st.actions.values_mut() {
            actions += usize::from(scrub(a, &subject) > 0);
        }
        for r in self.st.requests.values_mut() {
            scrub(r, &subject);
        }
        // Keys the person sent are kept under their identifier: they go.
        let theirs = format!("{subject}\u{1f}");
        self.st.idempotency.retain(|k, _| !k.starts_with(&theirs));
        for r in self.st.idempotency.values_mut() {
            scrub(r, &subject);
        }
        let mut events = 0;
        for m in self.st.rhythm.values_mut() {
            events += usize::from(scrub(&mut m["data"], &subject) > 0);
        }
        if let Some(logs) = self.live.logs.as_mut() {
            for m in logs.values_mut() {
                events += usize::from(scrub(&mut m["data"], &subject) > 0);
            }
        }
        let own = req.caller.principal.as_deref() == Some(subject.as_str());
        let by = if own { "the subject".to_string() } else { req.caller.principal.clone().unwrap_or_default() };
        let id = self.uuid();
        let mut record = json!({"id": id, "erasedAt": rfc3339(self.now), "subjectDigest": digest, "by": by,
            "removed": {"memory": memory, "consents": consents, "feedback": feedback, "receiptLinks": receipts,
                "artifacts": files.len(), "actions": actions, "events": events}});
        if let Some(r) = body["reason"].as_str() {
            record["reason"] = json!(erase_word(r, &subject).unwrap_or_else(|| r.to_string()));
        }
        let cap = setting_of(self.module("privacy"), "erasures", ERASURES) as usize;
        while self.st.erasures.len() >= cap {
            self.st.erasures.pop_front();
        }
        self.st.erasures.push_back(record.clone());
        self.dirty = true;
        self.record("valve.data.erased", "valve", "warning", None, "One person's data was erased");
        json_reply(200, &record)
    }

    // ---- memory ------------------------------------------------------------

    fn memory_level(m: &Value) -> Level {
        m["privacy"].as_str().and_then(Level::parse).unwrap_or(Level::Private)
    }

    fn memory_view(&mut self, m: &Value, clearance: Level) -> Value {
        let mut data = m.clone();
        strip_internal(&mut data);
        let msg = self.envelope("heart.memory", data);
        self.view(&msg, clearance)
    }

    fn visible_memory(&self, id: &str, clearance: Level) -> Option<Value> {
        self.st.memory.get(id).filter(|m| Self::memory_level(m) <= clearance && !self.memory_gone(m)).cloned()
    }

    fn memory_gone(&self, m: &Value) -> bool {
        let expired = m["_expiresMs"].as_u64().is_some_and(|t| t <= self.now);
        let old = self.retention_days().is_some_and(|d| {
            m["_createdMs"].as_u64().unwrap_or(0).saturating_add(d.saturating_mul(86_400_000)) <= self.now
        });
        expired || old
    }

    /// Keeps one item in Memory, if the `memory` module is offered.
    pub(crate) fn remember(&mut self, scope: &str, origin: &str, summary: &str, level: Level, subject: Option<&str>) {
        if !self.module_on("memory") || level == Level::NeverShare {
            return;
        }
        let m = self.module("memory");
        let max = setting_of(m, "maxItems", MEMORY_ITEMS) as usize;
        let bytes = setting_of(m, "maxSummaryBytes", SUMMARY_BYTES) as usize;
        let short = setting_of(m, "shortTermSec", SHORT_TERM_SEC);
        while self.st.memory.len() >= max {
            let pick = |want_short: bool| {
                self.st
                    .memory
                    .iter()
                    .filter(|(_, m)| !want_short || m["scope"] == "short-term")
                    .min_by_key(|(_, m)| m["_createdMs"].as_u64().unwrap_or(0))
                    .map(|(k, _)| k.clone())
            };
            match pick(true).or_else(|| pick(false)) {
                Some(k) => {
                    self.st.memory.remove(&k);
                }
                None => break,
            }
        }
        let id = self.uuid();
        let mut item = json!({"id": id, "scope": scope, "createdAt": rfc3339(self.now), "origin": origin,
            "privacy": level.as_str(), "summary": cut(&crate::modules::redact(summary, &self.live.secrets), bytes),
            "_createdMs": self.now});
        if scope == "short-term" {
            let until = self.now + short * 1000;
            item["expiresAt"] = json!(rfc3339(until));
            item["_expiresMs"] = json!(until);
        }
        if let Some(s) = subject.filter(|s| (3..=200).contains(&s.len())) {
            item["subject"] = json!(s);
        }
        self.st.memory.insert(id, item);
        self.dirty = true;
    }

    /// A message received at the inbox is kept as short-term Memory, at its
    /// own level and never below internal (API Standard 8.1).
    pub(crate) fn remember_received(&mut self, msg: &Value) {
        if !self.module_on("memory") {
            return;
        }
        let level = msg["heartprivacy"].as_str().and_then(Level::parse).unwrap_or(Level::Private).max(Level::Internal);
        let summary = format!("{} from {}: {}", text(msg, "type"), text(msg, "source"), msg["data"]);
        let origin = format!("inbox:{}", cut(&text(msg, "source"), 200));
        let subject = msg["subject"].as_str().map(ToString::to_string);
        self.remember("short-term", &origin, &summary, level, subject.as_deref());
    }

    fn list_memory(&mut self, req: &Request) -> Step {
        let clearance = req.caller.clearance;
        let mut all: Vec<Value> = self
            .st
            .memory
            .values()
            .filter(|m| Self::memory_level(m) <= clearance && !self.memory_gone(m))
            .cloned()
            .collect();
        all.sort_by(|a, b| {
            b["_createdMs"].as_u64().cmp(&a["_createdMs"].as_u64()).then(text(a, "id").cmp(&text(b, "id")))
        });
        let items: Vec<Value> = all.iter().map(|m| self.memory_view(m, clearance)).collect();
        page(items, req)
    }

    fn search_memory(&mut self, body: &Value, req: &Request) -> Step {
        let bad = |d: &str| fail(400, "invalid-request", d);
        if !only_keys(body, &["query", "scope", "limit"]) {
            return bad("The body is {query, scope, limit}");
        }
        let Some(query) = body["query"].as_str().filter(|q| !q.is_empty() && q.len() <= 500) else {
            return bad("query is required, at most 500 characters");
        };
        let scope = match body.get("scope") {
            None => None,
            Some(s) => match s.as_str() {
                Some(s @ ("short-term" | "long-term")) => Some(s.to_string()),
                _ => return bad("scope must be short-term or long-term"),
            },
        };
        let limit = match body.get("limit") {
            None => 20,
            Some(l) => match l.as_u64() {
                Some(n) if (1..=100).contains(&n) => n as usize,
                _ => return bad("limit must be 1 to 100"),
            },
        };
        let mut wanted = words(query);
        wanted.dedup();
        wanted.truncate(MAX_QUERY_WORDS);
        if wanted.is_empty() {
            return bad("query has no words");
        }
        let clearance = req.caller.clearance;
        let mut hits: Vec<(usize, u64, Value)> = Vec::new();
        for m in self.st.memory.values() {
            if Self::memory_level(m) > clearance || self.memory_gone(m) {
                continue;
            }
            if scope.as_deref().is_some_and(|s| m["scope"] != s) {
                continue;
            }
            let have = words(&format!("{} {}", text(m, "summary"), text(m, "origin")));
            if !wanted.iter().all(|w| have.contains(w)) {
                continue;
            }
            let score = have.iter().filter(|h| wanted.contains(h)).count();
            hits.push((score, m["_createdMs"].as_u64().unwrap_or(0), m.clone()));
        }
        hits.sort_by(|a, b| b.0.cmp(&a.0).then(b.1.cmp(&a.1)));
        let items: Vec<Value> = hits.into_iter().take(limit).map(|(_, _, m)| self.memory_view(&m, clearance)).collect();
        json_reply(200, &json!({"items": items, "nextCursor": null}))
    }

    fn forget(&mut self, id: &str, req: &Request) -> Step {
        if self.visible_memory(id, req.caller.clearance).is_none() {
            return fail(404, "not-found", "No such memory item");
        }
        self.st.memory.remove(id);
        self.dirty = true;
        self.record("valve.memory.forgotten", "valve", "info", None, "A memory item was forgotten");
        done(finish(204, "application/json", Vec::new()))
    }

    /// Forgets expired Memory and what the retention no longer allows.
    pub(crate) fn tick_rights(&mut self) {
        if !self.module_on("memory") || self.st.memory.is_empty() {
            return;
        }
        let gone: Vec<String> =
            self.st.memory.iter().filter(|(_, m)| self.memory_gone(m)).map(|(k, _)| k.clone()).collect();
        if !gone.is_empty() {
            for k in gone {
                self.st.memory.remove(&k);
            }
            self.dirty = true;
        }
    }

    // ---- gate and routing --------------------------------------------------

    /// Checks a request of `privacy`, `memory`, `ai` and `evolving` before
    /// anyone is asked to approve it. `Ok(Some(risk))` raises its risk:
    /// loosening the Valve policy is destructive (6.3, 13.2 rule 6).
    pub(crate) fn rights_gate(
        &mut self,
        id: &str,
        params: &[(String, String)],
        body: &Value,
        req: &Request,
    ) -> Result<Option<Risk>, Step> {
        let p = |n: &str| params.iter().find(|(k, _)| k == n).map_or("", |(_, v)| v.as_str());
        let module = match id {
            "putValvePolicy" | "postConsents" | "deleteConsentsId" | "postDataErase" => "privacy",
            "deleteMemoryId" => "memory",
            "putAiPolicy" => "ai",
            "putEvolutionPinsPurpose" | "postEvolutionRollback" => "evolving",
            _ => return Ok(None),
        };
        if !self.module_on(module) {
            return Err(fail(501, "not-implemented", "Not offered by this system"));
        }
        match id {
            "putValvePolicy" => {
                let new = self.valve_candidate(body)?;
                Ok(Self::valve_loosens(&self.st.valve_policy, &new).then_some(Risk::Destructive))
            }
            "postConsents" => self.consent_check(body, req).map(|_| None),
            "deleteConsentsId" => match self.withdrawable(p("id"), req) {
                Some(_) => Ok(None),
                None => Err(fail(404, "not-found", "No such consent")),
            },
            "postDataErase" => self.rights_subject(body, req).map(|_| None),
            "deleteMemoryId" => match self.visible_memory(p("id"), req.caller.clearance) {
                Some(_) => Ok(None),
                None => Err(fail(404, "not-found", "No such memory item")),
            },
            // Any change to the AI policy is destructive (6.3): its risk is the table's.
            "putAiPolicy" => self.ai_candidate(body).map(|_| None),
            "putEvolutionPinsPurpose" => self.pin_check(p("purpose"), body).map(|_| None),
            _ => self.rollback_check(body).map(|_| None),
        }
    }

    /// The operations of `privacy` and `memory`.
    pub(crate) fn rights_op(&mut self, id: &str, name: &str, body: &Value, req: &Request) -> Step {
        let module =
            if matches!(id, "getMemory" | "postMemorySearch" | "deleteMemoryId") { "memory" } else { "privacy" };
        // Reached through /serve too, which does not check the Card.
        if !self.module_on(module) {
            return fail(501, "not-implemented", "Not offered by this system");
        }
        match id {
            "getValvePolicy" => {
                let m = self.policy_message();
                self.reply(&m, req.caller.clearance)
            }
            "putValvePolicy" => self.put_valve(body, req),
            "getConsents" => self.list_consents(req),
            "postConsents" => self.post_consent(body, req),
            "deleteConsentsId" => {
                if !is_uuid(name) {
                    return fail(404, "not-found", "No such consent");
                }
                self.withdraw_consent(name, req)
            }
            "postDataExport" => self.export(body, req),
            "postDataErase" => self.erase(body, req),
            "getMemory" => self.list_memory(req),
            "postMemorySearch" => self.search_memory(body, req),
            _ => self.forget(name, req),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn an_erased_word_must_stand_alone() {
        assert_eq!(erase_word("approved by maria today", "maria").as_deref(), Some("approved by [erased] today"));
        assert_eq!(erase_word("maria.", "maria").as_deref(), Some("[erased]."));
        assert_eq!(erase_word("mariana and maria-b", "maria"), None);
        assert_eq!(erase_word("x", "maria"), None);
        let mut v = json!({"a": ["maria", {"b": "by maria"}], "c": 1});
        assert_eq!(scrub(&mut v, "maria"), 2);
        assert_eq!(v, json!({"a": ["[erased]", {"b": "by [erased]"}], "c": 1}));
    }

    #[test]
    fn loosening_the_valve_is_seen() {
        let old = json!({"llmCeiling": "internal", "classifications": [{"path": "rhythm:/summary", "level": "private"}], "retentionDays": 30});
        let same = old.clone();
        assert!(!Core::valve_loosens(&old, &same));
        let tighter = json!({"llmCeiling": "public", "classifications": [{"path": "rhythm:/summary", "level": "never-share"}], "retentionDays": 7});
        assert!(!Core::valve_loosens(&old, &tighter));
        for looser in [
            json!({"llmCeiling": "private", "classifications": old["classifications"], "retentionDays": 30}),
            json!({"llmCeiling": "internal", "classifications": [], "retentionDays": 30}),
            json!({"llmCeiling": "internal", "classifications": [{"path": "rhythm:/summary", "level": "internal"}], "retentionDays": 30}),
            json!({"llmCeiling": "internal", "classifications": old["classifications"]}),
            json!({"llmCeiling": "internal", "classifications": old["classifications"], "retentionDays": 31}),
        ] {
            assert!(Core::valve_loosens(&old, &looser), "{looser}");
        }
    }
}
