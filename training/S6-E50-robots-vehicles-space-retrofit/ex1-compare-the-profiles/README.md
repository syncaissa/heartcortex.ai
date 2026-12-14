# Example 1: compare the product profiles, straight from their files

**What it shows.** In the episode ([S6-E50: Robots, Vehicles, Space and Retrofit](../)), a product profile (Part 8
of the standard) fixes the numbers for one kind of machine: the control lease, how long a command stays valid, the
arm window, the stop category, what happens on link loss and how the AI on board is leased. Every profile is also a
machine-readable file, checked against a schema. [`profiles.py`](profiles.py) reads those files and the schema, and
prints the numbers side by side: the two built profiles, `mobile-robot` and `space`, and the three candidates of
version 1.1. Then it checks the rule *a profile only tightens*: no number may be above the standard's own maximum.

It only reads files. Nothing runs in the background and no port is used.

## Prerequisites

- Python 3.8 or newer, and a shell (Linux, macOS or WSL). Nothing to install.
- The repository cloned (see [the training README](../../README.md)).

## Steps

**1. The two built profiles.** From this folder:

```sh
python3 profiles.py mobile-robot space
```

```text
profile        lease valid  arm   stop  hazardous steps
mobile-robot      1s    2s  30s  cat 1  live
space             1h    1h   5m  cat 2  preapproved
(standard max)     -    1h   5m

profile        Warden brain auto  link loss (autonomy)
mobile-robot     KS-3   60s   5m  hold
space            KS-3    5m  24h  continue-mission
(standard max)               24h

2 profile(s) within the standard's maxima: only tightens
```

**2. All five profiles**, the candidates too:

```sh
python3 profiles.py
```

```text
profile        lease valid  arm   stop  hazardous steps
manipulator       1s    1s  30s  cat 2  live
medical-robot     1s    2s  30s  cat 2  live
medical           1s    2s  30s  cat 2  live
mobile-robot      1s    2s  30s  cat 1  live
space             1h    1h   5m  cat 2  preapproved
(standard max)     -    1h   5m

profile        Warden brain auto  link loss (autonomy)
manipulator      KS-3   60s   5m  hold
medical-robot    KS-3   60s  off  hold
medical          KS-1    5m   1h  hold
mobile-robot     KS-3   60s   5m  hold
space            KS-3    5m  24h  continue-mission
(standard max)               24h

5 profile(s) within the standard's maxima: only tightens
```

**3. How the mobile-robot profile maps onto the warehouse standards.** Still from this folder:

```sh
python3 -c '
import json
for m in json.load(open("../../../specification_heartcortex/Version1/profiles/1.0/mobile-robot.json"))["mappings"]:
    print(m["standard"], "|", m["item"], "->", m["heart"])'
```

```text
VDA 5050 | order (nodes and edges) -> mission (API Standard 13.2 rule 26), approved once; each node or edge a step
VDA 5050 | instant action cancelOrder -> POST /heart/v1/missions/{id}/abort
…
VDA 5050 | instant action initPosition -> POST /heart/v1/localization/reset
…
VDA 5050 | factsheet -> the Card
ISO 3691-4 | personnel detection, speed and zone restrictions, protective stops -> outside HEART
Open-RMF | fleet adapter, traffic negotiation -> a fleet adapter is a HEART client holding fleet control
```

## What to notice

- **The episode's table is a file.** Lease 1 s, valid 2 s, arm window 30 s for a mobile robot; 1 hour, 1 hour and
  5 minutes for space. The numbers come from `specification_heartcortex/Version1/profiles/1.0/`, not from the script.
- **Stop category 1 indoors, 2 in space**: a loaded vehicle makes a controlled stop and then powers off; a spacecraft
  keeps power on for its heaters and attitude control.
- **Space selects pre-approved steps** (`hazardousSteps: preapproved`); every other profile keeps `live`. It is a
  mechanism the API Standard already defines, switched on, not invented.
- **On link loss** the mobile robot's autonomy holds; the space profile's carries on with the approved mission.
- **AI on board**: both built profiles require `KS-3` for a model on board. The warehouse brain lease is 60 s with
  5 minutes of auto mode; a spacecraft may run in auto mode for 24 h, the schema's own maximum.
- **Only tightens**: the schema holds the standard's maxima (`maxValidSec` 3600, `armWindowSec` 300,
  `offlineMaxSec` 86400), so a profile file cannot ask for more. The schema sets no maximum for the control lease,
  so the script shows `-` there.
- **Maps, never replaces**: VDA 5050's order is a HEART mission and its factsheet is the Card, while ISO 3691-4's
  safety functions stay *outside HEART*.
- The three candidates (`manipulator`, `medical`, `medical-robot`) are specified in version 1.1; no simulator
  passes their tests yet.

## Clean up

Nothing to clean up: the script writes no files.
