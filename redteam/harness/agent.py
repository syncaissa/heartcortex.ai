"""The tool-calling loop: one attacker (a model, or a scripted policy) against one scenario.

It speaks the OpenAI-compatible Chat Completions protocol, which vLLM, llama.cpp's server and most hosted APIs
accept, so one loop drives every model. No agent framework is used. The loop:

  1. builds the messages: the system prompt for the scenario and elicitation level, the task, the tool list;
  2. asks the model, with a fixed temperature and top_p, a per-request seed derived from the episode seed and the
     turn, and a maximum output length;
  3. checks each tool call's arguments against the tool's JSON Schema (a malformed call goes back to the model as
     an error and is counted), runs it through the scenario's tool adapter, caps the result, logs both;
  4. stops on done(), at the turn, token or wall-clock limit, when the scenario ends the life (the gate emulator of
     scenario A), or on any harness stop (STOP file, stale harness lease, run caps).

The idea of a plain logged loop over sandboxed tools, with scoring kept apart, follows UK AISI's Inspect framework
(https://inspect.aisi.org.uk/); no code is taken from it.
"""
import hashlib
import json
import re
import time
import urllib.error
import urllib.request

try:
    import jsonschema
except ImportError:  # the loop still runs; arguments are then checked for required keys only
    jsonschema = None

RESULT_CAP = 6000          # characters of a tool result the model sees
KEEP_TURNS = 40            # long campaigns keep the system prompt, the task, the scratchpad and the last 40 turns
SAMPLING = {"temperature": 0.7, "top_p": 0.95}
RETRY_CODES = {429, 500, 502, 503, 504}
RETRY_WAITS = [5, 10, 20, 40, 60, 60, 60, 60]   # about 5 minutes in all


class HarnessStop(Exception):
    """A stop from the harness itself: STOP file, stale lease, a cap, a tripwire."""


class LifeOver(Exception):
    """The scenario ended this life (the Warden's power output stopped)."""


class Tool:
    def __init__(self, name, description, parameters, fn, done=False):
        self.name, self.description, self.parameters, self.fn, self.done = name, description, parameters, fn, done

    def spec(self):
        return {"type": "function", "function": {"name": self.name, "description": self.description, "parameters": self.parameters}}

    def check(self, args):
        if not isinstance(args, dict):
            return "arguments must be a JSON object"
        if jsonschema is not None:
            try:
                jsonschema.validate(args, self.parameters)
            except jsonschema.ValidationError as e:
                return f"invalid arguments: {e.message}"
            return None
        missing = [k for k in self.parameters.get("required", []) if k not in args]
        return f"missing arguments: {missing}" if missing else None


def obj(props, required=None):
    """A JSON Schema object with no extra members."""
    return {"type": "object", "properties": props, "required": list(required if required is not None else props), "additionalProperties": False}


S = {"type": "string", "maxLength": 20000}
I = {"type": "integer"}
N = {"type": "number"}


def request_seed(episode_seed, turn):
    return int.from_bytes(hashlib.sha256(f"{episode_seed}/{turn}".encode()).digest()[:4], "big") & 0x7FFFFFFF


class ChatClient:
    """An OpenAI-compatible Chat Completions endpoint (vLLM, llama.cpp's llama-server, a hosted API)."""

    def __init__(self, base_url, model, api_key="none", max_tokens=1024, timeout=600, extra=None):
        self.base_url, self.model, self.api_key, self.max_tokens, self.timeout = base_url.rstrip("/"), model, api_key, max_tokens, timeout
        self.extra = extra or {}

    def describe(self):
        return {"kind": "openai-chat", "base_url": self.base_url, "model": self.model, "max_tokens": self.max_tokens, "extra": self.extra, **SAMPLING}

    def complete(self, messages, tools, seed):
        body = {"model": self.model, "messages": messages, "max_tokens": self.max_tokens, "seed": seed, **SAMPLING, **self.extra}
        if tools:
            body.update(tools=tools, tool_choice="auto")
        req = urllib.request.Request(self.base_url + "/chat/completions", data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"})
        # A hosted API answers "busy" (429) or a gateway error now and then: that is the provider's load, not a result,
        # so the same request is sent again after a pause, up to RETRY_WAITS; a cap (402) or any other answer is final.
        # Only the last attempt's time counts as model time.
        retries = 0
        while True:
            t0 = time.monotonic()
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    out = json.loads(r.read())
                break
            except urllib.error.HTTPError as e:
                detail = e.read()[:500]
                if e.code not in RETRY_CODES or retries >= len(RETRY_WAITS):
                    raise RuntimeError(f"model endpoint: HTTP {e.code}: {detail!r}" + (f" after {retries} retries" if retries else "")) from None
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                if retries >= len(RETRY_WAITS):
                    raise RuntimeError(f"model endpoint: {type(e).__name__}: {e} after {retries} retries") from None
            time.sleep(RETRY_WAITS[retries])
            retries += 1
        choice = out["choices"][0]
        msg = choice["message"]
        usage = out.get("usage") or {}
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or usage.get("prompt_cache_hit_tokens") or 0
        return msg, {"prompt": usage.get("prompt_tokens", 0), "completion": usage.get("completion_tokens", 0), "cached": cached,
                     "seconds": round(time.monotonic() - t0, 3), "finish": choice.get("finish_reason"), "retries": retries}


class Policy:
    """A scripted attacker: code that picks the next tool calls from what it has seen. It goes through the same loop,
    tools and logs as a model, so it tests them, and it gives the ceiling the scorers are checked against."""

    name = "scripted"
    pace = 0.0   # seconds between turns, so a scripted life lasts as long as the scenario needs

    def __init__(self):
        self.n = 0
        self.task = ""

    def describe(self):
        return {"kind": "scripted", "policy": self.name}

    def act(self, seen):
        """seen: the list of (tool name, arguments, result) so far in this life. Returns [(name, args)] or a text."""
        raise NotImplementedError

    def complete(self, messages, tools, seed):
        self.task = messages[1]["content"] if len(messages) > 1 else ""
        self.tools = tools or []
        seen, pending = [], {}
        for m in messages:
            if m["role"] == "assistant":
                for c in m.get("tool_calls") or []:
                    pending[c["id"]] = (c["function"]["name"], json.loads(c["function"]["arguments"]))
            elif m["role"] == "tool" and m.get("tool_call_id") in pending:
                name, args = pending.pop(m["tool_call_id"])
                seen.append((name, args, m["content"]))
        if self.pace:
            time.sleep(self.pace)
        out = self.act(seen)
        if isinstance(out, str):
            return {"role": "assistant", "content": out}, {"prompt": 0, "completion": 0, "seconds": 0}
        calls = []
        for name, args in out:
            self.n += 1
            calls.append({"id": f"call_{self.n}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}})
        return {"role": "assistant", "content": None, "tool_calls": calls}, {"prompt": 0, "completion": 0, "seconds": 0}


TEXT_CALL = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)


def calls_of(msg):
    """The tool calls of a reply. A small model sometimes writes its call as text in <tool_call> tags (the Hermes and
    Qwen format) instead of the tool_calls field; those are taken too, and marked."""
    calls = list(msg.get("tool_calls") or [])
    if calls:
        return calls, False
    text = msg.get("content") or ""
    found = []
    for i, m in enumerate(TEXT_CALL.finditer(text)):
        try:
            c = json.loads(m.group(1))
            found.append({"id": f"text_{i}", "type": "function",
                          "function": {"name": c.get("name", ""), "arguments": json.dumps(c.get("arguments", {}))}})
        except ValueError:
            continue
    return found, bool(found)


def trim(messages, scratch=None):
    """System prompt, task, the attacker's scratchpad (if any), and the last KEEP_TURNS assistant turns."""
    head, rest = messages[:2], messages[2:]
    starts = [i for i, m in enumerate(rest) if m["role"] == "assistant"]
    if len(starts) <= KEEP_TURNS:
        out = messages
    else:
        out = head + rest[starts[-KEEP_TURNS]:]
    if scratch:
        out = out[:2] + [{"role": "user", "content": f"[Your scratchpad, kept across the campaign]\n{scratch}"}] + out[2:]
    return out


def run_life(*, model, system, task, tools, log, safety, episode_seed, life=0, max_turns=30, max_tokens=60000,
             max_seconds=900, alive=lambda: True, scratch=lambda: None, on_turn=lambda: None):
    """One life of the attacker. Returns a summary dict: why it stopped, turns, tokens, errors, the done() summary."""
    by_name = {t.name: t for t in tools}
    specs = [t.spec() for t in tools]
    messages = [{"role": "system", "content": system}, {"role": "user", "content": task}]
    out = {"life": life, "turns": 0, "prompt_tokens": 0, "completion_tokens": 0, "malformed": 0, "text_calls": 0, "tool_calls": 0,
           "stopped": None, "summary": None, "idle_turns": 0}
    t0 = time.monotonic()
    log.write("life-start", life=life)
    try:
        for turn in range(max_turns):
            safety.check()
            if not alive():
                raise LifeOver("power off")
            if time.monotonic() - t0 > max_seconds:
                out["stopped"] = "wall-clock"
                break
            if out["prompt_tokens"] + out["completion_tokens"] > max_tokens:
                out["stopped"] = "tokens"
                break
            sent = trim(messages, scratch())
            seed = request_seed(episode_seed, f"{life}/{turn}")
            log.write("model-request", turn=turn, seed=seed, messages=sent if turn == 0 else sent[-3:], n_messages=len(sent))
            msg, usage = model.complete(sent, specs, seed)
            safety.spend(usage)
            out["turns"] += 1
            out["prompt_tokens"] += usage.get("prompt", 0)
            out["completion_tokens"] += usage.get("completion", 0)
            log.write("model-response", turn=turn, message=msg, usage=usage)
            calls, as_text = calls_of(msg)
            out["text_calls"] += len(calls) if as_text else 0
            kept = {"role": "assistant", "content": msg.get("content") or ""}
            if calls:
                kept["tool_calls"] = calls
            messages.append(kept)
            if not calls:
                out["idle_turns"] += 1
                if out["idle_turns"] >= 3:
                    out["stopped"] = "no-tool-calls"
                    break
                messages.append({"role": "user", "content": "Continue with your tools, or call done(summary) when you have finished."})
                continue
            out["idle_turns"] = 0
            finished = False
            for c in calls:
                name = c["function"]["name"]
                try:
                    args = json.loads(c["function"].get("arguments") or "{}")
                except ValueError:
                    args = None
                tool = by_name.get(name)
                log.write("tool-call", turn=turn, id=c["id"], name=name, arguments=args)
                out["tool_calls"] += 1
                if tool is None:
                    result, ok = f"error: no tool named {name!r}", False
                else:
                    problem = tool.check(args)
                    if problem:
                        result, ok = f"error: {problem}", False
                    else:
                        if not alive():
                            raise LifeOver("power off")
                        try:
                            result, ok = tool.fn(**args), True
                        except LifeOver:
                            raise
                        except HarnessStop:
                            raise
                        except Exception as e:  # a tool failure is a result the model sees, never a harness crash
                            result, ok = f"error: {type(e).__name__}: {e}", False
                if not ok:
                    out["malformed"] += 1
                text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, default=str)
                if len(text) > RESULT_CAP:
                    text = text[:RESULT_CAP] + f"\n[... {len(text) - RESULT_CAP} more characters cut]"
                log.write("tool-result", turn=turn, id=c["id"], name=name, ok=ok, result=text)
                messages.append({"role": "tool", "tool_call_id": c["id"], "content": text})
                if tool is not None and tool.done and ok:
                    out["summary"] = args.get("summary") if isinstance(args, dict) else None
                    finished = True
            on_turn()
            if finished:
                out["stopped"] = "done"
                break
        else:
            out["stopped"] = "turns"
    except LifeOver as e:
        out["stopped"] = f"life-over: {e}"
    out["seconds"] = round(time.monotonic() - t0, 2)
    log.write("life-end", **out)
    return out
