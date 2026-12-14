# Example 1: run a case-study simulator, and watch the thermostat wait for you

**What it shows.** Episode 48 ([Season 6, Episode 48: Eleven Simulated Devices](https://github.com/syncaissa/heartcortex.ai/tree/main/training/S6-E48-case-studies-part3))
says each of the eleven case studies has a simulator: one Python file, standard library only, with its own local
HEART API and faults staged on a timeline. Here you run the thermostat, the second rung of the ladder: **every change
waits for a person**. You ask for a warmer room with the owner key, see the key alone refused as an approval, press
the thermostat's "button", and then watch the staged boiler fault: HEART explains it, and says it has no fix,
because it never resets a boiler.

The simulator is [`thermostatSimulator/thermostatSimulator.py`](../../../thermostatSimulator/thermostatSimulator.py),
its readme is [`thermostatSimulator/README.md`](../../../thermostatSimulator/README.md), and the case study behind
it, step by step for a real product, is [`guides/Thermostat.md`](../../../guides/Thermostat.md).

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL). Nothing to install.
- The repository cloned (see [the training README](../../README.md)).
- Port 43278 free. It is also your my-heart program's port: stop that first. If the port is taken, the simulator
  stops and says so; add `--port 43279` and use that port below.
- Two terminals, both in this folder.

## Steps

**1. Start the thermostat.** In the first terminal, from this folder. `--scenario boiler` stages the boiler fault,
`--speed 20` runs 20 simulated seconds per real second, and `--no-monitor` keeps it on your computer (nothing is
sent to HEART Hub):

```sh
python3 ../../../thermostatSimulator/thermostatSimulator.py --scenario boiler --speed 20 --no-monitor --duration 300
```

```text
  Smart Thermostat Simulator (demo, controls no real heating)
  A DEMONSTRATION. Simulated house, thermostat and boiler. HEART is not in the control loop and never overrides the
  firmware's limits. Your own change waits for a press of the thermostat's button: touch button.press here.
  The mock AI's suggestion waits for your yes in the owner's app: echo <digest> > app.approve (the digest is logged).
  Scenarios: boiler · speed 20.0x · approvals on the monitor site: off

22:31:42 HEART API on http://127.0.0.1:43278/heart/v1/pulse  (owner key for private views: zXOj_I2lFvE824MAqavBH9hK)
22:31:42 room  19.5 C · target 20.0 (heat) · CALL · boiler ON  flow 41.8 C starts 1 · outdoor   5.0 C · battery 3.0 V · wifi up · HEART healthy
```

Leave it running. It prints one line every 15 seconds of what the thermostat knows. (Without `--no-monitor` it
would first print the HEART Hub registration steps and a claim code, as the episode shows.)

**2. Ask what this HEART may do.** In the second terminal, from this folder. Put in the owner key your simulator
printed:

```sh
KEY=zXOj_I2lFvE824MAqavBH9hK
A="Authorization: Bearer $KEY"
API=http://127.0.0.1:43278/heart/v1
curl -s $API/tending/autonomy
```

```text
{
 "specversion": "1.0",
 …
 "type": "heart.control",
 …
 "data": {
  "max": 3,
  "current": 3,
  "mode": "suggest"
 }
}
```

**3. Ask for a warmer room.** A change of the setpoint, with the owner key:

```sh
P=$API/properties/org.heartaispec.demo.thermostat
curl -s -X PUT -H "$A" -d '{"value": 21}' $P.setpoint | tee put.json
```

```text
{
 …
 "type": "heart.action",
 …
 "heartprivacy": "private",
 "data": {
  "id": "bb4a850d-e5ec-49f6-a162-3cf7f5cca7ad",
  "operation": "PUT /heart/v1/properties/org.heartaispec.demo.thermostat.setpoint",
  "status": "awaiting-approval",
  "risk": "write",
  "physical": true,
  …
  "explanation": "Press the thermostat's button within 900 s to approve. Its display shows code DE4526.",
  "digest": "de45269323bfa9a8ea1c07a58e8e9b9522f64c7597922c203ec57c88f964c989"
 }
}
```

The first terminal shows the thermostat's "display":

```text
22:31:44 THERMOSTAT DISPLAY  Setpoint: 20 to 21 °C?  code DE4526  (press the button within 900 s: touch button.press)
```

**4. Try to approve it with the key alone.**

```sh
ID=$(python3 -c 'import json; print(json.load(open("put.json"))["data"]["id"])')
curl -s -X POST -H "$A" -d '{"decision":"approve"}' $API/actions/$ID/decision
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

**5. Press the thermostat's button.** In the simulator, the button is a file in its working folder:

```sh
touch button.press
```

The first terminal shows:

```text
22:31:44 HEART applied Setpoint: 20 to 21 °C (approved by device-button)
```

And the Action records how it was approved:

```sh
curl -s -H "$A" $API/actions/$ID
```

```text
{
 …
 "data": {
  …
  "status": "succeeded",
  …
  "decision": {
   "decision": "approve",
   "at": "2026-12-14T22:31:44Z",
   "by": "owner",
   "presenceMethod": "device-button"
  },
  "result": {
   "name": "org.heartaispec.demo.thermostat.setpoint",
   "value": 21
  }
 }
}
```

**6. Watch the boiler fault.** About half a minute after the start, the staged boiler stops lighting. In the first
terminal:

```text
22:32:16 HEART critical system.main-function-lost: The boiler does not heat when the thermostat calls for heat. Called for heat for over 2 minutes, but the burner has not fired (the boiler reports a lockout). The house will get cold. Check the boiler's display and gas supply, or call the installer. No fix HEART can make: it never resets a boiler.
```

Anyone may see the code; only the owner sees the explanation:

```sh
curl -s $API/arrhythmias
curl -s -H "$A" $API/arrhythmias
```

```text
{
 "items": [
  {
   …
   "heartprivacy": "public",
   "data": {
    "id": "0869cc73-5df1-48fa-b71c-d9acb90ec234",
    "code": "system.main-function-lost",
    "severity": "critical",
    "status": "escalated",
    "detectedAt": "2026-12-14T22:32:16Z"
   }
  }
 ]
}{
 "items": [
  {
   …
   "heartprivacy": "internal",
   "data": {
    …
    "summary": "The boiler does not heat when the thermostat calls for heat",
    "explanation": "Called for heat for over 2 minutes, but the burner has not fired (the boiler reports a lockout). The house will get cold. Check the boiler's display and gas supply, or call the installer. No fix HEART can make: it never resets a boiler.",
    "cause": {
     "text": "No ignition or a boiler lockout",
     "confidence": "medium"
    },
    …
```

> These outputs come from a real run. That run used a test port, so its `HEART API on` line showed that port; on
> the default you see 43278, as above. Your key, IDs, codes, times and readings differ.

## What to notice

- **One line runs a whole product.** House, firmware, boiler and HEART are one Python file; the local HEART API
  answers like a real device's hub. The same holds for all eleven simulators in the repository.
- **The key is not a person.** The owner key creates the change, but approving a physical change needs proof of
  presence: `403 presence-required`. Only a press of the thermostat's own button runs it, and the Action records
  `presenceMethod: device-button`. The display's code (`DE4526`) is the start of the Action's digest, so you see what
  you approve.
- **An AI only suggests here.** `mode: suggest` at level 3: the thermostat's mock AI (plain rules, no model) may
  propose, and its suggestions wait for a passkey in the owner's app, never for the button.
- **HEART explains; it does not take over.** The boiler fault is critical, and HEART says plainly that it has no fix.

## Stop and clean up

The simulator stops by itself after 300 seconds, or press Ctrl+C in the first terminal. Then, in the second:

```sh
rm -f put.json
```

With `--no-monitor` the simulator writes no state file, and it removes `button.press` when it reads it.
