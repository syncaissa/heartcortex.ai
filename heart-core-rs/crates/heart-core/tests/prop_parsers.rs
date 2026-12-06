//! Property tests ("fuzzing" with proptest) of the strict parsers the kill
//! switch relies on (API Standard 7.4 rule 17): strict JSON (integers only,
//! no key twice, no lone surrogate), RFC 3339 time (years 1970 to 9999),
//! canonical base64url, the scope grammar, the UUID form, and the typed
//! signature prefix. For each: it never panics on any input, it refuses
//! every non-canonical form, and canonical input round-trips.
//!
//! Cases: `HEART_PROP_CASES` or `PROPTEST_CASES` (default 256 each).
mod common;

use common::cc::{b64, key, public, sign_as};
use heart_core::switch::{is_uuid, scope_valid, strict_json, typed_bytes, unb64, verify_typed, TYPES};
use heart_core::time::{parse_rfc3339, parse_rfc3339_ns, rfc3339};
use proptest::prelude::*;
use serde_json::{json, Map, Value};

const LIMIT: i64 = 1 << 53;
/// The kinds whose objects carry their own `type`, which must match.
const HAS_TYPE: [&str; 7] = ["lease", "cut", "lift", "restore", "answer", "head", "rotation"];
/// 9999-12-31T23:59:59Z in ms.
const LAST_MS: u64 = 253_402_300_799_999;

// ---------------------------------------------------------------- generators

/// Any JSON value a signed object may hold: integers below 2^53 in size,
/// any Unicode text, nesting.
fn json_value() -> impl Strategy<Value = Value> {
    let leaf = prop_oneof![
        Just(Value::Null),
        any::<bool>().prop_map(Value::Bool),
        (-(LIMIT - 1)..LIMIT).prop_map(|n| json!(n)),
        "\\PC{0,12}".prop_map(Value::String),
    ];
    leaf.prop_recursive(4, 48, 6, |inner| {
        prop_oneof![
            prop::collection::vec(inner.clone(), 0..6).prop_map(Value::Array),
            prop::collection::btree_map("\\PC{0,8}", inner, 0..6)
                .prop_map(|m| Value::Object(m.into_iter().collect::<Map<String, Value>>())),
        ]
    })
}

/// A number token strict JSON must refuse: a fraction, an exponent, `-0`,
/// or an integer of 2^53 or more in size.
fn bad_number() -> impl Strategy<Value = String> {
    prop_oneof![
        (any::<i32>(), 0u32..1000).prop_map(|(i, f)| format!("{i}.{f}")),
        (any::<i32>(), -20i32..20).prop_map(|(i, e)| format!("{i}e{e}")),
        (any::<i32>(), 0i32..20).prop_map(|(i, e)| format!("{i}E+{e}")),
        Just("-0".to_string()),
        Just("-0.0".to_string()),
        (LIMIT..i64::MAX).prop_map(|n| n.to_string()),
        (LIMIT..i64::MAX).prop_map(|n| format!("-{n}")),
        Just("18446744073709551616".to_string()),
    ]
}

/// A JSON text with `hole` placed at a value position somewhere inside `v`.
fn with_hole(v: &Value, hole: &str, path: &[usize]) -> String {
    match (v, path.split_first()) {
        (Value::Array(a), Some((i, rest))) if !a.is_empty() => {
            let at = i % a.len();
            let parts: Vec<String> = a
                .iter()
                .enumerate()
                .map(|(k, x)| if k == at { with_hole(x, hole, rest) } else { x.to_string() })
                .collect();
            format!("[{}]", parts.join(","))
        }
        (Value::Object(m), Some((i, rest))) if !m.is_empty() => {
            let at = i % m.len();
            let parts: Vec<String> = m
                .iter()
                .enumerate()
                .map(|(k, (key, x))| {
                    format!("{}:{}", json!(key), if k == at { with_hole(x, hole, rest) } else { x.to_string() })
                })
                .collect();
            format!("{{{}}}", parts.join(","))
        }
        _ => format!("[{},{hole}]", v),
    }
}

fn b64_chars() -> impl Strategy<Value = char> {
    prop::sample::select("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_".chars().collect::<Vec<_>>())
}

fn hex_lower(n: usize) -> impl Strategy<Value = String> {
    prop::collection::vec(prop::sample::select("0123456789abcdef".chars().collect::<Vec<_>>()), n)
        .prop_map(|v| v.into_iter().collect())
}

fn uuid() -> impl Strategy<Value = String> {
    (hex_lower(8), hex_lower(4), hex_lower(4), hex_lower(4), hex_lower(12))
        .prop_map(|(a, b, c, d, e)| format!("{a}-{b}-{c}-{d}-{e}"))
}

fn name(chars: &'static str, max: usize) -> impl Strategy<Value = String> {
    let pool: Vec<char> =
        ("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789".to_string() + chars).chars().collect();
    prop::collection::vec(prop::sample::select(pool), 1..=max).prop_map(|v| v.into_iter().collect())
}

/// Every form of the scope grammar (API Standard 7.4 rule 9.2).
fn scope() -> impl Strategy<Value = String> {
    prop_oneof![
        Just("all".to_string()),
        name("._:-", 128).prop_map(|n| format!("device:{n}")),
        name("._@-", 128).prop_map(|n| format!("owner:{n}")),
        name("._-", 64).prop_map(|n| format!("fleet:{n}")),
        name("._-", 64).prop_map(|n| format!("maker:{n}")),
        ("[a-z][a-z0-9-]{1,40}").prop_map(|n| format!("profile:{n}")),
        prop::sample::select(vec!["explain", "serve", "propose", "plan", "chat"]).prop_map(|u| format!("use:{u}")),
        name("._/-", 128).prop_map(|n| format!("model:{n}")),
        (name("._/-", 128), name("._-", 64)).prop_map(|(i, v)| format!("model:{i}@{v}")),
    ]
}

// ---------------------------------------------------------------- strict JSON

proptest! {
    #![proptest_config(common::config(256))]

    /// Strict JSON never panics, whatever the text.
    #[test]
    fn strict_json_never_panics(text in "\\PC{0,64}", bytes in prop::collection::vec(any::<u8>(), 0..64)) {
        let _ = strict_json(&text, false);
        let _ = strict_json(&text, true);
        let lossy = String::from_utf8_lossy(&bytes);
        let _ = strict_json(&lossy, false);
        let _ = strict_json(&lossy, true);
    }

    /// Canonical input (integers below 2^53, any text, any nesting)
    /// round-trips, in both serde's and RFC 8785's spelling.
    #[test]
    fn strict_json_round_trips_canonical_input(v in json_value()) {
        prop_assert_eq!(strict_json(&v.to_string(), false), Some(v.clone()));
        prop_assert_eq!(strict_json(&heart_core::jcs::to_string(&v), false), Some(v));
    }

    /// A fraction, an exponent, `-0` or a big integer anywhere is refused.
    #[test]
    fn strict_json_refuses_every_non_integer(v in json_value(), bad in bad_number(), path in prop::collection::vec(any::<usize>(), 0..5)) {
        let text = with_hole(&v, &bad, &path);
        prop_assert_eq!(strict_json(&text, false), None, "{}", text);
    }

    /// The same key twice in any object, at any depth, is refused.
    #[test]
    fn strict_json_refuses_a_key_twice(v in json_value(), k in "\\PC{0,6}", a in json_value(), b in json_value(), path in prop::collection::vec(any::<usize>(), 0..5)) {
        let dup = format!("{{{k}:{a},{k}:{b}}}", k = json!(k));
        let text = with_hole(&v, &dup, &path);
        prop_assert_eq!(strict_json(&text, false), None, "{}", text);
        prop_assert_eq!(strict_json(&text, true), None, "{}", text);
    }

    /// A lone surrogate escape (high without its low, or a low alone) is
    /// refused; a proper pair is accepted.
    #[test]
    fn strict_json_refuses_a_lone_surrogate(high in 0xD800u32..0xDC00, low in 0xDC00u32..0xE000, before in "[a-z]{0,4}", after in "[a-z]{0,4}") {
        for lone in [format!("\\u{high:04x}"), format!("\\u{low:04X}"), format!("\\u{low:04x}\\u{high:04x}"), format!("\\u{high:04x}\\u{high:04x}")] {
            let text = format!("{{\"s\":\"{before}{lone}{after}\"}}");
            prop_assert_eq!(strict_json(&text, false), None, "{}", text);
            let key = format!("{{\"{before}{lone}\":1}}");
            prop_assert_eq!(strict_json(&key, false), None, "{}", key);
        }
        let pair = format!("{{\"s\":\"{before}\\u{high:04x}\\u{low:04x}{after}\"}}");
        let parsed = strict_json(&pair, false);
        prop_assert!(parsed.is_some(), "{}", pair);
        let c = char::from_u32(0x10000 + ((high - 0xD800) << 10) + (low - 0xDC00)).unwrap();
        prop_assert_eq!(parsed.unwrap()["s"].as_str().map(|s| s.contains(c)), Some(true));
    }
}

// ---------------------------------------------------------------- RFC 3339 time

proptest! {
    #![proptest_config(common::config(256))]

    /// The time parser never panics, whatever the text.
    #[test]
    fn time_never_panics(text in "\\PC{0,40}", ascii in "[0-9TZ:.+ -]{0,32}") {
        let _ = parse_rfc3339_ns(&text);
        let _ = parse_rfc3339(&text);
        let _ = parse_rfc3339_ns(&ascii);
    }

    /// Every instant from 1970 to 9999 round-trips, with 0 to 9 fraction digits.
    #[test]
    fn time_round_trips_canonical_input(ms in 0u64..=LAST_MS, digits in 1usize..=9, frac in 0u64..1_000_000_000) {
        let whole = rfc3339(ms);
        prop_assert_eq!(parse_rfc3339(&whole), Some(ms / 1000 * 1000));
        let f = format!("{:09}", frac);
        let text = format!("{}.{}Z", &whole[..19], &f[..digits]);
        let want = i128::from(ms / 1000) * 1_000_000_000 + i128::from(f[..digits].parse::<u64>().unwrap() * 10u64.pow(9 - digits as u32));
        prop_assert_eq!(parse_rfc3339_ns(&text), Some(want), "{}", text);
    }

    /// Every time before 1970-01-01T00:00:00Z is refused, years 0000 to 1969.
    #[test]
    fn time_refuses_before_1970(y in 0u32..1970, m in 1u32..=12, d in 1u32..=28, h in 0u32..24, mi in 0u32..60, s in 0u32..60, frac in prop::option::of("[0-9]{1,9}")) {
        let text = format!("{y:04}-{m:02}-{d:02}T{h:02}:{mi:02}:{s:02}{}Z", frac.map(|f| format!(".{f}")).unwrap_or_default());
        prop_assert_eq!(parse_rfc3339_ns(&text), None, "{}", text);
        prop_assert_eq!(parse_rfc3339(&text), None, "{}", text);
    }

    /// Every non-canonical spelling of a valid time is refused.
    #[test]
    fn time_refuses_every_non_canonical_form(ms in 0u64..=LAST_MS, which in 0usize..16, pos in 0usize..19) {
        let good = rfc3339(ms);
        let bad = match which {
            0 => good.replace('T', "t"),
            1 => good.replace('Z', "z"),
            2 => good.replace('T', " "),
            3 => good.replace('Z', "+00:00"),
            4 => good.replace('Z', ""),
            5 => good.replace('Z', ".Z"),
            6 => good.replace('Z', ".0123456789Z"),
            7 => format!("+{good}"),
            8 => format!(" {good}"),
            9 => format!("{good} "),
            10 => format!("{}60Z", &good[..17]),
            11 => format!("{}13{}", &good[..5], &good[7..]),
            12 => format!("{}32{}", &good[..8], &good[10..]),
            13 => format!("{}24{}", &good[..11], &good[13..]),
            // A digit replaced by a non-ASCII digit (full width, Arabic-Indic).
            14 => {
                let at = [0, 1, 2, 3, 5, 6, 8, 9, 11, 12, 14, 15, 17, 18][pos % 14];
                format!("{}\u{FF11}{}", &good[..at], &good[at + 1..])
            }
            _ => format!("{}0{}", &good[..4], &good[4..]),
        };
        prop_assert_eq!(parse_rfc3339_ns(&bad), None, "{}", bad);
    }
}

// ---------------------------------------------------------------- base64url

proptest! {
    #![proptest_config(common::config(256))]

    /// The decoder never panics, whatever the text.
    #[test]
    fn base64url_never_panics(text in "\\PC{0,64}", chars in prop::collection::vec(b64_chars(), 0..90)) {
        let _ = unb64(&text);
        let _ = unb64(&chars.into_iter().collect::<String>());
    }

    /// Canonical, unpadded base64url round-trips, for every length.
    #[test]
    fn base64url_round_trips_canonical_input(bytes in prop::collection::vec(any::<u8>(), 0..96)) {
        prop_assert_eq!(unb64(&b64(&bytes)), Some(bytes));
    }

    /// Padding, the standard alphabet, whitespace, a length of 4n+1 and any
    /// non-zero bit after the last whole byte are refused.
    #[test]
    fn base64url_refuses_every_non_canonical_form(bytes in prop::collection::vec(any::<u8>(), 1..96), which in 0usize..6, pos in any::<usize>(), extra in b64_chars()) {
        let good = b64(&bytes);
        let bad = match which {
            0 => format!("{good}{}", "=".repeat((4 - good.len() % 4) % 4 + 4 * usize::from(good.len() % 4 == 0))),
            1 => {
                let at = pos % good.len();
                format!("{}{}{}", &good[..at], if pos % 2 == 0 { '+' } else { '/' }, &good[at + 1..])
            }
            2 => {
                let at = pos % (good.len() + 1);
                format!("{}{}{}", &good[..at], [' ', '\n', '\t', '\r'][pos % 4], &good[at..])
            }
            3 => {
                // Make the length 4n+1.
                let mut s = good.clone();
                while s.len() % 4 != 1 {
                    s.push(extra);
                }
                s
            }
            4 => {
                // A non-zero bit after the last whole byte, where there are such bits.
                if bytes.len() % 3 == 0 {
                    return Ok(());
                }
                const ABC: &str = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
                let last = good.as_bytes()[good.len() - 1] as char;
                let v = ABC.find(last).unwrap();
                let unused = if bytes.len() % 3 == 1 { 0b1111 } else { 0b11 };
                let flip = 1 + pos % unused;
                let c = ABC.as_bytes()[(v & !unused) | flip] as char;
                format!("{}{c}", &good[..good.len() - 1])
            }
            _ => {
                // A character outside the alphabet.
                let at = pos % good.len();
                let odd = ['.', '~', '%', '\u{e9}', '\u{0}', '*'][pos % 6];
                format!("{}{odd}{}", &good[..at], &good[at + 1..])
            }
        };
        prop_assert_eq!(unb64(&bad), None, "{:?}", bad);
    }
}

// ---------------------------------------------------------------- scopes and UUIDs

proptest! {
    #![proptest_config(common::config(256))]

    /// The scope grammar never panics.
    #[test]
    fn scope_never_panics(text in "\\PC{0,200}") {
        let _ = scope_valid(&text);
    }

    /// Every form of the grammar is accepted.
    #[test]
    fn scope_accepts_every_canonical_form(s in scope()) {
        prop_assert!(scope_valid(&s), "{}", s);
    }

    /// An unknown kind, an empty or overlong name, a character outside the
    /// kind's set, or anything around a valid scope is refused.
    #[test]
    fn scope_refuses_every_non_canonical_form(s in scope(), which in 0usize..7, odd in prop::sample::select(vec![' ', '\t', '\n', '*', '#', '?', '\u{e9}', '\u{0}', ',', ';'])) {
        if s == "all" && which < 4 {
            return Ok(());
        }
        let (kind, name) = s.split_once(':').unwrap_or(("all", ""));
        let bad = match which {
            0 => format!("{kind}:"),
            1 => format!("{kind}:{name}{odd}"),
            2 => format!("{kind}:{odd}{name}"),
            3 => format!("{kind}:{}", "a".repeat(201)),
            4 => format!("{}:{name}", kind.to_uppercase()),
            5 => format!(" {s}"),
            _ => format!("{s}{odd}"),
        };
        prop_assert!(!scope_valid(&bad), "{:?}", bad);
    }

    /// The UUID form: lower-case hex, 8-4-4-4-12; any other spelling is refused.
    #[test]
    fn uuid_form(u in uuid(), pos in 0usize..36, text in "\\PC{0,40}") {
        let _ = is_uuid(&text);
        prop_assert!(is_uuid(&u));
        let b = u.as_bytes();
        let upper = u.to_uppercase();
        if upper != u {
            prop_assert!(!is_uuid(&upper), "{}", upper);
        }
        let mut changed = b.to_vec();
        changed[pos] = if matches!(pos, 8 | 13 | 18 | 23) { b'0' } else { b'g' };
        prop_assert!(!is_uuid(&String::from_utf8(changed).unwrap()));
        let braced = format!("{{{u}}}");
        let short = &u[..35];
        let no_dashes = u.replace('-', "");
        let longer = format!("{u}0");
        prop_assert!(!is_uuid(&braced) && !is_uuid(short) && !is_uuid(&no_dashes) && !is_uuid(&longer));
    }
}

// ---------------------------------------------------------------- the typed signature prefix

proptest! {
    #![proptest_config(common::config(256))]

    /// The signed bytes are exactly `HEART-v1/<type>`, a zero byte and the
    /// RFC 8785 JSON, for every known type; an unknown type, a mismatched
    /// own `type`, or a number that is not an integer below 2^53 gives none.
    #[test]
    fn typed_prefix(kind in prop::sample::select(TYPES.to_vec()), other in "[a-z-]{0,16}", body in json_value(), big in LIMIT..i64::MAX) {
        let mut obj = match body {
            Value::Object(m) => Value::Object(m),
            v => json!({"v": v}),
        };
        obj["type"] = json!(kind);
        let bytes = typed_bytes(kind, &obj).expect("a known type, its own type matching");
        let mut want = format!("HEART-v1/{kind}").into_bytes();
        want.push(0);
        want.extend_from_slice(heart_core::jcs::to_string(&obj).as_bytes());
        prop_assert_eq!(bytes, want);
        if !TYPES.contains(&other.as_str()) {
            prop_assert_eq!(typed_bytes(&other, &obj), None, "unknown type {}", other);
        }
        if HAS_TYPE.contains(&kind) {
            let mut wrong = obj.clone();
            wrong["type"] = json!(if kind == "lease" { "cut" } else { "lease" });
            prop_assert_eq!(typed_bytes(kind, &wrong), None, "own type must match");
            let mut untyped = obj.clone();
            untyped.as_object_mut().unwrap().remove("type");
            prop_assert_eq!(typed_bytes(kind, &untyped), None, "own type must be there");
        }
        let mut large = obj.clone();
        large["n"] = json!(big);
        prop_assert_eq!(typed_bytes(kind, &large), None, "integers below 2^53 only");
    }

    /// A signature made for one type never verifies as another, nor
    /// untyped, nor by another key.
    #[test]
    fn a_signature_for_one_type_never_verifies_as_another(a in prop::sample::select(TYPES.to_vec()), b in prop::sample::select(TYPES.to_vec()), seed in 1u8..200, body in json_value()) {
        let k = key(seed);
        let mut obj = match body {
            Value::Object(m) => Value::Object(m),
            v => json!({"v": v}),
        };
        obj["type"] = json!(a);
        let sig = sign_as(&k, a, &obj);
        prop_assert!(verify_typed(&public(&k), a, &obj, &sig));
        let mut as_b = obj.clone();
        as_b["type"] = json!(b);
        if a != b {
            prop_assert!(!verify_typed(&public(&k), b, &obj, &sig));
            prop_assert!(!verify_typed(&public(&k), b, &as_b, &sig));
        }
        prop_assert!(!verify_typed(&public(&key(seed.wrapping_add(1).max(1))), a, &obj, &sig));
        use ed25519_dalek::Signer;
        let untyped = b64(&k.sign(heart_core::jcs::to_string(&obj).as_bytes()).to_bytes());
        prop_assert!(!verify_typed(&public(&k), a, &obj, &untyped), "an untyped signature is refused");
    }
}

// ---------------------------------------------------------------- passkey keys and signatures

proptest! {
    #![proptest_config(common::config(256))]

    /// A passkey's key kind and its verification never panic, whatever the
    /// `alg`, key and signature bytes (API Standard 7.4 rule 13); a kind is
    /// named only for the two raw forms, and random bytes never verify.
    #[test]
    fn passkey_keys_and_signatures_never_panic(alg in prop::option::of(-300i64..300), key in prop::collection::vec(any::<u8>(), 0..80),
                                                sig in prop::collection::vec(any::<u8>(), 0..80), msg in prop::collection::vec(any::<u8>(), 0..64)) {
        use heart_core::switch::{passkey_key, verify_passkey, PasskeyKey};
        let kind = passkey_key(alg, &key);
        match kind {
            Some(PasskeyKey::Ed25519) => prop_assert!(key.len() == 32 && matches!(alg, None | Some(-8))),
            Some(PasskeyKey::P256) => prop_assert!(key.len() == 65 && key[0] == 4 && alg == Some(-7)),
            None => {}
        }
        for k in [PasskeyKey::Ed25519, PasskeyKey::P256] {
            prop_assert!(verify_passkey(k, &key, &msg, &sig).is_err());
        }
    }
}
