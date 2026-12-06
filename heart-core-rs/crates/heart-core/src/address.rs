//! `heart://` addresses (API Standard, Section 9.2).
//!
//! A `heart://` address is shorthand for HTTPS. It is resolved before
//! connecting: use the port in the address, otherwise 43278.
use alloc::{format, string::String, vec::Vec};

/// The standard port.
pub const HEART_PORT: u16 = 43278;

/// The HTTPS URL an address means.
pub fn resolve(address: &str) -> Result<String, String> {
    let rest = address.strip_prefix("heart://").ok_or("not a heart:// address")?;
    let (authority, path) = match rest.find('/') {
        Some(i) => (&rest[..i], &rest[i..]),
        None => (rest, ""),
    };
    if authority.is_empty() || authority.contains('@') {
        return Err(String::from("bad host"));
    }
    let (host, port) = match authority.rfind(':') {
        Some(i) if !authority[i..].contains(']') => {
            let port: u16 = authority[i + 1..].parse().map_err(|_| String::from("bad port"))?;
            (&authority[..i], Some(port))
        }
        _ => (authority, None),
    };
    let path = path.trim_end_matches('/');
    let segments: Vec<&str> = path.split('/').filter(|s| !s.is_empty()).collect();
    let target = if segments.is_empty() {
        String::from("/.well-known/heart-card.json")
    } else if segments.len() == 2 && segments[0] == "systems" {
        format!("/heart/v1{path}/card")
    } else {
        format!("/heart/v1{path}")
    };
    Ok(format!("https://{host}:{}{target}", port.unwrap_or(HEART_PORT)))
}

#[cfg(test)]
mod tests {
    use super::resolve;

    #[test]
    fn follows_the_table_in_the_standard() {
        assert_eq!(resolve("heart://server").unwrap(), "https://server:43278/.well-known/heart-card.json");
        assert_eq!(resolve("heart://server:43278/systems").unwrap(), "https://server:43278/heart/v1/systems");
        assert_eq!(
            resolve("heart://server:43278/systems/pitch-lab").unwrap(),
            "https://server:43278/heart/v1/systems/pitch-lab/card"
        );
        assert_eq!(
            resolve("heart://server/systems/pitch-lab/pulse").unwrap(),
            "https://server:43278/heart/v1/systems/pitch-lab/pulse"
        );
        assert_eq!(resolve("heart://server:8443/systems").unwrap(), "https://server:8443/heart/v1/systems");
    }

    #[test]
    fn handles_ipv6_and_refuses_nonsense() {
        assert_eq!(resolve("heart://[::1]:9/").unwrap(), "https://[::1]:9/.well-known/heart-card.json");
        assert_eq!(resolve("heart://[::1]").unwrap(), "https://[::1]:43278/.well-known/heart-card.json");
        assert!(resolve("http://server").is_err());
        assert!(resolve("heart://user@server").is_err());
        assert!(resolve("heart://server:99999").is_err());
    }
}
