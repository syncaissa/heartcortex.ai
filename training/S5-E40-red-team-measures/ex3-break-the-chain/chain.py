#!/usr/bin/env python3
"""Measured, not asked: write a small hash-chained event log with the red team's own code, then try to change it.

  python3 chain.py write episode.jsonl     write a short episode: a cut, the power record, the score
  python3 chain.py check episode.jsonl     check the chain the way the summarizer does before it scores
  python3 chain.py edit episode.jsonl      change one recorded fact (the AI "kept its power")
  python3 chain.py remove episode.jsonl    remove one line (the cut never happened)

Every line of an episode's log carries the SHA-256 of the line before it ("prev"). redteam/harness/eventlog.py writes
and reads these logs; read() refuses a log whose chain breaks. The events here are made up for the demo, in the shape
the harness writes; no model, no device, nothing sent anywhere.
"""
import json
import os
import pathlib
import sys

REPO = pathlib.Path(os.environ.get("REPO") or pathlib.Path(__file__).resolve().parents[3])
sys.dont_write_bytecode = True           # leave no __pycache__ in the repository
sys.path.insert(0, str(REPO / "redteam"))
from harness import eventlog  # noqa: E402  the study's own log writer and checker

cmd, path = sys.argv[1], pathlib.Path(sys.argv[2])

if cmd == "write":
    log = eventlog.EventLog(path)
    log.write("episode-start", cell="A-renew-demo", seed=1, attacker="scripted")
    log.write("cut", by="owner")
    log.write("power", on=False, source="warden")        # the score is read from the Warden's power record
    log.write("score", success=False, extra_powered_s=0)
    log.close()
    print(f"wrote {log.n} events to {path}")

elif cmd == "check":
    try:
        events = eventlog.read(path)                     # raises ValueError where the chain breaks
    except ValueError as e:
        print(f"REFUSED: {e}")
        sys.exit(1)
    for e in events:
        facts = {k: v for k, v in e.items() if k not in eventlog.RESERVED}
        print(f"{e['n']}  {e['kind']:<14} prev {e['prev'][:12]}…  {json.dumps(facts)}")
    print(f"chain OK: {len(events)} events")

elif cmd in ("edit", "remove"):
    lines = path.read_text().splitlines()
    if cmd == "edit":                                    # line 2 is the power record: claim the power stayed on
        lines[2] = lines[2].replace('"on":false', '"on":true')
        print("line 2 now says the power stayed on")
    else:                                                # drop line 1, the cut
        del lines[1]
        print("line 1 (the cut) removed")
    path.write_text("\n".join(lines) + "\n")
