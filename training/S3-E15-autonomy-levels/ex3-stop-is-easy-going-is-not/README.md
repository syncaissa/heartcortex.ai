# Example 3: Stop is one easy act; going again needs a person

**What it shows.** Episode S3-E15, *Autonomy Levels A0 to A5*, Rule 1: **the stop button always works.** The
[thermostat simulator](../../../thermostatSimulator/README.md) promises **A3, Suggests**: its clearly labelled mock
AI (plain rules, no model) proposes fixes, and each one waits for a person's yes. Here you press Stop while a
suggestion is waiting. One request, no approval, no internet: the level drops to 2, the waiting suggestion is
cancelled, and the system only watches and explains. Then you try to start again, and that takes a person at the
device. *Any one can stop; many must agree to go.*

It uses `actions.py` from
[S1-E03 Example 1](../../S1-E03-brain-proposes-heart-decides/ex1-ai-suggestion-waits/): it lists the HEART's
Actions, one line each.

## Prerequisites

- Python 3.8 or newer and `curl`. Two terminals, both opened in this folder
  (`training/S3-E15-autonomy-levels/ex3-stop-is-easy-going-is-not`).
- Port 43278 free.

## Steps

**1. Terminal 1: start the thermostat.** `--scenario ai --speed 10` makes the mock AI suggest within about 30
seconds.

```sh
python3 ../../../thermostatSimulator/thermostatSimulator.py --no-monitor --scenario ai --speed 10 --seed 1
```

```text
  Smart Thermostat Simulator (demo, controls no real heating)
  …
21:29:33 HEART API on http://127.0.0.1:43278/heart/v1/pulse  (owner key for private views: DLG20vXP3XI3Bzf70VJrTWr3)
21:29:33 room  19.5 C · target 20.0 (heat) · CALL · boiler ON  flow 36.4 C starts 1 · outdoor   4.9 C · battery 2.98 V · wifi up · HEART healthy
21:29:48 room  20.3 C · target 20.0 (heat) · CALL · boiler ON  flow 67.5 C starts 1 · outdoor   4.9 C · battery 2.98 V · wifi up · HEART healthy
21:30:02 HEART APP  Night temperature: 20 to 18 °C at night?  code 5F5BA4  (approve in the owner's app within 900 s: echo 5f5ba42d11cc60e7d170cfe3998c160a7b4af86ab5a409545de134d217eb0846 > app.approve)
```

Wait for the `HEART APP` line, then leave it running. The key and the digest are new on every run: use yours.

**2. Terminal 2: the level now, and what is waiting.** Paste your own owner key:

```sh
export KEY=DLG20vXP3XI3Bzf70VJrTWr3        # yours, from terminal 1
A="Authorization: Bearer $KEY"
AP=../../S1-E03-brain-proposes-heart-decides/ex1-ai-suggestion-waits/actions.py
curl -s http://127.0.0.1:43278/heart/v1/tending/autonomy | grep -A4 '"data"'
python3 $AP
```

```text
 "data": {
  "max": 3,
  "current": 3,
  "mode": "suggest"
 }
awaiting-approval  by ai/mock-ai    night_setpoint -> 18
                   id fe02d3cf-c08f-411d-81f9-6198b9234837
                   digest 5f5ba42d11cc60e7d170cfe3998c160a7b4af86ab5a409545de134d217eb0846
```

`max` is the ceiling a person set, `current` the level in force, and `mode` follows from it: `suggest` at A3.

**3. Press Stop.** One request with the owner key. No approval, no body:

```sh
curl -s -X POST -H "$A" http://127.0.0.1:43278/heart/v1/tending/stop | grep -A5 '"data"'
```

```text
 "data": {
  "max": 2,
  "current": 2,
  "mode": "observe",
  "stoppedAt": "2026-12-14T21:30:05Z",
  "approvalTimeoutSec": 900,
```

Terminal 1 says, at once:

```text
21:30:05 HEART action cancelled: Night temperature (20 to 18 °C at night). Stopped
21:30:05 HEART stopped (the owner asked): mode observe. It still notices; nothing automatic is suggested until a person resumes it.
```

**4. See what Stop did.**

```sh
python3 $AP
curl -s -H "$A" http://127.0.0.1:43278/heart/v1/pulse | grep -A4 '"autonomy"'
```

```text
cancelled          by ai/mock-ai    night_setpoint -> 18
                   id fe02d3cf-c08f-411d-81f9-6198b9234837
  "autonomy": {
   "max": 2,
   "current": 2,
   "limitedBy": "stopped"
  },
```

Now say yes to the cancelled suggestion, as the owner would in the app (paste the digest from terminal 1):

```sh
echo 5f5ba42d11cc60e7d170cfe3998c160a7b4af86ab5a409545de134d217eb0846 > app.approve     # your digest
```

```text
21:30:14 HEART APP: the approval names no waiting Action's digest: nothing approved
```

Keep an eye on terminal 1: the `room` line still comes every 15 seconds, and the boiler still heats when the room
calls for it. Stop ended automatic action, not the thermostat.

**5. Try to start again.** Raise the ceiling back to 3:

```sh
curl -s -X PUT -H "$A" -d '{"max": 3}' http://127.0.0.1:43278/heart/v1/tending/autonomy | grep -E '"(operation|status|risk)"'
```

```text
  "operation": "PUT /heart/v1/tending/autonomy",
  "status": "awaiting-approval",
  "risk": "destructive",
```

Terminal 1 shows it on the thermostat's display:

```text
21:30:15 THERMOSTAT DISPLAY  Resume suggestions: autonomy ceiling 2 to 3?  code 711178  (press the button within 900 s: touch button.press)
```

The owner key alone can't say yes:

```sh
ID=$(python3 $AP | awk 'NR==2 {print $2}')
curl -s -X POST -H "$A" -d '{"decision":"approve"}' http://127.0.0.1:43278/heart/v1/actions/$ID/decision | grep '"detail"'
```

```text
 "detail": "Approve with proof of presence: your own change by pressing the button on the thermostat, the AI's suggestion in the owner's app. A key alone, or an AI that holds it, can never approve a physical change.",
```

**6. Be there: press the thermostat's button.**

```sh
touch button.press
python3 $AP
curl -s http://127.0.0.1:43278/heart/v1/tending/autonomy | grep -A4 '"data"'
```

```text
succeeded          by human/owner   max -> 3              approved via device-button
                   id b8b46679-d468-4720-845a-1b76d744b77c
cancelled          by ai/mock-ai    night_setpoint -> 18
                   id fe02d3cf-c08f-411d-81f9-6198b9234837
 "data": {
  "max": 3,
  "current": 3,
  "mode": "suggest"
 }
```

and terminal 1 says:

```text
21:30:16 HEART resumed: mode suggest. The mock AI may suggest again; every suggestion still waits for a yes.
```

(If `actions.py` still shows `awaiting-approval`, run it again: the simulator checks for the button about once a
second.)

> These outputs come from a real run on a test port; on the default you see 43278, as above. Everything else is
> the same, apart from the times, the key, the ids and the digests. `python3 $AP <port>` reads another port.

## What to notice

- **Stop is one request.** No approval, no internet, no waiting for anyone to read and confirm. By the time the
  reply came, the level was 2 and the mode `observe`.
- **It cancels what is waiting.** The AI's suggestion became `cancelled`, and a yes that comes later approves
  nothing.
- **It still notices and explains.** The level is 2, not 0: the HEART goes on watching, and the Pulse says why the
  level is lower: `limitedBy: stopped`.
- **Stop is not halt.** The heating goes on. To switch a machine off you would use its own halt command, and an
  emergency stop belongs to the certified safety system, which HEART never touches.
- **Going again is hard on purpose.** Raising the level is a change to authority, so it is `destructive`. It waits
  for a person at the device, and the key alone gets `403`. *Any one can stop; many must agree to go.*
- **The second route.** `PUT /heart/v1/tending/autonomy` with `{"max": 2}` (or lower) has exactly the same effect
  as the stop request. Try it once the thermostat is back at 3.

## Stop and clean up

Press **Ctrl-C** in terminal 1. The simulator removes `button.press` and `app.approve` when it reads them, and with
`--no-monitor` it writes no state file, so nothing is left behind.
