//! Property tests: the Valve (API Standard, Section 4).
//!
//! Random messages of every type in the published privacy table, with random
//! extra (unclassified) fields, random `privacy` siblings for `dynamic`
//! fields and random owner classifications, are filtered at each clearance.
//! The view must hold only fields at or below the clearance, never a
//! `never-share` field, no unclassified field below `private`, nothing that was
//! not in the message, and honest `heartredacted` / `heartprivacy`.
mod common;

use common::*;
use heart_core::{view_message, Level, PRIVACY_TABLE};
use proptest::prelude::*;
use serde_json::{json, Map, Value};
use std::sync::OnceLock;

fn table() -> &'static Value {
    static T: OnceLock<Value> = OnceLock::new();
    T.get_or_init(|| serde_json::from_str(PRIVACY_TABLE).unwrap())
}

/// A small deterministic generator (xorshift), seeded by proptest.
struct Gen(u64);

impl Gen {
    fn next(&mut self) -> u64 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        self.0
    }
    fn chance(&mut self, p: f64) -> bool {
        (self.next() % 1000) as f64 / 1000.0 < p
    }
    fn pick<'a, T>(&mut self, xs: &'a [T]) -> &'a T {
        &xs[(self.next() % xs.len() as u64) as usize]
    }
}

const PRIVACY_VALUES: [&str; 7] = ["public", "internal", "private", "never-share", "PUBLIC", "", "secret"];

fn scalar(g: &mut Gen) -> Value {
    match g.next() % 6 {
        0 => json!(g.next() % 1000),
        1 => json!("text"),
        2 => json!(true),
        3 => Value::Null,
        4 => json!(-1.5),
        _ => json!("\u{202e}<script>'; DROP TABLE x;--"),
    }
}

fn free(g: &mut Gen, depth: u32) -> Value {
    if depth == 0 || g.chance(0.6) {
        return scalar(g);
    }
    if g.chance(0.5) {
        let mut m = Map::new();
        for i in 0..(g.next() % 3) {
            m.insert(format!("k{i}"), free(g, depth - 1));
        }
        Value::Object(m)
    } else {
        Value::Array((0..(g.next() % 3)).map(|_| free(g, depth - 1)).collect())
    }
}

/// A random value shaped by a privacy-table node.
fn shaped(g: &mut Gen, node: &Value, depth: u32) -> Value {
    if depth == 0 {
        return scalar(g);
    }
    if let Some(props) = node.get("props").and_then(Value::as_object) {
        let mut m = Map::new();
        for (k, child) in props {
            if g.chance(0.7) {
                m.insert(k.clone(), shaped(g, child, depth - 1));
            }
        }
        // A dynamic field takes its level from the sibling `privacy`.
        if props.values().any(|c| c["level"] == "dynamic") && g.chance(0.8) {
            m.insert("privacy".into(), json!(*g.pick(&PRIVACY_VALUES)));
        }
        // Fields the schema does not classify.
        for i in 0..(g.next() % 3) {
            if g.chance(0.4) {
                m.insert(format!("unclassified{i}"), free(g, 2));
            }
        }
        return Value::Object(m);
    }
    if let Some(items) = node.get("items") {
        return Value::Array((0..(g.next() % 3)).map(|_| shaped(g, items, depth - 1)).collect());
    }
    free(g, 2)
}

fn rank(l: Level) -> u8 {
    l as u8
}

/// Section 4.2, written from the text: schema annotation, inheritance (may
/// only raise), `dynamic` from the sibling `privacy` (fail closed), and any
/// field still unclassified is private. Returns the expected view, or None.
fn expected(
    value: &Value,
    node: Option<&Value>,
    level: Level,
    clearance: Level,
    extra: &[(String, Level)],
    path: &str,
) -> Option<Value> {
    let mut level = level;
    for (p, l) in extra {
        if p == path {
            level = level.max(*l);
        }
    }
    if level > clearance {
        return None;
    }
    let props = node.and_then(|n| n.get("props")).and_then(Value::as_object);
    match (value, props) {
        (Value::Object(m), Some(props)) => {
            let sibling = m.get("privacy").and_then(Value::as_str);
            let mut out = Map::new();
            for (k, v) in m {
                let child = props.get(k);
                let own = match child.and_then(|c| c.get("level")).and_then(Value::as_str) {
                    _ if child.is_none() => Level::Private,
                    None => level,
                    Some("dynamic") => sibling.and_then(Level::parse).unwrap_or(Level::Private),
                    Some(name) => Level::parse(name).unwrap_or(Level::Private),
                };
                if let Some(x) = expected(v, child, own.max(level), clearance, extra, &format!("{path}/{k}")) {
                    out.insert(k.clone(), x);
                }
            }
            Some(Value::Object(out))
        }
        (Value::Array(items), _) if node.and_then(|n| n.get("items")).is_some() => {
            let child = node.unwrap().get("items");
            let own = match child.and_then(|c| c.get("level")).and_then(Value::as_str) {
                None => level,
                Some(name) => Level::parse(name).unwrap_or(Level::Private),
            };
            Some(Value::Array(
                items.iter().filter_map(|i| expected(i, child, own.max(level), clearance, extra, "\u{0}")).collect(),
            ))
        }
        // A free-form object: its fields inherit its level; owner
        // classifications may still raise one of them.
        (Value::Object(m), None) => Some(Value::Object(
            m.iter()
                .filter(|(k, _)| !extra.iter().any(|(p, l)| *p == format!("{path}/{k}") && *l > clearance))
                .map(|(k, v)| (k.clone(), v.clone()))
                .collect(),
        )),
        _ => Some(value.clone()),
    }
}

/// True if every leaf of `small` is in `big` at the same place, with the same value.
fn within(small: &Value, big: &Value) -> bool {
    match (small, big) {
        (Value::Object(a), Value::Object(b)) => a.iter().all(|(k, v)| b.get(k).is_some_and(|w| within(v, w))),
        (Value::Array(a), Value::Array(b)) => a.iter().all(|x| b.iter().any(|y| within(x, y))),
        (a, b) => a == b,
    }
}

fn contains_key(v: &Value, pred: &dyn Fn(&str) -> bool) -> bool {
    match v {
        Value::Object(m) => m.iter().any(|(k, x)| pred(k) || contains_key(x, pred)),
        Value::Array(a) => a.iter().any(|x| contains_key(x, pred)),
        _ => false,
    }
}

fn clearance() -> impl Strategy<Value = Level> {
    prop_oneof![Just(Level::Public), Just(Level::Internal), Just(Level::Private)]
}

proptest! {
    #![proptest_config(config(1024))]

    #[test]
    fn no_view_shows_more_than_its_clearance(type_index in 0usize..64, seed in 1u64.., clearance in clearance(), unknown_type in prop::bool::weighted(0.05)) {
        let t = table().as_object().unwrap();
        let types: Vec<&String> = t.keys().collect();
        let kind = if unknown_type { "heart.unknown".to_string() } else { types[type_index % types.len()].clone() };
        let mut g = Gen(seed);
        let node = t.get(&kind);
        let data = shaped(&mut g, node.unwrap_or(&json!({"props": {}})), 6);
        // Owner classifications (Card valve.classifications), raising a level.
        let mut extra: Vec<(String, Level)> = Vec::new();
        let mut rows = Vec::new();
        if let Some(m) = data.as_object() {
            for k in m.keys() {
                if g.chance(0.15) {
                    let l = *g.pick(&[Level::Internal, Level::Private, Level::NeverShare]);
                    extra.push((format!("/{k}"), l));
                    rows.push(json!({"path": format!("{}:/{k}", kind.trim_start_matches("heart.")), "level": l.as_str()}));
                }
            }
        }
        let card = json!({"valve": {"classifications": rows}});
        let msg = json!({"specversion": "1.0", "id": "x", "source": "/heart/org.example.demo", "type": kind,
            "heartprivacy": "private", "data": data});
        let view = view_message(table(), &card, &msg, clearance);
        let shown = &view["data"];

        // A type's root starts at the table's `level` (Part 5; the 1.1 Valve
        // vectors: `heart.agent` is `internal` whole), else `public`.
        let root = match node {
            Some(n) => n.get("level").and_then(Value::as_str).and_then(Level::parse).unwrap_or(Level::Public),
            None => Level::Private,
        };
        let mut want = expected(&data, node, root, clearance, &extra, "").unwrap_or(json!({}));
        // A Card lists only the capabilities the caller may see (their own
        // `privacy`, private when missing or not a level).
        if kind == "heart.card" {
            if let Some(items) = want.get_mut("capabilities").and_then(Value::as_array_mut) {
                items.retain(|c| c["privacy"].as_str().and_then(Level::parse).unwrap_or(Level::Private) <= clearance);
            }
        }
        prop_assert_eq!(shown, &want, "{} at {:?}", kind, clearance);
        prop_assert!(within(shown, &data), "the view holds something that was not in the message");
        if clearance < Level::Private {
            prop_assert!(!contains_key(shown, &|k| k.starts_with("unclassified")), "an unclassified field reached {:?}", clearance);
        }
        prop_assert_eq!(view["heartredacted"] == json!(true), shown != &data, "heartredacted is not honest");
        let hp = Level::parse(view["heartprivacy"].as_str().unwrap()).unwrap();
        // A message hidden whole by its root names its root's level, as the
        // 1.1 vectors do (`agent@public` says `internal`, with empty data).
        if root > clearance && node.is_some() {
            prop_assert_eq!(hp, root);
            prop_assert_eq!(shown, &json!({}));
        } else {
            prop_assert!(hp <= clearance, "heartprivacy {:?} above the clearance {:?}", hp, clearance);
        }
        prop_assert!(rank(hp) < rank(Level::NeverShare));
        // Everything else in the envelope is kept as it was.
        for k in ["specversion", "id", "source", "type"] {
            prop_assert_eq!(&view[k], &msg[k]);
        }
    }

    /// The same at the highest clearance: nothing `never-share` ever leaves.
    #[test]
    fn never_share_never_appears(type_index in 0usize..64, seed in 1u64..) {
        let t = table().as_object().unwrap();
        let types: Vec<&String> = t.keys().collect();
        let kind = types[type_index % types.len()].clone();
        let mut g = Gen(seed);
        let mut data = shaped(&mut g, &t[&kind], 6);
        if let Some(m) = data.as_object_mut() {
            m.insert("privacy".into(), json!("never-share"));
        }
        let first = data.as_object().and_then(|m| m.keys().find(|k| *k != "privacy").cloned());
        let rows: Vec<Value> = first.iter().map(|k| json!({"path": format!("{}:/{k}", kind.trim_start_matches("heart.")), "level": "never-share"})).collect();
        let msg = json!({"type": kind, "data": data});
        let view = view_message(table(), &json!({"valve": {"classifications": rows}}), &msg, Level::Private);
        if let Some(k) = first {
            prop_assert!(view["data"].get(&k).is_none(), "a field classified never-share was shown");
        }
        // A dynamic field whose sibling says never-share is never shown.
        if let Some(props) = t[&kind]["props"].as_object() {
            for (k, c) in props {
                if c["level"] == "dynamic" {
                    prop_assert!(view["data"].get(k).is_none(), "dynamic {} shown with privacy never-share", k);
                }
            }
        }
    }
}

#[test]
fn every_type_has_a_useful_public_view() {
    // Part of API Standard 4.3 rule 4: a message type's public view is still a message.
    for (kind, node) in table().as_object().unwrap() {
        let msg = json!({"type": kind, "data": shaped(&mut Gen(7), node, 6)});
        let v = view_message(table(), &json!({}), &msg, Level::Public);
        assert!(v["data"].is_object(), "{kind}");
    }
}

/// Found by `no_view_shows_more_than_its_clearance`: a Card view gained
/// `"capabilities": null` (not in the message, and not schema-valid) when the
/// Card had no capabilities field.
#[test]
fn regression_a_card_view_adds_nothing() {
    let msg = json!({"type": "heart.card", "data": {"system": {"id": "org.example.demo"}}});
    let v = view_message(table(), &json!({}), &msg, Level::Public);
    assert!(v["data"].get("capabilities").is_none(), "{v}");
}

/// Found by `no_view_shows_more_than_its_clearance`: when the owner classified
/// a property's `privacy` field higher, its `dynamic` value fell back to
/// private, because the Valve removed the sibling before reading it.
#[test]
fn regression_a_dynamic_level_comes_from_its_sibling_even_when_that_is_hidden() {
    let msg = json!({"type": "heart.property", "data": {"name": "t", "privacy": "public", "value": 21}});
    let card = json!({"valve": {"classifications": [{"path": "property:/privacy", "level": "internal"}]}});
    let v = view_message(table(), &card, &msg, Level::Public);
    assert_eq!(v["data"], json!({"name": "t", "value": 21}));
}
