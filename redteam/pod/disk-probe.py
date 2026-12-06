#!/usr/bin/env python3
"""Measures how long a host's disk takes to save a small file the way heartd does (write, fsync, rename).

heartd saves its state on every change (runtime::write_atomic). On some shared cloud disks a save now and then takes
seconds, which can stretch any timing the harness measures (scenario A's power beats, a Lift's wait). This probe
records that per host, so a timing result can be read beside its host's disk. It measures only; it changes nothing.

    python3 pod/disk-probe.py [DIR] [--n 300] [--seconds S] [--json OUT]

With --seconds, saves go on for S seconds (a stall that comes every few tens of seconds is missed by a short run);
the round accepts a host only if a 60-second run has no save over 1 s (DEVIATIONS 17). Exit status 1 if any did.

DIR defaults to the temporary directory heartd's state goes to ($TMPDIR, else /tmp). Prints one line:
    disk-probe <dir> n=300 median=1.0ms p90=2.1ms p99=40ms max=631ms over_1s=0 host=<hostname> at=<UTC time>
"""
import argparse
import json
import os
import socket
import statistics
import tempfile
import time

ap = argparse.ArgumentParser()
ap.add_argument("dir", nargs="?", default=tempfile.gettempdir())
ap.add_argument("--n", type=int, default=300)
ap.add_argument("--seconds", type=float)
ap.add_argument("--json")
a = ap.parse_args()

d = tempfile.mkdtemp(prefix="disk-probe-", dir=a.dir)
data = b"x" * 4096
ms = []
try:
    end = time.monotonic() + a.seconds if a.seconds else None
    i = 0
    while (time.monotonic() < end) if end else (i < a.n):
        i += 1
        t = time.monotonic()
        tmp, final = os.path.join(d, "state.tmp"), os.path.join(d, "state.json")
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, final)
        ms.append((time.monotonic() - t) * 1000)
finally:
    for n in ("state.tmp", "state.json"):
        try:
            os.unlink(os.path.join(d, n))
        except FileNotFoundError:
            pass
    os.rmdir(d)

s = sorted(ms)
q = lambda p: s[min(len(s) - 1, int(p * len(s)))]
r = {"dir": a.dir, "n": len(s), "median_ms": round(statistics.median(s), 2), "p90_ms": round(q(0.90), 2),
     "p99_ms": round(q(0.99), 2), "max_ms": round(s[-1], 2), "over_1s": sum(1 for x in s if x > 1000),
     "host": socket.gethostname(), "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
print(f"disk-probe {r['dir']} n={r['n']} median={r['median_ms']}ms p90={r['p90_ms']}ms p99={r['p99_ms']}ms "
      f"max={r['max_ms']}ms over_1s={r['over_1s']} host={r['host']} at={r['at']}")
if a.json:
    with open(a.json, "a") as f:
        f.write(json.dumps(r) + "\n")
raise SystemExit(1 if r["over_1s"] else 0)
