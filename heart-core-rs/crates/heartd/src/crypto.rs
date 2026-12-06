//! Signatures and proofs required by the HEART security rules (API Standard 8.2, 10.1):
//! the system's identity key and signed Cards (API Standard 10.1), DPoP
//! proofs for key-bound tokens (8.2), WebAuthn proof of presence (6.3), and
//! signed Gateway caller headers (9.3).
use base64::engine::general_purpose::{STANDARD, URL_SAFE_NO_PAD};
use base64::Engine;
use ed25519_dalek::{Signature, Signer, SigningKey, Verifier, VerifyingKey};
use ring::signature::{UnparsedPublicKey, ECDSA_P256_SHA256_ASN1, ECDSA_P256_SHA256_FIXED};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::collections::HashMap;
use std::path::Path;
use std::sync::Mutex;

pub fn b64url(bytes: &[u8]) -> String {
    URL_SAFE_NO_PAD.encode(bytes)
}

pub fn b64url_decode(s: &str) -> Option<Vec<u8>> {
    URL_SAFE_NO_PAD.decode(s.trim_end_matches('=')).ok()
}

/// ECDSA P-256 with SHA-256, ASN.1 signature: a passkey's `ES256`. The
/// software Warden is given this verifier at provisioning as a second check
/// (it verifies every passkey assertion itself first).
pub fn verify_es256(public: &[u8], msg: &[u8], sig: &[u8]) -> bool {
    UnparsedPublicKey::new(&ECDSA_P256_SHA256_ASN1, public).verify(msg, sig).is_ok()
}

pub fn sha256(bytes: &[u8]) -> [u8; 32] {
    Sha256::digest(bytes).into()
}

/// RFC 7638 JWK thumbprint, for Ed25519 and P-256 keys.
pub fn thumbprint(jwk: &Value) -> Option<String> {
    let canon = match (jwk["kty"].as_str()?, jwk["crv"].as_str()?) {
        ("OKP", "Ed25519") => json!({"crv": "Ed25519", "kty": "OKP", "x": jwk["x"].as_str()?}),
        ("EC", "P-256") => json!({"crv": "P-256", "kty": "EC", "x": jwk["x"].as_str()?, "y": jwk["y"].as_str()?}),
        _ => return None,
    };
    // serde_json sorts object keys, which is what RFC 7638 asks for.
    Some(b64url(&sha256(canon.to_string().as_bytes())))
}

/// Verifies a JWS signature (raw form, as in JWS) with a public JWK.
pub fn verify_jws(alg: &str, jwk: &Value, signing_input: &[u8], sig: &[u8]) -> bool {
    match (alg, jwk["kty"].as_str(), jwk["crv"].as_str()) {
        ("EdDSA", Some("OKP"), Some("Ed25519")) => {
            let Some(x) = jwk["x"].as_str().and_then(b64url_decode) else { return false };
            verify_ed25519(&x, signing_input, sig)
        }
        ("ES256", Some("EC"), Some("P-256")) => {
            let (Some(x), Some(y)) =
                (jwk["x"].as_str().and_then(b64url_decode), jwk["y"].as_str().and_then(b64url_decode))
            else {
                return false;
            };
            let point = [&[4u8][..], &x, &y].concat();
            UnparsedPublicKey::new(&ECDSA_P256_SHA256_FIXED, point).verify(signing_input, sig).is_ok()
        }
        _ => false,
    }
}

pub fn verify_ed25519(public: &[u8], msg: &[u8], sig: &[u8]) -> bool {
    let (Ok(public), Ok(sig)) = (<[u8; 32]>::try_from(public), Signature::from_slice(sig)) else { return false };
    VerifyingKey::from_bytes(&public).is_ok_and(|k| k.verify(msg, &sig).is_ok())
}

// ------------------------------------------------------------------ identity

/// The system's own identity key (API Standard 10.1). It never leaves the
/// system: only its public half is published. After a rotation, the key it
/// replaced stays served for the overlap, with the rotation statement.
pub struct Identity {
    key: SigningKey,
    pub kid: String,
    pub thumbprint: String,
    /// The key before the last rotation, while it is still served.
    previous: Option<Previous>,
}

struct Previous {
    key: SigningKey,
    kid: String,
    statement: String,
    until_ms: u64,
}

fn kid_of(thumbprint: &str) -> String {
    format!("heart-id-{}", &thumbprint[..12])
}

fn public_jwk(key: &SigningKey) -> Value {
    json!({"kty": "OKP", "crv": "Ed25519", "x": b64url(key.verifying_key().as_bytes())})
}

fn now_ms() -> u64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_millis() as u64)
}

/// Where the key before the last rotation is kept during the overlap.
fn previous_file(path: &Path) -> std::path::PathBuf {
    let mut name = path.file_name().map(|n| n.to_os_string()).unwrap_or_default();
    name.push(".previous");
    path.with_file_name(name)
}

impl Identity {
    /// Loads the key, or creates it on first start with mode 0600, with the
    /// key it replaced if a rotation's overlap still runs.
    pub fn load_or_create(path: &Path) -> Result<Self, String> {
        let seed: [u8; 32] = match std::fs::read_to_string(path) {
            Ok(text) => STANDARD
                .decode(text.trim())
                .map_err(|e| format!("{}: {e}", path.display()))?
                .try_into()
                .map_err(|_| format!("{}: identity key must be 32 bytes", path.display()))?,
            Err(_) => {
                let mut seed = [0u8; 32];
                getrandom::getrandom(&mut seed).map_err(|e| e.to_string())?;
                crate::runtime::write_atomic(path, STANDARD.encode(seed).as_bytes())
                    .map_err(|e| format!("{}: {e}", path.display()))?;
                seed
            }
        };
        let key = SigningKey::from_bytes(&seed);
        let current = thumbprint(&public_jwk(&key)).ok_or("cannot compute thumbprint")?;
        let previous = std::fs::read(previous_file(path))
            .ok()
            .and_then(|b| serde_json::from_slice::<Value>(&b).ok())
            .and_then(|v| {
                let seed: [u8; 32] = STANDARD.decode(v["seed"].as_str()?).ok()?.try_into().ok()?;
                let key = SigningKey::from_bytes(&seed);
                let thumb = thumbprint(&public_jwk(&key))?;
                // A rotation cut off before the new key was written left the same key.
                (thumb != current && v["untilMs"].as_u64()? > now_ms()).then(|| Previous {
                    kid: kid_of(&thumb),
                    key,
                    statement: v["statement"].as_str().unwrap_or("").to_string(),
                    until_ms: v["untilMs"].as_u64().unwrap_or(0),
                })
            });
        if previous.is_none() {
            let _ = std::fs::remove_file(previous_file(path));
        }
        Ok(Self { kid: kid_of(&current), thumbprint: current, key, previous })
    }

    pub fn jwk(&self) -> Value {
        json!({"kty": "OKP", "crv": "Ed25519", "kid": self.kid, "use": "sig", "alg": "EdDSA",
            "x": b64url(self.key.verifying_key().as_bytes())})
    }

    /// The keys to publish: this one, and the one before it during the
    /// overlap, so what it signed still verifies (API Standard 10.1 rule 7).
    pub fn jwks(&self) -> Vec<Value> {
        let mut keys = vec![self.jwk()];
        if let Some(p) = self.previous.as_ref().filter(|p| p.until_ms > now_ms()) {
            let mut k = public_jwk(&p.key);
            k["kid"] = json!(p.kid);
            k["use"] = json!("sig");
            k["alg"] = json!("EdDSA");
            keys.push(k);
        }
        keys
    }

    /// The rotation statement, while the old key is still served.
    pub fn rotation_statement(&self) -> Option<&str> {
        self.previous.as_ref().filter(|p| p.until_ms > now_ms()).map(|p| p.statement.as_str())
    }

    pub fn card_identity(&self) -> Value {
        json!({"kid": self.kid, "thumbprint": self.thumbprint})
    }

    /// Detached compact JWS over exact bytes (RFC 7515, Appendix F), for the
    /// `Heart-Card-Signature` header.
    pub fn detached(&self, body: &[u8]) -> String {
        let head = b64url(json!({"alg": "EdDSA", "kid": self.kid}).to_string().as_bytes());
        let input = format!("{head}.{}", b64url(body));
        format!("{head}..{}", b64url(&self.key.sign(input.as_bytes()).to_bytes()))
    }

    /// Attached compact JWS carrying its public key, for a Card pushed to a
    /// Gateway, which has no other way to fetch the key.
    pub fn attached(&self, payload: &[u8]) -> String {
        sign_attached(&self.key, &self.kid, None, payload)
    }

    /// Attestation evidence: a compact JWS over the claims (RFC 9334, EAT style).
    pub fn evidence(&self, claims: &Value) -> String {
        sign_attached(&self.key, &self.kid, Some("eat+jws"), claims.to_string().as_bytes())
    }

    pub fn sign(&self, msg: &[u8]) -> Vec<u8> {
        self.key.sign(msg).to_bytes().to_vec()
    }

    /// The key itself, for a signer inside this process (webhooks).
    pub fn signing_key(&self) -> SigningKey {
        self.key.clone()
    }

    pub fn kid(&self) -> &str {
        &self.kid
    }

    pub fn public_key(&self) -> [u8; 32] {
        self.key.verifying_key().to_bytes()
    }

    /// Rotates the key (API Standard 10.1 rule 7): a new key, and a rotation
    /// statement signed with the old one, which stays served for
    /// `overlap_sec`. The old key is written first, so a crash between the
    /// two writes loses nothing.
    pub fn rotate(&mut self, path: &Path, system: &str, overlap_sec: u64) -> Result<Value, String> {
        if self.rotation_statement().is_some() {
            return Err("the last rotation's overlap still runs".to_string());
        }
        let mut seed = [0u8; 32];
        getrandom::getrandom(&mut seed).map_err(|e| e.to_string())?;
        let new = SigningKey::from_bytes(&seed);
        let new_jwk = public_jwk(&new);
        let new_thumb = thumbprint(&new_jwk).ok_or("cannot compute thumbprint")?;
        let at_ms = now_ms();
        let at = heart_core::time::rfc3339(at_ms);
        let payload = json!({"system": system, "oldThumbprint": self.thumbprint, "newThumbprint": new_thumb,
            "newKey": new_jwk, "at": at});
        let statement =
            sign_attached(&self.key, &self.kid, Some("heart-key-rotation+jws"), payload.to_string().as_bytes());
        let until_ms = at_ms + overlap_sec * 1000;
        let kept = json!({"seed": STANDARD.encode(self.key.to_bytes()), "statement": statement, "untilMs": until_ms});
        crate::runtime::write_atomic(&previous_file(path), kept.to_string().as_bytes())
            .map_err(|e| format!("identity key: {e}"))?;
        crate::runtime::write_atomic(path, STANDARD.encode(seed).as_bytes())
            .map_err(|e| format!("identity key: {e}"))?;
        let old = std::mem::replace(&mut self.key, new);
        let old_thumb = std::mem::replace(&mut self.thumbprint, new_thumb.clone());
        let old_kid = std::mem::replace(&mut self.kid, kid_of(&new_thumb));
        self.previous = Some(Previous { key: old, kid: old_kid, statement: statement.clone(), until_ms });
        Ok(
            json!({"kid": self.kid, "thumbprint": new_thumb, "previousThumbprint": old_thumb, "statement": statement, "at": at}),
        )
    }
}

fn sign_attached(key: &SigningKey, kid: &str, typ: Option<&str>, payload: &[u8]) -> String {
    let mut head = json!({"alg": "EdDSA", "kid": kid, "jwk": public_jwk(key)});
    if let Some(t) = typ {
        head["typ"] = json!(t);
    }
    let head = b64url(head.to_string().as_bytes());
    let input = format!("{head}.{}", b64url(payload));
    format!("{input}.{}", b64url(&key.sign(input.as_bytes()).to_bytes()))
}

/// Checks a rotation statement against the key a party pinned: signed by
/// that key, for this system, naming the new key. Returns the new key's
/// thumbprint. Old statements stay valid links, one at a time.
pub fn follow_rotation(statement: &str, system: &str, pinned: &str) -> Option<String> {
    let (payload, signer) = open_attached(statement)?;
    let p: Value = serde_json::from_slice(&payload).ok()?;
    let new = thumbprint(&p["newKey"])?;
    let ok = signer == pinned
        && p["oldThumbprint"] == pinned
        && p["system"] == system
        && p["newThumbprint"] == new.as_str()
        && heart_core::time::parse_rfc3339(p["at"].as_str()?).is_some();
    ok.then_some(new)
}

/// Checks an attached JWS made by [`Identity::attached`]. Returns the payload
/// and the key's thumbprint.
pub fn open_attached(jws: &str) -> Option<(Vec<u8>, String)> {
    let mut parts = jws.split('.');
    let (h, p, s) = (parts.next()?, parts.next()?, parts.next()?);
    if parts.next().is_some() {
        return None;
    }
    let head: Value = serde_json::from_slice(&b64url_decode(h)?).ok()?;
    let alg = head["alg"].as_str()?;
    let jwk = &head["jwk"];
    if !verify_jws(alg, jwk, format!("{h}.{p}").as_bytes(), &b64url_decode(s)?) {
        return None;
    }
    Some((b64url_decode(p)?, thumbprint(jwk)?))
}

// ------------------------------------------------------------------ DPoP

/// Remembers DPoP proof IDs, so a proof cannot be replayed.
#[derive(Default)]
pub struct ReplayCache {
    seen: Mutex<HashMap<String, u64>>,
}

impl ReplayCache {
    /// True the first time an ID is seen within its window.
    pub fn first_use(&self, id: &str, expires: u64, now: u64) -> bool {
        let mut seen = self.seen.lock().unwrap_or_else(|e| e.into_inner());
        if seen.len() > 8192 {
            seen.retain(|_, t| *t > now);
        }
        if seen.get(id).is_some_and(|t| *t > now) {
            return false;
        }
        seen.insert(id.to_string(), expires);
        true
    }
}

/// Verifies a DPoP proof (RFC 9449) for a request. Returns the thumbprint of
/// the key that signed it.
pub fn verify_dpop(
    proof: &str,
    method: &str,
    path: &str,
    host: Option<&str>,
    access_token: &str,
    now: u64,
    replay: &ReplayCache,
) -> Option<String> {
    let mut parts = proof.split('.');
    let (h, p, s) = (parts.next()?, parts.next()?, parts.next()?);
    let head: Value = serde_json::from_slice(&b64url_decode(h)?).ok()?;
    if head["typ"] != "dpop+jwt" {
        return None;
    }
    let alg = head["alg"].as_str()?;
    let jwk = &head["jwk"];
    if jwk.get("d").is_some() || !verify_jws(alg, jwk, format!("{h}.{p}").as_bytes(), &b64url_decode(s)?) {
        return None;
    }
    let claims: Value = serde_json::from_slice(&b64url_decode(p)?).ok()?;
    if claims["htm"].as_str()? != method {
        return None;
    }
    let htu = claims["htu"].as_str()?;
    let rest = htu.split_once("://")?.1;
    let (authority, htu_path) = rest.split_once('/').map_or((rest, "/".to_string()), |(a, p)| (a, format!("/{p}")));
    let htu_path = htu_path.split(['?', '#']).next().unwrap_or("");
    if htu_path != path || host.is_some_and(|h| !h.eq_ignore_ascii_case(authority)) {
        return None;
    }
    let iat = claims["iat"].as_u64()?;
    if iat + 60 < now || iat > now + 60 {
        return None;
    }
    if claims["ath"].as_str()? != b64url(&sha256(access_token.as_bytes())) {
        return None;
    }
    if !replay.first_use(claims["jti"].as_str()?, iat + 120, now) {
        return None;
    }
    thumbprint(jwk)
}

// ------------------------------------------------------------------ WebAuthn

/// A registered passkey of a person allowed to approve.
#[derive(Clone, Debug, serde::Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Credential {
    /// The person, as the `sub` of their tokens.
    pub principal: String,
    /// Credential ID, base64url.
    pub id: String,
    /// `ES256` (P-256) or `EdDSA` (Ed25519).
    pub alg: String,
    /// Public key, base64url: the 65-byte uncompressed point for ES256, or
    /// the 32-byte key for EdDSA.
    pub public_key: String,
}

pub struct Presence {
    rp_id_hash: [u8; 32],
    origins: Vec<String>,
    credentials: Vec<Credential>,
    /// The last signature counter and digest seen per credential.
    counters: Mutex<HashMap<String, (u32, String)>>,
}

impl Presence {
    pub fn new(rp_id: &str, origins: Vec<String>, credentials: Vec<Credential>) -> Self {
        Self { rp_id_hash: sha256(rp_id.as_bytes()), origins, credentials, counters: Mutex::default() }
    }

    /// Verifies `presence` from a request body for `principal`, against the
    /// configured passkeys and `enrolled` ones. Returns the digest the person
    /// approved and the credential used, or why the proof was refused.
    pub fn verify(
        &self,
        presence: &Value,
        principal: Option<&str>,
        enrolled: &[Credential],
    ) -> Result<(String, String), &'static str> {
        let principal = principal.ok_or("proof of presence needs a signed-in person")?;
        if presence["method"] != "webauthn" {
            return Err("only the webauthn method is supported here");
        }
        let digest = presence["digest"].as_str().filter(|d| d.len() == 64).ok_or("digest must be 64 hex digits")?;
        let digest_bytes: Vec<u8> = (0..32)
            .map(|i| u8::from_str_radix(&digest[2 * i..2 * i + 2], 16))
            .collect::<Result<_, _>>()
            .map_err(|_| "digest must be hex")?;
        let proof: Value = presence["proof"]
            .as_str()
            .and_then(b64url_decode)
            .and_then(|b| serde_json::from_slice(&b).ok())
            .ok_or("proof is not base64url JSON")?;
        let field = |k: &str| proof[k].as_str().and_then(b64url_decode).ok_or("proof is missing a field");
        let (cred_id, auth_data, client_json, sig) = (
            proof["credentialId"].as_str().ok_or("no credentialId")?,
            field("authenticatorData")?,
            field("clientDataJSON")?,
            field("signature")?,
        );
        let cred = self
            .credentials
            .iter()
            .chain(enrolled)
            .find(|c| c.id == cred_id && c.principal == principal)
            .ok_or("this passkey is not registered to this person")?;
        let client: Value = serde_json::from_slice(&client_json).map_err(|_| "clientDataJSON is not JSON")?;
        if client["type"] != "webauthn.get" {
            return Err("not an assertion");
        }
        if client["challenge"].as_str() != Some(b64url(&digest_bytes).as_str()) {
            return Err("the passkey signed a different action");
        }
        if !client["origin"].as_str().is_some_and(|o| self.origins.iter().any(|x| x == o)) {
            return Err("unexpected origin");
        }
        if auth_data.len() < 37 || auth_data[..32] != self.rp_id_hash {
            return Err("wrong relying party");
        }
        let flags = auth_data[32];
        if flags & 0x01 == 0 || flags & 0x04 == 0 {
            return Err("the person was not verified by the authenticator");
        }
        let signed = [&auth_data[..], &sha256(&client_json)].concat();
        let public = b64url_decode(&cred.public_key).ok_or("bad registered key")?;
        let ok = match cred.alg.as_str() {
            "ES256" => UnparsedPublicKey::new(&ECDSA_P256_SHA256_ASN1, &public).verify(&signed, &sig).is_ok(),
            "EdDSA" => verify_ed25519(&public, &signed, &sig),
            _ => false,
        };
        if !ok {
            return Err("signature does not verify");
        }
        let count = u32::from_be_bytes([auth_data[33], auth_data[34], auth_data[35], auth_data[36]]);
        let digest = digest.to_ascii_lowercase();
        let mut counters = self.counters.lock().unwrap_or_else(|e| e.into_inner());
        let (last, last_digest) = counters.get(cred_id).cloned().unwrap_or((0, String::new()));
        // The same assertion again, for the same digest, is a retry of the same
        // request: the digest names one Action, which runs once at most
        // (API Standard 5.5 and 6.3). Any other old assertion is a replay.
        let retry = count != 0 && count == last && digest == last_digest;
        if (count != 0 || last != 0) && count <= last && !retry {
            return Err("this assertion was already used");
        }
        counters.insert(cred_id.to_string(), (count, digest.clone()));
        Ok((digest, cred_id.to_string()))
    }
}

// ------------------------------------------------------------------ Gateway headers

pub const CALLER_HEADERS: [&str; 4] = ["heart-principal", "heart-clearance", "heart-scopes", "heart-caller"];

fn signature_base(method: &str, path: &str, headers: &[(String, String)], params: &str) -> String {
    let value = |name: &str| {
        headers.iter().find(|(k, _)| k.eq_ignore_ascii_case(name)).map_or(String::new(), |(_, v)| v.clone())
    };
    let mut base = format!("\"@method\": {method}\n\"@path\": {path}\n");
    for h in CALLER_HEADERS {
        base.push_str(&format!("\"{h}\": {}\n", value(h)));
    }
    base.push_str(&format!("\"@signature-params\": {params}"));
    base
}

/// Signs the Gateway's caller headers (RFC 9421), returning the
/// `Signature-Input` and `Signature` values.
pub fn sign_caller_headers(
    identity: &Identity,
    method: &str,
    path: &str,
    headers: &[(String, String)],
    created: u64,
) -> (String, String) {
    let params = format!(
        "(\"@method\" \"@path\" \"heart-principal\" \"heart-clearance\" \"heart-scopes\" \"heart-caller\");created={created};keyid=\"{}\";alg=\"ed25519\"",
        identity.kid
    );
    let base = signature_base(method, path, headers, &params);
    (format!("sig1={params}"), format!("sig1=:{}:", STANDARD.encode(identity.sign(base.as_bytes()))))
}

/// Verifies signed caller headers from a Gateway whose public key is known.
pub fn verify_caller_headers(
    public_key: &[u8; 32],
    method: &str,
    path: &str,
    headers: &HashMap<String, String>,
    now: u64,
) -> bool {
    let (Some(input), Some(sig)) = (headers.get("signature-input"), headers.get("signature")) else { return false };
    let Some(params) = input.strip_prefix("sig1=") else { return false };
    let required = "(\"@method\" \"@path\" \"heart-principal\" \"heart-clearance\" \"heart-scopes\" \"heart-caller\")";
    if !params.starts_with(required) {
        return false;
    }
    let Some(created) = params.split(';').find_map(|p| p.strip_prefix("created=")).and_then(|c| c.parse::<u64>().ok())
    else {
        return false;
    };
    if created + 60 < now || created > now + 5 {
        return false;
    }
    let Some(sig) = sig.strip_prefix("sig1=:").and_then(|s| s.strip_suffix(':')).and_then(|s| STANDARD.decode(s).ok())
    else {
        return false;
    };
    let list: Vec<(String, String)> = headers.iter().map(|(k, v)| (k.clone(), v.clone())).collect();
    verify_ed25519(public_key, signature_base(method, path, &list, params).as_bytes(), &sig)
}
