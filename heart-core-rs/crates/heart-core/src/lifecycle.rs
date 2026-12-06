//! Module lifecycle (API Standard 13.2 rule 3, decision D29): which
//! operations exist, how a request is checked, and the risk it carries.
//!
//! The Core checks, gates and records a lifecycle operation. Carrying it out
//! is the product's job: the Core hands it to the host as
//! [`crate::Effect::Lifecycle`].
use crate::gate::Risk;
use crate::time::rfc3339;
use alloc::{format, string::String, string::ToString};
use serde_json::{json, Value};

/// The standard lifecycle operations.
pub const OPERATIONS: &[&str] = &[
    "restart",
    "shutdown",
    "sleep",
    "wake",
    "drain",
    "reload",
    "power-cycle",
    "safe-mode",
    "maintenance-on",
    "maintenance-off",
    "reset-config",
    "reset-network",
    "clear-data",
    "factory-reset",
    "decommission",
];

/// What can wake a system (card `lifecycle.wakeSources`).
pub const WAKE_SOURCES: &[&str] = &["timer", "button", "local", "wake-on-lan", "mqtt", "radio-pass", "none"];

const FIELDS: &[&str] =
    &["operation", "mode", "target", "timeoutSec", "drainSec", "delaySec", "depth", "wakeAt", "durationSec", "reason"];

/// Default and longest maintenance, when the Card sets no `limits.maxMaintenanceSec`.
pub const DEFAULT_MAX_MAINTENANCE_SEC: u64 = 86_400;

/// A refusal: HTTP status, problem code and detail.
pub type Refusal = (u16, &'static str, String);

/// True for a vendor operation name (`x-` followed by lower-case letters, digits and dashes).
pub fn is_vendor(op: &str) -> bool {
    op.strip_prefix("x-").is_some_and(|rest| {
        !rest.is_empty()
            && rest.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
            && !rest.starts_with('-')
    })
}

/// True if the name is a lifecycle operation at all.
pub fn is_known(op: &str) -> bool {
    OPERATIONS.contains(&op) || is_vendor(op)
}

/// The operations a system offers, from its Card.
pub fn offered(card: &Value) -> alloc::vec::Vec<String> {
    card.pointer("/lifecycle/operations")
        .and_then(Value::as_array)
        .map(|a| a.iter().filter_map(Value::as_str).filter(|o| is_known(o)).map(ToString::to_string).collect())
        .unwrap_or_default()
}

/// The wake sources a system declares, from its Card.
pub fn wake_sources(card: &Value) -> alloc::vec::Vec<String> {
    card.pointer("/lifecycle/wakeSources")
        .and_then(Value::as_array)
        .map(|a| a.iter().filter_map(Value::as_str).map(ToString::to_string).collect())
        .unwrap_or_default()
}

/// True if nothing but a person on site can bring the system back after a shutdown.
pub fn no_remote_wake(card: &Value) -> bool {
    let sources = wake_sources(card);
    sources.iter().all(|s| s == "none" || s == "local")
}

pub(crate) fn max_maintenance(card: &Value) -> u64 {
    card.pointer("/limits/maxMaintenanceSec").and_then(Value::as_u64).unwrap_or(DEFAULT_MAX_MAINTENANCE_SEC)
}

fn int_in(body: &Value, key: &str, min: u64, max: u64) -> Result<Option<u64>, Refusal> {
    match body.get(key) {
        None => Ok(None),
        Some(v) => match v.as_u64() {
            Some(n) if (min..=max).contains(&n) => Ok(Some(n)),
            _ => Err((400, "invalid-request", format!("{key} must be a whole number from {min} to {max}"))),
        },
    }
}

/// Checks a lifecycle request for operation `op` against
/// `lifecycle-request.schema.json` and the Card. It does not check whether
/// the system offers the operation; see [`offered`].
pub fn check(op: &str, body: &Value, card: &Value) -> Result<(), Refusal> {
    if !is_known(op) {
        return Err((404, "not-found", format!("No lifecycle operation {op}")));
    }
    let Some(map) = body.as_object() else {
        return Err((400, "invalid-request", "The body must be a JSON object".to_string()));
    };
    if let Some(extra) = map.keys().find(|k| !FIELDS.contains(&k.as_str())) {
        return Err((400, "invalid-request", format!("Unknown field {extra}")));
    }
    if let Some(named) = map.get("operation") {
        if named.as_str() != Some(op) {
            return Err((400, "invalid-request", "operation in the body must equal the one in the path".to_string()));
        }
    }
    match map.get("mode").map(Value::as_str) {
        None | Some(Some("graceful" | "force")) => {}
        _ => return Err((400, "invalid-request", "mode must be graceful or force".to_string())),
    }
    if map.contains_key("mode") && !matches!(op, "restart" | "shutdown") {
        return Err((400, "invalid-request", "mode applies only to restart and shutdown".to_string()));
    }
    if let Some(t) = map.get("target") {
        let ok = t.as_str().is_some_and(|t| {
            t == "system"
                || t == "heart"
                || t.strip_prefix("component:").is_some_and(|c| {
                    !c.is_empty() && c.bytes().all(|b| b.is_ascii_alphanumeric() || b".:_-".contains(&b))
                })
        });
        if !ok {
            return Err((400, "invalid-request", "target must be system, heart or component:<id>".to_string()));
        }
        if op != "restart" {
            return Err((400, "invalid-request", "target applies only to restart".to_string()));
        }
    }
    int_in(body, "timeoutSec", 1, 86_400)?;
    int_in(body, "drainSec", 0, 86_400)?;
    int_in(body, "delaySec", 0, 2_592_000)?;
    let duration = int_in(body, "durationSec", 1, 2_592_000)?;
    match map.get("depth").map(Value::as_str) {
        None | Some(Some("light" | "deep" | "hibernate")) => {}
        _ => return Err((400, "invalid-request", "depth must be light, deep or hibernate".to_string())),
    }
    if (map.contains_key("depth") || map.contains_key("wakeAt")) && op != "sleep" {
        return Err((400, "invalid-request", "depth and wakeAt apply only to sleep".to_string()));
    }
    if map.contains_key("wakeAt") && map.contains_key("durationSec") {
        return Err((400, "invalid-request", "Give wakeAt or durationSec, not both".to_string()));
    }
    if let Some(w) = map.get("wakeAt") {
        if !w.as_str().is_some_and(|w| crate::time::parse_rfc3339(w).is_some()) {
            return Err((400, "invalid-request", "wakeAt must be an RFC 3339 time".to_string()));
        }
    }
    if map.get("reason").is_some_and(|r| !r.as_str().is_some_and(|r| r.chars().count() <= 500)) {
        return Err((400, "invalid-request", "reason must be text of at most 500 characters".to_string()));
    }
    if op == "maintenance-on" {
        let Some(d) = duration else {
            return Err((400, "invalid-request", "maintenance-on needs durationSec".to_string()));
        };
        let max = max_maintenance(card);
        if d > max {
            return Err((422, "out-of-range", format!("durationSec is at most {max} on this system")));
        }
    } else if duration.is_some() && op != "sleep" {
        return Err((400, "invalid-request", "durationSec applies only to sleep and maintenance-on".to_string()));
    }
    Ok(())
}

fn higher(a: Risk, b: Risk) -> Risk {
    if b.rank() > a.rank() {
        b
    } else {
        a
    }
}

/// The risk of a lifecycle request: the highest of the rules that match.
/// An option can only raise it, never lower it.
pub fn risk(op: &str, body: &Value, card: &Value) -> Risk {
    let mut r = match op {
        "power-cycle" | "maintenance-on" | "reset-config" | "reset-network" | "clear-data" | "factory-reset"
        | "decommission" => Risk::Destructive,
        o if OPERATIONS.contains(&o) => Risk::Write,
        // A vendor operation is destructive unless its definition says otherwise.
        _ => Risk::Destructive,
    };
    if body.get("mode").and_then(Value::as_str) == Some("force") {
        r = higher(r, Risk::Destructive);
    }
    if op == "shutdown" && no_remote_wake(card) {
        r = higher(r, Risk::Destructive);
    }
    r
}

/// The risk name stored in an Action.
pub fn risk_name(r: Risk) -> &'static str {
    r.name()
}

/// When the system expects to answer again after `op`, as the Action's
/// `nextReachableAt` and, when that is `null`, `nextReachableNote`.
/// `None` for operations that do not take the system away.
pub fn next_reachable(op: &str, body: &Value, card: &Value, now_ms: u64) -> Option<(Value, Option<String>)> {
    match op {
        "sleep" => {
            if let Some(at) = body.get("wakeAt").and_then(Value::as_str) {
                return Some((json!(at), None));
            }
            if let Some(d) = body.get("durationSec").and_then(Value::as_u64) {
                return Some((json!(rfc3339(now_ms + d * 1000)), None));
            }
            Some((Value::Null, Some(wake_note(card))))
        }
        "shutdown" => Some((Value::Null, Some(wake_note(card)))),
        "restart" | "power-cycle" | "safe-mode" => {
            let wait = body.get("drainSec").and_then(Value::as_u64).unwrap_or(0)
                + body.get("timeoutSec").and_then(Value::as_u64).unwrap_or(120);
            Some((json!(rfc3339(now_ms + wait * 1000)), None))
        }
        _ => None,
    }
}

fn wake_note(card: &Value) -> String {
    let sources = wake_sources(card);
    let remote: alloc::vec::Vec<&str> =
        sources.iter().map(String::as_str).filter(|s| *s != "none" && *s != "local").collect();
    if remote.is_empty() {
        "Until someone on site turns it on".to_string()
    } else {
        format!("Until woken by: {}", remote.join(", "))
    }
}

/// True if work of this kind can stop at a safe point once started (D30).
/// Draining can stop at any moment; a graceful restart can while it drains.
pub fn cancellable(op: &str, body: &Value) -> bool {
    match op {
        "drain" => true,
        "restart" | "shutdown" => {
            body.get("mode").and_then(Value::as_str) != Some("force")
                && body.get("drainSec").and_then(Value::as_u64).unwrap_or(0) > 0
        }
        _ => false,
    }
}
