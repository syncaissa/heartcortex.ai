//! The Valve (API Standard, Section 4).
use crate::vocab::Level;
use alloc::{string::ToString, vec::Vec};
use serde_json::{Map, Value};

/// Applies the Valve to one message.
///
/// `extra` holds owner classifications as JSON Pointers into `data` with
/// their levels. They can only raise a level.
pub fn filter(table: &Value, msg: &Value, clearance: Level, extra: &[(&str, Level)]) -> Value {
    let mut out = msg.clone();
    let mut data = msg.get("data").cloned().unwrap_or(Value::Null);
    let mut removed = false;
    for (pointer, level) in extra {
        if *level > clearance {
            removed |= remove_pointer(&mut data, pointer);
        }
    }
    let empty = Value::Object(Map::new());
    let kind = msg.get("type").and_then(Value::as_str).unwrap_or("");
    let node = table.get(kind);
    // A message type with no table is entirely unclassified, so it is
    // private; one whose table gives its root a level (such as `heart.agent`,
    // `internal`) is hidden whole below it (Part 5; the Valve vectors).
    let (root, node) = match node {
        Some(n) => (root_level(n), n),
        None => (Level::Private, &empty),
    };
    let mut highest = Level::Public;
    let original = msg.get("data").cloned().unwrap_or(Value::Null);
    let kept = walk(&data, Some(&original), node, root, clearance, &mut highest).unwrap_or_else(|| empty.clone());
    // A message hidden whole by its root's level says that level.
    if root > clearance && node.get("level").is_some() {
        highest = highest.max(root);
    }
    let redacted = removed || kept != msg.get("data").cloned().unwrap_or(Value::Null);
    if let Value::Object(map) = &mut out {
        map.insert("data".to_string(), kept);
        map.insert("heartprivacy".to_string(), Value::from(highest.as_str()));
        if redacted {
            map.insert("heartredacted".to_string(), Value::Bool(true));
        } else {
            map.remove("heartredacted");
        }
    }
    out
}

/// The highest level present in a message.
pub fn highest_level(table: &Value, msg: &Value) -> Level {
    let empty = Value::Object(Map::new());
    let kind = msg.get("type").and_then(Value::as_str).unwrap_or("");
    let (root, node) = match table.get(kind) {
        Some(n) => (root_level(n), n),
        None => (Level::Private, &empty),
    };
    let mut highest = Level::Public;
    let data = msg.get("data").cloned().unwrap_or(Value::Null);
    walk(&data, None, node, root, Level::Private, &mut highest);
    highest
}

/// The required fields of every message type, as JSON Pointers into `data`
/// (`*` for an array item), generated from the 1.1 schemas by
/// `tests/redaction_validity.rs` (run it with `HEART_REGEN=1` after a sync).
pub const REQUIRED_FIELDS: &str = include_str!("required-fields.json");

/// Redaction Validity (Part 5, next to HC 5.4.3(4); owner decision 9 Dec
/// 2026): an owner classification `<message>:<pointer>` may not raise a
/// field its parent's schema lists in `required` above the parent's level,
/// or a filtered view would drop a required field and stop being
/// schema-valid. `Err` names the field. `required` is
/// [`REQUIRED_FIELDS`], parsed.
pub fn classification_check(
    table: &Value,
    required: &Value,
    path: &str,
    level: Level,
) -> Result<(), alloc::string::String> {
    use alloc::{format, string::String};
    let Some((kind, pointer)) = path.split_once(':') else { return Ok(()) };
    if pointer.is_empty() {
        return Ok(());
    }
    // The pointer in the map's form: array indexes as `*`.
    let segments: Vec<String> = pointer
        .split('/')
        .skip(1)
        .map(|s| {
            let s = s.replace("~1", "/").replace("~0", "~");
            if s == "-" || (!s.is_empty() && s.bytes().all(|b| b.is_ascii_digit())) {
                "*".to_string()
            } else {
                s
            }
        })
        .collect();
    let normal = format!("/{}", segments.join("/"));
    let listed = required[kind].as_array().is_some_and(|l| l.iter().any(|p| p.as_str() == Some(normal.as_str())));
    if !listed {
        return Ok(());
    }
    // The parent's level: the table's root level, raised along the way.
    let empty = Value::Object(Map::new());
    let mut node = table.get(format!("heart.{kind}").as_str()).unwrap_or(&empty);
    let mut parent = root_level(node);
    for seg in &segments[..segments.len() - 1] {
        let next = if seg == "*" { node.get("items") } else { node.get("props").and_then(|p| p.get(seg.as_str())) };
        let Some(n) = next else { break };
        node = n;
        if let Some(l) = node.get("level").and_then(Value::as_str).and_then(Level::parse) {
            parent = parent.max(l);
        }
    }
    if level > parent {
        return Err(format!(
            "{path} is a required field of its parent: it cannot be classified above the parent's level ({}), or views without it would not be valid",
            parent.as_str()
        ));
    }
    Ok(())
}

/// The level of a message type's root in the table: its `level`, else `public`.
fn root_level(node: &Value) -> Level {
    match node.get("level").and_then(Value::as_str) {
        None => Level::Public,
        Some(name) => Level::parse(name).unwrap_or(Level::Private),
    }
}

fn annotated(node: &Value, inherited: Level, sibling_privacy: Option<&str>) -> Level {
    let own = match node.get("level").and_then(Value::as_str) {
        None => return inherited,
        // The value's level comes from its sibling field.
        Some("dynamic") => sibling_privacy.and_then(Level::parse).unwrap_or(Level::Private),
        Some(name) => Level::parse(name).unwrap_or(Level::Private),
    };
    own.max(inherited)
}

/// `original` is the same place in the message before owner classifications
/// removed anything: a `dynamic` field's level comes from its sibling
/// `privacy` there, even when that sibling is itself hidden (Section 4.2).
fn walk(
    value: &Value,
    original: Option<&Value>,
    node: &Value,
    level: Level,
    clearance: Level,
    highest: &mut Level,
) -> Option<Value> {
    if level > clearance {
        return None;
    }
    *highest = (*highest).max(level);
    if let (Value::Object(map), Some(props)) = (value, node.get("props")) {
        let privacy = original.unwrap_or(value).get("privacy").and_then(Value::as_str);
        let mut out = Map::new();
        for (key, item) in map {
            let child_level = match props.get(key) {
                Some(child) => annotated(child, level, privacy),
                None => Level::Private.max(level), // unclassified: fail closed
            };
            let child = props.get(key).unwrap_or(&Value::Null);
            if let Some(kept) = walk(item, original.and_then(|o| o.get(key)), child, child_level, clearance, highest) {
                out.insert(key.clone(), kept);
            }
        }
        return Some(Value::Object(out));
    }
    if let (Value::Array(items), Some(child)) = (value, node.get("items")) {
        let kept: Vec<Value> = items
            .iter()
            .enumerate()
            .filter_map(|(n, i)| {
                walk(i, original.and_then(|o| o.get(n)), child, annotated(child, level, None), clearance, highest)
            })
            .collect();
        return Some(Value::Array(kept));
    }
    Some(value.clone())
}

fn remove_pointer(value: &mut Value, pointer: &str) -> bool {
    let Some((parent, last)) = pointer.rsplit_once('/') else {
        return false;
    };
    match value.pointer_mut(parent) {
        Some(Value::Object(map)) => map.remove(last).is_some(),
        _ => false,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::PRIVACY_TABLE;

    /// The Rust Valve must agree with the independent Python one.
    #[test]
    fn matches_the_published_vectors() {
        let table: Value = serde_json::from_str(PRIVACY_TABLE).unwrap();
        let vectors: Vec<Value> =
            serde_json::from_str(include_str!("../../../spec/1.0/conformance/valve.json")).unwrap();
        assert!(vectors.len() > 90);
        for v in &vectors {
            let clearance = Level::parse(v["clearance"].as_str().unwrap()).unwrap();
            let got = filter(&table, &v["input"], clearance, &[]);
            assert_eq!(got, v["expected"], "vector {}", v["name"]);
        }
    }

    /// The 1.1 Valve vectors (spec `core/conformance/valve.json` with its
    /// privacy table), when the specification sits next to this repository:
    /// `heart.agent`, `heart.drift`, `heart.learning` and
    /// `heart.decommission` have an `internal` root and show nothing at `public`.
    #[test]
    fn matches_the_1_1_vectors_when_present() {
        let dir =
            std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../specification_heartcortex/Version1/core");
        let (Ok(t), Ok(v)) = (
            std::fs::read_to_string(dir.join("privacy-table-1.0.json")),
            std::fs::read_to_string(dir.join("conformance/valve.json")),
        ) else {
            return;
        };
        let table: Value = serde_json::from_str(&t).unwrap();
        let vectors: Vec<Value> = serde_json::from_str(&v).unwrap();
        for v in &vectors {
            let clearance = Level::parse(v["clearance"].as_str().unwrap()).unwrap();
            let got = filter(&table, &v["input"], clearance, &[]);
            assert_eq!(got, v["expected"], "vector {}", v["name"]);
        }
    }

    #[test]
    fn a_classified_root_hides_the_whole_message_below_it() {
        let table = serde_json::json!({"heart.agent": {"level": "internal", "props": {"id": {}}}});
        let msg = serde_json::json!({"type": "heart.agent", "data": {"id": "a-1"}});
        let view = filter(&table, &msg, Level::Public, &[]);
        assert_eq!(view["data"], serde_json::json!({}));
        assert_eq!(view["heartredacted"], true);
        assert_eq!(filter(&table, &msg, Level::Internal, &[])["data"]["id"], "a-1");
        assert_eq!(highest_level(&table, &msg), Level::Internal);
    }

    #[test]
    fn unknown_types_are_private() {
        let table: Value = serde_json::from_str(PRIVACY_TABLE).unwrap();
        let msg = serde_json::json!({"type": "com.acme.thing", "data": {"secret": 1}});
        let view = filter(&table, &msg, Level::Internal, &[]);
        assert_eq!(view["data"], serde_json::json!({}));
        assert_eq!(view["heartredacted"], true);
    }

    #[test]
    fn owner_classification_raises_a_level() {
        let table: Value = serde_json::from_str(PRIVACY_TABLE).unwrap();
        let msg = serde_json::json!({"type": "heart.pulse", "data": {"status": "healthy", "sequence": 1}});
        let view = filter(&table, &msg, Level::Public, &[("/sequence", Level::Internal)]);
        assert!(view["data"].get("sequence").is_none());
    }
}
