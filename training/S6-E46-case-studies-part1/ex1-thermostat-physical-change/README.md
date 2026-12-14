# Example 1: a physical change on a running case study

**What it shows.** In the episode ([S6-E46: Case Studies, Part 1](../)), the air-conditioner's setpoint command keeps
a physical change safe with a few plain lines: a range, the physical flag, guards, and the firmware's own control left
where it is. The AC controller needs a built `heartd`, but one of the book's eleven simulated devices, the smart
thermostat ([`thermostatSimulator/`](../../../thermostatSimulator/README.md), case study
[`guides/Thermostat.md`](../../../guides/Thermostat.md)), runs with Python alone and makes the same decisions. Here
you ask it for a setpoint that is out of range, a good one, an approval with only a key, a press of its button, a
second change too soon, and a change to one of the firmware's own limits.

The thermostat's numbers are its own: setpoints 10 to 28 °C (the AC's are 16 to 30), and one change per setting every
5 simulated minutes (the AC's guards are 10 seconds and 30 an hour). The idea is the same.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL). Nothing to install.
- The repository cloned (see [the training README](../../README.md)).
- Port 43278 free. If it is taken, add `--port 43279` (or any free port) to the simulator and use that port below.

The simulator runs with `--no-monitor`: it reports to no site, and nothing leaves your computer. It switches no real
heating.

## Steps

**1. Start the thermostat** in a scratch folder (it writes its log there, and its "button" is a file there). From this
folder:

```sh
SIM="$PWD/../../../thermostatSimulator/thermostatSimulator.py"
mkdir -p ~/thermo-try && cd ~/thermo-try
python3 "$SIM" --no-monitor > sim.log 2>&1 &
sleep 2; tail -n 2 sim.log
```

```text
22:24:38 HEART API on http://127.0.0.1:43278/heart/v1/pulse  (owner key for private views: 0Q93Qa3ZTZs2mZLmqIbt2vhv)
22:24:38 room  19.6 C · target 20.0 (heat) · CALL · boiler ON  flow 30.7 C starts 1 · outdoor   4.6 C · battery 2.99 V · wifi up · HEART healthy
```

Keep the owner key in a header, and name the setpoint's address:

```sh
KEY=$(grep -o 'private views: [^)]*' sim.log | cut -d' ' -f3)
A="Authorization: Bearer $KEY"
API=http://127.0.0.1:43278/heart/v1
P=$API/properties/org.heartaispec.demo.thermostat
```

**2. Ask for 35 °C.** The range stops it before anything is asked or changed.

```sh
curl -s -X PUT -H "$A" -d '{"value": 35}' $P.setpoint
```

```text
{
 "type": "https://heartcortex.ai/problems/out-of-range",
 "title": "out of range",
 "status": 422,
 "detail": "setpoint must be 10 to 28 °C. Frost protection (5 °C) stays on whatever you set.",
 "code": "out-of-range"
}
```

**3. Ask for 21 °C.** It is in range, so an Action is created, and it waits.

```sh
curl -s -X PUT -H "$A" -d '{"value": 21}' $P.setpoint > action.json
python3 -m json.tool action.json | grep -E '"(status|physical|explanation)"'
ID=$(python3 -c "import json; print(json.load(open('action.json'))['data']['id'])")
```

```text
        "status": "awaiting-approval",
        "physical": true,
        "explanation": "Press the thermostat's button within 900 s to approve. Its display shows code E2C7E4.",
```

**4. Try to approve it with the key alone.**

```sh
curl -s -X POST -H "$A" -d '{"decision": "approve"}' $API/actions/$ID/decision
```

```text
{
 "type": "https://heartcortex.ai/problems/presence-required",
 "title": "presence required",
 "status": 403,
 "detail": "Approve with proof of presence: your own change by pressing the button on the thermostat, the AI's suggestion in the owner's app. A key alone, or an AI that holds it, can never approve a physical change.",
 "code": "presence-required"
}
```

**5. Press the thermostat's button** (in the simulator, a file called `button.press`).

```sh
tail -n 1 sim.log
touch button.press; sleep 2; tail -n 1 sim.log
curl -s -H "$A" $API/actions/$ID | python3 -m json.tool | grep '"status"'
```

```text
22:24:40 THERMOSTAT DISPLAY  Setpoint: 20 to 21 °C?  code E2C7E4  (press the button within 900 s: touch button.press)
22:24:41 HEART applied Setpoint: 20 to 21 °C (approved by device-button)
        "status": "succeeded",
```

**6. Ask again at once, for 22 °C.** The guard refuses a repeat this soon.

```sh
curl -s -X PUT -H "$A" -d '{"value": 22}' $P.setpoint
```

```text
{
 "type": "https://heartcortex.ai/problems/guard-failed",
 "title": "guard failed",
 "status": 409,
 "detail": "minIntervalSec: setpoint changed 1 s ago; one change per 300 s",
 "code": "guard-failed"
}
```

**7. Try to change one of the firmware's own limits.**

```sh
curl -s -X PUT -H "$A" -d '{"value": 30}' $P.max_setpoint
```

```text
{
 "type": "https://heartcortex.ai/problems/conflict",
 "title": "conflict",
 "status": 409,
 "detail": "max_setpoint is read-only. The firmware's limits (frost protection, maximum, anti-short-cycle) and the boiler can never be changed through HEART.",
 "code": "conflict"
}
```

> These outputs come from a real run. That run used a test port, so its `HEART API on` line showed that port; on the
> default you see 43278, as above. Your times, owner key and display code differ.

## What to notice

- **The range acts first.** 35 °C is refused with `422 out-of-range` before any Action exists, as the AC's input
  schema refuses 35 before it can reach the board.
- **Physical means a person.** The change is marked `"physical": true` and waits. The owner's key alone is refused
  with `403 presence-required`; only a press of the thermostat's own button, a person standing there, makes it run.
- **The guards protect the machine.** A second change one second later is `409 guard-failed`, whoever asks: the
  thermostat's version of the AC's "at most one change every 10 seconds, 30 an hour".
- **The product's own control stays where it is.** The firmware's maximum, frost protection and anti-short-cycle
  timer are read-only to HEART (`409 conflict`), and the room line in `sim.log` shows the firmware's loop still
  calling for heat, with HEART beside it.

## Stop and clean up

```sh
kill %1
cd .. && rm -rf ~/thermo-try
```

This example does not touch your `my-heart` folder.
