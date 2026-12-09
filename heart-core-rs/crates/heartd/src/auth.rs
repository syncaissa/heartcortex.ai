//! OAuth 2.0 access tokens, as a resource server (API Standard 8.2).
//!
//! Tokens are JWTs signed with Ed25519. Only `EdDSA` is accepted, so a token
//! cannot choose a weaker algorithm for itself. Following the HEART security
//! rules (API Standard 8.2), a token must name this system in `aud`, a token bound to a
//! key (`cnf.jkt`) must come with a DPoP proof of that key, and a token
//! delegated to an AI agent (any `act` actor other than a marked HEART
//! Gateway) is treated as `ai` and cannot approve.
//!
//! A Basic system may use the Basic credential profile instead (API Standard
//! 8.2): one owner key, made at first start, shown once at the device, and
//! kept only as its SHA-256.
use crate::crypto::{self, ReplayCache};
use base64::engine::general_purpose::{STANDARD, URL_SAFE_NO_PAD};
use base64::Engine;
use ed25519_dalek::{Signature, Verifier, VerifyingKey};
use heart_core::{Caller, Kind, Level};
use serde_json::Value;
use std::collections::HashMap;

pub struct Verifier_ {
    key: Option<VerifyingKey>,
    issuer: Option<String>,
    audience: String,
    replay: ReplayCache,
    /// The owner's authority once the system is claimed. It replaces the
    /// configured key, so a transfer ends the old owner's tokens at once.
    owner: std::sync::RwLock<Option<(VerifyingKey, Option<String>)>>,
    /// The Basic profile's owner key, as the file holding its SHA-256.
    owner_key_file: Option<std::path::PathBuf>,
}

/// A verified caller, and whether their token was bound to a key they proved.
pub struct Verified {
    pub caller: Caller,
    pub bound: bool,
}

impl Verifier_ {
    /// `audience` is this system's ID: tokens for any other system are refused.
    pub fn new(issuer: Option<String>, public_key: Option<&str>, audience: &str) -> Result<Self, String> {
        let key = public_key
            .map(|k| {
                let bytes = STANDARD.decode(k).map_err(|e| e.to_string())?;
                let bytes: [u8; 32] = bytes.try_into().map_err(|_| "public_key must be 32 bytes".to_string())?;
                VerifyingKey::from_bytes(&bytes).map_err(|e| e.to_string())
            })
            .transpose()?;
        Ok(Self {
            key,
            issuer,
            audience: audience.to_string(),
            replay: ReplayCache::default(),
            owner: Default::default(),
            owner_key_file: None,
        })
    }

    /// Turns on the Basic credential profile, with the owner key's hash in
    /// `path`. With no key yet, makes one and shows it once.
    pub fn with_owner_key(mut self, path: &std::path::Path) -> Result<Self, String> {
        self.owner_key_file = Some(path.to_path_buf());
        if std::fs::read_to_string(path).map_or(true, |t| t.trim().len() != 64) {
            self.renew_owner_key();
            if !path.exists() {
                return Err(format!("{}: the owner key's hash could not be kept", path.display()));
            }
        }
        Ok(self)
    }

    /// Makes a new owner key and keeps only its SHA-256. The key is shown
    /// once, on standard error, which only someone at the device reads. The
    /// old key stops working at once.
    pub fn renew_owner_key(&self) {
        let Some(path) = &self.owner_key_file else { return };
        let mut bytes = [0u8; 32];
        if getrandom::getrandom(&mut bytes).is_err() {
            return eprintln!("heartd: no random source for a new owner key");
        }
        let key = URL_SAFE_NO_PAD.encode(bytes);
        let hash = owner_key_hash(&key);
        match crate::runtime::write_atomic(path, format!("{hash}\n").as_bytes()) {
            Ok(()) => eprintln!("{}", serde_json::json!({"heart-owner-key": key, "note": "shown once; keep it safe"})),
            Err(e) => eprintln!("heartd: cannot keep the owner key: {e}"),
        }
    }

    /// The owner, if `presented` is the owner key: compared by SHA-256 in
    /// constant time, against the hash on disk, so a new key ends the old
    /// one at once.
    fn owner_key_caller(&self, presented: &str) -> Option<Option<Verified>> {
        let path = self.owner_key_file.as_ref()?;
        if presented.contains('.') {
            return None; // a JWT: the owner key is never one
        }
        let stored = std::fs::read_to_string(path).unwrap_or_default();
        let want = stored.trim().as_bytes();
        let got = owner_key_hash(presented);
        let got = got.as_bytes();
        let same = want.len() == got.len() && want.iter().zip(got).fold(0u8, |d, (a, b)| d | (a ^ b)) == 0;
        if !same {
            return Some(None);
        }
        let (scopes, clearance) = heart_core::access::role("owner").unwrap_or((Vec::new(), Level::Private));
        let caller = Caller {
            principal: Some("owner".to_string()),
            kind: Kind::Human,
            clearance,
            scopes,
            presence: None,
            local: false,
            qualifications: Vec::new(),
        };
        // A bearer secret over TLS or loopback, which is all heartd serves.
        Some(Some(Verified { caller, bound: true }))
    }

    /// Sets the owner's authority from the Core: an Ed25519 public JWK and
    /// its issuer (API Standard 13.2 rule 8). `None` returns to the
    /// configured key.
    pub fn set_owner(&self, owner: Option<(Value, Option<String>)>) {
        let key = owner.and_then(|(jwk, issuer)| {
            let x: [u8; 32] = crypto::b64url_decode(jwk["x"].as_str()?)?.try_into().ok()?;
            Some((VerifyingKey::from_bytes(&x).ok()?, issuer))
        });
        if let Ok(mut o) = self.owner.write() {
            *o = key;
        }
    }

    /// Returns the caller. `None` means the credentials were present but bad.
    pub fn caller(
        &self,
        headers: &HashMap<String, String>,
        method: &str,
        path: &str,
        now_sec: u64,
    ) -> Option<Verified> {
        let Some(header) = headers.get("authorization") else {
            return Some(Verified { caller: Caller::anonymous(), bound: false });
        };
        let token = header.strip_prefix("Bearer ").or_else(|| header.strip_prefix("DPoP "))?;
        if let Some(owner) = self.owner_key_caller(token) {
            return owner;
        }
        let owner = self.owner.read().ok().and_then(|o| o.clone());
        let (key, issuer) = match &owner {
            Some((k, i)) => (k, i.as_ref()),
            None => (self.key.as_ref()?, self.issuer.as_ref()),
        };
        let mut parts = token.split('.');
        let (head, body, sig) = (parts.next()?, parts.next()?, parts.next()?);
        if parts.next().is_some() {
            return None;
        }
        let head: Value = serde_json::from_slice(&URL_SAFE_NO_PAD.decode(head).ok()?).ok()?;
        if head["alg"] != "EdDSA" {
            return None;
        }
        let sig = Signature::from_slice(&URL_SAFE_NO_PAD.decode(sig).ok()?).ok()?;
        let signed = &token[..token.rfind('.')?];
        key.verify(signed.as_bytes(), &sig).ok()?;
        let claims: Value = serde_json::from_slice(&URL_SAFE_NO_PAD.decode(body).ok()?).ok()?;
        if claims["exp"].as_u64()? <= now_sec {
            return None;
        }
        if let Some(issuer) = issuer {
            if claims["iss"].as_str() != Some(issuer.as_str()) {
                return None;
            }
        }
        // The token must be for this system and no other.
        let for_us = match &claims["aud"] {
            Value::String(a) => *a == self.audience,
            Value::Array(list) => list.iter().any(|a| a.as_str() == Some(self.audience.as_str())),
            _ => false,
        };
        if !for_us {
            return None;
        }
        // A key-bound token is useless without proof of the key.
        let mut bound = false;
        if let Some(jkt) = claims.pointer("/cnf/jkt").and_then(Value::as_str) {
            let proof = headers.get("dpop")?;
            let host = headers.get("host").map(String::as_str);
            let proved = crypto::verify_dpop(proof, method, path, host, token, now_sec, &self.replay)?;
            if proved != jkt {
                return None;
            }
            bound = true;
        }
        let clearance = claims["heart_clearance"].as_str().and_then(Level::parse).unwrap_or(Level::Public);
        if clearance >= Level::NeverShare {
            return None;
        }
        let mut scopes: Vec<String> =
            claims["scope"].as_str().unwrap_or("").split_whitespace().map(str::to_string).collect();
        // An AI agent acting for someone is never that someone, and never
        // approves. A HEART Gateway relaying a person's request is only an
        // intermediary: the person stays a person (API Standard 8.2).
        let agent = claims["heart_agent"] == Value::Bool(true) || !only_gateways(claims.get("act"));
        let kind = if agent {
            scopes.retain(|s| s != "heart.approve");
            Kind::Ai
        } else {
            claims["heart_caller"].as_str().and_then(Kind::parse).unwrap_or(Kind::Peer)
        };
        Some(Verified {
            caller: Caller {
                principal: Some(claims["sub"].as_str()?.to_string()),
                kind,
                clearance,
                scopes,
                presence: None,
                local: false,
                // Qualifications the issuer vouches for (API Standard 8.2).
                qualifications: claims["heart_qual"]
                    .as_array()
                    .map(|q| q.iter().filter_map(Value::as_str).take(32).map(ToString::to_string).collect())
                    .unwrap_or_default(),
            },
            bound,
        })
    }
}

/// True if every actor in an `act` chain (RFC 8693) is a HEART Gateway the
/// issuer marked with `heart_gateway: true`, or there is no actor at all. An
/// unmarked actor, or one that is not an object, counts as an AI agent.
pub fn only_gateways(act: Option<&Value>) -> bool {
    let mut next = act;
    let mut depth = 0;
    while let Some(a) = next.filter(|a| !a.is_null()) {
        depth += 1;
        if depth > 8 || !a.is_object() || a["heart_gateway"] != Value::Bool(true) {
            return false;
        }
        next = a.get("act");
    }
    true
}

/// The SHA-256 of an owner key, in lower-case hex: all that is kept of it.
pub fn owner_key_hash(key: &str) -> String {
    use sha2::{Digest, Sha256};
    Sha256::digest(key.as_bytes()).iter().map(|b| format!("{b:02x}")).collect()
}

#[cfg(test)]
mod tests {
    use super::only_gateways;
    use serde_json::json;

    /// P4-TOOL-AUTH (HEART Agents 1.1, HC 16.15.2(3)): the MCP endpoint
    /// takes its caller from this same check, so each token gets the caller
    /// kind, scopes and clearance it gets at the API. Expired, and `aud`
    /// naming only the MCP canonical URI: refused (401 at the endpoint).
    #[test]
    fn p4_tool_auth_tokens_on_the_mcp_route_are_api_tokens() {
        use base64::engine::general_purpose::{STANDARD, URL_SAFE_NO_PAD};
        use base64::Engine;
        use ed25519_dalek::{Signer, SigningKey};
        use heart_core::{Kind, Level};
        let key = SigningKey::from_bytes(&[11; 32]);
        let v = super::Verifier_::new(
            Some("https://login.example.com".to_string()),
            Some(&STANDARD.encode(key.verifying_key().to_bytes())),
            "org.example.pump",
        )
        .unwrap();
        let now = 1_800_000_000;
        let jwt = |claims: serde_json::Value| {
            let mut c = json!({"iss": "https://login.example.com", "sub": "alice", "exp": now + 600,
                "aud": "org.example.pump", "scope": "heart.read heart.invoke heart.approve",
                "heart_clearance": "private", "heart_caller": "human"});
            for (k, val) in claims.as_object().unwrap() {
                c[k] = val.clone();
            }
            let head = URL_SAFE_NO_PAD.encode(br#"{"alg":"EdDSA","typ":"JWT"}"#);
            let body = URL_SAFE_NO_PAD.encode(c.to_string());
            let sig = URL_SAFE_NO_PAD.encode(key.sign(format!("{head}.{body}").as_bytes()).to_bytes());
            format!("{head}.{body}.{sig}")
        };
        let check = |token: Option<String>| {
            let mut h = std::collections::HashMap::new();
            if let Some(t) = token {
                h.insert("authorization".to_string(), format!("Bearer {t}"));
            }
            v.caller(&h, "POST", heart_core::mcp::MCP_PATH, now).map(|x| x.caller)
        };
        // No token: anonymous, which the MCP endpoint answers 401.
        assert!(check(None).unwrap().principal.is_none());
        // Expired.
        assert!(check(Some(jwt(json!({"exp": now - 1})))).is_none());
        // For the MCP canonical URI only, not this system.
        assert!(check(Some(jwt(json!({"aud": "https://pump.example/heart/v1/mcp"})))).is_none());
        // Both: accepted, as the note to HC 16.15.2(3) tells issuers.
        assert!(check(Some(jwt(json!({"aud": ["https://pump.example/heart/v1/mcp", "org.example.pump"]})))).is_some());
        // A person.
        let p = check(Some(jwt(json!({})))).unwrap();
        assert_eq!((p.kind, p.clearance), (Kind::Human, Level::Private));
        assert!(p.has("heart.approve"));
        // An agent, and an unmarked actor: `ai`, without heart.approve.
        for claims in [json!({"heart_agent": true}), json!({"act": {"sub": "agent-7"}})] {
            let a = check(Some(jwt(claims.clone()))).unwrap();
            assert_eq!(a.kind, Kind::Ai, "{claims}");
            assert!(!a.has("heart.approve"), "{claims}");
            assert!(a.has("heart.invoke"));
        }
        // A public token stays public.
        let pubc = check(Some(jwt(json!({"heart_clearance": "public"})))).unwrap();
        assert_eq!(pubc.clearance, Level::Public);
    }

    #[test]
    fn a_person_through_a_gateway_stays_a_person() {
        assert!(only_gateways(None));
        assert!(only_gateways(Some(&json!(null))));
        assert!(only_gateways(Some(&json!({"sub": "gw.example", "heart_gateway": true}))));
        // Two Gateways in a row are still only intermediaries.
        let chain = json!({"sub": "gw2", "heart_gateway": true, "act": {"sub": "gw1", "heart_gateway": true}});
        assert!(only_gateways(Some(&chain)));
    }

    #[test]
    fn any_other_actor_makes_the_caller_an_ai() {
        assert!(!only_gateways(Some(&json!({"sub": "agent-7"}))));
        assert!(!only_gateways(Some(&json!({"sub": "gw", "heart_gateway": "yes"}))));
        assert!(!only_gateways(Some(&json!("gateway"))));
        // An agent behind a Gateway is still an agent.
        let chain = json!({"sub": "gw", "heart_gateway": true, "act": {"sub": "agent-7"}});
        assert!(!only_gateways(Some(&chain)));
    }
}
