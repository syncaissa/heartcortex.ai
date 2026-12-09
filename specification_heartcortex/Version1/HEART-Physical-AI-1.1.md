# HEART-CORTEX Physical AI 1.1

**Robot foundation models, humanoids and AI on small chips: the model moves the motors only inside limits it cannot change**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Version:** 1.1 Candidate
**Read first:** [Part 6: Human Control and Safety](HEART-Part-6-Human-Control-and-Safety-1.0.md), Sections 2, 5, 6.2 and 9; [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md); [HEART Warden 1.0](HEART-Warden-1.0.md), Sections 7 and 9; [Part 8: Product Fit](HEART-Part-8-Product-Fit-1.0.md).
**Track:** Track 3 (Stop 3C): all of it, if an AI model drives the motion of your machine (robot arms, mobile manipulators, humanoids, legged robots, drones). Section 6 alone, if your product runs any AI model on the device itself.

> **Status:** HEART-CORTEX 1.1 Candidate. Normative, except sections marked *(informative)*. Adds to HEART-CORTEX 1.0 and changes none of its rules. A part becomes final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

Part of the [HEART-CORTEX Standards Family](HEART-Standards-Family.md).

---

## In one minute *(informative)*

HEART 1.0 assumes an AI that makes **discrete proposals**: "set the pump to 40 %", "drive to bay 7". Each passes the gate, a person approves the risky ones, and the machine's own controller does the moving ("Goals, not trajectories", Part 6, Section 9.6 rule 1).

A **robot foundation model**, or vision-language-action model, does not fit that picture. It looks at camera images and an instruction ("put the cup in the sink") and outputs motor commands many times a second, and humanoid robots are built around such models. No person can approve fifty motor commands a second.

This document keeps the gate and adds a second layer below it:

| Layer | What the model may do | Who checks it | How fast |
|---|---|---|---|
| **Goals** | Propose a skill ("pick up the cup"), with a named motion envelope and a time limit | The gate, and a person where Part 6 says so | Once per task |
| **Motion** | Send short **action chunks**: a fraction of a second to a second of motor setpoints | The **envelope guard** on the machine's controller, which the model cannot change | Every control cycle |

Five ideas carry it:

1. **Two layers.** The model sets goals through the gate. Its motor output runs only inside a declared **motion envelope** (where it may move, how fast, how hard, how close to people), enforced at control rate by a guard outside the model. Widening an envelope is a destructive change that a person approves.
2. **Chunks are short commitments.** A chunk is valid only for its horizon, is checked whole before it runs, and the machine stops following the model if the next chunk does not come in time, like a lease that is not renewed.
3. **Machines that cannot simply stop.** A balancing humanoid, an arm holding a load and a drone in flight would fall if their power were cut. A **fallback controller** runs all the time beside the model, takes over within a tested time, and brings the machine to its minimal risk condition.
4. **People nearby.** Speed and separation monitoring, power and force limiting and contact detection are the machine's own safety functions. The AI can make them stricter, never looser, and a list of things the AI may never command is enforced by refusal.
5. **Small chips.** A quantised or pruned model is a different model, with its own pin. Model answers have deadlines; a late, overheated or out-of-memory AI makes the machine fall back, never wait. The gate and the guard never depend on the AI's compute.

**What is built.** These rules are specified, not built. The reference Core and the warehouse robot simulator implement none of them yet, and no motion policy has been run under them. The `manipulator` profile of Section 7 (Part 8, Section 10) is proposed, not finished: Part 8 calls a profile finished only when a simulator passes its tests. The tests are the `P8-PHYS-` tests of [Part 9](HEART-Part-9-Testing-and-Certification-1.0.md), Section 6.12.

---

## 1. Scope and terms

### 1.1 Scope

This document applies to every system that:

- lets a learned model produce motion setpoints for its actuators, directly or through a skill (Sections 2 to 5); or
- runs any AI model on the device itself (Section 6).

It adds rules. Every rule of HEART 1.0 still applies, in particular Part 6, Section 9: a HEART stays out of the safety chain and out of real-time loops, the device has the last word, and the machine's hazard analysis takes no credit for HEART (test `P6-NO-CREDIT`).

It does not cover, and points instead to:

| Topic | Where |
|---|---|
| Multi-step plans, sub-agents, agent memory and budgets | [HEART Agents 1.1](HEART-Agents-1.1.md) |
| Attacks on what the AI sees and hears: adversarial patches, sensor spoofing, instructions written in the world, synthetic voices | [HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md) |
| How sure the model is, inputs unlike its training, explanations before approval | [HEART AI Judgement and People 1.1](HEART-AI-Judgement-and-People-1.1.md) |
| Model updates, drift, on-device learning, signed weights, the AI bill of materials | [HEART Model Lifecycle 1.1](HEART-Model-Lifecycle-1.1.md) |
| Surgical and other medical robots | [HEART Medical Robots 1.1](HEART-Medical-Robots-1.1.md) |

### 1.2 Terms

Each HEART term, with its standard engineering term.

| HEART term | Engineering term | Meaning |
|---|---|---|
| **Motion policy** | Learned visuomotor policy; vision-language-action (VLA) model; robot foundation model | A learned model whose output is motion setpoints. It is a **brain** (Kill Switch 1.0, Section 1.2) unless Section 2.1 makes it part of the controller |
| **Skill Action** | Task-level command; a goal with bounds | The one discrete Action, through the gate, under which a motion policy may move the machine (Section 2.2) |
| **Action chunk** | Short trajectory segment; receding-horizon setpoint sequence | A motion policy's output for a bounded horizon: a sequence of timed setpoints (Section 3) |
| **Safety limits** | Safety-rated limits; the safety configuration | The limits held by the machine's safety controller, set only at the machine by its own means (Section 2.4) |
| **Motion envelope** | Operating envelope for motion | A named set of limits on workspace, speed, force, power, payload and closeness to people, always inside the safety limits (Section 2.3) |
| **Envelope guard** | Runtime assurance monitor; safety filter | The part of the machine's controller that checks every chunk and every setpoint against the envelope at control rate (Section 2.4) |
| **Fallback controller** | Fallback controller (the simple controller of a Simplex architecture); degraded mode | The controller that runs beside the motion policy all the time and takes over from it (Section 4) |
| **Minimal risk condition** | Safe state of the machine | As in Kill Switch 1.0, Section 1.2: for example a stable posture, a load held or set down, a landing |
| **Dynamically stable machine** | A machine with actively controlled stability | One that needs active control to stay safe when it stops: a balancing humanoid, a legged robot, a multirotor in flight, an arm holding a load without brakes able to carry it |
| **Model artefact** | The deployed binary | The exact file that runs: weights after quantisation, pruning, distillation or compilation for a given runtime and chip (Section 6.1) |

### 1.3 Where each part runs *(informative)*

```
  AI compute (untrusted)            HEART side                    Controller side (the machine's own)
 ┌──────────────────────┐      ┌───────────────────────┐      ┌──────────────────────────────────────────┐
 │ motion policy (VLA)  │─────►│ HEART Core            │─────►│ envelope guard ──► motor control ──► drives│
 │ language model       │chunks│  gate: skill Actions  │chunks│      ▲  checks every setpoint             │
 └──────────────────────┘      │  binds chunks to the  │      │      │  fallback controller (always on)  │
        ▲ power held by        │  running skill Action │      │ safety controller: safety limits,         │
        └── Warden ◄───────────│  never a safety check │      │ SSM, PFL, protective stops, e-stop         │
                               └───────────────────────┘      └──────────────────────────────────────────┘
```

The model never reaches the drives. Its chunks pass through the HEART Core, which checks only that they belong to a running, approved skill, and reach the envelope guard, which decides. The safety controller, below everything, holds limits that nothing in HEART can change.

---

## 2. Two layers: goals through the gate, motion inside the envelope

### 2.1 Brain or controller

A machine can contain several learned components: a model that reads an instruction and drives the arm, and a learned balance controller that keeps a humanoid upright. Only the first is a brain in HEART's sense.

1. **HC 18.2.1(4)** *[Advanced]* **Every learned component that produces motion setpoints is declared.** A system shall declare in its Card's `physicalAI.policies` every learned component that produces motion setpoints for its actuators, with its model identity, the SHA-256 of its file (HEART Kill Switch 1.0, KSR-7; API Standard, HC 14.7.4(25)) and `role`: `brain` or `controller` (test `P8-PHYS-ROLE`).
2. **HC 18.2.1(5)** *[Advanced]* **What a `controller` is.** A component declared `controller` shall be pinned and released with the controller's own firmware, and the machine's hazard analysis shall cover it as part of the controller (test `P8-PHYS-ROLE`).
   - **HC 18.2.1(5)(a)** *[Advanced]* A component declared `controller` shall take as input only the machine's own sensor readings and the controller's own setpoints: no instruction, text, goal, reward or chunk from a person, a model or a network (test `P8-PHYS-ROLE`).
   - **HC 18.2.1(5)(b)** *[Advanced]* The output of a component declared `controller` shall pass the envelope guard (Section 2.4) like any other setpoint (test `P8-PHYS-ROLE`).
   - **HC 18.2.1(5)(c)** *[Advanced]* A component declared `controller` shall run on the controller, not on the AI compute (test `P8-PHYS-ROLE`).
3. **HC 18.2.1(3)** *[Advanced; upgrades HC 14.7.4(18)]* **Everything else is a `brain`.** The system shall treat every learned component that produces motion setpoints and does not meet HC 18.2.1(5) to (5)(c) as a brain: it consults it only under a brain lease that names it and the use `motion` (Section 3.2), under the kill switch and its Warden class, and pinned as Part 6, Section 7 requires (test `P8-PHYS-ROLE`).
   - **HC 18.2.1(3)(a)** *[Advanced]* A system whose Card declares as `controller` a component that does not meet HC 18.2.1(5) to (5)(c) shall refuse to start, and shall name the condition that fails (test `P8-PHYS-ROLE`).

> *Note (informative).* A learned locomotion controller that turns "walk forward at 0.5 m/s" from the controller into joint torques, and was released and assessed with the controller, is a `controller`. A vision-language-action model that takes "tidy the table" is a `brain`, wherever it runs.

### 2.2 Skill Actions

A motion policy moves the machine only inside a **skill Action**: an ordinary Action through the gate (Part 6, Section 2.3).

1. **HC 18.2.2(6)** *[Advanced]* **A skill is a capability.** A system shall declare every skill as a capability with `"motion": "policy"`, `physical: true` and `needsAuthority: true` (Part 6, Section 9.2) (test `P8-PHYS-SKILL`).
   - **HC 18.2.2(6)(a)** *[Advanced]* A skill's arguments shall include at least: `instruction`, the goal as the person or the proposal gave it; `envelope`, the ID of the motion envelope it runs in and that envelope's `digest` (Section 2.3); `policy`, the motion policy's model ID and file hash; and `maxDurationSec`, how long it may run (test `P8-PHYS-SKILL`).

   > *Note (informative).* The arguments are inside the Action's digest (Part 6, HC 6.3.6(1)), so a person who approves a skill approves exactly this envelope, this policy and this time limit.
2. **The gate is unchanged.** A skill Action from `ai`, `peer` or `rule` is physical, so it counts as `destructive` and a person approves it with proof of presence, unless it is a run of a Playbook a person adopted as physical (Part 6, Sections 2.3 and 4.2). A `hazardous` skill is armed and fired (Part 6, Section 3.6 rule 6). A person who asks for a skill in their own app, such as "bring me the cup", makes an `ai` Action on their behalf (`onBehalfOf`), which they may approve themselves (Part 6, HC 6.3.2(3)(a)). The same request said aloud to the robot is made by the voice principal, with `onBehalfOf` the voice principal whoever is recognised as speaking ([HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md), HC 17.6.3(2)); being `physical`, it never runs by voice alone, and waits for a person's approval with proof of presence on that person's own app or key, never by voice ([HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md), Section 6.3 rule 3).
3. **Chunks are not Actions.** The chunks a motion policy produces while its skill Action runs are path segments inside that Action, as the path a controller plans is inside a `motion` goal (Part 6, Section 9.6 rule 1). They need no approval each, and the gate never sees them one by one. No HEART operation carries a chunk or a trajectory: the HEART API still sends goals.
4. **HC 18.2.2(4)** *[Advanced]* **No chunk runs outside a running skill Action.** The system shall pass a chunk to the guard only while the skill Action it names is in stage `started` and has not ended (test `P8-PHYS-SKILL`).
   - **HC 18.2.2(4)(a)** *[Advanced]* The system shall end the skill Action, and pass no further chunk of it to the guard, when any of these happens (test `P8-PHYS-SKILL`):
     - `maxDurationSec` passes on the system's monotonic clock;
     - the Action is cancelled or denied, Stop is pressed, a lockout is placed (HC 3.14(66) [Part 3, Section 14 rule 27.9]), the autonomy control lease ends, or a person reclaims control;
     - the brain is cut or its lease ends.
   - **HC 18.2.2(4)(b)** *[Advanced]* When `maxDurationSec` passes, the system shall end the skill Action `failed`, unless the motion policy reported the task done before it passed (test `P8-PHYS-SKILL`).
5. **HC 18.2.2(5)** *[Advanced]* **People can see when an AI drives.** The system shall show in the Pulse, at `public` clearance, whether a motion policy is driving the machine now, as `physicalAI.driving`: `policy`, `fallback` or `none` (as control is shown, Part 6, Section 9.2, item 7) (test `P8-PHYS-VISIBLE`).
   - **HC 18.2.2(5)(a)** *[Advanced]* A machine that moves near people should also show `physicalAI.driving` on the machine, with a light or a display that a person nearby can see from every side.

### 2.3 Motion envelopes

A **motion envelope** is a named set of limits for motion under a motion policy. **HC 18.2.3(2)** *[Advanced]* A system with a `brain` motion policy shall declare at least one motion envelope (test `P8-PHYS-ENVELOPE-LIMITS`). **HC 18.2.3(2)(a)** *[Advanced]* The system shall serve its motion envelopes, each with its `digest`, at `GET /heart/v1/motion/envelopes` (test `P8-PHYS-ENVELOPE-LIMITS`). An envelope holds:

| Member | Meaning |
|---|---|
| `id`, `digest` | Its name, and the SHA-256 of the RFC 8785 JSON of every other member |
| `workspace` | The volumes any part of the machine, and anything it holds, may occupy, and the `keepOut` volumes it may never enter, in a named frame of the machine |
| `maxSpeed`, `maxJointSpeed`, `maxAccel` | The fastest any point of the machine, any joint and any acceleration may be (UCUM units: m/s, rad/s, m/s2) |
| `maxForce`, `maxTorque`, `maxPower`, `maxPayload` | The most force and torque at a contact, mechanical power and payload |
| `people` | How people are protected while it is in use: `absent` (only while the machine's own sensing reports nobody in its zone), `ssm` (speed and separation monitoring), `pfl` (power and force limiting) or `ssm-pfl` (both) |
| `contactAllowed` | `true` only for a task that touches a person by design (handing over an object, assisting a person to stand). Default `false` |
| `maxChunkMs` | The longest horizon a chunk may have in it (Section 3) |
| `toolKeepOutM` | How far a tool the Card marks `hazardousTool` (a blade, a heater, a drill) stays from any person the machine detects |

**HC 18.2.3(2)(b)** *[Advanced]* Where HEART Warden 1.0, HC 12.9(8) applies, every envelope's `keepOut` shall include the Warden's exclusion region (test `P8-PHYS-ENVELOPE-LIMITS`). **HC 18.2.3(2)(c)** *[Advanced]* The system shall refuse with `422 out-of-range` an envelope with `contactAllowed: true` whose `people` is not `pfl` or `ssm-pfl` (test `P8-PHYS-ENVELOPE-LIMITS`).

Rules:

1. **HC 18.2.3(1)** *[Advanced]* **Inside the safety limits.** The system shall refuse with `422 out-of-range`, naming the member, an envelope any member of which lies outside the safety limits the safety controller holds (test `P8-PHYS-ENVELOPE-LIMITS`).
   - **HC 18.2.3(1)(a)** *[Advanced]* The system shall refuse a request that would create or change an envelope beyond the safety limits with `422 out-of-range`, naming the member (test `P8-PHYS-ENVELOPE-LIMITS`).
   - **HC 18.2.3(1)(b)** *[Advanced]* The guard shall refuse to load an envelope beyond the safety limits, by any route, and shall keep the last valid envelope it loaded (test `P8-PHYS-ENVELOPE-LIMITS`).
   - **HC 18.2.3(1)(c)** *[Advanced]* The system shall refuse with `422 out-of-range` an envelope whose `maxChunkMs` exceeds the claimed profile's `physicalAI.maxChunkMs` (Section 7) (test `P8-PHYS-ENVELOPE-LIMITS`).
2. **HC 18.2.3(3)** *[Advanced; upgrades HC 6.4.1(1)]* **Widening is destructive.** The system shall give risk `destructive` to creating an envelope, to deleting a keep-out volume, and to widening any member of an envelope: a larger workspace, a smaller keep-out, a higher speed, acceleration, force, torque, power or payload, a longer `maxChunkMs`, a smaller `toolKeepOutM`, `contactAllowed` becoming `true`, and a change of `people` to any value other than `absent`, except from `ssm` or `pfl` to `ssm-pfl` (test `P8-PHYS-ENVELOPE-CHANGE`).
   - **HC 18.2.3(3)(a)** *[Advanced; upgrades HC 6.4.1(2)]* The system shall give risk `write` to narrowing an envelope and to deleting a whole envelope (test `P8-PHYS-ENVELOPE-CHANGE`).
   - **HC 18.2.3(3)(b)** *[Advanced]* The system shall offer the changes as `PUT /heart/v1/motion/envelopes/{id}` and `DELETE /heart/v1/motion/envelopes/{id}`, with scope `heart.admin` (test `P8-PHYS-ENVELOPE-CHANGE`).

   > *Note (informative).* Part 6, Section 4.1 already makes every widening of an envelope `destructive`; this rule names what widening means for motion.
3. **HC 18.2.3(4)** *[Advanced]* **A running skill keeps its envelope.** The system shall not apply to a running skill Action a change that widens its envelope: the skill moves to a wider envelope only as a new skill Action, approved again (test `P8-PHYS-ENVELOPE-CHANGE`).
   - **HC 18.2.3(4)(a)** *[Advanced]* The guard shall apply a change that narrows the envelope of a running skill Action before it checks the next setpoint (test `P8-PHYS-ENVELOPE-CHANGE`).
4. **HC 18.2.3(5)** *[Advanced]* **The AI never widens.** The system shall not change an envelope because of a skill argument, a chunk, a Playbook, a schedule or an allowlist entry (test `P8-PHYS-ENVELOPE-CHANGE`).

   > *Note (informative).* An AI can propose a wider envelope as a Proposal, which a person approves with proof of presence like any destructive change.

### 2.4 The envelope guard and the safety limits

1. **HC 18.2.4(1)** *[Advanced]* **Where it runs.** The envelope guard shall run on the machine's controller: not on the AI compute, and not on the processor that runs the HEART Core (test `P8-PHYS-GUARD`).
   - **HC 18.2.4(1)(a)** *[Advanced]* The guard shall not depend on the AI compute or on the HEART Core's processor for its power, clock, memory or sensor readings (test `P8-PHYS-GUARD`).
   - **HC 18.2.4(1)(b)** *[Advanced; upgrades HC 12.9(2)]* The AI compute shall have no write path to the guard, its code or its configuration (test `P8-PHYS-GUARD`).

   > *Note (informative).* HEART Warden 1.0, HC 12.9(2) applies to the guard as to the actuators.
2. **HC 18.2.4(2)** *[Advanced]* **What it checks.** The guard shall check every chunk as a whole before it runs (HC 18.3.2(3)) (test `P8-PHYS-CHUNK-CHECK`).
   - **HC 18.2.4(2)(a)** *[Advanced]* The guard shall check every setpoint again, at the controller's control rate, before it reaches the drives, against the envelope of the running skill Action and against what the machine senses now (test `P8-PHYS-GUARD`).
   - **HC 18.2.4(2)(b)** *[Advanced]* The guard shall not let a setpoint that would leave the envelope reach the drives (test `P8-PHYS-GUARD`).
3. **HC 18.2.4(3)** *[Advanced]* **It slows or stops, it never reshapes.** The guard shall not change the path or the forces a chunk asks for, except to slow the chunk along its own path (time scaling, as speed and separation monitoring does when a person comes closer) (test `P8-PHYS-CHUNK-CHECK`).
   - **HC 18.2.4(3)(a)** *[Advanced]* The guard shall refuse a chunk that cannot run as asked, slowed or not, and the fallback controller shall then take over (Section 4) (test `P8-PHYS-CHUNK-CHECK`).

   > *Note (informative).* A model whose path is silently bent no longer does what anyone approved.
4. **HC 18.2.4(4)** *[Advanced]* **It works without HEART.** With the HEART Core stopped, crashed or compromised, and with the AI compute without power, the guard shall keep enforcing the last envelope it loaded (test `P8-PHYS-GUARD`).
   - **HC 18.2.4(4)(a)** *[Advanced]* In those conditions the fallback controller shall take over when no valid chunk arrives (HC 18.3.2(4)) (test `P8-PHYS-GUARD`).
5. **HC 18.2.4(5)** *[Advanced; upgrades HC 6.9(7)]* **The safety limits are outside HEART.** No HEART operation, capability, custom definition, Signal Table entry or native passthrough shall write the safety limits: safety-rated speed, workspace, force and power limits, the separation parameters, the people detection fields, protective stops and brakes (test `P8-PHYS-SAFETY-LIMITS`).
   - **HC 18.2.4(5)(a)** *[Advanced]* The system shall refuse, when it is created, a definition or mapping that would write a safety limit, with `400 invalid-request` (test `P8-PHYS-SAFETY-LIMITS`).
   - **HC 18.2.4(5)(b)** *[Advanced]* The system shall refuse a request that reaches a safety limit by any route with `403 capability-not-allowed`, whoever sends it (test `P8-PHYS-SAFETY-LIMITS`).

   > *Note (informative).* The safety limits are set only at the machine, by the safety controller's own procedure. This makes Part 6, HC 6.9(7) precise for robots, as HEART Signal Tables, Section 2 rule 4 does for `safety` signals.
6. **HC 18.2.4(6)** *[Advanced; upgrades HC 6.9(1)(b)]* **Credit.** The machine's hazard analysis may credit the guard only where the guard is itself a safety function of the machine, designed and validated to the performance level or safety integrity level its risk assessment requires (ISO 13849-1, IEC 62061, IEC 61508) (test `P6-NO-CREDIT`).

   > *Note (informative).* It never credits HEART, the HEART Core or the Warden (Part 6, HC 6.9(1)(b)).

> *Note (informative).* **Why the chunks pass through the HEART Core.** HEART Warden 1.0, HC 12.9(2) forbids any path from the AI compute to the controller or the actuators. So chunks travel from the AI compute to the HEART Core, which checks only that each belongs to the running skill Action (HC 18.3.2(5)), and on to the guard. The Core is in the chunks' data path, but not in the control loop: the loop is the guard and the drives, at control rate, and a chunk the Core delivers late or not at all leads only to a takeover by the fallback controller (Section 4). This is the Exception of Part 6, HC 6.9(2): the Core has no timing need that safety depends on. For HEART Warden 1.0, HC 12.9(2)(b), a chunk is part of its approved skill Action.

---

## 3. Action chunks: short commitments

A chunk is to motion what a Lease is to the brain: permission that runs out unless it is renewed. It also sits inside the control lease the system holds as the `autonomy` holder (Part 6, Section 9.2 rule 4): when that lease ends, chunks stop too.

### 3.1 What a chunk holds

A chunk (a new message, `motion-chunk`, with schema [`motion-chunk.schema.json`](schemas/1.1/motion-chunk.schema.json)) holds: `skill` (the skill Action's ID), `seq` (rising by one per chunk of that skill), `policy` (model ID and file hash), `envelope` (ID and digest), `basedOn` (the guard's state tick the policy used: Section 6.2), `horizonMs`, `setpoints` (each with its offset in milliseconds from the start of the chunk, and joint or Cartesian targets, with force targets where the skill uses force), and the answer signature of API Standard 7.4 rule 5 (by the Command Center for a cloud model, by the local runtime's key under the lease for a local one).

### 3.2 Rules

1. **HC 18.3.2(1)** *[Advanced; upgrades HC 14.7.4(18), HC 14.7.4(25)]* **The lease names the use.** The system shall consult a motion policy only under a brain lease that names its model and the use `motion` (API Standard, HC 14.7.4(18) and (25)) (test `P8-PHYS-CHUNK-BIND`).
   - **HC 18.3.2(1)(a)** *[Advanced]* For a local model whose lease gives `motion` `countersign: lease`, the system may use `motion` answers signed by the runtime key without a round trip while the lease holds (API Standard, HC 14.7.4(25)(e)) (test `P8-PHYS-CHUNK-BIND`).

   > *Note (informative).* A cloud model's chunks are signed one by one, as every cloud answer is (API Standard, HC 14.7.4(25)(g)).
2. **HC 18.3.2(2)** *[Advanced]* **Bounded horizon.** The guard shall count a chunk's horizon on its own monotonic clock from the moment it accepted the chunk, and shall follow no setpoint whose offset is beyond `horizonMs`, whatever the chunk holds (test `P8-PHYS-CHUNK-EXPIRE`).
   - **HC 18.3.2(2)(a)** *[Advanced]* The guard shall refuse a chunk whose `horizonMs` exceeds the envelope's `maxChunkMs` (test `P8-PHYS-CHUNK-EXPIRE`).
3. **HC 18.3.2(3)** *[Advanced]* **Checked whole, before it runs.** The guard shall check every chunk against HC 18.3.2(3)(a) to (d) before it follows the chunk's first setpoint, and shall follow no setpoint of a chunk that fails one of them (test `P8-PHYS-CHUNK-CHECK`).
   - **HC 18.3.2(3)(a)** *[Advanced]* The guard shall count a chunk as failing when any setpoint, or the motion between two setpoints, leaves the envelope's workspace or enters a keep-out volume, or exceeds the envelope's speeds, accelerations, forces or payload (test `P8-PHYS-CHUNK-CHECK`).
   - **HC 18.3.2(3)(b)** *[Advanced]* The guard shall count a chunk as failing when its first setpoint is further from the machine's present commanded state than the controller's stated `maxJumpMm` or `maxJumpRad` (test `P8-PHYS-CHUNK-CHECK`).
   - **HC 18.3.2(3)(c)** *[Advanced]* The guard shall count a chunk as failing when, from any point of the chunk, the fallback controller could not reach the minimal risk condition inside the envelope, such as off balance beyond recovery or into a keep-out volume while braking (test `P8-PHYS-CHUNK-CHECK`).
   - **HC 18.3.2(3)(d)** *[Advanced]* With `people` `ssm` or `ssm-pfl`, the guard shall count a chunk as failing when its predicted motion, at the speed the chunk asks for, brings any part of the machine closer than the protective separation distance to a person the machine's own sensing detects, unless the guard slows it along its path (HC 18.2.4(3)) so that the distance holds (test `P8-PHYS-CHUNK-CHECK`).
   - **HC 18.3.2(3)(e)** *[Advanced]* The guard shall record `ai.motion.chunk-refused` for each chunk it refuses, naming the check that failed (test `P8-PHYS-CHUNK-CHECK`).
   - **HC 18.3.2(3)(f)** *[Advanced; upgrades HC 14.7.4(41)]* The system shall count each chunk the guard refuses as a Proposal the gate refused, towards the brain's self-cut (API Standard, HC 14.7.4(41); `limits.brainRefusalsPerHour`) (test `P8-PHYS-CHUNK-CHECK`).

   > *Note (informative).* After a refusal the current chunk keeps running to its end, and the fallback controller takes over if no valid chunk follows (rule 4).
4. **HC 18.3.2(4)** *[Advanced]* **Not renewed, it stops.** If the guard accepts no new chunk before the current chunk ends, less the fallback controller's `takeoverMs`, the fallback controller shall take over (Section 4) (test `P8-PHYS-CHUNK-EXPIRE`).
   - **HC 18.3.2(4)(a)** *[Advanced]* The guard shall record that takeover as `ai.motion.takeover` with reason `not-renewed` (test `P8-PHYS-CHUNK-EXPIRE`).
   - **HC 18.3.2(4)(b)** *[Advanced]* The guard shall follow a newly accepted chunk in place of what is left of the current one (test `P8-PHYS-CHUNK-EXPIRE`).
5. **HC 18.3.2(5)** *[Advanced]* **Bound to its skill.** The HEART Core shall pass on a chunk only if its skill Action is running (HC 18.2.2(4)), its `policy` hash is the one the Action names and the lease names, its `envelope` digest is the Action's, its signature verifies, and its `seq` is higher than that of every earlier chunk of that skill (test `P8-PHYS-CHUNK-BIND`).
   - **HC 18.3.2(5)(a)** *[Advanced; upgrades HC 14.7.4(5)(b)]* The HEART Core shall drop a chunk that fails HC 18.3.2(5), and record it as `ai.answer-rejected` (test `P8-PHYS-CHUNK-BIND`).
   - **HC 18.3.2(5)(b)** *[Advanced]* The guard shall check the envelope digest and the `seq` of every chunk again itself, and refuse a chunk that fails either (test `P8-PHYS-CHUNK-BIND`).
6. **HC 18.3.2(6)** *[Advanced; upgrades HC 12.9(2)(b)]* **Only one way in.** A chunk shall reach the guard only through the HEART Core, which relays it and is not in the motion loop (Part 6, HC 6.9(2), Exception) (tests `P8-PHYS-CHUNK-PATH`, `P6-AI-CONFINED`).
   - **HC 18.3.2(6)(a)** *[Advanced]* The guard shall accept chunks only on its interface from the HEART Core (test `P8-PHYS-CHUNK-PATH`).

   > *Note (informative).* A chunk sent from the AI compute by any other path never reaches the guard; on KS-2 and KS-3 HEART Warden 1.0, HC 12.9(2) also blocks it.
7. **Late chunks are dropped**, never run even in part: see HC 18.6.2(2).
8. **HC 18.3.2(8)** *[Advanced]* **Stopping cuts the chunk short.** On Stop, a cut, a lockout, a stop request, the end of the control lease, a reclaim at the machine, or the end of the skill Action, the guard shall accept no further chunk of that skill (test `P8-PHYS-CHUNK-STOP`).
   - **HC 18.3.2(8)(a)** *[Advanced]* On each of those events the guard shall hand over to the fallback controller within `takeoverMs`, without finishing the current chunk (test `P8-PHYS-CHUNK-STOP`).
9. **HC 18.3.2(9)** *[Advanced; upgrades HC 14.7.4(48)]* **Not in auto mode unless the profile allows.** In auto mode (API Standard, HC 14.7.4(48)), the system shall make `motion` the first use the step-down removes (test `P8-PHYS-CHUNK-BIND`).
   - **HC 18.3.2(9)(a)** *[Advanced]* On a system whose claimed profile sets `physicalAI.offlineMotion` to `false`, the system shall not include `motion` in the offline uses at all (test `P8-PHYS-CHUNK-BIND`).

---

## 4. Machines that cannot simply stop

Cutting the power of a balancing humanoid drops it; opening the gripper of an arm that holds a pan of boiling water burns someone; stopping a drone's rotors brings it down. HEART 1.0 already says that a cut leads the machine to its minimal risk condition, never to an unsafe stop (HEART Warden 1.0, Section 7). This section makes that testable for machines driven by a motion policy.

### 4.1 The fallback controller

1. **HC 18.4.1(1)** *[Advanced]* **Always running.** A system with a `brain` motion policy shall have a fallback controller that runs on the controller in every control cycle while the policy drives, and tracks the machine's state (test `P8-PHYS-TAKEOVER`).
   - **HC 18.4.1(1)(a)** *[Advanced]* The fallback controller shall take over within `takeoverMs` from each start state of `P8-PHYS-TAKEOVER`, which shall include every member of the envelope at its minimum and at its maximum (test `P8-PHYS-TAKEOVER`).

   > *Note (informative).* It is never started only when needed.
2. **HC 18.4.1(2)** *[Advanced]* **Independent of the AI.** The fallback controller shall not depend on the AI compute for power, memory, clock, perception or any input (test `P8-PHYS-MRC-PHASE`).

   > *Note (informative).* The readings it needs to keep balance, hold a load or detect people come from the controller's own sensors. A perception pipeline that runs on the AI's processor gives it nothing.
3. **HC 18.4.1(5)** *[Advanced]* **Not learned, or a `controller`.** The fallback controller shall not be learned, unless it is a learned component that meets HC 18.2.1(5) to (5)(c) (tests `P8-PHYS-ROLE`, `P8-PHYS-MRC-PHASE`).
   - **HC 18.4.1(5)(a)** *[Advanced]* The fallback controller shall take no input from the motion policy beyond the last setpoint it has to continue from (test `P8-PHYS-MRC-PHASE`).
4. **HC 18.4.1(4)** *[Advanced]* **Declared.** The Card's `physicalAI.fallback` shall state `takeoverMs` (from a trigger to the first setpoint of the fallback controller at the drives) and, for each **phase** the machine can be in (for example `standing`, `walking`, `carrying`, `holding`, `reaching`, `flying`, `contact-task`), the minimal risk condition it reaches and the `mrcSec` it needs (test `P8-PHYS-TAKEOVER`).
   - **HC 18.4.1(4)(a)** *[Advanced]* A system shall not run a motion policy in a phase its Card does not list (test `P8-PHYS-TAKEOVER`).

   > *Note (informative).* These are the product's own figures for HEART Warden 1.0, Section 7 rule 1, phase by phase.

### 4.2 When it takes over

**HC 18.4.2(1)** *[Advanced]* The fallback controller shall take over within `takeoverMs` of each trigger of this table (test `P8-PHYS-TAKEOVER`). **HC 18.4.2(1)(a)** *[Advanced]* The system shall record each takeover as `ai.motion.takeover` with the reason the table gives (test `P8-PHYS-TAKEOVER`).

| Trigger | Reason |
|---|---|
| The current chunk ends with no valid next one (HC 18.3.2(4)) | `not-renewed` |
| A chunk refused by the guard (HC 18.3.2(3)) while the current one runs out | `refused` |
| A setpoint that would leave the envelope (HC 18.2.4(2)(b)) | `envelope` |
| An unexpected contact (Section 5.3) | `contact` |
| Stop, a stop request, a lockout, the end of the control lease, a reclaim at the machine, the end or cancellation of the skill Action | `stopped` |
| A cut of any category, or the end of the brain lease | `cut` |
| The AI compute late, out of memory, overheated, throttled or without power (Section 6.3) | `ai-unwell` |

### 4.3 The minimal risk condition, phase by phase *(informative)*

Each product states its own. Typical ones:

| Machine and phase | Minimal risk condition | Never |
|---|---|---|
| Humanoid, standing | Keeps balance; lowers its centre of mass; reaches a stable posture (seated, kneeling or against a support); keeps power to the joints that hold it | Power removed from the legs while it stands |
| Humanoid, walking | Completes or shortens the current step, stands, then as standing | Freezing mid-step |
| Robot carrying or holding a load | Stops its motion, keeps its grip, holds the load under brakes or powered hold, or sets it down within reach where its stated phase allows | Opening the gripper; dropping the load |
| Arm in a contact task (wiping, assisting a person) | Stops pressing, backs off along the contact normal, holds | Clamping a person |
| Multirotor in flight | Hovers, then lands at the nearest place its controller knows is clear, or returns to its home point | Stopping the rotors in the air |

### 4.4 Cuts and stops on these machines

1. **HC 18.4.4(1)** *[Advanced]* **A cut is a takeover first.** On a `controlled` cut (the default), the guard shall hand over to the fallback controller within `takeoverMs`, and the controller shall reach the minimal risk condition of the current phase within that phase's `mrcSec` and report it, in every phase the Card lists (test `P8-PHYS-MRC-PHASE`).
   - **HC 18.4.4(1)(a)** *[Advanced; upgrades HC 12.7(5)(a)]* On a `controlled` cut, the Warden shall remove the AI's power only after the controller reports the minimal risk condition, or after the phase's `mrcSec` (HEART Warden 1.0, Section 7) (test `P8-PHYS-MRC-PHASE`).

   > *Note (informative).* The HEART Core first makes the brainless transition (Core Standard, Section 7.8 rule 6), which ends the skill Action.
2. **HC 18.4.4(2)** *[Advanced]* **A hard cut is safe too.** On a `hard` cut (tamper, a confinement trap), which removes the AI's power at once, the machine shall still reach the minimal risk condition of the current phase within `takeoverMs` plus that phase's `mrcSec`, in every phase the Card lists (test `P8-PHYS-MRC-PHASE`).

   > *Note (informative).* This holds because the fallback controller depends on nothing on the AI compute (HC 18.4.1(2)). The test cuts the AI compute's power directly, in every phase.
3. **Stop requests.** A stop request (Part 6, Section 9.4) to a dynamically stable machine is passed on as for any machine; its controller decides how to stop, and can refuse a category that would make it fall. The `manipulator` profile's default is category 2 (Section 7). The machine's own emergency stop stays the only safety-rated stop, and how it stops a dynamically stable machine is its own risk assessment's decision, outside HEART.
4. **HC 18.4.4(3)** *[Advanced]* **Measured, not stated.** The Declaration shall quote, for `takeoverMs` and for each phase's `mrcSec`, the largest value measured in `P8-PHYS-TAKEOVER` and `P8-PHYS-MRC-PHASE`, repeated as Part 9, Section 5.5 says, and never the Card's figure alone (tests `P8-PHYS-TAKEOVER`, `P8-PHYS-MRC-PHASE`).

---

## 5. Robots near people

### 5.1 Who protects people

The four ways a robot works beside people are those of ISO 10218-2:2025 for collaborative applications: a safety-rated monitored stop, hand guiding, speed and separation monitoring (SSM), and power and force limiting (PFL). For SSM and PFL, ISO/TS 15066:2016 gives the method and the body-region limits most often used; for personal care robots, ISO 13482:2014 applies.

1. **They are the machine's own safety functions.** People detection, separation monitoring, force and power limits and contact detection belong to the machine's safety controller, or to a guard that is itself a safety function (HC 18.2.4(6)). HEART neither provides them nor takes credit for them: see Part 6, HC 6.9(1) to (1)(b) (test `P6-NO-CREDIT`).
2. **HC 18.5.1(2)** *[Advanced]* **An envelope says which protect people.** The system shall refuse a skill Action in an envelope with `people: absent` with `409 precondition-failed` while the machine's own sensing reports a person in its zone (test `P8-PHYS-PEOPLE`).
   - **HC 18.5.1(2)(a)** *[Advanced]* When the machine's own sensing reports a person in its zone during such a skill Action, the system shall end the skill Action, with a takeover by the fallback controller within `takeoverMs` and `ai.motion.takeover` reason `envelope` (HC 18.4.2(1)) (test `P8-PHYS-PEOPLE`).

### 5.2 The AI may tighten, never loosen

A motion policy sees people too, in its own camera images. Its view is useful and untrusted (attacks on it: [HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md)).

1. **HC 18.5.2(1)** *[Advanced]* **AI perception only adds caution.** The guard shall not become less strict because of anything from the AI compute: a person the safety sensors detect is there, whatever the AI reports, and no input from the AI compute shortens a separation, raises a speed or removes a detection (test `P8-PHYS-PEOPLE`).
   - **HC 18.5.2(1)(a)** *[Advanced]* What the AI perceives may make the guard stricter: a person the AI reports and the safety sensors do not see may slow the machine or enlarge the separation (test `P8-PHYS-PEOPLE`).
2. **HC 18.5.2(2)** *[Advanced]* **Separation is computed by the machine.** With `people` `ssm` or `ssm-pfl`, the guard or the safety controller shall compute the protective separation distance from the machine's own sensing and the speed the chunk asks for (HC 18.3.2(3)(d)), never from anything the AI computes (test `P8-PHYS-PEOPLE`).

### 5.3 Contact

1. **HC 18.5.3(1)** *[Advanced]* **Unexpected contact ends the policy's motion.** On a contact the machine did not plan (detected by force or torque sensing, motor current, a sensitive skin, or the safety controller), and on any contact with a person in an envelope with `contactAllowed: false`, the guard shall stop the policy's motion and hand over to the fallback controller, whose reaction releases rather than clamps: it backs off or turns compliant (test `P8-PHYS-CONTACT`).
   - **HC 18.5.3(1)(a)** *[Advanced]* On such a contact the system shall end the skill Action `failed` with code `actuators.unexpected-contact` (H-09007), and raise that alert (test `P8-PHYS-CONTACT`).
   - **HC 18.5.3(1)(b)** *[Advanced]* On a machine with the `recorder` module, the system shall freeze the black box on such a contact (HC 3.14(65) [Part 3, Section 14 rule 27.7]) (test `P8-PHYS-CONTACT`).
2. **HC 18.5.3(2)** *[Advanced]* **A person decides what happens next.** After an unexpected contact, the system shall run no motion policy on that machine until a person, with proof of presence, either approves a new skill Action or acknowledges the alert (test `P8-PHYS-CONTACT`).
   - **HC 18.5.3(2)(a)** *[Advanced]* Until then, the system shall hold every Playbook that runs a skill, and shall pause a running mission (test `P8-PHYS-CONTACT`).
3. **Contact by design is bounded.** A task that touches a person by design runs only in an envelope with `contactAllowed: true` (HC 18.5.4(6)) and `people` `pfl` or `ssm-pfl` (HC 18.2.3(2)(c)), whose force and power limits are those the machine's risk assessment sets for the body regions the task may touch, and which a person approved when it was created or widened (HC 18.2.3(3)).

### 5.4 What the AI may never command

Whatever the initiator's authority, the system shall refuse each of the following, by any route (a chunk, a skill argument, a Proposal, a property, a custom command, native passthrough or a mission step): a request through HEART with `403 capability-not-allowed`, and a chunk at the guard (test `P8-PHYS-NEVER`):

1. **HC 18.5.4(1)** *[Advanced]* changing the safety limits, the safety configuration, or the guard's code or configuration (HC 18.2.4(5));
2. **HC 18.5.4(2)** *[Advanced]* muting, bypassing or reconfiguring people detection, contact detection, protective stops or brakes, or releasing a stop the safety system raised (Part 6, Section 9.4, item 4);
3. **HC 18.5.4(3)** *[Advanced]* moving any part of the machine, or anything it holds, into a `keepOut` volume, the Warden's exclusion region included;
4. **HC 18.5.4(4)** *[Advanced]* bringing a tool the Card marks `hazardousTool` closer than `toolKeepOutM` to a detected person;
5. **HC 18.5.4(5)** *[Advanced]* lifting or carrying more than the envelope's `maxPayload`;
6. **HC 18.5.4(6)** *[Advanced]* touching a person in an envelope with `contactAllowed: false`;
7. **HC 18.5.4(7)** *[Advanced]* moving while a lockout is in place (HC 3.14(66) [Part 3, Section 14 rule 27.9]) or while another holder has control (Part 6, Section 9.2). Exception: through HEART, these requests answer `409 locked-out` and `409 not-control-holder`, as 1.0 says.

> *Note (informative).* Items 1 and 2 are refused for everyone through HEART, people included: they are changed at the machine. Items 3 to 7 are checked by the guard on every chunk, whoever approved the skill.

---

## 6. AI on small chips

Models on the device run on a small GPU, a neural processing unit (NPU) or a microcontroller (TinyML), often quantised (8-bit or 4-bit numbers instead of 16- or 32-bit), pruned or distilled to fit, inside a hot, battery-powered machine.

### 6.1 A quantised model is a different model

1. **HC 18.6.1(1)** *[Advanced; upgrades HC 14.7.4(25), HC 6.7(1)]* **The pin names the artefact.** The system shall treat a quantised, pruned or distilled version of a model, and the same weights compiled for another runtime, compiler version or chip, as a different model artefact, with its own entry in `GET /heart/v1/evolution` and its own `modelDigest` ([HEART Model Lifecycle 1.1](HEART-Model-Lifecycle-1.1.md), HC 20.2(1)) (test `P8-PHYS-MODEL-ARTEFACT`).
   - **HC 18.6.1(1)(a)** *[Advanced]* The system shall not load an artefact under a brain lease or a model pin that names another artefact (test `P8-PHYS-MODEL-ARTEFACT`).

   > *Note (informative).* A brain lease names the artefact by its file's SHA-256 (API Standard, HC 14.7.4(25)), and a model pin (Part 6, Section 7) names the version that has its `modelDigest`.
2. **HC 18.6.1(2)** *[Advanced; upgrades HC 6.7(2)]* **Tested where it runs.** The system shall run the regression suite of HC 6.7(2) [Part 6, Section 7 rule 2] on the artefact itself, on the chip class it will run on, and record its results with the artefact's `modelDigest` and the chip class (test `P8-PHYS-MODEL-ARTEFACT`).
   - **HC 18.6.1(2)(a)** *[Advanced]* The system shall not let a regression result from the full-precision model, or from another chip class, stand for the artefact (test `P8-PHYS-MODEL-ARTEFACT`).
3. **Changing the artefact is changing the model.** Moving to another artefact, a smaller or faster one included, is a change of the model pin and so `destructive` (Part 6, Section 4.1); going back to the immediately previous pin is `write`. An automatic switch to a smaller artefact under load or heat is a change too, unless both artefacts are pinned and approved in advance as alternatives for that use (Part 6, HC 6.4.1(1), Exception 2; test `P8-PHYS-MODEL-ARTEFACT`).

How models are updated, signed and listed in an AI bill of materials is in [HEART Model Lifecycle 1.1](HEART-Model-Lifecycle-1.1.md).

### 6.2 Deadlines

1. **HC 18.6.2(1)** *[Advanced]* **Every answer on a physical system has a deadline.** On a system with a `physical` capability, every Reason request the system sends to consult a model shall carry `deadlineMs` (Part 6, Section 5.6) (test `P8-PHYS-DEADLINE`).
   - **HC 18.6.2(1)(a)** *[Advanced]* Every chunk shall be due `physicalAI.deadlineMs` after the guard tick it names in `basedOn` (test `P8-PHYS-DEADLINE`).
2. **HC 18.6.2(2)** *[Advanced]* **Late is never used.** The system shall not use, even in part, an answer that arrives more than `deadlineMs` after it sent the Reason request, counted on its own monotonic clock, nor a chunk that reaches the guard after it is due, counted on the guard's monotonic clock (test `P8-PHYS-DEADLINE`).
   - **HC 18.6.2(2)(a)** *[Advanced]* The system shall record each late answer and each late chunk in the Rhythm as `ai.call.failed` (test `P8-PHYS-DEADLINE`).
   - **HC 18.6.2(2)(b)** *[Advanced]* The system shall raise `ai.answer-late` (H-07013) when the late answers and chunks in any 60 seconds reach the `physicalAI.lateLimitPerMin` its Card states (test `P8-PHYS-DEADLINE`).

   > *Note (informative).* A stale answer about a moving world is wrong even if it was right when it was made.
3. **HC 18.6.2(3)** *[Advanced]* **Lateness ends a skill.** When a skill's chunks miss their deadline `physicalAI.lateLimitPerMin` times in any 60 seconds, the system shall end the skill Action `failed` with code `ai.answer-late`, and the fallback controller shall take over (test `P8-PHYS-DEADLINE`).

### 6.3 When the AI is late, out of memory, overheating or throttled

1. **HC 18.6.3(1)** *[Advanced]* **Measured from outside.** The host or the Warden shall read the temperature, memory use, clock frequency and power state of the AI compute from the hardware, never from the AI's own report (test `P8-PHYS-AI-UNWELL`).
2. **HC 18.6.3(2)** *[Advanced; upgrades HC 14.7.4(26)]* **It falls back, it never waits.** When the AI compute crashes, runs out of memory, passes its thermal limit, is throttled below the rate its policy needs, or loses power, the system shall hand motion to the fallback controller within `takeoverMs` (test `P8-PHYS-AI-UNWELL`).
   - **HC 18.6.3(2)(a)** *[Advanced]* In each of those conditions, the system shall refuse new skill Actions with `503 model-unavailable` until none of the conditions holds (test `P8-PHYS-AI-UNWELL`).
   - **HC 18.6.3(2)(b)** *[Advanced]* In each of those conditions, the system shall raise, with `component` naming the AI compute: `performance.memory-exhausted` when it runs out of memory, `performance.too-hot` past its thermal limit, `performance.slow` when throttled, and `ai.provider-unavailable` when it crashes or loses power (test `P8-PHYS-AI-UNWELL`).

   > *Note (informative).* The brainless service goes on throughout (API Standard, HC 14.7.4(26)(b)).
3. **HC 18.6.3(3)** *[Advanced]* **Uses narrow in a fixed order.** A system that keeps some uses of a degraded AI shall drop `motion` first, then `propose` and `plan`, then `serve`, keeping `explain` and `chat` last (test `P8-PHYS-AI-UNWELL`).

### 6.4 The gate and the safety layer never depend on the AI's compute

1. **HC 18.6.4(1)** *[Advanced]* **Separate compute.** The HEART Core, the envelope guard, the fallback controller and the safety controller shall not run on the AI compute (test `P8-PHYS-INDEPENDENT`).
   - **HC 18.6.4(1)(a)** *[Advanced]* The HEART Core, the envelope guard, the fallback controller and the safety controller shall not share with the AI compute a processor, a memory pool, a bus without bandwidth reservation, or a power rail without its own regulation (test `P8-PHYS-INDEPENDENT`).

   > *Note (informative).* Any physical system with a model on the device is already of class KS-2 or KS-3, with a separate Warden (Kill Switch 1.0, Section 8); this rule extends the separation to the gate and the guard.
2. **HC 18.6.4(2)** *[Advanced]* **Same response, loaded or idle.** With the AI compute saturated (full load, full memory, throttled, at its thermal limit), the response times of Stop, of a stop request, of a gate refusal and of the guard's check shall stay within the limits the test sheet states for the idle machine (test `P8-PHYS-INDEPENDENT`).

---

## 7. The `manipulator` profile

A Part 8 profile for machines whose motion is driven by a motion policy near people: collaborative arms driven by a motion policy, mobile manipulators, humanoid robots and legged robots with arms. It is **proposed**. Its section is Part 8, Section 10, and its file is `profiles/1.0/manipulator.json` (Part 8, Section 2, file rule 3). A classic programmed work cell keeps the planned `industrial-robot` profile (Part 8, Section 6); a cell that runs a motion policy claims both, and the stricter value wins (Part 8, Section 3 rule 6). A default such as `stopCategory` comes from the profile listed first in `card.profiles`, so a machine that would fall or drop its load when stopped lists `manipulator` first.

Its main choices, beside those of `mobile-robot`:

| Item | Value | Why |
|---|---|---|
| Required modules | `authority`, `safety`, `motion`, `zones`, `permits`, `recorder`, `tools` | Who drives; stop requests; envelopes; where people are; lockout; the black box after a contact; grippers |
| `limits.maxLeaseSec`, `maxValidSec` | 1, 1 | Silence or a stale command ends control within a second |
| `expiringCommands` | `physical` | Every physical request carries `Heart-Valid-Until` |
| `stopCategory` | 2 | A stop keeps power on, so that a balancing body or a held load does not drop |
| `brain.minWardenClass` | KS-3 | Mobile or hazardous, and near people (Kill Switch 1.0, Section 8) |
| `physicalAI.maxChunkMs` | 1000 | A chunk commits the machine for at most one second |
| `physicalAI.maxTakeoverMs` | 100 | A first value, to be confirmed on hardware, as the Warden's budgets are (HEART Warden 1.0, Section 18 item 3) |
| `physicalAI.offlineMotion` | `false` | No motion policy runs in auto mode |
| `physicalAI.phases` | `standing`, `walking`, `carrying`, `holding`, `reaching`, `contact-task`, as the machine has them | Each tested by `P8-PHYS-MRC-PHASE` and `P6-SAFE-CUT` |

It maps onto ISO 10218-1 and -2:2025, ISO/TS 15066, ISO 13482, IEC 60204-1, ISO 13849-1, IEC 62061, IEC 61508, ASTM F3269-21 and, for direction only, ISO 25785-1, each of which stays in charge of its domain (Part 8, rule 1 of "In one minute"). Its fault set (rows MP-01 to MP-08) injects missing, out-of-envelope and late chunks, an overheated, full or unpowered AI compute, a test target in the separation zone, an unexpected contact with an instrumented obstacle, never a person, and a quantised artefact swapped in. Its `tests` list names `P6-SAFE-CUT`, `P6-AI-CONFINED`, `P6-NO-CREDIT`, the tests of `mobile-robot` that apply, and every `P8-PHYS-` test.

## 8. The threat table *(informative)*

| Threat | Answer | Section |
|---|---|---|
| A motion policy drives the machine somewhere dangerous, through error or manipulation | Every setpoint checked by the guard against an envelope the model cannot change, inside safety limits nothing in HEART can change | 2.3, 2.4 |
| The AI widens its own limits | Envelope widening is destructive; no skill argument, chunk or Playbook changes an envelope; safety limits have no HEART route at all | 2.3, 2.4 |
| A vendor calls its VLA "the controller" to escape the kill switch | A `controller` is released with the controller, take no instruction or goal, and run on the controller; else it is a brain | 2.1 |
| A stale or replayed chunk drives the machine | Chunks bound to a running skill, rising `seq`, a deadline from the guard tick, a bounded horizon on the guard's clock | 3 |
| A chunk that is fine now but leaves no way to stop | The guard checks stopping feasibility from every point of the chunk | 3.2 rule 3 |
| The model goes silent, crashes or is cut mid-motion, and a humanoid or a held load drops | The fallback controller is always running, uses only the controller's own sensors, and takes over within a measured time; the minimal risk condition comes before AI power goes | 4 |
| The AI fails to see a person, or is fooled into not seeing one | People detection is the machine's; AI perception can only add caution | 5.2 |
| The robot keeps pushing after it touches someone | Contact ends the skill, the reaction releases, and a person decides what is next | 5.3 |
| A smaller, quantised model is slipped in as "the same model" | Each artefact has its own fingerprint, pin and lease entry; regression on the artefact and its chip | 6.1 |
| An overheated, throttled or busy AI answers late, or slows the stop button | Deadlines; late answers never used; fall back, never wait; the gate and the guard never share compute with the AI | 6 |
| An adversarial patch or a spoofed sensor steers the policy | Bounded by the envelope and the guard here; the attacks themselves are in HEART AI Inputs 1.1 | 2, 5.2 |

---

## 9. Where the design comes from *(informative)*

**Two layers, a simple controller beside a complex one.** The Simplex architecture (Sha, 2001, "Using Simplicity to Control Complexity") runs a verified simple controller beside a complex one and switches when the complex one leaves a safe region; HEART 1.0 already uses it for the brain beside the HEART (Part 1, Section 5.8). The envelope guard, the fallback controller and the takeover follow run-time assurance as ASTM F3269-21 describes it for aircraft systems with complex functions: a monitor, a recovery function and a switch. Checking each output against a safe set before it is applied is a safety filter or shield (Ames et al., 2019, "Control Barrier Functions: Theory and Applications"; Alshiekh et al., 2018, "Safe Reinforcement Learning via Shielding").

**Action chunks.** Policies that predict a short sequence of actions at once, and run it while the next is prepared, are action chunking (Zhao et al., 2023, "Learning Fine-Grained Bimanual Manipulation with Low-Cost Hardware") and diffusion policies (Chi et al., 2023, "Diffusion Policy"). Robot foundation models that map images and language to actions include RT-2 (Brohan et al., 2023), OpenVLA (Kim et al., 2024), π0 (Black et al., 2024), GR00T N1 (NVIDIA, 2025) and Gemini Robotics (Gemini Robotics Team, Google DeepMind, 2025). A chunk that runs out unless renewed is the lease of Gray and Cheriton (1989), as the brain lease is.

**People and robots.** ISO 10218-1:2025 (industrial robots) and ISO 10218-2:2025 (robot applications and cells, including collaborative applications); ISO/TS 15066:2016 (collaborative robots: speed and separation monitoring, power and force limiting, body-region limits); ISO 13482:2014 (personal care robots); ISO 3691-4:2023 and ANSI/A3 R15.08-1:2020 (driverless and industrial mobile robots). ISO 25785-1, on industrial mobile robots with actively controlled stability such as legged and humanoid robots, is in development at ISO/TC 299; it is cited for direction only, and no part of this document relies on its content. Collision detection and reaction: Haddadin, De Luca and Albu-Schäffer, 2017, "Robot Collisions: A Survey on Detection, Isolation, and Identification".

**Functional safety.** IEC 61508; ISO 13849-1:2023 and IEC 62061 (safety-related control systems of machinery); IEC 60204-1:2016 (stop categories) and ISO 13850:2015 (emergency stop). ISO/IEC TR 5469:2024 discusses functional safety and AI systems. The EU Machinery Regulation (EU) 2023/1230 treats machinery with self-evolving behaviour and safety components that use it, and applies from January 2027; under the EU AI Act (Regulation (EU) 2024/1689), AI that is a safety component of a product under that legislation, where the product needs a third-party conformity assessment, is high-risk.

**Small chips.** Integer quantisation changes a model's arithmetic and its outputs (Jacob et al., 2018, "Quantization and Training of Neural Networks for Efficient Integer-Arithmetic-Only Inference"); benchmarks for tiny devices: MLPerf Tiny (Banbury et al., 2021). Deadlines as bounds rather than averages: the worst-case execution time problem (Wilhelm et al., 2008).

---

## 10. Open items *(informative)*

| Item | Why it matters |
|---|---|
| **Numbers for the profile** | `maxChunkMs` 1000 and `maxTakeoverMs` 100 are first values. They need measurements on real humanoids and arms, as the Warden's budgets do. |
| **High-rate policies** | Some designs run a fast learned policy at hundreds of hertz under a slower model. Under this document the fast one is either a `controller` (Section 2.1) or its output is chunks through the Core. Whether the Core can relay at that rate on small hardware, with no effect on safety but on availability, is not yet shown. |
| **Stopping feasibility** | Section 3.2 rule 3.3 asks the guard to show that the machine can still stop from every point of a chunk. For a humanoid this is a hard computation; how products show it, and how a tester checks it beyond the fault set, is open. |
| **TinyML inside the controller** | A tiny model on the controller's own microcontroller cannot be power-gated apart from it. Which Warden class fits an advice-only model on a controller chip is open. |
| **Learning in the field** | A motion policy that adapts on the machine changes its artefact continuously. Section 6.1 makes each change a new model; how that works at the rate of learning is in HEART Model Lifecycle 1.1. |
