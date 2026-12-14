# Example 2: a MicroPython device on your laptop, with the bridge

**What it shows.** Device templates are for microcontrollers, too small to serve web requests. They send one short
JSON line per event (HEART Line v1), and a bridge on a nearby computer serves HEART for them. The MicroPython
template ([`../../../heart-templates/templates/micropython/main.py`](../../../heart-templates/templates/micropython/main.py),
55 lines) also runs under ordinary Python, so you can try it on a laptop before you flash any board. Here you run it,
read the lines it sends, and use the `fault.flag` demo to see the device decide and the bridge serve.

Episode: S6-E44, *Templates: A First Device in an Afternoon, Part 1*, slides 6, 15, 16 and 18.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL). No MicroPython and no board are needed.
- The repository cloned (see [the training README](../../README.md)).
- Port 43278 free. If it is taken, add `--port 43279` (or any free port) after `--stdin` in step 2, and use that port
  below.

## Steps

**1. Pick the MicroPython template.** From this folder:

```sh
python3 ../ex1-pick-your-template/pick.py micropython ~/heart-try/micropython --id org.example.plant-sensor --name "Plant Sensor" --instance pot-3
```

```text
Copied heart/embeddedstandard/micropython/v1.2611.6 into ~/heart-try/micropython
  template micropython · HEART 1 · released November 2026 (.6: a later release in the same month)
  status: tested · 8.9
Your CHANGE lines now read:
  main.py:17: SYSTEM_ID = "org.example.plant-sensor"  # CHANGE: reverse-DNS name under a domain you own
  main.py:18: NAME = "Plant Sensor"                   # CHANGE
  main.py:19: VERSION = "0.1.0"                    # CHANGE
  main.py:20: INSTANCE = "pot-3"                  # CHANGE: must not identify a person
Then write the check of your main job: the function marked CHANGE.
Run it:  cd ~/heart-try/micropython && python3 main.py | python3 heart_bridge.py --stdin
```

The folder now holds `main.py` (the device) and `heart_bridge.py` (the bridge), with the licence files.

**2. Run the device and the bridge.** The `tee` in the middle keeps a copy of every line the device sends, in
`device.log`, so you can read them:

```sh
cd ~/heart-try/micropython
python3 main.py | tee device.log | python3 heart_bridge.py --stdin
```

```text
{"heart": "heart/embeddedstandard/bridge/v1.2611.6", "listening": "127.0.0.1:43278"}
```

Leave it running.

**3. Read what the device said, and what the bridge serves.** In a second terminal:

```sh
cd ~/heart-try/micropython
cat device.log
curl -s http://127.0.0.1:43278/.well-known/heart-card.json | python3 -m json.tool | grep -E '"source"|"id": "org|template'
curl -s http://127.0.0.1:43278/heart/v1/pulse | python3 -m json.tool | grep -E '"status"|"sequence"'
```

```text
{"t":"card","id":"org.example.plant-sensor","name":"Plant Sensor","version":"0.1.0","instance":"pot-3","template":"heart/embeddedstandard/micropython/v1.2611.6","interval":30}
{"t":"pulse","seq":1,"status":"healthy"}
    "source": "/heart/org.example.plant-sensor/pot-3",
            "id": "org.example.plant-sensor",
        "template": "heart/embeddedstandard/micropython/v1.2611.6"
        "status": "healthy",
        "sequence": 1,
```

**4. Break the main job.** The demo check fails while a file named `fault.flag` exists. The template checks every
30 seconds, so wait up to 30 seconds after creating it:

```sh
touch fault.flag
# wait up to 30 seconds
cat device.log
curl -s http://127.0.0.1:43278/heart/v1/arrhythmias | python3 -m json.tool | grep -A6 '"data"'
```

```text
{"t":"card",…}
{"t":"pulse","seq":1,"status":"healthy"}
{"t":"alert","code":"system.main-function-lost","severity":"critical"}
{"t":"pulse","seq":2,"status":"failing"}
            "data": {
                "id": "61616ce0-ccf7-451f-8137-5713613ed756",
                "code": "system.main-function-lost",
                "severity": "critical",
                "status": "escalated",
                "detectedAt": "2026-12-14T22:24:01Z"
            }
```

In the first terminal, the bridge tells a person:

```text
HEART escalate: system.main-function-lost on org.example.plant-sensor
```

Wait another 30 seconds and run `tail -n 2 device.log`: the next pulse is still `failing`, and there is no second
alert line.

```text
{"t":"pulse","seq":2,"status":"failing"}
{"t":"pulse","seq":3,"status":"failing"}
```

**5. Bring the job back.**

```sh
rm fault.flag
# wait up to 30 seconds
tail -n 2 device.log
curl -s http://127.0.0.1:43278/heart/v1/arrhythmias | python3 -m json.tool | grep -E '"status"|resolvedAt'
```

```text
{"t":"resolved","code":"system.main-function-lost"}
{"t":"pulse","seq":4,"status":"healthy"}
                "status": "resolved",
                "resolvedAt": "2026-12-14T22:25:01Z"
```

> These outputs come from a real run. That run used a test port (`--port`), so its `listening` line showed that
> port; on the default you see 43278, as above. Your `id` and time values differ.

## What to notice

- **The same file runs under ordinary Python.** `main.py` is the file you would copy to an ESP32 or a Pico as
  `main.py`; on a board you would run `python3 heart_bridge.py --serial <port>` instead of the pipe.
- **The device decides.** The lines in `device.log` already say `alert` and `failing`: `main.py` noticed the fault
  itself, with no network and no model. The bridge only translates the lines into the Card, the Pulse and the alerts,
  and serves them over HTTP.
- **One alert per open problem, at the source.** The device sends `alert` and `resolved` only when the state
  changes; every 30 seconds in between it sends only a pulse.
- **Reports only.** The line goes one way, from the device to the bridge. Nothing is ever sent back down it.
- **The Card still carries the template ID**, `heart/embeddedstandard/micropython/v1.2611.6`, passed on by the
  bridge from the device's card line.

## Stop and clean up

Press Ctrl+C in the first terminal: it stops the device and the bridge together (Python may print
`KeyboardInterrupt` tracebacks: that is normal). Keep `~/heart-try` if you go on to
Example 3; to remove everything: `rm -rf ~/heart-try`.
