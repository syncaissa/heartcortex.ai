# The MCP server

heartd offers the system's capabilities as tools over the **Model Context Protocol, revision 2026-07-28**, at `/heart/v1/mcp` on the same listeners as the API (TLS, loopback or the Unix socket). The Card publishes it as `endpoints.mcp`. The rules it follows are HEART Agents 1.1, Section 15, and Part 6, HC 6.2.4(1).

Turn it off with `[mcp] enabled = false`. It is on by default, because every call passes the same gate as `invoke`.

## One gate

Each `tools/call` becomes the same `invoke` request (`POST /heart/v1/capabilities/{name}/invoke`), with the same caller, run through the Core as any API request is. So it gets the same Action, the same initiator kind, gate, risk, allowlist, approval, guards, audit entry and refusals as through `invoke`.

- A call that runs, or fails, returns the Action in `structuredContent.action`, with `actionId` and `status`.
- A call that needs approval returns at once with `structuredContent.actionId` and `status: "awaiting-approval"`. A person then approves it in the HEART app, with proof of presence over the Action's digest (`POST /heart/v1/actions/{id}/decision`). MCP never asks for approval by elicitation. An `inputResponses` "accept" changes nothing.
- A refusal is a tool error (`isError: true`) whose `structuredContent.problem` is the API's problem, such as `409 autonomy-stopped`, `403 capability-not-allowed` or `409 guard-failed`.
- An unknown capability, or one above the caller's clearance, is `-32602 Unknown tool`.
- A missing or bad token gets HTTP `401`, and a missing scope gets `403`, each with a `WWW-Authenticate` challenge that points at the metadata.

Tool hints follow the capability's highest possible risk: `read` gives `readOnlyHint: true`; `write` gives `destructiveHint: false`; `destructive` and `hazardous` give `destructiveHint: true`; `idempotentHint` is the capability's `idempotent`. They inform the client; they decide nothing. Each tool's `_meta["ai.heartcortex/digest"]` is its definition digest (SHA-256 over the RFC 8785 JSON of `{name, description, inputSchema, annotations}`), so a client can pin it. The digest does not change with the system's state.

`tools/list` carries `_meta["ai.heartcortex/autonomy"]`: `{"current": <level>, "aiRequests": "accepted" | "refused"}`. After a cut, a lapse, a drill or Stop, every `ai` call that is not `read` is refused with `409 autonomy-stopped` and one fixed `detail`, here and through `invoke`.

Resources (`resources/list`, `resources/read`) are the read models `heart://card`, `heart://pulse`, `heart://alerts`, `heart://capabilities`, `heart://actions` and `heart://rhythm`. Each read is the API read, through the Valve, at the caller's clearance. A caller without `heart.read` reads at `public`. `heart://rhythm` is listed only for a caller allowed to read the Rhythm, and is otherwise "not found".

Every tool call and resource read is recorded as the Rhythm event `ai.tool.call`, with the route, the name, the JSON-RPC `id`, the principal and kind, the `Heart-Agent` instance and the Action `id`. The event is not visible at `public`. The arguments appear only as a salted SHA-256. The salt is returned to the caller in the result's `_meta["ai.heartcortex/argumentsSalt"]`.

## What it refuses

- **No kill-switch path.** No tool, resource, prompt or method reaches `/heart/v1/brain` or carries a lease, cut, Lift, restore, policy or approval. Tools are only capabilities. Switch messages are taken only at the brain routes and from the Command Center (API Standard 7.4, HC 14.7.4(53)(e)).
- No decisions. No method of the MCP server approves, denies or proves presence.
- No other tokens. The endpoint accepts exactly the API's tokens, checked by the same code: the `aud` must name this system (a token for the MCP URI alone is refused), DPoP is required off loopback, and agent and `act` tokens are `ai` without `heart.approve`. heartd never passes a token on.
- No sessions or streams. There is no `initialize` and no `GET` stream (`405`). `subscriptions/listen`, prompts, completion, sampling and logging are not offered (`-32601`, HTTP `404`). A legacy `initialize` gets `-32022` naming `2026-07-28`.
- A browser `Origin` other than the system's own, or one listed in `[mcp] allowed_origins`, gets `403`.

## Connecting a client

**Discovery.** `POST /heart/v1/mcp` `server/discover` needs no token. The OAuth 2.0 Protected Resource Metadata is at `/.well-known/oauth-protected-resource/heart/v1/mcp` (and at `/.well-known/oauth-protected-resource`). Its `authorization_servers` is the Card's `auth.issuer`, or the `[auth] issuer` heartd checks tokens against. Ask the issuer for a token with `resource=<endpoints.mcp>`, and have it put the system's ID in `aud` too.

**Streamable HTTP.** Send one JSON-RPC request per `POST`, with the headers MCP 2026-07-28 requires: `MCP-Protocol-Version: 2026-07-28`, `Mcp-Method`, and `Mcp-Name` for `tools/call` and `resources/read`, each matching the body. Also send `Authorization` (and `DPoP` off loopback) as for the API. You may send `Idempotency-Key` (a retry then returns the same Action), `Heart-Agent`, and `Heart-Valid-Until`.

```sh
curl -s https://pump.example:43278/heart/v1/mcp \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -H 'MCP-Protocol-Version: 2026-07-28' -H 'Mcp-Method: tools/list' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{"_meta":{
        "io.modelcontextprotocol/protocolVersion":"2026-07-28",
        "io.modelcontextprotocol/clientCapabilities":{}}}}'
```

**stdio (local clients).** `heart-mcp-stdio` is an MCP stdio server that is only an API client. It reads one JSON-RPC message per line, posts it to the endpoint with the token in `HEART_TOKEN` and the mirrored headers, and writes the answer as one line. It holds no credential of its own. For example, in a client's server list:

```json
{"command": "heart-mcp-stdio", "args": ["http://127.0.0.1:43278/heart/v1/mcp"], "env": {"HEART_TOKEN": "<token>"}}
```

Without `HEART_TOKEN`, everything but `server/discover` gets `401`. Use it over loopback, or over HTTPS with a certificate from the web PKI.

## Tests

- `crates/heart-core/tests/mcp.rs`: P6-MCP-GATE, P6-TOOL-ROUTES, P6-TOOL-ANNOTATIONS, P4-TOOL-AUTH, P6-TOOL-PRIVACY, P6-TOOL-CUT, P6-NO-AGENT-PATH, P6-TOOL-AUDIT, P6-MCP-ELICIT, P6-TOOL-PIN, and the protocol rules.
- The `heartd` token cases: `auth::tests::p4_tool_auth_tokens_on_the_mcp_route_are_api_tokens`.
- The stdio relay: the `heart-mcp-stdio` unit tests.
- End to end: `python3 conformance/mcp.py`.

The Core also keeps the external-tool pins of HC 16.15.3(2) (`aipolicy.tools`, `Core::external_tool_check`), for a host whose AI calls other MCP servers. heartd has no MCP client of its own.
