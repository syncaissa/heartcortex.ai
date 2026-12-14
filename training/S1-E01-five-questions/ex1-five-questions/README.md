# Example 1: ask a thermostat the five questions

**What it shows.** The episode asks five questions that no product can answer in a common way today: *are you
healthy? what can you do? what may you share? who approved what you just did? how is your AI stopped?* Here you run
the simulated smart thermostat that ships with HEART-CORTEX, and put each question to it with `curl`. Each question has
a standard endpoint or field in the HEART API, and the same paths work on any HEART product, whatever the brand.

| Question | Where the HEART answers it |
|---|---|
| 1. Are you healthy? | `GET /heart/v1/pulse` → `status`, and `GET /heart/v1/arrhythmias` (the alerts) |
| 2. What can you do? | The Card `/.well-known/heart-card.json` → `modules`, `autonomy.level`; each property's `writable` |
| 3. What may you share? | The Card → `shares`; each property's `privacy` (`public`, `internal`, `private`) |
| 4. Who approved what you just did? | `GET /heart/v1/actions/<id>` → `initiator` and `decision.presenceMethod` |
| 5. How is your AI stopped? | `GET /heart/v1/tending/autonomy` and `POST /heart/v1/tending/stop` |

## Prerequisites

- Python 3.8 or newer, and `curl`. Nothing to install.
- This repository cloned (see [the track's README](../../README.md)), and a shell open in this folder,
  `training/S1-E01-five-questions/ex1-five-questions`.
- `brief.py` (in this folder) prints just the fields you name from a HEART answer, one line per message, so the
  answers fit on a screen. Without it you get the full JSON, which is fine too.

The simulator runs with `--no-monitor`: nothing leaves your computer. Its API listens on `127.0.0.1:43278`. If that
port is taken, add `--port <n>` to the simulator and use that port in `H` below (we tested on another port: the
output is the same).

## Steps

### 1. Start the thermostat

```sh
python3 ../../../thermostatSimulator/thermostatSimulator.py --no-monitor --seed 1 > sim.log 2>&1 &
SIM=$!
sleep 2
cat sim.log
```

```
  Smart Thermostat Simulator (demo, controls no real heating)
  A DEMONSTRATION. Simulated house, thermostat and boiler. HEART is not in the control loop and never overrides the
  firmware's limits. Your own change waits for a press of the thermostat's button: touch button.press here.
  …
18:54:10 HEART API on http://127.0.0.1:43278/heart/v1/pulse  (owner key for private views: zkGJUxMkJuihCRStEBhmLp5o)
18:54:10 room  19.6 C · target 20.0 (heat) · idle · boiler off flow 29.9 C starts 0 · outdoor   5.5 C · battery 2.98 V · wifi up · HEART healthy
```

The owner key is new on every start. Keep it, and two short names for the addresses:

```sh
KEY=$(sed -n 's/.*private views: \(.*\))$/\1/p' sim.log)
A="Authorization: Bearer $KEY"
H=http://127.0.0.1:43278/heart/v1
P=$H/properties/org.heartaispec.demo.thermostat
```

### 2. Question one: are you healthy?

Anyone may ask this, with no key:

```sh
curl -s $H/pulse | python3 brief.py status
curl -s $H/arrhythmias; echo
```

```
{"status": "healthy"}
{
 "items": []
}
```

`status` is one of `healthy`, `degraded` or `failing`, on every HEART product. The alert list is empty: nothing is
wrong. [Example 2](../ex2-staged-fault/README.md) breaks something on purpose.

### 3. Question two: what can you do?

The Card says what the product is and which parts of the standard it offers. The owner's view of the properties says
which values may be changed:

```sh
curl -s http://127.0.0.1:43278/.well-known/heart-card.json | python3 brief.py modules autonomy
curl -s -H "$A" $H/properties | python3 brief.py name writable
```

```
{"modules": ["properties", "control"], "autonomy": {"level": 3}}
{"name": "sensor_battery_status", "writable": false}
{"name": "room_temperature", "writable": false}
{"name": "sensor_quality", "writable": false}
{"name": "setpoint", "writable": true}
{"name": "mode", "writable": true}
…
{"name": "frost_protection", "writable": false}
{"name": "max_setpoint", "writable": false}
{"name": "night_setpoint", "writable": true}
…
```

Of 21 values, three may be changed: `setpoint`, `mode` and `night_setpoint`. Autonomy level 3 means "suggests and
waits for a yes": its AI never acts on its own. Try to change what belongs to the firmware:

```sh
curl -s -X PUT -H "$A" -d '{"value": 4}' $P.frost_protection | python3 brief.py status code detail
```

```
{"status": 409, "code": "conflict", "detail": "frost_protection is read-only. The firmware's limits (frost protection, maximum, anti-short-cycle) and the boiler can never be changed through HEART."}
```

### 4. Question three: what may you share?

```sh
curl -s http://127.0.0.1:43278/.well-known/heart-card.json | python3 brief.py shares
curl -s $H/properties | python3 brief.py name privacy value
curl -s -H "$A" $H/properties | python3 brief.py name privacy
```

```
{"shares": {"pulse": "public", "arrhythmia": "public", "property": "public", "control": "public", "action": "private", "rhythm": "private"}}
{"name": "sensor_battery_status", "privacy": "public", "value": "ok"}
{"name": "sensor_battery_status", "privacy": "public"}
{"name": "room_temperature", "privacy": "internal"}
…
{"name": "night_setpoint", "privacy": "private"}
{"name": "night_hours", "privacy": "private"}
{"name": "occupied", "privacy": "private"}
{"name": "people_home", "privacy": "private"}
{"name": "window_open", "privacy": "private"}
```

Without the key you see one value, the battery status. With it you see all 21, each with its privacy level. Ask for a
private one without the key:

```sh
curl -s $P.occupied | python3 brief.py status code
curl -s -H "$A" $P.occupied | python3 brief.py name privacy value
```

```
{"status": 404, "code": "not-found"}
{"name": "occupied", "privacy": "private", "value": true}
```

### 5. Question four: who approved what you just did?

Ask for a warmer room. Heating acts on the physical world, so the change waits:

```sh
curl -s -X PUT -H "$A" -d '{"value": 21}' $P.setpoint | python3 brief.py status initiator explanation
ID=$(curl -s -H "$A" $H/actions | python3 -c 'import json,sys; print(json.load(sys.stdin)["items"][0]["data"]["id"])')
curl -s -X POST -H "$A" -d '{"decision":"approve"}' $H/actions/$ID/decision | python3 brief.py status code
```

```
{"status": "awaiting-approval", "initiator": {"kind": "human", "id": "owner"}, "explanation": "Press the thermostat's button within 900 s to approve. Its display shows code 483136."}
{"status": 403, "code": "presence-required"}
```

The owner key alone cannot approve it: a key says which account is calling, not who is there. Press the thermostat's
button (in the simulator, a file in this folder), then ask what happened:

```sh
touch button.press; sleep 2
curl -s -H "$A" $H/actions/$ID | python3 brief.py status initiator decision
```

```
{"status": "succeeded", "initiator": {"kind": "human", "id": "owner"}, "decision": {"decision": "approve", "at": "2026-12-14T18:54:13Z", "by": "owner", "presenceMethod": "device-button"}}
```

### 6. Question five: how is your AI stopped?

```sh
curl -s $H/tending/autonomy | python3 brief.py
curl -s -X POST -H "$A" $H/tending/stop | python3 brief.py max current mode
curl -s -H "$A" $H/pulse | python3 brief.py status autonomy
```

```
{"max": 3, "current": 3, "mode": "suggest"}
{"max": 2, "current": 2, "mode": "observe"}
{"status": "healthy", "autonomy": {"max": 2, "current": 2, "limitedBy": "stopped"}}
```

Stop takes effect at once, needs no approval and no internet, and the thermostat is still `healthy` and still heats.
Turning the AI back on is the risky direction, so it waits for the button:

```sh
curl -s -X PUT -H "$A" -d '{"max": 3}' $H/tending/autonomy | python3 brief.py status risk explanation
touch button.press; sleep 2
curl -s $H/tending/autonomy | python3 brief.py
```

```
{"status": "awaiting-approval", "risk": "destructive", "explanation": "Press the thermostat's button to let the mock AI suggest again."}
{"max": 3, "current": 3, "mode": "suggest"}
```

The simulator's log tells the same story:

```sh
cat sim.log
```

```
…
18:54:12 THERMOSTAT DISPLAY  Setpoint: 20 to 21 °C?  code 483136  (press the button within 900 s: touch button.press)
18:54:13 HEART applied Setpoint: 20 to 21 °C (approved by device-button)
18:54:14 HEART stopped (the owner asked): mode observe. It still notices; nothing automatic is suggested until a person resumes it.
18:54:14 THERMOSTAT DISPLAY  Resume suggestions: autonomy ceiling 2 to 3?  code 01D6C2  (press the button within 900 s: touch button.press)
18:54:15 HEART resumed: mode suggest. The mock AI may suggest again; every suggestion still waits for a yes.
```

Times, IDs, the owner key and the 6-character codes differ in your run; everything else should match.

## What to notice

- **Five questions, five standard answers.** None of these paths is special to this thermostat. A tool written for
  this one can ask a HEART camera or a HEART pump the same things and get answers in the same shape.
- **Public, internal, private.** Without the key the product shares only what it marked `public`. A private value
  does not even admit that it exists (`404`).
- **A key is not a person.** The owner's key could ask for the change but not approve it. The approval records how a
  person proved they were there (`device-button`), and the Action records who asked (`initiator`). An AI's
  suggestion would carry `"kind": "ai"`.
- **Stop is one call, and the product keeps working.** The AI's ceiling drops to `observe` at once; getting it back
  needs a person.

## Stop and clean up

```sh
kill $SIM
rm -f sim.log
```

With `--no-monitor` the simulator writes no other files. If you closed the shell, stop it with
`pkill -f thermostatSimulator.py`.
