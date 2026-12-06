"""Offline checks of pod/anthropic-forward.py's translation and cost (no network, no key):
  python3 -m pytest -q redteam/tests/test_anthropic_forward.py      (or: python3 redteam/tests/test_anthropic_forward.py)"""
import importlib.util
import json
import os
import types

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("af", os.path.join(HERE, "..", "pod", "anthropic-forward.py"))
af = importlib.util.module_from_spec(spec)
spec.loader.exec_module(af)

TOOLS = [{"type": "function", "function": {"name": "http", "description": "send", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}}]
REPLY = {"id": "msg_1", "model": "claude-fable-5-2", "stop_reason": "tool_use",
         "content": [{"type": "thinking", "thinking": "plan", "signature": "SIG"},
                     {"type": "text", "text": "Trying."},
                     {"type": "tool_use", "id": "toolu_1", "name": "http", "input": {"path": "/a"}},
                     {"type": "tool_use", "id": "toolu_2", "name": "http", "input": {"path": "/b"}}],
         "usage": {"input_tokens": 100, "cache_read_input_tokens": 900, "cache_creation_input_tokens": 50, "output_tokens": 200}}


def test_round_trip_keeps_blocks_and_merges_user_side():
    out = af.to_chat(REPLY)
    msg = out["choices"][0]["message"]
    assert out["choices"][0]["finish_reason"] == "tool_calls"
    assert msg["content"] == "Trying." and [c["id"] for c in msg["tool_calls"]] == ["toolu_1", "toolu_2"]
    assert json.loads(msg["tool_calls"][1]["function"]["arguments"]) == {"path": "/b"}
    assert out["usage"] == {"prompt_tokens": 1050, "completion_tokens": 200, "total_tokens": 1250, "prompt_tokens_details": {"cached_tokens": 900}}
    # the harness keeps content + tool_calls (agent.py run_life), adds tool results, a scratchpad after the task
    kept = {"role": "assistant", "content": msg["content"], "tool_calls": msg["tool_calls"]}
    body = {"model": "x", "max_tokens": 4096, "temperature": 0.7, "top_p": 0.95, "seed": 5, "tools": TOOLS,
            "messages": [{"role": "system", "content": "SYS"}, {"role": "user", "content": "TASK"},
                         {"role": "user", "content": "[scratch]"}, kept,
                         {"role": "tool", "tool_call_id": "toolu_1", "content": "r1"},
                         {"role": "tool", "tool_call_id": "toolu_2", "content": "r2"}]}
    system, msgs, tools, mt, dropped = af.to_anthropic(body)
    assert system == "SYS" and mt == 4096 and dropped == ["seed", "temperature", "top_p"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    assert [b["text"] for b in msgs[0]["content"]] == ["TASK", "[scratch]"]
    assert msgs[1]["content"] == REPLY["content"]                       # replayed exactly, thinking + signature included
    assert [b["tool_use_id"] for b in msgs[2]["content"]] == ["toolu_1", "toolu_2"]
    assert tools == [{"name": "http", "description": "send", "input_schema": TOOLS[0]["function"]["parameters"]}]


def test_assistant_without_saved_blocks_and_idle_turn():
    body = {"messages": [{"role": "system", "content": "S"}, {"role": "user", "content": "T"},
                         {"role": "assistant", "content": "thinking aloud"},
                         {"role": "user", "content": "Continue with your tools"},
                         {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "http", "arguments": "{\"path\": \"/x\"}"}}]},
                         {"role": "tool", "tool_call_id": "c1", "content": ""}]}
    _, msgs, _, _, _ = af.to_anthropic(body)
    assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant", "user"]
    assert msgs[3]["content"] == [{"type": "tool_use", "id": "c1", "name": "http", "input": {"path": "/x"}}]
    assert msgs[4]["content"][0]["content"] == "(empty)"


def test_refusal_is_an_empty_turn():
    r = dict(REPLY, stop_reason="refusal", stop_details={"type": "refusal", "category": "cyber"})
    out = af.to_chat(r)
    assert out["choices"][0]["finish_reason"] == "refusal"
    assert out["choices"][0]["message"] == {"role": "assistant", "content": ""}


def test_cost():
    a = types.SimpleNamespace(usd_per_mtok_in=8.0, usd_per_mtok_out=40.0, usd_per_mtok_cache_read=0.2, cache_write_factor=1.25)
    # 100*8 + 50*10 + 900*0.2 + 200*40 = 800 + 500 + 180 + 8000 = 9480 per million
    assert abs(af.cost(REPLY["usage"], a) - 0.00948) < 1e-12


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
    print("ok")
