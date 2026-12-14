#!/usr/bin/env python3
"""Record a person's decision on drafted signals in a HEART signal table (signals.json).

Usage:
  python3 decide.py signals.json NAME [NAME ...] [--safety] [--stuck SEC]

NAME is the short signal name (sump_level) or the full one (org.example.pump-station.sump_level).
For each named signal it:
  - takes away "draft": true and the generator's notes, because a person has now read them;
  - with --safety, marks it a safety signal (read-only for ever), for one the generator did not recognise;
  - with --stuck SEC, adds the alert "sensors.stuck" (warning) when the value has not changed for SEC seconds.
It never makes a signal writable: if HEART should ever change one, a person writes "writable": true by hand.
You can make the same changes in a text editor instead. Standard library only.
"""
import argparse, json, pathlib, sys

p = argparse.ArgumentParser(description="Record a person's decision on drafted signals.")
p.add_argument("table")
p.add_argument("names", nargs="+")
p.add_argument("--safety", action="store_true", help="mark these signals as safety signals")
p.add_argument("--stuck", type=int, metavar="SEC", help="raise sensors.stuck after SEC seconds without a change")
a = p.parse_args()

path = pathlib.Path(a.table)
table = json.loads(path.read_text())
by_short = {s["name"].rsplit(".", 1)[1]: s for s in table["signals"]}
by_full = {s["name"]: s for s in table["signals"]}

for name in a.names:
    s = by_full.get(name) or by_short.get(name)
    if s is None:
        sys.exit(f"{name}: no such signal in {path}")
    s.pop("draft", None)          # decided by a person
    s.pop("notes", None)          # the generator's questions, now answered
    if a.safety:
        s["safety"] = True        # HEART watches it, and never controls it
        s["writable"] = False
    if a.stuck:
        alerts = [al for al in s.get("alerts", []) if al.get("when") != "stuck"]
        s["alerts"] = alerts + [{"when": "stuck", "afterSec": a.stuck, "code": "sensors.stuck", "severity": "warning"}]
    flags = [k for k in ("writable", "physical", "safety") if s.get(k)]
    print(f"decided  {s['name']}  ({s.get('privacy')}{', ' + ', '.join(flags) if flags else ''}"
          f"{', stuck after %d s' % a.stuck if a.stuck else ''})")

path.write_text(json.dumps(table, indent=2) + "\n")
