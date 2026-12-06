//! Consulting a brain safely: Proposals, envelopes, checks and learned
//! Playbooks (HEART Core Standard, Sections 7.1 to 7.7).
//!
//! The brain proposes; the HEART decides. These are pure functions on JSON
//! values. `consult.rs` wires them to the Core's Actions, so every step of a
//! Trial passes the same gate and guards as any other action.
use alloc::collections::VecDeque;
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;
use serde_json::{json, Map, Value};

/// Samples kept per signal, for checks and Consultations.
pub const SAMPLES_PER_SIGNAL: usize = 240;
/// Signals tracked. Further signals are not sampled.
pub const MAX_SIGNALS: usize = 128;
/// How long an `expect` check may take to hold when it does not say.
pub const DEFAULT_WATCH_SEC: u64 = 600;
/// The longest a Trial may watch.
pub const MAX_WATCH_SEC: u64 = 604_800;

const OPS: [&str; 6] = ["<", "<=", ">", ">=", "==", "!="];
/// The one list of statistics (Core Standard, Section 7.2).
pub const FEATURES: [&str; 8] = ["value", "min", "max", "mean", "stddev", "trend", "overshoot", "count"];

fn gap(a: f64, b: f64) -> f64 {
    if a > b {
        a - b
    } else {
        b - a
    }
}

/// A statistic of one signal's samples taken at or after `since` (ms), as in
/// `common.schema.json#/$defs/statistic`. `value` is the latest sample at any
/// time. `trend` is the least-squares slope in units per minute. `count` is the
/// number of samples (reported events) in the window. Returns `None` when
/// there is nothing to summarise. `overshoot` is computed by the host and
/// arrives as its own vital, so it is not computed here.
pub fn stat(samples: &VecDeque<(u64, f64)>, since: u64, feature: &str) -> Option<f64> {
    if feature == "value" {
        return samples.back().map(|s| s.1);
    }
    let window: Vec<(u64, f64)> = samples.iter().copied().filter(|(t, _)| *t >= since).collect();
    if window.is_empty() {
        return None;
    }
    let n = window.len() as f64;
    let mean = window.iter().map(|s| s.1).sum::<f64>() / n;
    Some(match feature {
        "min" => window.iter().map(|s| s.1).fold(f64::INFINITY, f64::min),
        "max" => window.iter().map(|s| s.1).fold(f64::NEG_INFINITY, f64::max),
        "mean" => mean,
        "stddev" => libm::sqrt(window.iter().map(|s| (s.1 - mean) * (s.1 - mean)).sum::<f64>() / n),
        "count" => n,
        "trend" => {
            let t0 = window[0].0;
            let xs: Vec<f64> = window.iter().map(|s| s.0.saturating_sub(t0) as f64 / 60_000.0).collect();
            let mx = xs.iter().sum::<f64>() / n;
            let sxx: f64 = xs.iter().map(|x| (x - mx) * (x - mx)).sum();
            if sxx > 0.0 {
                xs.iter().zip(&window).map(|(x, s)| (x - mx) * (s.1 - mean)).sum::<f64>() / sxx
            } else {
                0.0
            }
        }
        _ => return None,
    })
}

/// True if `observed op value`.
pub fn holds(op: &str, observed: f64, value: f64) -> bool {
    match op {
        "<" => observed < value,
        "<=" => observed <= value,
        ">" => observed > value,
        ">=" => observed >= value,
        "==" => gap(observed, value) < 1e-9,
        "!=" => gap(observed, value) >= 1e-9,
        _ => false,
    }
}

/// The name of the vital that carries a check's statistic, when the host
/// computes it (for example `room.temperature.overshoot`).
pub fn vital_name(check: &Value) -> String {
    let signal = check["signal"].as_str().unwrap_or("");
    match check["feature"].as_str().unwrap_or("value") {
        "value" => signal.to_string(),
        f => format!("{signal}.{f}"),
    }
}

/// True for a UUID in its usual text form.
pub fn is_uuid(s: &str) -> bool {
    s.len() == 36
        && s.char_indices().all(|(i, c)| if matches!(i, 8 | 13 | 18 | 23) { c == '-' } else { c.is_ascii_hexdigit() })
}

fn check_shape(c: &Value, label: &str) -> Result<(), String> {
    let secs = |k: &str| c[k].is_null() || c[k].as_u64().is_some_and(|w| (1..=MAX_WATCH_SEC).contains(&w));
    let ok = c["signal"].as_str().is_some_and(|s| !s.is_empty())
        && c["op"].as_str().is_some_and(|o| OPS.contains(&o))
        && c["value"].is_number()
        && c["feature"].as_str().is_none_or(|f| FEATURES.contains(&f))
        && secs("withinSec")
        && secs("windowSec");
    if ok {
        Ok(())
    } else {
        Err(format!("{label}: a check needs a signal, a known statistic, an operator and a number"))
    }
}

/// Checks a Proposal's shape (Section 7.3). A change that cannot be checked
/// or undone cannot be trusted, so `expect` and `undoIf` are required.
pub fn check_proposal(p: &Value) -> Result<(), String> {
    // `id` is optional: the Core assigns one when it is absent.
    if !p["id"].is_null() && !p["id"].as_str().is_some_and(is_uuid) {
        return Err("A Proposal's id, when given, must be a UUID".to_string());
    }
    for key in ["target", "basis"] {
        if !p[key].as_str().is_some_and(|s| !s.is_empty()) {
            return Err(format!("A Proposal needs {key}"));
        }
    }
    if !p["arguments"].is_object() {
        return Err("A Proposal needs arguments".to_string());
    }
    if p.get("previous").is_some() {
        return Err("A Proposal may not carry previous values: the Core reads them itself".to_string());
    }
    let expect = p["expect"].as_array().filter(|a| !a.is_empty() && a.len() <= 8);
    let Some(expect) = expect else {
        return Err("A Proposal must say what should happen (expect)".to_string());
    };
    for c in expect {
        check_shape(c, "expect")?;
    }
    let undo = &p["undoIf"];
    let any = undo["any"].as_array().cloned().unwrap_or_default();
    if any.is_empty() && undo["newAlert"].as_str().is_none() {
        return Err("A Proposal must say when to undo it (undoIf)".to_string());
    }
    for c in &any {
        check_shape(c, "undoIf")?;
    }
    if let Some(steps) = p.get("steps").filter(|s| !s.is_null()) {
        let ok = steps.as_array().is_some_and(|s| {
            (1..=20).contains(&s.len())
                && s.iter().all(|x| x["arguments"].is_object() && x["waitSec"].as_u64().is_none_or(|w| w <= 86_400))
        });
        if !ok {
            return Err("steps must be 1 to 20 objects with arguments".to_string());
        }
        if steps.as_array().and_then(|s| s.last()).map(|l| &l["arguments"]) != Some(&p["arguments"]) {
            return Err("The last step must equal the Proposal's arguments".to_string());
        }
    }
    Ok(())
}

/// The values a Trial sets, in order: each step's arguments, or the
/// Proposal's own arguments when it has no steps.
pub fn plan(p: &Value) -> Vec<Value> {
    match p["steps"].as_array().filter(|s| !s.is_empty()) {
        Some(s) => s.iter().map(|x| x["arguments"].clone()).collect(),
        None => vec![p["arguments"].clone()],
    }
}

/// How long to wait after step `i`, in milliseconds.
pub fn wait_after(p: &Value, i: usize) -> u64 {
    p["steps"].get(i).and_then(|s| s["waitSec"].as_u64()).unwrap_or(0) * 1000
}

/// By when, after the last step, every `expect` check must have held, in ms.
pub fn watch_ms(p: &Value) -> u64 {
    let longest = p["expect"].as_array().into_iter().flatten().filter_map(|c| c["withinSec"].as_u64()).max();
    longest.unwrap_or(DEFAULT_WATCH_SEC).min(MAX_WATCH_SEC) * 1000
}

/// By when, after the last step, one `expect` check must have held, in ms:
/// its `withinSec`, or 600 s when it does not say (Section 7.3).
pub fn within_ms(check: &Value) -> u64 {
    check["withinSec"].as_u64().unwrap_or(DEFAULT_WATCH_SEC).min(MAX_WATCH_SEC) * 1000
}

/// How long `undoIf` is watched after the last step, in ms: the Trial is not
/// kept before this has passed (Section 7.5).
pub fn undo_watch_ms(p: &Value) -> u64 {
    let longest = p["undoIf"]["any"].as_array().into_iter().flatten().filter_map(|c| c["withinSec"].as_u64()).max();
    longest.unwrap_or(0).min(MAX_WATCH_SEC) * 1000
}

/// Checks that every step stays inside an envelope (Section 7.4), starting
/// from `previous`. Every argument a step changes must be named in
/// `envelope.arguments`, stay within its `min` and `max`, and move at most its
/// `maxStep` at a time. An argument the envelope does not name may not change.
pub fn within_envelope(env: &Value, previous: &Value, plan: &[Value]) -> Result<(), String> {
    let Some(limits) = env["arguments"].as_object() else {
        return Err("An envelope names the arguments it covers".to_string());
    };
    let mut last: Map<String, Value> = previous.as_object().cloned().unwrap_or_default();
    for step in plan {
        let Some(args) = step.as_object() else {
            return Err("Each step needs arguments".to_string());
        };
        for (k, v) in args {
            if last.get(k) == Some(v) {
                continue;
            }
            let Some(limit) = limits.get(k) else {
                return Err(format!("{k} is not in the envelope, so it may not change automatically"));
            };
            let (Some(x), Some(min), Some(max)) = (v.as_f64(), limit["min"].as_f64(), limit["max"].as_f64()) else {
                return Err(format!("{k}: the envelope needs min and max, and a number"));
            };
            if x < min || x > max {
                return Err(format!("{k} = {x} is outside the allowed range {min} to {max}"));
            }
            if let Some(step_max) = limit["maxStep"].as_f64() {
                let Some(from) = last.get(k).and_then(Value::as_f64) else {
                    return Err(format!("The current {k} is unknown"));
                };
                if gap(x, from) > step_max + 1e-9 {
                    return Err(format!("{k}: a step from {from} to {x} is larger than {step_max}"));
                }
            }
            last.insert(k.clone(), v.clone());
        }
    }
    Ok(())
}

/// The opposite of a check's operator, for a learned trigger (Section 7.6).
/// `==` and `!=` cannot be learned.
pub fn opposite(op: &str) -> Option<&'static str> {
    match op {
        "<" => Some(">="),
        "<=" => Some(">"),
        ">" => Some("<="),
        ">=" => Some("<"),
        _ => None,
    }
}

/// A learned Playbook from a kept Trial (Section 7.6). It stays `proposed`,
/// and disabled, until a person adopts it. It fires when the opposite of the
/// Proposal's first expected check holds, applies the same final values, and
/// runs as a Trial with the same checks. Its envelope covers the values the
/// Trial set or restored, with the largest single step it took; `maxPerDay`
/// and `cooldownSec` come from the allowlist entry's envelope. Returns `None`
/// when the first check uses `==` or `!=`.
pub fn learned_rule(
    id: &str,
    proposal: &Value,
    trial_id: &str,
    previous: &Value,
    plan: &[Value],
    allow_env: &Value,
) -> Option<Value> {
    let first = &proposal["expect"][0];
    let op = opposite(first["op"].as_str().unwrap_or(""))?;
    let mut when = json!({"signal": first["signal"], "op": op, "value": first["value"]});
    for k in ["feature", "windowSec"] {
        if !first[k].is_null() {
            when[k] = first[k].clone();
        }
    }
    let mut limits = Map::new();
    let mut last = previous.as_object().cloned().unwrap_or_default();
    for step in plan {
        for (k, v) in step.as_object().into_iter().flatten() {
            let (Some(x), Some(from)) = (v.as_f64(), last.get(k).and_then(Value::as_f64)) else { continue };
            let e = limits.entry(k.clone()).or_insert_with(|| json!({"min": from, "max": from, "maxStep": 0.0}));
            e["min"] = json!(e["min"].as_f64().unwrap_or(x).min(x));
            e["max"] = json!(e["max"].as_f64().unwrap_or(x).max(x));
            // Rounded to 9 places, so 2.0 - 1.8 reads as 0.2.
            let step = libm::round(gap(x, from) * 1e9) / 1e9;
            e["maxStep"] = json!(e["maxStep"].as_f64().unwrap_or(0.0).max(step));
            last.insert(k.clone(), v.clone());
        }
    }
    for e in limits.values_mut() {
        if e["maxStep"].as_f64().unwrap_or(0.0) <= 0.0 {
            if let Some(m) = e.as_object_mut() {
                m.remove("maxStep");
            }
        }
    }
    let mut rule = json!({
        "id": id, "enabled": false, "origin": "learned", "status": "proposed",
        "description": format!("Learned: {}", proposal["basis"].as_str().unwrap_or("a fix that worked")),
        "when": when,
        "then": {"capability": proposal["target"], "arguments": proposal["arguments"],
                 "expect": proposal["expect"], "undoIf": proposal["undoIf"]},
        "evidence": {"trials": [trial_id], "kept": 1, "undone": 0, "undoneInARow": 0},
    });
    if !limits.is_empty() {
        let mut env = json!({"arguments": limits});
        for k in ["maxPerDay", "cooldownSec"] {
            if !allow_env[k].is_null() {
                env[k] = allow_env[k].clone();
            }
        }
        rule["envelope"] = env;
    }
    Some(rule)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn proposal() -> Value {
        json!({"id": "7a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d", "target": "set_ramp_rate", "arguments": {"ramp_rate": 1.6}, "basis": "gentler",
            "steps": [{"arguments": {"ramp_rate": 1.8}, "waitSec": 600}, {"arguments": {"ramp_rate": 1.6}}],
            "expect": [{"signal": "room.temperature", "feature": "overshoot", "op": "<", "value": 5, "withinSec": 5400}],
            "undoIf": {"any": [{"signal": "room.temperature", "feature": "overshoot", "op": ">", "value": 15}]}})
    }

    fn env() -> Value {
        json!({"arguments": {"ramp_rate": {"min": 1.0, "max": 3.0, "maxStep": 0.2}}, "maxPerDay": 4, "cooldownSec": 600})
    }

    #[test]
    fn a_proposal_must_say_what_should_happen_and_when_to_undo() {
        assert!(check_proposal(&proposal()).is_ok());
        let mut p = proposal();
        p.as_object_mut().unwrap().remove("id");
        assert!(check_proposal(&p).is_ok(), "the Core assigns an id when it is absent");
        p["id"] = json!("not-a-uuid");
        assert!(check_proposal(&p).unwrap_err().contains("UUID"));
        let mut p = proposal();
        p.as_object_mut().unwrap().remove("undoIf");
        assert!(check_proposal(&p).unwrap_err().contains("undo"));
        let mut p = proposal();
        p["expect"] = json!([]);
        assert!(check_proposal(&p).unwrap_err().contains("expect"));
        let mut p = proposal();
        p["undoIf"] = json!({});
        assert!(check_proposal(&p).is_err());
        let mut p = proposal();
        p["expect"][0]["op"] = json!("~");
        assert!(check_proposal(&p).is_err());
        let mut p = proposal();
        p["expect"][0]["feature"] = json!("rate");
        assert!(check_proposal(&p).is_err(), "rate is now trend");
        let mut p = proposal();
        p["arguments"] = json!({"ramp_rate": 1.4});
        assert!(check_proposal(&p).unwrap_err().contains("last step"));
        let mut p = proposal();
        p["previous"] = json!({"ramp_rate": 9});
        assert!(check_proposal(&p).unwrap_err().contains("reads them itself"));
    }

    #[test]
    fn plans_are_the_steps_or_the_arguments() {
        assert_eq!(plan(&proposal()), vec![json!({"ramp_rate": 1.8}), json!({"ramp_rate": 1.6})]);
        let mut p = proposal();
        p.as_object_mut().unwrap().remove("steps");
        assert_eq!(plan(&p), vec![json!({"ramp_rate": 1.6})]);
        assert_eq!(wait_after(&proposal(), 0), 600_000);
        assert_eq!(watch_ms(&proposal()), 5_400_000);
        assert_eq!(undo_watch_ms(&proposal()), 0);
    }

    #[test]
    fn envelopes_limit_each_argument_and_its_step_size() {
        let prev = json!({"ramp_rate": 2.0, "mode": "auto"});
        assert!(within_envelope(&env(), &prev, &plan(&proposal())).is_ok());
        assert!(within_envelope(&env(), &prev, &[json!({"ramp_rate": 1.6})]).unwrap_err().contains("larger"));
        assert!(within_envelope(&env(), &prev, &[json!({"ramp_rate": 0.9})]).unwrap_err().contains("outside"));
        assert!(within_envelope(&env(), &prev, &[json!({"mode": "eco"})]).unwrap_err().contains("not in the envelope"));
        assert!(
            within_envelope(&env(), &prev, &[json!({"mode": "auto", "ramp_rate": 1.9})]).is_ok(),
            "an unchanged argument needs no envelope"
        );
        assert!(
            within_envelope(&json!({"min": 1, "max": 3}), &prev, &[json!({"ramp_rate": 1.9})]).is_err(),
            "the old flat form is refused"
        );
        let no_max = json!({"arguments": {"ramp_rate": {"min": 1.0}}});
        assert!(within_envelope(&no_max, &prev, &[json!({"ramp_rate": 1.9})]).is_err());
    }

    #[test]
    fn statistics_summarise_a_window() {
        let s: VecDeque<(u64, f64)> = [(0, 1.0), (60_000, 3.0), (120_000, 5.0)].into_iter().collect();
        assert_eq!(stat(&s, 60_000, "min"), Some(3.0));
        assert_eq!(stat(&s, 0, "max"), Some(5.0));
        assert_eq!(stat(&s, 0, "mean"), Some(3.0));
        assert_eq!(stat(&s, 0, "trend"), Some(2.0));
        assert_eq!(stat(&s, 999_999, "value"), Some(5.0));
        assert_eq!(stat(&s, 999_999, "mean"), None);
        assert_eq!(stat(&s, 0, "count"), Some(3.0));
        assert!(gap(stat(&s, 0, "stddev").unwrap(), 1.632_993_161_855_452) < 1e-9);
        let noisy: VecDeque<(u64, f64)> =
            [(0, 0.0), (60_000, 3.0), (120_000, 2.0), (180_000, 5.0)].into_iter().collect();
        assert!(gap(stat(&noisy, 0, "trend").unwrap(), 1.4) < 1e-9, "least squares, not first to last");
        assert!(holds("<", 4.0, 5.0) && !holds("<", 5.0, 5.0) && holds("==", 5.0, 5.0));
    }

    #[test]
    fn a_learned_rule_fires_on_the_opposite_check_with_the_envelope_that_held() {
        let p = proposal();
        let r = learned_rule("learned-1", &p, "t1", &json!({"ramp_rate": 2.0}), &plan(&p), &env()).unwrap();
        assert_eq!(r["status"], "proposed");
        assert_eq!(r["enabled"], false);
        assert!(r.get("reviewBy").is_none(), "reviewBy is set on adoption");
        assert_eq!(r["when"], json!({"signal": "room.temperature", "feature": "overshoot", "op": ">=", "value": 5}));
        assert_eq!(
            r["envelope"],
            json!({"arguments": {"ramp_rate": {"min": 1.6, "max": 2.0, "maxStep": 0.2}}, "maxPerDay": 4, "cooldownSec": 600})
        );
        assert_eq!(r["then"]["undoIf"], p["undoIf"]);
        let mut eq = proposal();
        eq["expect"][0]["op"] = json!("==");
        assert!(learned_rule("l", &eq, "t1", &json!({"ramp_rate": 2.0}), &plan(&eq), &env()).is_none());
    }
}
