# Example 2: doubt settles slowly

**What it shows.** In the episode ([S6-E54: What 1.1 Adds, Part 2](../)), *layer one* looks for doubt. Every input
is `ok`, `doubtful` or `failed`. A cross-check that fails makes **both** inputs doubtful, because the system can't tell
which one lies, and an input returns to `ok` only after every check has passed without a break for its `settleSec`,
10 seconds by default, so a spoofer can't flicker it back to `ok` at the right moment. While an input behind a
physical capability is in doubt, the system should lower its current level to at most 3.

[`doubt.py`](doubt.py) plays the book's delivery robot example for 30 simulated seconds, one reading a second. The
robot drives at 1 m/s. Its declarations come from Example 1's
[`inputs.json`](../ex1-is-the-basis-confirmed/inputs.json): `gnss` cross-checked against wheel `odometry` with a 15 m
tolerance. From second 5 a transmitter shifts the satellite position by 200 m. The adopted Playbook "continue route",
whose physical capability rests on `gnss` and `odometry`, fires at 8 s, 16 s and 25 s. The alarm's H-number and title
are read from the repository's fault-code table.

It only reads files, and the clock is simulated: it prints at once. The rules come from
[`HEART-AI-Inputs-1.1.md`](../../../specification_heartcortex/Version1/HEART-AI-Inputs-1.1.md), Sections 4.1 to 4.3
and 7.1. The reference HEART Core doesn't implement them yet, so this is a teaching script, not the Core. It assumes
the owner's ceiling and the promised level are both A4.

## Prerequisites

- Python 3.8 or newer, and a shell (Linux, macOS or WSL). Nothing to install.
- The repository cloned (see [the training README](../../README.md)).

## Steps

Run everything from this folder.

**1. The spoofer transmits from 5 s to 11 s.**

```sh
python3 doubt.py
```

```text
cross-check: gnss with odometry, tolerance 15 m; settleSec 10 s; spoofer on at 5-11 s
t= 5 s  gnss and odometry differ by 200 m (tolerance 15 m)
        gnss: ok -> doubtful   state.input.changed, check cross-check
        odometry: ok -> doubtful   state.input.changed, check cross-check
        alarm HEART sensors.disagree (H-08006, "Sensors disagree") on gnss, odometry
        autonomy.current 4 -> 3, limitedBy: degraded (max stays 4)
t= 8 s  Playbook "continue route" fires: gnss doubtful, odometry doubtful
          -> basis NOT confirmed: it asks a person (tending.input.unconfirmed)
t=12 s  gnss: readings agree again; still doubtful, needs 10 s without a break
        odometry: readings agree again; still doubtful, needs 10 s without a break
t=16 s  Playbook "continue route" fires: gnss doubtful, odometry doubtful
          -> basis NOT confirmed: it asks a person (tending.input.unconfirmed)
t=22 s  gnss: doubtful -> ok after 10 s of passing checks
        odometry: doubtful -> ok after 10 s of passing checks
        autonomy.current 3 -> 4, no limitedBy
t=25 s  Playbook "continue route" fires: gnss ok, odometry ok
          -> basis confirmed: it runs as adopted
```

**2. A spoofer that flickers**: it pauses from 12 s to 14 s, then transmits again from 15 s to 17 s.

```sh
python3 doubt.py --flicker
```

```text
…
t=12 s  gnss: readings agree again; still doubtful, needs 10 s without a break
        odometry: readings agree again; still doubtful, needs 10 s without a break
t=15 s  they differ by 200 m again: the 10 s settle clock starts over
t=16 s  Playbook "continue route" fires: gnss doubtful, odometry doubtful
          -> basis NOT confirmed: it asks a person (tending.input.unconfirmed)
t=18 s  gnss: readings agree again; still doubtful, needs 10 s without a break
        odometry: readings agree again; still doubtful, needs 10 s without a break
t=25 s  Playbook "continue route" fires: gnss doubtful, odometry doubtful
          -> basis NOT confirmed: it asks a person (tending.input.unconfirmed)
t=28 s  gnss: doubtful -> ok after 10 s of passing checks
        odometry: doubtful -> ok after 10 s of passing checks
        autonomy.current 3 -> 4, no limitedBy
```

## What to notice

- **Both inputs become doubtful**, the honest wheel odometry too: a failed cross-check can't say which side lies
  (HC 17.4.1(2)(b)). The alarm is `sensors.disagree`, the code Section 7.1 gives for a failed cross-check, raised
  with each input as its component.
- **The level drops to 3, not 4**, with `limitedBy: degraded`, and the ceiling `max` is not touched (HC 17.4.2(3)).
  At A3 every AI, peer or rule action asks a person; at A4 adopted Playbooks would still run on the suspect evidence.
- **The Playbook asks instead of running** because its basis is no longer confirmed (Example 1's rule): no input of
  the basis is `ok`.
- **Doubt settles slowly.** At 12 s the readings agree again, yet at 16 s the Playbook still asks a person. Only at
  22 s, ten seconds without a break, do the inputs return to `ok` (HC 17.4.1(6)).
- **Flickering doesn't help the spoofer.** In step 2 the short pause from 12 s to 14 s never reaches `ok`; the
  second burst starts the ten seconds over, and `ok` comes only at 28 s.
- Nothing here blocks a safer state: Stop, hold and deny always work, whatever the inputs say (HC 17.4.5(1)).

## Clean up

Nothing to clean up: the script writes no files.
