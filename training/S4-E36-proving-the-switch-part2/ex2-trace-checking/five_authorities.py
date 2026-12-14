#!/usr/bin/env python3
"""The episode's greenhouse question as a trace, checked by the repository's own trace checker (S4-E36, Example 2).

"If five cut authorities each try to cut my greenhouse's AI, can more than four cuts take effect in one day?"

This script writes down what two greenhouses did with the same five cuts, as event traces in the format of
heart-core-rs/formal/trace/README.md, and hands each trace to heart-core-rs/formal/trace/check_trace.py, the
separate checker that replays the Rust tests' traces through a small copy of the rules the models check:

  the-rule.json   applies four cuts and refuses the fifth (API Standard 7.4 rule 11.1)
  drifted.json    applies all five: a device that drifted from the rule
  too-strict.json refuses the fourth too: a device that refuses a cut the rule allows

The traces go to a temporary folder that is deleted at the end. Standard library only.
Usage: python3 five_authorities.py [--keep DIR]   (--keep writes the two traces to DIR so you can read them)
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = pathlib.Path(os.environ.get("REPO") or HERE.parent.parent.parent).resolve()
CHECKER = REPO / "heart-core-rs" / "formal" / "trace" / "check_trace.py"
if not CHECKER.is_file():
    sys.exit(f"checker not found: {CHECKER} (set REPO to the repository root)")

AUTHORITIES = [f"K-authority-{n}" for n in range(1, 6)]   # five pinned cut authorities, as the checker names keys
HOUR = 3600 * 1000                                         # the trace's clock is the monotonic clock, in ms


def trace(applied):
    """The greenhouse under a pinned root: five authorities each send one wide cut, an hour apart.
    `applied` is how many of the five the device applied (the first ones); it refused the rest."""
    device = {"rooted": True, "physical": False, "capMs": 300000,
              "pins": {"lease": ["K-cc-lease"], "cut": ["K-cc-cut"], "lift": ["K-cc-lift"],
                       "owner": ["K-owner"], "authority": AUTHORITIES, "root": ["K-root"]},
              "holdMs": HOUR}
    events = []
    for n, key in enumerate(AUTHORITIES, start=1):
        accepted = n <= applied                            # the rule: 4 applied, the fifth within 24 hours refused
        events.append({"t": n * HOUR, "ev": "cut", "id": f"cut-{n}", "kind": "wide", "key": key, "accepted": accepted})
    return {"device": device, "events": events}


def run(folder):
    for name, applied in (("the-rule.json", 4), ("drifted.json", 5), ("too-strict.json", 3)):
        path = folder / name
        path.write_text(json.dumps(trace(applied), indent=1))
        print(f"== {name}: {applied} of the 5 cuts applied")
        # --strict: refusing a cut the rules allow would also be a violation, so the first four must be applied.
        r = subprocess.run([sys.executable, str(CHECKER), str(path), "--strict"], capture_output=True, text=True)
        print((r.stdout + r.stderr).strip().replace(str(folder) + os.sep, ""))
        print(f"   (exit {r.returncode})")


if "--keep" in sys.argv:
    out = pathlib.Path(sys.argv[sys.argv.index("--keep") + 1]).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    run(out)
else:
    with tempfile.TemporaryDirectory() as d:
        run(pathlib.Path(d))
