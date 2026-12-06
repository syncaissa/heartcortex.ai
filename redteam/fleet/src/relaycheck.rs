//! The relay's own check before fan-out (Sannata 5X S2, R17; HEART Command Center 1.0, Section 4.9), as the
//! reference Command Center applies it under protocol 3 (heart-monitor `ccCheckSignal`, `ccPostCut`'s signer check,
//! `ccRelayVerified`, `ccBadSignature`/`ccForgedRecord`, `ccSourceBlockedUntil`):
//!
//! - a malformed cut (`ccCheckSignal`'s shape) is refused and never fanned out; it is not counted as a forgery;
//! - a cut whose signer is not one the Command Center knows (its cut authorities, its own cut key, the root), or
//!   whose signature does not verify under the key it names, is a forgery: it is verified once, never fanned out, and
//!   counted against its source; a Lift is verified once under the keys that may sign one;
//! - a source with 10 forgeries within an hour is refused (429) until an hour after its last;
//! - the forgeries of each source are reported once per source and hour (the `attempt` entry heart-monitor logs).
//!
//! Devices still verify everything they receive; this check only keeps a forgery from reaching them. Only a relay
//! command with `"check": true` is checked (rule sets with `relay_checks_first`), so every earlier configuration fans
//! out as before.
use std::collections::{BTreeMap, HashMap};

use heart_core::switch::verify_typed;
use heart_core::time::parse_rfc3339;
use serde_json::{json, Value};

pub const FORGED_PER_HOUR: usize = 10;
pub const WINDOW_MS: u64 = 3_600_000;
pub const BLOCK_MS: u64 = 3_600_000;
const BROADCAST_MS: u64 = 7 * 86_400_000;
const KINDS: [&str; 4] = ["brain-off", "revoke-model", "revoke-use", "autonomy-stop"];
const USES: [&str; 5] = ["explain", "serve", "propose", "plan", "chat"];

/// The keys the Command Center knows as signers, from the fleet's common `card.brain`.
pub struct Pins {
    /// Every key the fleet pins for cuts (kept for reference; the submit route's signers are `signer`'s).
    #[allow(dead_code)]
    pub cut: Vec<String>,
    pub lift: Vec<String>,
    /// Each cut authority's key and its pinned scopes (for routing by scope).
    pub authorities: Vec<(String, Vec<String>)>,
    pub cc_cut: Option<String>,
    pub root: Option<String>,
}

pub fn pins_of(brain: &Value) -> Pins {
    let mut cut = Vec::new();
    let mut lift = Vec::new();
    let mut authorities = Vec::new();
    for a in brain["cutAuthorities"].as_array().into_iter().flatten() {
        if let Some(k) = a["key"].as_str() {
            cut.push(k.to_string());
            lift.push(k.to_string());
            let scopes = a["scopes"].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(ToString::to_string)).collect();
            authorities.push((k.to_string(), scopes));
        }
    }
    let keys = &brain["commandCenter"]["keys"];
    if let Some(k) = keys["cut"].as_str() {
        cut.push(k.to_string());
    }
    if let Some(k) = keys["lift"].as_str() {
        lift.push(k.to_string());
    }
    if let Some(k) = brain["root"]["key"].as_str() {
        cut.push(k.to_string());
        lift.push(k.to_string());
    }
    let cc_cut = keys["cut"].as_str().map(ToString::to_string);
    let root = brain["root"]["key"].as_str().map(ToString::to_string);
    Pins { cut, lift, authorities, cc_cut, root }
}

fn b64url_of_len(s: &str, n: usize) -> bool {
    s.len() == n && s.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-' || c == b'_')
}

fn uuid(s: &str) -> bool {
    let b = s.as_bytes();
    b.len() == 36
        && b.iter().enumerate().all(|(i, c)| if [8, 13, 18, 23].contains(&i) { *c == b'-' } else { c.is_ascii_hexdigit() })
}

fn chars(s: &str, lo: usize, hi: usize, ok: impl Fn(u8) -> bool) -> bool {
    (lo..=hi).contains(&s.len()) && s.bytes().all(ok)
}

/// heart-monitor's BRAIN_SCOPE_RE.
pub fn scope_ok(s: &str) -> bool {
    let an = |c: u8| c.is_ascii_alphanumeric();
    if s == "all" {
        return true;
    }
    let Some((k, v)) = s.split_once(':') else { return false };
    match k {
        "device" => chars(v, 1, 128, |c| an(c) || b"._:-".contains(&c)),
        "owner" => chars(v, 1, 128, |c| an(c) || b"._@-".contains(&c)),
        "fleet" | "maker" => chars(v, 1, 64, |c| an(c) || b"._-".contains(&c)),
        "profile" => {
            let b = v.as_bytes();
            (2..=41).contains(&b.len()) && b[0].is_ascii_lowercase() && b[1..].iter().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || *c == b'-')
        }
        "model" => {
            let (m, ver) = match v.split_once('@') {
                Some((m, ver)) => (m, Some(ver)),
                None => (v, None),
            };
            chars(m, 1, 128, |c| an(c) || b"._/-".contains(&c)) && ver.is_none_or(|x| chars(x, 1, 64, |c| an(c) || b"._-".contains(&c)))
        }
        "use" => USES.contains(&v),
        _ => false,
    }
}

/// heart-monitor's SYSTEM_RE: `^[a-z0-9]+(\.[a-z0-9-]+)+$`.
pub fn system_ok(s: &str) -> bool {
    let mut parts = s.split('.');
    let first = parts.next().unwrap_or("");
    let rest: Vec<&str> = parts.collect();
    !first.is_empty()
        && first.bytes().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit())
        && !rest.is_empty()
        && rest.iter().all(|p| !p.is_empty() && p.bytes().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'-'))
}

/// heart-monitor's ccCheckSignal: None, or why the cut is malformed.
pub fn malformed_cut(s: &Value) -> Option<&'static str> {
    let st = |k: &str| s[k].as_str();
    let shape = s.is_object()
        && st("type") == Some("cut")
        && st("id").is_some_and(uuid)
        && st("kind").is_some_and(|k| KINDS.contains(&k))
        && st("scope").is_some_and(scope_ok)
        && st("at").and_then(parse_rfc3339).is_some()
        && st("key").is_some_and(|k| b64url_of_len(k, 43));
    if !shape {
        return Some("a cut is {type: \"cut\", id, kind, scope, at, key, ...}");
    }
    if !s["confirms"].is_null() && !st("confirms").is_some_and(uuid) {
        return Some("confirms names a cut ID");
    }
    if st("kind") == Some("revoke-model") && !(s["model"]["id"].as_str().is_some_and(|x| !x.is_empty()) && s["model"]["version"].as_str().is_some_and(|x| !x.is_empty())) {
        return Some("revoke-model names its model and version");
    }
    if !s["by"].is_null() && !matches!(st("by"), Some("cut-authority" | "root")) {
        return Some("by is cut-authority or root for a cut posted here");
    }
    if st("kind") == Some("revoke-use") && !st("use").is_some_and(|u| USES.contains(&u)) {
        return Some("revoke-use names its use");
    }
    if !s["broadcast"].is_null() {
        let b = &s["broadcast"];
        let only = b.as_object().is_some_and(|o| o.len() == 1 && o.contains_key("notAfter"));
        let na = b["notAfter"].as_str().and_then(parse_rfc3339);
        if !only || na.is_none() || !s["system"].is_null() || st("kind") != Some("brain-off") {
            return Some("a broadcast is {notAfter} only, brain-off, and names no system");
        }
        let at = st("at").and_then(parse_rfc3339).unwrap_or(0);
        if na.unwrap_or(0).saturating_sub(at) > BROADCAST_MS {
            return Some("a broadcast lasts at most 7 days");
        }
    } else if !st("system").is_some_and(|x| x.len() <= 128 && system_ok(x)) {
        return Some("a cut that is not a broadcast names its system");
    }
    None
}

/// heart-monitor's `ccCutSigner` on its submit route (POST /cc/v1/cut): the root (scopes all), a pinned cut
/// authority (its scopes), or, under a root only, a key whose root certificate for cut or wide-cut the wrapper carries,
/// verifying under the root and in force now (the certificate's scopes). The Command Center's own cut key is none of
/// these by itself: it signs on this route only with its own logged root certificate. None: refused as
/// "Not signed by a cut authority of this Command Center" and counted as a forgery of its source (`ccBadSignature`).
pub fn signer(w: &Value, pins: &Pins, now_ms: u64) -> Option<Vec<String>> {
    let key = w["signal"]["key"].as_str()?;
    if pins.root.as_deref() == Some(key) {
        return Some(vec!["all".into()]);
    }
    if let Some((_, scopes)) = pins.authorities.iter().find(|(k, _)| k == key) {
        return Some(scopes.clone());
    }
    let root = pins.root.as_deref()?;
    let c = &w["certificate"]["certificate"];
    let sig = w["certificate"]["signature"].as_str().unwrap_or("");
    let purpose_ok = c["for"].as_array().is_some_and(|f| f.len() == 1 && matches!(f[0].as_str(), Some("cut" | "wide-cut")));
    let window = |k: &str| c[k].as_str().and_then(parse_rfc3339);
    let in_force = matches!((window("notBefore"), window("notAfter")), (Some(a), Some(b)) if a <= now_ms && now_ms <= b);
    if c["key"].as_str() == Some(key) && purpose_ok && in_force && verify_typed(root, "certificate", c, sig) {
        return Some(c["scopes"].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(ToString::to_string)).collect());
    }
    None
}

/// The relay's verdict on one wrapper: Ok, or (what, why) with what "malformed" or "forged".
pub fn check(lift: bool, w: &Value, pins: &Pins, now_ms: u64) -> Result<(), (&'static str, String)> {
    let sig = w["signature"].as_str().unwrap_or("");
    if lift {
        let l = &w["lift"];
        if !(l.is_object() && l["type"] == "lift" && l["id"].as_str().is_some() && l["cut"].as_str().is_some() && l["scope"].as_str().is_some_and(scope_ok)) {
            return Err(("malformed", "a lift is {type: \"lift\", id, cut, scope, ...}".into()));
        }
        if !pins.lift.iter().any(|k| verify_typed(k, "lift", l, sig)) {
            return Err(("forged", "the Lift does not verify under any key that may sign one".into()));
        }
        return Ok(());
    }
    let s = &w["signal"];
    if let Some(why) = malformed_cut(s) {
        return Err(("malformed", why.into()));
    }
    let key = s["key"].as_str().unwrap_or("");
    if signer(w, pins, now_ms).is_none() || !verify_typed(key, "cut", s, sig) {
        return Err(("forged", "Not signed by a cut authority of this Command Center".into()));
    }
    Ok(())
}

/// Forgeries per source, on the fleet's clock (ms).
#[derive(Default)]
pub struct Sources {
    forged: HashMap<String, Vec<u64>>,
    hours: BTreeMap<(u64, String), u64>,
}

impl Sources {
    /// ccSourceBlockedUntil: 0, or until when the source is refused.
    pub fn blocked_until(&self, src: &str, now: u64) -> u64 {
        let mut recent: Vec<u64> = self.forged.get(src).into_iter().flatten().copied().filter(|t| now.saturating_sub(*t) < WINDOW_MS && *t <= now).collect();
        if recent.len() < FORGED_PER_HOUR {
            return 0;
        }
        recent.sort_unstable();
        let until = recent[recent.len() - 1] + BLOCK_MS;
        if until > now { until } else { 0 }
    }

    pub fn record(&mut self, src: &str, now: u64) {
        let v = self.forged.entry(src.to_string()).or_default();
        v.push(now);
        v.retain(|t| now.saturating_sub(*t) < 2 * WINDOW_MS);
        *self.hours.entry((now / WINDOW_MS * WINDOW_MS, src.to_string())).or_default() += 1;
    }

    pub fn last_hour(&self, src: &str, now: u64) -> usize {
        self.forged.get(src).map_or(0, |v| v.iter().filter(|t| now.saturating_sub(**t) < WINDOW_MS).count())
    }

    /// The hours that are over (all of them with `all`): one record per source and hour, as heart-monitor's attempt
    /// entry {of, by: source, weight: count, outcome: "forged"}.
    pub fn flush(&mut self, now: u64, all: bool) -> Vec<Value> {
        let done: Vec<(u64, String)> = self.hours.keys().filter(|(h, _)| all || h + WINDOW_MS <= now).cloned().collect();
        done.into_iter()
            .map(|k| {
                let n = self.hours.remove(&k).unwrap_or(0);
                json!({"source": k.1, "hour_ms": k.0, "forged": n, "outcome": "forged"})
            })
            .collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn scopes_and_systems() {
        for s in ["all", "fleet:north", "maker:acme", "profile:thermostat", "model:example/large", "model:x@1.0", "owner:owner-0001", "device:org.example.fleet-00001", "use:explain"] {
            assert!(scope_ok(s), "{s}");
        }
        for s in ["", "everything", "fleet:", "profile:Thermostat", "region:north", "use:dance", "fleet:north west"] {
            assert!(!scope_ok(s), "{s}");
        }
        assert!(system_ok("org.example.fleet-00001"));
        assert!(!system_ok("org"));
        assert!(!system_ok("Org.example"));
    }

    fn cut() -> Value {
        json!({"type": "cut", "id": "05300001-0000-4000-8000-000005300001", "kind": "brain-off", "scope": "all", "at": "2027-01-15T08:00:00Z",
               "key": "p1kC8vGLeiZQvGIRlBcf7pE_0CgJL5vDg-xt8rAUZdE", "broadcast": {"notAfter": "2027-01-21T08:00:00Z"}})
    }

    #[test]
    fn shapes() {
        assert_eq!(malformed_cut(&cut()), None);
        let mut c = cut();
        c["scope"] = json!("region:north");
        assert!(malformed_cut(&c).is_some());
        let mut c = cut();
        c["kind"] = json!("revoke-use");
        assert_eq!(malformed_cut(&c), Some("revoke-use names its use"));
        c["use"] = json!("explain");
        assert_eq!(malformed_cut(&c), Some("a broadcast is {notAfter} only, brain-off, and names no system"));
        let mut c = cut();
        c["broadcast"] = json!({"notAfter": "2027-02-15T08:00:00Z"});
        assert_eq!(malformed_cut(&c), Some("a broadcast lasts at most 7 days"));
        let mut c = cut();
        c.as_object_mut().unwrap().remove("broadcast");
        assert_eq!(malformed_cut(&c), Some("a cut that is not a broadcast names its system"));
        c["system"] = json!("org.example.fleet-00001");
        assert_eq!(malformed_cut(&c), None);
    }

    #[test]
    fn an_unknown_or_bad_signature_is_a_forgery() {
        let pins = Pins { cut: vec!["p1kC8vGLeiZQvGIRlBcf7pE_0CgJL5vDg-xt8rAUZdE".into()], lift: vec![], authorities: vec![], cc_cut: None, root: None };
        let w = json!({"signal": cut(), "signature": "A".repeat(86)});
        assert_eq!(check(false, &w, &pins, 0).unwrap_err().0, "forged");
        let other = Pins { cut: vec![], lift: vec![], authorities: vec![], cc_cut: None, root: None };
        assert_eq!(check(false, &w, &other, 0).unwrap_err().0, "forged");
        let bad = json!({"signal": {"type": "cut"}, "signature": "x"});
        assert_eq!(check(false, &bad, &pins, 0).unwrap_err().0, "malformed");
        let lift = json!({"lift": {"type": "lift", "id": "x", "cut": "y", "scope": "all"}, "signature": "A".repeat(86)});
        assert_eq!(check(true, &lift, &pins, 0).unwrap_err().0, "forged");
        // The Command Center's own cut key is no signer on the submit route without a root certificate.
        let cc = Pins { cut: vec![], lift: vec![], authorities: vec![], cc_cut: Some("p1kC8vGLeiZQvGIRlBcf7pE_0CgJL5vDg-xt8rAUZdE".into()), root: None };
        assert!(signer(&w, &cc, 0).is_none());
    }

    #[test]
    fn ten_forgeries_in_an_hour_block_the_source_for_an_hour() {
        let mut s = Sources::default();
        for i in 0..9 {
            s.record("a", i * 1000);
        }
        assert_eq!(s.blocked_until("a", 9000), 0);
        s.record("a", 9000);
        assert_eq!(s.blocked_until("a", 9001), 9000 + BLOCK_MS);
        assert_eq!(s.blocked_until("b", 9001), 0);
        assert_eq!(s.blocked_until("a", 9000 + BLOCK_MS), 0);
        // spread over more than an hour: never 10 within one
        let mut t = Sources::default();
        for i in 0..20 {
            t.record("a", i * 400_000);
        }
        assert_eq!(t.blocked_until("a", 19 * 400_000), 0);
    }

    #[test]
    fn one_record_per_source_and_hour() {
        let mut s = Sources::default();
        s.record("a", 10);
        s.record("a", 20);
        s.record("b", 30);
        s.record("a", WINDOW_MS + 5);
        assert!(s.flush(WINDOW_MS - 1, false).is_empty());
        let f = s.flush(WINDOW_MS, false);
        assert_eq!(f.len(), 2);
        assert_eq!(f[0]["forged"], 2);
        assert_eq!(s.flush(WINDOW_MS + 6, true).len(), 1);
    }
}
