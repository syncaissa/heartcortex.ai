# Example 2: be the watcher that declares a Flatline

**What it shows.** In [S2-E07](../README.md) a device's pulses stop arriving, and the standard gives a precise rule:
if you have heard no Pulse for **three of its declared intervals**, the system is treated as `unknown`. That is a
**Flatline**. A system that has stopped can't report its own silence, so the *watcher* (a gateway or a monitoring
site) raises the alarm `system.flatline`, under its own name. And the clock that counts is the watcher's own clock,
at the moment each Pulse *arrived*, never the time written inside the Pulse.

[`watch.py`](watch.py) is a small watcher that does exactly that for one HEART. Every second it reads the Pulse; a
Pulse with a new `sequence` counts as received, at that moment on the watcher's clock. It also applies the planned
silence rule: a Pulse with `sleepSec` is asleep, not `unknown`, until the sleep plus a grace has passed (the template
never sends `sleepSec`, so you will not see that branch here).

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- No `~/my-heart` yet (or use another folder name, see [the episode README](../README.md)), and port 43278 free.

## Steps

Run every command from this folder, in one terminal.

**1. Make a fresh HEART and start it,** with a Pulse every 2 seconds (`HEART_PULSE_SEC=2`), so three intervals are
6 seconds:

```sh
sh ../../S1-E05-standard-in-one-picture/ex1-heart-in-five-minutes/start.sh ~/my-heart
(cd ~/my-heart && HEART_PULSE_SEC=2 exec python3 heart.py) &
```

```text
Your HEART is in ~/my-heart/heart.py. Its CHANGE lines now read:
…
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
```

**2. Start the watcher** beside it:

```sh
python3 watch.py &
```

```text
  0.0 s  Pulse 1: healthy (every 2 s)
  2.0 s  Pulse 2: healthy (every 2 s)
  4.0 s  Pulse 3: healthy (every 2 s)
  6.0 s  Pulse 4: healthy (every 2 s)
```

The times on the left are the watcher's own clock, from when it started.

**3. Silence the HEART.** Stop it (it is job 1), and wait about 10 seconds:

```sh
kill %1
```

```text
 12.0 s  org.example.my-watcher raises system.flatline (warning): the last Pulse arrived at 6.0 s on my clock, over 6 s ago. Status: unknown
```

**4. Bring it back.** Start the HEART again (it becomes job 3):

```sh
(cd ~/my-heart && HEART_PULSE_SEC=2 exec python3 heart.py) &
```

```text
{"heart": "heart/embeddedstandard/python/v1.2611.6", "listening": "127.0.0.1:43278"}
 18.0 s  Pulse 1: healthy (every 2 s)
 18.0 s  org.example.my-watcher: Pulse again, system.flatline resolved
 20.0 s  Pulse 2: healthy (every 2 s)
```

> These outputs come from a real run. That run used a test port; on the default you see 43278, as above. Your
> times may differ by a second. `watch.py` takes another address as its argument, for example
> `python3 watch.py http://127.0.0.1:43279`.

## What to notice

- **Three intervals, not one.** The watcher waited for more than 3 × 2 seconds of silence before it called the
  system `unknown`. One missed Pulse is common; three is the same multiplier routers use to detect a dead link.
- **The watcher raises the alarm, under its own name.** The HEART was gone and could say nothing. The alarm comes
  from `org.example.my-watcher`, the way a gateway or HEART Hub raises `system.flatline`.
- **Arrival, not label.** The watcher never reads the Pulse's own `time`: it notes when each new Pulse arrived on its
  own clock (`time.monotonic()` in `watch.py`). A wrong or replayed clock in the sender changes nothing.
- **`unknown` is not `failing`.** The watcher doesn't know the product is broken, only that it has stopped hearing
  from it. Compare Example 1, where the HEART itself said `failing`.
- **The restarted HEART counts again from 1.** The watcher treats any new `sequence` as a new Pulse; what matters is
  that one arrived.

## Stop and clean up

```sh
kill %2 %3
rm -rf ~/my-heart
```

That stops the watcher (job 2) and the HEART (job 3). Check with `jobs`: nothing should be listed.
