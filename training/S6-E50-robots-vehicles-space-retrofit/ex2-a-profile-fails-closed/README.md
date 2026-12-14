# Example 2: a setting that breaks a profile stops the start

**What it shows.** In the episode ([S6-E50: Robots, Vehicles, Space and Retrofit](../)), a system that claims a
profile must keep to it: the reference Core refuses to start with a configuration that breaks a profile it claims,
says which rule and which value, and never quietly clamps a setting to fit. The Core needs a build, but the two
simulators that claim the built profiles do the same check at start, with Python alone: the rover
([`roverSimulator/`](../../../roverSimulator/README.md), profile `space`) and the warehouse robot
([`warehouseRobotSimulator/`](../../../warehouseRobotSimulator/README.md), profile `mobile-robot`). You give each a
setting just past its profile's limit, leave out a required module, and finally ask the rover for a brain.

Every command here stops at once, before the simulator listens on any port or writes any file.

## Prerequisites

- Python 3.8 or newer (the rover asks for 3.9 or newer), and a shell (Linux, macOS or WSL). Nothing to install.
- The repository cloned (see [the training README](../../README.md)).

## Steps

From this folder:

```sh
ROVER=../../../roverSimulator/roverSimulator.py
ROBOT=../../../warehouseRobotSimulator/warehouseRobotSimulator.py
```

**1. An arm window one second too long.** The space profile allows at most 300 s; the mobile-robot profile 30 s.

```sh
python3 $ROVER --no-monitor --arm-window 301; echo "exit $?"
python3 $ROBOT --no-monitor --arm-window 31; echo "exit $?"
```

```text
The Card claims the profile space, and this setting breaks it (Part 8, Section 3):
  limits.armWindowSec at most 300: 301
exit 1
The Card claims the profile mobile-robot, and this setting breaks it (Part 8, Section 3):
  limits.armWindowSec at most 30: 31
exit 1
```

**2. A control lease of two hours, and a required module left out.**

```sh
python3 $ROVER --no-monitor --max-lease 7200; echo "exit $?"
python3 $ROVER --no-monitor --without-module redundancy; echo "exit $?"
```

```text
The Card claims the profile space, and this setting breaks it (Part 8, Section 3):
  limits.maxLeaseSec at most 3600: 7200
exit 1
The Card claims the profile space, and this setting breaks it (Part 8, Section 3):
  requiredModules: card.modules lists redundancy: missing
exit 1
```

**3. Ask the rover for a brain.**

```sh
python3 $ROVER --no-monitor --brain; echo "exit $?"
```

```text
--brain: refused. A brain lease answers a nonce at most 600 s old (API Standard 7.4 rule 3.1), and this rover's round trip to Earth is 2400 s, so it could never renew one. How a craft this far away leases a local model is open (Part 8, Section 8). The rover runs brainless: its approved timeline and its own flight software keep it working and safe.
exit 1
```

> Tested with `--port 44500` added, so as not to clash with other programs on the test machine; the simulator
> stops before it opens a port, so the output is the same.

**4. (Optional) The limit itself is fine.** At exactly 300 s the rover starts. Stop it after 3 seconds:

```sh
python3 $ROVER --no-monitor --scenario none --arm-window 300 --duration 3 2>&1 | grep -E 'Profile|stopped'
```

```text
  outside HEART. Profile space: every physical command carries Heart-Valid-Until (at most 3600 s ahead);
… stopped. Control is never saved: after a restart nobody holds it. HEART Hub shows a Flatline if this rover stays silent for three Pulse intervals, as between passes.
```

This one does listen, on the rover's port 43284, for its 3 seconds; if that port is taken, add `--port 43285`.

## What to notice

- **It fails closed.** Each broken setting stops the start, with exit code 1. Nothing is clamped to 300 or 30 so that
  it can run anyway.
- **It names the rule and the value**: `limits.armWindowSec at most 300: 301`. The person who set it knows exactly
  what to change.
- **A missing module counts too.** The space profile requires `redundancy` (a spare radio, for one); a Card that
  does not list it does not meet the profile.
- **The rover has no brain, and says why**: a brain lease must answer a nonce at most 600 s old, and its round trip
  is 2400 s. How a craft that far away should lease a local model is an open item of Part 8, so the standard does
  not pretend: the rover runs brainless, on its approved timeline and its flight software.
- The reference Core does the same with `heartd check` and `heartd run`; its end-to-end profile suite of seven
  tests (`heart-core-rs/conformance/profile.py`) checks it on the real daemon.

## Clean up

Nothing to clean up: steps 1 to 3 write no files and leave nothing running, and step 4 stops itself.
