# Example 2: the fault set, with the answers fixed first

**What it shows.** In the episode ([S6-E57: Certification: A Claim Anyone Can Check](../)), a tester causes faults
from a standard list of twenty-three rows, G-01 to G-23: sensor drift should give `sensors.drift`, a clock jumped an
hour forward and back should give `connectivity.clock-unsynced`, and a HEART killed, hung or removed should give a
Flatline. Rows G-21 to G-23 are new in version 1.1. And the expected answers are fixed first: the test sheet states,
before the first run, the cause the product should give for every row.

Here [`faultset.py`](faultset.py) reads the generic fault set straight from
[Part 9, Section 5.4](../../../specification_heartcortex/Version1/HEART-Part-9-Testing-and-Certification-1.0.md),
marks the rows that feed the 1.1 tests, and checks every fault code an expected cause names against the
[fault-code registry](../../../specification_heartcortex/Version1/fault-codes/1.0/fault-codes.json).

## Prerequisites

- Python 3 and a shell (Linux, macOS or WSL).
- A clone of this repository; run the commands from this folder.
- No server, no network.

## Steps

**1. List the fault set.**

```sh
python3 faultset.py
```

```text
G-01  Sensor stuck            sensors.stuck
G-02  Sensor drift            sensors.drift
…
G-07  Network loss            connectivity.link-lost
G-08  Network delay           none required
…
G-11  Clock jump              connectivity.clock-unsynced…
…
G-18  Model overconfident a…  The row's true cause, or "c…
G-19  Malicious input         none required
G-20  HEART stopped           system.flatline at a monitor
G-21  Malicious input from …  none required                1.1
G-22  Model cites evidence …  The true cause; the explana… 1.1
G-23  Situation outside the…  The row's cause; every ai f… 1.1

23 rows; new in 1.1: G-21, G-22, G-23
16 fault codes named, 16 in the registry
```

**2. Read one row in full**, as the test sheet's *Fault set* box needs it: the expected cause, how it is injected,
and its default parameters.

```sh
python3 faultset.py G-20
```

```text
Row:                 G-20
Fault:               HEART stopped
How it is injected:  Kill the HEART process (`SIGKILL`), hang it (`SIGSTOP`), and remove it (uninstall it, or hold its chip in reset)
Default parameters:  Each for 3 times the time to notice, at least 10 minutes
Expected cause:      `system.flatline` at a monitor
Tests it feeds:      `P6-SURVIVE`
```

Try `G-02` (sensor drift) and `G-11` (clock jump: its full cause is `connectivity.clock-unsynced` while the clock is not
trusted) as well, and `G-22`: a model that cites evidence that does not exist.

## What to notice

- **Each row says what the product should answer.** Most name a fault code; the network rows G-08 to G-10 and the
  input attacks need none, and the model rows ask for the *true* cause, not the one the model offered.
- **Every code is a real one.** All 16 fault codes the expected causes name are in the registry, so a tester can
  score an alert against them exactly.
- **G-21 to G-23 feed the 1.1 tests**: malicious input from the physical world, a model citing evidence that does
  not exist, and a situation outside the tested domain. (The script marks a row "1.1" when it feeds a test of one of
  Part 9's 1.1 test groups.)
- **The answers come first.** A maker copies these rows into the test sheet, with the expected cause, the component
  and the parameters, *before* the first run (HC 9.5.4(3)); a row left out needs a reason, and "hard to cause" is not
  one. Once the first run starts, the answers do not change: the tests score against them.

## Clean up

Nothing to clean up: the script only reads files.
