//! Redaction Validity (Part 5, next to HC 5.4.3(4); owner decision 9 Dec
//! 2026; SPEC-ISSUES-2 B-1): no owner classification may raise a field its
//! parent's schema requires above the parent's level, so every filtered view
//! stays schema-valid. Part 9 row: P5-REDACTION-VALID.
use heart_core::privacy::{classification_check, REQUIRED_FIELDS};
use heart_core::{Caller, Config, Core, Kind, Level, Request, Step};
use serde_json::{json, Map, Value};
use std::collections::BTreeSet;
use std::path::{Path, PathBuf};

fn schemas() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../../spec/1.0/schemas")
}

fn load(file: &str) -> Value {
    serde_json::from_str(&std::fs::read_to_string(schemas().join(file)).unwrap()).unwrap()
}

/// Follows a `$ref` (`#/$defs/x`, `common.schema.json#/$defs/x` or `x.schema.json`).
fn deref(r: &str, file: &str) -> (Value, String) {
    let (f, frag) = r.split_once('#').unwrap_or((r, ""));
    let f = if f.is_empty() { file.to_string() } else { f.to_string() };
    let doc = load(&f);
    let target = if frag.is_empty() { doc } else { doc.pointer(frag).cloned().unwrap_or(Value::Null) };
    (target, f)
}

/// Every required field, at every depth reachable through `properties`,
/// `items`, `$ref` and `allOf`; alternatives (`oneOf`, `anyOf`, `if`) are not
/// always required, so they add none.
fn walk(schema: &Value, file: &str, at: &str, out: &mut BTreeSet<String>, depth: usize) {
    if depth > 12 {
        return;
    }
    if let Some(r) = schema["$ref"].as_str() {
        let (s, f) = deref(r, file);
        walk(&s, &f, at, out, depth + 1);
    }
    for part in schema["allOf"].as_array().into_iter().flatten() {
        walk(part, file, at, out, depth + 1);
    }
    for name in schema["required"].as_array().into_iter().flatten().filter_map(Value::as_str) {
        out.insert(format!("{at}/{name}"));
    }
    if let Some(props) = schema["properties"].as_object() {
        for (name, sub) in props {
            walk(sub, file, &format!("{at}/{name}"), out, depth + 1);
        }
    }
    if schema["items"].is_object() {
        walk(&schema["items"], file, &format!("{at}/*"), out, depth + 1);
    }
}

fn generated() -> Value {
    let table: Value = serde_json::from_str(heart_core::PRIVACY_TABLE).unwrap();
    let mut map = Map::new();
    for kind in table.as_object().unwrap().keys() {
        let short = kind.trim_start_matches("heart.");
        let file = format!("{short}.schema.json");
        if !schemas().join(&file).exists() {
            continue;
        }
        let mut out = BTreeSet::new();
        walk(&load(&file), &file, "", &mut out, 0);
        map.insert(short.to_string(), json!(out.into_iter().collect::<Vec<_>>()));
    }
    Value::Object(map)
}

/// The embedded map is what the synced 1.1 schemas give. `HEART_REGEN=1`
/// writes it.
#[test]
fn p5_redaction_valid_required_map_matches_the_schemas() {
    let want = generated();
    let path = Path::new(env!("CARGO_MANIFEST_DIR")).join("src/required-fields.json");
    if std::env::var("HEART_REGEN").is_ok() {
        std::fs::write(&path, serde_json::to_string_pretty(&want).unwrap() + "\n").unwrap();
    }
    let have: Value = serde_json::from_str(REQUIRED_FIELDS).unwrap();
    assert_eq!(have, want, "run HEART_REGEN=1 cargo test -p heart-core --test redaction_validity");
    assert!(have["pulse"].as_array().unwrap().contains(&json!("/sequence")));
}

fn table() -> Value {
    serde_json::from_str(heart_core::PRIVACY_TABLE).unwrap()
}

fn required() -> Value {
    serde_json::from_str(REQUIRED_FIELDS).unwrap()
}

/// The rule itself: a required field above its parent's level is refused;
/// at the parent's level, an optional field, or a non-required child of a
/// raised parent, is allowed.
#[test]
fn p5_redaction_valid_required_fields_stay_at_their_parents_level() {
    let (t, r) = (table(), required());
    assert!(classification_check(&t, &r, "pulse:/sequence", Level::Internal).is_err());
    assert!(classification_check(&t, &r, "pulse:/sequence", Level::Public).is_ok());
    assert!(classification_check(&t, &r, "pulse:/reconnaissance/vitals", Level::Private).is_ok(), "optional");
    assert!(classification_check(&t, &r, "pulse:/reconnaissance", Level::Private).is_ok(), "optional parent");
    assert!(classification_check(&t, &r, "pulse:", Level::Private).is_ok(), "a whole message hides whole");
    // Every required field of every type, raised to never-share, is refused,
    // unless its parent is already never-share.
    for (kind, list) in r.as_object().unwrap() {
        for p in list.as_array().unwrap() {
            let path = format!("{kind}:{}", p.as_str().unwrap().replace("/*", "/0"));
            assert!(classification_check(&t, &r, &path, Level::NeverShare).is_err(), "{path}");
        }
    }
}

fn admin() -> Caller {
    Caller {
        principal: Some("owner".to_string()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: ["heart.read", "heart.admin", "heart.approve"].iter().map(ToString::to_string).collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

/// At start-up: a Card whose `valve.classifications` breaks it does not start.
#[test]
fn p5_redaction_valid_a_card_that_breaks_it_does_not_start() {
    let mut cfg = Config::example();
    cfg.card["valve"] = json!({"classifications": [{"path": "pulse:/sequence", "level": "internal"}]});
    let err = Core::new(cfg, [1; 32], 1_794_000_000_000).err().expect("refused at start");
    assert!(err.contains("pulse:/sequence"), "{err}");
    let mut cfg = Config::example();
    cfg.card["valve"] = json!({"classifications": [{"path": "pulse:/reconnaissance/vitals", "level": "private"}]});
    assert!(Core::new(cfg, [1; 32], 1_794_000_000_000).is_ok());
}

/// At run time: a Valve policy that breaks it is `400 invalid-request`,
/// before anyone is asked; one that keeps it is accepted for approval.
#[test]
fn p5_redaction_valid_a_policy_that_breaks_it_is_400() {
    let mut cfg = Config::example();
    let mut m: Vec<Value> = cfg.card["modules"].as_array().cloned().unwrap_or_default();
    m.push(json!("privacy"));
    cfg.card["modules"] = json!(m);
    let mut c = Core::new(cfg, [1; 32], 1_794_000_000_000).unwrap();
    let put = |c: &mut Core, list: Value, key: &str| {
        let req =
            Request::json("PUT", "/heart/v1/valve/policy", &json!({"classifications": list}), admin()).with_key(key);
        match c.api(req, 1_794_000_000_000) {
            Step::Done(r) => r,
            Step::Effect { .. } => panic!("no effect expected"),
        }
    };
    let r = put(&mut c, json!([{"path": "pulse:/sequence", "level": "internal"}]), "redaction-key-1");
    assert_eq!((r.status, r.json()["code"].as_str()), (400, Some("invalid-request")), "{}", r.json());
    assert!(r.json()["detail"].as_str().unwrap().contains("required"), "{}", r.json());
    let r = put(&mut c, json!([{"path": "pulse:/reconnaissance/vitals", "level": "private"}]), "redaction-key-2");
    assert!(r.status < 300, "{}", r.json());
}
