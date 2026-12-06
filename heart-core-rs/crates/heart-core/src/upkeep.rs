//! Looking after a system in the field: mutes for a work period (API
//! Standard 13.2 rule 22), the update policy (rule 4.7), the HEART Hub it
//! reports to (rule 23), and calibration and service records (rule 14).
//!
//! Settings, all optional, in [`Config::modules`](crate::Config):
//!
//! - `mutes`: `{"max": 32}`.
//! - `software`: `"channels"` (most stable first) and `"policy"`
//!   (`{"auto", "window", "timezone"}`, the policy before any change).
//! - `monitoring`: `{"url", "siteKey"}`: the Hub and the key already pinned.
//!
//! A mute changes only notifications, never a guard, the mode or the gate.
//! Moving to another Hub keeps the old pin until the first hello at the new
//! one, which the host reports with [`Core::hub_hello`].
use crate::api::{done, fail, finish, json_reply};
use crate::core_impl::{text, Core, Request, Step};
use crate::gate::Risk;
use crate::manage::only_keys;
use crate::modules::setting_of;
use crate::time::{parse_rfc3339, rfc3339};
use crate::vocab::Kind;
use alloc::{
    format,
    string::{String, ToString},
    vec,
    vec::Vec,
};
use serde_json::{json, Value};

/// Mutes held at once, by default and at most.
pub const MUTES: (u64, u64) = (32, 1000);
/// Service records kept per component.
pub const SERVICE_KEPT: usize = 20;
const MIN_MUTE_MS: u64 = 60_000;
const MAX_MUTE_MS: u64 = 2_592_000_000;
const DAY_MIN: usize = 1440;

/// True if a mute's code entry covers `code`: equal, or a prefix followed
/// by a dot (`sensors` covers `sensors.no-reading`).
fn code_covers(entry: &str, code: &str) -> bool {
    code == entry || (code.starts_with(entry) && code.as_bytes().get(entry.len()) == Some(&b'.'))
}

/// True if a mute matches an alert (13.2 rule 22). A critical alert is
/// muted only by a code entry equal to its code.
pub fn mute_matches(mute: &Value, code: &str, component: Option<&str>, severity: &str) -> bool {
    let critical = severity == "critical";
    let codes = mute["codes"].as_array();
    let components = mute["components"].as_array();
    if codes.is_none() && components.is_none() {
        return false;
    }
    match codes {
        Some(list) => {
            let hit =
                list.iter().filter_map(Value::as_str).any(|e| if critical { e == code } else { code_covers(e, code) });
            if !hit {
                return false;
            }
        }
        None if critical => return false,
        None => {}
    }
    match components {
        Some(list) => component.is_some_and(|c| list.iter().any(|x| x == c)),
        None => true,
    }
}

fn auto_rank(a: &str) -> u8 {
    match a {
        "install" => 2,
        "download" => 1,
        _ => 0,
    }
}

/// Minutes from `HH:MM`.
fn minutes(hhmm: &str) -> Option<usize> {
    let (h, m) = hhmm.split_once(':')?;
    if h.len() != 2 || m.len() != 2 {
        return None;
    }
    let (h, m): (usize, usize) = (h.parse().ok()?, m.parse().ok()?);
    (h < 24 && m < 60).then_some(h * 60 + m)
}

/// A time zone of the policy in minutes east of UTC: `UTC` or `±HH:MM`.
pub fn zone_minutes(tz: &str) -> Option<i64> {
    if tz == "UTC" {
        return Some(0);
    }
    let (sign, rest) = match tz.as_bytes().first()? {
        b'+' => (1, &tz[1..]),
        b'-' => (-1, &tz[1..]),
        _ => return None,
    };
    let m = i64::try_from(minutes(rest)?).ok()?;
    (m <= 14 * 60).then_some(sign * m)
}

/// The minutes of the UTC day in which automatic installs may start. No
/// window: all of them. `None` if the window or zone is malformed, or empty.
pub fn window_minutes(window: Option<&str>, tz: &str) -> Option<Vec<bool>> {
    let zone = zone_minutes(tz)?;
    let Some(w) = window else { return Some(vec![true; DAY_MIN]) };
    let (a, b) = w.split_once('-')?;
    let (start, end) = (minutes(a)?, minutes(b)?);
    if start == end {
        return None;
    }
    let mut set = vec![false; DAY_MIN];
    let mut m = start;
    while m != end {
        let utc = (i64::try_from(m).unwrap_or(0) - zone).rem_euclid(1440);
        set[usize::try_from(utc).unwrap_or(0)] = true;
        m = (m + 1) % DAY_MIN;
    }
    Some(set)
}

/// True if `new` lets more change without a person than `old`: a higher
/// `auto`, a window that adds a minute of the day, or a channel later in
/// `channels` (13.2 rule 4.7).
pub fn policy_widens(old: &Value, new: &Value, channels: &[String]) -> bool {
    let rank = |c: &Value| c.as_str().and_then(|c| channels.iter().position(|x| x == c)).unwrap_or(0);
    let zone = |p: &Value| p["timezone"].as_str().unwrap_or("UTC").to_string();
    let was = window_minutes(old["window"].as_str(), &zone(old)).unwrap_or_else(|| vec![true; DAY_MIN]);
    let now = window_minutes(new["window"].as_str(), &zone(new)).unwrap_or_else(|| vec![true; DAY_MIN]);
    auto_rank(new["auto"].as_str().unwrap_or("none")) > auto_rank(old["auto"].as_str().unwrap_or("none"))
        || now.iter().zip(&was).any(|(n, w)| *n && !*w)
        || rank(&new["channel"]) > rank(&old["channel"])
}

fn https_or_loopback(url: &str) -> bool {
    let ok =
        url.starts_with("https://") || url.starts_with("http://127.0.0.1:") || url.starts_with("http://127.0.0.1/");
    ok && url.len() <= 512 && url.len() > 8 && !url.contains(char::is_whitespace)
}

/// True if `k` is base64url of 32 bytes (an Ed25519 public key).
fn ed25519_key(k: &str) -> bool {
    k.len() == 43 && crate::brain::unb64url_public(k).is_some_and(|b| b.len() == 32)
}

impl Core {
    // ---- mutes -------------------------------------------------------------

    /// The latest end of the mutes in force that match an alert.
    pub(crate) fn mute_until(&self, code: &str, component: Option<&str>, severity: &str) -> Option<u64> {
        self.st
            .mutes
            .values()
            .filter(|m| mute_matches(m, code, component, severity))
            .filter_map(|m| m["_untilMs"].as_u64())
            .filter(|u| *u > self.now)
            .max()
    }

    /// The latest end of every mute in force (Pulse `tending.mutedUntil`).
    pub(crate) fn muted_until_any(&self) -> Option<u64> {
        self.st.mutes.values().filter_map(|m| m["_untilMs"].as_u64()).filter(|u| *u > self.now).max()
    }

    fn mute_check(&self, body: &Value) -> Result<Value, Step> {
        let bad = |d: &str| Err(fail(400, "invalid-request", d));
        if !only_keys(body, &["codes", "components", "until", "reason"]) {
            return bad("The body is {codes, components, until, reason}");
        }
        let list = |k: &str, check: &dyn Fn(&str) -> bool| -> Result<Option<Vec<String>>, Step> {
            let Some(v) = body.get(k) else { return Ok(None) };
            let items: Vec<String> =
                v.as_array().into_iter().flatten().filter_map(Value::as_str).map(ToString::to_string).collect();
            let n = v.as_array().map_or(0, Vec::len);
            if n == 0 || n > 20 || items.len() != n || !items.iter().all(|s| check(s)) {
                return Err(fail(400, "invalid-request", &format!("{k} is a list of 1 to 20 names")));
            }
            Ok(Some(items))
        };
        let code_ok = |s: &str| {
            !s.is_empty()
                && s.len() <= 128
                && s.split('.').all(|p| {
                    !p.is_empty() && p.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-')
                })
                && s.as_bytes()[0] != b'-'
        };
        let codes = list("codes", &code_ok)?;
        let components = list("components", &|s: &str| !s.is_empty() && s.len() <= 128)?;
        if codes.is_none() && components.is_none() {
            return bad("A mute names codes, components or both");
        }
        let Some(until) = body["until"].as_str().and_then(parse_rfc3339) else {
            return bad("until is a time 60 seconds to 30 days ahead");
        };
        if until < self.now + MIN_MUTE_MS || until > self.now + MAX_MUTE_MS {
            return bad("until is 60 seconds to 30 days ahead");
        }
        if body.get("reason").is_some_and(|r| !r.as_str().is_some_and(|r| r.len() <= 2000)) {
            return bad("reason is text, at most 2000 characters");
        }
        let mut m = json!({"until": rfc3339(until), "_untilMs": until});
        if let Some(c) = codes {
            m["codes"] = json!(c);
        }
        if let Some(c) = components {
            m["components"] = json!(c);
        }
        if let Some(r) = body.get("reason") {
            m["reason"] = r.clone();
        }
        Ok(m)
    }

    /// Checks a mute request before anyone is asked to approve it.
    pub(crate) fn mutes_gate(&self, id: &str, mute: &str, body: &Value) -> Result<(), Step> {
        if !self.module_on("mutes") {
            return Err(fail(501, "not-implemented", "Not offered by this system"));
        }
        match id {
            "postMutes" => {
                self.mute_check(body)?;
                let cap = setting_of(self.module("mutes"), "max", MUTES) as usize;
                if self.st.mutes.len() >= cap {
                    return Err(fail(409, "conflict", "This system holds no more mutes"));
                }
                Ok(())
            }
            _ if self.st.mutes.contains_key(mute) => Ok(()),
            _ => Err(fail(404, "not-found", "No such mute")),
        }
    }

    fn mute_message(&mut self, m: &Value) -> Value {
        let mut data = m.clone();
        crate::core_impl::strip_internal(&mut data);
        self.envelope("heart.mute", data)
    }

    /// The operations of module `mutes`.
    pub(crate) fn mutes_op(&mut self, id: &str, mute: &str, body: &Value, req: &Request) -> Step {
        if !self.module_on("mutes") {
            return fail(501, "not-implemented", "Not offered by this system");
        }
        if id != "getMutes" {
            if let Err(step) = self.mutes_gate(id, mute, body) {
                return step;
            }
        }
        let clearance = req.caller.clearance;
        match id {
            "getMutes" => {
                let mut all: Vec<Value> = self.st.mutes.values().cloned().collect();
                all.sort_by(|a, b| {
                    b["createdAt"].as_str().cmp(&a["createdAt"].as_str()).then(text(b, "id").cmp(&text(a, "id")))
                });
                let items: Vec<Value> = all
                    .iter()
                    .map(|m| {
                        let msg = self.mute_message(m);
                        self.view(&msg, clearance)
                    })
                    .collect();
                crate::modules::page(items, req)
            }
            "postMutes" => {
                let mut m = match self.mute_check(body) {
                    Ok(m) => m,
                    Err(step) => return step,
                };
                let mid = self.uuid();
                m["id"] = json!(mid);
                m["createdAt"] = json!(rfc3339(self.now));
                m["createdBy"] = json!(req.caller.principal);
                self.st.mutes.insert(mid, m.clone());
                self.dirty = true;
                self.mark_silenced(None);
                self.record(
                    "tending.mute.started",
                    "tending",
                    "info",
                    None,
                    &format!("Notifications muted until {}", text(&m, "until")),
                );
                let msg = self.mute_message(&m);
                let view = self.view(&msg, clearance);
                json_reply(201, &view)
            }
            _ => {
                self.st.mutes.remove(mute);
                self.dirty = true;
                self.mark_silenced(None);
                self.record("tending.mute.ended", "tending", "info", None, "A mute was ended early");
                done(finish(204, "application/json", Vec::new()))
            }
        }
    }

    // ---- the update policy -------------------------------------------------

    /// The channels offered, most stable first.
    pub(crate) fn channels(&self) -> Vec<String> {
        let sw = self.module("software");
        let mut list: Vec<String> = sw["channels"]
            .as_array()
            .into_iter()
            .flatten()
            .filter_map(Value::as_str)
            .map(ToString::to_string)
            .collect();
        if list.is_empty() {
            if let Some(c) = sw["channel"].as_str() {
                list.push(c.to_string());
            }
        }
        list
    }

    /// The update policy now, with `channel`.
    pub(crate) fn update_policy(&self) -> Value {
        if self.st.update_policy.is_object() {
            return self.st.update_policy.clone();
        }
        let sw = self.module("software");
        let mut p = json!({"auto": sw["policy"]["auto"].as_str().unwrap_or("none")});
        for k in ["window", "timezone"] {
            if let Some(v) = sw["policy"][k].as_str() {
                p[k] = json!(v);
            }
        }
        if let Some(c) = sw["channel"].as_str().map(ToString::to_string).or_else(|| self.channels().first().cloned()) {
            p["channel"] = json!(c);
        }
        p
    }

    /// The channel whose updates are offered.
    pub(crate) fn policy_channel(&self) -> Option<String> {
        self.update_policy()["channel"].as_str().map(ToString::to_string)
    }

    /// `updatePolicy` as shown (software.schema.json).
    pub(crate) fn update_policy_view(&self) -> Value {
        let mut p = self.update_policy();
        if let Some(m) = p.as_object_mut() {
            m.remove("channel");
        }
        p
    }

    fn policy_check(&self, body: &Value) -> Result<Value, Step> {
        let out = |d: &str| Err(fail(422, "out-of-range", d));
        if !only_keys(body, &["channel", "auto", "window", "timezone", "reason"]) {
            return Err(fail(400, "invalid-request", "The body is {channel, auto, window, timezone, reason}"));
        }
        let Some(auto) = body["auto"].as_str().filter(|a| matches!(*a, "none" | "download" | "install")) else {
            return Err(fail(400, "invalid-request", "auto is none, download or install"));
        };
        let mut p = json!({"auto": auto});
        let channel = match body.get("channel") {
            Some(c) => c.as_str().map(ToString::to_string),
            None => self.policy_channel(),
        };
        if let Some(c) = &channel {
            if !self.channels().contains(c) {
                return out("That channel is not one this system offers (channels)");
            }
            p["channel"] = json!(c);
        } else if body.get("channel").is_some() {
            return out("channel is one of channels");
        }
        let tz = match body.get("timezone") {
            None => "UTC",
            Some(t) => match t.as_str().filter(|t| zone_minutes(t).is_some()) {
                Some(t) => t,
                None => return out("timezone is UTC or a fixed offset such as -08:00"),
            },
        };
        if body.get("timezone").is_some() {
            p["timezone"] = json!(tz);
        }
        if let Some(w) = body.get("window") {
            let Some(w) = w.as_str().filter(|w| window_minutes(Some(w), tz).is_some()) else {
                return out("window is HH:MM-HH:MM, with a different start and end");
            };
            p["window"] = json!(w);
        }
        if body.get("reason").is_some_and(|r| !r.as_str().is_some_and(|r| r.len() <= 500)) {
            return Err(fail(400, "invalid-request", "reason is text, at most 500 characters"));
        }
        Ok(p)
    }

    /// The gate's view of a policy change: widening is `destructive`,
    /// anything else `write` (13.2 rule 4.7).
    pub(crate) fn policy_gate(&self, body: &Value) -> Result<Risk, Step> {
        if !self.module_on("software") {
            return Err(fail(501, "not-implemented", "Not offered by this system"));
        }
        let new = self.policy_check(body)?;
        Ok(if policy_widens(&self.update_policy(), &new, &self.channels()) { Risk::Destructive } else { Risk::Write })
    }

    fn software_policy_message(&mut self) -> Value {
        let mut data = self.software_data();
        if let Some(c) = self.policy_channel() {
            data["channel"] = json!(c);
        }
        let channels = self.channels();
        if !channels.is_empty() {
            data["channels"] = json!(channels);
        }
        data["updatePolicy"] = self.update_policy_view();
        self.envelope("heart.software", data)
    }

    /// `GET` and `PUT /heart/v1/software/policy`.
    pub(crate) fn policy_op(&mut self, id: &str, body: &Value, req: &Request) -> Step {
        if !self.module_on("software") {
            return fail(501, "not-implemented", "Not offered by this system");
        }
        if id == "putSoftwarePolicy" {
            let mut p = match self.policy_check(body) {
                Ok(p) => p,
                Err(step) => return step,
            };
            p["changedBy"] = json!(req.caller.principal);
            p["changedAt"] = json!(rfc3339(self.now));
            self.st.update_policy = p.clone();
            self.dirty = true;
            let auto = text(&p, "auto");
            self.record(
                "system.update.policy-changed",
                "system",
                "info",
                None,
                &format!("Update policy: automatic {auto}"),
            );
        }
        let m = self.software_policy_message();
        self.reply(&m, req.caller.clearance)
    }

    // ---- the HEART Hub -----------------------------------------------------

    fn monitoring_state(&self) -> Value {
        if self.st.monitoring.is_object() {
            return self.st.monitoring.clone();
        }
        let seed = self.module("monitoring");
        let mut m = json!({});
        if let Some(u) = seed["url"].as_str() {
            m["url"] = json!(u);
        }
        if let Some(k) = seed["siteKey"].as_str() {
            m["siteKey"] = json!(k);
        }
        m
    }

    /// The Hub to say hello to now: the one being moved to, if any.
    pub fn hub_url(&self) -> Option<String> {
        let m = self.monitoring_state();
        m["next"]["url"].as_str().or_else(|| m["url"].as_str()).map(ToString::to_string)
    }

    /// The site key pinned now, the only one whose approvals and setting
    /// requests count (HEART Hub 1.0, Section 3).
    pub fn hub_site_key(&self) -> Option<String> {
        self.monitoring_state()["siteKey"].as_str().map(ToString::to_string)
    }

    /// The host reports a successful hello over HTTPS at `url`, where the
    /// site gave `site_key`. At the first hello to the Hub the system was
    /// moved to, the key is pinned and the old site forgotten; a key other
    /// than the expected one is not pinned (13.2 rule 23). Returns true if
    /// a key was pinned.
    pub fn hub_hello(&mut self, url: &str, site_key: Option<&str>, now: u64) -> bool {
        self.now = now;
        let mut m = self.monitoring_state();
        let key = site_key.filter(|k| ed25519_key(k));
        if m["next"]["url"].as_str() == Some(url) {
            if let Some(expected) = m["next"]["siteKey"].as_str() {
                if key != Some(expected) {
                    self.record(
                        "security.monitoring.key-refused",
                        "security",
                        "warning",
                        None,
                        "The new Hub gave a key other than the one expected; the old pin stays",
                    );
                    return false;
                }
            }
            let next = m["next"].take();
            m = json!({"url": next["url"], "pinnedAt": rfc3339(now)});
            if let Some(k) = key {
                m["siteKey"] = json!(k);
            }
            self.st.monitoring = m;
            self.dirty = true;
            self.record(
                "system.monitoring.changed",
                "system",
                "warning",
                None,
                "Now reporting to another HEART Hub, its key pinned",
            );
            return true;
        }
        // The first hello to the current Hub pins its key, once.
        if m["url"].as_str() == Some(url) && m.get("siteKey").is_none() {
            if let Some(k) = key {
                m["siteKey"] = json!(k);
                m["pinnedAt"] = json!(rfc3339(now));
                self.st.monitoring = m;
                self.dirty = true;
                return true;
            }
        }
        false
    }

    fn monitoring_check(&self, body: &Value) -> Result<Value, Step> {
        let bad = |d: &str| Err(fail(400, "invalid-request", d));
        if !only_keys(body, &["url", "siteKey", "reason"]) {
            return bad("The body is {url, siteKey, reason}");
        }
        let Some(url) = body["url"].as_str().filter(|u| https_or_loopback(u)) else {
            return bad("url is the Hub's https address");
        };
        if body.get("siteKey").is_some_and(|k| !k.as_str().is_some_and(ed25519_key)) {
            return bad("siteKey is base64url of a 32-byte Ed25519 public key");
        }
        if body.get("reason").is_some_and(|r| !r.as_str().is_some_and(|r| r.len() <= 500)) {
            return bad("reason is text, at most 500 characters");
        }
        let now = self.monitoring_state();
        let same_key = match body["siteKey"].as_str() {
            Some(k) => now["siteKey"].as_str() == Some(k),
            None => true,
        };
        if now["url"].as_str() == Some(url) && same_key && now["next"].is_null() {
            return Err(fail(409, "conflict", "The system already reports there, with that key pinned"));
        }
        let mut next = json!({"url": url, "since": rfc3339(self.now)});
        if let Some(k) = body["siteKey"].as_str() {
            next["siteKey"] = json!(k);
        }
        Ok(next)
    }

    /// Checks a move to another Hub or Command Center before anyone is
    /// asked: only a person moves a system (13.2 rule 23, 7.4 rule 18).
    pub(crate) fn move_gate(&self, id: &str, body: &Value, req: &Request) -> Result<(), Step> {
        let module = if id == "putMonitoring" { "monitoring" } else { "brain" };
        if !self.module_on(module) {
            return Err(fail(501, "not-implemented", "Not offered by this system"));
        }
        if req.caller.kind != Kind::Human {
            return Err(fail(
                403,
                "capability-not-allowed",
                "Only a person moves a system to another Hub or Command Center",
            ));
        }
        // A move to another Command Center: the owner, present (7.4 rule 18).
        if id != "putMonitoring" {
            if let Some(step) = self.owner_part_refusal(req) {
                return Err(step);
            }
        }
        if id == "putMonitoring" {
            self.monitoring_check(body).map(|_| ())
        } else {
            self.command_center_check(body).map(|_| ())
        }
    }

    /// `GET` and `PUT /heart/v1/monitoring`.
    pub(crate) fn monitoring_op(&mut self, id: &str, body: &Value, req: &Request) -> Step {
        if !self.module_on("monitoring") {
            return fail(501, "not-implemented", "Not offered by this system");
        }
        if id == "putMonitoring" {
            if let Err(step) = self.move_gate(id, body, req) {
                return step;
            }
            let mut next = match self.monitoring_check(body) {
                Ok(n) => n,
                Err(step) => return step,
            };
            next["by"] = json!(req.caller.principal);
            let mut m = self.monitoring_state();
            m["next"] = next;
            self.st.monitoring = m;
            self.dirty = true;
        }
        let data = self.monitoring_state();
        let msg = self.envelope("heart.monitoring", data);
        self.reply(&msg, req.caller.clearance)
    }

    // ---- calibration and service -------------------------------------------

    /// The service fields kept for a component, merged into its message.
    pub(crate) fn service_fields(&self, id: &str) -> Option<&Value> {
        self.st.service.get(id)
    }

    fn component_known(&self, id: &str) -> bool {
        self.module("inventory")["components"].as_array().is_some_and(|c| c.iter().any(|x| x["id"] == id))
    }

    fn service_check(&self, id: &str, body: &Value) -> Result<Value, Step> {
        let bad = |d: &str| Err(fail(400, "invalid-request", d));
        if !self.component_known(id) {
            return Err(fail(404, "not-found", "No such component"));
        }
        if !only_keys(body, &["kind", "at", "nextDueAt", "part", "serial", "note"]) {
            return bad("The body is {kind, at, nextDueAt, part, serial, note}");
        }
        let Some(kind) =
            body["kind"].as_str().filter(|k| matches!(*k, "calibrated" | "inspected" | "repaired" | "replaced"))
        else {
            return bad("kind is calibrated, inspected, repaired or replaced");
        };
        let at = match body.get("at") {
            None => self.now,
            Some(t) => match t.as_str().and_then(parse_rfc3339) {
                Some(t) if t <= self.now + 60_000 => t,
                _ => return bad("at is a time, not in the future"),
            },
        };
        let mut record = json!({"kind": kind, "at": rfc3339(at)});
        if let Some(t) = body.get("nextDueAt") {
            match t.as_str().and_then(parse_rfc3339) {
                Some(due) if due > at => record["nextDueAt"] = json!(rfc3339(due)),
                _ => return bad("nextDueAt is a time after at"),
            }
        }
        for (k, max) in [("part", 200), ("serial", 200), ("note", 2000)] {
            if let Some(v) = body.get(k) {
                match v.as_str().filter(|s| s.len() <= max) {
                    Some(s) => record[k] = json!(s),
                    None => return bad(&format!("{k} is text, at most {max} characters")),
                }
            }
        }
        Ok(record)
    }

    /// Checks a service record before anyone is asked to approve it.
    pub(crate) fn service_gate(&self, id: &str, body: &Value) -> Result<(), Step> {
        if !self.module_on("inventory") {
            return Err(fail(501, "not-implemented", "Not offered by this system"));
        }
        self.service_check(id, body).map(|_| ())
    }

    /// `POST /heart/v1/components/{id}/service` (13.2 rule 14).
    pub(crate) fn service_op(&mut self, id: &str, body: &Value, req: &Request) -> Step {
        if let Err(step) = self.service_gate(id, body) {
            return step;
        }
        let mut record = match self.service_check(id, body) {
            Ok(r) => r,
            Err(step) => return step,
        };
        record["by"] = json!(req.caller.principal);
        let kind = text(&record, "kind");
        let entry = self.st.service.entry(id.to_string()).or_insert_with(|| json!({}));
        let mut list: Vec<Value> = entry["service"].as_array().cloned().unwrap_or_default();
        list.insert(0, record.clone());
        list.truncate(SERVICE_KEPT);
        entry["service"] = json!(list);
        let (at_key, due_key) =
            if kind == "calibrated" { ("calibratedAt", "calibrationDueAt") } else { ("servicedAt", "serviceDueAt") };
        entry[at_key] = record["at"].clone();
        match record.get("nextDueAt") {
            Some(d) => entry[due_key] = d.clone(),
            None => {
                if let Some(m) = entry.as_object_mut() {
                    m.remove(due_key);
                }
            }
        }
        if kind == "calibrated" {
            entry["calibratedBy"] = json!(req.caller.principal);
        }
        self.dirty = true;
        if kind == "calibrated" && !self.calibration_overdue(id) {
            self.resolve_overdue(id);
        }
        self.record("component.serviced", "component", "info", Some(id), &format!("Service recorded: {kind}"));
        let all = self.module("inventory")["components"].as_array().cloned().unwrap_or_default();
        let Some(c) = all.into_iter().find(|c| c["id"] == id) else {
            return fail(404, "not-found", "No such component");
        };
        let m = self.component_message(&c);
        self.reply(&m, req.caller.clearance)
    }

    fn calibration_due(&self, id: &str) -> Option<u64> {
        let kept = self.st.service.get(id).filter(|s| s.get("calibratedAt").is_some());
        let due = match kept {
            Some(s) => s["calibrationDueAt"].as_str(),
            None => self.module("inventory")["components"]
                .as_array()
                .and_then(|c| c.iter().find(|x| x["id"] == id))
                .and_then(|c| c["calibrationDueAt"].as_str()),
        };
        due.and_then(parse_rfc3339)
    }

    fn calibration_overdue(&self, id: &str) -> bool {
        self.calibration_due(id).is_some_and(|d| d <= self.now)
    }

    fn resolve_overdue(&mut self, id: &str) {
        let ids: Vec<String> = self
            .st
            .arrhythmias
            .iter()
            .filter(|(_, a)| {
                a["code"] == "sensors.calibration-overdue" && a["component"] == id && a["status"] != "resolved"
            })
            .map(|(k, _)| k.clone())
            .collect();
        for a in ids {
            self.resolve_alert(&a);
        }
    }

    /// Ends mutes on time, and raises `sensors.calibration-overdue` for a
    /// part past its date.
    pub(crate) fn tick_upkeep(&mut self) {
        let now = self.now;
        let ended: Vec<String> = self
            .st
            .mutes
            .iter()
            .filter(|(_, m)| m["_untilMs"].as_u64().is_none_or(|u| u <= now))
            .map(|(k, _)| k.clone())
            .collect();
        if !ended.is_empty() {
            for id in ended {
                self.st.mutes.remove(&id);
                self.record("tending.mute.ended", "tending", "info", None, "A mute ended");
            }
            self.dirty = true;
        }
        if !self.module_on("inventory") {
            return;
        }
        let ids: Vec<String> =
            self.module("inventory")["components"].as_array().into_iter().flatten().map(|c| text(c, "id")).collect();
        for id in ids {
            if self.calibration_overdue(&id) {
                let open = self.st.arrhythmias.values().any(|a| {
                    a["code"] == "sensors.calibration-overdue"
                        && a["component"] == id.as_str()
                        && a["status"] != "resolved"
                });
                if !open {
                    self.raise("sensors.calibration-overdue", "warning", Some(&id), Some("Calibration is overdue"));
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mutes_match_by_prefix_component_and_name_for_critical() {
        let m = json!({"codes": ["sensors"], "components": ["level"]});
        assert!(mute_matches(&m, "sensors.no-reading", Some("level"), "warning"));
        assert!(!mute_matches(&m, "sensorsx.no-reading", Some("level"), "warning"));
        assert!(!mute_matches(&m, "sensors.no-reading", Some("pump"), "warning"));
        assert!(
            !mute_matches(&m, "sensors.no-reading", Some("level"), "critical"),
            "a prefix never mutes a critical alert"
        );
        let named = json!({"codes": ["system.main-function-lost"]});
        assert!(mute_matches(&named, "system.main-function-lost", None, "critical"));
        let parts = json!({"components": ["level"]});
        assert!(mute_matches(&parts, "storage.full", Some("level"), "error"));
        assert!(!mute_matches(&parts, "storage.full", Some("level"), "critical"));
        assert!(!mute_matches(&json!({}), "storage.full", None, "info"));
    }

    #[test]
    fn policy_widening_is_seen() {
        let ch = vec!["stable".to_string(), "beta".to_string()];
        let p = |auto: &str, window: Option<&str>, tz: &str, channel: &str| {
            let mut v = json!({"auto": auto, "timezone": tz, "channel": channel});
            if let Some(w) = window {
                v["window"] = json!(w);
            }
            v
        };
        let base = p("download", Some("02:00-05:00"), "UTC", "stable");
        assert!(!policy_widens(&base, &base, &ch));
        assert!(policy_widens(&base, &p("install", Some("02:00-05:00"), "UTC", "stable"), &ch));
        assert!(!policy_widens(&base, &p("none", Some("03:00-04:00"), "UTC", "stable"), &ch));
        assert!(policy_widens(&base, &p("download", Some("01:00-05:00"), "UTC", "stable"), &ch));
        assert!(policy_widens(&base, &p("download", None, "UTC", "stable"), &ch), "no window is any time");
        assert!(
            policy_widens(&base, &p("download", Some("02:00-05:00"), "+01:00", "stable"), &ch),
            "a new zone moves the window"
        );
        assert!(
            !policy_widens(&base, &p("download", Some("03:00-06:00"), "+01:00", "stable"), &ch),
            "the same UTC minutes"
        );
        assert!(policy_widens(&base, &p("download", Some("02:00-05:00"), "UTC", "beta"), &ch));
        assert!(!policy_widens(&p("none", None, "UTC", "beta"), &p("none", None, "UTC", "stable"), &ch));
        assert!(window_minutes(Some("23:00-01:00"), "UTC").is_some_and(|w| w.iter().filter(|m| **m).count() == 120));
        assert!(window_minutes(Some("02:00-02:00"), "UTC").is_none());
        assert!(window_minutes(Some("2:00-03:00"), "UTC").is_none());
        assert!(
            zone_minutes("-08:00") == Some(-480)
                && zone_minutes("Europe/Berlin").is_none()
                && zone_minutes("+15:00").is_none()
        );
    }
}
