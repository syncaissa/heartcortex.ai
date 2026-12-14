# Example 3: the Mars rover's day: a late drive, a mission alone, a lease that runs out

**What it shows.** The episode ([S6-E49: Machines That Move](../)) says that a changing request may carry
`Heart-Valid-Until`, and if it arrives later it is refused, `409 expired`, and nothing happens. It says that planned
work is a mission, approved once, and that a remote holder's lease runs out into the Card's link-loss policy. On a
warehouse robot those times are seconds (Examples 1 and 2). On Mars they are minutes and hours, across a 20-minute
light delay and passes when no station sees the rover.

Here you run the staged day of the repository's rover simulator
([`roverSimulator/`](../../../roverSimulator/README.md)), sped up so that one rover minute is one real second. You
watch three things from the episode: a drive set valid for only 15 minutes meets the 20-minute delay and is refused;
the approved timeline goes on alone when contact is lost; and the team's remote lease runs out after the pass, so the
rover holds.

## Prerequisites

- Python 3.9 or newer and a shell (Linux, macOS or WSL). Nothing to install.
- The repository cloned (see [the training README](../../README.md)).
- Port 43284 free. If it is taken, add `--port 43285` (or any free port) to the simulator.
- Five minutes: the run stops by itself after 300 real seconds (five rover hours).

The simulator runs with `--no-monitor`: it reports to no site, and nothing leaves your computer. There is no rover.

## Steps

**1. Start the rover's day** in a scratch folder. From this folder:

```sh
SIM="$PWD/../../../roverSimulator/roverSimulator.py"
mkdir -p ~/rover-try && cd ~/rover-try
python3 "$SIM" --no-monitor --duration 300 > sim.log 2>&1 &
sleep 2; grep "Light delay" sim.log
```

```text
  Light delay 20 min · contact in passes T+00:00-T+02:10, T+03:20-T+04:30, T+05:00-T+05:45
```

(If `grep` prints nothing, the rover had not started yet: run the `grep` again.)

**2. A drive that arrives too late.** Wait about 30 seconds (30 rover minutes), then:

```sh
grep "rock-1 (valid 15 min)" sim.log
```

```text
22:35:20 ground: T+00:03 flight-director sends rover.drive to rock-1 (valid 15 min); it reaches the rover in 20 min
22:35:40 rover: T+00:23 rover.drive to rock-1 (valid 15 min) from flight-director arrives -> 409 expired
22:36:00 ground: T+00:43 flight-director hears back, 20 min later: rover.drive to rock-1 (valid 15 min) -> 409 expired
```

The planner forgot the light delay. The drive reached the rover 20 minutes after it was sent, 5 minutes past its
time: refused, and the rover did not move. The team on Earth heard of it 20 minutes after that.

**3. The rest of the day.** Wait for the run to end (`wait` returns when it does, about five minutes after step 1),
then:

```sh
wait
grep -E "continue-mission|HEART FIRED|ended FAILED|T\+04:33" sim.log | cut -c1-120
```

```text
22:37:04 HEART control    the mission 'Sol 1013: sample rock-1' takes control (autonomy, a lease to its endsBy, 9175 s, 
22:37:27 HEART mission    no contact: 'Sol 1013: sample rock-1' goes on, as approved (autonomy onLinkLoss continue-missi
22:37:58 HEART FIRED      T+02:41 pre-approved step radio-b: POST /heart/v1/redundancy/radio-b/switch-to {"reason": "Rad
22:38:15 HEART mission    'Sol 1013: sample rock-1' ended FAILED: Step drive-back failed (guard-failed: the rover stoppe
22:39:50 HEART control    T+04:33 The remote control lease ran out without a renewal: the flight software was asked to h
```

To read the whole day, `less sim.log`: `ground:` lines are the team on Earth, `rover:` what arrives at the rover,
`link:` the passes, and `HEART` what the HEART does.

> These outputs come from a real run. That run used a test port; nothing in these lines shows the port. Your clock
> times differ; the rover times (`T+…`) are the same in every run.

## What to notice

- **Late is refused, never run late.** `Heart-Valid-Until` is checked when the command arrives. Across a 20-minute
  delay, a 15-minute validity can never be met, and the HEART says so instead of driving at the wrong moment.
- **A mission is approved once, then runs alone.** The day's timeline held `autonomy` control with a lease to its
  `endsBy`, never extended. When contact was lost, its link-loss policy, `continue-mission`, let it go on as approved.
- **Each step still passes its own checks.** The hazardous radio switch fired on board at its time because two people
  had pre-approved exactly that step. When a wheel motor stalled, the rover's own fault protection stopped the drive,
  outside HEART, and the timeline followed its `onFailure: safe-mode`.
- **A remote lease runs out into the Card's policy.** The team's 30-minute lease ended after the pass, with no renewal:
  the HEART asked the flight software to hold, as the Card says for a remote holder.

## Clean up

The run has stopped by itself. Then:

```sh
cd ~ && rm -rf ~/rover-try
```
