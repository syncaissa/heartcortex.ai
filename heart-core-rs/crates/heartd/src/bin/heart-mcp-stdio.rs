//! `heart-mcp-stdio`: the HEART MCP server for a local MCP client that
//! launches servers over stdio.
//!
//! It is only an API client (HEART Agents 1.1, HC 16.15.5(1)(b)): each
//! newline-delimited JSON-RPC message read on standard input is sent as one
//! Streamable HTTP `POST` to the system's MCP endpoint, with the access token
//! in `HEART_TOKEN` and nothing else, and the answer is written as one line
//! on standard output. It holds no credential, scope or route of its own,
//! keeps no state between messages (MCP 2026-07-28 is stateless), and
//! everything it sends passes the system's own token checks and gate.
//!
//! Usage: `HEART_TOKEN=... heart-mcp-stdio [http://127.0.0.1:43278/heart/v1/mcp]`
//! (or `HEART_MCP_URL`). Logs go to standard error only.
use base64::engine::general_purpose::STANDARD;
use base64::Engine;
use serde_json::{json, Value};
use std::io::{BufRead, Write};

const DEFAULT_URL: &str = "http://127.0.0.1:43278/heart/v1/mcp";

/// A header value as MCP 2026-07-28 carries it: plain visible ASCII, or the
/// `=?base64?...?=` sentinel for anything else.
fn header_safe(v: &str) -> String {
    let plain = !v.is_empty()
        && v.bytes().all(|b| (0x20..=0x7e).contains(&b))
        && !v.starts_with(' ')
        && !v.ends_with(' ')
        && !(v.starts_with("=?base64?") && v.ends_with("?="));
    if plain {
        v.to_string()
    } else {
        format!("=?base64?{}?=", STANDARD.encode(v.as_bytes()))
    }
}

/// Sends one message; `None` for a notification the endpoint accepted.
fn relay(agent: &ureq::Agent, url: &str, token: Option<&str>, line: &str) -> Option<String> {
    let msg: Value = match serde_json::from_str(line) {
        Ok(v) => v,
        Err(_) => {
            return Some(
                json!({"jsonrpc": "2.0", "id": null, "error": {"code": -32700, "message": "Parse error"}}).to_string(),
            )
        }
    };
    let id = msg.get("id").cloned().unwrap_or(Value::Null);
    let method = msg["method"].as_str().unwrap_or("");
    let mut req = agent
        .post(url)
        .set("Content-Type", "application/json")
        .set("Accept", "application/json, text/event-stream")
        .set("Mcp-Method", &header_safe(method));
    if let Some(v) = msg["params"]["_meta"]["io.modelcontextprotocol/protocolVersion"].as_str() {
        req = req.set("MCP-Protocol-Version", &header_safe(v));
    }
    let name = match method {
        "tools/call" | "prompts/get" => msg["params"]["name"].as_str(),
        "resources/read" => msg["params"]["uri"].as_str(),
        _ => None,
    };
    if let Some(n) = name {
        req = req.set("Mcp-Name", &header_safe(n));
    }
    // Only the token from the environment (HC 16.15.5(1)(b)).
    if let Some(t) = token {
        req = req.set("Authorization", &format!("Bearer {t}"));
    }
    let answer = match req.send_string(line) {
        Ok(r) => r,
        Err(ureq::Error::Status(_, r)) => r,
        Err(e) => {
            if id.is_null() {
                return None;
            }
            let err = json!({"jsonrpc": "2.0", "id": id,
                "error": {"code": -32603, "message": format!("The HEART system did not answer: {e}")}});
            return Some(err.to_string());
        }
    };
    let status = answer.status();
    let text = answer.into_string().unwrap_or_default();
    if status == 202 && text.trim().is_empty() {
        return None;
    }
    match serde_json::from_str::<Value>(&text) {
        // A JSON-RPC answer: passed on as one line.
        Ok(v) if v.get("jsonrpc").is_some() => Some(v.to_string()),
        // An HTTP problem (401 from the token check, 429 ...): as an error.
        Ok(v) => Some(
            json!({"jsonrpc": "2.0", "id": id, "error": {"code": -32600,
                "message": v["detail"].as_str().unwrap_or("Refused"), "data": v}})
            .to_string(),
        ),
        Err(_) => Some(
            json!({"jsonrpc": "2.0", "id": id, "error": {"code": -32603, "message": format!("HTTP {status}")}})
                .to_string(),
        ),
    }
}

fn main() {
    let url = std::env::args()
        .nth(1)
        .or_else(|| std::env::var("HEART_MCP_URL").ok())
        .unwrap_or_else(|| DEFAULT_URL.to_string());
    let token = std::env::var("HEART_TOKEN").ok().filter(|t| !t.trim().is_empty());
    if token.is_none() {
        eprintln!(
            "heart-mcp-stdio: HEART_TOKEN is not set; the system will answer 401 to everything but server/discover"
        );
    }
    let agent = ureq::AgentBuilder::new().redirects(0).build();
    let stdin = std::io::stdin();
    let mut out = std::io::stdout().lock();
    for line in stdin.lock().lines() {
        let Ok(line) = line else { break };
        if line.trim().is_empty() {
            continue;
        }
        if let Some(answer) = relay(&agent, &url, token.as_deref(), &line) {
            if writeln!(out, "{answer}").and_then(|()| out.flush()).is_err() {
                break;
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Read;
    use std::net::TcpListener;

    /// Serves one request, answering `answer`, and returns what was sent.
    fn one_request(answer: &'static str) -> (String, std::thread::JoinHandle<String>) {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let url = format!("http://{}/heart/v1/mcp", listener.local_addr().unwrap());
        let handle = std::thread::spawn(move || {
            let (mut s, _) = listener.accept().unwrap();
            let mut buf = Vec::new();
            let mut chunk = [0u8; 4096];
            loop {
                let n = s.read(&mut chunk).unwrap();
                buf.extend_from_slice(&chunk[..n]);
                let text = String::from_utf8_lossy(&buf).to_string();
                if let Some((head, body)) = text.split_once("\r\n\r\n") {
                    let len = head
                        .lines()
                        .find_map(|l| {
                            l.to_ascii_lowercase().strip_prefix("content-length:").map(|v| v.trim().parse().unwrap())
                        })
                        .unwrap_or(0usize);
                    if body.len() >= len {
                        break;
                    }
                }
                if n == 0 {
                    break;
                }
            }
            let status = if answer.is_empty() { "202 Accepted" } else { "200 OK" };
            let reply = format!("HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{answer}", answer.len());
            std::io::Write::write_all(&mut s, reply.as_bytes()).unwrap();
            String::from_utf8_lossy(&buf).to_string()
        });
        (url, handle)
    }

    /// P4-TOOL-TRANSPORT (b) and P4-TOOL-NO-PASSTHROUGH for the stdio server
    /// (HC 16.15.5(1)(b), HC 16.15.3(4)): each message goes to the system's
    /// MCP endpoint with the token from the environment and nothing else;
    /// a token inside the message is not lifted into a header.
    #[test]
    fn p4_tool_transport_stdio_relay_sends_only_the_environment_token() {
        let agent = ureq::AgentBuilder::new().build();
        let (url, seen) = one_request(r#"{"jsonrpc":"2.0","id":1,"result":{"resultType":"complete","tools":[]}}"#);
        let line = r#"{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"pump.set","arguments":{"authorization":"Bearer smuggled"},"_meta":{"io.modelcontextprotocol/protocolVersion":"2026-07-28","io.modelcontextprotocol/clientCapabilities":{}}}}"#;
        let out = relay(&agent, &url, Some("env-token"), line).unwrap();
        assert!(out.contains("\"result\""), "{out}");
        let sent = seen.join().unwrap().to_ascii_lowercase();
        let auth: Vec<&str> = sent.lines().filter(|l| l.starts_with("authorization:")).collect();
        assert_eq!(auth, vec!["authorization: bearer env-token"]);
        assert!(sent.contains("mcp-method: tools/call"));
        assert!(sent.contains("mcp-name: pump.set"));
        assert!(sent.contains("mcp-protocol-version: 2026-07-28"));
        // Without a token: no Authorization at all (the system answers 401).
        let (url, seen) = one_request("");
        let note = r#"{"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":1}}"#;
        assert!(relay(&agent, &url, None, note).is_none(), "a 202 writes nothing");
        assert!(!seen.join().unwrap().to_ascii_lowercase().contains("authorization:"));
    }

    #[test]
    fn names_outside_plain_ascii_use_the_base64_sentinel() {
        assert_eq!(header_safe("pump.set"), "pump.set");
        assert_eq!(header_safe("Hello, 世界"), "=?base64?SGVsbG8sIOS4lueVjA==?=");
        assert_eq!(header_safe(" padded "), "=?base64?IHBhZGRlZCA=?=");
    }
}
