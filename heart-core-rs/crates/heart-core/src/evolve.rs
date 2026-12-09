//! The modules `ai` and `evolving` (API Standard 7, 11 and 13.2 rules 11 and
//! 18): the AI policy and model use, model pins with a regression suite
//! before each adoption, lessons and feedback. The host runs the regression
//! suite ([`Effect::Regression`]); the Core decides whether a model is pinned.
//!
//! Settings, all optional, in [`Config::modules`](crate::Config):
//!
//! - `ai`: `{"modes": ["org-proxy"], "providers": [], "regions": [], "uses",
//!   "dailyBudgetUsd", "monthlyBudgetUsd", "maxCallUsd", "allowFallback": true,
//!   "usageDays": 90}`. Budgets not given come from [`Config`](crate::Config).
//! - `evolving`: `{"suite": "name", "purposes": ["explain", "serve",
//!   "propose", "plan", "chat"], "candidates": 20, "feedback": 500,
//!   "timeoutSec": 300}`. Without `suite`, no pin can change.
//!
//! Every store is bounded, with the defaults above and hard ceilings.
use crate::api::{done, fail, finish};
use crate::core_impl::{strip_internal, text, Cont, Core, Request, Step};
use crate::manage::only_keys;
use crate::modules::{cut, page, setting_of, valid_name};
use crate::time::{civil_from_days, rfc3339};
use crate::vocab::Level;
use crate::Effect;
use alloc::{
    format,
    string::{String, ToString},
    vec::Vec,
};
use serde_json::{json, Map, Value};
use sha2::{Digest, Sha256};

/// Days of model use kept, by default and at most.
pub const USAGE_DAYS: (u64, u64) = (90, 3660);
/// Candidate models kept, by default and at most.
pub const CANDIDATES: (u64, u64) = (20, 200);
/// Ratings kept, by default and at most.
pub const FEEDBACK: (u64, u64) = (500, 10_000);
/// Longest a regression suite may take, in seconds, by default and at most.
pub const REGRESSION_TIMEOUT_SEC: (u64, u64) = (300, 3600);
/// The uses of a model (API Standard 7.4).
pub const USES: [&str; 5] = ["explain", "serve", "propose", "plan", "chat"];
const MODES: [&str; 2] = ["byok", "org-proxy"];
const DAY_MS: u64 = 86_400_000;
const DEFAULT_CURRENCY: &str = "USD";
const TZ_RULE: &str = "timezone is UTC or a fixed offset from UTC, such as -08:00 or +05:30";

/// An ISO 4217 currency code: three capital letters.
fn valid_currency(c: &str) -> bool {
    c.len() == 3 && c.bytes().all(|b| b.is_ascii_uppercase())
}

/// Minutes east of UTC for a time zone this Core can count days in. It has
/// no time-zone database, so it takes `UTC` (or `Etc/UTC`) and a fixed
/// offset `+HH:MM` or `-HH:MM` from -12:00 to +14:00; an owner whose clocks
/// change for summer sets the new offset then.
pub(crate) fn tz_offset_min(tz: &str) -> Option<i64> {
    if matches!(tz, "UTC" | "Etc/UTC") {
        return Some(0);
    }
    let b = tz.as_bytes();
    if b.len() != 6
        || !matches!(b[0], b'+' | b'-')
        || b[3] != b':'
        || !b[1..3].iter().chain(&b[4..6]).all(u8::is_ascii_digit)
    {
        return None;
    }
    let (h, m) =
        (i64::from(b[1] - b'0') * 10 + i64::from(b[2] - b'0'), i64::from(b[4] - b'0') * 10 + i64::from(b[5] - b'0'));
    let off = if b[0] == b'-' { -(h * 60 + m) } else { h * 60 + m };
    (m < 60 && (-720..=840).contains(&off)).then_some(off)
}

fn sha_hex(s: &str) -> String {
    Sha256::digest(s.as_bytes()).iter().map(|b| format!("{b:02x}")).collect()
}

/// A stable UUID for a name.
fn stable_uuid(name: &str) -> String {
    let d = Sha256::digest(format!("heart-lesson:{name}").as_bytes());
    let mut b = [0u8; 16];
    b.copy_from_slice(&d[..16]);
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    let h = |r: core::ops::Range<usize>| b[r].iter().map(|x| format!("{x:02x}")).collect::<String>();
    format!("{}-{}-{}-{}-{}", h(0..4), h(4..6), h(6..8), h(8..10), h(10..16))
}

/// `YYYY-MM-DD` of a day number since the epoch.
fn day_text(day: u64) -> String {
    let (y, m, d) = civil_from_days(i64::try_from(day).unwrap_or(0));
    format!("{y:04}-{m:02}-{d:02}")
}

fn strings(v: &Value) -> Option<Vec<String>> {
    v.as_array().map(|a| a.iter().filter_map(|x| x.as_str().map(ToString::to_string)).collect())
}

/// True if `new` allows something `old` does not. For providers and
/// regions an empty or missing list allows any; for uses only a missing one.
fn list_loosens(old: &Value, new: &Value, empty_is_any: bool) -> bool {
    let any = |v: &Value| v.is_null() || (empty_is_any && v.as_array().is_some_and(Vec::is_empty));
    if any(old) {
        return false;
    }
    if any(new) {
        return true;
    }
    let o = strings(old).unwrap_or_default();
    strings(new).unwrap_or_default().iter().any(|x| !o.contains(x))
}

fn number_loosens(old: &Value, new: &Value) -> bool {
    match (old.as_f64(), new.as_f64()) {
        (Some(_), None) => true,
        (Some(o), Some(n)) => n > o,
        _ => false,
    }
}

impl Core {
    // ---- start -------------------------------------------------------------

    /// Checks the settings of `ai` and `evolving`, and sets up the AI policy and pins.
    pub(crate) fn evolve_start(&mut self) -> Result<(), String> {
        let a = self.module("ai").clone();
        if let Some(m) = a.get("modes") {
            let list = strings(m).filter(|l| !l.is_empty() && l.iter().all(|x| MODES.contains(&x.as_str())));
            let Some(list) = list else { return Err("ai.modes lists byok or org-proxy".to_string()) };
            if self.brain_on() && list != ["org-proxy"] {
                return Err("ai.modes: a system with the brain module holds no provider keys, so only org-proxy".into());
            }
        }
        if a.get("uses").is_some_and(|u| strings(u).is_none_or(|l| l.iter().any(|x| !USES.contains(&x.as_str())))) {
            return Err(format!("ai.uses lists {USES:?}"));
        }
        for k in ["dailyBudgetUsd", "monthlyBudgetUsd", "maxCallUsd"] {
            if a.get(k).is_some_and(|v| !v.as_f64().is_some_and(|x| x.is_finite() && x >= 0.0)) {
                return Err(format!("ai.{k} must be a number, at least 0"));
            }
        }
        if a.get("currency").is_some_and(|c| !c.as_str().is_some_and(valid_currency)) {
            return Err("ai.currency is an ISO 4217 code, such as USD or EUR".to_string());
        }
        if a.get("timezone").is_some_and(|z| z.as_str().and_then(tz_offset_min).is_none()) {
            return Err(TZ_RULE.replace("timezone", "ai.timezone"));
        }
        let e = self.module("evolving").clone();
        if e.get("suite").is_some_and(|s| !s.as_str().is_some_and(|s| !s.is_empty() && s.len() <= 128)) {
            return Err("evolving.suite is a name".to_string());
        }
        if e.get("purposes").is_some_and(|p| strings(p).is_none_or(|l| l.iter().any(|x| !valid_name(x)))) {
            return Err("evolving.purposes are names such as explain".to_string());
        }
        self.ai_seed();
        self.pins_seed();
        Ok(())
    }

    /// After saved state is loaded: the policy and pins stay as changed
    /// through the API, unless the configuration changed since.
    pub(crate) fn evolve_restored(&mut self) {
        self.ai_seed();
        self.pins_seed();
        let days = setting_of(self.module("ai"), "usageDays", USAGE_DAYS) as usize;
        while self.st.ai_usage.len() > days {
            self.st.ai_usage.pop_front();
        }
        // A regression cut off by a restart is not repeated.
        for c in self.st.candidates.iter_mut() {
            if c["state"] == "testing" {
                c["state"] = json!("rejected");
                c["reason"] = json!("Interrupted by a restart");
            }
        }
    }

    // ---- AI policy ---------------------------------------------------------

    /// The policy the configuration gives.
    fn configured_ai(&self) -> Value {
        let a = self.module("ai");
        let mut p = json!({"modes": a.get("modes").cloned().unwrap_or(json!(["org-proxy"])),
            "allowFallback": a["allowFallback"].as_bool().unwrap_or(true),
            "dailyBudgetUsd": a["dailyBudgetUsd"].as_f64().unwrap_or(self.cfg.daily_budget_usd),
            "maxCallUsd": a["maxCallUsd"].as_f64().unwrap_or(self.cfg.max_call_usd)});
        for k in ["providers", "regions", "uses", "monthlyBudgetUsd", "currency", "timezone"] {
            if let Some(v) = a.get(k).filter(|v| !v.is_null()) {
                p[k] = v.clone();
            }
        }
        p
    }

    fn ai_seed(&mut self) {
        let configured = self.configured_ai();
        let digest = sha_hex(&configured.to_string());
        let saved = &self.st.ai_policy;
        if saved.is_object() && saved["_configured"] == digest.as_str() {
            return;
        }
        let revision = saved["revision"].as_u64().map_or(0, |r| r + 1);
        let mut policy = configured;
        policy["revision"] = json!(revision);
        policy["_configured"] = json!(digest);
        self.st.ai_policy = policy;
        self.dirty = true;
    }

    /// The AI policy in force: the module's, or the configuration's without it.
    pub(crate) fn ai_policy(&self) -> Value {
        if self.module_on("ai") && self.st.ai_policy.is_object() {
            self.st.ai_policy.clone()
        } else {
            self.configured_ai()
        }
    }

    /// The currency of every AI amount (ISO 4217): the policy's, or `USD`.
    pub(crate) fn ai_currency(&self) -> String {
        self.ai_policy()["currency"].as_str().unwrap_or(DEFAULT_CURRENCY).to_string()
    }

    /// Today's day number for AI budgets: days since 1970-01-01 in the
    /// policy's time zone, so a budget day starts at local midnight.
    pub(crate) fn ai_day(&self) -> u64 {
        let off = self.ai_policy()["timezone"].as_str().and_then(tz_offset_min).unwrap_or(0);
        let local = i64::try_from(self.now).unwrap_or(i64::MAX).saturating_add(off * 60_000).max(0);
        u64::try_from(local).unwrap_or(0) / DAY_MS
    }

    /// The daily budget in the policy's currency, if any.
    pub(crate) fn daily_budget(&self) -> Option<f64> {
        self.ai_policy()["dailyBudgetUsd"].as_f64()
    }

    /// The most one call may cost, in the policy's currency, if limited.
    pub(crate) fn max_call(&self) -> Option<f64> {
        self.ai_policy()["maxCallUsd"].as_f64()
    }

    /// True if a model call fits the daily and monthly budgets.
    pub(crate) fn within_budget(&self) -> bool {
        let next = self.max_call().unwrap_or(0.0);
        let p = self.ai_policy();
        let day_ok = p["dailyBudgetUsd"].as_f64().is_none_or(|b| self.st.spent_usd + next <= b);
        let month_ok = p["monthlyBudgetUsd"].as_f64().is_none_or(|b| self.month_spent() + next <= b);
        day_ok && month_ok
    }

    fn month_spent(&self) -> f64 {
        let (y, m, _) = civil_from_days(i64::try_from(self.ai_day()).unwrap_or(0));
        self.st
            .ai_usage
            .iter()
            .filter(|u| {
                let (uy, um, _) = civil_from_days(u["day"].as_i64().unwrap_or(0));
                (uy, um) == (y, m)
            })
            .map(|u| u["costUsd"].as_f64().unwrap_or(0.0))
            .sum()
    }

    /// True if the policy lets a model be used for this, with this pin.
    pub(crate) fn ai_allows(&self, use_: &str) -> bool {
        let p = self.ai_policy();
        if p.get("uses").is_some_and(|u| !u.as_array().is_some_and(|l| l.iter().any(|x| x == use_))) {
            return false;
        }
        let providers = strings(&p["providers"]).unwrap_or_default();
        match self.pin_for(use_) {
            Some(pin) if !providers.is_empty() => providers.iter().any(|x| pin["provider"] == x.as_str()),
            _ => true,
        }
    }

    /// The `modelPolicy` of a Reason request for this use.
    pub(crate) fn model_policy(&self, use_: &str) -> Value {
        let p = self.ai_policy();
        let mut policy = json!({"allowFallback": p["allowFallback"].as_bool().unwrap_or(true)});
        if let Some(c) = p["maxCallUsd"].as_f64() {
            policy["maxCostUsd"] = json!(c);
        }
        if let Some(r) = strings(&p["regions"]).filter(|r| !r.is_empty()) {
            policy["regions"] = json!(r);
        }
        if let Some(pin) = self.pin_for(use_) {
            policy["pinned"] = json!({"provider": pin["provider"], "model": pin["model"]});
        }
        policy
    }

    /// Counts one model call in today's usage.
    pub(crate) fn note_usage(&mut self, cost: f64, response: &Value) {
        let day = self.ai_day();
        let tokens = |k: &str| response.pointer(&format!("/usage/{k}")).and_then(Value::as_u64).unwrap_or(0);
        let budget = self.daily_budget();
        if self.st.ai_usage.back().is_none_or(|u| u["day"].as_u64() != Some(day)) {
            let cap = setting_of(self.module("ai"), "usageDays", USAGE_DAYS) as usize;
            while self.st.ai_usage.len() >= cap {
                self.st.ai_usage.pop_front();
            }
            self.st
                .ai_usage
                .push_back(json!({"day": day, "calls": 0, "inputTokens": 0, "outputTokens": 0, "costUsd": 0.0}));
        }
        if let Some(u) = self.st.ai_usage.back_mut() {
            u["calls"] = json!(u["calls"].as_u64().unwrap_or(0) + 1);
            u["inputTokens"] = json!(u["inputTokens"].as_u64().unwrap_or(0) + tokens("inputTokens"));
            u["outputTokens"] = json!(u["outputTokens"].as_u64().unwrap_or(0) + tokens("outputTokens"));
            u["costUsd"] = json!(u["costUsd"].as_f64().unwrap_or(0.0) + cost);
            if let Some(b) = budget {
                u["budgetUsd"] = json!(b);
            }
        }
        self.dirty = true;
    }

    /// Checks a whole new AI policy, before anyone is asked to approve it.
    pub(crate) fn ai_candidate(&self, body: &Value) -> Result<Value, Step> {
        let bad = |d: &str| Err(fail(400, "invalid-request", d));
        let keys = [
            "modes",
            "providers",
            "regions",
            "uses",
            "dailyBudgetUsd",
            "monthlyBudgetUsd",
            "maxCallUsd",
            "allowFallback",
            "currency",
            "timezone",
            "tools",
        ];
        if !only_keys(body, &keys) {
            return bad("The body is {modes, providers, regions, uses, dailyBudgetUsd, monthlyBudgetUsd, maxCallUsd, allowFallback, currency, timezone, tools}");
        }
        let modes = match body.get("modes") {
            None => vec_of(&["org-proxy"]),
            Some(m) => match strings(m).filter(|l| !l.is_empty() && l.iter().all(|x| MODES.contains(&x.as_str()))) {
                Some(l) if l.len() == m.as_array().map_or(0, Vec::len) => l,
                _ => return bad("modes lists byok or org-proxy"),
            },
        };
        if self.brain_on() && modes != ["org-proxy"] {
            return Err(fail(
                409,
                "conflict",
                "With the brain module the system holds no provider keys: only org-proxy",
            ));
        }
        let mut p = json!({"modes": modes, "allowFallback": true});
        for k in ["providers", "regions"] {
            if let Some(v) = body.get(k) {
                match strings(v).filter(|l| l.len() == v.as_array().map_or(0, Vec::len) && l.len() <= 50) {
                    Some(l) if l.iter().all(|x| !x.is_empty() && x.len() <= 128) => p[k] = json!(l),
                    _ => return bad(&format!("{k} lists at most 50 names")),
                }
            }
        }
        if let Some(v) = body.get("uses") {
            match strings(v).filter(|l| l.len() == v.as_array().map_or(0, Vec::len)) {
                Some(l) if l.iter().all(|x| USES.contains(&x.as_str())) => p["uses"] = json!(l),
                _ => return bad("uses lists explain, serve, propose, plan or chat"),
            }
        }
        for k in ["dailyBudgetUsd", "monthlyBudgetUsd", "maxCallUsd"] {
            if let Some(v) = body.get(k) {
                match v.as_f64() {
                    Some(x) if x.is_finite() && x >= 0.0 => p[k] = json!(x),
                    _ => return bad(&format!("{k} must be a number, at least 0")),
                }
            }
        }
        if let Some(f) = body.get("allowFallback") {
            match f.as_bool() {
                Some(b) => p["allowFallback"] = json!(b),
                None => return bad("allowFallback must be true or false"),
            }
        }
        if let Some(c) = body.get("currency") {
            match c.as_str().filter(|c| valid_currency(c)) {
                Some(c) => p["currency"] = json!(c),
                None => return bad("currency is an ISO 4217 code, such as USD or EUR"),
            }
        }
        if let Some(z) = body.get("timezone") {
            match z.as_str().filter(|z| tz_offset_min(z).is_some()) {
                Some(z) => p["timezone"] = json!(z),
                None => return bad(TZ_RULE),
            }
        }
        // External tools the system's AI may call, pinned by digest (HEART
        // Agents 1.1, HC 16.15.3(2)). A change to the policy is destructive.
        if let Some(t) = body.get("tools") {
            match crate::mcp::valid_policy_tools(t) {
                Ok(list) => p["tools"] = json!(list),
                Err(e) => return bad(&e),
            }
        }
        Ok(p)
    }

    /// True if the new policy lets models do more than the old one.
    pub(crate) fn ai_loosens(old: &Value, new: &Value) -> bool {
        list_loosens(&old["modes"], &new["modes"], false)
            || list_loosens(&old["providers"], &new["providers"], true)
            || list_loosens(&old["regions"], &new["regions"], true)
            || list_loosens(&old["uses"], &new["uses"], false)
            || ["dailyBudgetUsd", "monthlyBudgetUsd", "maxCallUsd"].iter().any(|k| number_loosens(&old[*k], &new[*k]))
            || (old["allowFallback"] == false && new["allowFallback"] != false)
            || tools_loosen(&old["tools"], &new["tools"])
            // Another currency or time zone changes what every amount and day means.
            || old["currency"].as_str().unwrap_or(DEFAULT_CURRENCY) != new["currency"].as_str().unwrap_or(DEFAULT_CURRENCY)
            || old["timezone"].as_str().unwrap_or("UTC") != new["timezone"].as_str().unwrap_or("UTC")
    }

    fn aipolicy_message(&mut self) -> Value {
        let mut data = self.ai_policy();
        strip_internal(&mut data);
        // The policy always says what its amounts and days mean.
        data["currency"] = json!(self.ai_currency());
        if data.get("timezone").is_none() {
            data["timezone"] = json!("UTC");
        }
        self.envelope("heart.aipolicy", data)
    }

    fn put_ai(&mut self, body: &Value, req: &Request) -> Step {
        let mut p = match self.ai_candidate(body) {
            Ok(p) => p,
            Err(step) => return step,
        };
        let loosened = Self::ai_loosens(&self.ai_policy(), &p);
        p["revision"] = json!(self.st.ai_policy["revision"].as_u64().unwrap_or(0) + 1);
        p["_configured"] = self.st.ai_policy["_configured"].clone();
        self.st.ai_policy = p;
        self.dirty = true;
        let (severity, how) = if loosened { ("warning", "widened") } else { ("info", "narrowed") };
        self.record("ai.policy.changed", "ai", severity, None, &format!("The AI policy was {how}"));
        let m = self.aipolicy_message();
        self.reply(&m, req.caller.clearance)
    }

    fn usage_list(&mut self, req: &Request) -> Step {
        let clearance = req.caller.clearance;
        let days: Vec<Value> = self.st.ai_usage.iter().rev().cloned().collect();
        let items: Vec<Value> = days
            .into_iter()
            .map(|mut u| {
                u["day"] = json!(day_text(u["day"].as_u64().unwrap_or(0)));
                let m = self.envelope("heart.usage", u);
                self.view(&m, clearance)
            })
            .collect();
        page(items, req)
    }

    // ---- pins --------------------------------------------------------------

    /// Pins from the configuration (`Config::pins`), by purpose.
    fn configured_pins(&self) -> Map<String, Value> {
        let mut out = Map::new();
        for p in &self.cfg.pins {
            let purpose = p["purpose"].as_str().filter(|s| !s.is_empty()).unwrap_or("explain").to_string();
            let mut pin = json!({"purpose": purpose, "provider": p["provider"], "model": p["model"],
                "pinnedAt": p.get("pinnedAt").or_else(|| p.get("pinned_at")).cloned()
                    .filter(Value::is_string).unwrap_or_else(|| json!(rfc3339(self.now)))});
            for k in ["version", "regression"] {
                if let Some(v) = p.get(k).filter(|v| !v.is_null()) {
                    pin[k] = v.clone();
                }
            }
            out.entry(purpose).or_insert(pin);
        }
        out
    }

    fn pins_seed(&mut self) {
        let digest = sha_hex(&json!(self.cfg.pins).to_string());
        if self.st.evolution.is_object() && self.st.evolution["_configured"] == digest.as_str() {
            return;
        }
        self.st.evolution =
            json!({"pins": self.configured_pins(), "previous": {}, "last": null, "_configured": digest});
        self.dirty = true;
    }

    /// The pin for a use, else the first pin there is.
    pub(crate) fn pin_for(&self, use_: &str) -> Option<Value> {
        let pins = self.st.evolution["pins"].as_object()?;
        pins.get(use_).or_else(|| pins.get("explain")).or_else(|| pins.values().next()).cloned()
    }

    fn purposes(&self) -> Vec<String> {
        strings(&self.module("evolving")["purposes"]).unwrap_or_else(|| USES.iter().map(ToString::to_string).collect())
    }

    /// Lessons: Playbooks learned from Trials that worked (Core Standard 7.6).
    fn lessons(&self) -> Vec<Value> {
        self.cfg
            .rules
            .iter()
            .filter(|r| r["origin"] == "learned")
            .map(|r| {
                let rule = text(r, "id");
                let status = match r["status"].as_str() {
                    Some("adopted") => "adopted",
                    Some("suspended") => "rejected",
                    _ => "proposed",
                };
                let mut l = json!({"id": stable_uuid(&rule), "status": status, "ruleId": rule,
                    "summary": cut(&text(r, "description"), 2000)});
                let trial = r.pointer("/evidence/trials/0").and_then(Value::as_str).and_then(|t| self.st.trials.get(t));
                if let Some(t) = trial {
                    if let Some(ms) = t["endedMs"].as_u64().or_else(|| t["createdMs"].as_u64()) {
                        l["createdAt"] = json!(rfc3339(ms));
                    }
                    if let Some(a) = t["alert"].as_str().or_else(|| t["arrhythmiaId"].as_str()) {
                        l["arrhythmiaId"] = json!(a);
                    }
                }
                l
            })
            .collect()
    }

    /// `heart.evolution`: pins, candidates and how many lessons exist (API Standard 11).
    pub(crate) fn evolution_data(&self) -> Value {
        let pins: Vec<Value> =
            self.st.evolution["pins"].as_object().map(|m| m.values().cloned().collect()).unwrap_or_default();
        let candidates: Vec<Value> = self
            .st
            .candidates
            .iter()
            .map(|c| {
                let mut c = c.clone();
                strip_internal(&mut c);
                if let Some(m) = c.as_object_mut() {
                    m.remove("id");
                    m.remove("reason");
                }
                c
            })
            .collect();
        json!({"heartVersion": env!("CARGO_PKG_VERSION"), "pins": pins, "candidates": candidates,
            "lessons": self.lessons().len()})
    }

    /// Checks a pin change before anyone is asked to approve it.
    pub(crate) fn pin_check(&self, purpose: &str, body: &Value) -> Result<Value, Step> {
        let bad = |d: &str| Err(fail(400, "invalid-request", d));
        if !self.purposes().iter().any(|p| p == purpose) {
            return Err(fail(404, "not-found", "No such purpose"));
        }
        if !only_keys(body, &["provider", "model", "version", "reason"]) {
            return bad("The body is {provider, model, version, reason}");
        }
        let name = |k: &str| body[k].as_str().filter(|s| !s.is_empty() && s.len() <= 128);
        let (Some(provider), Some(model)) = (name("provider"), name("model")) else {
            return bad("provider and model are required, at most 128 characters");
        };
        if body.get("version").is_some_and(|v| !v.as_str().is_some_and(|v| !v.is_empty() && v.len() <= 64)) {
            return bad("version is at most 64 characters");
        }
        if body.get("reason").is_some_and(|r| !r.as_str().is_some_and(|r| r.len() <= 2000)) {
            return bad("reason is text, at most 2000 characters");
        }
        let mut candidate = json!({"purpose": purpose, "provider": provider, "model": model});
        if let Some(v) = body["version"].as_str() {
            candidate["version"] = json!(v);
        }
        let current = &self.st.evolution["pins"][purpose];
        if current["provider"] == provider && current["model"] == model && current["version"] == candidate["version"] {
            return Err(fail(409, "conflict", "This model is already pinned for that purpose"));
        }
        if self.suite().is_none() {
            return Err(fail(409, "conflict", "This system has no regression suite, so no model can be adopted"));
        }
        let providers = strings(&self.ai_policy()["providers"]).unwrap_or_default();
        if !providers.is_empty() && !providers.iter().any(|p| p == provider) {
            return Err(fail(409, "conflict", "The AI policy does not allow this provider"));
        }
        if self.st.candidates.iter().any(|c| c["purpose"] == purpose && c["state"] == "testing") {
            return Err(fail(409, "conflict", "A model is already being tested for this purpose"));
        }
        Ok(candidate)
    }

    fn suite(&self) -> Option<String> {
        self.module("evolving")["suite"].as_str().map(ToString::to_string)
    }

    fn start_pin(&mut self, purpose: &str, body: &Value, req: &Request) -> Step {
        let candidate = match self.pin_check(purpose, body) {
            Ok(c) => c,
            Err(step) => return step,
        };
        let suite = self.suite().unwrap_or_default();
        let cap = setting_of(self.module("evolving"), "candidates", CANDIDATES) as usize;
        while self.st.candidates.len() >= cap {
            match self.st.candidates.iter().position(|c| c["state"] != "testing") {
                Some(at) => {
                    self.st.candidates.remove(at);
                }
                None => return fail(409, "conflict", "Too many models are being tested"),
            }
        }
        let id = self.uuid();
        let mut rec = candidate.clone();
        rec["id"] = json!(id);
        rec["state"] = json!("testing");
        rec["requestedAt"] = json!(rfc3339(self.now));
        if let Some(r) = body["reason"].as_str() {
            rec["reason"] = json!(r);
        }
        self.st.candidates.push_back(rec);
        self.dirty = true;
        let action = self.current_action.clone();
        if let Some(a) = &action {
            if let Some(x) = self.st.actions.get_mut(a) {
                x["cancellable"] = json!(true);
            }
            self.set_action(a, "running", None);
        }
        let model = text(&candidate, "model");
        self.record("evolving.model.testing", "evolving", "info", None, &format!("Testing {model} for {purpose}"));
        let timeout_sec = self.module("evolving")["timeoutSec"]
            .as_u64()
            .unwrap_or(REGRESSION_TIMEOUT_SEC.0)
            .clamp(1, REGRESSION_TIMEOUT_SEC.1);
        let token =
            self.token(Cont::Regression { candidate: id, action: action.clone(), clearance: req.caller.clearance });
        Step::Effect {
            token,
            effect: Effect::Regression { action, purpose: purpose.to_string(), candidate, suite, timeout_sec },
        }
    }

    pub(crate) fn finish_regression(
        &mut self,
        id: &str,
        action: Option<String>,
        result: Result<Value, String>,
        clearance: Level,
    ) -> Step {
        let Some(at) = self.st.candidates.iter().position(|c| c["id"] == id) else {
            return fail(500, "internal-error", "The candidate is no longer kept");
        };
        let rec = self.st.candidates[at].clone();
        let purpose = text(&rec, "purpose");
        let model = text(&rec, "model");
        let stopped = action.as_ref().is_some_and(|a| self.cancel_requested(a));
        let suite = self.suite().unwrap_or_default();
        let mut regression = json!({"suite": suite, "passed": false, "ranAt": rfc3339(self.now)});
        let secrets = self.live.secrets.clone();
        let (outcome, why) = match &result {
            Ok(v) if v["cancelled"] == true && stopped => ("cancelled", "Cancelled before the suite ended".to_string()),
            Ok(v) => {
                if let Some(s) = v["score"].as_f64().filter(|s| s.is_finite()) {
                    regression["score"] = json!(s);
                }
                let first = v["findings"].as_array().and_then(|f| f.first()).and_then(Value::as_str).unwrap_or("");
                if v["passed"] == true {
                    ("passed", String::new())
                } else {
                    (
                        "failed",
                        format!(
                            "The model failed the regression suite. {}",
                            cut(&crate::modules::redact(first, &secrets), 300)
                        ),
                    )
                }
            }
            Err(e) => (
                "failed",
                format!("The regression suite could not run: {}", cut(&crate::modules::redact(e, &secrets), 300)),
            ),
        };
        let passed = outcome == "passed";
        regression["passed"] = json!(passed);
        if let Some(c) = self.st.candidates.get_mut(at) {
            c["state"] = json!(if passed { "passed" } else { "rejected" });
            c["regression"] = regression.clone();
        }
        self.dirty = true;
        if passed {
            let mut pin = json!({"purpose": purpose, "provider": rec["provider"], "model": rec["model"],
                "pinnedAt": rfc3339(self.now), "regression": regression});
            if let Some(v) = rec.get("version") {
                pin["version"] = v.clone();
            }
            let old = self.st.evolution["pins"][&purpose].clone();
            if old.is_object() {
                self.st.evolution["previous"][&purpose] = old;
            } else if let Some(m) = self.st.evolution["previous"].as_object_mut() {
                m.remove(&purpose);
            }
            self.st.evolution["pins"][&purpose] = pin;
            self.st.evolution["last"] = json!(purpose);
            self.record(
                "evolving.model.adopted",
                "evolving",
                "warning",
                None,
                &format!("{model} pinned for {purpose}"),
            );
        } else {
            self.record(
                "evolving.model.rejected",
                "evolving",
                "warning",
                None,
                &format!("{model} not pinned for {purpose}: {outcome}"),
            );
        }
        match action {
            Some(a) => {
                if let Some(x) = self.st.actions.get_mut(&a) {
                    x["cancellable"] = json!(false);
                }
                if passed {
                    let data = self.evolution_data();
                    if let Some(x) = self.st.actions.get_mut(&a) {
                        x["result"] = data;
                    }
                    self.set_action(&a, "succeeded", None);
                } else if outcome == "cancelled" {
                    self.set_action(&a, "cancelled", None);
                } else {
                    self.set_action(&a, "failed", Some(&why));
                }
                self.reply_action_at(&a, clearance, 0)
            }
            None if passed => {
                let data = self.evolution_data();
                let m = self.envelope("heart.evolution", data);
                self.reply(&m, clearance)
            }
            None => fail(409, "conflict", &why),
        }
    }

    /// The purpose a rollback returns, before anyone is asked.
    pub(crate) fn rollback_check(&self, body: &Value) -> Result<String, Step> {
        if !only_keys(body, &["purpose", "reason"]) {
            return Err(fail(400, "invalid-request", "The body is {purpose, reason}, both optional"));
        }
        let purpose = match body.get("purpose") {
            Some(p) => p.as_str().map(ToString::to_string),
            None => self.st.evolution["last"].as_str().map(ToString::to_string),
        };
        match purpose {
            Some(p) if self.st.evolution["previous"][&p].is_object() => Ok(p),
            _ => Err(fail(409, "conflict", "No previous pin is kept")),
        }
    }

    fn rollback(&mut self, body: &Value, req: &Request) -> Step {
        let purpose = match self.rollback_check(body) {
            Ok(p) => p,
            Err(step) => return step,
        };
        let mut pin = self.st.evolution["previous"][&purpose].clone();
        pin["pinnedAt"] = json!(rfc3339(self.now));
        let model = text(&pin, "model");
        self.st.evolution["pins"][&purpose] = pin;
        if let Some(m) = self.st.evolution["previous"].as_object_mut() {
            m.remove(&purpose);
        }
        if self.st.evolution["last"] == purpose.as_str() {
            self.st.evolution["last"] = Value::Null;
        }
        self.dirty = true;
        self.record(
            "evolving.model.adopted",
            "evolving",
            "warning",
            None,
            &format!("Returned to the previous pin for {purpose}: {model}"),
        );
        let data = self.evolution_data();
        let m = self.envelope("heart.evolution", data);
        self.reply(&m, req.caller.clearance)
    }

    // ---- lessons and feedback ----------------------------------------------

    fn lesson_list(&mut self, req: &Request) -> Step {
        let clearance = req.caller.clearance;
        let lessons = self.lessons();
        let items: Vec<Value> = lessons
            .into_iter()
            .map(|l| {
                let m = self.envelope("heart.lesson", l);
                self.view(&m, clearance)
            })
            .collect();
        page(items, req)
    }

    fn feedback(&mut self, body: &Value, req: &Request) -> Step {
        let bad = |d: &str| fail(400, "invalid-request", d);
        if !only_keys(body, &["about", "id", "rating", "comment"]) {
            return bad("The body is {about, id, rating, comment}");
        }
        let Some(about) = body["about"].as_str().filter(|a| matches!(*a, "action" | "answer" | "trial" | "lesson"))
        else {
            return bad("about is action, answer, trial or lesson");
        };
        let Some(target) = body["id"].as_str().filter(|i| !i.is_empty() && i.len() <= 200) else {
            return bad("id is required");
        };
        let Some(rating) = body["rating"].as_u64().filter(|r| (1..=5).contains(r)) else {
            return bad("rating is a whole number from 1 to 5");
        };
        if body.get("comment").is_some_and(|c| !c.as_str().is_some_and(|c| c.len() <= 2000)) {
            return bad("comment is text, at most 2000 characters");
        }
        let known = match about {
            "action" => self.st.actions.contains_key(target),
            "trial" => self.st.trials.contains_key(target),
            "lesson" => self.lessons().iter().any(|l| l["id"] == target),
            _ => self.st.receipts.after(None, usize::MAX).0.iter().any(|m| m["data"]["id"] == target),
        };
        if !known {
            return fail(404, "not-found", &format!("No such {about}"));
        }
        let cap = setting_of(self.module("evolving"), "feedback", FEEDBACK) as usize;
        while self.st.feedback.len() >= cap {
            self.st.feedback.pop_front();
        }
        let id = self.uuid();
        let mut f = json!({"id": id, "about": about, "target": target, "rating": rating, "at": rfc3339(self.now)});
        if let Some(c) = body["comment"].as_str() {
            f["comment"] = json!(crate::modules::redact(c, &self.live.secrets));
        }
        if let Some(p) = &req.caller.principal {
            f["by"] = json!(p);
        }
        self.st.feedback.push_back(f);
        self.dirty = true;
        self.record(
            "evolving.feedback.received",
            "evolving",
            "info",
            None,
            &format!("A rating of {rating} for an {about}"),
        );
        done(finish(204, "application/json", Vec::new()))
    }

    // ---- routing -----------------------------------------------------------

    /// The operations of `ai` and `evolving`.
    pub(crate) fn evolve_op(&mut self, id: &str, purpose: &str, body: &Value, req: &Request) -> Step {
        let module = if matches!(id, "getAiPolicy" | "putAiPolicy" | "getAiUsage") { "ai" } else { "evolving" };
        // Reached through /serve too, which does not check the Card.
        if !self.module_on(module) {
            return fail(501, "not-implemented", "Not offered by this system");
        }
        match id {
            "getAiPolicy" => {
                let m = self.aipolicy_message();
                self.reply(&m, req.caller.clearance)
            }
            "putAiPolicy" => self.put_ai(body, req),
            "getAiUsage" => self.usage_list(req),
            "putEvolutionPinsPurpose" => self.start_pin(purpose, body, req),
            "postEvolutionRollback" => self.rollback(body, req),
            "getEvolutionLessons" => self.lesson_list(req),
            _ => self.feedback(body, req),
        }
    }
}

fn vec_of(items: &[&str]) -> Vec<String> {
    items.iter().map(ToString::to_string).collect()
}

/// True if a tool list adds an entry, changes a digest or raises a risk
/// (HEART Agents 1.1, HC 16.15.3(2)(a)).
fn tools_loosen(old: &Value, new: &Value) -> bool {
    let empty = alloc::vec::Vec::new();
    let before = old.as_array().unwrap_or(&empty);
    new.as_array().unwrap_or(&empty).iter().any(|t| {
        match before.iter().find(|o| o["source"] == t["source"] && o["name"] == t["name"]) {
            None => true,
            Some(o) => {
                o["digest"] != t["digest"]
                    || crate::gate::Risk::parse(t["risk"].as_str().unwrap_or("")).rank()
                        > crate::gate::Risk::parse(o["risk"].as_str().unwrap_or("")).rank()
            }
        }
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn days_are_written_as_dates() {
        assert_eq!(day_text(0), "1970-01-01");
        assert_eq!(day_text(20_770), "2026-11-13");
    }

    #[test]
    fn time_zones_are_utc_or_a_fixed_offset() {
        assert_eq!(tz_offset_min("UTC"), Some(0));
        assert_eq!(tz_offset_min("-08:00"), Some(-480));
        assert_eq!(tz_offset_min("+05:30"), Some(330));
        assert_eq!(tz_offset_min("+14:00"), Some(840));
        for bad in ["Europe/Berlin", "+15:00", "-12:30", "+5:30", "+05:60", "08:00", ""] {
            assert_eq!(tz_offset_min(bad), None, "{bad}");
        }
        assert!(valid_currency("EUR") && !valid_currency("eur") && !valid_currency("EURO"));
    }

    #[test]
    fn widening_the_ai_policy_is_seen() {
        let old = json!({"modes": ["org-proxy"], "providers": ["acme"], "uses": ["explain"], "dailyBudgetUsd": 1.0,
            "allowFallback": false});
        assert!(!Core::ai_loosens(&old, &old.clone()));
        let narrower = json!({"modes": ["org-proxy"], "providers": ["acme"], "uses": [], "dailyBudgetUsd": 0.5,
            "allowFallback": false});
        assert!(!Core::ai_loosens(&old, &narrower));
        for wider in [
            json!({"modes": ["org-proxy", "byok"], "providers": ["acme"], "uses": ["explain"], "dailyBudgetUsd": 1.0, "allowFallback": false}),
            json!({"modes": ["org-proxy"], "providers": [], "uses": ["explain"], "dailyBudgetUsd": 1.0, "allowFallback": false}),
            json!({"modes": ["org-proxy"], "providers": ["acme"], "dailyBudgetUsd": 1.0, "allowFallback": false}),
            json!({"modes": ["org-proxy"], "providers": ["acme"], "uses": ["explain"], "dailyBudgetUsd": 2.0, "allowFallback": false}),
            json!({"modes": ["org-proxy"], "providers": ["acme"], "uses": ["explain"], "allowFallback": false}),
            json!({"modes": ["org-proxy"], "providers": ["acme"], "uses": ["explain"], "dailyBudgetUsd": 1.0, "allowFallback": true}),
            json!({"modes": ["org-proxy"], "providers": ["acme"], "uses": ["explain"], "dailyBudgetUsd": 1.0, "allowFallback": false, "currency": "EUR"}),
            json!({"modes": ["org-proxy"], "providers": ["acme"], "uses": ["explain"], "dailyBudgetUsd": 1.0, "allowFallback": false, "timezone": "+01:00"}),
        ] {
            assert!(Core::ai_loosens(&old, &wider), "{wider}");
        }
    }
}
