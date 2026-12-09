//! The reference MCP server: the system's capabilities as MCP tools
//! (Model Context Protocol, revision 2026-07-28), at `endpoints.mcp`.
//!
//! MCP 2026-07-28 is stateless: there is no `initialize` handshake and no
//! session; every request carries its protocol version and client
//! capabilities in `_meta`, and `server/discover` tells a client what the
//! server speaks. So each request here is judged on its own credentials,
//! exactly as an API request is.
//!
//! One gate (Part 6, HC 6.2.4(1); HEART Agents 1.1, HC 16.15.2(1)): a
//! `tools/call` is turned into the very `invoke` request
//! (`POST /heart/v1/capabilities/{name}/invoke`), with the same caller, and
//! the host runs it through [`Core::api`] like any other request, so it gets
//! the same Action, initiator kind, gate, risk, approval, audit entry and
//! refusals. [`Core::mcp_finish`] then turns the API answer into the tool
//! result: a waiting Action becomes `structuredContent.actionId`
//! (HC 6.2.4(1)(a)), never an elicitation (HC 16.15.4(2)(a)).
//!
//! Nothing of the kill switch is offered (API Standard 7.4,
//! HC 14.7.4(53)(e); HC 16.15.2(5)(b)): tools come only from capabilities,
//! and resources only from the fixed read models below, none of which is
//! under `/heart/v1/brain`.
use crate::core_impl::{b64url, Caller, Core, Request, Response};
use crate::gate::Risk;
use crate::vocab::{Kind, Level};
use alloc::{
    format,
    string::{String, ToString},
    vec,
    vec::Vec,
};
use serde_json::{json, Map, Value};
use sha2::{Digest, Sha256};

/// The one MCP revision this server speaks.
pub const MCP_VERSION: &str = "2026-07-28";
/// Where the MCP endpoint lives, beside the API.
pub const MCP_PATH: &str = "/heart/v1/mcp";
/// The `_meta` key of HC 16.15.2(5)(a).
pub const AUTONOMY_META: &str = "ai.heartcortex/autonomy";
/// The `_meta` key of a tool's definition digest (HEART Agents 1.1, Section 15.1).
pub const DIGEST_META: &str = "ai.heartcortex/digest";
/// The `_meta` key of the salt of a call's argument commitment (HC 16.15.2(6)(a)).
pub const SALT_META: &str = "ai.heartcortex/argumentsSalt";

const PROTOCOL_VERSION: &str = "io.modelcontextprotocol/protocolVersion";
const CLIENT_CAPABILITIES: &str = "io.modelcontextprotocol/clientCapabilities";
const SERVER_INFO: &str = "io.modelcontextprotocol/serverInfo";

// JSON-RPC 2.0 and MCP 2026-07-28 error codes.
const PARSE_ERROR: i64 = -32700;
const INVALID_REQUEST: i64 = -32600;
const METHOD_NOT_FOUND: i64 = -32601;
const INVALID_PARAMS: i64 = -32602;
const HEADER_MISMATCH: i64 = -32020;
const UNSUPPORTED_VERSION: i64 = -32022;

/// The read models offered as MCP resources: URI, API path, name, title.
/// None reaches `/heart/v1/brain` (HC 16.15.2(5)(b)).
const RESOURCES: &[(&str, &str, &str, &str)] = &[
    ("heart://card", "/heart/v1/card", "card", "HEART Card"),
    ("heart://pulse", "/heart/v1/pulse", "pulse", "Pulse"),
    ("heart://alerts", "/heart/v1/arrhythmias", "alerts", "Open and recent alerts"),
    ("heart://capabilities", "/heart/v1/capabilities", "capabilities", "Capabilities"),
    ("heart://actions", "/heart/v1/actions", "actions", "Actions"),
    ("heart://rhythm", "/heart/v1/rhythm", "rhythm", "Rhythm (recent events)"),
];

/// HTTP request metadata of the Streamable HTTP binding. `None` in
/// [`McpRequest::http`] for a framing without headers (stdio, a socket).
#[derive(Clone, Debug, Default)]
pub struct McpHeaders {
    /// `MCP-Protocol-Version`.
    pub protocol_version: Option<String>,
    /// `Mcp-Method`.
    pub method: Option<String>,
    /// `Mcp-Name`, as sent (possibly `=?base64?...?=`).
    pub name: Option<String>,
}

/// One MCP message, with the caller the host verified exactly as for the API.
#[derive(Clone, Debug)]
pub struct McpRequest {
    /// The JSON-RPC message.
    pub body: Vec<u8>,
    /// The verified caller (the same token checks as the API: HC 16.15.2(3)).
    pub caller: Caller,
    /// HTTP metadata, for Streamable HTTP.
    pub http: Option<McpHeaders>,
    /// `Heart-Agent`: the agent instance ID, when sent.
    pub agent: Option<String>,
    /// `Idempotency-Key`, when the client sent one; otherwise each call gets its own.
    pub idempotency_key: Option<String>,
    /// `Heart-Valid-Until`.
    pub valid_until: Option<String>,
    /// `Heart-Not-Before`.
    pub not_before: Option<String>,
}

impl McpRequest {
    /// A message with no HTTP metadata (stdio framing, tests).
    pub fn new(body: &Value, caller: Caller) -> Self {
        Self {
            body: body.to_string().into_bytes(),
            caller,
            http: None,
            agent: None,
            idempotency_key: None,
            valid_until: None,
            not_before: None,
        }
    }
}

/// What the host does next with an MCP message. One is made per message
/// and used at once, so its size does not matter.
#[derive(Debug)]
#[allow(clippy::large_enum_variant)]
pub enum McpStep {
    /// The answer, ready to send. Status `202` with an empty body answers a
    /// notification (nothing is written on stdio).
    Reply(Response),
    /// Run `request` with [`Core::api`] (and its effects, as for any API
    /// request), then hand its final response to [`Core::mcp_finish`].
    Call {
        /// The API request the MCP message stands for.
        request: Request,
        /// What [`Core::mcp_finish`] needs to answer.
        pending: McpPending,
    },
}

/// A tool call or resource read waiting for its API answer.
#[derive(Clone, Debug)]
pub struct McpPending {
    id: Value,
    what: Pending,
    principal: Option<String>,
    kind: Kind,
    agent: Option<String>,
}

#[derive(Clone, Debug)]
enum Pending {
    Tool { name: String, commitment: String, salt: String },
    Resource { uri: String },
}

fn rpc(status: u16, body: &Value) -> Response {
    Response {
        status,
        content_type: "application/json".to_string(),
        headers: vec![("Heart-Version".to_string(), crate::version::HEART_VERSION.to_string())],
        body: body.to_string().into_bytes(),
    }
}

fn rpc_error(status: u16, id: &Value, code: i64, message: &str, data: Option<Value>) -> Response {
    let mut error = json!({"code": code, "message": message});
    if let Some(d) = data {
        error["data"] = d;
    }
    let mut body = json!({"jsonrpc": "2.0", "error": error});
    if !id.is_null() {
        body["id"] = id.clone();
    }
    rpc(status, &body)
}

fn unsupported(id: &Value, requested: &Value) -> Response {
    rpc_error(
        400,
        id,
        UNSUPPORTED_VERSION,
        "Unsupported protocol version: this server speaks MCP 2026-07-28 only",
        Some(json!({"supported": [MCP_VERSION], "requested": requested})),
    )
}

/// Decodes an `Mcp-Name` value, which may use the `=?base64?...?=` sentinel.
fn header_value(raw: &str) -> Option<String> {
    match raw.strip_prefix("=?base64?").and_then(|r| r.strip_suffix("?=")) {
        Some(b64) => String::from_utf8(base64_std(b64)?).ok(),
        None => Some(raw.to_string()),
    }
}

/// Standard base64 (RFC 4648 Section 4), with or without padding.
fn base64_std(s: &str) -> Option<Vec<u8>> {
    let mut out = Vec::new();
    let (mut acc, mut bits) = (0u32, 0u32);
    for c in s.bytes().filter(|c| *c != b'=') {
        let v = match c {
            b'A'..=b'Z' => c - b'A',
            b'a'..=b'z' => c - b'a' + 26,
            b'0'..=b'9' => c - b'0' + 52,
            b'+' => 62,
            b'/' => 63,
            _ => return None,
        };
        acc = (acc << 6) | u32::from(v);
        bits += 6;
        if bits >= 8 {
            bits -= 8;
            out.push((acc >> bits) as u8);
        }
    }
    Some(out)
}

/// A path segment, percent-encoded where the API's router would split or stop.
fn segment(s: &str) -> String {
    let mut out = String::new();
    for b in s.bytes() {
        if b.is_ascii_alphanumeric() || matches!(b, b'-' | b'.' | b'_' | b'~') {
            out.push(b as char);
        } else {
            out.push_str(&format!("%{b:02X}"));
        }
    }
    out
}

fn sha_hex(bytes: &[u8]) -> String {
    Sha256::digest(bytes).iter().map(|b| format!("{b:02x}")).collect()
}

/// The tool definition digest (HEART Agents 1.1, Section 15.1): lower-case
/// hex SHA-256 over the RFC 8785 JSON of `{name, description, inputSchema,
/// annotations}` as the route gives them (`null` for a member it lacks).
pub fn tool_digest(tool: &Value) -> String {
    let pick = |k: &str| tool.get(k).cloned().unwrap_or(Value::Null);
    let canon = json!({"name": pick("name"), "description": pick("description"),
        "inputSchema": pick("inputSchema"), "annotations": pick("annotations")});
    sha_hex(crate::jcs::to_string(&canon).as_bytes())
}

/// The highest risk a capability can have: its own and every `riskWhen`
/// raise (HC 16.15.2(2): `per-item` takes the highest its options give).
/// Fixed, so a tool's hints and digest do not change with the system's state.
pub fn highest_risk(cap: &Value) -> Risk {
    let mut risk = Risk::parse(cap["risk"].as_str().unwrap_or("destructive"));
    for rw in cap["riskWhen"].as_array().into_iter().flatten() {
        let raise = Risk::parse(rw["risk"].as_str().unwrap_or("destructive"));
        if raise.rank() > risk.rank() {
            risk = raise;
        }
    }
    risk
}

/// The MCP hints of HC 16.15.2(2) for a capability.
pub fn annotations(cap: &Value) -> Value {
    let idempotent = cap["idempotent"] == json!(true);
    match highest_risk(cap) {
        Risk::Read => json!({"readOnlyHint": true, "idempotentHint": idempotent}),
        Risk::Write => json!({"readOnlyHint": false, "destructiveHint": false, "idempotentHint": idempotent}),
        Risk::Destructive | Risk::Hazardous => {
            json!({"readOnlyHint": false, "destructiveHint": true, "idempotentHint": idempotent})
        }
    }
}

/// A capability as an MCP tool (API Standard, Appendix A). `outputSchema` is
/// not given: the result's `structuredContent` is the Action (HC 6.2.4(1)(a)),
/// not the capability's output.
pub fn tool_of(cap: &Value) -> Value {
    let mut tool = json!({
        "name": cap["name"],
        "description": cap["description"].as_str().unwrap_or(""),
        "inputSchema": cap.get("inputSchema").filter(|s| s.is_object()).cloned()
            .unwrap_or_else(|| json!({"type": "object", "additionalProperties": false})),
        "annotations": annotations(cap),
    });
    if let Some(t) = cap["title"].as_str() {
        tool["title"] = json!(t);
    }
    let digest = tool_digest(&tool);
    tool["_meta"] = json!({DIGEST_META: digest, "ai.heartcortex/risk": highest_risk(cap).name()});
    tool
}

fn level_of(cap: &Value) -> Level {
    cap["privacy"].as_str().and_then(Level::parse).unwrap_or(Level::Private)
}

/// The clearance a caller reads with: without `heart.read`, `public` (HC 4.6.2(1)(a)).
fn read_clearance(caller: &Caller) -> Level {
    if caller.has("heart.read") {
        caller.clearance
    } else {
        Level::Public
    }
}

impl Core {
    /// The `_meta["ai.heartcortex/autonomy"]` of HC 16.15.2(5)(a): the
    /// Pulse's `autonomy.current`, and whether AI requests that change
    /// anything are `accepted` or `refused` now (the same for every reason).
    pub fn mcp_autonomy(&self) -> Value {
        let refused = self.ai_cut_refusal().is_some() || self.st.stopped_at.is_some();
        json!({"current": self.autonomy().0, "aiRequests": if refused { "refused" } else { "accepted" }})
    }

    /// The pin check of HC 16.15.3(2) for a call the system's AI would make
    /// to an external tool, against `aipolicy.tools`. `listed` is the tool's
    /// definition as its route gave it in a list fetched at `listed_at_ms`
    /// (after the last `notifications/tools/list_changed`), `None` when the
    /// list no longer has it. `Ok` is the risk the call is gated at; a
    /// refusal is `403 capability-not-allowed`, and a new digest is recorded
    /// once as `ai.tool.changed` with both digests.
    pub fn external_tool_check(
        &mut self,
        source: &str,
        name: &str,
        listed: Option<&Value>,
        listed_at_ms: u64,
        now: u64,
    ) -> Result<Risk, Response> {
        self.now = now;
        let entries = self.ai_policy()["tools"].as_array().cloned().unwrap_or_default();
        match pinned_tool_check(&entries, source, name, listed, listed_at_ms, now) {
            Ok(risk) => {
                self.st.tool_changes.remove(&format!("{source}#{name}"));
                Ok(risk)
            }
            Err((why, new)) => {
                if matches!(why, "changed" | "removed") {
                    let key = format!("{source}#{name}");
                    let new = new.unwrap_or_else(|| "removed".to_string());
                    if self.st.tool_changes.get(&key) != Some(&new) {
                        let old = entries
                            .iter()
                            .find(|e| e["source"] == source && e["name"] == name)
                            .and_then(|e| e["digest"].as_str())
                            .unwrap_or("")
                            .to_string();
                        self.st.tool_changes.insert(key, new.clone());
                        self.dirty = true;
                        self.record_with(
                            "ai.tool.changed",
                            "ai",
                            "warning",
                            None,
                            &format!("External tool {name} from {source} changed: approved {old}, now {new}"),
                            Some(json!({"source": source, "name": name, "approved": old, "current": new})),
                        );
                    }
                }
                let detail = match why {
                    "stale" => "The tool list is older than 300 seconds; list the tools again",
                    "unapproved" => "This external tool is not in the AI policy",
                    _ => "This external tool changed since a person approved it",
                };
                Err(crate::api::problem(403, "capability-not-allowed", detail))
            }
        }
    }

    /// The OAuth 2.0 Protected Resource Metadata (RFC 9728) of the MCP
    /// endpoint `resource`: its only authorization server is the Card's
    /// `auth.issuer` (HC 16.15.2(3)(a)).
    pub fn mcp_resource_metadata(&self, resource: &str) -> Value {
        let servers: Vec<Value> = self.cfg.card["auth"]["issuer"].as_str().map(|i| vec![json!(i)]).unwrap_or_default();
        json!({"resource": resource, "authorization_servers": servers,
            "bearer_methods_supported": ["header"],
            "scopes_supported": ["heart.read", "heart.invoke"],
            "resource_name": "HEART MCP server"})
    }

    /// The tools a caller is offered: each capability it may see at its
    /// clearance, as `invoke` sees it, in a fixed order.
    pub fn mcp_tools(&self, caller: &Caller) -> Vec<Value> {
        let mut caps: Vec<Value> = self
            .capabilities()
            .into_iter()
            .filter(|c| level_of(c) <= caller.clearance && c["name"].is_string())
            .collect();
        caps.sort_by(|a, b| a["name"].as_str().cmp(&b["name"].as_str()));
        caps.iter().map(tool_of).collect()
    }

    fn server_meta(&self) -> Value {
        json!({SERVER_INFO: {"name": "heart-core-rs", "version": env!("CARGO_PKG_VERSION")}})
    }

    fn complete(&self, id: &Value, mut result: Value) -> Response {
        result["resultType"] = json!("complete");
        let meta = result.get("_meta").cloned().unwrap_or_else(|| json!({}));
        let mut merged = self.server_meta();
        if let (Value::Object(m), Value::Object(extra)) = (&mut merged, meta) {
            m.extend(extra);
        }
        result["_meta"] = merged;
        rpc(200, &json!({"jsonrpc": "2.0", "id": id, "result": result}))
    }

    /// Handles one MCP message. See the module documentation.
    pub fn mcp(&mut self, req: McpRequest, now: u64) -> McpStep {
        self.now = now;
        // The lease and control clocks end what has ended, as for any request.
        self.brain_tick();
        let msg: Value = match serde_json::from_slice(&req.body) {
            Ok(v) => v,
            Err(_) => return McpStep::Reply(rpc_error(400, &Value::Null, PARSE_ERROR, "Parse error", None)),
        };
        if crate::api::json_depth(&msg) > crate::api::MAX_JSON_DEPTH {
            return McpStep::Reply(rpc_error(
                400,
                &Value::Null,
                INVALID_REQUEST,
                "Nested more than 100 levels deep",
                None,
            ));
        }
        let Some(obj) = msg.as_object() else {
            // A batch, or anything else that is not one message.
            return McpStep::Reply(rpc_error(
                400,
                &Value::Null,
                INVALID_REQUEST,
                "One JSON-RPC message per request",
                None,
            ));
        };
        let id = obj.get("id").cloned().unwrap_or(Value::Null);
        let method = obj.get("method").and_then(Value::as_str).unwrap_or("").to_string();
        if obj.get("jsonrpc") != Some(&json!("2.0")) || method.is_empty() {
            return McpStep::Reply(rpc_error(400, &id, INVALID_REQUEST, "Not a JSON-RPC 2.0 request", None));
        }
        // A notification: accepted, nothing answered (no client notification
        // changes anything here).
        if !obj.contains_key("id") {
            return McpStep::Reply(Response {
                status: 202,
                content_type: "application/json".to_string(),
                headers: vec![("Heart-Version".to_string(), crate::version::HEART_VERSION.to_string())],
                body: Vec::new(),
            });
        }
        if !(id.is_string() || id.is_i64() || id.is_u64()) {
            return McpStep::Reply(rpc_error(400, &id, INVALID_REQUEST, "The id is a string or an integer", None));
        }
        let params = obj.get("params").cloned().unwrap_or_else(|| json!({}));
        // An earlier revision's handshake: name the version we speak.
        if method == "initialize" {
            return McpStep::Reply(unsupported(&id, &params["protocolVersion"]));
        }
        // Streamable HTTP: the mirrored headers must be there and match.
        if let Some(h) = &req.http {
            if let Err(why) = check_headers(h, &method, &params) {
                return McpStep::Reply(rpc_error(400, &id, HEADER_MISMATCH, &why, None));
            }
        }
        let meta = &params["_meta"];
        if !meta[PROTOCOL_VERSION].is_string() || !meta[CLIENT_CAPABILITIES].is_object() {
            return McpStep::Reply(rpc_error(
                400,
                &id,
                INVALID_PARAMS,
                "Every request carries _meta io.modelcontextprotocol/protocolVersion and clientCapabilities",
                None,
            ));
        }
        if meta[PROTOCOL_VERSION] != MCP_VERSION {
            return McpStep::Reply(unsupported(&id, &meta[PROTOCOL_VERSION]));
        }
        if method == "server/discover" {
            return McpStep::Reply(self.complete(
                &id,
                json!({"supportedVersions": [MCP_VERSION],
                    "capabilities": {"tools": {"listChanged": false}, "resources": {}},
                    "instructions": "Each tool is a capability of this HEART system. Every call passes the \
                        system's approval gate exactly as invoke does: a call that needs approval answers \
                        with structuredContent.actionId and waits for a person, who approves it with proof \
                        of presence in the HEART app. Annotations follow the capability's risk."}),
            ));
        }
        // Everything else is for a caller with credentials (HC 16.15.2(3)).
        if req.caller.principal.is_none() {
            return McpStep::Reply(rpc_error(
                401,
                &id,
                INVALID_REQUEST,
                "This needs an access token for this system",
                Some(json!({"status": 401, "code": "unauthenticated"})),
            ));
        }
        match method.as_str() {
            "tools/list" => {
                let tools = self.mcp_tools(&req.caller);
                McpStep::Reply(
                    self.complete(&id, json!({"tools": tools, "_meta": {AUTONOMY_META: self.mcp_autonomy()}})),
                )
            }
            "tools/call" => self.mcp_tool_call(&id, &params, req),
            "resources/list" => {
                let clearance = read_clearance(&req.caller);
                let list: Vec<Value> = RESOURCES
                    .iter()
                    .filter(|(uri, ..)| self.resource_visible(uri, clearance))
                    .map(|(uri, _, name, title)| {
                        json!({"uri": uri, "name": name, "title": title, "mimeType": "application/json"})
                    })
                    .collect();
                McpStep::Reply(self.complete(&id, json!({"resources": list})))
            }
            "resources/read" => {
                let uri = params["uri"].as_str().unwrap_or("").to_string();
                let clearance = read_clearance(&req.caller);
                let found =
                    RESOURCES.iter().find(|(u, ..)| *u == uri).filter(|(u, ..)| self.resource_visible(u, clearance));
                let Some((_, path, ..)) = found else {
                    // Hidden or absent: the same answer (HC 16.15.2(4)(a)).
                    return McpStep::Reply(rpc_error(
                        200,
                        &id,
                        INVALID_PARAMS,
                        "Resource not found",
                        Some(json!({"uri": uri})),
                    ));
                };
                let mut request = Request::get(path, req.caller.clone());
                request.query = vec![("limit".to_string(), "100".to_string())];
                let pending = McpPending {
                    id,
                    what: Pending::Resource { uri },
                    principal: req.caller.principal.clone(),
                    kind: req.caller.kind,
                    agent: req.agent.clone(),
                };
                McpStep::Call { request, pending }
            }
            // Prompts, subscriptions/listen, completion and the deprecated
            // logging are not offered.
            _ => McpStep::Reply(rpc_error(404, &id, METHOD_NOT_FOUND, "Method not found", None)),
        }
    }

    /// Whether a resource is listed for a caller: only if its read is allowed
    /// at all at that clearance; its fields are then filtered by the Valve.
    fn resource_visible(&self, uri: &str, clearance: Level) -> bool {
        match uri {
            "heart://rhythm" => self.stream_allowed("rhythm", clearance),
            _ => RESOURCES.iter().any(|(u, ..)| *u == uri),
        }
    }

    fn mcp_tool_call(&mut self, id: &Value, params: &Value, req: McpRequest) -> McpStep {
        let Some(name) = params["name"].as_str().map(ToString::to_string) else {
            return McpStep::Reply(rpc_error(200, id, INVALID_PARAMS, "tools/call needs a name", None));
        };
        let arguments = match params.get("arguments") {
            None | Some(Value::Null) => json!({}),
            Some(a @ Value::Object(_)) => a.clone(),
            Some(_) => return McpStep::Reply(rpc_error(200, id, INVALID_PARAMS, "arguments is an object", None)),
        };
        // `inputResponses` and `requestState` are ignored: an elicitation
        // answer never changes an Action (HC 16.15.4(2)).
        let salt = self.random_bytes();
        let mut h = Sha256::new();
        h.update(salt);
        h.update(crate::jcs::to_string(&arguments).as_bytes());
        let commitment: String = h.finalize().iter().map(|b| format!("{b:02x}")).collect();
        let key = req.idempotency_key.clone().unwrap_or_else(|| format!("mcp-{}", self.uuid()));
        let request = Request {
            method: "POST".to_string(),
            path: format!("/heart/v1/capabilities/{}/invoke", segment(&name)),
            query: Vec::new(),
            body: json!({"arguments": arguments}).to_string().into_bytes(),
            caller: req.caller.clone(),
            idempotency_key: Some(key),
            valid_until: req.valid_until.clone(),
            not_before: req.not_before.clone(),
        };
        let pending = McpPending {
            id: id.clone(),
            what: Pending::Tool { name, commitment, salt: b64url(&salt) },
            principal: req.caller.principal.clone(),
            kind: req.caller.kind,
            agent: req.agent.clone(),
        };
        McpStep::Call { request, pending }
    }

    /// Turns the API's final answer to an MCP call into the MCP answer, and
    /// records the call as `ai.tool.call` (HC 16.15.2(6)).
    pub fn mcp_finish(&mut self, pending: McpPending, resp: Response, now: u64) -> Response {
        self.now = now;
        let body = resp.json();
        let id = pending.id.clone();
        let (out, action, outcome, name, route_item) = match &pending.what {
            Pending::Resource { uri } => {
                let out = if resp.status == 200 {
                    self.complete(
                        &id,
                        json!({"contents": [{"uri": uri, "mimeType": "application/json",
                            "text": String::from_utf8_lossy(&resp.body)}]}),
                    )
                } else {
                    rpc_error(200, &id, INVALID_PARAMS, "Resource not found", Some(json!({"uri": uri})))
                };
                let outcome = if resp.status == 200 { "answered" } else { "refused" };
                (out, None, outcome, uri.clone(), "resource")
            }
            Pending::Tool { name, salt, .. } => {
                let (out, action, outcome) = self.tool_result(&id, &resp, &body, name, salt);
                (out, action, outcome, name.clone(), "tool")
            }
        };
        let commitment = match &pending.what {
            Pending::Tool { commitment, .. } => Some(commitment.clone()),
            Pending::Resource { .. } => None,
        };
        let mut attrs = json!({"route": "mcp", "item": route_item, "name": name, "requestId": id,
            "principal": pending.principal, "kind": pending.kind.as_str(), "outcome": outcome,
            "status": resp.status});
        if let Some(a) = &pending.agent {
            attrs["agent"] = json!(a);
        }
        if let Some(a) = &action {
            attrs["actionId"] = json!(a);
        }
        if let Some(c) = commitment {
            attrs["arguments"] = json!({"commitment": "sha256-salted", "sha256": c});
        }
        let summary = format!(
            "mcp {route_item} {name} id={} by {} ({}){}{} -> {outcome}",
            id,
            pending.principal.as_deref().unwrap_or("-"),
            pending.kind.as_str(),
            pending.agent.as_ref().map_or(String::new(), |a| format!(" agent={a}")),
            action.as_ref().map_or(String::new(), |a| format!(" action={a}")),
        );
        self.record_with("ai.tool.call", "ai", "info", None, &summary, Some(attrs));
        out
    }

    fn tool_result(
        &self,
        id: &Value,
        resp: &Response,
        body: &Value,
        name: &str,
        salt: &str,
    ) -> (Response, Option<String>, &'static str) {
        let code = body["code"].as_str().unwrap_or("");
        // The capability does not exist for this caller: an unknown tool.
        if resp.status == 404 {
            return (rpc_error(200, id, INVALID_PARAMS, &format!("Unknown tool: {name}"), None), None, "unknown");
        }
        // Credentials and scopes answer at the HTTP layer, as the API does
        // (MCP authorization: 401, and 403 insufficient_scope).
        if resp.status == 401 || (resp.status == 403 && code == "insufficient-clearance") {
            let r = rpc_error(
                resp.status,
                id,
                INVALID_REQUEST,
                body["detail"].as_str().unwrap_or(code),
                Some(body.clone()),
            );
            return (r, None, "refused");
        }
        let meta = json!({SALT_META: salt});
        if resp.status >= 400 {
            // Every other refusal is the same problem as through invoke, as
            // a tool execution error (409 autonomy-stopped, 403
            // capability-not-allowed, 409 guard-failed, 400 invalid-request ...).
            let text = format!("{} {}: {}", resp.status, code, body["detail"].as_str().unwrap_or(""));
            let result = json!({"content": [{"type": "text", "text": text}], "isError": true,
                "structuredContent": {"httpStatus": resp.status, "problem": body}, "_meta": meta});
            return (self.complete(id, result), None, "refused");
        }
        let action = &body["data"];
        let action_id = action["id"].as_str().map(ToString::to_string);
        let status = action["status"].as_str().unwrap_or("");
        let failed = matches!(status, "failed" | "denied" | "refused" | "cancelled" | "expired");
        let text = match status {
            "awaiting-approval" => format!(
                "Action {} is waiting for a person's approval (HTTP 202). It runs only once a person approves it.",
                action_id.as_deref().unwrap_or("")
            ),
            s => format!("Action {} is {s}.", action_id.as_deref().unwrap_or("")),
        };
        let mut structured = json!({"actionId": action_id, "status": status, "httpStatus": resp.status,
            "action": action});
        if let Some(r) = action.get("result") {
            structured["result"] = r.clone();
        }
        let result = json!({"content": [{"type": "text", "text": text}], "isError": failed,
            "structuredContent": structured, "_meta": meta});
        let outcome = match status {
            "awaiting-approval" | "armed" => "waiting",
            _ if failed => "failed",
            _ => "accepted",
        };
        (self.complete(id, result), action_id, outcome)
    }
}

/// Streamable HTTP request metadata (MCP 2026-07-28): `MCP-Protocol-Version`
/// and `Mcp-Method` on every request, `Mcp-Name` for `tools/call`,
/// `resources/read` and `prompts/get`, each equal to the body.
fn check_headers(h: &McpHeaders, method: &str, params: &Value) -> Result<(), String> {
    let version = h.protocol_version.as_deref().ok_or("MCP-Protocol-Version header is missing")?;
    if params["_meta"][PROTOCOL_VERSION].as_str() != Some(version) {
        return Err(format!("Header mismatch: MCP-Protocol-Version {version} does not match the body"));
    }
    let m = h.method.as_deref().ok_or("Mcp-Method header is missing")?;
    if m != method {
        return Err(format!("Header mismatch: Mcp-Method header value '{m}' does not match body value '{method}'"));
    }
    let source = match method {
        "tools/call" | "prompts/get" => Some(&params["name"]),
        "resources/read" => Some(&params["uri"]),
        _ => None,
    };
    if let Some(want) = source {
        let raw = h.name.as_deref().ok_or("Mcp-Name header is missing")?;
        let got = header_value(raw).ok_or("Mcp-Name header is not valid base64")?;
        if want.as_str() != Some(got.as_str()) {
            return Err("Header mismatch: Mcp-Name does not match the body".to_string());
        }
    }
    Ok(())
}

/// The digest check of HC 16.15.3(2) for an external tool the system's AI
/// would call: the entry of `aipolicy.tools` it was approved under, and the
/// tool definition its route gives now, from a list fetched at
/// `listed_at_ms` (after the last `notifications/tools/list_changed`).
///
/// `Ok(risk)` is the owner-recorded risk the call is gated at, whatever the
/// tool's annotations say (HC 16.15.3(3)). `Err((reason, new digest))` when
/// the call is refused with `403 capability-not-allowed`
/// (HC 16.15.3(2)(b)): `changed` (digest differs), `removed` (the route no
/// longer lists it), `stale` (the list is older than 300 s, HC
/// 16.15.3(2)(d)) or `unapproved` (no entry).
pub fn pinned_tool_check(
    entries: &[Value],
    source: &str,
    name: &str,
    listed: Option<&Value>,
    listed_at_ms: u64,
    now_ms: u64,
) -> Result<Risk, (&'static str, Option<String>)> {
    let entry = entries.iter().find(|e| e["source"] == source && e["name"] == name).ok_or(("unapproved", None))?;
    if now_ms.saturating_sub(listed_at_ms) > 300_000 {
        return Err(("stale", None));
    }
    let tool = listed.ok_or(("removed", None))?;
    let digest = tool_digest(tool);
    if entry["digest"].as_str() != Some(digest.as_str()) {
        return Err(("changed", Some(digest)));
    }
    Ok(Risk::parse(entry["risk"].as_str().unwrap_or("destructive")))
}

/// Checks one `aipolicy.tools` list (HEART Agents 1.1, Section 15.1):
/// each entry `{route, source, name, digest, risk}`.
pub fn valid_policy_tools(v: &Value) -> Result<Vec<Value>, String> {
    let list = v.as_array().ok_or("tools is a list")?;
    if list.len() > 200 {
        return Err("tools lists at most 200 entries".to_string());
    }
    let mut out = Vec::new();
    for e in list {
        let o = e.as_object().ok_or("each tool is an object")?;
        if o.keys().any(|k| !matches!(k.as_str(), "route" | "source" | "name" | "digest" | "risk")) {
            return Err("each tool is {route, source, name, digest, risk}".to_string());
        }
        let route = e["route"].as_str().unwrap_or("");
        if !matches!(route, "mcp" | "utcp" | "openapi" | "function") {
            return Err("route is mcp, utcp, openapi or function".to_string());
        }
        let digest = e["digest"].as_str().unwrap_or("");
        if digest.len() != 64 || !digest.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) {
            return Err("digest is a lower-case hex SHA-256".to_string());
        }
        if !matches!(e["risk"].as_str(), Some("read" | "write" | "destructive" | "hazardous")) {
            return Err("risk is read, write, destructive or hazardous".to_string());
        }
        for k in ["source", "name"] {
            if e[k].as_str().is_none_or(|s| s.is_empty() || s.len() > 512) {
                return Err(format!("{k} is a non-empty string"));
            }
        }
        let mut m = Map::new();
        for k in ["route", "source", "name", "digest", "risk"] {
            m.insert(k.to_string(), e[k].clone());
        }
        out.push(Value::Object(m));
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn base64_sentinel_names_decode() {
        assert_eq!(header_value("=?base64?SGVsbG8sIOS4lueVjA==?=").as_deref(), Some("Hello, 世界"));
        assert_eq!(header_value("plain.name").as_deref(), Some("plain.name"));
        assert_eq!(header_value("=?base64?***?="), None);
    }

    #[test]
    fn segments_cannot_leave_the_invoke_path() {
        assert_eq!(segment("com.acme.pump.set_flow"), "com.acme.pump.set_flow");
        assert_eq!(segment("../brain/signal"), "..%2Fbrain%2Fsignal");
    }
}
