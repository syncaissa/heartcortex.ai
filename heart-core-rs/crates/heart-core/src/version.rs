//! HEART-CORTEX versions on the wire (Part 4, HC 4.4.1).
//!
//! One base path, `/heart/v1`, for every 1.x version; the minor version is in
//! `Heart-Version`. This Core is 1.1 and sends `Heart-Version: 1.1`
//! (HC 4.4.1(1)(a)). As a client, it relies on a 1.1 behaviour of another
//! system only in an answer whose `Heart-Version` names 1.1 or later
//! (HC 4.4.1(3), (3)(a)).

/// The version this Core speaks and sends.
pub const HEART_VERSION: &str = "1.1";

/// Request members introduced in 1.1 that a client relies on being applied
/// (HC 4.4.1(3)): `physicalAI.deadlineMs`, an input's `source`, `judgement`,
/// `claims`.
pub const RELIES_ON_1_1: &[&str] = &["deadlineMs", "judgement", "claims", "physicalAI"];

/// True if a response's `Heart-Version` names major 1 and minor 1 or more.
/// A missing header, minor 0, another major or anything malformed is false
/// (HC 4.4.1(3)(a)).
pub fn at_least_1_1(header: Option<&str>) -> bool {
    let Some((major, minor)) = header.map(str::trim).and_then(|h| h.split_once('.')) else { return false };
    major == "1" && minor.parse::<u32>().is_ok_and(|m| m >= 1)
}

/// True if a request body uses a 1.1 member at its top level or one level down.
pub fn relies_on_1_1(body: &serde_json::Value) -> bool {
    let has = |v: &serde_json::Value| RELIES_ON_1_1.iter().any(|k| v.get(*k).is_some());
    has(body) || body.as_object().is_some_and(|m| m.values().any(has))
}

#[cfg(test)]
mod tests {
    use super::*;

    /// P4-VERSION-CLIENT (HC 4.4.1(3), (3)(a)).
    #[test]
    fn p4_version_client_only_1_1_or_later_answers_count() {
        for ok in ["1.1", "1.2", " 1.10 "] {
            assert!(at_least_1_1(Some(ok)), "{ok}");
        }
        for no in [None, Some("1.0"), Some("2.1"), Some("1"), Some("1.x"), Some("")] {
            assert!(!at_least_1_1(no), "{no:?}");
        }
        assert!(relies_on_1_1(&serde_json::json!({"task": "explain", "judgement": {}})));
        assert!(relies_on_1_1(&serde_json::json!({"request": {"physicalAI": {"deadlineMs": 50}}})));
        assert!(!relies_on_1_1(&serde_json::json!({"task": "explain", "context": []})));
    }
}
