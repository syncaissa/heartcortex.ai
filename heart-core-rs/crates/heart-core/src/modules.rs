//! The modules `inventory`, `config`, `telemetry` and `diagnostics` (API
//! Standard 13.1 and 13.2 rules 2, 5, 14 and 15), served from data the Core
//! keeps itself. The host supplies what only it can: the parts and outside
//! services it declares, whether those services answer, log lines, applying a
//! configuration and running a self-test ([`Effect::ApplyConfig`] and
//! [`Effect::Diagnostic`]).
//!
//! Settings, all optional, in [`Config::modules`](crate::Config):
//!
//! - `inventory`: `{"components": [component], "dependencies": [component]}`,
//!   each as in `component.schema.json`.
//! - `config`: `{"settings": {name: {"type", "minimum", "maximum", "enum",
//!   "minLength", "maxLength", "pattern", "default", "privacy", "title",
//!   "description"}}, "history": 20}`.
//! - `telemetry`: `{"metrics": [{"name", "kind", "unit", "privacy"}],
//!   "includeAll": bool, "pointsPerMetric": 1440, "sampleEverySec": 10,
//!   "maxMetrics": 64, "logCapacity": 1000, "maxLineBytes": 2048}`.
//! - `diagnostics`: `{"tests": [{"name", "description", "disruptive",
//!   "cancellable", "timeoutSec"}], "runs": 50, "bundleMaxBytes": 262144}`.
//!
//! Every store is bounded, with the defaults above and hard ceilings.
use crate::api::{done, fail, finish, json_reply, limit, native_problem};
use crate::core_impl::{strip_internal, text, view_message_with, Cont, Core, Request, Step};
use crate::log::BoundedLog;
use crate::schema;
use crate::time::{parse_rfc3339, rfc3339};
use crate::vocab::{severity_rank, Level};
use crate::Effect;
use alloc::{
    collections::{BTreeMap, BTreeSet, VecDeque},
    format,
    string::{String, ToString},
    vec,
    vec::Vec,
};
use serde_json::{json, Map, Value};
use sha2::{Digest, Sha256};

const CLOUDEVENT: &str = "application/cloudevents+json";
/// Revisions kept by default, and at most.
pub const CONFIG_HISTORY: (u64, u64) = (20, 1000);
/// Log entries kept by default, and at most.
pub const LOG_CAPACITY: (u64, u64) = (1000, 100_000);
/// Longest log message in bytes, by default and at most.
pub const MAX_LINE_BYTES: (u64, u64) = (2048, 16_384);
/// Points kept per metric, by default and at most.
pub const POINTS_PER_METRIC: (u64, u64) = (1440, 100_000);
/// Metrics kept, by default and at most.
pub const MAX_METRICS: (u64, u64) = (64, 1024);
/// Self-test runs kept, by default and at most.
pub const RUNS: (u64, u64) = (50, 1000);
/// Largest support bundle in bytes, by default and at most.
pub const BUNDLE_MAX_BYTES: (u64, u64) = (262_144, 16_777_216);
/// Longest a self-test may take, in seconds, by default and at most.
pub const TEST_TIMEOUT_SEC: (u64, u64) = (30, 600);
/// Sections a support bundle can hold.
pub const BUNDLE_SECTIONS: [&str; 7] = ["logs", "rhythm", "config", "components", "diagnostics", "metrics", "pulse"];

/// What the modules keep only while running.
#[derive(Default)]
pub(crate) struct Live {
    /// Log entries (`heart.log` messages).
    pub logs: Option<BoundedLog>,
    /// Metric points, per metric.
    pub points: BTreeMap<String, VecDeque<(u64, f64)>>,
    /// Whether each probed outside service answered last time.
    pub reachable: BTreeMap<String, bool>,
    /// A configuration is being applied by the host.
    pub applying: bool,
    /// Values that must never appear in a log: private and `never-share` settings.
    pub secrets: Vec<String>,
    /// Updates the source offered at the last check, each with `signed`
    /// and, when signed, its verified `manifest` (module `software`).
    pub available: Vec<Value>,
    /// An update or rollback is running.
    pub updating: bool,
    /// Power, network and clock as the host last reported them (module `platform`).
    pub platform: Value,
    /// Digest of the allowlist in the configuration, to tell when it changed.
    pub allowlist_configured: String,
}

pub(crate) fn setting_of(v: &Value, key: &str, default: (u64, u64)) -> u64 {
    v[key].as_u64().unwrap_or(default.0).clamp(1, default.1)
}

/// Keywords after which a value is a secret, in a log line.
const SECRET_WORDS: [&str; 9] =
    ["password", "passwd", "secret", "token", "apikey", "api_key", "api-key", "authorization", "private_key"];

/// Removes secrets from a line: the given values, `key=value` or `key: value`
/// pairs whose key names a secret, and the word after `Bearer`.
pub(crate) fn redact(line: &str, secrets: &[String]) -> String {
    let mut out = line.to_string();
    for s in secrets.iter().filter(|s| s.len() >= 4) {
        if out.contains(s.as_str()) {
            out = out.replace(s.as_str(), "[redacted]");
        }
    }
    let words: Vec<&str> = out.split(' ').collect();
    let mut kept: Vec<String> = Vec::with_capacity(words.len());
    let mut hide_next = false;
    for w in words {
        let lower = w.to_ascii_lowercase();
        if lower == "bearer" || lower == "basic" {
            hide_next = true;
            kept.push(w.to_string());
            continue;
        }
        if hide_next && !w.is_empty() {
            kept.push("[redacted]".to_string());
            hide_next = false;
            continue;
        }
        if SECRET_WORDS.iter().any(|k| lower.contains(k)) {
            match w.find(['=', ':']) {
                Some(at) if at + 1 < w.len() => {
                    kept.push(format!("{}[redacted]", &w[..=at]));
                }
                Some(_) => {
                    hide_next = true;
                    kept.push(w.to_string());
                }
                None => kept.push(w.to_string()),
            }
            continue;
        }
        kept.push(w.to_string());
    }
    kept.join(" ")
}

/// Cuts a string to at most `max` bytes, at a character boundary.
pub(crate) fn cut(s: &str, max: usize) -> String {
    if s.len() <= max {
        return s.to_string();
    }
    let mut end = max;
    while !s.is_char_boundary(end) {
        end -= 1;
    }
    s[..end].to_string()
}

/// A stable UUID for a name, so an offered test keeps its ID.
fn name_uuid(name: &str) -> String {
    let d = Sha256::digest(format!("heart-diagnostic-test:{name}").as_bytes());
    let mut b = [0u8; 16];
    b.copy_from_slice(&d[..16]);
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    let h = |r: core::ops::Range<usize>| b[r].iter().map(|x| format!("{x:02x}")).collect::<String>();
    format!("{}-{}-{}-{}-{}", h(0..4), h(4..6), h(6..8), h(8..10), h(10..16))
}

pub(crate) fn valid_name(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 64
        && s.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b"_.-".contains(&b))
        && s.as_bytes()[0].is_ascii_alphanumeric()
}

/// One page of `items`, starting at the offset in `cursor`.
pub(crate) fn page(items: Vec<Value>, req: &Request) -> Step {
    let start = match req.param("cursor") {
        None => 0,
        Some(c) => match c.parse::<usize>() {
            Ok(n) => n,
            Err(_) => return fail(400, "invalid-request", "cursor is not one this system gave"),
        },
    };
    let n = limit(req);
    let total = items.len();
    let part: Vec<Value> = items.into_iter().skip(start).take(n).collect();
    let next = if start.saturating_add(n) < total { json!(format!("{}", start + n)) } else { Value::Null };
    json_reply(200, &json!({"items": part, "nextCursor": next}))
}

fn time_param(req: &Request, name: &str) -> Result<Option<u64>, Step> {
    match req.param(name) {
        None => Ok(None),
        Some(t) => parse_rfc3339(t)
            .map(Some)
            .ok_or_else(|| fail(400, "invalid-request", &format!("{name} must be an RFC 3339 time"))),
    }
}

/// One problem with a setting: `(setting, code, detail)`.
type Problem = (String, &'static str, String);

impl Core {
    pub(crate) fn module(&self, name: &str) -> &Value {
        &self.cfg.modules[name]
    }

    /// True if the Card offers a module.
    pub(crate) fn module_on(&self, name: &str) -> bool {
        self.cfg.card["modules"].as_array().is_some_and(|m| m.iter().any(|x| x == name))
    }

    /// Checks the module settings and sets up their stores.
    pub(crate) fn modules_start(&mut self) -> Result<(), String> {
        for (key, list) in [("inventory", "components"), ("inventory", "dependencies")] {
            let mut seen = BTreeSet::new();
            for c in self.module(key)[list].as_array().into_iter().flatten() {
                let id =
                    c["id"].as_str().filter(|i| !i.is_empty() && i.len() <= 200).ok_or("a component needs an id")?;
                if !seen.insert(id.to_string()) {
                    return Err(format!("component {id} is declared twice"));
                }
                let kinds = [
                    "service", "process", "sensor", "actuator", "board", "module", "library", "store", "network",
                    "other",
                ];
                if !c["kind"].as_str().is_some_and(|k| kinds.contains(&k)) {
                    return Err(format!("component {id} needs a kind from component.schema.json"));
                }
            }
        }
        if let Some(settings) = self.module("config")["settings"].as_object() {
            for (name, s) in settings {
                if name.is_empty() || name.len() > 128 || matches!(name.as_str(), "actionId" | "presence") {
                    return Err(format!("setting {name}: not a usable name"));
                }
                if !matches!(s["type"].as_str(), Some("string" | "number" | "integer" | "boolean")) {
                    return Err(format!("setting {name}: type must be string, number, integer or boolean"));
                }
                schema::supported(&setting_schema(s)).map_err(|e| format!("setting {name}: {e}"))?;
                if s.get("privacy").is_some() && s["privacy"].as_str().and_then(Level::parse).is_none() {
                    return Err(format!("setting {name}: unknown privacy level"));
                }
                if let Some(d) = s.get("default") {
                    schema::validate(&setting_schema(s), d, name)
                        .map_err(|e| format!("setting {name}: default: {e}"))?;
                }
            }
        }
        for t in self.module("diagnostics")["tests"].as_array().into_iter().flatten() {
            let name = t["name"].as_str().unwrap_or("");
            if !valid_name(name) || name == "bundle" {
                return Err(format!(
                    "diagnostic test {name:?}: names are lower-case letters, digits, _ . - (not bundle)"
                ));
            }
        }
        if self.module_on("telemetry") {
            let cap = setting_of(self.module("telemetry"), "logCapacity", LOG_CAPACITY) as usize;
            self.live.logs = Some(BoundedLog::new(cap));
        }
        self.config_seed();
        self.manage_start()?;
        self.rights_start()?;
        self.evolve_start()?;
        self.trust_start()?;
        self.reason_start()
    }

    /// After saved state is loaded: the configuration keeps only declared
    /// settings, and gains any new ones at their defaults.
    pub(crate) fn modules_restored(&mut self) {
        self.config_seed();
        self.manage_restored();
        self.rights_restored();
        self.evolve_restored();
        self.trust_restored();
        let cap = setting_of(self.module("diagnostics"), "runs", RUNS) as usize;
        while self.st.diagnostic_runs.len() > cap {
            self.st.diagnostic_runs.pop_front();
        }
    }

    // ---- inventory ---------------------------------------------------------

    /// Tells the Core whether an outside service it relies on answers. A
    /// change raises or resolves `connectivity.dependency-unreachable`.
    pub fn dependency_status(&mut self, id: &str, reachable: bool, now: u64) {
        self.now = now;
        let known =
            self.module("inventory")["dependencies"].as_array().is_some_and(|d| d.iter().any(|c| c["id"] == id));
        if !known {
            return;
        }
        let before = self.live.reachable.insert(id.to_string(), reachable);
        if before == Some(reachable) || (before.is_none() && reachable) {
            return;
        }
        if reachable {
            self.record("component.recovered", "component", "info", Some(id), "An outside service answers again");
            self.recovered(id);
        } else {
            self.record("component.failed", "component", "error", Some(id), "An outside service does not answer");
            self.raise(
                "connectivity.dependency-unreachable",
                "error",
                Some(id),
                Some("An outside service does not answer"),
            );
        }
    }

    fn component_status(&self, id: &str) -> &'static str {
        let worst = self
            .st
            .arrhythmias
            .values()
            .filter(|a| a["component"] == id && a["status"] != "resolved")
            .map(|a| severity_rank(a["severity"].as_str().unwrap_or("")))
            .max();
        match (worst, self.live.reachable.get(id)) {
            (_, Some(false)) | (Some(3), _) => "failing",
            (Some(1 | 2), _) => "degraded",
            _ => "healthy",
        }
    }

    /// Components, each parent before its children.
    fn components_in_order(&self, list: &str) -> Vec<Value> {
        let all: Vec<Value> = self.module("inventory")[list].as_array().cloned().unwrap_or_default();
        let ids: BTreeSet<String> = all.iter().map(|c| text(c, "id")).collect();
        let mut out = Vec::with_capacity(all.len());
        let mut placed = BTreeSet::new();
        let mut stack: Vec<Value> =
            all.iter().filter(|c| !c["parent"].as_str().is_some_and(|p| ids.contains(p))).rev().cloned().collect();
        while let Some(c) = stack.pop() {
            let id = text(&c, "id");
            if !placed.insert(id.clone()) {
                continue;
            }
            for child in all.iter().rev().filter(|x| x["parent"] == id.as_str()) {
                stack.push(child.clone());
            }
            out.push(c);
        }
        // Anything left is in a loop of parents: listed last, as it is.
        out.extend(all.into_iter().filter(|c| !placed.contains(&text(c, "id"))));
        out
    }

    pub(crate) fn component_message(&mut self, c: &Value) -> Value {
        let mut data = c.clone();
        strip_internal(&mut data);
        if let Some(m) = data.as_object_mut() {
            m.remove("probe");
        }
        // Calibration and service records kept since (13.2 rule 14).
        if let (Some(kept), Some(m)) = (self.service_fields(&text(c, "id")).cloned(), data.as_object_mut()) {
            for (k, v) in kept.as_object().into_iter().flatten() {
                m.insert(k.clone(), v.clone());
            }
        }
        if data.get("status").is_none() || self.component_status(&text(c, "id")) != "healthy" {
            data["status"] = json!(self.component_status(&text(c, "id")));
        }
        self.envelope("heart.component", data)
    }

    fn list_components(&mut self, list: &str, req: &Request) -> Step {
        let clearance = req.caller.clearance;
        let items: Vec<Value> = self
            .components_in_order(list)
            .iter()
            .map(|c| {
                let m = self.component_message(c);
                self.view(&m, clearance)
            })
            .collect();
        page(items, req)
    }

    // ---- config ------------------------------------------------------------

    fn settings(&self) -> Map<String, Value> {
        self.module("config")["settings"].as_object().cloned().unwrap_or_default()
    }

    fn setting_level(&self, name: &str) -> Level {
        self.module("config")["settings"][name]["privacy"].as_str().and_then(Level::parse).unwrap_or(Level::Internal)
    }

    fn defaults(&self) -> Map<String, Value> {
        self.settings().into_iter().filter_map(|(k, s)| s.get("default").cloned().map(|d| (k, d))).collect()
    }

    pub(crate) fn current_config(&self) -> Value {
        self.st.config_revisions.back().map_or(json!({}), |r| r["values"].clone())
    }

    /// The values of every setting now, `never-share` ones included, for the
    /// host to apply at start. `None` without the `config` module.
    pub fn config_values(&self) -> Option<Value> {
        self.module_on("config").then(|| self.current_config())
    }

    /// Creates the first revision from the defaults, or brings the newest
    /// revision in line with the settings declared now.
    fn config_seed(&mut self) {
        if !self.module("config")["settings"].is_object() {
            return;
        }
        let defaults = self.defaults();
        let settings = self.settings();
        let current = self.current_config();
        let mut values = Map::new();
        for (k, s) in &settings {
            let kept = current.get(k).filter(|v| schema::validate(&setting_schema(s), v, k).is_ok());
            if let Some(v) = kept.or_else(|| defaults.get(k)) {
                values.insert(k.clone(), v.clone());
            }
        }
        let values = Value::Object(values);
        if self.st.config_revisions.is_empty() || values != current {
            let revision = self.st.config_revisions.back().map_or(0, |r| r["revision"].as_u64().unwrap_or(0) + 1);
            self.push_revision(revision, values, "configuration");
        }
        self.refresh_secrets();
    }

    fn push_revision(&mut self, revision: u64, values: Value, by: &str) {
        let cap = setting_of(self.module("config"), "history", CONFIG_HISTORY) as usize;
        while self.st.config_revisions.len() >= cap {
            self.st.config_revisions.pop_front();
        }
        self.st.config_revisions.push_back(json!({"revision": revision, "appliedAt": rfc3339(self.now),
            "values": values, "changedBy": by}));
        self.dirty = true;
    }

    fn refresh_secrets(&mut self) {
        let current = self.current_config();
        self.live.secrets = self
            .settings()
            .keys()
            .filter(|k| self.setting_level(k) >= Level::Private)
            .filter_map(|k| current[k.as_str()].as_str().map(ToString::to_string))
            .filter(|s| s.len() >= 4)
            .collect();
    }

    /// Owner levels for a `heart.config` message: each setting's own.
    fn config_levels(&self) -> Vec<(String, Level)> {
        self.settings()
            .keys()
            .map(|k| (format!("/values/{}", k.replace('~', "~0").replace('/', "~1")), self.setting_level(k)))
            .filter(|(_, l)| *l > Level::Internal)
            .collect()
    }

    fn config_view(&mut self, revision: &Value, clearance: Level) -> Value {
        let mut data = revision.clone();
        strip_internal(&mut data);
        let msg = self.envelope("heart.config", data);
        view_message_with(&self.table, &self.cfg.card, &msg, clearance, &self.config_levels())
    }

    /// Checks a merge patch against the settings, as the caller may change
    /// them. Returns the whole result and every problem found.
    fn config_check(&self, patch: &Value, base: &Value, clearance: Level) -> (Value, Vec<Problem>) {
        let settings = self.settings();
        let defaults = self.defaults();
        let mut values = base.as_object().cloned().unwrap_or_default();
        let mut problems = Vec::new();
        let Some(patch) = patch.as_object() else {
            return (
                Value::Object(values),
                vec![(String::new(), "invalid-request", "The patch must be an object".into())],
            );
        };
        for (k, v) in patch {
            // One value, one target: a property's value is written as the
            // property, never through config (API Standard 13.2 rule 2).
            if self.customs.get(k).is_some_and(|d| d["kind"] == "property") {
                problems.push((
                    k.clone(),
                    "invalid-request",
                    format!("{k} is a property: write it with PUT /heart/v1/properties/{k}"),
                ));
                continue;
            }
            let Some(s) = settings.get(k) else {
                problems.push((k.clone(), "invalid-request", "No such setting".to_string()));
                continue;
            };
            let level = self.setting_level(k);
            if level == Level::NeverShare {
                problems.push((
                    k.clone(),
                    "insufficient-clearance",
                    "A never-share setting is changed only on the device".into(),
                ));
                continue;
            }
            if level > clearance {
                problems.push((k.clone(), "insufficient-clearance", "This setting needs higher clearance".into()));
                continue;
            }
            if v.is_null() {
                match defaults.get(k) {
                    Some(d) => values.insert(k.clone(), d.clone()),
                    None => values.remove(k),
                };
                continue;
            }
            if let Err(e) = schema::validate(&json!({"type": s["type"]}), v, k) {
                problems.push((k.clone(), "invalid-request", e));
                continue;
            }
            let n = v.as_f64().unwrap_or(0.0);
            let below = s["minimum"].as_f64().is_some_and(|m| n < m);
            let above = s["maximum"].as_f64().is_some_and(|m| n > m);
            if below || above {
                problems.push((
                    k.clone(),
                    "out-of-range",
                    format!("{k} is outside {}..{}", s["minimum"], s["maximum"]),
                ));
                continue;
            }
            if let Err(e) = schema::validate(&setting_schema(s), v, k) {
                problems.push((k.clone(), "invalid-request", e));
                continue;
            }
            values.insert(k.clone(), v.clone());
        }
        (Value::Object(values), problems)
    }

    fn config_problem(problems: &[Problem]) -> Step {
        let pick = |code: &str| problems.iter().find(|p| p.1 == code);
        let (status, p) = match (pick("insufficient-clearance"), pick("invalid-request")) {
            (Some(p), _) => (403, p),
            (None, Some(p)) => (400, p),
            _ => (422, &problems[0]),
        };
        let detail = if p.0.is_empty() { p.2.clone() } else { format!("{}: {}", p.0, p.2) };
        fail(status, p.1, &detail)
    }

    /// The checked result of `PATCH /config` or `POST /config/rollback`,
    /// before any approval: `Err` holds the refusal.
    pub(crate) fn config_candidate(&self, id: &str, body: &Value, clearance: Level) -> Result<Value, Step> {
        let current = self.current_config();
        if !body.is_object() {
            return Err(fail(400, "invalid-request", "The body must be a JSON object"));
        }
        let (candidate, problems) = if id == "postConfigRollback" {
            if body.as_object().is_some_and(|m| m.keys().any(|k| k != "revision")) {
                return Err(fail(400, "invalid-request", "Send {\"revision\": n}"));
            }
            let Some(n) = body["revision"].as_u64() else {
                return Err(fail(400, "invalid-request", "revision must be a whole number"));
            };
            let Some(old) = self.st.config_revisions.iter().find(|r| r["revision"].as_u64() == Some(n)) else {
                return Err(fail(404, "not-found", "That revision is not kept"));
            };
            // never-share settings keep their value: they change only on the device.
            let mut patch = Map::new();
            for k in self.settings().keys() {
                if self.setting_level(k) == Level::NeverShare || old["values"].get(k) == current.get(k) {
                    continue;
                }
                patch.insert(k.clone(), old["values"].get(k).cloned().unwrap_or(Value::Null));
            }
            self.config_check(&Value::Object(patch), &current, clearance)
        } else {
            self.config_check(body, &current, clearance)
        };
        if problems.is_empty() {
            Ok(candidate)
        } else {
            Err(Self::config_problem(&problems))
        }
    }

    fn config_change(&mut self, id: &str, body: &Value, req: &Request) -> Step {
        let candidate = match self.config_candidate(id, body, req.caller.clearance) {
            Ok(c) => c,
            Err(step) => return step,
        };
        if self.live.applying {
            return fail(409, "conflict", "Another configuration change is being applied");
        }
        let action = self.current_action.clone();
        let changed_by = action
            .as_ref()
            .and_then(|a| self.st.actions.get(a))
            .and_then(|a| a.pointer("/initiator/id").or_else(|| a.pointer("/initiator/onBehalfOf")).cloned())
            .and_then(|v| v.as_str().map(ToString::to_string))
            .or_else(|| req.caller.principal.clone())
            .unwrap_or_else(|| "unknown".to_string());
        let revision = self.st.config_revisions.back().map_or(0, |r| r["revision"].as_u64().unwrap_or(0) + 1);
        if let Some(a) = &action {
            self.set_action(a, "running", None);
        }
        self.live.applying = true;
        let token = self.token(Cont::ApplyConfig {
            action: action.clone(),
            revision,
            values: candidate.clone(),
            changed_by,
            clearance: req.caller.clearance,
        });
        Step::Effect { token, effect: Effect::ApplyConfig { action, revision, values: candidate } }
    }

    pub(crate) fn finish_config(
        &mut self,
        action: Option<String>,
        revision: u64,
        values: Value,
        changed_by: &str,
        result: Result<Value, String>,
        clearance: Level,
    ) -> Step {
        self.live.applying = false;
        match result {
            Ok(_) => {
                self.push_revision(revision, values, changed_by);
                self.refresh_secrets();
                self.record(
                    "system.config.changed",
                    "system",
                    "warning",
                    None,
                    &format!("Configuration revision {revision} applied"),
                );
                let rev = self.st.config_revisions.back().cloned().unwrap_or(Value::Null);
                match action {
                    Some(a) => {
                        let view = self.config_view(&rev, Level::Private);
                        if let Some(x) = self.st.actions.get_mut(&a) {
                            x["result"] = view["data"].clone();
                        }
                        self.set_action(&a, "succeeded", None);
                        self.reply_action_at(&a, clearance, 200)
                    }
                    None => {
                        let view = self.config_view(&rev, clearance);
                        done(finish(200, CLOUDEVENT, view.to_string().into_bytes()))
                    }
                }
            }
            Err(e) => {
                let e = redact(&e, &self.live.secrets);
                if let Some(a) = &action {
                    self.set_action(a, "failed", Some(&e));
                }
                self.record("system.config.failed", "system", "error", None, &e);
                native_problem(&e)
            }
        }
    }

    fn config_validate(&mut self, body: &Value, req: &Request) -> Step {
        if !body.is_object() {
            return fail(400, "invalid-request", "The body must be a JSON object");
        }
        let current = self.current_config();
        let (_, problems) = self.config_check(body, &current, req.caller.clearance);
        let errors: Vec<Value> =
            problems.iter().map(|(s, c, d)| json!({"setting": s, "code": c, "detail": d})).collect();
        let revision = self.st.config_revisions.back().map_or(json!(0), |r| r["revision"].clone());
        json_reply(200, &json!({"valid": errors.is_empty(), "revision": revision, "errors": errors}))
    }

    fn config_history(&mut self, req: &Request) -> Step {
        let clearance = req.caller.clearance;
        let revisions: Vec<Value> = self.st.config_revisions.iter().rev().cloned().collect();
        let gap = self.st.config_revisions.front().is_some_and(|r| r["revision"].as_u64() != Some(0));
        let items: Vec<Value> = revisions.iter().map(|r| self.config_view(r, clearance)).collect();
        match page(items, req) {
            Step::Done(mut r) if r.status == 200 => {
                let mut body = r.json();
                body["gap"] = json!(gap);
                r.body = body.to_string().into_bytes();
                done(r)
            }
            other => other,
        }
    }

    // ---- telemetry ---------------------------------------------------------

    fn declared_metric(&self, name: &str) -> Option<Value> {
        self.module("telemetry")["metrics"].as_array()?.iter().find(|m| m["name"] == name).cloned()
    }

    fn include_all(&self) -> bool {
        let t = self.module("telemetry");
        t["includeAll"].as_bool().unwrap_or_else(|| t["metrics"].as_array().is_none_or(Vec::is_empty))
    }

    /// The level of a metric's points: its own, or its property's.
    fn metric_level(&self, name: &str) -> Level {
        if let Some(l) = self.declared_metric(name).and_then(|m| m["privacy"].as_str().and_then(Level::parse)) {
            return l;
        }
        match self.customs.get(name) {
            Some(d) => d["privacy"].as_str().and_then(Level::parse).unwrap_or(Level::Private),
            None => Level::Internal,
        }
    }

    /// Keeps one point of a metric, if the `telemetry` module is offered.
    pub(crate) fn metric_point(&mut self, name: &str, value: f64) {
        if !self.module_on("telemetry") || !value.is_finite() || name.is_empty() || name.len() > 200 {
            return;
        }
        if self.declared_metric(name).is_none() && !self.include_all() {
            return;
        }
        if self.metric_level(name) == Level::NeverShare {
            return;
        }
        let t = self.module("telemetry");
        let cap = setting_of(t, "pointsPerMetric", POINTS_PER_METRIC) as usize;
        let every = t["sampleEverySec"].as_u64().unwrap_or(10).min(86_400) * 1000;
        let most = setting_of(t, "maxMetrics", MAX_METRICS) as usize;
        if !self.live.points.contains_key(name) && self.live.points.len() >= most {
            return;
        }
        let now = self.now;
        let ring = self.live.points.entry(name.to_string()).or_default();
        match ring.back_mut() {
            Some(last) if now.saturating_sub(last.0) < every => *last = (last.0, value),
            _ => {
                if ring.len() >= cap {
                    ring.pop_front();
                }
                ring.push_back((now, value));
            }
        }
    }

    fn metric_names(&self) -> Vec<String> {
        let mut names: BTreeSet<String> = self.module("telemetry")["metrics"]
            .as_array()
            .into_iter()
            .flatten()
            .filter_map(|m| m["name"].as_str().map(ToString::to_string))
            .collect();
        names.extend(self.live.points.keys().cloned());
        names.into_iter().filter(|n| self.metric_level(n) != Level::NeverShare).collect()
    }

    fn metric_head(&self, name: &str) -> Value {
        let declared = self.declared_metric(name).unwrap_or(Value::Null);
        let mut data = json!({"name": name, "kind": declared["kind"].as_str().unwrap_or("gauge")});
        let unit = declared["unit"].as_str().or_else(|| self.customs.get(name).and_then(|d| d["unit"].as_str()));
        if let Some(u) = unit {
            data["unit"] = json!(u);
        }
        data
    }

    fn metric_series(&mut self, name: &str, req: &Request) -> Step {
        if !self.metric_names().iter().any(|n| n == name) {
            return fail(404, "not-found", "No such metric");
        }
        let (from, to) = match (time_param(req, "from"), time_param(req, "to")) {
            (Ok(f), Ok(t)) => (f, t),
            (Err(s), _) | (_, Err(s)) => return s,
        };
        if from.zip(to).is_some_and(|(f, t)| f > t) {
            return fail(400, "invalid-request", "from is after to");
        }
        let step = match req.param("step") {
            None => None,
            Some(s) => match s.parse::<u64>() {
                Ok(n) if n >= 1 => Some(n.min(31_536_000) * 1000),
                _ => return fail(400, "invalid-request", "step must be a whole number of seconds, at least 1"),
            },
        };
        let mut data = self.metric_head(name);
        let counter = data["kind"] == "counter";
        let kept: Vec<(u64, f64)> = self
            .live
            .points
            .get(name)
            .map(|r| {
                r.iter().copied().filter(|(t, _)| from.is_none_or(|f| *t >= f) && to.is_none_or(|x| *t <= x)).collect()
            })
            .unwrap_or_default();
        let points: Vec<(u64, f64)> = match step {
            None => kept,
            Some(step) => {
                let origin = from.unwrap_or_else(|| kept.first().map_or(0, |p| p.0));
                let mut buckets: Vec<(u64, f64, u32)> = Vec::new();
                for (t, v) in kept {
                    let start = origin + (t - origin.min(t)) / step * step;
                    match buckets.last_mut() {
                        Some(b) if b.0 == start => {
                            b.1 = if counter { v } else { b.1 + v };
                            b.2 += 1;
                        }
                        _ => buckets.push((start, v, 1)),
                    }
                }
                buckets.into_iter().map(|(t, v, n)| (t, if counter { v } else { v / f64::from(n) })).collect()
            }
        };
        data["points"] =
            Value::Array(points.into_iter().map(|(t, v)| json!({"time": rfc3339(t), "value": v})).collect());
        let msg = self.envelope("heart.metric", data);
        let level = self.metric_level(name);
        let more = if level > Level::Internal { vec![("/points".to_string(), level)] } else { Vec::new() };
        let view = view_message_with(&self.table, &self.cfg.card, &msg, req.caller.clearance, &more);
        done(finish(200, CLOUDEVENT, view.to_string().into_bytes()))
    }

    /// Adds a line from the host's own log (`{"log", "severity", "component"}`).
    /// Secrets are removed before it is kept.
    pub fn host_log(&mut self, entry: &Value, now: u64) -> Result<(), String> {
        self.now = now;
        if self.live.logs.is_none() {
            return Err("the telemetry module is not offered".to_string());
        }
        let message = entry["log"].as_str().or_else(|| entry["message"].as_str()).ok_or("log needs a message")?;
        let severity = entry["severity"].as_str().unwrap_or("info");
        if !matches!(severity, "info" | "warning" | "error" | "critical") {
            return Err("bad severity".to_string());
        }
        let component = entry["component"].as_str().filter(|c| !c.is_empty() && c.len() <= 200);
        self.push_log(severity, component, message, json!({"source": "host"}));
        Ok(())
    }

    /// The Core's own log: every Rhythm event, while telemetry is offered.
    pub(crate) fn log_event(
        &mut self,
        name: &str,
        category: &str,
        severity: &str,
        component: Option<&str>,
        summary: &str,
    ) {
        if self.live.logs.is_some() {
            self.push_log(
                severity,
                component,
                summary,
                json!({"source": "heart", "event": name, "category": category}),
            );
        }
    }

    fn push_log(&mut self, severity: &str, component: Option<&str>, message: &str, attributes: Value) {
        let max = setting_of(self.module("telemetry"), "maxLineBytes", MAX_LINE_BYTES) as usize;
        let message = cut(&redact(&cut(message, max + 4096), &self.live.secrets), max);
        let Some(sequence) = self.live.logs.as_ref().map(BoundedLog::next_sequence) else { return };
        let mut data = json!({"sequence": sequence, "time": rfc3339(self.now), "severity": severity,
            "message": message, "attributes": attributes});
        if let Some(c) = component {
            data["component"] = json!(c);
        }
        let msg = self.envelope("heart.log", data);
        if let Some(logs) = self.live.logs.as_mut() {
            logs.push(severity, msg.clone());
        }
        self.outbox.push(msg);
    }

    fn logs(&mut self, req: &Request) -> Step {
        let clearance = req.caller.clearance;
        let (since, until) = match (time_param(req, "since"), time_param(req, "until")) {
            (Ok(s), Ok(u)) => (s, u),
            (Err(s), _) | (_, Err(s)) => return s,
        };
        let floor = match req.param("minSeverity") {
            None => 0,
            Some(s @ ("info" | "warning" | "error" | "critical")) => severity_rank(s),
            Some(_) => return fail(400, "invalid-request", "minSeverity must be info, warning, error or critical"),
        };
        let component = req.param("component").map(ToString::to_string);
        let cursor = match req.param("cursor") {
            None => None,
            Some(c) => match c.parse::<u64>() {
                Ok(n) => Some(n.min(u64::MAX - 1)),
                Err(_) => return fail(400, "invalid-request", "cursor is not one this system gave"),
            },
        };
        let n = limit(req);
        let Some(log) = self.live.logs.as_ref() else {
            return fail(501, "not-implemented", "Not offered by this system");
        };
        let (all, _, gap) = log.after(cursor, usize::MAX);
        let mut picked: Vec<Value> = Vec::new();
        let mut more = false;
        for m in all {
            let t = parse_rfc3339(m["time"].as_str().unwrap_or("")).unwrap_or(0);
            let keep = since.is_none_or(|s| t >= s)
                && until.is_none_or(|u| t <= u)
                && severity_rank(m["data"]["severity"].as_str().unwrap_or("")) >= floor
                && component.as_ref().is_none_or(|c| m["data"]["component"] == c.as_str());
            if keep {
                if picked.len() == n {
                    more = true;
                    break;
                }
                picked.push(m.clone());
            }
        }
        let next = if more { picked.last().map(|m| json!(format!("{}", m["data"]["sequence"]))) } else { None };
        let items: Vec<Value> = picked.iter().map(|m| self.view(m, clearance)).collect();
        json_reply(200, &json!({"items": items, "nextCursor": next, "gap": gap}))
    }

    // ---- diagnostics -------------------------------------------------------

    pub(crate) fn test_def(&self, name: &str) -> Option<Value> {
        self.module("diagnostics")["tests"].as_array()?.iter().find(|t| t["name"] == name).cloned()
    }

    fn list_diagnostics(&mut self, req: &Request) -> Step {
        let clearance = req.caller.clearance;
        let mut items = Vec::new();
        let tests = self.module("diagnostics")["tests"].as_array().cloned().unwrap_or_default();
        for t in tests {
            let name = text(&t, "name");
            let data = json!({"id": name_uuid(&name), "test": name, "status": "available",
                "disruptive": t["disruptive"] == true});
            let m = self.envelope("heart.diagnostic", data);
            items.push(self.view(&m, clearance));
        }
        let runs: Vec<Value> = self.st.diagnostic_runs.iter().rev().cloned().collect();
        for r in runs {
            let m = self.envelope("heart.diagnostic", r);
            items.push(self.view(&m, clearance));
        }
        page(items, req)
    }

    /// Refuses a self-test request that could never run, before any approval.
    pub(crate) fn test_refusal(&self, name: &str, body: &Value) -> Result<Value, Step> {
        let Some(def) = self.test_def(name) else {
            return Err(fail(404, "not-found", "No such test"));
        };
        if !body.is_object() || body.as_object().is_some_and(|m| !m.is_empty()) {
            return Err(fail(
                400,
                "invalid-request",
                "A test takes an empty object, with actionId and presence if needed",
            ));
        }
        Ok(def)
    }

    fn run_test(&mut self, name: &str, body: &Value, req: &Request) -> Step {
        let def = match self.test_refusal(name, body) {
            Ok(d) => d,
            Err(step) => return step,
        };
        if self.st.diagnostic_runs.iter().any(|r| r["test"] == name && r["status"] == "running") {
            return fail(409, "conflict", "This test is already running");
        }
        let disruptive = def["disruptive"] == true;
        let action = if disruptive {
            let a = match self.current_action.clone() {
                Some(a) => a,
                None => {
                    let operation = format!("POST /heart/v1/diagnostics/{name}");
                    let a = self.new_action(
                        &operation,
                        "write",
                        json!({"kind": req.caller.kind.as_str(), "id": req.caller.principal}),
                        body.clone(),
                    );
                    if let Some(x) = self.st.actions.get_mut(&a) {
                        x.as_object_mut().map(|m| m.remove("capability"));
                        x["operation"] = json!(operation);
                    }
                    a
                }
            };
            if let Some(x) = self.st.actions.get_mut(&a) {
                x["cancellable"] = json!(def["cancellable"] == true);
            }
            self.set_action(&a, "running", None);
            Some(a)
        } else {
            None
        };
        let cap = setting_of(self.module("diagnostics"), "runs", RUNS) as usize;
        while self.st.diagnostic_runs.len() >= cap {
            match self.st.diagnostic_runs.iter().position(|r| r["status"] != "running") {
                Some(at) => {
                    self.st.diagnostic_runs.remove(at);
                }
                None => return fail(409, "conflict", "Too many tests are running"),
            }
        }
        let run = self.uuid();
        self.st.diagnostic_runs.push_back(json!({"id": run, "test": name, "status": "running",
            "disruptive": disruptive, "startedAt": rfc3339(self.now)}));
        self.dirty = true;
        self.record("system.diagnostic.started", "system", "info", None, &format!("Self-test {name} started"));
        let timeout_sec = def["timeoutSec"].as_u64().unwrap_or(TEST_TIMEOUT_SEC.0).clamp(1, TEST_TIMEOUT_SEC.1);
        let token =
            self.token(Cont::Diagnostic { run: run.clone(), action: action.clone(), clearance: req.caller.clearance });
        Step::Effect { token, effect: Effect::Diagnostic { run, test: name.to_string(), action, timeout_sec } }
    }

    pub(crate) fn finish_test(
        &mut self,
        run: &str,
        action: Option<String>,
        result: Result<Value, String>,
        clearance: Level,
    ) -> Step {
        let secrets = self.live.secrets.clone();
        let stopped = action.as_ref().is_some_and(|a| self.cancel_requested(a));
        let (status, findings, failed) = match &result {
            Ok(v) if v["cancelled"] == true && stopped => ("skipped", vec![json!("Cancelled before the end")], false),
            Ok(v) => {
                let list: Vec<Value> = v["findings"]
                    .as_array()
                    .into_iter()
                    .flatten()
                    .filter_map(Value::as_str)
                    .take(20)
                    .map(|f| json!(cut(&redact(f, &secrets), 500)))
                    .collect();
                (if v["passed"] == true { "passed" } else { "failed" }, list, false)
            }
            Err(e) => ("failed", vec![json!(cut(&redact(e, &secrets), 500))], true),
        };
        let mut data = Value::Null;
        if let Some(r) = self.st.diagnostic_runs.iter_mut().find(|r| r["id"] == run) {
            r["status"] = json!(status);
            r["findings"] = json!(findings);
            data = r.clone();
        }
        self.dirty = true;
        let test = text(&data, "test");
        let (event, severity) = if status == "passed" {
            ("system.diagnostic.passed", "info")
        } else {
            ("system.diagnostic.failed", "warning")
        };
        self.record(event, "system", severity, None, &format!("Self-test {test}: {status}"));
        match action {
            Some(a) => {
                if let Some(x) = self.st.actions.get_mut(&a) {
                    x["result"] = data.clone();
                    x["cancellable"] = json!(false);
                }
                let end = match (stopped && status == "skipped", failed) {
                    (true, _) => "cancelled",
                    (_, true) => "failed",
                    _ => "succeeded",
                };
                let error =
                    if failed { findings.first().and_then(Value::as_str).map(ToString::to_string) } else { None };
                self.set_action(&a, end, error.as_deref());
                self.reply_action_at(&a, clearance, 0)
            }
            None => {
                let m = self.envelope("heart.diagnostic", data);
                self.reply(&m, clearance)
            }
        }
    }

    fn bundle(&mut self, body: &Value, req: &Request) -> Step {
        let Some(map) = body.as_object() else {
            return fail(400, "invalid-request", "The body must be a JSON object");
        };
        if map.keys().any(|k| !matches!(k.as_str(), "since" | "until" | "include" | "maxBytes")) {
            return fail(400, "invalid-request", "The body is {since, until, include, maxBytes}, all optional");
        }
        let time = |k: &str| match body.get(k) {
            None => Ok(None),
            Some(v) => v.as_str().and_then(parse_rfc3339).map(Some).ok_or(()),
        };
        let (Ok(since), Ok(until)) = (time("since"), time("until")) else {
            return fail(400, "invalid-request", "since and until must be RFC 3339 times");
        };
        let offered: Vec<&str> = BUNDLE_SECTIONS
            .iter()
            .copied()
            .filter(|s| match *s {
                "logs" | "metrics" => self.module_on("telemetry"),
                "config" => self.module_on("config"),
                "components" => self.module_on("inventory"),
                _ => true,
            })
            .collect();
        let include: Vec<String> = match body.get("include") {
            None => offered.iter().map(ToString::to_string).collect(),
            Some(Value::Array(a)) => {
                let mut out = Vec::new();
                for v in a {
                    match v.as_str() {
                        Some(s) if BUNDLE_SECTIONS.contains(&s) => {
                            if offered.contains(&s) && !out.iter().any(|x| x == s) {
                                out.push(s.to_string());
                            }
                        }
                        _ => return fail(400, "invalid-request", "include lists sections such as logs and config"),
                    }
                }
                out
            }
            Some(_) => return fail(400, "invalid-request", "include must be an array"),
        };
        let cap = setting_of(self.module("diagnostics"), "bundleMaxBytes", BUNDLE_MAX_BYTES);
        let max = match body.get("maxBytes") {
            None => cap,
            Some(v) => match v.as_u64() {
                Some(n) if n >= 1024 => n.min(cap),
                _ => return fail(400, "invalid-request", "maxBytes must be a whole number, at least 1024"),
            },
        } as usize;
        // Never above private, so never-share data cannot be in it.
        let clearance = req.caller.clearance.min(Level::Private);
        let in_time = |m: &Value| {
            let t = parse_rfc3339(m["time"].as_str().unwrap_or("")).unwrap_or(0);
            since.is_none_or(|s| t >= s) && until.is_none_or(|u| t <= u)
        };
        let mut sections: Vec<(String, Vec<Value>, bool)> = Vec::new(); // (name, items, is a list)
        for s in &include {
            let items: Vec<Value> = match s.as_str() {
                "logs" => {
                    let all: Vec<Value> = self
                        .live
                        .logs
                        .as_ref()
                        .map(|l| l.after(None, usize::MAX).0.into_iter().filter(|m| in_time(m)).cloned().collect())
                        .unwrap_or_default();
                    all.iter().map(|m| self.view(m, clearance)["data"].clone()).collect()
                }
                "rhythm" => {
                    if !self.stream_allowed("rhythm", clearance) {
                        continue;
                    }
                    let all: Vec<Value> =
                        self.st.rhythm.after(None, usize::MAX).0.into_iter().filter(|m| in_time(m)).cloned().collect();
                    all.iter().map(|m| self.view(m, clearance)["data"].clone()).collect()
                }
                "config" => {
                    let rev = self.st.config_revisions.back().cloned().unwrap_or(Value::Null);
                    vec![self.config_view(&rev, clearance)["data"].clone()]
                }
                "components" => {
                    let mut all = self.components_in_order("components");
                    all.extend(self.components_in_order("dependencies"));
                    all.iter()
                        .map(|c| {
                            let m = self.component_message(c);
                            self.view(&m, clearance)["data"].clone()
                        })
                        .collect()
                }
                "diagnostics" => {
                    let runs: Vec<Value> = self.st.diagnostic_runs.iter().cloned().collect();
                    runs.into_iter()
                        .map(|r| {
                            let m = self.envelope("heart.diagnostic", r);
                            self.view(&m, clearance)["data"].clone()
                        })
                        .collect()
                }
                "metrics" => {
                    let names = self.metric_names();
                    names
                        .iter()
                        .map(|n| {
                            let mut data = self.metric_head(n);
                            let last = self.live.points.get(n).and_then(|r| r.back().copied());
                            if let Some((t, v)) = last.filter(|_| self.metric_level(n) <= clearance) {
                                data["points"] = json!([{"time": rfc3339(t), "value": v}]);
                            }
                            let m = self.envelope("heart.metric", data);
                            self.view(&m, clearance)["data"].clone()
                        })
                        .collect()
                }
                _ => {
                    let p = self.pulse();
                    vec![self.view(&p, clearance)["data"].clone()]
                }
            };
            let list = matches!(s.as_str(), "logs" | "rhythm" | "components" | "diagnostics" | "metrics");
            sections.push((s.clone(), items, list));
        }
        // Keep within maxBytes: the oldest log lines go first, then the
        // oldest Rhythm events, then whole sections, largest first.
        let size = |sections: &[(String, Vec<Value>, bool)]| {
            sections
                .iter()
                .map(|(n, i, _)| n.len() + 8 + i.iter().map(|v| v.to_string().len() + 1).sum::<usize>())
                .sum::<usize>()
                + 256
        };
        let mut bytes = size(&sections);
        let mut truncated = false;
        for name in ["logs", "rhythm"] {
            if let Some((_, items, _)) = sections.iter_mut().find(|(n, _, _)| n == name) {
                let mut cut_at = 0;
                while bytes > max && cut_at < items.len() {
                    bytes -= items[cut_at].to_string().len() + 1;
                    cut_at += 1;
                }
                if cut_at > 0 {
                    items.drain(..cut_at);
                    truncated = true;
                }
            }
        }
        while bytes > max && !sections.is_empty() {
            let biggest = (0..sections.len())
                .max_by_key(|&i| sections[i].1.iter().map(|v| v.to_string().len()).sum::<usize>())
                .unwrap_or(0);
            sections.remove(biggest);
            truncated = true;
            bytes = size(&sections);
        }
        let counts: Vec<String> = sections.iter().map(|(n, i, _)| format!("{n}: {}", i.len())).collect();
        let mut out = Map::new();
        for (name, items, list) in sections {
            let value = if list { Value::Array(items) } else { items.into_iter().next().unwrap_or(Value::Null) };
            out.insert(name, value);
        }
        let mut bundle = json!({"include": include, "bytes": bytes.min(max), "maxBytes": max,
            "truncated": truncated, "sections": out});
        if let Some(s) = since {
            bundle["since"] = json!(rfc3339(s));
        }
        if let Some(u) = until {
            bundle["until"] = json!(rfc3339(u));
        }
        let id = self.uuid();
        let data = json!({"id": id, "test": "bundle", "status": "passed", "disruptive": false,
            "startedAt": rfc3339(self.now), "findings": counts, "bundle": bundle});
        self.record("system.diagnostic.bundle", "system", "info", None, "A support bundle was built");
        let msg = self.envelope("heart.diagnostic", data);
        let mut view = self.view(&msg, req.caller.clearance);
        // The bundle holds data up to the clearance it was built at.
        let said = view["heartprivacy"].as_str().and_then(Level::parse).unwrap_or(Level::Public);
        if view["data"].get("bundle").is_some() && clearance > said {
            view["heartprivacy"] = json!(clearance.as_str());
        }
        done(finish(200, CLOUDEVENT, view.to_string().into_bytes()))
    }

    // ---- routing -----------------------------------------------------------

    /// The operations of these four modules.
    pub(crate) fn module_op(&mut self, id: &str, name: &str, body: &Value, req: &Request) -> Step {
        let module = match id {
            "getComponents" | "getComponentsId" | "getDependencies" => "inventory",
            "getConfig" | "patchConfig" | "postConfigValidate" | "getConfigHistory" | "postConfigRollback" => "config",
            "getMetrics" | "getMetricsName" | "getLogs" => "telemetry",
            _ => "diagnostics",
        };
        // Reached through /serve too, which does not check the Card.
        if !self.module_on(module) {
            return fail(501, "not-implemented", "Not offered by this system");
        }
        let clearance = req.caller.clearance;
        match id {
            "getComponents" => self.list_components("components", req),
            "getDependencies" => self.list_components("dependencies", req),
            "getComponentsId" => {
                let mut all = self.components_in_order("components");
                all.extend(self.components_in_order("dependencies"));
                match all.iter().find(|c| c["id"] == name) {
                    Some(c) => {
                        let m = self.component_message(&c.clone());
                        self.reply(&m, clearance)
                    }
                    None => fail(404, "not-found", "No such component"),
                }
            }
            "getConfig" => {
                let rev = self.st.config_revisions.back().cloned().unwrap_or(json!({"revision": 0, "values": {}}));
                let view = self.config_view(&rev, clearance);
                done(finish(200, CLOUDEVENT, view.to_string().into_bytes()))
            }
            "patchConfig" | "postConfigRollback" => self.config_change(id, body, req),
            "postConfigValidate" => self.config_validate(body, req),
            "getConfigHistory" => self.config_history(req),
            "getMetrics" => {
                let names = self.metric_names();
                let items: Vec<Value> = names
                    .iter()
                    .map(|n| {
                        let data = self.metric_head(n);
                        let m = self.envelope("heart.metric", data);
                        self.view(&m, clearance)
                    })
                    .collect();
                page(items, req)
            }
            "getMetricsName" => self.metric_series(name, req),
            "getLogs" => self.logs(req),
            "getDiagnostics" => self.list_diagnostics(req),
            "postDiagnosticsBundle" => self.bundle(body, req),
            _ => self.run_test(name, body, req),
        }
    }
}

/// A setting's declaration as a schema for [`schema::validate`]: without
/// `privacy`, which is not a schema keyword.
fn setting_schema(s: &Value) -> Value {
    let mut out = s.clone();
    if let Some(m) = out.as_object_mut() {
        m.remove("privacy");
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn redaction_removes_secrets() {
        let s = vec!["hunter22".to_string()];
        assert_eq!(redact("login with hunter22 ok", &s), "login with [redacted] ok");
        assert_eq!(redact("password=abc user=bob", &[]), "password=[redacted] user=bob");
        assert_eq!(redact("Authorization: Bearer xyz.abc", &[]), "Authorization: Bearer [redacted]");
        assert_eq!(redact("api_key: 1234 next", &[]), "api_key: [redacted] next");
        assert_eq!(redact("nothing here", &[]), "nothing here");
    }

    #[test]
    fn cut_keeps_characters_whole() {
        assert_eq!(cut("héllo", 2), "h");
        assert_eq!(cut("abc", 10), "abc");
    }
}
