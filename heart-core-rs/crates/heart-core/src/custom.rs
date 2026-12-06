//! Custom definitions (API Standard, Section 14).
use crate::schema;
use alloc::{
    format,
    string::{String, ToString},
    vec::Vec,
};
use serde_json::{Map, Value};

/// Checks a definition before it is accepted.
pub fn check(def: &Value) -> Result<(), String> {
    let name = def.get("name").and_then(Value::as_str).ok_or("definition has no name")?;
    if name.split('.').count() < 3 || !name.is_ascii() {
        return Err(format!("{name}: names must be reverse-DNS"));
    }
    // A stream that may show people is private unless people are removed at
    // the source (API Standard 13.2 rule 27.11).
    if def["stream"] == true
        && def["mayShowPeople"] == true
        && def["redaction"] != "on-device"
        && def["privacy"].as_str() != Some("private")
    {
        return Err(format!("{name}: a stream that may show people must be private unless redaction is on-device"));
    }
    let native = def.get("native").ok_or("definition has no native mapping")?;
    let protocol = native.get("protocol").and_then(Value::as_str).ok_or("native mapping has no protocol")?;
    let kind = def.get("kind").and_then(Value::as_str).unwrap_or("");
    let empty = Value::Object(Map::new());
    let input = def.get("inputSchema").unwrap_or(&empty);
    schema::supported(input)?;
    let props = input.get("properties").and_then(Value::as_object);
    let request = native.get("request").ok_or("native mapping has no request")?;
    for placeholder in placeholders(request) {
        if placeholder == "value" && kind == "property" {
            continue;
        }
        let arg = placeholder
            .strip_prefix("arguments.")
            .ok_or_else(|| format!("{name}: unknown placeholder {placeholder}"))?;
        let spec = props.and_then(|p| p.get(arg)).ok_or_else(|| format!("{name}: undeclared input {arg}"))?;
        let is_string = spec.get("type").and_then(Value::as_str) == Some("string");
        if is_string && spec.get("enum").is_none() && spec.get("pattern").is_none() {
            return Err(format!("{name}: string input {arg} needs enum or pattern"));
        }
    }
    if protocol == "process" && !request.get("argv").is_some_and(Value::is_array) {
        return Err(format!("{name}: the process adapter needs an argv list"));
    }
    Ok(())
}

fn placeholders(value: &Value) -> Vec<String> {
    let mut found = Vec::new();
    collect(value, &mut found);
    found
}

fn collect(value: &Value, found: &mut Vec<String>) {
    match value {
        Value::String(s) => {
            let mut rest = s.as_str();
            while let Some(start) = rest.find("{{") {
                let Some(end) = rest[start..].find("}}") else { break };
                found.push(rest[start + 2..start + end].trim().to_string());
                rest = &rest[start + end + 2..];
            }
        }
        Value::Array(items) => items.iter().for_each(|i| collect(i, found)),
        Value::Object(map) => map.values().for_each(|i| collect(i, found)),
        _ => {}
    }
}

/// Fills in a native request. Arguments must already be validated.
///
/// A string that is exactly one placeholder takes the argument's type, so a
/// number stays a number. Otherwise the value is written into the text.
pub fn render(template: &Value, args: &Value) -> Value {
    match template {
        Value::String(s) => {
            let trimmed = s.trim();
            if let Some(inner) = trimmed.strip_prefix("{{").and_then(|t| t.strip_suffix("}}")) {
                if !inner.contains("{{") {
                    return lookup(inner.trim(), args);
                }
            }
            let mut out = String::new();
            let mut rest = s.as_str();
            while let Some(start) = rest.find("{{") {
                let Some(end) = rest[start..].find("}}") else { break };
                out.push_str(&rest[..start]);
                match lookup(rest[start + 2..start + end].trim(), args) {
                    Value::String(text) => out.push_str(&text),
                    other => out.push_str(&other.to_string()),
                }
                rest = &rest[start + end + 2..];
            }
            out.push_str(rest);
            Value::String(out)
        }
        Value::Array(items) => Value::Array(items.iter().map(|i| render(i, args)).collect()),
        Value::Object(map) => Value::Object(map.iter().map(|(k, v)| (k.clone(), render(v, args))).collect()),
        other => other.clone(),
    }
}

fn lookup(placeholder: &str, args: &Value) -> Value {
    let key = placeholder.strip_prefix("arguments.").unwrap_or(placeholder);
    args.get(key).cloned().unwrap_or(Value::Null)
}

/// Applies `native.response.extract` to an adapter's raw result.
pub fn extract(native: &Value, raw: &Value) -> Value {
    let Some(rules) = native.pointer("/response/extract").and_then(Value::as_object) else {
        return raw.clone();
    };
    let mut out = Map::new();
    for (key, rule) in rules {
        let from = rule.get("from").and_then(Value::as_str).unwrap_or("");
        let mut value = pick(raw, from);
        if let Some(n) = value.as_f64() {
            let scale = rule.get("scale").and_then(Value::as_f64).unwrap_or(1.0);
            let offset = rule.get("offset").and_then(Value::as_f64).unwrap_or(0.0);
            if scale != 1.0 || offset != 0.0 {
                value = Value::from(n * scale + offset);
            }
        }
        out.insert(key.clone(), value);
    }
    Value::Object(out)
}

fn pick(raw: &Value, from: &str) -> Value {
    if let Some((name, index)) = from.strip_suffix(']').and_then(|f| f.split_once('[')) {
        if let Ok(i) = index.parse::<usize>() {
            return raw.get(name).and_then(|v| v.get(i)).cloned().unwrap_or(Value::Null);
        }
    }
    raw.get(from).cloned().unwrap_or(Value::Null)
}

/// An interlock (Part 6, Section 9.1): a `common#/check` object such as
/// `{"signal": "com.acme.tank.level", "op": ">", "value": 10}`. The older text
/// form `tank.level > 10` is still read.
pub struct Interlock {
    /// The property: its full name, or (text form) the end of its name.
    pub property: String,
    op: String,
    limit: Value,
}

const CHECK_OPS: [&str; 6] = ["<", "<=", ">", ">=", "==", "!="];

impl Interlock {
    /// Reads an interlock in either form. Anything else is `None`, and the
    /// guard then fails.
    pub fn from_value(v: &Value) -> Option<Interlock> {
        match v {
            Value::String(text) => Interlock::parse(text),
            Value::Object(m) => {
                let property = m.get("signal")?.as_str().filter(|s| !s.is_empty())?;
                let op = m.get("op")?.as_str().filter(|o| CHECK_OPS.contains(o))?;
                let limit = m.get("value").filter(|x| x.is_number())?.clone();
                // Only the latest value can be read at the moment of sending.
                if m.get("feature").is_some_and(|f| f != "value") {
                    return None;
                }
                Some(Interlock { property: property.to_string(), op: op.to_string(), limit })
            }
            _ => None,
        }
    }

    /// Parses the older text form. Anything else is `None`.
    pub fn parse(text: &str) -> Option<Interlock> {
        let mut parts = text.split_whitespace();
        let (property, op, limit) = (parts.next()?, parts.next()?, parts.next()?);
        if parts.next().is_some() || !CHECK_OPS.contains(&op) {
            return None;
        }
        let limit = serde_json::from_str(limit).ok()?;
        Some(Interlock { property: property.to_string(), op: op.to_string(), limit })
    }

    /// The property this interlock reads: an exact name first, else (text
    /// form) a name that ends with it.
    pub fn matches(&self, name: &str) -> bool {
        name == self.property || name.ends_with(&format!(".{}", self.property)) || name.ends_with(&self.property)
    }

    /// True if the condition holds. A value of the wrong type fails.
    pub fn holds(&self, value: &Value) -> bool {
        // A boolean reads as 1 (true) or 0 (false).
        let value = &match value {
            Value::Bool(b) => Value::from(u8::from(*b)),
            other => other.clone(),
        };
        if let (Some(a), Some(b)) = (value.as_f64(), self.limit.as_f64()) {
            return match self.op.as_str() {
                "<" => a < b,
                "<=" => a <= b,
                ">" => a > b,
                ">=" => a >= b,
                "==" => a == b,
                _ => a != b,
            };
        }
        match self.op.as_str() {
            "==" => !value.is_null() && *value == self.limit,
            "!=" => !value.is_null() && *value != self.limit,
            _ => false,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn def(request: Value, input: Value) -> Value {
        json!({"name":"com.acme.x","kind":"command","inputSchema":input,
               "native":{"protocol":"scpi","request":request}})
    }

    #[test]
    fn undeclared_placeholders_are_refused() {
        assert!(check(&def(json!("VOLT {{arguments.v}}"), json!({"properties":{}}))).is_err());
    }

    #[test]
    fn free_text_strings_are_refused() {
        let input = json!({"properties":{"v":{"type":"string"}}});
        assert!(check(&def(json!("X {{arguments.v}}"), input)).is_err());
        let input = json!({"properties":{"v":{"type":"string","enum":["a"]}}});
        assert!(check(&def(json!("X {{arguments.v}}"), input)).is_ok());
    }

    #[test]
    fn the_process_adapter_needs_an_argument_list() {
        let d = json!({"name":"com.acme.x","kind":"command","native":{"protocol":"process","request":"rm -rf /"}});
        assert!(check(&d).is_err());
    }

    #[test]
    fn rendering_keeps_types() {
        let r = render(&json!({"v":"{{arguments.n}}","t":"M104 S{{arguments.n}}"}), &json!({"n":210}));
        assert_eq!(r, json!({"v":210,"t":"M104 S210"}));
    }

    #[test]
    fn extraction_scales_values() {
        let native = json!({"response":{"extract":{"value":{"from":"registers[0]","scale":0.1}}}});
        let out = extract(&native, &json!({"registers":[1824]}));
        assert!((out["value"].as_f64().unwrap() - 182.4).abs() < 1e-9);
    }

    #[test]
    fn interlocks_fail_closed() {
        assert!(Interlock::parse("OUTP? == 0 now").is_none());
        let i = Interlock::parse("tank.level > 10").unwrap();
        assert!(i.holds(&json!(11)));
        assert!(!i.holds(&json!(9)));
        assert!(!i.holds(&Value::Null));
        let c = Interlock::from_value(&json!({"signal": "com.acme.tank.level", "op": ">", "value": 10})).unwrap();
        assert!(c.matches("com.acme.tank.level") && c.holds(&json!(10.5)) && !c.holds(&json!(10)));
        let b = Interlock::from_value(&json!({"signal": "com.acme.gate.obstruction", "op": "==", "value": 0})).unwrap();
        assert!(b.holds(&json!(false)) && !b.holds(&json!(true)), "a boolean reads as 1 or 0");
        assert!(Interlock::from_value(&json!({"signal": "x", "op": "~", "value": 1})).is_none());
        assert!(Interlock::from_value(&json!({"signal": "x", "op": ">", "value": "1"})).is_none());
        assert!(Interlock::from_value(&json!({"signal": "x", "op": ">", "value": 1, "feature": "mean"})).is_none());
        assert!(Interlock::from_value(&json!(7)).is_none());
    }
}
