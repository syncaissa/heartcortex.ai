# Guide 12: A HEART-Embedded warehouse robot

**A case study.** A maker of small autonomous mobile robots (AMRs) for warehouses wants its robots to be HEART-embedded systems: each robot should know when it is unwell, say so in one standard language, tell the right person, never leak anything it should not, and give one clear answer to the question every machine that moves must answer: **who is driving it right now?**

This guide goes step by step from day 1 to a robot that can claim **HEART Basic, Autonomy Level A1**, with the `authority` module (control authority, API Standard 13.2 rule 24; Part 6, Section 9.2), the `safety` module (hazardous commands and stop requests, API Standard 6.3 rule 6 and 13.2 rule 25; Part 6, Sections 9.3 and 9.4) the `mission` module (commands that expire and missions, API Standard 6.3 rules 7 and 8 and 13.2 rule 26; Part 6, Section 9.5) and the **machine modules** (`motion`, `zones`, `maps`, `tools`, `power`, `recorder`, `operator`, `permits` and `environment`; API Standard 13.2 rule 27; Part 6, Section 9.6). It shows how an owner registers the robot and watches its health on HEART Hub, how control passes between the robot's own order software, a remote operator and a person standing at the robot, how a command that could hurt someone, such as lifting a pallet, is armed by two people and then fired, how every command that moves the robot is good for a few seconds only, how a pallet order runs as a mission that a person approves once, how anyone may ask the robot to stop, how a technician's lockout stops everything physical while they work on a wheel, and how the robot's zones, limits, power and black box are read and changed in standard words.

A working demo comes with it: [`warehouseRobotSimulator/`](../warehouseRobotSimulator/README.md), one Python file that simulates a warehouse, the robot, its HEART, a remote operator and the people around it, and reports to HEART Hub.

> **Status.** A design case study with a simulator. No real robot, warehouse or operator was involved. In the simulator **everything is simulated**: the floor, the orders, the drive, the battery, the localisation, the Wi-Fi, the safety scanner and the people. It is not safety equipment and must never drive a real machine. Each step says what is simulated and what a real product would need.

---

## Before you start: what HEART will and will not do

A warehouse robot's job is to **carry goods safely**: drive along the aisles, pick up a tote, bring it to the pack station, and never hurt anyone on the way. Driving and safety stay in the robot's controller and its certified safety system. HEART **watches the robot**, tells a person when it cannot do its job, and **keeps the record of who is in control**: it checks every request to move against the one holder, and asks the controller to carry out a planned policy when a holder goes silent.

| Stays in the robot's controller and safety system | Goes to HEART |
|---|---|
| Motion control: paths, speed, braking, the drive loop | Saying who holds control, and refusing commands from anyone else |
| The safety scanner, its fields, protective stops | Counting leases, and asking the controller for the link-loss policy when one runs out |
| The emergency stop button and safe torque off | Watching battery, drive currents, localisation and Wi-Fi |
| Releasing its own emergency and protective stops | Passing on a person's request to stop, and showing the safety state |
| The lift's own limits and interlocks | Arming a hazardous command after people approve it, and firing it only when its preconditions still hold |
| Following a path, step by step, as the controller plans it | Refusing a command that arrived or was approved too late; running an approved plan (a mission) step by step, each step checked again |
| Speed limits near people, in zones, on ramps | Raising alerts with standard fault codes |
| Carrying out hold, stop and return-home | Telling the shift lead, even with no internet |
| Maps, localisation, the order software's own logic | Answering "how is the robot, and who drives it?" in one standard format |
| Its zones, limits, power modes and black box, kept by the controller | Reporting them in standard words, asking the controller to change them, refusing everything physical while a person's lockout is in place |

The rule of the standard is that HEART stays out of the safety chain and out of real-time control loops (Part 6, Section 9). **Control authority is not a safety function.** It decides whose commands the robot accepts. The robot's controller keeps its emergency stop, its protective stops and its speed limits whoever holds control, and may refuse any command. If the HEART stopped, crashed or were hacked, the scanner would still stop the robot in front of a person.

**What the standard covers, and what it does not yet.** HEART 1.0 has control authority (who may command the machine, leases, link loss, reclaim), **hazardous commands** (a risk class above destructive: never automatic, arm then fire, preconditions, risk that rises with the situation, two people, qualifications), **stop requests** (the `safety` module: the safety state, requests to stop of category 0, 1 or 2, a release that is itself hazardous), **commands that expire** (`Heart-Valid-Until`, and every Action's stages) and **missions** (the `mission` module: a whole plan approved once, tried on a twin first, with a stated end). It also has the **machine modules** (API Standard 13.2 rule 27; Part 6, Section 9.6): standard names for where a machine is and how it moves (`motion`), its zones (`zones`), maps (`maps`), attachments (`tools`), power (`power`), spare units (`redundancy`), black box (`recorder`), who is at the controls (`operator`), lockout and tagout (`permits`) and the conditions around it (`environment`). This guide uses all of them except `redundancy` (this robot has no spare units), and the simulator shows each one. This robot claims the **`mobile-robot` product profile** (Part 8, `profiles/1.0/mobile-robot.json`). The profile sets the limits this guide uses (control leases of at most 1 s, commands valid for at most 2 s ahead, an arm window of 30 s), names the commands that are always hazardous for a mobile robot, and fixes how the AI kill switch fits (Warden class KS-3, an AI lease of at most 60 s, at most 300 s offline). The robot's tote orders are run by its own software; its pallet orders, which need the hazardous lift, run as HEART missions.

---

## Step 1: Decide where HEART runs

| Part | What it does | HEART's place |
|---|---|---|
| **Safety controller and scanner** | Protective fields, emergency stop, safe torque off | None in its chain. HEART reads its state and passes on requests to stop; it never releases its stops |
| **Motion controller** | Drives the wheels along a path; carries out hold, stop and return-home | None in its loop. It accepts motion only from the holder HEART names, and gets the link-loss policy from HEART (a file or a pin) |
| **Main computer** (embedded Linux) | Navigation, the order software, Wi-Fi | **Runs the HEART** (`heartd`, the Rust Core, with an `[authority]` section; class Core-M) |
| **Pendant** (on the robot, or plugged into it) | A person at the robot: drive slowly, take control | The HEART's **local interface**: a socket on the robot, never reachable over the network |
| **Control room, fleet manager** | Remote operators; fleet dispatch | Call the HEART API over the network with their own keys |

```
safety scanner ──(field: read only)──┐
motion controller ◄──(policy file)── HEART (main computer) ◄── network API: operators, owner, fleet
                                        ▲                  └──► HEART Hub (outbound only: status and fault codes)
pendant ────(local interface)───────────┘
```

The local interface matters: **a person at the robot is the only one who can always take control**, so the HEART must be able to tell a request from the pendant apart from one over the network. In the simulator, the pendant is a Unix socket (`heart.sock`, mode 600) and a key file (`pendant.press`). On a real robot it is a socket only the pendant's process can open, or a reclaim button wired to the HEART's computer.

---

## Step 2: Give the robot an identity

The HEART serves a Card at `/.well-known/heart-card.json`. Its public part:

```json
{ "system": { "id": "com.example.amr.tote-mover", "name": "Example tote-moving robot", "version": "1.0.0" },
  "featureSet": "basic", "bindings": ["http-server"], "pulse": { "intervalSec": 30 },
  "modules": ["properties", "authority", "control", "safety"],
  "shares": { "pulse": "public", "arrhythmia": "public", "property": "private", "rhythm": "private",
              "action": "internal", "control": "public", "authority": "public", "safety": "public" },
  "limits": { "minLeaseSec": 0.5, "maxLeaseSec": 1, "maxValidSec": 2, "armWindowSec": 30 },
  "autonomy": { "level": 1 }, "template": "heart/embeddedstandard/python/v1.2611.2" }
```

With the owner's or an operator's key, two internal parts are added: the capabilities (Step 6) and the control table:

```json
"authority": { "kinds": ["local", "remote", "fleet", "autonomy"],
               "onLinkLoss": { "remote": "hold", "fleet": "stop", "autonomy": "return-home" } }
```

The system ID names the product, never the site or the customer. The device ID used by HEART Hub (Step 9) is random.

---

## Step 3: List what the robot knows, and how private each item is

A warehouse robot sees people at work. Its scanner knows where and when each worker walked near it, which is workplace monitoring in most countries' law. Decide every value's privacy level **before** writing code.

| Value | Source | Privacy | Why |
|---|---|---|---|
| Healthy or not; open fault codes | Derived by HEART | `public` | The only things HEART Hub ever receives (Step 9) |
| Whether control is held, by which **kind** of holder, and whether by lease | HEART | `public` | A person walking up to the robot, or a monitor, must be able to see that it is under remote control (Part 6, Section 9.2, rule 7) |
| Battery percentage and status | Battery | `public` | Harmless |
| **Who** holds control (principal), the lease ID, its length and end, the link-loss policy, an open handover, the last loss and what the controller did | HEART | `internal` | For the owner and the operators. A lease ID is what the holder renews with |
| Mode, zone, position, heading, speed and speed limit, scanner field, localisation disagreement, wheel currents, stall, Wi-Fi, odometer | Controller | `internal` | The robot's state and the site's layout, for the owner, operators and a repairer |
| Orders waiting, the current order, orders done | Order software | `internal` | Business data |
| Whether the robot is stopped by anything | Safety system, HEART | `public` | A person near the robot may need to know |
| The safety state: emergency stop, protective stop and its source, limits in force, stop category; the last stop HEART asked for, who asked and what the controller said | Safety system, HEART | `internal` | For the owner and the operators |
| Lift height | Controller | `internal` | The robot's state |
| Distance to the nearest person; people within 3 m; the scanner's sightings (person near, protective stop, clear) | Safety scanner | `private` | Where and when a worker walked. The lift's precondition reads it; nobody else needs it |
| Every claim and command (Actions), who approved it, what an armed one would send, until when it was valid, its stages | HEART | `internal`, arguments `private` | Who asked for what |
| Whether the robot is on a mission, and how it went (the mission's `status`) | HEART | `public` | Like whether control is held: anyone near the robot may need to know it is working through a plan |
| The mission's plan: steps, places, heights, triggers, the twin's predictions, `endsBy`, the step it is on, why it ended | HEART | `internal` | The plan and the site's layout, for the owner and the operators |
| The machine modules' public fields: motion `state` and `mode`, zones `breached`, localisation `state`, power `mode`, recorder `recording`, operator `present`, permits `lockedOut` | Controller, HEART | `public` | Whether the robot moves, is somewhere it must not be, knows where it is, is locked out: anyone near it may need to know |
| Pose, goal, limits, places; zones and their shapes; maps; the forks; the battery, budget, draw and loads; the black box's frozen stretches; the lockouts and tags; temperature, humidity, floor | Controller, HEART | `internal` | The robot's state and the site's layout |
| Who is signed in at the pendant (badge, qualifications); who placed a lockout | Pendant, HEART | `private` | Everything about a person is private |
| The front camera (a stream that may show people, not blurred on the robot) | Camera | `private`, and never sent to a monitor site | A video of workers is workplace monitoring. A camera that blurred people on the robot (`redaction: on-device`) could be `internal` |
| The black box export | Controller, through the Valve | `internal` without the scanner's sightings; `private` with them | What happened, for the owner and an investigator |
| A person's qualifications (`forklift`) | The owner's login service | **not served**: carried in each person's token | Checked, never shown |
| Workers' names and badges; customers on the orders | Warehouse systems | **not on the robot's HEART** | It does not need them, so it never has them |

Note what is **not** an alert: a person in the aisle is a fact the scanner handles, not a fault of the robot. It is a private event, and it never becomes a public alert. The pacemaker case study made the same split for a patient's rhythm (Guide 4, Step 3).

---

## Step 4: Say what "doing its main job" means

The main job of this robot is: **it can carry orders**: drive, pick and deliver. The HEART checks this from the controller's values:

```python
def main_job_problem(robot):
    """CHANGE: None while the robot can carry orders, else what is wrong, in plain words."""
    if robot.battery <= 5:
        return "The battery is nearly empty: the robot cannot carry orders until it is charged or swapped."
    if robot.stall_latched and robot.stalled_for >= 120:
        return "A drive wheel has been stalled for over two minutes: the robot cannot move at all."
    return None
```

Not holding control is **not** a failure of the main job. A robot waiting for a holder is idle, not broken.

---

## Step 5: The faults it recognises

Every alert carries a fault code from Part 3, Section 5.4, so the robot, the fleet dashboard and any monitor site read it the same way. Each code below is in that list.

| What happens | Fault code | Severity | Status of the system |
|---|---|---|---|
| The battery is empty, a wheel stalled for over two minutes, or a wheel encoder gives no reading | `system.main-function-lost` | critical | failing |
| Battery below 20 % (resolved at 22 %) | `power.battery-low` | warning | degraded |
| A drive wheel draws high current and does not turn; the controller cut the motors | `actuators.stalled` | error | degraded |
| The laser scan match and the wheel odometry disagree by more than 0.5 m | `sensors.disagree` | warning | degraded |
| The robot's Wi-Fi is down | `connectivity.link-lost` | warning | degraded |
| A wheel encoder gives no reading (a broken cable); the controller creeps | `sensors.no-reading` | error | degraded |
| A control lease ran out without a renewal, or Stop ended the robot's own control, and the link-loss policy ran | `connectivity.control-lost` | warning | degraded |
| A mission ended without finishing: a step failed with `abort`, it reached its `endsBy`, or a person aborted it | `system.mission-failed` | warning | degraded |
| The robot is inside a no-go zone (it was pushed there by hand: the controller keeps out of one itself) | `system.zone-breach` | warning | degraded |
| The scan match has lost the robot (it was moved without its drive) | `sensors.localization-lost` | error | degraded |
| The robot draws more than its 700 W budget (the battery heater in the cold store) | `power.budget-exceeded` | warning | degraded |
| The controller entered survival mode (a nearly empty battery) | `power.survival` | error | degraded |
| The robot silent for three Pulse intervals | `system.flatline` | | raised by HEART Hub |

A condition must hold for 5 seconds before it is raised, because one odd reading is not a fault. `connectivity.control-lost` is the exception: it is raised the moment a lease ends, because the robot has already acted on it. It resolves when someone takes control again.

Stop requests, a pressed emergency stop and arming a command are **events**, not faults: `system.safety.stop-requested`, `system.safety.released`, `tending.action.armed`, `tending.action.arm-expired` (Part 3, Section 5.8). They never raise an alert. The safety system doing its job is not a fault. A mission's progress is events too: `tending.mission.started`, `.step`, `.paused`, `.resumed`, `.aborted`, `.completed`. Only a mission that ends unfinished is a fault. One that met a failed step and followed its plan B to the end (`onFailure: branch`) completed. A lockout placed or removed, a zone changed and the black box frozen are events too: `system.permit.placed`, `system.permit.removed`, `system.zone.changed`, `system.recorder.frozen`. A lockout is people working safely, not a fault.

The thresholds here are illustrations. A real product takes them from its own controller and battery specifications. In the simulator, the controller's own reactions (cut the motors on a stall, creep at 0.3 m/s when the localisation is unsure) are product behaviour: HEART only reports them.

---

## Step 6: Who is in control

This is the heart of the case study. The robot has the `authority` module: at most **one control holder** at a time.

| Holder | Who, in this robot | How long | When the lease runs out |
|---|---|---|---|
| `local` | A person at the robot, on its pendant | Until they release it, or another person there takes it | (no lease) |
| `remote` | A person in the control room, teleoperating | A lease of 0.5 s, renewed every 0.2 s | `hold`: stop and keep position |
| `fleet` | A fleet manager (a `peer`) | A lease | `stop` |
| `autonomy` | The robot's own order software (initiator `rule`) | A lease of 1 s, renewed every 0.25 s | `return-home`: drive back to the dock |

**What needs control.** The two commands that move the robot, `robot.drive` (teleoperation: a direction and a speed) and `robot.goto` (to the dock, the pack station or an aisle), are `physical` and marked `needsAuthority: true`. A request from anyone but the holder is refused with `409 not-control-holder` **first, before anyone is asked to approve it**, and checked again just before it runs, so a command approved under one holder never runs under another, or after its lease ended.

**Taking control is a decision.** A `remote`, `fleet` or `autonomy` claim is `destructive`, so a person approves it with proof of presence. That includes the robot's own order software: the robot never gives itself control. A claim succeeds only when nobody holds control, or when the holder offered it to exactly this claimer (**handover**). `leaseSec` must be within the Card's limits, 0.5 to 60 s, or the claim gets `422 out-of-range`. Renew, handover, release and reclaim need no approval.

**Leases run out by themselves.** The lease is counted on the HEART's own monotonic clock, from when the claim or renewal arrived. HEART never extends one. When a lease ends without renewal, the HEART at once asks the controller for the Card's policy for that kind, raises `connectivity.control-lost`, and records `system.authority.lease-expired`. Afterwards nobody holds control until someone claims it again, and a command that arrives late, however long it was on its way, is refused.

**The person at the robot always wins.** On the pendant, `POST /heart/v1/authority/reclaim` (or the pendant's key) takes control as `local` at once, from any holder, without the old holder's link-loss policy: the person there is now in charge. From anywhere else, a reclaim answers `403 capability-not-allowed`, and nobody elsewhere can take control from them.

**Everyone can see it.** `GET /heart/v1/authority` says publicly whether control is held, by which kind, and whether by lease. Who holds it, the lease and the policy need a key.

A teleoperation session, as the simulator stages it:

```
order runner holds (autonomy) ──handover offer──► operator claims remote, 0.5 s ──(a person confirms)──► operator holds
operator renews every 0.2 s, drives about once a second
Wi-Fi fails ──► no renewal arrives ──► 0.5 s later: lease ends ──► controller holds position
                                                                  ├► connectivity.control-lost
                                                                  └► system.authority.lease-expired (hold)
Wi-Fi back ──► the operator's delayed drive command arrives, valid 2 s and long past ──► 409 expired
           ──► a fresh drive command ──► 409 not-control-holder
shift lead at the robot ──► pendant reclaim (local) ──► control-lost resolved ──► release ──► order runner claims again
```

**A real robot needs more than the simulator shows.** Its controller has its own command timeout (a teleoperated robot stops by itself when commands stop coming); the lease is about who is in control, not a replacement for that. Remote operators use key-bound tokens over TLS. The reclaim button is wired to the HEART's computer, and the link-loss policy reaches the controller over a path that does not need the network.

---

## Step 7: Commands, approvals, hazardous commands and Stop

| Request | From | What happens |
|---|---|---|
| `robot.drive` up to 1.0 m/s, nobody within 3 m | The remote holder | Runs at once: the owner approved a **human envelope** once, at commissioning (API Standard 6.3), so a person's own drive command within it needs no fresh proof |
| `robot.drive` with a person within 3 m | The holder | **Hazardous**: a person approves it, which arms it, and then fires it. No envelope covers it |
| `robot.lift` | The holder, never the order software | **Hazardous**: two people with the `forklift` qualification approve, which arms it; the second fires it |
| `robot.drive` above 1.0 m/s, `robot.goto` | The remote holder | Waits for a person's proof of presence (`202`); checked for control again when approved |
| `robot.drive`, `robot.goto` | The pendant (local holder) | Run at once: the person is at the robot, holding its enabling switch |
| Any motion command | Anyone else | `409 not-control-holder`, before any approval |
| A claim | As in Step 6 | `local` at once; others wait for a person |
| Stop, `POST /heart/v1/tending/stop` | The owner, an operator, the pendant | At once, whoever holds control: automatic action stops, waiting and armed Actions are cancelled, and the robot's own (`autonomy`) lease ends with its policy, **return-home** |
| A stop request, `POST /heart/v1/safety/stop` | Anyone with a key, the pendant | At once, with no approval and no control: the controller is asked to stop, category 0, 1 or 2 |
| Releasing that stop, `POST /heart/v1/safety/release` | A person | **Hazardous**: another person approves, which arms it, and fires it. Refused while the emergency stop or the scanner's protective stop holds the robot |
| Start again, `PUT /heart/v1/tending/autonomy` | A person | Destructive: waits for a person. Until then the order software's claims, and starting or resuming a mission, get `409 autonomy-stopped` |
| A mission, `POST /heart/v1/missions` | The order software, or a person | Checked whole first; then one destructive Action for the whole plan waits for a person |
| A mission's `pause`, `abort` | Anyone with a key | At once, no approval: they only make the robot safer |
| A mission's `start`, `skip`, and `resume` soon after a pause | Anyone with a key | A write: at once. `resume` after `resumeWithinSec` is destructive and waits for a person |
| A goal, `POST /heart/v1/motion/goal` (a place, a pose or waypoints), `/motion/home`, `/power/dock` | The holder | Like `robot.goto`: control, `Heart-Valid-Until`, the controller's guard; from the network a person confirms. A goal in a no-go zone: `409 guard-failed` |
| `POST /heart/v1/motion/hold` | Anyone with a key, the pendant | At once: no approval, no control, even during a lockout |
| `PUT /heart/v1/motion/limits` | A person | Lowering a limit: a physical write, a person confirms. Raising one: **destructive** |
| `PUT /heart/v1/zones/{id}` | A person | Adding a no-go or speed zone, or lowering a zone's speed: a write, at once. Raising its speed, another shape or kind, inactive, or `DELETE`: **destructive**. The scanner's own people zone: `409 conflict` |
| `PUT /heart/v1/power/mode` | A person | A physical write: a person confirms |
| `POST /heart/v1/permits` | Anyone with a key, the pendant | A lockout or tag, at once, no approval. While a lockout is in place, every physical request answers `409 locked-out` |
| `DELETE /heart/v1/permits/{id}` | Only the person who placed it | **Hazardous**: their own proof arms it, and they fire it. Anyone else: `403`. The key switch on the robot: `409 conflict`, never through HEART |
| `POST /heart/v1/recorder/freeze` | Anyone with a key, the pendant | At once, no approval |
| Anything else (a property, the scanner, the emergency stop, maps, the forks, loads) | Anyone | `403 capability-not-allowed`: set in the robot, not through HEART |

The controller has the last word: it refuses motion with an empty battery or a stalled wheel (`409 guard-failed`), and the scanner limits every motion whatever was approved.

Every command that moves the robot must also say **until when it is valid** (next section): without that, `400 invalid-request`.

**Stop is not the emergency stop.** Stop stops *automatic action*: the order software loses control and the robot goes home under its planned policy, and a running mission pauses. It does not cut power. The red emergency stop button on the robot is part of its certified safety system, wired to safe torque off, and has nothing to do with HEART.

### Hazardous commands

Some commands can hurt a person: lifting a pallet over someone's head, or driving towards a worker. The standard gives them a fourth risk class, **`hazardous`** (Part 6, Section 9.3). In the Card:

```json
{ "name": "robot.lift", "risk": "hazardous", "physical": true, "needsAuthority": true,
  "preconditions": [ { "signal": "com.example.amr.tote-mover.people_in_zone", "op": "==", "value": 0 },
                     { "signal": "com.example.amr.tote-mover.speed_mps", "op": "==", "value": 0 } ],
  "approvalsRequired": 2, "requiresQualification": ["forklift"] }
{ "name": "robot.drive", "risk": "write", "physical": true, "needsAuthority": true,
  "riskWhen": [ { "when": { "signal": "com.example.amr.tote-mover.person_nearby_m", "op": "<", "value": 3 },
                  "risk": "hazardous" } ] }
```

1. **Never automatic.** The order software asking for `robot.lift` gets `403 capability-not-allowed`, and no allowlist entry or human envelope may name a hazardous target (`400 invalid-request`). It calls a person instead.
2. **Who.** Only the control holder asks. Each person who asks, approves or fires must carry `forklift` in their token's `heart_qual` claim (`403 not-qualified`). The one who asked never approves.
3. **Two people.** The first approval, with proof of presence, leaves the lift waiting and records it in `approvals`. A second, different person's approval **arms** it.
4. **Arm, then fire.** Armed, the Action shows `armedUntil` (30 seconds, the Card's `limits.armWindowSec`) and `wouldSend`, exactly what the lift controller will get. Nothing moves yet. The second approver **fires** it with `POST /heart/v1/actions/{id}/execute` and fresh proof of presence. Anyone else gets `403 capability-not-allowed`; a fire after the window, `409 arm-expired`, and nothing happens.
5. **Preconditions.** Nobody within 3 m and the robot standing still, read from the robot when it is armed and again when it is fired. A failure is `409 precondition-failed`, naming the check. A reading that cannot be read fails.
6. **Risk that rises.** `robot.drive` is `write` with nobody near, and `hazardous` while a person is within 3 m. The risk is worked out when the request arrives and again just before it is sent. A fast drive approved while the aisle was empty is refused with `409 precondition-failed` if a picker steps out before it goes. A reading that cannot be read counts as a person there.

The approvals are a second pair of eyes; the robot's own interlocks still decide. The lift controller keeps its load limits and its own checks, and the scanner still stops everything in front of a person.

### Commands that expire

A command that arrives late is dangerous: a "drive east" sent before the Wi-Fi failed, delivered when it came back, would move a robot whose situation has changed. HEART gives every command a **time limit** (API Standard 6.3 rule 7; Part 6, Section 9.5).

1. **Required on every command that needs control.** `robot.drive`, `robot.goto` and `robot.lift` carry the header `Heart-Valid-Until`, at most the Card's `limits.maxValidSec` (2 s here, the `mobile-robot` profile's limit) ahead. Without it, or further ahead: `400 invalid-request`. The remote operator's commands are valid for 2 s.
2. **Late is refused.** A request that arrives after its time answers `409 expired`, before anything else is checked, and nothing runs. The time is read again just before the command is sent, after any approval or firing: a command approved too late ends `expired`, and nothing is sent.
3. **Not before.** `Heart-Not-Before` holds a request back: one that arrives early answers `409 conflict` with `Retry-After`.
4. **The clock must be trusted.** A robot that cannot trust its clock refuses every time-limited request (`409 conflict`) and raises `connectivity.clock-unsynced`.
5. **Every Action reports its stages:** `accepted` (checked and gated), `started` (sent to the controller), and `completed` or `failed` (with the problem code), each with its time.

The two-person lift shows the cost: approved, armed and fired within 10 seconds of the request. That is hard for two people by hand. Planned work fits a mission better.

### Missions

A pallet order is a plan: go to the aisle, lift, go to the dock. The robot's order software runs it as a **mission** (API Standard 13.2 rule 26; Part 6, Section 9.5):

```json
{ "title": "ORD-0015: a pallet from aisle 3 to the dock", "endsBy": "2026-11-19T10:30:00Z",
  "simulateFirst": true, "resumeWithinSec": 300,
  "steps": [ { "id": "aisle", "capability": "robot.goto", "arguments": { "to": "aisle-3" } },
             { "id": "lift",  "capability": "robot.lift", "arguments": { "heightM": 1.6 }, "onFailure": "branch:dock" },
             { "id": "dock",  "capability": "robot.goto", "arguments": { "to": "dock" } } ] }
```

1. **Checked whole, approved once.** `POST /heart/v1/missions` checks every step first (the capability, its arguments, that the caller may use it, the triggers). Then one `destructive` Action, whose digest covers every step, waits for a person. Approving it approves the plan. The mission's `risk` is its riskiest step's: here `hazardous`.
2. **Tried on the twin first.** With `simulateFirst`, `POST /heart/v1/missions/{id}/simulate` runs the plan against the robot's **twin**, touching nothing, and shows what each step would do: how far, how long, the battery left, whether the lift's precondition holds. `start` before that answers `409 conflict`.
3. **It never gives itself more.** `start` takes `autonomy` control with a lease that ends at `endsBy`, and is never extended. Someone else holds control: `409 conflict`. At its end it gives control up.
4. **Each step still passes its checks.** When due, each step is an ordinary command checked as any other: control, the controller's guard, the risk read again, its own time limit (`validForSec`). The gate is not asked again, except for a **hazardous** step: the lift waits for its own two people, arming and firing, and the mission waits with it.
5. **When a step fails**, the mission follows its `onFailure`: `abort` (the default), `skip`, `hold` (pause for a person), `safe-mode` or `branch:<step>`. A picker who walks in fails the lift's precondition; with `branch:dock` the robot goes back without the pallet.
6. **Stop and the person at the robot pause it.** So do `pause` and `abort`, with no approval. A quick `resume`, within `resumeWithinSec`, is a write; after a longer pause the situation may have changed, so resuming is destructive and needs a new approval.
7. **It survives a restart.** The mission is saved: after a restart of the HEART it takes control again and goes on from its step.
8. **Unfinished is a fault.** A mission that ends without finishing raises `system.mission-failed`.

### Machine modules

The robot answers the ten standard machine modules it has (API Standard 13.2 rule 27; Part 6, Section 9.6), so "go home" or "is it locked out?" means the same on every machine. Each `GET` answers with the robot's own values; the public view holds only the public fields.

1. **Goals, not trajectories.** `POST /heart/v1/motion/goal` with `{"place": "aisle-3"}` asks the controller to go there; it plans the path. `home` and `power/dock` go to the dock. They need control and `Heart-Valid-Until`, like `robot.goto`, which still works. `hold` lowers risk: it needs no approval and no control, and passes even during a lockout. This robot has no teach mode, so `jog` answers `403`.
2. **Loosening is always the bigger decision.** A speed zone in a busy aisle, or a no-go zone round a spill, runs at once: it can only make the robot slower or keep it out. Raising that zone's speed, making it inactive or removing it, and raising a speed limit, are `destructive` and wait for a person. The zone the safety scanner keeps round the robot while someone is near (`source: machine`) is never changed through HEART.
3. **A lockout stops everything physical.** Before working on a wheel, a technician holds the robot and places a lockout (`POST /heart/v1/permits`, no approval). Until they remove it, every physical request answers `409 locked-out` before anyone is asked, and again just before it would be sent: from the holder, the shift lead, the pendant, a mission's step and the order software. Only the technician removes it, and that is `hazardous`: their own proof arms it, and they fire it. The **key switch** on the robot is a lock on the machine itself: HEART reports it as a `physical` permit and can never remove it.
4. **The black box keeps what happened.** The controller records one sample a second for 10 minutes. It is frozen by itself on a critical alert and on a stop request, and a person may freeze it with no approval (`system.recorder.frozen`). `GET /heart/v1/recorder/export` passes the Valve: an internal key gets it without the scanner's sightings of people, the owner with them. Nothing erases it through HEART.
5. **Power.** The robot reports its battery, its 700 W budget, what it draws and its loads. In the cold store its battery heater takes it over budget (`power.budget-exceeded`); **eco** mode (a physical write) caps the speed, dims the lights and turns the heater down.
6. **People in the data.** The front camera is a stream that may show people (`stream: true`, `mayShowPeople: true`). It does not blur them on the robot (`redaction: none`), so it is `private`, and it is never sent to a monitor site. Who is signed in at the pendant (`operator`) and who placed a lockout are private too.

### Stop requests and the safety state

With the `safety` module (Part 6, Section 9.4), the HEART shows the robot's own safety state and passes on requests to stop.

1. **The state.** `GET /heart/v1/safety` says publicly whether the robot is stopped by anything. With a key: the emergency stop, the protective stop and what raised it (the safety scanner), the safety-rated limits in force, the stop category, the last stop HEART asked for, and a note that **HEART's stop request is not a safety function**. HEART reports these values; the robot sets them.
2. **Anyone entitled may ask to stop.** `POST /heart/v1/safety/stop` with category 0 (cut power at once), 1 (brake, then cut power) or 2 (brake, keep power). No approval, no control of the robot, no Action. It is passed on even when the robot is failing and while automatic action is stopped. The answer is the safety state after the controller answered, with what it did, and `system.safety.stop-requested` is recorded. The controller may refuse or delay it.
3. **Releasing is hazardous.** `POST /heart/v1/safety/release` releases only a stop HEART asked for: a person approves, which arms it, and fires it.
4. **HEART never releases the safety system's own stops.** While the emergency stop is pressed, or the scanner's protective stop is in force, a release answers `409 conflict`. They are reset at the robot, by its own key.

**What is simulated.** The proof of presence is a file: `button.press` (the robot's button, `presenceMethod: device-button`) for a person's own claim, fast drive or mission; `app.approve` with the Action's digest (the HEART app, `webauthn`) for the order runner's claims and plans, which are not a person's own request, so the button never approves them (Part 6, HC 6.3.6(2)(d)); and `presence.press` with a person's name for a hazardous command, so that two approvals come from two people (a passkey tap on their own device, `webauthn`). A real robot uses passkeys on each person's own device. A key with its qualifications stands for a login token with `heart_qual`. The pendant is a Unix socket and a file. The emergency stop is `estop.press` and `estop.release`, the key switch is `keyswitch.lock`, and a person near the robot is `person.at`. The remote operator, the shift lead, the warehouse manager and the pickers are scripted in the staged scenarios. The twin is a copy of the robot's position, battery and lift with the controller's path rule.

---

## Step 8: Tell a person

Autonomy Level A1 needs an escalation route chosen by the owner. For a warehouse robot:

1. **The shift lead's handheld**, or the fleet dashboard: every alert, with its plain-language explanation.
2. **Locally, with no network**: the robot's status light and its screen, so a person walking past sees it.

Change `escalate()` to use them. HEART Hub (Step 9) adds one more: an email when the robot goes silent.

---

## Step 9: Register and watch it on HEART Hub

1. **First start.** The HEART makes a random device ID, claim code and key, keeps them, and shows the claim code only on the robot (its screen, or a label inside its cover).
2. **Sign in** at `https://heartcortex.ai/login` with an email address. A 6-digit code arrives; there are no passwords.
3. **Register** at `https://heartcortex.ai/register?id=<device ID>` with the claim code.
4. **Watch** at `https://heartcortex.ai/device/<device ID>`: status and alerts, private until shared.
5. **Silence.** If no report arrives for three Pulse intervals, the page shows a Flatline and the owner gets one email.

Only the public Pulse and public alerts are sent, and the site keeps only the status, timing and fault codes. A lost control lease reaches it as `connectivity.control-lost`, an unfinished mission as `system.mission-failed`, and nothing else: never who held control, a position, an order, a mission's plan, a sighting of a person, the safety state, a stop request or a lift. A site operator may prefer to run its **own** monitor site (the code is open, in `heart-monitor/`, or `ownMonitorServer/`).

---

## Step 10: Try it with the simulator

```sh
python3 warehouseRobotSimulator/warehouseRobotSimulator.py --scenario all --speed 5
```

It prints a device ID and claim code; register them as in Step 9. In about five minutes it stages each fault in turn: an old battery, a strap in a wheel, confused localisation, a fast drive refused because a picker walked in, a teleoperation session with a Wi-Fi failure, a delayed command refused as expired and a pendant reclaim, a two-person pallet lift whose first fire comes too late, an emergency stop HEART cannot release, a person in the aisle, a broken encoder cable with a stop request while the robot is failing and its release, and Stop. Then three pallet orders run as missions: one approved once and carried out, its lift armed and fired by two people; one whose lift fails because a picker walked in, so it branches back to the dock; and one paused by Stop and by the pendant, resumed quickly and late, held when its lift fails, and aborted. Then the machine modules: the cold store takes the robot over its power budget until eco mode brings it back; a speed zone is added in a busy aisle at once, and raising it waits for a person; and a technician changes a wheel under a lockout, while every physical request is refused, the robot is pushed by hand into the fire-exit lane and loses its localisation, and only the technician removes the lockout, by arm and fire. Each is put right a little later, so you can watch alerts open, escalate and resolve.

You can also be the remote operator, the shift lead, the warehouse manager and the person at the robot yourself, with `curl`: claim, renew, drive with a time limit, stop renewing, reclaim on the pendant, lift a pallet with two people, run a mission, ask the robot to stop and release it, add a zone, place and remove a lockout, freeze and export the black box. The commands are in [`warehouseRobotSimulator/README.md`](../warehouseRobotSimulator/README.md), Section 5.

| In the simulator | In a real robot |
|---|---|
| A 40 m × 32 m floor, eight aisles, no racks as obstacles | The real map, with the controller's own planner |
| A controller that keeps the last teleoperation command until told otherwise | A controller with its own command timeout as well |
| The scanner as a distance to one person | A certified safety laser scanner with protective and warning fields |
| `button.press` and `presence.press` as proof of presence | Passkeys (WebAuthn) on each person's own device |
| A key with a list of qualifications | A login token with the `heart_qual` claim, set by the owner's login service |
| `estop.press` and `estop.release` | A certified emergency stop, reset at the robot with a key |
| A lift that moves at a steady speed | A lift controller with its own load limits and interlocks |
| `heart.sock` and `pendant.press` as the pendant | A pendant with an enabling switch and a reclaim key, wired to the robot |
| The link-loss policy as a function call | `heartd` writing the policy to a file or pin the controller watches |
| A twin that copies position, battery and lift | A simulation or digital twin of the robot and its site, run by `heartd`'s `[mission]` `twin_command` |
| A clock the simulator trusts | A clock kept in time (NTP or PTP); without it, time-limited commands are refused |
| `keyswitch.lock` as the key switch; a lockout from a key | A lockable key switch on the robot, and each technician's own padlock and token |
| A black box in memory | A tamper-evident recorder kept through power loss |
| A camera property with no video | A real camera, and a decision whether to blur people on the robot |

---

## Step 11: Test it, rate it and claim only what passed

1. Run the simulator's end-to-end test, `python3 warehouseRobotSimulator/test_e2e.py`. It is the operator, the shift lead, the warehouse manager, a picker and the person at the robot: it checks every rule of Step 6, including that the robot holds within one lease (0.5 s plus at most 0.2 s) when renewals stop, every rule of Step 7 for hazardous commands, stop requests, commands that expire, missions (a restart in the middle of one too) and the machine modules (a lockout, zones, limits, power, the black box, the camera), and every fault of Step 5 on HEART Hub.
2. On a real robot, run `heartd`'s own tests (`heart-core-rs/conformance/authority.py` and `mission.py`), the HEART-Rating client (`heart-rating/client/heart_rating.py`), and the hands-on tests of Part 9: pull the operator's network, press the reclaim key, press Stop, send a stop request of each category, arm a lift and let the window run out, walk into the zone between arming and firing, press the emergency stop and try to release it through HEART, delay a command past its time, pause and restart a mission, place a lockout and try to move the robot (P6-LOCKOUT), widen a zone, freeze the black box, cause each fault.
3. Publish a **Declaration** with every result, including the measured time from the last renewal to the controller holding.
4. Claim **HEART Basic, Autonomy Level A1**, with the `authority`, `control`, `safety` and `mission` modules and the machine modules `motion`, `zones`, `maps`, `tools`, `power`, `recorder`, `operator`, `permits` and `environment`.

**Why A1.** HEART here notices, explains and tells a person; it never fixes a fault by itself. The order software holding control is the product doing its main job, under a lease a person approved, not HEART acting on a problem. A mission is a plan a person approved; HEART only carries it out, step by step, and stops at each check.

| Level | Fits a warehouse robot? |
|---|---|
| **A1** (notices and tells a person) | Yes: this guide |
| **A2** (says why, with a confidence) | Yes, at HEART Connected: "the scan match drifted 0.8 m in aisle 5, where shrink-wrapped pallets were put down an hour ago: likely reflective goods, confidence medium" |
| **A3** (suggests a fix, a person approves) | Yes, at HEART Full: "lower the speed in aisle 5 to 0.5 m/s until the pallets are moved", carried out after the shift lead approves |
| **A4** (fixes known problems by adopted Playbooks) | Only for non-physical fixes (restart the Wi-Fi radio, re-sync the map), each adopted by a person with an allowlist entry. Moving the robot is physical, so it always needs a person |
| **A5** (works out new fixes, with the `ai` and `evolving` modules) | Not for anything that moves the robot. An AI's physical Action is always destructive and waits for a person |

HEART conformance says nothing about machine safety. The robot still needs its own: for example ISO 3691-4 for driverless industrial trucks, ISO 13849 or IEC 62061 for its safety functions, and the machinery rules of each market.

---

## What the case study shows

- **One answer to "who is driving?"** One holder at a time, a lease for anyone who is not standing at the robot, and every motion command checked against the holder before anyone is asked to approve it.
- **Silence is planned for.** A lease that is not renewed ends by itself, and the robot does what its Card said it would: hold for a remote operator, return home for its own software. A command that arrives late is refused: every command says until when it is good, a few seconds ahead.
- **The person at the machine always wins.** Nobody elsewhere can take control from them, and they can take it from anyone at once.
- **The robot never gives itself control.** Even its own order software needs a person's approval to hold it, and Stop takes it away.
- **What can hurt a person is never one click.** A hazardous command is never automatic, is armed by people who prove they are there, waits only a short window, and is fired only while nobody is in the way. A command that was safe when approved is refused if a person walks in before it is sent.
- **A plan is approved once, and checked at every step.** A mission is tried on the twin, holds control only until its stated end, waits for people at every hazardous step, follows its plan B when a step fails, and pauses for Stop or a person at the robot.
- **Anyone may ask the robot to stop.** No approval and no control are needed, however unwell it is. Starting again is the careful part.
- **A person working on the machine is never moved by it.** A lockout refuses everything physical, from anyone and anything, until the person who placed it removes it; a lock on the robot itself never moves through HEART. Loosening a zone or a limit always waits for a person.
- **HEART is never the safety system.** The scanner stops the robot in front of a person whatever HEART says, HEART can never release the emergency stop, and the scanner's sightings of people stay private.
