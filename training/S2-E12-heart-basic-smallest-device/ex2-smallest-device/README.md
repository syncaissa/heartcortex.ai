# Example 2: the smallest conforming device, on your computer

**What it shows.** Episode 12 ([S2-E12: HEART Basic and the Smallest Device](../README.md)) builds the smallest
device that can claim *HEART Basic · A1*: a microcontroller that checks its own main job with no network and writes
short JSON lines on its serial port (HEART Line v1), plus a bridge on a nearby computer that serves the four Basic
reads on port 43278.

You need no hardware. The MicroPython device template
([`../../../heart-templates/templates/micropython/main.py`](../../../heart-templates/templates/micropython/main.py))
also runs under ordinary Python, so it stands in for the chip. A pipe stands in for the serial line, and the bridge
([`../../../heart-templates/templates/bridge/heart_bridge.py`](../../../heart-templates/templates/bridge/heart_bridge.py))
reads it with `--stdin`. Then the same `four-reads.py` from Example 1 asks the chip's HEART the four reads.

```
 main.py (the "chip")  ──pipe = serial line──►  heart_bridge.py  ──HTTP 43278──►  four-reads.py, curl
 checks its main job      JSON lines            serves HEART Basic
```

[`make-chip.py`](make-chip.py) copies the two template files into a folder you choose, and changes one line in
`main.py`: `PULSE_SEC`, from 30 to 5 seconds, so you don't wait.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).
- The repository cloned (see [the training README](../../README.md)).
- Port 43278 free (stop the HEART of Example 1 first).

## Steps

**1. Make the chip and its bridge.** From this folder:

```sh
python3 make-chip.py ~/my-chip
```

```text
The chip is ~/my-chip/main.py, its bridge is ~/my-chip/heart_bridge.py.
  TEMPLATE = "heart/embeddedstandard/micropython/v1.2611.6"
  SYSTEM_ID = "org.example.my-device"  # CHANGE: reverse-DNS name under a domain you own
  PULSE_SEC = 5
Run them:  cd ~/my-chip && python3 main.py | python3 heart_bridge.py --stdin
```

(Your own home folder is printed where this shows `~`.)

**2. Listen to the chip on its own.** This is what would go down the serial line. Press Ctrl+C after a few lines (a
`KeyboardInterrupt` traceback is normal).

```sh
cd ~/my-chip
python3 main.py
```

```text
{"t":"card","id":"org.example.my-device","name":"My Device","version":"0.1.0","instance":"unit-1","template":"heart/embeddedstandard/micropython/v1.2611.6","interval":5}
{"t":"pulse","seq":1,"status":"healthy"}
{"t":"pulse","seq":2,"status":"healthy"}
^CTraceback (most recent call last):
…
KeyboardInterrupt
```

One `card` line at start, then one `pulse` line every interval. No time, no IDs, no HTTP: the chip can't afford them.

**3. Connect the chip to the bridge.** In the same terminal, in `~/my-chip`:

```sh
python3 main.py | python3 heart_bridge.py --stdin
```

```text
{"heart": "heart/embeddedstandard/bridge/v1.2611.6", "listening": "127.0.0.1:43278"}
```

Leave it running.

**4. Ask the four reads.** In a second terminal, from this example's folder:

```sh
python3 ../ex1-four-reads/four-reads.py
```

```text
card        200  featureSet=basic modules=[] autonomy=1
  template=heart/embeddedstandard/micropython/v1.2611.6
pulse       200  status=healthy sequence=1
alarms      200  0 alarms
logs        501  code=not-implemented
```

The full Card the bridge serves for the chip:

```sh
curl -s http://127.0.0.1:43278/.well-known/heart-card.json | python3 -m json.tool
```

```text
{
    "specversion": "1.0",
    "id": "fd58620f-a789-4b67-80a9-4ede3be3b8aa",
    "source": "/heart/org.example.my-device/unit-1",
    "type": "heart.card",
    "time": "2026-12-14T21:18:16Z",
    …
    "data": {
        "system": {
            "id": "org.example.my-device",
            "name": "My Device",
            "version": "0.1.0"
        },
        "featureSet": "basic",
        …
        "pulse": {
            "intervalSec": 5
        },
        "modules": [],
        …
        "autonomy": {
            "level": 1
        },
        "template": "heart/embeddedstandard/micropython/v1.2611.6"
    }
}
```

**5. Break the chip's main job.** The template's demo check fails while a file named `fault.flag` exists in the
chip's folder. Wait 6 seconds (one interval) before asking.

```sh
touch ~/my-chip/fault.flag
sleep 6
python3 ../ex1-four-reads/four-reads.py
```

```text
card        200  featureSet=basic modules=[] autonomy=1
  template=heart/embeddedstandard/micropython/v1.2611.6
pulse       200  status=failing sequence=2
alarms      200  1: system.main-function-lost escalated
alarm/<id>  200  system.main-function-lost critical escalated
logs        501  code=not-implemented
```

The chip noticed by itself and sent an `alert` line; the first terminal shows the bridge turning it into an alarm:

```text
HEART escalate: system.main-function-lost on org.example.my-device
```

**6. Fix it.**

```sh
rm ~/my-chip/fault.flag
sleep 6
python3 ../ex1-four-reads/four-reads.py
```

```text
…
pulse       200  status=healthy sequence=3
alarms      200  1: system.main-function-lost resolved
alarm/<id>  200  system.main-function-lost critical resolved
logs        501  code=not-implemented
```

> These outputs come from a real run. That run used a test port (`--port` on the bridge, and `HEART_URL` for
> `four-reads.py`); on the default you see 43278, as above. Your `id` and `time` values differ.

## What to notice

- **The same four reads, for a device that can't serve HTTP.** `four-reads.py` can't tell this from your Python
  HEART of Example 1: Card, Pulse, alarms and one alarm all answer, and the log is `501`.
- **The Card names the template the device started from**, here the MicroPython one, and the `intervalSec` the chip
  announced in its `card` line.
- **The chip notices; the bridge only serves.** The `alert` line came from the chip's own check. The bridge added
  what the chip can't: the time, the IDs, the source, and the HTTP server.
- **An alert only on a change.** While `fault.flag` stays, the chip sends `failing` pulses but no new `alert` lines,
  so a device that stays broken doesn't flood the line.
- **Your own chip.** On a real board, `main.py` goes onto the MicroPython device as is, and the bridge reads the
  serial port with `--serial` instead of `--stdin`. The bare-metal C and Arduino templates send the same four line
  types.

## Stop and clean up

Press Ctrl+C in the first terminal: it stops the chip and the bridge together (tracebacks such as
`KeyboardInterrupt` or `BrokenPipeError` are normal). Keep `~/my-chip`: Example 3 uses its bridge. To remove it
afterwards: `rm -rf ~/my-chip`.
