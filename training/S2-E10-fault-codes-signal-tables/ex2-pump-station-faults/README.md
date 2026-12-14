# Example 2: the pump station's faults, in standard codes

**What it shows.** The episode's worked example ([S2-E10: Fault Codes and Signal Tables](../)) is a water pump
station: two pumps run by a PLC with its own interlocks, and a HEART on a gateway beside it that reads the PLC's
register map, read only. Here you run the station's simulator,
[`pumpStationSimulator`](../../../pumpStationSimulator/), with two staged faults: the sump level sensor freezes, and
pump 1's motor runs hot. You see:

- every fault is a **standard** code (`sensors.stuck`, `performance.too-hot`): no product codes at all;
- the frozen reading is marked `"quality": "bad"`;
- HEART **warns at 100 °C**, and the PLC **trips the motor at 120 °C** by itself;
- anyone sees only the codes; the explanations need the owner key; and every change request is refused.

It is a simulation: no real station, PLC or utility is involved, and the thresholds are illustrations.

## Prerequisites

- Python 3.8 or newer and `curl`. Nothing to install.
- The repository cloned (see [the training README](../../README.md)).
- Port 43305 free (the simulator's local HEART API). If it is taken, add `--port 43306` and use that port below.

## Steps

From this folder, in one terminal.

**1. Start the station**, with the two faults, at 10 times speed, reporting to no site (`--no-monitor`). It stops
by itself after 4 minutes.

```sh
SIM=../../../pumpStationSimulator/pumpStationSimulator.py
python3 $SIM --no-monitor --scenario stuck,hot --speed 10 --seed 7 --duration 240 > station.log 2>&1 &
```

**2. Wait for the stuck sensor** (about 15 seconds), then read the owner's view of the sump level. The owner key is
printed in the log.

```sh
until grep -q "warning  sensors.stuck" station.log; do sleep 1; done
grep "HEART warning" station.log
KEY=$(grep -o 'private views: [^)]*' station.log | cut -d' ' -f3)
H="Authorization: Bearer $KEY"
API=http://127.0.0.1:43305/heart/v1
curl -s -H "$H" $API/properties | python3 -m json.tool | grep -A6 sump_level
```

```text
21:12:49 HEART warning  sensors.stuck: The sump level transmitter is stuck. The sump level has read 2.998 m for 100 s while water moves. Do not trust it. Dry-run protection is not affected: it comes from the PLC's own hardwired float switch.
                "name": "org.heartaispec.demo.pump-station.sump_level",
                "privacy": "internal",
                "value": 2.998,
                "writable": false,
                "time": "2026-12-14T21:12:49Z",
                "unit": "m",
                "quality": "bad"
```

**3. Wait for the hot motor** (about 90 seconds more), then see the two thresholds: HEART's warning, and the PLC's
own trip in the PLC's event log.

```sh
until grep -q "resolved   performance.too-hot" station.log; do sleep 1; done
grep "HEART [wr]" station.log
curl -s -H "$H" $API/plc-events | python3 -m json.tool | grep -B1 -A2 '"thermal-trip"'
```

```text
21:12:49 HEART warning  sensors.stuck: The sump level transmitter is stuck. …
21:12:58 HEART resolved   sensors.stuck: the sump level transmitter is stuck
21:13:59 HEART warning  performance.too-hot: A pump motor is running hot. Pump 1 winding at 106 Cel; the PLC trips it at 120 Cel. Check the motor's cooling fan and air path.
21:14:15 HEART resolved   performance.too-hot: a pump motor is running hot
            "time": "2026-12-14T21:14:06Z",
            "name": "thermal-trip",
            "pump": 1,
            "temp": 120.7
```

**4. What anyone sees, and what only the owner sees.**

```sh
curl -s $API/arrhythmias | python3 -m json.tool | grep -E '"(code|severity|status|explanation)"'
curl -s -H "$H" $API/arrhythmias | python3 -m json.tool | grep -E '"(code|explanation)"'
```

```text
                "code": "performance.too-hot",
                "severity": "warning",
                "status": "resolved",
                "code": "sensors.stuck",
                "severity": "warning",
                "status": "resolved",
                "code": "performance.too-hot",
                "explanation": "Pump 1 winding at 106 Cel; the PLC trips it at 120 Cel. Check the motor's cooling fan and air path.",
                "code": "sensors.stuck",
                "explanation": "The sump level has read 2.998 m for 100 s while water moves. Do not trust it. …",
```

**5. Try to change something**, even with the owner key:

```sh
curl -s -X PUT -H "$H" $API/properties
```

```text
{
 "type": "https://heartcortex.ai/problems/capability-not-allowed",
 "title": "capability not allowed",
 "status": 403,
 "detail": "This HEART only watches. The PLC runs the pumps and its interlocks; HEART changes nothing.",
 "code": "capability-not-allowed"
}
```

**6. Look the codes up**, with Example 1's reader:

```sh
python3 ../ex1-look-up-a-code/faultcode.py performance.too-hot
```

```text
performance.too-hot   H-05005   (H- a HEART code, 05 = area performance, 005 = place 5 in its area)
  Outside messages, write:  HEART performance.too-hot
  Title:    Too hot   (usual severity: warning)
  Meaning:  The device is overheating and may slow itself down.
  HEART:    It raises a warning before the product's own protection cuts in, with the temperature and the limit. … A HEART never overrides that protection. …
  …
```

> These outputs come from a real run. That run used a test port; with the default you see 43305. With
> `--seed 7` the readings repeat; your times, IDs and owner key differ.

## What to notice

- **Only standard codes.** A control room watching stations from three makers reads `sensors.stuck` and
  `performance.too-hot` the same way, without this station's manual.
- **Two thresholds, on purpose.** HEART warned with the winding at 106 °C (its threshold is 100 °C); the PLC
  tripped pump 1 at 120.7 °C. The person hears first, and the PLC trips whether or not HEART is there.
- **A frozen sensor is not trusted.** `sump_level` keeps its value but gets `"quality": "bad"`, and the explanation
  says the PLC's dry-run protection comes from its own float switch, not from this sensor.
- **Codes are public, words are internal.** Without the key you get the code, severity and status; the explanation
  is the owner's.
- **HEART changes nothing.** There is no write path at all: `403 capability-not-allowed`, even for the owner.

## Stop and clean up

The simulator stops by itself after 4 minutes. To stop it sooner, `kill %1`. Then:

```sh
rm station.log
```

With `--no-monitor` it keeps no state file, so nothing else is left behind.
