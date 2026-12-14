# Example 1: look up a fault code yourself

**What it shows.** Episode 10 ([S2-E10: Fault Codes and Signal Tables](../)) says a fault code is a short, readable
name for one problem, `area.problem`, with one fixed meaning on every product. Every standard code also has a fixed
H-number, `H-` + the area's two digits + the code's place in its area. Here you look codes up in the standard's own
list, [`fault-codes.json`](../../../specification_heartcortex/Version1/fault-codes/1.0/fault-codes.json), by name, by
H-number or by area, and see that an event type such as `system.started` is not a fault code.

[`faultcode.py`](faultcode.py) is a small reader for that file (standard library only). It also reads the event
types table in Part 3, Section 5.8, of the
[Information Model](../../../specification_heartcortex/Version1/HEART-Part-3-Information-Model-1.0.md).

## Prerequisites

- Python 3.8 or newer.
- The repository cloned (see [the training README](../../README.md)). Nothing runs in the background, and nothing
  is sent anywhere.

## Steps

From this folder.

**1. A code by its name.**

```sh
python3 faultcode.py sensors.drift
```

```text
sensors.drift   H-08005   (H- a HEART code, 08 = area sensors, 005 = place 5 in its area)
  Outside messages, write:  HEART sensors.drift
  Title:    Sensor drift   (usual severity: warning)
  Meaning:  A sensor has slowly moved away from the true value.
  HEART:    It raises a warning when the slow change is clear, often found by comparing with another sensor or with a model of the system. It is often the cause of another alert, such as short-cycling. It resolves after calibration or replacement.
  Related:  sensors.disagree, performance.overshoot, actuators.short-cycling
```

**2. A code by its H-number**, as it might be read out over the phone:

```sh
python3 faultcode.py H-04002
```

```text
storage.full   H-04002   (H- a HEART code, 04 = area storage, 002 = place 2 in its area)
  Outside messages, write:  HEART storage.full
  Title:    Storage full   (usual severity: error)
  Meaning:  Storage is full. Writing new data fails.
  …
```

The code your own HEART raised in [S1-E05, Example 2](../../S1-E05-standard-in-one-picture/ex2-check-your-main-job/)
is the first one in the list:

```sh
python3 faultcode.py system.main-function-lost
```

```text
system.main-function-lost   H-01001   (H- a HEART code, 01 = area system, 001 = place 1 in its area)
  Outside messages, write:  HEART system.main-function-lost
  Title:    Main function lost   (usual severity: critical)
  Meaning:  The system cannot do its main job. Every HEART notices it.
  HEART:    Every HEART must notice this (Autonomy Level A1). … but a HEART never resets a safety device or works around an interlock. …
  …
```

**3. The areas, and one area in full.**

```sh
python3 faultcode.py --areas
```

```text
01  system         9 codes   The whole system
02  power          6 codes   Supply, battery, charging
03  connectivity   5 codes   Network and links to other systems
04  storage        5 codes   Disk, memory cards, databases
05  performance    6 codes   Speed, load, heat
06  software       6 codes   Crashes, versions, updates, settings
07  ai            17 codes   AI providers, models, budgets
08  sensors       10 codes   Readings and calibration
09  actuators      7 codes   Motors, valves, heaters, compressors
10  data           5 codes   Data quality, sync, backups
11  security       8 codes   Logins, certificates, tampering
84 standard codes in 11 areas
```

```sh
python3 faultcode.py sensors
```

```text
Area 08  sensors: Readings and calibration
  H-08001  sensors.no-reading                 A sensor gives no value.
  H-08002  sensors.out-of-range               A reading is outside what is physically possible.
  H-08003  sensors.stuck                      A reading has not changed when it should have.
  H-08004  sensors.noisy                      Readings jump around far more than normal.
  H-08005  sensors.drift                      A sensor has slowly moved away from the true value.
  …
```

**4. Something that is not a fault code.**

```sh
python3 faultcode.py system.started
python3 faultcode.py acme.disk-full
```

```text
system.started is not a fault code. It is a standard event type (Part 3, Section 5.8):
  something that happened, with no H-number. Never use it as an alert's code or cause.code.
acme.disk-full is not a standard fault code. If none fits, use a profile code, then a product code
  under a domain the maker owns, such as com.example.filter-clogged (Part 3, Section 5.3).
```

## What to notice

- **The H-number is built, not invented.** `H-08005` is area `08` (sensors), place `005` (drift). The same rule
  gives `H-04002` for `storage.full` and `H-01001` for `system.main-function-lost`.
- **The name is the main form.** The list is keyed by name; the H-number is only for places a name won't fit.
  Outside messages you write `HEART sensors.drift`; inside a message, just `sensors.drift`.
- **Each code says what a HEART does, and what it never does**: `system.main-function-lost` never resets a safety
  device or works around an interlock.
- **Events are a separate list.** `system.started` is something that happened, not something wrong, so it has no
  H-number and can never be an alert's code.
- **Use the standard code first.** `acme.disk-full` is not in the list, and `storage.full` already says it.

## Clean up

Nothing to clean up: the script only reads files.
