//! The command channel of a pushed system (API Standard 9.3): a device that
//! only connects outward, behind NAT, still takes commands. It long-polls its
//! Gateway; each command the Gateway hands it is a HEART request signed with
//! the Gateway key the device pinned, fresh, and used once. The device runs
//! it through its own API and gate, exactly as if it had arrived inbound, and
//! sends the answer back as a `heart.reply`.
//!
//! This file holds the rules shared by both ends, with no I/O.
use crate::crypto::{self, Identity, ReplayCache};
use heart_core::{Caller, Kind, Level};
use serde_json::{json, Value};

/// The longest a command lives, in seconds, from `iat` to `exp`.
pub const COMMAND_TTL_SEC: u64 = 60;
/// Clock difference allowed, in seconds.
pub const SKEW_SEC: u64 = 60;

/// What the Gateway signs: the RFC 8785 JSON of the command without `signature`.
fn signed_bytes(cmd: &Value) -> Vec<u8> {
    let mut unsigned = cmd.clone();
    if let Some(m) = unsigned.as_object_mut() {
        m.remove("signature");
    }
    heart_core::jcs::to_string(&unsigned).into_bytes()
}

/// A command for one hosted system, signed by the Gateway: `{id, system,
/// method, path, query, body, idempotencyKey, caller, iat, exp, signature}`.
#[allow(clippy::too_many_arguments)]
pub fn command(
    identity: &Identity,
    id: &str,
    system: &str,
    method: &str,
    path: &str,
    query: &[(String, String)],
    body: Value,
    idempotency_key: Option<&str>,
    caller: &Caller,
    now_sec: u64,
) -> Value {
    let query: serde_json::Map<String, Value> = query.iter().map(|(k, v)| (k.clone(), json!(v))).collect();
    let mut cmd = json!({
        "id": id, "system": system, "method": method, "path": path, "query": query, "body": body,
        "idempotencyKey": idempotency_key,
        "caller": {"principal": caller.principal, "clearance": caller.clearance.as_str(),
            "scopes": caller.scopes, "kind": caller.kind.as_str()},
        "iat": now_sec, "exp": now_sec + COMMAND_TTL_SEC,
    });
    cmd["signature"] = json!(crypto::b64url(&identity.sign(&signed_bytes(&cmd))));
    cmd
}

/// Checks a command at the device: signed by the pinned Gateway key, for
/// this system, fresh, not seen before, and a HEART request. Each refusal
/// means the command could not be authenticated, so nothing is answered.
pub fn check(
    cmd: &Value,
    gateway_key: &[u8; 32],
    system: &str,
    now_sec: u64,
    replay: &ReplayCache,
) -> Result<(), &'static str> {
    let sig = cmd["signature"].as_str().and_then(crypto::b64url_decode).ok_or("unsigned command")?;
    if !crypto::verify_ed25519(gateway_key, &signed_bytes(cmd), &sig) {
        return Err("command not signed by the pinned Gateway key");
    }
    if cmd["system"].as_str() != Some(system) {
        return Err("command for another system");
    }
    let (Some(iat), Some(exp)) = (cmd["iat"].as_u64(), cmd["exp"].as_u64()) else {
        return Err("command without iat and exp");
    };
    if exp <= now_sec || iat > now_sec + SKEW_SEC || exp < iat || exp - iat > COMMAND_TTL_SEC {
        return Err("stale command");
    }
    let id = cmd["id"].as_str().filter(|i| !i.is_empty() && i.len() <= 64).ok_or("command without id")?;
    if !matches!(cmd["method"].as_str(), Some("GET" | "POST" | "PUT" | "PATCH" | "DELETE")) {
        return Err("command with a bad method");
    }
    let path = cmd["path"].as_str().unwrap_or("");
    if !path.starts_with("/heart/v1/") || path.contains("..") || path.contains('?') {
        return Err("command for a path outside the HEART API");
    }
    // Remembered until well after it expires, so it is never run twice.
    if !replay.first_use(&format!("cmd:{id}"), exp + SKEW_SEC, now_sec) {
        return Err("replayed command");
    }
    Ok(())
}

/// The caller a checked command names, as signed headers would (9.3).
pub fn caller(cmd: &Value) -> Caller {
    let c = &cmd["caller"];
    let Some(principal) = c["principal"].as_str() else { return Caller::anonymous() };
    Caller {
        principal: Some(principal.to_string()),
        kind: c["kind"].as_str().and_then(Kind::parse).unwrap_or(Kind::Peer),
        clearance: c["clearance"]
            .as_str()
            .and_then(Level::parse)
            .filter(|l| *l < Level::NeverShare)
            .unwrap_or(Level::Public),
        scopes: c["scopes"].as_array().into_iter().flatten().filter_map(Value::as_str).map(str::to_string).collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

/// The `Prefer: wait=N` of a long poll, at most 30 seconds.
pub fn wait_sec(prefer: Option<&String>) -> Option<u64> {
    prefer?
        .split(',')
        .find_map(|p| p.trim().strip_prefix("wait="))
        .and_then(|n| n.trim().parse().ok())
        .map(|n: u64| n.min(30))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn identity(name: &str) -> Identity {
        let dir = std::env::temp_dir().join(format!("heartd-channel-{name}-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        Identity::load_or_create(&dir.join("gw.key")).unwrap()
    }

    fn sample(gw: &Identity, now: u64) -> Value {
        let who = Caller {
            principal: Some("operator".to_string()),
            kind: Kind::Human,
            clearance: Level::Internal,
            scopes: vec!["heart.invoke".to_string()],
            presence: None,
            local: false,
            qualifications: Vec::new(),
        };
        command(
            gw,
            "c-1",
            "org.example.unit",
            "POST",
            "/heart/v1/arrhythmias",
            &[],
            json!({"code": "a.b"}),
            None,
            &who,
            now,
        )
    }

    #[test]
    fn a_signed_fresh_command_is_taken_once() {
        let gw = identity("once");
        let key = gw.public_key();
        let now = 1_800_000_000;
        let cmd = sample(&gw, now);
        let replay = ReplayCache::default();
        assert_eq!(check(&cmd, &key, "org.example.unit", now, &replay), Ok(()));
        assert_eq!(check(&cmd, &key, "org.example.unit", now + 1, &replay), Err("replayed command"));
        let c = caller(&cmd);
        assert_eq!(c.principal.as_deref(), Some("operator"));
        assert_eq!(c.kind, Kind::Human);
        assert!(!c.local);
    }

    #[test]
    fn forged_stale_and_misdirected_commands_are_refused() {
        let gw = identity("refused");
        let key = gw.public_key();
        let now = 1_800_000_000;
        let replay = ReplayCache::default();
        let mut forged = sample(&gw, now);
        forged["body"] = json!({"code": "x.y"});
        assert!(check(&forged, &key, "org.example.unit", now, &replay).is_err(), "changed after signing");
        let stranger = identity("stranger");
        assert!(check(&sample(&stranger, now), &key, "org.example.unit", now, &replay).is_err(), "another key");
        assert_eq!(check(&sample(&gw, now - 120), &key, "org.example.unit", now, &replay), Err("stale command"));
        assert_eq!(check(&sample(&gw, now + 600), &key, "org.example.unit", now, &replay), Err("stale command"));
        assert_eq!(
            check(&sample(&gw, now), &key, "org.example.other", now, &replay),
            Err("command for another system")
        );
        let mut outside = sample(&gw, now);
        outside["path"] = json!("/etc/passwd");
        outside["signature"] = json!(crypto::b64url(&gw.sign(&signed_bytes(&outside))));
        assert!(check(&outside, &key, "org.example.unit", now, &replay).is_err());
        assert_eq!(wait_sec(Some(&"wait=25".to_string())), Some(25));
        assert_eq!(wait_sec(Some(&"respond-async, wait=99".to_string())), Some(30));
        assert_eq!(wait_sec(None), None);
    }
}
