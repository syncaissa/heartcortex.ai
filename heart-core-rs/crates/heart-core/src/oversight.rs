//! Measuring human oversight (HEART AI Judgement and People 1.1, Section 12;
//! HC 19.12(1) to (3)(a)).
//!
//! Each decision a person makes on a waiting Action records `decisionMs`
//! (from when the Action began to wait, which is when it was notified) and
//! `fast` (shorter than `judgement.minReviewSec`: 5 s for `write`, 15 s for
//! `destructive` and `hazardous`). Once a day the Core records
//! `tending.oversight.summary`, per approver and presence method, for the
//! last 24 hours and 30 days. The signal `ai.oversight-weak` is raised on 5
//! fast decisions, or 20 `ai` approvals with no override, by one approver in
//! 7 days. All of it is `private`, never reaches a model, and changes
//! nothing in the gate or the ask limits.
use crate::core_impl::Core;
use crate::time::rfc3339;
use alloc::{
    collections::BTreeMap,
    format,
    string::{String, ToString},
    vec::Vec,
};
use serde_json::{json, Value};

const DAY_MS: u64 = 86_400_000;
/// Decisions kept for the figures: 30 days, at most this many.
const KEEP: usize = 5000;
/// The name of the daily summary event.
pub const SUMMARY_EVENT: &str = "tending.oversight.summary";
/// The alert of HC 19.12(3).
pub const WEAK_ALERT: &str = "ai.oversight-weak";

/// Median and 10th percentile (nearest rank) of a list of times.
fn percentiles(mut ms: Vec<u64>) -> (Option<u64>, Option<u64>) {
    if ms.is_empty() {
        return (None, None);
    }
    ms.sort_unstable();
    let rank = |p: f64| {
        let i = libm::ceil(p * ms.len() as f64) as usize;
        ms[i.clamp(1, ms.len()) - 1]
    };
    (Some(rank(0.5)), Some(rank(0.1)))
}

impl Core {
    /// The least review time for a risk, in ms (HC 19.12(1)(b)): the Card's
    /// `judgement.minReviewSec` (a number, or `{write, destructive}`), else 5 s
    /// for `write` and 15 s for `destructive` and `hazardous`.
    pub(crate) fn min_review_ms(&self, risk: &str) -> u64 {
        let set = &self.cfg.card["judgement"]["minReviewSec"];
        let heavy = matches!(risk, "destructive" | "hazardous");
        let sec = match set {
            Value::Number(n) => n.as_f64(),
            Value::Object(_) => set[if heavy { "destructive" } else { "write" }].as_f64(),
            _ => None,
        };
        let sec = sec.filter(|s| s.is_finite() && *s >= 0.0).unwrap_or(if heavy { 15.0 } else { 5.0 });
        (sec * 1000.0) as u64
    }

    /// Adds `decisionMs` and `fast` to a person's decision on a waiting
    /// Action, and keeps it for the figures (HC 19.12(1), (1)(a)).
    pub(crate) fn oversight_decision(&mut self, action: &Value, record: &mut Value, method: Option<&str>) {
        let since = action["_notifiedMs"].as_u64().unwrap_or(self.now);
        let ms = self.now.saturating_sub(since);
        let risk = action["risk"].as_str().unwrap_or("write");
        let fast = record["decision"] == "approve" && ms < self.min_review_ms(risk);
        record["decisionMs"] = json!(ms);
        record["fast"] = json!(fast);
        let entry = json!({"at": self.now, "by": record["by"], "method": method.unwrap_or("webauthn"),
            "decision": record["decision"], "ai": action["initiator"]["kind"] == "ai", "ms": ms, "fast": fast});
        self.oversight_keep(entry);
        if let Some(by) = record["by"].as_str() {
            let by = by.to_string();
            self.oversight_signals(&by);
        }
    }

    /// An Action that expired waiting: counted, with no approver.
    pub(crate) fn oversight_expired(&mut self, action: &Value) {
        let entry = json!({"at": self.now, "by": null, "method": null, "decision": "expired",
            "ai": action["initiator"]["kind"] == "ai"});
        self.oversight_keep(entry);
    }

    fn oversight_keep(&mut self, entry: Value) {
        let now = self.now;
        self.st.oversight.retain(|e| now.saturating_sub(e["at"].as_u64().unwrap_or(0)) <= 30 * DAY_MS);
        while self.st.oversight.len() >= KEEP {
            self.st.oversight.pop_front();
        }
        self.st.oversight.push_back(entry);
        self.dirty = true;
    }

    /// HC 19.12(3), (3)(a): 5 fast decisions, or 20 approvals of `ai`
    /// Actions with no override, by one approver in a rolling 7 days. The
    /// alert is all it does.
    fn oversight_signals(&mut self, by: &str) {
        let now = self.now;
        let week: Vec<&Value> = self
            .st
            .oversight
            .iter()
            .filter(|e| e["by"] == by && now.saturating_sub(e["at"].as_u64().unwrap_or(0)) <= 7 * DAY_MS)
            .collect();
        let fast = week.iter().filter(|e| e["fast"] == true).count();
        let ai_approved = week.iter().filter(|e| e["ai"] == true && e["decision"] == "approve").count();
        let overrides = week
            .iter()
            .filter(|e| e["ai"] == true && matches!(e["decision"].as_str(), Some("deny" | "cancel")))
            .count();
        let mut signals = Vec::new();
        if fast >= 5 {
            signals.push("fast");
        }
        if ai_approved >= 20 && overrides == 0 {
            signals.push("approve-all");
        }
        for s in signals {
            self.raise(WEAK_ALERT, "warning", Some(s), Some(&format!("Oversight may be weak: signal {s}")));
        }
    }

    /// The daily `tending.oversight.summary` (HC 19.12(2)), once 24 hours
    /// have passed since the last; figures are in its private `attributes`.
    pub(crate) fn oversight_tick(&mut self) {
        if self.st.oversight.is_empty() {
            return;
        }
        if self.st.oversight_summary_ms != 0 && self.now.saturating_sub(self.st.oversight_summary_ms) < DAY_MS {
            return;
        }
        if self.st.oversight_summary_ms == 0 {
            // The first day starts with the first decision.
            let first = self.st.oversight.front().and_then(|e| e["at"].as_u64()).unwrap_or(self.now);
            if self.now.saturating_sub(first) < DAY_MS {
                return;
            }
        }
        let summary = self.oversight_summary();
        self.st.oversight_summary_ms = self.now;
        self.record_with(SUMMARY_EVENT, "tending", "info", None, "Daily oversight summary", Some(summary));
    }

    /// The figures per approver principal and presence method, for the
    /// last 24 hours and 30 days.
    pub fn oversight_summary(&self) -> Value {
        let now = self.now;
        let mut out = serde_json::Map::new();
        for (label, span) in [("day", DAY_MS), ("month", 30 * DAY_MS)] {
            let mut groups: BTreeMap<(String, String), Vec<&Value>> = BTreeMap::new();
            let mut expired = 0;
            for e in self.st.oversight.iter().filter(|e| now.saturating_sub(e["at"].as_u64().unwrap_or(0)) <= span) {
                match e["by"].as_str() {
                    Some(by) => groups
                        .entry((by.to_string(), e["method"].as_str().unwrap_or("").to_string()))
                        .or_default()
                        .push(e),
                    None => expired += 1,
                }
            }
            let rows: Vec<Value> = groups
                .into_iter()
                .map(|((by, method), list)| {
                    let n = |d: &str| list.iter().filter(|e| e["decision"] == d).count();
                    let (median, p10) = percentiles(list.iter().filter_map(|e| e["ms"].as_u64()).collect());
                    json!({"approver": by, "presenceMethod": method, "approve": n("approve"), "deny": n("deny"),
                        "cancel": n("cancel"),
                        "aiApproved": list.iter().filter(|e| e["ai"] == true && e["decision"] == "approve").count(),
                        "aiOverridden": list.iter().filter(|e| e["ai"] == true && matches!(e["decision"].as_str(), Some("deny" | "cancel"))).count(),
                        "decisionMsMedian": median, "decisionMsP10": p10,
                        "fast": list.iter().filter(|e| e["fast"] == true).count()})
                })
                .collect();
            out.insert(label.to_string(), json!({"approvers": rows, "expired": expired}));
        }
        out.insert("at".to_string(), json!(rfc3339(now)));
        Value::Object(out)
    }
}

/// True for what never reaches a model (HC 19.12(2)(b)): the summary event,
/// and the oversight alert.
pub(crate) fn oversight_item(event_name: &str) -> bool {
    event_name == SUMMARY_EVENT || event_name == WEAK_ALERT
}
