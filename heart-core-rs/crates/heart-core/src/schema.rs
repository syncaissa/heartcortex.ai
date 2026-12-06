//! A small JSON Schema subset for validating arguments.
//!
//! Enough for capability inputs: `type`, `required`, `properties`,
//! `additionalProperties: false`, `enum`, `minimum`, `maximum`, `minLength`,
//! `maxLength` and `pattern`. A keyword outside this subset is refused when a
//! definition loads, so nothing is silently unchecked.
use alloc::{
    format,
    string::{String, ToString},
    vec::Vec,
};
use serde_json::Value;

const KNOWN: &[&str] = &[
    "type",
    "required",
    "properties",
    "additionalProperties",
    "enum",
    "minimum",
    "maximum",
    "minLength",
    "maxLength",
    "pattern",
    "description",
    "title",
    "default",
];

/// Checks that a schema uses only the supported subset.
pub fn supported(schema: &Value) -> Result<(), String> {
    let Value::Object(map) = schema else {
        return Err("schema must be an object".to_string());
    };
    for key in map.keys() {
        if !KNOWN.contains(&key.as_str()) {
            return Err(format!("unsupported schema keyword {key}"));
        }
    }
    if let Some(p) = map.get("pattern").and_then(Value::as_str) {
        Pattern::parse(p)?;
    }
    if let Some(Value::Object(props)) = map.get("properties") {
        for sub in props.values() {
            supported(sub)?;
        }
    }
    Ok(())
}

/// Validates a value, returning the first problem found.
pub fn validate(schema: &Value, value: &Value, path: &str) -> Result<(), String> {
    if let Some(kind) = schema.get("type").and_then(Value::as_str) {
        let ok = match kind {
            "object" => value.is_object(),
            "array" => value.is_array(),
            "string" => value.is_string(),
            "boolean" => value.is_boolean(),
            "number" => value.is_number(),
            "integer" => value.is_i64() || value.is_u64(),
            _ => false,
        };
        if !ok {
            return Err(format!("{path}: expected {kind}"));
        }
    }
    if let Some(Value::Array(options)) = schema.get("enum") {
        if !options.contains(value) {
            return Err(format!("{path}: not an allowed value"));
        }
    }
    if let Some(n) = value.as_f64() {
        if schema.get("minimum").and_then(Value::as_f64).is_some_and(|m| n < m) {
            return Err(format!("{path}: below minimum"));
        }
        if schema.get("maximum").and_then(Value::as_f64).is_some_and(|m| n > m) {
            return Err(format!("{path}: above maximum"));
        }
    }
    if let Some(s) = value.as_str() {
        let length = s.chars().count() as u64;
        if schema.get("minLength").and_then(Value::as_u64).is_some_and(|m| length < m) {
            return Err(format!("{path}: too short"));
        }
        if schema.get("maxLength").and_then(Value::as_u64).is_some_and(|m| length > m) {
            return Err(format!("{path}: too long"));
        }
        if let Some(p) = schema.get("pattern").and_then(Value::as_str) {
            if !Pattern::parse(p)?.matches(s) {
                return Err(format!("{path}: does not match pattern"));
            }
        }
    }
    if let Value::Object(map) = value {
        if let Some(Value::Array(required)) = schema.get("required") {
            for name in required.iter().filter_map(Value::as_str) {
                if !map.contains_key(name) {
                    return Err(format!("{path}/{name}: required"));
                }
            }
        }
        let props = schema.get("properties").and_then(Value::as_object);
        for (key, item) in map {
            match props.and_then(|p| p.get(key)) {
                Some(sub) => validate(sub, item, &format!("{path}/{key}"))?,
                None if schema.get("additionalProperties") == Some(&Value::Bool(false)) => {
                    return Err(format!("{path}/{key}: not allowed"));
                }
                None => {}
            }
        }
    }
    Ok(())
}

/// An anchored pattern: a sequence of character classes with repeat counts.
///
/// Supports `^`, `$`, literals, `[...]` with ranges, `{n}`, `{n,m}`, `+`, `*`
/// and `?`. Matching is greedy and linear, so it cannot be made to run away.
struct Pattern(Vec<Part>);

/// Allowed character ranges, with minimum and maximum repeats.
type Part = (Vec<(char, char)>, usize, usize);

impl Pattern {
    fn parse(p: &str) -> Result<Pattern, String> {
        let bad = || format!("unsupported pattern {p}");
        let inner = p.strip_prefix('^').and_then(|s| s.strip_suffix('$')).ok_or_else(bad)?;
        let chars: Vec<char> = inner.chars().collect();
        let mut i = 0;
        let mut parts = Vec::new();
        while i < chars.len() {
            let mut class = Vec::new();
            if chars[i] == '[' {
                i += 1;
                while i < chars.len() && chars[i] != ']' {
                    if i + 2 < chars.len() && chars[i + 1] == '-' && chars[i + 2] != ']' {
                        class.push((chars[i], chars[i + 2]));
                        i += 3;
                    } else {
                        class.push((chars[i], chars[i]));
                        i += 1;
                    }
                }
                if i == chars.len() {
                    return Err(bad());
                }
                i += 1;
            } else if "\\.()|^$*+?{}".contains(chars[i]) {
                return Err(bad());
            } else {
                class.push((chars[i], chars[i]));
                i += 1;
            }
            let (mut min, mut max) = (1, 1);
            match chars.get(i) {
                Some('+') => {
                    max = usize::MAX;
                    i += 1;
                }
                Some('*') => {
                    min = 0;
                    max = usize::MAX;
                    i += 1;
                }
                Some('?') => {
                    min = 0;
                    i += 1;
                }
                Some('{') => {
                    let end = chars[i..].iter().position(|c| *c == '}').ok_or_else(bad)? + i;
                    let body: String = chars[i + 1..end].iter().collect();
                    let (a, b) = body.split_once(',').unwrap_or((&body, &body));
                    min = a.parse().map_err(|_| bad())?;
                    max = b.parse().map_err(|_| bad())?;
                    i = end + 1;
                }
                _ => {}
            }
            parts.push((class, min, max));
        }
        Ok(Pattern(parts))
    }

    fn matches(&self, s: &str) -> bool {
        let chars: Vec<char> = s.chars().collect();
        let mut at = 0;
        for (class, min, max) in &self.0 {
            let mut count = 0;
            while count < *max && at < chars.len() && class.iter().any(|(a, b)| (*a..=*b).contains(&chars[at])) {
                at += 1;
                count += 1;
            }
            if count < *min {
                return false;
            }
        }
        at == chars.len()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn validates_the_supported_keywords() {
        let s = json!({"type":"object","required":["a"],"additionalProperties":false,
            "properties":{"a":{"type":"integer","minimum":0,"maximum":5}}});
        assert!(validate(&s, &json!({"a":3}), "").is_ok());
        assert!(validate(&s, &json!({"a":9}), "").is_err());
        assert!(validate(&s, &json!({}), "").is_err());
        assert!(validate(&s, &json!({"a":1,"b":2}), "").is_err());
    }

    #[test]
    fn patterns_match_exactly() {
        let s = json!({"type":"string","pattern":"^[0-9]{4}-[0-9]{2}$"});
        assert!(validate(&s, &json!("2026-11"), "").is_ok());
        assert!(validate(&s, &json!("2026-11; rm -rf /"), "").is_err());
        assert!(validate(&s, &json!("2026-1"), "").is_err());
    }

    #[test]
    fn unsupported_constructs_are_refused() {
        assert!(supported(&json!({"oneOf":[]})).is_err());
        assert!(supported(&json!({"pattern":"(a|b)"})).is_err());
        assert!(supported(&json!({"pattern":"abc"})).is_err());
    }
}
