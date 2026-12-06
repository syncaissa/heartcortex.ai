//! The modules `software`, `artifacts` and `schedules` (API Standard 13.1,
//! 13.2 rules 4, 16 and 17, and the deferred actions of 6.3). The Core keeps
//! the records and makes every decision: it verifies update signatures and
//! digests, checks stored bytes, and passes each scheduled run through the
//! gate as its author. The host only moves bytes and runs programs
//! ([`Effect::UpdateCheck`], [`Effect::UpdateDownload`],
//! [`Effect::UpdateInstall`], [`Effect::Rollback`] and the artifact effects).
//!
//! Settings, all optional, in [`Config::modules`](crate::Config):
//!
//! - `software`: `{"packages": [{"name", "version", "kind"}], "channel",
//!   "bootSlot", "keys": [base64url Ed25519 public key], "sbom": {..},
//!   "rollback": bool, "updates": 20, "maxUpdateBytes": 268435456}`.
//! - `artifacts`: `{"maxCount": 100, "maxTotalBytes": 67108864,
//!   "maxFileBytes": 8388608}`.
//! - `schedules`: `{"max": 50, "minIntervalSec": 60, "runs": 10,
//!   "graceSec": 300}`.
//!
//! Every store is bounded, with the defaults above and hard ceilings.
use crate::api::{done, fail, finish, is_uuid, json_reply, native_problem, without_proof, Gate};
use crate::core_impl::{strip_internal, text, Cont, Core, Request, Step};
use crate::gate::{Decision, Risk};
use crate::modules::{page, setting_of};
use crate::time::{civil_from_days, parse_rfc3339, rfc3339};
use crate::vocab::{Kind, Level};
use crate::{Caller, Effect};
use alloc::{
    format,
    string::{String, ToString},
    vec::Vec,
};
use serde_json::{json, Map, Value};
use sha2::{Digest, Sha256};

const CLOUDEVENT: &str = "application/cloudevents+json";
/// Update records kept, by default and at most.
pub const UPDATES_KEPT: (u64, u64) = (20, 1000);
/// Largest update payload in bytes, by default and at most.
pub const MAX_UPDATE_BYTES: (u64, u64) = (268_435_456, 17_179_869_184);
/// Artifacts kept, by default and at most.
pub const ARTIFACT_COUNT: (u64, u64) = (100, 10_000);
/// Bytes of all artifacts together, by default and at most.
pub const ARTIFACT_TOTAL_BYTES: (u64, u64) = (67_108_864, 4_294_967_296);
/// Largest single artifact in bytes, by default and at most.
pub const ARTIFACT_FILE_BYTES: (u64, u64) = (8_388_608, 268_435_456);
/// Schedules kept, by default and at most.
pub const SCHEDULES: (u64, u64) = (50, 1000);
/// Runs kept per schedule, by default and at most.
pub const SCHEDULE_RUNS: (u64, u64) = (10, 100);
/// Shortest time between two runs of one schedule, in seconds, by default and at most.
pub const MIN_INTERVAL_SEC: (u64, u64) = (60, 604_800);
/// How late a run may start, in seconds, before it is recorded as missed.
pub const GRACE_SEC: (u64, u64) = (300, 86_400);
/// Largest body a schedule may hold, in bytes.
const MAX_SCHEDULED_BODY: usize = 16_384;
/// Updates one check may list.
const MAX_LISTED: usize = 100;
/// Operations a schedule can never hold: they need a person at the time, or
/// would let a schedule make schedules.
const UNSCHEDULABLE: [&str; 6] =
    ["postSchedules", "decideAction", "postPresenceMethods", "postTendingProposals", "serve", "postBrainSignal"];
const ARTIFACT_KINDS: [&str; 8] =
    ["firmware", "log-bundle", "recording", "export", "model", "config", "report", "other"];
const PACKAGE_KINDS: [&str; 5] = ["firmware", "os", "application", "model", "library"];

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

fn is_hex64(s: &str) -> bool {
    s.len() == 64 && s.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

fn higher(a: Risk, b: Risk) -> Risk {
    if a.rank() >= b.rank() {
        a
    } else {
        b
    }
}

pub(crate) fn only_keys(body: &Value, allowed: &[&str]) -> bool {
    body.as_object().is_some_and(|m| m.keys().all(|k| allowed.contains(&k.as_str())))
}

/// A relative file name inside an update source: no scheme, no absolute
/// path, no `..`.
fn safe_payload(p: &str) -> bool {
    !p.is_empty()
        && p.len() <= 255
        && !p.starts_with('/')
        && p.split('/').all(|s| !s.is_empty() && s != "." && s != "..")
        && p.bytes().all(|b| b.is_ascii_alphanumeric() || b"._-/+".contains(&b))
}

fn media_type_ok(s: &str) -> bool {
    let token = |t: &str| !t.is_empty() && t.bytes().all(|b| b.is_ascii_alphanumeric() || b"!#$&^_.+-".contains(&b));
    s.len() <= 255 && s.split_once('/').is_some_and(|(a, b)| token(a) && token(b))
}

// ---- cron ------------------------------------------------------------------

/// A five-field cron expression, in UTC.
#[derive(Clone, Debug)]
pub(crate) struct Cron {
    minute: u64,
    hour: u64,
    dom: u64,
    month: u64,
    dow: u64,
    dom_any: bool,
    dow_any: bool,
}

const MONTHS: [&str; 12] = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
const DAYS: [&str; 7] = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"];

fn cron_field(s: &str, lo: u32, hi: u32, names: &[&str], first: u32) -> Option<u64> {
    let value = |x: &str| -> Option<u32> {
        if let Ok(n) = x.parse::<u32>() {
            return Some(n);
        }
        let lower = x.to_ascii_lowercase();
        names.iter().position(|n| *n == lower).map(|i| i as u32 + first)
    };
    let mut mask = 0u64;
    for part in s.split(',') {
        let (range, step) = match part.split_once('/') {
            Some((r, st)) => (r, st.parse::<u32>().ok().filter(|n| *n >= 1)?),
            None => (part, 1),
        };
        let (a, b) = if range == "*" {
            (lo, hi)
        } else if let Some((x, y)) = range.split_once('-') {
            (value(x)?, value(y)?)
        } else {
            let v = value(range)?;
            (v, if part.contains('/') { hi } else { v })
        };
        if a > b || a < lo || b > hi {
            return None;
        }
        let mut v = a;
        while v <= b {
            mask |= 1u64 << v;
            v += step;
        }
    }
    Some(mask)
}

impl Cron {
    /// Reads `minute hour day-of-month month day-of-week`.
    pub(crate) fn parse(s: &str) -> Option<Cron> {
        let f: Vec<&str> = s.split_whitespace().collect();
        if f.len() != 5 || s.len() > 200 {
            return None;
        }
        let mut dow = cron_field(f[4], 0, 7, &DAYS, 0)?;
        if dow & (1 << 7) != 0 {
            dow = (dow & !(1 << 7)) | 1;
        }
        Some(Cron {
            minute: cron_field(f[0], 0, 59, &[], 0)?,
            hour: cron_field(f[1], 0, 23, &[], 0)?,
            dom: cron_field(f[2], 1, 31, &[], 0)?,
            month: cron_field(f[3], 1, 12, &MONTHS, 1)?,
            dow,
            dom_any: f[2].starts_with('*'),
            dow_any: f[4].starts_with('*'),
        })
    }

    fn day_matches(&self, day: i64) -> bool {
        let (_, m, d) = civil_from_days(day);
        let weekday = (day + 4).rem_euclid(7) as u32; // 1970-01-01 was a Thursday.
        if self.month & (1 << m) == 0 {
            return false;
        }
        let by_dom = self.dom & (1 << d) != 0;
        let by_dow = self.dow & (1 << weekday) != 0;
        // As in cron: with both fields restricted, either one matches.
        match (self.dom_any, self.dow_any) {
            (true, true) => true,
            (true, false) => by_dow,
            (false, true) => by_dom,
            (false, false) => by_dom || by_dow,
        }
    }

    /// The first time it fires strictly after `ms`, within five years.
    pub(crate) fn next_after(&self, ms: u64) -> Option<u64> {
        let first = ms / 60_000 + 1;
        let first_day = (first / 1440) as i64;
        for day in first_day..first_day + 1830 {
            if !self.day_matches(day) {
                continue;
            }
            let base = day as u64 * 1440;
            for h in 0..24u64 {
                if self.hour & (1 << h) == 0 || base + h * 60 + 59 < first {
                    continue;
                }
                for mi in 0..60u64 {
                    let at = base + h * 60 + mi;
                    if self.minute & (1 << mi) != 0 && at >= first {
                        return Some(at * 60_000);
                    }
                }
            }
        }
        None
    }

    /// The shortest gap between runs, in ms, over its next 500 runs.
    pub(crate) fn min_gap(&self, from: u64) -> Option<u64> {
        let mut t = self.next_after(from)?;
        let mut gap = u64::MAX;
        for _ in 0..500 {
            let Some(n) = self.next_after(t) else { break };
            gap = gap.min(n - t);
            t = n;
        }
        Some(gap)
    }
}

impl Core {
    // ---- start -------------------------------------------------------------

    /// Checks the settings of the three modules.
    pub(crate) fn manage_start(&mut self) -> Result<(), String> {
        let sw = self.module("software").clone();
        let mut names = Vec::new();
        for p in sw["packages"].as_array().into_iter().flatten() {
            let name =
                p["name"].as_str().filter(|n| !n.is_empty() && n.len() <= 128).ok_or("a package needs a name")?;
            if names.contains(&name.to_string()) {
                return Err(format!("package {name} is declared twice"));
            }
            names.push(name.to_string());
            if !p["version"].as_str().is_some_and(|v| !v.is_empty() && v.len() <= 64) {
                return Err(format!("package {name} needs a version"));
            }
            if p.get("kind").is_some() && !p["kind"].as_str().is_some_and(|k| PACKAGE_KINDS.contains(&k)) {
                return Err(format!("package {name}: kind must be one of {PACKAGE_KINDS:?}"));
            }
        }
        for k in sw["keys"].as_array().into_iter().flatten() {
            if k.as_str().and_then(crate::brain::unb64url_public).is_none_or(|b| b.len() != 32) {
                return Err("software keys are base64url Ed25519 public keys of 32 bytes".to_string());
            }
        }
        if let Some(sbom) = sw.get("sbom").filter(|s| !s.is_null()) {
            let spdx = sbom["spdxVersion"].is_string();
            let cyclone = sbom["bomFormat"] == "CycloneDX";
            if !spdx && !cyclone {
                return Err("the SBOM must be SPDX JSON (spdxVersion) or CycloneDX JSON (bomFormat)".to_string());
            }
        }
        self.software_seed();
        Ok(())
    }

    /// After saved state is loaded: installed versions stay as updates left
    /// them, unless the configuration names a new version for a package.
    pub(crate) fn manage_restored(&mut self) {
        self.software_seed();
        let cap = setting_of(self.module("software"), "updates", UPDATES_KEPT) as usize;
        while self.st.updates.len() > cap {
            self.st.updates.pop_front();
        }
        self.live.updating = false;
        // A schedule's next run is worked out again from its own times.
        let now = self.now;
        let ids: Vec<String> = self.st.schedules.keys().cloned().collect();
        for id in ids {
            if let Some(s) = self.st.schedules.get(&id).cloned() {
                if s["_nextMs"].is_u64() {
                    continue;
                }
                if let Some(next) = Cron::parse(s["cron"].as_str().unwrap_or("")).and_then(|c| c.next_after(now)) {
                    if let Some(x) = self.st.schedules.get_mut(&id) {
                        x["_nextMs"] = json!(next);
                        x["nextRunAt"] = json!(rfc3339(next));
                    }
                }
            }
        }
    }

    fn software_seed(&mut self) {
        let packages: Vec<Value> = self.module("software")["packages"].as_array().cloned().unwrap_or_default();
        if !self.st.software.is_object() {
            self.st.software = json!({"installed": {}, "configured": {}});
        }
        for p in packages {
            let (name, version) = (text(&p, "name"), text(&p, "version"));
            let configured = self.st.software["configured"][&name].as_str().map(ToString::to_string);
            if configured.as_deref() != Some(version.as_str()) {
                self.st.software["installed"][&name] = json!(version);
                self.st.software["configured"][&name] = json!(version);
                if self.st.software["previous"]["package"] == name.as_str() {
                    self.st.software["previous"] = Value::Null;
                }
                self.dirty = true;
            }
        }
    }

    // ---- gate --------------------------------------------------------------

    /// Checks a request of these modules before anyone is asked to approve
    /// it. `Ok(Some((risk, physical)))` sets the risk of a schedule.
    pub(crate) fn manage_gate(
        &mut self,
        id: &str,
        params: &[(String, String)],
        body: &Value,
        req: &Request,
    ) -> Result<Option<(Risk, bool)>, Step> {
        let p = |n: &str| params.iter().find(|(k, _)| k == n).map_or("", |(_, v)| v.as_str());
        match id {
            "postSoftwareUpdates"
            | "postSoftwareRollback"
            | "postArtifacts"
            | "deleteArtifactsId"
            | "postSchedules"
            | "deleteSchedulesId" => {
                let module = match id {
                    "postSoftwareUpdates" | "postSoftwareRollback" => "software",
                    "postArtifacts" | "deleteArtifactsId" => "artifacts",
                    _ => "schedules",
                };
                if !self.module_on(module) {
                    return Err(fail(501, "not-implemented", "Not offered by this system"));
                }
            }
            _ => return Ok(None),
        }
        match id {
            "postSoftwareUpdates" => self.update_refusal(body).map(|_| None),
            "postSoftwareRollback" => self.rollback_refusal(body).map(|_| None),
            "postArtifacts" => self.artifact_refusal(body, req.caller.clearance).map(|_| None),
            "deleteArtifactsId" => {
                if self.visible_artifact(p("id"), req.caller.clearance).is_none() {
                    return Err(fail(404, "not-found", "No such artifact"));
                }
                Ok(None)
            }
            "postSchedules" => self.schedule_check(body, &req.caller).map(|(_, risk, physical)| Some((risk, physical))),
            _ => {
                if self.schedule_view_data(p("id")).is_none() {
                    return Err(fail(404, "not-found", "No such schedule"));
                }
                Ok(None)
            }
        }
    }

    // ---- software ----------------------------------------------------------

    fn installed(&self, package: &str) -> Option<String> {
        self.st.software["installed"][package].as_str().map(ToString::to_string)
    }

    fn package_names(&self) -> Vec<String> {
        self.module("software")["packages"].as_array().into_iter().flatten().map(|p| text(p, "name")).collect()
    }

    pub(crate) fn software_data(&self) -> Value {
        let sw = self.module("software");
        let packages: Vec<Value> = sw["packages"]
            .as_array()
            .into_iter()
            .flatten()
            .map(|p| {
                let name = text(p, "name");
                let mut out =
                    json!({"name": name, "version": self.installed(&name).unwrap_or_else(|| text(p, "version"))});
                if let Some(k) = p["kind"].as_str() {
                    out["kind"] = json!(k);
                }
                out
            })
            .collect();
        let mut data = json!({"packages": packages});
        for (key, field) in [("channel", "channel"), ("bootSlot", "bootSlot")] {
            if let Some(v) = sw[key].as_str() {
                data[field] = json!(v);
            }
        }
        if let Some(at) = self.st.software["lastUpdate"].as_str() {
            data["lastUpdate"] = json!(at);
        }
        data
    }

    /// One update the source offered, checked: `signed` is true only if a
    /// trusted key signed its manifest. `None` if the entry is malformed or
    /// for another channel.
    fn offered_update(&self, entry: &Value) -> Option<Value> {
        let manifest = entry.get("manifest")?.clone();
        let names = self.package_names();
        let package = match manifest["name"].as_str() {
            Some(n) => n.to_string(),
            None if names.len() == 1 => names[0].clone(),
            None => return None,
        };
        if !names.contains(&package) {
            return None;
        }
        let version = manifest["version"].as_str().filter(|v| !v.is_empty() && v.len() <= 64)?;
        let sha = manifest["sha256"].as_str().filter(|s| is_hex64(s))?;
        let max = setting_of(self.module("software"), "maxUpdateBytes", MAX_UPDATE_BYTES);
        let size = manifest["sizeBytes"].as_u64().filter(|n| *n <= max)?;
        if !manifest["payload"].as_str().is_some_and(safe_payload) {
            return None;
        }
        let channel = self.policy_channel();
        if let (Some(want), Some(have)) = (channel.as_deref(), manifest["channel"].as_str()) {
            if want != have {
                return None;
            }
        }
        let canon = crate::jcs::to_string(&manifest);
        let signed = entry["signature"].as_str().is_some_and(|sig| {
            self.module("software")["keys"]
                .as_array()
                .into_iter()
                .flatten()
                .filter_map(Value::as_str)
                .any(|k| crate::brain::verify(k, canon.as_bytes(), sig))
        });
        let mut shown =
            json!({"package": package, "version": version, "sizeBytes": size, "sha256": sha, "signed": signed});
        if let Some(k) = manifest["kind"].as_str().filter(|k| PACKAGE_KINDS.contains(k)) {
            shown["kind"] = json!(k);
        }
        if let Some(n) = manifest["notes"].as_str() {
            shown["notes"] = json!(n.chars().take(2000).collect::<String>());
        }
        if let Some(s) = manifest["security"].as_bool() {
            shown["security"] = json!(s);
        }
        let mut manifest = manifest;
        manifest["name"] = json!(package);
        Some(json!({"shown": shown, "manifest": manifest}))
    }

    fn take_offers(&mut self, result: &Value) -> Vec<Value> {
        let list: Vec<Value> = result["updates"].as_array().cloned().unwrap_or_default();
        let offers: Vec<Value> = list.iter().take(MAX_LISTED).filter_map(|e| self.offered_update(e)).collect();
        self.live.available.clone_from(&offers);
        offers
    }

    fn updates_message(&mut self, offers: &[Value]) -> Value {
        let mut data = self.software_data();
        data["available"] = Value::Array(offers.iter().map(|o| o["shown"].clone()).collect());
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

    /// The package a request names, or the one package there is, or the
    /// package of the version offered at the last check.
    fn update_package(&self, body: &Value) -> Option<String> {
        if let Some(p) = body["package"].as_str() {
            return Some(p.to_string());
        }
        let names = self.package_names();
        if names.len() == 1 {
            return Some(names[0].clone());
        }
        let version = body["version"].as_str()?;
        self.live.available.iter().find(|o| o["shown"]["version"] == version).map(|o| text(&o["shown"], "package"))
    }

    /// Refuses an update request that could never run.
    fn update_refusal(&self, body: &Value) -> Result<(), Step> {
        if !only_keys(body, &["version", "package", "sha256", "reason"]) {
            return Err(fail(400, "invalid-request", "The body is {version, package, sha256, reason}"));
        }
        if !body["version"].as_str().is_some_and(|v| !v.is_empty() && v.len() <= 64) {
            return Err(fail(400, "invalid-request", "version is required"));
        }
        if body.get("package").is_some()
            && !body["package"].as_str().is_some_and(|p| self.package_names().iter().any(|n| n == p))
        {
            return Err(fail(404, "not-found", "No such package"));
        }
        if body.get("sha256").is_some() && !body["sha256"].as_str().is_some_and(is_hex64) {
            return Err(fail(400, "invalid-request", "sha256 must be 64 lower-case hex digits"));
        }
        if body.get("reason").is_some() && !body["reason"].as_str().is_some_and(|r| r.len() <= 500) {
            return Err(fail(400, "invalid-request", "reason is text, at most 500 bytes"));
        }
        if self.live.updating {
            return Err(fail(409, "conflict", "An update is already running"));
        }
        if let Some(pkg) = self.update_package(body) {
            if self.installed(&pkg).as_deref() == body["version"].as_str() {
                return Err(fail(409, "conflict", "That version is already installed"));
            }
        }
        // An offer seen at the last check that is not signed is refused at once.
        if let Some(o) = self.live.available.iter().find(|o| o["shown"]["version"] == body["version"]) {
            if o["shown"]["signed"] != true {
                return Err(fail(403, "signature-invalid", "This update is not signed by a key the system trusts"));
            }
        }
        Ok(())
    }

    fn rollback_refusal(&self, body: &Value) -> Result<(), Step> {
        if !body.is_object() || !only_keys(body, &["reason"]) {
            return Err(fail(400, "invalid-request", "The body is {reason}, which is optional"));
        }
        if self.module("software")["rollback"] != true {
            return Err(fail(501, "not-implemented", "This system cannot return to an earlier version"));
        }
        if self.live.updating {
            return Err(fail(409, "conflict", "An update is running"));
        }
        if !self.st.software["previous"]["version"].is_string() {
            return Err(fail(409, "conflict", "No earlier version is kept"));
        }
        Ok(())
    }

    fn push_update(&mut self, data: Value) -> Result<(), Step> {
        let cap = setting_of(self.module("software"), "updates", UPDATES_KEPT) as usize;
        while self.st.updates.len() >= cap {
            let ended = |u: &Value| {
                !matches!(
                    u["status"].as_str(),
                    Some("queued" | "downloading" | "verifying" | "installing" | "cancelling")
                )
            };
            match self.st.updates.iter().position(ended) {
                Some(at) => {
                    self.st.updates.remove(at);
                }
                None => return Err(fail(409, "conflict", "Too many updates are running")),
            }
        }
        self.st.updates.push_back(data);
        self.dirty = true;
        Ok(())
    }

    fn update_mut(&mut self, id: &str) -> Option<&mut Value> {
        self.st.updates.iter_mut().find(|u| u["id"] == id)
    }

    fn set_update(&mut self, id: &str, fields: Value) {
        if let (Some(u), Some(m)) = (self.update_mut(id), fields.as_object()) {
            for (k, v) in m {
                u[k] = v.clone();
            }
        }
        self.dirty = true;
    }

    fn update_data(&self, id: &str) -> Value {
        let mut d = self.st.updates.iter().find(|u| u["id"] == id).cloned().unwrap_or(Value::Null);
        strip_internal(&mut d);
        d
    }

    /// Ends an update: its record, its Action, and the busy flag.
    fn end_update(&mut self, id: &str, action: Option<&str>, status: &str, error: Option<&str>) {
        let mut fields = json!({"status": status, "cancellable": false, "finishedAt": rfc3339(self.now)});
        if let Some(e) = error {
            fields["error"] = json!(e.chars().take(500).collect::<String>());
        }
        if matches!(status, "succeeded" | "awaiting-reboot") {
            fields["progress"] = json!(1.0);
        }
        self.set_update(id, fields);
        self.live.updating = false;
        if let Some(a) = action {
            let data = self.update_data(id);
            if let Some(x) = self.st.actions.get_mut(a) {
                x["result"] = data;
                x["cancellable"] = json!(false);
                if let Some(p) = x.get("progress").cloned().or_else(|| Some(json!(0))) {
                    x["progress"] = p;
                }
            }
            let end = match status {
                "succeeded" | "awaiting-reboot" => "succeeded",
                "cancelled" => "cancelled",
                _ => "failed",
            };
            self.set_action(a, end, if end == "failed" { error } else { None });
        }
    }

    fn start_update(&mut self, body: &Value, req: &Request) -> Step {
        if let Err(step) = self.update_refusal(body) {
            return step;
        }
        let action = match self.current_action.clone() {
            Some(a) => a,
            None => {
                let a = self.new_action(
                    "postSoftwareUpdates",
                    "destructive",
                    json!({"kind": req.caller.kind.as_str(), "id": req.caller.principal}),
                    body.clone(),
                );
                self.as_op(&a, "POST /heart/v1/software/updates");
                a
            }
        };
        let id = self.uuid();
        let mut data = json!({"id": id, "kind": "update", "status": "queued", "progress": 0.0,
            "targetVersion": body["version"], "signatureVerified": false, "cancellable": true,
            "actionId": action, "startedAt": rfc3339(self.now)});
        if let Some(p) = self.update_package(body) {
            data["package"] = json!(p);
        }
        if let Some(s) = body["sha256"].as_str() {
            data["_sha256"] = json!(s);
        }
        if let Err(step) = self.push_update(data) {
            self.set_action(&action, "failed", Some("Too many updates are running"));
            return step;
        }
        if let Some(a) = self.st.actions.get_mut(&action) {
            a["cancellable"] = json!(true);
            a["progress"] = json!(0.0);
        }
        self.set_action(&action, "running", None);
        self.live.updating = true;
        let version = text(body, "version");
        self.record("system.update.started", "system", "warning", None, &format!("Update to {version} started"));
        let token = self.token(Cont::UpdateStart { update: id, action, clearance: req.caller.clearance });
        Step::Effect { token, effect: Effect::UpdateCheck }
    }

    fn as_op(&mut self, action: &str, operation: &str) {
        if let Some(a) = self.st.actions.get_mut(action) {
            if let Some(m) = a.as_object_mut() {
                m.remove("capability");
            }
            a["operation"] = json!(operation);
        }
    }

    fn update_refused(&mut self, id: &str, action: &str, why: &str) -> Step {
        self.record("security.update.refused", "security", "warning", None, why);
        self.end_update(id, Some(action), "failed", Some(why));
        fail(403, "signature-invalid", why)
    }

    pub(crate) fn finish_update_start(
        &mut self,
        id: &str,
        action: &str,
        result: Result<Value, String>,
        clearance: Level,
    ) -> Step {
        if self.cancel_requested(action) {
            self.end_update(id, Some(action), "cancelled", None);
            return self.reply_action_at(action, clearance, 0);
        }
        let list = match result {
            Ok(v) => v,
            Err(e) => {
                self.end_update(id, Some(action), "failed", Some(&e));
                return native_problem(&e);
            }
        };
        let offers = self.take_offers(&list);
        let rec = self.st.updates.iter().find(|u| u["id"] == id).cloned().unwrap_or(Value::Null);
        let version = text(&rec, "targetVersion");
        let package = rec["package"].as_str().map(ToString::to_string);
        let Some(offer) = offers
            .iter()
            .find(|o| {
                o["shown"]["version"] == version.as_str()
                    && package.as_ref().is_none_or(|p| o["shown"]["package"] == p.as_str())
            })
            .cloned()
        else {
            self.end_update(id, Some(action), "failed", Some("That version is not offered"));
            return fail(404, "not-found", "That version is not offered");
        };
        let package = text(&offer["shown"], "package");
        if self.installed(&package).as_deref() == Some(version.as_str()) {
            self.end_update(id, Some(action), "failed", Some("That version is already installed"));
            return fail(409, "conflict", "That version is already installed");
        }
        if offer["shown"]["signed"] != true {
            return self.update_refused(id, action, "The update's manifest is not signed by a key this system trusts");
        }
        let manifest = offer["manifest"].clone();
        if rec["_sha256"].as_str().is_some_and(|s| manifest["sha256"] != s) {
            self.end_update(id, Some(action), "failed", Some("The manifest's sha256 is not the one asked for"));
            return fail(409, "conflict", "The manifest's sha256 is not the one asked for");
        }
        let from = self.installed(&package).unwrap_or_default();
        self.set_update(
            id,
            json!({"status": "downloading", "progress": 0.1, "signatureVerified": true,
            "package": package, "fromVersion": from}),
        );
        if let Some(a) = self.st.actions.get_mut(action) {
            a["progress"] = json!(0.1);
        }
        let token = self.token(Cont::UpdateDownload {
            update: id.to_string(),
            action: action.to_string(),
            manifest: manifest.clone(),
            clearance,
        });
        Step::Effect {
            token,
            effect: Effect::UpdateDownload { update: id.to_string(), action: action.to_string(), manifest },
        }
    }

    pub(crate) fn finish_update_download(
        &mut self,
        id: &str,
        action: &str,
        manifest: Value,
        result: Result<Value, String>,
        clearance: Level,
    ) -> Step {
        let got = match result {
            Ok(v) => v,
            Err(e) => {
                self.end_update(id, Some(action), "failed", Some(&e));
                return self.reply_action_at(action, clearance, 0);
            }
        };
        if got["cancelled"] == true || self.cancel_requested(action) {
            self.end_update(id, Some(action), "cancelled", None);
            self.record("system.update.cancelled", "system", "info", None, "An update was cancelled before installing");
            return self.reply_action_at(action, clearance, 0);
        }
        self.set_update(id, json!({"status": "verifying", "progress": 0.4}));
        if got["sha256"] != manifest["sha256"] || got["sizeBytes"] != manifest["sizeBytes"] {
            return self.update_refused(id, action, "The downloaded payload does not match its signed manifest");
        }
        self.set_update(id, json!({"status": "installing", "progress": 0.5, "cancellable": false}));
        if let Some(a) = self.st.actions.get_mut(action) {
            a["cancellable"] = json!(false);
            a["progress"] = json!(0.5);
        }
        let version = text(&manifest, "version");
        self.record("system.update.installing", "system", "warning", None, &format!("Installing {version}"));
        let token = self.token(Cont::UpdateInstall {
            update: id.to_string(),
            action: action.to_string(),
            manifest: manifest.clone(),
            clearance,
        });
        Step::Effect {
            token,
            effect: Effect::UpdateInstall { update: id.to_string(), action: action.to_string(), manifest },
        }
    }

    pub(crate) fn finish_update_install(
        &mut self,
        id: &str,
        action: &str,
        manifest: &Value,
        result: Result<Value, String>,
        clearance: Level,
    ) -> Step {
        let (package, version) = (text(manifest, "name"), text(manifest, "version"));
        match result {
            Ok(v) if v["installed"] == true => {
                let from = self.installed(&package).unwrap_or_default();
                self.st.software["installed"][&package] = json!(version);
                self.st.software["previous"] = json!({"package": package, "version": from});
                self.st.software["lastUpdate"] = json!(rfc3339(self.now));
                // What attestation reports as running (13.2 rule 7).
                self.st.software["digests"][&package] = manifest["sha256"].clone();
                let status = if v["awaitingReboot"] == true { "awaiting-reboot" } else { "succeeded" };
                self.end_update(id, Some(action), status, None);
                self.record(
                    "system.update.installed",
                    "system",
                    "warning",
                    None,
                    &format!("{package} {version} installed"),
                );
            }
            Ok(v) => {
                let why = v["error"].as_str().unwrap_or("The install failed").to_string();
                let status = if v["rolledBack"] == true { "rolled-back" } else { "failed" };
                self.end_update(id, Some(action), status, Some(&why));
                self.record("system.update.failed", "system", "error", None, &format!("{package} {version}: {why}"));
            }
            Err(e) => {
                self.end_update(id, Some(action), "failed", Some(&e));
                self.record("system.update.failed", "system", "error", None, &format!("{package} {version}: {e}"));
            }
        }
        self.reply_action_at(action, clearance, 0)
    }

    fn start_rollback(&mut self, body: &Value, req: &Request) -> Step {
        if let Err(step) = self.rollback_refusal(body) {
            return step;
        }
        let previous = self.st.software["previous"].clone();
        let (package, version) = (text(&previous, "package"), text(&previous, "version"));
        let action = self.current_action.clone();
        let id = self.uuid();
        let mut data = json!({"id": id, "kind": "rollback", "status": "installing", "progress": 0.0,
            "package": package, "targetVersion": version, "signatureVerified": false, "cancellable": false,
            "startedAt": rfc3339(self.now)});
        if let Some(from) = self.installed(&package) {
            data["fromVersion"] = json!(from);
        }
        if let Some(a) = &action {
            data["actionId"] = json!(a);
        }
        if let Err(step) = self.push_update(data) {
            return step;
        }
        if let Some(a) = &action {
            self.set_action(a, "running", None);
        }
        self.live.updating = true;
        self.record("system.update.rollback", "system", "warning", None, &format!("Returning {package} to {version}"));
        let token = self.token(Cont::Rollback { update: id.clone(), action, clearance: req.caller.clearance });
        Step::Effect { token, effect: Effect::Rollback { update: id, package, version } }
    }

    pub(crate) fn finish_rollback(
        &mut self,
        id: &str,
        action: Option<String>,
        result: Result<Value, String>,
        clearance: Level,
    ) -> Step {
        let rec = self.st.updates.iter().find(|u| u["id"] == id).cloned().unwrap_or(Value::Null);
        let (package, version) = (text(&rec, "package"), text(&rec, "targetVersion"));
        let failed = result.as_ref().err().cloned();
        match &failed {
            None => {
                self.st.software["installed"][&package] = json!(version);
                self.st.software["previous"] = Value::Null;
                self.st.software["lastUpdate"] = json!(rfc3339(self.now));
                self.end_update(id, action.as_deref(), "succeeded", None);
                self.record(
                    "system.update.rolled-back",
                    "system",
                    "warning",
                    None,
                    &format!("{package} is back at {version}"),
                );
            }
            Some(e) => {
                self.end_update(id, action.as_deref(), "failed", Some(e));
                self.record("system.update.failed", "system", "error", None, &format!("Rollback of {package}: {e}"));
            }
        }
        match action {
            Some(a) => self.reply_action_at(&a, clearance, 0),
            None => match failed {
                Some(e) => native_problem(&e),
                None => {
                    let data = self.update_data(id);
                    let m = self.envelope("heart.update", data);
                    self.reply(&m, clearance)
                }
            },
        }
    }

    pub(crate) fn finish_update_list(&mut self, result: Result<Value, String>, clearance: Level) -> Step {
        match result {
            Ok(v) => {
                let offers = self.take_offers(&v);
                let m = self.updates_message(&offers);
                self.reply(&m, clearance)
            }
            Err(e) => native_problem(&e),
        }
    }

    // ---- artifacts ---------------------------------------------------------

    fn artifact_level(a: &Value) -> Level {
        a["privacy"].as_str().and_then(Level::parse).unwrap_or(Level::Private)
    }

    fn visible_artifact(&self, id: &str, clearance: Level) -> Option<Value> {
        self.st.artifacts.get(id).filter(|a| a["_pending"] != true && Self::artifact_level(a) <= clearance).cloned()
    }

    fn artifact_bytes(&self) -> u64 {
        self.st.artifacts.values().map(|a| a["sizeBytes"].as_u64().unwrap_or(0)).sum()
    }

    /// Checks an upload: the fields, the content against its digest, the
    /// level against the caller, and the store's bounds.
    pub(crate) fn artifact_refusal(&self, body: &Value, clearance: Level) -> Result<(Value, Vec<u8>), Step> {
        let bad = |d: &str| Err(fail(400, "invalid-request", d));
        if !only_keys(body, &["kind", "content", "privacy", "mediaType", "sha256", "expiresAt"]) {
            return bad("The body is {kind, content, privacy, mediaType, sha256, expiresAt}");
        }
        let Some(kind) = body["kind"].as_str().filter(|k| ARTIFACT_KINDS.contains(k)) else {
            return bad("kind must be one of firmware, log-bundle, recording, export, model, config, report, other");
        };
        let level = match body.get("privacy") {
            None => Level::Internal,
            Some(p) => match p.as_str().and_then(Level::parse) {
                Some(Level::NeverShare) => {
                    return bad("never-share data never leaves the system, so it is not stored here")
                }
                Some(l) => l,
                None => return bad("privacy must be public, internal or private"),
            },
        };
        if level > clearance {
            return Err(fail(403, "insufficient-clearance", "privacy is above the caller's clearance"));
        }
        let media = body["mediaType"].as_str().unwrap_or("application/octet-stream");
        if !media_type_ok(media) {
            return bad("mediaType must be a media type such as application/gzip");
        }
        let Some(content) = body["content"].as_str().and_then(crate::codec::decode) else {
            return bad("content must be the file in base64");
        };
        let max_file = setting_of(self.module("artifacts"), "maxFileBytes", ARTIFACT_FILE_BYTES);
        if content.len() as u64 > max_file {
            return Err(fail(422, "out-of-range", &format!("The file is larger than {max_file} bytes")));
        }
        let sha = hex(&Sha256::digest(&content));
        if body.get("sha256").is_some_and(|s| s.as_str() != Some(sha.as_str())) {
            return bad("sha256 does not match the content");
        }
        let expires = match body.get("expiresAt") {
            None => None,
            Some(e) => match e.as_str().and_then(parse_rfc3339) {
                Some(t) if t > self.now => Some(t),
                _ => return bad("expiresAt must be an RFC 3339 time in the future"),
            },
        };
        let a = self.module("artifacts");
        let max_count = setting_of(a, "maxCount", ARTIFACT_COUNT) as usize;
        let max_total = setting_of(a, "maxTotalBytes", ARTIFACT_TOTAL_BYTES);
        if self.st.artifacts.len() >= max_count {
            return Err(fail(409, "conflict", "The artifact store holds as many files as it may"));
        }
        if self.artifact_bytes() + content.len() as u64 > max_total {
            return Err(fail(409, "conflict", "The artifact store is full"));
        }
        let mut meta = json!({"kind": kind, "privacy": level.as_str(), "mediaType": media,
            "sizeBytes": content.len(), "sha256": sha});
        if let Some(t) = expires {
            meta["expiresAt"] = json!(rfc3339(t));
        }
        Ok((meta, content))
    }

    fn store_artifact(&mut self, body: &Value, req: &Request) -> Step {
        let (mut meta, content) = match self.artifact_refusal(body, req.caller.clearance) {
            Ok(x) => x,
            Err(step) => return step,
        };
        let id = self.uuid();
        meta["id"] = json!(id);
        meta["createdAt"] = json!(rfc3339(self.now));
        let mut pending = meta.clone();
        pending["_pending"] = json!(true);
        self.st.artifacts.insert(id.clone(), pending);
        self.dirty = true;
        let action = self.current_action.clone();
        if let Some(a) = &action {
            self.set_action(a, "running", None);
        }
        let token = self.token(Cont::ArtifactPut { meta, action, clearance: req.caller.clearance });
        Step::Effect { token, effect: Effect::ArtifactPut { id, content } }
    }

    fn artifact_message(&mut self, meta: &Value) -> Value {
        let mut data = meta.clone();
        strip_internal(&mut data);
        self.envelope("heart.artifact", data)
    }

    pub(crate) fn finish_artifact_put(
        &mut self,
        meta: Value,
        action: Option<String>,
        result: Result<Value, String>,
        clearance: Level,
    ) -> Step {
        let id = text(&meta, "id");
        if let Err(e) = result {
            self.st.artifacts.remove(&id);
            self.dirty = true;
            if let Some(a) = &action {
                self.set_action(a, "failed", Some(&e));
            }
            return native_problem(&e);
        }
        self.st.artifacts.insert(id.clone(), meta.clone());
        self.dirty = true;
        let kind = text(&meta, "kind");
        self.record("system.artifact.stored", "system", "info", None, &format!("A {kind} file was stored"));
        let m = self.artifact_message(&meta);
        match action {
            Some(a) => {
                let view = self.view(&m, Level::Private);
                if let Some(x) = self.st.actions.get_mut(&a) {
                    x["result"] = view["data"].clone();
                }
                self.set_action(&a, "succeeded", None);
                self.reply_action_at(&a, clearance, 0)
            }
            None => {
                let view = self.view(&m, clearance);
                let mut r = finish(201, CLOUDEVENT, view.to_string().into_bytes());
                r.headers.push(("Location".to_string(), format!("/heart/v1/artifacts/{id}")));
                done(r)
            }
        }
    }

    pub(crate) fn finish_artifact_get(&mut self, id: &str, result: Result<Value, String>) -> Step {
        let Some(meta) = self.st.artifacts.get(id).cloned() else {
            return fail(404, "not-found", "No such artifact");
        };
        let bytes = match result {
            Ok(v) => match v["content"].as_str().and_then(crate::codec::decode) {
                Some(b) => b,
                None => return fail(500, "internal-error", "The host answered without the content"),
            },
            Err(e) => return native_problem(&e),
        };
        let sha = hex(&Sha256::digest(&bytes));
        if meta["sha256"] != sha.as_str() {
            self.raise("system.storage-corrupt", "error", None, Some("A stored file no longer matches its digest"));
            return fail(500, "internal-error", "The stored file does not match its digest");
        }
        let media = meta["mediaType"].as_str().unwrap_or("application/octet-stream");
        let mut r = finish(200, media, bytes);
        r.headers.push(("ETag".to_string(), format!("\"{sha}\"")));
        r.headers.push(("Accept-Ranges".to_string(), "bytes".to_string()));
        r.headers.push(("Cache-Control".to_string(), "private, no-store".to_string()));
        done(r)
    }

    pub(crate) fn finish_artifact_delete(
        &mut self,
        id: &str,
        action: Option<String>,
        result: Result<Value, String>,
    ) -> Step {
        if let Err(e) = result {
            if let Some(a) = &action {
                self.set_action(a, "failed", Some(&e));
            }
            return native_problem(&e);
        }
        self.st.artifacts.remove(id);
        self.dirty = true;
        self.record("system.artifact.deleted", "system", "info", None, "A stored file was deleted");
        done(finish(204, "application/json", Vec::new()))
    }

    /// The version of a package installed now, for a host carrying out an
    /// update (`HEART_UPDATE_FROM`).
    pub fn installed_version(&self, package: &str) -> Option<String> {
        self.installed(package)
    }

    /// IDs of every stored file, so a host can remove bytes nothing refers to.
    pub fn artifact_ids(&self) -> Vec<String> {
        self.st.artifacts.keys().cloned().collect()
    }

    // ---- schedules ---------------------------------------------------------

    fn find_op(&self, method: &str, path: &str) -> Option<(String, Vec<(String, String)>)> {
        let segments: Vec<&str> = path.split('/').filter(|s| !s.is_empty()).collect();
        self.index.iter().find_map(|op| {
            if op.method != method || op.path.len() != segments.len() {
                return None;
            }
            let mut params = Vec::new();
            for (t, a) in op.path.iter().zip(&segments) {
                if let Some(n) = t.strip_prefix('{').and_then(|t| t.strip_suffix('}')) {
                    params.push((n.to_string(), (*a).to_string()));
                } else if t != a {
                    return None;
                }
            }
            Some((op.id.clone(), params))
        })
    }

    /// The risk of a scheduled operation for its author, now. An `Err` holds
    /// the refusal the operation would get.
    fn scheduled_risk(&mut self, operation: &Value, author: &Caller) -> Result<(String, Risk, bool), Step> {
        let method = text(operation, "method");
        let path = text(operation, "path");
        let Some((id, params)) = self.find_op(&method, &path) else {
            return Err(fail(404, "not-found", "No such operation"));
        };
        if UNSCHEDULABLE.contains(&id.as_str()) {
            return Err(fail(400, "invalid-request", "This operation cannot be scheduled"));
        }
        let (scope, level) = self
            .index
            .iter()
            .find(|o| o.id == id)
            .map(|o| (o.scope.clone(), o.feature_set.clone()))
            .unwrap_or_default();
        if !crate::api::implemented(&id) || !self.offers(&level) {
            return Err(fail(501, "not-implemented", "That operation is not offered by this system"));
        }
        if let Some(s) = scope.filter(|s| !(s == "heart.read" && method == "GET")) {
            if !author.has(&s) {
                return Err(fail(403, "insufficient-clearance", &format!("Scheduling it needs scope {s}")));
            }
        }
        let body = operation.get("body").cloned().unwrap_or(json!({}));
        if id == "invokeCapability" {
            let name = params.iter().find(|(k, _)| k == "name").map_or(String::new(), |(_, v)| v.clone());
            let Some(cap) = self.capabilities().into_iter().find(|c| c["name"] == name.as_str()) else {
                return Err(fail(404, "not-found", "No such capability"));
            };
            if cap["privacy"].as_str().and_then(Level::parse).unwrap_or(Level::Public) > author.clearance {
                return Err(fail(404, "not-found", "No such capability"));
            }
            let allowed = cap["callers"]
                .as_array()
                .map_or(author.kind == Kind::Human, |c| c.contains(&json!(author.kind.as_str())));
            if !allowed {
                return Err(fail(403, "capability-not-allowed", "This caller kind may not use this capability"));
            }
            if let Some(s) = cap.get("inputSchema") {
                let args = body.get("arguments").cloned().unwrap_or(json!({}));
                if let Err(e) = crate::schema::validate(s, &args, "arguments") {
                    return Err(fail(400, "invalid-request", &e));
                }
            }
            return Ok((id, Risk::parse(cap["risk"].as_str().unwrap_or("destructive")), cap["physical"] == true));
        }
        let req = Request {
            method: method.clone(),
            path: path.clone(),
            query: Vec::new(),
            body: if body.as_object().is_some_and(Map::is_empty) { Vec::new() } else { body.to_string().into_bytes() },
            caller: author.clone(),
            idempotency_key: None,
            valid_until: None,
            not_before: None,
        };
        match self.operation_gate(&id, &params, &req) {
            Gate::Refuse(step) => Err(step),
            Gate::Free => Ok((id, Risk::Read, false)),
            Gate::Check { risk, physical, .. } => Ok((id, risk, physical)),
        }
    }

    fn schedules_held(&self) -> usize {
        self.st.schedules.len()
    }

    /// Room for one more schedule: a single-time schedule that has run is
    /// removed first, oldest first.
    fn schedule_room(&mut self, take: bool) -> Result<(), Step> {
        let cap = setting_of(self.module("schedules"), "max", SCHEDULES) as usize;
        if self.schedules_held() < cap {
            return Ok(());
        }
        let done_once = self
            .st
            .schedules
            .iter()
            .filter(|(_, s)| !s["_nextMs"].is_u64())
            .min_by_key(|(_, s)| s["createdAt"].as_str().unwrap_or("").to_string())
            .map(|(k, _)| k.clone());
        match done_once {
            Some(k) => {
                if take {
                    self.st.schedules.remove(&k);
                    self.dirty = true;
                }
                Ok(())
            }
            None => Err(fail(409, "conflict", "This system holds as many schedules as it may")),
        }
    }

    /// Checks a new schedule whole: its timing, its operation for this
    /// author, and room for it. Returns its definition and risk.
    pub(crate) fn schedule_check(&mut self, body: &Value, author: &Caller) -> Result<(Value, Risk, bool), Step> {
        let bad = |d: &str| Err(fail(400, "invalid-request", d));
        if !only_keys(body, &["kind", "enabled", "at", "cron", "timezone", "durationSec", "operation"]) {
            return bad("The body is {kind, enabled, at, cron, timezone, durationSec, operation}");
        }
        let kind = body["kind"].as_str().unwrap_or("");
        if !matches!(kind, "operation" | "maintenance-window") {
            return bad("kind must be operation or maintenance-window");
        }
        if body.get("enabled").is_some_and(|e| !e.is_boolean()) {
            return bad("enabled must be true or false");
        }
        let mut def = json!({"kind": kind, "enabled": body.get("enabled").cloned().unwrap_or(json!(true))});
        match (body.get("at"), body.get("cron")) {
            (Some(at), None) => match at.as_str().and_then(parse_rfc3339) {
                Some(t) if t > self.now && t <= self.now + 10 * 366 * 86_400_000 => def["at"] = json!(rfc3339(t)),
                _ => return bad("at must be an RFC 3339 time in the future, within ten years"),
            },
            (None, Some(c)) => {
                let Some(cron) = c.as_str().and_then(Cron::parse) else {
                    return bad("cron must have five fields: minute hour day-of-month month day-of-week");
                };
                let Some(gap) = cron.min_gap(self.now) else {
                    return bad("This cron never fires");
                };
                let least = setting_of(self.module("schedules"), "minIntervalSec", MIN_INTERVAL_SEC).max(60);
                if gap < least * 1000 {
                    return Err(fail(422, "out-of-range", &format!("Runs must be at least {least} seconds apart")));
                }
                def["cron"] = c.clone();
                def["timezone"] = json!("UTC");
            }
            _ => return bad("Give exactly one of at and cron"),
        }
        if let Some(tz) = body.get("timezone") {
            if !matches!(tz.as_str(), Some("UTC" | "Etc/UTC")) {
                return bad("This system knows only the time zone UTC");
            }
        }
        let (risk, physical) = if kind == "maintenance-window" {
            if body.get("operation").is_some() {
                return bad("A maintenance window has no operation");
            }
            let max = crate::lifecycle::max_maintenance(&self.cfg.card);
            match body["durationSec"].as_u64() {
                Some(d) if (1..=max).contains(&d) => def["durationSec"] = json!(d),
                _ => return Err(fail(422, "out-of-range", &format!("durationSec must be 1 to {max}"))),
            }
            // Declaring a maintenance window is destructive (API Standard 6.3).
            (Risk::Destructive, false)
        } else {
            if body.get("durationSec").is_some() {
                return bad("durationSec is for a maintenance window");
            }
            let op = &body["operation"];
            if !op.is_object() || !only_keys(op, &["method", "path", "body"]) {
                return bad("operation is {method, path, body}");
            }
            let method = op["method"].as_str().unwrap_or("");
            let path = op["path"].as_str().unwrap_or("");
            if !matches!(method, "GET" | "POST" | "PUT" | "PATCH" | "DELETE") {
                return bad("operation.method must be GET, POST, PUT, PATCH or DELETE");
            }
            if !path.starts_with("/heart/v1/") || path.len() > 512 || path.contains('?') {
                return bad("operation.path must be a path under /heart/v1/, without a query");
            }
            if let Some(b) = op.get("body") {
                if b.to_string().len() > MAX_SCHEDULED_BODY {
                    return bad("operation.body is too large");
                }
                if b.get("actionId").is_some() || b.get("presence").is_some() {
                    return bad("A proof of presence cannot be scheduled: it is given when the run is approved");
                }
            }
            let (_, risk, physical) = self.scheduled_risk(op, author)?;
            def["operation"] = op.clone();
            // At least write: a schedule is a standing order (API Standard 6.3).
            (higher(risk, Risk::Write), physical)
        };
        self.schedule_room(false)?;
        Ok((def, risk, physical))
    }

    /// The author of the request being carried out: the initiator of its
    /// Action, with what it could see and do then, or the caller.
    fn author_of(&self, req: &Request) -> (Caller, Option<String>) {
        let action = self.current_action.as_ref().and_then(|a| self.st.actions.get(a));
        match action {
            Some(a) => {
                let kind = a
                    .pointer("/initiator/kind")
                    .and_then(Value::as_str)
                    .and_then(Kind::parse)
                    .unwrap_or(req.caller.kind);
                let principal = a.pointer("/initiator/id").and_then(Value::as_str).map(ToString::to_string);
                let scopes = a["_scopes"]
                    .as_array()
                    .map(|s| s.iter().filter_map(|x| x.as_str().map(ToString::to_string)).collect())
                    .unwrap_or_else(|| req.caller.scopes.clone());
                let clearance = a["_clearance"].as_str().and_then(Level::parse).unwrap_or(req.caller.clearance);
                let by = a.pointer("/decision/by").and_then(Value::as_str).map(ToString::to_string);
                let adopted = by.or_else(|| (kind == Kind::Human).then(|| principal.clone()).flatten());
                (
                    Caller {
                        principal,
                        kind,
                        clearance,
                        scopes,
                        presence: None,
                        local: false,
                        qualifications: Vec::new(),
                    },
                    adopted,
                )
            }
            None => {
                let mut c = req.caller.clone();
                c.presence = None;
                c.local = false;
                let adopted = if c.kind == Kind::Human { c.principal.clone() } else { None };
                (c, adopted)
            }
        }
    }

    /// Stores a checked schedule for its author. The schedule takes the ID
    /// of the Action that created it, if there is one.
    fn store_schedule(&mut self, mut def: Value, author: &Caller, adopted_by: Option<String>) -> Result<Value, Step> {
        self.schedule_room(true)?;
        let id = self.current_action.clone().unwrap_or_else(|| self.uuid());
        def["id"] = json!(id);
        def["status"] = json!(if adopted_by.is_some() { "adopted" } else { "proposed" });
        def["initiator"] = json!({"kind": author.kind.as_str(), "id": author.principal});
        if let Some(by) = adopted_by {
            def["adoptedBy"] = json!(by);
        }
        def["createdAt"] = json!(rfc3339(self.now));
        def["runs"] = json!([]);
        let next = match (def["at"].as_str(), def["cron"].as_str()) {
            (Some(at), _) => parse_rfc3339(at),
            (_, Some(c)) => Cron::parse(c).and_then(|c| c.next_after(self.now)),
            _ => None,
        };
        if let Some(n) = next {
            def["_nextMs"] = json!(n);
            def["nextRunAt"] = json!(rfc3339(n));
        }
        def["_scopes"] = json!(author.scopes);
        def["_clearance"] = json!(author.clearance.as_str());
        self.st.schedules.insert(id.clone(), def.clone());
        self.dirty = true;
        let kind = text(&def, "kind");
        self.record("tending.schedule.created", "tending", "info", None, &format!("A schedule ({kind}) was created"));
        Ok(def)
    }

    fn schedule_reply(&mut self, def: &Value, clearance: Level) -> Step {
        let mut data = def.clone();
        strip_internal(&mut data);
        let id = text(&data, "id");
        let m = self.envelope("heart.schedule", data);
        let view = self.view(&m, clearance);
        let mut r = finish(201, CLOUDEVENT, view.to_string().into_bytes());
        r.headers.push(("Location".to_string(), format!("/heart/v1/schedules/{id}")));
        done(r)
    }

    fn create_schedule(&mut self, body: &Value, req: &Request) -> Step {
        let (author, adopted) = self.author_of(req);
        let def = match self.schedule_check(body, &author) {
            Ok((def, _, _)) => def,
            Err(step) => return step,
        };
        match self.store_schedule(def, &author, adopted) {
            Ok(def) => self.schedule_reply(&def, req.caller.clearance),
            Err(step) => step,
        }
    }

    /// `delaySec` on a lifecycle request: the request, already gated,
    /// becomes a single-time schedule (API Standard 13.2 rule 3.7).
    pub(crate) fn lifecycle_later(&mut self, op: &str, body: &Value, delay_sec: u64, req: &Request) -> Step {
        let mut later = without_proof(body);
        if let Some(m) = later.as_object_mut() {
            m.remove("delaySec");
        }
        let def = json!({"kind": "operation", "enabled": true, "at": rfc3339(self.now + delay_sec * 1000),
            "operation": {"method": "POST", "path": format!("/heart/v1/lifecycle/{op}"), "body": later}});
        let (author, adopted) = self.author_of(req);
        match self.store_schedule(def, &author, adopted) {
            Ok(def) => self.schedule_reply(&def, req.caller.clearance),
            Err(step) => step,
        }
    }

    /// A schedule as shown, or a proposed one: the creating Action waiting
    /// for a person.
    fn schedule_view_data(&self, id: &str) -> Option<Value> {
        if let Some(s) = self.st.schedules.get(id) {
            let mut d = s.clone();
            strip_internal(&mut d);
            return Some(d);
        }
        let stored = self.st.requests.get(id).filter(|r| r["id"] == "postSchedules")?;
        let action = self.st.actions.get(id).filter(|a| a["status"] == "awaiting-approval")?;
        let body: Value = serde_json::from_str(stored["body"].as_str().unwrap_or("{}")).unwrap_or(json!({}));
        let mut d = without_proof(&body);
        d["id"] = json!(id);
        d["status"] = json!("proposed");
        if d.get("enabled").is_none() {
            d["enabled"] = json!(true);
        }
        d["initiator"] = action["initiator"].clone();
        if let Some(at) = action["createdAt"].as_str() {
            d["createdAt"] = json!(at);
        }
        Some(d)
    }

    fn proposed_ids(&self) -> Vec<String> {
        self.st
            .requests
            .iter()
            .filter(|(id, r)| {
                r["id"] == "postSchedules"
                    && self.st.actions.get(*id).is_some_and(|a| a["status"] == "awaiting-approval")
            })
            .map(|(id, _)| id.clone())
            .collect()
    }

    fn list_schedules(&mut self, req: &Request) -> Step {
        let clearance = req.caller.clearance;
        let mut all: Vec<Value> = self
            .st
            .schedules
            .keys()
            .cloned()
            .chain(self.proposed_ids())
            .filter_map(|id| self.schedule_view_data(&id))
            .collect();
        all.sort_by(|a, b| text(a, "createdAt").cmp(&text(b, "createdAt")).then(text(a, "id").cmp(&text(b, "id"))));
        let items: Vec<Value> = all
            .into_iter()
            .map(|d| {
                let m = self.envelope("heart.schedule", d);
                self.view(&m, clearance)
            })
            .collect();
        page(items, req)
    }

    fn remove_schedule(&mut self, id: &str, req: &Request) -> Step {
        if self.st.schedules.remove(id).is_some() {
            self.dirty = true;
            self.record("tending.schedule.removed", "tending", "info", None, "A schedule was removed");
            return done(finish(204, "application/json", Vec::new()));
        }
        if self.proposed_ids().iter().any(|p| p == id) {
            // Withdrawing a proposed schedule cancels the Action that would create it.
            self.st.requests.remove(id);
            if let Some(a) = self.st.actions.get_mut(id) {
                a["decision"] = json!({"decision": "cancel", "at": rfc3339(self.now), "by": req.caller.principal});
            }
            self.set_action(id, "cancelled", None);
            return done(finish(204, "application/json", Vec::new()));
        }
        fail(404, "not-found", "No such schedule")
    }

    // ---- firing ------------------------------------------------------------

    /// Background work: expired artifacts go, and due schedules fire.
    pub(crate) fn tick_manage(&mut self) {
        let now = self.now;
        if self.module_on("artifacts") {
            let expired: Vec<String> = self
                .st
                .artifacts
                .iter()
                .filter(|(_, a)| {
                    a["_pending"] != true && a["expiresAt"].as_str().and_then(parse_rfc3339).is_some_and(|t| t <= now)
                })
                .map(|(k, _)| k.clone())
                .collect();
            for id in expired {
                self.st.artifacts.remove(&id);
                self.dirty = true;
                self.record("system.artifact.expired", "system", "info", None, "A stored file expired and was deleted");
                let token = self.token(Cont::Background);
                self.deferred.push((token, Effect::ArtifactDelete { id }));
            }
        }
        if !self.module_on("schedules") {
            return;
        }
        let due: Vec<String> = self
            .st
            .schedules
            .iter()
            .filter(|(_, s)| s["_nextMs"].as_u64().is_some_and(|t| t <= now))
            .map(|(k, _)| k.clone())
            .collect();
        for id in due {
            self.fire(&id);
        }
    }

    fn fire(&mut self, id: &str) {
        let Some(s) = self.st.schedules.get(id).cloned() else { return };
        let due = s["_nextMs"].as_u64().unwrap_or(self.now);
        // The next time is set first, so a run can never fire twice.
        let next = Cron::parse(s["cron"].as_str().unwrap_or("")).and_then(|c| c.next_after(self.now.max(due)));
        if let Some(x) = self.st.schedules.get_mut(id) {
            match next {
                Some(n) => {
                    x["_nextMs"] = json!(n);
                    x["nextRunAt"] = json!(rfc3339(n));
                }
                None => {
                    if let Some(m) = x.as_object_mut() {
                        m.remove("_nextMs");
                        m.remove("nextRunAt");
                    }
                }
            }
        }
        self.dirty = true;
        if s["enabled"] != true || s["status"] != "adopted" {
            return;
        }
        let grace = setting_of(self.module("schedules"), "graceSec", GRACE_SEC);
        let run = if self.now.saturating_sub(due) > grace * 1000 {
            self.record(
                "tending.schedule.missed",
                "tending",
                "warning",
                None,
                "A scheduled run was missed: the system was not running",
            );
            json!({"at": rfc3339(due), "status": "missed"})
        } else if s["kind"] == "maintenance-window" {
            self.open_window(&s)
        } else {
            self.run_scheduled(id, &s)
        };
        let cap = setting_of(self.module("schedules"), "runs", SCHEDULE_RUNS) as usize;
        if let Some(x) = self.st.schedules.get_mut(id) {
            if let Some(runs) = x["runs"].as_array_mut() {
                runs.push(run);
                while runs.len() > cap {
                    runs.remove(0);
                }
            }
        }
    }

    fn author_caller(s: &Value) -> Caller {
        Caller {
            principal: s.pointer("/initiator/id").and_then(Value::as_str).map(ToString::to_string),
            kind: s.pointer("/initiator/kind").and_then(Value::as_str).and_then(Kind::parse).unwrap_or(Kind::Peer),
            clearance: s["_clearance"].as_str().and_then(Level::parse).unwrap_or(Level::Public),
            scopes: s["_scopes"]
                .as_array()
                .map(|x| x.iter().filter_map(|v| v.as_str().map(ToString::to_string)).collect())
                .unwrap_or_default(),
            presence: None,
            local: false,
            qualifications: Vec::new(),
        }
    }

    fn open_window(&mut self, s: &Value) -> Value {
        let at = rfc3339(self.now);
        let author = Self::author_caller(s);
        if self.mode() == "observe" && author.kind != Kind::Human {
            self.record(
                "tending.schedule.refused",
                "tending",
                "warning",
                None,
                "A maintenance window did not open: autonomy is stopped",
            );
            return json!({"at": at, "status": "refused", "detail": "Autonomous action is stopped"});
        }
        let secs = s["durationSec"].as_u64().unwrap_or(0);
        let until = self.now + secs * 1000;
        self.st.maintenance_until = Some(self.st.maintenance_until.map_or(until, |u| u.max(until)));
        self.phase = "maintenance".to_string();
        self.record(
            "system.lifecycle.maintenance-window",
            "system",
            "warning",
            None,
            &format!("A maintenance window opened for {secs} s"),
        );
        json!({"at": at, "status": "succeeded"})
    }

    /// A refused run still leaves an Action, so every run can be traced.
    fn refused_run(
        &mut self,
        sid: &str,
        action: &str,
        target: &str,
        author: &Caller,
        body: &Value,
        why: &str,
    ) -> Value {
        if !self.st.actions.contains_key(action) {
            let a = self.new_action_as(
                Some(action.to_string()),
                target,
                "write",
                json!({"kind": author.kind.as_str(), "id": author.principal}),
                body.clone(),
            );
            if target.contains(' ') {
                self.as_op(&a, target);
            }
            if let Some(x) = self.st.actions.get_mut(&a) {
                x["scheduleId"] = json!(sid);
            }
            self.set_action(&a, "refused", Some(why));
        }
        self.record(
            "tending.schedule.refused",
            "tending",
            "warning",
            None,
            &format!("A scheduled run was refused: {why}"),
        );
        json!({"at": rfc3339(self.now), "actionId": action, "status": "refused", "detail": why})
    }

    fn run_scheduled(&mut self, sid: &str, s: &Value) -> Value {
        let author = Self::author_caller(s);
        let op = s["operation"].clone();
        let (method, path) = (text(&op, "method"), text(&op, "path"));
        let body = op.get("body").cloned().unwrap_or(json!({}));
        let target = format!("{method} {path}");
        let action = self.uuid();
        let (op_id, risk, physical) = match self.scheduled_risk(&op, &author) {
            Ok(x) => x,
            Err(Step::Done(r)) => {
                let why = r.json()["detail"].as_str().unwrap_or("Refused").to_string();
                return self.refused_run(sid, &action, &target, &author, &body, &why);
            }
            Err(_) => return self.refused_run(sid, &action, &target, &author, &body, "Refused"),
        };
        // Stop stops every automatic run that changes anything, whoever made it.
        if self.mode() == "observe" && risk != Risk::Read {
            return self.refused_run(sid, &action, &target, &author, &body, "Autonomous action is stopped");
        }
        self.record("tending.schedule.fired", "tending", "info", None, &format!("A schedule runs {target}"));
        if op_id == "invokeCapability" {
            let mut b = if body.is_object() { body.clone() } else { json!({}) };
            b["actionId"] = json!(action);
            let req = Request {
                method: method.clone(),
                path: path.clone(),
                query: Vec::new(),
                body: b.to_string().into_bytes(),
                caller: author.clone(),
                idempotency_key: Some(format!("schedule-{action}")),
                valid_until: None,
                not_before: None,
            };
            let now = self.now;
            let step = self.api(req, now);
            let refused = match step {
                Step::Effect { token, effect } => {
                    self.deferred.push((token, effect));
                    None
                }
                Step::Done(r) if !self.st.actions.contains_key(&action) => {
                    Some(r.json()["detail"].as_str().unwrap_or("Refused").to_string())
                }
                Step::Done(_) => None,
            };
            if let Some(why) = refused {
                let name = target.rsplit('/').nth(1).unwrap_or("").to_string();
                return self.refused_run(sid, &action, &name, &author, &body, &why);
            }
            if let Some(x) = self.st.actions.get_mut(&action) {
                x["scheduleId"] = json!(sid);
            }
            let status = self.st.actions.get(&action).map_or("refused".to_string(), |a| text(a, "status"));
            return json!({"at": rfc3339(self.now), "actionId": action, "status": status});
        }
        let params = self.find_op(&method, &path).map(|(_, p)| p).unwrap_or_default();
        let raw = if body.as_object().is_some_and(Map::is_empty) { String::new() } else { body.to_string() };
        let req = Request {
            method: method.clone(),
            path: path.clone(),
            query: Vec::new(),
            body: raw.clone().into_bytes(),
            caller: author.clone(),
            idempotency_key: None,
            valid_until: None,
            not_before: None,
        };
        let (risk_name, decision) = match self.operation_gate(&op_id, &params, &req) {
            Gate::Refuse(Step::Done(r)) => {
                let why = r.json()["detail"].as_str().unwrap_or("Refused").to_string();
                return self.refused_run(sid, &action, &target, &author, &body, &why);
            }
            Gate::Refuse(_) => return self.refused_run(sid, &action, &target, &author, &body, "Refused"),
            Gate::Free => ("read".to_string(), Decision::Run),
            Gate::Check { risk, physical, allow, .. } => {
                // A schedule never reaches a hazardous target (6.3 rule 6.1).
                let decision = if risk == Risk::Hazardous {
                    Decision::Never
                } else {
                    self.gate_for(risk, physical, author.kind, allow)
                };
                (risk.name().to_string(), decision)
            }
        };
        let a = self.new_action_as(
            Some(action.clone()),
            &op_id,
            &risk_name,
            json!({"kind": author.kind.as_str(), "id": author.principal}),
            without_proof(&body),
        );
        self.as_op(&a, &target);
        if let Some(x) = self.st.actions.get_mut(&a) {
            x["scheduleId"] = json!(sid);
            x["_scopes"] = json!(author.scopes);
            x["_clearance"] = json!(author.clearance.as_str());
            if physical {
                x["physical"] = json!(true);
            }
        }
        let stored = json!({"id": op_id, "params": params.iter().map(|(k, v)| json!([k, v])).collect::<Vec<_>>(),
            "body": raw, "caller": author});
        match decision {
            Decision::Refused => {
                self.set_action(&a, "refused", Some("Autonomous action is stopped"));
            }
            Decision::Never => {
                self.set_action(&a, "refused", Some("A hazardous Action is never automatic"));
            }
            Decision::Approval | Decision::RunConfirmed => {
                // Nobody can prove presence for a run as it fires: a person approves it.
                self.st.requests.insert(a.clone(), stored);
                self.set_action(&a, "awaiting-approval", None);
            }
            Decision::Run => {
                self.set_action(&a, "approved", None);
                if let Step::Effect { token, effect } = self.run_operation(&a, &stored, author) {
                    self.deferred.push((token, effect));
                }
            }
        }
        let status = self.st.actions.get(&a).map_or("refused".to_string(), |x| text(x, "status"));
        json!({"at": rfc3339(self.now), "actionId": a, "status": status})
    }

    // ---- routing -----------------------------------------------------------

    /// The operations of these three modules.
    pub(crate) fn manage_op(&mut self, id: &str, name: &str, body: &Value, req: &Request) -> Step {
        let module = match id {
            "getSoftware"
            | "getSoftwareSbom"
            | "getSoftwareUpdates"
            | "postSoftwareUpdates"
            | "getSoftwareUpdatesId"
            | "postSoftwareRollback" => "software",
            "getSchedules" | "postSchedules" | "getSchedulesId" | "deleteSchedulesId" => "schedules",
            _ => "artifacts",
        };
        // Reached through /serve too, which does not check the Card.
        if !self.module_on(module) {
            return fail(501, "not-implemented", "Not offered by this system");
        }
        let clearance = req.caller.clearance;
        match id {
            "getSoftware" => {
                let data = self.software_data();
                let m = self.envelope("heart.software", data);
                self.reply(&m, clearance)
            }
            "getSoftwareSbom" => {
                if clearance < Level::Internal {
                    return fail(403, "insufficient-clearance", "The SBOM is internal");
                }
                match self.module("software").get("sbom").filter(|s| s.is_object()).cloned() {
                    Some(sbom) => json_reply(200, &sbom),
                    None => fail(404, "not-found", "This system has no SBOM"),
                }
            }
            "getSoftwareUpdates" => {
                let token = self.token(Cont::UpdateList { clearance });
                Step::Effect { token, effect: Effect::UpdateCheck }
            }
            "postSoftwareUpdates" => self.start_update(body, req),
            "getSoftwareUpdatesId" => {
                if !is_uuid(name) {
                    return fail(404, "not-found", "No such update");
                }
                match self.st.updates.iter().any(|u| u["id"] == name) {
                    true => {
                        let data = self.update_data(name);
                        let m = self.envelope("heart.update", data);
                        self.reply(&m, clearance)
                    }
                    false => fail(404, "not-found", "No such update"),
                }
            }
            "postSoftwareRollback" => self.start_rollback(body, req),
            "getArtifacts" => {
                let mut list: Vec<Value> = self
                    .st
                    .artifacts
                    .values()
                    .filter(|a| a["_pending"] != true && Self::artifact_level(a) <= clearance)
                    .cloned()
                    .collect();
                list.sort_by(|a, b| {
                    text(a, "createdAt").cmp(&text(b, "createdAt")).then(text(a, "id").cmp(&text(b, "id")))
                });
                let items: Vec<Value> = list
                    .iter()
                    .map(|a| {
                        let m = self.artifact_message(a);
                        self.view(&m, clearance)
                    })
                    .collect();
                page(items, req)
            }
            "postArtifacts" => self.store_artifact(body, req),
            "getArtifactsId" => match self.visible_artifact(name, clearance) {
                Some(a) => {
                    let m = self.artifact_message(&a);
                    self.reply(&m, clearance)
                }
                None => fail(404, "not-found", "No such artifact"),
            },
            "getArtifactsIdContent" => {
                if self.visible_artifact(name, clearance).is_none() {
                    return fail(404, "not-found", "No such artifact");
                }
                let token = self.token(Cont::ArtifactGet { id: name.to_string() });
                Step::Effect { token, effect: Effect::ArtifactGet { id: name.to_string() } }
            }
            "deleteArtifactsId" => {
                if self.visible_artifact(name, clearance).is_none() {
                    return fail(404, "not-found", "No such artifact");
                }
                let token =
                    self.token(Cont::ArtifactDelete { id: name.to_string(), action: self.current_action.clone() });
                Step::Effect { token, effect: Effect::ArtifactDelete { id: name.to_string() } }
            }
            "getSchedules" => self.list_schedules(req),
            "postSchedules" => self.create_schedule(body, req),
            "getSchedulesId" => match self.schedule_view_data(name) {
                Some(d) => {
                    let m = self.envelope("heart.schedule", d);
                    self.reply(&m, clearance)
                }
                None => fail(404, "not-found", "No such schedule"),
            },
            _ => self.remove_schedule(name, req),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const T: u64 = 1_794_000_000_000; // 2026-11-06T21:20:00Z, a Friday

    #[test]
    fn cron_finds_the_next_time() {
        let c = Cron::parse("0 2 * * SUN").unwrap();
        let next = c.next_after(T).unwrap();
        assert_eq!(rfc3339(next), "2026-11-08T02:00:00Z");
        assert_eq!(rfc3339(c.next_after(next).unwrap()), "2026-11-15T02:00:00Z");
        let every = Cron::parse("*/15 * * * *").unwrap();
        assert_eq!(rfc3339(every.next_after(T).unwrap()), "2026-11-06T21:30:00Z");
        assert_eq!(every.min_gap(T), Some(900_000));
        let first = Cron::parse("30 6 1 jan *").unwrap();
        assert_eq!(rfc3339(first.next_after(T).unwrap()), "2027-01-01T06:30:00Z");
        // Both day fields restricted: either matches.
        let either = Cron::parse("0 0 13 * 5").unwrap();
        assert_eq!(rfc3339(either.next_after(T).unwrap()), "2026-11-13T00:00:00Z");
        assert_eq!(rfc3339(Cron::parse("0 0 * * 7").unwrap().next_after(T).unwrap()), "2026-11-08T00:00:00Z");
    }

    #[test]
    fn bad_cron_is_refused() {
        for bad in [
            "",
            "* * * *",
            "60 * * * *",
            "* 24 * * *",
            "* * 0 * *",
            "* * * 13 *",
            "*/0 * * * *",
            "5-1 * * * *",
            "x * * * *",
        ] {
            assert!(Cron::parse(bad).is_none(), "{bad}");
        }
        assert!(Cron::parse("0 0 30 2 *").unwrap().next_after(T).is_none(), "the 30th of February never comes");
    }

    #[test]
    fn payload_names_stay_inside_the_source() {
        assert!(safe_payload("fw/pump-1.5.0.bin"));
        for bad in ["../etc/passwd", "/abs", "a//b", "https://x/y", "a/./b", ""] {
            assert!(!safe_payload(bad), "{bad}");
        }
    }
}
