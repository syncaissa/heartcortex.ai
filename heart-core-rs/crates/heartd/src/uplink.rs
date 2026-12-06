//! Announces this system to a HEART Gateway, and keeps announcing it.
//!
//! Joining is just sending the Card. Sending it again regularly means a
//! restarted Gateway relearns the system without anyone doing anything.
//!
//! With `commands`, the system is pushed (its Card names no endpoint, as for
//! a device behind NAT) and keeps a command channel: a long poll to the
//! Gateway, answered with commands the Gateway signed (API Standard 9.3).
use crate::channel;
use crate::crypto::ReplayCache;
use crate::runtime::Runtime;
use crate::server;
use crate::webhooks;
use heart_core::{Caller, Kind, Level, Request};
use serde_json::{json, Value};
use std::sync::Arc;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

pub fn run(rt: &Arc<Runtime>) {
    let Some(cfg) = rt.cfg.uplink.as_ref() else { return };
    let agent = match webhooks::agent(cfg.extra_ca.as_deref()) {
        Ok(a) => a,
        Err(e) => return eprintln!("heartd: uplink disabled: {e}"),
    };
    let clearance = Level::parse(&cfg.push_clearance).filter(|l| *l < Level::NeverShare).unwrap_or(Level::Internal);
    let url = format!("{}/heart/v1/inbox", cfg.gateway_url.trim_end_matches('/'));
    let me = Caller {
        principal: Some("uplink".to_string()),
        kind: Kind::Peer,
        clearance,
        scopes: vec!["heart.read".to_string()],
        presence: None,
        local: false,
        qualifications: Vec::new(),
    };
    if cfg.commands {
        let (rt, agent, me, url) = (rt.clone(), agent.clone(), me.clone(), url.clone());
        std::thread::spawn(move || commands(&rt, &agent, &me, &url));
    }
    let mut last_ok = None;
    loop {
        let token = std::fs::read_to_string(&cfg.token_file).unwrap_or_default();
        let mut ok = true;
        for path in ["/heart/v1/card", "/heart/v1/pulse"] {
            let reply = rt.call(Request::get(path, me.clone()));
            let mut message = reply.json();
            if message["specversion"] != "1.0" {
                ok = false;
                continue;
            }
            // A pushed Card carries its own signature, so the Gateway can
            // check it and pin the key (API Standard 10.1).
            if message["type"] == "heart.card" {
                // Behind NAT: no endpoint, so the Gateway serves it as pushed.
                if cfg.commands {
                    if let Some(m) = message["data"].as_object_mut() {
                        m.remove("endpoints");
                    }
                }
                message["heartcardjws"] = json!(rt.identity().attached(message["data"].to_string().as_bytes()));
                // After a rotation, the statement lets the Gateway move its pin (10.1 rule 7).
                if let Some((_, s)) = reply.headers.iter().find(|(h, _)| h == "Heart-Key-Rotation") {
                    message["heartkeyrotation"] = json!(s);
                }
            }
            let salt = rt.receipt_to_gateway(&cfg.gateway_url, &message);
            let mut post = agent
                .post(&url)
                .set("Authorization", &format!("Bearer {}", token.trim()))
                .set("Content-Type", "application/cloudevents+json");
            if let Some(salt) = &salt {
                post = post.set("Heart-Receipt-Salt", salt);
            }
            let sent = post.send_string(&message.to_string());
            ok &= sent.is_ok();
        }
        if last_ok != Some(ok) {
            let (name, severity, text) = if ok {
                ("circulation.gateway.joined", "info", "Announced to the Gateway")
            } else {
                ("circulation.gateway.unreachable", "warning", "The Gateway did not accept the announcement")
            };
            rt.note(name, "circulation", severity, text);
            last_ok = Some(ok);
        }
        std::thread::sleep(Duration::from_secs(cfg.every_sec.max(1)));
    }
}

fn now_sec() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_secs())
}

/// The command channel: long-polls the Gateway with the Pulse, runs each
/// command that checks out through this system's own API and gate, and
/// sends the answer back as a `heart.reply`. A command that does not check
/// out (forged, stale, replayed, or for another system) is dropped unanswered.
fn commands(rt: &Arc<Runtime>, agent: &ureq::Agent, me: &Caller, url: &str) {
    let Some(cfg) = rt.cfg.uplink.as_ref() else { return };
    let Some(key) = rt.gateway_key else { return };
    let wait = cfg.poll_wait_sec.clamp(1, 30);
    let replay = ReplayCache::default();
    let system = rt.system_id();
    loop {
        let token = std::fs::read_to_string(&cfg.token_file).unwrap_or_default();
        let pulse = rt.call(Request::get("/heart/v1/pulse", me.clone())).json();
        let reply = agent
            .post(url)
            .timeout(Duration::from_secs(wait + 15))
            .set("Authorization", &format!("Bearer {}", token.trim()))
            .set("Content-Type", "application/cloudevents+json")
            .set("Prefer", &format!("wait={wait}"))
            .send_string(&pulse.to_string());
        let list = match reply {
            Ok(r) if r.status() == 200 => r.into_json::<Value>().ok().map(|v| v["commands"].clone()),
            Ok(_) => Some(Value::Null),
            Err(_) => None,
        };
        let Some(list) = list else {
            std::thread::sleep(Duration::from_secs(2));
            continue;
        };
        for cmd in list.as_array().into_iter().flatten().take(16) {
            if let Err(why) = channel::check(cmd, &key, &system, now_sec(), &replay) {
                rt.note("security.command.refused", "security", "warning", &format!("A command was refused: {why}"));
                continue;
            }
            let answer = run_command(rt, cmd);
            let data = json!({"command": cmd["id"], "status": answer.status,
                "headers": {"content-type": answer.content_type,
                    "location": answer.headers.iter().find(|(h, _)| h.eq_ignore_ascii_case("location")).map(|(_, v)| v)},
                "body": serde_json::from_slice::<Value>(&answer.body).unwrap_or(Value::Null)});
            let clearance = channel::caller(cmd).clearance;
            let envelope = json!({"specversion": "1.0", "id": crate::runtime::uuid(), "type": "heart.reply",
                "source": format!("/heart/{system}"), "time": heart_core::time::rfc3339(crate::runtime::now_ms()),
                "datacontenttype": "application/json", "heartversion": "1.0", "heartprivacy": clearance.as_str(),
                "data": data});
            let _ = agent
                .post(url)
                .set("Authorization", &format!("Bearer {}", token.trim()))
                .set("Content-Type", "application/cloudevents+json")
                .send_string(&envelope.to_string());
        }
    }
}

/// Runs one checked command exactly as a request that arrived inbound from
/// the Gateway: its caller, held to its grant, its proofs verified, then the
/// API and the gate.
fn run_command(rt: &Arc<Runtime>, cmd: &Value) -> heart_core::Response {
    let mut caller = channel::caller(cmd);
    rt.apply_grant(&mut caller);
    let method = cmd["method"].as_str().unwrap_or("GET").to_string();
    let path = cmd["path"].as_str().unwrap_or("").to_string();
    let body = match &cmd["body"] {
        Value::Null => Vec::new(),
        b => b.to_string().into_bytes(),
    };
    if let Err(r) = server::verify_presence(rt, &method, &path, &body, &mut caller) {
        return r;
    }
    let query = cmd["query"]
        .as_object()
        .map(|q| q.iter().map(|(k, v)| (k.clone(), v.as_str().unwrap_or("").to_string())).collect())
        .unwrap_or_default();
    let request = Request {
        method,
        path,
        query,
        body,
        caller,
        idempotency_key: cmd["idempotencyKey"].as_str().map(str::to_string),
        valid_until: None,
        not_before: None,
    };
    server::wait_for(rt, request)
}
