# Example 2: the button proves you are there, not that the AI is right

**What it shows.** The heart *decides*, and part of deciding is knowing **who asked**. Heating acts on the physical
world, so every change waits for a person. When **you** ask for a change through the local HEART API, a press of the
thermostat's own button proves you are standing there, and your change runs. When the **AI** proposes a change, the
same press approves nothing. The gate tells the two apart, so an AI can't get its proposal approved by a person who is
only pressing the button for their own change. You can always say **no** to the AI without any proof.

In this simulator the button is a file: `touch button.press`.

**Prerequisites.** Python 3.8 or newer and `curl`. Two terminals, both opened in this folder
(`training/S1-E03-brain-proposes-heart-decides/ex2-button-is-not-a-yes`). It uses the `actions.py` helper from
[Example 1](../ex1-ai-suggestion-waits/), which lists the HEART's Actions one per line.

## Steps

**1. Terminal 1: start the thermostat.** The same command as in Example 1. The mock AI will make its suggestion about
30 seconds after the start, so do steps 2 to 4 before that.

```sh
python3 ../../../thermostatSimulator/thermostatSimulator.py --no-monitor --scenario ai --speed 10 --seed 1
```

```
  Smart Thermostat Simulator (demo, controls no real heating)
  …
18:59:06 HEART API on http://127.0.0.1:43278/heart/v1/pulse  (owner key for private views: k1au0bAvfL9lMUWnj56EYSvy)
18:59:06 room  19.5 C · target 20.0 (heat) · CALL · boiler ON  flow 36.4 C starts 1 · outdoor   5.5 C · battery 2.98 V · wifi up · HEART healthy
```

The owner key, ids and digests are new on every run. Use the ones *your* run prints.

**2. Terminal 2: ask for your own change.** Set the room to 21 °C:

```sh
export KEY=k1au0bAvfL9lMUWnj56EYSvy        # yours, from terminal 1
A="Authorization: Bearer $KEY"
curl -s -X PUT -H "$A" -d '{"value": 21}' http://127.0.0.1:43278/heart/v1/properties/setpoint
```

```
{
 …
 "type": "heart.action",
 …
 "data": {
  "id": "80e6b0e0-f319-4d77-afb6-6ac80d6a8f3f",
  "operation": "PUT /heart/v1/properties/org.heartaispec.demo.thermostat.setpoint",
  "status": "awaiting-approval",
  "risk": "write",
  "physical": true,
  …
  "initiator": {
   "kind": "human",
   "id": "owner"
  },
  …
  "explanation": "Press the thermostat's button within 900 s to approve. Its display shows code 8C1464.",
  …
 }
}
```

Terminal 1 shows it on the thermostat's "display":

```
18:59:09 THERMOSTAT DISPLAY  Setpoint: 20 to 21 °C?  code 8C1464  (press the button within 900 s: touch button.press)
```

**3. The key alone is not enough, even for your own change.**

```sh
ID=80e6b0e0-f319-4d77-afb6-6ac80d6a8f3f     # yours, the "id" in "data" above
curl -s -X POST -H "$A" -d '{"decision":"approve"}' http://127.0.0.1:43278/heart/v1/actions/$ID/decision
```

```
{
 …
 "status": 403,
 "detail": "Approve with proof of presence: your own change by pressing the button on the thermostat, the AI's suggestion in the owner's app. A key alone, or an AI that holds it, can never approve a physical change.",
 "code": "presence-required"
}
```

**4. Press the button.**

```sh
touch button.press
```

Terminal 1:

```
18:59:10 HEART applied Setpoint: 20 to 21 °C (approved by device-button)
```

**5. Wait for the AI's suggestion.** About 30 seconds after the start, terminal 1 shows:

```
18:59:35 HEART APP  Night temperature: 21 to 18 °C at night?  code 54533D  (approve in the owner's app within 900 s: echo 54533d2daa5644422808c4fe5abb0daaabfbbbb261e7f9edcb44e936ef0edc82 > app.approve)
```

(If it came while your own change was still waiting, your change waits first and the AI waits its turn. If you ask
for a change while the AI's suggestion waits, yours replaces it. Only one change waits at a time, so one press can
never approve the wrong thing.)

**6. Press the button again.**

```sh
touch button.press
```

Terminal 1:

```
18:59:36 THERMOSTAT button pressed: the button never approves the AI's suggestion. Approve it in the owner's app (simulator: echo 54533d2daa5644422808c4fe5abb0daaabfbbbb261e7f9edcb44e936ef0edc82 > app.approve)
```

```sh
python3 ../ex1-ai-suggestion-waits/actions.py
```

```
awaiting-approval  by ai/mock-ai    night_setpoint -> 18
                   id a12427c2-78fd-45cb-91f9-94166556dffb
                   digest 54533d2daa5644422808c4fe5abb0daaabfbbbb261e7f9edcb44e936ef0edc82
succeeded          by human/owner   setpoint -> 21        approved via device-button
                   id 80e6b0e0-f319-4d77-afb6-6ac80d6a8f3f
```

Your change ran with `device-button`. The AI's is still waiting.

**7. Claiming a button press through the API doesn't work either.**

```sh
ID=a12427c2-78fd-45cb-91f9-94166556dffb     # yours: the AI's Action
curl -s -X POST -H "$A" -d '{"decision":"approve","presence":{"method":"device-button"}}' \
     http://127.0.0.1:43278/heart/v1/actions/$ID/decision
```

```
{
 "type": "https://heartcortex.ai/problems/presence-required",
 "title": "presence required",
 "status": 403,
 "detail": "A button press never approves another's Action, such as the AI's suggestion: approve it with proof of presence over its digest, in the owner's app.",
 "code": "presence-required"
}
```

**8. Say no. That needs no proof.**

```sh
curl -s -X POST -H "$A" -d '{"decision":"deny"}' http://127.0.0.1:43278/heart/v1/actions/$ID/decision
python3 ../ex1-ai-suggestion-waits/actions.py
```

```
{
 …
  "status": "denied",
 …
}
denied             by ai/mock-ai    night_setpoint -> 18
                   id a12427c2-78fd-45cb-91f9-94166556dffb
succeeded          by human/owner   setpoint -> 21        approved via device-button
                   id 80e6b0e0-f319-4d77-afb6-6ac80d6a8f3f
```

Terminal 1:

```
18:59:38 HEART action denied: Night temperature (21 to 18 °C at night)
```

The port is 43278 by default; `--port` on the simulator changes it, and `python3 actions.py <port>` follows. This
output was recorded on another port, and is otherwise the same.

## What to notice

- The gate records **who started** each Action: `human/owner` or `ai/mock-ai`. That one field changes what counts
  as a yes.
- The **button proves presence for a person's own request**. It never approves someone else's, and an AI's proposal
  is always someone else's. (HEART Part 6, HC 6.3.6(2)(d).)
- A **key is not a person**: with the key alone, `approve` is refused for both kinds of change.
- **Saying no is always easy**: `deny` needs no proof. Saying yes to a physical change always needs a person.

## Stop and clean up

Press **Ctrl-C** in terminal 1:

```
18:59:43 stopped. The monitor site will show a Flatline if this device stays silent for three Pulse intervals.
```

(With `--no-monitor` there is no site, so nothing happens.) The simulator removes `button.press` each time it reads
it, and with `--no-monitor` it writes no state file, so nothing is left behind.
