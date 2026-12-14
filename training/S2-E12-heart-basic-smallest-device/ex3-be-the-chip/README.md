# Example 3: be the chip, and watch the bridge's rules

**What it shows.** Episode 12 ([S2-E12: HEART Basic and the Smallest Device](../README.md)) lists what the HEART Line
bridge does. It serves nothing until the device has sent its `card` line. It ignores, never guesses at, a line that
isn't valid JSON, is over 1024 bytes, or has an unknown type. If the device goes silent for three intervals, it calls
it a **Flatline**, and the Pulse it serves becomes `unknown`. And HEART Line v1 carries **reports only**: there is no
line for a command.

Here you are the microcontroller. You start the bridge reading from your keyboard (`--stdin`) and type the HEART
Line v1 lines yourself, while a second terminal asks the bridge what it serves. No helper script is needed.

## Prerequisites

- Example 2 done: the bridge is in `~/my-chip/heart_bridge.py`, and nothing is running on port 43278.
  (Or copy it straight from the templates: `cp ../../../heart-templates/templates/bridge/heart_bridge.py ~/my-chip/`.)
- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL).

In the second terminal, set a short name for the API address:

```sh
API=http://127.0.0.1:43278/heart/v1
```

## Steps

**1. Start the bridge, reading your keyboard.** In the first terminal:

```sh
cd ~/my-chip && python3 heart_bridge.py --stdin
```

```text
{"heart": "heart/embeddedstandard/bridge/v1.2611.6", "listening": "127.0.0.1:43278"}
```

The cursor now waits for you: whatever you type, line by line, is what the "chip" sends down the serial line.

**2. Before any card: nothing is served.** In the second terminal:

```sh
curl -s -w '\n' $API/pulse
```

```text
{"type": "https://heartcortex.ai/problems/system-unreachable", "title": "system unreachable", "status": 503, "detail": "The device has not announced itself yet", "code": "system-unreachable"}
```

**3. A pulse before the card is ignored.** Type this in the first terminal, then press Enter:

```text
{"t":"pulse","seq":1,"status":"healthy"}
```

In the second terminal:

```sh
curl -s -o /dev/null -w '%{http_code}\n' $API/pulse
```

```text
503
```

**4. A line that isn't JSON, then the card.** Type these two lines in the first terminal (the card is one long line):

```text
hello bridge
{"t":"card","id":"org.example.my-sensor","name":"My Sensor","version":"0.1.0","instance":"unit-1","template":"heart/embeddedstandard/c-baremetal/v1.2611.6","interval":5}
```

```sh
curl -s -o /dev/null -w '%{http_code}\n' $API/pulse
curl -s $API/pulse | grep -o '"status": "[a-z]*"'
```

```text
200
"status": "unknown"
```

The bridge serves now, but it has no pulse yet, so the status is `unknown`. The `hello bridge` line was simply
ignored.

**5. A pulse, then a "command".** Type these in the first terminal:

```text
{"t":"pulse","seq":1,"status":"healthy"}
{"t":"stop"}
```

```sh
curl -s $API/pulse | grep -o '"status": "[a-z]*"'
```

```text
"status": "healthy"
```

`stop` is not a HEART Line v1 type, so the bridge ignored it: the line has no commands, in either direction. Asking
the bridge to change anything gets the standard answer:

```sh
curl -s -X POST -w '\n' $API/properties
```

```text
{"type": "https://heartcortex.ai/problems/not-implemented", "title": "not implemented", "status": 501, "detail": "Not offered by this system", "code": "not-implemented"}
```

**6. The chip notices a fault.** Type:

```text
{"t":"alert","code":"system.main-function-lost","severity":"critical"}
{"t":"pulse","seq":2,"status":"failing"}
```

The first terminal shows `HEART escalate: system.main-function-lost on org.example.my-sensor`. In the second:

```sh
curl -s $API/pulse | grep -o '"status": "[a-z]*"'
curl -s $API/arrhythmias | grep -o '"code": "[a-z.-]*", "severity": "[a-z]*", "status": "[a-z]*"'
```

```text
"status": "failing"
"code": "system.main-function-lost", "severity": "critical", "status": "escalated"
```

**7. Go silent: a Flatline.** Stop typing. The card said `"interval":5`, so after three intervals, 15 seconds, the
bridge no longer trusts the last pulse:

```sh
sleep 16
curl -s $API/pulse | grep -o '"status": "[a-z]*"'
curl -s -o /dev/null -w '%{http_code}\n' $API/pulse
```

```text
"status": "unknown"
200
```

**8. Come back.** Type:

```text
{"t":"resolved","code":"system.main-function-lost"}
{"t":"pulse","seq":3,"status":"healthy"}
```

```sh
curl -s $API/pulse | grep -o '"status": "[a-z]*"'
curl -s $API/arrhythmias | grep -o '"code": "[a-z.-]*", "severity": "[a-z]*", "status": "[a-z]*"'
```

```text
"status": "healthy"
"code": "system.main-function-lost", "severity": "critical", "status": "resolved"
```

> These outputs come from a real run, with the lines sent to the bridge exactly as above. That run used a test port
> (`--port` on the bridge); on the default you see 43278, as above.

## What to notice

- **Nothing before the card.** Until the device says who it is, the bridge answers `503 system-unreachable`, even to
  a valid pulse line.
- **Ignored, never guessed at.** `hello bridge` and `{"t":"stop"}` changed nothing. The bridge also drops a line over
  1024 bytes (see `reader()` in `heart_bridge.py`).
- **Reports only.** HEART Line v1 has four line types, `card`, `pulse`, `alert` and `resolved`, and none of them is a
  command. A device too small to check a signature can't check who sent a command, so commands would need signing:
  an open item.
- **The Flatline is still a 200.** A silent device is not an HTTP error; the Pulse says `unknown`, so a client knows
  the last news is too old to trust.
- **You did the noticing.** The bridge never decided that anything was wrong: the `alert` came from "the chip", and
  the bridge only served it.

## Stop and clean up

Press Ctrl+C in the first terminal (a `KeyboardInterrupt` traceback is normal). To remove the chip folder:
`rm -rf ~/my-chip`.
