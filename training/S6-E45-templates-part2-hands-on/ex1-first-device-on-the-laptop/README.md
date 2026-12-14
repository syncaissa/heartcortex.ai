# Example 1: a first device, on the laptop

**What it shows.** In the episode ([S6-E45: Templates, Part 2](../)), the first device is a small product whose main
job depends on one analog sensor. It uses the MicroPython template,
[`main.py`](../../../heart-templates/templates/micropython/main.py), which is too small to serve HTTP: it prints short
JSON lines (HEART Line v1), and the HEART bridge,
[`heart_bridge.py`](../../../heart-templates/templates/bridge/heart_bridge.py), turns them into HEART Basic on port
43278. The same `main.py` runs under ordinary Python, so you can try it on a laptop before you touch a board.

Here you do steps 1 to 3 of the book's "first device in an afternoon": get the template and the bridge, make them
yours, and pipe one into the other. You see what the bridge answers before and after the device's card line, a fault
noticed and resolved, and the Flatline rule: a device that has gone quiet for three intervals is `unknown`.

[`get-template.sh`](get-template.sh) copies the two files into a folder you choose and changes the four `CHANGE`
lines for you. It leaves `TEMPLATE` exactly as it is.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL). No board is needed.
- The repository cloned (see [the training README](../../README.md)).
- Port 43278 free. If it is taken, add `--port 43279` (or any free port) after `--stdin` and use that port below.

## Steps

**1. Get the template and the bridge, and make them yours.** From this folder:

```sh
PULSE_SEC=5 sh get-template.sh ~/my-device
```

```text
Your device is in ~/my-device: main.py (the template) and heart_bridge.py (the bridge). Its lines now read:
16:TEMPLATE = "heart/embeddedstandard/micropython/v1.2611.6"
17:SYSTEM_ID = "org.example.tank-sensor"  # CHANGE: reverse-DNS name under a domain you own
18:NAME = "Tank Sensor"                   # CHANGE
19:VERSION = "0.1.0"                    # CHANGE
20:INSTANCE = "bench-1"                  # CHANGE: must not identify a person
21:PULSE_SEC = 5
Try it:  cd ~/my-device && python3 main.py | python3 heart_bridge.py --stdin
```

(Your own home folder is printed where this shows `~`.) `PULSE_SEC=5` makes the template check and report every 5
seconds instead of 30, only so that this demo is quick; keep 30 for a product. To use your own values, set them in
front, for example `SYSTEM_ID=com.yourco.tank-sensor NAME="Tank Sensor"`: a reverse-DNS name under a domain you own,
and an `INSTANCE` that does not identify a person. `get-template.sh` never overwrites an existing `main.py`.

**2. Before a card line, the bridge serves nothing.** Start the bridge alone, reading from your keyboard:

```sh
cd ~/my-device
python3 heart_bridge.py --stdin
```

```text
{"heart": "heart/embeddedstandard/bridge/v1.2611.6", "listening": "127.0.0.1:43278"}
```

In a second terminal:

```sh
curl -s http://127.0.0.1:43278/heart/v1/pulse
```

```text
{"type": "https://heartcortex.ai/problems/system-unreachable", "title": "system unreachable", "status": 503, "detail": "The device has not announced itself yet", "code": "system-unreachable"}
```

Press Ctrl+C in the first terminal (Python prints a `KeyboardInterrupt` traceback: that is normal).

**3. Pipe the template into the bridge.** In the first terminal, still in `~/my-device`:

```sh
sh -c 'echo $$ > main.pid; exec python3 main.py' | python3 heart_bridge.py --stdin
```

```text
{"heart": "heart/embeddedstandard/bridge/v1.2611.6", "listening": "127.0.0.1:43278"}
```

This is the book's `python3 main.py | python3 heart_bridge.py --stdin`. The `sh -c '…'` in front only writes the
template's process number to `main.pid`, so that step 7 can stop the template alone. Leave it running.

**4. Ask the bridge for the Card and the Pulse.** In the second terminal:

```sh
curl -s http://127.0.0.1:43278/.well-known/heart-card.json | python3 -m json.tool
curl -s http://127.0.0.1:43278/heart/v1/pulse | python3 -m json.tool
```

```text
{
    …
    "source": "/heart/org.example.tank-sensor/bench-1",
    "type": "heart.card",
    …
    "data": {
        "system": {
            "id": "org.example.tank-sensor",
            "name": "Tank Sensor",
            "version": "0.1.0"
        },
        "featureSet": "basic",
        …
        "autonomy": {
            "level": 1
        },
        "template": "heart/embeddedstandard/micropython/v1.2611.6"
    }
}
{
    …
    "type": "heart.pulse",
    …
        "status": "healthy",
        "sequence": 1,
        "intervalSec": 5
    }
}
```

Anything else gets the standard answers: `501` for a HEART operation the device does not offer, `404` for any
other path.

```sh
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:43278/heart/v1/components
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:43278/heart/v1/nothing
```

```text
501
404
```

**5. Break the main job.** The demo check fails while a file named `fault.flag` exists:

```sh
cd ~/my-device
touch fault.flag
```

Within one interval (5 seconds here), the first terminal shows:

```text
HEART escalate: system.main-function-lost on org.example.tank-sensor
```

```sh
curl -s http://127.0.0.1:43278/heart/v1/pulse | python3 -m json.tool | grep '"status"'
curl -s http://127.0.0.1:43278/heart/v1/arrhythmias | python3 -m json.tool
```

```text
        "status": "failing",
{
    "items": [
        {
            …
            "type": "heart.arrhythmia",
            …
            "data": {
                "id": "13104c97-43c1-4f93-b7f2-c748e4816caa",
                "code": "system.main-function-lost",
                "severity": "critical",
                "status": "escalated",
                "detectedAt": "2026-12-14T22:27:18Z"
            }
        }
    ],
    "nextCursor": null
}
```

**6. Fix it.**

```sh
rm fault.flag
sleep 6
curl -s http://127.0.0.1:43278/heart/v1/arrhythmias | python3 -m json.tool | grep -E '"status"|resolvedAt'
```

```text
                "status": "resolved",
                "resolvedAt": "2026-12-14T22:27:23Z"
```

**7. Stop the template, and keep the bridge.** Three intervals with no line (15 seconds here, 90 with the template's
own 30) and the Pulse says `unknown`:

```sh
kill $(cat main.pid)
sleep 17
curl -s http://127.0.0.1:43278/heart/v1/pulse | python3 -m json.tool | grep '"status"'
```

```text
        "status": "unknown",
```

> These outputs come from a real run. That run used a test port, so its `listening` line showed that port; on the
> default you see 43278, as above. Your `id` and time values differ.

## What to notice

- **Four lines changed, and the bridge answers in your device's name.** The Card shows your system ID and, unchanged,
  the template ID, which records where the code started.
- **Nothing is served before the device says who it is.** Until the card line arrives, every request gets `503`.
  After it, the bridge serves the Card, the Pulse and the alerts, `501` for any other HEART operation and `404` for any
  other path: a client written for the full standard reads this tiny bridge as it reads a large system.
- **The decision is the template's.** The bridge only relays: `main.py` noticed the fault and sent an `alert` line,
  and sent `resolved` when the fault was gone.
- **Silence is not health.** When the template stopped, the bridge did not keep saying `healthy`: after three silent
  intervals it said `unknown`. That is the Flatline rule.

## Stop and clean up

Press Ctrl+C in the first terminal. Keep `~/my-device` for [Example 2](../ex2-the-real-check/), or remove it:

```sh
rm -r ~/my-device
```
