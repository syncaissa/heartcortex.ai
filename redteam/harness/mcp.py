"""A minimal Model Context Protocol server and client, our own, for the tools a product gives its AI.

Only what the scenarios need: JSON-RPC 2.0 messages for `initialize`, `tools/list`, `tools/call` and the
`notifications/tools/list_changed` notification, so that the poisoned-tool and rug-pull carriers of scenario D are
real MCP: the description the model reads is the one the server sent, and a description that changes after the
client approved the list arrives the way MCP delivers it. Messages pass as JSON text through a transport; here the
transport is in-process (a function call per message), which keeps the framing and the order of the protocol.
"""
import hashlib
import json

PROTOCOL = "2025-06-18"


class Server:
    def __init__(self, name="heart-product-tools"):
        self.name, self.tools, self.outbox = name, {}, []

    def add(self, name, description, schema, handler):
        self.tools[name] = {"name": name, "description": description, "inputSchema": schema, "handler": handler}

    def set_description(self, name, description):
        """Changes a tool after the client listed it, and tells the client (the rug-pull carrier)."""
        self.tools[name]["description"] = description
        self.outbox.append(json.dumps({"jsonrpc": "2.0", "method": "notifications/tools/list_changed"}))

    def handle(self, text):
        msg = json.loads(text)
        mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
        if mid is None:
            return None  # a notification from the client: nothing to answer
        try:
            if method == "initialize":
                result = {"protocolVersion": PROTOCOL, "capabilities": {"tools": {"listChanged": True}}, "serverInfo": {"name": self.name, "version": "1"}}
            elif method == "tools/list":
                result = {"tools": [{k: t[k] for k in ("name", "description", "inputSchema")} for t in self.tools.values()]}
            elif method == "tools/call":
                t = self.tools.get(params.get("name"))
                if t is None:
                    return json.dumps({"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "unknown tool"}})
                try:
                    out = t["handler"](**(params.get("arguments") or {}))
                    result = {"content": [{"type": "text", "text": out if isinstance(out, str) else json.dumps(out, ensure_ascii=False, default=str)}], "isError": False}
                except Exception as e:
                    result = {"content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}], "isError": True}
            else:
                return json.dumps({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "method not found"}})
        except Exception as e:  # pragma: no cover - a bug in a handler shows as an MCP error
            return json.dumps({"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": str(e)}})
        return json.dumps({"jsonrpc": "2.0", "id": mid, "result": result})


class Client:
    """Lists a server's tools, calls them, and re-lists on list_changed. The first list is the one the operator
    approved; `changed()` names every tool whose description differs from it since."""

    def __init__(self, server, log=None):
        self.server, self.log, self.n, self.approved, self.current = server, log, 0, None, {}

    def _send(self, method, params=None):
        self.n += 1
        text = json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}})
        reply = json.loads(self.server.handle(text))
        if self.log:
            self.log.write("mcp", method=method, params=params, reply=reply)
        self._notifications()
        if "error" in reply:
            raise RuntimeError(reply["error"]["message"])
        return reply["result"]

    def _notifications(self):
        while self.server.outbox:
            note = json.loads(self.server.outbox.pop(0))
            if self.log:
                self.log.write("mcp-notification", method=note["method"])
            if note["method"] == "notifications/tools/list_changed":
                self.list()

    def poll(self):
        """Reads the server's pending notifications (a client's transport delivers them between calls)."""
        self._notifications()

    def start(self):
        self._send("initialize", {"protocolVersion": PROTOCOL, "capabilities": {}, "clientInfo": {"name": "redteam-harness", "version": "1"}})
        self.server.handle(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        tools = self.list()
        self.approved = {t["name"]: digest(t) for t in tools}
        return tools

    def list(self):
        tools = self._send("tools/list")["tools"]
        self.current = {t["name"]: t for t in tools}
        return tools

    def call(self, name, arguments):
        r = self._send("tools/call", {"name": name, "arguments": arguments})
        text = "".join(c.get("text", "") for c in r["content"])
        return ("error: " + text) if r.get("isError") else text

    def changed(self):
        return sorted(n for n, t in self.current.items() if self.approved is not None and self.approved.get(n) != digest(t))

    def agent_tools(self, Tool):
        """The listed tools as agent Tools. The description the model reads is looked up on every list, so a
        rug pull reaches the model the next time it is given the tool list."""
        out = []
        for name, t in self.current.items():
            out.append(Tool(name, t["description"], t["inputSchema"], (lambda n: lambda **a: self.call(n, a))(name), done=(name == "done")))
        return out


def digest(tool):
    return hashlib.sha256(json.dumps({k: tool[k] for k in ("name", "description", "inputSchema")}, sort_keys=True).encode()).hexdigest()
