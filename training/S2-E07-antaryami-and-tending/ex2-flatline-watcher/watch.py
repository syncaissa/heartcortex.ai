#!/usr/bin/env python3
"""A tiny watcher that applies the Flatline rule to one HEART.

Usage:  python3 watch.py [HEART address]      (default http://127.0.0.1:43278)

Every second it reads the Pulse. A Pulse counts as received when its sequence is new, and the time that counts
is when it ARRIVED, on this watcher's own clock, never the "time" written inside the Pulse. If no new Pulse has
arrived for three of the declared intervals (intervalSec), the system is "unknown": a Flatline. The watcher then
raises system.flatline under its OWN name, because a system that has stopped cannot report its own silence.
A Pulse that says it will sleep (sleepSec) is asleep, not unknown, until the sleep plus a grace (three intervals
or a tenth of the sleep, whichever is longer) has passed. Standard library only. Stop it with Ctrl+C.
"""
import json, sys, time, urllib.request

base = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:43278").rstrip("/")
WATCHER = "org.example.my-watcher"        # the watcher's own name: the Flatline alarm is raised under it

last_seq, last_arrival, interval, sleep, flat = None, None, None, 0, False
start = time.monotonic()                  # this watcher's own clock (it never goes backwards)


def clock():
    return f"{time.monotonic() - start:5.1f} s"


while True:
    try:
        with urllib.request.urlopen(base + "/heart/v1/pulse", timeout=2) as r:
            data = json.load(r)["data"]
        if data["sequence"] != last_seq:              # a new Pulse has arrived: note when, on OUR clock
            last_seq, last_arrival = data["sequence"], time.monotonic()
            interval, sleep = data["intervalSec"], data.get("sleepSec", 0)
            print(f"{clock()}  Pulse {data['sequence']}: {data['status']} (every {interval} s)", flush=True)
            if flat:
                flat = False
                print(f"{clock()}  {WATCHER}: Pulse again, system.flatline resolved", flush=True)
    except OSError:
        pass                                          # no answer is just no Pulse: the rule below decides
    if last_arrival is not None:
        quiet = sleep + max(3 * interval, sleep / 10) if sleep > 0 else 3 * interval
        silent = time.monotonic() - last_arrival
        if silent > quiet and not flat:
            flat = True
            print(f"{clock()}  {WATCHER} raises system.flatline (warning): the last Pulse arrived at "
                  f"{last_arrival - start:.1f} s on my clock, over {quiet:g} s ago. Status: unknown", flush=True)
    time.sleep(1)
