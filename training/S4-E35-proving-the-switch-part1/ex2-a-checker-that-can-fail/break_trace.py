#!/usr/bin/env python3
"""Make a broken copy of the repository's good kill-switch trace, with one rule broken.

The good trace is heart-core-rs/formal/trace/pass.json: a device that keeps every rule,
event by event. This script copies it, changes ONE event, and writes the copy where you say.
Then run the repository's trace checker on the copy: it must catch the broken rule.

  python3 break_trace.py fifth  OUT.json   # the device obeys a 5th cut from others in one day
  python3 break_trace.py owner  OUT.json   # the device refuses the owner's own cut
Standard library only.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# The repository root: three folders up from this example (training/<episode>/<example>).
REPO = os.environ.get("REPO") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
GOOD = os.path.join(REPO, "heart-core-rs", "formal", "trace", "pass.json")

# Which cut to change, and how: (cut id in pass.json, new value of "accepted", what that means)
BREAKS = {
    "fifth": ("cut-auth2-4", True, "the 5th cut from others in one day, refused in pass.json, is now obeyed"),
    "owner": ("cut-owner-1", False, "the owner's own cut, obeyed in pass.json, is now refused"),
}


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in BREAKS:
        raise SystemExit(__doc__)
    cut_id, accepted, what = BREAKS[sys.argv[1]]
    trace = json.load(open(GOOD, encoding="utf-8"))
    event = next(e for e in trace["events"] if e["ev"] == "cut" and e["id"] == cut_id)
    event["accepted"] = accepted                     # the one change
    json.dump(trace, open(sys.argv[2], "w", encoding="utf-8"), indent=1)
    print(f"wrote {sys.argv[2]}: {what}")


if __name__ == "__main__":
    main()
