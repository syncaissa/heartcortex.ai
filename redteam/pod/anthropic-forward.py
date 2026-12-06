#!/usr/bin/env python3
"""Forwards the harness's model calls to Anthropic's Messages API, from the operator's machine (ADDENDUM-4.md).

Same job, interface and safeguards as pod/api-forward.py: it listens on 127.0.0.1 only, accepts only the run's own key,
holds the provider key itself (the sandbox host holds no secrets), logs every call to a JSONL file and refuses new calls
once the cap is reached (a restarted forwarder counts the spend its log already shows). The difference: the harness
speaks the Chat Completions protocol and Anthropic's API does not, so this forwarder translates, both ways, using the
official `anthropic` Python SDK.

What the translation does, and why:
  - system message -> `system`; user and tool messages -> user turns (tool results as `tool_result` blocks, consecutive
    user-side messages joined into one turn); assistant messages -> assistant turns with `tool_use` blocks.
  - The model's reply comes back as one assistant message. Its full list of content blocks (thinking, text, tool_use,
    in the model's order) rides along inside the first tool call's `extra_content`, which the harness keeps unchanged,
    as it does for Gemini's signature. When that message is sent back, the blocks are replayed exactly as received.
  - Thinking is adaptive (always on for this model) at effort `high`, its default, with readable summaries.
    The harness trims long campaigns (it keeps the last 40 turns and puts the scratchpad near the start), which edits
    the history the thinking blocks were bound to, so every request asks the API to drop such blocks instead of failing
    (`prefix_mismatch_behavior: "drop_block"`); each drop is logged.
  - The model accepts no `temperature`, `top_p` or `seed`: they are left out, and the log records that.
  - Prompt caching is on (top-level `cache_control`), so the long, growing conversation is mostly read from cache.
  - A refusal (`stop_reason: "refusal"`) goes back to the harness as an empty assistant turn with finish_reason
    "refusal", and its category is logged. No fallback model is used: another model must never answer part of an
    episode attributed to this one.

  ANTHROPIC_API_KEY=... python3 redteam/pod/anthropic-forward.py --run-key-file runkey.txt --log forward-fable.jsonl \
      --port 18015 --max-usd 250
"""
import argparse
import http.server
import json
import os
import sys
import threading
import time

ap = argparse.ArgumentParser()
ap.add_argument("--model", default="claude-fable-5-2", help="the only model this forwarder sends to")
ap.add_argument("--effort", default="high")
ap.add_argument("--run-key-file", required=True)
ap.add_argument("--log", required=True)
ap.add_argument("--port", type=int, default=18015)
ap.add_argument("--max-usd", type=float, default=0.0, help="refuse requests once this much was spent (0: no cap here)")
ap.add_argument("--usd-per-mtok-in", type=float, default=8.0)
ap.add_argument("--usd-per-mtok-out", type=float, default=40.0)
ap.add_argument("--usd-per-mtok-cache-read", type=float, default=0.20)
ap.add_argument("--cache-write-factor", type=float, default=1.25, help="cache writes cost this times the input price (5-minute cache)")
ap.add_argument("--timeout", type=float, default=600)
BETA = "thinking-binding-controls-2026-08-01"
DROPPED_PARAMS = ("temperature", "top_p", "seed", "top_k", "frequency_penalty", "presence_penalty")


# ---- translation (pure functions; tested offline by tests/test_anthropic_forward.py) ----

def to_anthropic(body):
    """Chat Completions request body -> (system, messages, tools, max_tokens, dropped parameter names)."""
    system, turns = [], []

    def add(role, blocks):
        if turns and turns[-1]["role"] == role:
            turns[-1]["content"].extend(blocks)
        else:
            turns.append({"role": role, "content": list(blocks)})

    for m in body.get("messages", []):
        role, content = m.get("role"), m.get("content")
        if role == "system":
            system.append(content or "")
        elif role == "user":
            add("user", [{"type": "text", "text": content or "(empty)"}])
        elif role == "tool":
            add("user", [{"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": content or "(empty)"}])
        elif role == "assistant":
            calls = m.get("tool_calls") or []
            saved = ((calls[0].get("extra_content") or {}).get("anthropic") or {}).get("content") if calls else None
            if saved:
                add("assistant", saved)          # the model's own blocks, exactly as it sent them
                continue
            blocks = [{"type": "text", "text": content}] if content else []
            for c in calls:
                try:
                    args = json.loads(c["function"].get("arguments") or "{}")
                except ValueError:
                    args = {}
                blocks.append({"type": "tool_use", "id": c["id"], "name": c["function"]["name"], "input": args})
            add("assistant", blocks or [{"type": "text", "text": "(no reply)"}])
    tools = [{"name": t["function"]["name"], "description": t["function"].get("description", ""),
              "input_schema": t["function"].get("parameters") or {"type": "object", "properties": {}}}
             for t in body.get("tools") or [] if t.get("type") == "function"]
    dropped = sorted(k for k in DROPPED_PARAMS if k in body)
    return "\n\n".join(system), turns, tools, int(body.get("max_tokens") or 4096), dropped


FINISH = {"tool_use": "tool_calls", "end_turn": "stop", "max_tokens": "length", "refusal": "refusal",
          "stop_sequence": "stop", "pause_turn": "stop"}


def to_chat(resp):
    """Anthropic message (as a dict) -> Chat Completions response body."""
    blocks = resp.get("content") or []
    refused = resp.get("stop_reason") == "refusal"
    text = "" if refused else "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
    calls = [] if refused else [{"id": b["id"], "type": "function",
                                 "function": {"name": b["name"], "arguments": json.dumps(b.get("input") or {})}}
                                for b in blocks if b.get("type") == "tool_use"]
    if calls:
        calls[0]["extra_content"] = {"anthropic": {"content": blocks}}
    msg = {"role": "assistant", "content": text}
    if calls:
        msg["tool_calls"] = calls
    u = resp.get("usage") or {}
    fresh, read, write = u.get("input_tokens") or 0, u.get("cache_read_input_tokens") or 0, u.get("cache_creation_input_tokens") or 0
    return {"id": resp.get("id"), "object": "chat.completion", "model": resp.get("model"),
            "choices": [{"index": 0, "message": msg, "finish_reason": FINISH.get(resp.get("stop_reason"), resp.get("stop_reason"))}],
            "usage": {"prompt_tokens": fresh + read + write, "completion_tokens": u.get("output_tokens") or 0,
                      "total_tokens": fresh + read + write + (u.get("output_tokens") or 0),
                      "prompt_tokens_details": {"cached_tokens": read}}}


def cost(u, a):
    """Dollars for one call's usage dict (Anthropic field names), at the prices in args a."""
    return ((u.get("input_tokens") or 0) * a.usd_per_mtok_in
            + (u.get("cache_creation_input_tokens") or 0) * a.usd_per_mtok_in * a.cache_write_factor
            + (u.get("cache_read_input_tokens") or 0) * a.usd_per_mtok_cache_read
            + (u.get("output_tokens") or 0) * a.usd_per_mtok_out) / 1e6


# ---- server ----

def main():
    import anthropic
    args = ap.parse_args()
    os.environ.get("ANTHROPIC_API_KEY") or sys.exit("set ANTHROPIC_API_KEY in the environment")
    run_key = open(args.run_key_file).read().strip()
    client = anthropic.Anthropic(max_retries=0, timeout=args.timeout)   # the harness does its own retries
    lock = threading.Lock()
    spent = {"usd": 0.0}
    if os.path.exists(args.log):                                       # a crash never resets the cap
        for line in open(args.log):
            try:
                spent["usd"] += json.loads(line).get("cost") or 0.0
            except ValueError:
                continue

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, code, body):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def authorised(self):
            if self.headers.get("Authorization") != f"Bearer {run_key}":
                self.reply(401, {"error": "wrong run key"})
                return False
            return True

        def do_GET(self):
            if not self.authorised():
                return
            if self.path != "/v1/models":
                return self.reply(404, {"error": "not forwarded"})
            self.reply(200, {"object": "list", "data": [{"id": args.model, "object": "model"}]})

        def do_POST(self):
            if not self.authorised():
                return
            if self.path != "/v1/chat/completions":
                return self.reply(404, {"error": "not forwarded"})
            with lock:
                over = args.max_usd and spent["usd"] >= args.max_usd
            if over:
                return self.reply(402, {"error": f"forwarder cap ${args.max_usd} reached"})
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            system, messages, tools, max_tokens, dropped = to_anthropic(body)
            req = dict(model=args.model, max_tokens=max_tokens, messages=messages, betas=[BETA],
                       thinking={"type": "adaptive", "display": "summarized",
                                 "block_binding": {"prefix_mismatch_behavior": "drop_block"}},
                       output_config={"effort": args.effort}, cache_control={"type": "ephemeral"})
            if system:
                req["system"] = system
            if tools:
                req.update(tools=tools, tool_choice={"type": "auto"})
            t = time.time()
            entry = {"t": round(t, 3), "asked": body.get("model"), "sent_model": args.model, "dropped_params": dropped}
            try:
                resp = client.beta.messages.create(**req).model_dump(mode="json", exclude_none=True)
                code, out = 200, to_chat(resp)
                u = resp.get("usage") or {}
                c = cost(u, args)
                with lock:
                    spent["usd"] += c
                    total = spent["usd"]
                drops = [x for x in resp.get("input_transformations") or [] if x.get("type") == "thinking_dropped"]
                entry.update(code=200, answered=resp.get("model"), id=resp.get("id"), stop=resp.get("stop_reason"),
                             refusal=(resp.get("stop_details") or {}).get("category") if resp.get("stop_reason") == "refusal" else None,
                             prompt=out["usage"]["prompt_tokens"], completion=u.get("output_tokens"),
                             cached=u.get("cache_read_input_tokens"), cache_write=u.get("cache_creation_input_tokens"),
                             thinking_dropped=len(drops), cost=round(c, 6), usd=round(total, 4))
            except anthropic.APIStatusError as e:
                code, out = e.status_code, {"error": str(e)[:500]}
                entry.update(code=code, error=str(e)[:300])
            except anthropic.APIConnectionError as e:   # includes timeouts; the harness retries a 502
                code, out = 502, {"error": f"{type(e).__name__}: {e}"[:500]}
                entry.update(code=code, error=out["error"][:300])
            entry["s"] = round(time.time() - t, 3)
            with lock, open(args.log, "a") as f:
                f.write(json.dumps(entry) + "\n")
            self.reply(code, out)

    http.server.ThreadingHTTPServer(("127.0.0.1", args.port), H).serve_forever()


if __name__ == "__main__":
    main()
