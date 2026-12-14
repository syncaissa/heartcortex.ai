# Example 2: break the boiler, and watch the HEART explain it

**What it shows.** Question one of the episode is *are you healthy? Is the product doing its main job, and if not,
what is wrong, in words a person can act on?* Here you stage a fault in the simulated thermostat: the boiler stops
lighting. You watch its HEART notice that the main job is lost, name it with a standard fault code
(`system.main-function-lost`, the same name on any HEART product, as P0300 is on any car), explain it in plain words,
and resolve it when the boiler is "repaired". It all happens on your computer, with no network and no AI model: the
noticing is plain rules inside the HEART.

## Prerequisites

- Python 3.8 or newer, and `curl`. Nothing to install.
- This repository cloned (see [the track's README](../../README.md)), and a shell open in this folder,
  `training/S1-E01-five-questions/ex2-staged-fault`.
- Two small helpers in this folder, standard library only: `watch.py` polls the public health every 2 seconds and
  prints a line when it changes; `brief.py` prints just the fields you name from a HEART answer.

The simulator runs with `--no-monitor`, so nothing leaves your computer. Its API listens on `127.0.0.1:43278`. If that
port is taken, add `--port <n>` to the simulator, use that port in `H`, and give it to `watch.py` as a second argument
(`python3 watch.py 110 <n>`). We tested on another port: the output is the same.

## Steps

### 1. Start the thermostat with the boiler fault staged

`--scenario boiler` makes the boiler fail to light after 560 simulated seconds, for 400 seconds, and opens a window
for two minutes so heat is soon needed. `--speed 10` runs ten simulated seconds per real second, so the fault comes
after about a minute. `--duration 130` stops the simulator by itself after 130 seconds.

```sh
python3 ../../../thermostatSimulator/thermostatSimulator.py --no-monitor --seed 1 --scenario boiler --speed 10 --duration 130 > sim.log 2>&1 &
SIM=$!
sleep 2
KEY=$(sed -n 's/.*private views: \(.*\))$/\1/p' sim.log)
A="Authorization: Bearer $KEY"
H=http://127.0.0.1:43278/heart/v1
```

### 2. Watch its health

```sh
python3 watch.py 110
```

It runs for 110 seconds. You see:

```
18:59:16 healthy  no open alerts
19:00:30 failing  system.main-function-lost (critical, escalated)
19:00:50 healthy  no open alerts
```

This is the public view: anyone may ask it, with no key, and it holds only the status and the fault code.

### 3. Read what the HEART told the owner

```sh
grep -E 'HEART (critical|resolved)' sim.log
```

```
19:00:29 HEART critical system.main-function-lost: The boiler does not heat when the thermostat calls for heat. Called for heat for over 2 minutes, but the burner has not fired (the boiler reports a lockout). The house will get cold. Check the boiler's display and gas supply, or call the installer. No fix HEART can make: it never resets a boiler.
19:00:49 HEART resolved   system.main-function-lost: the boiler does not heat when the thermostat calls for heat
```

On a real thermostat this message goes to the owner's app and the thermostat's own display. The simulator prints it.

### 4. Ask for the alert: the public view, then the owner's

```sh
curl -s $H/arrhythmias | python3 brief.py
curl -s -H "$A" $H/arrhythmias | python3 brief.py code severity summary explanation cause evidence
```

```
{"id": "16e88177-7d82-4dd3-8e50-f203eb396e7f", "code": "system.main-function-lost", "severity": "critical", "status": "resolved", "detectedAt": "2026-12-14T19:00:29Z", "resolvedAt": "2026-12-14T19:00:49Z"}
{"code": "system.main-function-lost", "severity": "critical", "summary": "The boiler does not heat when the thermostat calls for heat", "explanation": "Called for heat for over 2 minutes, but the burner has not fired (the boiler reports a lockout). The house will get cold. Check the boiler's display and gas supply, or call the installer. No fix HEART can make: it never resets a boiler.", "cause": {"text": "No ignition or a boiler lockout", "confidence": "medium"}, "evidence": [3]}
```

### 5. Check the evidence

The alert points to entry 3 of the HEART's private history, the Rhythm. That entry holds the readings the HEART saw:

```sh
curl -s -H "$A" $H/rhythm | python3 brief.py sequence name summary attributes
```

```
{"sequence": 3, "name": "state.readings", "summary": "The readings behind system.main-function-lost", "attributes": {"roomTemperature": 18.41, "target": 20.0, "callForHeat": true, "boilerFiring": false, "boilerLockout": true, "burnerStarts10min": 1, "sensorQuality": "good", "batteryVoltage": 2.98, "wifiLink": true}}
{"sequence": 2, "name": "window.closed", "summary": "The window was closed"}
{"sequence": 1, "name": "window.opened", "summary": "A window was opened"}
```

```sh
curl -s $H/pulse | python3 brief.py status
```

```
{"status": "healthy"}
```

Times and the alert's ID differ in your run. With `--seed 1` the rest should match; the fault opens about 75 seconds
after the start and resolves about 20 seconds later.

## What to notice

- **One code, any product.** `system.main-function-lost` is a standard fault code. A dashboard that understands it
  on this thermostat understands it on a HEART pump or server, with no product-specific parsing.
- **Plain words a person can act on.** The explanation says what is wrong, what it means (the house will get cold),
  what to do (check the boiler, call the installer), and what the HEART will *not* do (it never resets a boiler).
- **A cause you can check.** The cause comes with a confidence (`medium`) and evidence: the exact readings behind it,
  kept in the Rhythm.
- **No network, no AI.** The simulator ran with `--no-monitor`, and the mock AI never spoke in this run. Noticing and
  explaining a fault does not wait for a cloud or a model.
- **Public stays small.** Without a key you see the code, severity and times, never a temperature.
- **It resolves by itself.** When the boiler fires again, the alert is resolved and the status is back to `healthy`.

Want more faults? `--scenario all` stages seven of them (sun, Wi-Fi loss, battery, a frozen sensor, an impossible
reading, the boiler, short-cycling); see the simulator's [README](../../../thermostatSimulator/README.md).

## Stop and clean up

The simulator stops by itself after 130 seconds. To stop it sooner, and to tidy up:

```sh
kill $SIM 2>/dev/null
rm -f sim.log
```
