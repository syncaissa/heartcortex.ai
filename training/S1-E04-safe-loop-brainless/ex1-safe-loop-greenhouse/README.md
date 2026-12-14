# Example 1: the safe loop in a greenhouse

**What it shows.** The episode's greenhouse story, running on your computer. Zone 1's soil is too wet. The HEART
notices (step 1, Detect), finds no adopted Playbook (step 2, Reflex first), sends the brain a summary (step 3,
Summarize) and gets back a Proposal (step 4, Propose): water 30 → 27 → 24 minutes a day. The Core checks it and asks
you (step 5, Check). You approve it, the HEART tries it in two steps (step 6, Try), watches the soil and keeps it
(step 7, Verify), and offers a learned Playbook that never runs until a person adopts it (step 8, Remember).

The brain here is a **mock**: fixed rules, not a model. The simulator is
[`greenhouseSimulator/greenhouseSimulator.py`](../../../greenhouseSimulator/) (see its
[README](../../../greenhouseSimulator/README.md), sections 1, 3 and 5).

## Prerequisites

- Python 3.8 or newer, and `curl`. Nothing to install.
- A copy of the repository, and a terminal in this folder (`training/S1-E04-safe-loop-brainless/ex1-safe-loop-greenhouse`).

Two small helpers live here:

- `start.sh` starts the simulator in the background, in a scratch folder `$WORK`, with `--no-monitor --seed 4
  --speed 10 --duration 300` (nothing is sent to heartcortex.ai; the same weather each run; ten simulated seconds per
  real second; it stops by itself after five minutes). Extra options go to the simulator, for example `--port 43300`.
- `peek.py` reads the owner key from the log and prints the telling fields of the private Tending views.

## Steps

**1. Pick a scratch folder and start the greenhouse.** The simulator reads the owner's "app" and the greenhouse's
button as files in the folder it runs in, so it runs in `$WORK`, not here.

```sh
export WORK=/tmp/hc-greenhouse
sh start.sh
```

```
19:04:58 HEART API on http://127.0.0.1:43278/heart/v1/pulse  (owner key for private views: kgn7…)
19:04:58 Brain key for POST /heart/v1/tending/proposals (scope heart.propose only): ZYxl…
19:04:58 06:10 · 15.9 °C · soil z1 49.1%/30m z2 52.1%/30m z3 40.2%/30m · tank  90% · pump  32 °C · link up · mode suggest · HEART healthy
19:04:59 HEART warning  performance.overshoot: Zone 1 soil is wetter than its band. Zone 1 soil moisture averages 48.6 %, above the 35 to 45 % band: roots can rot.
19:04:59 HEART warning  performance.overshoot: Zone 2 soil is wetter than its band. Zone 2 soil moisture averages 52.5 %, above the 35 to 45 % band: roots can rot.
19:04:59 HEART consults the MOCK brain about zone 1: zone 1 soil is wetter than its band
19:04:59 HEART asks a person: Zone 1 watering, 30 → 27 → 24 min/day, in 2 steps; undo to 30. Approval code 40FAFB. To approve in the owner's app (simulator: echo 40fafb8f…ecad931 > app.approve)
```

Steps 1 to 5 have already happened, in one second. Your times, keys and approval code will differ; the readings are
the same with `--seed 4`. (We ran it with `--port 43414`; with the default port the first line says 43278, as here.)

**2. See what the HEART sent the brain (step 3, Summarize).**

```sh
python3 peek.py consultations
```

```
problem:   performance.overshoot - Zone 1 soil is wetter than its band
feature:   soil_moisture_zone1 (600 s): value 48.8, min 47.9, max 49.5, mean 48.6, trend 2.368
feature:   air_temperature (600 s): mean 15.88, max 16.0
feature:   humidity (600 s): mean 80.3
feature:   tank_level (600 s): value 90.0
candidate: set_watering_zone1 current 30 range 10-60 envelope 15-45 step<=3 physical
door sensor sent: no
```

**3. See what the brain answered (step 4, Propose).**

```sh
python3 peek.py proposals
```

```
target:    set_watering_zone1 steps 27 -> 24
expect:    soil_moisture_zone1 mean <= 45.0 within 360 s
expect:    soil_moisture_zone1 mean >= 35.0 within 360 s
undoIf:    soil_moisture_zone1 < 30
fields:    id, consultationId, problemCode, target, arguments, steps, expect, undoIf, basis, confidence, brain, createdAt
```

**4. See the Trial waiting for you (step 5, Check), and try the door yourself.**

```sh
python3 peek.py trials
curl -s -X PUT http://127.0.0.1:43278/heart/v1/properties; echo
```

```
set_watering_zone1: awaiting-approval | restore 30 (read by the Core) | plan 27 -> 24 | applied none
   history: awaiting-approval
{
 "type": "https://heartcortex.ai/problems/capability-not-allowed",
 "title": "capability not allowed",
 "status": 403,
 "detail": "The schedule is set on the controller's own panel. Through HEART it changes only as a Trial that a person approves at the greenhouse.",
 "code": "capability-not-allowed"
}
```

**5. Approve it, as the owner's app would.** In a real greenhouse the app shows the plan and its undo, and you
confirm with a passkey over the Action's digest. Here you write that digest into the file `app.approve`. The first
64-hex-digit code in the log is zone 1's.

```sh
grep -o '[0-9a-f]\{64\}' "$WORK/greenhouse.log" | head -1 > "$WORK/app.approve"
```

**6. Wait for the Trial to end (steps 6 to 8), about 50 seconds.**

```sh
until grep -q Playbook "$WORK/greenhouse.log"; do sleep 2; done
grep -E "HEART: approved|HEART Trial|Playbook" "$WORK/greenhouse.log"
```

```
19:05:02 HEART: approved by a person (webauthn). Trial started on set_watering_zone1
19:05:02 HEART Trial step 1/2 set_watering_zone1: 30 → 27 min/day
19:05:14 HEART Trial step 2/2 set_watering_zone1: 27 → 24 min/day
19:05:50 HEART Trial kept    set_watering_zone1: Every expect held and the undo watch passed
19:05:50 HEART proposes a learned Playbook learned-set_watering_zone1-e463867d. It stays proposed: it never runs until a person adopts it.
```

**7. Look at the Trial and the Playbook.**

```sh
python3 peek.py trials
python3 peek.py rules
```

```
set_watering_zone2: awaiting-approval | restore 30 (read by the Core) | plan 27 -> 24 | applied none
   history: awaiting-approval
set_watering_zone1: kept | restore 30 (read by the Core) | plan 27 -> 24 | applied 27 -> 24
   history: awaiting-approval > running > kept | Every expect held and the undo watch passed
learned-set_watering_zone1-e463867d: status proposed | enabled false
    When soil_moisture_zone1 mean > 45, set set_watering_zone1 to 24 min/day (learned from a kept Trial)
```

The zone 2 line is the next consultation: once zone 1's Trial ended, the HEART asked about zone 2, one problem at a
time. You can approve it the same way (`grep "Zone 2 watering" "$WORK/greenhouse.log" | grep -o '[0-9a-f]\{64\}' >
"$WORK/app.approve"`), or leave it: it expires.

## What to notice

- **The summary, not the data.** The brain got statistics over 10 minutes, one candidate with its range and the
  owner's envelope, and nothing about the door sensor (it would reveal when people are in the greenhouse).
- **No value to restore in the Proposal.** Look at `fields:` in step 3: the brain says what to set, what to expect
  and when to undo, but never what to put back. The Trial's `restore 30` was read by the Core from the controller.
- **One door.** A direct `PUT` on the properties is refused `403`: the schedule changes only as a Trial a person
  approved, and each step still goes through the controller's own check.
- **Nothing ran before you approved.** The Trial sat at `awaiting-approval` until the digest arrived.
- **Kept, then remembered, but not adopted.** The learned Playbook is `proposed` and `enabled false`: it never runs
  until a person adopts it.

## Stop and clean up

The simulator stops by itself after five minutes. To stop it now and remove the scratch folder:

```sh
kill $(cat "$WORK/sim.pid"); rm -r "$WORK"
```
