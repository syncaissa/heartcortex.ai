//! HEART Basic starter for Rust. Template: heart/embeddedstandard/rust/v1.2611.6
//! SPDX-License-Identifier: Apache-2.0
//!
//! Gives you HEART Basic at Autonomy Level A1: the Card, the Pulse and alerts,
//! a check of the main job every PULSE_SEC seconds, and escalation to a person.
//! Standard library only, no crates, no unsafe code.
//! Build: rustc -O --edition 2021 heart.rs      Run: ./heart
//! For a full HEART (approvals, Valve, custom commands), embed the heart-core crate instead.
//! Change the lines marked CHANGE, and write check_main_function().
#![forbid(unsafe_code)]
use std::fmt::Write as _;
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::{Arc, Mutex};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

const TEMPLATE: &str = "heart/embeddedstandard/rust/v1.2611.6";
const SYSTEM_ID: &str = "org.example.my-product"; // CHANGE: reverse-DNS name under a domain you own
const NAME: &str = "My Product"; // CHANGE
const VERSION: &str = "0.1.0"; // CHANGE
const INSTANCE: &str = "unit-1"; // CHANGE: must not identify a person
const BIND: &str = "127.0.0.1"; // Plain HTTP on loopback only. On a network, use TLS or a HEART Gateway.
const PORT: u16 = 43278; // CHANGE only if 43278 is taken: the Card then gives the real port
const PULSE_SEC: u64 = 30;
const API_ROOTS: &str = " actions ai arrhythmias artifacts ask audit batch capabilities card components config consents core custom data dependencies diagnostics evolution feedback fleet inbox lifecycle logs memory metrics native peers platform properties provisioning pulse reason receipts rhythm schedules security serve software subscriptions systems tending valve ";

/// CHANGE: Ok(()) while the product does its main job, else Err(what is wrong, in plain words).
/// This demo fails while a file named fault.flag exists.
fn check_main_function() -> Result<(), &'static str> {
    if std::path::Path::new("fault.flag").exists() {
        return Err("The product has stopped doing its main job. It needs attention.");
    }
    Ok(())
}

/// CHANGE: tell a person, by a route the owner chose.
fn escalate(summary: &str) {
    eprintln!("HEART escalate: {summary}");
}

struct Alert { id: String, detected: String, resolved: Option<String> }
struct State { sequence: u64, status: &'static str, alerts: Vec<Alert>, port: u16 }

fn now() -> String {
    let s = SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_secs());
    let (days, rem) = (s / 86_400, s % 86_400);
    // Civil date from days since 1970 (Howard Hinnant's algorithm).
    let z = days as i64 + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = yoe + era * 400 + i64::from(m <= 2);
    format!("{y:04}-{m:02}-{d:02}T{:02}:{:02}:{:02}Z", rem / 3600, rem % 3600 / 60, rem % 60)
}

fn uuid() -> String {
    let mut b = [0u8; 16];
    if std::fs::File::open("/dev/urandom").and_then(|mut f| f.read_exact(&mut b)).is_err() {
        let t = SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_nanos());
        b.copy_from_slice(&t.to_le_bytes());
    }
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    let h: String = b.iter().map(|x| format!("{x:02x}")).collect();
    format!("{}-{}-{}-{}-{}", &h[..8], &h[8..12], &h[12..16], &h[16..20], &h[20..])
}

fn envelope(kind: &str, data: &str) -> String {
    format!("{{\"specversion\":\"1.0\",\"id\":\"{}\",\"source\":\"/heart/{SYSTEM_ID}/{INSTANCE}\",\"type\":\"{kind}\",\"time\":\"{}\",\"datacontenttype\":\"application/json\",\"heartversion\":\"1.0\",\"heartprivacy\":\"public\",\"data\":{data}}}", uuid(), now())
}

fn alert_json(a: &Alert) -> String {
    let mut d = format!("{{\"id\":\"{}\",\"code\":\"system.main-function-lost\",\"severity\":\"critical\",\"status\":\"{}\",\"detectedAt\":\"{}\"",
        a.id, if a.resolved.is_some() { "resolved" } else { "escalated" }, a.detected);
    if let Some(r) = &a.resolved {
        let _ = write!(d, ",\"resolvedAt\":\"{r}\"");
    }
    envelope("heart.arrhythmia", &(d + "}"))
}

fn tend(st: &Mutex<State>) {
    let result = check_main_function();
    let mut s = st.lock().unwrap_or_else(|e| e.into_inner());
    s.sequence += 1;
    let open = s.alerts.iter().position(|a| a.resolved.is_none());
    match (result, open) {
        (Err(_why), None) => {
            if s.alerts.len() >= 100 {
                s.alerts.remove(0);
            }
            s.alerts.push(Alert { id: uuid(), detected: now(), resolved: None });
            escalate("Main function lost");
        }
        (Ok(()), Some(i)) => s.alerts[i].resolved = Some(now()),
        _ => {}
    }
    s.status = if check_main_function().is_ok() { "healthy" } else { "failing" };
}

fn reply(stream: &mut TcpStream, code: u16, ctype: &str, body: &str) {
    let reason = match code { 200 => "OK", 404 => "Not Found", 501 => "Not Implemented", _ => "Bad Request" };
    let head = format!("HTTP/1.1 {code} {reason}\r\nContent-Type: {ctype}\r\nContent-Length: {}\r\nHeart-Version: 1.0\r\nConnection: close\r\n\r\n", body.len());
    let _ = stream.write_all(head.as_bytes()).and_then(|()| stream.write_all(body.as_bytes()));
}

fn problem(stream: &mut TcpStream, code: u16, c: &str, detail: &str) {
    let body = format!("{{\"type\":\"https://heartcortex.ai/problems/{c}\",\"title\":\"{}\",\"status\":{code},\"detail\":\"{detail}\",\"code\":\"{c}\"}}", c.replace('-', " "));
    reply(stream, code, "application/problem+json", &body);
}

fn handle(mut stream: TcpStream, st: &Mutex<State>) {
    let _ = stream.set_read_timeout(Some(Duration::from_secs(5)));
    let mut buf = [0u8; 2048];
    let n = stream.read(&mut buf).unwrap_or(0);
    let req = String::from_utf8_lossy(&buf[..n]);
    let mut words = req.split_whitespace();
    let (method, target) = (words.next().unwrap_or(""), words.next().unwrap_or(""));
    let path = target.split('?').next().unwrap_or("").trim_end_matches('/');
    let s = st.lock().unwrap_or_else(|e| e.into_inner());
    const CE: &str = "application/cloudevents+json";
    if method == "GET" {
        if path == "/.well-known/heart-card.json" {
            let data = format!("{{\"system\":{{\"id\":\"{SYSTEM_ID}\",\"name\":\"{NAME}\",\"version\":\"{VERSION}\"}},\"featureSet\":\"basic\",\"bindings\":[\"http-server\"],\"endpoints\":{{\"api\":\"http://{BIND}:{}/heart/v1\"}},\"pulse\":{{\"intervalSec\":{PULSE_SEC}}},\"modules\":[],\"shares\":{{\"pulse\":\"public\"}},\"autonomy\":{{\"level\":1}},\"template\":\"{TEMPLATE}\"}}", s.port);
            return reply(&mut stream, 200, CE, &envelope("heart.card", &data));
        }
        if path == "/heart/v1/pulse" {
            let data = format!("{{\"system\":{{\"id\":\"{SYSTEM_ID}\",\"name\":\"{NAME}\",\"version\":\"{VERSION}\",\"instance\":\"{INSTANCE}\"}},\"status\":\"{}\",\"sequence\":{},\"intervalSec\":{PULSE_SEC}}}", s.status, s.sequence);
            return reply(&mut stream, 200, CE, &envelope("heart.pulse", &data));
        }
        if path == "/heart/v1/arrhythmias" {
            let items: Vec<String> = s.alerts.iter().rev().map(alert_json).collect();
            return reply(&mut stream, 200, "application/json", &format!("{{\"items\":[{}],\"nextCursor\":null}}", items.join(",")));
        }
        if let Some(id) = path.strip_prefix("/heart/v1/arrhythmias/") {
            return match s.alerts.iter().find(|a| a.id == id) {
                Some(a) => reply(&mut stream, 200, CE, &alert_json(a)),
                None => problem(&mut stream, 404, "not-found", "No such alert"),
            };
        }
    }
    let root = path.strip_prefix("/heart/v1/").and_then(|r| r.split('/').next()).unwrap_or("");
    if !root.is_empty() && API_ROOTS.contains(&format!(" {root} ")) {
        return problem(&mut stream, 501, "not-implemented", "Not offered by this system");
    }
    problem(&mut stream, 404, "not-found", "No such operation")
}

fn main() {
    let port = PORT;
    let listener = TcpListener::bind((BIND, port)).unwrap_or_else(|e| {
        eprintln!("HEART: cannot bind {port}: {e}. Free it, or set PORT to another port: the Card then gives the real port");
        std::process::exit(1);
    });
    let st = Arc::new(Mutex::new(State { sequence: 0, status: "unknown", alerts: Vec::new(), port }));
    tend(&st);
    let t = st.clone();
    std::thread::spawn(move || loop {
        std::thread::sleep(Duration::from_secs(PULSE_SEC));
        tend(&t);
    });
    eprintln!("{{\"heart\": \"{TEMPLATE}\", \"listening\": \"{BIND}:{port}\"}}");
    for stream in listener.incoming().flatten() {
        let st = st.clone();
        std::thread::spawn(move || handle(stream, &st));
    }
}
