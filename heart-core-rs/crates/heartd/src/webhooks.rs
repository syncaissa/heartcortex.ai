//! Webhook delivery: handshake, signing, retries.
use base64::engine::general_purpose::STANDARD;
use base64::Engine;
use ed25519_dalek::{Signer, SigningKey};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::net::{IpAddr, ToSocketAddrs};
use std::sync::Arc;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

pub struct Sender {
    agent: ureq::Agent,
    key: Option<SigningKey>,
    key_id: String,
    allow_private: bool,
}

/// An HTTPS client trusting the public roots plus an optional extra certificate.
pub fn agent(extra_ca: Option<&std::path::Path>) -> Result<ureq::Agent, String> {
    let mut roots = rustls::RootCertStore::empty();
    roots.extend(webpki_roots::TLS_SERVER_ROOTS.iter().cloned());
    if let Some(path) = extra_ca {
        let pem = std::fs::read(path).map_err(|e| e.to_string())?;
        for cert in rustls_pemfile::certs(&mut pem.as_slice()) {
            roots.add(cert.map_err(|e| e.to_string())?).map_err(|e| e.to_string())?;
        }
    }
    let config = rustls::ClientConfig::builder_with_provider(Arc::new(rustls::crypto::ring::default_provider()))
        .with_safe_default_protocol_versions()
        .map_err(|e| e.to_string())?
        .with_root_certificates(roots)
        .with_no_client_auth();
    Ok(ureq::AgentBuilder::new().tls_config(Arc::new(config)).timeout(Duration::from_secs(5)).redirects(0).build())
}

/// True if an https URL resolves only to addresses that may be contacted.
pub fn url_allowed(url: &str, allow_private: bool) -> bool {
    let Some(rest) = url.strip_prefix("https://") else { return false };
    let host = rest.split('/').next().unwrap_or("");
    let with_port = if host.contains(':') { host.to_string() } else { format!("{host}:443") };
    let Ok(addresses) = with_port.to_socket_addrs() else { return false };
    let addresses: Vec<_> = addresses.collect();
    !addresses.is_empty() && (allow_private || addresses.iter().all(|a| public(a.ip())))
}

impl Sender {
    pub fn new(
        key: Option<SigningKey>,
        extra_ca: Option<&std::path::Path>,
        allow_private: bool,
    ) -> Result<Self, String> {
        let agent = agent(extra_ca)?;
        let key_id = key
            .as_ref()
            .map(|k| STANDARD.encode(Sha256::digest(k.verifying_key().as_bytes()))[..16].to_string())
            .unwrap_or_default();
        Ok(Self { agent, key, key_id, allow_private })
    }

    /// A sender whose key is published under a `kid` chosen elsewhere, such
    /// as the Gateway's identity key in its own JWKS.
    pub fn with_key(
        key: Option<(SigningKey, String)>,
        extra_ca: Option<&std::path::Path>,
        allow_private: bool,
    ) -> Result<Self, String> {
        let (key, key_id) = key.map_or((None, String::new()), |(k, id)| (Some(k), id));
        Ok(Self { agent: agent(extra_ca)?, key, key_id, allow_private })
    }

    /// The keys to publish, as a JSON Web Key Set.
    pub fn jwks(&self) -> Value {
        use base64::engine::general_purpose::URL_SAFE_NO_PAD;
        let keys: Vec<Value> = self
            .key
            .iter()
            .map(|k| {
                json!({"kty": "OKP", "crv": "Ed25519", "kid": self.key_id,
            "x": URL_SAFE_NO_PAD.encode(k.verifying_key().as_bytes()), "use": "sig", "alg": "EdDSA"})
            })
            .collect();
        json!({"keys": keys})
    }

    fn sink_allowed(&self, sink: &str) -> bool {
        url_allowed(sink, self.allow_private)
    }

    /// The CloudEvents webhook handshake.
    pub fn validate(&self, sink: &str, origin: &str) -> bool {
        if !self.sink_allowed(sink) {
            return false;
        }
        let reply = self.agent.request("OPTIONS", sink).set("WebHook-Request-Origin", origin).call();
        match reply {
            Ok(r) => r.header("WebHook-Allowed-Origin").is_some_and(|o| o == "*" || o == origin),
            Err(e) => {
                eprintln!("heartd: webhook handshake: {e}");
                false
            }
        }
    }

    /// Sends one message, retrying with backoff.
    pub fn deliver(&self, sink: &str, message: &Value, attempts: u32) -> bool {
        if !self.sink_allowed(sink) {
            return false;
        }
        let body = message.to_string();
        let digest = format!("sha-256=:{}:", STANDARD.encode(Sha256::digest(body.as_bytes())));
        let mut wait = Duration::from_secs(1);
        for attempt in 0..attempts.max(1) {
            if attempt > 0 {
                std::thread::sleep(wait);
                wait = (wait * 2).min(Duration::from_secs(300));
            }
            let mut request = self
                .agent
                .post(sink)
                .set("Content-Type", "application/cloudevents+json")
                .set("Content-Digest", &digest);
            if let Some(key) = &self.key {
                let created = SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_secs());
                let params = format!(
                    "(\"@method\" \"@target-uri\" \"content-digest\");created={created};keyid=\"{}\";alg=\"ed25519\"",
                    self.key_id
                );
                let base = format!("\"@method\": POST\n\"@target-uri\": {sink}\n\"content-digest\": {digest}\n\"@signature-params\": {params}");
                let signature = STANDARD.encode(key.sign(base.as_bytes()).to_bytes());
                request = request
                    .set("Signature-Input", &format!("sig1={params}"))
                    .set("Signature", &format!("sig1=:{signature}:"));
            }
            if request.send_string(&body).is_ok() {
                return true;
            }
        }
        false
    }
}

fn public(ip: IpAddr) -> bool {
    match ip {
        IpAddr::V4(v) => {
            !(v.is_private() || v.is_loopback() || v.is_link_local() || v.is_unspecified() || v.is_broadcast())
        }
        IpAddr::V6(v) => {
            let first = v.segments()[0];
            !(v.is_loopback() || v.is_unspecified() || (first & 0xfe00) == 0xfc00 || (first & 0xffc0) == 0xfe80)
        }
    }
}
