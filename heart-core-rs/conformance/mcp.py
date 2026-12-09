#!/usr/bin/env python3
"""End-to-end test of the MCP server (MCP revision 2026-07-28; HEART Agents 1.1, Section 15).

The real heartd serves MCP at /heart/v1/mcp on its own TLS listener, beside the API, and publishes it in the Card
as endpoints.mcp. A plain MCP client (this script) and the shipped stdio server (heart-mcp-stdio) call it:
  1. the Card advertises the endpoint; the RFC 9728 metadata names only the issuer (P4-TOOL-AUTH);
  2. no token, an expired one and one for the MCP URI only get 401 with a WWW-Authenticate challenge;
  3. for a person, an AI agent and a peer, each capability called through invoke and through tools/call gets the
     same answer, and a waiting Action's id is in structuredContent (P6-MCP-GATE, P6-TOOL-ROUTES);
  4. an MCP-started Action runs only after a person approves it, with presence, through the API (P6-MCP-ELICIT);
  5. each call is one ai.tool.call event with the JSON-RPC id and Heart-Agent (P6-TOOL-AUDIT);
  6. no tool, resource or method carries a switch message (P6-NO-AGENT-PATH);
  7. GET is 405, a foreign Origin 403, a legacy initialize a modern error;
  8. the stdio server relays with the token from its environment only (P4-TOOL-TRANSPORT).

Usage: python conformance/mcp.py [path/to/heartd]
"""
import http.client, json, os, pathlib, ssl, subprocess, sys, time, uuid
sys.argv = sys.argv[:2]
import run  # noqa: E402  shared helpers
from run import EXTRA, TMP, Daemon, test, until, results, approve, token, ALL, OP, PEER, SYSTEM  # noqa: E402

PORT, PLAIN = EXTRA + 46, EXTRA + 47
MCP = "/heart/v1/mcp"
WRITE, DESTROY = "com.example.pump.note", "com.example.pump.purge"
META = {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientInfo": {"name": "conformance", "version": "1"},
        "io.modelcontextprotocol/clientCapabilities": {}}
AGENT = token("operator", "internal", "heart.read heart.invoke heart.approve", heart_agent=True)
STDIO = pathlib.Path(run.BIN).with_name("heart-mcp-stdio")


class Mcp:
    def __init__(self, port, tls=True):
        self.port, self.tls = port, tls
        self.ctx = ssl.create_default_context(cafile=str(TMP / "cert.pem")) if tls else None
        self.n = 0

    def post(self, message, auth=None, headers=None, mirror=True, method="POST"):
        conn = (http.client.HTTPSConnection("127.0.0.1", self.port, context=self.ctx, timeout=15) if self.tls
                else http.client.HTTPConnection("127.0.0.1", self.port, timeout=15))
        h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if mirror and isinstance(message, dict):
            h["MCP-Protocol-Version"] = message.get("params", {}).get("_meta", {}).get(
                "io.modelcontextprotocol/protocolVersion", "2026-07-28")
            h["Mcp-Method"] = message.get("method", "")
            p = message.get("params", {})
            name = p.get("name") if message.get("method") in ("tools/call", "prompts/get") else p.get("uri")
            if name:
                h["Mcp-Name"] = name
        if auth:
            h["Authorization"] = f"Bearer {auth}"
        h.update(headers or {})
        conn.request(method, MCP, None if message is None else json.dumps(message), h)
        r = conn.getresponse()
        raw = r.read()
        hdrs = {k.lower(): v for k, v in r.getheaders()}
        conn.close()
        return r.status, (json.loads(raw) if raw.strip() else None), hdrs

    def rpc(self, method, params=None, auth=OP, headers=None):
        self.n += 1
        msg = {"jsonrpc": "2.0", "id": self.n, "method": method, "params": dict(params or {}, _meta=META)}
        return self.post(msg, auth, headers)


def command(name, risk, out):
    return {"name": name, "kind": "command", "title": name, "description": f"A {risk} test command.",
            "inputSchema": {"type": "object", "additionalProperties": False, "properties": {"n": {"type": "integer"}}},
            "risk": risk, "privacy": "internal", "physical": False, "callers": ["human", "ai", "peer"],
            "native": {"protocol": "process", "request": {"argv": ["sh", "-c", f"echo ran >> {out}"]}, "timeoutMs": 2000}}


def main():
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ed25519", "-nodes", "-keyout", str(TMP / "key.pem"),
                    "-out", str(TMP / "cert.pem"), "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=IP:127.0.0.1,DNS:localhost"], check=True, capture_output=True)
    d = Daemon("mcp", port=PORT, tls=True)
    ran = d.dir / "ran.txt"
    for n, risk in ((WRITE, "write"), (DESTROY, "destructive")):
        (d.dir / "custom" / f"{n}.json").write_text(json.dumps(command(n, risk, ran)))
    plain = Daemon("mcp-plain", port=PLAIN, tls=False)
    d.start(PORT)
    plain.start(PLAIN)
    c, client = Mcp(PORT), run.Client(PORT)

    class Api:
        """run.Client answers (status, body, raw); these tests need the first two."""
        @staticmethod
        def call(*a, **k):
            return client.call(*a, **k)[:2]
    api = Api()
    count = lambda: len(ran.read_text().splitlines()) if ran.exists() else 0  # noqa: E731
    try:
        @test("Card: endpoints.mcp is published; RFC 9728 metadata names only the issuer (P4-TOOL-AUTH)")
        def _():
            s, card = api.call("GET", "/.well-known/heart-card.json")
            assert s == 200 and card["data"]["endpoints"]["mcp"].endswith(MCP), card["data"].get("endpoints")
            run.valid("card", card["data"])
            for path in ("/.well-known/oauth-protected-resource", "/.well-known/oauth-protected-resource/heart/v1/mcp"):
                conn = http.client.HTTPSConnection("127.0.0.1", PORT, context=c.ctx, timeout=15)
                conn.request("GET", path)
                r = conn.getresponse()
                s, meta = r.status, json.loads(r.read())
                conn.close()
                assert s == 200 and meta["authorization_servers"] == ["test"], meta
                assert meta["resource"].endswith(MCP), meta

        @test("Auth: no token, expired, and aud for the MCP URI only: 401 with a challenge (P4-TOOL-AUTH)")
        def _():
            s, _, h = c.rpc("server/discover", auth=None)
            assert s == 200, "discovery needs no token"
            for bad in (None, token("operator", "private", ALL, exp=-10),
                        token("operator", "private", ALL, aud=f"https://127.0.0.1:{PORT}{MCP}")):
                s, body, h = c.rpc("tools/list", auth=bad)
                assert s == 401, (s, body)
                assert "resource_metadata=" in h.get("www-authenticate", ""), h
            both = token("operator", "private", ALL, aud=[f"https://127.0.0.1:{PORT}{MCP}", SYSTEM])
            assert c.rpc("tools/list", auth=both)[0] == 200
            # A token without heart.invoke: 403 insufficient_scope.
            s, body, h = c.rpc("tools/call", {"name": WRITE, "arguments": {"n": 1}}, auth=token("reader", "internal", "heart.read"))
            assert s == 403 and "insufficient_scope" in h.get("www-authenticate", ""), (s, body, h)

        @test("Gate: invoke and tools/call give the same answer for a person, an agent and a peer (P6-MCP-GATE)")
        def _():
            for who, auth in (("human", OP), ("ai", AGENT), ("peer", PEER)):
                for cap in (WRITE, DESTROY, "com.example.no.such"):
                    s1, m1 = api.call("POST", f"/heart/v1/capabilities/{cap}/invoke", {"arguments": {"n": 1}}, auth)
                    s2, m2, _h = c.rpc("tools/call", {"name": cap, "arguments": {"n": 1}}, auth=auth)
                    assert s2 == 200, (who, cap, s2, m2)
                    if s1 == 404:
                        assert m2["error"]["code"] == -32602, (who, cap, m2)
                        continue
                    sc = m2["result"]["structuredContent"]
                    if s1 >= 400:
                        assert sc["problem"]["code"] == m1["code"] and sc["httpStatus"] == s1, (who, cap, m1, sc)
                        continue
                    a1, a2 = m1["data"], sc["action"]
                    run.valid("action", a2)
                    assert sc["httpStatus"] == s1, (who, cap, s1, sc)
                    for k in ("capability", "risk", "initiator"):
                        assert a1.get(k) == a2.get(k), (who, cap, k, a1.get(k), a2.get(k))
                    assert (a1["status"] == "awaiting-approval") == (a2["status"] == "awaiting-approval"), (who, cap, a1, a2)
                    if a2["status"] == "awaiting-approval":
                        assert sc["actionId"] == a2["id"] and m2["result"]["isError"] is False
            s, tools, _h = c.rpc("tools/list")
            hints = {t["name"]: t["annotations"] for t in tools["result"]["tools"]}
            assert hints[WRITE]["destructiveHint"] is False and hints[DESTROY]["destructiveHint"] is True, hints
            assert tools["result"]["_meta"]["ai.heartcortex/autonomy"]["aiRequests"] in ("accepted", "refused")

        @test("Approval: an MCP Action waits; an elicitation answer changes nothing; a person approves it (P6-MCP-ELICIT)")
        def _():
            before = count()
            s, m, _h = c.rpc("tools/call", {"name": DESTROY, "arguments": {"n": 2}}, auth=AGENT,
                             headers={"Idempotency-Key": "elicit-e2e", "Heart-Agent": "inst-42"})
            sc = m["result"]["structuredContent"]
            assert sc["status"] == "awaiting-approval" and "inputRequests" not in m["result"], m
            s, m2, _h = c.rpc("tools/call", {"name": DESTROY, "arguments": {"n": 2},
                                             "inputResponses": {"ok": {"action": "accept", "content": {"approve": True}}}},
                              auth=AGENT, headers={"Idempotency-Key": "elicit-e2e"})
            assert m2["result"]["structuredContent"]["actionId"] == sc["actionId"], m2
            assert api.call("GET", f"/heart/v1/actions/{sc['actionId']}", auth=OP)[1]["data"]["status"] == "awaiting-approval"
            assert count() == before
            s, r = approve(client, sc["actionId"])[:2]
            assert s < 300, (s, r)
            until(lambda: api.call("GET", f"/heart/v1/actions/{sc['actionId']}", auth=OP)[1]["data"]["status"] == "succeeded", 5)
            assert count() == before + 1

        @test("Audit: one ai.tool.call per call, with the JSON-RPC id and Heart-Agent, not at public (P6-TOOL-AUDIT)")
        def _():
            s, page = api.call("GET", "/heart/v1/rhythm?limit=500", auth=OP)
            calls = [m["data"] for m in page["items"] if m["data"]["name"] == "ai.tool.call"]
            assert calls, page
            mine = [e for e in calls if e.get("attributes", {}).get("agent") == "inst-42"]
            assert len(mine) == 1 and mine[0]["attributes"]["route"] == "mcp" and mine[0]["attributes"]["actionId"], mine
            assert all("sha256" in e["attributes"]["arguments"] for e in mine)
            s, page = api.call("GET", "/heart/v1/rhythm?limit=500", auth=run.INTERNAL)
            internal = [m["data"] for m in page["items"] if m["data"]["name"] == "ai.tool.call"]
            assert internal and all("attributes" not in e for e in internal)

        @test("No switch path: cuts and Lifts through MCP are refused; nothing reaches /heart/v1/brain (P6-NO-AGENT-PATH)")
        def _():
            cut = {"cut": {"id": str(uuid.uuid4()), "kind": "brain-off", "scope": f"device:{SYSTEM}"}, "sig": "AAAA"}
            for name in ("postBrainSignal", "postBrainLift", "brain/signal", "../../brain/signal"):
                s, m, _h = c.rpc("tools/call", {"name": name, "arguments": cut})
                assert m["error"]["code"] == -32602, (name, m)
            for method in ("brain/signal", "brain/lift", "prompts/get", "subscriptions/listen"):
                s, m, _h = c.rpc(method, {"name": "x", **cut})
                assert s == 404 and m["error"]["code"] == -32601, (method, s, m)
            s, m, _h = c.rpc("resources/read", {"uri": "heart://brain"})
            assert m["error"]["code"] == -32602
            s, m, _h = c.rpc("resources/list")
            assert "brain" not in json.dumps(m), m
            s, m, _h = c.rpc("tools/list")
            assert "/heart/v1/brain" not in json.dumps(m)

        @test("Protocol: GET 405, foreign Origin 403, legacy initialize answered with the supported version")
        def _():
            assert c.post(None, OP, method="GET", mirror=False)[0] == 405
            s, m, _h = c.rpc("tools/list", headers={"Origin": "https://evil.example"})
            assert s == 403, (s, m)
            s, m, _h = c.post({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}},
                              OP, mirror=False)
            assert s == 400 and m["error"]["code"] == -32022 and m["error"]["data"]["supported"] == ["2026-07-28"], m
            msg = {"jsonrpc": "2.0", "id": 9, "method": "tools/list", "params": {"_meta": META}}
            assert c.post(msg, OP, headers={"Mcp-Method": "tools/call"})[0] == 400, "header mismatch"

        @test("stdio: heart-mcp-stdio relays with the environment token only (P4-TOOL-TRANSPORT)")
        def _():
            assert STDIO.exists(), STDIO
            lines = [{"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {"_meta": META}},
                     {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {"_meta": META}},
                     {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}}]
            feed = "\n".join(json.dumps(x) for x in lines) + "\n"
            url = f"http://127.0.0.1:{PLAIN}{MCP}"
            env = {k: v for k, v in os.environ.items() if k != "HEART_TOKEN"}
            out = subprocess.run([str(STDIO), url], input=feed, capture_output=True, text=True, timeout=30, env=env)
            got = [json.loads(x) for x in out.stdout.splitlines()]
            assert len(got) == 2, out.stdout
            assert got[0]["result"]["supportedVersions"] == ["2026-07-28"] and "error" in got[1], got
            out = subprocess.run([str(STDIO), url], input=feed, capture_output=True, text=True, timeout=30,
                                 env=dict(env, HEART_TOKEN=token("operator", "public", "heart.read")))
            got = [json.loads(x) for x in out.stdout.splitlines()]
            assert len(got) == 2 and "result" in got[1], got
    finally:
        d.stop()
        plain.stop()
    passed = sum(r["passed"] for r in results)
    (run.ROOT / "conformance" / "mcp-results.json").write_text(
        json.dumps({"passed": passed, "total": len(results), "measures": run.measures, "tests": results}, indent=1) + "\n")
    print(f"\n{passed}/{len(results)} passed")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
