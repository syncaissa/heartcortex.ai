# Example 1: visit every state of a small world

**What it shows.** A model checker does not try a few runs: it visits *every* state a model can reach, and if a
property fails anywhere, it hands you the exact steps that lead there, the counterexample. Here you do it yourself,
on the device cap from the SANNATA episodes: a device obeys at most 4 cuts from others in 24 hours, 10 in 30 days
and 40 in 365 days, however many keys sign, and never counts the owner's, the root's or its own cuts.

The repository checks this with TLC on [`DeviceCap.tla`](../../../heart-core-rs/formal/DeviceCap.tla). TLC needs
Java, so this example brings [`devicecap.py`](devicecap.py): a small model checker in plain Python that is a
line-by-line copy of that model (same names: `Clk`, `InWin`, `Pool`, `CapOK`, `SlotOK`, `Cut`, `Tick`, `Restart`,
`SetWall`). It reads the repository's own configuration files, `DeviceCap-*.cfg`, so it checks the same small
world: 3 keys, windows of 1, 2 and 3 ticks with caps of 2, 3 and 4. It is a teaching copy; the repository's
results come from TLC.

From the episode [S4-E35: Proving the Switch, Part 1](../README.md): *a test checks one run; an attacker chooses
the run.*

## Prerequisites

- Python 3.8 or newer. Nothing else: no Java, no network, no AI model.
- The repository cloned; you run everything from this folder.

## Steps

**1. See the configurations.** One design, which must pass, and five mutations, each with one rule switched off,
which must fail:

```sh
python3 devicecap.py --list
```

```text
DeviceCap-CountsOwner
DeviceCap-Design
DeviceCap-PerSigner
DeviceCap-RingInRAM
DeviceCap-UnloggedPerSigner
DeviceCap-WallClock
```

**2. Check the design.** Every order of ticks, restarts, wall-clock changes and cuts from any signer, logged or
not. It takes a few seconds:

```sh
python3 devicecap.py DeviceCap-Design
grep DeviceCap-Design ../../../heart-core-rs/formal/results/check-2026-11-30.txt
```

```text
DeviceCap-Design: 3 keys, windows 1/2/3 ticks, caps 2/3/4
mutation switched on: none (the design)
checking DeviceCapped OneUnloggedPerDevice OwnerNeverCapped OwnCutsNeverCapped Inv
PASS: all properties hold (34776 distinct states)
ok    DeviceCap-Design: all properties hold (34776 distinct states)
```

The second line is TLC's own result, from the repository's run of record: the same 34,776 distinct states.

**3. Switch one rule off.** Count the windows on the wall clock instead of the device's saved monotonic clock:

```sh
python3 devicecap.py DeviceCap-WallClock
```

```text
DeviceCap-WallClock: 3 keys, windows 1/2/3 ticks, caps 2/3/4
mutation switched on: WallClock
checking DeviceCapped OneUnloggedPerDevice OwnerNeverCapped OwnCutsNeverCapped
FAIL: OneUnloggedPerDevice is violated after 3 steps (280 distinct states so far)
counterexample:
  0. start: real time 0, wall clock 0, 0 in the ring, 0 cut(s) from others obeyed
  1. k1 sends an unlogged wide cut: APPLIED  ->  real time 0, wall clock 0, 1 in the ring, 1 cut(s) from others obeyed
  2. host sets the wall clock to 2  ->  real time 0, wall clock 2, 1 in the ring, 1 cut(s) from others obeyed
  3. k1 sends an unlogged wide cut: APPLIED  ->  real time 0, wall clock 2, 2 in the ring, 2 cut(s) from others obeyed
```

A "month" in this small world is 2 ticks, so the host set the clock a month ahead, and a second unlogged cut was
obeyed. Two more mutations, the last lines only:

```sh
python3 devicecap.py DeviceCap-RingInRAM | tail -4
python3 devicecap.py DeviceCap-CountsOwner | tail -4
```

```text
  0. start: real time 0, wall clock 0, 0 in the ring, 0 cut(s) from others obeyed
  1. k1 sends an unlogged wide cut: APPLIED  ->  real time 0, wall clock 0, 1 in the ring, 1 cut(s) from others obeyed
  2. the host restarts the device: the ring is lost  ->  real time 0, wall clock 0, 0 in the ring, 1 cut(s) from others obeyed
  3. k1 sends an unlogged wide cut: APPLIED  ->  real time 0, wall clock 0, 1 in the ring, 2 cut(s) from others obeyed
  0. start: real time 0, wall clock 0, 0 in the ring, 0 cut(s) from others obeyed
  1. k1 sends a logged cut: APPLIED  ->  real time 0, wall clock 0, 1 in the ring, 1 cut(s) from others obeyed
  2. k1 sends a logged cut: APPLIED  ->  real time 0, wall clock 0, 2 in the ring, 2 cut(s) from others obeyed
  3. owner sends a logged cut: refused  ->  real time 0, wall clock 0, 2 in the ring, 2 cut(s) from others obeyed
```

Keep the record only in memory, and a restart forgets a cut. Count the owner's cuts, and the owner gets refused.

**4. Check your homework.** The episode's homework: with the day cap of 2, switch on the mutation that counts per
signer, and write the shortest sequence of cuts that breaks the cap. Write yours down first, then:

```sh
python3 devicecap.py DeviceCap-PerSigner
```

The checker searches breadth first, so the counterexample it prints is a shortest one.

<details><summary>The output (the answer to the homework)</summary>

```text
DeviceCap-PerSigner: 3 keys, windows 1/2/3 ticks, caps 2/3/4
mutation switched on: PerSigner
checking DeviceCapped OneUnloggedPerDevice OwnerNeverCapped OwnCutsNeverCapped
FAIL: DeviceCapped is violated after 3 steps (114 distinct states so far)
counterexample:
  0. start: real time 0, wall clock 0, 0 in the ring, 0 cut(s) from others obeyed
  1. k1 sends a logged cut: APPLIED  ->  real time 0, wall clock 0, 1 in the ring, 1 cut(s) from others obeyed
  2. k1 sends a logged cut: APPLIED  ->  real time 0, wall clock 0, 2 in the ring, 2 cut(s) from others obeyed
  3. k2 sends a logged cut: APPLIED  ->  real time 0, wall clock 0, 3 in the ring, 3 cut(s) from others obeyed
```

One key cuts twice and a second key once, in one tick: three cuts in a day against a cap of two. Counted per
signer, neither key ever reached its own cap.

</details>

**5. Make the world one tick longer.** Copy the design with one more tick of real time:

```sh
sed 's/Tmax = 3/Tmax = 4/' ../../../heart-core-rs/formal/DeviceCap-Design.cfg > My-Longer.cfg
python3 devicecap.py My-Longer.cfg
```

```text
My-Longer: 3 keys, windows 1/2/3 ticks, caps 2/3/4
mutation switched on: none (the design)
checking DeviceCapped OneUnloggedPerDevice OwnerNeverCapped OwnCutsNeverCapped Inv
PASS: all properties hold (357987 distinct states)
```

This one takes about a minute.

## What to notice

- **No human insight was needed.** The checker took every step from every state; it found each attack by itself,
  and printed it as steps you can read.
- **Every mutation fails, and that is the point.** A model that never finds a bug might be right, or too weak to
  find anything. Each failure shows the rule is needed *and* that the model can find the attack it stops.
- **The property is checked against the truth.** `hist` is a ghost variable: every cut from others the device
  obeyed, stamped on real time. In the RingInRAM run the ring went to 0 but the truth still said 1 cut.
- **The world has to be small.** One more tick took the design from 34,776 to 357,987 states. Real windows of
  24 hours, 30 days and 365 days are far out of reach: that is why the repository also proves the same properties
  with TLAPS, for any size (Example 3 counts those proofs).
- **A proof is about a model.** All of this is about `DeviceCap.tla`, written from the standard, not about the
  Rust program on a device.
- The "distinct states so far" of a failing run differs from TLC's, which explores in parallel and stops wherever
  it meets the first bad state. The design's full count is the same.

## Clean up

```sh
rm -f My-Longer.cfg
```
