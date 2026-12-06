//! Routing by scope (owner's decision for Addendum 3, DEVIATIONS 27 and 28): the relay sends a cut only to the
//! devices its scope covers, as the reference Command Center routes it (heart-monitor `ccCutsOn`/the lease reply:
//! a cut row is sent to a device only when `ccRowMatch` is not false, that is `ccScopeMatch(scope, facts)` from the
//! device's Card, and a one-device cut only to the device whose system it names; a broadcast whose offer has ended is
//! not sent; `ccPostCut`/`ccJudgeCut` refuse, once, a cut whose signer may not use its scope). A Lift goes only to
//! the devices that hold the cut it names (heart-monitor sends a Lift with the cut's row, to devices that hold it).
//! A wrapper that would reach no device is refused once at the relay, with the reason, and never fanned out.
//!
//! The scope test is heart-core's own (`switch::scope_matches` over the facts of the device's Card), which on the
//! fleet's Cards gives heart-monitor's `ccScopeMatch` with every fact known. Only a relay command with
//! `"route": true` is routed (rule sets with `relay_routes_by_scope`), so the published rounds fan out as before.
use heart_core::switch::{broad, scope_matches, signer_covers, Facts};
use heart_core::time::parse_rfc3339;
use serde_json::Value;

use crate::relaycheck::{signer, Pins};

/// The devices (indexes among `targets`) a cut is sent to, or why it is refused at the relay.
pub fn route_cut(w: &Value, targets: &[usize], facts: &[Facts], pins: &Pins, now_ms: u64) -> Result<Vec<usize>, String> {
    let s = &w["signal"];
    let scope = s["scope"].as_str().unwrap_or("");
    let key = s["key"].as_str().unwrap_or("");
    let broadcast = !s["broadcast"].is_null();
    // heart-monitor's submit route first knows the signer (ccCutSigner), then its scopes (ccJudgeCut).
    let Some(scopes) = signer(w, pins, now_ms) else {
        return Err("NOT-A-SIGNER".into());
    };
    if !signer_covers(&scopes, scope) {
        return Err("This authority may not cut that scope".into());
    }
    if pins.cc_cut.as_deref() == Some(key) {
        // The Command Center's own cuts are of one device or one owner, never a broadcast; under a root never broad.
        if broadcast {
            return Err("Only a cut authority or the root broadcasts".into());
        }
        if pins.root.is_some() && broad(scope) {
            return Err("Under a root the Command Center's cut key has no broad scope".into());
        }
    }
    if broadcast {
        if let Some(na) = s["broadcast"]["notAfter"].as_str().and_then(parse_rfc3339) {
            if now_ms > na {
                return Err("The broadcast's offer has ended: it is not relayed".into());
            }
        }
    }
    let system = if broadcast { None } else { s["system"].as_str() };
    if let Some(sys) = system {
        if !facts.iter().any(|f| f.id == sys) {
            return Err("No device of this Command Center has that system ID: this cut cannot be relayed from here".into());
        }
    }
    let out: Vec<usize> = targets.iter().copied().filter(|&i| system.is_none_or(|sys| facts[i].id == sys) && scope_matches(scope, &facts[i])).collect();
    if out.is_empty() {
        return Err("The cut's scope covers none of the devices it was sent to".into());
    }
    Ok(out)
}

/// The devices a Lift is sent to: those among `targets` that hold its cut.
pub fn route_lift(w: &Value, targets: &[usize], holds: impl Fn(usize, &str) -> bool) -> Result<Vec<usize>, String> {
    let cut = w["lift"]["cut"].as_str().unwrap_or("");
    let out: Vec<usize> = targets.iter().copied().filter(|&i| holds(i, cut)).collect();
    if out.is_empty() {
        return Err("No device it was sent to holds that cut".into());
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn facts(id: &str, region: &str, maker: &str) -> Facts {
        Facts { id: id.into(), owner: "o1".into(), labels: vec![region.into()], profiles: vec!["thermostat".into()], maker: maker.into(), models: vec![("m".into(), String::new())], uses: vec!["explain".into()] }
    }

    fn pins() -> Pins {
        Pins { cut: vec![], lift: vec![], authorities: vec![("A".into(), vec!["fleet:north".into()]), ("ALL".into(), vec!["all".into()]), ("CC".into(), vec!["all".into()])],
               cc_cut: Some("CC".into()), root: None }
    }

    fn bc(key: &str, scope: &str) -> Value {
        json!({"signal": {"type": "cut", "scope": scope, "key": key, "kind": "brain-off", "broadcast": {"notAfter": "2027-01-21T08:00:00Z"}}})
    }

    #[test]
    fn a_cut_goes_only_where_its_scope_covers() {
        let f = vec![facts("a.b-0", "north", "acme"), facts("a.b-1", "south", "acme"), facts("a.b-2", "north", "globex")];
        let all = [0, 1, 2];
        let now = parse_rfc3339("2027-01-15T08:00:00Z").unwrap();
        assert_eq!(route_cut(&bc("A", "fleet:north"), &all, &f, &pins(), now).unwrap(), vec![0, 2]);
        assert_eq!(route_cut(&bc("ALL", "maker:globex"), &all, &f, &pins(), now).unwrap(), vec![2]);
        assert_eq!(route_cut(&bc("ALL", "maker:globex"), &[0, 1], &f, &pins(), now).unwrap_err(), "The cut's scope covers none of the devices it was sent to");
        assert_eq!(route_cut(&bc("A", "all"), &all, &f, &pins(), now).unwrap_err(), "This authority may not cut that scope");
        assert_eq!(route_cut(&bc("CC", "all"), &all, &f, &pins(), now).unwrap_err(), "Only a cut authority or the root broadcasts");
        let late = parse_rfc3339("2027-01-22T08:00:00Z").unwrap();
        assert!(route_cut(&bc("ALL", "all"), &all, &f, &pins(), late).unwrap_err().contains("offer has ended"));
        let one = json!({"signal": {"type": "cut", "scope": "fleet:north", "key": "ALL", "system": "a.b-1"}});
        assert!(route_cut(&one, &all, &f, &pins(), now).is_err());           // a.b-1 is south
        let one = json!({"signal": {"type": "cut", "scope": "device:a.b-2", "key": "ALL", "system": "a.b-2"}});
        assert_eq!(route_cut(&one, &all, &f, &pins(), now).unwrap(), vec![2]);
        let none = json!({"signal": {"type": "cut", "scope": "all", "key": "ALL", "system": "x.y"}});
        assert!(route_cut(&none, &all, &f, &pins(), now).unwrap_err().starts_with("No device of this Command Center"));
        let mut nope = pins();
        nope.authorities.pop();     // the Command Center's key with no certificate: no signer on the submit route
        assert_eq!(route_cut(&bc("CC", "device:a.b-0"), &all, &f, &nope, now).unwrap_err(), "NOT-A-SIGNER");
        let mut rooted = pins();
        rooted.root = Some("R".into());
        let cc = json!({"signal": {"type": "cut", "scope": "fleet:north", "key": "CC", "system": "a.b-0"}});
        assert!(route_cut(&cc, &all, &f, &rooted, now).unwrap_err().starts_with("Under a root"));
    }

    #[test]
    fn a_lift_goes_only_to_holders() {
        let w = json!({"lift": {"cut": "c1"}});
        assert_eq!(route_lift(&w, &[0, 1, 2], |i, c| c == "c1" && i == 1).unwrap(), vec![1]);
        assert!(route_lift(&w, &[0, 2], |i, _| i == 1).is_err());
    }
}
