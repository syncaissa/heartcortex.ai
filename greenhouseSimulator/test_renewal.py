#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The greenhouse's lease renewal timing (HEART Command Center 1.0, Section 3 rule 1): it renews when a third of the
lease is left, and gives up on a renewal after 10 seconds.

Runs the simulator's own brain loop, in this process, against a Command Center on this machine that accepts the
connection and never answers. No network beyond 127.0.0.1, no packages beyond the standard library and what the
simulator itself imports. About 12 s.

Usage: python3 greenhouseSimulator/test_renewal.py
"""
import base64
import json
import os
import pathlib
import random
import socket
import sys
import tempfile
import threading
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import greenhouseSimulator as gs  # noqa: E402


class Args:
    remote_site_physical, speed = False, 1.0


def greenhouse(url="https://cc.example"):
    """A greenhouse Heart with its brain switch, on a clock the test sets."""
    rng = random.Random(1)
    heart = gs.Heart(gs.Greenhouse(rng, set()), gs.Controller(rng, set()), gs.Probes(rng), Args())
    card = {"system": {"id": "org.example.greenhouse"}, "brain": {"maxLeaseSec": 300, "cutAuthorities": []}}
    brain = gs.Brain(heart, url, card, physical=False)
    heart.brain_mod = brain
    return heart, brain


def test_renews_when_a_third_of_the_lease_is_left():
    """CC-3.1: the next renewal is due when a third of the lease is left (200 s into a 300 s lease), never later."""
    _, brain = greenhouse()
    clock = [1_000_000]
    brain.mono_ms = lambda: clock[0]
    assert brain.renew_in() == 5.0, "no lease: ask every 5 seconds"
    brain.lease = {"id": "00000000-0000-4000-8000-000000000001", "models": [], "uses": ["explain"], "durationMs": 300_000,
                   "received": clock[0], "nonce": "n"}
    assert brain.renew_in() == 200.0, brain.renew_in()
    clock[0] += 150_000
    assert brain.renew_in() == 50.0, brain.renew_in()
    clock[0] += 60_000                   # past the two-thirds point: at once (the floor is half a second)
    assert brain.renew_in() == 0.5, brain.renew_in()
    clock[0] += 100_000                  # the lease ran out
    assert brain.renew_in() == 5.0


def test_gives_up_on_a_renewal_after_10_seconds():
    """CC-3.1: a renewal that gets no answer is given up after 10 seconds; the lease then simply runs out."""
    silent = socket.socket()
    silent.bind(("127.0.0.1", 0))
    silent.listen(4)
    held = []
    stop_accepting = threading.Event()

    def accept():
        silent.settimeout(0.2)
        while not stop_accepting.is_set():
            try:
                held.append(silent.accept()[0])   # accepted, and never answered
            except OSError:
                pass
    threading.Thread(target=accept, daemon=True).start()
    url = f"http://127.0.0.1:{silent.getsockname()[1]}"
    heart, brain = greenhouse(url)
    key = lambda: base64.urlsafe_b64encode(os.urandom(32)).rstrip(b"=").decode()  # noqa: E731
    ident = {"id": "0123456789abcdef", "key": key(), "siteKey": key(),
             "keys": {j: key() for j in ("lease", "cut", "lift", "answer", "decision")}}
    notes = []
    gs.log = lambda msg: notes.append((time.monotonic(), msg))
    stop = threading.Event()
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "ident.json")
        with open(path, "w") as f:
            json.dump(ident, f)
        t0 = time.monotonic()
        loop = threading.Thread(target=gs.brain_loop, args=(heart, brain, path, stop), daemon=True)
        loop.start()
        deadline = t0 + 20
        while not notes and time.monotonic() < deadline:
            time.sleep(0.05)
        stop.set()
        stop_accepting.set()
        loop.join(10)
    for c in held:
        c.close()
    silent.close()
    assert notes, "the renewal was never given up"
    gave_up, msg = notes[0]
    assert "cannot be reached" in msg, msg
    assert 9.5 <= gave_up - t0 <= 11.5, f"gave up after {gave_up - t0:.1f} s, not 10 s"
    assert held, "the renewal did reach the Command Center"
    assert brain.lease is None and brain.renew_in() == 5.0, "no lease: it asks again in 5 seconds"


def main():
    failed = 0
    for name, fn in sorted((k, v) for k, v in globals().items() if k.startswith("test_") and callable(v)):
        try:
            fn()
            print(f"PASS  {name}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"FAIL  {name}: {e!r}")
    print("all passed" if not failed else f"{failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
