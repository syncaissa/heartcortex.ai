//! Helpers shared by the property tests (`tests/prop_*.rs`).
//!
//! Case counts: `HEART_PROP_CASES` (or `PROPTEST_CASES`) sets how many cases
//! each property runs. The default keeps `cargo test` quick; see TESTING.md.
#![allow(dead_code)]

pub mod cc;

use heart_core::{Caller, Kind, Level};
use proptest::test_runner::Config as PConfig;
use serde_json::Value;
use sha2::{Digest, Sha256};

/// Cases per property: `HEART_PROP_CASES`, else `PROPTEST_CASES`, else `default`.
pub fn cases(default: u32) -> u32 {
    for key in ["HEART_PROP_CASES", "PROPTEST_CASES"] {
        if let Some(n) = std::env::var(key).ok().and_then(|v| v.parse().ok()) {
            return n;
        }
    }
    default
}

/// A proptest configuration with `cases(default)` cases. Counterexamples
/// found so far are kept as explicit `regression_*` tests, not in files.
pub fn config(default: u32) -> PConfig {
    PConfig { cases: cases(default), failure_persistence: None, max_shrink_iters: 4096, ..PConfig::default() }
}

pub const T0: u64 = 1_794_000_000_000;
pub const SYSTEM: &str = "org.example.demo";

pub fn caller(name: Option<&str>, kind: Kind, clearance: Level, scopes: &[&str]) -> Caller {
    Caller {
        principal: name.map(ToString::to_string),
        kind,
        clearance,
        scopes: scopes.iter().map(ToString::to_string).collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

pub const ALL_SCOPES: [&str; 8] = [
    "heart.read",
    "heart.ask",
    "heart.invoke",
    "heart.approve",
    "heart.tend",
    "heart.configure",
    "heart.admin",
    "heart.propose",
];

/// The owner's operator: a person with every scope.
pub fn operator() -> Caller {
    caller(Some("op"), Kind::Human, Level::Private, &ALL_SCOPES)
}

pub fn sha256_hex(bytes: &[u8]) -> String {
    Sha256::digest(bytes).iter().map(|b| format!("{b:02x}")).collect()
}

/// RFC 8785 (JCS) canonical JSON, written independently of the crate.
///
/// Numbers are IEEE doubles printed as ECMAScript `Number.prototype.toString`
/// does; object keys are sorted by UTF-16 code units; strings escape only
/// `"`, `\` and control characters.
pub fn jcs(v: &Value) -> String {
    let mut out = String::new();
    write_jcs(v, &mut out);
    out
}

fn write_jcs(v: &Value, out: &mut String) {
    match v {
        Value::Null => out.push_str("null"),
        Value::Bool(b) => out.push_str(if *b { "true" } else { "false" }),
        Value::Number(n) => out.push_str(&es_number(n.as_f64().unwrap_or(f64::NAN))),
        Value::String(s) => write_str(s, out),
        Value::Array(a) => {
            out.push('[');
            for (i, x) in a.iter().enumerate() {
                if i > 0 {
                    out.push(',');
                }
                write_jcs(x, out);
            }
            out.push(']');
        }
        Value::Object(m) => {
            let mut keys: Vec<&String> = m.keys().collect();
            keys.sort_by(|a, b| a.encode_utf16().cmp(b.encode_utf16()));
            out.push('{');
            for (i, k) in keys.iter().enumerate() {
                if i > 0 {
                    out.push(',');
                }
                write_str(k, out);
                out.push(':');
                write_jcs(&m[k.as_str()], out);
            }
            out.push('}');
        }
    }
}

fn write_str(s: &str, out: &mut String) {
    out.push('"');
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\u{8}' => out.push_str("\\b"),
            '\u{c}' => out.push_str("\\f"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => out.push_str(&format!("\\u{:04x}", c as u32)),
            c => out.push(c),
        }
    }
    out.push('"');
}

/// ECMAScript Number::toString for a finite double.
pub fn es_number(x: f64) -> String {
    assert!(x.is_finite(), "JSON has no NaN or infinity");
    if x == 0.0 {
        return "0".to_string();
    }
    let sign = if x < 0.0 { "-" } else { "" };
    // Rust's {:e} gives the shortest digits that round-trip, as ECMAScript requires.
    let sci = format!("{:e}", x.abs());
    let (mantissa, exp) = sci.split_once('e').unwrap();
    let digits: String = mantissa.chars().filter(|c| *c != '.').collect();
    let k = digits.len() as i32;
    let n = exp.parse::<i32>().unwrap() + 1;
    let body = if k <= n && n <= 21 {
        format!("{digits}{}", "0".repeat((n - k) as usize))
    } else if 0 < n && n <= 21 {
        format!("{}.{}", &digits[..n as usize], &digits[n as usize..])
    } else if -6 < n && n <= 0 {
        format!("0.{}{digits}", "0".repeat((-n) as usize))
    } else {
        let e = n - 1;
        let e = if e >= 0 { format!("+{e}") } else { format!("{e}") };
        if k == 1 {
            format!("{digits}e{e}")
        } else {
            format!("{}.{}e{e}", &digits[..1], &digits[1..])
        }
    };
    format!("{sign}{body}")
}

/// The Action digest the specification defines (Part 6, Section 3.2):
/// SHA-256 over the JCS of `{system, id, operation, arguments, physical}`,
/// plus `plan` and `restore` for the first Action of a Trial.
pub fn spec_digest(action: &Value, plan: Option<(&Value, &Value)>) -> String {
    let mut canon = serde_json::json!({"system": SYSTEM, "id": action["id"], "operation": action["capability"],
        "arguments": action["arguments"], "physical": action["physical"] == serde_json::json!(true)});
    if let Some((p, r)) = plan {
        canon["plan"] = p.clone();
        canon["restore"] = r.clone();
    }
    sha256_hex(jcs(&canon).as_bytes())
}

#[test]
fn jcs_matches_rfc_8785_examples() {
    use serde_json::json;
    // RFC 8785, Appendix B and Section 3.2.2.3.
    for (x, want) in [
        (0.0, "0"),
        (-0.0, "0"),
        (1.0, "1"),
        (2.0, "2"),
        (-1.5, "-1.5"),
        (1e21, "1e+21"),
        (1e20, "100000000000000000000"),
        (1e-7, "1e-7"),
        (0.000001, "0.000001"),
        (333333333.3333333, "333333333.3333333"),
        (5e-324, "5e-324"),
        (1.7976931348623157e308, "1.7976931348623157e+308"),
        (9007199254740992.0, "9007199254740992"),
        (295147905179352830000.0, "295147905179352830000"),
        (4.5, "4.5"),
        (0.002, "0.002"),
        (1e23, "1e+23"),
    ] {
        assert_eq!(es_number(x), want, "{x}");
    }
    let v = json!({"b": [1.0, "\u{20ac}", true, null], "a": {"\u{e000}": 1, "\u{1f600}": 2}, "\r": "\u{1}"});
    assert_eq!(
        jcs(&v),
        "{\"\\r\":\"\\u0001\",\"a\":{\"\u{1f600}\":2,\"\u{e000}\":1},\"b\":[1,\"\u{20ac}\",true,null]}"
    );
}
