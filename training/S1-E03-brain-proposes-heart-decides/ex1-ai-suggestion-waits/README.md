# Example 1: the AI's suggestion waits for your yes

**What it shows.** The episode's one rule: *the brain proposes, the heart decides*. The thermostat simulator has a
clearly labelled **mock AI** (a few plain rules, no model, no network). It proposes a lower night temperature. The
proposal becomes an Action in the HEART's gate, marked as started by the AI, and it waits. It never runs on its own,
and the owner key alone can't approve it, so an AI holding the key couldn't either. It runs only when the owner says
yes over its digest in the owner's app. In this simulator that is a file: `echo <digest> > app.approve`.

**Prerequisites.** Python 3.8 or newer and `curl`. Two terminals, both opened in this folder
(`training/S1-E03-brain-proposes-heart-decides/ex1-ai-suggestion-waits`).

`actions.py` (in this folder) is a small helper. It reads the HEART's list of Actions with the owner key and prints
one line per Action: who asked, what for, where it stands and how it was approved.

## Steps

**1. Terminal 1: start the thermostat.** `--scenario ai` makes the mock AI suggest early, and `--speed 10` runs the
simulated clock ten times faster, so the suggestion comes in about 30 seconds. `--seed 1` repeats the same simulated
house.

```sh
python3 ../../../thermostatSimulator/thermostatSimulator.py --no-monitor --scenario ai --speed 10 --seed 1
```

```
  Smart Thermostat Simulator (demo, controls no real heating)
  A DEMONSTRATION. Simulated house, thermostat and boiler. HEART is not in the control loop and never overrides the
  firmware's limits. Your own change waits for a press of the thermostat's button: touch button.press here.
  The mock AI's suggestion waits for your yes in the owner's app: echo <digest> > app.approve (the digest is logged).
  Scenarios: ai · speed 10.0x · approvals on the monitor site: off

18:57:45 HEART API on http://127.0.0.1:43278/heart/v1/pulse  (owner key for private views: ONHUzEqZdBiCyYpE5yB_SPtc)
18:57:45 room  19.5 C · target 20.0 (heat) · CALL · boiler ON  flow 36.4 C starts 1 · outdoor   5.5 C · battery 2.98 V · wifi up · HEART healthy
18:58:00 room  20.3 C · target 20.0 (heat) · CALL · boiler ON  flow 67.5 C starts 1 · outdoor   5.5 C · battery 2.98 V · wifi up · HEART healthy
18:58:14 HEART APP  Night temperature: 20 to 18 °C at night?  code 2CE26C  (approve in the owner's app within 900 s: echo 2ce26c4cf7040adf27066a79676008b1c020812e5215cfa4d7ed808ba68a135c > app.approve)
```

The last line is the mock AI's proposal, shown to the owner's "app". Leave this terminal running.

The owner key, the Action's id and its digest are new on every run, even with the same seed. Use the ones *your*
run prints.

**2. Terminal 2: look at what is waiting.** Paste your own owner key:

```sh
export KEY=ONHUzEqZdBiCyYpE5yB_SPtc        # yours, from terminal 1
A="Authorization: Bearer $KEY"
python3 actions.py
```

```
awaiting-approval  by ai/mock-ai    night_setpoint -> 18
                   id ebf3af55-a6b0-454d-9c0c-ed0dc3181fe3
                   digest 2ce26c4cf7040adf27066a79676008b1c020812e5215cfa4d7ed808ba68a135c
```

**3. Try to approve it with the owner key.** This is what an AI that held the key would try:

```sh
ID=ebf3af55-a6b0-454d-9c0c-ed0dc3181fe3     # yours, from actions.py
curl -s -X POST -H "$A" -d '{"decision":"approve"}' http://127.0.0.1:43278/heart/v1/actions/$ID/decision
```

```
{
 "type": "https://heartcortex.ai/problems/presence-required",
 "title": "presence required",
 "status": 403,
 "detail": "Approve with proof of presence: your own change by pressing the button on the thermostat, the AI's suggestion in the owner's app. A key alone, or an AI that holds it, can never approve a physical change.",
 "code": "presence-required"
}
```

**4. Check that nothing changed.** There is no night temperature yet:

```sh
curl -s -H "$A" http://127.0.0.1:43278/heart/v1/properties/night_setpoint
```

```
{
 …
 "type": "heart.property",
 …
 "heartprivacy": "private",
 "data": {
  "name": "org.heartaispec.demo.thermostat.night_setpoint",
  "privacy": "private",
  "value": null,
  "writable": true,
  …
  "unit": "Cel"
 }
}
```

Run `python3 actions.py` again as often as you like. The suggestion stays `awaiting-approval` until someone says yes
or no, or 900 seconds pass (then it expires and nothing changes).

**5. Say yes, as the owner, in the "app".** Paste the digest from terminal 1:

```sh
echo 2ce26c4cf7040adf27066a79676008b1c020812e5215cfa4d7ed808ba68a135c > app.approve     # your digest
```

Within a second, terminal 1 says:

```
18:58:51 HEART applied Night temperature: 20 to 18 °C at night (approved by webauthn)
```

**6. See the result.**

```sh
python3 actions.py
curl -s -H "$A" http://127.0.0.1:43278/heart/v1/properties/night_setpoint
```

```
succeeded          by ai/mock-ai    night_setpoint -> 18  approved via webauthn
                   id ebf3af55-a6b0-454d-9c0c-ed0dc3181fe3
{
 …
  "name": "org.heartaispec.demo.thermostat.night_setpoint",
  "privacy": "private",
  "value": 18,
 …
}
```

The port is 43278 by default; `--port` on the simulator changes it, and `python3 actions.py <port>` follows. This
output was recorded on another port, and is otherwise the same.

## What to notice

- The AI's proposal is an **Action** with `initiator` `ai/mock-ai`. Proposing is all it can do: the simulator's
  `MockAI` has no other way to the thermostat.
- The **owner key is not a yes**. A key proves who is calling, not that a person is there. An AI that held the key
  would still get `403 presence-required`.
- The yes is bound to **this one change**: the app's approval names the Action's digest. A digest of anything else
  approves nothing.
- The change runs through the thermostat's own `apply()`, which keeps the firmware's limits. The HEART decides; the
  controller still has the last word on what a value may be.

## Stop and clean up

Press **Ctrl-C** in terminal 1:

```
19:01:35 stopped. The monitor site will show a Flatline if this device stays silent for three Pulse intervals.
```

(With `--no-monitor` there is no site, so nothing happens.) The simulator removes `app.approve` when it reads it, and
with `--no-monitor` it writes no state file, so nothing is left behind.
