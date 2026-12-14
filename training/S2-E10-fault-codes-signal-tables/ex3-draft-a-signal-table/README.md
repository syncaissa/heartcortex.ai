# Example 3: draft a signal table, decide it, seal it

**What it shows.** The episode ([S2-E10: Fault Codes and Signal Tables](../)) says nobody writes a signal table by
hand: a generator drafts it from the register map the product already has, and it is careful by default. Nothing
is writable, even if the register map says it can be; names that suggest a trip are marked safety. Then a person
decides each draft, and only then is the table sealed. Here you do exactly that, with the standard's generator
[`heart_signals.py`](../../../heart-templates/tools/heart_signals.py), on a small register map in the style of the
episode's pump station: [`registers.csv`](registers.csv).

| Signal | Table, register | Notes |
|---|---|---|
| `sump_level` | input 0 | metres, scale 0.001 |
| `p1_winding_temp` | input 6 | °C, scale 0.1 |
| `low_level_float` | discrete 2 | the PLC's own dry-run input |
| `high_pressure_trip` | discrete 5 | |
| `reservoir_start_level` | holding 20 | a PLC setpoint, marked `rw` in the map |

The map is an illustration for this exercise, not a real station's. [`decide.py`](decide.py) records a person's
decision on a drafted signal (standard library only); you can make the same changes in a text editor instead.

## Prerequisites

- Python 3.8 or newer.
- The repository cloned (see [the training README](../../README.md)). Nothing runs in the background, nothing
  connects to a PLC, and nothing is sent anywhere.

## Steps

From this folder.

**1. Draft the table** from the register map:

```sh
T=../../../heart-templates/tools/heart_signals.py
python3 $T draft --system org.example.pump-station --modbus registers.csv > signals.json
```

```text
drafted 5 signals: every one needs a person's check before use
```

Look at the setpoint the map said could be written:

```sh
grep -A11 '"description": "A PLC setpoint"' signals.json
```

```text
      "description": "A PLC setpoint",
      "unit": "m",
      "range": {
        "min": 0.0,
        "max": 5.0
      },
      "notes": [
        "the source says this can be written: set writable only if HEART should ever change it"
      ],
      "draft": true,
      "writable": false,
      "privacy": "internal"
```

**2. Ask what is left to decide**, and try to seal too early:

```sh
python3 $T check signals.json
python3 $T seal signals.json --by "A. Engineer"
```

```text
TODO   org.example.pump-station.sump_level: still a draft
TODO   org.example.pump-station.p1_winding_temp: still a draft
TODO   org.example.pump-station.low_level_float: still a draft: no range given: add one, so a broken sensor can be noticed
TODO   org.example.pump-station.high_pressure_trip: still a draft: looks like a safety signal: read-only, always. Confirm it is wired to the safety circuit, not controlled by HEART; no range given: add one, so a broken sensor can be noticed
TODO   org.example.pump-station.reservoir_start_level: still a draft: the source says this can be written: set writable only if HEART should ever change it
5 signals, 0 writable, 5 drafts, 0 errors, not yet reviewed
Cannot seal: fix the errors and decide every draft first (heart_signals.py check).
```

**3. Decide, as the person responsible.** The sump level gets the episode's "stuck after 90 s" alert. The float
switch is the PLC's dry-run input, so it is a safety signal, although its name gave the generator no hint. The
setpoint stays read-only: HEART never needs to change it.

```sh
python3 decide.py signals.json sump_level --stuck 90
python3 decide.py signals.json p1_winding_temp high_pressure_trip reservoir_start_level
python3 decide.py signals.json low_level_float --safety
```

```text
decided  org.example.pump-station.sump_level  (internal, stuck after 90 s)
decided  org.example.pump-station.p1_winding_temp  (internal)
decided  org.example.pump-station.high_pressure_trip  (internal, safety)
decided  org.example.pump-station.reservoir_start_level  (internal)
decided  org.example.pump-station.low_level_float  (internal, safety)
```

**4. Check, seal and export** the table as property definitions for the Rust Core `heartd`:

```sh
python3 $T check signals.json
python3 $T seal signals.json --by "A. Engineer"
python3 $T export signals.json --out custom/
grep -h '"writable"' custom/*.json
```

```text
5 signals, 0 writable, 0 drafts, 0 errors, not yet reviewed
sealed: 5 signals reviewed by A. Engineer
exported 5 Modbus signals to custom/
  "writable": false,
  "writable": false,
  "writable": false,
  "writable": false,
  "writable": false,
```

> These outputs come from a real run. If Python's `jsonschema` package is installed, `check` also validates the
> table against the official schema; this table passes, so the output is the same either way.

## What to notice

- **Careful by default.** The map said `reservoir_start_level` could be written; the draft still says
  `"writable": false`, and asks a person. Every signal starts `internal`, and the trip was marked `safety` from its
  name alone.
- **The generator guesses; a person decides.** It could not know the float switch is the PLC's dry-run input. You
  marked it safety, so HEART watches it and can never write it.
- **No seal without a decision.** `seal` refused while anything was still a draft, and `export` needs a sealed
  table. The seal records who reviewed it and when (`"reviewed"` in `signals.json`).
- **Declared, or invisible.** The five exported definitions are everything this HEART may read. A register that is
  not in the table is never read, served or sent.

## Clean up

```sh
rm -r signals.json custom/
```
