# Guide 13: A HEART-Embedded planetary rover

**A case study.** A team building a solar-powered rover for Mars wants it to be a HEART-embedded system: it should know when it is unwell, say so in one standard language, tell the mission team, never leak anything it should not, and answer the two questions that matter most for a machine twenty light-minutes away: **who may command it right now, and is this command still good?**

This guide goes step by step from day 1 to a rover that can claim **HEART Basic, Autonomy Level A1**, with the HEART-CORTEX **`space` product profile** (Part 8, Section 5) in full: the `authority`, `safety`, `mission`, `power`, `redundancy` and `recorder` modules, and the recommended `motion`, `maps`, `tools` and `environment`. It shows how the ground takes and loses control across a broken link, why every physical command carries `Heart-Valid-Until`, how a day's timeline is approved once and runs with no contact, how a unit switch is armed by two people and fired across a 20-minute light delay, how anyone may ask the rover to stop while its safe mode stays its own, and why this rover has no brain.

A working demo comes with it: [`roverSimulator/`](../roverSimulator/README.md), one Python file that simulates the site, the rover, the link to Earth, the mission team and the rover's HEART, and reports to HEART Hub.

> **Status.** A design case study with a simulator. No real rover, mission or team was involved. In the simulator **everything is simulated**: the terrain, the sunlight, the wheels, the arm, the battery, the radios, the light delay, the passes and the people. Its numbers are plausible, not measured. It is not flight software and not safety equipment. Each step says what is simulated and what a real product would need.

---

## Before you start: what HEART will and will not do

A rover's job is to **drive and do science, and stay alive**: keep warm through the night, keep its battery charged, and keep talking to Earth. Driving, fault protection and survival stay in its flight software. HEART **watches the rover**, says when it cannot do its job, and **keeps the record of who may command it and until when**.

| Stays in the flight software | Goes to HEART |
|---|---|
| Driving, hazard avoidance, the wheel motor controllers | Saying who holds control, and refusing commands from anyone else |
| Fault protection: cutting a stalled motor, stopping a drive | Refusing a command that arrived after its time, never running it late |
| Safe mode, and leaving it | Running an approved timeline step by step, each step checked again |
| Survival mode when the battery is low | Arming a hazardous command after two people approve, firing it only for the second |
| Heaters, attitude, the radio's own link layer | Passing on a person's request to stop, and showing the safety state |
| Switching to a spare unit by itself, when its own rules say so | Raising alerts with standard fault codes, reported at the next pass |
| Keeping its clock | Answering "how is the rover, and who commands it?" in one standard format |

HEART stays out of the safety chain (Part 6, Section 9). **A stop request is not a safety function**, and **control authority is not fault protection**. If the HEART stopped, the flight software would still cut a stalled motor and enter safe mode.

---

## Step 1: Decide where HEART runs

On the rover's computer, beside the flight software, as one more task with its own memory budget. It reads housekeeping telemetry, and sends the flight software the commands it passes on. The ground's requests reach it through the link's own layers (CCSDS frames under Space Data Link Security, or Bundle Protocol); HEART's signed requests are carried inside, and `Heart-Valid-Until` still decides whether a command may run.

*In the simulator:* one process: the `Rover` class is the flight software, the `Link` class the light delay and the passes, and the HTTP API on `127.0.0.1` is a console beside the rover with no delay. The simulated ground uses the same functions, across the delay.

## Step 2: Give the rover an identity

A system ID (`org.heartaispec.demo.rover` in the simulator), a Card at `/.well-known/heart-card.json`, and for HEART Hub a device ID, claim code and key made once from a cryptographic random source. The Card says `profiles: ["space"]`, lists its modules and limits, and shows its capabilities and authority only to a caller with a key.

## Step 3: List what the rover knows, and how private each item is

| Item | Privacy | Why |
|---|---|---|
| Health status, fault codes | public | What anyone watching needs |
| Battery charge and status | public | Says whether it can work |
| Where it is, its drive, arm, samples | internal | The mission team's working data |
| Power figures, units, radios, contact, next pass | internal | Engineering data |
| Who holds control, the timeline, the Actions | internal | Who commands the rover is for the team |
| The black box | internal, only through the Valve | Kept for the team after an incident |

Nothing about a person is on the rover, so nothing is private here, but the rules still apply: only public data goes to HEART Hub.

## Step 4: Say what "doing its main job" means

The rover does its main job while it can drive and do science. It cannot while it is in **safe mode** or **survival mode**. Then HEART raises the critical `system.main-function-lost`, and the black box freezes itself.

## Step 5: The faults it recognises

| Fault code | When | Severity |
|---|---|---|
| `system.main-function-lost` | Safe mode or survival mode | critical |
| `actuators.stalled` | A wheel motor is cut by its controller | error |
| `power.survival` | The flight software entered survival mode (below 20 %) | error |
| `power.battery-low` | Battery below 35 % | warning |
| `power.budget-exceeded` | Drawing more than the 450 W budget | warning |
| `connectivity.link-unstable` | The prime radio loses frames | warning |
| `system.redundancy-switched` | A group runs without a healthy spare | warning |
| `sensors.localization-lost` | Visual odometry lost the rover | error |
| `system.mission-failed` | A mission ended without finishing | warning |
| `connectivity.control-lost` | A control lease ran out | warning |

All from Part 3, Section 5. A fault raised with no contact is reported at the next pass: what HEART Hub hears is always one light delay old.

## Step 6: Who is in control, across a broken link

One holder at a time (module `authority`, API Standard 13.2 rule 24): `local` (a person at the rover: on Mars, nobody; in assembly and test, the test port), `remote` (the flight director on Earth), `fleet` (a ground system), and `autonomy` (a running mission).

- **The ground's control is a lease**, up to 3600 seconds (the profile's `maxLeaseSec`), claimed with a second person's approval. Renewals cross the light delay too. When a pass ends, renewals stop arriving, the lease runs out by itself, and the rover **holds** (`onLinkLoss: remote hold`), with `connectivity.control-lost`.
- **A mission is the `autonomy` holder**, with a lease to its `endsBy` that nothing extends. Its link-loss policy is **`continue-mission`**: when contact ends, the approved timeline goes on (13.2 rule 26.6). With no mission running, `continue-mission` is `hold` (rule 24.8).
- **A person at the rover reclaims at once**, without the old holder's policy.

## Step 7: Commands, approvals, hazardous commands and stop requests

### Commands that expire

Under `expiringCommands: physical`, **every physical request** carries `Heart-Valid-Until` (Part 8, Section 3 rule 2.4), at most `maxValidSec` (3600 s) after it arrives, plus `armWindowSec` for a hazardous one. A command the light delay pushed past its time is refused with `409 expired`, and nothing runs; a command approved after its time ends `expired` just before it would be sent. The ground sets each command's time knowing the delay: a drive sent valid for 40 minutes arrives with 20 left; one set valid for 15 minutes never runs. Requests that only lower risk (Stop, a stop request, hold, pause, abort, release, reclaim, cancel, deny) are never refused for their time. Every Action records its stages, `accepted`, `started`, and `completed` or `failed`, as PUS service 1 reports a telecommand's verification.

### Two people check every command

Every physical command from Earth waits for a second person's approval with proof of presence. Because the client chooses each Action's id (API Standard 6.3 rule 1), the second person's approval is sent right behind the command it approves, in the same uplink.

### The day's timeline: a mission approved once

The planner uploads the day as a **timeline**: a mission whose steps all have an `at` time (PUS service 11), each with `validForSec` (at most 3600: the profile), `timeoutSec` and `onFailure`. The upload is checked whole; one destructive Action covers every step, and the flight director approves it once. `simulateFirst` makes the rover's twin predict each step before it may start. Each step, when due, still passes its own checks, and a step that cannot start within `validForSec` of its `at` time is refused, never run late. The drive back says `onFailure: safe-mode`: if it fails, the rover goes to safe mode, the profile's minimal risk condition.

### Hazardous commands

Under the profile, **switching to a spare unit** (`postRedundancyUnitOp`) and **a localisation reset** (`postLocalizationReset`) are `hazardous`: neither can be undone from the ground. So is the rover's own `rover.pyro`, which fires a sample tube's seal. Never automatic; no allowlist entry may name them; the asker, every approver and the person who fires hold the `rover-systems` qualification; two different people approve with proof of presence, which **arms** it for 300 seconds; the second **fires** it with fresh proof.

Arm and fire need a person within the arm window, and a round trip of 40 minutes is longer than any window: a fire sent after seeing the arming arrives after the window has ended (`409 arm-expired`). So the profile selects **pre-approved steps** (`missions.hazardousSteps: preapproved`; API Standard 13.2 rule 26.9). The switch to radio B is a step of the day's timeline:

```json
{"id": "radio-b", "operation": "POST /heart/v1/redundancy/radio-b/switch-to", "body": {"reason": "Radio A loses frames"},
 "preapproved": true, "at": "<T+02:41>", "validForSec": 600, "onFailure": "skip",
 "preconditions": [{"signal": "org.heartaispec.demo.rover.radio_b_healthy", "op": "==", "value": 1},
                   {"signal": "org.heartaispec.demo.rover.in_contact", "op": "==", "value": 0}]}
```

1. **Only a person uploads it.** The planner does; the ground's planning software, a `peer`, is refused (`403 capability-not-allowed`). A `preapproved` step that is not hazardous, or has no `at` or no `validForSec`, is `400`.
2. **The twin shows it.** The simulation gives the step its own **step Action**, awaiting approval, with `wouldSend` (what the rover will send) and `expected` (what the twin predicts). Its digest covers both, and the step's time, window and preconditions.
3. **Two people approve exactly that.** The flight director and the systems engineer, each with `rover-systems` and neither of them the planner, approve its digest with proof of presence, sent up across the delay. The mission's own approval is not one of the two. The step Action is then `approved`, not armed. A later simulation that changes `wouldSend` or `expected` cancels it, with its approvals.
4. **It fires on board, at its time, at most once.** At T+02:41, with no station seeing the rover, the mission fires it, with nobody asked, because its window is open, no lockout is in place, the rover is not stopped, and both preconditions hold on values read then. Otherwise nothing is sent and the step follows its `onFailure`: `409 locked-out`, `409 autonomy-stopped`, `409 precondition-failed`, or `409 expired` once the window has closed. It is saved before it is sent, so a restart never sends it twice. It is recorded as `tending.mission.step` with its digest, and the black box freezes.

The flight software may still refuse it: the switch is a request to the rover's controller, and the rover's fault protection stays outside HEART.

### Stop requests and safe mode

Anyone with a key may ask the rover to stop (`POST /heart/v1/safety/stop`), with no approval, no control and no time limit. A stop that names no category asks for **category 2** (the profile's `stopCategory`): the wheels and arm stop, power stays on for the heaters, the computers and the radio. It freezes the black box. Releasing it is hazardous: arm, then fire. **Safe mode** is the flight software's own; HEART shows it as the rover's protective stop and never releases it. The ground asks the flight software to leave it (`rover.leave-safe-mode`), and the flight software decides.

### The machine modules

`power` (battery, solar, the 450 W budget, loads, survival mode; a mode or a load is a physical write, and the heaters and radio are never shed), `redundancy` (two radios and two computers, which is prime, and whether a group runs without a healthy spare), `recorder` (one sample a minute for an hour, frozen on a critical alert, on a stop request and when a pre-approved step fires or does not, exported only through the Valve, never erased), `permits` (a lockout refuses every physical request, missions included, with `409 locked-out`), `motion` (hold needs nothing), `maps` (localisation), `tools` (the arm, drill, mast camera and spectrometer) and `environment` (temperature, wind, dust, radiation).

## Step 8: Claim the profile, and say what it does not cover

The Card claims `profiles: ["space"]` and meets every requirement of Part 8, Section 3 rule 2: the six required modules, limits within 3600, 3600 and 300 seconds, physical commands that expire, the two hazardous operations, pre-approved hazardous steps, and the link-loss and stop defaults named. A HEART must refuse to start with a setting that breaks a profile it claims, naming the requirement and the value; the simulator does (`--arm-window 600` stops it), and the HEART Core's `heartd check` does the same.

**No brain.** The rover runs no model. A brain lease answers a nonce at most 600 seconds old (API Standard 7.4 rule 3.1), and this rover's round trip is 2400 seconds, so it could never renew one. How a craft that far away leases a local model is an open item of Part 8 (Section 8); until it is settled, the rover runs brainless, which is the profile's `brainlessService`: the approved timeline and its own flight software.

## Step 9: Tell a person

Each alert goes to the mission team's alert channel at once if the rover is in contact, and at the next pass if it is not. HEART Hub hears only during passes, one light delay late.

## Step 10: Register and watch it on HEART Hub

Sign in, register the device ID with its claim code, and watch the private page. Between passes the page goes quiet and may show a Flatline: planned silence. At the next pass the faults of the time out of contact appear, with their codes.

## Step 11: Try it with the simulator

```sh
python3 roverSimulator/roverSimulator.py           # the staged day, about six minutes
```

Watch the console: the late command refused, the timeline going on at loss of signal, the radio switch fired by the timeline with no contact, the wheel stall and safe mode, the black box frozen, the drive home, and the lease that runs out after the pass. Section 5 of its README shows each request with `curl`.

## Step 12: Test it, rate it and claim only what passed

`python3 roverSimulator/test_e2e.py` runs every Part 9 test the profile lists that applies (`P6-AUTH-ONE`, `P6-AUTH-LEASE`, `P6-AUTH-RECLAIM`, `P6-STOP-PASS`, `P6-STOP-NORELEASE`, `P6-MISSION-ONE`, `P6-MISSION-HAZARD`, `P6-MISSION-PREAPPROVED`, `P6-HAZ-ARM`, `P6-HAZ-NOAUTO`, `P4-TIME-EXPIRED`, `P4-ACTION-STAGES`, `P4-RECORDER-FREEZE`, `P8-PROFILE-MODULES`, `P8-PROFILE-LIMITS`), and the staged day against a HEART Hub site on your own computer. A rating is quoted with the profile it was tested against: "HEART-Rating …, space profile".

## What the case study shows

- Across a long, broken link, **time is part of every command**: a command says until when it is good, and the rover never runs one late.
- **A plan approved once can run alone**, as the autonomy holder with `continue-mission`, and each step still passes its own checks.
- **Commands that cannot be undone need two people.** Across a light delay longer than the arm window, they approve one step of a mission on the ground, after seeing exactly what the twin says it will do, and the rover fires it at its time only if its checks hold then.
- **The rover keeps itself safe**: fault protection and safe mode are its own, and HEART only reads them and passes on requests.
- **A rover this far away has no brain lease** until the standard says how one can be renewed across the delay.
