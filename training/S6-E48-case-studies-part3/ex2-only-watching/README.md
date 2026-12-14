# Example 2: the bottom rung, two HEARTs that only watch

**What it shows.** Episode 48 ([Season 6, Episode 48: Eleven Simulated Devices](https://github.com/syncaissa/heartcortex.ai/tree/main/training/S6-E48-case-studies-part3))
puts four devices on the bottom rung of the ladder: they only watch and explain. It says that **monitoring only is a
full, valid answer, not a lower grade of conformance**. Here you run two of them:

- the **water pump station**, whose HEART has no commands at all: every change is refused, even with the owner key,
  even while the PLC has tripped the station;
- the **pacemaker**, which separates a device's health from a person's: a lead fault gets a public fault code, while
  the patient's rhythm is private data and never a fault code.

The simulators are [`pumpStationSimulator/`](../../../pumpStationSimulator/README.md) and
[`pacemakerSimulator/`](../../../pacemakerSimulator/README.md). The case studies behind them are
[`guides/Water-Pump-Station.md`](../../../guides/Water-Pump-Station.md) and
[`guides/Pacemaker.md`](../../../guides/Pacemaker.md). Both are demonstrations only: not a control system, not a
medical device.

## Prerequisites

- Python 3.8 or newer, `curl`, and a shell (Linux, macOS or WSL). Nothing to install.
- The repository cloned (see [the training README](../../README.md)).
- Ports 43305 (pump station) and 43278 (pacemaker) free: stop your my-heart program and Example 1's thermostat. If a
  port is taken, add `--port` with a free one and use that port below.
- Two terminals, both in this folder.

## Steps

**1. Start the pump station.** In the first terminal. `--scenario trip` stages a valve shut by mistake, so the PLC
trips the station on high pressure:

```sh
python3 ../../../pumpStationSimulator/pumpStationSimulator.py --scenario trip --speed 20 --no-monitor --duration 300
```

```text
  Water Pump Station Simulator (demo, not a control system)
  NOT A CONTROL SYSTEM. Simulated town, river, pumps and PLC. HEART only watches: the PLC runs the station.
  Scenarios: trip · speed 20.0x

22:32:37 HEART API on http://127.0.0.1:43305/heart/v1/pulse  (owner key for private views: N0JCwIp0ivLSGDvTEsR6c9KT)
22:32:37 sump 3.00 m · reservoir 3.40 m · P1 RUN P2 off (duty P1) · flow  300 m3/h · town   88 m3/h · 4.45 bar · motor   68 Cel · vib  2.4 mm/s · mains on · link up · HEART healthy
```

**2. Read its Card.** In the second terminal, with the owner key your simulator printed:

```sh
KEY=N0JCwIp0ivLSGDvTEsR6c9KT
H="Authorization: Bearer $KEY"
API=http://127.0.0.1:43305/heart/v1
CARD=http://127.0.0.1:43305/.well-known/heart-card.json
curl -s $CARD | python3 -c 'import sys,json; d=json.load(sys.stdin)["data"]; print(d["featureSet"], d["modules"], d["autonomy"])'
```

```text
basic ['properties'] {'level': 1}
```

HEART Basic at Autonomy Level A1, and one module, `properties`: it reads values. There is no `control` module and
no capability to invoke.

**3. Try to change something, with the owner key.**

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

**4. Wait for the trip.** About a minute after the start, the first terminal shows:

```text
22:33:31 HEART critical system.main-function-lost: The station cannot pump water. The PLC has tripped the station on high discharge pressure and locked both pumps out. The town is drawing 75 m3/h; the reservoir is at 3.44 m, about 48.8 h of supply above its low level. Send the on-call operator.
22:33:35 HEART resolved   system.main-function-lost: the station cannot pump water
```

(The "maintenance crew" resets the PLC a few seconds later at this speed.) The PLC's own event log is internal,
for the owner:

```sh
curl -s -H "$H" $API/plc-events | python3 -c 'import sys,json; [print(e) for e in json.load(sys.stdin)["items"]]'
```

```text
{'time': '2026-12-14T22:33:30Z', 'name': 'pump.stopped', 'pump': 1}
{'time': '2026-12-14T22:33:30Z', 'name': 'high-pressure-trip', 'bar': 8.57}
{'time': '2026-12-14T22:32:37Z', 'name': 'pump.started', 'pump': 1}
…
```

Now ask the HEART to reset the trip:

```sh
curl -s -X POST -H "$H" -d '{}' $API/capabilities/resetTrip/invoke | grep '"code"'
```

```text
 "code": "capability-not-allowed"
```

Stop the pump station with Ctrl+C in the first terminal.

**5. Start the pacemaker.** In the first terminal. `--scenario lead` stages a likely lead fracture:

```sh
python3 ../../../pacemakerSimulator/pacemakerSimulator.py --scenario lead --speed 20 --no-monitor --duration 300
```

```text
  Pacemaker Simulator (demo, not a medical device)
  NOT A MEDICAL DEVICE. Simulated patient and implant. HEART only watches: it never changes pacing.
  Scenarios: lead · speed 20.0x

22:37:21 HEART API on http://127.0.0.1:43278/heart/v1/pulse  (owner key for private views: OiJiCxXy5h-dqsq16z7j-uSu)
```

**6. No path into the implant.** In the second terminal, with the pacemaker's key:

```sh
KEY=OiJiCxXy5h-dqsq16z7j-uSu
H="Authorization: Bearer $KEY"
API=http://127.0.0.1:43278/heart/v1
curl -s -X PUT -H "$H" $API/properties | grep '"detail"'
```

```text
 "detail": "This HEART only watches. Pacing is programmed by a clinician with a programmer, never through HEART.",
```

**7. A device fault, and a person's data.** About half a minute after the start, the first terminal shows:

```text
22:37:51 HEART error    sensors.out-of-range: Lead impedance is out of range. Lead impedance 2704 ohms, outside 200 to 2000 ohms: possible lead fracture or insulation break.
```

Anyone may read the fault's code. The patient's rhythm episodes are another matter:

```sh
curl -s $API/arrhythmias | grep '"code"'
curl -s $API/rhythm | grep -E '"(code|detail)"'
```

```text
    "code": "sensors.out-of-range",
 "detail": "Rhythm episodes are private: send the owner key",
 "code": "insufficient-clearance"
```

With `-H "$H"`, the owner sees the rhythm episodes (the list may be empty: episodes come and go at random).

> These outputs come from real runs. They used a test port, so the `HEART API on` lines showed that port; on the
> defaults you see 43305 and 43278, as above. Your keys, times and readings differ.

## What to notice

- **No commands is a design, not a gap.** The pump station's Card lists no `control` module, and every change,
  even a reset during a real trip, answers `403 capability-not-allowed` with the owner key. The PLC and its
  interlocks keep control; HEART notices, explains (how many hours of water the town has left) and tells a person.
- **The pacemaker's HEART adds no path into the implant.** Pacing is a clinician's job with a programmer, never
  HEART's.
- **A device's health is not a person's health.** The lead problem is a device fault with a standard code anyone may
  read; the patient's rhythm is private and needs the owner key. It is never turned into a fault code.
- **Both claim the same small label**: HEART Basic, A1, the bottom rung, and a complete, valid answer.

## Stop and clean up

Press Ctrl+C in the first terminal (or let it stop after 300 seconds). With `--no-monitor` neither simulator writes
a state file, so there is nothing to remove.
