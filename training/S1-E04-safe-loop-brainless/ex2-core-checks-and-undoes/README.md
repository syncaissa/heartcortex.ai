# Example 2: models propose, the Core checks, and undoes

**What it shows.** Two of the six design rules, and step 7 of the safe loop. You play the brain: with the greenhouse's
**brain key** (scope `heart.propose` only) you send it Proposals, and the Core checks each one in a fixed order and
refuses the first rule it breaks. Then you approve a Trial and press **Stop** after its first step: the Core puts back
the value it read itself, cancels what was waiting, refuses new Proposals, and the greenhouse goes on watering on its
schedule, with its alerts still open and no brain asked.

That last part is what the episode calls the moment the brain goes away. Full **Brainless** (a brain lease that runs
out, or a signed cut) needs the simulator's `--command-center` mode and a Command Center:
[Episode 2's examples](../../S1-E02-stopping-an-ai-today/) run a small one and cut the brain. Stop does the same three things the episode lists for that moment: no more consulting, what waits is cancelled, and a
running Trial the brain planned is undone.

The simulator is [`greenhouseSimulator/greenhouseSimulator.py`](../../../greenhouseSimulator/) (see its
[README](../../../greenhouseSimulator/README.md), section 5, for every refusal it knows).

## Prerequisites

- Python 3.8 or newer, and `curl`. Nothing to install.
- A copy of the repository, and a terminal in this folder (`training/S1-E04-safe-loop-brainless/ex2-core-checks-and-undoes`).
- Example 1 helps, but is not needed.

The helpers here:

- `start.sh` starts the simulator in the background in `$WORK` (`--no-monitor --seed 4 --speed 10 --duration 300`;
  extra options, such as `--port 43300`, go to the simulator).
- `propose.py TARGET [MINUTES ...] [--no-undo]` plays the brain: it reads the brain key from the log, sends one
  Proposal and prints the answer.
- `peek.py trials` prints each Trial in one or two lines (the same helper as in Example 1).

## Steps

**1. Start the greenhouse.** As in Example 1, the mock brain at once proposes a change to zone 1, and it waits for you.

```sh
export WORK=/tmp/hc-greenhouse
sh start.sh
```

```
19:06:01 HEART API on http://127.0.0.1:43278/heart/v1/pulse  (owner key for private views: ZN_h…)
19:06:01 Brain key for POST /heart/v1/tending/proposals (scope heart.propose only): bIG2…
…
19:06:02 HEART consults the MOCK brain about zone 1: zone 1 soil is wetter than its band
19:06:02 HEART asks a person: Zone 1 watering, 30 → 27 → 24 min/day, in 2 steps; undo to 30. Approval code 3D4BB9. To approve in the owner's app (simulator: echo 3d4bb963…485c07ac > app.approve)
```

(We ran it with `--port 43414`; with the default port the first line says 43278, as here. Times, keys and codes
differ on every run.)

**2. Play a careless brain.** Each Proposal breaks one rule.

```sh
python3 propose.py open_roof
python3 propose.py flush_lines
python3 propose.py set_watering_zone3 27 --no-undo
python3 propose.py set_watering_zone3 45
python3 propose.py set_watering_zone1 27
```

```
proposal: open_roof 27 min/day
404 not-found - No capability open_roof in the System Map
proposal: flush_lines 27 min/day
403 caller-not-allowed - flush_lines is not open to a brain
proposal: set_watering_zone3 27 min/day  (no undoIf)
400 invalid-request - Missing undoIf: a change that cannot be checked cannot be trusted
proposal: set_watering_zone3 45 min/day
422 out-of-range - Every step must stay within 15 to 45 minutes per day and change by at most 3
proposal: set_watering_zone1 27 min/day
409 conflict - A Trial is already live on set_watering_zone1: refused, not queued
```

**3. Play a careful brain.** A small step on zone 3, with an expect and an undo, passes every check, and still waits
for a person.

```sh
python3 propose.py set_watering_zone3 27
```

```
proposal: set_watering_zone3 27 min/day
202 passed the checks; the Action is awaiting-approval (physical: true)
```

**4. Approve the mock brain's zone 1 change, and wait for its first step.**

```sh
grep "Zone 1 watering" "$WORK/greenhouse.log" | grep -o '[0-9a-f]\{64\}' > "$WORK/app.approve"
until grep -q "step 1/2" "$WORK/greenhouse.log"; do sleep 1; done
grep -E "HEART: approved|HEART Trial" "$WORK/greenhouse.log"
```

```
19:06:05 HEART: approved by a person (webauthn). Trial started on set_watering_zone1
19:06:05 HEART Trial step 1/2 set_watering_zone1: 30 → 27 min/day
```

**5. Press Stop** (hold the button at the greenhouse) while the Trial runs.

```sh
touch "$WORK/button.hold"; sleep 2
grep -E "STOP|stopped" "$WORK/greenhouse.log"
```

```
19:06:06 HEART STOP (the button at the greenhouse): automatic action stopped
19:06:06 HEART Trial stopped set_watering_zone1: Stop was pressed. Restored 30 min/day
19:06:06 HEART Trial stopped set_watering_zone3: Stop was pressed before anything was applied
```

**6. Try to propose again, and look at the Trials.**

```sh
python3 propose.py set_watering_zone3 27
python3 peek.py trials
```

```
proposal: set_watering_zone3 27 min/day
409 autonomy-stopped - Automatic action is stopped. Only a person at the greenhouse can resume it.
set_watering_zone3: stopped | restore 30 (read by the Core) | plan 27 | applied none
   history: awaiting-approval > stopped | Stop was pressed before anything was applied
set_watering_zone1: stopped | restore 30 (read by the Core) | plan 27 -> 24 | applied 27
   history: awaiting-approval > running > undoing > stopped | Stop was pressed. Restored 30 min/day
```

**7. Watch the greenhouse carry on.** A status line comes every 15 seconds.

```sh
until [ "$(grep -c 'mode observe' "$WORK/greenhouse.log")" -ge 2 ]; do sleep 2; done
grep "mode observe" "$WORK/greenhouse.log"
```

```
19:06:16 08:39 · 20.1 °C · soil z1 47.5%/30m z2 52.6%/30m z3 39.6%/30m · tank  90% · pump  31 °C · link up · mode observe · HEART degraded
19:06:31 11:10 · 25.0 °C · soil z1 48.0%/30m z2 51.4%/30m z3 36.4%/30m · tank  90% · pump  34 °C · link up · mode observe · HEART degraded
```

## What to notice

- **The checks come in a fixed order** (Core Standard 7.3): the shape (`400`), then the target exists (`404`), it is
  open to a brain (`403`: flushing the lines is for a person at the panel), the values stay in the owner's envelope
  (`422`: 30 → 45 is too big a step), and one Trial at a time per zone (`409`). The first broken rule wins.
- **Passing the checks is not permission.** The good Proposal answered `202` with an Action `awaiting-approval`:
  watering is physical and an AI started it, so a person decides.
- **The undo uses the Core's value.** Stop put back 30 minutes a day, the value the Core read from the controller
  before the first step (`restore 30`). The brain never supplied it.
- **Stop cancels what waits and undoes what runs**, and new Proposals are refused `409 autonomy-stopped` until a
  person at the greenhouse resumes.
- **The device keeps its heart.** After Stop the controller still waters all three zones on their schedule (`/30m`),
  the HEART still reports (`mode observe`, `HEART degraded`, because zones 1 and 2 are still too wet) and no brain is
  consulted about zone 2.

## Stop and clean up

The simulator stops by itself after five minutes. To stop it now and remove the scratch folder:

```sh
kill $(cat "$WORK/sim.pid"); rm -r "$WORK"
```
