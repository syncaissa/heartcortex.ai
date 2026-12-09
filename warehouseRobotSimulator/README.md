# Warehouse robot simulator: a HEART-embedded system you can run and watch

**A demonstration only.** It simulates a warehouse, a small autonomous mobile robot, the people around it, a remote operator and the robot's HEART. There is no robot and no warehouse. It is not safety equipment and must never be connected to a real machine.

One Python file, `warehouseRobotSimulator.py`, with only the standard library. Run it, register it on [HEART Hub](https://heartcortex.ai/monitor) with the code it prints, and watch its health on your own private page while the robot carries totes from the shelves to the pack station, runs low on battery, gets a strap caught in a wheel, loses track of where it is, is driven by hand from a control room, loses its Wi-Fi, lifts a pallet with two people's approval, has its emergency stop pressed, meets a person in an aisle, is asked to stop while it is failing, is stopped, fetches pallets on missions that a person approves once, goes over its power budget in the cold store, slows down in a busy aisle, and has a wheel changed under a lockout.

It teaches one lesson above all: **a machine that moves needs one answer to "who is driving?"** (control authority, API Standard 13.2 rule 24, Part 6 Section 9.2). At most one holder controls the robot. Commands that move it come only from that holder; anyone else is refused before anyone is asked to approve. Remote and automatic control are **leases** that run out by themselves, and when one runs out the robot does what its Card said it would do: **hold** for a remote operator, **return home** for its own order runner. A **person at the robot always wins**: its pendant takes control at once from anyone.

The second lesson: **some commands can hurt a person, and are never carried out in one step** (hazardous commands, API Standard 6.3 rule 6, Part 6 Section 9.3). Lifting a pallet is `hazardous`: nothing automatic may ask for it, two different people with the `forklift` qualification approve it with proof of presence, which **arms** it for 30 seconds, and the second of them **fires** it. Nobody may be near and the robot must stand still, checked when it is armed and again when it is fired. Driving becomes hazardous while a person is within 3 m.

The third lesson: **a command is only good for a few seconds, and a plan is approved once** (commands that expire and missions, API Standard 6.3 rules 7 and 8 and 13.2 rule 26, Part 6 Section 9.5). Every command that moves the robot says until when it is valid, at most 2 seconds ahead (a hazardous one may add its 30-second arm window); one that arrives later, or is approved later, is refused and nothing moves. A pallet order is a **mission**: go to the aisle, lift, go to the dock. A person approves the whole plan once, the robot's twin predicts each step first, and the mission holds control until its stated end. Each step still passes its own checks, and the lift still waits for its own two people. Stop and a person at the robot pause it at once.

The fourth lesson: **a machine has standard parts, and loosening is always the bigger decision** (the machine modules, API Standard 13.2 rule 27, Part 6 Section 9.6). The robot answers `motion`, `zones`, `maps`, `tools`, `power`, `recorder`, `operator`, `permits` and `environment` with its own values. A goal names a place, and the controller plans the path. Adding a speed zone runs at once; raising it waits for a person. A technician's **lockout** refuses every physical request, from anyone and anything, until that technician removes it by arm and fire. The **black box** freezes itself after a critical alert or a stop request, and is never erased through HEART. The front camera may show people, so it is private and never leaves the robot.

It also keeps the old lesson: **HEART is never the safety system.** The robot's own safety scanner slows and stops it when a person is near, whatever HEART or the control holder says. HEART only reads it. Anyone with a key may **ask** the robot to stop (the `safety` module, 13.2 rule 25), with no approval and no control, however unwell it is. But the emergency stop and the scanner's protective stop are released only at the robot, never through HEART.

**Profile: mobile-robot.** The robot claims the HEART-CORTEX `mobile-robot` product profile (Part 8, Section 4) and meets it in full. Its Card says `profiles: ["mobile-robot"]` and lists every module the profile requires: `authority`, `safety`, `motion`, `zones` and `permits`. Its limits stay within the profile's: a control lease of at most 1 second (`maxLeaseSec`), `Heart-Valid-Until` at most 2 seconds ahead (`maxValidSec`), and an arm window of at most 30 seconds (`armWindowSec`). The order runner renews its 1-second lease every 0.25 seconds, and the remote operator renews a 0.5-second lease every 0.2 seconds. A localisation reset (`POST /heart/v1/localization/reset`, VDA 5050 `initPosition`) is hazardous: a person arms it and fires it, and nothing automatic may ask for it. A stop request that names no category asks for category 1, the profile's `stopCategory`. The Card names its own link-loss policies (remote `hold`, fleet `stop`, autonomy `return-home`), as the profile allows. The robot has no `brain` module. A setting that breaks the profile, such as `--arm-window 60`, stops the simulator at start with the requirement and the value; nothing is clamped to fit. HEART is never in the robot's safety chain: the profile maps onto ISO 3691-4 and leaves its safety functions to the robot.

The case study behind it, step by step for a real product, is [`guides/Warehouse-Robot.md`](../guides/Warehouse-Robot.md).

| File | What it is |
|---|---|
| `warehouseRobotSimulator.py` | The simulator: warehouse, robot, order runner, remote operator, HEART with control authority, hazardous commands, the safety module, commands that expire, missions and the machine modules, local HEART API, HEART Hub reporting |
| `test_e2e.py` | End-to-end test: control authority, then hazardous commands and stop requests, then commands that expire and missions, then the machine modules over the local API, then the staged day against a monitor site on your own computer |
| `README.md` | This file |

---

## 1. Download and run

You need Python 3.8 or newer. Nothing to install.

```sh
python3 warehouseRobotSimulator.py --scenario all
```

It starts at once and prints its keys and the claim code:

```
  HEART Hub: register this simulated warehouse robot
    1. Sign in at https://heartcortex.ai/login with your email (a 6-digit code is sent to you).
    2. Open https://heartcortex.ai/register?id=8e2b4f1c07a9d356
    3. Enter the claim code  R3K8M-7XQBA-2PTVW-HN6DZ
    4. Watch it at https://heartcortex.ai/device/8e2b4f1c07a9d356  (private to you until you share it)

10:12:01 HEART API on http://127.0.0.1:43282/heart/v1/authority  (owner key for private views: ...)
10:12:01 Remote operator key (internal views; may claim remote control): ...
10:12:01 Shift lead key (internal views; forklift qualification): ...
10:12:01 Temporary picker key (internal views; no forklift qualification): ...
10:12:01 Pendant (the local interface, a person at the robot): curl --unix-socket heart.sock http://localhost/heart/v1/authority
10:12:01 HEART waiting    POST /heart/v1/authority/claim {"kind": "autonomy", "leaseSec": 1.0, ...}: Taking autonomy
         control of the robot is destructive. Confirm code 926F36 with proof of presence over its digest, in the
         HEART app (in this simulator: echo 926f36…(the full digest) > app.approve). The button never approves it.
```

The robot's **order runner** (its own mission software) asks at once to take control. That claim is destructive, so it waits for a person. It is not a person's own request, so the robot's button never approves it (HEART Part 6, HC 6.3.6(2)(d): `device-button` counts only on a person's own request): a person approves it in the HEART app, with a passkey over its digest. With `--scenario`, the staged shift lead approves it after 5 simulated seconds; without one, approve it yourself in the simulator's folder, with the digest the log shows:

```sh
echo <digest> > app.approve
```

Every 15 seconds it prints one line: the simulated time since start, what the robot is doing and where, who holds control, the orders, the battery, the scanner, the Wi-Fi and the HEART's status. When something goes wrong, the HEART says so:

```
10:13:14 world: (staged) the robot's Wi-Fi access point fails: nothing reaches the robot over the network
10:13:14 operator (remote): my renewals and drive commands no longer reach the robot
10:13:15 HEART warning  connectivity.control-lost: Control of the robot was lost. The remote control lease ran out
         without a renewal (a 0.5 s lease, 0.50 s after its last renewal). The robot was asked to hold: Held position
         at corridor (40.0, 0.0): stopped, brakes on, waiting for a new holder. ...
10:13:17 operator (remote): the link is back. My drive command, delayed on the way, arrives late: 409 expired
10:13:17 operator (remote): a fresh drive command -> 409 not-control-holder
```

Stop it with Ctrl-C. The device ID, claim code and key are kept in `warehouse-robot-monitor.json` (readable only by you), so the same simulated robot comes back next time. Delete that file to make a new device. Control is never saved: after a restart nobody holds it. Missions are saved, in `warehouse-robot-missions.json` (readable only by you): one that was running goes on after a restart. Delete that file to forget them.

## 2. Register it and watch it on HEART Hub

1. **Sign in.** Open `https://heartcortex.ai/login` and enter your email address. A 6-digit code arrives; type it in. There are no passwords.
2. **Register.** Open the `register?id=...` link the simulator printed, and enter the **claim code**. The claim code is the proof that you hold the device: it is shown only on the simulator's console, and the site holds only its hash.
3. **Watch.** Your device's page, `https://heartcortex.ai/device/<ID>`, shows its status (healthy, degraded or failing) and its open and recent alerts, each with the plain-language meaning of its fault code. All your devices are at `https://heartcortex.ai/devices`.
4. **Share, if you want.** The page is private until you make a share link or make it public. Sharing it shares the robot's health, never who drives it or where it is.
5. **Silence.** Stop the simulator, or wait for the staged Wi-Fi failure: the robot sends nothing while its Wi-Fi is down. After three missed Pulse intervals (90 seconds) the page shows a **Flatline**, and you get one email. The site checks for silent devices every 5 minutes, so the email can take a few minutes more.

Until you register it, the site stores nothing: the simulator's reports are answered "not registered yet" and dropped. After registering, it can take up to five minutes for the first report to arrive, or less as soon as something changes.

**What the site sees.** Only the public Pulse and public alerts, and it keeps only the status and timing and each alert's fault code, severity and times. Never who holds control, a lease, a position, an order, a mission, a sighting of a person, the safety state, a stop request or a lift. A mission that ends unfinished reaches it only as the fault code `system.mission-failed`. A lost control lease reaches it only as the fault code `connectivity.control-lost`.

**Your own monitor site.** To keep even the robot's health on your own machine, run your own HEART Hub server ([`ownMonitorServer/README.md`](../ownMonitorServer/README.md)) and point the simulator at it:

```sh
node ownMonitorServer/server.mjs &
python3 warehouseRobotSimulator/warehouseRobotSimulator.py --monitor-url http://127.0.0.1:8787 --scenario all --speed 5
```

## 3. The staged faults

With `--scenario`, each event starts at a set time, lasts a while, and is then put right, so you can watch an alert open, escalate and resolve. Times are in simulated seconds: at `--speed 1` they are real seconds. With any scenario, orders arrive every 40 to 80 seconds, so the robot is always busy. **Leases, arm windows, `Heart-Valid-Until`, a mission's `endsBy` and `resumeWithinSec` are not simulated time**: they are real seconds, at every speed. So at `--speed 5` the lift's 30 s arm window lasts 150 simulated seconds. The three mission scenarios start at their time, but each waits for the one before it to end.

| Scenario | Starts | Lasts | What you see |
|---|---|---|---|
| `lowbattery` | at once | 4 min | An old cell, starting at 21 % and losing charge by itself: `power.battery-low` (warning). The order runner drives to the charger; the alert resolves at 22 %. Then a technician swaps in a fresh battery |
| `stall` | 4 min 20 s | 1 min 40 s | A loose pallet strap is caught in the left drive wheel: it draws 9.5 A and does not turn, and the robot's controller cuts the motors after 2 s: `actuators.stalled` (error). Then a technician cuts it free |
| `localization` | 6 min 40 s | 2 min | Shrink-wrapped pallets confuse the laser scan match: it disagrees with the wheel odometry by more than 0.5 m: `sensors.disagree` (warning). The controller creeps at 0.3 m/s on its own. Then the pallets are moved |
| `walkin` | 8 min 50 s | 45 s | A pallet blocks the corridor. The order runner hands control to the remote operator, who asks to drive at 1.2 m/s: risk `write`, nobody near, valid for 2 s, so it waits for a person. Just then a picker steps out 2.5 m from the robot, and a second later the shift lead approves, inside those 2 s. Just before the command is sent, HEART reads the risk again: `robot.drive` is **hazardous** while a person is within 3 m, so it is refused with **409 precondition-failed** and nothing moves. A 0.5 m/s drive with the picker still near is hazardous too, and waits; the operator cancels it, the picker walks on, and the order runner takes control again |
| `teleop` | 10 min | 3 min 20 s | A tote fell in an aisle. The order runner **hands control over** to the remote operator. The operator's claim (a 0.5 s lease) waits for their confirmation, then they drive by hand: a renewal every 0.2 s, a drive command about once a second. Without `network`, they finish after 100 s and release; the shift lead lets the order runner take control again |
| `network` | 11 min | 1 min | The robot's Wi-Fi access point fails, while the operator drives. No renewal arrives: **within one lease (0.5 s)** the controller holds position, HEART raises `connectivity.control-lost` (warning) and records `system.authority.lease-expired`; after 5 s `connectivity.link-lost` (warning). When the Wi-Fi is back, the operator's delayed drive command arrives. It was valid for 2 s (`Heart-Valid-Until`), so it is refused with **409 expired** before anything else is checked. A fresh command gets **409 not-control-holder**, and the renewal 409 conflict. Then the shift lead walks to the robot and **reclaims** it with the pendant, which resolves `control-lost`, and releases it to the order runner |
| `lift` | 13 min 20 s | about 3 min at `--speed 5` | The order runner needs a pallet raised and asks for `robot.lift`: **403 capability-not-allowed**, a hazardous command is never automatic. It hands control to the remote operator, who asks (202). The shift lead approves (`echo lead > presence.press`): one approval, it still waits. The warehouse manager approves too (`echo owner > presence.press`): two people, so it is **armed** for 30 s, with `wouldSend`, and nothing moves yet (`tending.action.armed`). The shift lead tries to fire it: **403**, only the second approver fires. The manager is called away; the window ends (`tending.action.arm-expired`), and their fire comes too late: **409 arm-expired**. The operator asks again (valid for 32 s: 2 s, plus the 30 s arm window for a hazardous command; both approve and the manager fires within 8 simulated seconds), and the lift rises to 1.2 m. The operator gives control back |
| `estop` | 14 min 10 s | 30 s | While the lift waits, a picker hits the red **emergency stop** on the robot (`touch estop.press`): drive and lift power are cut at once (category 0). `GET /heart/v1/safety` shows `estop: true`. The shift lead asks HEART to release: **409 conflict**, an emergency stop is reset only at the robot. A technician resets it there with its key (`touch estop.release`). No alert: the safety system did its job |
| `person` | 15 min | 1 min 40 s | A picker walks towards the robot. Its **own safety scanner** slows it to 0.3 m/s at 3 m and stops it at 1 m, whoever holds control. **No alert at all**: private events `scanner.person-near`, `scanner.protective-stop`, `scanner.clear` |
| `safestop` | 16 min 50 s | 1 min | The left wheel encoder's cable breaks: `sensors.no-reading` (error), and the robot cannot carry orders safely: `system.main-function-lost` (critical), status **failing**. The controller creeps at 0.3 m/s. The shift lead, who holds no control, asks the robot to stop, **category 1**, from their handheld (`POST /heart/v1/safety/stop`): no approval, no Action, passed at once although HEART is failing. The controller brakes to a standstill and cuts power, and says so (`system.safety.stop-requested`). A technician replaces the cable. The shift lead asks to release the stop (hazardous, 202); the warehouse manager approves, which arms it, and fires it (`system.safety.released`). The order runner carries on |
| `stop` | 18 min 20 s | 1 min 55 s | The shift lead presses **Stop** (`POST /heart/v1/tending/stop`): the order runner's autonomy lease ends at once with its policy, **return-home**: the robot drives back to the dock, and `connectivity.control-lost` is raised. The order runner may not claim again (`409 autonomy-stopped`). Then the shift lead starts automatic action again (destructive, a person confirms) and lets the order runner take control |
| `mission` | 20 min 20 s | about 1 min 20 s | A pallet must go from aisle 3 to the dock. Its lift is hazardous, so the order runner runs it as a **mission**: it uploads the plan (`POST /heart/v1/missions`: go to aisle 3, lift to 1.6 m, go to the dock, `endsBy` 15 minutes ahead, `simulateFirst`). That is one destructive Action: the shift lead approves the **whole plan once**, in the HEART app over its digest (`echo <digest> > app.approve`; the button never approves the runner's request). The runner asks the **twin** to predict each step (`simulate`), gives up its own control and starts the mission, which takes `autonomy` control with a lease that ends at `endsBy`. The robot drives to the aisle without asking again. The lift step waits for its own two people: the shift lead and the warehouse manager approve, which arms it, and the manager fires it. The robot drives to the dock: `tending.mission.completed`, and the mission gives control up |
| `missionbranch` | 21 min 40 s | about 45 s | Another pallet, from aisle 2, with the lift's `onFailure: branch:dock`. While the lift step waits, a picker steps in 2 m from the robot. Both people approve, but the precondition "nobody within 3 m" fails when it would be armed: **409 precondition-failed**, the step fails, and the mission **branches** to its dock step and goes back without the pallet. It completed, so there is no fault: the order runner reports the order as not done |
| `missionpause` | 22 min 25 s | about 2 min at `--speed 5` | A pallet from aisle 6, with `onFailure: hold` and `resumeWithinSec: 10`. On the way, the shift lead presses **Stop**: the mission **pauses** (no return-home: it gives control up). They start automatic action again and **resume** it at once: a write, 200. Then a technician turns the **pendant** key: the mission pauses again. After more than 10 real seconds, resuming is **destructive**: 202, and a person approves. At the aisle a picker walks in, the lift's precondition fails, and the mission **holds** for a person. The shift lead **aborts** it: `tending.mission.aborted` and the fault `system.mission-failed` (warning) |
| `coldstore` | 24 min 20 s | about 1 min | The next orders are in the cold store, at -22 °C. Below 5 °C the robot's battery heater switches on, and it draws more than its 700 W budget: `power.budget-exceeded` (warning). The shift lead sets **eco** mode (`PUT /heart/v1/power/mode`, a physical write: 202, a person confirms): the controller caps the speed at 0.5 m/s, sheds the lights and turns the heater down, and the alert resolves. Back on the warm floor, balanced again |
| `busyaisle` | 24 min 22 s | about 45 s | A rush of pickers in aisle 5. The shift lead adds a **speed zone** there, 0.5 m/s (`PUT /heart/v1/zones/aisle-5-busy`): a write, so it runs at once (`system.zone.changed`). A picker reports a near miss, and the shift lead **freezes the black box**, with no approval (`system.recorder.frozen`). The remote operator asks to raise the zone to 1.2 m/s: loosening is **destructive**, 202, and the shift lead denies it. When the rush is over, the shift lead removes the zone (destructive) and the warehouse manager approves |
| `lockout` | 25 min 10 s, after the cold store | about 1 min 10 s | A worn wheel. A technician asks the robot to **hold** (no approval, no control) and places a **lockout** (`POST /heart/v1/permits`, no approval: `system.permit.placed`), signs in at the pendant (`operator`), and turns the **key switch** on the robot to LOCKED. The shift lead, who did not see the tag, asks the robot home: **409 locked-out**. They try to remove the lockout: **403**, only its placer may; and the key switch: **409 conflict**, never through HEART. The technician pushes the robot by hand into the fire-exit lane: its scan match loses it, `sensors.localization-lost` (error), and when it finds itself again it is in a no-go zone, `system.zone-breach` (warning). A hold from the shift lead still passes. The order runner asks to drive on: 409 locked-out, so it waits. The wheel changed, the technician pushes the robot back, turns the key back, signs out and removes the lockout: **hazardous**, armed by their own proof and fired (`system.permit.removed`). The order runner drives on |
| `all` | | | All of the above |

If the battery fell to 5 %, a wheel stayed stalled for over two minutes, or a wheel encoder gave no reading, the robot would raise `system.main-function-lost` (critical): it could not carry orders. Only `safestop` goes that far, and its critical alert and its stop request each freeze the black box. At 5 % the controller would also enter survival mode by itself: `power.survival`.

Without `--scenario`, life goes on at its own pace: an order every 1.5 to 5 minutes, a person near the robot every half hour to two hours, a Wi-Fi loss every 1 to 4 days, a stalled wheel every 3 to 10 days. There is no remote operator: you can be one (Section 5).

## 4. Options

| Option | Default | Meaning |
|---|---|---|
| `--scenario` | none | `lowbattery`, `stall`, `localization`, `walkin`, `teleop`, `network`, `lift`, `estop`, `person`, `safestop`, `stop`, `mission`, `missionbranch`, `missionpause`, `coldstore`, `busyaisle`, `lockout` (comma-separated) or `all` |
| `--speed` | 1 | Simulated seconds per real second. `--speed 5` runs the staged day in about 5 minutes. Leases, arm windows, `Heart-Valid-Until` and missions' times always count real seconds |
| `--arm-window` | 30 | Real seconds an approved hazardous Action stays armed, 5 to 30 (the Card's `limits.armWindowSec`; the `mobile-robot` profile allows at most 30, and above it the simulator does not start) |
| `--monitor-url` | `https://heartcortex.ai` | Any HEART Hub site, including your own. `http` only for `127.0.0.1` |
| `--no-monitor` | | Report to no site: local only |
| `--state-file` | `warehouse-robot-monitor.json` | Where the device ID, claim code and key are kept |
| `--missions-file` | `warehouse-robot-missions.json` | Where missions are saved, so that a running one goes on after a restart |
| `--port` | 43282 | The local HEART API (if it is taken, the simulator stops and says so; `0` for none, and then no pendant socket either) |
| `--seed` | random | Repeat the same simulated day |
| `--duration` | until Ctrl-C | Stop after this many real seconds |

## 5. The local HEART API

The simulator serves the HEART API on your own computer, as a real robot's HEART would, in two ways:

- **Over the network** (`127.0.0.1:43282`): a caller is a person somewhere else. Four keys are printed at start, one per person. The **owner key** (the warehouse manager) sees everything; the **remote operator**, **shift lead** and **temporary picker** keys see internal views. The owner, the operator and the shift lead hold the `forklift` qualification; the picker does not. A key stands for a login token, and its qualifications for the token's `heart_qual` claim.
- **On the local interface** (`heart.sock`, a Unix socket in the simulator's folder, mode 600): the robot's **pendant**. A caller there is a person at the robot. It needs no key: being able to reach it is the proof. `curl --unix-socket heart.sock http://localhost/...`

```sh
curl http://127.0.0.1:43282/.well-known/heart-card.json         # the Card (no capabilities or authority in public)
curl http://127.0.0.1:43282/heart/v1/authority                   # public: held or free, by which kind, leased or not
curl http://127.0.0.1:43282/heart/v1/pulse                       # public health
curl http://127.0.0.1:43282/heart/v1/arrhythmias                 # public alerts: codes only
curl http://127.0.0.1:43282/heart/v1/tending/autonomy            # the autonomy ceiling, and whether Stop was pressed
curl http://127.0.0.1:43282/heart/v1/safety                      # public: is the robot stopped by anything?
curl http://127.0.0.1:43282/heart/v1/missions                    # public: each mission's status only
curl http://127.0.0.1:43282/heart/v1/permits                     # public: {"lockedOut": ...} only; and motion, zones, ...
KEY=...; OP=...; LEAD=...; TEMP=...   # the owner, operator, shift lead and picker keys it printed
A="Authorization: Bearer $KEY"; O="Authorization: Bearer $OP"; L="Authorization: Bearer $LEAD"; T="Authorization: Bearer $TEMP"
V() { echo "Heart-Valid-Until: $(date -u -d "+${1:-2} seconds" +%Y-%m-%dT%H:%M:%SZ)"; }   # macOS: date -u -v+${1:-2}S ...
curl -H "$A" http://127.0.0.1:43282/heart/v1/safety              # e-stop, protective stop, limits, category, HEART's stop
curl -H "$A" http://127.0.0.1:43282/heart/v1/authority           # who holds control, the lease, until when, the policy
curl -H "$A" http://127.0.0.1:43282/heart/v1/properties          # all values: position, speed, scanner, orders, readings
curl -H "$A" http://127.0.0.1:43282/heart/v1/rhythm              # events: system.authority.*, scanner sightings
curl -H "$A" http://127.0.0.1:43282/heart/v1/actions             # every claim and command (heart.action), with stages
curl -H "$A" http://127.0.0.1:43282/heart/v1/missions            # every mission, its steps and how far it got
curl -H "$A" http://127.0.0.1:43282/heart/v1/motion              # pose, speed, goal, limits, named places
curl -H "$A" http://127.0.0.1:43282/heart/v1/custom              # the front camera's definition (owner only: private)
```

Every command that moves the robot (`robot.drive`, `robot.goto`, `robot.lift`) needs control, so it must carry `Heart-Valid-Until`, at most 2 seconds ahead (`limits.maxValidSec`); a hazardous one, such as the lift, may add the 30-second arm window. `-H "$(V)"` adds one 2 seconds ahead; `-H "$(V 32)"` 32 seconds ahead, for a lift.

### Be the remote operator

```sh
curl -H "$O" -X POST -d '{"kind":"remote","leaseSec":1,"reason":"try it"}' http://127.0.0.1:43282/heart/v1/authority/claim
         # 202: a destructive Action, awaiting a person. (409 conflict if someone else holds control.)
         # A lease of at most 1 s (the profile's maxLeaseSec): leaseSec 30 answers 422 out-of-range
LEASE=$(touch button.press; sleep 0.4; curl -s -H "$O" http://127.0.0.1:43282/heart/v1/authority \
        | python3 -c 'import json,sys; print(json.load(sys.stdin)["data"]["holder"]["lease"])')
         # a person confirmed (in the simulator's folder); you hold control for 1 s. Renew at once, and keep renewing:
while sleep 0.3; do curl -s -o /dev/null -H "$O" -X POST -d '{"lease":"'$LEASE'"}' \
        http://127.0.0.1:43282/heart/v1/authority/renew; done &
         # each renewal: 1 s more, counted from now. Stop renewing (kill %1) and the robot holds position
curl -H "$O" -H "$(V)" -X POST -d '{"arguments":{"direction":"east","speed":0.8}}' \
     http://127.0.0.1:43282/heart/v1/capabilities/robot.drive/invoke
         # 200: it drives east until the next command (speed 0 stops it)
curl -H "$A" -H "$(V)" -X POST -d '{"arguments":{"direction":"west","speed":0.5}}' \
     http://127.0.0.1:43282/heart/v1/capabilities/robot.drive/invoke
         # 409 not-control-holder: the owner is not the holder. Refused before anyone is asked
curl -H "$O" -H "$(V)" -X POST -d '{"arguments":{"direction":"east","speed":1.2}}' \
     http://127.0.0.1:43282/heart/v1/capabilities/robot.drive/invoke
         # 202: faster than the human envelope (1.0 m/s): it waits for touch button.press, within 2 s
kill %1; curl -H "$O" -X POST -d '{"lease":"'$LEASE'"}' http://127.0.0.1:43282/heart/v1/authority/release
```

Stop renewing and watch: within one lease the robot holds, `GET /heart/v1/authority` shows `lastLoss` with the policy `hold` and what the controller did, the alert `connectivity.control-lost` opens, and your next drive gets `409 not-control-holder`.

### Lift a pallet: two people, arm, then fire

Hold remote control first (above), and keep renewing it. Then, in the simulator's folder:

```sh
curl -H "$O" -H "$(V 32)" -X POST -d '{"arguments":{"heightM":1.2}}' \
     http://127.0.0.1:43282/heart/v1/capabilities/robot.lift/invoke
         # 202: hazardous, awaiting two people. Note data.id. Nothing is sent
curl -H "$A" -H "$(V)" -X POST -d '{"arguments":{"heightM":1.2}}' \
     http://127.0.0.1:43282/heart/v1/capabilities/robot.lift/invoke
         # 409 not-control-holder: only the holder may ask
ID=<data.id>
curl -H "$T" -X POST -d '{"decision":"approve"}' http://127.0.0.1:43282/heart/v1/actions/$ID/decision
         # 403 not-qualified: the picker has no forklift qualification
curl -H "$O" -X POST -d '{"decision":"approve"}' http://127.0.0.1:43282/heart/v1/actions/$ID/decision
         # 403 capability-not-allowed: the one who asked never approves
curl -H "$L" -X POST -d '{"decision":"approve"}' http://127.0.0.1:43282/heart/v1/actions/$ID/decision
         # 403 presence-required: a key alone is not a person
echo lead > presence.press      # the shift lead's proof of presence: approval 1 of 2, it still waits
echo lead > presence.press      # refused: the two approvals must come from two different people
echo owner > presence.press     # the warehouse manager's: approval 2 of 2. ARMED for 30 s; see armedUntil, wouldSend
curl -H "$A" http://127.0.0.1:43282/heart/v1/actions/$ID
curl -H "$L" -X POST -d '{}' http://127.0.0.1:43282/heart/v1/actions/$ID/execute
         # 403 capability-not-allowed: only the second approver fires
curl -H "$A" -X POST -d '{}' http://127.0.0.1:43282/heart/v1/actions/$ID/execute
         # 403 presence-required: firing needs fresh proof
echo owner > presence.press     # within 30 s: FIRED, the lift rises. After 30 s: 409 arm-expired, nothing moves
```

The lift request is valid for 32 seconds at most (2 s, plus the 30 s arm window, because it is hazardous), so by hand you must approve, arm and fire it quickly: after its `Heart-Valid-Until` the fire answers `409 expired` and nothing moves. A planned lift is easier as a step of a mission (below), which waits for its people as long as the mission may run.

To see the preconditions refuse it, put a person near the robot before the second approval, or before the fire: `echo 2 > person.at` (a person 2 m away; `echo none > person.at` sends them away). `echo unknown > person.at` makes the scanner's reading unreadable, which counts as a person there.

### Drive with a person near

```sh
curl -H "$O" -H "$(V)" -X POST -d '{"arguments":{"direction":"east","speed":1.2}}' \
     http://127.0.0.1:43282/heart/v1/capabilities/robot.drive/invoke     # 202, risk write: waits for a person
echo 2.5 > person.at; touch button.press   # a picker walks in; approved within 2 s, but refused before it is
                                           # sent: failed, precondition-failed
curl -H "$O" -H "$(V)" -X POST -d '{"arguments":{"direction":"east","speed":0.5}}' \
     http://127.0.0.1:43282/heart/v1/capabilities/robot.drive/invoke     # 202, risk hazardous: arm, then fire
echo none > person.at
```

### Ask it to stop, and release

```sh
curl -H "$L" -X POST -d '{"category":1,"reason":"check the pallet"}' http://127.0.0.1:43282/heart/v1/safety/stop
         # 200 heart.safety: heartStop.state stopped, and what the controller did. No approval, no control needed
curl -H "$L" -X POST -d '{"reason":"checked"}' http://127.0.0.1:43282/heart/v1/safety/release
         # 202: releasing is hazardous. Note data.id
echo owner > presence.press     # the warehouse manager approves: armed
echo owner > presence.press     # and fires it: heartStop.state released
touch estop.press               # the red emergency stop on the robot: category 0, power cut
curl -H "$L" -X POST -d '{}' http://127.0.0.1:43282/heart/v1/safety/release
         # 409 conflict: an emergency stop is reset only at the robot
touch estop.release             # the reset at the robot, with its key
```

`echo 0.5 > person.at` puts a person inside the scanner's protective field: `protectiveStop.active` is true, and a release answers `409 conflict` until the scanner lets go.

### Be the person at the robot

```sh
echo > pendant.press                                            # the pendant's key: reclaim, at once, from anyone
echo release > pendant.press                                    # give control up again
curl --unix-socket heart.sock -X POST http://localhost/heart/v1/authority/reclaim     # the same, on the local interface
curl --unix-socket heart.sock -H "$(V)" -X POST -d '{"arguments":{"to":"dock"}}' \
     http://localhost/heart/v1/capabilities/robot.goto/invoke    # 200: at once, from the pendant
curl --unix-socket heart.sock -X POST http://localhost/heart/v1/authority/release
curl -H "$A" -X POST http://127.0.0.1:43282/heart/v1/authority/reclaim
         # 403 capability-not-allowed: nobody elsewhere can take control from the robot
curl -H "$A" -X POST http://127.0.0.1:43282/heart/v1/tending/stop
         # Stop: ends the order runner's lease with return-home. Works whoever holds control
curl -H "$A" -X PUT -d '{"max":1}' http://127.0.0.1:43282/heart/v1/tending/autonomy
         # 202: starting again is destructive; touch button.press
```

### Commands that expire, and stages

Hold remote control first (above). Then:

```sh
curl -H "$O" -X POST -d '{"arguments":{"direction":"east","speed":0.5}}' \
     http://127.0.0.1:43282/heart/v1/capabilities/robot.drive/invoke
         # 400 invalid-request: a command that needs control must carry Heart-Valid-Until
curl -H "$O" -H "$(V 30)" -X POST -d '{"arguments":{"direction":"east","speed":0.5}}' \
     http://127.0.0.1:43282/heart/v1/capabilities/robot.drive/invoke
         # 400 invalid-request: at most 2 s ahead (the Card's limits.maxValidSec)
curl -H "$O" -H "Heart-Valid-Until: 2020-01-01T00:00:00Z" -X POST -d '{"arguments":{"direction":"east","speed":0.5}}' \
     http://127.0.0.1:43282/heart/v1/capabilities/robot.drive/invoke
         # 409 expired: it arrived after its time, and nothing ran
curl -H "$O" -H "$(V 2)" -X POST -d '{"arguments":{"direction":"east","speed":1.2}}' \
     http://127.0.0.1:43282/heart/v1/capabilities/robot.drive/invoke
         # 202: waits for a person. Wait 3 s, then:
touch button.press        # approved after its time: the Action ends expired, and nothing is sent
curl -H "$A" http://127.0.0.1:43282/heart/v1/actions          # each Action's stages: accepted, started, completed or failed
```

`Heart-Not-Before` holds a request back: one that arrives before it answers `409 conflict` with `Retry-After`. Any changing request that arrives after its `Heart-Valid-Until` answers `409 expired`, a renewal or a claim too.

### Run a mission

A mission is a plan: steps, each an ordinary command, with an `endsBy`. Anyone with a key may upload one; a person approves the whole plan once.

```sh
END=$(date -u -d '+10 minutes' +%Y-%m-%dT%H:%M:%SZ)     # macOS: date -u -v+10M +%Y-%m-%dT%H:%M:%SZ
curl -H "$O" -X POST -d '{"title":"Pallet from aisle 4","endsBy":"'$END'","simulateFirst":true,"resumeWithinSec":60,
  "steps":[{"id":"aisle","capability":"robot.goto","arguments":{"to":"aisle-4"}},
           {"id":"lift","capability":"robot.lift","arguments":{"heightM":1.2},"onFailure":"branch:dock"},
           {"id":"dock","capability":"robot.goto","arguments":{"to":"dock"}}]}' http://127.0.0.1:43282/heart/v1/missions
         # 202: one destructive Action whose digest covers every step. A bad step: 400, and nobody is asked
touch button.press        # a person approves the plan once: the mission exists, status approved
curl -H "$O" http://127.0.0.1:43282/heart/v1/missions         # note its id
M=<id>
curl -H "$O" -X POST http://127.0.0.1:43282/heart/v1/missions/$M/start
         # 409 conflict: simulateFirst. (Also 409 conflict while someone else holds control)
curl -H "$O" -X POST http://127.0.0.1:43282/heart/v1/missions/$M/simulate   # the twin: each step's expected result
curl -H "$O" -X POST http://127.0.0.1:43282/heart/v1/missions/$M/start      # 200 running: it holds autonomy control
echo lead > presence.press      # at the aisle the lift step waits for its own people: approval 1 of 2
echo owner > presence.press     # approval 2 of 2: armed
echo owner > presence.press     # fired: the lift rises, then the robot drives to the dock. completed
curl http://127.0.0.1:43282/heart/v1/missions/$M               # public: {"status": "completed"} only
```

Try the controls on a running mission: `pause` and `abort` need no approval (any key, even the picker's); `resume` within `resumeWithinSec` is a write, after it a destructive Action that waits for `touch button.press`; `skip` skips the step it is on. Stop (`POST /heart/v1/tending/stop`) and the pendant (`echo > pendant.press`) pause it at once. `echo 2 > person.at` before the lift is armed fails its precondition, and the mission follows `onFailure`. `DELETE /heart/v1/missions/$M` removes one that is not running.

### The machine modules

Each module answers `GET /heart/v1/<module>` with the robot's own values: `motion`, `zones`, `maps`, `tools`, `power`, `recorder`, `operator`, `permits`, `environment`. Without a key you get only the public fields.

```sh
for m in motion zones maps tools power recorder operator permits environment; do curl -s -H "$A" http://127.0.0.1:43282/heart/v1/$m; done
curl -H "$O" -X POST -d '{"kind":"remote","leaseSec":1}' http://127.0.0.1:43282/heart/v1/authority/claim   # then press and renew, as above
curl -H "$O" -H "$(V)" -X POST -d '{"place":"aisle-3","maxSpeed":0.8}' http://127.0.0.1:43282/heart/v1/motion/goal
         # the holder: 202, a person confirms (touch button.press); the controller plans the path
curl -H "$O" -H "$(V)" -X POST -d '{"pose":{"x":36,"y":10}}' http://127.0.0.1:43282/heart/v1/motion/goal  # 409 guard-failed: no-go
curl -H "$O" -H "$(V)" -X POST -d '{}' http://127.0.0.1:43282/heart/v1/power/dock          # to the charger
curl -H "$T" -X POST -d '{}' http://127.0.0.1:43282/heart/v1/motion/hold     # anyone: no approval, no control
curl -H "$L" -X PUT -d '{"maxSpeed":1.0}' http://127.0.0.1:43282/heart/v1/motion/limits     # lower: a write (202, a person)
curl -H "$L" -X POST -d '{}' http://127.0.0.1:43282/heart/v1/localization/reset
         # 202, hazardous (profile mobile-robot): echo owner > presence.press arms it, the same again fires it
curl -H "$L" -X PUT -d '{"maxSpeed":1.4}' http://127.0.0.1:43282/heart/v1/motion/limits     # raise: destructive (202)
Z='{"kind":"speed","maxSpeed":0.5,"shape":{"type":"Polygon","coordinates":[[[18,1.5],[22,1.5],[22,31],[18,31],[18,1.5]]]}}'
curl -H "$L" -X PUT -d "$Z" http://127.0.0.1:43282/heart/v1/zones/aisle-5-busy      # a write: 200 at once
curl -H "$L" -X PUT -d "${Z/0.5/1.2}" http://127.0.0.1:43282/heart/v1/zones/aisle-5-busy   # raise: destructive, 202
curl -H "$L" -X DELETE http://127.0.0.1:43282/heart/v1/zones/aisle-5-busy           # destructive, 202
curl -H "$A" -X PUT -d '{"kind":"no-go","shape":{"type":"Polygon","coordinates":[[[0,0],[1,0],[1,1],[0,0]]]}}' \
     http://127.0.0.1:43282/heart/v1/zones/people-scanner      # 409 conflict: the scanner keeps it
curl -H "$L" -X PUT -d '{"mode":"eco"}' http://127.0.0.1:43282/heart/v1/power/mode   # a physical write: 202, a person
X=...                                 # the technician key it printed
curl -H "Authorization: Bearer $X" -X POST -d '{"id":"loto-1","reason":"wheel change"}' http://127.0.0.1:43282/heart/v1/permits
         # a lockout: 200, no approval. Now every drive, goto, lift, goal, home, dock, limits, power mode,
         # localization reset and mission step answers 409 locked-out. Hold still passes
curl -H "$A" -X DELETE http://127.0.0.1:43282/heart/v1/permits/loto-1        # 403: only the technician
curl -H "Authorization: Bearer $X" -X DELETE http://127.0.0.1:43282/heart/v1/permits/loto-1   # hazardous: 202
echo technician > presence.press      # armed by their own proof
echo technician > presence.press      # fired: the lockout is gone
touch keyswitch.lock                  # the key switch on the robot: a physical permit, lockedOut true
curl -H "$A" -X DELETE http://127.0.0.1:43282/heart/v1/permits/key-switch    # 409 conflict: never through HEART
rm keyswitch.lock
curl --unix-socket heart.sock -X POST -d '{"id":"badge-0412","qualifications":["drive-maintenance"]}' \
     http://localhost/heart/v1/operator/sign-in                 # only at the pendant
curl -H "$T" -X POST -d '{"reason":"near miss"}' http://127.0.0.1:43282/heart/v1/recorder/freeze   # no approval
curl -H "$O" http://127.0.0.1:43282/heart/v1/recorder/export   # internal: without the scanner's sightings
curl -H "$A" "http://127.0.0.1:43282/heart/v1/recorder/export?id=freeze-1"   # the owner: all of it
curl http://127.0.0.1:43282/heart/v1/recorder/export            # 403: never public
```

### The rules it follows (API Standard 13.2 rule 24)

| Rule | In this simulator |
|---|---|
| One holder, kinds `local`, `remote`, `fleet`, `autonomy` | The Card's `authority.kinds`. `remote` is a person with a key over the network; `local` is the pendant; `autonomy` is the order runner (initiator `rule`). `fleet` is accepted only from a `peer`, and the simulator issues no peer key, so a fleet claim from a person is refused (`403`) |
| What needs control | `robot.drive`, `robot.goto` and `robot.lift` (`physical`, `needsAuthority: true`). Checked first, before any approval (`409 not-control-holder`), and again just before the command runs |
| Claim | `remote`, `fleet` and `autonomy` are leases and `destructive`: the Action waits for a person (`touch button.press` for a person's own claim; the order runner's claim in the HEART app, `echo <digest> > app.approve`). `leaseSec` 0.5 to 1 (the profile's `maxLeaseSec`; else `422 out-of-range`), required (`400`). `local` only on the pendant, at once. A claim while someone holds control: `409 conflict`, unless they offered it to you |
| Renew, handover, release | No approval. A renewal after the lease ended: `409 conflict`. A handover is offered to one named claimer, for `withinSec` (default 30, at most 300) |
| Reclaim | Only on the local interface or with the pendant key, at once, from anyone, without the old holder's link-loss policy. Over the network: `403 capability-not-allowed` |
| Expiry | Counted on the simulator's monotonic clock from when the claim or renewal arrived, checked every 10 ms. The controller applies `onLinkLoss` (remote `hold`, fleet `stop`, autonomy `return-home`), HEART raises `connectivity.control-lost` and records `system.authority.lease-expired`. The alert resolves when someone takes control again |
| Stop | Needs no control and no approval. Ends the autonomy lease at once with `return-home`, and cancels what waits or is armed. It stops automatic action; it is not a stop request to the robot (`POST /heart/v1/safety/stop`) |
| Privacy | `state`, the holder's `kind` and `leased` are `public`; the principal, lease, times, offer, policy and `lastLoss` are `internal` |

### The rules for hazardous commands and stop requests (API Standard 6.3 rule 6, 13.2 rule 25)

| Rule | In this simulator |
|---|---|
| What is hazardous | `robot.lift`, always. `robot.drive` while `person_nearby_m < 3` (its `riskWhen`); a reading that cannot be read counts as a person there. Releasing a stop HEART asked for. A localisation reset (the `mobile-robot` profile's `hazardous` list). All of them are `physical` |
| Never automatic | The order runner (initiator `rule`) asking for `robot.lift` gets `403 capability-not-allowed`. An allowlist entry or human envelope naming `robot.lift`, `POST /heart/v1/safety/release` or `POST /heart/v1/localization/reset` gets `400 invalid-request`. `robot.drive` is hazardous only with a person near: its commissioning envelope stays, but never covers a hazardous drive |
| Who may ask, approve, fire | `robot.lift` needs `forklift` (`requiresQualification`): the picker gets `403 not-qualified`. The one who asked never approves (`403 capability-not-allowed`) |
| Two people | `approvalsRequired: 2` on `robot.lift`. The first approval leaves it `awaiting-approval` with `approvals: [lead]`; the same person again is refused; a second, different person arms it |
| Arm | Approval arms it: `armed`, `armedUntil` (the Card's `limits.armWindowSec`, 30 s), and `wouldSend`, what the controller will get. Nothing is sent. `tending.action.armed` is recorded. A person at the robot (the pendant) arms their own request at once |
| Fire | `POST /heart/v1/actions/{id}/execute` with fresh proof, by the person who armed it (the second approver). Anyone else: `403 capability-not-allowed`. Too late: `409 arm-expired`, the Action ends `expired` and `tending.action.arm-expired` is recorded. `cancel` or `deny` disarms it; so does Stop |
| Preconditions | `people_in_zone == 0` and `speed_mps == 0` on `robot.lift`, read from the robot when it is armed and again when it is fired. A failure is `409 precondition-failed`, naming the check: at arming the Action ends `refused`, at firing `failed` |
| Risk read again | A drive approved as `write` is refused with `409 precondition-failed` if, just before it is sent, a person is within 3 m |
| Control | `robot.lift` needs control too: only the holder asks, and at firing the holder must still hold it |
| Stop request | `POST /heart/v1/safety/stop` with `category` 0, 1 or 2 (default 1, the profile's `stopCategory`). Any key, or the pendant. No approval, no control, no Action; passed even when HEART is degraded or failing and while automatic action is stopped. The answer is the `heart.safety` after the controller answered, and `system.safety.stop-requested` is recorded |
| Release | `POST /heart/v1/safety/release`: hazardous, arm then fire (`system.safety.released`). `409 conflict` while the e-stop or the scanner's protective stop is in force, at the request and again at firing |

### The rules for commands that expire and missions (API Standard 6.3 rules 7 and 8, 13.2 rule 26)

| Rule | In this simulator |
|---|---|
| `Heart-Valid-Until` | Required on `robot.drive`, `robot.goto` and `robot.lift` (they need control), at most `limits.maxValidSec` (2 s) ahead, or 32 s for a hazardous one (plus `armWindowSec`): otherwise `400 invalid-request`. Control is checked first. Any changing request that arrives after it: `409 expired`, nothing runs. Checked again just before the command is sent, after any approval or firing: then the Action ends `expired`. The remote operator's commands are valid for 2 s |
| `Heart-Not-Before` | A request that arrives before it: `409 conflict` with `Retry-After`. This robot has no schedules module to hold it |
| Stages | Every Action records `stages`: `accepted` when it is approved or armed (or passes at once), `started` when it is sent, `completed` or `failed` (with the problem `code`), each with its time. A refused one ends `failed` too. A mission's goto is completed when the robot is there, its lift when the lift is at its height |
| Upload | `POST /heart/v1/missions`: `title`, `steps` and `endsBy` required. Every step is checked first: the capability exists, its arguments are valid, the caller's kind may use it (the order runner is `rule`: `robot.goto` lists it; a hazardous step always waits for its own people), at most one trigger (`at`, `after`, `when`), `validForSec`, `timeoutSec`, `onFailure`. Then one `destructive` Action covering every step waits for a person. Its approval creates the mission, `approved`, with the `risk` of its riskiest step |
| Twin | `POST /heart/v1/missions/{id}/simulate` (read): the robot's twin predicts each step (distance, time in real seconds, battery, whether the lift's precondition holds now, whether it ends before `endsBy`), touching nothing. With `simulateFirst`, `start` before it: `409 conflict` |
| Control | `start` takes `autonomy` control (principal `mission:<id>`, lease = the mission's id) with a lease that ends at `endsBy` and is never renewed. Someone else holds control: `409 conflict`. Automatic action stopped: `409 autonomy-stopped`. At its end it gives control up |
| Steps | When due, each step is an Action (initiator `rule`, `mission:<id>`) that passes control, the controller's guard, the risk read again and its `validForSec`, but not the gate again. A hazardous step (the lift) waits for its own two people, arming and firing, and the mission waits with it |
| `onFailure` | `abort` (the default: the mission fails), `skip`, `hold` (it pauses for a person), `safe-mode` (the controller stops; the mission fails) or `branch:<step>` |
| Pause and resume | `pause` and `abort` need no approval. Stop and a reclaim at the robot pause it, without a link-loss policy. A paused step starts again, as a new Action, when it resumes. `resume` within `resumeWithinSec` (default 300) is a write; after it, a destructive Action that a person approves |
| Ending | `completed` when every step is done or skipped. `endsBy` reached, a step failed with `abort`, or an abort: it ends `failed` or `aborted` and raises `system.mission-failed` (warning), resolved when a later mission completes. Events `tending.mission.started`, `.step`, `.paused`, `.resumed`, `.aborted`, `.completed` |
| Saved | Missions are saved at every change. After a restart, a running one takes control again and goes on from the step it was on, or that step fails by its `onFailure` if its `validForSec` ran out meanwhile |

### The rules for machine modules (API Standard 13.2 rule 27)

| Rule | In this simulator |
|---|---|
| Views | Each `GET` answers with the robot's values: the controller keeps its limits, zones, power mode, black box and key switch; HEART asks it to change them. Public views hold only the schemas' public fields |
| `motion` | `goal` takes `place`, `pose` (`x`, `y` on the 40 m × 32 m floor) or `waypoints`, and `maxSpeed`. `goal`, `home` and `power/dock` need control and `Heart-Valid-Until`, like `robot.goto`; from the network a person confirms (202), at the pendant they run at once. A goal in a no-go zone: `409 guard-failed`. `hold` needs no approval and no control and passes during a lockout; the order runner then waits 30 s. No `jog`: `403`. `limits`: lowering is a physical write (202), raising `destructive`, above 1.5 m/s `422` |
| `zones` | The fire-exit lane is a no-go zone (the controller keeps out of it). Adding a zone or lowering a speed zone's `maxSpeed` is a write, at once (200 `heart.zones`). Raising its speed, another shape or kind, `active: false`, or `DELETE`: `destructive` (202). The scanner's `people-scanner` zone (`source: machine`, active while someone is within 3 m): `409 conflict`. In a no-go zone: `system.zone-breach`. Each change: `system.zone.changed` |
| `maps` | One map, `hall-a`. Localisation `good`, `degraded` (the scan match disagrees by more than 0.3 m) or `lost` (pushed by hand, for 15 s): `sensors.localization-lost`, and the controller refuses goals. `POST /heart/v1/localization/reset`: `hazardous` (the `mobile-robot` profile): never automatic (`403`); another person's proof arms it and they fire it; at the pendant it is armed at once and fired there |
| `tools` | The pallet forks: `loaded` while the lift is up. Read only here |
| `power` | Battery, a 700 W budget, the draw and four loads. `mode`: a physical write (202). Eco caps the speed at 0.5 m/s, sheds the lights, turns the heater down. Over budget: `power.budget-exceeded`; survival (the controller's own at 5 %): `power.survival` |
| `recorder` | One sample per simulated second, the last 600 s. Frozen by itself on a `critical` alert and on a stop request (`POST /heart/v1/safety/stop`), and by anyone with a key with no approval: `system.recorder.frozen`. `GET /heart/v1/recorder/export` (`?id=`) passes the Valve: public `403`, internal without the scanner's sightings, private all. No erase |
| `operator` | `sign-in` and `sign-out` only at the pendant (over the network `403`). Public: `present`; the badge and qualifications are `private` |
| `permits` | `POST /heart/v1/permits` (`lockout` or `tagout`), any key or the pendant, no approval: `system.permit.placed`. While a lockout or the key switch is in place, every physical request answers `409 locked-out` before anyone is asked and again just before it is sent: drive, goto, lift, goal, home, dock, limits, power mode, localisation reset, a release of a stop, a mission's step and the order runner. `DELETE` by another person `403`; by its placer `hazardous`: their own proof arms it and they fire it (at the pendant: armed at once): `system.permit.removed`. The key switch (`touch keyswitch.lock`) is a `physical` permit: `DELETE` answers `409 conflict` |
| `environment` | `temperature`, `humidity` and `floor`, from the robot's own sensors |
| Streams | The front camera is a property and a `custom` definition with `stream: true`, `mayShowPeople: true`, `redaction: none`, so `private`: only the owner key and the pendant see it, and it is never sent to HEART Hub |

**About `presence.press`.** A hazardous command needs to know *which* person proved presence, so that two approvals come from two people. In this simulator, `echo <name> > presence.press` (with `owner`, `operator`, `lead` or `temp`) stands for that person's passkey tap on their own device. It approves the newest hazardous Action waiting, or fires the one that person armed. To name the Action, add its id: `echo owner <id> > presence.press` (the staged day does this, so two jobs at once never mix). The simulator does not check a passkey: it trusts the name in the file, and records `presenceMethod: webauthn`, the method it stands for (the robot's button never approves another person's request). Over the network, an approval or a fire with only a key gets `403 presence-required`, and with a `presence` object `403 presence-invalid`; every other check (who asked, who armed it, the qualification, the window) is made there first, so you see those answers over the API.

**About `estop.press`, `keyswitch.lock` and `person.at`.** `touch estop.press` presses the robot's emergency stop and `touch estop.release` resets it at the robot: HEART only reads it. `touch keyswitch.lock` turns the key switch on the robot to LOCKED, and `rm keyswitch.lock` back to RUN. `echo 2 > person.at` puts a person 2 m from the robot, `echo unknown > person.at` makes the scanner's reading unreadable by HEART (the scanner still protects the robot), and `echo none > person.at` ends it.

**About `button.press`.** `touch button.press` approves the newest Action that a person asked for and that waits (not a hazardous one). To approve one Action, write its id: `echo <id> > button.press` (the staged day does this). It is the robot's button (`device-button`), which proves presence only for a person's own request (HEART Part 6, HC 6.3.6(2)(d)): it never approves a request of the order runner, which is `rule`-initiated. This simulator does not check a passkey: it checks for a file in its folder, and records the decision honestly as `presenceMethod: device-button`. An approval sent over the network with only a key, or with `presence: {"method": "device-button"}`, is refused with `403 presence-required`; one with any other `presence` object with `403 presence-invalid`.

**About `app.approve`.** The order runner's claims and plans are approved in the HEART app: a person reads the Action there and confirms with a passkey over its exact digest (WebAuthn). In this simulator, `echo <digest> > app.approve` stands for that: it approves the waiting Action with that digest, recorded as `presenceMethod: webauthn`. The staged day does this for the runner's requests.

**About the human envelope.** Every drive command is `physical`, and a person's own physical change needs proof of presence (API Standard 6.3). A teleoperator cannot press a button for each command, so this simulator stands for an owner who approved a **human envelope** once, at commissioning: a person's own `robot.drive` up to 1.0 m/s runs at once. Faster, or a `robot.goto`, waits for a person. While a person is within 3 m the drive is hazardous, and the envelope never covers it. On the pendant, the person is at the robot holding its enabling switch, so every command runs at once.

**The privacy of every value**:

| Value | Privacy | Why |
|---|---|---|
| Status; fault codes of open and recent alerts | `public` | The only things HEART Hub receives |
| Control: `state`, holder `kind`, `leased` | `public` | A person near the robot, or a monitor, must be able to see that it is under remote control |
| Mission: `status` | `public` | Whether the robot is on a mission, and how it went |
| `battery_pct`, `battery_status` | `public` | Harmless, and useful to anyone you share the page with |
| Control: holder `principal`, `lease`, `leaseSec`, `since`, `leaseUntil`, `onLinkLoss`, `offer`, `lastLoss` | `internal` | Who drives the robot, and how to renew for them: for the owner and the operators. A lease ID is what a holder renews with |
| `robot_mode`, `zone`, `position_x_m`, `position_y_m`, `heading`, `speed_mps`, `speed_limit_mps`, `scanner_field`, `localization_disagree_m`, wheel currents, `drive_stalled`, `wifi`, `odometer_m` | `internal` | The robot's state and the site's layout: for the owner, operators and a repairer |
| `orders_waiting`, `order_current`, `orders_done` | `internal` | Business data: what moves through the warehouse |
| Mission: `title`, `steps` (with their places, heights, triggers and the twin's `expected`), `endsBy`, `current`, times, `reason`, `risk`, `actionId` | `internal` | The plan and the site's layout: for the owner and the operators |
| `lift_height_m` | `internal` | The robot's state |
| Safety: `stopped` | `public` | Anyone near the robot may need to know it is stopped |
| Safety: `estop`, `protectiveStop`, `limits`, `category`, `heartStop` (who asked, why, what the controller said), `note` | `internal` | The safety state and who asked for a stop: for the owner and the operators |
| `person_nearby_m`, `people_in_zone`; the scanner events `scanner.person-near`, `scanner.protective-stop`, `scanner.clear` | `private` | Where and when a worker walked: workplace monitoring. The scanner needs them to stop the robot, and the lift's precondition reads them; nobody else needs them |
| Events `system.authority.*`, `system.safety.*`, `tending.*` (with `tending.mission.*`), `estop.pressed`, `estop.reset` | `internal` (their attributes `private`) | Who took control, who asked for a stop, what was armed, which mission did what, when, and what happened |
| Actions (`/heart/v1/actions`) | `internal` envelope; arguments and results `private` | Every claim and command, who asked, who approved (`approvals`), what an armed one would send (`wouldSend`), until when it was valid (`validUntil`), its `stages` and its `missionId` |
| Each person's qualifications (`forklift`) | not served | They come with the person's token, and are only checked |
| Machine modules: motion `state` and `mode`, zones `breached`, localisation, power `mode`, recorder `recording`, operator `present`, permits `lockedOut` | `public` | Whether the robot moves, is where it must not be, knows where it is, is locked out |
| Machine modules: pose, goal, limits, places, zones and their shapes, maps, forks, battery, budget, draw, loads, frozen stretches, permits, readings | `internal` | The robot's state and the site's layout |
| Who is signed in at the pendant; who placed a lockout (`placedBy`) | `private` | Everything about a person |
| The black box export | `internal` without the scanner's sightings, `private` with them; never public | What happened, for the owner and an investigator |
| `front_camera` (property and `custom` definition: `stream`, `mayShowPeople`, `redaction: none`) | `private`; never sent to HEART Hub | Video of workers: workplace monitoring |
| Events `system.permit.*`, `system.zone.changed`, `system.recorder.frozen` | `internal` (their attributes `private`) | Who locked the robot out, which zones changed, when the black box was frozen |
| Workers' names and badges; customers on the orders | not on the robot's HEART | It does not need them, so it never has them. A badge id signed in at the pendant is kept only while signed in |

Any other change (a property, the scanner's fields, the emergency stop, the maps, the forks, the loads) gets `403 capability-not-allowed`: those are set in the robot, not through HEART. Every message it serves is a valid HEART message: `test_e2e.py` checks each one against the official schemas (the safety view as `heart.safety`, a mission as `heart.mission`), and the authority view against `authority.schema.json` too.

## 6. How the code is built

```
Warehouse ──► Robot (controller, drive, lift, battery, localisation, Wi-Fi; SAFETY SCANNER and E-STOP: outside HEART)
orders,          ▲ follow / drive / goto / lift (from the holder only)   ▲ apply_policy; safety_stop / safety_release
people           │                                                       │
          OrderRunner (autonomy, 1 s lease;                            Heart ── Authority: one holder, leases, reclaim
            pallet orders as missions)                                   │      gate: presence; hazardous: arm, fire
          Operator (remote, 0.5 s lease)  ──► local HEART API ──►        │      expiry, stages; missions (+ Twin)
          pendant (local: pendant.press, heart.sock)                     │      safety: stop requests, release
          people's proofs (button.press, presence.press)                 └──► HEART Hub (outbound only: status, codes)
```

| Part | In the file | In a real product |
|---|---|---|
| `Warehouse` | The simulated world: orders arriving, people walking towards the robot | The real warehouse |
| `Robot` | The simulated product: the controller's path along aisles and the corridor, teleoperation, the link-loss policies, the drive and its stall cut-out, the pallet lift, the battery and charger, the localisation check, the wheel encoder, Wi-Fi, the controller's answer to a stop request, and the **safety scanner** and **emergency stop**, which stop every motion whoever asked | The robot's own controller and certified safety system. **HEART never sits in its loop** |
| `OrderRunner` | The robot's own order software: claims autonomy with a 1 s lease (a person approves), renews every 0.25 s from the 10 ms lease watch, carries one tote order at a time, re-checks control before each leg. A pallet order (it needs the hazardous lift) becomes a mission: upload, a person's approval, the twin, then start; it claims no control while a mission runs or is paused | The robot's own fleet or order software |
| `Operator` | A remote operator for the `teleop` scenario: claims, renews every 0.2 s, drives about once a second, and is cut off by the `network` scenario | A person in a control room with a teleoperation console |
| `Authority` | Module authority: holder, leases on `time.monotonic()`, claim, renew, handover, release, reclaim, expiry and Stop. It follows the reference implementation (`heart-core-rs/crates/heart-core/src/authority.rs`) | `heartd` with an `[authority]` section |
| `Heart.tend`, `RULES`, `EXPLAIN` | Turn the robot's values into alerts with fault codes; `escalate()` tells a person | **The code you add** |
| `Heart.invoke`, `claim`, `carry_out`, `button_press`, `decide`, `stop`, `put_autonomy` | The gate: control first, then the controller's guard, then the risk now (`riskWhen`), then presence (or the human envelope), then control and the risk again just before it is sent | The gate of a HEART Full Core, with passkeys |
| `Heart.risk_now`, `approve_hazardous`, `begin_arm`, `hazard_tick`, `execute`, `presence_press` | Hazardous Actions: never automatic, qualifications, two different people, arm with preconditions read, the window, fire with preconditions read again. It follows the reference implementation (`heart-core-rs/crates/heart-core/src/hazard.rs`) | `heartd` |
| `Heart.safety_data`, `safety_stop`, `safety_release`, `release_now`, `set_estop` | The `safety` module: the robot's safety state as it reports it, stop requests passed at once, and a release that never touches the e-stop or the scanner's stop | `heartd`, with the controller's safety interface |
| `Heart.request_times`, `mark` | Commands that expire (`Heart-Valid-Until`, `Heart-Not-Before`) and Action `stages`. They follow the reference implementation (`heart-core-rs/crates/heart-core/src/timing.rs`) | `heartd` |
| `Heart.module_data`, `machine_gate`, `motion_*`, `zone_*`, `power_mode`, `permit_*`, `recorder_*`, `operator_sign`, `lockout_refusal` | The machine modules: each view from the robot; a change gated (control, `Heart-Valid-Until`, the lockout, loosening is destructive) and then asked of the controller; a lockout checked before anyone is asked and again before sending; the black box frozen by itself. It follows the reference implementation (`heart-core-rs/crates/heart-core/src/machine.rs`) | `heartd` with a `[machine]` section and files shared with your controller |
| `Heart.mission_*`, `Twin` | Module `mission`: the upload checked whole, one approval, the twin, autonomy control to `endsBy`, each step as an Action with its own checks, `onFailure`, pause, resume, abort, skip, Stop and reclaim, saved to a file. It follows the reference implementation (`heart-core-rs/crates/heart-core/src/mission.rs`) | `heartd` with a `[mission]` section and your robot's own twin (a simulator or a digital twin) |
| `Stage`, `Seq` | The staged day: what the shift lead, the warehouse manager, the operator, the pickers and the technicians do, at set times or when something has happened. Its approvals write an Action's id to `button.press`, or a name and an id to `presence.press`, as you would | Real people |
| `monitor()` | Hello, then reports to HEART Hub; silent while the Wi-Fi is down | The same, unchanged |
| `handler()` | The HEART API, on `127.0.0.1` and on the pendant's `heart.sock` | The same, behind TLS, and a pendant on the robot |

The HEART reaches the robot through a few controller calls only: `follow`, `drive`, `goto`, `go` and `lift` for the holder's commands (a mission's steps too), `hold`, `apply_policy` when a lease ends, `safety_stop` and `safety_release` for stop requests, and `freeze` for the black box. Limits, zones and the power mode are the controller's own values, changed only through the gate. The controller can refuse (`guard`), and its scanner and emergency stop override them all.

**What it simplifies.** The floor is open: racks are not obstacles, so under teleoperation the robot can go anywhere on the 40 m × 32 m floor, and the order runner keeps to the aisle and corridor lines. The simulated controller has no command timeout of its own, so the lease is what stops a robot whose operator went silent; a real controller also has one. One remote claim waits for one button press; a real system would show the operator their passkey prompt. The lift moves at a steady 0.25 m/s and carries no load the simulator weighs. "Nobody in the zone" is the scanner's one distance: within 3 m. The twin is a copy of the robot's position, battery and lift with the controller's path rule; it knows nothing about approvals, so its times leave them out. The simulator trusts its own clock: a real robot that cannot trust its clock refuses every time-limited request (`409 conflict`, `connectivity.clock-unsynced`).

## 7. What code to add to make a real product HEART-embedded

For a real robot, the **controller and its safety system stay as they are**, and HEART runs beside them on the robot's main computer (usually embedded Linux), with the local interface on the robot itself. Pick a starting point, then add four things.

**Starting points**

| Where | Start from |
|---|---|
| The robot's main computer (embedded Linux) | The Rust Core `heartd` (`heart-core-rs`), with an `[authority]` section: holder kinds, `on_link_loss` per kind, lease limits, a `reclaim_file` for the reclaim button and a `link_loss_file` it writes for the controller, plus the full gate, presence checks and Actions (HEART Full). A `[mission]` section with `twin_command`, your robot's twin, adds missions. Its end-to-end tests are `heart-core-rs/conformance/authority.py` and `mission.py` |
| A smaller robot, or a first prototype | The Python template `heart-templates/templates/python`, with this file's `Authority` class and `monitor()` |
| A fleet manager or Gateway that claims `fleet` control | The JavaScript template `heart-templates/templates/javascript-node`, as a `peer` with its own key |
| A microcontroller that only reports health | The bare-metal C template `heart-templates/templates/c-baremetal` (HEART Line) and the bridge `heart-templates/templates/bridge`. It cannot hold control: authority needs the full Core |

**The four things you add**

1. **Read the robot, and give the controller its link-loss policies.** Replace `Robot` with reads from your controller (battery, wheel currents, the localisation score, Wi-Fi, the scanner's field) and with the controller's own commands. The link-loss policy must be carried out **by the controller**, not by HEART: `heartd` writes it to a file or a pin, and the controller acts.

   ```python
   class Controller:
       """CHANGE: talk to your robot's controller. HEART reads, and asks; the controller decides."""
       def refresh(self):
           s = your_controller.status()                 # your code
           self.battery, self.currents = s.battery_pct, s.wheel_currents
           self.disagree, self.wifi_down = s.scan_match_vs_odometry_m, not s.wifi_up
           self.field = s.safety_scanner_field          # read only: never written by HEART
       def apply_policy(self, policy):                   # hold, stop, return-home
           return your_controller.on_link_loss(policy)   # returns what it did, in words
       def safety(self):                                 # read only: the safety system's own state
           s = your_controller.safety_status()
           return {"estop": s.estop, "protectiveStop": {"active": s.protective, "source": s.protective_source},
                   "limits": s.limits_in_force, "category": s.stop_category}
       def stop_request(self, category):                 # 0, 1 or 2: the controller decides, and may refuse
           return your_controller.request_stop(category) # (stopped or not, what it did, in words)
   ```

   The safety system stays the only safety function. HEART reads its state and passes stop requests on; it never releases the emergency stop or a protective stop.

2. **Your rules and thresholds.** Edit `RULES` and `EXPLAIN` with your own limits. Keep the standard fault codes (Part 3). Keep the people out of them: a person in an aisle is a fact the scanner handles, not a robot fault.

3. **Your escalation route.** Change `escalate()` to the shift lead's handheld or the fleet dashboard.

4. **Your privacy table, your control table and your hazard table.** Give every value its level (Step 3 of the case study). Decide the holder kinds, the link-loss policy for each, the lease limits, which commands need authority, and whether a human envelope covers teleoperation. Decide which commands are `hazardous`, when others become so (`riskWhen`), their `preconditions`, which need two people and which qualifications, and the arm window. Decide `maxValidSec`, which work runs as missions, and what your twin predicts.

Then keep `monitor()` as it is, store the device ID, claim code and key in the robot's secure storage, and print the claim code on a label. Serve the network API over TLS with key-bound tokens, and the local interface only on the robot. Run the HEART-Rating client (`heart-rating/client/heart_rating.py`) and Part 9's tests, and claim HEART Basic, Autonomy Level A1 (or HEART Full, with `heartd`).

## 8. Test it

From the project's top folder, with Node 20+ and Python 3 with `pip install --user "jsonschema[format]>=4.18" referencing`:

```sh
python3 warehouseRobotSimulator/test_e2e.py
```

**Part 1, control authority** (about 40 seconds, the local API on port 43310, no staged events). The test is the remote operator and the person at the robot. It checks: the Card claims the `mobile-robot` profile, lists every module it requires and keeps its limits within the profile's (`maxLeaseSec` 1, `maxValidSec` 2, `armWindowSec` 30); the Card and the authority view (valid against `authority.schema.json`; the public view holds only state, kind and leased); nobody may move the robot with nobody in control, and a non-holder's command is refused `409 not-control-holder` before any approval; the order runner's claim waits for a person and then holds, keeping control on its 1 s lease; Stop ends it with `return-home` and `connectivity.control-lost`, and the order runner may not claim again; every claim refusal (403, 422 for a lease above 1 s, 400); a 0.5 s lease kept alive by renewals every 0.2 s, then renewals stop: the robot holds within one lease, the alert opens, a late drive and a late renewal are refused, and a drive approved too late is refused just before it runs; the pendant reclaims at once and the remote holder can no longer renew, drive or claim; a reclaim over the network is refused; the person at the robot drives on the local interface at once; a handover goes to exactly the person named; every message is valid.

**Part 1b, hazardous commands and stop requests** (about 40 seconds, the local API on port 43310, a 5 s arm window). The test is the remote operator, the shift lead, the warehouse manager and the picker, and puts a person near the robot with `person.at`. It checks: the Card (module `safety`, `armWindowSec`, `robot.lift` and `robot.drive`'s `riskWhen`) and the safety view (public: only `stopped`); a lift waits and nothing is sent; the one who asked, the picker (`403 not-qualified`) and a key without proof cannot approve; two different people approve and the second arms it (`armed`, `wouldSend`, still nothing sent); only the second approver fires it; a fire after the window answers `409 arm-expired`; a fire in time lifts it; preconditions refuse the arming and the fire when a person walks in; a drive approved as `write` is refused before it is sent when a person walks in, and a drive with a person near, or an unreadable reading, is hazardous; no allowlist entry may name a hazardous target; a stop request from someone without control passes while HEART is degraded and automatic action is stopped, and creates no Action; the e-stop and the scanner's protective stop are never released through HEART; a release is armed and fired; every message is valid.

**Part 1c, commands that expire and missions** (about a minute and a half, the local API on port 43310; the simulator is restarted once). The test is the remote operator, the shift lead, the warehouse manager and the picker. It checks: the Card (module `mission`, `limits.maxValidSec`); a command without `Heart-Valid-Until`, with one more than 2 s ahead or not a time is refused `400`, a late one `409 expired`, one before `Heart-Not-Before` `409 conflict` with `Retry-After`, and control is checked first; a command inside its time records `accepted`, `started`, `completed`; one approved after its time ends `expired` and nothing moves; an upload is checked whole and creates no Action when wrong; one destructive approval creates the mission, whose public view is only its status; `simulateFirst` and the twin; `start` takes `autonomy` control with a lease to `endsBy`, and is refused while someone else holds control; each step passes its own checks, and the lift waits for two people, arming and firing; `onFailure` `branch` and `hold`; an abort raises `system.mission-failed`; pause and resume within and after `resumeWithinSec`; Stop and a pendant reclaim pause it; skip; `endsBy`; `DELETE`; a running mission goes on after a restart; every message is valid.

**Part 1d, the machine modules** (about a minute, the local API on port 43310). The test is the remote operator, the shift lead, the warehouse manager, the picker, a technician and the person at the robot. It checks: the Card (the nine modules and `custom`); every module's view, public (only public fields) and full; the front camera, private (property and definition); a goal needs control, `Heart-Valid-Until` and one place, pose or waypoints, a goal in a no-go zone `409 guard-failed`, `jog` `403`; an approved goal moves the robot, with stages; hold with the picker's key; limits lowered (write) and raised (destructive, `422` above the drive's); zones added and tightened at once, loosened and deleted destructive, the scanner's zone `409`; eco mode and dock; a lockout placed with no approval refuses drive, goto, lift, goal, home, dock, power mode, limits and localisation reset from the holder, a non-holder and the pendant, and a mission's step, while hold and a new zone pass and nothing moves; only the technician removes it (others `403`, their key alone `403 presence-required`, the button does not approve it), armed by their proof and fired by them; at the pendant a lockout is armed at once and fired there; a tag does not lock out; the key switch locks out and is never removed (`409`); a localisation reset is hazardous, armed by another person's proof and fired by them, at the pendant armed at once and fired there, and no allowlist entry may name it; operator sign-in only at the pendant, with the person private; the black box frozen by a person and by a stop request, exported through the Valve (public `403`, internal without the sightings, private with them), never erased; every message is valid.

**Part 2, the staged day** (about six minutes). It starts a HEART Hub site on this computer (port 8809), runs the simulator with every staged event at 5x speed (local API on port 43310 again), signs in, registers the device through the site's own form, and checks that: every served message is valid; public views hold only public data (a mission: only its status); the simulated operator's lease ends in `hold` within one lease when the Wi-Fi fails, and its delayed command is refused as `409 expired`; the pendant reclaims and releases; Stop sends the robot home; the order runner keeps control all day on its 1 s lease; the scanner's sightings are private events, never alerts; the staged lift is refused to the order runner, armed by two people, refused to the first approver, lapses when fired late and succeeds when fired in time; the staged walk-in refuses the drive before it is sent; the staged stop request passes while the robot is failing, from someone without control, and its release is armed and fired; the staged e-stop cannot be released through HEART; the public safety view holds only `stopped`; every Action records its stages; the staged pallet order runs as a mission approved once, simulated first, with its lift armed and fired by two people; the staged walk-in fails a mission's lift and the mission branches back to the dock with no fault; the staged pauses (Stop, the pendant), quick and late resumes, the hold and the abort go as the rules say, and the abort raises `system.mission-failed`; the staged cold store goes over budget and eco mode brings it back; the staged busy aisle adds a speed zone at once, denies raising it and approves removing it; the staged lockout refuses the shift lead's goal and the order runner, refuses removal by anyone but the technician and of the key switch, and is removed by arm and fire; the robot pushed by hand raises `sensors.localization-lost` and `system.zone-breach`; the black box freezes itself on the critical alert and the stop request, and after a near miss; each machine module's public view holds only its public fields; every staged fault reaches the owner's page with its fault code; nothing private or internal reaches the site (no camera, no lockout, no badge); and the page stays private.

---

Licence: Apache-2.0. Part of HEART, the open standard at [heartcortex.ai](https://heartcortex.ai).
