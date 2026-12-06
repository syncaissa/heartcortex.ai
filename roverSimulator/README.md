# Rover simulator: a HEART-embedded system you can run and watch

**A demonstration only.** It simulates a planetary rover on Mars, the link to Earth, a mission team and the rover's HEART. There is no rover, no Mars and no team. Its numbers are plausible, not measured. It is not flight software and not safety equipment, and must never command a real machine.

One Python file, `roverSimulator.py`, with only the standard library. Run it, register it on [HEART Hub](https://heartcortex.ai/monitor) with the code it prints, and watch its health on your own private page through one staged day: the ground takes control and sends a drive, sends a command that arrives too late, uploads the day's timeline, has it simulated, and approves it and its one hazardous step, the switch to the spare radio. Then the rover passes out of contact and works alone: it drives to a rock, deploys its arm, drills a sample, switches to radio B at its set time with nobody asked, stows the arm and starts back, until a wheel motor stalls. The drive fails, the timeline puts the rover in safe mode, and the black box freezes. Nobody on Earth hears of it until the next pass. Then the team has the rover leave safe mode and drives it home. Their remote control runs out after the pass ends, and the rover holds.

It teaches one lesson above all: **across a long, broken link, a command is only good until a stated time, and a plan is approved once and then runs alone** (the `space` product profile, Part 8 Section 5). Every physical request carries `Heart-Valid-Until`. A command that the light delay pushes past its time is refused, never run late. The day's work is a **timeline**: a mission whose steps all have an `at` time and a `validForSec`. A second person approves the whole plan once, the rover's twin predicts it, and it runs as the rover's own `autonomy` holder, whose link-loss policy is `continue-mission`: it goes on with no contact, and reports at the next pass.

The second lesson: **some commands cannot be undone from Earth, and two people approve exactly what the rover will do, at exactly what time** (hazardous commands, API Standard 6.3 rule 6, and pre-approved steps, 13.2 rule 26.9). Under the profile, switching to a spare unit (`POST /heart/v1/redundancy/{unit}/{op}`) and resetting where the rover thinks it is (`POST /heart/v1/localization/reset`) are `hazardous`; so is firing the rover's pyrotechnic sample-tube seal (`rover.pyro`). Nothing automatic may ask for them. Asked on its own, a hazardous command is **armed** for 300 seconds by people's proof of presence and then **fired** by a person. Across a 40-minute round trip nobody can do that: the arm window ends before the fire arrives (`409 arm-expired`). So the profile selects **pre-approved steps**: the switch to radio B is a step of the day's timeline with `"preapproved": true`, an `at` time, a `validForSec` window and preconditions. The twin's simulation gives the step its own Action, whose digest covers what it will send, what the twin expects, its time and its window. The flight director and the systems engineer, both with `rover-systems` and neither of them the planner who uploaded it, approve that Action with proof of presence. On board, at its time, the mission fires it with nobody asked, only inside its window, and only if no lockout is in place, the rover is not stopped, and its preconditions hold then. Otherwise nothing is sent and the step follows its `onFailure`. It fires at most once, also across a restart, and the black box freezes either way.

The third lesson: **HEART is never the safety system.** The rover's own fault protection cuts a stalled wheel motor and stops the drive, whatever HEART or the ground says. Safe mode is the flight software's own, and HEART never releases it. Anyone with a key may **ask** the rover to stop (the `safety` module), with no approval, no control and no time limit; a stop that names no category asks for category 2, so power stays on for the heaters, the computers and the radio. Releasing that stop is hazardous: arm, then fire.

**Profile: space.** The rover claims the HEART-CORTEX `space` product profile (Part 8, Section 5) and meets it in full. Its Card says `profiles: ["space"]` and lists every module the profile requires: `authority`, `safety`, `mission`, `power`, `redundancy` and `recorder`, the recommended `motion`, `maps`, `tools` and `environment`, and `permits`. Its limits stay within the profile's: a control lease of at most 3600 seconds (`maxLeaseSec`), `Heart-Valid-Until` at most 3600 seconds ahead (`maxValidSec`), and an arm window of at most 300 seconds (`armWindowSec`). Every physical request carries `Heart-Valid-Until` and every physical mission step states `validForSec` (`expiringCommands: physical`). The two operations of the profile's `hazardous` list are hazardous, and a hazardous mission step may be pre-approved (`missions.hazardousSteps: preapproved`). The Card names the profile's link-loss policies: `remote` and `fleet` hold, `autonomy` continue-mission. A stop request with no category asks for category 2. A setting that breaks the profile, such as `--arm-window 600` or `--without-module redundancy`, stops the simulator at start with the requirement and the value; nothing is clamped to fit.

**No brain.** The rover is brainless. A brain lease answers a nonce at most 600 seconds old (API Standard 7.4 rule 3.1), and the round trip to Earth here is 2400 seconds, so this rover could never renew one. How a craft this far away leases a local model is an open item of Part 8 (Section 8). `--brain` stops the simulator at start and says so. The rover runs its approved timeline and keeps itself safe without one, which is the profile's `brainlessService`.

The case study behind it, step by step for a real product, is [`guides/Rover.md`](../guides/Rover.md).

| File | What it is |
|---|---|
| `roverSimulator.py` | The simulator: the site, the rover and its flight software, the link to Earth with its light delay and passes, the simulated ground team, and the HEART with control authority, commands that expire, missions, hazardous commands, the safety module and the machine modules, the local HEART API, and HEART Hub reporting |
| `test_e2e.py` | End-to-end test: the profile, control authority, hazardous commands and stop requests, commands that expire and missions, pre-approved hazardous steps, the machine modules, and the staged day against a monitor site on your own computer |
| `README.md` | This file |

---

## 1. Download and run

You need Python 3.9 or later. Nothing to install.

```sh
python3 roverSimulator.py                       # the staged day, reporting to https://heartcortex.ai
python3 roverSimulator.py --no-monitor          # local only
python3 roverSimulator.py --monitor-url http://127.0.0.1:8787   # your own monitor site
```

Time is sped up: by default one rover minute is one real second (`--speed 60`), so the staged day takes under six minutes. The rover's own clock runs at that speed, and so does every time HEART counts: leases, `Heart-Valid-Until`, arm windows, approvals and mission times. Its times in the API are on that clock.

It prints a banner, the keys for its local HEART API, and the claim code. Then each line says what happens: `ground:` for the team on Earth, `rover:` for what arrives at the rover and for its flight software, `link:` for the start and end of a pass, `HEART` for what the HEART does, and every 15 seconds a summary line. Stop it with Ctrl-C.

## 2. Register it and watch it on HEART Hub

At first start it prints a device ID and a claim code, and keeps them with its key in `rover-monitor.json` (mode 600):

1. Sign in at https://heartcortex.ai/login with your email.
2. Open the register link it printed, and enter the claim code.
3. Watch it at https://heartcortex.ai/device/&lt;ID&gt;. The page is private to you until you share it.

It reports **only during a pass**, and each report reaches Earth one light delay after the rover said it (20 seconds at the default speed). Between passes HEART Hub hears nothing, and may show a Flatline: that is what a planned loss of signal looks like from Earth. Only the public Pulse status and the fault codes of open and recent alerts are sent. Who holds control, where the rover is, the timeline, the samples, the power figures, the units and the black box stay on the rover.

## 3. The staged day

Rover minutes from the start (T+hh:mm). Passes: T+00:00 to T+02:10, T+03:20 to T+04:30, T+05:00 to T+05:45. The light delay is 20 minutes each way.

| When | What happens | What HEART does |
|---|---|---|
| T+00:01 | The flight director claims remote control (lease 1 hour); the systems engineer's approval goes up right behind it | The claim waits for a second person; the approval arrives 20 minutes later and the flight director holds control |
| T+00:02 | A drive to the outcrop viewpoint, valid 40 minutes, with the planner's approval | It arrives in time, is approved, and runs |
| T+00:03 | A drive to the rock, set valid for only 15 minutes | It arrives after its time: `409 expired`, nothing moves |
| T+00:00 | Radio A loses frames, as in the last sol | `connectivity.link-unstable` |
| T+00:05 | The planner uploads the day's timeline (seven steps, each with `at` and `validForSec`), with the switch to radio B as a pre-approved step at T+02:41, preconditions radio B healthy and no pass in progress; the flight director approves it | One destructive Action covers the whole plan |
| T+00:46 | The flight director asks the twin to simulate it | Each step's expected result goes back to Earth; the radio-b step gets its own step Action, awaiting two people |
| T+01:27 | The flight director and the systems engineer approve the radio-b step's digest with proof of presence; the team releases remote control and starts the timeline | The step Action is `approved`, not armed; the timeline takes `autonomy` control to its `endsBy` |
| T+01:52 to T+02:40 | Drive to the rock, deploy the arm, drill (contact ends at T+02:10) | The timeline goes on with no contact: `continue-mission` |
| T+02:41 | The radio-b step falls due, with no station seeing the rover | Its window is open, it is approved, nothing stops it and its preconditions hold: the mission fires it. Radio B is prime; `connectivity.link-unstable` resolves; `system.redundancy-switched` (no healthy spare radio); the black box freezes |
| T+02:45 to T+02:50 | Stow the arm | |
| T+02:58 | The right-middle wheel motor stalls during the drive back | The motor controller cuts it (outside HEART); the step fails; `onFailure: safe-mode` puts the rover in safe mode; `actuators.stalled`, `system.mission-failed` and the critical `system.main-function-lost`; the black box freezes again |
| T+03:20 | Pass 2, on radio B | The rover's report reaches HEART Hub 20 minutes later |
| T+04:03 to T+04:06 | Remote control again (lease 30 minutes), leave safe mode, drive home, the black box export | Each with a second person's approval; the export goes through the Valve |
| T+04:33 | The remote lease runs out after the pass ended | The rover holds; `connectivity.control-lost`, reported at pass 3 |

## 4. Options

| Option | Default | Meaning |
|---|---|---|
| `--scenario` | `day` | `day`: the staged day with the simulated ground; `none`: the rover alone |
| `--speed` | `60` | Rover seconds per real second |
| `--light-delay` | `20` | One-way light delay, rover minutes |
| `--contact` | `passes` | `passes`: contact only in the staged passes; `always`: never out of contact |
| `--port` | `43284` | Local HEART API port (0: none, and no test port) |
| `--monitor-url`, `--no-monitor`, `--state-file` | heartcortex.ai | Where it reports, and where its identity is kept |
| `--missions-file` | `rover-missions.json` | Where missions are saved |
| `--battery` | `76` | The battery's charge at start, percent |
| `--arm-window` | `300` | `limits.armWindowSec`, rover seconds. Above 300 breaks the profile |
| `--max-valid`, `--max-lease` | `3600` | `limits.maxValidSec` and `limits.maxLeaseSec`. Above 3600 breaks the profile |
| `--without-module` | | Leave a required module out of the Card. It breaks the profile |
| `--brain` | | Ask for a brain. It is refused, and says why |
| `--seed`, `--duration` | | A random seed; stop after this many real seconds |

A rover on the bench, with no delay and in constant contact, at real time:

```sh
python3 roverSimulator.py --no-monitor --scenario none --contact always --light-delay 0 --speed 1
```

Files you can drop in its working folder: `presence.press` (`echo <name> <action id> > presence.press`: that person's passkey tap on Earth; it reaches the rover one light delay later), `safemode.press` (the fault protection trips), `wheel.stall` and `wheel.clear`, `radio.weak`, `loc.lost`, and `battery.at` (a percentage). In the staged day radio A is weak from the start.

## 5. The local HEART API

`http://127.0.0.1:43284/heart/v1/...`. A client here talks to the rover's HEART with no light delay, as a console beside it would. The keys are printed at start: the owner (the mission manager: private views), the flight director and the systems engineer (internal views, `rover-systems` qualification), the rover planner (internal views, no qualification), and the ground sequencer (the ground's planning software: a `peer`, not a person). The rover's test port, `heart.sock` in its working folder, is its local interface: a person at the rover.

Times in headers are on the rover's clock: read it from any message's `time`. At `--speed 1` it is this computer's clock.

### Take control, and drive

```sh
O=<owner key>; F=<flight director key>; P=<planner key>; S=<systems engineer key>
API=http://127.0.0.1:43284/heart/v1
curl -s -X POST $API/authority/claim -H "Authorization: Bearer $F" -d '{"kind":"remote","leaseSec":600}'
echo "systems <action id>" > presence.press           # a second person approves
UNTIL=$(date -u -d '+10 min' +%Y-%m-%dT%H:%M:%SZ)       # at --speed 1
curl -s -X POST $API/capabilities/rover.drive/invoke -H "Authorization: Bearer $F" \
     -H "Heart-Valid-Until: $UNTIL" -d '{"arguments":{"to":"outcrop-view"}}'
echo "planner <action id>" > presence.press
```

Without `Heart-Valid-Until`, or with one more than 3600 seconds ahead, it is `400 invalid-request`; after it, `409 expired`. Anyone but the holder gets `409 not-control-holder` before anyone is asked. `POST /heart/v1/authority/renew` with `{"lease"}` keeps the lease; when it runs out the rover holds and `connectivity.control-lost` is raised. `curl --unix-socket heart.sock -X POST http://localhost/heart/v1/authority/reclaim` takes control at once at the rover.

### Upload a timeline

```sh
curl -s -X POST $API/missions -H "Authorization: Bearer $P" -d '{"title":"A short day",
  "endsBy":"<an hour ahead>", "simulateFirst":true, "steps":[
  {"id":"go","capability":"rover.drive","arguments":{"to":"outcrop-view"},"at":"<in 2 min>","validForSec":600},
  {"id":"arm","capability":"rover.arm","arguments":{"position":"deployed"},"validForSec":600}]}'
echo "flight-director <action id>" > presence.press   # the plan, approved once
curl -s -X POST $API/missions/<id>/simulate -H "Authorization: Bearer $F" -d '{}'
curl -s -X POST $API/missions/<id>/start -H "Authorization: Bearer $F" -d '{}'
```

A step is a capability (`capability`, `arguments`) or a machine module's operation (`operation`, `body`): `POST /heart/v1/redundancy/{unit}/{op}`, `POST /heart/v1/localization/reset`, `PUT /heart/v1/power/mode` or `POST /heart/v1/power/loads/{id}/{op}`. It may add `preconditions`, read just before it is sent (`409 precondition-failed` otherwise). A physical step without `validForSec`, or with more than 3600, is refused at upload. A step that cannot start within its `validForSec` of its `at` time is refused when it is due, never run late, and the mission follows its `onFailure` (`abort`, `skip`, `hold`, `branch:<step>` or `safe-mode`). `pause`, `resume`, `abort` and `skip` are the other controls; Stop and a reclaim at the test port pause it.

### A hazardous step across the delay: pre-approved by two people

```sh
curl -s -X POST $API/missions -H "Authorization: Bearer $P" -d '{"title":"Switch radios between passes",
  "endsBy":"<two hours ahead>", "simulateFirst":true, "steps":[
  {"id":"radio-b","operation":"POST /heart/v1/redundancy/radio-b/switch-to","body":{"reason":"Radio A loses frames"},
   "preapproved":true,"at":"<in 10 min>","validForSec":600,"onFailure":"skip",
   "preconditions":[{"signal":"org.heartaispec.demo.rover.radio_b_healthy","op":"==","value":1}]}]}'
echo "flight-director <action id>" > presence.press   # the mission, approved once
curl -s -X POST $API/missions/<id>/simulate -H "Authorization: Bearer $F" -d '{}'   # the step's actionId, wouldSend, expected
echo "flight-director <step action id>" > presence.press   # 1 of 2
echo "systems <step action id>" > presence.press           # 2 of 2: approved, not armed
curl -s -X POST $API/missions/<id>/start -H "Authorization: Bearer $F" -d '{}'
```

At its `at` time the mission fires it, with nobody asked. A step that says `preapproved` and is not hazardous, or has no `at` or no `validForSec`, is `400`; from the sequencer (a peer) `403 capability-not-allowed`. The uploader, the same person twice and the sequencer cannot approve the step Action (`403 capability-not-allowed`), nor can `remote-site`, `fleet` or `device-button` proof (`403 presence-invalid`). A later simulation that changes what the step would send or what the twin expects cancels its step Action, with its approvals, and gives it a new one. When the step is due, it is not fired, and follows its `onFailure`, if it is not approved, if a lockout is in place (`409 locked-out`), if the rover is in safe mode or stopped (`409 autonomy-stopped`), if a precondition does not hold (`409 precondition-failed`), or once its window has closed (`409 expired`). A pause or a reclaim holds it until a resume inside the window; Stop and abort cancel it.

### Switch a unit live: two people, arm, then fire

```sh
curl -s -X POST $API/redundancy/radio-b/switch-to -H "Authorization: Bearer $S" -H "Heart-Valid-Until: $UNTIL" -d '{}'
echo "flight-director <id>" > presence.press           # 1 of 2
echo "owner <id>" > presence.press                     # 2 of 2: armed for 300 s, shows wouldSend
echo "owner <id>" > presence.press                     # the second approver fires it
```

The asker, the planner (no `rover-systems`) and a key without proof cannot approve. Only the second approver fires; after the window it is `409 arm-expired` and nothing is sent. This works only with a person in contact within 300 s: on the bench, or with `--light-delay 0`. Across the 20-minute delay, use a pre-approved step. `POST /heart/v1/localization/reset` works the same way with one approver. `rover.pyro` needs control as well, and its preconditions (standing still, arm stowed, battery at 30 % or more) are read when it is armed and again when it is fired.

### Ask it to stop, and release

```sh
curl -s -X POST $API/safety/stop -H "Authorization: Bearer $P" -d '{}'            # category 2, no approval
curl -s -X POST $API/safety/release -H "Authorization: Bearer $F" -H "Heart-Valid-Until: $UNTIL" -d '{}'
echo "owner <id>" > presence.press; echo "owner <id>" > presence.press            # armed, then fired
```

Safe mode (`touch safemode.press`) is refused a release with `409 conflict`: the flight software leaves it itself, when the ground asks with `rover.leave-safe-mode`.

### The machine modules

`GET /heart/v1/motion`, `maps`, `tools`, `power`, `redundancy`, `recorder` and `environment`. `POST /heart/v1/motion/hold` needs nothing. `PUT /heart/v1/power/mode` and `POST /heart/v1/power/loads/{id}/{shed,restore}` are physical writes, with `Heart-Valid-Until` and a second person; the heaters and the radio are never shed. Below 20 % the flight software enters survival mode by itself (`power.survival`). `POST /heart/v1/recorder/freeze` needs no approval; the black box also freezes itself on a critical alert, on a stop request, and when a pre-approved step fires or does not fire. `GET /heart/v1/recorder/export` passes the Valve and needs a key. `POST /heart/v1/permits` with `{"kind": "lockout"}` places a lockout with no approval: while it is in place every physical request, missions included, is `409 locked-out`. `DELETE /heart/v1/permits/{id}` (with `Heart-Valid-Until`) removes it: hazardous, and only by the person who placed it, whose own proof arms it and who fires it.

### The rules it follows

- **Control authority** (API Standard 13.2 rule 24): one holder; leases on the rover's clock; claims of remote, fleet or autonomy control are destructive; link-loss policies remote and fleet `hold`, autonomy `continue-mission` (which is `hold` when no mission runs); a reclaim at the rover needs nothing.
- **Commands that expire** (6.3 rules 7 and 8, Part 8 Section 3 rule 2.4): every physical request carries `Heart-Valid-Until`, at most `maxValidSec` ahead, plus `armWindowSec` for a hazardous one; it is checked when the request arrives and again just before it is sent. Stop, a stop request, hold, pause, abort, release, reclaim, cancel and deny are never refused for their time. Every Action records `accepted`, `started`, and `completed` or `failed` with its code.
- **Missions** (13.2 rule 26): checked whole; steps that are capabilities or machine-module operations, with their own preconditions; one destructive approval; the twin first when `simulateFirst`; autonomy control to `endsBy`; each step passes its own checks; a hazardous step waits for its own people; saved, so it goes on after a restart.
- **Pre-approved hazardous steps** (13.2 rule 26.9, selected by the space profile's `missions.hazardousSteps`): only from a person; a step Action per step from the simulation, its digest over the step's time, window, preconditions, `wouldSend` and `expected`; two qualified people, neither the uploader, with webauthn or ciba proof; fired by the mission at its time only inside its window and if no lockout, no stop and its preconditions hold then; at most once, also across a restart; recorded as `tending.mission.step` with the digest, and the black box frozen.
- **Hazardous commands** (6.3 rule 6): never automatic; no allowlist entry may name one; qualifications for the asker, the approvers and the one who fires; two people where two are needed; arm, then fire, within the window; preconditions at both.
- **Safety** (13.2 rule 25): a stop request passes always; HEART never releases safe mode; releasing HEART's own stop is hazardous.
- **Machine modules** (13.2 rule 27): `redundancy` switches are hazardous here (the profile); a lockout (`permits`) refuses every physical request; the black box is never erased through HEART.

## 6. How the code is built

One file, in this order: the constants (the profile, limits, passes); the rover's `Clock`; the `Link` (light delay and passes, messages as closures that run when they arrive); the `Site` and the `Rover` (its flight software: wheels, arm, drill, antenna, power, radios, computers, safe mode, the black box); `Caller` and the four people; `Authority`; the alert `RULES`; `Heart` (Tending, the gate, hazardous Actions, approvals, the safety module, Stop, missions, the machine modules and the views); the `CAPABILITIES`; the `Twin`; the `Ground` (the simulated team, which goes through the very same functions as the HTTP API); HEART Hub reporting; the HTTP `handler`; and `main`, which checks the profile first and refuses to start if a setting breaks it.

The HEART parts follow the warehouse robot simulator (`warehouseRobotSimulator/`) and the reference implementation (`heart-core-rs`, `authority.rs`, `hazard.rs`, `timing.rs`, `mission.rs`, `machine.rs`, `profile.rs`).

## 7. What code to add to make a real product HEART-embedded

- Replace `Rover` with the interface to your flight software: read its telemetry (housekeeping), and send it the commands HEART passes on. Keep fault protection, safe mode and the motor controllers in the flight software, never in HEART.
- Replace `Link` with your transport: CCSDS frames under Space Data Link Security, or Bundle Protocol, with HEART's signed requests carried inside. `Heart-Valid-Until` still decides whether a command may run.
- Verify proof of presence for real (WebAuthn assertions over each Action's digest) instead of `presence.press`, and give each person's token their `heart_qual` qualifications.
- Use the HEART Core (`heart-core-rs`), whose `heartd check` refuses a configuration that breaks the profile, as this simulator does at start.
- Keep the rover's own clock trusted (`connectivity.clock-unsynced` and `409 conflict` for every time-limited request otherwise).

## 8. Test it

```sh
python3 roverSimulator/test_e2e.py        # from the project's top folder; about six minutes
```

It needs Node 20 or later and Python's `jsonschema` and `referencing`. It starts a HEART Hub site on this computer (`heart-monitor/test/serve.mjs`, port 8812), runs the staged day against it in the background (port 43312), and meanwhile runs the profile, authority, hazardous, mission, pre-approved-step and machine-module parts, each on a simulator of its own (port 43313). It names each Part 9 test of the profile where it checks it, and stops every process it started when it ends, also on failure. `./run-all-tests.sh simulators` runs it with the other simulators.
