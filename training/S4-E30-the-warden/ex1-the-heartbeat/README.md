# Example 1: the heartbeat, and every way it fails safe

**What it shows.** The episode's most important idea ([S4-E30: The HEART Warden](../)) isn't cryptography, it's
electricity: **de-energize to trip**. The AI computer's power passes through a switch that stays closed only while
the Warden keeps pulsing it, a toggle every 100 ms. A steady high, a steady low, the wrong frequency or no Warden
power at all opens the switch, and so does the Warden simply deciding to stop. Two missed beats in a row and the AI
has no power.

[`heartbeat.py`](heartbeat.py) is a small model of that circuit, in simulated time, built from HEART Warden 1.0,
Section 4 ([`HEART-Warden-1.0.md`](../../../specification_heartcortex/Version1/HEART-Warden-1.0.md)). It breaks the
Warden six ways at 1.00 s and shows when the AI computer loses power.

> This is a model, not the Warden. The hardware Warden is **specified, not built**; the software Warden lives in the
> reference Core. The model's beat detector counts a 100 ms slot as a good beat only if exactly one toggle falls in
> it. That band is the model's own choice: the standard says the circuit must check the toggling, not how.

**Prerequisites.** Python 3.8 or newer. No network, no ports, no other programs.

## Steps

**1. Open a terminal in this folder** (`training/S4-E30-the-warden/ex1-the-heartbeat`).

**2. Run it:**

```sh
python3 heartbeat.py
```

```
one mark per 50 ms (- high, _ low); fault at 1.00 s
healthy        _--__--__--__--__--__--__--__-  power stays on
freezes high   _--__--__--__--__--_----        off +200 ms
freezes low    _--__--__--__--__--_____        off +200 ms
loses power    _--__--__--__--__--_____        off +200 ms
clock too slow _--__--__--__--__--_____        off +200 ms
runaway loop   _--__--__--__--__--_-_-_        off +200 ms
decides to cut _--__--__--__--__--_____        off +200 ms
```

Each row is the Warden's output from 0 to 1.5 s: `-` high, `_` low, one mark per 50 ms. The row goes blank when the AI computer has
no power. The run is simulated, so your output is the same.

**3. Move the fault.** A fault just after a beat gives the detector its longest wait:

```sh
python3 heartbeat.py --fault-at 1.06
```

```
one mark per 50 ms (- high, _ low); fault at 1.06 s
healthy        _--__--__--__--__--__--__--__-  power stays on
freezes high   _--__--__--__--__--__-----      off +240 ms
…
runaway loop   _--__--__--__--__--__-_-        off +140 ms
decides to cut _--__--__--__--__--__-----      off +240 ms
```

Try any time from 0.6 to 1.4 s. In this model the power is always off within 250 ms of a fault. The
standard's bound is at most three beat periods, 300 ms at the default 100 ms (HC 12.4(2)), and its 300 ms hard-cut
budget is a design target still to be confirmed on hardware.

**4. Find the rules** the model is built from:

```sh
grep -n "HC 12.4(1)(a)\|HC 12.4(1)(c)\|HC 12.4(2)" ../../../specification_heartcortex/Version1/HEART-Warden-1.0.md | cut -c1-90
```

```
200:   - **HC 12.4(1)(a)** *[Advanced]* While power is allowed, the Warden shall toggle it
202:   - **HC 12.4(1)(c)** *[Advanced]* The power switch's circuit shall check the togglin
204:2. **HC 12.4(2)** *[Advanced]* **Two missed beats open the gate.** When two beats in a
```

## What to notice

- **Nothing has to go right for the power to go off.** Every failure in the run (frozen high, frozen low,
  no power, a slow crystal, a runaway loop) looks the same to the switch: no good beat. So a Warden that freezes,
  crashes, loses power or is killed can only cut.
- **A level is never enough.** "Freezes high" holds the line high, and the switch still opens. That is why the
  output must toggle: a stuck pin can't keep the AI powered.
- **Cutting needs no action.** "Decides to cut" is the Warden doing its job: when a lease runs out or a cut arrives,
  it simply stops toggling. It doesn't need to drive anything, so there is nothing to block.
- **Too fast fails too.** The runaway loop toggles ten times too often, and that is outside the band as well.

## Clean up

Nothing to clean up: the script writes no files.
