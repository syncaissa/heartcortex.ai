# Greenhouse irrigation simulator: a HEART-embedded system you can run and watch

**A demonstration only.** It simulates a greenhouse, its irrigation controller and its HEART. It waters no real plants and drives no real pump. The "brain" in it is a **mock**: a few fixed rules standing in for an AI model, clearly labelled, so you can watch the safe loop of the Core Standard (Section 7: the brain proposes, the HEART decides) from start to finish. Because the MOCK brain is fixed rules and not a model, the rule that a model at Autonomy Level A3 or above needs the brain switch (API Standard 7.4 rule 2) does not apply to it: the simulator runs at A3 with the brain switch off. With `--command-center` the brain comes through a Command Center, and the configuration then names a model (`card.brain.models`), so the rule applies.

One Python file, `greenhouseSimulator.py`, with only the standard library. Run it, register it on [HEART Hub](https://heartcortex.ai/monitor) with the code it prints, and watch its health on your own private page while it lives a simulated day: sunrise, clouds, noon heat, a hot spell, soil drying and being watered in three zones, a water tank that runs low and empties, a stuck soil probe, a stuck valve, an overheating pump and a lost Wi-Fi link.

It also shows the **update function**: a zone stays too wet, the HEART asks the mock brain, the brain proposes "water 20% less, in two steps", and the change waits for **one approval in the owner's app**, with proof of presence over its digest (a passkey). The button at the greenhouse never approves an AI's Proposal: it proves presence only for your own request (HEART Part 6, HC 6.3.6(2)(d)). Then it runs as a **Trial**: step by step, inside the owner's limits, watched, and kept or undone on its own.

The case study behind it, step by step for a real product, is [`guides/Greenhouse-Irrigation.md`](../guides/Greenhouse-Irrigation.md).

**On a real device:** [Greenhouse Irrigation, for real](https://heartcortex.ai/docs/real-devices/Greenhouse-Irrigation.md) shows the hardware we assume, where the HEART runs, the code to change, how to build and install it, the factory steps and what the owner sees. For illustration only.


| File | What it is |
|---|---|
| `greenhouseSimulator.py` | The simulator: greenhouse, controller, HEART, mock brain, Trials, local HEART API, HEART Hub reporting |
| `test_e2e.py` | End-to-end test against a monitor site on your own computer, after fast in-process checks of the brain switch |
| `run_vectors.py` | Runs the shared kill-switch test vectors against the greenhouse's own brain switch |
| `README.md` | This file |

---

## 1. Download and run

You need Python 3.8 or newer. Nothing to install.

```sh
python3 greenhouseSimulator.py --scenario all
```

It starts at once and prints the claim code, the local API, and one line every 15 seconds:

```
  HEART Hub: register this simulated greenhouse
    1. Sign in at https://heartcortex.ai/login with your email (a 6-digit code is sent to you).
    2. Open https://heartcortex.ai/register?id=3f9c0a71b2d4e865
    3. Enter the claim code  K7Q2M-9XMBA-3RTVW-HP6DZ
    4. Watch it at https://heartcortex.ai/device/3f9c0a71b2d4e865  (private to you until you share it)

10:26:01 HEART API on http://127.0.0.1:43278/heart/v1/pulse  (owner key for private views: ...)
10:26:01 Brain key for POST /heart/v1/tending/proposals (scope heart.propose only): ...
10:26:16 06:15 · 15.8 °C · soil z1 48.5%/30m z2 52.7%/30m z3 41.0%/30m · tank  90% · pump  32 °C · link up · mode suggest · HEART degraded
```

`z1 48.5%/30m` is zone 1: soil moisture 48.5 %, watered 30 minutes a day. **A greenhouse day is compressed**: it lasts 1440 simulated seconds, so one greenhouse minute passes in one second (24 minutes for a day at `--speed 1`).

Zones 1 and 2 start too wet. Within seconds the HEART says so, asks the mock brain, and asks you:

```
10:26:11 HEART warning  performance.overshoot: Zone 1 soil is wetter than its band. Zone 1 soil moisture averages 48.5 %, above the 35 to 45 % band: roots can rot.
10:26:11 HEART consults the MOCK brain about zone 1: zone 1 soil is wetter than its band
10:26:11 HEART asks a person: Zone 1 watering, 30 → 27 → 24 min/day, in 2 steps; undo to 30. Approval code D58683. To approve in the owner's app (simulator: echo d58683…(the full digest) > app.approve)
```

**You are the owner, with the HEART app.** In the folder where the simulator runs:

```sh
echo <digest> > app.approve   # the app: approve the waiting change whose digest the log shows (one approval covers every step and the undo)
touch button.press            # the button at the greenhouse: approves your OWN waiting request (resume, a Lift, a key rotation), never the brain's Proposal
touch button.hold             # Stop: undo a running Trial, stop all automatic action
```

In a real greenhouse the app shows the change and you confirm it with a passkey, whose assertion covers exactly the Action's digest (`webauthn`). Here the file holds that digest. A press of the button while only the brain's Proposal waits approves nothing, and an approval over the API with `presence: {"method": "device-button"}` is refused `403 presence-required`. Nothing changes until you approve. Then the Trial runs and tells you how it ended:

```
10:26:30 HEART: approved by a person (webauthn). Trial started on set_watering_zone1
10:26:30 HEART Trial step 1/2 set_watering_zone1: 30 → 27 min/day
10:28:30 HEART Trial step 2/2 set_watering_zone1: 27 → 24 min/day
10:34:30 HEART Trial kept    set_watering_zone1: Every expect held and the undo watch passed
10:34:30 HEART proposes a learned Playbook learned-set_watering_zone1-9760bf42. It stays proposed: it never runs until a person adopts it.
```

Stop it with Ctrl-C. The device ID, claim code and key are kept in `greenhouse-monitor.json` (readable only by you), so the same simulated device comes back next time. Delete that file to make a new device.

## 2. Register it and watch it on HEART Hub

1. **Sign in.** Open `https://heartcortex.ai/login` and enter your email address. A 6-digit code arrives; type it in. There are no passwords.
2. **Register.** Open the `register?id=...` link the simulator printed, and enter the **claim code**. The claim code is the proof that you hold the device: it is shown only on the simulator's console, and the site holds only its hash.
3. **Watch.** Your device's page, `https://heartcortex.ai/device/<ID>`, shows its status (healthy, degraded or failing) and its open and recent alerts, each with the plain-language meaning of its fault code. All your devices are at `https://heartcortex.ai/devices`.
4. **Share, if you want.** The page is private until you make a share link or make it public.
5. **Silence.** Stop the simulator, or wait for the staged Wi-Fi loss at `--speed 1`: after three missed Pulse intervals (90 seconds) the page shows a **Flatline**, and you get one email. The site checks for silent devices every 5 minutes, so the email can take a few minutes more.

Until you register it, the site stores nothing. After registering, the first report can take up to five minutes, or less as soon as something changes.

**What the site sees.** Only the public Pulse and public alerts, and it keeps only the status and timing and each alert's fault code, severity and times. Never a soil reading, the schedule, the tank level, a Proposal, a Trial or a door visit.

**Approving from afar (optional, off by default).** With `--monitor-approvals --remote-site-physical`, the waiting change is also offered on your device page ("Zone 1 watering: 30 → 27 → 24 min/day, in 2 steps; undo to 30"), and you can approve it there with a code emailed to you. The simulator acts only on a decision signed by the site key it pinned at its first hello, for the exact digest it is waiting on, at most 300 seconds old: the checks copied from `heart-templates/templates/python/heart.py`. Watering is physical, so without `--remote-site-physical` the site is never asked. A press at the greenhouse is the stronger proof; the remote site proves only that you could read your inbox.

## 3. The staged faults and Trials

With `--scenario`, each fault starts at a set time, lasts a while, and is then fixed. Times are in simulated seconds (at `--speed 1`, real seconds; a greenhouse hour is 60 s).

| Scenario | Starts | Lasts | What you see |
|---|---|---|---|
| `valve` | 1 min | 200 s | `actuators.not-responding` (error): zone 3 is watered and its soil does not get wetter |
| `link` | 2.5 min | 150 s | `connectivity.link-lost` (warning). No reports while the Wi-Fi is down (at `--speed 1` long enough for a Flatline) |
| `sensor` | 3 min 20 s | 150 s | `sensors.stuck` (error): zone 3's probe reading freezes |
| `hot` | 10 min | 260 s | A hot, dry spell (no alert of its own). It dries every zone, and **undoes the running Trial on zone 2** |
| `pump` | 16 min 40 s | 150 s | `performance.too-hot` (warning): a failing bearing. At 80 °C the firmware's own cut-out stops the pump |
| `tank` | 18 min 20 s | 250 s | The refill fails and a hose splits: `system.main-function-degraded` (warning) below 20 %, then `system.main-function-lost` (critical) below 5 %, where the firmware locks the pump out so it never runs dry |
| `all` | | | All of the above |

Without any scenario, the same things still happen now and then on random timers, but rarely (a hot spell every 2 to 5 greenhouse days, a stuck probe or valve every 5 to 12).

**Always, with or without a scenario:** zones 1 and 2 start too wet (`performance.overshoot`, warning), so the HEART consults the mock brain about zone 1, then, once that Trial has ended, about zone 2. With `--scenario all` and prompt approvals in the app:

| Trial | What happens | Ends |
|---|---|---|
| Zone 1: 30 → 27 → 24 min/day | The soil comes back into its 35 to 45 % band | **kept**, and a learned Playbook is **proposed** (it never runs) |
| Zone 2: 30 → 27 → 24 min/day | The hot spell dries the soil below 30 % while the Trial is watched | **undone**: 30 min/day restored automatically |

Other alerts follow from the weather, as in life: after the hot spell the zones may be too dry (`system.main-function-degraded`, warning).

## 4. Options

| Option | Default | Meaning |
|---|---|---|
| `--scenario` | none | `valve`, `link`, `sensor`, `hot`, `pump`, `tank` (comma-separated) or `all` |
| `--speed` | 1 | Simulated seconds per real second. `--speed 5` runs everything in under 5 minutes (too fast for Flatline emails, which need real minutes) |
| `--monitor-url` | `https://heartcortex.ai` | Any HEART Hub site, including your own. `http` only for `127.0.0.1` |
| `--no-monitor` | | Report to no site: local only |
| `--monitor-approvals` | off | Also offer waiting changes for approval on the monitor site |
| `--remote-site-physical` | off | With `--monitor-approvals`: accept the site's approval for physical changes (`remoteSitePhysical`) |
| `--state-file` | `greenhouse-monitor.json` | Where the device ID, claim code and key are kept |
| `--port` | 43278 | The local HEART API (if it is taken, the simulator stops and says so; `0` for none) |
| `--seed` | random | Repeat the same simulated weather |
| `--duration` | until Ctrl-C | Stop after this many real seconds |
| `--command-center` | off | The brain switch (Section 8): get the brain only through this Command Center, on a signed lease |
| `--mock-gateway` | off | Put the mock brain behind a small upstream Reasoning Gateway on this port, for a local Command Center |
| `--brain-owner-key` | none | The owner's own Ed25519 cut key (base64url): pinned as `card.brain.cutAuthorities` with `by: "owner"` |
| `--cut-authority` | none | `ID=KEY` or `ID=KEY=SCOPES`: a cut authority's Ed25519 cut key (base64url), pinned as `card.brain.cutAuthorities` with `by: "cut-authority"`; `SCOPES`, separated by commas, say where it may cut (default: this greenhouse only). May be repeated |
| `--brain-owner` | none | `card.brain.owner`, the owner's ID at the Command Center: the fact `owner:<ID>` cut scopes match |

## 5. The local HEART API

```sh
curl http://127.0.0.1:43278/.well-known/heart-card.json          # the Card (capabilities only with the owner key)
curl http://127.0.0.1:43278/heart/v1/pulse                        # public health
curl http://127.0.0.1:43278/heart/v1/arrhythmias                  # public alerts: codes only
curl http://127.0.0.1:43278/heart/v1/properties                   # public values: tank status only
KEY=...   # the owner key it printed
H="Authorization: Bearer $KEY"
curl -H "$H" http://127.0.0.1:43278/heart/v1/properties           # every value: soil, schedule, tank, pump, door
curl -H "$H" http://127.0.0.1:43278/heart/v1/tending/consultations  # what the HEART sent the brain: features, never raw samples
curl -H "$H" http://127.0.0.1:43278/heart/v1/tending/proposals    # what the brain answered
curl -H "$H" http://127.0.0.1:43278/heart/v1/tending/trials       # every Trial: plan, previous values, steps, outcome
curl -H "$H" http://127.0.0.1:43278/heart/v1/tending/rules        # learned Playbooks, status proposed
curl -H "$H" http://127.0.0.1:43278/heart/v1/actions              # every Action, with its digest and approval
curl -H "$H" http://127.0.0.1:43278/heart/v1/rhythm               # Tending events (internal) and door visits (private)
curl -H "$H" -X POST http://127.0.0.1:43278/heart/v1/tending/stop   # Stop, like holding the button
curl -H "$H" -X POST -d '{"decision":"approve"}' http://127.0.0.1:43278/heart/v1/actions/<id>/decision   # 403 presence-required
curl -X PUT http://127.0.0.1:43278/heart/v1/properties            # 403: no direct changes
```

A remote brain can deliver its own Proposal with the **brain key** (scope `heart.propose` only, never the owner's key):

```sh
curl -H "Authorization: Bearer $BRAIN" -H "Content-Type: application/json" -X POST \
  http://127.0.0.1:43278/heart/v1/tending/proposals -d '{"proposal": {
    "id": "7d0c1c1e-4f7a-4a51-9d7e-0f6f3a2b1c90", "target": "set_watering_zone3",
    "arguments": {"minutes_per_day": 27}, "basis": "Zone 3 looks wet.", "createdAt": "2026-11-12T10:00:00Z",
    "expect": [{"signal": "soil_moisture_zone3", "feature": "mean", "op": "<=", "value": 45, "windowSec": 240, "withinSec": 360}],
    "undoIf": {"any": [{"signal": "soil_moisture_zone3", "op": "<", "value": 30, "withinSec": 360}]}}}'
```

It answers `202` with the waiting Action, or refuses the first rule it breaks, in the order of Core Standard 7.3: `400 invalid-request` (no `expect` or `undoIf`, unknown signal), `409 autonomy-stopped`, `404 not-found`, `403 caller-not-allowed` (for example `flush_lines`, which only a person at the panel may run), `422 out-of-range` (outside 10 to 60, or outside the owner's envelope of 15 to 45 with steps of at most 3), `422 cannot-undo`, `409 conflict` (a Trial is already live on that zone), and `429 rate-limited` (the envelope's `maxPerDay` or `cooldownSec`).

Every message it serves is a valid HEART message: `test_e2e.py` checks each one against the official schemas, and each Consultation against `consultation.schema.json`.

## 6. How the code is built

```
Greenhouse ──► Controller ──(reads)──► Heart ──► local HEART API     (127.0.0.1)
sun, air,      tank, pump, valves,      watches,   └► HEART Hub  (outbound only)
soil           schedule, own limits     consults ──► MockBrain (Consultation in, Proposal out)
                    ▲                      │
                    └── set_minutes() ─────┘  only in a Trial a person approved; the firmware still checks it
```

| Part | In the file | In a real product |
|---|---|---|
| `Greenhouse` | Sun and temperature over a day, clouds, humidity, hot spells; soil moisture in three zones that falls with evaporation and plant uptake and rises with watering; door visits | The real greenhouse |
| `Controller` | The firmware: tank and float valve, pump, three valves, the schedule (minutes per zone per day, spread over the day, more at noon), and its own limits: tank interlock, 60 minutes a day per zone, thermal cut-out | The irrigation controller and its firmware. **Never part of HEART** |
| `Probes` | The soil probes as the controller reads them (one can stick) | The real probes |
| `Heart` | `RULES` turn readings into alerts; `escalate()` tells a person; `consult()`, `accept()`, `run_trials()`, `learn()` and `stop()` are the safe loop of Core Standard 7 | **The code you add**, on the controller or a small computer beside it |
| `MockBrain` | Fixed rules dressed as a model: reads the Consultation, answers a Proposal | A model in the Model Slot, on a HEART Gateway, or in the cloud |
| `monitor()` | Hello, then reports; follows `nextSec`; stops for a wrong key; with the flags, offers waiting changes and checks signed decisions | The same, unchanged |
| `handler()` | The HEART API: Card, Pulse, alerts, properties, Rhythm, Tending, Trials, Actions; Proposals with the brain key; Stop; approvals over the network refused | The same, behind TLS on a network |

**The Trial in detail** (Core Standard 7.3 to 7.6):

1. **Detect, reflex first.** `performance.overshoot` on a zone. No adopted Playbook covers it, so the HEART consults, about one problem at a time.
2. **Consultation.** Features of the zone's soil moisture, the air and the tank over 10 minutes (value, min, max, mean, trend), each with its privacy level; the one candidate, `set_watering_zoneN`, with its current value (read by the HEART), declared range, envelope, guards and `physical: true`; and earlier Trials on it.
3. **Proposal.** The mock brain answers: steps 27 then 24 with `waitSec` 120; `expect` that the 4-minute mean ends up ≤ 45 % and ≥ 35 % within 6 minutes of the last step; `undoIf` the reading falls below 30 % within 6 minutes. It sends no current value.
4. **Check.** In the order of 7.3, plus the owner's envelope. The HEART reads the value to restore (`previous`) from the controller.
5. **One approval.** The first Action (initiator `ai`, risk `destructive` because a physical change started by an AI counts as destructive) has a digest over its arguments, every step (`plan`) and the restore values (`restore`). One press approves all of it. Later steps and the undo are Actions whose `approvedBy` names the first: they pass the guards, not the gate.
6. **Try and watch.** Each step passes the guard (the controller answers), stays inside the envelope, and goes through the firmware's own check. `undoIf` is watched from the first step.
7. **Verify.** `kept` only when every `expect` held and the longest `undoIf.withinSec` has passed. Otherwise undo: restore `previous`. If the undo cannot run, `undo-failed`, a critical alert, and automatic action stops.
8. **Remember.** A kept Trial becomes a learned Playbook with `status: proposed`, `enabled: false`, the opposite of the first `expect` as its trigger (`mean > 45`), and an envelope from what the Trial set. Adopting it (`PUT /heart/v1/tending/rules/{id}`) is not part of this demo (`501`): it stays proposed and never runs.

States move only along `awaiting-approval → running | refused | stopped`, `running → kept | undoing | refused`, `undoing → undone | stopped | undo-failed`; anything else raises an error in the simulator. Each Trial's `ext` records its state history and the simulated second of each step.

**Two clocks.** Durations in Proposals and Trials (`waitSec`, `withinSec`, `windowSec`, `cooldownSec`, `maxPerDay`) count simulated seconds. Timestamps are the computer's clock. At `--speed 5`, a `waitSec` of 120 is 24 real seconds.

## 7. What code to add to make a real product HEART-embedded

For a real irrigation system, HEART runs on the **controller** itself (if it is an embedded Linux board or an ESP32) or on a **small computer beside it** that already talks to it (Modbus, RS-485, its local API). Either way it reads the controller and, for the one capability it offers, writes only the schedule value, through the same path the controller's own panel uses. Pick a starting point, then add four things.

**Starting points**

| Your controller | Start from |
|---|---|
| Embedded Linux, or a small computer beside the controller | This file's `Heart`, `monitor()` and `handler()`; or the Python template `heart-templates/templates/python` (with its `ask_owner()` remote approvals); or the Rust Core `heartd` (`heart-core-rs`), whose `crates/heart-core/src/consult.rs` is a full implementation of Consultations, Proposals and Trials, for HEART Full |
| A microcontroller with Wi-Fi | The ESP32 Full starter `heart-templates/templates/esp32-full`: its signal table, main-job check, button for approvals and Stop, and Monitor reporting |
| A Node.js controller app | The JavaScript template `heart-templates/templates/javascript-node` |

**The four things you add**

1. **Read the controller.** Replace `Greenhouse`, `Controller` and `Probes` with a reader for what your controller already knows. The only write is the schedule value, through the controller's own interface, which still checks its limits.

   ```python
   class ControllerLink:
       """CHANGE: fill these from your controller. Read only, except set_minutes()."""
       def refresh(self):
           c = your_controller.status()                 # your code: Modbus, serial, local API
           self.minutes = c.watering_minutes_per_zone
           self.tank, self.pump_temp, self.cutout = c.tank_percent, c.pump_celsius, c.thermal_cutout
           self.valve, self.pump_on = c.valves_open, c.pump_running
           self.online, self.link_down = c.answers, not c.internet_up
       def set_minutes(self, zone, minutes):
           your_controller.set_schedule(zone, minutes)  # the firmware refuses what is outside its limits
   ```

2. **Your rules and thresholds.** Edit `RULES`, `BAND`, `TANK_LOW` and `PUMP_HOT` from your crops and your controller's specification. Keep the standard fault codes (Part 3).

3. **Your escalation route, and your button.** Change `escalate()` to reach the grower (app, SMS, a light on the controller). Wire `button()` to a real button on the controller: a press proves presence for the owner's own waiting request (never an AI's Proposal), a long hold is Stop; wire `app_approve()` to the HEART app's passkey approval over the digest. A press over the network is never accepted as presence.

4. **Your brain and your privacy table.** Replace `MockBrain` with a real model (in the Model Slot, a Gateway, or the cloud), and keep its answer a Proposal that passes `accept()`. Go through `properties()` and give every value its level (Step 3 of the case study).

Then keep `monitor()` as it is, store the device ID, claim code and key in the controller's secure storage, print the claim code on a label, serve the API over TLS (or keep it on loopback), run the HEART-Rating client and Part 9's tests, and claim what passed.

**What the Card promises.** `autonomy.level: 3`, Autonomy Level A3: every alert has a cause, a confidence and its evidence (the readings, kept as a Rhythm event `state.readings`); the one fault with a fix HEART can offer, a wet zone, gets the brain's Proposal, which waits for a press at the greenhouse; the other faults of the greenhouse say "No fix HEART can make"; Stop undoes a running Trial and refuses new Proposals. Its Feature Set is `basic`, because this one-file simulator does not implement all of HEART Full. A real controller claims A3 at HEART Full (Part 2, Section 8): see the case study, Step 10.

## 8. The brain switch

A model can be tricked, poisoned or simply wrong. So the brain can be taken away from outside, even when the greenhouse cannot be reached, and without the brain's agreement (API Standard 7.4, Core Standard 7.8, [HEART Command Center](../specification_heartcortex/Version1/HEART-Command-Center-1.0.md)). It is off by default. Turn it on with `--command-center`. From the project's top folder:

```sh
# a Command Center on this computer (heart-monitor), whose model is the mock brain behind the simulator's gateway
node heart-monitor/tools/build-worker.mjs
HEART_TEST_CC=1 HEART_TEST_CC_MODELS='[{"id":"mock/greenhouse","version":"1","uses":["explain","propose"]}]' \
  HEART_TEST_CC_PROVIDER=http://127.0.0.1:8805 node heart-monitor/test/serve.mjs 8787
python3 greenhouseSimulator/greenhouseSimulator.py --monitor-url http://127.0.0.1:8787 \
  --command-center http://127.0.0.1:8787 --mock-gateway 8805
```

Register the greenhouse as in Section 2, then on its Command Center page (`/commandcenter/device/<ID>`) give it a brain: the model `mock/greenhouse 1`, the uses `explain`, `propose` and `plan` (the mock brain answers in two steps, which the HEART counts as a plan), and a lease of 30 seconds.

What changes:

The kill switch: three signed objects, each with one job, each signed with its own Command Center key as `HEART-v1/<type>`, a zero byte and the RFC 8785 JSON. A **Lease** gives the brain for a short time, a **Cut** takes it away and stays, and only its **Lift** removes it.

1. **The lease is the switch.** The greenhouse asks the brain only while it holds a **brain lease**: which models, for what, until when, signed with the lease key it pinned (with the cut, lift, answer and decision keys) at its first hello. Each renewal sends a fresh 16-byte nonce, its cut epoch and every cut it holds; a lease must echo that nonce (sent at most 600 s ago, used once) and that epoch, so no lease can be replayed or signed before a cut. It renews when a third is left and counts the lease on its own monotonic clock, so a wrong clock can only shorten it. To cut the brain, the Command Center simply stops renewing.
2. **No keys here.** The mock brain moves out of the HEART, behind the gateway. The Command Center asks it, checks the answer and **signs** it with its answer key for exactly the Consultation that was sent, under the current lease.
3. **Every answer is checked** before it is used: signed with the pinned answer key, for a request this HEART sent and has not had answered, under the current lease, from a model the lease names. Anything else is **rejected**, counted (`rejectedAnswers`) and raised as `ai.answer-rejected`. Three in an hour and the HEART cuts its own brain (a cut of its own, scope `device:<system>`).
4. **Brainless is safe.** When the lease ends, or a signed cut arrives, the HEART stops asking at once, cancels changes still waiting for approval, and **undoes a running Trial the brain planned**. The controller keeps watering on its schedule, the alerts keep coming, and what a person approved carries on. The Pulse says `autonomy.limitedBy: "brain-cut"`, and an alert says why: `ai.brain-revoked` (cut) or `ai.lease-expired` (ran out).
5. **A cut stays until its Lift, or for a day with no root.** No clock decides a cut. It is kept in the greenhouse's private state file with the cut epoch, so a restart forgets nothing, and every renewal reports it. The owner cuts with one click; the greenhouse hears it at its next renewal. The owner lifts it on the Command Center with a passkey; the Lift (signed with the lift key) reaches the greenhouse and **waits for the owner at the greenhouse** (`pendingLifts`): `POST /heart/v1/brain/lift` with it answers `202` and an Action for the button, or a press of `button.press` approves the waiting Lifts. A complete Lift then waits an hour (item 16). A lease that merely ran out, for example while the link was down, is not a cut: the next lease is taken without anyone. The greenhouse pins no root, so a Command Center cut (its tripwires included, for this greenhouse or broader) and a cut authority's cut are **provisional** (API Standard 7.4 rule 10.5): it lapses 24 hours after the greenhouse heard it, on the saved monotonic clock (`provisional: true` in the brain view), its ID stays seen so a resend never applies again, and until then its own row of the who-may-lift table lifts it. Each signer key gets one such cut in 30 days, whether it lapsed or was lifted; a further one is refused `409` (a longer stop is the Command Center withholding leases). The limit record (`wideHistory` in the state file) is saved with the cut set. The owner's cut and the greenhouse's own stay until their Lift and are not limited.

6. **Facts from the configuration only.** A scoped cut is matched against the greenhouse's configuration, never against the lease it holds: `card.system.id`, `card.brain.owner` (with `--brain-owner`), `card.brain.models` (`mock/greenhouse` version `1`) and `card.brain.uses` (`explain`, `propose`, `plan`). A fact it does not have matches nothing, so a `use:chat` cut is refused here, and a `model:` cut applies before the first lease. A lease naming any other model or use is refused.
7. **Strict messages.** Cuts, Lifts and leases are strict JSON (no duplicate keys, whole numbers below 2^53 only: no fractions, exponents or `-0`, no lone surrogates), with the one scope grammar, lower-case UUIDs and strict RFC 3339 times; a `revoke-model` cut names its `model`, a `revoke-use` cut its `use`. Anything else is `400`. Ed25519 is strict too (canonical encodings, small-order keys refused).
8. **Who lifts what** (no root is pinned here): the owner's own cut, by the owner present at the greenhouse (the greenhouse has physical capabilities, so the owner key that made it does not lift it alone: its Lift waits for the owner's button); a Command Center cut for this device, by the lift key and the owner; a cut authority's cut, by its own retraction (`by: "cut-authority"`, signed with its key) or by the lift key, and in both cases the owner; a tripwire, after a review and an hour; a broad Command Center cut, by `key-holders` with the lift key, 3 distinct holders, a review and 24 hours on the saved monotonic clock (and the owner), the moment it lapses anyway with no root; the greenhouse's own cuts, by the lift key and the owner (it has physical capabilities, so `restoreNeedsOwner` is always true). A Lift ID is used once.
9. **No cut is lost.** The state file carries a generation that rises with every write; the last one written is kept in a second file, `<state file>.gen`. Both are written atomically (a new file, flushed to the disk, renamed). At start, a state file that is missing, unreadable or older than that generation, or a state file without it, is a **rollback**: the greenhouse keeps what it could read and cuts its own brain, `why: "state-rollback"`. When the cut table (256 places, one kept for it) is full, a new cut is never dropped: it is held off, its ID is **not** recorded as seen (so the Command Center's next resend is obeyed once there is room), and the greenhouse cuts its own brain, `why: "memory-full"`, once; `POST /heart/v1/brain/signal` answers `200 {"memoryFull": true}`. The greenhouse keeps the standard's 4,096 IDs per list; a smaller store (`Brain.ids_kept`, used by the vectors) pushes out an ID only once it is 30 days old on the saved monotonic clock, and otherwise holds the cut off the same way; a Lift whose ID finds a full list is refused `409` and gives `memory-full`, except the Lift of `memory-full` itself. Both are lifted only by the Command Center's lift key **and** the owner. Deleting both files is a fresh device (class KS-0 has no Warden to remember).
10. **Clocks.** A lease issued more than 5 minutes ahead is refused only on a **synchronised** clock: one that reads at or after this program's build time (2026-01-01) and, when `HEART_CLOCK_SYNCED_FILE` names a file (such as `/run/systemd/timesync/synchronized`), only while that file exists, meaning a time source set the clock since boot. Without that setting the greenhouse cannot tell, and the build time alone decides. On an unsynchronised clock the lease counts on the monotonic clock alone. For tests only, `HEART_TEST_CLOCK_FILE` names a file whose whole number of milliseconds is added to the monotonic clock (the shift never goes back), so a test can let an hour or a day pass.
11. **What it states and what it lacks.** Its hello and every renewal carry `class: "KS-0"`: it has no Warden. It pins no root, so a lease's `answerCertificate` is accepted in the wrapper and ignored, a cut that carries a certificate is refused, and the root certificate the Command Center's cut key needs under a root (API Standard 7.4 rule 16) never arises: with no root, its cuts count under the pinned key and lapse after a day. A cut authority cuts only within its `scopes` (none: this greenhouse only), and one may not mix broad scopes with `device:` or `owner:` ones. Its own cuts are `controlled`. Every length limit on a string is in UTF-8 bytes. The MOCK brain is fixed rules on this computer, not a model; a model reaches the greenhouse only through its Command Center, and a configuration with a model at A3 or above and no Command Center does not start.
12. **Rate limit.** `POST /heart/v1/brain/signal` and `/brain/lift` take 30 requests a minute from each client (by address); beyond that `429 rate-limited` with `Retry-After`. One client's flood never limits another's.
13. **Key rotation** (API Standard 7.4 rule 17). `PUT /heart/v1/brain/command-center` with the owner key and `{url, keys, reason?, rotations}`: the pinned `url`, every key after the rotation, and one statement per key that changes, signed (type `rotation`) by the old key of that job. It is checked at once and waits as an Action for `button.press`, when it is checked again and the new keys, the site key (for a rotated decision key) and the newest statement's `at` are saved together in the state file. For `overlapSec` (default 600, at most 3600) the old lease, cut and answer keys still count; the old lift and decision keys never do. A statement carrying a certificate (no root here), and a body without `rotations` (`501`: the greenhouse does not move to another Command Center), are refused. Every refusal is an error, never a forgery.
14. **Forgeries are counted, never more.** A bad signature under a pinned key is refused and counted per source (lease, cut, lift); nothing else happens. The totals only go up, are saved with the cut set (within a minute when only they changed), and go to the Command Center in every renewal as `forged: {lease, cut, lift, other}`, the shape of a Warden status, so the Command Center can alert the owner and its operators when they rise; it never cuts, holds leases or raises a tripwire because of them. Each cut in the renewal carries its veto epoch (`epoch`).
15. **Cut IDs are per signer.** An ID that only another signer used is a new cut; the same signer's ID again is a duplicate; an ID in force from another signer is refused (`409`) and not recorded, so it applies once that cut is lifted. A confirmation (`confirms`) of a cut in force is refused (`409`): only a cut authority confirms, and only a wide authority cut, which this greenhouse never holds (it pins no root, so a cut authority's cut is never wide here and the rules for revocation lists do not arise; and it never moves to another Command Center, so neither do the rules for cuts made before a move).
16. **The Core 0.11 rules (protocol 2).** Every renewal says `protocol: 2`, so the Command Center sends the new forms, and carries `caps` (below) and, per cut, its signer's `key` and the seconds left on a held Lift (`cooling`).
    * **A cap on cuts from others** (rule 11.1). The greenhouse applies at most 4 cuts from others (the Command Center's, its tripwires', a cut authority's) in 24 hours, 10 in 30 days and 40 in a year, counted on the saved monotonic clock (`capRing` in the state file). One more is refused `409` with `cap: "device"`, and its ID is not recorded. The owner's cuts and its own are never counted.
    * **A Lift waits an hour** (rule 13.1). A complete Lift is held for an hour on the saved monotonic clock and answers `202` with `coolingSec`; then it removes its cut, if no confirmation came meanwhile. The brain stays cut until then, and the lease is not restored: the next lease is needed. A copy of a held Lift answers the time left. No hour for the owner's own cut, a broad Command Center cut (its own 24 hours), its `offline-ended` and `moving` cuts, and a drill's salt. At most 16 are held. The greenhouse's own `self-cut` needs the owner too.
    * **Broad cuts arrive in steps** (rule 9.8). A broad cut from anyone but the owner reaches the greenhouse only when its bucket for that cut (SHA-256 of the signer's key, the cut's ID and the system ID, modulo 10,000) is below 100. Steps 2 and 3 need a root's log, which the greenhouse does not pin. Not reached: `200 {"staged": true}`, and nothing is recorded.
    * **Drills look like cuts** (rule 9.7). A Command Center that sends lease policies drills with an ordinary cut that carries a `mark`; `drill: true` from it is refused. Its Lift shows the `drill` salt whose SHA-256 is the mark: the cut leaves at once, with no owner, and the first drill in 24 hours is taken off the cap and off the one-cut-a-month count.
    * **A person approves the lease policy** (rule 3.5). A lease may carry `policy` `{id, approvedAt, expiresAt}`; it is refused when the policy ends more than 30 days after its approval, or has ended on a synchronised clock. Once one lease had a policy, a lease without one is refused.

```sh
curl http://127.0.0.1:43278/heart/v1/brain                          # public: {"state": "brainless", "why": "brain-off"}
curl -H "$H" http://127.0.0.1:43278/heart/v1/brain                  # owner: the lease, cutEpoch, cuts, pendingLifts, rejectedAnswers
curl -H "$H" -X POST -d @lift.json http://127.0.0.1:43278/heart/v1/brain/lift   # a Lift wrapper: then touch button.press
curl -X POST -d @cut.json http://127.0.0.1:43278/heart/v1/brain/signal          # a signed Cut: it can only lower risk
```

The Card lists the `brain` module. Its `brain` block names the Command Center only when it is reached over `https`, as the Card schema asks.

## 9. Test it

From the project's top folder, with Node 20+ and Python 3 with `pip install --user "jsonschema[format]>=4.18" referencing`:

```sh
python3 greenhouseSimulator/test_e2e.py
```

It first runs fast checks of the brain switch in its own process (with a test Command Center's keys and a clock it moves): the key-holders' 24 hours (when, with no root, the cut lapses), a Command Center cut lapsing a day after it was heard and one cut per signer key in 30 days (`409`, also after a Lift and a restart), the owner's presence lifting the owner's cut, a full cut table giving `memory-full`, a model cut before the first lease, a deleted (or unreadable, older or unpaired) state file giving `state-rollback`, a lease issued ahead on an unsynchronised clock and what counts as synchronised, memory-full in a small store (a held-off cut's ID not recorded and the resend applied, the 30-day replay window, a full Lift-ID list), byte-length limits, a model at A3 without the brain switch, strict JSON, the scope grammar and lower-case UUIDs, `revoke-model` without its model, the rate limit (from three local client addresses, on an ephemeral port), 25 junk-signature cuts counted as forgeries and changing nothing else, the forgery totals in every renewal and kept across a restart, cut IDs per signer, confirmations refused, the owner's cut needing the owner present on this physical greenhouse, and key rotation (in process and through `PUT /heart/v1/brain/command-center`). `--unit-only` runs only these.

Then it starts a HEART Hub site on this computer (port 8803), runs the simulator with every staged fault at 5x speed (API on port 43303), signs in, registers the device through the site's own form, and for about four and a half minutes checks that: every message is valid, and every Consultation; public views hold only public data; the Card promises A3, and every alert has a cause, a confidence and evidence that points to real Rhythm events; the brain's Proposal waits for a person and nothing runs before it; a press of the button does not approve it, nor does an approval over the network with the key alone or with `device-button` (`403 presence-required`); the owner's app approves it over its digest (`webauthn`); the owner's own resume request is approved by the button; the digest covers every step and the undo; bad Proposals are refused with the right problem; Trial A is kept and its learned Playbook stays proposed; the hot spell undoes Trial B and restores 30 min/day; Stop undoes a running Trial and then refuses new Proposals; every Trial moved only along allowed transitions and every step stayed in the envelope and waited its `waitSec`; every staged fault reaches the owner's page with its fault code; no reading reaches the site; and the page stays private.

Beside it, on its own ports (8804 to 8806, API 43304), the **brain switch scenario** runs at 6x speed with a 30-second lease, in about three minutes, against a Command Center with the protocol 2 rules on (`serve.mjs` with `HEART_TEST_CC_PROTOCOL_2=1`). A small proxy plays the network between the greenhouse and the Command Center, and a file named by `HEART_TEST_CLOCK_FILE` lets an hour or a day pass on the greenhouse's monotonic clock. It checks that: with no lease the greenhouse asks no brain; **a fire drill** reaches it as an ordinary cut of the Command Center (a mark, the operator's reason, never `drill: true`) and ends with the Lift that shows its salt, at once and refunded from the cap; the owner turns the brain on, approves the lease policy with a passkey, and the lease is signed with the pinned key and carries the policy; an answer forged on the path and signed with another key is rejected, counted and not used, and so is an unsigned Proposal; the next Proposal is signed for exactly the Consultation sent; after the owner's approval in the app, its Trial runs; **(a)** the owner's cut reaches the greenhouse within one lease, the running Trial is undone, no brain is asked while a zone is still too wet, and watering goes on; **(b)** the owner's passkey lift on the Command Center reaches the greenhouse as a Lift that waits for the owner's button; the press completes it and the greenhouse **holds it for an hour** (renewals report `cooling`, a copy answers `202` with `coolingSec`); an hour later the cut leaves and the used Lift cannot be sent again; signals are acted on only when signed for this greenhouse, and a second Command Center cut within 30 days of the owner's is refused `409` (no root); **(c)** with the Command Center silent, the greenhouse goes brainless by itself when the lease runs out (`ai.lease-expired`), and takes the next lease without its owner; a day later, **a burst** of cuts from five cut authorities: 4 applied, the 5th refused `409` with `cap: "device"`, the renewal reports `caps`, and the Command Center logs an alarm and emails the owner; **a broad cut** whose step 1 does not reach the greenhouse answers `200 {"staged": true}` and changes nothing, and one in a bucket below 100 is judged at once; and every message stays valid. `python3 greenhouseSimulator/test_e2e.py --brain-only` runs this scenario alone.

The shared kill-switch vectors (`specification_heartcortex/Version1/tools/killswitch/vectors.json`) run against the greenhouse's own judge:

```sh
python3 greenhouseSimulator/run_vectors.py        # -v prints every vector
```

It builds the greenhouse's configuration from each vector's `config` and `pins`, its saved state from `state`, moves its monotonic clock and sets its wall clock, feeds the input to the same functions the HEART API and the renewal use, and compares `expect` (with `forgery`) and `stateAfter`. The greenhouse judges by the Core 0.11 rules, so it also runs the vectors with `protocol: 2` and the bucket known answers. Every vector the greenhouse can hold must pass. The others are counted and printed with their reason: a root (certificates, logs, wide and provisional cuts, limits, the time floor), a Warden (its own cuts and its scratch key), a former Command Center (it never moves), Merkle logs and witnessed heads, and signature types it never checks.

---

Licence: Apache-2.0. Part of HEART, the open standard at [heartcortex.ai](https://heartcortex.ai).
