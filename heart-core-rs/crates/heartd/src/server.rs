//! A small, bounded HTTP/1.1 server over TCP, TLS and Unix sockets.
use crate::runtime::Runtime;
use heart_core::{Caller, Level, Request, Response};
use std::collections::HashMap;
use std::io::{ErrorKind, Read, Write};
use std::net::{IpAddr, TcpListener};
use std::os::unix::net::UnixListener;
use std::path::Path;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::mpsc::RecvTimeoutError;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const MAX_HEAD: usize = 16_384;
const IO_TIMEOUT: Duration = Duration::from_secs(10);

pub trait Stream: Read + Write + Send {}
impl<T: Read + Write + Send> Stream for T {}

/// Anything that answers HTTP connections: the daemon or the Gateway.
pub trait Service: Send + Sync + 'static {
    /// Handles one connection. `trusted` is true only for a Unix socket
    /// whose owner has chosen to trust Gateway caller headers, and whose
    /// peer the operating system says is the Gateway's user.
    fn handle(self: &Arc<Self>, stream: Box<dyn Stream>, peer: &str, trusted: bool);
}

impl Service for Runtime {
    fn handle(self: &Arc<Self>, stream: Box<dyn Stream>, peer: &str, trusted: bool) {
        handle(stream, peer, self, trusted);
    }
}

/// Binds the configured port. A port that is taken is an error that says
/// how to choose another; there is no second port to try.
pub fn bind(address: &str, port: u16) -> Result<TcpListener, String> {
    TcpListener::bind((address, port)).map_err(|e| {
        format!("cannot bind {address}:{port}: {e}. Free the port, or set another one with `port` in [server]")
    })
}

/// True when the port is not one a client finds without being told:
/// 43278, or 443 for internet deployments.
pub fn is_other_port(port: u16) -> bool {
    port != crate::config::HEART_PORT && port != 443
}

pub fn tls_config(cert: &Path, key: &Path) -> Result<Arc<rustls::ServerConfig>, String> {
    let cert_pem = std::fs::read(cert).map_err(|e| format!("{}: {e}", cert.display()))?;
    let key_pem = std::fs::read(key).map_err(|e| format!("{}: {e}", key.display()))?;
    let certs: Result<Vec<_>, _> = rustls_pemfile::certs(&mut cert_pem.as_slice()).collect();
    let key =
        rustls_pemfile::private_key(&mut key_pem.as_slice()).map_err(|e| e.to_string())?.ok_or("no private key")?;
    let config = rustls::ServerConfig::builder_with_provider(Arc::new(rustls::crypto::ring::default_provider()))
        .with_safe_default_protocol_versions()
        .map_err(|e| e.to_string())?
        .with_no_client_auth()
        .with_single_cert(certs.map_err(|e| e.to_string())?, key)
        .map_err(|e| e.to_string())?;
    Ok(Arc::new(config))
}

pub struct Limiter {
    buckets: Mutex<HashMap<String, (f64, Instant)>>,
    rate: f64,
}

impl Limiter {
    pub fn new(rate: u32) -> Self {
        Self { buckets: Mutex::new(HashMap::new()), rate: f64::from(rate.max(1)) }
    }

    pub fn allow(&self, key: &str) -> bool {
        let mut buckets = self.buckets.lock().unwrap_or_else(|e| e.into_inner());
        if buckets.len() > 4096 {
            buckets.clear();
        }
        let now = Instant::now();
        let burst = self.rate * 2.0;
        let (tokens, last) = buckets.entry(key.to_string()).or_insert((burst, now));
        *tokens = (*tokens + now.duration_since(*last).as_secs_f64() * self.rate).min(burst);
        *last = now;
        if *tokens >= 1.0 {
            *tokens -= 1.0;
            true
        } else {
            false
        }
    }
}

pub fn serve_tcp<S: Service>(listener: TcpListener, tls: Option<Arc<rustls::ServerConfig>>, rt: Arc<S>, limit: usize) {
    let active = Arc::new(AtomicUsize::new(0));
    for stream in listener.incoming().flatten() {
        let peer = stream.peer_addr().map_or("unknown".to_string(), |a| a.ip().to_string());
        let _ = stream.set_read_timeout(Some(IO_TIMEOUT));
        let _ = stream.set_write_timeout(Some(IO_TIMEOUT));
        let (rt, active, tls) = (rt.clone(), active.clone(), tls.clone());
        spawn_bounded(active, limit, move || {
            let stream: Box<dyn Stream> = match tls {
                Some(config) => match rustls::ServerConnection::new(config) {
                    Ok(conn) => Box::new(rustls::StreamOwned::new(conn, stream)),
                    Err(_) => return,
                },
                None => Box::new(stream),
            };
            rt.handle(stream, &peer, false);
        });
    }
}

/// Serves a Unix socket. With `trusted_uid`, Gateway caller headers count
/// only on connections whose peer is that operating-system user (API
/// Standard 9.4). File permissions alone are not enough.
pub fn serve_unix<S: Service>(listener: UnixListener, rt: Arc<S>, limit: usize, trusted_uid: Option<u32>) {
    let active = Arc::new(AtomicUsize::new(0));
    for stream in listener.incoming().flatten() {
        let _ = stream.set_read_timeout(Some(IO_TIMEOUT));
        let _ = stream.set_write_timeout(Some(IO_TIMEOUT));
        let peer_uid = rustix::net::sockopt::socket_peercred(&stream).ok().map(|c| c.uid.as_raw());
        let trusted = trusted_uid.is_some() && peer_uid == trusted_uid;
        let (rt, active) = (rt.clone(), active.clone());
        spawn_bounded(active, limit, move || rt.handle(Box::new(stream), "unix", trusted));
    }
}

pub fn spawn_bounded(active: Arc<AtomicUsize>, limit: usize, work: impl FnOnce() + Send + 'static) {
    if active.fetch_add(1, Ordering::SeqCst) >= limit {
        active.fetch_sub(1, Ordering::SeqCst);
        return; // Over the limit: dropping the connection is the bound.
    }
    let spawned = std::thread::Builder::new().stack_size(256 * 1024).spawn({
        let active = active.clone();
        move || {
            work();
            active.fetch_sub(1, Ordering::SeqCst);
        }
    });
    if spawned.is_err() {
        active.fetch_sub(1, Ordering::SeqCst);
    }
}

pub struct Head {
    pub method: String,
    pub path: String,
    pub query: Vec<(String, String)>,
    pub headers: HashMap<String, String>,
    pub body: Vec<u8>,
}

pub fn read_request(stream: &mut dyn Stream, max_body: usize) -> Result<Option<Head>, u16> {
    let mut buffer = Vec::with_capacity(1024);
    let mut chunk = [0u8; 2048];
    let header_end;
    loop {
        match stream.read(&mut chunk) {
            Ok(0) => return Ok(None),
            Ok(n) => buffer.extend_from_slice(&chunk[..n]),
            Err(e) if matches!(e.kind(), ErrorKind::Interrupted) => continue,
            Err(_) => return Ok(None),
        }
        let mut headers = [httparse::EMPTY_HEADER; 48];
        let mut parsed = httparse::Request::new(&mut headers);
        match parsed.parse(&buffer) {
            Ok(httparse::Status::Complete(end)) => {
                header_end = end;
                break;
            }
            Ok(httparse::Status::Partial) if buffer.len() < MAX_HEAD => {}
            _ => return Err(400),
        }
    }
    let mut headers = [httparse::EMPTY_HEADER; 48];
    let mut parsed = httparse::Request::new(&mut headers);
    parsed.parse(&buffer).map_err(|_| 400u16)?;
    let map: HashMap<String, String> = parsed
        .headers
        .iter()
        .map(|h| (h.name.to_ascii_lowercase(), String::from_utf8_lossy(h.value).into_owned()))
        .collect();
    let target = parsed.path.ok_or(400u16)?;
    let (path, query) = target.split_once('?').unwrap_or((target, ""));
    let query = query
        .split('&')
        .filter(|p| !p.is_empty())
        .map(|p| {
            let (k, v) = p.split_once('=').unwrap_or((p, ""));
            (decode(k), decode(v))
        })
        .collect();
    // The path stays as sent: the Core splits it at `/` and then decodes each
    // segment, so a segment may carry an encoded `/` (API Standard 13.2 rule 10).
    let (method, path) = (parsed.method.ok_or(400u16)?.to_string(), path.to_string());
    if map.contains_key("transfer-encoding") {
        return Err(400); // Avoids request smuggling; only Content-Length is accepted.
    }
    let length: usize = match map.get("content-length") {
        Some(v) => v.trim().parse().map_err(|_| 400u16)?,
        None => 0,
    };
    if length > max_body {
        return Err(413);
    }
    let mut body = buffer[header_end..].to_vec();
    while body.len() < length {
        match stream.read(&mut chunk) {
            Ok(0) | Err(_) => return Ok(None),
            Ok(n) => body.extend_from_slice(&chunk[..n]),
        }
    }
    body.truncate(length);
    Ok(Some(Head { method, path, query, headers: map, body }))
}

pub fn decode(s: &str) -> String {
    let bytes = s.as_bytes();
    let mut out = Vec::with_capacity(bytes.len());
    let mut i = 0;
    while i < bytes.len() {
        let hex = |b: u8| (b as char).to_digit(16);
        if bytes[i] == b'%' && i + 2 < bytes.len() {
            if let (Some(a), Some(b)) = (hex(bytes[i + 1]), hex(bytes[i + 2])) {
                out.push((a * 16 + b) as u8);
                i += 3;
                continue;
            }
        }
        out.push(if bytes[i] == b'+' { b' ' } else { bytes[i] });
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

pub fn write_response(stream: &mut dyn Stream, r: &Response) {
    let reason = match r.status {
        200 => "OK",
        201 => "Created",
        202 => "Accepted",
        204 => "No Content",
        206 => "Partial Content",
        400 => "Bad Request",
        401 => "Unauthorized",
        403 => "Forbidden",
        404 => "Not Found",
        409 => "Conflict",
        413 => "Content Too Large",
        416 => "Range Not Satisfiable",
        422 => "Unprocessable Content",
        429 => "Too Many Requests",
        500 => "Internal Server Error",
        501 => "Not Implemented",
        502 => "Bad Gateway",
        503 => "Service Unavailable",
        504 => "Gateway Timeout",
        _ => "Status",
    };
    let mut head = format!(
        "HTTP/1.1 {} {reason}\r\nContent-Type: {}\r\nContent-Length: {}\r\nConnection: close\r\n",
        r.status,
        r.content_type,
        r.body.len()
    );
    for (k, v) in &r.headers {
        head.push_str(&format!("{k}: {v}\r\n"));
    }
    head.push_str("\r\n");
    let _ = stream.write_all(head.as_bytes());
    let _ = stream.write_all(&r.body);
    let _ = stream.flush();
}

pub fn problem(status: u16, code: &str, detail: &str) -> Response {
    let body = serde_json::json!({"type": format!("https://heartcortex.ai/problems/{code}"), "title": code.replace('-', " "), "status": status, "detail": detail, "code": code});
    Response {
        status,
        content_type: "application/problem+json".to_string(),
        headers: vec![("Heart-Version".to_string(), "1.0".to_string())],
        body: body.to_string().into_bytes(),
    }
}

/// The caller a Gateway has already verified, from its forwarding headers.
pub fn forwarded_caller(headers: &HashMap<String, String>) -> Option<Caller> {
    let principal = headers.get("heart-principal")?.clone();
    let clearance = headers.get("heart-clearance").and_then(|c| Level::parse(c)).filter(|l| *l < Level::NeverShare)?;
    Some(Caller {
        principal: Some(principal),
        kind: headers.get("heart-caller").and_then(|k| heart_core::Kind::parse(k)).unwrap_or(heart_core::Kind::Peer),
        clearance,
        scopes: headers
            .get("heart-scopes")
            .map(|s| s.split_whitespace().map(str::to_string).collect())
            .unwrap_or_default(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    })
}

/// Verifies the proofs of presence a request body carries, and records the
/// digests they prove on the caller (API Standard 6.3). Proof travels in the
/// body of any request that may create or decide an Action, `PUT` and
/// `PATCH` included. A fleet approval (method `fleet`) is the Core's to check.
pub fn verify_presence(
    rt: &Arc<Runtime>,
    method: &str,
    path: &str,
    body: &[u8],
    caller: &mut Caller,
) -> Result<(), Response> {
    if body.is_empty() || !matches!(method, "POST" | "PUT" | "PATCH" | "DELETE") {
        return Ok(());
    }
    let Ok(body) = serde_json::from_slice::<serde_json::Value>(body) else { return Ok(()) };
    let check = |presence: &serde_json::Value, caller: &Caller| -> Result<Option<String>, Response> {
        // A fleet approval and the device's own button are the Core's to check.
        if presence["method"] == "fleet" || presence["method"] == "device-button" {
            return Ok(None);
        }
        let result = match &rt.presence {
            Some(p) => p.verify(presence, caller.principal.as_deref(), &rt.passkeys()),
            None => Err("this system has no passkey settings"),
        };
        match result {
            Ok((digest, credential)) => {
                rt.passkey_used(&credential);
                Ok(Some(digest))
            }
            Err(why) => Err(problem(403, "presence-invalid", why)),
        }
    };
    if let Some(presence) = body.get("presence") {
        if let Some(digest) = check(presence, caller)? {
            caller.presence = Some(digest);
        }
    }
    // A batch: each item's proof is checked as if sent alone, and proves
    // only its own Action's digest (API Standard 13.2 rule 9).
    if method == "POST" && path.trim_end_matches('/') == "/heart/v1/batch" {
        let mut proved = Vec::new();
        for item in body["requests"].as_array().into_iter().flatten().take(100) {
            let Some(presence) = item["body"].get("presence") else { continue };
            if let Some(digest) = check(presence, caller)? {
                proved.push(digest);
            }
        }
        if !proved.is_empty() {
            caller.presence = Some(proved.join(","));
        }
    }
    Ok(())
}

fn handle(mut stream: Box<dyn Stream>, peer: &str, rt: &Arc<Runtime>, trusted: bool) {
    let head = match read_request(&mut *stream, rt.cfg.server.max_body_bytes) {
        Ok(Some(h)) => h,
        Ok(None) => return,
        Err(413) => return write_response(&mut *stream, &problem(413, "invalid-request", "Body too large")),
        Err(status) => return write_response(&mut *stream, &problem(status, "invalid-request", "Malformed request")),
    };
    let now = SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_secs());
    // Gateway headers count only from the verified Gateway process on the
    // socket, or when signed by the Gateway's key. Anywhere else they are
    // ignored, so nobody can claim a caller they are not.
    let signed = !trusted
        && rt
            .gateway_key
            .as_ref()
            .is_some_and(|k| crate::crypto::verify_caller_headers(k, &head.method, &head.path, &head.headers, now));
    let forwarded = if trusted || signed { forwarded_caller(&head.headers) } else { None };
    let local = peer == "unix" || is_loopback(peer);
    let via_gateway = forwarded.is_some();
    let mut caller = match forwarded {
        Some(c) => c,
        None => match rt.auth.caller(&head.headers, &head.method, &head.path, now) {
            // Outside this machine, a token must be bound to its holder's key.
            Some(v) if v.caller.principal.is_some() && !v.bound && !local => {
                return write_response(
                    &mut *stream,
                    &problem(401, "token-not-bound", "Over a network, tokens must be bound with DPoP"),
                )
            }
            Some(v) => v.caller,
            None => return write_response(&mut *stream, &problem(401, "unauthenticated", "Credentials are invalid")),
        },
    };
    // A request through the local interface, and not one a Gateway passed
    // on, is presence at the device (API Standard 13.2 rule 13).
    caller.local = local && !via_gateway;
    // Every caller is held to its grant, where the system keeps grants (8.2).
    rt.apply_grant(&mut caller);
    if let Err(r) = verify_presence(rt, &head.method, &head.path, &head.body, &mut caller) {
        return write_response(&mut *stream, &r);
    }
    let key = caller.principal.clone().unwrap_or_else(|| peer.to_string());
    if !rt.limiter.allow(&key) {
        let mut r = problem(429, "rate-limited", "Too many requests");
        r.headers.push(("Retry-After".to_string(), "1".to_string()));
        return write_response(&mut *stream, &r);
    }
    if let Some(version) = head.headers.get("heart-version") {
        if !version.starts_with("1.") {
            return write_response(&mut *stream, &problem(400, "unsupported-version", "This system speaks 1.x"));
        }
    }
    if head.method == "GET" && head.path == "/.well-known/heart-jwks.json" {
        let mut jwks = rt.sender.jwks();
        if let Some(keys) = jwks["keys"].as_array_mut() {
            keys.extend(rt.identity().jwks());
        }
        let body = jwks.to_string().into_bytes();
        let r = Response { status: 200, content_type: "application/json".to_string(), headers: Vec::new(), body };
        return write_response(&mut *stream, &r);
    }
    let wants_stream = head.headers.get("accept").is_some_and(|a| a.contains("text/event-stream"));
    if wants_stream && head.method == "GET" && head.path == "/heart/v1/rhythm" {
        return stream_rhythm(stream, caller, head.headers.get("last-event-id").cloned(), rt);
    }
    if wants_stream && head.method == "GET" && head.path == "/heart/v1/logs" {
        return stream_logs(stream, caller, head.query, head.headers.get("last-event-id").cloned(), rt);
    }
    let range = head.headers.get("range").cloned();
    let request = Request {
        method: head.method,
        path: head.path,
        query: head.query,
        body: head.body,
        caller,
        idempotency_key: head.headers.get("idempotency-key").cloned(),
        valid_until: head.headers.get("heart-valid-until").cloned(),
        not_before: head.headers.get("heart-not-before").cloned(),
    };
    let is_card =
        request.method == "GET" && matches!(request.path.as_str(), "/.well-known/heart-card.json" | "/heart/v1/card");
    let mut response = wait_for(rt, request);
    if let Some(r) = range {
        response = byte_range(response, &r);
    }
    // The Card is signed with the identity key, over the exact bytes sent.
    if is_card && response.status == 200 {
        response.headers.push(("Heart-Card-Signature".to_string(), rt.identity().detached(&response.body)));
    }
    write_response(&mut *stream, &response);
}

/// Applies one `Range: bytes=a-b` to a full answer that accepts ranges
/// (RFC 9110, Section 14). Anything else in the header is ignored, and the
/// whole answer is sent, as the RFC allows.
pub fn byte_range(mut r: Response, header: &str) -> Response {
    let accepts = r.headers.iter().any(|(k, v)| k.eq_ignore_ascii_case("Accept-Ranges") && v == "bytes");
    if r.status != 200 || !accepts {
        return r;
    }
    let Some(spec) = header.trim().strip_prefix("bytes=") else { return r };
    let Some((a, b)) = spec.split_once('-') else { return r };
    if spec.contains(',') {
        return r;
    }
    let total = r.body.len() as u64;
    let (start, end) = match (a.trim(), b.trim()) {
        ("", "") => return r,
        ("", n) => match n.parse::<u64>() {
            Ok(n) if n > 0 => (total.saturating_sub(n), total.saturating_sub(1)),
            _ => (total, total),
        },
        (s, e) => match (s.parse::<u64>(), if e.is_empty() { Ok(u64::MAX) } else { e.parse::<u64>() }) {
            (Ok(s), Ok(e)) if s <= e => (s, e.min(total.saturating_sub(1))),
            _ => return r,
        },
    };
    if start >= total || total == 0 {
        let mut out = problem(416, "invalid-request", "The range is outside the file");
        out.headers.push(("Content-Range".to_string(), format!("bytes */{total}")));
        return out;
    }
    r.body = r.body[start as usize..=end as usize].to_vec();
    r.status = 206;
    r.headers.push(("Content-Range".to_string(), format!("bytes {start}-{end}/{total}")));
    r
}

/// Answers within about 1.5 seconds. A slower Action continues on its own,
/// and the caller gets `202` with its location.
pub fn wait_for(rt: &Arc<Runtime>, request: Request) -> Response {
    let caller = request.caller.clone();
    let (rx, action) = rt.start(request);
    match rx.recv_timeout(Duration::from_millis(1500)) {
        Ok(r) => r,
        Err(RecvTimeoutError::Timeout) => match action.lock().ok().and_then(|a| a.clone()) {
            Some(id) => rt.action_view(&id, caller),
            None => rx
                .recv_timeout(Duration::from_secs(60))
                .unwrap_or_else(|_| problem(503, "model-unavailable", "No answer in time")),
        },
        Err(RecvTimeoutError::Disconnected) => problem(500, "internal-error", "The request was lost"),
    }
}

fn stream_rhythm(mut stream: Box<dyn Stream>, caller: Caller, last_id: Option<String>, rt: &Arc<Runtime>) {
    let clearance = caller.clearance;
    if clearance < Level::Internal {
        return write_response(
            &mut *stream,
            &problem(403, "insufficient-clearance", "Reading rhythm requires internal clearance"),
        );
    }
    let head = "HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nCache-Control: no-store\r\nHeart-Version: 1.0\r\nConnection: close\r\n\r\n";
    if stream.write_all(head.as_bytes()).is_err() {
        return;
    }
    let events = rt.subscribe();
    if let Some(cursor) = last_id {
        let mut request = Request::get("/heart/v1/rhythm", caller);
        request.query.push(("cursor".to_string(), cursor));
        if let Some(items) = rt.call(request).json()["items"].as_array() {
            for item in items {
                if send_event(&mut *stream, item).is_err() {
                    return;
                }
            }
        }
    }
    loop {
        match events.recv_timeout(Duration::from_secs(15)) {
            Ok(msg) if msg["type"] != "heart.rhythm" => {}
            Ok(msg) => {
                let view = rt.view(&msg, clearance);
                if send_event(&mut *stream, &view).is_err() {
                    return;
                }
            }
            Err(RecvTimeoutError::Timeout) => {
                if stream.write_all(b": keep-alive\n\n").and_then(|()| stream.flush()).is_err() {
                    return;
                }
            }
            Err(RecvTimeoutError::Disconnected) => return,
        }
    }
}

/// Streams log entries (API Standard 13.2 rule 15), with the same filters
/// as a page of them. The first page, from `Last-Event-ID` or the newest
/// entry, also checks the module is offered and the filters are valid.
fn stream_logs(
    mut stream: Box<dyn Stream>,
    caller: Caller,
    query: Vec<(String, String)>,
    last_id: Option<String>,
    rt: &Arc<Runtime>,
) {
    let clearance = caller.clearance;
    let mut first = Request::get("/heart/v1/logs", caller);
    first.query = query.iter().filter(|(k, _)| k != "cursor").cloned().collect();
    first.query.push(("cursor".to_string(), last_id.unwrap_or_else(|| (u64::MAX - 1).to_string())));
    let events = rt.subscribe();
    let page = rt.call(first);
    if page.status != 200 {
        return write_response(&mut *stream, &page);
    }
    let head = "HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nCache-Control: no-store\r\nHeart-Version: 1.0\r\nConnection: close\r\n\r\n";
    if stream.write_all(head.as_bytes()).is_err() {
        return;
    }
    for item in page.json()["items"].as_array().into_iter().flatten() {
        if send_event(&mut *stream, item).is_err() {
            return;
        }
    }
    let param = |k: &str| query.iter().find(|(n, _)| n == k).map(|(_, v)| v.clone());
    let floor = param("minSeverity").map_or(0, |s| heart_core::vocab::severity_rank(&s));
    let component = param("component");
    loop {
        match events.recv_timeout(Duration::from_secs(15)) {
            Ok(msg) if msg["type"] == "heart.log" => {
                let d = &msg["data"];
                if heart_core::vocab::severity_rank(d["severity"].as_str().unwrap_or("")) < floor
                    || component.as_deref().is_some_and(|c| d["component"] != c)
                {
                    continue;
                }
                let view = rt.view(&msg, clearance);
                if send_event(&mut *stream, &view).is_err() {
                    return;
                }
            }
            Ok(_) => {}
            Err(RecvTimeoutError::Timeout) => {
                if stream.write_all(b": keep-alive\n\n").and_then(|()| stream.flush()).is_err() {
                    return;
                }
            }
            Err(RecvTimeoutError::Disconnected) => return,
        }
    }
}

fn send_event(stream: &mut dyn Stream, msg: &serde_json::Value) -> std::io::Result<()> {
    let id = msg["data"]["sequence"].as_u64().unwrap_or(0);
    stream.write_all(format!("id: {id}\ndata: {msg}\n\n").as_bytes())?;
    stream.flush()
}

/// True if an address is loopback, the only place plain HTTP may be used.
pub fn is_loopback(address: &str) -> bool {
    address == "localhost" || address.parse::<IpAddr>().is_ok_and(|a| a.is_loopback())
}
