//! The HEART Gateway (API Standard, Section 9.3): one port, many systems.
//!
//! The Gateway is itself a HEART system, with its own Core for its Card,
//! Pulse, Rhythm and alerts. Hosted systems are reached under
//! `/heart/v1/systems/{id or alias}/`, either live over a socket or TLS
//! (routed), or from the messages they last sent (pushed).
//!
//! The Valve stays in each system. The Gateway only ever narrows what a
//! system sent, for each caller, and never widens it.
use crate::auth::Verifier_;
use crate::channel;
use crate::config::GatewayConfig;
use crate::crypto::{self, Identity, Presence};
use crate::fleet;
use crate::pushed_subs::Subs;
use crate::runtime::{now_ms, write_atomic};
use crate::server::{self, problem, read_request, write_response, Limiter, Service, Stream};
use crate::webhooks;
use heart_core::log::BoundedLog;
use heart_core::{view_message, Caller, Config, Core, Level, Request, Response, Step, API_INDEX, PRIVACY_TABLE};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::{BTreeMap, HashMap, HashSet, VecDeque};
use std::io::{Read, Write};
use std::os::unix::net::UnixStream;
use std::path::{Component, PathBuf};
use std::sync::mpsc::{self, Receiver, SyncSender};
use std::sync::{Arc, Condvar, Mutex, MutexGuard};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

const MAX_REPLY: u64 = 4 * 1024 * 1024;
const PUSHED_READS: &[&str] = &["getCard", "getPulse", "getRhythm", "listArrhythmias", "getArrhythmia"];
/// Served by the Gateway itself for a pushed system, channel or not (9.3).
const SUBSCRIPTION_OPS: &[&str] =
    &["listSubscriptions", "createSubscription", "getSubscriptionsId", "patchSubscriptionsId", "deleteSubscription"];

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
enum Route {
    Pushed,
    Socket(PathBuf),
    Https(String),
}

#[derive(Debug, Serialize, Deserialize)]
struct Hosted {
    id: String,
    alias: Option<String>,
    owner: String,
    card: Value,
    route: Route,
    pulse: Option<Value>,
    pulse_ms: u64,
    rhythm: BoundedLog,
    alerts: BTreeMap<String, Value>,
    seen: VecDeque<String>,
    flat: bool,
    received: u64,
    /// Thumbprint of the identity key the system joined with. Later joins
    /// must use the same key (API Standard 10.1).
    #[serde(default)]
    key: Option<String>,
    /// Webhook subscriptions the Gateway serves for a pushed system (9.3).
    #[serde(default)]
    subs: Subs,
}

#[derive(Debug, Default, Serialize, Deserialize)]
struct Registry {
    systems: BTreeMap<String, Hosted>,
    aliases: BTreeMap<String, String>,
    /// Fleet commands (API Standard 13.3).
    #[serde(default)]
    fleet: BTreeMap<String, fleet::Command>,
    /// Gateway Actions holding fleet commands for a person's approval.
    #[serde(default)]
    approvals: BTreeMap<String, fleet::Approval>,
}

pub struct Gateway {
    cfg: GatewayConfig,
    core: Mutex<Core>,
    reg: Mutex<Registry>,
    auth: Verifier_,
    identity: Identity,
    limiter: Limiter,
    agent: ureq::Agent,
    table: Value,
    index: Vec<(String, Vec<String>, String)>,
    dirty: Mutex<bool>,
    presence: Option<Presence>,
    /// Command channels of pushed systems (API Standard 9.3).
    chan: Mutex<Channels>,
    chan_cv: Condvar,
    /// Webhooks for pushed systems: signed with the Gateway's identity key,
    /// which its Card's `auth.jwksUri` publishes (API Standard 8.1 rule 3).
    sender: webhooks::Sender,
    /// Subscriptions whose handshake is running, by ID.
    validating: Mutex<HashSet<String>>,
    /// Webhooks waiting to be sent.
    outbox: SyncSender<Delivery>,
    outbox_rx: Mutex<Option<Receiver<Delivery>>>,
}

/// `(system, subscription, sink, message)`: one webhook to send.
type Delivery = (String, String, String, Value);

/// Commands waiting for pushed systems, when each last polled, and the
/// answers that came back. In memory only: a command lives 60 seconds.
#[derive(Default)]
struct Channels {
    queue: HashMap<String, VecDeque<Value>>,
    polled_ms: HashMap<String, u64>,
    results: HashMap<String, Value>,
}

/// A pushed system that polled within this time has a live command channel.
const CHANNEL_LIVE_MS: u64 = 65_000;
/// How long a caller waits for a pushed system's answer.
const CHANNEL_REPLY_MS: u64 = 30_000;

fn now_sec() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_secs())
}

fn json_response(status: u16, value: &Value) -> Response {
    Response {
        status,
        content_type: "application/json".to_string(),
        headers: vec![("Heart-Version".to_string(), "1.1".to_string())],
        body: value.to_string().into_bytes(),
    }
}

fn message_response(value: &Value) -> Response {
    let mut r = json_response(200, value);
    r.content_type = "application/cloudevents+json".to_string();
    r
}

pub fn run(cfg: GatewayConfig) -> Result<(), String> {
    let tls = match (&cfg.server.tls_cert, &cfg.server.tls_key) {
        (Some(cert), Some(key)) => Some(server::tls_config(cert, key)?),
        _ => None,
    };
    if tls.is_none() && !server::is_loopback(&cfg.server.bind) {
        return Err("TLS is required on any address except loopback".to_string());
    }
    let port = cfg.server.port;
    let listener = server::bind(&cfg.server.bind, port)?;
    let scheme = if tls.is_some() { "https" } else { "http" };
    let gw = Arc::new(Gateway::new(cfg, &format!("{scheme}://{}:{port}", "127.0.0.1"))?);
    if server::is_other_port(port) {
        gw.core().record(
            "system.port.other",
            "system",
            "info",
            None,
            &format!("Listening on port {port}, not the standard 43278"),
        );
    }
    if let Some(path) = gw.cfg.server.unix_socket.clone() {
        let _ = std::fs::remove_file(&path);
        let unix = std::os::unix::net::UnixListener::bind(&path).map_err(|e| format!("{}: {e}", path.display()))?;
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o660)).map_err(|e| e.to_string())?;
        let (gw, limit) = (gw.clone(), gw.cfg.server.max_connections);
        // Systems of other users join through this socket; who may use which
        // name is checked when they join.
        let peers = server::SocketPeers { only_uid: None, trust_headers: false };
        std::thread::spawn(move || server::serve_unix(unix, gw, limit, peers));
    }
    if let Some(rx) = gw.outbox_rx.lock().unwrap_or_else(|e| e.into_inner()).take() {
        let gw = gw.clone();
        // Retried with backoff for at least 24 hours, as for a direct
        // system; then suspended (Part 4, HC 4.8.2(4)).
        let policy =
            webhooks::RetryPolicy::from_secs(gw.cfg.gateway.webhook_retry_for_sec, webhooks::RETRY_MAX_WAIT_SEC);
        std::thread::spawn(move || {
            webhooks::run_outbox(
                policy,
                |wait| match rx.recv_timeout(wait) {
                    Ok((system, id, sink, message)) => Some(Some(((system, id), sink, message))),
                    Err(mpsc::RecvTimeoutError::Timeout) => Some(None),
                    Err(mpsc::RecvTimeoutError::Disconnected) => None,
                },
                |sink, message| gw.sender.deliver(sink, message),
                |(system, id): &(String, String)| gw.sub_active(system, id),
                |(system, id): &(String, String)| gw.set_sub_status(system, id, "suspended"),
            );
        });
    }
    {
        let gw = gw.clone();
        std::thread::spawn(move || loop {
            gw.tick();
            std::thread::sleep(Duration::from_millis(500));
        });
    }
    // Systems set gateway_public_key to this, to trust the Gateway's signed headers.
    let public = base64::Engine::encode(&base64::engine::general_purpose::STANDARD, gw.identity.public_key());
    eprintln!(
        "{}",
        json!({"heart-gateway": env!("CARGO_PKG_VERSION"), "port": port, "tls": tls.is_some(), "publicKey": public})
    );
    let limit = gw.cfg.server.max_connections;
    server::serve_tcp(listener, tls, gw, limit);
    Ok(())
}

impl Gateway {
    fn new(cfg: GatewayConfig, base: &str) -> Result<Self, String> {
        let settings = &cfg.gateway;
        let mut core_cfg = Config::example();
        core_cfg.firmware_built_ms = env!("HEARTD_BUILD_UNIX_MS").parse().unwrap_or(0);
        core_cfg.card = json!({
            "system": {"id": settings.id, "name": settings.name, "version": env!("CARGO_PKG_VERSION")},
            "featureSet": "connected",
            "bindings": ["http-server", "unix-socket"],
            "pulse": {"intervalSec": 30},
            "modules": ["fleet"],
            "shares": {"pulse": "public", "rhythm": "internal"},
            "valve": {"llmCeiling": "internal"},
            "capabilities": [],
            "endpoints": {"api": format!("{base}/heart/v1")},
            "auth": {"jwksUri": format!("{base}/.well-known/heart-jwks.json")},
        });
        let identity = Identity::load_or_create(settings.identity_key_file.as_deref().ok_or("no identity key file")?)?;
        core_cfg.card["identity"] = identity.card_identity();
        core_cfg.instance.clone_from(&settings.instance);
        let mut seed = [0u8; 32];
        getrandom::getrandom(&mut seed).map_err(|e| e.to_string())?;
        let mut core = Core::new(core_cfg, seed, now_ms())?;
        let mut reg = Registry::default();
        if let Ok(bytes) = std::fs::read(&settings.state_file) {
            match serde_json::from_slice::<Value>(&bytes) {
                Ok(saved) => {
                    if let Ok(r) = serde_json::from_value(saved["registry"].clone()) {
                        reg = r;
                    }
                    if let Ok(core_state) = serde_json::to_vec(&saved["core"]) {
                        let _ = core.restore(&core_state);
                    }
                }
                Err(e) => {
                    eprintln!("heartd: ignoring damaged Gateway state: {e}");
                    let _ = std::fs::rename(&settings.state_file, settings.state_file.with_extension("damaged"));
                }
            }
        }
        let index: Value = serde_json::from_str(API_INDEX).map_err(|e| e.to_string())?;
        let index = index["operations"]
            .as_array()
            .ok_or("bad index")?
            .iter()
            .map(|o| {
                let path = o["path"].as_str().unwrap_or("").split('/').filter(|s| !s.is_empty()).map(str::to_string);
                (
                    o["method"].as_str().unwrap_or("").to_string(),
                    path.collect(),
                    o["id"].as_str().unwrap_or("").to_string(),
                )
            })
            .collect();
        let sender = webhooks::Sender::with_key(
            Some((identity.signing_key(), identity.kid().to_string())),
            settings.extra_ca.as_deref(),
            settings.allow_private_sinks,
        )?;
        let (outbox, outbox_rx) = mpsc::sync_channel(256);
        Ok(Self {
            sender,
            validating: Mutex::new(HashSet::new()),
            outbox,
            outbox_rx: Mutex::new(Some(outbox_rx)),
            auth: Verifier_::new(cfg.auth.issuer.clone(), cfg.auth.public_key.as_deref(), &cfg.gateway.id)?,
            identity,
            limiter: Limiter::new(cfg.server.rate_per_sec),
            agent: webhooks::agent(cfg.gateway.extra_ca.as_deref())?,
            table: serde_json::from_str(PRIVACY_TABLE).map_err(|e| e.to_string())?,
            core: Mutex::new(core),
            reg: Mutex::new(reg),
            index,
            dirty: Mutex::new(true),
            presence: cfg.presence.as_ref().map(|p| Presence::new(&p.rp_id, p.origins.clone(), p.credentials.clone())),
            chan: Mutex::new(Channels::default()),
            chan_cv: Condvar::new(),
            cfg,
        })
    }

    fn core(&self) -> MutexGuard<'_, Core> {
        self.core.lock().unwrap_or_else(|e| e.into_inner())
    }

    fn reg(&self) -> MutexGuard<'_, Registry> {
        self.reg.lock().unwrap_or_else(|e| e.into_inner())
    }

    fn mark(&self) {
        *self.dirty.lock().unwrap_or_else(|e| e.into_inner()) = true;
    }

    fn save(&self) {
        let registry = serde_json::to_value(&*self.reg()).unwrap_or(Value::Null);
        let core: Value = serde_json::from_slice(&self.core().snapshot()).unwrap_or(Value::Null);
        let bytes = json!({"registry": registry, "core": core}).to_string().into_bytes();
        if let Err(e) = write_atomic(&self.cfg.gateway.state_file, &bytes) {
            eprintln!("heartd: cannot save Gateway state: {e}");
        }
    }

    /// Narrows a hosted system's message for one caller. If nothing needs
    /// removing, the message goes out exactly as the system sent it.
    fn view(&self, card: &Value, msg: &Value, clearance: Level) -> Value {
        let view = view_message(&self.table, &card["data"], msg, clearance);
        if view["data"] == msg["data"] {
            msg.clone()
        } else {
            view
        }
    }

    fn operation(&self, method: &str, path: &str) -> Option<String> {
        let segments: Vec<&str> = path.split('/').filter(|s| !s.is_empty()).collect();
        self.index.iter().find_map(|(m, template, id)| {
            let fits = m == method
                && template.len() == segments.len()
                && template.iter().zip(&segments).all(|(t, s)| t.starts_with('{') || t == s);
            fits.then(|| id.clone())
        })
    }

    fn resolve(&self, reference: &str) -> Option<String> {
        let reg = self.reg();
        if reg.systems.contains_key(reference) {
            Some(reference.to_string())
        } else {
            reg.aliases.get(reference).cloned()
        }
    }

    fn cors(&self, headers: &HashMap<String, String>) -> Vec<(String, String)> {
        match headers.get("origin") {
            Some(origin) if self.cfg.gateway.allowed_origins.iter().any(|o| o == origin) => vec![
                ("Access-Control-Allow-Origin".to_string(), origin.clone()),
                ("Vary".to_string(), "Origin".to_string()),
            ],
            _ => Vec::new(),
        }
    }

    fn route(self: &Arc<Self>, head: &server::Head, caller: &Caller, stream: &mut dyn Stream) -> Option<Response> {
        let path = head.path.as_str();
        if head.method == "GET" && path == "/heart/v1/systems" {
            return Some(self.list(head, caller));
        }
        if let Some(rest) = path.strip_prefix("/heart/v1/systems/") {
            let (reference, rest) = rest.split_once('/').unwrap_or((rest, ""));
            let Some(id) = self.resolve(reference) else {
                return Some(problem(404, "not-found", "No such system at this Gateway"));
            };
            return self.hosted(&id, reference, rest, head, caller, stream);
        }
        if head.method == "POST" && path == "/heart/v1/inbox" {
            if let Some(r) = self.receive(head, caller) {
                return Some(r);
            }
        }
        if head.method == "GET" && matches!(path, "/heart/v1/fleet/arrhythmias" | "/heart/v1/fleet/health") {
            return Some(self.fleet_view(path, head, caller));
        }
        if let Some(r) = self.fleet_route(head, caller) {
            return Some(r);
        }
        let request = Request {
            method: head.method.clone(),
            path: head.path.clone(),
            query: head.query.clone(),
            body: head.body.clone(),
            caller: caller.clone(),
            idempotency_key: head.headers.get("idempotency-key").cloned(),
            valid_until: None,
            not_before: None,
        };
        let mut core = self.core();
        Some(match core.api(request, now_ms()) {
            Step::Done(r) => r,
            Step::Effect { token, .. } => {
                match core.resume(token, Err("not available at the Gateway".to_string()), now_ms()) {
                    Step::Done(r) => r,
                    Step::Effect { .. } => problem(501, "not-implemented", "Not offered by this Gateway"),
                }
            }
        })
    }

    fn list(&self, head: &server::Head, caller: &Caller) -> Response {
        if self.cfg.gateway.list_requires_auth && caller.principal.is_none() {
            return problem(401, "unauthenticated", "Listing systems needs credentials");
        }
        let limit = head
            .query
            .iter()
            .find(|(k, _)| k == "limit")
            .and_then(|(_, v)| v.parse().ok())
            .unwrap_or(100usize)
            .clamp(1, 500);
        let after = head.query.iter().find(|(k, _)| k == "cursor").map(|(_, v)| v.clone());
        let reg = self.reg();
        let mut items = Vec::new();
        let mut next = Value::Null;
        for (id, hosted) in reg.systems.iter().filter(|(id, _)| after.as_ref().is_none_or(|a| id.as_str() > a.as_str()))
        {
            if items.len() == limit {
                next = json!(items.last().map(|_: &Value| id.clone()));
                break;
            }
            items.push(self.view(&hosted.card, &hosted.card, caller.clearance));
        }
        if let (Value::String(_), Some(last)) = (
            &next,
            reg.systems.keys().filter(|k| after.as_ref().is_none_or(|a| k.as_str() > a.as_str())).nth(limit - 1),
        ) {
            next = json!(last);
        }
        json_response(200, &json!({"items": items, "nextCursor": next}))
    }

    fn hosted(
        self: &Arc<Self>,
        id: &str,
        reference: &str,
        rest: &str,
        head: &server::Head,
        caller: &Caller,
        stream: &mut dyn Stream,
    ) -> Option<Response> {
        let (route, owner, card) = {
            let reg = self.reg();
            let h = reg.systems.get(id)?;
            (h.route.clone(), h.owner.clone(), h.card.clone())
        };
        if rest.is_empty() && head.method == "DELETE" {
            let allowed = caller.has("heart.fleet") || caller.principal.as_deref() == Some(owner.as_str());
            if caller.principal.is_none() {
                return Some(problem(401, "unauthenticated", "Removing a system needs credentials"));
            }
            if !allowed {
                return Some(problem(
                    403,
                    "insufficient-clearance",
                    "Only the owner or a fleet operator may remove it",
                ));
            }
            let mut reg = self.reg();
            if let Some(h) = reg.systems.remove(id) {
                if let Some(alias) = h.alias {
                    reg.aliases.remove(&alias);
                }
            }
            drop(reg);
            self.core().record("circulation.system.left", "circulation", "info", Some(id), "A system was removed");
            self.save();
            return Some(Response {
                status: 204,
                content_type: "application/json".to_string(),
                headers: Vec::new(),
                body: Vec::new(),
            });
        }
        if head.method == "GET" && (rest.is_empty() || rest == "card") {
            return Some(message_response(&self.view(&card, &card, caller.clearance)));
        }
        let api_path = format!("/heart/v1/{rest}");
        match route {
            Route::Pushed => Some(self.pushed(id, reference, &api_path, head, caller)),
            Route::Socket(path) => self.over_socket(&path, reference, &api_path, head, caller, stream),
            Route::Https(base) => Some(self.over_https(&base, reference, rest, head, caller)),
        }
    }

    /// Serves a pushed system from what it last sent.
    fn pushed(&self, id: &str, reference: &str, api_path: &str, head: &server::Head, caller: &Caller) -> Response {
        let Some(op) = self.operation(&head.method, api_path) else {
            return problem(404, "not-found", "No such operation");
        };
        if op == "receiveMessage" {
            if !caller.has("heart.send") {
                return problem(403, "insufficient-clearance", "Missing scope");
            }
            if let Some(h) = self.reg().systems.get_mut(id) {
                h.received += 1;
            }
            return Response {
                status: 202,
                content_type: "application/json".to_string(),
                headers: Vec::new(),
                body: Vec::new(),
            };
        }
        if SUBSCRIPTION_OPS.contains(&op.as_str()) {
            return self.pushed_subscriptions(id, &op, api_path, head, caller);
        }
        if !PUSHED_READS.contains(&op.as_str()) {
            // A pushed system that holds a command channel is commanded
            // through it; the Gateway relays and never decides (9.3).
            if self.channel_live(id) {
                return self.relay(id, reference, api_path, head, caller);
            }
            return problem(501, "not-implemented", "This system pushes its messages and holds no command channel");
        }
        let reg = self.reg();
        let Some(h) = reg.systems.get(id) else { return problem(404, "not-found", "No such system") };
        let card = &h.card;
        let need = |stream: &str| {
            card["data"]["shares"][stream].as_str().and_then(Level::parse).unwrap_or(Level::Internal)
                <= caller.clearance
        };
        match op.as_str() {
            "getPulse" => match &h.pulse {
                Some(p) => {
                    // How long ago the Gateway received it (RFC 9111 Age), so a
                    // reader judges staleness without the system's clock (5.3).
                    let mut r = message_response(&self.view(card, p, caller.clearance));
                    r.headers.push(("Age".to_string(), (now_ms().saturating_sub(h.pulse_ms) / 1000).to_string()));
                    r
                }
                None => problem(404, "not-found", "No Pulse received yet"),
            },
            "getRhythm" => {
                if !need("rhythm") {
                    return problem(403, "insufficient-clearance", "Reading rhythm needs higher clearance");
                }
                let cursor = head.query.iter().find(|(k, _)| k == "cursor").and_then(|(_, v)| v.parse().ok());
                let (items, next, gap) = h.rhythm.after(cursor, 100);
                let items: Vec<Value> = items.into_iter().map(|m| self.view(card, m, caller.clearance)).collect();
                json_response(200, &json!({"items": items, "nextCursor": next, "gap": gap}))
            }
            "listArrhythmias" => {
                let items: Vec<Value> = h.alerts.values().map(|m| self.view(card, m, caller.clearance)).collect();
                json_response(200, &json!({"items": items, "nextCursor": null}))
            }
            "getArrhythmia" => {
                let wanted = api_path.rsplit('/').next().unwrap_or("");
                match h.alerts.get(wanted) {
                    Some(m) => message_response(&self.view(card, m, caller.clearance)),
                    None => problem(404, "not-found", "No such alert"),
                }
            }
            _ => message_response(&self.view(card, card, caller.clearance)),
        }
    }

    /// A pushed system's message as a reader at `clearance` gets it from the
    /// Gateway, or `None` where such a reader gets nothing.
    fn readable(&self, card: &Value, msg: &Value, clearance: Level) -> Option<Value> {
        if msg["type"] == "heart.rhythm" {
            let need = card["data"]["shares"]["rhythm"].as_str().and_then(Level::parse).unwrap_or(Level::Internal);
            if need > clearance {
                return None;
            }
        }
        Some(self.view(card, msg, clearance))
    }

    /// `/subscriptions` for a pushed system, served by the Gateway on its
    /// behalf (API Standard 9.3, "Limits for pushed systems" rule 2).
    fn pushed_subscriptions(
        &self,
        id: &str,
        op: &str,
        api_path: &str,
        head: &server::Head,
        caller: &Caller,
    ) -> Response {
        let sub = api_path.strip_prefix("/heart/v1/subscriptions").unwrap_or("").trim_matches('/');
        let key = head.headers.get("idempotency-key").map(String::as_str);
        let new_id = self.new_id();
        // A change by an AI or a peer waits for a person, as at a direct
        // system (Part 6, HC 6.2.4(2); API Standard HC 14.5.1(2)): checked
        // first on a copy, so a request that could never run is refused
        // before anyone is asked; the Gateway keeps no allowlist.
        let change = matches!(op, "createSubscription" | "patchSubscriptionsId" | "deleteSubscription");
        if change && !matches!(caller.kind, heart_core::Kind::Human) {
            return self.hold_subscription(id, op, &server::decode(sub), head, key, caller, new_id);
        }
        let answer = {
            let mut reg = self.reg();
            let Some(h) = reg.systems.get_mut(id) else { return problem(404, "not-found", "No such system") };
            h.subs.handle(op, &server::decode(sub), &head.body, key, caller, new_id, now_ms())
        };
        match answer {
            Ok((status, body)) => {
                if op != "listSubscriptions" && op != "getSubscriptionsId" {
                    self.mark();
                }
                if status == 204 {
                    return Response {
                        status,
                        content_type: "application/json".to_string(),
                        headers: Vec::new(),
                        body: Vec::new(),
                    };
                }
                json_response(status, &body)
            }
            Err((status, code, detail)) => problem(status, code, &detail),
        }
    }

    #[allow(clippy::too_many_arguments)]
    fn hold_subscription(
        &self,
        id: &str,
        op: &str,
        sub: &str,
        head: &server::Head,
        key: Option<&str>,
        caller: &Caller,
        new_id: String,
    ) -> Response {
        let trial = {
            let reg = self.reg();
            let Some(h) = reg.systems.get(id) else { return problem(404, "not-found", "No such system") };
            let mut copy = h.subs.clone();
            copy.handle(op, sub, &head.body, key, caller, new_id.clone(), now_ms())
        };
        if let Err((status, code, detail)) = trial {
            return problem(status, code, &detail);
        }
        let aid = self.new_id();
        let now = now_ms();
        let method = match op {
            "createSubscription" => "POST",
            "patchSubscriptionsId" => "PATCH",
            _ => "DELETE",
        };
        let path = if sub.is_empty() {
            "/heart/v1/subscriptions".to_string()
        } else {
            format!("/heart/v1/subscriptions/{sub}")
        };
        let operation = format!("{method} {path}");
        let body: Value = serde_json::from_slice(&head.body).unwrap_or(json!({}));
        let arguments = json!({"system": id, "body": body});
        let approval = fleet::Approval {
            id: aid.clone(),
            fleet: String::new(),
            purpose: "subscription".to_string(),
            status: "awaiting-approval".to_string(),
            risk: "write".to_string(),
            digest: fleet::digest(&self.cfg.gateway.id, &aid, &operation, &arguments),
            operation,
            arguments,
            initiator: json!({"kind": caller.kind.as_str(), "id": caller.principal}),
            created_ms: now,
            updated_ms: now,
            expires_ms: now + 86_400_000,
            decision: None,
            physical: false,
            pending: Some(json!({"system": id, "op": op, "sub": sub, "body": String::from_utf8_lossy(&head.body),
                "key": key, "caller": caller, "newId": new_id})),
        };
        self.reg().approvals.insert(aid.clone(), approval);
        self.save();
        let data = self.reg().approvals.get(&aid).map(|a| a.data(heart_core::time::rfc3339)).unwrap_or_default();
        let mut r = self.fleet_message("heart.action", data, caller.clearance);
        r.status = 202;
        r.headers.push(("Location".to_string(), format!("/heart/v1/actions/{aid}")));
        r
    }

    /// Carries out an approved subscription change as the one who asked.
    fn run_held_subscription(&self, pending: &Value) -> bool {
        let Ok(caller) = serde_json::from_value::<Caller>(pending["caller"].clone()) else { return false };
        let system = pending["system"].as_str().unwrap_or("");
        let answer = {
            let mut reg = self.reg();
            let Some(h) = reg.systems.get_mut(system) else { return false };
            h.subs.handle(
                pending["op"].as_str().unwrap_or(""),
                pending["sub"].as_str().unwrap_or(""),
                pending["body"].as_str().unwrap_or("").as_bytes(),
                pending["key"].as_str(),
                &caller,
                pending["newId"].as_str().unwrap_or("").to_string(),
                now_ms(),
            )
        };
        self.mark();
        answer.is_ok()
    }

    /// Starts the CloudEvents handshake for new subscriptions of pushed
    /// systems. Nothing is delivered before it succeeds (8.1 rule 1).
    fn handshakes(self: &Arc<Self>) {
        let pending: Vec<(String, String, String)> = {
            let validating = self.validating.lock().unwrap_or_else(|e| e.into_inner());
            self.reg()
                .systems
                .values()
                .filter(|h| h.route == Route::Pushed)
                .flat_map(|h| h.subs.pending(&validating).into_iter().map(|(id, sink)| (h.id.clone(), id, sink)))
                .collect()
        };
        for (system, id, sink) in pending {
            self.validating.lock().unwrap_or_else(|e| e.into_inner()).insert(id.clone());
            let gw = self.clone();
            std::thread::spawn(move || {
                let ok = gw.sender.validate(&sink, &gw.cfg.gateway.instance);
                if !ok {
                    eprintln!("heartd: webhook handshake failed for {sink}");
                }
                gw.set_sub_status(&system, &id, if ok { "active" } else { "suspended" });
                gw.validating.lock().unwrap_or_else(|e| e.into_inner()).remove(&id);
            });
        }
    }

    /// True while a pushed system's subscription is still active.
    fn sub_active(&self, system: &str, id: &str) -> bool {
        self.reg().systems.get(system).is_some_and(|h| h.subs.is_active(id))
    }

    fn set_sub_status(&self, system: &str, id: &str, status: &str) {
        let changed = self.reg().systems.get_mut(system).is_some_and(|h| h.subs.set_status(id, status));
        if changed {
            self.mark();
        }
    }

    fn forward_headers(&self, head: &server::Head, caller: &Caller) -> Vec<(String, String)> {
        let mut out = Vec::new();
        for name in ["content-type", "accept", "idempotency-key", "last-event-id", "heart-version"] {
            if let Some(v) = head.headers.get(name) {
                out.push((name.to_string(), v.clone()));
            }
        }
        // Set from the verified caller only. Anything a client sent under
        // these names was never read.
        if let Some(p) = &caller.principal {
            out.push(("Heart-Principal".to_string(), p.clone()));
            out.push(("Heart-Clearance".to_string(), caller.clearance.as_str().to_string()));
            out.push(("Heart-Scopes".to_string(), caller.scopes.join(" ")));
            out.push(("Heart-Caller".to_string(), caller.kind.as_str().to_string()));
        }
        out
    }

    fn over_socket(
        &self,
        path: &PathBuf,
        reference: &str,
        api_path: &str,
        head: &server::Head,
        caller: &Caller,
        client: &mut dyn Stream,
    ) -> Option<Response> {
        let Ok(mut upstream) = UnixStream::connect(path) else {
            return Some(problem(503, "system-unreachable", "The system did not answer"));
        };
        let _ = upstream.set_read_timeout(Some(Duration::from_secs(70)));
        let _ = upstream.set_write_timeout(Some(Duration::from_secs(10)));
        let query: Vec<String> = head.query.iter().map(|(k, v)| format!("{}={}", encode(k), encode(v))).collect();
        let target = if query.is_empty() { api_path.to_string() } else { format!("{api_path}?{}", query.join("&")) };
        let mut request = format!(
            "{} {target} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Length: {}\r\n",
            head.method,
            head.body.len()
        );
        for (k, v) in self.forward_headers(head, caller) {
            if !v.contains(['\r', '\n']) {
                request.push_str(&format!("{k}: {v}\r\n"));
            }
        }
        request.push_str("\r\n");
        if upstream.write_all(request.as_bytes()).and_then(|()| upstream.write_all(&head.body)).is_err() {
            return Some(problem(503, "system-unreachable", "The system did not answer"));
        }
        let streaming = head.headers.get("accept").is_some_and(|a| a.contains("text/event-stream"));
        if streaming {
            // Live Rhythm: relay the stream as it arrives.
            let mut buffer = [0u8; 8192];
            while let Ok(n) = upstream.read(&mut buffer) {
                if n == 0 || client.write_all(&buffer[..n]).and_then(|()| client.flush()).is_err() {
                    break;
                }
            }
            return None;
        }
        let mut raw = Vec::new();
        if (&mut upstream).take(MAX_REPLY).read_to_end(&mut raw).is_err() {
            return Some(problem(504, "system-unreachable", "The system did not answer in time"));
        }
        Some(parse_reply(&raw, reference))
    }

    fn over_https(&self, base: &str, reference: &str, rest: &str, head: &server::Head, caller: &Caller) -> Response {
        let mut url = format!("{}/{rest}", base.trim_end_matches('/'));
        if !head.query.is_empty() {
            let q: Vec<String> = head.query.iter().map(|(k, v)| format!("{}={}", encode(k), encode(v))).collect();
            url = format!("{url}?{}", q.join("&"));
        }
        let mut call = self.agent.request(&head.method, &url).timeout(Duration::from_secs(10));
        // The caller's own token is never passed on: a hosted system chose
        // its own address, so it could capture and replay it. Instead the
        // Gateway vouches for the caller with headers it signs (API 9.3).
        let headers = self.forward_headers(head, caller);
        for (k, v) in &headers {
            call = call.set(k, v);
        }
        if caller.principal.is_some() {
            // Signed over the target URI exactly as it is sent (HC 4.9.4(1)).
            let Ok(sent) = call.request_url() else {
                return problem(502, "system-unreachable", "The system's address is not a valid URL");
            };
            let mut uri = sent.as_url().clone();
            uri.set_fragment(None);
            let (input, signature) =
                crypto::sign_caller_headers(&self.identity, &head.method, uri.as_str(), &headers, now_sec());
            call = call.set("Signature-Input", &input).set("Signature", &signature);
        }
        let reply = if head.body.is_empty() { call.call() } else { call.send_bytes(&head.body) };
        let reply = match reply {
            Ok(r) | Err(ureq::Error::Status(_, r)) => r,
            Err(_) => return problem(503, "system-unreachable", "The system did not answer"),
        };
        let status = reply.status();
        let content_type = reply.content_type().to_string();
        let mut headers = vec![("Heart-Version".to_string(), "1.1".to_string())];
        if let Some(location) = reply.header("location") {
            headers.push(("Location".to_string(), relocate(location, reference)));
        }
        let mut body = Vec::new();
        let _ = reply.into_reader().take(MAX_REPLY).read_to_end(&mut body);
        Response { status, content_type, headers, body }
    }

    /// Joining, and messages a hosted system pushes about itself.
    fn receive(&self, head: &server::Head, caller: &Caller) -> Option<Response> {
        let msg: Value = serde_json::from_slice(&head.body).ok()?;
        let kind = msg["type"].as_str()?.to_string();
        let source = msg["source"].as_str()?.to_string();
        let system = source.strip_prefix("/heart/")?.split('/').next()?.to_string();
        if system == self.cfg.gateway.id {
            return None;
        }
        let known = self.reg().systems.contains_key(&system);
        if kind != "heart.card" && !known {
            return None; // A message to the Gateway itself.
        }
        let Some(principal) = caller.principal.clone() else {
            return Some(problem(401, "unauthenticated", "Joining needs credentials"));
        };
        if !caller.has("heart.send") {
            return Some(problem(403, "insufficient-clearance", "Missing scope heart.send"));
        }
        if msg["specversion"] != "1.0" || msg["id"].as_str().is_none() {
            return Some(problem(400, "invalid-request", "Not a CloudEvent"));
        }
        if kind == "heart.card" {
            return Some(self.join(&system, &principal, msg));
        }
        let mut reg = self.reg();
        let h = reg.systems.get_mut(&system)?;
        if h.owner != principal {
            return Some(problem(403, "insufficient-clearance", "Only the system's owner may send as it"));
        }
        let pushed = h.route == Route::Pushed;
        // The answer to a command sent on the channel goes to its caller.
        if kind == "heart.reply" {
            drop(reg);
            if let Some(cmd) = msg["data"]["command"].as_str() {
                let mut chan = self.channels();
                if chan.results.len() < 4096 {
                    chan.results.insert(format!("{system} {cmd}"), msg["data"].clone());
                }
                self.chan_cv.notify_all();
            }
            return Some(Response {
                status: 202,
                content_type: "application/json".to_string(),
                headers: Vec::new(),
                body: Vec::new(),
            });
        }
        let key = format!("{source} {}", msg["id"].as_str().unwrap_or(""));
        if !h.seen.contains(&key) {
            if h.seen.len() >= 256 {
                h.seen.pop_front();
            }
            h.seen.push_back(key);
            match kind.as_str() {
                "heart.pulse" => {
                    h.pulse = Some(msg.clone());
                    h.pulse_ms = now_ms();
                }
                "heart.rhythm" => {
                    let severity = msg["data"]["severity"].as_str().unwrap_or("info").to_string();
                    h.rhythm.push(&severity, msg.clone());
                }
                "heart.arrhythmia" => {
                    if let Some(alert) = msg["data"]["id"].as_str().map(str::to_string) {
                        if h.alerts.len() >= 256 && !h.alerts.contains_key(&alert) {
                            let oldest = h.alerts.keys().next().cloned();
                            if let Some(o) = oldest {
                                h.alerts.remove(&o);
                            }
                        }
                        h.alerts.insert(alert, msg.clone());
                    }
                }
                _ => {}
            }
            // Subscribers of a pushed system get each new message as a
            // reader at their clearance would (8.1 rule 2, 9.3 rule 5).
            let targets =
                if pushed { h.subs.deliveries(&msg, |level| self.readable(&h.card, &msg, level)) } else { Vec::new() };
            drop(reg);
            for (sub, sink, message) in targets {
                if self.outbox.try_send((system.clone(), sub, sink, message)).is_err() {
                    eprintln!("heartd: webhook queue full, a delivery for {system} was dropped");
                }
            }
            self.mark();
        } else {
            drop(reg);
        }
        // A long poll: the push waits for commands (9.3).
        if let Some(wait) = channel::wait_sec(head.headers.get("prefer")).filter(|_| pushed) {
            return Some(self.poll(&system, wait));
        }
        Some(Response {
            status: 202,
            content_type: "application/json".to_string(),
            headers: Vec::new(),
            body: Vec::new(),
        })
    }

    fn channels(&self) -> MutexGuard<'_, Channels> {
        self.chan.lock().unwrap_or_else(|e| e.into_inner())
    }

    fn channel_live(&self, system: &str) -> bool {
        self.channels().polled_ms.get(system).is_some_and(|t| now_ms().saturating_sub(*t) <= CHANNEL_LIVE_MS)
    }

    /// Answers a pushed system's long poll with the commands waiting for it,
    /// at once if there are any, or when one arrives within `wait` seconds.
    fn poll(&self, system: &str, wait: u64) -> Response {
        let until = now_ms() + wait * 1000;
        let mut chan = self.channels();
        loop {
            chan.polled_ms.insert(system.to_string(), now_ms());
            let now_s = now_sec();
            let queue = chan.queue.entry(system.to_string()).or_default();
            queue.retain(|c| c["exp"].as_u64().is_some_and(|e| e > now_s));
            if !queue.is_empty() || now_ms() >= until {
                let commands: Vec<Value> = queue.drain(..queue.len().min(16)).collect();
                if commands.is_empty() {
                    return Response {
                        status: 202,
                        content_type: "application/json".to_string(),
                        headers: Vec::new(),
                        body: Vec::new(),
                    };
                }
                return json_response(200, &json!({"commands": commands}));
            }
            let left = Duration::from_millis(until.saturating_sub(now_ms()).min(1000));
            chan = self.chan_cv.wait_timeout(chan, left).map_or_else(|e| e.into_inner().0, |r| r.0);
        }
    }

    /// Sends one request to a pushed system over its command channel, signed
    /// with the Gateway's key, and waits for the answer.
    fn relay(&self, system: &str, reference: &str, api_path: &str, head: &server::Head, caller: &Caller) -> Response {
        let body = if head.body.is_empty() {
            Value::Null
        } else {
            match serde_json::from_slice::<Value>(&head.body) {
                Ok(v) => v,
                Err(_) => return problem(400, "invalid-request", "Body is not valid JSON"),
            }
        };
        let id = self.new_id();
        let key = head.headers.get("idempotency-key").map(String::as_str);
        let cmd = channel::command(
            &self.identity,
            &id,
            system,
            &head.method,
            api_path,
            &head.query,
            body,
            key,
            caller,
            now_sec(),
        );
        {
            let mut chan = self.channels();
            let queue = chan.queue.entry(system.to_string()).or_default();
            if queue.len() >= 64 {
                return problem(503, "system-unreachable", "Too many commands wait for this system");
            }
            queue.push_back(cmd);
            self.chan_cv.notify_all();
        }
        let wanted = format!("{system} {id}");
        let until = now_ms() + CHANNEL_REPLY_MS;
        let mut chan = self.channels();
        loop {
            if let Some(reply) = chan.results.remove(&wanted) {
                drop(chan);
                return self.reply_response(&reply, reference);
            }
            if now_ms() >= until {
                if let Some(q) = chan.queue.get_mut(system) {
                    q.retain(|c| c["id"] != id.as_str());
                }
                return problem(504, "system-unreachable", "The system did not answer on its command channel in time");
            }
            let left = Duration::from_millis(until.saturating_sub(now_ms()).min(1000));
            chan = self.chan_cv.wait_timeout(chan, left).map_or_else(|e| e.into_inner().0, |r| r.0);
        }
    }

    /// A `heart.reply` from a pushed system, as the HTTP answer it stands for.
    fn reply_response(&self, reply: &Value, reference: &str) -> Response {
        let status = reply["status"]
            .as_u64()
            .and_then(|s| u16::try_from(s).ok())
            .filter(|s| (100..600).contains(s))
            .unwrap_or(502);
        let content_type = reply["headers"]["content-type"].as_str().unwrap_or("application/json").to_string();
        let mut headers = vec![("Heart-Version".to_string(), "1.1".to_string())];
        if let Some(l) = reply["headers"]["location"].as_str() {
            headers.push(("Location".to_string(), relocate(l, reference)));
        }
        let body = match &reply["body"] {
            Value::Null => Vec::new(),
            b => b.to_string().into_bytes(),
        };
        Response { status, content_type, headers, body }
    }

    fn join(&self, system: &str, principal: &str, card: Value) -> Response {
        let data = &card["data"];
        if data["system"]["id"].as_str() != Some(system) {
            return problem(400, "invalid-request", "The Card's system ID must match its source");
        }
        // Connected and Full systems have an identity key and must sign the
        // Card they join with (API Standard 10.1). The key is pinned.
        let key = match card["heartcardjws"].as_str() {
            Some(jws) => match crypto::open_attached(jws) {
                Some((payload, thumb))
                    if serde_json::from_slice::<Value>(&payload).ok().as_ref() == Some(data)
                        && data["identity"]["thumbprint"].as_str() == Some(thumb.as_str()) =>
                {
                    Some(thumb)
                }
                _ => return problem(403, "signature-invalid", "The Card's signature does not check out"),
            },
            None if data["featureSet"].as_str().or_else(|| data["level"].as_str()) == Some("basic") => None,
            None => return problem(403, "signature-required", "A Connected or Full system must sign its Card"),
        };
        let alias = data["system"]["alias"].as_str().map(str::to_string);
        if alias.as_ref().is_some_and(|a| a.contains('.') || a.is_empty() || a.len() > 63) {
            return problem(400, "invalid-request", "Bad alias");
        }
        let route = match (data["endpoints"]["socket"].as_str(), data["endpoints"]["api"].as_str()) {
            (Some(socket), _) => {
                let path = PathBuf::from(socket);
                let inside = path.starts_with(&self.cfg.gateway.socket_dir)
                    && !path.components().any(|c| matches!(c, Component::ParentDir));
                if !inside {
                    return problem(403, "valve-blocked", "Sockets must be inside the Gateway's socket directory");
                }
                Route::Socket(path)
            }
            (None, Some(api)) if api.starts_with("https://") => {
                if !webhooks::url_allowed(api, self.cfg.gateway.allow_private_routes) {
                    return problem(403, "valve-blocked", "That address may not be routed to");
                }
                Route::Https(api.to_string())
            }
            _ => Route::Pushed,
        };
        let mut reg = self.reg();
        let mut moved = false;
        if let Some(existing) = reg.systems.get(system) {
            if existing.owner != principal {
                return problem(409, "conflict", "This system ID belongs to another sender");
            }
            if existing.key.is_some() && existing.key != key {
                // A valid rotation statement from the pinned key moves the pin,
                // and nothing else does (API Standard 10.1 rule 7, 9.3 rule 3).
                let follows = match (card["heartkeyrotation"].as_str(), existing.key.as_deref(), key.as_deref()) {
                    (Some(s), Some(pinned), Some(new)) => {
                        crypto::follow_rotation(s, system, pinned).as_deref() == Some(new)
                    }
                    _ => false,
                };
                if !follows {
                    return problem(409, "identity-changed", "This system joined with a different identity key");
                }
                moved = true;
            }
        } else if reg.systems.len() >= self.cfg.gateway.max_systems {
            return problem(409, "conflict", "The Gateway is full");
        }
        if let Some(a) = &alias {
            if reg.aliases.get(a).is_some_and(|owner| owner != system) {
                return problem(409, "conflict", "This alias is taken");
            }
        }
        let new = !reg.systems.contains_key(system);
        let capacity = self.cfg.gateway.rhythm_per_system;
        let entry = reg.systems.entry(system.to_string()).or_insert_with(|| Hosted {
            id: system.to_string(),
            alias: None,
            owner: principal.to_string(),
            card: Value::Null,
            route: Route::Pushed,
            pulse: None,
            pulse_ms: now_ms(),
            rhythm: BoundedLog::new(capacity),
            alerts: BTreeMap::new(),
            seen: VecDeque::new(),
            flat: false,
            received: 0,
            key: None,
            subs: Subs::default(),
        });
        if entry.key.is_none() || moved {
            entry.key.clone_from(&key);
        }
        let old_alias = entry.alias.replace(alias.clone().unwrap_or_default()).filter(|a| !a.is_empty());
        if alias.is_none() {
            entry.alias = None;
        }
        entry.card = card;
        entry.route = route;
        if let Some(old) = old_alias {
            reg.aliases.remove(&old);
        }
        if let Some(a) = alias {
            reg.aliases.insert(a, system.to_string());
        }
        drop(reg);
        if moved {
            self.core().record(
                "circulation.system.key-rotated",
                "circulation",
                "info",
                Some(system),
                "A system moved to its new identity key",
            );
        }
        if new {
            self.core().record(
                "circulation.system.joined",
                "circulation",
                "info",
                Some(system),
                "A system joined the Gateway",
            );
        }
        // Saved by the next tick, within half a second, so a burst of joins
        // costs one write rather than one per system.
        self.mark();
        Response { status: 202, content_type: "application/json".to_string(), headers: Vec::new(), body: Vec::new() }
    }

    /// Flatline checks, live polling of routed systems, and saving.
    fn tick(self: &Arc<Self>) {
        self.core().tick(now_ms());
        self.fleet_tick();
        self.handshakes();
        let systems: Vec<(String, Route, u64, u64, u64, bool)> = self
            .reg()
            .systems
            .values()
            .map(|h| {
                let interval = h
                    .pulse
                    .as_ref()
                    .and_then(|p| p["data"]["intervalSec"].as_u64())
                    .or_else(|| h.card["data"]["pulse"]["intervalSec"].as_u64())
                    .unwrap_or(60);
                // A planned silence the newest Pulse announced (API Standard 5.3).
                let sleep = h.pulse.as_ref().and_then(|p| p["data"]["sleepSec"].as_u64()).unwrap_or(0).min(604_800);
                (h.id.clone(), h.route.clone(), interval * 1000, sleep * 1000, h.pulse_ms, h.flat)
            })
            .collect();
        let now = now_ms();
        for (id, route, interval, sleep, last, flat) in systems {
            let mut last = last;
            if route != Route::Pushed && now.saturating_sub(last) >= interval.max(sleep) && self.probe(&route) {
                last = now;
                if let Some(h) = self.reg().systems.get_mut(&id) {
                    h.pulse_ms = now;
                }
            }
            // Counted from when the Gateway received the Pulse, never from the
            // Pulse's own time: after a planned silence, the sleep and a grace
            // of the usual three intervals or a tenth of the sleep, whichever
            // is longer (API Standard 5.3).
            let quiet = if sleep > 0 { sleep + (3 * interval).max(sleep / 10) } else { 3 * interval };
            let silent = now.saturating_sub(last) > quiet;
            if silent && !flat {
                self.core().raise("system.flatline", "warning", Some(&id), Some(&format!("No Pulse from {id}")));
                if let Some(h) = self.reg().systems.get_mut(&id) {
                    h.flat = true;
                }
            } else if !silent && flat {
                self.core().recovered(&id);
                if let Some(h) = self.reg().systems.get_mut(&id) {
                    h.flat = false;
                }
            }
        }
        let changed = std::mem::take(&mut *self.dirty.lock().unwrap_or_else(|e| e.into_inner()));
        let core_changed = self.core().take_dirty();
        let _ = self.core().take_outbox();
        if changed || core_changed {
            self.save();
        }
    }

    fn probe(&self, route: &Route) -> bool {
        match route {
            Route::Socket(path) => UnixStream::connect(path).is_ok_and(|mut s| {
                let _ = s.set_read_timeout(Some(Duration::from_secs(2)));
                let ok = s
                    .write_all(b"GET /heart/v1/pulse HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
                    .is_ok();
                let mut head = [0u8; 12];
                ok && s.read_exact(&mut head).is_ok() && head.starts_with(b"HTTP/1.1 200")
            }),
            Route::Https(base) => self
                .agent
                .get(&format!("{}/pulse", base.trim_end_matches('/')))
                .timeout(Duration::from_secs(2))
                .call()
                .is_ok(),
            Route::Pushed => false,
        }
    }
}

impl Service for Gateway {
    fn handle(self: &Arc<Self>, mut stream: Box<dyn Stream>, peer: &str, _trusted: bool) {
        let head = match read_request(&mut *stream, self.cfg.server.max_body_bytes) {
            Ok(Some(h)) => h,
            Ok(None) => return,
            Err(status) => {
                return write_response(&mut *stream, &problem(status, "invalid-request", "Malformed request"))
            }
        };
        let cors = self.cors(&head.headers);
        if head.method == "OPTIONS" {
            let mut r = Response {
                status: if cors.is_empty() { 403 } else { 204 },
                content_type: "text/plain".to_string(),
                headers: cors,
                body: Vec::new(),
            };
            if r.status == 204 {
                r.headers.push(("Access-Control-Allow-Methods".to_string(), "GET, POST, DELETE".to_string()));
                r.headers.push((
                    "Access-Control-Allow-Headers".to_string(),
                    "Authorization, Content-Type, Idempotency-Key, Heart-Version".to_string(),
                ));
                r.headers.push(("Access-Control-Max-Age".to_string(), "600".to_string()));
            }
            return write_response(&mut *stream, &r);
        }
        if head.method == "GET" && head.path == "/.well-known/heart-jwks.json" {
            let body = json!({"keys": [self.identity.jwk()]}).to_string().into_bytes();
            let r = Response { status: 200, content_type: "application/json".to_string(), headers: cors, body };
            return write_response(&mut *stream, &r);
        }
        // The Gateway never trusts caller headers: only credentials count.
        let Some(verified) = self.auth.caller(&head.headers, &head.method, &head.path, now_sec()) else {
            return write_response(&mut *stream, &problem(401, "unauthenticated", "Credentials are invalid"));
        };
        let local = peer == "unix" || server::is_loopback(peer);
        if verified.caller.principal.is_some() && !verified.bound && !local {
            return write_response(
                &mut *stream,
                &problem(401, "token-not-bound", "Over a network, tokens must be bound with DPoP"),
            );
        }
        let caller = verified.caller;
        let key = caller.principal.clone().unwrap_or_else(|| peer.to_string());
        if !self.limiter.allow(&key) {
            let mut r = problem(429, "rate-limited", "Too many requests");
            r.headers.push(("Retry-After".to_string(), "1".to_string()));
            return write_response(&mut *stream, &r);
        }
        if head.headers.get("heart-version").is_some_and(|v| !v.starts_with("1.")) {
            return write_response(&mut *stream, &problem(400, "unsupported-version", "This Gateway speaks 1.x"));
        }
        let is_card =
            head.method == "GET" && matches!(head.path.as_str(), "/.well-known/heart-card.json" | "/heart/v1/card");
        if let Some(mut response) = self.route(&head, &caller, &mut *stream) {
            if is_card && response.status == 200 {
                response.headers.push(("Heart-Card-Signature".to_string(), self.identity.detached(&response.body)));
            }
            response.headers.extend(cors);
            if !response.headers.iter().any(|(k, _)| k.eq_ignore_ascii_case("heart-version")) {
                response.headers.push(("Heart-Version".to_string(), "1.1".to_string()));
            }
            write_response(&mut *stream, &response);
        }
    }
}

fn parse_reply(raw: &[u8], reference: &str) -> Response {
    let mut headers = [httparse::EMPTY_HEADER; 32];
    let mut reply = httparse::Response::new(&mut headers);
    let Ok(httparse::Status::Complete(end)) = reply.parse(raw) else {
        return problem(502, "system-unreachable", "The system sent a malformed reply");
    };
    let mut out = Response {
        status: reply.code.unwrap_or(502),
        content_type: "application/json".to_string(),
        headers: Vec::new(),
        body: raw[end..].to_vec(),
    };
    for h in reply.headers.iter() {
        let value = String::from_utf8_lossy(h.value).into_owned();
        match h.name.to_ascii_lowercase().as_str() {
            "content-type" => out.content_type = value,
            "location" => out.headers.push(("Location".to_string(), relocate(&value, reference))),
            "retry-after" | "heart-version" => out.headers.push((h.name.to_string(), value)),
            _ => {}
        }
    }
    out
}

/// Rewrites a system's own path into its path at the Gateway.
fn relocate(location: &str, reference: &str) -> String {
    match location.strip_prefix("/heart/v1/") {
        Some(rest) => format!("/heart/v1/systems/{reference}/{rest}"),
        None => location.to_string(),
    }
}

fn encode(s: &str) -> String {
    s.bytes()
        .map(|b| match b {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'.' | b'_' | b'~' => (b as char).to_string(),
            _ => format!("%{b:02X}"),
        })
        .collect()
}

// ---------------------------------------------------------------------------------------------- fleet commands
// API Standard 13.3 and Part 6, Section 8: one operation to many systems, in
// stages, with a failure limit; anything that is not `read` is approved by a
// person at the Gateway, with proof of presence, and so is every resume.
impl Gateway {
    fn new_id(&self) -> String {
        let mut b = [0u8; 16];
        let _ = getrandom::getrandom(&mut b);
        b[6] = (b[6] & 0x0f) | 0x40;
        b[8] = (b[8] & 0x3f) | 0x80;
        let h: String = b.iter().map(|x| format!("{x:02x}")).collect();
        format!("{}-{}-{}-{}-{}", &h[0..8], &h[8..12], &h[12..16], &h[16..20], &h[20..32])
    }

    fn fleet_message(&self, kind: &str, data: Value, clearance: Level) -> Response {
        let msg = self.core().message(kind, data, now_ms());
        message_response(&view_message(&self.table, &json!({}), &msg, clearance))
    }

    fn fleet_route(&self, head: &server::Head, caller: &Caller) -> Option<Response> {
        let path = head.path.as_str();
        // A Gateway Action that holds a fleet command for approval.
        if let Some(rest) = path.strip_prefix("/heart/v1/actions/") {
            let (id, tail) = rest.split_once('/').unwrap_or((rest, ""));
            if !self.reg().approvals.contains_key(id) {
                return None;
            }
            return Some(match (head.method.as_str(), tail) {
                ("GET", "") => self.approval_view(id, caller),
                ("POST", "decision") => self.fleet_decide(id, head, caller),
                _ => problem(404, "not-found", "No such operation"),
            });
        }
        let rest = path.strip_prefix("/heart/v1/fleet/commands")?;
        if caller.principal.is_none() {
            return Some(problem(401, "unauthenticated", "Fleet commands need credentials"));
        }
        if !caller.has("heart.fleet") {
            return Some(problem(403, "insufficient-clearance", "Missing scope heart.fleet"));
        }
        let parts: Vec<&str> = rest.split('/').filter(|s| !s.is_empty()).collect();
        Some(match (head.method.as_str(), parts.as_slice()) {
            ("GET", []) => {
                let reg = self.reg();
                let mut cmds: Vec<&fleet::Command> = reg.fleet.values().collect();
                cmds.sort_by_key(|c| std::cmp::Reverse(c.created_ms));
                let data: Vec<Value> = cmds.iter().take(100).map(|c| c.data(heart_core::time::rfc3339)).collect();
                drop(reg);
                let items: Vec<Value> = data
                    .into_iter()
                    .map(|d| {
                        let msg = self.core().message("heart.fleet", d, now_ms());
                        view_message(&self.table, &json!({}), &msg, caller.clearance)
                    })
                    .collect();
                json_response(200, &json!({"items": items, "nextCursor": null}))
            }
            ("POST", []) => self.fleet_create(head, caller),
            ("GET", [id]) => match self.reg().fleet.get(*id).map(|c| c.data(heart_core::time::rfc3339)) {
                Some(d) => self.fleet_message("heart.fleet", d, caller.clearance),
                None => problem(404, "not-found", "No such fleet command"),
            },
            ("POST", [id, control]) => self.fleet_control(id, control, head, caller),
            _ => problem(404, "not-found", "No such operation"),
        })
    }

    fn fleet_create(&self, head: &server::Head, caller: &Caller) -> Response {
        let Ok(body) = serde_json::from_slice::<Value>(&head.body) else {
            return problem(400, "invalid-request", "Body is not valid JSON");
        };
        let (selector, operation, asked) = match fleet::check(&body) {
            Ok(x) => x,
            Err(e) => return problem(400, "invalid-request", &e),
        };
        let method = operation["method"].as_str().unwrap_or("GET").to_string();
        let Some(op_id) = self.operation(&method, operation["path"].as_str().unwrap_or("")) else {
            return problem(400, "invalid-request", "operation is not a HEART operation");
        };
        let targets: Vec<String> = {
            let reg = self.reg();
            reg.systems
                .values()
                .filter(|h| {
                    let status = h.pulse.as_ref().and_then(|p| p["data"]["status"].as_str());
                    fleet::matches(&selector, &h.id, h.alias.as_deref(), &h.card["data"], status)
                })
                .map(|h| h.id.clone())
                .collect()
        };
        if targets.is_empty() {
            return problem(422, "out-of-range", "No hosted system matches the selector");
        }
        let rollout = match fleet::rollout(&asked, targets.len()) {
            Ok(r) => r,
            Err(e) => return problem(400, "invalid-request", &e),
        };
        let now = now_ms();
        let read = method == "GET";
        let id = self.new_id();
        // One approval for every system: the person proves presence for the
        // fleet digest, which names the exact targets (API Standard 13.3).
        let physical = body["physical"] == true;
        let (approved, digest) = fleet::approved(&id, &operation, physical, &selector, &targets, &rollout);
        let mut cmd = fleet::Command {
            id: id.clone(),
            status: if read { "running" } else { "awaiting-approval" }.to_string(),
            selector,
            operation,
            rollout,
            asked_rollout: asked,
            targets,
            results: BTreeMap::new(),
            next: 0,
            next_stage_ms: now,
            caller: caller.clone(),
            read,
            action: None,
            failures_base: 0,
            paused_by: None,
            resumed_by: None,
            cancelled_by: None,
            created_ms: now,
            fleet: if read { Value::Null } else { approved.clone() },
            digest: if read { String::new() } else { digest.clone() },
            approved_by: None,
        };
        if !read {
            let action = self.new_approval(
                &id,
                "start",
                "POST /heart/v1/fleet/commands",
                approved,
                caller,
                Some((digest, physical)),
            );
            cmd.action = Some(action);
        }
        let summary = format!("Fleet command {op_id} for {} systems", cmd.targets.len());
        let data = cmd.data(heart_core::time::rfc3339);
        self.reg().fleet.insert(id.clone(), cmd);
        self.core().record("circulation.fleet.created", "circulation", "warning", None, &summary);
        self.save();
        let mut r = self.fleet_message("heart.fleet", data, caller.clearance);
        r.status = 202;
        r.headers.push(("Location".to_string(), format!("/heart/v1/fleet/commands/{id}")));
        r
    }

    fn new_approval(
        &self,
        fleet_id: &str,
        purpose: &str,
        operation: &str,
        arguments: Value,
        caller: &Caller,
        fleet_digest: Option<(String, bool)>,
    ) -> String {
        let id = self.new_id();
        let now = now_ms();
        // Starting a fleet command is approved over the fleet digest; a
        // resume over the Gateway Action's own digest (6.3).
        let (digest, physical) =
            fleet_digest.unwrap_or_else(|| (fleet::digest(&self.cfg.gateway.id, &id, operation, &arguments), false));
        let approval = fleet::Approval {
            id: id.clone(),
            fleet: fleet_id.to_string(),
            purpose: purpose.to_string(),
            status: "awaiting-approval".to_string(),
            risk: "destructive".to_string(),
            operation: operation.to_string(),
            arguments,
            digest,
            initiator: json!({"kind": caller.kind.as_str(), "id": caller.principal}),
            created_ms: now,
            updated_ms: now,
            expires_ms: now + 86_400_000,
            decision: None,
            physical,
            pending: None,
        };
        self.reg().approvals.insert(id.clone(), approval);
        id
    }

    fn approval_view(&self, id: &str, caller: &Caller) -> Response {
        if caller.principal.is_none() {
            return problem(401, "unauthenticated", "Actions need credentials");
        }
        self.expire_approvals();
        match self.reg().approvals.get(id).map(|a| a.data(heart_core::time::rfc3339)) {
            Some(d) => self.fleet_message("heart.action", d, caller.clearance),
            None => problem(404, "not-found", "No such action"),
        }
    }

    fn expire_approvals(&self) {
        let now = now_ms();
        let mut reg = self.reg();
        let expired: Vec<(String, String, String)> = reg
            .approvals
            .values()
            .filter(|a| a.status == "awaiting-approval" && now >= a.expires_ms)
            .map(|a| (a.id.clone(), a.fleet.clone(), a.purpose.clone()))
            .collect();
        for (aid, fid, purpose) in expired {
            if let Some(a) = reg.approvals.get_mut(&aid) {
                a.status = "expired".to_string();
                a.updated_ms = now;
            }
            if let Some(c) = reg.fleet.get_mut(&fid) {
                c.action = None;
                if purpose == "start" {
                    c.status = "cancelled".to_string();
                    c.cancelled_by = Some("expired".to_string());
                }
            }
        }
    }

    /// A person's decision on a Gateway Action (API Standard 6.3).
    fn fleet_decide(&self, id: &str, head: &server::Head, caller: &Caller) -> Response {
        if caller.principal.is_none() {
            return problem(401, "unauthenticated", "Deciding needs credentials");
        }
        if !caller.has("heart.approve") {
            return problem(403, "insufficient-clearance", "Missing scope heart.approve");
        }
        let Ok(body) = serde_json::from_slice::<Value>(&head.body) else {
            return problem(400, "invalid-request", "Body is not valid JSON");
        };
        let decision = body["decision"].as_str().unwrap_or("");
        if !matches!(decision, "approve" | "deny" | "cancel") {
            return problem(400, "invalid-request", "decision must be approve, deny or cancel");
        }
        self.expire_approvals();
        let Some(a) = self.reg().approvals.get(id).cloned() else {
            return problem(404, "not-found", "No such action");
        };
        if a.status != "awaiting-approval" {
            return problem(409, "conflict", "This action is not awaiting a decision");
        }
        if decision != "cancel" && caller.kind != heart_core::Kind::Human {
            return problem(403, "capability-not-allowed", "Only a human may decide");
        }
        // The approver is never the initiator, whatever its kind (API Standard 6.3).
        if decision == "approve"
            && a.initiator["id"].is_string()
            && a.initiator["id"].as_str() == caller.principal.as_deref()
        {
            return problem(403, "capability-not-allowed", "The approver must not be the initiator");
        }
        if decision == "approve" {
            let proved = match (&self.presence, body.get("presence")) {
                (Some(p), Some(proof)) => match p.verify(proof, caller.principal.as_deref(), &[]) {
                    Ok((d, _)) => d,
                    Err(why) => return problem(403, "presence-invalid", why),
                },
                _ => String::new(),
            };
            if proved != a.digest {
                return problem(403, "presence-required", "Approving needs proof of presence for this action's digest");
            }
        }
        let now = now_ms();
        let by = caller.principal.clone().unwrap_or_default();
        // A held subscription change runs once approved; its result is the Action's.
        let held_ok = match (&a.pending, decision) {
            (Some(p), "approve") => Some(self.run_held_subscription(p)),
            _ => None,
        };
        {
            let mut reg = self.reg();
            let status = match decision {
                "approve" if held_ok == Some(false) => "failed",
                "approve" => "succeeded",
                "deny" => "denied",
                _ => "cancelled",
            };
            if let Some(x) = reg.approvals.get_mut(id) {
                x.status = status.to_string();
                x.updated_ms = now;
                x.decision = Some(json!({"decision": decision, "at": heart_core::time::rfc3339(now), "by": by,
                    "presenceMethod": if decision == "approve" { json!("webauthn") } else { Value::Null }}));
                if decision != "approve" {
                    x.decision.as_mut().map(|d| d.as_object_mut().map(|m| m.remove("presenceMethod")));
                }
            }
            if let Some(c) = reg.fleet.get_mut(&a.fleet) {
                c.action = None;
                match (decision, a.purpose.as_str()) {
                    ("approve", "start") if c.status == "awaiting-approval" => {
                        c.status = "running".to_string();
                        c.next_stage_ms = now;
                        c.approved_by = Some(by.clone());
                    }
                    ("approve", "resume") if c.status == "paused" => {
                        c.status = "running".to_string();
                        c.next_stage_ms = now;
                        c.resumed_by = Some(by.clone());
                        c.paused_by = None;
                        c.failures_base = c.count("failed");
                    }
                    (_, "start") if decision != "approve" => {
                        c.status = "cancelled".to_string();
                        c.cancelled_by = Some(by.clone());
                    }
                    _ => {}
                }
            }
        }
        let what = if a.pending.is_some() {
            format!("Subscription change {decision}d by {by}").replace("cancel", "cancell")
        } else {
            format!("Fleet {} {decision}d by {by}", a.purpose).replace("cancel", "cancell")
        };
        self.core().record("circulation.fleet.decided", "circulation", "warning", None, &what);
        self.save();
        self.approval_view(id, caller)
    }

    fn fleet_control(&self, id: &str, control: &str, head: &server::Head, caller: &Caller) -> Response {
        if !matches!(control, "pause" | "resume" | "cancel") {
            return problem(404, "not-found", "control must be pause, resume or cancel");
        }
        if !head.body.is_empty() {
            match serde_json::from_slice::<Value>(&head.body) {
                Ok(Value::Object(m)) if m.keys().all(|k| k == "reason") => {}
                _ => return problem(400, "invalid-request", "The body is {} or {\"reason\"}"),
            }
        }
        self.expire_approvals();
        let by = caller.principal.clone().unwrap_or_default();
        let Some(cmd) = self.reg().fleet.get(id).cloned() else {
            return problem(404, "not-found", "No such fleet command");
        };
        let mut accepted = false;
        match control {
            // Pausing and cancelling only lower risk: no approval (D30).
            "pause" => {
                if cmd.status != "running" {
                    return problem(409, "conflict", "Only a running command can be paused");
                }
                if let Some(c) = self.reg().fleet.get_mut(id) {
                    c.status = "paused".to_string();
                    c.paused_by = Some(by.clone());
                }
            }
            "cancel" => {
                if !matches!(cmd.status.as_str(), "awaiting-approval" | "running" | "paused") {
                    return problem(409, "conflict", "This command has already ended");
                }
                let mut reg = self.reg();
                if let Some(aid) = &cmd.action {
                    if let Some(a) = reg.approvals.get_mut(aid) {
                        a.status = "cancelled".to_string();
                        a.updated_ms = now_ms();
                    }
                }
                if let Some(c) = reg.fleet.get_mut(id) {
                    c.status = "cancelled".to_string();
                    c.cancelled_by = Some(by.clone());
                    c.action = None;
                }
            }
            // Resuming is deciding to roll out again: a person approves it,
            // in person, seeing the failures so far (API Standard 13.3).
            _ => {
                if cmd.status != "paused" {
                    return problem(409, "conflict", "Only a paused command can be resumed");
                }
                if cmd.read {
                    if let Some(c) = self.reg().fleet.get_mut(id) {
                        c.status = "running".to_string();
                        c.next_stage_ms = now_ms();
                        c.resumed_by = Some(by.clone());
                        c.failures_base = c.count("failed");
                    }
                } else if cmd.action.is_none() {
                    let args = json!({"fleet": id, "succeeded": cmd.count("succeeded"), "accepted": cmd.count("accepted"),
                        "failed": cmd.count("failed"), "reached": cmd.results.len(), "total": cmd.targets.len()});
                    let operation = format!("POST /heart/v1/fleet/commands/{id}/resume");
                    let action = self.new_approval(id, "resume", &operation, args, caller, None);
                    if let Some(c) = self.reg().fleet.get_mut(id) {
                        c.action = Some(action);
                    }
                    accepted = true;
                } else {
                    accepted = true;
                }
            }
        }
        self.core().record(
            "circulation.fleet.control",
            "circulation",
            "warning",
            None,
            &format!("Fleet {control} by {by}"),
        );
        self.save();
        let data = self.reg().fleet.get(id).map(|c| c.data(heart_core::time::rfc3339)).unwrap_or(Value::Null);
        let mut r = self.fleet_message("heart.fleet", data, caller.clearance);
        if accepted {
            r.status = 202;
            r.headers.push(("Location".to_string(), format!("/heart/v1/fleet/commands/{id}")));
        }
        r
    }

    /// Runs the stages that are due. Called from the Gateway's tick.
    fn fleet_tick(&self) {
        let now = now_ms();
        let due: Vec<(String, Vec<String>, fleet::Command)> = {
            let mut reg = self.reg();
            reg.fleet
                .values_mut()
                .filter(|c| c.status == "running" && c.next_stage_ms <= now && c.next < c.targets.len())
                .map(|c| {
                    let size = fleet::stage_size(&c.rollout, c.targets.len(), c.next);
                    let batch = c.targets[c.next..c.next + size].to_vec();
                    c.next += size;
                    (c.id.clone(), batch, c.clone())
                })
                .collect()
        };
        for (id, batch, cmd) in due {
            for system in batch {
                // A pause or cancel during a stage stops the rest of it.
                if self.reg().fleet.get(&id).is_none_or(|c| c.status != "running") {
                    let mut reg = self.reg();
                    if let Some(c) = reg.fleet.get_mut(&id) {
                        c.results.insert(system.clone(), json!({"status": "skipped"}));
                    }
                    continue;
                }
                let (status, code) = self.fleet_send(&cmd, &system);
                let mut row = json!({"status": fleet::outcome(status), "httpStatus": status,
                    "at": heart_core::time::rfc3339(now_ms())});
                if code.is_string() {
                    row["code"] = code;
                }
                if let Some(c) = self.reg().fleet.get_mut(&id) {
                    c.results.insert(system, row);
                }
            }
            let mut event = None;
            {
                let mut reg = self.reg();
                if let Some(c) = reg.fleet.get_mut(&id) {
                    if c.status == "running" {
                        if fleet::limit_reached(&c.rollout, c.failures_since()) {
                            c.status = "paused".to_string();
                            c.paused_by = Some("failure-limit".to_string());
                            event = Some((
                                "circulation.fleet.paused",
                                "warning",
                                "Fleet command paused at its failure limit",
                            ));
                        } else if c.next >= c.targets.len() {
                            c.status = c.finished_status().to_string();
                            event = Some(("circulation.fleet.finished", "info", "Fleet command finished"));
                        } else {
                            c.next_stage_ms = now_ms() + c.rollout.pause_sec * 1000;
                        }
                    }
                }
            }
            if let Some((name, severity, summary)) = event {
                self.core().record(name, "circulation", severity, None, summary);
            }
            self.save();
        }
    }

    /// Sends a fleet command's operation to one hosted system, as its sender.
    /// Each system applies its own gate. Anything but a read carries the
    /// Gateway's signed approval for this system's own Action (13.3).
    /// One system's answer to a read, as it gives it to this caller: a
    /// routed system is asked with the caller's identity, a pushed one is
    /// served from what it sent. `None` if it did not answer `200`.
    fn system_read(
        &self,
        system: &str,
        api_path: &str,
        query: Vec<(String, String)>,
        caller: &Caller,
    ) -> Option<Value> {
        let route = self.reg().systems.get(system).map(|h| h.route.clone())?;
        let head = server::Head {
            method: "GET".to_string(),
            path: api_path.to_string(),
            target: api_path.to_string(),
            query,
            headers: HashMap::new(),
            body: Vec::new(),
        };
        let reply = match route {
            Route::Pushed => self.pushed(system, system, api_path, &head, caller),
            Route::Socket(path) => {
                let mut sink = std::io::Cursor::new(Vec::new());
                self.over_socket(&path, system, api_path, &head, caller, &mut sink)?
            }
            Route::Https(base) => {
                let rest = api_path.strip_prefix("/heart/v1/").unwrap_or(api_path);
                self.over_https(&base, system, rest, &head, caller)
            }
        };
        if reply.status != 200 {
            return None;
        }
        serde_json::from_slice(&reply.body).ok()
    }

    /// `GET /heart/v1/fleet/arrhythmias` and `/fleet/health` (API Standard
    /// 13.3): every system's alerts or Pulse, each as that system gives it
    /// to the caller. The Gateway only narrows, never widens.
    fn fleet_view(&self, path: &str, head: &server::Head, caller: &Caller) -> Response {
        if self.cfg.gateway.list_requires_auth && caller.principal.is_none() {
            return problem(401, "unauthenticated", "Reading the fleet needs credentials");
        }
        let mut caller = caller.clone();
        if !caller.has("heart.read") {
            caller.clearance = Level::Public;
        }
        let q = |k: &str| head.query.iter().find(|(n, _)| n == k).map(|(_, v)| v.clone());
        let limit = q("limit").and_then(|v| v.parse::<usize>().ok()).unwrap_or(100).clamp(1, 500);
        let Some(start) = q("cursor").map_or(Some(0), |c| c.parse::<usize>().ok()) else {
            return problem(400, "invalid-request", "cursor is not one this Gateway gave");
        };
        let rank = |s: &str| match s {
            "critical" => 3,
            "error" => 2,
            "warning" => 1,
            _ => 0,
        };
        let systems: Vec<(String, bool)> = self.reg().systems.values().map(|h| (h.id.clone(), h.flat)).collect();
        if path.ends_with("/arrhythmias") {
            let status = q("status");
            if status
                .as_deref()
                .is_some_and(|s| !matches!(s, "open" | "acknowledged" | "tending" | "escalated" | "resolved"))
            {
                return problem(400, "invalid-request", "status is open, acknowledged, tending, escalated or resolved");
            }
            let min = q("minSeverity");
            if min.as_deref().is_some_and(|s| !matches!(s, "info" | "warning" | "error" | "critical")) {
                return problem(400, "invalid-request", "minSeverity is info, warning, error or critical");
            }
            let mut items = Vec::new();
            let mut unreachable = Vec::new();
            for (id, _) in &systems {
                let mut query: Vec<(String, String)> = vec![("limit".to_string(), "500".to_string())];
                for (k, v) in [("status", &status), ("minSeverity", &min)] {
                    if let Some(v) = v {
                        query.push((k.to_string(), v.clone()));
                    }
                }
                let mut pages = 0;
                loop {
                    let Some(page) = self.system_read(id, "/heart/v1/arrhythmias", query.clone(), &caller) else {
                        unreachable.push(json!(id));
                        break;
                    };
                    items.extend(page["items"].as_array().cloned().unwrap_or_default());
                    pages += 1;
                    match page["nextCursor"].as_str() {
                        Some(next) if pages < 20 => {
                            query.retain(|(k, _)| k != "cursor");
                            query.push(("cursor".to_string(), next.to_string()));
                        }
                        _ => break,
                    }
                }
            }
            // A pushed system's list is not filtered by the system itself.
            items.retain(|a| {
                status.as_deref().is_none_or(|s| a["data"]["status"] == s)
                    && min.as_deref().is_none_or(|m| rank(a["data"]["severity"].as_str().unwrap_or("")) >= rank(m))
            });
            items.sort_by(|a, b| {
                let key = |m: &Value| {
                    (
                        m["data"]["detectedAt"].as_str().unwrap_or("").to_string(),
                        m["source"].as_str().unwrap_or("").to_string(),
                        m["data"]["id"].as_str().unwrap_or("").to_string(),
                    )
                };
                key(b).cmp(&key(a))
            });
            let total = items.len();
            let part: Vec<Value> = items.into_iter().skip(start).take(limit).collect();
            let next =
                if start.saturating_add(limit) < total { json!((start + limit).to_string()) } else { Value::Null };
            return json_response(200, &json!({"items": part, "nextCursor": next, "unreachable": unreachable}));
        }
        let mut counts = json!({"healthy": 0, "degraded": 0, "failing": 0, "unknown": 0});
        let mut flatlined = Vec::new();
        let mut items = Vec::new();
        for (i, (id, flat)) in systems.iter().enumerate() {
            let pulse = if *flat { None } else { self.system_read(id, "/heart/v1/pulse", Vec::new(), &caller) };
            let status = pulse
                .as_ref()
                .and_then(|p| p["data"]["status"].as_str())
                .filter(|s| matches!(*s, "healthy" | "degraded" | "failing"))
                .unwrap_or("unknown");
            counts[status] = json!(counts[status].as_u64().unwrap_or(0) + 1);
            if *flat {
                flatlined.push(json!(id));
            }
            if let Some(p) = pulse {
                if i >= start && i < start.saturating_add(limit) {
                    items.push(p);
                }
            }
        }
        let next =
            if start.saturating_add(limit) < systems.len() { json!((start + limit).to_string()) } else { Value::Null };
        json_response(200, &json!({"items": items, "nextCursor": next, "counts": counts, "flatlined": flatlined}))
    }

    fn fleet_send(&self, cmd: &fleet::Command, system: &str) -> (u16, Value) {
        let (fleet_id, operation, caller) = (cmd.id.as_str(), &cmd.operation, &cmd.caller);
        let method = operation["method"].as_str().unwrap_or("GET").to_string();
        let api_path = operation["path"].as_str().unwrap_or("/heart/v1/pulse").to_string();
        let body = if cmd.read {
            Vec::new()
        } else {
            let mut b = operation.get("body").filter(|b| b.is_object()).cloned().unwrap_or_else(|| json!({}));
            let action = self.new_id();
            let by = cmd.approved_by.clone().unwrap_or_default();
            let at = heart_core::time::rfc3339(now_ms());
            b["presence"] = fleet::system_approval(&self.identity, &cmd.fleet, &cmd.digest, system, &action, &by, &at);
            b["actionId"] = json!(action);
            b.to_string().into_bytes()
        };
        let mut headers = HashMap::new();
        headers.insert("content-type".to_string(), "application/json".to_string());
        headers.insert("idempotency-key".to_string(), format!("fleet-{fleet_id}-{system}"));
        let head =
            server::Head { method, target: api_path.clone(), path: api_path.clone(), query: Vec::new(), headers, body };
        let route = self.reg().systems.get(system).map(|h| h.route.clone());
        let reply = match route {
            None => return (404, json!("not-found")),
            Some(Route::Pushed) => self.pushed(system, system, &api_path, &head, caller),
            Some(Route::Socket(path)) => {
                let mut sink = std::io::Cursor::new(Vec::new());
                self.over_socket(&path, system, &api_path, &head, caller, &mut sink)
                    .unwrap_or_else(|| problem(502, "system-unreachable", "No reply"))
            }
            Some(Route::Https(base)) => {
                let rest = api_path.strip_prefix("/heart/v1/").unwrap_or(&api_path).to_string();
                self.over_https(&base, system, &rest, &head, caller)
            }
        };
        let code = serde_json::from_slice::<Value>(&reply.body)
            .ok()
            .and_then(|v| v.get("code").cloned())
            .unwrap_or(Value::Null);
        (reply.status, code)
    }
}
