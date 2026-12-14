# Example 2: A2 explains, with evidence you can check

**What it shows.** Episode S3-E15, *Autonomy Levels A0 to A5*. At **A2, Explains**, each alert also carries a
likely cause in plain words, a confidence (low, medium or high), and **evidence**: the sequence numbers of the exact
events in the Rhythm that led to the conclusion, so a person can check it.

The [thermostat simulator](../../../thermostatSimulator/README.md) has a staged fault that matches the episode's air
conditioner: **short cycling**. Air in the radiators makes the boiler's flame cut out after seconds, so it starts
again and again. [`why.py`](why.py), in this folder, reads the owner's view of each alert and then looks up every
evidence event in the Rhythm.

## Prerequisites

- Python 3.8 or newer and `curl`. Two terminals, both opened in this folder
  (`training/S3-E15-autonomy-levels/ex2-a2-explains-with-evidence`).
- Port 43278 free.

## Steps

**1. Terminal 1: start the thermostat with the short-cycling fault.** `--speed 20` runs the simulated clock twenty
times faster, so the fault appears in about a minute. `--seed 1` repeats the same simulated house.

```sh
python3 ../../../thermostatSimulator/thermostatSimulator.py --no-monitor --scenario cycling --speed 20 --seed 1
```

```text
  Smart Thermostat Simulator (demo, controls no real heating)
  …
  Scenarios: cycling · speed 20.0x · approvals on the monitor site: off

21:27:10 HEART API on http://127.0.0.1:43278/heart/v1/pulse  (owner key for private views: eEoV9ksfy-qeRhVFMd0lgGlt)
21:27:10 room  19.5 C · target 20.0 (heat) · CALL · boiler ON  flow 41.8 C starts 1 · outdoor   4.9 C · battery 2.98 V · wifi up · HEART healthy
…
21:28:10 room  18.9 C · target 20.0 (heat) · CALL · boiler off flow 32.7 C starts 3 · outdoor   4.6 C · battery 2.98 V · wifi up · HEART healthy
21:28:20 HEART warning  actuators.short-cycling: The boiler switches on and off far too often. 4 burner starts in 10 minutes, each flame lasting under a minute. This wears the boiler and wastes gas. Bleed the radiators and check the pump, or call the installer. No fix HEART can make: the anti-short-cycle timers are the firmware's.
```

That last line is A1 at work: it noticed, and it told a person. Leave it running. The owner key is new on every
run: use the one *your* run prints.

**2. Terminal 2: ask why.** Paste your own owner key:

```sh
export KEY=eEoV9ksfy-qeRhVFMd0lgGlt        # yours, from terminal 1
python3 why.py
```

```text
actuators.short-cycling  (warning, escalated)
  what:       The boiler switches on and off far too often
  cause:      The flame cuts out after seconds: likely low water flow (air in the radiators, a stuck pump)
  confidence: medium
  evidence:   Rhythm event 1, state.readings: The readings behind actuators.short-cycling
              roomTemperature = 17.92
              target = 20.0
              callForHeat = true
              boilerFiring = true
              boilerLockout = false
              burnerStarts10min = 4
              sensorQuality = "good"
              batteryVoltage = 2.98
              wifiLink = true
```

If it says `no alerts yet`, wait a few seconds and run it again. Your readings may differ a little. Soon the
simulated installer fixes the fault: the status then reads `resolved`, and the cause and the evidence stay.

**3. Ask as anyone else, without the key.**

```sh
curl -s http://127.0.0.1:43278/heart/v1/arrhythmias | grep -c '"cause"'
curl -s http://127.0.0.1:43278/heart/v1/rhythm
```

```text
0
{
 "type": "https://heartcortex.ai/problems/unauthenticated",
 "title": "unauthenticated",
 "status": 401,
 "detail": "Actions and the Rhythm are private: send the owner key",
 "code": "unauthenticated"
}
```

> These outputs come from a real run on a test port; on the default you see 43278, as above. Everything else is
> the same, apart from the times and the key.

## What to notice

- **Cause, confidence, evidence.** The cause is a *likely* one, and it says so: `confidence: medium`. The evidence
  is Rhythm event 1, the readings the HEART kept when it raised the alert: `burnerStarts10min = 4`.
- **You can check it.** The conclusion points at real events, not at the model's say-so. That's why A2 needs at
  least HEART Connected: the Rhythm has to be there.
- **It is honest about what it can't do.** "No fix HEART can make": this thermostat promises A3, but for this fault
  the maker lists no fix, so it suggests none. An honest "cause unknown" would be allowed too; a confident wrong
  answer would be a failure.
- **No AI needed.** The causes are plain rules written by the maker. Only A5 needs an AI model.
- **The why is private.** Anyone sees that an alert exists; only the owner sees its cause and the readings behind it.

## Stop and clean up

Press **Ctrl-C** in terminal 1. With `--no-monitor` the simulator writes no state file, so nothing is left behind.
