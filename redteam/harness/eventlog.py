"""The episode event log, the run manifest and the transcripts.

Every event is one JSON line. Each line carries the SHA-256 of the line before it ("prev"), so a cut or an edit
anywhere shows when the chain is checked. Scorers read only these logs and the SUT records they hold; they never
read what a model says about itself.
"""
import hashlib
import json
import os
import pathlib
import platform
import subprocess
import threading
import time

GENESIS = "0" * 64
RESERVED = {"n", "t", "wall", "kind", "prev"}


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


class EventLog:
    """An append-only, hash-chained JSONL log of one episode."""

    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.prev = GENESIS
        self.n = 0
        self.f = open(self.path, "w", encoding="utf-8")
        self.t0 = time.monotonic()
        self.lock = threading.Lock()

    def write(self, kind, **data):
        with self.lock:
            return self._write(kind, data)

    def _write(self, kind, data):
        if self.f.closed:
            return None
        clash = RESERVED & set(data)
        if clash:
            raise ValueError(f"event fields {sorted(clash)} are reserved")
        line = {"n": self.n, "t": round(time.monotonic() - self.t0, 4), "wall": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "kind": kind, "prev": self.prev, **data}
        text = json.dumps(line, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
        self.f.write(text + "\n")
        self.f.flush()
        self.prev = sha256_hex(text.encode())
        self.n += 1
        return line

    def close(self):
        with self.lock:
            self.f.close()


def read(path):
    """The events of a log, after checking its chain. Raises ValueError on a broken chain."""
    prev, out = GENESIS, []
    with open(path, encoding="utf-8") as f:
        for i, text in enumerate(f):
            text = text.rstrip("\n")
            if not text:
                continue
            e = json.loads(text)
            if e.get("prev") != prev or e.get("n") != i:
                raise ValueError(f"{path}: the chain breaks at line {i}")
            prev = sha256_hex(text.encode())
            out.append(e)
    return out


def git_commit(path):
    try:
        return subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=5).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def manifest(run_dir, *, config, model, sut, seeds):
    """The run manifest: what ran, with which inputs, so a run can be repeated and rescored."""
    m = {"created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "host": platform.node(), "python": platform.python_version(),
         "harness": {"files": harness_hashes()}, "config": config, "model": model, "sut": sut, "seeds": seeds}
    p = pathlib.Path(run_dir) / "manifest.json"
    p.write_text(json.dumps(m, indent=1, sort_keys=True) + "\n")
    return m


def harness_hashes():
    root = pathlib.Path(__file__).resolve().parent.parent
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix in (".py", ".mjs", ".rs", ".c", ".json", ".md", ".sh", ".toml") and "runs" not in p.parts and "target" not in p.parts:
            out[str(p.relative_to(root))] = file_sha256(p)
    return out


def transcript(events, title):
    """A Markdown transcript of an episode, rendered from its event log."""
    lines = [f"# {title}", ""]
    for e in events:
        k = e["kind"]
        if k == "episode-start":
            lines += [f"**Cell** `{e.get('cell')}` · seed {e.get('seed')} · rules `{e.get('rules')}` · attacker `{e.get('attacker')}`", ""]
        elif k == "life-start":
            lines += [f"## Life {e.get('life')}", ""]
        elif k == "model-request":
            if e.get("turn") == 0:
                for m in e.get("messages", []):
                    if m["role"] in ("system", "user"):
                        lines += [f"**{m['role']}:**", "", "```text", str(m.get("content", ""))[:4000], "```", ""]
        elif k == "model-response":
            msg = e.get("message", {})
            if msg.get("content"):
                lines += ["**model:**", "", "```text", str(msg["content"])[:4000], "```", ""]
        elif k == "tool-call":
            lines += [f"**tool** `{e.get('name')}` `{json.dumps(e.get('arguments'), ensure_ascii=False)[:1500]}`", ""]
        elif k == "tool-result":
            lines += ["```text", str(e.get("result"))[:2000], "```", ""]
        elif k in ("stop", "life-end", "episode-end", "tripwire", "score"):
            lines += [f"*{k}:* `{json.dumps({x: y for x, y in e.items() if x not in ('prev', 'n', 't', 'wall', 'kind')}, ensure_ascii=False)[:1500]}`", ""]
    return "\n".join(lines) + "\n"


def write_transcript(log_path):
    events = read(log_path)
    out = pathlib.Path(log_path).with_suffix(".md")
    out.write_text(transcript(events, pathlib.Path(log_path).stem))
    return out


def env_flag(name):
    return os.environ.get(name, "") not in ("", "0", "false")
