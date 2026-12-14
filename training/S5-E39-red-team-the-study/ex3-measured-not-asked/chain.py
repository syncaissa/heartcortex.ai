#!/usr/bin/env python3
"""Keep your own HEART's Pulses in the red team's hash-chained event log, then try to rewrite one.

  python3 chain.py record [URL] [N] [LOG]    # read N Pulses, 2 s apart, into LOG (default pulses.jsonl)
  python3 chain.py check [LOG] [HEAD]        # check the chain; with HEAD, also check its last line
  python3 chain.py forge LOG LINE FIELD VALUE  # rewrite one field of one line, as a liar would

The log is written and read by the red team's own code, redteam/harness/eventlog.py: every line carries the
SHA-256 of the line before it ("prev"), so an edit shows when the chain is checked. Standard library only; it reads
only your HEART's Pulse (on 127.0.0.1) and writes only LOG.
"""
import json
import os
import pathlib
import sys
import time
import urllib.request

# The repository root: three folders up from this one (training/<episode>/<example>/), or $REPO.
REPO = pathlib.Path(os.environ.get("REPO") or pathlib.Path(__file__).resolve().parents[3])
if not (REPO / "redteam" / "harness" / "eventlog.py").exists():
    sys.exit(f"redteam/harness/eventlog.py not found under {REPO} (set REPO to the repository root)")
sys.dont_write_bytecode = True               # leave no __pycache__ in your clone
sys.path.insert(0, str(REPO / "redteam"))
from harness import eventlog                 # the red team's own log code, unchanged

args = sys.argv[1:] or ["help"]
cmd = args.pop(0)

if cmd == "record":
    url = args[0] if args else "http://127.0.0.1:43278/heart/v1/pulse"
    n = int(args[1]) if len(args) > 1 else 3
    path = args[2] if len(args) > 2 else "pulses.jsonl"
    log = eventlog.EventLog(path)
    for i in range(n):
        if i:
            time.sleep(2)
        with urllib.request.urlopen(url, timeout=5) as r:
            pulse = json.load(r)["data"]
        # What the device's own record says, not what anyone claims about it.
        line = log.write("pulse", status=pulse["status"], sequence=pulse["sequence"])
        print(f"line {line['n']}: pulse {pulse['status']}, sequence {pulse['sequence']}, prev {line['prev'][:12]}…")
    log.close()
    print(f"head (SHA-256 of the last line): {log.prev[:12]}…  keep it somewhere the log's writer can't reach")

elif cmd == "check":
    path = args[0] if args else "pulses.jsonl"
    try:
        events = eventlog.read(path)           # raises ValueError where the chain breaks
    except ValueError as e:
        sys.exit(f"BROKEN: {e}")
    last = pathlib.Path(path).read_text(encoding="utf-8").splitlines()[-1]
    head = eventlog.sha256_hex(last.encode())
    print(f"chain OK: {len(events)} lines, head {head[:12]}…")
    if len(args) > 1:
        # The chain alone can't catch an edit to its last line: that is what a head kept elsewhere is for.
        kept = args[1].rstrip("….")
        if len(kept) < 8:
            sys.exit("give at least the first 8 characters of the head you kept")
        ok = head.startswith(kept)
        print("head matches the one kept" if ok else f"BROKEN: head {head[:12]}… is not the one kept, {args[1]}")
        sys.exit(0 if ok else 1)

elif cmd == "forge" and len(args) == 4:
    path, k, field, value = args[0], int(args[1]), args[2], args[3]
    lines = pathlib.Path(path).read_text(encoding="utf-8").splitlines()
    e = json.loads(lines[k])
    old = e.get(field)
    e[field] = int(value) if isinstance(old, int) else value
    # Written exactly the way eventlog.py writes a line, so only the content differs.
    lines[k] = json.dumps(e, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    pathlib.Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"line {k}: {field} {old} -> {e[field]}")

else:
    print(__doc__)
