//! Webhook delivery: handshake, signing, retries.
use base64::engine::general_purpose::STANDARD;
use base64::Engine;
use ed25519_dalek::{Signer, SigningKey};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::collections::VecDeque;
use std::net::{IpAddr, ToSocketAddrs};
use std::sync::Arc;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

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

    /// Sends one message, once. A failure is retried by an `Outbox`, with
    /// backoff and without blocking other deliveries (HC 4.8.2(4)).
    pub fn deliver(&self, sink: &str, message: &Value) -> bool {
        if !self.sink_allowed(sink) {
            return false;
        }
        let body = message.to_string();
        let digest = format!("sha-256=:{}:", STANDARD.encode(Sha256::digest(body.as_bytes())));
        let mut request =
            self.agent.post(sink).set("Content-Type", "application/cloudevents+json").set("Content-Digest", &digest);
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
        request.send_string(&body).is_ok()
    }
}

// ------------------------------------------------------------------ Retries

/// How failed deliveries are retried (Part 4, HC 4.8.2(4)): exponential
/// backoff from `first_ms`, doubling up to `max_wait_ms`, until at least
/// `retry_for_ms` have passed since the first failure; then the
/// subscription is suspended. The default is the rule's 24 hours.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct RetryPolicy {
    pub first_ms: u64,
    pub max_wait_ms: u64,
    pub retry_for_ms: u64,
}

pub const RETRY_FOR_SEC: u64 = 86_400;
pub const RETRY_MAX_WAIT_SEC: u64 = 3_600;

impl Default for RetryPolicy {
    fn default() -> Self {
        Self::from_secs(RETRY_FOR_SEC, RETRY_MAX_WAIT_SEC)
    }
}

impl RetryPolicy {
    pub fn from_secs(retry_for_sec: u64, max_wait_sec: u64) -> Self {
        Self {
            first_ms: 1_000,
            max_wait_ms: max_wait_sec.max(1).saturating_mul(1_000),
            retry_for_ms: retry_for_sec.saturating_mul(1_000),
        }
    }
}

/// Messages kept for one subscription whose sink is failing.
pub const BACKLOG_MAX: usize = 256;

struct Backlog<K> {
    key: K,
    sink: String,
    queue: VecDeque<Value>,
    failing_since: u64,
    wait: u64,
    due: u64,
}

/// Deliveries waiting for a retry, one backlog per subscription, in order.
/// Nothing here sleeps: a caller asks when the next retry is due and calls
/// `retry_due` then, with its own clock (milliseconds).
pub struct Outbox<K> {
    policy: RetryPolicy,
    backlogs: Vec<Backlog<K>>,
}

impl<K: PartialEq + Clone> Outbox<K> {
    pub fn new(policy: RetryPolicy) -> Self {
        Self { policy, backlogs: Vec::new() }
    }

    /// When the next retry is due, if any is waiting.
    pub fn next_due(&self) -> Option<u64> {
        self.backlogs.iter().map(|b| b.due).min()
    }

    /// Messages waiting for `key`.
    #[cfg(test)]
    pub fn waiting(&self, key: &K) -> usize {
        self.backlogs.iter().find(|b| &b.key == key).map_or(0, |b| b.queue.len())
    }

    /// A new message: sent at once, unless older ones for the same
    /// subscription are waiting, when it joins them.
    pub fn offer(&mut self, key: K, sink: String, msg: Value, now: u64, send: &mut dyn FnMut(&str, &Value) -> bool) {
        if let Some(b) = self.backlogs.iter_mut().find(|b| b.key == key) {
            if b.queue.len() >= BACKLOG_MAX {
                b.queue.pop_front();
            }
            b.sink = sink;
            b.queue.push_back(msg);
            return;
        }
        if !send(&sink, &msg) {
            let wait = self.policy.first_ms;
            self.backlogs.push(Backlog {
                key,
                sink,
                queue: VecDeque::from([msg]),
                failing_since: now,
                wait,
                due: now + wait,
            });
        }
    }

    /// Retries each backlog that is due, in order. A backlog whose
    /// subscription is no longer `wanted` is dropped. Returns the
    /// subscriptions to suspend: those still failing `retry_for_ms` after
    /// their first failure.
    pub fn retry_due(
        &mut self,
        now: u64,
        send: &mut dyn FnMut(&str, &Value) -> bool,
        wanted: &dyn Fn(&K) -> bool,
    ) -> Vec<K> {
        let policy = self.policy;
        let mut suspended = Vec::new();
        self.backlogs.retain_mut(|b| {
            if b.due > now {
                return true;
            }
            if !wanted(&b.key) {
                return false;
            }
            while let Some(msg) = b.queue.front() {
                if send(&b.sink, msg) {
                    b.queue.pop_front();
                    b.failing_since = now;
                    b.wait = 0;
                    continue;
                }
                if now.saturating_sub(b.failing_since) >= policy.retry_for_ms {
                    suspended.push(b.key.clone());
                    return false;
                }
                b.wait = if b.wait == 0 { policy.first_ms } else { (b.wait * 2).min(policy.max_wait_ms) };
                b.due = now + b.wait;
                return true;
            }
            false
        });
        suspended
    }
}

/// Runs an outbox until `next` reports its channel closed. `next(timeout)`
/// gives `Some(Some(item))` for a new delivery, `Some(None)` on timeout.
pub fn run_outbox<K: PartialEq + Clone>(
    policy: RetryPolicy,
    mut next: impl FnMut(Duration) -> Option<Option<(K, String, Value)>>,
    mut send: impl FnMut(&str, &Value) -> bool,
    wanted: impl Fn(&K) -> bool,
    mut suspend: impl FnMut(&K),
) {
    let start = Instant::now();
    let now = || u64::try_from(start.elapsed().as_millis()).unwrap_or(u64::MAX);
    let mut outbox = Outbox::new(policy);
    loop {
        let wait = outbox.next_due().map_or(3_600_000, |due| due.saturating_sub(now()));
        match next(Duration::from_millis(wait)) {
            None => return,
            Some(Some((key, sink, msg))) => outbox.offer(key, sink, msg, now(), &mut send),
            Some(None) => {}
        }
        for key in outbox.retry_due(now(), &mut send, &wanted) {
            suspend(&key);
        }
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

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::RefCell;

    const DAY_MS: u64 = 86_400_000;

    /// Drives an outbox with a test clock: jumps to each due time.
    fn drive(
        outbox: &mut Outbox<&'static str>,
        send: &mut dyn FnMut(&str, &Value) -> bool,
        until: u64,
    ) -> Vec<(u64, &'static str)> {
        let mut suspended = Vec::new();
        while let Some(due) = outbox.next_due().filter(|d| *d <= until) {
            for key in outbox.retry_due(due, send, &|_| true) {
                suspended.push((due, key));
            }
        }
        suspended
    }

    /// P4-WEBHOOK (HC 4.8.2(4)): a failing sink is retried with exponential
    /// backoff for at least 24 hours, and only then is the subscription
    /// suspended, under the default policy.
    #[test]
    fn p4_webhook_retries_with_backoff_for_24_hours_then_suspends() {
        let policy = RetryPolicy::default();
        assert_eq!(policy.retry_for_ms, DAY_MS, "the default is the rule's 24 hours");
        let attempts = RefCell::new(Vec::new());
        let mut now = 0;
        let mut send = |_: &str, _: &Value| {
            attempts.borrow_mut().push(now);
            false
        };
        let mut outbox = Outbox::new(policy);
        outbox.offer("sub-1", "https://sink.example/h".into(), json!({"n": 1}), 0, &mut send);
        // Track the clock through each retry.
        let mut suspended = Vec::new();
        while let Some(due) = outbox.next_due() {
            now = due;
            let mut send = |_: &str, _: &Value| {
                attempts.borrow_mut().push(now);
                false
            };
            for key in outbox.retry_due(due, &mut send, &|_| true) {
                suspended.push((due, key));
            }
        }
        let attempts = attempts.into_inner();
        // Waits double: 1 s, 2 s, 4 s, ... up to the cap of one hour.
        let gaps: Vec<u64> = attempts.windows(2).map(|w| w[1] - w[0]).collect();
        assert_eq!(&gaps[..4], &[1_000, 2_000, 4_000, 8_000]);
        assert!(gaps.windows(2).all(|w| w[1] == (w[0] * 2).min(3_600_000)), "{gaps:?}");
        // Still retrying until 24 hours have passed, and suspended only then.
        assert_eq!(suspended.len(), 1);
        let (at, key) = suspended[0];
        assert_eq!(key, "sub-1");
        assert!(at >= DAY_MS, "suspended after {at} ms, before 24 hours");
        assert!(at < DAY_MS + 3_600_000, "not much later than the last wait");
        assert_eq!(*attempts.last().unwrap(), at, "the last try is at or after 24 hours");
        assert!(attempts.len() > 30, "retried through the day: {}", attempts.len());
    }

    /// P4-WEBHOOK (HC 4.8.2(4)): a sink that recovers gets the waiting
    /// messages in order, and the subscription is never suspended; a failing
    /// sink does not hold up deliveries to another.
    #[test]
    fn p4_webhook_recovered_sink_gets_backlog_in_order_and_others_are_not_blocked() {
        let up = RefCell::new(false);
        let got = RefCell::new(Vec::new());
        let mut send = |sink: &str, m: &Value| {
            if sink.contains("good") || *up.borrow() {
                got.borrow_mut().push((sink.to_string(), m["n"].as_u64().unwrap()));
                true
            } else {
                false
            }
        };
        let mut outbox = Outbox::new(RetryPolicy::default());
        outbox.offer("a", "https://bad.example/h".into(), json!({"n": 1}), 0, &mut send);
        outbox.offer("a", "https://bad.example/h".into(), json!({"n": 2}), 10, &mut send);
        outbox.offer("b", "https://good.example/h".into(), json!({"n": 3}), 20, &mut send);
        assert_eq!(outbox.waiting(&"a"), 2, "a newer message waits behind an older one");
        assert_eq!(got.borrow().as_slice(), &[("https://good.example/h".to_string(), 3)], "b is not blocked");
        assert!(drive(&mut outbox, &mut send, 60_000).is_empty());
        *up.borrow_mut() = true;
        assert!(drive(&mut outbox, &mut send, 2 * DAY_MS).is_empty(), "never suspended");
        let got = got.into_inner();
        assert_eq!(got[1..], [("https://bad.example/h".to_string(), 1), ("https://bad.example/h".to_string(), 2)]);
        assert_eq!(outbox.next_due(), None);
    }

    /// A shorter test policy keeps conformance runs quick; a backlog whose
    /// subscription went away is dropped, not retried.
    #[test]
    fn p4_webhook_short_policy_and_unwanted_backlog() {
        let policy = RetryPolicy::from_secs(3, 3_600);
        let mut send = |_: &str, _: &Value| false;
        let mut outbox = Outbox::new(policy);
        outbox.offer("a", "https://x.example/h".into(), json!({}), 0, &mut send);
        let suspended = drive(&mut outbox, &mut send, 60_000);
        assert_eq!(suspended, vec![(3_000, "a")], "tries at 0, 1 and 3 s; suspended at 3 s");
        outbox.offer("b", "https://x.example/h".into(), json!({}), 0, &mut send);
        assert!(outbox.retry_due(1_000, &mut send, &|_| false).is_empty());
        assert_eq!(outbox.next_due(), None, "dropped");
    }
}
